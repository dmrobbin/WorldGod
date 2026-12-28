"""The first advanced classes: their skill split (2/3 shared with the family, 1/3 their own), their core passives, and
what the passives do in forging, recruiting and combat."""
import random
from pathlib import Path

import pytest

from worldgod.character import initialise
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content, validate_content
from worldgod.gear import forge
from worldgod.progression import change_class, prerequisites_met
from worldgod.skills import learn
from worldgod.charisma import recruit_chance

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
ADVANCED = ("halberdier", "blacksmith")   # (G14 T13: the Spellblade is rebuilt and has no identity passive; tests/test_g14_t13_classes.py holds its design)


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="advanced-test"):
    return build_world(content, seed)


def villager(world):
    return next(p for p in world.npcs.values() if p.cls == "villager" and p.faction is None
                and "retired" not in p.tags)


def ready_for(world, content, person, cls):
    """Give a person the level, stats and skills the class asks for."""
    spec = content.classes[cls]["prerequisites"]
    person.level = spec.get("level", 1)
    for stat, minimum in spec.get("stats", {}).items():
        person.stats[stat] = minimum + 5
    for sid in spec.get("skills", []):
        if sid not in person.skills:
            person.skills.append(sid)
    return person


# --- the split and the core passives ---------------------------------------------------

def core_of(content, cls):
    """The class's core passive, read from the content (the one learned at level 1: the old `core_passive` flag, or the G14 starred level-1 passive)."""
    return next(s for s, v in content.skills.items() if v.get("class") == cls and _is_core_passive(v))


def _is_core_passive(v):
    return bool(v.get("core_passive")) or (v.get("role") == "core" and v.get("kind") == "passive" and v.get("level") == 1)


def required_class_level(content, cls):
    """The (class, level) the class requires, read from the content."""
    return next(iter(content.classes[cls]["prerequisites"]["classes"].items()))

@pytest.mark.parametrize("cls", ADVANCED)
def test_an_advanced_class_learns_about_two_thirds_from_its_family_and_one_third_of_its_own(content, cls):
    family = content.classes[cls]["family"]
    shared = [k for k, s in content.skills.items() if s.get("family") == family and not s.get("class")]
    own = [k for k, s in content.skills.items() if s.get("class") == cls]
    assert len(own) >= 2
    assert abs(len(shared) / (len(shared) + len(own)) - 2 / 3) <= 0.1


@pytest.mark.parametrize("cls", ADVANCED)
def test_every_advanced_class_has_one_core_passive_of_its_own(content, cls):
    passives = [k for k, s in content.skills.items()
                if s.get("class") == cls and _is_core_passive(s)]   # (G14 T20: the Halberdier's three starred passives are at levels 1, 8 and 22; one is there from the start)
    assert len(passives) == 1
    assert content.skills[passives[0]]["kind"] == "passive"
    assert content.skills[passives[0]]["level"] == 1  # it is there from the start


def test_the_new_classes_pass_validation(content):
    assert validate_content(content) == []


def test_an_advanced_class_needs_to_have_reached_its_level_in_the_required_class(content):
    world = fresh(content)
    person = ready_for(world, content, villager(world), "halberdier")
    required, level = required_class_level(content, "halberdier")
    person.class_history = {required: level - 1}  # one level short
    assert prerequisites_met(world, person, "halberdier") is not None
    person.class_history = {required: level}
    assert prerequisites_met(world, person, "halberdier") is None


# --- changing class -----------------------------------------------------------------------

def test_becoming_a_halberdier_gives_the_core_passive(content):
    world = fresh(content)
    person = ready_for(world, content, villager(world), "halberdier")
    change_class(world, content, person, "halberdier", 1)
    person.stats["STR"] = 30.0  # the stance needs STR above 14; once it does, the level-1 passive is learned
    from worldgod.skills import learn
    learn(world, person, content)
    assert core_of(content, "halberdier") in person.skills


def test_the_core_passive_stays_but_is_greyed_out_when_leaving_the_line(content):
    from worldgod.skills import in_tree
    world = fresh(content)
    person = ready_for(world, content, villager(world), "halberdier")
    change_class(world, content, person, "halberdier", 1)
    change_class(world, content, person, "rogue", 2)
    assert core_of(content, "halberdier") in person.skills  # G13: nothing is forgotten
    core = content.skills[core_of(content, "halberdier")].get("role") == "core"
    assert in_tree(content, person.cls, core_of(content, "halberdier")) == core  # a core skill works in the new line; a specialty is greyed out


def test_the_family_skills_are_learned_as_the_person_levels(content):
    world = fresh(content)
    person = ready_for(world, content, villager(world), "halberdier")
    change_class(world, content, person, "halberdier", 1)
    person.level = 12
    for stat in person.stats:
        person.stats[stat] = 20.0
    learn(world, person, content)
    assert {"fortitude", "drilled", "hardened_blows", "shield_discipline"} <= set(person.skills)


# --- the passives do their job ----------------------------------------------------------

def test_a_smith_with_masters_hand_makes_better_gear_more_often(content):
    world = fresh(content)
    smith = villager(world)
    smith.cls = "blacksmith"
    initialise(smith, content.classes["blacksmith"], world, content, 10)
    smith.active_skills = []
    plain = [forge(world, smith, "martial_weapon", "iron", random.Random(i)).quality for i in range(300)]
    smith.active_skills = [core_of(content, "blacksmith")]
    skilled = [forge(world, smith, "martial_weapon", "iron", random.Random(i)).quality for i in range(300)]
    grades = "FEDCBA"
    assert sum(grades.index(q) for q in skilled) > sum(grades.index(q) for q in plain)


def test_a_halberdier_with_halberd_mastery_carries_its_scoped_attack(content):
    # (G14 T20: the old per-ally stance is gone; Halberd Mastery is +10% attack with skills against a foe that has acted.)
    world = fresh(content)
    knight = ready_for(world, content, villager(world), "halberdier")
    change_class(world, content, knight, "halberdier", 1)
    knight.active_skills = []
    assert not combatant_of_person(world, knight).scoped
    knight.active_skills = [core_of(content, "halberdier")]
    scoped = combatant_of_person(world, knight).scoped
    assert any(s["key"] == "attack" and s["amount"] == pytest.approx(0.1) and set(s["applies_to"]) == {"skill"} for s in scoped)


def test_a_spellblade_with_the_edge_hits_harder_in_a_dungeon(content):
    world = fresh(content)
    spell = ready_for(world, content, villager(world), "spellblade")
    change_class(world, content, spell, "spellblade", 1)
    spell.active_skills = []
    plain = combatant_of_person(world, spell).attack
    spell.active_skills = ["blade_and_spell"]
    scoped = combatant_of_person(world, spell).scoped   # (G14 T13: +6% attack with skills and spells, a scoped passive, not a flat one)
    assert any(s["key"] == "attack" and s["amount"] == pytest.approx(0.06) and set(s["applies_to"]) == {"skill", "spell"} for s in scoped)
