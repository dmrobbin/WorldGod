"""G14 T25b: a caster can read the spells they know outside a fight. The Skills window's data (`session.tree_view`) lists each known spell with its line, level, mana, fact line, whether it
can be cast now and why not, sorted by line then level; the pack is untouched; the page draws the section."""
from pathlib import Path

import pytest

from worldgod import session

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"


@pytest.fixture
def mage():
    session.start(CONTENT_DIR, "g14-t25b", "none")
    session._state["characters"].clear()
    session._state["queued"].clear()
    made = session.create_character("p1", {"name": "Mira", "classes": ["arcanist", "fire_mage"], "level": 30})
    world, content = session.current()
    person = world.npcs[made["id"]]
    person.known_spells = ["fireball", "ice_nova", "spark_dart", "flame_lance"]
    yield world, content, person
    session._state["characters"].clear()
    session._state["queued"].clear()


def test_the_skills_window_lists_every_known_spell_by_line_then_level(mage):
    world, content, person = mage
    spells = session.tree_view("p1")["tree"]["spells"]
    assert [s["id"] for s in spells] == ["spark_dart", "fireball", "flame_lance", "ice_nova"]   # the class's lists in its order (arcanist, fire mage), then the rest; by name inside a level
    fire = next(s for s in spells if s["id"] == "fireball")
    assert fire["label"] == "Fireball" and fire["line_label"] == "Fire Mage" and fire["mp"] == 7 and fire["description"].endswith("Costs 7 mana.")
    assert fire["castable"] and fire["reason"] == "" and not fire["other_line"]


def test_a_spell_from_another_line_is_still_castable_and_says_so(mage):
    world, content, person = mage
    nova = next(s for s in session.tree_view("p1")["tree"]["spells"] if s["id"] == "ice_nova")
    assert nova["other_line"] and nova["castable"]


def test_without_a_spell_book_skill_each_spell_says_why_it_cannot_be_cast(mage):
    world, content, person = mage
    person.skills = [s for s in person.skills if not content.skills.get(s, {}).get("spell_picks")]
    tree = session.tree_view("p1")["tree"]
    assert not tree["has_spell_book"]
    assert tree["spells"] and all(not s["castable"] and s["reason"] == "Needs the Spell book skill." for s in tree["spells"])


def test_a_spell_above_the_level_says_which_level(mage):
    world, content, person = mage
    person.level = 1
    from worldgod.spells import level_needed
    tree = session.tree_view("p1")["tree"]
    late = [s for s in tree["spells"] if level_needed(content, s["id"]) > 1]
    assert all(not s["castable"] and s["reason"] == f"Needs level {s['level']}." for s in late)


def test_the_pack_rows_are_as_they_were(mage):
    world, content, person = mage
    person.inventory = {"scroll_fireball": 1, "book_ice_spear": 1}
    rows = {r["id"]: r for r in session.pack_view("p1", {})["rows"]}
    assert rows["scroll_fireball"]["blurb"].startswith("Casts Fireball once, in a fight, at no mana.")
    assert rows["book_ice_spear"]["step"]["label"] == "Read book of ice spear"   # the book keeps its Read action


def test_the_page_draws_the_spells_section():
    skills = (PLAYER_DIR / "screen_skills.js").read_text(encoding="utf-8")
    assert "spellsHtml(t)" in skills and "spell pick" in skills
