"""What an instant (counter) action adds to the log the page shows for the last beat: once per action, and only to the beat it was made in."""
from pathlib import Path

import pytest

from worldgod import adventuring, creation, locations, session

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture
def at_the_board(monkeypatch):
    monkeypatch.setattr(adventuring, "_choose_party", lambda *a: None)
    session.start(CONTENT_DIR, "instant-events", "none")
    session._state["characters"].clear()
    world, content = session.current()
    cls = next(c["id"] for c in creation.options(content)["classes"] if content.classes[c["id"]].get("caste") == "combat")
    session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    locations.settle(world, content)
    hall = next(p for p in world.sites[hero.site].places if world.places[p].kind == "guild_hall")
    locations.put(world, hero, hero.site, hall)
    session.skip(PLAYER, until={"beats": 1})  # a beat has been played, so there is a "last cycle" to add to
    yield world, hero
    session._state["characters"].clear()


def _board_lines(rows):
    return [r for r in rows if "read the notice board" in r["text"]]


def test_one_instant_is_one_line_in_the_answer_the_history_and_the_last_cycle(at_the_board):
    world, hero = at_the_board
    answer = session.interact(PLAYER, "read_notice_board", None)
    assert len(_board_lines(answer["events"])) == 1
    assert len(_board_lines(session._state["history"][-1]["events"])) == 1
    last = session.player_view(PLAYER)["last_cycle"]
    assert len(_board_lines(last["events"])) == 1 and len({id(r) for r in last["events"]}) == len(last["events"])
    assert len([e for e in world.events if "read the notice board" in e.text]) == 1


def test_each_instant_adds_its_own_line_and_the_next_beat_does_not_carry_it_over(at_the_board):
    world, hero = at_the_board
    session.interact(PLAYER, "read_notice_board", None)
    session.interact(PLAYER, "read_notice_board", None)  # a second read is a second line, not a repeat of the first
    assert len(_board_lines(session.player_view(PLAYER)["last_cycle"]["events"])) == 2
    session.skip(PLAYER, until={"beats": 1})
    assert _board_lines(session.player_view(PLAYER)["last_cycle"]["events"]) == []
    session.interact(PLAYER, "read_notice_board", None)
    assert len(_board_lines(session.player_view(PLAYER)["last_cycle"]["events"])) == 1
    assert len(world.instant_log[world.cycle]) == 1  # logged once for the beat it was made at
