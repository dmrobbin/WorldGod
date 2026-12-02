"""A player's character in a live session: created, shown its menu, and given a choice that runs in the next cycle."""
from pathlib import Path

import pytest

from worldgod import creation, inputlog, session
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def started():
    session.start(CONTENT_DIR, "player-session", "none")
    session._state["characters"].clear()
    session._state["queued"].clear()
    yield
    session._state["characters"].clear()
    session._state["queued"].clear()


def _first_class():
    content = load_content(CONTENT_DIR)
    return creation.options(content)["classes"][0]["id"]


def test_a_character_is_created_with_a_menu(started):
    made = session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    view = session.player_view("p1")
    assert view["character"]["id"] == made["id"]
    assert view["menu"], "the character should have actions on its menu"
    assert all("eligible" in entry and "reason" in entry for entry in view["menu"])


def test_a_second_character_for_the_same_player_is_refused(started):
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    with pytest.raises(ValueError):
        session.create_character("p1", {"name": "Again", "classes": [_first_class()]})


def test_an_eligible_choice_is_taken_in_the_next_cycle(started):
    made = session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    entry = next(e for e in session.player_view("p1")["menu"] if e["eligible"])
    session.queue_action("p1", entry["action"], entry["target"])
    cycle = session.state()["cycle"] + 1
    session.advance(1)
    taken = [i for i in inputlog.intents_for(session.current()[0], cycle) if i.player_id == "p1"]
    assert len(taken) == 1
    assert taken[0].actor_id == made["id"] and taken[0].action_id == entry["action"]


def test_a_choice_not_on_the_menu_is_refused(started):
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    with pytest.raises(ValueError):
        session.queue_action("p1", "no_such_action", None)


def test_a_player_with_no_character_has_no_menu(started):
    view = session.player_view("p9")
    assert view["character"] is None
    with pytest.raises(ValueError):
        session.queue_action("p9", "anything", None)
