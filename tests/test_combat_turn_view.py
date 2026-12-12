"""The player's turn as the page is sent it (docs/COMBAT_FEEL.md, step 3): what a blow or an ability would do to each foe (hit chance and damage
range, with no random number drawn), why an ability cannot be used, and the lines that announce a fight and the loot at its end."""
import random
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import knowledge, session
from worldgod.combat import Combatant, _hit_chance, ability_views, combatant_of_monster, fight, seated_controllers, strike_estimate
from worldgod.content import build_world, load_content
from worldgod.seat import Seat

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def fighter(key, side, hp=30.0, attack=6.0, speed=5.0, armour=0.0, **extra):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


# --- the estimate ------------------------------------------------------------------------------------------------------------------------

def test_the_estimate_matches_the_chance_and_brackets_every_blow_that_lands(content):
    cfg = content.config["combat"]
    me, foe = fighter("me", "party", attack=10.0, speed=7.0), fighter("rock", "foes", hp=400.0, attack=1.0, speed=4.0, armour=3.0)
    est = strike_estimate(cfg, me, foe, me.attack, me.attack_type)
    assert est["hit"] == int(round(_hit_chance(cfg, me, foe) * 100)) and est["crit"] == 0 and 0 < est["lo"] < est["hi"]
    landed = []
    for seed in range(60):
        a, b = fighter("me", "party", hp=900, attack=10.0, speed=7.0), fighter("rock", "foes", hp=400.0, attack=1.0, speed=4.0, armour=3.0)
        live = {"log": [], "round": 0}
        fight(content, random.Random(seed), [a], [b], live=live)
        landed += [t["amount"] for e in live["events"] if e["type"] == "turn" and e["actor"] == "me" for t in e["targets"] if t["result"] == "hit"]
    assert len(landed) > 100
    assert all(est["lo"] - 0.5 <= amount <= est["hi"] + 0.5 for amount in landed)   # every blow that landed is inside the range it was given
    assert min(landed) < est["lo"] + 2 and max(landed) > est["hi"] - 2             # and the range is not wider than the blows really spread


def test_the_estimate_counts_dodge_armour_bracing_and_a_vulnerable_foe_and_changes_nothing(content):
    cfg = content.config["combat"]
    me = fighter("me", "party", attack=12.0, speed=6.0)
    plain = fighter("a", "foes", speed=6.0, armour=2.0)
    nimble = fighter("b", "foes", speed=6.0, armour=2.0, dodge=0.5)
    braced = fighter("c", "foes", speed=6.0, armour=2.0)
    braced.defending = True
    hurt = fighter("d", "foes", speed=6.0, armour=2.0, status={"vulnerable": {"turns": 2, "amount": 0.5}})
    base = strike_estimate(cfg, me, plain, me.attack, me.attack_type)
    assert strike_estimate(cfg, me, nimble, me.attack, me.attack_type)["hit"] == int(round(base["hit"] * 0.5)) or abs(strike_estimate(cfg, me, nimble, me.attack, me.attack_type)["hit"] - base["hit"] / 2) <= 1
    assert strike_estimate(cfg, me, braced, me.attack, me.attack_type)["hi"] < base["hi"]
    assert strike_estimate(cfg, me, hurt, me.attack, me.attack_type)["hi"] > base["hi"]
    heavy = fighter("e", "foes", speed=6.0, armour=8.0)
    assert strike_estimate(cfg, me, heavy, me.attack, me.attack_type)["hi"] < base["hi"]   # armour takes its share off
    before = (me.hp, me.mp, dict(me.status), plain.hp, dict(plain.status), random.getstate())
    for _ in range(3):
        assert strike_estimate(cfg, me, plain, me.attack, me.attack_type) == base
    assert (me.hp, me.mp, dict(me.status), plain.hp, dict(plain.status), random.getstate()) == before   # nothing drawn, nothing changed


def test_an_ability_view_says_what_it_would_do_and_why_it_cannot_be_used(content):
    cfg = content.config["combat"]
    damage = next(a for a, s in sorted(content.abilities.items()) if s["kind"] == "damage" and s["target"] == "one_enemy" and s["mp"] > 0)
    heal = next(a for a, s in sorted(content.abilities.items()) if s["kind"] == "heal" and s["target"] in ("one_ally", "self"))
    me = fighter("me", "party", attack=9.0, speed=6.0, stats={"intellect": 20.0, "wisdom": 20.0, "strength": 20.0, "agility": 20.0, "spirit": 20.0}, abilities=[damage, heal])
    me.mp = me.mp_max = 50.0
    foes = [fighter("x", "foes", armour=1.0), fighter("y", "foes", armour=6.0)]
    foes[1].hp = 0.0   # a fallen foe is not offered
    views = {v["id"]: v for v in ability_views(content.abilities, me, [me], foes, cfg)}
    spec = content.abilities[damage]
    assert views[damage]["usable"] and "reason" not in views[damage]
    est = views[damage]["estimate"]
    assert set(est) == {"x"} and est["x"]["hit"] > 0 and est["x"]["lo"] <= est["x"]["hi"]
    assert views[heal]["heal"] >= 0 and "estimate" not in views[heal]
    me.mp = 0.0
    dry = {v["id"]: v for v in ability_views(content.abilities, me, [me], foes, cfg)}
    assert not dry[damage]["usable"] and f"{spec['mp']:g} mana" in dry[damage]["reason"] and "You have 0" in dry[damage]["reason"]
    me.mp = 50.0
    me.status["silence"] = {"turns": 2, "amount": 0.0}
    mute = {v["id"]: v for v in ability_views(content.abilities, me, [me], foes, cfg)}
    assert not mute[damage]["usable"] and "Silenced" in mute[damage]["reason"]
    old = {v["id"]: v for v in ability_views(content.abilities, me, [me], foes)}   # without the config: the old shape, nothing added
    assert "reason" not in old[damage] and "estimate" not in old[damage]


# --- the turn view and the events, through a seat ---------------------------------------------------------------------------------------

def _seated(content, seed, live_extra=None):
    world = build_world(content, "turn-view")
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = PLAYER
    seat = Seat(patience=5.0)
    world.settings["seats"] = {PLAYER: seat}
    room = SimpleNamespace(hp=14.0, attack=2.0, armour=1.0, speed=3.0, loot={"bone": 2.0})
    foes = [combatant_of_monster(room, f"m{i}", f"Spider {i}", level=2) for i in range(2)]
    damage = next(a for a, s in sorted(content.abilities.items()) if s["kind"] == "damage" and s["target"] == "one_enemy")
    me = fighter(person.id, "party", hp=60, attack=9, speed=9, abilities=[damage], stats={"intellect": 20.0, "strength": 20.0, "agility": 20.0, "wisdom": 20.0, "spirit": 20.0})
    me.mp = me.mp_max = 30.0
    party = [me]
    live = {"log": [], "round": 0, **(live_extra or {})}
    out = {}
    worker = threading.Thread(target=lambda: out.update(result=fight(content, random.Random(seed), party, foes, can_flee=True, live=live,
                              controllers=seated_controllers(world, party, foes, can_flee=True, live=live))), daemon=True)
    worker.start()
    return world, seat, person, worker, out, live, damage


def test_the_turn_view_carries_the_estimates_and_a_foes_numbers_stay_hidden(content, monkeypatch):
    world, seat, person, worker, out, live, damage = _seated(content, 3, {"kind": "room", "where": "Spider Hollows, room 3"})
    monkeypatch.setattr(session, "current", lambda: (world, content))
    monkeypatch.setitem(session._state, "world", world)
    monkeypatch.setitem(session._state, "characters", {PLAYER: person.id})
    for _ in range(300):
        if seat.waiting_for is not None and seat.view is not None:
            break
        worker.join(0.01)
    view = session.combat_view(PLAYER)
    assert view["waiting"] and view["kind"] == "turn"
    blow = view["estimates"]["blow"]
    assert set(blow) == {t["key"] for t in view["targets"]} and all(set(e) == {"hit", "lo", "hi", "crit"} for e in blow.values())
    assert all(0 < e["hit"] <= 100 and 1 <= e["lo"] <= e["hi"] for e in blow.values())
    ability = next(a for a in view["abilities"] if a["id"] == damage)
    assert ability["usable"] and set(ability["estimate"]) == set(blow) and all("lo" in e for e in ability["estimate"].values())
    assert not any("hp" in f or "max_hp" in f for f in view["fighters"] if f["side"] == "foes")   # the foe is still a word and a bar
    seat.act({"kind": "blow", "target": view["targets"][0]["key"]})
    while worker.is_alive():
        worker.join(0.01)
        if seat.waiting_for is not None and seat.view is not None:
            seat.act({"kind": "retreat"})
    assert out["result"].winner in ("party", "fled")


def test_the_lineup_carries_what_announced_the_fight_and_the_end_carries_the_loot(content, monkeypatch):
    scene = ["Tess meets a bog thing on the road.", "It looks far beyond you."]
    world, seat, person, worker, out, live, damage = _seated(content, 4, {"kind": "wild", "scene": scene})
    monkeypatch.setattr(session, "current", lambda: (world, content))
    monkeypatch.setitem(session._state, "world", world)
    monkeypatch.setitem(session._state, "characters", {PLAYER: person.id})
    while worker.is_alive():
        worker.join(0.01)
        if seat.waiting_for is not None and seat.view is not None:
            seat.act({"kind": "blow", "target": seat.view["targets"][0]["key"]})
    page = session.combat_view(PLAYER, since=-1)
    first, last = page["events"][0], page["events"][-1]
    assert first["type"] == "lineup" and first["kind"] == "wild" and first["scene"] == scene   # the page can show them before the first turn
    assert last["type"] == "end" and last["winner"] == "party" and last["loot"].get("bone", 0) >= 2.0
    raw_first = live["events"][0]
    assert raw_first["scene"] == scene and live["events"][-1]["loot"] == last["loot"]
    # a fight the caller says nothing about has none of it
    plain = {"log": [], "round": 0}
    fight(content, random.Random(1), [fighter("a", "party")], [fighter("b", "foes", hp=5)], live=plain)
    assert not {"scene", "kind", "where"} & set(plain["events"][0]) and "loot" not in plain["events"][-1]
