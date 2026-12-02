"""The live session: one cycle at a time, with each cycle recorded in the history, events sorted into major and minor."""
from pathlib import Path

import pytest

from worldgod import session

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def test_routine_events_are_minor_and_everything_else_is_major():
    assert session.category("action") == "minor"
    assert session.category("skill") == "minor"
    assert session.category("battle") == "major"
    assert session.category("crime") == "major"
    assert session.category("a kind nobody has classified yet") == "major"  # unknown kinds are never hidden


def test_every_event_kind_the_sim_produces_is_classified():
    # Every kind a session produces must be in one of the two lists, so a new kind can't slip through unsorted.
    session.start(CONTENT_DIR, "kinds-test", "blacksmith")
    seen = set()
    for _ in range(12):
        seen |= {e["kind"] for e in session.advance(1)["events"]}
    unclassified = {k for k in seen if k not in session.MAJOR_KINDS and k not in session.MINOR_KINDS}
    assert not unclassified, unclassified


def test_each_cycle_is_recorded_with_its_changes_and_time():
    session.start(CONTENT_DIR, "history-test", "none")
    result = session.advance(3)
    assert [c["cycle"] for c in result["cycles"]] == [1, 2, 3]
    assert all(c["seconds"] >= 0 for c in result["cycles"])
    assert all(isinstance(c["changes"], list) for c in result["cycles"])
    assert result["overview"]["cycle"] == 3


def test_state_returns_the_history_and_the_overview_after_a_reload():
    session.start(CONTENT_DIR, "state-test", "none")
    session.advance(2)
    state = session.state()
    assert state["started"] and state["cycle"] == 2
    assert [c["cycle"] for c in state["history"]] == [1, 2]
    assert {"people", "realm_score", "factions", "goddesses"} <= set(state["overview"])


def test_advancing_before_a_start_is_refused():
    session._state.update(world=None, history=[])
    with pytest.raises(ValueError):
        session.advance(1)


def test_a_cycle_reports_its_stages_in_order_and_never_goes_backwards():
    from worldgod.content import build_world, load_content
    from worldgod.cycle import run_cycle

    content = load_content(CONTENT_DIR)
    world = build_world(content, "progress-test")
    reports = []
    run_cycle(world, content, [], progress=lambda label, fraction: reports.append((label, fraction)))
    labels = [label for label, _ in reports]
    assert labels[0] == "Deaths and succession"
    assert "Deciding what people do" in labels
    assert labels[-1] == "Checks"
    fractions = [f for _, f in reports]
    assert fractions == sorted(fractions) and fractions[-1] <= 1.0


def test_the_session_keeps_a_progress_log_and_finishes_it():
    session.start(CONTENT_DIR, "progress-log", "none")
    session.advance(1)
    progress = session.progress()
    assert progress["busy"] is False
    assert progress["fraction"] == 1.0
    assert progress["log"][0] == "cycle 1 started"
    assert any("finished" in line for line in progress["log"])
