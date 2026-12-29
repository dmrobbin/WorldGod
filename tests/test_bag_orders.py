"""Worth by tier, and orders made from the customer's own material (docs/EQUIPMENT_FULL_LIST.md, E1d): a piece made of a monster drop is worth its tier's step
more in coin (not in power), and a customer who carries the material can hand it over: it leaves their bag, not the region's stock, and its worth comes off the price."""
import random

import pytest

from test_shop import _do, _forge, _hero, _keeper
from worldgod import gear, locations, shop
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.work import crafter_intents

from pathlib import Path

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def _ready_keeper(world, content, hero, level=20):
    keeper = _keeper(world, hero)
    keeper.level = level
    locations.put(world, keeper, keeper.home, keeper.workplace)
    keeper.asleep_until = -1
    return keeper


def _row(world, content, hero, keeper, material, source, type_id="heavy_armour"):
    entry = next(o for o in shop.commission_options(world, content, "smithy", hero.region, keeper, hero) if o["type"] == type_id)
    return next((m for m in entry["materials"] if m["material"] == material and m["source"] == source), None)


def _make(world, content, hero, keeper):
    item = next(g for g in world.gear.values() if g.owner == hero.id and g.job == "make")
    world.cycle = item.commissioned + 30
    run_cycle(world, content, crafter_intents(world, content, world.cycle))
    return item


# --- worth -----------------------------------------------------------------------------------------------------------------------------------

def test_a_piece_of_a_drop_is_worth_its_tier_step_more_and_an_old_material_is_worth_what_it_was(world, content):
    smith = world.npcs["brannoc"]
    rng = random.Random(5)
    steps = content.config["market"]["drop_price"]["tier_step"]
    price = content.config["market"]["base_prices"]
    wyrm = gear.make_item(world, smith.region, "heavy_armour", "wyrm_scale", "C")
    assert gear.worth(world, wyrm) == pytest.approx(gear.value(world, wyrm) * steps["A"])        # a grade-C cuirass: value x the tier's step
    for grade in gear.GRADES:                                                                    # and at every grade, more than the three scales it takes
        assert gear.worth(world, gear.make_item(world, smith.region, "heavy_armour", "wyrm_scale", grade)) > 3 * price["wyrm_scale"]
    helmet = gear.make_item(world, smith.region, "helmet", "wyrm_scale", "F")
    assert gear.worth(world, helmet) > 3 * price["wyrm_scale"] and gear.value(world, helmet) * steps["A"] < 3 * price["wyrm_scale"]   # the floor, not the step, prices it
    hide = gear.make_item(world, smith.region, "light_armour", "hide", "D")
    assert 3 * price["hide"] < gear.worth(world, hide) < 5                                       # a hide jerkin is still cheap, and worth its hide
    iron = _forge(world, smith, 1)[0]
    assert gear.worth(world, iron) == gear.value(world, iron)                                    # iron, mythril, parts, gems, wool: as before
    assert gear.tier_step(content.config, "mythril") == 1.0 and gear.tier_step(content.config, "wool") == 1.0


def test_power_is_not_stepped_so_a_wyrm_cuirass_is_not_twelve_times_mythril(world, content):
    smith = world.npcs["brannoc"]
    rng = random.Random(5)
    wyrm = gear.forge(world, smith, "heavy_armour", "wyrm_scale", rng)
    mythril = gear.forge(world, smith, "heavy_armour", "mythril", rng)
    assert gear.value(world, wyrm) < 3 * gear.value(world, mythril)


def test_the_shelf_and_the_order_both_price_by_worth(world, content):
    hero = _hero(world, content)
    keeper = _ready_keeper(world, content, hero)
    world.regions[hero.region].stock["wyrm_scale"] = 6.0
    row = _row(world, content, hero, keeper, "wyrm_scale", "region")
    assert row and row["ok"]
    best = gear.quality_cap(content, keeper.level)
    low = gear.make_item(world, hero.region, "heavy_armour", "wyrm_scale", gear.GRADES[max(0, gear.GRADES.index(best) - 2)])
    top = gear.make_item(world, hero.region, "heavy_armour", "wyrm_scale", best)
    assert row["low"] == pytest.approx(round(gear.worth(world, low) * 1.5, 2)) and row["high"] == pytest.approx(round(gear.worth(world, top) * 1.5, 2))   # the order
    assert shop.smith_price(world, content, top) == pytest.approx(round(gear.worth(world, top) * content.config["shop"]["stock_markup"], 2))              # the shelf


# --- orders from the customer's bag ------------------------------------------------------------------------------------------------------------

def test_a_customer_who_carries_the_material_is_offered_the_order_from_the_bag_first_and_it_is_cheaper(world, content):
    hero = _hero(world, content)
    keeper = _ready_keeper(world, content, hero)
    world.regions[hero.region].stock["wyrm_scale"] = 9.0
    hero.inventory = {"wyrm_scale": 4.0}
    entry = next(o for o in shop.commission_options(world, content, "smithy", hero.region, keeper, hero) if o["type"] == "heavy_armour")
    rows = [m for m in entry["materials"] if m["material"] == "wyrm_scale"]
    assert [r["source"] for r in rows] == ["bag", "region"] and all(r["ok"] for r in rows)
    bag, region = rows
    assert bag["from_text"] == "from your bag (you have 4)" and region["from_text"] == "from the realm's stock (9 held)"
    credit = 3 * content.config["market"]["base_prices"]["wyrm_scale"]
    assert bag["credit"] == pytest.approx(credit)
    assert bag["low"] == pytest.approx(max(0.0, region["low"] - credit), abs=0.01) and bag["high"] == pytest.approx(region["high"] - credit, abs=0.01)
    assert region["credit"] == 0 and bag["high"] < region["high"]


def test_an_order_from_the_bag_takes_the_material_from_the_bag_not_the_region_and_costs_the_work_only(world, content):
    hero = _hero(world, content, wealth=5000.0)
    keeper = _ready_keeper(world, content, hero)
    stock = world.regions[hero.region].stock
    stock["wyrm_scale"] = 9.0
    hero.inventory = {"wyrm_scale": 4.0}
    _do(world, content, hero, "commission_gear", {"type": "heavy_armour", "recipe": "craft_wyrm_armour", "source": "bag"})
    assert hero.inventory == {"wyrm_scale": 1.0}                    # the three it takes left the bag now
    assert stock["wyrm_scale"] == 9.0
    item = _make(world, content, hero, keeper)
    assert item.ready and stock["wyrm_scale"] == pytest.approx(9.0)    # and the region's stock was never touched
    credit = 3 * content.config["market"]["base_prices"]["wyrm_scale"]
    full = round(gear.worth(world, item) * 1.5, 2)
    assert 5000.0 - hero.wealth == pytest.approx(full - credit, abs=0.5)   # (a cycle has run: the purse may have moved by the day's small costs)
    assert full - credit < full


def test_an_order_from_the_region_uses_the_regions_stock_and_leaves_the_bag(world, content):
    hero = _hero(world, content, wealth=5000.0)
    keeper = _ready_keeper(world, content, hero)
    stock = world.regions[hero.region].stock
    stock["wyrm_scale"] = 9.0
    hero.inventory = {"wyrm_scale": 4.0}
    _do(world, content, hero, "commission_gear", {"type": "heavy_armour", "recipe": "craft_wyrm_armour", "source": "region"})
    item = _make(world, content, hero, keeper)
    assert item.ready and hero.inventory == {"wyrm_scale": 4.0} and stock["wyrm_scale"] == pytest.approx(6.0)
    assert 5000.0 - hero.wealth == pytest.approx(round(gear.worth(world, item) * 1.5, 2), abs=0.5)


def test_a_bag_that_holds_too_little_gives_no_bag_option_and_an_order_from_it_is_refused(world, content):
    hero = _hero(world, content)
    keeper = _ready_keeper(world, content, hero)
    stock = world.regions[hero.region].stock
    stock["wyrm_scale"] = 0.0
    hero.inventory = {"wyrm_scale": 2.0}                              # it takes 3
    assert _row(world, content, hero, keeper, "wyrm_scale", "bag") is None
    region = _row(world, content, hero, keeper, "wyrm_scale", "region")
    assert not region["ok"] and "wyrm scale" in region["reason"] and "you carry 2 of the 3" in region["reason"]   # the reason says what the bag holds
    before = len(world.gear)
    _do(world, content, hero, "commission_gear", {"type": "heavy_armour", "recipe": "craft_wyrm_armour", "source": "bag"})
    assert len(world.gear) == before and hero.inventory == {"wyrm_scale": 2.0}
    stock["wyrm_scale"] = 5.0                                         # with stock in the region the same customer can still order from it
    assert _row(world, content, hero, keeper, "wyrm_scale", "region")["ok"]


def test_a_lapsed_order_gives_the_handed_over_material_back(world, content):
    hero = _hero(world, content)
    keeper = _ready_keeper(world, content, hero)
    hero.inventory = {"wyrm_scale": 3.0}
    world.regions[hero.region].stock["wyrm_scale"] = 0.0
    _do(world, content, hero, "commission_gear", {"type": "heavy_armour", "recipe": "craft_wyrm_armour", "source": "bag"})
    assert not hero.inventory
    world.coin_burned += hero.wealth
    hero.wealth = 0.0                                                 # the purse cannot meet even the work: the order lapses
    item = next(g for g in world.gear.values() if g.owner == hero.id and g.job == "make")
    world.cycle = item.commissioned + 30
    run_cycle(world, content, crafter_intents(world, content, world.cycle))
    assert item.id not in world.gear and hero.inventory == {"wyrm_scale": 3.0}


def test_an_order_that_names_no_source_is_made_from_the_region_as_every_order_was(world, content):
    hero = _hero(world, content, wealth=5000.0)
    keeper = _ready_keeper(world, content, hero)
    stock = world.regions[hero.region].stock
    stock["wyrm_scale"] = 9.0
    hero.inventory = {"wyrm_scale": 4.0}
    _do(world, content, hero, "commission_gear", {"type": "heavy_armour", "recipe": "craft_wyrm_armour"})
    item = _make(world, content, hero, keeper)
    assert item.ready and hero.inventory == {"wyrm_scale": 4.0} and stock["wyrm_scale"] == pytest.approx(6.0)
    # and a view with no customer (a computer's, or the old callers) lists region rows only
    rows = [m for o in shop.commission_options(world, content, "smithy", hero.region, keeper) for m in o["materials"]]
    assert rows and {m["source"] for m in rows} == {"region"} and all(m["credit"] == 0 for m in rows)
