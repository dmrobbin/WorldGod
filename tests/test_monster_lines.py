"""Monsters evolve along a line: they store bio-mass from food, and spend it once the stage's requirements are met.
The line here is a test line, added in memory: the shipped monsters.yaml stays empty until lines are designed."""
from pathlib import Path

import pytest

from worldgod import brood, economy, monsters
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content
from worldgod.mana import max_mana
from worldgod.skills import passive_total

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"

LINE = {"label": "Test brood", "stages": [
    {"id": "larva", "label": "Larva", "cost": 0, "essence": 6,
     "skills": [{"id": "nip", "label": "Nip", "kind": "active", "ability": "power_strike", "mp": 2, "gear": "any",
                 "description": "A quick bite."}]},
    {"id": "drone", "label": "Drone", "cost": 3, "requires": {"level": 2, "stats": {"STR": 5}, "age": 2},
     "essence": 12, "growth": {"STR": 3},
     "skills": [{"id": "hard_shell", "label": "Hard Shell", "kind": "passive", "effect": {"defence": 0.1},
                 "gear": "any", "description": "A hard shell that turns blows."}]},
]}


def setup(seed="monsters"):
    content = load_content(CONTENT_DIR)
    content.monsters["test"] = LINE
    monsters.merge_into_skills({"test": LINE}, content.skills)
    world = build_world(content, seed)
    person = next(iter(world.npcs.values()))
    person.level = 1
    person.stats = {"STR": 4.0, "DEX": 10.0, "CON": 10.0, "INT": 10.0, "WIS": 10.0, "CHA": 10.0}
    person.biomass = 0.0
    monsters.start_line(content, person, "test", cycle=0)
    return content, world, person


def test_the_shipped_monster_file_loads_as_lines():
    assert isinstance(load_content(CONTENT_DIR).monsters, dict)


def test_feeding_turns_food_into_bio_mass():
    content, world, person = setup()
    monsters.feed(content, [person], 2)
    assert person.biomass == pytest.approx(2 * content.config["monsters"]["biomass_per_food"])


def test_a_monster_waits_for_its_bio_mass_level_stats_and_age():
    content, world, person = setup()
    nxt = monsters.next_stage(content, person)
    reasons = monsters.unmet(content, person, nxt, cycle=1)
    assert any("bio-mass" in r for r in reasons)
    assert "level 2" in reasons and "STR above 5" in reasons
    assert any("more cycles" in r for r in reasons)
    person.biomass = 5.0
    monsters.evolve_monsters(world, content, cycle=1)
    assert person.stage == "larva"  # level and stats not yet met


def test_evolving_spends_bio_mass_and_grows_the_monster():
    content, world, person = setup()
    person.biomass = 5.0
    person.level = 2
    person.stats["STR"] = 6.0
    monsters.evolve_monsters(world, content, cycle=2)
    assert person.stage == "drone"
    assert person.biomass == pytest.approx(2.0)  # 5 less the cost of 3
    assert person.stats["STR"] == pytest.approx(9.0)  # growth of 3
    assert "hard_shell" in person.skills


def test_a_stages_skills_work_through_the_fight_engine():
    content, world, person = setup()
    assert "nip" in person.skills
    combatant = combatant_of_person(world, person)
    assert "power_strike" in combatant.abilities  # the active skill's ability
    person.biomass = 5.0
    person.level = 2
    person.stats["STR"] = 6.0
    monsters.evolve_monsters(world, content, cycle=2)
    person.active_skills = ["hard_shell"]
    assert passive_total(world, person, "defence") == pytest.approx(0.1)


def test_essence_is_the_stage_pool():
    content, world, person = setup()
    assert max_mana(content, person, world) == pytest.approx(6.0)
    person.biomass = 5.0
    person.level = 2
    person.stats["STR"] = 6.0
    monsters.evolve_monsters(world, content, cycle=2)
    assert max_mana(content, person, world) == pytest.approx(12.0)


def test_the_brood_feeds_its_monsters():
    content, world, person = setup()
    person.faction = "brood"
    for region in world.regions.values():
        region.stock = {item: 100.0 for item in economy.FOOD + economy.BROOD_FOOD}
    economy._feed_brood(world, content, 1)
    assert person.biomass == pytest.approx(content.config["brood"]["upkeep"]
                                           * content.config["monsters"]["biomass_per_food"])


def test_hatchlings_join_the_default_line():
    content, world, person = setup()
    content.config["monsters"]["default_line"] = "test"
    hatchling = brood.new_hatchling(world, "brood", next(iter(world.regions)), content)
    assert hatchling.monster_line == "test" and hatchling.stage == "larva"
    assert "nip" in hatchling.skills


def test_problems_in_a_line_are_reported():
    content, world, person = setup()
    bad = {"label": "Bad", "stages": [
        {"id": "a", "cost": 2, "skills": []},
        {"id": "a", "cost": 1, "skills": [
            {"id": "x", "kind": "active", "ability": "no_such_ability", "mp": 1},
            {"id": "y", "kind": "passive", "effect": {"luck": 0.1}},
        ]},
    ]}
    text = " | ".join(monsters.problems({"bad": bad}, content))
    assert "stage ids repeat" in text and "first stage costs nothing" in text
    assert "no_such_ability" in text and "unknown effect luck" in text
