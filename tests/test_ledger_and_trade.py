from pathlib import Path
import random

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.economy import _famine
from worldgod.money import burn, collect_levies, price, total_coin, transfer, trip_profit, treasury_of
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="ledger-test"):
    return build_world(content, seed)


def test_every_coin_is_accounted_for_after_a_long_run(content):
    for seed in ("demo", "alpha"):
        world = build_world(content, seed)
        for _ in range(100):
            run_cycle(world, content, [])
        gap = total_coin(world) - (world.coin_minted - world.coin_burned)
        assert abs(gap) < 1e-6, f"coin appeared or vanished in {seed}: off by {gap}"


def test_no_action_grants_coin_outright(content):
    for aid, action in content.actions.items():
        assert action.get("effects", {}).get("wealth", 0) <= 0, f"{aid} grants coin outright"


def test_a_transfer_moves_coin_and_is_recorded(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    edda.wealth = 5.0
    before = total_coin(world)
    moved = transfer(world, ("person", "edda"), ("treasury", "crown"), 2.0, "a test")
    assert moved == pytest.approx(2.0)
    assert edda.wealth == pytest.approx(3.0)
    assert total_coin(world) == pytest.approx(before)
    assert any(e.metric == "coin" and e.source == "a test" for e in world.ledger)


def test_a_burn_leaves_the_economy(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    edda.wealth = 5.0
    before = total_coin(world)
    burn(world, ("person", "edda"), 2.0, "spent")
    assert total_coin(world) == pytest.approx(before - 2.0)


def test_famine_needs_a_significant_share_of_a_region_to_starve(content):
    world = fresh(content)
    capital = world.regions["capital"]
    people = [p for p in world.npcs.values() if p.region == "capital" and not p.protected]
    hungry = people[: max(1, int(len(people) * 0.05))]  # about 5%: below the threshold
    world.unfed = {p.id for p in hungry}
    before = {p.id: p.power for p in hungry}
    _famine(world, content, 1)
    assert all(p.power == pytest.approx(before[p.id]) for p in hungry), "a few hungry people do not starve a region"


def test_famine_hits_the_hungry_once_a_region_is_starving(content):
    world = fresh(content)
    people = [p for p in world.npcs.values() if p.region == "capital" and not p.protected]
    hungry = people[: max(2, int(len(people) * 0.5))]  # half the region: well past the threshold
    world.unfed = {p.id for p in hungry}
    before = {p.id: p.power for p in hungry}
    _famine(world, content, 1)
    assert any(p.power < before[p.id] for p in hungry)
    assert any(e.kind == "famine" and "Capital" in e.text for e in world.events)


def test_scarce_goods_cost_more_than_plentiful_ones(content):
    world = fresh(content)
    world.regions["capital"].stock["grain"] = 5.0
    scarce = price(world, "capital", "grain")
    world.regions["capital"].stock["grain"] = 500.0
    plentiful = price(world, "capital", "grain")
    assert scarce > plentiful


def test_a_merchant_pays_the_owner_a_tax_on_purchases(content):
    world = fresh(content)
    corin = world.npcs.get("corin")
    if corin is None:
        pytest.skip("no merchant in this world")
    corin.region = "capital"
    corin.wealth = 100.0
    world.regions["capital"].stock["grain"] = 50.0
    owner = treasury_of(world, "capital")
    before_owner = world.factions["crown"].treasury
    action = content.actions["trade_grain"]
    assert requirements_met(action, corin, world) is None
    apply_effects(action, corin, None, world, random.Random(0))
    assert corin.inventory.get("grain", 0) == pytest.approx(3)
    assert world.regions["capital"].stock["grain"] == pytest.approx(47.0)
    assert world.factions[owner[1]].treasury > before_owner  # the Crown takes its tax


def test_a_trip_is_refused_when_it_would_not_pay(content):
    world = fresh(content)
    trader = world.npcs.get("corin") or world.npcs[next(n.id for n in world.npcs.values()
                                                        if n.region == "ashford" and n.faction is None)]
    trader.region = "capital"
    trader.inventory = {}
    assert requirements_met(content.actions["travel_trade"], trader, world, "ashford") == "not worth the trip"


def test_a_trip_pays_when_goods_fetch_more_across_the_border(content):
    world = fresh(content)
    trader = world.npcs[next(n.id for n in world.npcs.values() if n.region == "capital" and n.faction is None)]
    trader.inventory = {"iron": 5.0}
    world.regions["capital"].stock["iron"] = 500.0  # plentiful here: cheap
    world.regions["ashford"].stock["iron"] = 0.0    # scarce there: dear
    assert trip_profit(world, trader, "ashford") > 0


def test_travel_takes_the_toll_into_the_destination_and_moves_the_trader(content):
    world = fresh(content)
    trader = world.npcs[next(n.id for n in world.npcs.values() if n.region == "capital" and n.faction is None)]
    trader.wealth = 10.0
    destination = treasury_of(world, "ashford")
    before = world.factions[destination[1]].treasury
    apply_effects(content.actions["travel_trade"], trader, "ashford", world, random.Random(0))
    assert trader.region == "ashford"
    assert world.factions[destination[1]].treasury == pytest.approx(before + content.config["market"]["toll"])


def test_work_is_paid_for_by_customers_not_by_the_realm(content):
    world = fresh(content)
    smith = world.npcs["brannoc"]
    for n in world.npcs.values():
        if n.region == smith.region and n.id != smith.id:
            n.wealth = 0.0
    assert requirements_met(content.actions["repair_for_coin"], smith, world) == \
        "no one here has the coin to pay for that"


def test_levies_go_into_the_settlement_purse(content):
    world = fresh(content)
    spot = next(s for s in world.settlements.values() if s.region == "capital")
    before = spot.purse
    for n in world.npcs.values():
        if n.region == "capital":
            n.wealth = max(n.wealth, 1.0)
    apply_effects(content.actions["collect_taxes"], world.npcs["calen"], None, world, random.Random(0))
    assert spot.purse == before  # the action only sets the levy up; nothing is taken yet (docs/TIMESCALE_PLAN.md)
    collect_levies(world)  # the slow tick takes it
    assert spot.purse > before
