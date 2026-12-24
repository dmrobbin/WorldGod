"""A player's monster is shown as its species wherever a human is shown as their class: the Level Up screen and the fall screen say "Evil Chicken", never
"Brood Spawn" (the class every line monster lives under, monsters.py)."""
from pathlib import Path

import pytest

from worldgod import fall, levelup, monster_player as mp, monsters
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _chick(content, seed):
    world = build_world(content, seed)
    person, _ = mp.make_monster(world, content, {"line": "chick", "name": "Cluck"}, "p1-character-1", "capital", "p1")
    return world, person


def _level_up(world, content, person):
    before = levelup.snapshot(world, content, person)
    person.level += 1
    levelup.note_after(world, content, person, before)
    return levelup.record(world, content, person.id)


def test_the_level_up_screen_names_a_monster_by_its_species(content):
    world, person = _chick(content, "kind-1")
    shown = _level_up(world, content, person)
    assert person.cls == "brood_spawn" and shown["class_label"] == mp.species_name(content, person) and "Brood" not in shown["class_label"]


def test_after_evolving_the_level_up_screen_names_the_new_species(content):
    world, person = _chick(content, "kind-2")
    line = content.monsters["evil_chicken"]
    monsters.branch(content, person, "evil_chicken", line["stages"][0], world.cycle)
    assert _level_up(world, content, person)["class_label"] == "Evil Chicken"


def test_the_fall_screen_names_a_monster_by_its_species(content):
    world, person = _chick(content, "kind-3")
    if not fall.begin(world, content, person, "road", "beaten", "You were beaten."):
        pytest.skip("this world does not put the made monster at a wheel")
    assert fall.view(world, content, person)["class"] == mp.species_name(content, person)
