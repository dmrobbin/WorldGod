"""The settled combat rules: the death chance falls with each reclass, speed is a blend of DEX and WIS, and mana that is
not reserved comes back on rest."""
from pathlib import Path

import pytest

from worldgod.combat import combatant_of_person, speed_of
from worldgod.content import build_world, load_content
from worldgod.expedition import death_chance
from worldgod.mana import pool, rest, reserved
from worldgod.progression import change_class

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="rules-test"):
    return build_world(content, seed)


def a_villager(world):
    return next(p for p in world.npcs.values() if p.cls == "villager" and p.faction is None
                and "retired" not in p.tags)


# --- death ----------------------------------------------------------------------------------

def test_a_person_who_has_never_reclassed_has_a_one_in_three_chance_of_dying(content):
    world = fresh(content)
    person = a_villager(world)
    assert person.reclasses == 0
    assert death_chance(content, person) == pytest.approx(1 / 3, abs=1e-3)


def test_one_reclass_gives_one_in_five(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "healer", 1)
    assert person.reclasses == 1
    assert death_chance(content, person) == pytest.approx(1 / 5)


def test_two_reclasses_give_one_in_six(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "healer", 1)
    change_class(world, content, person, "hunter", 2)
    assert death_chance(content, person) == pytest.approx(1 / 6)


def test_the_pinnacle_is_harder_to_kill_than_the_rookie(content):
    world = fresh(content)
    rookie = a_villager(world)
    veteran = next(p for p in world.npcs.values() if p.cls == "villager" and p is not rookie
                   and p.faction is None and "retired" not in p.tags)
    veteran.reclasses = 6
    assert death_chance(content, veteran) < death_chance(content, rookie)


# --- speed ----------------------------------------------------------------------------------

def test_speed_is_a_blend_of_dexterity_and_wisdom(content):
    world = fresh(content)
    person = a_villager(world)
    person.stats = {s: 0.0 for s in person.stats}
    person.stats["DEX"] = 10.0
    person.stats["WIS"] = 0.0
    weights = content.config["combat"]["speed_stats"]
    assert speed_of(world, person) == pytest.approx(10.0 * weights["DEX"])
    person.stats["WIS"] = 10.0
    assert speed_of(world, person) == pytest.approx(10.0 * weights["DEX"] + 10.0 * weights["WIS"])


def test_a_fighter_takes_the_blended_speed_into_a_fight(content):
    world = fresh(content)
    person = a_villager(world)
    assert combatant_of_person(world, person).speed == pytest.approx(speed_of(world, person))


# --- mana returns on rest --------------------------------------------------------------------

def test_a_rest_returns_all_mana_that_is_not_reserved(content):
    world = fresh(content)
    person = a_villager(world)
    person.mp = 0.0
    rest(world, person)
    assert person.mp == pytest.approx(pool(world, person))


def test_a_rest_does_not_give_back_mana_that_a_passive_has_reserved(content):
    world = fresh(content)
    person = a_villager(world)
    person.active_skills = ["spell_shield"]  # a passive that keeps mana reserved while it is on
    person.mp = 0.0
    rest(world, person)
    assert person.mp == pytest.approx(pool(world, person))
    from worldgod.mana import max_mana
    assert reserved(world, person) > 0
    assert person.mp + reserved(world, person) <= max_mana(content, person, world) + 1e-9
