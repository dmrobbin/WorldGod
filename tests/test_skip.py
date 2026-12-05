"""T3b of docs/TOWN_AND_TIME.md: a timed choice runs until it is over or something needs the character, and says why it stopped."""
import copy

import pytest

from test_instant import _piece, _start, _state_of
from worldgod import costs, inputlog, locations, playerview, session
from worldgod.model import Event


def _interrupt_at(monkeypatch, world, beat, make):
    """Wrap the beat so that, on the given beat, `make(world)` happens as part of it and returns any events it adds."""
    real = session.run_cycle

    def wrapped(w, content, intents=(), progress=None):
        events = real(w, content, intents, progress=progress)
        if w.cycle == beat:
            added = make(w) or []
            w.events.extend(added)
            events = list(events) + added
        return events

    monkeypatch.setattr(session, "run_cycle", wrapped)


def test_a_shift_runs_to_its_end_and_says_done():
    world, content, hero, smith = _start(coin=20.0)
    start = world.cycle
    done = session.skip("p1", choose={"action": "work", "target": smith.id})
    shift = content.config["location"]["work"]["shift_beats"]
    assert done["stopped_because"] == "done" and done["from_beat"] == start and done["to_beat"] == world.cycle == done["beats"] + start
    assert shift <= done["beats"] <= shift + 1 and hero.shift is None and hero.wealth > 20.0
    assert any("finishes a shift" in row["text"] for row in done["events"])  # the character's own story comes back
    assert all(row["actor"] == hero.id or hero.name in row["text"] for row in done["events"])


def test_a_walk_in_town_is_done_on_arrival_and_its_label_is_in_real_minutes():
    world, content, hero, smith = _start()
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind == "square")
    entry = next(p for p in playerview.location(world, content, hero, world.cycle)["exits"]["places"] if p["id"] == square)
    walk = entry["beats"]
    assert entry["time"] == {"kind": "timed", "beats": walk, "label": costs.duration_label(walk, content)} and entry["time"]["label"].endswith("min")
    done = session.skip("p1", choose={"move": {"type": "place", "id": square}})
    assert done["stopped_because"] == "done" and hero.place == square and walk <= done["beats"] <= walk + 1


def test_waiting_for_a_time_or_an_hour_and_nothing_to_wait_for():
    world, content, hero, smith = _start()
    start = world.cycle
    done = session.skip("p1", until={"beats": 7})
    assert done["stopped_because"] == "elapsed" and done["beats"] == 7 and world.cycle == start + 7
    done = session.skip("p1", until={"hour": 11})
    assert done["stopped_because"] == "elapsed" and world.cycle == 110 and done["time"]["hour"] == 11
    with pytest.raises(ValueError, match="nothing is under way"):
        session.skip("p1")
    with pytest.raises(ValueError, match="counter transaction"):
        session.skip("p1", choose={"action": "commission_enhance", "target": smith.id})
    with pytest.raises(ValueError, match="beats must be"):
        session.skip("p1", until={"beats": 0})
    with pytest.raises(ValueError, match="choose one of"):
        session.skip("p1", choose={"action": "work", "move": {}})
    assert world.cycle == 110  # none of the refusals let time pass


def test_a_night_at_the_inn_is_slept_through_to_the_morning():
    world, content, hero, smith = _start()
    keeper = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.workplace and world.places[n.workplace].kind == "inn")
    world.cycle = 229
    locations.settle(world, content)
    locations.put(world, hero, world.places[keeper.workplace].site, keeper.workplace)
    done = session.skip("p1", choose={"sleep": "inn"})
    assert done["stopped_because"] == "done" and hero.asleep_until == -1 and world.cycle == 300 and done["time"]["hour"] == 6


def test_being_attacked_mid_shift_stops_the_skip_with_the_shift_still_running(monkeypatch):
    world, content, hero, smith = _start(coin=20.0)
    start = world.cycle
    _interrupt_at(monkeypatch, world, start + 10, lambda w: [Event(cycle=w.cycle, kind="encounter", text=f"A wolf springs at {hero.name} on the road.")])
    done = session.skip("p1", choose={"action": "work", "target": smith.id})
    assert done["stopped_because"] == "attacked" and "wolf" in done["detail"] and done["beats"] == 10
    assert hero.shift is not None  # the shift goes on: the character has the choice of what to do next
    assert any("wolf" in row["text"] for row in done["events"])


def test_being_hurt_stops_it(monkeypatch):
    world, content, hero, smith = _start(coin=20.0)
    _interrupt_at(monkeypatch, world, world.cycle + 5, lambda w: setattr(hero, "hp", 5.0))
    done = session.skip("p1", choose={"action": "work", "target": smith.id})
    assert done["stopped_because"] == "hurt" and done["beats"] == 5


def test_meeting_someone_new_stops_a_long_activity_but_not_the_arrival(monkeypatch):
    world, content, hero, smith = _start(coin=20.0)
    stranger = next(n for n in sorted(world.npcs, key=str) if n not in (hero.met or []) and n != hero.id and not world.npcs[n].controlled_by)
    _interrupt_at(monkeypatch, world, world.cycle + 7, lambda w: (hero.met or []).append(stranger) if hero.met is not None else setattr(hero, "met", [stranger]))
    done = session.skip("p1", choose={"action": "work", "target": smith.id})
    assert done["stopped_because"] == "met" and done["beats"] == 7 and world.npcs[stranger].name in done["detail"]


def test_a_dungeon_opening_stops_it(monkeypatch):
    world, content, hero, smith = _start(coin=20.0)
    opening = world.cycle + 20
    real = session.dungeon_options
    monkeypatch.setattr(session, "dungeon_options", lambda pid: {**real(pid), "dungeons": [{"id": "dungeon_god-9"}] if world.cycle >= opening else []})
    done = session.skip("p1", choose={"action": "work", "target": smith.id})
    assert done["stopped_because"] == "dungeon" and opening <= world.cycle <= opening + 12 and hero.shift is not None


def test_a_waiting_choice_or_a_waiting_fight_stops_it(monkeypatch):
    world, content, hero, smith = _start(coin=20.0)
    _interrupt_at(monkeypatch, world, world.cycle + 5, lambda w: session.ask("p1", "pick-test", "Pick a skill", ["a", "b"]))
    done = session.skip("p1", choose={"action": "work", "target": smith.id})
    assert done["stopped_because"] == "prompt" and done["beats"] == 5 and done["prompts"][0]["options"] == ["a", "b"]
    world, content, hero, smith = _start(coin=20.0)
    monkeypatch.setattr(session, "combat_view", lambda pid: {"waiting": True})
    before = world.cycle
    done = session.skip("p1", until={"beats": 5})
    assert done["stopped_because"] == "seat" and world.cycle == before and done["beats"] == 0


def test_the_character_falling_stops_it(monkeypatch):
    world, content, hero, smith = _start(coin=20.0)
    _interrupt_at(monkeypatch, world, world.cycle + 3, lambda w: w.npcs.pop(hero.id) and None)
    done = session.skip("p1", choose={"action": "work", "target": smith.id})
    assert done["stopped_because"] == "fallen" and done["beats"] == 3


def test_a_skip_never_runs_past_its_limit():
    world, content, hero, smith = _start()
    start = world.cycle
    done = session.skip("p1", until={"beats": 3 * content.config["time"]["clocks"]["slow_every"]})
    assert done["stopped_because"] in ("limit", "attacked", "hurt", "met", "dungeon", "prompt") and world.cycle - start <= session.SKIP_LIMIT_DAYS * 240


def test_a_replay_of_skips_and_instants_mixed_reproduces_the_run():
    world, content, hero, smith = _start()
    piece = _piece(world, hero)
    session.interact("p1", "commission_enhance", smith.id, {"piece": piece.id})   # instant, at beat 90
    first = session.skip("p1", choose={"action": "work", "target": smith.id})     # a shift
    assert first["stopped_because"] == "done" and piece.ready
    session.interact("p1", "collect_gear", piece.id)                              # instant, after the shift
    session.skip("p1", until={"hour": 14})                                        # a wait
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind == "square")
    session.skip("p1", choose={"move": {"type": "place", "id": square}})          # a walk
    ran = _state_of(world, hero, piece)
    input_log, instant_log = copy.deepcopy(world.input_log), copy.deepcopy(world.instant_log)
    assert len(instant_log) == 2 and len(input_log) >= 2  # two instants at two different beats, and the beats' own choices (the shift, the walk)

    world2, content2, hero2, smith2 = _start()
    piece2 = _piece(world2, hero2)
    inputlog.replay(world2, content2, input_log, instant_log, until=ran["cycle"])
    assert _state_of(world2, hero2, piece2) == ran
    assert (world2.instant_log, world2.input_log) == (instant_log, input_log)  # and the logs it leaves are the same ones
