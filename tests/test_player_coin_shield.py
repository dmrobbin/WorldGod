"""A player's coin is not spent by the town's trade (docs/LOCATION_MODEL.md, 14.2). The shield (schedule.shielded) already kept a
player's character out of levies and famine. It must also keep them out of the people who pay for what a CPU earns or sells:
money.humans_with_coin, which pay_from_locals and customers_coin draw on. A player still pays for what they choose to buy."""
from pathlib import Path

import pytest

from worldgod import creation, locations, money
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.money import _balance, total_coin

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _hero(world, content, wealth=50.0, region="capital", pid="p1-character-x", player="p1"):
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 3}, pid, region, player_id=player)
    world.coin_minted += wealth - person.wealth  # endowed as session.create_character does: the ledger still balances
    person.wealth = wealth
    return person


def test_a_players_coin_is_unchanged_over_a_hundred_beats_when_they_take_no_paid_action(content):
    world = build_world(content, "coin-shield")
    heroes = [_hero(world, content, region=r, pid=f"p{i}-character-x", player=f"p{i}") for i, r in enumerate(("capital", "ashford", "lowmere"))]
    for _ in range(100):  # eight action ticks of CPU trade, crafting and selling in each region, and no slow tick
        run_cycle(world, content)
    assert [h.wealth for h in heroes] == [50.0, 50.0, 50.0]
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


def test_the_customers_of_a_trade_are_the_town_not_the_player(content):
    world = build_world(content, "coin-customers")
    hero = _hero(world, content, wealth=10_000.0)
    paying = money.humans_with_coin(world, "capital")
    assert hero.id not in {p.id for p in paying}
    before = money.customers_coin(world, "capital")
    hero.wealth = 0.0
    assert money.customers_coin(world, "capital") == before  # the player's purse is not counted as the town's custom
    seller = next(n for n in world.npcs.values() if n.region == "capital" and not n.controlled_by and n.wealth > 0)
    hero.wealth = 10_000.0
    taken = money.pay_from_locals(world, "capital", 500.0, ("person", seller.id), "a sale", 0.0, exclude=seller.id)
    assert taken > 0 and hero.wealth == 10_000.0


def test_a_player_still_pays_for_what_they_choose_to_buy(content):
    world = build_world(content, "coin-buy")
    hero = _hero(world, content)
    hero.region = "capital"
    stock = world.regions["capital"].stock
    stock["grain"] = 100.0
    from worldgod.rules import apply_effects
    action = {"label": "buys grain", "effects": {"trade_buy": {"item": "grain", "qty": 2}}}
    apply_effects(action, hero, None, world, __import__("random").Random(1))
    assert hero.wealth < 50.0 and hero.inventory["grain"] == 2
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)
