"""Buying a healing potion from a healer: an instant transaction at the infirmary, the coin going to the healer (potions.py)."""
from pathlib import Path

import pytest

from worldgod import agents, creation, locations, money, playerview, potions, session
from worldgod.invariants import check_invariants

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture
def shop():
    session.start(CONTENT_DIR, "potions", "none")
    session._state["characters"].clear()
    world, content = session.current()
    cls = next(c["id"] for c in creation.options(content)["classes"] if content.classes[c["id"]].get("caste") == "combat")
    session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    locations.settle(world, content)
    infirmary = next(p for p in world.sites[hero.site].places if world.places[p].kind == "infirmary")
    healer = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if potions.can_sell(content, n) and n.region == hero.region and not n.controlled_by)
    locations.put(world, healer, hero.site, infirmary)
    locations.put(world, hero, hero.site, infirmary)
    yield world, content, hero, healer
    session._state["characters"].clear()


def _entry(world, content, hero, healer):
    return next((e for e in agents.player_menu(world, content, hero) if e["action"] == "buy_potion" and e["target"] == healer.id), None)


def test_the_healers_potion_is_on_the_menu_with_its_price_and_no_time(shop):
    world, content, hero, healer = shop
    entry = _entry(world, content, hero, healer)
    assert entry is not None and entry["eligible"] is True
    from worldgod import refusals
    seen = refusals.for_entry(world, content, hero, entry)
    assert seen["time"]["kind"] == "instant" and seen["cost"]["coin"] == content.config["combat"]["potion_price"]
    assert seen["verb"] == "Buy a healing potion" and seen["missing"] == [] and seen["next_step"] is None


def test_the_place_screen_lists_the_service_with_its_price(shop):
    world, content, hero, healer = shop
    here = playerview.location(world, content, hero, world.cycle)["here"]
    row = next(r for r in here if r["id"] == healer.id)
    service = next(s for s in row["services"] if s["action"] == "buy_potion")
    assert service["provider_kind"] == "healer_in_region" and service["price"]["coin"] == content.config["combat"]["potion_price"]


def test_buying_moves_the_coin_to_the_healer_and_the_potion_to_the_buyer_with_nothing_minted_or_burned(shop):
    world, content, hero, healer = shop
    price = content.config["combat"]["potion_price"]
    healer.inventory["healing_potion"] = 2
    before_hero, before_healer, total = hero.wealth, healer.wealth, money.total_coin(world)
    minted, burned = world.coin_minted, world.coin_burned
    answer = session.interact(PLAYER, "buy_potion", healer.id)
    assert hero.inventory["healing_potion"] == 1 and healer.inventory["healing_potion"] == 1  # from their stock
    assert hero.wealth == pytest.approx(before_hero - price) and healer.wealth == pytest.approx(before_healer + price)
    assert (world.coin_minted, world.coin_burned) == (minted, burned) and money.total_coin(world) == pytest.approx(total)
    assert any(f"for {price:g} coin" in row["text"] and "healing potion" in row["text"] for row in answer["events"])
    assert check_invariants(world) == []


def test_a_healer_with_no_potions_makes_one_from_the_regions_herbs_and_then_runs_out(shop):
    world, content, hero, healer = shop
    healer.inventory.pop("healing_potion", None)
    region = world.regions[healer.region]
    region.stock["herbs"] = 1.0
    session.interact(PLAYER, "buy_potion", healer.id)
    assert hero.inventory["healing_potion"] == 1 and healer.inventory.get("healing_potion", 0) == 0 and region.stock["herbs"] == pytest.approx(0.0)
    entry = _entry(world, content, hero, healer)
    assert entry["eligible"] is False and "no potions left" in entry["reason"]
    with pytest.raises(ValueError, match="no potions left"):
        session.interact(PLAYER, "buy_potion", healer.id)
    from worldgod import refusals
    assert refusals.for_entry(world, content, hero, entry)["missing"][0]["label"] == entry["reason"]


def test_a_buyer_who_cannot_pay_is_told_how_much_they_have_and_where_to_earn_it(shop):
    world, content, hero, healer = shop
    price = content.config["combat"]["potion_price"]
    hero.wealth = price - 3
    entry = _entry(world, content, hero, healer)
    assert entry["eligible"] is False and entry["reason"] == "cannot afford it"
    from worldgod import refusals
    seen = refusals.for_entry(world, content, hero, entry)
    coin = next(m for m in seen["missing"] if m["what"] == "coin")
    assert coin["need"] == price and coin["have"] == price - 3 and coin["label"] == f"You have {price - 3:g} of {price:g} coin"
    assert seen["next_step"] is not None and seen["cost"]["coin"] == price
    with pytest.raises(ValueError, match="cannot afford"):
        session.interact(PLAYER, "buy_potion", healer.id)
    assert hero.inventory.get("healing_potion", 0) == 0


def test_the_healer_sells_at_the_infirmary_only_and_the_menu_says_where_to_go(shop):
    world, content, hero, healer = shop
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind == "square")
    locations.put(world, hero, hero.site, square)
    locations.put(world, healer, hero.site, square)  # even a healer who stands in the square does not sell there
    entries = [e for e in agents.player_menu(world, content, hero) if e["action"] == "buy_potion"]
    assert entries and not any(e["eligible"] for e in entries)
    from worldgod import refusals
    seen = refusals.for_entry(world, content, hero, entries[0])
    assert seen["missing"][0]["what"] == "place" and "infirmary" in seen["missing"][0]["label"].lower()
    assert seen["next_step"]["kind"] == "move" and seen["next_step"]["to"]["id"] == next(p for p in world.sites[hero.site].places if world.places[p].kind == "infirmary")


def test_each_healers_potion_is_on_the_menu_once(shop):
    world, content, hero, healer = shop
    entries = [(e["action"], e["target"]) for e in agents.player_menu(world, content, hero)]
    assert len(entries) == len(set(entries)), "an action with the same target is listed twice"
    assert entries.count(("buy_potion", healer.id)) == 1
    actions = agents.available_actions(hero, world, content)
    assert len(actions) == len(set(actions))
