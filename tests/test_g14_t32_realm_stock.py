"""G14 T32: a counter's makers (smithy and workshop) draw their materials from the whole realm, the way a computer crafter's recipe does (economy.take_pooled),
the counter's own region first. The plain tier, the order list, and making an ordered piece all use the one rule; a lapse is the whole realm being short."""
import pytest

from test_shop import _do, _hero, _keeper, _order, _tick, content, empty_realm_of, ledgers_hold, world  # noqa: F401 (the fixtures)
from worldgod import economy, locations, shop
from worldgod.cycle import run_cycle


def _set(world, material, **by_region):
    for rid, region in world.regions.items():
        region.stock[material] = float(by_region.get(rid, 0.0))


def _basic(world, content, hero, counter, type_id):
    keeper = shop.keeper(world, content, counter, hero.region, hero.place)
    keeper.level = 20
    return next(o for o in shop.basic_offers(world, content, counter, hero.region, keeper) if o["type"] == type_id)


# --- the plain tier ---------------------------------------------------------------------------------------------------------------------------

def test_a_smithy_makes_a_plain_piece_when_its_own_region_has_none_and_another_has_enough(world, content):
    hero = _hero(world, content)
    _set(world, "iron", thornpass=20)
    _set(world, "coal", thornpass=20)
    assert world.regions[hero.region].stock["iron"] == 0.0
    offer = _basic(world, content, hero, "smithy", "dagger")
    assert offer["ok"] and offer["reason"] == ""
    _do(world, content, hero, "buy_gear", {"basic": "dagger"})
    assert [g for g in world.gear.values() if g.owner == hero.id and g.category == "dagger"]
    assert world.regions["thornpass"].stock["iron"] == pytest.approx(19.0) and world.regions["thornpass"].stock["coal"] == pytest.approx(19.0)
    assert world.regions[hero.region].stock["iron"] == 0.0     # the counter's own shelf is never taken below nothing
    ledgers_hold(world)


def test_the_counters_own_region_is_used_first_and_the_rest_comes_from_the_others(world, content):
    hero = _hero(world, content)
    _set(world, "iron", **{hero.region: 5, "thornpass": 20})
    _set(world, "coal", **{hero.region: 5, "thornpass": 20})
    _do(world, content, hero, "buy_gear", {"basic": "dagger"})
    assert world.regions[hero.region].stock["iron"] == pytest.approx(4.0) and world.regions["thornpass"].stock["iron"] == pytest.approx(20.0)
    _set(world, "iron", **{hero.region: 0.4, "capital": 10})   # not enough here for one: what is here goes first, the rest comes from the others
    _set(world, "coal", **{hero.region: 5})
    before = economy.pooled(world, "iron")
    _do(world, content, hero, "buy_gear", {"basic": "dagger"})
    assert world.regions[hero.region].stock["iron"] == pytest.approx(0.0) and world.regions["capital"].stock["iron"] == pytest.approx(9.4)
    assert economy.pooled(world, "iron") == pytest.approx(before - 1.0)


def test_a_plain_piece_is_refused_when_the_whole_realm_is_short_and_the_reason_says_so(world, content):
    hero = _hero(world, content)
    _set(world, "iron", thornpass=0.5)
    assert _basic(world, content, hero, "smithy", "dagger")["reason"] == "the realm is out of iron"
    _do(world, content, hero, "buy_gear", {"basic": "dagger"})
    assert not [g for g in world.gear.values() if g.owner == hero.id and g.category == "dagger"]
    assert world.regions["thornpass"].stock["iron"] == 0.5     # nothing was taken


def test_a_workshop_makes_a_plain_piece_from_another_regions_wool(world, content):
    hero = _hero(world, content, kind="workshop")
    _set(world, "wool", capital=30)
    offer = _basic(world, content, hero, "workshop", "robe")
    assert offer["ok"], offer
    _do(world, content, hero, "buy_gear_workshop", {"basic": "robe"})
    assert [g for g in world.gear.values() if g.owner == hero.id and g.category == "robe"]
    assert world.regions["capital"].stock["wool"] == pytest.approx(30.0 - offer["inputs"]["wool"]) and world.regions[hero.region].stock["wool"] == 0.0
    empty_realm_of(world, "wool")
    assert _basic(world, content, hero, "workshop", "robe")["reason"] == "the realm is out of wool"


# --- orders -----------------------------------------------------------------------------------------------------------------------------------

def _material(world, content, hero, counter, type_id, recipe):
    keeper = shop.keeper(world, content, counter, hero.region, hero.place)
    keeper.level = 20
    entry = next(o for o in shop.commission_options(world, content, counter, hero.region, keeper, hero) if o["type"] == type_id)
    return next(m for m in entry["materials"] if m["recipe"] == recipe and m["source"] == "region")


def test_the_order_list_offers_a_recipe_the_realm_can_cover_and_says_where_it_comes_from(world, content):
    hero = _hero(world, content)
    _set(world, "iron", thornpass=40)
    _set(world, "coal", thornpass=40)
    _set(world, "lumber", thornpass=40)
    row = _material(world, content, hero, "smithy", "longsword", "craft_weapon")
    assert row["ok"] and row["from_text"] == "from the realm's stock (40 held)"
    empty_realm_of(world, "iron")
    row = _material(world, content, hero, "smithy", "longsword", "craft_weapon")
    assert not row["ok"] and row["reason"] == "the realm is out of iron"


def test_an_order_is_made_from_the_realms_stock_and_lapses_only_when_the_realm_is_short(world, content):
    hero = _hero(world, content, hour=9)
    keeper = _keeper(world, hero)
    _set(world, "iron", thornpass=30)
    _set(world, "coal", thornpass=30)
    _set(world, "lumber", thornpass=30)
    item = _order(world, content, hero)
    assert item is not None and item.job == "make"
    locations.put(world, keeper, keeper.home, keeper.workplace)
    keeper.asleep_until = -1
    world.cycle = item.commissioned + 30
    run_cycle(world, content, _tick(world, content, world.cycle))
    assert item.ready and item.job == ""                       # made, though the region itself holds no iron
    assert world.regions["thornpass"].stock["iron"] < 30.0 and world.regions[hero.region].stock["iron"] < 2.0   # (the day's digging adds a little)
    ledgers_hold(world)
    # the realm short: the order lapses at no cost and the log says so
    second = _order(world, content, hero)
    assert second is not None
    empty_realm_of(world, "iron")
    keeper.asleep_until = -1
    world.cycle = second.commissioned + 30
    coin = hero.wealth
    run_cycle(world, content, _tick(world, content, world.cycle))
    assert second.id not in world.gear and hero.wealth == pytest.approx(coin)
    ledgers_hold(world)


def test_a_workshop_order_is_made_from_the_realms_stock_and_lapses_when_the_realm_is_short(world, content):
    hero = _hero(world, content, kind="workshop", hour=9)
    keeper = _keeper(world, hero, "workshop")
    keeper.level = 20
    _set(world, "wool", capital=30)
    row = _material(world, content, hero, "workshop", "robe", "craft_robe")
    assert row["ok"] and row["from_text"] == "from the realm's stock (30 held)"
    _do(world, content, hero, "commission_gear_workshop", {"type": "robe", "recipe": "craft_robe"})
    item = next(g for g in world.gear.values() if g.owner == hero.id and g.job == "make")
    locations.put(world, keeper, keeper.home, keeper.workplace)
    keeper.asleep_until = -1
    world.cycle = item.commissioned + 30
    run_cycle(world, content, _tick(world, content, world.cycle))
    assert item.ready and world.regions["capital"].stock["wool"] < 30.0 and world.regions[hero.region].stock["wool"] < 2.0
    _do(world, content, hero, "commission_gear_workshop", {"type": "robe", "recipe": "craft_robe"})
    second = next(g for g in world.gear.values() if g.owner == hero.id and g.job == "make")
    empty_realm_of(world, "wool")
    keeper.asleep_until = -1
    world.cycle = second.commissioned + 30
    run_cycle(world, content, _tick(world, content, world.cycle))
    assert second.id not in world.gear
    ledgers_hold(world)


def test_what_a_customer_supplied_is_not_taken_from_the_realm(world, content):
    hero = _hero(world, content, hour=9)
    _set(world, "iron", thornpass=10)
    _set(world, "coal", thornpass=10)
    _set(world, "lumber", thornpass=10)
    hero.inventory = {"iron": 5.0}
    keeper = _keeper(world, hero)
    keeper.level = 20
    entry = next(o for o in shop.commission_options(world, content, "smithy", hero.region, keeper, hero) if o["type"] == "longsword")
    assert any(m["source"] == "bag" and m["recipe"] == "craft_weapon" for m in entry["materials"])
    _do(world, content, hero, "commission_gear", {"type": "longsword", "recipe": "craft_weapon", "source": "bag"})
    item = next(g for g in world.gear.values() if g.owner == hero.id and g.job == "make")
    locations.put(world, keeper, keeper.home, keeper.workplace)
    keeper.asleep_until = -1
    world.cycle = item.commissioned + 30
    run_cycle(world, content, _tick(world, content, world.cycle))
    assert item.ready and world.regions["thornpass"].stock["iron"] >= 10.0 - 1e-6     # the iron came out of the bag at the order, so the realm's iron was not touched (the day's digging only adds)


# --- the words ---------------------------------------------------------------------------------------------------------------------------------

def test_no_player_text_names_the_region_as_the_source_of_a_counters_material():
    from pathlib import Path
    player = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
    for name in ("screen_class.js", "screen_trade.js"):
        text = (player / name).read_text(encoding="utf-8")
        assert "region\\'s stock" not in text and "realm\\'s stock" in text, name


# --- the Trade window reads the same rule (trade.py) ----------------------------------------------------------------------------------------------

def test_the_trade_window_offers_a_plain_piece_the_realm_can_make_and_a_basket_of_three_goes_through(world, content):
    from worldgod import trade
    hero = _hero(world, content)
    _set(world, "iron", thornpass=20)
    _set(world, "coal", thornpass=20)
    _basic(world, content, hero, "smithy", "dagger")
    line = next(l for l in trade.view(world, content, hero, "trade_smithy")["buy"] if l["key"] == "basic:dagger")
    assert line["max"] == 20 and not line["reason"]     # (the most a line holds), though this region's own shelf is empty
    assert trade.refusal(world, content, hero, "trade_smithy", None, {"buy": [{"key": "basic:dagger", "qty": 3}]}) == ""
    coin = hero.wealth
    _do(world, content, hero, "trade_smithy", {"basket": {"buy": [{"key": "basic:dagger", "qty": 3}]}})
    assert len([g for g in world.gear.values() if g.owner == hero.id and g.category == "dagger"]) == 3 and hero.wealth < coin
    assert world.regions["thornpass"].stock["iron"] == pytest.approx(17.0)
    empty_realm_of(world, "iron")
    line = next(l for l in trade.view(world, content, hero, "trade_smithy")["buy"] if l["key"] == "basic:dagger")
    assert line["max"] == 0 and line["reason"] == "the realm is out of iron"


def test_the_trade_window_keeps_its_own_class_names():
    """The create screen's tree uses `tr-row`, `tr-name` and the like (player.css): the Trade window's classes are `tw-`, so neither restyles the other."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
    js = (root / "screen_trade.js").read_text(encoding="utf-8")
    assert "tr-row" not in js and "tr-name" not in js and "tw-row" in js
    css = (root / "player.css").read_text(encoding="utf-8")
    block = css[css.index("/* The Trade window"):css.index("@media (max-width: 1100px)")]
    assert ".tr-" not in block and ".tw-row" in block
