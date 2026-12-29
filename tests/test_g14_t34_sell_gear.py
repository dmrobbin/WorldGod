"""G14 T34: a player sells gear at the market and the smithy, in the Trade window's Sell tab. The counter pays the board's rate for a piece (its worth less market.board.tax) out of the
same purse that pays for a material (the region's treasury, else its chief settlement's purse), bounded by what that purse holds; the piece goes on the counter's own shelf, so it
sells again at the shop price. A worn piece comes off first. A piece with a crafter is not for sale. The basket rules are T31's: all of it or none of it, and no time."""
import random

import pytest

from test_g14_t31_trade import _snapshot, _stage, _stock, _trade
from test_sign_on_flow import PLAYER
from worldgod import counter, equipment, gear, session, shop, trade
from worldgod.money import total_coin, treasury_of, purse_of, _balance
from worldgod.rules import coin_of


def _spare(world, hero, category="dagger", material="iron", n=1):
    """Pieces in the hero's pack (not worn), made by the hero."""
    rng, out = random.Random(9), []
    for _ in range(n):
        piece = gear.forge(world, hero, category, material, rng)
        piece.owner, piece.stowed, piece.listed = hero.id, True, ""
        out.append(piece)
    return out


def _sell(action, basket):
    """Do a basket at a counter; the words the log gave (a refused basket raises ValueError with the reason, as the page shows it)."""
    return " ".join(e["text"] for e in _trade(action, basket)["events"])


def _refused(action, basket, words: str = ""):
    with pytest.raises(ValueError, match=words) as why:
        _trade(action, basket)
    return str(why.value)


def _payer_balance(world, hero):
    return _balance(world, counter._payer(world, hero.region, "market"))


def _lines(world, content, hero, action):
    return {l["key"]: l for l in trade.view(world, content, hero, action)["sell"] if l.get("gear")}


def _worn(world, hero):
    return {g.id: g for g in gear.worn_items(world, hero.id)}


# --- what the window lists -------------------------------------------------------------------------------------------------------------------------

def test_the_smithy_lists_weapons_and_armour_worn_and_in_the_pack_and_marks_the_worn_ones():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    lines = _lines(world, content, hero, "trade_smithy")
    assert f"piece:{spare.id}" in lines and not lines[f"piece:{spare.id}"]["worn"]
    worn = [g for g in gear.worn_items(world, hero.id)]
    assert worn and all(lines[f"piece:{g.id}"]["worn"] for g in worn)
    assert all(line["reason"] == "" and line["max"] == 1 and line["whole"] for line in lines.values())


def test_the_smithy_refuses_a_ring_and_a_focus_and_says_what_it_buys_and_the_market_takes_them():
    world, content, hero = _stage("smithy")
    ring = _spare(world, hero, "ring", "iron")[0]
    wand = _spare(world, hero, "wand", "gems")[0]
    lines = _lines(world, content, hero, "trade_smithy")
    for piece in (ring, wand):
        line = lines[f"piece:{piece.id}"]
        assert line["max"] == 0 and line["reason"] == "the smithy buys only weapons and armour"
    err = trade.refusal(world, content, hero, "trade_smithy", None, {"sell": [{"item": f"piece:{ring.id}", "qty": 1}]})
    assert err.endswith("the smithy buys only weapons and armour"), err
    world2, content2, hero2 = _stage("market")
    ring2 = _spare(world2, hero2, "ring", "iron")[0]
    line = _lines(world2, content2, hero2, "trade_market")[f"piece:{ring2.id}"]
    assert line["max"] == 1 and line["reason"] == ""


def test_a_piece_with_a_crafter_is_not_listed_and_cannot_be_sold():
    world, content, hero = _stage("smithy")
    ordered, ready, away = _spare(world, hero, n=3)
    ordered.job, ordered.custody = "enhance", "someone"
    ready.ready = True
    away.custody = "someone"
    lines = _lines(world, content, hero, "trade_smithy")
    assert not {f"piece:{g.id}" for g in (ordered, ready, away)} & set(lines)
    for piece in (ordered, ready, away):
        assert trade.refusal(world, content, hero, "trade_smithy", None, {"sell": [{"item": f"piece:{piece.id}", "qty": 1}]})


def test_the_smithy_and_market_list_nothing_of_another_persons_gear():
    world, content, hero = _stage("market")
    other = next(n for n in world.npcs.values() if not n.controlled_by and gear.by_owner(world).get(n.id))
    stranger = gear.by_owner(world)[other.id][0]
    assert f"piece:{stranger.id}" not in _lines(world, content, hero, "trade_market")
    assert trade.refusal(world, content, hero, "trade_market", None, {"sell": [{"item": f"piece:{stranger.id}", "qty": 1}]})


# --- the price and who pays --------------------------------------------------------------------------------------------------------------------------

def test_a_piece_fetches_its_worth_less_the_boards_tax_and_is_priced_the_same_at_both_counters():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    tax = counter.board(content)["tax"]
    unit = _lines(world, content, hero, "trade_smithy")[f"piece:{spare.id}"]["unit"]
    assert unit == pytest.approx(round(gear.worth(world, spare) * (1 - tax), 2)) == pytest.approx(counter.gear_unit(world, content, hero, spare))
    assert tax == 0.05
    assert unit < shop.smith_price(world, content, spare), "the counter buys low and sells at the shop price"


def test_the_haggler_skill_raises_what_a_piece_fetches_as_it_does_a_material():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    from worldgod import skills
    base = counter.gear_unit(world, content, hero, spare)
    real = skills.passive_total
    skills.passive_total = lambda w, p, key: 0.10 if key == "haggle_sell" else real(w, p, key)
    try:
        raised = counter.gear_unit(world, content, hero, spare)
        assert raised == pytest.approx(round(gear.worth(world, spare) * 0.95 * 1.10, 2)) and raised > base
    finally:
        skills.passive_total = real


@pytest.mark.parametrize("kind", ["smithy", "market"])
def test_selling_a_pack_piece_pays_from_the_treasury_and_puts_the_piece_on_the_counters_shelf(kind):
    world, content, hero = _stage(kind)
    spare = _spare(world, hero)[0]
    unit = counter.gear_unit(world, content, hero, spare)
    coin_before, payer_before, ledger = coin_of(world, hero), _payer_balance(world, hero), total_coin(world)
    text = _sell(f"trade_{kind}", {"sell": [{"item": f"piece:{spare.id}", "qty": 1}]})
    assert coin_of(world, hero) == pytest.approx(coin_before + unit)
    assert _payer_balance(world, hero) == pytest.approx(payer_before - unit)
    assert total_coin(world) == pytest.approx(ledger), "no coin is made or lost"
    assert spare.owner is None and spare.listed == kind and spare.region == hero.region and not spare.stowed
    assert spare in shop.stock(world, content, kind, hero.region)
    assert "sold" in text and gear.label(spare) in text


def test_a_sold_piece_is_for_sale_again_at_the_shop_price_in_the_buy_tab():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    _trade("trade_smithy", {"sell": [{"item": f"piece:{spare.id}", "qty": 1}]})
    buy = {l["key"]: l for l in trade.view(world, content, hero, "trade_smithy")["buy"]}
    line = buy[f"piece:{spare.id}"]
    assert line["price"] == pytest.approx(shop.haggled(world, hero, shop.smith_price(world, content, spare)))
    assert line["price"] > counter.gear_unit(world, content, hero, spare)


def test_the_smith_does_not_pay_the_player_out_of_nothing_a_purse_that_cannot_pay_refuses_the_piece():
    world, content, hero = _stage("market")
    first, second = _spare(world, hero, n=2)
    payer = counter._payer(world, hero.region, "market")
    need = counter.gear_unit(world, content, hero, first) + counter.gear_unit(world, content, hero, second)
    _drain(world, hero, payer, leave=need - 0.01)
    lines = _lines(world, content, hero, "trade_market")
    assert lines[f"piece:{first.id}"]["max"] == 1 and lines[f"piece:{second.id}"]["max"] == 1, "each could be paid for on its own"
    before = _snapshot(world, hero)
    _refused("trade_market", {"sell": [{"item": f"piece:{first.id}", "qty": 1}, {"item": f"piece:{second.id}", "qty": 1}]}, "cannot pay")
    assert _snapshot(world, hero) == before and first.owner == hero.id and second.owner == hero.id
    assert _sell("trade_market", {"sell": [{"item": f"piece:{first.id}", "qty": 1}]})


def _drain(world, hero, payer, leave: float):
    """Leave the region's paying purse holding only `leave` coin (the rest goes to another person, so the books still balance)."""
    from worldgod.money import transfer, person_account
    other = next(n for n in world.npcs.values() if not n.controlled_by and person_account(world, n) != payer)   # (a ruler's own account is the treasury)
    take = _balance(world, payer) - leave
    transfer(world, payer, person_account(world, other), take, "test")


# --- worn pieces ---------------------------------------------------------------------------------------------------------------------------------

def test_selling_a_worn_piece_takes_it_off_first_and_the_character_loses_what_it_gave():
    world, content, hero = _stage("smithy")
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    attack_before = equipment._numbers(equipment.combatant_of_person(world, hero))["attack"]
    _sell("trade_smithy", {"sell": [{"item": f"piece:{sword.id}", "qty": 1}]})
    assert sword.owner is None and sword.listed == "smithy" and not sword.stowed
    assert gear.worn(world, hero.id, "right_hand") is None
    assert equipment._numbers(equipment.combatant_of_person(world, hero))["attack"] < attack_before


def test_the_details_of_a_worn_piece_show_what_selling_it_takes_away_and_a_pack_piece_takes_nothing():
    world, content, hero = _stage("smithy")
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    spare = _spare(world, hero)[0]
    worn = trade.detail(world, content, hero, "trade_smithy", None, f"piece:{sword.id}")["sale"]
    assert worn["worn"] and worn["changes"] and worn["changes"][0]["delta"] < 0 and worn["pays"] == pytest.approx(counter.gear_unit(world, content, hero, sword))
    packed = trade.detail(world, content, hero, "trade_smithy", None, f"piece:{spare.id}")["sale"]
    assert not packed["worn"] and packed["changes"] == []
    assert sword.owner == hero.id and not sword.stowed, "reading changes nothing"


def test_a_two_hander_sold_leaves_the_other_hand_alone():
    world, content, hero = _stage("market")
    shield = _spare(world, hero, "shield", "iron")[0]
    shield.stowed, shield.slot = False, "left_hand"
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    assert _sell("trade_market", {"sell": [{"item": f"piece:{sword.id}", "qty": 1}]})
    assert gear.worn(world, hero.id, "left_hand") is shield


# --- the basket ----------------------------------------------------------------------------------------------------------------------------------

def test_a_basket_with_one_refused_line_changes_nothing():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    ring = _spare(world, hero, "ring", "iron")[0]
    before = _snapshot(world, hero)
    _refused("trade_smithy", {"sell": [{"item": f"piece:{spare.id}", "qty": 1}, {"item": f"piece:{ring.id}", "qty": 1}]}, "buys only weapons and armour")
    assert _snapshot(world, hero) == before and spare.owner == hero.id and not spare.listed


def test_a_sale_pays_for_a_purchase_in_the_same_basket_and_the_whole_is_instant():
    world, content, hero = _stage("smithy", wealth=0.5)
    spare = _spare(world, hero)[0]
    stock = _stock(world, hero, n=5)[0]
    price = shop.haggled(world, hero, shop.smith_price(world, content, stock))
    assert price > 0.5
    basket = {"sell": [{"item": f"piece:{spare.id}", "qty": 1}], "buy": [{"key": f"piece:{stock.id}", "qty": 1}]}
    short = trade.totals(world, content, hero, "trade_smithy", None, basket)
    assert short["after"] == pytest.approx(0.5 + counter.gear_unit(world, content, hero, spare) - price)
    cycle = world.cycle
    if short["after"] < 0:
        assert "short" in trade.refusal(world, content, hero, "trade_smithy", None, basket)
        hero.wealth = price
        world.coin_minted += price - 0.5
    _sell("trade_smithy", basket)
    assert world.cycle == cycle and stock.owner == hero.id and spare.owner is None


def test_two_pieces_in_one_basket_and_the_same_piece_twice():
    world, content, hero = _stage("market")
    a, b = _spare(world, hero, n=2)
    before = coin_of(world, hero)
    assert _sell("trade_market", {"sell": [{"item": f"piece:{a.id}", "qty": 1}, {"item": f"piece:{b.id}", "qty": 1}]})
    assert coin_of(world, hero) == pytest.approx(before + counter.gear_unit(world, content, hero, a) + counter.gear_unit(world, content, hero, b))
    c = _spare(world, hero)[0]
    _refused("trade_market", {"sell": [{"item": f"piece:{c.id}", "qty": 1}, {"item": f"piece:{c.id}", "qty": 1}]}, "twice")
    _refused("trade_market", {"sell": [{"item": f"piece:{c.id}", "qty": 2}]}, "one at a time")
    assert c.owner == hero.id


def test_a_material_and_a_piece_sell_together_at_the_market():
    world, content, hero = _stage("market")
    spare = _spare(world, hero)[0]
    before = coin_of(world, hero)
    expected = before + 3 * counter._unit(world, content, hero, "iron", "market") + counter.gear_unit(world, content, hero, spare)
    text = _sell("trade_market", {"sell": [{"item": "iron", "qty": 3}, {"item": f"piece:{spare.id}", "qty": 1}]})
    assert coin_of(world, hero) == pytest.approx(expected)
    assert "sold 3 iron" in text and gear.label(spare) in text


def test_the_smithy_sells_nothing_but_its_gear_so_a_material_is_not_taken_there():
    world, content, hero = _stage("smithy")
    assert not [l for l in trade.view(world, content, hero, "trade_smithy")["sell"] if not l.get("gear")]
    assert "iron" in (hero.inventory or {})
    assert trade.refusal(world, content, hero, "trade_smithy", None, {"sell": [{"item": "iron", "qty": 1}]}), "a material is not something the smithy buys"


def test_the_guild_and_the_infirmary_buy_no_gear():
    for kind, action in (("guild_hall", "trade_guild"), ("infirmary", "trade_healer")):
        world, content, hero = _stage(kind)
        _spare(world, hero)
        assert not [l for l in trade.view(world, content, hero, action).get("sell", []) if l.get("gear")], action


# --- the workshop (T36): armour, foci, rings and charms -------------------------------------------------------------------------------------------

def test_the_workshop_lists_armour_foci_and_charms_worn_and_in_the_pack_and_greys_a_weapon():
    world, content, hero = _stage("workshop")
    tunic, wand, ring, dagger = (_spare(world, hero, c, "iron")[0] for c in ("tunic", "wand", "signet_ring", "dagger"))
    lines = _lines(world, content, hero, "trade_workshop")
    for piece in (tunic, wand, ring):
        assert lines[f"piece:{piece.id}"]["max"] == 1 and lines[f"piece:{piece.id}"]["reason"] == "", piece.category
    assert lines[f"piece:{dagger.id}"]["max"] == 0
    assert lines[f"piece:{dagger.id}"]["reason"] == "the workshop buys only armour, foci and rings and charms"
    worn = [g for g in gear.worn_items(world, hero.id) if g.kind in ("armor", "focus", "trinket")]
    assert worn and all(lines[f"piece:{g.id}"]["worn"] and lines[f"piece:{g.id}"]["max"] == 1 for g in worn)
    note = trade.view(world, content, hero, "trade_workshop")["sell_note"]
    assert note.startswith("The workshop buys armour, foci and rings and charms") and "95 percent" in note


def test_a_sale_at_the_workshop_pays_from_the_treasury_and_puts_the_piece_on_the_workshop_shelf():
    world, content, hero = _stage("workshop")
    tunic = _spare(world, hero, "tunic", "iron")[0]
    unit = counter.gear_unit(world, content, hero, tunic)
    assert unit == pytest.approx(round(gear.worth(world, tunic) * 0.95, 2))
    coin_before, payer_before, ledger = coin_of(world, hero), _payer_balance(world, hero), total_coin(world)
    text = _sell("trade_workshop", {"sell": [{"item": f"piece:{tunic.id}", "qty": 1}]})
    assert coin_of(world, hero) == pytest.approx(coin_before + unit)
    assert _payer_balance(world, hero) == pytest.approx(payer_before - unit)
    assert total_coin(world) == pytest.approx(ledger)
    assert tunic.owner is None and tunic.listed == "workshop" and tunic in shop.stock(world, content, "workshop", hero.region)
    assert "sold" in text and gear.label(tunic) in text
    err = _refused("trade_workshop", {"sell": [{"item": f"piece:{_spare(world, hero, 'dagger', 'iron')[0].id}", "qty": 1}]}, "buys only armour")
    assert err.endswith("the workshop buys only armour, foci and rings and charms"), err


# --- the engine's own rules ----------------------------------------------------------------------------------------------------------------------

def test_the_trade_content_check_knows_the_new_key():
    world, content, hero = _stage("smithy")
    assert trade.problems(content) == []
    spec = content.config["trade"]["vendors"]["trade_smithy"]
    spec["sell_gear"] = ["weapon", "banner"]
    try:
        assert any("banner" in p for p in trade.problems(content))
    finally:
        spec["sell_gear"] = ["weapon", "armor"]


def test_the_sell_gear_effect_of_a_computer_is_untouched():
    """A CPU sells weapons through `sell_weapons`, which pays at the full worth from the region's people: this change does not touch it."""
    world, content, hero = _stage("market")
    action = content.actions["sell_weapons"]
    assert action["effects"] == {"sell_gear": "weapon"} and action["venue"] == "market"
    assert "sell_weapons" not in trade.line_actions(content)
