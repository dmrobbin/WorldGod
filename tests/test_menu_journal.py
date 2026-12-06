"""M1 of docs/MENUS_G7.md: the journal and the goal line. The goal comes from the engine, never from the page; reading it changes nothing."""
import pickle

import pytest

from test_sign_on_flow import PLAYER, _fresh, _halls, _posted
from worldgod import journal, locations, session


@pytest.fixture
def newcomer():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _at_hall(world, hero):
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)


def test_a_newcomer_is_told_to_sign_on_and_the_step_is_a_real_move(newcomer):
    world, content, hero = newcomer
    view = session.player_view(PLAYER)
    assert view["goal"]["id"] == "sign_on" and view["goal"]["step"]["kind"] == "move"
    assert view["goal"]["step"]["to"]["id"] == _halls(world)[0].id
    assert view["numbers"]["rank_next"] == {"rank": "E", "needs": ["Clear 3 more rank F dungeons"]}
    assert [c["id"] for c in view["numbers"]["conditions"]] == ["unsigned"]
    j = session.journal_view(PLAYER)
    assert j["goal"] == view["goal"] and j["goals"][0] == j["goal"]
    assert j["heard"] == [] and j["orders"] == [] and j["empty"]["heard"] and j["empty"]["orders"]  # the empty states say what to do


def test_at_the_hall_the_goal_step_is_the_sign_on_itself_then_the_board_then_companions(newcomer):
    world, content, hero = newcomer
    _at_hall(world, hero)
    assert session.player_view(PLAYER)["goal"]["step"]["action"] == "sign_on_guild"
    hero.guild_card = "guild-capital"
    goal = session.player_view(PLAYER)["goal"]
    assert goal["id"] == "hear_of_a_dungeon" and goal["step"]["action"] == "read_notice_board"
    dungeon = _posted(world, hero)
    j = session.journal_view(PLAYER)
    assert {h["kind"] for h in j["heard"]} == {"dungeon"} and dungeon.id in {h["id"] for h in j["heard"]} and j["held"]["id"] == dungeon.id
    assert j["goal"]["id"] == "party" and j["goal"]["text"].startswith("Find companions")


def test_a_hurt_character_is_told_to_mend_before_anything_else(newcomer):
    world, content, hero = newcomer
    _at_hall(world, hero)
    hero.guild_card = "guild-capital"
    from worldgod.healing import wounds
    hero.hp = wounds(world, hero)[1] * 0.3
    goal = session.player_view(PLAYER)["goal"]
    assert goal["id"] == "mend" and goal["step"]["kind"] in ("move", "info")
    assert "hurt" in [c["id"] for c in session.player_view(PLAYER)["numbers"]["conditions"]]


def test_a_piece_ready_at_the_smith_is_a_goal_and_an_order(newcomer):
    world, content, hero = newcomer
    smith = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.workplace and world.places[n.workplace].kind == "smithy")
    piece = next(g for g in world.gear.values() if g.owner == hero.id)
    piece.custody, piece.ready, piece.commissioned = smith.id, True, world.cycle - 5
    j = session.journal_view(PLAYER)
    order = j["orders"][0]
    assert order["state"] == "ready to collect" and order["where"] and order["step"]["kind"] == "move"
    assert any(g["id"] == f"collect:{piece.id}" for g in j["goals"])
    piece.ready = False  # still with the smith: an order, and a goal that says so, with how long
    again = session.journal_view(PLAYER)
    assert again["orders"][0]["state"] == "with the smith" and any(g["id"].startswith("wait:") for g in again["goals"])


def test_a_busy_character_has_no_goal_to_show_and_a_fresh_idle_one_is_never_empty(newcomer):
    world, content, hero = newcomer
    assert journal.goals(world, content, hero, {"dungeons": []}, [])
    _at_hall(world, hero)
    assert journal._idle(world, content, hero)["step"]["action"] == "read_notice_board"
    hero.asleep_until = world.cycle + 10
    assert session.player_view(PLAYER)["goal"] is None  # the page says what they are doing
    hero.asleep_until = -1


def test_reading_the_journal_changes_nothing_and_no_character_is_refused(newcomer):
    world, content, hero = newcomer
    _at_hall(world, hero)
    def snap():
        return pickle.dumps((hero, {k: v for k, v in world.settings.items() if k != "seats"}, len(world.events), world.cycle, world.input_log, world.coin_minted))
    before = snap()
    session.journal_view(PLAYER)
    session.journal_view(PLAYER)
    session.player_view(PLAYER)
    assert snap() == before
    with pytest.raises(ValueError, match="no character"):
        session.journal_view("nobody")
    assert session.menu_view("journal", PLAYER)["goal"]
