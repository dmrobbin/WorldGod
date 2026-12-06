"""A request never hangs on a beat that is waiting for a player who is not there: a closed page or a new session ends the wait (seat.py), a
seat answers for a player who stays away, and a request that cannot get the world says it is busy instead of waiting for ever (session._held)."""
import threading
import time
from pathlib import Path

import pytest

from test_instant import _start
from worldgod import session
from worldgod.seat import Seat

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def _stuck_beat(monkeypatch, answers: list):
    """The next beat asks the player's seat a room's question, as a dungeon run does, and waits for the answer (holding the world's lock)."""
    seat = session._seat_of("p1")
    done = threading.Event()

    def run_one(world, content, scripted, step, cycles, record=True):
        answers.append(seat.ask({"id": "room-0", "kind": "room", "room": 0, "options": ["fight", "retreat"]}))
        world.cycle += 1  # the beat ran
        done.set()
        return {"cycle": world.cycle, "seconds": 0.0, "changes": [], "events": [], "invariants": 0}

    monkeypatch.setattr(session, "_run_one", run_one)
    thread = threading.Thread(target=lambda: session.skip("p1", until={"beats": 1}), daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while seat.waiting_for is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert seat.waiting_for == "room-0", "the beat should be waiting on the player"
    return seat, thread, done


def test_leaving_the_seat_ends_a_wait_and_the_world_is_free_again(monkeypatch):
    world, content, hero, smith = _start()
    session.set_mode("adventure")
    answers: list = []
    seat, thread, done = _stuck_beat(monkeypatch, answers)
    session.leave_seat("p1")  # the page has gone
    thread.join(10)
    assert not thread.is_alive() and done.is_set()
    assert answers == [{"kind": "room", "choice": "retreat"}]  # nobody there: the party backs out
    assert session._lock.acquire(timeout=1)  # and the world is free
    session._lock.release()


def test_starting_a_new_session_ends_the_old_sessions_wait_so_its_first_skip_does_not_hang(monkeypatch):
    world, content, hero, smith = _start()
    session.set_mode("adventure")
    answers: list = []
    seat, thread, done = _stuck_beat(monkeypatch, answers)
    monkeypatch.undo()  # the next session's beats are the real ones
    session.start(CONTENT_DIR, "again", "none")  # the page was closed and a new session begun
    thread.join(10)
    assert not thread.is_alive() and answers
    from worldgod import creation
    classes = creation.options(session.current()[1])["classes"]
    session.create_character("p1", {"name": "Tess", "classes": [classes[0]["id"]]})
    session.set_mode("adventure")
    began = time.monotonic()
    done = session.skip("p1", until={"beats": 3})
    assert done["stopped_because"] == "elapsed" and time.monotonic() - began < 20


def test_a_seat_answers_for_a_player_who_stays_away_after_its_patience(monkeypatch):
    seat = Seat(patience=0.3)
    monkeypatch.setattr(Seat, "POLL", 0.05)
    began = time.monotonic()
    assert seat.ask({"id": "r", "options": ["use", "skip"]}) == {"kind": "room", "choice": "use"}
    assert 0.25 < time.monotonic() - began < 3
    assert seat.waiting_for is None and seat.view is None
    assert seat.choose(type("A", (), {"key": "a", "name": "A"})(), {}, [type("E", (), {"key": "e", "name": "E"})()])[0] == "blow"  # defends themselves


def test_a_request_that_cannot_get_the_world_says_it_is_busy_and_the_lock_is_not_lost(monkeypatch):
    world, content, hero, smith = _start()
    session.set_mode("adventure")
    monkeypatch.setattr(session, "LOCK_WAIT", 0.2)
    held, release = threading.Event(), threading.Event()

    def hold():
        with session._lock:
            held.set()
            release.wait(10)

    thread = threading.Thread(target=hold, daemon=True)
    thread.start()
    assert held.wait(5)
    began = time.monotonic()
    with pytest.raises(session.WorldBusy, match="busy"):
        session.skip("p1", until={"beats": 2})
    assert time.monotonic() - began < 3
    assert isinstance(session.WorldBusy("x"), ValueError)  # the routes answer it like any refusal
    release.set()
    thread.join(5)
    done = session.skip("p1", until={"beats": 2})  # nothing was left half-done
    assert done["stopped_because"] == "elapsed"


def test_a_returning_player_gets_their_seat_back():
    world, content, hero, smith = _start()
    session.set_mode("adventure")
    seat = session._seat_of("p1")
    session.leave_seat("p1")
    assert seat.closed
    session._seat_player("p1")
    assert not seat.closed
