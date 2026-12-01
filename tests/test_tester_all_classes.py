"""The tester can build and fight with every human class, from every caste, at its own tier."""
import random
from pathlib import Path

import pytest

from worldgod.content import load_content
from worldgod.creation import build
from worldgod.tester import adventurer_classes, build_match

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")
CLASSES = adventurer_classes(CONTENT)


def test_every_human_caste_is_in_the_tester_pool():
    castes = {CONTENT.classes[c].get("caste") for c in CLASSES}
    assert castes == {"combat", "noble", "laborer"}
    assert "brood_spawn" not in CLASSES and "monster_queen" not in CLASSES


@pytest.mark.parametrize("cls", CLASSES)
def test_a_party_member_of_each_class_builds_and_joins_a_match(cls):
    world, person, _ = build(CONTENT, {"name": "T", "classes": [cls], "level": 25})
    match = build_match(CONTENT, world, [person], person.id, f"tester-{cls}", random.Random(cls))
    assert match.party and match.foes
    assert match.combatants[person.id].max_hp > 0
