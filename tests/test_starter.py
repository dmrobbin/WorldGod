"""A newcomer is never told there is nothing within reach: a rank F dungeon a few hours' walk away is made when they ask (starter.py)."""
from pathlib import Path

import pytest

from worldgod import adventuring, creation, dungeon_ops, locations, ranks, reservations, session, travel

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture
def newcomer():
    session.start(CONTENT_DIR, "starter", "none")
    session._state["characters"].clear()
    world, content = session.current()
    assert not [d for d in world.dungeons.values() if d.rank == "F"]  # the world makes none of its own at the start
    cls = next(c["id"] for c in creation.options(content)["classes"] if content.classes[c["id"]].get("caste") == "combat")
    session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    locations.settle(world, content)
    hall = next(p for p in world.sites[hero.site].places if world.places[p].kind == "guild_hall")
    locations.put(world, hero, hero.site, hall)
    yield world, content, hero
    session._state["characters"].clear()


def _open_f(world):
    return [d for d in world.dungeons.values() if d.rank == "F" and d.status == "open"]


def test_nothing_is_made_until_someone_asks_so_a_world_nobody_asks_in_is_untouched(newcomer):
    world, content, hero = newcomer
    n = len(world.dungeons)
    for _ in range(content.config["time"]["clocks"]["action_every"] * 2):
        session._advance(1)
    assert _open_f(world) == [] or all(d.known for d in _open_f(world))  # none that no region knows
    assert not [e for e in world.events if "not far" in e.text]
    assert len(world.dungeons) >= n


def test_reading_the_board_posts_a_rank_f_dungeon_a_few_hours_away_and_holds_it(newcomer):
    world, content, hero = newcomer
    posted = next(r["text"] for r in session.interact(PLAYER, "read_notice_board", None)["events"] if "notice board" in r["text"])
    [dungeon] = _open_f(world)
    assert dungeon.known == [] and "rank F, a party of 2 to 6" in posted and f"dungeon:{dungeon.id}" in hero.known_sites
    legs, _ = travel.plan(world, content, hero, {"type": "site", "id": f"dungeon:{dungeon.id}"})
    assert sum(leg[2] for leg in legs) <= content.config["dungeons"]["starter"]["max_beats"]
    assert reservations.held(world) == {dungeon.id}
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert option["rank"] == "F" and option["can_enter"] is False
    assert option["next_step"]["kind"] == "action" and option["next_step"]["action"] == "sign_on_guild"  # at the hall and not signed on: sign on, not the walk
    session.interact(PLAYER, "read_notice_board", None)  # asking again does not make another
    assert len(_open_f(world)) == 1


def test_the_talk_at_the_inn_tells_of_it_too(newcomer):
    world, content, hero = newcomer
    inn = next(p for p in world.sites[hero.site].places if world.places[p].kind == "inn")
    locations.put(world, hero, hero.site, inn)
    told = next(r["text"] for r in session.interact(PLAYER, "ask_rumours", None)["events"] if "the talk is of" in r["text"])
    [dungeon] = _open_f(world)
    assert "rank F" in told and f"dungeon:{dungeon.id}" in hero.known_sites


def test_the_guilds_parties_leave_it_to_the_newcomer_even_if_word_of_it_spreads(newcomer):
    world, content, hero = newcomer
    session.interact(PLAYER, "read_notice_board", None)
    [dungeon] = _open_f(world)
    dungeon.known = sorted(world.regions)  # every guild has heard of it
    held = dict(world.settings["reservations"])
    del world.settings["reservations"]
    raced = [g for g in world.guilds.values() if (adventuring._choose_party(world, content, g) or (None, None))[1] is dungeon]
    assert raced, "without the hold a guild party would go for it: the test is meaningful"
    world.settings["reservations"] = held
    for guild in world.guilds.values():
        chosen = adventuring._choose_party(world, content, guild)
        assert chosen is None or chosen[1].id != dungeon.id


def test_when_it_is_cleared_the_next_asking_posts_another(newcomer):
    world, content, hero = newcomer
    session.interact(PLAYER, "read_notice_board", None)
    [first] = _open_f(world)
    first.status = "collapsed"
    dungeon_ops.collapse(world, first, "it fell in")  # closes the site, as a CPU party clearing it does
    session.interact(PLAYER, "read_notice_board", None)
    [again] = _open_f(world)
    assert again.id != first.id and f"dungeon:{again.id}" in world.sites and reservations.held(world) == {again.id}


def test_a_character_above_the_lowest_rank_is_not_given_one(newcomer):
    world, content, hero = newcomer
    hero.level, hero.rank = 30, ranks.letters(content)[-1]
    session.interact(PLAYER, "read_notice_board", None)
    assert _open_f(world) == []
