from pathlib import Path
import random

import pytest

from worldgod.content import build_world, load_content
from worldgod.gear import worn, describe, drop_all, equip, forge, make_item, quality_cap, roll_quality, sell, value
from worldgod.rules import apply_effects, requirements_met
from worldgod.succession import resolve_deaths

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content):
    return build_world(content, "gear-test")


def test_guards_start_equipped(content):
    world = fresh(content)
    assert worn(world, "edda", "right_hand") is not None and worn(world, "edda", "torso") is not None


def test_a_higher_grade_of_the_same_material_is_worth_more(content):
    world = fresh(content)
    low = make_item(world, "capital", "weapon", "iron", "F")
    high = make_item(world, "capital", "weapon", "iron", "A")
    assert value(world, high) > value(world, low)


def test_poor_workmanship_takes_value_away(content):
    world = fresh(content)
    base = content.config["gear"]["materials"]["iron"]["weapon"]
    poor = make_item(world, "capital", "weapon", "iron", "F")
    assert value(world, poor) < base


def test_mythril_is_worth_more_than_iron_at_the_same_grade(content):
    world = fresh(content)
    iron = make_item(world, "capital", "weapon", "iron", "C")
    mythril = make_item(world, "capital", "weapon", "mythril", "C")
    assert value(world, mythril) > value(world, iron)


def test_a_smith_is_capped_by_level(content):
    assert quality_cap(content, 1) == "F"
    assert quality_cap(content, 10) == "D"
    assert quality_cap(content, 30) == "A"


def test_rolled_quality_never_beats_the_cap(content):
    rng = random.Random(3)
    for _ in range(200):
        grade = roll_quality(content, "D", rng)
        assert "FEDCBA".index(grade) <= "FEDCBA".index("D")


def test_a_low_level_smith_cannot_work_mythril(content):
    world = fresh(content)
    smith = world.npcs["brannoc"]  # level 10; mythril needs 14
    for region in world.regions.values():
        region.stock.update({"mythril": 10.0, "coal": 5.0, "lumber": 5.0})
    assert requirements_met(content.actions["craft_mythril_weapon"], smith, world) == \
        "not skilled enough to work this metal"


def test_forging_mythril_needs_mythril_in_stock(content):
    world = fresh(content)
    smith = world.npcs["brannoc"]
    smith.level = 14
    for region in world.regions.values():
        region.stock.update({"mythril": 0.0, "coal": 5.0, "lumber": 5.0})
    assert requirements_met(content.actions["craft_mythril_weapon"], smith, world) == \
        "the realm has no mythril to spare"


def test_a_mythril_weapon_is_forged_from_mythril(content):
    world = fresh(content)
    smith = world.npcs["brannoc"]
    smith.level = 30  # masterwork-capable
    world.regions["ashford"].stock.update({"mythril": 4.0, "coal": 2.0, "lumber": 2.0})
    apply_effects(content.actions["craft_mythril_weapon"], smith, None, world, random.Random(1))
    made = list(world.gear.values())[-1]
    assert made.material == "mythril" and made.kind == "weapon"
    assert world.regions["ashford"].stock["mythril"] == pytest.approx(2.0)


def test_a_fallen_person_leaves_their_gear_on_the_ground(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    edda.power = 0
    resolve_deaths(world, content, 1)
    assert worn(world, "edda", "right_hand") is None
    lying = [g for g in world.gear.values() if g.region == "capital" and g.owner is None]
    assert {g.kind for g in lying} >= {"weapon", "armor"}


def test_a_guard_takes_up_the_best_piece_lying_in_the_region(content):
    world = fresh(content)
    osric = world.npcs["osric"]
    for item in world.gear.values():  # osric drops his own gear first
        if item.owner == "osric":
            item.owner = None
    make_item(world, "capital", "weapon", "iron", "A")
    make_item(world, "capital", "weapon", "iron", "E")
    make_item(world, "capital", "armor", "iron", "D")
    apply_effects(content.actions["arm_up"], osric, None, world, random.Random(0))
    assert worn(world, "osric", "right_hand").quality == "A"
    assert worn(world, "osric", "torso") is not None


def test_nothing_to_take_up_means_the_action_is_not_offered(content):
    world = fresh(content)
    osric = world.npcs["osric"]
    for item in world.gear.values():
        if item.owner == "osric":
            item.owner = None
    for item in list(world.gear.values()):
        if item.owner is None:
            del world.gear[item.id]
    assert requirements_met(content.actions["arm_up"], osric, world) == "there is nothing lying here to take up"


def test_selling_takes_the_least_valuable_piece_and_pays_its_worth(content):
    world = fresh(content)
    for item in list(world.gear.values()):
        if item.owner is None:
            del world.gear[item.id]
    low = make_item(world, "capital", "weapon", "iron", "E")
    make_item(world, "capital", "weapon", "iron", "A")
    coin = sell(world, "capital", "weapon")
    assert coin == pytest.approx(value(world, low))
    assert low.id not in world.gear


def test_selling_needs_a_surplus_lying_about(content):
    world = fresh(content)
    for item in list(world.gear.values()):
        if item.owner is None:
            del world.gear[item.id]
    assert requirements_met(content.actions["sell_weapons"], world.npcs["brannoc"], world) == \
        "not enough weapons lying about here"


def test_forge_gives_an_item_a_quality_and_region(content):
    world = fresh(content)
    smith = world.npcs["brannoc"]
    item = forge(world, smith, "armor", "iron", random.Random(5))
    assert item.region == smith.region and item.owner is None and item.kind == "armor"
    assert describe(world, item).startswith(item.quality)


def test_drop_all_only_moves_the_persons_own_gear(content):
    world = fresh(content)
    other = make_item(world, "ashford", "weapon", "iron", "C")
    dropped = drop_all(world, world.npcs["edda"])
    assert dropped and other.owner is None and other.region == "ashford"


def test_a_full_age_with_gear_stays_consistent(content):
    from worldgod.cycle import run_cycle
    world = build_world(content, "gear-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
