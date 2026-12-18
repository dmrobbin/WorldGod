"""A trip left under way is carried on, or cancelled, by the player (docs/PLAYTEST_FIXES.md, P1). Time only passes when the player's page asks it to, so a trip that
a stop left half done (a name met, a goal changed, Stop, a page reload, a save loaded) waits for the page to carry it on. The page used to offer nothing for that: it
said "On the road, about N min to go" and every button was disabled. The engine always could carry it on (a bare skip) or end it where the character stands (the move
"stop"); the page now offers both, in the goal bar (Carry on, Cancel trip) and in the Travel window."""
from pathlib import Path

import pytest

from test_dungeon_loop import started  # noqa: F401  (the fixture is used by name)
from worldgod import saves, session

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"
PLAYER = "p1"


def _under_way(started):
    """The stuck state: a walk of more than one beat, stopped by the clock after a beat, with nothing queued."""
    world, content, hero, _dungeon = started
    here = hero.place
    far = next(p for p in sorted(world.sites[hero.site].places) if p != here and world.places[p].kind not in ("gate",))
    first = session.skip(PLAYER, choose={"move": {"type": "place", "id": far}}, until={"beats": 1})
    assert first["stopped_because"] == "elapsed" and hero.trip is not None, first
    return world, content, hero, here, far


def test_a_trip_left_under_way_is_carried_on_by_a_bare_skip(started):
    world, content, hero, here, far = _under_way(started)
    assert session._state["queued"] == {} and session._state["moves"] == {}  # nothing queued: only a skip moves it
    before = world.cycle
    done = session.skip(PLAYER)
    assert done["stopped_because"] in ("done", "met", "hurt", "attacked"), done
    while hero.trip is not None:  # a name met on the way stops it again: carry on
        done = session.skip(PLAYER)
    assert hero.place == far and world.cycle > before


def test_a_trip_left_under_way_is_cancelled_where_the_character_stands(started):
    world, content, hero, here, far = _under_way(started)
    where = hero.place
    done = session.skip(PLAYER, choose={"move": {"type": "stop"}})
    assert done["stopped_because"] == "done" and "stops" in done["detail"]
    assert hero.trip is None and hero.place == where and hero.place != far
    assert session.skip(PLAYER, choose={"move": {"type": "place", "id": far}})["stopped_because"] in ("done", "met", "elapsed", "hurt")  # free to go on from there


def test_a_saved_trip_loads_still_under_way_and_can_be_carried_on_or_cancelled(started, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero, here, far = _under_way(started)
    session.save_slot(PLAYER, "slot-1")
    session.load_slot(PLAYER, "slot-1", confirm=True)
    world, content = session.current()
    me = world.npcs[session._state["characters"][PLAYER]]
    assert me.trip is not None and me.trip.dest == {"type": "place", "id": far}, "the loaded game is still on the road"
    view = session.player_view(PLAYER)
    assert view["location"]["trip"]["beats_left"] >= 1
    assert session.skip(PLAYER, choose={"move": {"type": "stop"}})["stopped_because"] == "done"
    assert me.trip is None


def test_the_page_offers_carry_on_and_cancel_for_a_trip_under_way():
    html, shell, travel = ((PAGE / n).read_text(encoding="utf-8") for n in ("index.html", "shell.js", "screen_travel.js"))
    assert 'id="goalGo"' in html and 'id="goalCancel"' in html
    assert "s.location.shift || s.instance || s.location.trip" in shell                 # Carry on shows for a trip, as for a shift or a run
    assert "$('goalCancel').hidden = !(idle && s.location.trip" in shell                 # Cancel trip shows only while a trip is under way and nothing is running
    assert "runTimed({move: {type: 'stop'}}, null, 'Stopping')" in shell                 # it is the engine's own stop
    assert "location.trip) WG.runTimed(null, null, 'Walking')" in shell                  # and Carry on is a bare skip
    assert 'id="travelGo"' in travel and 'id="travelStop">Cancel trip' in travel          # the Travel window says the same
