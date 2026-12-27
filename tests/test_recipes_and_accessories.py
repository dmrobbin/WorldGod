from pathlib import Path
import random

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.gear import accessory_bonus, effective_stat, worn
from worldgod.mana import max_mana
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="recipes-test"):
    return build_world(content, seed)


def every_category(content):
    return set(content.config["gear"]["categories"])


def test_every_gear_category_has_a_recipe(content):
    from worldgod.gear import types_of_family
    made = set()
    for a in content.actions.values():
        if "forge" in a.get("effects", {}):
            kind = a["effects"]["forge"]["category"]
            made |= set(types_of_family(content, kind)) | {kind} | set(content.gear.get("variants", {}).get(kind, []))   # a recipe for a family makes any of its types, and one for a type its variants
    missing = every_category(content) - made
    assert not missing, f"no recipe makes {sorted(missing)}"


def test_every_recipe_is_taken_by_its_maker(content):
    for aid, action in content.actions.items():
        if "forge" not in action.get("effects", {}):
            continue
        makers = [name for name, arch in content.archetypes.items() if aid in arch.get("actions", [])]
        assert makers, f"{aid} has no maker"


def test_a_blacksmith_and_an_artificer_make_different_things(content):
    smith = set(content.archetypes["blacksmith"]["actions"])
    artificer = set(content.archetypes["artificer"]["actions"])
    assert "craft_weapon" in smith and "craft_staff" in artificer
    assert "craft_staff" not in smith and "craft_weapon" not in artificer


@pytest.mark.parametrize("category", ["martial_weapon", "light_weapon", "staff", "orb", "shield", "heavy_armour",
                                      "light_armour", "robe", "helmet", "gauntlets", "belt", "greaves", "boots",
                                      "cloak", "ring", "bracelet"])
def test_each_category_can_be_made_and_lands_in_its_slot(content, category):
    world = fresh(content)
    family = content.config["gear"]["categories"][category].get("family")
    made_by = {}   # recipe for the category itself first, else one for its family (it makes one of the family's types)
    for aid, a in content.actions.items():
        if "forge" in a.get("effects", {}):
            made_by.setdefault(a["effects"]["forge"]["category"], aid)
    action_id = made_by.get(category) or made_by[family]
    action = content.actions[action_id]
    maker = world.npcs["brannoc"] if action_id in content.archetypes["blacksmith"]["actions"] else world.npcs["ilse"]
    maker.level = 40  # high enough for any recipe's level
    for region in world.regions.values():
        for item in list(action["requires"]["region"]):
            region.stock[item] = 50.0
        region.stock["mythril"] = 50.0
    assert requirements_met(action, maker, world) is None, action_id
    apply_effects(action, maker, None, world, random.Random(0))
    made = list(world.gear.values())[-1]
    assert made.category == category or content.config["gear"]["categories"][made.category]["family"] == family
    assert made.slot == content.config["gear"]["categories"][made.category]["slot"]


def test_a_ring_adds_to_its_stat_and_leaves_the_base_stat_alone(content):
    world = fresh(content)
    ilse = world.npcs["ilse"]
    base = ilse.stats["INT"]
    from worldgod.gear import make_item
    item = make_item(world, ilse.region, "ring", "mythril", "A", owner=ilse.id)
    assert accessory_bonus(world, ilse, "INT") > 0
    assert ilse.stats["INT"] == base
    assert effective_stat(world, ilse, "INT") == pytest.approx(base + accessory_bonus(world, ilse, "INT"))


def test_a_signet_ring_gives_charisma_a_use(content):
    world = fresh(content)
    from worldgod.gear import make_item
    ilse = world.npcs["ilse"]
    make_item(world, ilse.region, "signet_ring", "mythril", "B", owner=ilse.id)
    assert accessory_bonus(world, ilse, "CHA") > 0
    assert accessory_bonus(world, ilse, "STR") == 0


def test_an_accessory_raises_the_mana_pool(content):
    world = fresh(content)
    ilse = world.npcs["ilse"]
    ilse.cls = "arcanist"  # a caster, whose mana comes from INT
    before = max_mana(content, ilse, world)
    from worldgod.gear import make_item
    make_item(world, ilse.region, "ring", "mythril", "A", owner=ilse.id)
    assert max_mana(content, ilse, world) > before


def test_a_full_run_with_every_recipe_stays_consistent(content):
    world = build_world(content, "recipes-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
