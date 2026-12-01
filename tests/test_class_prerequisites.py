"""A class can require the class a person is in now (prerequisites.classes), for example a Voidweaver needs a Warlock."""
import copy
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.progression import prerequisites_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_a_class_that_needs_another_class_checks_the_history_of_levels(content):
    content.classes["test_heir"] = copy.deepcopy(content.classes["halberdier"])
    content.classes["test_heir"]["prerequisites"] = {"level": 1, "classes": {"halberdier": 4}}
    world = build_world(content, "class-prereq")
    person = next(iter(world.npcs.values()))
    person.level = 5
    person.cls = "halberdier"
    assert prerequisites_met(world, person, "test_heir") is None  # the current class counts
    person.cls = "villager"
    person.class_history = {"halberdier": 3}
    assert prerequisites_met(world, person, "test_heir") == "needs to reach level 4 as a halberdier"
    person.class_history = {"halberdier": 4}
    assert prerequisites_met(world, person, "test_heir") is None  # once reached, it stays reached


def test_a_missing_required_class_is_reported(content):
    content.classes["test_heir"] = copy.deepcopy(content.classes["halberdier"])
    content.classes["test_heir"]["prerequisites"] = {"classes": {"no_such_class": 1}}
    from worldgod.content import validate_content
    assert any("no_such_class" in e for e in validate_content(content))
