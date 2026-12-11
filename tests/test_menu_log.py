"""M2 of docs/MENUS_G7.md: the Log. A character's own lines are kept (400, newest last), read by day, filtered and searched, and a world
with no player keeps nothing."""
import pytest

from test_sign_on_flow import PLAYER, _fresh, _halls
from worldgod import locations, saves, session, story


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    hero.story = []  # drop the first-hour lines said at creation: these tests start from an empty log
    yield world, content, hero
    session._state["characters"].clear()


def _say(world, hero, kind, text, beat=None, actor=True):
    row = {"cycle": world.cycle if beat is None else beat, "kind": kind, "category": "major", "actor": hero.id if actor else "", "text": text, "who": "", "action": ""}
    session._keep_story(world, [row])


def test_a_beat_and_an_instant_write_the_characters_lines(hero_world):
    world, content, hero = hero_world
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    session.interact(PLAYER, "sign_on_guild", None)
    assert any(ln["kind"] == "guild" or "sign" in ln["text"].lower() for ln in hero.story), hero.story
    session.advance(2)
    assert hero.story and all(set(ln) - {"once"} == {"beat", "kind", "group", "text"} for ln in hero.story)
    other = next(n for n in world.npcs.values() if not n.controlled_by)
    assert other.story is None


def test_the_log_is_capped_and_reads_newest_day_first_with_more(hero_world):
    world, content, hero = hero_world
    for i in range(story.CAP + 50):
        _say(world, hero, "battle", f"Tess struck blow {i}", beat=i)
    assert len(hero.story) == story.CAP and hero.story[-1]["text"].endswith(str(story.CAP + 49))
    page = session.menu_view("log", PLAYER, {})
    assert page["more"] and page["count"] == story.PAGE and page["total"] == story.CAP and "next" in page
    last_day = page["days"][0]
    assert last_day["lines"][-1]["text"].endswith(str(story.CAP + 49))          # newest day first, its lines in order
    older = session.menu_view("log", PLAYER, {"before": str(page["next"])})
    assert older["days"][0]["lines"][-1]["text"] != page["days"][0]["lines"][-1]["text"]
    seen = [ln["text"] for d in older["days"] for ln in d["lines"]]
    assert not set(seen) & {ln["text"] for d in page["days"] for ln in d["lines"]}   # "Load earlier" never repeats a line


def test_states_empty_one_filtered_and_searched(hero_world):
    world, content, hero = hero_world
    empty = session.menu_view("log", PLAYER, {})
    assert empty["days"] == [] and not empty["more"] and empty["total"] == 0 and "Nothing has happened" in empty["empty"]
    _say(world, hero, "battle", "Tess hits a goblin")
    _say(world, hero, "deliver", "Tess is paid 5 coin")
    one = session.menu_view("log", PLAYER, {"kind": "money"})
    assert [ln["text"] for d in one["days"] for ln in d["lines"]] == ["Tess is paid 5 coin"]
    assert [ln["text"] for d in session.menu_view("log", PLAYER, {"q": "GOBLIN"})["days"] for ln in d["lines"]] == ["Tess hits a goblin"]
    none = session.menu_view("log", PLAYER, {"q": "dragon"})
    assert none["days"] == [] and none["total"] == 2 and "Nothing matches" in none["empty"]
    with pytest.raises(ValueError):
        session.menu_view("log", PLAYER, {"before": "soon"})


def test_a_world_with_no_player_keeps_no_story_and_reading_changes_nothing(hero_world):
    world, content, hero = hero_world
    _say(world, hero, "battle", "Tess hits a goblin")
    before = (list(hero.story), world.cycle, len(world.events))
    session.menu_view("log", PLAYER, {"q": "x"})
    assert (list(hero.story), world.cycle, len(world.events)) == before
    session._state["characters"].clear()
    session._keep_story(world, [{"cycle": 1, "kind": "battle", "category": "major", "actor": hero.id, "text": "Tess again", "who": "", "action": ""}])
    assert len(hero.story) == 1  # nobody plays them now: nothing more is written


def test_an_older_save_gets_an_empty_story_and_seen(hero_world):
    world, content, hero = hero_world
    hero.story = None
    hero.seen = None
    saves.migrate(world, 4, content)
    assert hero.story == [] and hero.seen == {}


def test_a_plain_action_line_is_sorted_by_its_actions_group(hero_world):
    world, content, hero = hero_world
    work = next(i for i, a in sorted(content.actions.items()) if a.get("group") == "work")
    session._keep_story(world, [{"cycle": 1, "kind": "action", "category": "minor", "actor": hero.id, "text": "Tess worked", "who": "", "action": work}])
    assert hero.story[-1]["group"] == "money"
    assert [ln["text"] for d in session.menu_view("log", PLAYER, {"kind": "money"})["days"] for ln in d["lines"]] == ["Tess worked"]
