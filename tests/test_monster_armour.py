"""Monster armour: flat armour from body parts and from evolutions, counted in the fight."""
from pathlib import Path

import pytest

from worldgod.brood import new_hatchling
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content
from worldgod.monsters import armour_from_growth, mutation_problems

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def marrow(seed="monster-armour"):
    world = build_world(CONTENT, seed)
    creature = new_hatchling(world, CONTENT.config["factions"]["roles"]["monsters"], "marrow", CONTENT)
    creature.monster_line = "marrow_brood"
    creature.stage = CONTENT.monsters["marrow_brood"]["stages"][0]["id"]
    return world, creature


def test_armour_per_evolution_is_configured():
    assert CONTENT.config["monsters"]["armour_per_evolution"] == 0.5


def test_each_evolution_adds_armour_per_evolution():
    world, creature = marrow()
    assert armour_from_growth(CONTENT, creature) == 0.0
    creature.evolutions = 2
    assert armour_from_growth(CONTENT, creature) == pytest.approx(1.0)  # two evolutions


def test_an_evolution_armour_shows_up_in_the_fight():
    world, creature = marrow()
    before = combatant_of_person(world, creature).armour
    creature.evolutions = 2
    after = combatant_of_person(world, creature).armour
    assert after - before == pytest.approx(1.0)


def test_a_flat_armour_mutation_adds_its_armour_in_the_fight():
    world, creature = marrow()
    before = combatant_of_person(world, creature).armour
    CONTENT.mutations["test_flat_plate"] = {"label": "Test plate", "family": "brood", "slot": "torso", "trigger": "passive",
                                            "effect": {"armour_flat": 0.8}}
    try:
        creature.mutations = {"torso": "test_flat_plate"}
        after = combatant_of_person(world, creature).armour
    finally:
        del CONTENT.mutations["test_flat_plate"]
    assert after - before == pytest.approx(0.8)


def test_the_mutation_check_accepts_flat_armour():
    assert mutation_problems(CONTENT) == []


def test_the_evolution_count_keeps_counting_across_a_rebirth():
    from worldgod.monsters import rebirth
    world, creature = marrow()
    creature.evolutions = 2
    creature.stage = CONTENT.monsters["marrow_brood"]["stages"][-1]["id"]
    rebirth(CONTENT, creature, cycle=3)
    assert armour_from_growth(CONTENT, creature) == pytest.approx(1.0)
