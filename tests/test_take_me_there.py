"""Navigation 1 (Daryl's three): "Take me there" on the goal line. A goal that is somewhere else is one button: the engine's own walk step with its
time, run through the same skip the page uses, ending where the goal can be done. The page script is read for the button's wording."""
from pathlib import Path

import pytest

from test_sign_on_flow import PLAYER, _fresh, _halls
from worldgod import session

SHELL = (Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player" / "shell.js").read_text(encoding="utf-8")


@pytest.fixture
def newcomer():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def test_the_goal_elsewhere_is_a_walk_step_with_its_time(newcomer):
    world, content, hero = newcomer
    step = session.player_view(PLAYER)["goal"]["step"]
    assert step["kind"] == "move" and step["to"]["id"] == _halls(world)[0].id
    assert step["beats"] > 0 and step["label"]          # the button names the time and the title says where


def test_taking_the_step_lands_at_the_goal_and_the_goal_becomes_the_thing_to_do(newcomer):
    world, content, hero = newcomer
    step = session.player_view(PLAYER)["goal"]["step"]
    out = session.skip(PLAYER, {"beats": 12}, {"move": step["to"]})
    for _ in range(40):                                    # the page carries a journey on in chunks until "done"
        if out["stopped_because"] != "elapsed":
            break
        out = session.skip(PLAYER, {"beats": 12})
    assert out["stopped_because"] == "done" and hero.place == step["to"]["id"]
    after = session.player_view(PLAYER)["goal"]["step"]
    assert after["kind"] == "action" and after["action"] == "sign_on_guild"


def test_the_goal_button_says_take_me_there_for_a_walk_and_keeps_its_time_in_the_name():
    assert "goalStep.kind === 'move'" in SHELL and "'Take me there'" in SHELL
    assert "WG.minutesText(goalStep.beats)" in SHELL
    assert "setAttribute('aria-label', (shut ? 'Wait until ' + opens : there ? 'Take me there' : verb) + ': ' + goalStep.label)" in SHELL


# ---- a walk that is interrupted on the road, and a walk to a place that is shut ----------------------------------------
from worldgod.model import Event   # noqa: E402


def _interrupt_at(monkeypatch, beat, make):
    """On the given beat, `make(world)` happens as part of it and returns the events it adds (as test_skip does)."""
    real = session.run_cycle

    def wrapped(w, content, intents=(), progress=None):
        events = real(w, content, intents, progress=progress)
        if w.cycle == beat:
            added = make(w) or []
            w.events.extend(added)
            events = list(events) + added
        return events

    monkeypatch.setattr(session, "run_cycle", wrapped)


def _chunks(first):
    """The page's loop: carry a journey on in chunks until something other than "elapsed" says why it stopped."""
    out = first
    for _ in range(80):
        if out["stopped_because"] != "elapsed":
            return out
        out = session.skip(PLAYER, {"beats": 12})
    raise AssertionError("the journey never ended")


@pytest.mark.parametrize("kind", ["attacked", "met"])
def test_a_journey_stopped_on_the_road_keeps_its_trip_and_carries_on_to_the_same_place(newcomer, monkeypatch, kind):
    world, content, hero = newcomer
    site = session.player_view(PLAYER)["location"]["exits"]["sites"][0]
    assert site["beats"] > 40                                      # a real journey, long enough to be cut in two
    start = world.cycle
    if kind == "attacked":
        _interrupt_at(monkeypatch, start + 30, lambda w: [Event(cycle=w.cycle, kind="encounter", text=f"A wolf springs at {hero.name} on the road.")])
    else:
        stranger = next(n for n in sorted(world.npcs, key=str) if n != hero.id and n not in (hero.met or []) and not world.npcs[n].controlled_by)
        _interrupt_at(monkeypatch, start + 30, lambda w: setattr(hero, "met", list(hero.met or []) + [stranger]))
    out = _chunks(session.skip(PLAYER, {"beats": 12}, {"move": {"type": "site", "id": site["id"]}}))
    assert out["stopped_because"] == kind and out["detail"]        # it says why, in words
    assert hero.trip is not None and hero.site != site["id"]       # the journey is still under way: nothing was lost or skipped past
    assert world.cycle - start == 30
    loc = session.player_view(PLAYER)["location"]
    assert loc["trip"] is not None and all(t["go"] is None for t in loc["trail"])   # on the road: the trail offers no walks, the goal can carry on
    out = _chunks(session.skip(PLAYER, {"beats": 12}))             # "Carry on" (the page's goalGo) runs the rest
    assert out["stopped_because"] == "done" and hero.site == site["id"] and hero.trip is None


@pytest.mark.parametrize("winner, why, said", [("fled", "done", "flees back the way they came"), ("foes", "fall", "is beaten")])
def test_a_road_meeting_that_goes_badly_ends_the_walk_short_and_says_so(newcomer, monkeypatch, winner, why, said):
    """The real road meeting (encounters.meet), forced to happen on every step and to end as given: the walk stops, in words, short of the place.
    The page reads that as a trip that did not arrive (WG.endedShort), never as an arrival."""
    from worldgod import encounters, wild
    world, content, hero = newcomer
    site = session.player_view(PLAYER)["location"]["exits"]["sites"][0]
    monkeypatch.setattr(encounters, "_meeting", lambda w, c, p, zone, rng: None if w.zones[zone].settlement else wild.band_for_steps(1))
    monkeypatch.setattr(encounters, "settle", lambda *a, **k: winner)
    out = _chunks(session.skip(PLAYER, {"beats": 12}, {"move": {"type": "site", "id": site["id"]}}))
    assert out["stopped_because"] == why                                   # a flight ends the trip ("done"); a beating is a "fall": the player's character waits on the wheel (fall.py)
    assert any(said in row["text"] for row in out["events"])               # and the story says what happened
    if winner == "foes":
        assert hero.fall and hero.hp == 0.0 and hero.trip is not None and hero.site != site["id"]  # nothing has moved them yet
        hero.fall["roll"] = 0.99                                           # the wheel lands on a life
        session.answer_fall(PLAYER, "continue")
        assert hero.hp == 1.0
    assert hero.trip is None and hero.site != site["id"]


def _shut_step(world, content, hero):
    from worldgod import refusals
    world.cycle = 0                                                  # midnight: the day's places are shut
    session.player_view(PLAYER)
    step = refusals.step_to(world, content, hero, {"market"}, "Sell what you carry")
    assert step is not None and step["kind"] == "move"
    return step


def test_a_goal_step_to_a_shut_place_says_so_and_names_the_hour_so_the_page_waits_instead_of_walking(newcomer):
    world, content, hero = newcomer
    step = _shut_step(world, content, hero)
    assert step["open"] is False and isinstance(step["opens"], int) and 0 < step["opens"] < 24
    assert f"opens at {step['opens']:02d}:00" in step["label"]


def test_waiting_for_the_hour_opens_the_place_and_then_the_step_is_a_plain_walk(newcomer):
    world, content, hero = newcomer
    step = _shut_step(world, content, hero)
    out = session.skip(PLAYER, {"hour": step["opens"]})              # the page's "Wait until 08:00" is exactly this
    assert out["stopped_because"] == "elapsed" and out["time"]["hour"] == step["opens"]
    from worldgod import refusals
    again = refusals.step_to(world, content, hero, {"market"}, "Sell what you carry")
    assert again["open"] is True and "opens" not in again and again["to"] == step["to"]


def test_the_goal_button_waits_for_a_shut_place_and_the_palette_refuses_it_with_the_reason():
    assert "goalStep.open === false && goalStep.opens != null" in SHELL and "'Wait until ' + opens" in SHELL
    assert "WG.runTimed(null, {hour: g.step.opens % 24}, 'Waiting')" in SHELL
    search = (Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player" / "screen_search.js").read_text(encoding="utf-8")
    assert "n.open === false" in search and "go: shut ? 'Closed' : 'Take me there'" in search     # a shut place row says Closed and gives the reason
