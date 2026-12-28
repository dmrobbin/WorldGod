"""G14 T27: the guild desk's one Reclass menu. `session.reclass_view` lists every class of the character's caste, the ones they can take now first and the rest after, each group
alphabetical, with a short reason for each that is closed; it agrees with the desk's own menu rows; a closed class's card can be read; the place screen shows one "Reclass" row."""
from pathlib import Path

import pytest

from worldgod import session
from worldgod.agents import player_menu

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"


@pytest.fixture
def desk():
    session.start(CONTENT_DIR, "g14-t27", "none")
    session._state["characters"].clear()
    session._state["queued"].clear()
    made = session.create_character("p1", {"name": "Tess", "classes": ["arcanist"], "level": 12})
    world, content = session.current()
    person = world.npcs[made["id"]]
    site = world.sites[person.site]
    person.place = next(p for p in site.places if world.places[p].kind == "guild_hall")
    person.guild_card = "yes"
    person.wealth = 300.0
    yield world, content, person
    session._state["characters"].clear()
    session._state["queued"].clear()


def test_the_open_classes_come_first_and_each_group_is_alphabetical(desk):
    world, content, person = desk
    view = session.reclass_view("p1")
    rows = view["rows"]
    mine = [r for r in rows if r["current"]]
    assert [r["id"] for r in mine] == ["arcanist"] and not mine[0]["eligible"]
    open_, shut = [r for r in rows if r["eligible"]], [r for r in rows if not r["eligible"] and not r["current"]]
    assert rows[:len(open_)] == open_   # the open ones are the top of the list
    for group in (open_, shut):
        assert [r["label"].lower() for r in group] == sorted(r["label"].lower() for r in group)
    assert view["open"] == len(open_) > 0 and shut
    assert all(r["reason"] for r in shut) and all(not r["reason"] for r in open_)
    assert {r["tier"] for r in rows} <= {"basic", "advanced", "epic"} and all(r["family"] for r in rows)


def test_every_open_class_is_listed_and_the_closed_ones_are_of_the_characters_own_caste(desk):
    world, content, person = desk
    rows = session.reclass_view("p1")["rows"]
    from worldgod.reclass import learnable
    own = {c for c, s in content.classes.items() if learnable(content, c) and s.get("caste") == "combat"}
    listed = {r["id"] for r in rows}
    assert own <= listed and {r["id"] for r in rows if not r["eligible"]} <= own   # every class of their caste is there; a closed one is never of another caste
    assert {r["id"] for r in rows if r["eligible"]} - own   # a class of another caste the desk would teach them now (a noble basic) is open and listed


def test_a_closed_class_says_what_it_needs_in_words(desk):
    world, content, person = desk
    rows = {r["id"]: r for r in session.reclass_view("p1")["rows"]}
    assert rows["archmage"]["reason"].startswith("Needs one of: Fire Mage level 25 (you have 0)")
    assert rows["blade_dancer"]["reason"] == "Needs Fighter level 10 (you have 0)"
    person.wealth = 5.0
    rows = {r["id"]: r for r in session.reclass_view("p1")["rows"]}
    assert rows["fire_mage"]["eligible"] is False and rows["fire_mage"]["reason"] == "Costs 40 coin (you have 5)"
    assert rows["archmage"]["reason"].endswith("Costs 100 coin (you have 5).".replace(".", "")) or "Costs 100 coin (you have 5)" in rows["archmage"]["reason"]


def test_the_list_agrees_with_the_desks_own_menu_rows(desk):
    world, content, person = desk
    open_ids = {r["id"] for r in session.reclass_view("p1")["rows"] if r["eligible"]}
    menu_ids = {e["target"] for e in player_menu(world, content, person) if e["action"] == "learn_class" and e["target"] and e["eligible"]}
    assert open_ids == menu_ids


def test_a_closed_class_card_can_be_read_and_an_unlisted_one_cannot(desk):
    world, content, person = desk
    card = session.reclass_view("p1", "archmage")
    assert card["preview"]["cls"] == "archmage" and card["preview"]["label"] == "Archmage" and card["preview"]["tree"]
    assert "error" in session.reclass_view("p1", "not_a_class")


def test_the_page_has_one_reclass_row_and_a_window_for_the_list():
    loc = (PLAYER_DIR / "screen_location.js").read_text(encoding="utf-8")
    assert "function deskRow" in loc and "action: 'reclass'" in loc and "deskHtml" not in loc
    assert "'reclass'" in loc.split("const CARDED", 1)[1].split("]", 1)[0]
    html = (PLAYER_DIR / "index.html").read_text(encoding="utf-8")
    assert 'id="win-reclass"' in html and "screen_reclass.js" in html
    assert "'win-reclass'" in (PLAYER_DIR / "shell.js").read_text(encoding="utf-8")
    js = (PLAYER_DIR / "screen_reclass.js").read_text(encoding="utf-8")
    assert "FILTER_FROM = 20" in js and "ArrowDown" in js and "reviewClassInfo" in js and "reviewLearn" in js
