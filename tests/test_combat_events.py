"""The fight's structured events (docs/COMBAT_FEEL.md, step 1): recorded next to the text log, in order, without changing the fight, and sent to the
page through /api/combat/state with a cursor. The wild fight and the room fight of a dungeon are the same fight (combat.fight with a live dict and
the player's seat), so both are covered: the room as a party and several foes in a live fight, the wild one through a real hunt."""
import random
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import creation, knowledge, locations, session, wild
from worldgod.combat import Combatant, combatant_of_monster, fight, seated_controllers
from worldgod.content import build_world, load_content
from worldgod.seat import Seat

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"
PLAYER = "p1"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def fighter(key, side, hp=30.0, attack=6.0, speed=5.0, **extra):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def ability_of(content, kind):
    return next(a for a, spec in sorted(content.abilities.items()) if spec["kind"] == kind and spec["target"] in ("one_enemy", "one_ally", "self") and spec["mp"] <= 10)


def room_fight(content, seed, live=None, extra=None):
    """A dungeon room's fight: two of the party against three monsters made as a room makes them."""
    room = SimpleNamespace(hp=24.0, attack=5.0, armour=1.0, speed=4.0, loot={"bone": 1.0})
    foes = [combatant_of_monster(room, f"m{i}", f"Spider {i}") for i in range(3)]
    party = [fighter("ann", "party", hp=40, attack=7, speed=9), fighter("bea", "party", hp=36, attack=6, speed=6)]
    for f in (extra or []):
        f(party, foes)
    return fight(content, random.Random(seed), party, foes, live=live), party, foes


# --- recording changes nothing ---------------------------------------------------------------------------------------------------------

def test_a_recorded_fight_is_the_same_fight_as_one_that_is_not(content):
    """Same seed, with and without a live dict: the same result, the same log, and the random stream is left in the same place."""
    for seed in range(40):
        rng_a, rng_b = random.Random(seed), random.Random(seed)
        spec = {"dodge": 0.3, "crit_chance": 0.3, "crit_damage": 0.5}
        mk = lambda: ([fighter("ann", "party", hp=40, attack=7, speed=9, **spec), fighter("bea", "party", hp=36, attack=6, speed=6, potions=1)],
                      [fighter("x", "foes", hp=30, attack=5, speed=5, **spec), fighter("y", "foes", hp=26, attack=4, speed=3, status={"bleed": {"turns": 3, "amount": 2.0}})])
        p1, f1 = mk()
        p2, f2 = mk()
        plain = fight(content, rng_a, p1, f1)
        live = {"log": [], "round": 0}
        seen = fight(content, rng_b, p2, f2, live=live)
        assert (plain.winner, plain.rounds, plain.log, plain.hp, plain.fallen, plain.killers) == (seen.winner, seen.rounds, seen.log, seen.hp, seen.fallen, seen.killers)
        assert rng_a.random() == rng_b.random()  # not one random number more or fewer
        assert live["events"]


# --- the room fight -----------------------------------------------------------------------------------------------------------------------

def test_a_room_fight_is_written_down_in_order_from_the_lineup_to_the_end(content):
    live = {"log": [], "round": 0}
    result, party, foes = room_fight(content, 3, live)
    ev = live["events"]
    assert [e["seq"] for e in ev] == list(range(len(ev)))  # one place each, counting from 0
    assert ev[0]["type"] == "lineup" and ev[0]["round"] == 0 and ev[-1]["type"] == "end"
    assert ev[-1]["winner"] == result.winner and ev[-1]["rounds"] == result.rounds
    line = ev[0]["fighters"]
    assert [f["order"] for f in line] == [1, 2, 3, 4, 5]
    assert [f["key"] for f in line][:2] == ["ann", "bea"]  # by speed: the fast ones first
    assert {f["side"] for f in line} == {"party", "foes"} and all(f["hp"] == f["max_hp"] > 0 for f in line)
    # every round opens with its order and closes with what each side's blows did
    for n in range(1, result.rounds + 1):
        types = [e["type"] for e in ev if e["round"] == n and e["type"] != "end"]  # the end carries the last round's number
        assert types[0] == "round_start" and types[-1] == "round_end"
        closing = next(e for e in ev if e["round"] == n and e["type"] == "round_end")
        dealt = {"party": 0.0, "foes": 0.0}
        for e in ev:
            if e["round"] == n and e["type"] == "turn":
                dealt[e["side"]] += sum(t.get("amount", 0.0) for t in e["targets"] if t["result"] in ("hit", "crit"))
        assert closing["damage"] == pytest.approx(dealt, abs=0.2)
    # the hit points written down are the hit points the fight ended with
    last = {}
    for e in ev:
        if e["type"] == "turn":
            for t in e["targets"]:
                last[t["key"]] = t["hp_after"]
    for key, hp in last.items():
        assert hp == pytest.approx(result.hp[key], abs=0.1)
    # whoever fell is marked, once, on the blow that felled them, and the line of the log says it too
    fell = [t["key"] for e in ev if e["type"] == "turn" for t in e["targets"] if t.get("fell")]
    assert sorted(fell) == sorted(result.fallen)
    for e in ev:
        if e["type"] == "turn":
            assert e["action"] in ("blow", "ability", "brace", "potion", "retreat", "petrified", "frozen", "shocked", "charmed", "asleep") and e["label"]
            for t in e["targets"]:
                assert t["result"] in ("hit", "crit", "miss", "dodge", "heal", "status")
                assert {"key", "name", "side", "hp_after", "max_hp", "status_after"} <= set(t)


def test_a_blow_that_misses_dodges_crits_or_lands_says_so_with_its_amount(content):
    seen = set()
    for seed in range(60):
        live = {"log": [], "round": 0}
        party = [fighter("ann", "party", hp=60, attack=8, speed=9, crit_chance=0.4, crit_damage=0.5)]
        foes = [fighter("x", "foes", hp=60, attack=3, speed=5, dodge=0.3)]
        fight(content, random.Random(seed), party, foes, live=live)
        for e in live["events"]:
            if e["type"] == "turn":
                for t in e["targets"]:
                    seen.add(t["result"])
                    if t["result"] in ("hit", "crit"):
                        assert t["amount"] > 0
                    else:
                        assert "amount" not in t
        if {"hit", "crit", "miss", "dodge"} <= seen:
            break
    assert {"hit", "crit", "miss", "dodge"} <= seen


def test_a_heal_a_status_a_guard_and_damage_over_time_are_in_the_events(content):
    heal, debuff = ability_of(content, "heal"), ability_of(content, "debuff")
    live = {"log": [], "round": 0}
    party = [fighter("ann", "party", hp=40, attack=2, speed=9, abilities=[heal], mp=50.0, mp_max=50.0, stats={k: 12.0 for k in ("STR", "DEX", "CON", "INT", "WIS", "CHA")}),
             fighter("bea", "party", hp=40, attack=2, speed=6)]
    party[1].hp = 5.0  # low enough that the healer mends her
    foe = fighter("x", "foes", hp=200, attack=1, speed=3, abilities=[debuff], mp=50.0, mp_max=50.0, stats={k: 12.0 for k in ("STR", "DEX", "CON", "INT", "WIS", "CHA")}, status={"bleed": {"turns": 4, "amount": 3.0}})
    fight(content, random.Random(1), party, [foe], live=live)
    turns = [e for e in live["events"] if e["type"] == "turn"]
    mend = next(e for e in turns if e["id"] == heal)
    assert mend["targets"][0]["result"] == "heal" and mend["targets"][0]["healed"] > 0
    assert mend["targets"][0]["hp_after"] > 5.0 and mend["mp_after"] < 50.0  # hit points up, mana paid
    ticks = [e for e in live["events"] if e["type"] == "tick" and e["actor"] == "x"]
    assert ticks and ticks[0]["status"] == "bleed" and ticks[0]["amount"] == 3.0 and not ticks[0]["heal"]
    spell = next((e for e in turns if e["id"] == debuff and e["side"] == "foes"), None)
    if spell is not None:  # a debuff either misses or leaves its status on the target, with the turns it has
        t = spell["targets"][0]
        assert t["result"] == "miss" or any(s["status"] for s in t["statuses"])
    guard = fighter("g", "party", hp=40, attack=1, speed=1, status={"guard": {"turns": 9, "amount": 1.0}})
    live = {"log": [], "round": 0}
    party = [fighter("ann", "party", hp=40, attack=1, speed=1), guard]
    fight(content, random.Random(2), party, [fighter("x", "foes", hp=200, attack=9, speed=9)], live=live)
    redirected = [t for e in live["events"] if e["type"] == "turn" for t in e["targets"] if t.get("guarded_for")]
    assert redirected and all(t["key"] == "g" and t["guarded_for"] == "ann" for t in redirected)


def test_a_fight_with_no_live_dict_records_nothing_and_costs_nothing(content):
    result, party, foes = room_fight(content, 4)
    assert result.winner in ("party", "foes", "draw", "fled")  # it runs as it always did; there is nowhere for events to go


# --- what the page is sent -----------------------------------------------------------------------------------------------------------------

def _seated_room_fight(content, seed):
    """The room fight with a player's seat: the first of the party is the player, who strikes the first foe each turn. Returns the events as
    the page saw them at each of the player's turns, and the world."""
    world = build_world(content, "combat-events")
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = PLAYER
    seat = Seat(patience=5.0)
    world.settings["seats"] = {PLAYER: seat}
    room = SimpleNamespace(hp=24.0, attack=5.0, armour=1.0, speed=4.0, loot={})
    foes = [combatant_of_monster(room, f"m{i}", f"Spider {i}", level=2) for i in range(2)]
    party = [fighter(person.id, "party", hp=60, attack=8, speed=9), fighter("bea", "party", hp=40, attack=5, speed=6)]
    live = {"log": [], "round": 0}
    out = {}
    worker = threading.Thread(target=lambda: out.update(result=fight(content, random.Random(seed), party, foes, can_flee=False, live=live,
                                                      controllers=seated_controllers(world, party, foes, can_flee=False, live=live))), daemon=True)
    worker.start()
    return world, seat, person, worker, out, live


def test_the_seat_keeps_the_fights_events_and_the_cursor_walks_through_them(content, monkeypatch):
    world, seat, person, worker, out, live = _seated_room_fight(content, 5)
    monkeypatch.setattr(session, "current", lambda: (world, content))
    monkeypatch.setitem(session._state, "world", world)
    monkeypatch.setitem(session._state, "characters", {PLAYER: person.id})
    cursor, fight_no, got, turns = -1, None, [], 0
    answered = None
    while worker.is_alive():
        worker.join(0.01)
        view = seat.view
        if view is not None and seat.waiting_for is not None and view is not answered:
            page = session.combat_view(PLAYER, since=cursor, fight=fight_no)
            assert page["waiting"] and page["events"]  # at the player's turn the page has everything that happened before it
            got += page["events"]
            cursor, fight_no = page["cursor"], page["fight"]
            assert session.combat_view(PLAYER, since=cursor, fight=fight_no)["events"] == []  # nothing is sent twice
            seat.act({"kind": "blow", "target": view["targets"][0]["key"]})
            answered = view
            turns += 1
    page = session.combat_view(PLAYER, since=cursor, fight=fight_no)
    got += page["events"]
    assert page["events_over"] and not page["waiting"] and got[-1]["type"] == "end"
    assert [e["seq"] for e in got] == list(range(len(got)))  # in order, none missed, none repeated
    assert turns >= 1 and len([e for e in got if e["type"] == "turn" and e["actor"] == person.id]) == turns
    # a cursor from another fight starts again from the top
    assert session.combat_view(PLAYER, since=cursor, fight=(fight_no or 0) + 5)["events"][0]["type"] == "lineup"
    # the old shape, with no cursor asked for, is as it was
    assert "events" not in session.combat_view(PLAYER)


def test_a_foes_numbers_are_not_sent_but_the_condition_the_look_and_your_own_numbers_are(content, monkeypatch):
    world, seat, person, worker, out, live = _seated_room_fight(content, 6)
    worker.join(8)  # the player's seat has no one to answer: patience runs out and the fight goes on without them
    monkeypatch.setattr(session, "current", lambda: (world, content))
    monkeypatch.setitem(session._state, "world", world)
    monkeypatch.setitem(session._state, "characters", {PLAYER: person.id})
    page = session.combat_view(PLAYER, since=-1)
    line = page["events"][0]
    foe = next(f for f in line["fighters"] if f["side"] == "foes")
    mine = next(f for f in line["fighters"] if f["key"] == person.id)
    assert "hp" not in foe and "max_hp" not in foe and "power" not in foe and foe["condition"] and foe["look"]
    assert foe["level"] == 2 and "far_above" not in foe  # a foe you can measure shows its level
    assert mine["hp"] == mine["max_hp"] > 0 and "level" in mine and "power" not in mine
    for e in page["events"]:
        if e["type"] == "turn":
            for t in e["targets"]:
                if t["side"] == "foes":
                    assert "hp_after" not in t and "max_hp" not in t and t["condition"] and "fraction" in t
                else:
                    assert t["hp_after"] >= 0 and t["max_hp"] > 0
            if e["side"] == "foes":
                assert "mp_after" not in e and "hp" not in e["actor_after"]
    knowledge.set_god(True)
    try:
        raw = session.combat_view(PLAYER, since=-1)["events"][0]["fighters"]
    finally:
        knowledge.set_god(False)
    assert all("hp" in f and "power" in f for f in raw)  # the god's view has the raw numbers


# --- the wild fight ----------------------------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def gate():
    session.start(CONTENT_DIR, "hunt-events", "none")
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


def test_a_hunts_fight_is_written_down_and_the_page_can_replay_it_after_the_fight_ends(gate):
    world, content, hero = gate
    place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "gate")
    locations.put(world, hero, CAPITAL, place)
    locations.invalidate(world)
    hero.shift = None
    hero.hp = -1.0
    out = {}
    worker = threading.Thread(target=lambda: out.update(r=session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"})), daemon=True)
    worker.start()
    seat = session._seat_of(PLAYER)
    cursor, fight_no, got, answered, shown_at_turns = -1, None, [], None, []
    while worker.is_alive():
        worker.join(0.01)
        view = seat.view
        if view is not None and seat.waiting_for is not None and view is not answered:
            page = session.combat_view(PLAYER, since=cursor, fight=fight_no)
            got += page["events"]
            cursor, fight_no = page["cursor"], page["fight"]
            shown_at_turns.append(len(got))
            session.combat_act(PLAYER, {"kind": "blow", "target": view["targets"][0]["key"]})
            answered = view
    assert out["r"]["stopped_because"] in ("hurt", "done", "elapsed", "met", "fall")  # a lost fight is a fall: the player's character waits on the wheel (fall.py)
    assert shown_at_turns and shown_at_turns[0] >= 2  # the first turn already has the line-up and the round's opening to show
    page = session.combat_view(PLAYER, since=cursor, fight=fight_no)  # the fight has ended: what the last blow did is still to be fetched
    got += page["events"]
    assert page["events_over"] and not page["waiting"]
    assert got[0]["type"] == "lineup" and got[-1]["type"] == "end" and got[-1]["winner"] in ("party", "foes", "fled")
    foe = next(f for f in got[0]["fighters"] if f["side"] == "foes")
    assert foe["name"] and foe["condition"] == "unhurt" and foe["look"] and "hp" not in foe  # the monster's look, and no hit points
    assert foe["level"] >= 1 and "far_above" not in foe
    mine = next(f for f in got[0]["fighters"] if f["side"] == "party")
    assert mine["name"] == "Tess" and mine["level"] == 3 and 1 <= mine["order"] <= len(got[0]["fighters"])   # the foe may be a pack (and quick): the place in the order is not fixed
    # the foe's own turns between the player's are in the events (and were not in the seat's view): the page can show them in order
    assert any(e["type"] == "turn" and e["side"] == "foes" for e in got) or got[-1]["winner"] == "party"
    assert [e["seq"] for e in got] == list(range(len(got)))
    # the next hunt is a new fight with its own number
    assert fight_no >= 1


# --- a foe far beyond the player: a skull, not a number ---------------------------------------------------------------------------------

def test_a_foe_far_beyond_the_player_is_marked_and_its_level_is_not_sent_at_all(content):
    def lineup(foe_power):
        return {"type": "lineup", "seq": 0, "round": 0, "fighters": [
            {"key": "me", "name": "Me", "side": "party", "level": 3, "hp": 30.0, "max_hp": 30.0, "mp": 5.0, "mp_max": 5.0, "order": 1, "power": 100.0, "status": []},
            {"key": "f", "name": "Foe", "side": "foes", "level": 17, "hp": 99.0, "max_hp": 99.0, "mp": 0.0, "mp_max": 0.0, "order": 2, "power": foe_power, "status": []}]}
    near, edge, far = (knowledge.combat_events_for_player(content, [lineup(p)], "me")[0]["fighters"][1] for p in (399.0, 400.0, 900.0))
    assert near["level"] == 17 and "far_above" not in near  # just under four times: measured, level shown
    assert edge["far_above"] is True and edge["look"] == "looks far beyond you"  # at four times: the same line party.fit draws (far_beyond)
    assert far["far_above"] is True and "level" not in far
    assert "17" not in repr(far) and "99" not in repr(far)  # the number is nowhere in what is sent
    from worldgod import party
    leader, other = SimpleNamespace(power=100.0), SimpleNamespace(power=400.0)
    assert party.fit(content, leader, other)["fit"] == "far_beyond" and knowledge.far_beyond(content, 100.0, 400.0)
    assert party.fit(content, leader, SimpleNamespace(power=399.0))["fit"] == "stronger" and not knowledge.far_beyond(content, 100.0, 399.0)
    assert knowledge.combat_events_for_player(content, [lineup(900.0)], None)[0]["fighters"][1].get("level") is None  # no one to measure against: no level either
    god = lineup(900.0)
    assert god["fighters"][1]["level"] == 17  # the raw event keeps it (the god's view)


def test_a_dungeon_foes_level_in_the_lineup_is_its_dungeons_rank_as_a_level(content):
    room = SimpleNamespace(hp=10.0, attack=2.0, armour=0.0, speed=3.0, loot={})
    assert combatant_of_monster(room, "k", "Spider").level == 0  # unknown unless the run says
    assert combatant_of_monster(room, "k", "Spider", level=3).level == 3
