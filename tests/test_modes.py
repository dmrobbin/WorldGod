"""T3c of docs/TOWN_AND_TIME.md: in adventure mode the world waits for the player, and only skip and interact move it. World mode is as it was."""
import pytest

from test_instant import _start
from test_player_session import _serve
from worldgod import session


def test_a_new_session_is_in_world_mode_and_advance_runs_as_it_always_did():
    world, content, hero, smith = _start()
    assert session.mode() == "world" and session.state()["mode"] == "world" and session.progress()["mode"] == "world"
    assert session.player_view("p1")["mode"] == "world"
    before = world.cycle
    session.advance(3)
    assert world.cycle == before + 3
    session.fast_forward(1, "minute")  # the designer's tools work too
    assert world.cycle == before + 3 + 12


def test_in_adventure_mode_the_clock_is_refused_and_only_the_player_moves_the_world():
    world, content, hero, smith = _start()
    assert session.set_mode("adventure") == {"mode": "adventure"}
    assert session.state()["mode"] == "adventure" and session.player_view("p1")["mode"] == "adventure"
    before = world.cycle
    with pytest.raises(session.WorldWaits, match="the world waits for you"):
        session.advance(1)
    with pytest.raises(ValueError):  # WorldWaits is a ValueError: the old callers' error path still catches it
        session.fast_forward(1, "day")
    assert world.cycle == before
    done = session.skip("p1", until={"beats": 5})  # the player's own timed choice moves it
    assert done["stopped_because"] == "elapsed" and world.cycle == before + 5
    done = session.interact("p1", "commission_enhance", smith.id)  # and a counter transaction does not, though it works
    assert world.cycle == before + 5 and done["seq"] == 1
    session.set_mode("world")
    session.advance(1)
    assert world.cycle == before + 6
    with pytest.raises(ValueError, match="mode must be"):
        session.set_mode("dream")


def test_the_idle_count_does_not_run_for_a_seated_player_but_does_for_one_who_has_left():
    world, content, hero, smith = _start()
    session.set_mode("adventure")
    assert "p1" in session._state["seated"]
    world.cycle += 5 * session.STAND_IN_AFTER_BEATS  # a very long time with no choice
    session._check_stand_ins()
    assert hero.stand_in is False  # the world waited: time did not pass them by
    session.leave_seat("p1")  # the connection is gone
    world.cycle += session.STAND_IN_AFTER_BEATS
    session._check_stand_ins()
    assert hero.stand_in is True


def test_waiting_a_long_time_is_not_idling():
    world, content, hero, smith = _start()
    session.set_mode("adventure")
    done = session.skip("p1", until={"beats": session.STAND_IN_AFTER_BEATS + 60})
    assert done["beats"] > session.STAND_IN_AFTER_BEATS and hero.stand_in is False


def test_world_mode_still_makes_a_stand_in_of_an_idle_player():
    world, content, hero, smith = _start()
    session._touch("p1")
    world.cycle += session.STAND_IN_AFTER_BEATS
    session._check_stand_ins()
    assert hero.stand_in is True


def test_repeated_chunks_carry_a_shift_on_cleanly():
    world, content, hero, smith = _start(coin=20.0)
    session.set_mode("adventure")
    shift = content.config["location"]["work"]["shift_beats"]
    first = session.skip("p1", until={"beats": 25}, choose={"action": "work", "target": smith.id})
    assert first["stopped_because"] == "elapsed" and first["beats"] == 25 and hero.shift is not None
    second = session.skip("p1", until={"beats": 25})
    assert second["stopped_because"] == "done" and hero.shift is None and first["beats"] + second["beats"] in (shift, shift + 1)
    assert hero.wealth > 20.0


def test_the_routes_switch_the_mode_refuse_the_clock_and_make_adventure_the_default_for_a_new_character():
    from test_instant import CONTENT_DIR
    session.start(CONTENT_DIR, "mode-routes", "none")
    session._state["characters"].clear()
    server, call = _serve()
    try:
        assert call("GET", "/api/session/state")[1]["mode"] == "world"
        assert call("POST", "/api/session/advance", {"cycles": 1})[0] == 200
        status, made = call("POST", "/api/player/create", {"player": "p1", "spec": {"name": "Tess", "classes": ["swordsman"]}})
        assert status == 200 and made["mode"] == "adventure"  # made on /play: the world now waits for them
        status, refused = call("POST", "/api/session/advance", {"cycles": 1})
        assert status == 400 and refused["mode"] == "adventure" and refused["refused"] == "world_waits" and "waits for you" in refused["error"]
        assert call("GET", "/api/player/state?player=p1")[1]["mode"] == "adventure"
        status, done = call("POST", "/api/player/skip", {"player": "p1", "until": {"beats": 3}})
        assert status == 200 and done["stopped_because"] == "elapsed" and done["beats"] == 3
        assert call("POST", "/api/session/mode", {"mode": "world"}) [1] == {"ok": True, "mode": "world"}
        assert call("POST", "/api/session/advance", {"cycles": 1})[0] == 200
        status, bad = call("POST", "/api/session/mode", {"mode": "dream"})
        assert status == 400 and bad["ok"] is False
    finally:
        server.shutdown()
        server.server_close()
