from pathlib import Path
import random

import pytest

from worldgod.content import build_world, load_content
from worldgod.defence import region_defence, terrain_defence
from worldgod.economy import FOOD, food_available
from worldgod.goddess import active_blessings, _bless
from worldgod.model import Settlement
from worldgod.rules import apply_effects, requirements_met
from worldgod.succession import resolve_deaths
from standins import stand_in

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content):
    return build_world(content, "brood-test")


def test_hatching_needs_food(content):
    world = fresh(content)
    for r in world.regions.values():
        for item in FOOD + ("meat", "fungus"):  # the brood's food: the dead, fungus, and ordinary food
            r.stock[item] = 0.0
    assert requirements_met(content.actions["hatch_brood"], world.npcs["maw"], world) == \
        "there is not enough food to hatch"


def test_hatching_creates_a_hatchling_and_spends_food(content):
    world = fresh(content)
    world.regions["marrow"].stock["meat"] = 10.0
    world.regions["marrow"].capacity = 100
    before = len(world.npcs)
    apply_effects(content.actions["hatch_brood"], world.npcs["maw"], None, world, random.Random(0))
    assert len(world.npcs) == before + 1
    assert world.regions["marrow"].stock["meat"] == pytest.approx(10.0 - content.config["brood"]["hatch_food"])


def test_no_hatching_without_room(content):
    world = fresh(content)
    world.regions["marrow"].capacity = 0
    assert requirements_met(content.actions["hatch_brood"], world.npcs["maw"], world) == "there is no room left in the land"


def test_the_defeated_leave_meat_for_the_brood(content):
    world = fresh(content)
    world.npcs["edda"].power = 0
    resolve_deaths(world, content, 1)
    assert world.regions["capital"].stock.get("meat", 0.0) == pytest.approx(content.config["brood"]["meat_per_death"])


def test_food_available_counts_meat(content):
    world = fresh(content)
    for r in world.regions.values():
        for item in FOOD + ("fungus",):
            r.stock[item] = 0.0
    world.regions["marrow"].stock["meat"] = 3.0
    assert food_available(world) == pytest.approx(3.0)


def test_hills_give_more_defence_than_plains(content):
    from worldgod.model import Region
    world = fresh(content)
    world.zones = {zid: z for zid, z in world.zones.items()}
    hill_zones = [z for z in world.zones.values() if z.terrain == "hills"][:3]
    plain_zones = [z for z in world.zones.values() if z.terrain == "plains"][:3]
    hills = Region(id="h", name="H", owner="iron", stability=0, defense=0, neighbors=[],
                   zones=[z.id for z in hill_zones])
    plains = Region(id="p", name="P", owner="iron", stability=0, defense=0, neighbors=[],
                    zones=[z.id for z in plain_zones])
    # terrain only protects land with a settlement on it, so give both regions a village
    for region in (hills, plains):
        world.settlements[region.id] = Settlement(id=region.id, name=region.name, region=region.id,
                                                  kind="village", zone=region.zones[0], capacity=0, defence=0)
    assert terrain_defence(world, content, hills) > terrain_defence(world, content, plains)


def test_wild_land_gets_no_terrain_defence(content):
    from worldgod.defence import settlements_in
    world = fresh(content)
    wild = next(r for r in world.regions.values() if not settlements_in(world, r.id))  # no settlement on it
    assert terrain_defence(world, content, wild) == 0.0


def test_the_garrison_adds_to_defence(content):
    world = fresh(content)
    region = world.regions["capital"]  # owned by the Crown
    garrison = stand_in(world, content, "garrison-captain", "sentinel", "crown", "capital", level=20)
    before = region_defence(world, content, region)
    garrison.power += 50
    assert region_defence(world, content, region) > before


def test_laying_low_halves_the_chaos_a_faction_generates(content):
    world = fresh(content)
    world.laid_low = {"brood"}
    before = world.pressure.score
    apply_effects({"label": "tested", "effects": {"chaos": 4}}, world.npcs["maw"], None, world, random.Random(0))
    assert world.pressure.score == pytest.approx(before - 2)  # 4 of chaos, halved to 2


def test_a_proxy_does_not_block_a_dire_blessing(content):
    world = fresh(content)
    goddess = world.goddesses["order"]
    goddess.power = 200
    _bless(world, goddess, world.npcs["edda"], "order", "minor", content.config["goddesses"], 1)
    assert active_blessings(world, goddess) == 0
