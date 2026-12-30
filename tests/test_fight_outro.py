"""The conclusion of a fight (combat.outro_of, combat.set_rewards, /api/combat/state's `outro`): the numbers are worked out on the server from the fight's own
event tape, so the tests check them against other things the tape and the result say, not against a second copy of the same sum."""
import copy
import random
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import combat, creation, dungeon_ops, expedition, knowledge, locations, session
from worldgod.character import initialise, levels_after, xp_to_reach
from worldgod.combat import Combatant, combatant_of_monster, fight, outro_of
from worldgod.content import build_world, load_content
from worldgod.model import Room

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"
PLAYER = "p1"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def fighter(key, side, hp=30.0, attack=6.0, speed=5.0, **extra):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def heal_ability(content):
    return next(a for a, spec in sorted(content.abilities.items()) if spec["kind"] == "heal" and spec["target"] in ("one_ally", "self") and spec["mp"] <= 10)


def a_fight(content, seed, healer=False):
    """Two of a party (one a healer, if asked) against three foes, one of them bleeding, with dodges and crits so every kind of result turns up."""
    stats = {k: 12.0 for k in ("STR", "DEX", "CON", "INT", "WIS", "CHA")}
    spec = {"dodge": 0.15, "crit_chance": 0.2, "crit_damage": 0.5}
    party = [fighter("ann", "party", hp=40, attack=7, speed=9, **spec, **({"abilities": [heal_ability(content)], "mp": 40.0, "mp_max": 40.0, "stats": stats} if healer else {})),
             fighter("bea", "party", hp=36, attack=6, speed=6, potions=1, **spec)]
    foes = [fighter("x", "foes", hp=30, attack=5, speed=5, **spec), fighter("y", "foes", hp=26, attack=4, speed=3, status={"bleed": {"turns": 3, "amount": 2.0}}),
            fighter("z", "foes", hp=22, attack=7, speed=4, loot={"bone": 1.0}, status={"burn": {"turns": 2, "amount": 1.5}})]
    start = {f.key: f.hp for f in party}
    live = {"log": [], "round": 0}
    result = fight(content, random.Random(seed), party, foes, live=live)
    return live["events"], result, start


# --- the numbers, against the tape and the result -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("healer", [False, True])
def test_damage_dealt_and_taken_match_what_the_tape_and_the_result_say(content, healer):
    checked = 0
    for seed in range(60):
        events, result, start = a_fight(content, seed, healer)
        o = outro_of(content, events, "ann")
        rounds_dealt = sum(e["damage"]["party"] for e in events if e["type"] == "round_end")
        rounds_taken = sum(e["damage"]["foes"] for e in events if e["type"] == "round_end")
        ticks_on_party = sum(e["amount"] for e in events if e["type"] == "tick" and e["side"] == "party" and not e["heal"])
        slack = 0.1 * max(1, o["rounds"])  # the tape rounds every round's total to a tenth
        assert sum(r["dealt"] for r in o["fighters"]) == pytest.approx(rounds_dealt, abs=slack)  # what each round said the party's blows did
        assert sum(r["taken"] for r in o["fighters"]) == pytest.approx(rounds_taken + ticks_on_party, abs=slack)  # what the foes' blows did, and the burning and bleeding
        received = {k: sum(t.get("healed", 0.0) for e in events if e["type"] == "turn" for t in e["targets"] if t["key"] == k) for k in start}
        for r in o["fighters"]:
            if result.hp[r["key"]] > 0:  # one who stood to the end: the hit points they began with, less what they took, plus what they were given, are what the fight left them
                assert start[r["key"]] - r["taken"] + received[r["key"]] == pytest.approx(result.hp[r["key"]], abs=0.1 * (1 + len(events)))
                checked += 1
            else:
                assert r["fell"]
        assert o["rounds"] == result.rounds and o["result"] == {"party": "victory", "foes": "defeat", "fled": "fled"}.get(result.winner, "draw")
        foes_down = [k for k in result.fallen if k in ("x", "y", "z")]
        assert sum(len(r["finished"]) for r in o["fighters"]) <= len(foes_down)  # a foe that fell to burning or bleeding is nobody's kill
        if result.winner == "party":
            assert {i["id"]: i["qty"] for i in o["items"]} == {k: pytest.approx(v, abs=0.01) for k, v in result.loot.items() if v > 1e-9}  # what the foes left, as the fight itself says
    assert checked > 20


def test_healing_done_is_what_an_action_restored_to_anyone(content):
    seen = 0
    for seed in range(60):
        events, result, start = a_fight(content, seed, healer=True)
        o = outro_of(content, events, "ann")
        by_actor = {}
        for e in events:
            if e["type"] == "turn":
                by_actor[e["actor"]] = by_actor.get(e["actor"], 0.0) + sum(t.get("healed", 0.0) for t in e["targets"])
        for r in o["fighters"]:
            assert r["healed"] == pytest.approx(by_actor.get(r["key"], 0.0), abs=0.05)
        seen += o["fighters"][0]["healed"] > 0 or o["fighters"][1]["healed"] > 0
    assert seen  # the healer mended someone in some of the fights
    assert not any(o_["healed"] for o_ in outro_of(content, a_fight(content, 0, healer=False)[0], "ann")["fighters"] if o_["key"] == "ann")  # and a fighter with no heal heals nobody


def test_a_blow_dealt_by_each_fighter_is_what_its_own_turns_landed(content):
    for seed in range(30):
        events, result, start = a_fight(content, seed)
        o = outro_of(content, events, "ann")
        for r in o["fighters"]:
            landed = sum(t["amount"] for e in events if e["type"] == "turn" and e["actor"] == r["key"] for t in e["targets"] if t["side"] == "foes" and t.get("amount"))
            assert r["dealt"] == pytest.approx(landed, abs=0.05)
        assert [r["key"] for r in o["fighters"]][0] == "ann"  # the player's own fighter is listed first


def test_no_conclusion_until_the_tape_has_its_end(content):
    events, result, start = a_fight(content, 1)
    assert outro_of(content, events[:-1], "ann") is None and outro_of(content, [], "ann") is None
    assert outro_of(content, events, "ann")["rounds"] == events[-1]["rounds"]


# --- what the fight paid ------------------------------------------------------------------------------------------------------------------

def test_a_defeat_with_nothing_paid_says_so_and_pending_clears_when_rewards_are_written(content):
    events, result, start = a_fight(content, 3)
    live = {"expects_rewards": True}
    assert outro_of(content, events, "ann", live)["pending"] is True   # the fight is over but the caller has not said what it paid
    person = SimpleNamespace(level=3, xp=xp_to_reach(3, content.config["character"]) if "character" in content.config else 0.0)
    combat.set_rewards(live, content, {"ann": person, "bea": person}, {"ann": 0.0, "bea": 0.0}, items={})
    o = outro_of(content, events, "ann", live)
    assert o["pending"] is False and o["xp"] == 0.0 and o["coin"] == 0.0 and o["items"] == [] and o["levels"] == []
    assert outro_of(content, events, "ann", {})["pending"] is False   # a fight whose caller never promised rewards is never waited on


def test_experience_that_reaches_the_next_level_lists_the_levels(content):
    cfg = content.config["character"] if "character" in content.config else None
    person = SimpleNamespace(level=3, xp=0.0)
    person.xp = xp_to_reach(3, cfg)
    need = xp_to_reach(4, cfg) - person.xp
    assert levels_after(person, content, need - 0.01) == []
    assert levels_after(person, content, need) == [4]
    assert levels_after(person, content, xp_to_reach(6, cfg) - person.xp)[:3] == [4, 5, 6]
    events, result, start = a_fight(content, 5)
    live = {"expects_rewards": True}
    combat.set_rewards(live, content, {"ann": person}, {"ann": need}, items={"ember_dust": 2.0}, coin={"ann": 4.6})
    o = outro_of(content, events, "ann", live)
    assert o["levels"] == [4] and o["xp"] == pytest.approx(need, abs=0.01) and o["coin"] == 4.6
    assert o["items"] == [{"id": "ember_dust", "label": o["items"][0]["label"], "qty": 2.0}] and o["items"][0]["label"]


# --- a dungeon room's fights, as the run settles them ------------------------------------------------------------------------------------

def party_of(world, content, size, level):
    by_region = {}
    for n in sorted(world.npcs.values(), key=lambda p: p.id):
        if content.classes[n.cls].get("caste") == "combat" and world.regions[n.region].owner in world.factions:
            by_region.setdefault(n.region, []).append(n)
    members = by_region[max(sorted(by_region), key=lambda r: len(by_region[r]))][:size]
    for m in members:
        initialise(m, content.classes[m.cls], world, content, level)
        m.rank = "F"
    return members


def run_and_capture(content, rooms, level, seed="outro-run"):
    world = build_world(content, seed)
    members = party_of(world, content, 4, level)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, seed, created=0)
    dungeon.rank = "F"
    dungeon.rooms = rooms
    party = expedition.form_party(world, content, [m.id for m in members])
    captured = []
    real = combat.set_rewards

    def spy(live, *args, **kwargs):
        real(live, *args, **kwargs)
        captured.append((copy.deepcopy(live["events"]), copy.deepcopy(live["rewards"])))
    combat.set_rewards = spy
    try:
        record = expedition.run(world, content, dungeon, party, random.Random(seed), cycle=1)
    finally:
        combat.set_rewards = real
    return world, members, record, captured


def test_a_rooms_fight_reports_its_experience_loot_and_the_levels_the_run_will_pay(content):
    weak = dict(kind="encounter", hp=5.0, attack=1.0, armour=0.0, speed=3.0)
    room = Room(label="skeleton", xp=10.0, loot={"iron": 1.0}, **weak)
    room.adds = [Room(label="skeleton", xp=6.0, loot={"iron": 0.5}, **weak), Room(label="ghoul", xp=4.0, loot={}, **weak)]
    world, members, record, captured = run_and_capture(content, [room], 20)
    assert len(captured) == 1
    events, rewards = captured[0]
    me = members[0]
    live = {"events": events, "rewards": rewards, "expects_rewards": True}
    o = outro_of(content, events, me.id, live)
    assert o["result"] == "victory" and o["xp"] == pytest.approx(5.0) and o["xp_when"] == "run_end"  # each of the four gets a quarter of what the three that fell paid
    assert o["xp"] * len(members) == pytest.approx(record["xp"])  # and the run's own total says the same
    assert o["items"] == [{"id": "iron", "label": o["items"][0]["label"], "qty": 1.5}]  # the loot is what the tape's end says the foes left
    assert o["levels"] == levels_after(me, content, o["xp"] + 0.0)  # the levels the experience reaches, on top of what the character has
    assert {r["key"] for r in o["fighters"]} == {m.id for m in members} and o["fighters"][0]["key"] == me.id
    assert sum(len(r["finished"]) for r in o["fighters"]) == 3  # all three kills belong to someone


def test_a_wiped_party_pays_nothing_and_a_boss_room_pays_gold_to_each(content):
    strong = dict(kind="encounter", hp=900.0, attack=60.0, armour=0.0, speed=9.0)
    world, members, record, captured = run_and_capture(content, [Room(label="ogre", xp=50.0, loot={"iron": 3.0}, **strong)], 1)
    assert record["outcome"] == "wiped"
    events, rewards = captured[-1]
    o = outro_of(content, events, members[0].id, {"events": events, "rewards": rewards, "expects_rewards": True})
    assert o["result"] == "defeat" and o["xp"] == 0.0 and o["coin"] == 0.0 and o["levels"] == []
    assert all(r["fell"] for r in o["fighters"])  # everyone on the side went down
    weak = dict(kind="boss", hp=5.0, attack=1.0, armour=0.0, speed=3.0)
    world, members, record, captured = run_and_capture(content, [Room(label="lich", xp=10.0, loot={}, coin=8.0, **weak)], 20)
    events, rewards = captured[-1]
    o = outro_of(content, events, members[0].id, {"events": events, "rewards": rewards, "expects_rewards": True})
    assert record["coin"] > 0 and o["coin"] == pytest.approx(8.0 / len(members), abs=0.01)   # the boss room's own coin: gold chests (T41) pay into the run's total through their own loot window, not the fight's outro


# --- through the page's own door ----------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def gate():
    session.start(CONTENT_DIR, "hunt-outro", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.set_mode("world")
    session.advance(110)
    session.create_character(PLAYER, {"name": "Tess", "classes": ["fighter"], "level": 3})
    session.set_mode("adventure")
    hero = world.npcs[session._state["characters"][PLAYER]]
    yield world, content, hero
    session._state["characters"].clear()
    session.set_mode("world")


def play_a_hunt(world, hero, content):
    place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "gate")
    locations.put(world, hero, CAPITAL, place)
    locations.invalidate(world)
    hero.shift = None
    hero.hp = -1.0
    out = {}
    worker = threading.Thread(target=lambda: out.update(r=session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"})), daemon=True)
    worker.start()
    seat = session._seat_of(PLAYER)
    cursor, fight_no, answered, seen_pending = -1, None, None, False
    while worker.is_alive():
        worker.join(0.01)
        view = seat.view
        if view is not None and seat.waiting_for is not None and view is not answered:
            page = session.combat_view(PLAYER, since=cursor, fight=fight_no)
            assert "outro" not in page  # nothing is concluded while the fight runs
            cursor, fight_no = page["cursor"], page["fight"]
            session.combat_act(PLAYER, {"kind": "blow", "target": view["targets"][0]["key"]})
            answered = view
        elif seat.events and seat.events[-1]["type"] == "end":
            page = session.combat_view(PLAYER, since=cursor, fight=fight_no)
            seen_pending = seen_pending or bool(page["outro"] and page["outro"]["pending"])
    return session.combat_view(PLAYER, since=cursor, fight=fight_no)


def test_a_hunts_state_carries_the_conclusion_with_what_the_hunt_paid(gate):
    world, content, hero = gate
    xp_before, level_before = hero.xp, hero.level
    page = play_a_hunt(world, hero, content)
    assert page["events_over"]
    o = page["outro"]
    assert o["pending"] is False and o["you"] == hero.id and o["fighters"][0]["key"] == hero.id and o["fighters"][0]["name"] == "Tess"
    assert o["result"] in ("victory", "defeat", "fled") and o["rounds"] >= 1
    pending = sum(x for pid, x, *_ in world.pending_xp if pid == hero.id)
    paid = hero.xp - xp_before + pending
    from worldgod.character import _cfg
    action_xp = _cfg(content)["xp_per_action"] * 2   # taking the action earned its own small experience, whatever the fight paid
    assert o["xp"] - 0.02 <= paid <= o["xp"] + action_xp  # the experience the page is told of is experience the character got
    assert paid >= o["xp"] > 0 or o["result"] != "victory"
    assert o["xp_when"] == "now" and o["coin"] == 0.0
    if o["result"] == "victory":
        assert o["xp"] > 0 and o["items"]  # a hunt's kill leaves drops
        assert sum(r["dealt"] for r in o["fighters"]) > 0
    else:
        assert o["xp"] == 0.0 and o["items"] == []
    assert hero.level - level_before == len(o["levels"])  # a level reached is a level listed
    assert all(set(r) >= {"key", "name", "dealt", "taken", "healed", "fell", "finished", "xp"} for r in o["fighters"])


def test_the_line_up_names_each_ones_rank_and_hides_the_rank_of_a_foe_far_beyond_you(content):
    events, result, start = a_fight(content, 2)
    lineup = copy.deepcopy(events[0])
    lineup["fighters"][0]["rank"] = "E"  # ann
    lineup["fighters"][2]["rank"] = "B"
    lineup["fighters"][3]["rank"] = "A"
    for f in lineup["fighters"]:
        f.setdefault("rank", "F")
    ann = next(f for f in lineup["fighters"] if f["key"] == "ann")
    ann["power"] = 1.0
    foes = [f for f in lineup["fighters"] if f["side"] == "foes"]
    foes[0]["power"] = 0.5
    foes[1]["power"] = 5000.0   # far beyond the player
    for f in foes[2:]:
        f["power"] = 0.5
    shown = knowledge.combat_events_for_player(content, [lineup], "ann")[0]["fighters"]
    by_key = {f["key"]: f for f in shown}
    assert by_key["ann"]["rank"] == "E"
    far = by_key[foes[1]["key"]]
    assert far["far_above"] and "rank" not in far and "level" not in far
    near = by_key[foes[0]["key"]]
    assert "far_above" not in near and near["rank"] == foes[0]["rank"]


def test_a_real_lineup_carries_the_ranks_of_both_sides(content):
    world = build_world(content, "ranks-lineup")
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["fighter"], "level": 3}, "p1-hero", "capital", player_id="p1")
    person.rank = "E"
    own = combat.combatant_of_person(world, person)
    assert own.rank == "E"
    from worldgod import wild
    rep = wild.representative(world, content, person, "near", random.Random("rank"), level=3)
    foes = wild.foes_of_rep(content, rep, "rep-test")
    assert all(f.rank == content.wild[rep["kind"]]["rating"] or f.rank in "FEDCBA" for f in foes) and all(f.rank for f in foes)
    live = {"log": [], "round": 0}
    fight(content, random.Random(1), [own], foes, live=live)
    ranks = {f["key"]: f["rank"] for f in live["events"][0]["fighters"]}
    assert ranks[person.id] == "E" and all(ranks[f.key] == f.rank for f in foes)
    room = SimpleNamespace(hp=10.0, attack=2.0, armour=0.0, speed=3.0, loot={})
    assert combatant_of_monster(room, "m", "Rat", rank="D").rank == "D" and combatant_of_monster(room, "m", "Rat").rank == ""
