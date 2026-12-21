"""The realm's subsidy: specialists short of coin are helped by the realm that holds their land.

Coin is only ever moved, never made: each subsidy is a transfer from the realm's treasury to a person.
"""
from pathlib import Path
import random

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.money import total_coin
from worldgod.rules import apply_effects, requirements_met
from worldgod.treasury import buy_food, open_subsidies, subsidy_for, subsidy_owner

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
SPECIALIST_CLASSES = ("blacksmith", "tailor", "innkeeper", "farmer", "farmer", "hunter", "healer", "blacksmith")


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="subsidy-test"):
    return build_world(content, seed)


def a_specialist(world, cls="blacksmith"):
    """A human of the given specialist class, in a region that has an owner."""
    person = next(n for n in sorted(world.npcs.values(), key=lambda p: p.id)
                  if n.cls == "villager" and world.regions[n.region].owner in world.factions)
    person.cls = cls
    return person


def only_this_person_hungry(world, person, coin=0.0):
    """Everyone else has plenty of coin, so only `person` is short of food."""
    for other in world.npcs.values():
        other.wealth = 10.0
    person.wealth = coin


def test_a_short_specialist_is_fed_by_the_realm_that_holds_their_land(content):
    content.config["economy"]["subsidy"]["food"] = True  # the mechanism, with the switch on (shipped off: the food stipend, stipend.py, does this now)
    world = fresh(content)
    specialist = a_specialist(world)
    only_this_person_hungry(world, specialist)
    owner = world.factions[world.regions[specialist.region].owner]
    owner.treasury = 400.0
    open_subsidies(world, content)

    buy_food(world, content, 1.0, limit=1000.0)

    assert specialist.id not in world.unfed


def test_the_subsidy_moves_coin_and_creates_none(content):
    world = fresh(content)
    specialist = a_specialist(world)
    only_this_person_hungry(world, specialist)
    world.factions[world.regions[specialist.region].owner].treasury = 400.0
    open_subsidies(world, content)
    before = total_coin(world)

    buy_food(world, content, 1.0, limit=1000.0)

    assert total_coin(world) == pytest.approx(before)


def test_a_person_whose_class_is_not_subsidised_is_not_helped(content):
    world = fresh(content)
    guard = a_specialist(world, cls="sentinel")  # sentinels are not on the subsidy list, so no realm pays their food
    assert "sentinel" not in content.config["economy"]["subsidy"]["classes"]
    only_this_person_hungry(world, guard)
    world.factions[world.regions[guard.region].owner].treasury = 400.0
    open_subsidies(world, content)

    buy_food(world, content, 1.0, limit=1000.0)

    assert guard.id in world.unfed


def test_no_subsidy_while_the_treasury_is_at_or_below_the_floor(content):
    world = fresh(content)
    specialist = a_specialist(world)
    only_this_person_hungry(world, specialist)
    world.factions[world.regions[specialist.region].owner].treasury = 100.0  # the floor itself
    open_subsidies(world, content)

    buy_food(world, content, 1.0, limit=1000.0)

    assert specialist.id in world.unfed


def test_the_subsidy_is_capped_by_the_cycles_budget(content):
    world = fresh(content)
    specialist = a_specialist(world)
    owner_id = world.regions[specialist.region].owner
    world.factions[owner_id].treasury = 400.0
    open_subsidies(world, content)
    budget = world.subsidy_budget[owner_id]

    paid = subsidy_for(world, owner_id, specialist, shortfall=10_000.0, reason="test")

    assert 0 < paid <= budget + 1e-9
    assert world.subsidy_budget[owner_id] == pytest.approx(budget - paid)


def test_the_work_subsidy_is_off_by_default(content):
    world = fresh(content)
    specialist = a_specialist(world)
    only_this_person_hungry(world, specialist)
    world.factions[world.regions[specialist.region].owner].treasury = 400.0
    open_subsidies(world, content)

    assert subsidy_owner(world, content, specialist, "work") is None


def test_the_work_subsidy_pays_a_specialist_whose_customers_have_no_coin(content):
    content.config["economy"]["subsidy"]["work"] = True
    world = fresh(content)
    specialist = a_specialist(world)
    for other in world.npcs.values():
        other.wealth = 0.0
    owner = world.factions[world.regions[specialist.region].owner]
    owner.treasury = 400.0
    open_subsidies(world, content)
    action = content.actions["repair_for_coin"]

    assert requirements_met(action, specialist, world) is None
    before_owner = owner.treasury
    apply_effects(action, specialist, None, world, random.Random(0))

    assert specialist.wealth > 0
    assert owner.treasury < before_owner


def test_a_full_age_with_the_food_subsidy_pays_out_and_keeps_every_ledger(content):
    # Famine is a V1 balance question, not a rule the engine guarantees: this checks the subsidy works and the books hold.
    # The food subsidy is off in the shipped config (the food stipend, stipend.py, replaces it): this switches it on and the stipend off, and runs to the first weekly
    # tick, when food is bought and the subsidy is paid (the old loop stopped three slow ticks in, before any week).
    content.config["economy"]["subsidy"]["food"] = True
    content.config["economy"]["stipend"]["enabled"] = False
    world = fresh(content, seed="subsidy-age")
    subsidised = 0.0
    from worldgod.schedule import day_beats
    for _ in range(day_beats(content) * 7 + 1):
        run_cycle(world, content, [])
        subsidised += sum(e.delta for e in world.ledger if e.metric == "coin" and e.cycle == world.cycle
                          and "realm subsidy" in e.source)
    assert subsidised > 0
    assert not [e for e in world.events if e.kind == "invariant"]
