from pathlib import Path
import random

import pytest

from worldgod.balance import update_balance
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.economy import produce_and_eat
from worldgod.rules import apply_effects, requirements_met
from worldgod.treasury import buy_food, living_costs, payroll, remit, settlement_in

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="economy-flows"):
    return build_world(content, seed)


def a_villager(world):
    return next(n for n in world.npcs.values() if n.cls == "villager")


def test_wealth_no_longer_decays_toward_a_base(content):
    world = fresh(content)
    person = a_villager(world)
    person.wealth = 7.0
    update_balance(world, content)
    assert person.wealth == pytest.approx(7.0)


def test_food_is_paid_for_and_the_coin_goes_to_the_owner(content):
    world = fresh(content)
    person = a_villager(world)
    for other in world.npcs.values():  # everyone is fed from their own coin
        other.wealth = 10.0
    owner = world.factions[world.regions[person.region].owner]
    price = content.config["economy"]["food_price"]
    before_owner, before_person = owner.treasury, person.wealth
    everyone = {p.id: p.wealth for p in world.npcs.values()}
    faction_treasuries = {f: fac.treasury for f, fac in world.factions.items()}
    buy_food(world, content, 1.0, limit=1000.0)
    assert before_person - person.wealth == pytest.approx(price)
    # Everyone in a region the owner holds pays the owner from their purse. A faction leader pays from the faction's
    # treasury, so the leaders in those regions are counted through their treasuries (the owner's own leader pays
    # itself: no net). The owner may hold more than one region now (the Crown holds the capital and Ashford).
    held = {r.id for r in world.regions.values() if r.owner == owner.id}
    paid_by_people = sum(everyone[p.id] - p.wealth for p in world.npcs.values() if p.region in held)
    paid_by_leaders = sum(faction_treasuries[f] - fac.treasury for f, fac in world.factions.items()
                          if f != owner.id and world.npcs[fac.leader_id].region in held)
    assert owner.treasury - before_owner == pytest.approx(paid_by_people + paid_by_leaders)


def test_a_person_with_no_coin_goes_hungry(content):
    world = fresh(content)
    for person in world.npcs.values():
        person.wealth = 0.0
    buy_food(world, content, 1.0, limit=100.0)
    assert world.unfed, "someone with no coin cannot buy their food"


def test_rent_and_tax_go_to_the_settlement_purse(content):
    world = fresh(content)
    person = world.npcs["edda"]  # in the capital, which has a city
    person.wealth = 5.0
    spot = settlement_in(world, person.region)
    before = spot.purse
    living_costs(world, content)
    assert spot.purse > before


def test_an_employee_is_paid_from_the_treasury(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    crown = world.factions["crown"]
    wage = content.config["economy"]["wages"]["sentinel"]
    wealth, treasury = edda.wealth, crown.treasury
    payroll(world, content, 1)
    assert edda.wealth == pytest.approx(wealth + wage)
    paid_out = treasury - crown.treasury
    assert paid_out >= wage - 1e-9, "the treasury pays out at least Edda's wage"


def test_an_unpaid_employee_refuses_to_work(content):
    world = fresh(content)
    world.factions["crown"].treasury = 0.0
    payroll(world, content, 1)
    assert "edda" in world.refusing


def test_an_employee_who_goes_unpaid_defects_to_a_neighbour(content):
    world = fresh(content)
    world.factions["crown"].treasury = 0.0
    edda = world.npcs["edda"]
    for cycle in range(1, content.config["economy"]["defect_after"] + 1):
        payroll(world, content, cycle)
    assert edda.faction != "crown", "an unpaid guard takes shelter elsewhere"
    assert any(e.kind == "defection" for e in world.events)


def test_a_governor_sends_the_surplus_to_the_king(content):
    world = fresh(content)
    spot = settlement_in(world, "capital")
    spot.purse = 100.0
    treasury = world.factions["crown"].treasury
    remit(world, content)
    assert world.factions["crown"].treasury > treasury
    assert spot.purse < 100.0


def test_a_leaders_spending_comes_from_the_treasury(content):
    world = fresh(content)
    aldren = world.npcs["aldren"]
    aldren.wealth = 0.0
    treasury = world.factions["crown"].treasury
    action = {"label": "paid the court", "tags": ["order"], "effects": {"wealth": -10}}  # not trade: no charisma discount
    apply_effects(action, aldren, None, world, random.Random(0))
    assert world.factions["crown"].treasury == pytest.approx(treasury - 10)
    assert aldren.wealth == 0.0


def test_a_governor_can_improve_their_town_and_others_cannot(content):
    world = fresh(content)
    spot = settlement_in(world, "capital")
    spot.purse = 50.0
    calen = world.npcs["calen"]  # governs the capital
    assert requirements_met(content.actions["improve_settlement"], calen, world) is None
    edda = world.npcs["edda"]
    assert requirements_met(content.actions["improve_settlement"], edda, world) == "it is not their town to govern"


def test_no_faction_goes_bankrupt_in_the_first_fifty_cycles(content):
    for seed in ("demo", "alpha", "beta"):
        world = build_world(content, seed)
        for _ in range(50):
            run_cycle(world, content, [])
            for faction in [f for f in world.factions if world.factions[f].human]:  # the realm: the Crown
                assert world.factions[faction].treasury > 0, f"{faction} ran dry in {seed}"
        assert not [e for e in world.events if e.kind == "invariant"]


def test_a_full_age_of_the_economy_stays_consistent(content):
    world = build_world(content, "economy-age-2")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert all(f.treasury >= 0 for f in world.factions.values())


def test_a_leaders_treasury_is_not_taxed_by_the_realm_itself(content):
    world = fresh(content)
    world.factions["crown"].treasury = 400.0
    living_costs(world, content)
    assert world.factions["crown"].treasury == pytest.approx(400.0)  # no tax from the realm's own treasury
