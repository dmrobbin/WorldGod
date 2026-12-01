"""The character builder: start at level 1, level up, reclass with a trainer, and fight with allies."""
from pathlib import Path

import pytest

from worldgod.builder import Builder, basic_classes, trainer_id, valid_classes
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_a_character_starts_at_level_one_in_a_basic_class(content):
    b = Builder(content, "Hero", basic_classes(content)[0])
    assert b.state()["level"] == 1
    with pytest.raises(ValueError):
        Builder(content, "Hero", "warlock")


def test_every_valid_class_has_a_trainer(content):
    b = Builder(content, "Hero", "swordsman")
    for cls in valid_classes(content):
        assert trainer_id(cls) in b.world.npcs
        assert b.world.npcs[trainer_id(cls)].cls == cls


def test_a_level_up_reports_the_stat_change(content):
    b = Builder(content, "Hero", "swordsman")
    report = b.level_up()
    assert report["level_from"] == 1 and report["level_to"] == 2
    assert set(report["stats"]) == {"STR", "DEX", "CON", "INT", "WIS", "CHA"}


def test_a_reclass_needs_prerequisites_and_the_trainer_and_drops_to_the_reset_level(content):
    b = Builder(content, "Hero", "swordsman")
    for _ in range(10):
        b.level_up()
    options = {o["class"]: o for o in b.reclass_options()}
    unreachable = [c for c, o in options.items() if not o["available"]]
    assert unreachable, "some classes should be greyed out"
    assert all(o["reason"] for c, o in options.items() if not o["available"])
    open_class = next(o for o in options.values() if o["available"])
    report = b.reclass(open_class["class"], open_class["trainer"])
    assert report["level_to"] == content.config["progression"]["reset_level"]
    assert report["retained"] == 1.0


def test_a_fight_takes_up_to_three_allies_at_this_level(content):
    b = Builder(content, "Hero", "swordsman")
    for _ in range(4):
        b.level_up()
    match = b.fight(3)
    assert len(match.party) == 4
    assert match.your_key == b.person.id
    with pytest.raises(ValueError):
        b.fight(4)
