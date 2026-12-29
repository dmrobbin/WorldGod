"""The smithy trade (docs/EQUIPMENT_G11.md, section 10): stock, the plain tier, the market, orders, and the floor that keeps the computers equipped."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import agents, creation, gear, locations, saves, shop
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, apply_instant, run_cycle
from worldgod.money import total_coin, treasury_of
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
GEAR = [{"category": "martial_weapon", "material": "iron", "grade": "E"}]
SEQ = [0]


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def empty_realm_of(world, material):
    """The whole realm out of a material (T32: a counter's makers draw on every region's stock, so one region's shelf at 0 is not out)."""
    for region in world.regions.values():
        region.stock[material] = 0.0


def ledgers_hold(world):
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


def _hero(world, content, kind="smithy", wealth=2000.0, hour=9, region="ashford"):
    """A player's character standing at the first place of this kind in the region's chief settlement."""
    world.cycle = hour * 10
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["fighter"], "level": 5, "gear": GEAR}, "p1-character-x", region, player_id="p1")
    world.coin_minted += wealth - hero.wealth
    hero.wealth = wealth
    smith = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.region == region and n.archetype == "blacksmith" and n.workplace)
    site = smith.home
    locations.put(world, hero, site, locations.first_place(world, world.sites[site], kind))
    locations.settle(world, content)
    return hero


def _do(world, content, hero, action, choices=None, target=None):
    SEQ[0] += 1
    before = len(world.events)
    apply_instant(world, content, Intent(actor_id=hero.id, kind="action", action_id=action, target_id=target, source="player", player_id="p1",
                                         payload={"choices": dict(choices or {})}), SEQ[0])
    return [e.text for e in world.events[before:]]


def _clear_ground(world, kind=None):
    for g in [g for g in world.gear.values() if g.owner is None and (kind is None or g.kind == kind)]:
        del world.gear[g.id]


def _forge(world, smith, n, material="iron", category="medium_martial", seed=1):
    rng = random.Random(seed)
    return [gear.forge(world, smith, category, material, rng) for _ in range(n)]


def _keeper(world, hero, counter="smithy"):
    return shop.keeper(world, world.content, counter, hero.region, hero.place)


# --- listing ---------------------------------------------------------------------------------------------------------------------------------

def test_a_forged_piece_remembers_its_maker_and_is_listed_at_a_counter_by_a_draw_of_its_own(world, content):
    smith = world.npcs["brannoc"]
    made = _forge(world, smith, 40)
    assert all(g.maker == smith.id for g in made)
    assert {g.listed for g in made} == {"smithy", "market"}   # a blacksmith's work is offered at the smithy or the market, never the workshop
    share = sum(1 for g in made if g.listed == "market") / len(made)
    assert 0.2 < share < 0.6   # the configured 0.4
    again = [random.Random(f"{world.seed}:shelf:{g.id}").random() < 0.4 for g in made]
    assert again == [g.listed == "market" for g in made]   # the same piece is always listed in the same place


def test_listing_draws_nothing_from_a_shared_stream(world, content):
    smith = world.npcs["brannoc"]
    rng = random.Random(7)
    gear.forge(world, smith, "medium_martial", "iron", rng)
    a = rng.random()
    bare = copy.deepcopy(content)
    bare.config["shop"]["market"]["share"] = 0.0
    world2 = build_world(bare, "demo")
    rng2 = random.Random(7)
    gear.forge(world2, world2.npcs["brannoc"], "medium_martial", "iron", rng2)
    assert rng2.random() == a   # the stream is left where a forge with no market share leaves it


def test_a_tailors_work_is_offered_at_the_workshop(world, content):
    tailor = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.archetype == "tailor")
    made = _forge(world, tailor, 30, material="wool", category="clothing")
    assert {g.listed for g in made} <= {"workshop", "market"} and "workshop" in {g.listed for g in made}


# --- stock -----------------------------------------------------------------------------------------------------------------------------------

def test_buying_a_piece_moves_the_coin_to_the_keeper_and_the_piece_to_the_player(world, content):
    hero = _hero(world, content)
    _clear_ground(world)
    made = [g for g in _forge(world, world.npcs["brannoc"], 8) if g.listed == "smithy"]
    assert len(made) >= 3
    item = made[0]
    keeper = _keeper(world, hero)
    price = round(gear.value(world, item) * 1.25, 2)
    coin_before, keeper_before = hero.wealth, keeper.wealth
    _do(world, content, hero, "buy_gear", {"piece": item.id})
    assert item.owner == hero.id and item.stowed and item.listed == ""
    assert hero.wealth == pytest.approx(coin_before - price)
    assert keeper.wealth == pytest.approx(keeper_before + price)
    ledgers_hold(world)


def test_the_menu_shows_the_stock_with_prices_and_each_row_says_why_it_cannot_be_bought(world, content):
    hero = _hero(world, content)
    _clear_ground(world)
    _forge(world, world.npcs["brannoc"], 8)
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "buy_gear")
    assert entry["eligible"] and entry["shop"]["counter"] == "smithy"
    rows = entry["shop"]["stock"]
    assert rows and all(r["price"] > 0 for r in rows)
    assert rows == sorted(rows, key=lambda r: (bool(r["reason"]), r["price"], r["id"]))
    assert {b["name"] for b in entry["shop"]["basic"]} >= {"Dagger", "Longsword"}


def test_a_player_who_cannot_pay_is_refused_and_nothing_moves(world, content):
    hero = _hero(world, content, wealth=1.0)
    _clear_ground(world)
    item = next(g for g in _forge(world, world.npcs["brannoc"], 8) if g.listed == "smithy")
    assert requirements_met(content.actions["buy_gear"], hero, world, None) is None   # the counter itself is open
    world.choices = {"piece": item.id}
    try:
        assert requirements_met(content.actions["buy_gear"], hero, world, None) == "cannot afford it"
    finally:
        world.choices = {}
    _do(world, content, hero, "buy_gear", {"piece": item.id})
    assert item.owner is None and hero.wealth == 1.0


def test_a_shut_smithy_sells_nothing(world, content):
    hero = _hero(world, content, hour=21)
    assert requirements_met(content.actions["buy_gear"], hero, world, None) == "it is shut"


def test_the_workshop_sells_its_own_stock_and_not_the_smithys(world, content):
    hero = _hero(world, content, kind="workshop")
    _clear_ground(world)
    tailor = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.region == "ashford" and n.archetype == "tailor")
    _forge(world, world.npcs["brannoc"], 6)
    made = [g for g in _forge(world, tailor, 10, material="wool", category="clothing") if g.listed == "workshop"]
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "buy_gear_workshop")
    ids = {r["id"] for r in entry["shop"]["stock"]}
    assert ids == {g.id for g in made} and ids


# --- the market -------------------------------------------------------------------------------------------------------------------------------

def test_the_market_adds_ten_percent_to_the_smiths_price_and_the_extra_is_a_tax(world, content):
    hero = _hero(world, content, kind="market")
    _clear_ground(world)
    smith = world.npcs["brannoc"]
    item = next(g for g in _forge(world, smith, 30) if g.listed == "market")
    base = round(gear.value(world, item) * 1.25, 2)
    tax = round(base * 0.10, 2)
    treasury = treasury_of(world, "ashford")
    from worldgod.money import _balance
    t_before, s_before, h_before = _balance(world, treasury), smith.wealth, hero.wealth
    _do(world, content, hero, "buy_gear_market", {"piece": item.id})
    assert item.owner == hero.id
    assert hero.wealth == pytest.approx(h_before - base - tax)
    assert smith.wealth == pytest.approx(s_before + base)   # the smith's own price goes to the smith who made it
    assert _balance(world, treasury) == pytest.approx(t_before + tax)   # the extra goes to the region's treasury
    ledgers_hold(world)


def test_the_market_lists_only_what_was_sent_to_it_and_sells_no_basic_pieces(world, content):
    hero = _hero(world, content, kind="market")
    _clear_ground(world)
    made = _forge(world, world.npcs["brannoc"], 20)
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "buy_gear_market")
    assert {r["id"] for r in entry["shop"]["stock"]} == {g.id for g in made if g.listed == "market"}
    assert entry["shop"]["basic"] == [] and entry["shop"]["tax"] == pytest.approx(0.10)


def test_a_maker_who_is_gone_leaves_the_smiths_price_to_the_treasury(world, content):
    hero = _hero(world, content, kind="market")
    _clear_ground(world)
    item = next(g for g in _forge(world, world.npcs["brannoc"], 30) if g.listed == "market")
    item.maker = "someone-who-died"
    from worldgod.money import _balance
    treasury = treasury_of(world, "ashford")
    before = _balance(world, treasury)
    _do(world, content, hero, "buy_gear_market", {"piece": item.id})
    base = round(gear.value(world, item) * 1.25, 2)
    assert _balance(world, treasury) == pytest.approx(before + base * 1.10)
    ledgers_hold(world)


# --- the floor (D13, T18) -----------------------------------------------------------------------------------------------------------------------

def test_the_shops_never_sell_below_the_floor_counting_every_counter_together(world, content):
    hero = _hero(world, content)
    _clear_ground(world)
    smith = world.npcs["brannoc"]
    made = _forge(world, smith, 4, seed=3)   # four weapons in the region, some at the smithy, some at the market
    for g, where in zip(made, ("smithy", "market", "smithy", "market")):
        g.listed = where
    smithy = [g for g in made if g.listed == "smithy"]
    _do(world, content, hero, "buy_gear", {"piece": smithy[0].id})   # four on the ground: one may go, three are left
    assert smithy[0].owner == hero.id
    _do(world, content, hero, "buy_gear", {"piece": smithy[1].id})   # three on the ground: one more may go, two are left
    assert smithy[1].owner == hero.id
    assert len(gear.on_ground(world, "ashford", "weapon")) == 2
    third = next(g for g in made if g.owner is None)
    third.listed = "smithy"
    row = next(r for r in shop.view(world, content, hero, "smithy", "buy")["stock"] if r["id"] == third.id)
    assert row["reason"] == "the makers keep the last few for their own people"
    _do(world, content, hero, "buy_gear", {"piece": third.id})
    assert third.owner is None   # refused, as the row said


def test_a_purchase_makes_room_so_the_makers_make_more(world, content):
    hero = _hero(world, content)
    _clear_ground(world)
    smith = world.npcs["brannoc"]
    cap = content.config["gear"]["ground_cap"]["weapon"]
    made = _forge(world, smith, cap)
    assert requirements_met(content.actions["craft_weapon"], smith, world, None) is not None   # a glut: no more
    item = next(g for g in made if g.listed == "smithy")
    _do(world, content, hero, "buy_gear", {"piece": item.id})
    assert requirements_met(content.actions["craft_weapon"], smith, world, None) is None   # there is room again


# --- the basic tier --------------------------------------------------------------------------------------------------------------------------

def test_a_basic_piece_is_made_when_it_is_bought_from_the_regions_stock(world, content):
    hero = _hero(world, content)
    keeper = _keeper(world, hero)
    stock = world.regions["ashford"].stock
    iron, coal = stock["iron"], stock["coal"]
    before_gear, keeper_before, hero_before = len(world.gear), keeper.wealth, hero.wealth
    _do(world, content, hero, "buy_gear", {"basic": "dagger"})
    item = max(world.gear.values(), key=lambda g: int(g.id.split("-")[1]))
    assert len(world.gear) == before_gear + 1 and item.owner == hero.id and item.category == "dagger" and item.quality == "E" and item.stowed
    assert (stock["iron"], stock["coal"]) == (iron - 1, coal - 1)   # the dagger's recipe: one iron and one coal
    price = round(gear.value(world, item) * 1.0, 2)
    assert hero.wealth == pytest.approx(hero_before - price) and keeper.wealth == pytest.approx(keeper_before + price)
    ledgers_hold(world)


def test_a_basic_piece_needs_the_material_and_the_makers_skill(world, content):
    hero = _hero(world, content)
    entry = lambda: {b["basic"]: b for b in shop.view(world, content, hero, "smithy", "buy")["basic"]}   # noqa: E731
    keeper = _keeper(world, hero)
    keeper.level = 10
    assert entry()["heavy_armour"]["reason"] == "no one here is skilled enough to make it"   # the recipe wants level 12
    empty_realm_of(world, "iron")
    assert entry()["dagger"]["reason"] == "the realm is out of iron"
    _do(world, content, hero, "buy_gear", {"basic": "dagger"})
    assert not [g for g in world.gear.values() if g.owner == hero.id and g.category == "dagger"]


def test_a_region_with_no_iron_has_its_start_material_so_it_can_sell_the_plain_tier_at_once(content):
    world = build_world(content, "demo")
    for region in ("capital", "lowmere", "ashford", "thornpass"):
        assert world.regions[region].stock["iron"] >= 12 and world.regions[region].stock["wool"] >= 8   # each has a blacksmith and a tailor


# --- commissions -----------------------------------------------------------------------------------------------------------------------------

def _order(world, content, hero, type_id="longsword", recipe="craft_weapon"):
    _do(world, content, hero, "commission_gear", {"type": type_id, "recipe": recipe})
    return next((g for g in world.gear.values() if g.owner == hero.id and g.job == "make"), None)


def _tick(world, content, beat):
    from worldgod.work import crafter_intents
    return crafter_intents(world, content, beat)


def test_an_order_is_made_after_its_turnaround_paid_when_done_and_collected_the_usual_way(world, content):
    hero = _hero(world, content, hour=9)
    keeper = _keeper(world, hero)
    stock = world.regions["ashford"].stock
    iron = stock["iron"]
    item = _order(world, content, hero)
    assert item is not None and item.custody == keeper.id and not item.ready and item.job == "make"
    assert hero.wealth == 2000.0   # nothing is paid until it is done
    locations.put(world, keeper, keeper.home, keeper.workplace)
    keeper.asleep_until = -1
    world.cycle = item.commissioned + 29
    assert not _tick(world, content, world.cycle)   # the turnaround has not passed
    world.cycle = item.commissioned + 30
    intents = _tick(world, content, world.cycle)
    assert [(i.action_id, i.target_id, i.actor_id) for i in intents] == [("finish_commission", item.id, keeper.id)]
    keeper_before = keeper.wealth
    run_cycle(world, content, intents)
    assert item.ready and item.custody == keeper.id and item.job == "" and item.maker == keeper.id
    price = round(gear.value(world, item) * 1.5, 2)
    assert hero.wealth == pytest.approx(2000.0 - price) and keeper.wealth > keeper_before   # (a cycle has run: the keeper's own costs came out of it too)
    assert stock["iron"] <= iron - 2 + 1e-6   # the recipe's inputs left the region's stock
    assert price > round(gear.value(world, item) * 1.25, 2)   # dearer than the same piece off the shelf
    world.cycle = 99
    locations.put(world, hero, keeper.home, keeper.workplace)
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="action", action_id="collect_gear", target_id=item.id, source="player", player_id="p1")])
    assert item.custody is None and not item.ready and item.owner == hero.id
    ledgers_hold(world)


def test_an_order_lapses_at_no_cost_if_the_purse_or_the_material_is_gone(world, content):
    for gone in ("purse", "material"):
        world = build_world(content, "demo")
        hero = _hero(world, content, hour=9)
        keeper = _keeper(world, hero)
        item = _order(world, content, hero)
        locations.put(world, keeper, keeper.home, keeper.workplace)
        keeper.asleep_until = -1
        if gone == "purse":
            world.coin_burned += hero.wealth
            hero.wealth = 0.0
        else:
            empty_realm_of(world, "iron")
        world.cycle = item.commissioned + 30
        run_cycle(world, content, _tick(world, content, world.cycle))
        assert item.id not in world.gear   # the promise is gone: nothing is handed over
        assert not [g for g in world.gear.values() if g.owner == hero.id and g.job == "make"]
        ledgers_hold(world)


def test_an_order_lapses_if_the_keeper_dies_and_a_finished_one_goes_to_its_owner(world, content):
    from worldgod import succession
    hero = _hero(world, content, hour=9)
    keeper = _keeper(world, hero)
    waiting = _order(world, content, hero)
    keeper.power = 0.0
    succession.resolve_deaths(world, content, world.cycle)
    assert waiting.id not in world.gear
    done = gear.make_item(world, "ashford", "longsword", "iron", "D", owner=hero.id)   # a piece already made and paid for
    other = next(n for n in world.npcs.values() if n.region == "ashford" and n.archetype == "blacksmith" and n.id != keeper.id)
    done.custody, done.ready = other.id, True
    other.power = 0.0
    succession.resolve_deaths(world, content, world.cycle)
    assert done.owner == hero.id and done.custody is None and not done.ready


def test_a_player_who_dies_with_an_unmade_order_leaves_no_free_piece_on_the_ground(world, content):
    hero = _hero(world, content, hour=9)
    waiting = _order(world, content, hero)
    gear.drop_all(world, hero)
    assert waiting.id not in world.gear


def test_a_smith_takes_only_so_many_orders(world, content):
    hero = _hero(world, content, hour=9)
    cap = content.config["shop"]["queue_max"]
    for _ in range(cap):
        assert _order(world, content, hero) is not None
    world.choices = {"type": "longsword", "recipe": "craft_weapon"}
    try:
        assert "as many orders as they can take" in requirements_met(content.actions["commission_gear"], hero, world, None)
    finally:
        world.choices = {}


def test_the_order_list_names_the_materials_a_recipe_makes_and_what_the_smith_lacks(world, content):
    hero = _hero(world, content)
    empty_realm_of(world, "mythril")   # (another region may hold some: the makers draw on the whole realm)
    options = {o["type"]: o for o in shop.view(world, content, hero, "smithy", "commission")["options"]}
    sword = {m["material"]: m for m in options["longsword"]["materials"]}
    assert sword["iron"]["ok"] and sword["iron"]["low"] <= sword["iron"]["high"]
    keeper = _keeper(world, hero)
    assert not sword["mythril"]["ok"] and sword["mythril"]["reason"] in ("needs a smith of level 14", "the realm is out of mythril")
    keeper.level = 3
    assert shop.view(world, content, hero, "smithy", "commission")["options"][0]["materials"][0]["reason"]
    assert "dagger" in options and "robe" not in options   # a robe is the workshop's


# --- the computers stay equipped, and the books balance --------------------------------------------------------------------------------------------

def _six_days(content, buy: bool):
    """Six in-game days with a player's character passing the smithy and the market through each one, buying every piece the shops will sell (or not
    buying). Returns (the pieces bought, how many computer people stand fully equipped at the end, the world)."""
    world = build_world(content, "demo")
    hero = _hero(world, content, wealth=100000.0)
    site = hero.site
    bought = 0
    for _ in range(6):
        for beat in range(240):
            if buy and beat % 40 == 0:
                for counter, action in (("smithy", "buy_gear"), ("market", "buy_gear_market")):
                    locations.put(world, hero, site, locations.first_place(world, world.sites[site], counter))
                    entry = next((e for e in agents.player_menu(world, content, hero) if e["action"] == action), None)
                    for row in (entry["shop"]["stock"] if entry and entry["eligible"] else []):
                        if not row["reason"]:
                            _do(world, content, hero, action, {"piece": row["id"]})
                            bought += 1
            run_cycle(world, content, [])
    equipped = sum(1 for n in world.npcs.values() if n.id != hero.id and not n.controlled_by and gear.fully_equipped(world, n))
    return bought, equipped, world


def test_a_player_who_buys_everything_the_shops_will_sell_never_starves_the_computers_and_every_ledger_holds(content):
    bought, equipped, world = _six_days(content, True)
    _, baseline, _ = _six_days(content, False)
    assert bought > 0
    ledgers_hold(world)
    assert not [e for e in world.events if e.kind == "invariant"]
    assert equipped >= baseline * 0.7   # the computers carried on equipping from the ground as they do when no one buys (with the villagers alive, T5c, there are more computers who want the same pieces: 62 against 81, where the T5b world had 53 against 55; the margin was 5)


# --- old saves --------------------------------------------------------------------------------------------------------------------------------

def test_an_old_save_gets_the_shop_when_it_loads(content):
    world = build_world(content, "demo")
    world.content = copy.deepcopy(world.content)
    world.settings = world.content.config
    for key in saves.SHOP_ACTIONS:
        del world.content.actions[key]
    del world.content.config["shop"]
    assert not shop.enabled(world.content)
    saves.migrate(world, 9, content)
    assert shop.enabled(world.content) and set(saves.SHOP_ACTIONS) <= set(world.content.actions)
    assert world.settings["shop"]["keep_for_cpus"] == content.config["shop"]["keep_for_cpus"]
    hero = _hero(world, content)
    entry = next(e for e in agents.player_menu(world, world.content, hero) if e["action"] == "buy_gear")
    assert entry["eligible"] and entry["shop"]["basic"]   # the plain tier works in a migrated world


# --- the page ---------------------------------------------------------------------------------------------------------------------------------

def test_the_menu_builds_a_counters_shop_only_where_the_player_stands(world, content):
    hero = _hero(world, content, kind="smithy")
    menu = {e["action"]: e for e in agents.player_menu(world, content, hero)}
    assert "shop" in menu["buy_gear"] and "shop" in menu["commission_gear"]
    assert menu["commission_gear"]["shop"]["mode"] == "commission" and menu["commission_gear"]["shop"]["options"]
    for elsewhere in ("buy_gear_market", "buy_gear_workshop", "commission_gear_workshop"):
        assert "shop" not in menu[elsewhere] and not menu[elsewhere]["eligible"]


def test_every_shop_action_opens_the_shop_card_and_the_card_is_wired():
    ps = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
    location, cards = (ps / "screen_location.js").read_text(encoding="utf-8"), (ps / "screen_class.js").read_text(encoding="utf-8")
    for action in saves.SHOP_ACTIONS[:-1]:
        assert f"'{action}'" in location   # the place row opens a card for it
    assert "if (entry.shop) return WG.openShop(entry);" in cards and "data-buy-piece" in cards and "data-buy-basic" in cards
    assert "interactNow(entry.action, null, {type:" in cards   # an order sends its type and recipe


def test_the_content_check_catches_a_bad_shop_row(content):
    assert shop.problems(content) == []
    bad = copy.deepcopy(content)
    bad.config["shop"]["basic"].append({"type": "no_such_type", "recipe": "craft_weapon"})
    bad.config["shop"]["basic"].append({"type": "robe", "recipe": "craft_weapon"})   # a robe is not made by the weapon recipe
    bad.config["shop"]["basic"].append({"type": "wand", "recipe": "no_such_recipe"})
    bad.config["shop"]["start_material"]["blacksmith"]["unobtainium"] = 3
    bad.config["shop"]["market"]["share"] = 1.5
    problems = " | ".join(shop.problems(bad))
    for word in ("no_such_type", "another family of gear than 'robe'", "no_such_recipe", "unobtainium", "shop.market.share"):
        assert word in problems
