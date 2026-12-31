"""G7, the states every window must handle (docs/MENUS_G7.md, section 5): none, one and many rows; no character; no leaks; and a read that
changes nothing. One test file for all the windows, so a new window added to MENU_VIEWS is held to the same rules."""
import json

import pytest

from test_sign_on_flow import CONTENT_DIR, PLAYER, _fresh
from worldgod import locations, saves, session, story

NEEDS_A_CHARACTER = ("journal", "log", "pack", "equipment", "party", "people", "rest")


@pytest.fixture
def hero_world(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = _fresh()
    hero.story = []  # drop the first-hour lines said at creation: these tests start from an empty log
    yield world, content, hero
    session._state["characters"].clear()


def _snapshot(world, hero):
    return json.dumps({"cycle": world.cycle, "events": len(world.events), "input": world.input_log, "instants": world.instant_log,
                       "hero": [hero.hp, hero.wealth, hero.place, hero.site, hero.inventory, hero.met, hero.seen, hero.story, hero.news_heard, hero.offers],
                       "gear": sorted((g.id, g.stowed, g.owner, g.custody) for g in world.gear.values()), "minted": world.coin_minted,
                       "settings": {k: v for k, v in world.settings.items() if k != "seats"}, "parties": world.settings.get("parties")},
                      default=str, sort_keys=True)


def test_the_registry_holds_every_window_the_plan_names():
    assert set(session.MENU_VIEWS) == {"journal", "log", "pack", "equipment", "party", "people", "rest", "help", "saves", "species", "mutations", "pack_members", "trade", "recruit", "craft", "quests", "make"}


WINDOW_PARAMS = {"trade": {"action": "trade_market"}, "craft": {"action": "commission_enhance"}}   # a window that is about one thing (a counter) is asked about that thing; without it, trade_view refuses (a bad action is the page's mistake, not an empty window)


MONSTER_ONLY = ("species", "mutations", "pack_members")   # a human character has none of these: a monster's Species, Mutations and Pack (docs/LABYRINTHS.md)


@pytest.mark.parametrize("name", MONSTER_ONLY)
def test_a_monsters_windows_read_and_change_nothing(tmp_path, monkeypatch, name):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    session.start(CONTENT_DIR, "starter", "none")
    session._state["characters"].clear()
    session.create_character(PLAYER, {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
    world, _content = session.current()
    hero = world.npcs[session._state["characters"][PLAYER]]
    before = _snapshot(world, hero)
    first, second = session.menu_view(name, PLAYER, {}), session.menu_view(name, PLAYER, {})
    assert _snapshot(world, hero) == before
    assert json.dumps(first, default=str, sort_keys=True) == json.dumps(second, default=str, sort_keys=True)
    with pytest.raises(ValueError, match="no character"):
        session.menu_view(name, "nobody", {})
    session._state["characters"].clear()


@pytest.mark.parametrize("name", sorted(set(session.MENU_VIEWS) - set(MONSTER_ONLY)))
def test_every_window_reads_and_changes_nothing(hero_world, name):
    world, content, hero = hero_world
    hero.story = [{"beat": 1, "kind": "battle", "group": "fights", "text": "Tess hit a goblin"}]
    hero.inventory = {"iron": 2.0}
    before = _snapshot(world, hero)
    params = WINDOW_PARAMS.get(name, {})
    first = session.menu_view(name, PLAYER, params)
    second = session.menu_view(name, PLAYER, params)
    assert _snapshot(world, hero) == before
    assert json.dumps(first, default=str, sort_keys=True) == json.dumps(second, default=str, sort_keys=True)   # and it is stable between reads


@pytest.mark.parametrize("name", NEEDS_A_CHARACTER)
def test_a_player_with_no_character_is_told_so(hero_world, name):
    world, content, hero = hero_world
    with pytest.raises(ValueError, match="no character"):
        session.menu_view(name, "nobody", {})


def test_help_and_saves_need_no_character(hero_world):
    assert session.menu_view("help", "nobody", {})["terms"]
    assert session.menu_view("saves", "nobody", {})["can_load"] and not session.menu_view("saves", "nobody", {})["can_save"]


def test_long_lists_are_capped_and_say_there_is_more(hero_world):
    world, content, hero = hero_world
    # none
    assert session.menu_view("log", PLAYER, {})["days"] == [] and session.menu_view("people", PLAYER, {})["rows"] == []
    hero.inventory = {}
    assert session.menu_view("pack", PLAYER, {})["rows"] == []
    # one
    hero.story = [{"beat": 1, "kind": "battle", "group": "fights", "text": "Tess hit a goblin"}]
    hero.inventory = {"mystery": 1.0}
    hero.met = [next(iter(world.npcs))]
    hero.seen = {}
    log, pack, people = (session.menu_view(n, PLAYER, {}) for n in ("log", "pack", "people"))
    assert log["count"] == 1 and not log["more"] and len(pack["rows"]) == 1 and not pack["more"] and people["count"] == 1 and not people["more"]
    # three hundred
    hero.story = [{"beat": i, "kind": "battle", "group": "fights", "text": f"Tess hit goblin {i}"} for i in range(300)]
    hero.inventory = {f"thing_{i:03d}": 1.0 for i in range(300)}
    hero.met = sorted(n.id for n in world.npcs.values() if not n.hidden and "wild" not in n.tags and n.id != hero.id)[:300]
    log, pack, people = (session.menu_view(n, PLAYER, {}) for n in ("log", "pack", "people"))
    assert log["count"] == story.PAGE and log["more"] and log["total"] == 300
    assert len(pack["rows"]) == 60 and pack["more"] and pack["count"] == 300
    assert len(people["rows"]) == 60 and people["more"] and people["total"] == len(hero.met) >= 100


def test_nothing_leaks_about_other_people_or_the_world_beyond_what_the_character_knows(hero_world):
    world, content, hero = hero_world
    world.cycle = 120
    locations.settle(world, content)
    stranger = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and "wild" not in n.tags and n.id != hero.id)
    stranger.hidden = True
    hero.met = [stranger.id]
    assert session.menu_view("people", PLAYER, {})["rows"] == []                   # a hidden presence is not in the book
    stranger.hidden = False
    row = session.menu_view("people", PLAYER, {})["rows"][0]
    assert "power" not in row and set(row["condition"]) <= {"hp", "max", "label"} and row["look"] in {w for _, w in content.config["knowledge"]["look"]}
    # the other lines in the world's events are not the character's story
    session._keep_story(world, [{"cycle": 1, "kind": "battle", "category": "major", "actor": stranger.id, "text": "A stranger fought something", "who": "", "action": ""}])
    assert session.menu_view("log", PLAYER, {})["total"] == 0
    # the party window never names someone who is not following the character or asked along from here
    assert session.menu_view("party", PLAYER, {})["members"] == []
