"""Crafting from drops (docs/EQUIPMENT_FULL_LIST.md, E1c): every drop has a recipe its maker can work; a hunter's sale puts the drop in the region's stock, where
the makers and the smithy's commission list find it; the finished piece is made of the drop and worth something."""
import random
from pathlib import Path

import pytest

from test_shop import _clear_ground, _do, _forge, _hero, _keeper
from worldgod import counter, gear, shop
from worldgod.content import build_world, load_content
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
DROPS = ("hide", "feather", "chitin", "fang", "bone", "ichor", "ember_dust", "storm_fur", "spirit_essence", "wyrm_scale", "dragon_heart")


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def _recipes_of(content, material):
    return {aid: a for aid, a in content.actions.items() if a.get("effects", {}).get("forge", {}).get("material") == material}


def test_every_drop_has_a_recipe_whose_maker_works_it_and_whose_inputs_are_the_drop(content):
    for d in DROPS:
        found = _recipes_of(content, d)
        assert found, d
        for aid, a in found.items():
            makers = [m for m in ("blacksmith", "tailor", "artificer") if aid in content.archetypes[m]["actions"]]
            assert len(makers) == 1, aid                                    # exactly one of the makers has it among their actions
            assert d in a["requires"]["region"], aid


def test_a_recipe_for_a_drop_makes_only_what_the_drop_makes(content):
    assert gear.material_problems(content) == []
    cats = content.config["gear"]["categories"]
    for d in DROPS:
        m = content.config["gear"]["materials"][d]
        for a in _recipes_of(content, d).values():
            for t in shop.types_of(content, a["effects"]["forge"]["category"]):
                assert gear.can_make(content, d, t) and cats[t]["kind"] in m


def test_a_piece_made_of_a_drop_is_worth_something_and_is_named_for_its_type(world, content):
    smith = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.archetype == "artificer")
    rng = random.Random(3)
    for d in DROPS:
        for a in _recipes_of(content, d).values():
            item = gear.forge(world, smith, a["effects"]["forge"]["category"], d, rng)
            assert item.material == d and gear.value(world, item) > 0, (d, item.category)
            name = content.config["gear"]["categories"][item.category].get("label")
            if name:
                assert gear.label(item) == name, d   # a Hood, a Torc: not "Hide light armour"


def test_a_hunters_sale_reaches_the_stock_and_the_maker_can_then_work_it(world, content):
    hero = _hero(world, content, kind="market", hour=12)
    tailor = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.region == hero.region and n.archetype == "tailor")
    world.regions[hero.region].stock.pop("hide", None)
    action = content.actions["craft_hide_gear"]
    assert requirements_met(action, tailor, world, None) is not None                   # no hide in the region: nothing to work
    hero.inventory = {"hide": 6.0}
    counter.sell(world, content, hero, "hide", "market")
    assert world.regions[hero.region].stock["hide"] == pytest.approx(6.0) and not hero.inventory
    _clear_ground(world)
    assert requirements_met(action, tailor, world, None) is None                       # the region holds hide now


def test_the_smithys_commission_list_offers_drop_made_gear_when_the_region_holds_the_drop(world, content):
    hero = _hero(world, content)
    keeper = _keeper(world, hero)
    keeper.level = 20
    stock = world.regions[hero.region].stock
    stock["wyrm_scale"], stock["chitin"] = 0.0, 0.0
    def listed(material):
        rows = [m for o in shop.commission_options(world, content, "smithy", hero.region, keeper) for m in o["materials"] if m["material"] == material]
        return rows
    rows = listed("wyrm_scale")
    assert rows and not any(r["ok"] for r in rows) and "wyrm scale" in rows[0]["reason"]     # on the list, and it says what is missing
    stock["wyrm_scale"], stock["chitin"] = 5.0, 5.0
    ok = [r for r in listed("wyrm_scale") if r["ok"]]
    assert ok and all(r["low"] > 0 and r["high"] >= r["low"] for r in ok)
    types = {o["type"] for o in shop.commission_options(world, content, "smithy", hero.region, keeper) if any(m["material"] == "wyrm_scale" and m["ok"] for m in o["materials"])}
    assert {"heavy_armour", "banded_mail", "helmet", "heavy_shield"} <= types
    assert any(r["ok"] for r in listed("chitin"))
