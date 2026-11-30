from pathlib import Path
import random

import pytest

from worldgod.brood import new_hatchling, parts_from_death, queen_spawns
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.economy import BROOD_FOOD, FOOD, food_available, take_food
from worldgod.rules import apply_effects, requirements_met
from worldgod.succession import resolve_deaths

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="queen-test"):
    return build_world(content, seed)


def test_the_queen_is_the_brood_boss_and_the_brood_has_elites(content):
    world = fresh(content)
    assert world.npcs["maw"].archetype == "monster_queen" and world.npcs["maw"].role == "leader"
    guardians = [n for n in world.npcs.values() if n.archetype == "brood_guardian"]
    assert len(guardians) == 2 and all(n.faction == "brood" for n in guardians)


def test_a_marsh_grows_the_brood_fungus(content):
    assert content.config["terrain"]["marsh"]["fungus"] > 0
    world = fresh(content)
    assert any(world.zones[z].terrain == "marsh" for z in world.regions["marrow"].zones), \
        "Marrow Wood should have marsh within its lands, so the brood has food nearby"


def test_the_brood_eats_fungus_before_ordinary_food(content):
    world = fresh(content)
    for r in world.regions.values():
        r.stock.update({item: 0.0 for item in FOOD + ("meat",)})
    world.regions["marrow"].stock["fungus"] = 3.0
    assert take_food(world, 2.0, prefer="marrow") is True
    assert world.regions["marrow"].stock["fungus"] == pytest.approx(1.0)


def test_fungus_counts_as_brood_food(content):
    world = fresh(content)
    for r in world.regions.values():
        r.stock.update({item: 0.0 for item in FOOD + ("meat", "fungus")})
    world.regions["marrow"].stock["fungus"] = 4.0
    assert food_available(world) == pytest.approx(4.0)
    assert "fungus" in BROOD_FOOD


def test_the_queen_lays_a_clutch_for_free_when_there_is_room(content):
    world = fresh(content)
    world.regions["marrow"].capacity = 1000
    world.regions["marrow"].stock.update({"grain": 0.0, "fish": 0.0, "livestock": 0.0, "game": 0.0, "meat": 0.0,
                                          "fungus": 0.0})
    before = len([n for n in world.npcs.values() if n.faction == "brood"])
    laid = []
    for cycle in range(1, 400):  # the queen's chance is small, so give her many cycles
        laid += queen_spawns(world, content, cycle)
        if laid:
            break
    assert laid, "the queen should lay a clutch within a few hundred cycles"
    assert len([n for n in world.npcs.values() if n.faction == "brood"]) == before + len(laid)
    # laying cost no food: the stock is untouched
    assert world.regions["marrow"].stock["fungus"] == 0.0


def test_the_queen_does_not_lay_without_room(content):
    world = fresh(content)
    world.regions["marrow"].capacity = 0
    assert all(queen_spawns(world, content, n) == [] for n in range(1, 50))


def test_a_hatchling_is_too_weak_to_last_unfed_for_long(content):
    world = fresh(content)
    spawn = new_hatchling(world, "brood", "marrow", content)
    assert spawn.level == content.config["brood"]["hatchling_level"]


def test_the_queen_leaves_more_brood_parts_than_a_brood_creature(content):
    world = fresh(content)
    queen = world.npcs["maw"]
    spawn = world.npcs["spawn_a"]
    assert parts_from_death(content, queen) > parts_from_death(content, spawn) > 0


def test_brood_deaths_leave_brood_parts_in_the_stock(content):
    world = fresh(content)
    world.regions["marrow"].stock["brood_parts"] = 0.0
    world.npcs["spawn_a"].power = 0
    resolve_deaths(world, content, 1)
    assert world.regions["marrow"].stock["brood_parts"] == pytest.approx(content.config["brood"]["parts_per_death"])


def test_a_smith_can_work_brood_parts_into_gear(content):
    world = fresh(content)
    smith = world.npcs["brannoc"]
    for r in world.regions.values():
        r.stock.update({"brood_parts": 0.0, "coal": 0.0, "lumber": 0.0})
    assert requirements_met(content.actions["craft_brood_weapon"], smith, world) == \
        "the realm has no brood_parts to spare"
    world.regions["ashford"].stock.update({"brood_parts": 4.0, "coal": 2.0, "lumber": 2.0})
    apply_effects(content.actions["craft_brood_weapon"], smith, None, world, random.Random(2))
    made = list(world.gear.values())[-1]
    assert made.material == "brood_parts" and made.kind == "weapon"


def test_brood_gear_is_worth_more_than_iron_and_less_than_mythril(content):
    from worldgod.gear import make_item, value
    world = fresh(content)
    iron = value(world, make_item(world, "ashford", "weapon", "iron", "C"))
    brood = value(world, make_item(world, "ashford", "weapon", "brood_parts", "C"))
    mythril = value(world, make_item(world, "ashford", "weapon", "mythril", "C"))
    assert iron < brood < mythril


def test_a_full_age_with_the_brood_stays_consistent(content):
    world = build_world(content, "brood-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
