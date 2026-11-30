"""A class can belong to several families, and a class that requires a skill from a family inherits that family."""
import copy
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.skills import available_to

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_a_class_with_two_families_gets_the_core_skills_of_both(content):
    content.classes["test_spellsword"] = copy.deepcopy(content.classes["conjurer"])
    content.classes["test_spellsword"]["family"] = ["arcane", "martial"]
    content.classes["test_spellsword"].pop("prerequisites", None)
    _families_again(content)
    world = build_world(content, "multi")
    person = next(iter(world.npcs.values()))
    person.cls = "test_spellsword"
    assert available_to(content, person, "fortitude")  # a martial core skill
    assert available_to(content, person, "attunement")  # an arcane core skill


def test_a_required_skill_passes_its_family_to_the_new_class(content):
    # shield_discipline is a martial core skill; a class that requires it joins the martial family
    content.classes["test_heir"] = copy.deepcopy(content.classes["conjurer"])
    content.classes["test_heir"]["family"] = "arcane"
    content.classes["test_heir"]["prerequisites"] = {"skills": ["shield_discipline"]}
    _families_again(content)
    assert set(content.classes["test_heir"]["families"]) == {"arcane", "martial"}
    world = build_world(content, "inherit")
    person = next(iter(world.npcs.values()))
    person.cls = "test_heir"
    assert available_to(content, person, "fortitude")


def _families_again(content):
    from worldgod.content import _families
    _families(content.classes, content.skills)
