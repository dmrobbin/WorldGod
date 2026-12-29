"""G14 T31: one Trade window for each counter, instead of one action for every purchase and every sale. The per-item actions stay (a CPU trades with them, and a line of a basket does
what one of them does); the lists show a single Trade row, and a basket is settled all at once or not at all."""
import copy
import random
from pathlib import Path

import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import counter, gear, locations, session, shop, trade
from worldgod.content import load_content
from worldgod.money import total_coin
from worldgod.rules import coin_of

PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
VENDORS = {"trade_market": "market", "trade_smithy": "smithy", "trade_workshop": "workshop", "trade_guild": "guild_hall", "trade_healer": "infirmary"}


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _stage(kind, wealth=500.0, material="iron", have=7.0):
    """The player's character, in a fresh world at nine in the morning, standing at the first place of this kind that has someone to serve them."""
    world, content, hero = _fresh()
    world.cycle = 90
    world.coin_minted += wealth - hero.wealth
    hero.wealth = wealth
    hero.inventory = {material: have} if have else {}
    if kind in ("smithy", "workshop"):
        makers = {"smithy": "blacksmith", "workshop": "tailor"}
        smith = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.archetype == makers[kind] and n.workplace)
        place = world.places[smith.workplace]
    elif kind == "infirmary":
        healer = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.archetype == "healer" and n.workplace)
        place = world.places[healer.workplace]
    else:
        place = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == kind and p.site.startswith("settlement:"))
    locations.put(world, hero, place.site, place.id)
    locations.settle(world, content)
    assert world.places[hero.place].kind == kind
    return world, content, hero


def _stock(world, hero, counter_kind="smithy", n=7, category="medium_martial", material="iron"):
    """Pieces for sale at the counter, made by the keeper."""
    keeper = shop.keeper(world, world.content, counter_kind, hero.region, hero.place)
    rng, out = random.Random(5), []
    for _ in range(n):
        piece = gear.forge(world, keeper, category, material, rng)
        piece.listed = counter_kind
        out.append(piece)
    return out


def _snapshot(world, hero):
    return {"coin": hero.wealth, "pack": dict(hero.inventory or {}), "owned": sorted(g.id for g in world.gear.values() if g.owner == hero.id),
            "listed": sorted(g.id for g in world.gear.values() if g.listed), "stock": dict(world.regions[hero.region].stock), "ledger": total_coin(world),
            "guilds": {g.id: g.purse for g in world.guilds.values()}, "cycle": world.cycle, "events": len(world.events), "instant": sum(len(v) for v in world.instant_log.values()),
            "ledger_rows": len(world.ledger), "gear_rows": len(world.gear), "minted": world.coin_minted, "burned": world.coin_burned,
            "treasuries": {f.id: f.treasury for f in world.factions.values()}, "purses": {s.id: s.purse for s in world.settlements.values()},
            "everyone": sum(n.wealth for n in world.npcs.values()), "packs": sum(sum((n.inventory or {}).values()) for n in world.npcs.values())}


def _menu():
    return session.player_view(PLAYER)["menu"]


def _trade(action, basket, target=None):
    return session.interact(PLAYER, action, target, {"basket": basket})


# --- the lists: one row ---------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("action,kind", sorted(VENDORS.items()))
def test_each_counter_lists_one_trade_row_and_no_per_item_buy_or_sell_row(action, kind):
    world, content, hero = _stage(kind)
    menu = _menu()
    listed = [e for e in menu if not e.get("unlisted")]
    assert [e["action"] for e in listed if e["action"] == action] == [action], "one Trade row for the counter"
    assert not [e for e in listed if e["action"] in trade.line_actions(content)], "no Buy or Sell row is listed"
    assert not [e for e in listed if e["action"].startswith(("buy_", "sell_")) and e["action"] not in ("sell_weapons",)]
    row = next(e for e in listed if e["action"] == action)
    assert row["eligible"] and row["where"] == kind


def test_every_per_item_action_of_a_counter_is_on_the_menu_but_unlisted():
    world, content, hero = _stage("market")
    by_action = {e["action"]: e for e in _menu()}
    for action in trade.line_actions(content):
        assert action in by_action and by_action[action]["unlisted"] is True, action
    assert not any(by_action[a].get("unlisted") for a in VENDORS)


def test_smithy_orders_and_collections_stay_listed():
    world, content, hero = _stage("smithy")
    names = {e["action"] for e in _menu() if not e.get("unlisted")}
    assert {"commission_gear", "trade_smithy"} <= names
    from worldgod import agents
    assert "collect_gear" in agents.available_actions(hero, world, content)     # (it has a row once a piece is ready)
    assert not {"commission_gear", "collect_gear"} & trade.line_actions(content)


def test_the_cpu_still_trades_with_the_per_item_actions_and_never_sees_the_trade_actions():
    from worldgod import agents
    world, content, hero = _stage("market")
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.archetype == "merchant")
    offered = set(agents.available_actions(cpu, world, content))
    assert not offered & set(VENDORS)
    assert set(agents.available_actions(hero, world, content)) >= set(VENDORS)
    assert trade.problems(content) == []


# --- the window ----------------------------------------------------------------------------------------------------------------------------------

def test_the_view_lists_what_the_counter_sells_and_only_what_it_buys():
    world, content, hero = _stage("market")
    hero.inventory.update({"healing_potion": 2, "wolf_pelt": 3})
    view = trade.view(world, content, hero, "trade_market")
    assert not view["refusal"] and view["coin"] == pytest.approx(hero.wealth)
    assert [line["item"] for line in view["sell"] if not line.get("gear")] == counter.sellable(world, content, hero)     # (the gear it buys is T34's lines)
    assert "healing_potion" not in {line["item"] for line in view["sell"]}, "what the vendor will not buy is hidden"
    assert view["sell_note"].count("Nothing else you carry is bought here") == 1
    iron = next(line for line in view["sell"] if line["item"] == "iron")
    assert iron["unit"] == pytest.approx(counter._unit(world, content, hero, "iron", "market")) and iron["max"] == pytest.approx(7.0)
    assert {line["key"] for line in view["buy"]} >= {"lore:traveller_map"}


def test_the_view_prices_pieces_as_the_single_purchase_charges_them():
    world, content, hero = _stage("smithy")
    pieces = _stock(world, hero)
    view = trade.view(world, content, hero, "trade_smithy")
    lines = {line["key"]: line for line in view["buy"]}
    for piece in pieces:
        assert lines[f"piece:{piece.id}"]["price"] == pytest.approx(shop.haggled(world, hero, shop.smith_price(world, content, piece)))
    assert any(key.startswith("basic:") for key in lines), "plain pieces made on the spot are lines too"
    assert view["keeper"]["name"]


def test_the_market_line_price_carries_the_tax_and_the_haggler_skill_takes_five_percent_off():
    world, content, hero = _stage("market")
    keeper = next(n for n in world.npcs.values() if n.archetype == "blacksmith")
    piece = gear.forge(world, keeper, "medium_martial", "iron", random.Random(2))
    piece.listed, piece.region = "market", hero.region
    shown = trade.view(world, content, hero, "trade_market")
    plain = next(l for l in shown["buy"] if l["key"] == f"piece:{piece.id}")
    plain_sale = next(l for l in shown["sell"] if l["item"] == "iron")["unit"]
    base = shop.smith_price(world, content, piece)
    assert plain["price"] == pytest.approx(base + shop.tax_of(content, "market", base)) and plain["tax"] > 0
    hero.skills, hero.active_skills = ["haggler"], ["haggler"]
    cheaper = next(l for l in trade.view(world, content, hero, "trade_market")["buy"] if l["key"] == f"piece:{piece.id}")
    assert cheaper["price"] == pytest.approx(shop.haggled(world, hero, base) + shop.tax_of(content, "market", shop.haggled(world, hero, base)))
    assert cheaper["price"] < plain["price"]
    assert next(l for l in trade.view(world, content, hero, "trade_market")["sell"] if l["item"] == "iron")["unit"] == pytest.approx(plain_sale * 1.05)   # and what they sell fetches 5% more


def test_a_shut_counter_or_a_busy_character_has_a_reason_and_no_lines():
    world, content, hero = _stage("market")
    world.cycle = 10          # one in the morning
    view = trade.view(world, content, hero, "trade_market")
    assert view["refusal"] and not view["buy"] and not view["sell"]
    world.cycle = 90
    hero.shift = {"until": 99}
    assert trade.gate(world, content, hero, "trade_market") == "you are busy"


# --- a basket is the same as the lines one by one ----------------------------------------------------------------------------------------------------

def _guild_lines_one_by_one():
    world, content, hero = _stage("guild_hall")
    session.interact(PLAYER, "sell_at_guild", "iron")
    session.interact(PLAYER, "buy_camp_kit", None)
    session.interact(PLAYER, "buy_camp_kit", None)
    session.interact(PLAYER, "buy_field_guide", None)
    return _snapshot(world, hero)


def test_a_basket_of_several_lines_charges_the_same_coin_as_the_lines_done_one_by_one():
    one_by_one = _guild_lines_one_by_one()
    world, content, hero = _stage("guild_hall")
    start = _snapshot(world, hero)
    done = _trade("trade_guild", {"sell": [{"item": "iron", "qty": 7}], "buy": [{"key": "kit", "qty": 2}, {"key": "lore:field_guide", "qty": 1}]})
    basket = _snapshot(world, hero)
    for key in ("coin", "pack", "owned", "stock", "ledger", "guilds"):
        assert basket[key] == pytest.approx(one_by_one[key]) if not isinstance(basket[key], dict) else basket[key] == one_by_one[key], key
    assert basket["coin"] != start["coin"] and basket["pack"].get("camp_kit") == 2 and basket["pack"].get("field_guide") == 1 and "iron" not in basket["pack"]
    [text] = [row["text"] for row in done["events"] if "traded at the guild hall" in row["text"]]
    assert "bought Camp kit" not in text and "2 Camp kit" in text and "sold 7 iron" in text
    assert len([row for row in done["events"] if "traded at" in row["text"]]) == 1, "one line in the log for the whole basket"


def _smithy_lines_one_by_one():
    world, content, hero = _stage("smithy")
    pieces = _stock(world, hero)
    session.interact(PLAYER, "buy_gear", None, {"piece": pieces[0].id})
    session.interact(PLAYER, "buy_gear", None, {"piece": pieces[1].id})
    session.interact(PLAYER, "buy_gear", None, {"basic": next(o["type"] for o in shop.basic_offers(world, content, "smithy", hero.region, shop.keeper(world, content, "smithy", hero.region, hero.place)) if o["ok"])})
    return _snapshot(world, hero), pieces


def test_a_gear_basket_charges_what_each_piece_charges_alone_and_hands_over_the_same_pieces():
    one_by_one, _ = _smithy_lines_one_by_one()
    world, content, hero = _stage("smithy")
    pieces = _stock(world, hero)
    basic = next(o["type"] for o in shop.basic_offers(world, content, "smithy", hero.region, shop.keeper(world, content, "smithy", hero.region, hero.place)) if o["ok"])
    _trade("trade_smithy", {"buy": [{"key": f"piece:{pieces[0].id}", "qty": 1}, {"key": f"piece:{pieces[1].id}", "qty": 1}, {"key": f"basic:{basic}", "qty": 1}]})
    basket = _snapshot(world, hero)
    assert basket["coin"] == pytest.approx(one_by_one["coin"]) and basket["owned"] == one_by_one["owned"] and basket["stock"] == one_by_one["stock"]
    assert basket["ledger"] == pytest.approx(one_by_one["ledger"])


def test_selling_some_of_a_stack_pays_the_same_price_for_each_unit_and_keeps_the_rest():
    world, content, hero = _stage("market")
    view = trade.view(world, content, hero, "trade_market")
    unit = next(l for l in view["sell"] if l["item"] == "iron")["unit"]
    before = hero.wealth
    _trade("trade_market", {"sell": [{"item": "iron", "qty": 3}]})
    assert hero.inventory["iron"] == pytest.approx(4.0)
    assert hero.wealth - before == pytest.approx(3 * unit)


def test_sales_are_settled_first_so_they_can_pay_for_what_is_bought():
    world, content, hero = _stage("guild_hall", wealth=2.0)
    world.regions[hero.region].stock["iron"] = 0.0
    refused = trade.refusal(world, content, hero, "trade_guild", None, {"buy": [{"key": "kit", "qty": 1}]})
    assert "short by" in refused
    assert trade.refusal(world, content, hero, "trade_guild", None, {"sell": [{"item": "iron", "qty": 7}], "buy": [{"key": "kit", "qty": 1}]}) == ""


def test_a_potion_is_bought_from_the_healer_at_the_infirmary_for_the_healers_price():
    world, content, hero = _stage("infirmary")
    healer = next(n for n in world.npcs.values() if n.place == hero.place and n.archetype == "healer")
    before, theirs = hero.wealth, healer.wealth
    _trade("trade_healer", {"buy": [{"key": "potion", "qty": 3}]}, healer.id)
    assert hero.inventory["healing_potion"] == 3
    assert before - hero.wealth == pytest.approx(3 * content.config["combat"]["potion_price"])
    assert healer.wealth - theirs == pytest.approx(3 * content.config["combat"]["potion_price"])


# --- time ----------------------------------------------------------------------------------------------------------------------------------------

def test_a_basket_takes_no_more_time_than_its_dearest_line_and_every_line_is_free_of_time_today(content):
    for action_id, spec in trade.vendor_specs(content).items():
        assert trade.basket_beats(content, spec) == 0
        for line in [*(spec.get("buy") or []), *([spec["sell"]] if spec.get("sell") else [])]:
            assert content.actions[line]["time"]["kind"] == "instant", line
        assert content.actions[action_id]["time"]["kind"] == "instant"
    slow = copy.deepcopy(content)
    slow.actions["buy_camp_kit"]["time"] = {"kind": "beats", "beats": 2}
    assert any("buy_camp_kit" in p for p in trade.problems(slow)), "a timed line would need the Trade action to take time: the check says so"


def test_confirming_a_basket_moves_no_clock():
    world, content, hero = _stage("guild_hall")
    cycle, hour = world.cycle, session._time_block(world)
    _trade("trade_guild", {"sell": [{"item": "iron", "qty": 2}], "buy": [{"key": "kit", "qty": 2}]})
    assert world.cycle == cycle and session._time_block(world) == hour


# --- a refusal changes nothing ---------------------------------------------------------------------------------------------------------------------

def test_a_basket_short_of_coin_is_refused_with_the_shortfall_and_nothing_changes():
    world, content, hero = _stage("guild_hall", wealth=7.0, have=0)
    before = _snapshot(world, hero)
    with pytest.raises(ValueError, match="short by"):
        _trade("trade_guild", {"buy": [{"key": "kit", "qty": 2}]})
    assert _snapshot(world, hero) == before


def test_a_basket_with_a_piece_that_is_gone_is_refused_whole_and_nothing_of_it_is_done():
    world, content, hero = _stage("smithy")
    pieces = _stock(world, hero)
    gone = pieces[1]
    gone.owner, gone.listed = "someone-else", ""                 # bought by another while the window was open
    before = _snapshot(world, hero)
    with pytest.raises(ValueError, match="not for sale here any more"):
        _trade("trade_smithy", {"buy": [{"key": f"piece:{pieces[0].id}", "qty": 1}, {"key": f"piece:{gone.id}", "qty": 1}]})
    after = _snapshot(world, hero)
    assert after == before, "the first piece was not bought either"


def test_a_basket_that_fails_in_its_later_lines_undoes_its_earlier_ones():
    world, content, hero = _stage("market", wealth=60.0)
    before = _snapshot(world, hero)
    with pytest.raises(ValueError):
        _trade("trade_market", {"sell": [{"item": "iron", "qty": 7}], "buy": [{"key": "lore:traveller_map", "qty": 1}, {"key": "lore:field_guide", "qty": 1}]})
    assert _snapshot(world, hero) == before and hero.inventory["iron"] == pytest.approx(7.0)


@pytest.mark.parametrize("basket,words", [
    ({}, "nothing is in the basket"),
    ({"buy": [{"key": "kit", "qty": 0}]}, "above nothing"),
    ({"buy": [{"key": "kit", "qty": 1.5}]}, "only sold whole"),
    ({"buy": [{"key": "kit", "qty": 1}, {"key": "kit", "qty": 1}]}, "twice"),
    ({"buy": [{"key": "tank", "qty": 1}]}, "not sold here"),
    ({"sell": [{"item": "healing_potion", "qty": 1}]}, "not something you can sell"),
    ({"sell": [{"item": "iron", "qty": 99}]}, "would take only"),
    ({"buy": [{"key": "kit", "qty": 99}]}, "no more than"),
])
def test_a_malformed_or_impossible_basket_is_refused_in_words(basket, words):
    world, content, hero = _stage("guild_hall", wealth=500.0)
    hero.inventory["healing_potion"] = 1
    before = _snapshot(world, hero)
    with pytest.raises(ValueError, match=words):
        _trade("trade_guild", basket)
    assert _snapshot(world, hero) == before


def test_the_window_refuses_a_basket_at_the_wrong_counter_before_anything_else():
    world, content, hero = _stage("market")
    with pytest.raises(ValueError, match="guild hall"):
        _trade("trade_guild", {"buy": [{"key": "kit", "qty": 1}]})


# --- details -------------------------------------------------------------------------------------------------------------------------------------

def test_a_piece_says_what_it_would_change_on_the_buyer_and_leaves_the_world_as_it_was():
    world, content, hero = _stage("smithy")
    pieces = _stock(world, hero)
    before = _snapshot(world, hero)
    info = trade.detail(world, content, hero, "trade_smithy", None, f"piece:{pieces[0].id}")["compare"]
    assert info["name"] and info["slots"] and info["slots"][0]["changes"], "the numbers that move, as the Equipment screen's compare shows them"
    assert any(row["stat"] == "attack" for row in info["slots"][0]["changes"])
    basic = next(k["key"] for k in trade.view(world, content, hero, "trade_smithy")["buy"] if k["key"].startswith("basic:"))
    assert trade.detail(world, content, hero, "trade_smithy", None, basic)["compare"]["slots"]
    assert _snapshot(world, hero) == before and not any(g.id.startswith("preview") for g in world.gear.values())


def test_a_supply_line_says_what_it_is_for():
    world, content, hero = _stage("guild_hall")
    assert "rest in a safe room" in trade.detail(world, content, hero, "trade_guild", None, "kit")["note"]
    assert "Read it from your Pack" in trade.detail(world, content, hero, "trade_guild", None, "lore:field_guide")["note"]


# --- nothing escapes the window, and the page is wired ----------------------------------------------------------------------------------------------

def test_every_buy_and_sell_action_a_player_can_take_belongs_to_a_counters_window(content):
    """A new buy or sell action that no counter's window lists would show up as a per-item row again: the check names it."""
    spending = ("buy_gear", "buy_camp_kit", "buy_lore", "buy_potion", "buy_essence", "sell_goods")
    found = {a for a, spec in content.actions.items() if any(k in (spec.get("effects") or {}) for k in spending)}
    assert found == trade.line_actions(content)
    assert set(trade.vendor_of_line(content)) == found


def test_a_per_item_row_says_which_window_does_it():
    world, content, hero = _stage("guild_hall")
    rows = {e["action"]: e for e in _menu()}
    assert rows["buy_camp_kit"]["trade"] == "trade_guild" and rows["sell_at_guild"]["trade"] == "trade_guild"
    assert "trade" not in rows["trade_guild"]


def test_the_page_opens_the_window_from_the_row_and_from_a_goals_step():
    place = (PLAYER_DIR / "screen_location.js").read_text(encoding="utf-8")
    cards = (PLAYER_DIR / "screen_class.js").read_text(encoding="utf-8")
    window = (PLAYER_DIR / "screen_trade.js").read_text(encoding="utf-8")
    index = (PLAYER_DIR / "index.html").read_text(encoding="utf-8")
    shell = (PLAYER_DIR / "shell.js").read_text(encoding="utf-8")
    carded = place.split("const CARDED", 1)[1].split("]", 1)[0]
    for action in VENDORS:
        assert f"'{action}'" in carded                                     # the row opens a card first, not an interact
    assert "entry.action.indexOf('trade_') === 0" in cards and "WG.openTrade(entry" in cards
    assert "x.trade" in place.split("WG.doStep = ", 1)[1].split("if (n.kind === 'move')", 1)[0]    # "Buy a healing potion" as a step opens the window
    assert 'id="win-trade"' in index and "/play/screen_trade.js" in index and "'win-trade'" in shell.split("WINDOW_VIEWS", 1)[1].split("]", 1)[0]
    assert "'win-trade': 'wide'" in shell
    assert "WG.windowHooks['win-trade']" in window and "WG.openTrade" in window


def test_the_window_is_keyboard_operable_and_confirms_with_one_action():
    window = (PLAYER_DIR / "screen_trade.js").read_text(encoding="utf-8")
    assert 'role="tablist"' in window and 'role="tab"' in window and "ArrowLeft" in window and "ArrowDown" in window       # tabs and lines walk with the arrow keys
    assert 'aria-label="Quantity of' in window and 'aria-label="One more' in window and 'aria-label="One fewer' in window  # a stepper says what it steps
    assert window.count("WG.interactNow(") == 1 and "{basket: sent}" in window                                           # one Confirm, one action, the whole basket
    assert "short by" in window and "disabled" in window                                                                  # a short purse says so and the button waits
    assert "role=\"alert\"" in window                                                                                   # a refusal is announced
    assert "'Escape'" not in window                                                                                     # Escape and Back are the shell's: the window handles no key of its own for closing


def test_the_equipment_screen_shares_its_compare_table_with_the_window():
    equip = (PLAYER_DIR / "screen_equip.js").read_text(encoding="utf-8")
    assert "WG.equipText = {changesTable: changesTable" in equip
    assert "WG.equipText.changesTable" in (PLAYER_DIR / "screen_trade.js").read_text(encoding="utf-8")


def test_trying_a_basket_on_a_copy_leaves_the_world_and_its_histories_alone():
    world, content, hero = _stage("guild_hall")
    for i in range(500):
        world.record("test", "someone", f"source-{i}", 1.0)     # a long game's ledger, and a long log of events
    before = _snapshot(world, hero)
    trial = trade._trial_world(world, content)
    assert trial.events == [] and trial.ledger == [] and trial.ledger_index == {}, "the copy starts with no history: a line only writes to one"
    assert trial.settings is world.settings and trial.content is content, "the rules are shared, not copied"
    trial.npcs[hero.id].wealth = 0.0
    trial.record("test", "someone", "else", 1.0)
    assert _snapshot(world, hero) == before and len(world.ledger) == before["ledger_rows"], "nothing done on the copy shows in the world"
