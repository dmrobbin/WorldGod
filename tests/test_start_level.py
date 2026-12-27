"""A player's character starts at level 1 (docs/PLAYTEST_FIXES.md, P3). A level-1 person with average stats has power exactly at the death threshold, so death is
power BELOW it (succession.doomed): the new character is alive, acts and survives a day, and any loss of power still kills them."""
from pathlib import Path

import pytest

from worldgod import creation, session
from worldgod.content import build_world, load_content
from worldgod.model import NPC
from worldgod.succession import doomed

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def test_a_new_character_is_level_one_and_survives_a_day():
    session.start(CONTENT_DIR, "level-one", "none")
    session._state["characters"].clear()
    world, content = session.current()
    made = session.create_character("p1", {"name": "Tess", "classes": ["arcanist"]})
    hero = world.npcs[made["id"]]
    assert creation.START_LEVEL == 1 and hero.level == 1
    assert hero.power == content.config["succession"]["death_power"], "level 1 stands exactly on the threshold"
    assert not doomed(content, hero)
    hero.pending_picks = []   # the Arcanist's level 1 Spell Book offers two spells (G14 T12); a prompt would stop the days from running
    session.set_mode("world")
    session.advance(260)  # a day and a bit: the daily resolve_deaths has run
    assert hero.id in world.npcs and hero.id not in world.dead
    session._state["characters"].clear()


def test_any_loss_of_power_below_the_threshold_still_kills(content):
    world = build_world(content, "level-one-death")
    person = next(iter(world.npcs.values()))
    person.controlled_by = ""
    person.power = content.config["succession"]["death_power"]
    assert not doomed(content, person)
    person.power -= 0.01
    assert doomed(content, person)
