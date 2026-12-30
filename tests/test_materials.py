"""Materials and prices (docs/EQUIPMENT_FULL_LIST.md, E1b): every material has a tier; every drop has a price from its tier and makes something; the four new
drops are on the wild entries where their stages live; a market buys a drop from the treasury with no coin minted."""
from pathlib import Path

import pytest

from test_sign_on_flow import _fresh
from worldgod import chests, counter, gear, session
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
STEP = {"F": 1, "E": 1.5, "D": 2.5, "C": 4, "B": 6, "A": 10}
DROPS = ("hide", "feather", "chitin", "fang", "bone", "ichor", "ember_dust", "storm_fur", "spirit_essence", "wyrm_scale", "dragon_heart")


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def test_every_material_has_a_tier_and_the_drops_are_the_eleven(content):
    mats = content.config["gear"]["materials"]
    assert all(m["tier"] in STEP for m in mats.values())
    assert sorted(k for k, m in mats.items() if m.get("drop")) == sorted(DROPS)
    assert {m: mats[m]["tier"] for m in ("wool", "hide", "iron", "bone", "ember_dust", "storm_fur", "mythril", "wyrm_scale")} == {
        "wool": "F", "hide": "F", "iron": "E", "bone": "D", "ember_dust": "C", "storm_fur": "B", "mythril": "A", "wyrm_scale": "A"}
    assert gear.material_problems(content) == []


def test_every_drop_has_a_price_above_zero_from_its_value_tier_and_the_factor(content):
    cfg = content.config["market"]["drop_price"]
    mats, prices = content.config["gear"]["materials"], content.config["market"]["base_prices"]
    for d in DROPS:
        best = max(mats[d].get(k, 0) for k in gear.VALUE_KINDS)
        assert prices[d] > 0
        assert prices[d] == pytest.approx(round(best * STEP[mats[d]["tier"]] * cfg["factor"], 2)), d
    ladder = [prices[d] for d in ("hide", "chitin", "bone", "ember_dust", "storm_fur", "wyrm_scale")]
    assert ladder == sorted(ladder), "a higher tier sells for more"


def test_every_drop_makes_something_it_has_a_value_for(content):
    cats = content.config["gear"]["categories"]
    for d in DROPS:
        m = content.config["gear"]["materials"][d]
        made = [c for c in cats if gear.can_make(content, d, c) and cats[c]["kind"] in m]
        assert made, d


@pytest.mark.parametrize("material, yes, no", [
    ("hide", ["light_armour", "boots", "belt", "studded_leather"], ["heavy_armour", "robe", "longsword"]),
    ("feather", ["robe", "cloak", "cape_clothing", "earring", "feather_drop", "shortbow", "tunic"], ["helmet", "longsword"]),
    ("chitin", ["torso_medium", "head_medium", "medium_shield"], ["light_armour", "ring"]),
    ("fang", ["dagger", "bracelet", "jade_bracelet", "amulet", "fang_charm"], ["ring", "heavy_armour"]),
    ("storm_fur", ["light_armour", "brigandine", "cloak", "cape_heavy"], ["heavy_armour", "robe"]),
    ("spirit_essence", ["wand", "staff", "orb", "amulet", "ward_stone", "earring", "hoop_of_focus"], ["ring", "heavy_armour"]),
    ("wyrm_scale", ["heavy_armour", "banded_mail", "heavy_shield", "helmet"], ["light_armour", "ring"]),
    ("dragon_heart", ["wand", "greatstaff", "amulet", "fang_charm"], ["heavy_armour", "earring"]),
])
def test_a_drop_makes_what_the_table_says(content, material, yes, no):
    for c in yes:
        assert gear.can_make(content, material, c), (material, c)
    for c in no:
        assert not gear.can_make(content, material, c), (material, c)


def test_the_four_new_drops_are_on_the_wild_entries_where_their_stages_live(content):
    where = {d: sorted(w for w, spec in content.wild.items() if d in (spec.get("drops") or {})) for d in ("storm_fur", "spirit_essence", "wyrm_scale", "dragon_heart")}
    assert where == {"storm_fur": ["fire_kong", "ice_kong", "thunder_kong"], "spirit_essence": ["skeleton_lord"],
                     "wyrm_scale": ["ancient_dragon", "dragon", "elder_dragon", "wyrm"], "dragon_heart": ["elder_dragon"]}
    for wid, spec in content.wild.items():
        for item in spec.get("drops") or {}:
            assert content.config["market"]["base_prices"][item] > 0, (wid, item)


def test_an_epic_chest_is_never_made_of_a_drop(content):
    """An epic piece is the top of its kind from a material that is not a drop (a plain chest's gear may be: config dungeons.chests.allow_drops, as the Halls' prize pool counts them)."""
    import random
    drops = {m for m, v in content.config["gear"]["materials"].items() if v.get("drop")}
    made = {chests.epic_piece(content, kind, "A", random.Random(i), 1e9)["item"]["material"] for kind in chests.GEAR_TYPES for i in range(60)}
    assert made and not made & drops


def test_a_market_buys_a_drop_from_the_treasury_and_mints_no_coin():
    world, content, hero = _fresh()
    try:
        from worldgod import locations
        place = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == "market" and p.site == hero.site)
        locations.put(world, hero, place.site, place.id)
        world.cycle = 120   # midday: the market is open
        hero.inventory = {"storm_fur": 4.0}
        payer = counter._payer(world, hero.region, "market")
        before_payer, before_hero = counter._balance(world, payer), counter.coin_of(world, hero)
        units, coin = counter.quote(world, content, hero, "storm_fur", "market")
        assert units == 4.0 and coin > 0
        unit = content.config["market"]["base_prices"]["storm_fur"]
        assert coin <= 4.0 * unit * 3.0 * (1 - content.config["market"]["board"]["tax"]) + 1e-9   # never past the market's own ceiling
        counter.sell(world, content, hero, "storm_fur", "market")
        assert counter.coin_of(world, hero) - before_hero == pytest.approx(coin)
        assert before_payer - counter._balance(world, payer) == pytest.approx(coin)   # the treasury paid it; no coin was made
    finally:
        session._state["characters"].clear()
