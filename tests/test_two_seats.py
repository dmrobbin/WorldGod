"""Multiplayer (docs/GAME_PLAN.md, Multiplayer design): the world runs to the earliest moment any seated player has to decide, everyone else's
activity carries on, a seat with nothing to do holds the world still, and a replay of both players' skips and instants is identical."""
import copy

from test_instant import CONTENT_DIR, SEED
from worldgod import inputlog, locations, money, session


def _two():
    """Two players in one world at 09:00, in adventure mode. A is at a smithy with a shift to take; B is in a town square with an inn to walk to."""
    session.start(CONTENT_DIR, SEED, "none")
    session._state["characters"].clear()
    world, content = session.current()
    world.cycle = 90
    a = world.npcs[session.create_character("p1", {"name": "Ada", "classes": ["swordsman"]})["id"]]
    b = world.npcs[session.create_character("p2", {"name": "Bryn", "classes": ["swordsman"]})["id"]]
    smith = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id)
                 if n.workplace and world.places[n.workplace].kind == "smithy" and not n.controlled_by and n.home)
    town = next(s for s in sorted(world.sites.values(), key=lambda s: s.id) if s.kind == "settlement" and s.size == "town"
                and any(world.places[p].kind == "inn" for p in s.places))
    for person in (a, b):
        world.coin_minted += 20.0 - person.wealth
        person.wealth = 20.0
    locations.settle(world, content)
    locations.put(world, a, smith.home, smith.workplace)
    square = next(p for p in town.places if world.places[p].kind == "square")
    inn = next(p for p in town.places if world.places[p].kind == "inn")
    locations.put(world, b, town.id, square)
    locations.note_met(world)  # they have met whoever is there already: arriving is not news
    session.set_mode("adventure")
    return world, content, a, b, smith, square, inn


def _walk(place):
    return {"move": {"type": "place", "id": place}}


def test_the_world_stops_at_the_earliest_end_and_the_others_carry_on():
    world, content, a, b, smith, square, inn = _two()
    shift = content.config["location"]["work"]["shift_beats"]
    walk = content.config["location"]["travel"]["walk_beats"]["town"]

    # Ada chooses her shift, but Bryn has nothing under way: the world holds still and says who it waits for
    held = session.skip("p1", choose={"action": "work", "target": smith.id})
    assert held["stopped_because"] == "waiting" and held["beats"] == 0 and world.cycle == 90
    assert held["detail"] == "waiting for Bryn to choose" and held["waiting_for"] == [{"player": "p2", "name": "Bryn"}]
    assert held["seats"]["p2"]["stopped_because"] == "running" or held["seats"]["p1"]["stopped_because"] == "waiting"

    # Bryn walks to the inn, a 12 minute walk: the world runs until it ends, and the shift has begun and carries on
    first = session.skip("p2", choose=_walk(inn))
    assert first["stopped_because"] == "done" and b.place == inn and walk <= first["beats"] <= walk + 1
    assert a.shift is not None and a.shift["until"] == 91 + shift and first["seats"]["p1"]["stopped_because"] == "running"
    ends_at = a.shift["until"]

    # Bryn chooses again, and again: still the shift is running, and it was not disturbed
    second = session.skip("p2", choose=_walk(square))
    assert second["stopped_because"] == "done" and b.place == square and a.shift is not None and a.shift["until"] == ends_at

    # Bryn waits a long time: the world stops when Ada's shift ends, on time, and Ada is paid
    before = a.wealth
    third = session.skip("p2", until={"beats": 300})
    while third["stopped_because"] == "met":  # a stranger in the square stops the world for Bryn now and then: he waits on
        assert world.cycle < ends_at and a.shift is not None
        third = session.skip("p2", until={"beats": 300})
    assert world.cycle == ends_at and a.shift is None and a.wealth > before
    assert third["seats"]["p1"]["stopped_because"] == "done" and third["stopped_because"] == "waiting" and third["waiting_for"][0]["name"] == "Ada"
    assert third["detail"] == "waiting for Ada to choose"

    # now Ada has nothing under way, and holds the world still for Bryn's next wait
    blocked = session.skip("p2", until={"beats": 5})
    assert blocked["stopped_because"] == "waiting" and blocked["detail"] == "waiting for Ada to choose" and blocked["beats"] == 0 and world.cycle == ends_at
    done = session.skip("p1", until={"beats": 5})  # Ada waits too, once Bryn has chosen to
    assert done["stopped_because"] == "waiting"  # Bryn is idle: it is his turn
    assert world.cycle == ends_at


def test_one_seat_behaves_as_before():
    world, content, a, b, smith, square, inn = _two()
    session.leave_seat("p2")  # Bryn is not at the table: the world waits only for Ada
    done = session.skip("p1", choose={"action": "work", "target": smith.id})
    assert done["stopped_because"] == "done" and set(done["seats"]) == {"p1"} and done["waiting_for"] == [] and a.shift is None


def test_a_replay_of_both_players_skips_and_instants_is_identical():
    world, content, a, b, smith, square, inn = _two()
    piece = next(g for g in world.gear.values() if g.owner == a.id and g.category == "martial_weapon")
    world.coin_minted += 200.0
    a.wealth += 200.0
    session.interact("p1", "commission_enhance", smith.id, {"piece": piece.id})   # an instant for Ada
    session.skip("p1", choose={"action": "work", "target": smith.id})              # held: Bryn is idle
    session.skip("p2", choose=_walk(inn))                                          # Bryn walks; the shift starts
    session.skip("p2", choose=_walk(square))
    session.skip("p2", until={"hour": 14})                                         # Bryn waits for the afternoon: the world stops when Ada's shift ends
    # an enchanter now works a player's commission by itself, so the piece can be ready while Ada is still on her shift (she is busy then)
    session.interact("p1", "collect_gear", piece.id) if piece.ready and not a.shift else None
    session.skip("p1", until={"beats": 10})                                        # (blocked or not, it must replay the same)

    def state(w):
        return {"events": [(e.cycle, e.kind, e.text) for e in w.events], "cycle": w.cycle, "coin": round(money.total_coin(w), 6),
                "people": {n.id: (round(n.wealth, 6), n.place, bool(n.shift), n.asleep_until) for n in w.npcs.values() if n.controlled_by},
                "gear": sorted((g.id, g.enhancement, g.custody, g.ready) for g in w.gear.values() if g.owner in (a.id, b.id))}
    ran = state(world)
    input_log, instant_log = copy.deepcopy(world.input_log), copy.deepcopy(world.instant_log)
    assert len(instant_log) >= 1 and {p for beat in input_log.values() for p in beat} == {"p1", "p2"}  # both players' own beats are in the log

    world2, content2, a2, b2, smith2, square2, inn2 = _two()
    world2.coin_minted += 200.0
    a2.wealth += 200.0
    inputlog.replay(world2, content2, input_log, instant_log, until=ran["cycle"])
    assert state(world2) == ran
    assert (world2.input_log, world2.instant_log) == (input_log, instant_log)
