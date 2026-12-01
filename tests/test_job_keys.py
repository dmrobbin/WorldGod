"""Job skills: the effects that let a non-combat class's skills do its work, and the tailor's recipes."""
import random
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.model import NPC
from worldgod.rules import apply_effects

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def worker(world, skill_id, effect):
    """A person who has one switched-on passive with the given effect."""
    CONTENT.skills[skill_id] = {"class": "villager", "level": 1, "kind": "passive", "gear": "any", "mp": 0,
                                "label": skill_id, "effect": effect}
    person = NPC(id=f"w-{skill_id}", name="Worker", faction=None, region="capital", archetype="farmer",
                 protected=False, cls="villager")
    world.npcs[person.id] = person
    person.skills = [skill_id]
    person.active_skills = [skill_id]
    return person


@pytest.fixture
def world():
    w = build_world(CONTENT, "job-keys")
    yield w
    for sid in [s for s in CONTENT.skills if s.startswith("test_")]:
        del CONTENT.skills[sid]


def test_brew_yield_makes_more_from_the_same_brew(world):
    person = worker(world, "test_brew", {"brew_yield": 0.5})
    person.inventory = {}
    apply_effects({"label": "brew", "effects": {"brew": {"item": "healing_potion", "qty": 2}}}, person, None, world, random.Random(1))
    assert person.inventory["healing_potion"] == pytest.approx(3.0)


def test_muster_strength_drills_more_into_the_ranks(world):
    person = worker(world, "test_muster", {"muster_strength": 0.5})
    before = person.power
    apply_effects({"label": "muster", "tags": ["recruit"], "effects": {"power": 1}}, person, None, world, random.Random(1))
    assert person.power - before == pytest.approx(1.5)


def test_a_power_effect_outside_a_muster_is_not_changed(world):
    person = worker(world, "test_muster2", {"muster_strength": 0.5})
    before = person.power
    apply_effects({"label": "other", "tags": ["economy"], "effects": {"power": 1}}, person, None, world, random.Random(1))
    assert person.power - before == pytest.approx(1.0)


def test_the_tailor_makes_cloth_items_and_no_others_of_its_own():
    tailor = CONTENT.archetypes["tailor"]["actions"]
    assert len(tailor) == len(set(tailor))  # no recipe listed twice
    for rid in ("craft_cloak", "craft_robe", "craft_wool_belt", "craft_wool_gauntlets"):
        assert rid in tailor, rid
    assert "craft_wool_belt" not in CONTENT.archetypes["blacksmith"]["actions"]
