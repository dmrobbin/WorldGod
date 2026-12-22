"""The money stays in circulation (docs/MONSTERS_G12.md section 13): what the realm spends is paid to someone, never burned."""
import random
from pathlib import Path

import pytest

from worldgod import money
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.gear import make_item
from worldgod.money import _balance, person_account, spend, total_coin
from worldgod.rules import apply_effects, is_human
from worldgod.schedule import day_beats
from worldgod.treasury import settlement_in

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


class Always(random.Random):
    def random(self):
        return 0.0


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}
    return c


@pytest.fixture
def world(content):
    return build_world(content, "circulation-test")


def ledgers_hold(world):
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


def test_circulation_is_switched_on(content):
    assert content.config["economy"]["circulate"] is True


def test_a_realm_cost_lands_in_the_settlement_that_collects_it(world):
    spot = settlement_in(world, "capital")
    soldier = next(n for n in world.npcs.values() if n.region == "capital" and n.faction is None and n.cls == "villager")
    soldier.wealth = 50.0
    before = total_coin(world)
    purse, burned = spot.purse, world.coin_burned
    spend(world, ("person", soldier.id), 10.0, "tested levy", "capital")
    assert soldier.wealth == pytest.approx(40.0)
    assert spot.purse == pytest.approx(purse + 10.0)
    assert world.coin_burned == burned and total_coin(world) == pytest.approx(before)


def test_a_wealth_lever_pays_the_town_rather_than_burning(world, content):
    spot = settlement_in(world, "capital")
    edda = world.npcs["edda"]
    edda.region = "capital"
    edda.wealth = 40.0
    purse, burned = spot.purse, world.coin_burned
    apply_effects({"label": "called the levy", "tags": ["order"], "effects": {"wealth": -5}}, edda, None, world, random.Random(0))
    assert edda.wealth == pytest.approx(35.0)
    assert spot.purse == pytest.approx(purse + 5.0)
    assert world.coin_burned == burned


def test_a_leaders_lever_goes_from_the_treasury_to_the_town(world, content):
    aldren = world.npcs["aldren"]
    spot = settlement_in(world, aldren.region)
    treasury, purse, burned = world.factions["crown"].treasury, spot.purse, world.coin_burned
    apply_effects({"label": "paid the court", "tags": ["order"], "effects": {"wealth": -10}}, aldren, None, world, random.Random(0))
    assert world.factions["crown"].treasury == pytest.approx(treasury - 10)
    assert spot.purse == pytest.approx(purse + 10)
    assert world.coin_burned == burned


def test_land_with_no_settlement_and_no_owner_is_a_true_sink(world, content):
    nobody = next(iter(world.regions.values()))
    nobody.owner = None
    world.settlements = {k: v for k, v in world.settlements.items() if v.region != nobody.id}  # moved out of the lookup, its coin goes with it
    person = next(iter(world.npcs.values()))
    person.wealth = 20.0
    minted = world.coin_minted = total_coin(world)
    burned = world.coin_burned
    assert money.purse_of(world, nobody.id) is None and money.treasury_of(world, nobody.id) is None
    spend(world, ("person", person.id), 5.0, "tested sink", nobody.id)
    assert world.coin_burned == pytest.approx(burned + 5.0)
    assert total_coin(world) == pytest.approx(minted - 5.0)


def test_the_switch_off_burns_as_before(world, content):
    content.config["economy"]["circulate"] = False
    spot = settlement_in(world, "capital")
    person = next(n for n in world.npcs.values() if n.region == "capital" and n.cls == "villager")
    person.wealth = 20.0
    purse, burned = spot.purse, world.coin_burned
    spend(world, ("person", person.id), 5.0, "tested", "capital")
    assert spot.purse == pytest.approx(purse) and world.coin_burned == pytest.approx(burned + 5.0)


def test_enchanting_and_enhancing_pay_the_crafter(world, content):
    enchanter = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    enchanter.cls = "enchanter"
    enchanter.region = "capital"
    client = next(n for n in world.npcs.values() if n.faction is None and n.cls == "villager" and n.id != enchanter.id)
    client.region = "capital"
    client.wealth = 1_000_000.0
    client.inventory["brood_essence_A"] = 2.0
    item = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    apply_effects(content.actions["commission_enchant"], client, enchanter.id, world, Always(0))
    before, client_before, burned = enchanter.wealth, client.wealth, world.coin_burned
    apply_effects(content.actions["enchant"], enchanter, item.id, world, Always(0))
    assert client.wealth < client_before
    assert enchanter.wealth - before == pytest.approx(client_before - client.wealth)  # what the client paid, the enchanter earned
    assert world.coin_burned == burned


def test_a_recruit_is_paid_the_signing_coin_by_the_realm(world, content):
    content.config["charisma"]["recruit_chance"] = 1.0
    edda = world.npcs["edda"]
    commoner = next(n for n in world.npcs.values() if n.region == edda.region and n.faction is None and is_human(world, n))
    treasury, wealth, burned = world.factions[edda.faction].treasury, commoner.wealth, world.coin_burned
    result = apply_effects(content.actions["recruit_commoner"], edda, commoner.id, world, Always(0))
    assert not result.get("refused")
    pay = content.actions["recruit_commoner"]["effects"]["treasury_pay"]
    assert world.factions[edda.faction].treasury == pytest.approx(treasury - pay)
    assert commoner.wealth == pytest.approx(wealth + pay)
    assert world.coin_burned == burned


def test_improving_the_town_pays_its_people_the_builders_wage(world, content):
    spot = settlement_in(world, "capital")
    spot.purse = 50.0
    calen = world.npcs["calen"]
    homes = [n for n in world.npcs.values() if n.home == f"settlement:{spot.id}" and not n.away and n.region == spot.region and is_human(world, n)]
    assert homes, "the town has people to build it"
    held = sum(n.wealth for n in homes)
    burned = world.coin_burned
    apply_effects(content.actions["improve_settlement"], calen, None, world, random.Random(0))
    assert spot.purse == pytest.approx(40.0)
    assert sum(n.wealth for n in homes) == pytest.approx(held + 10.0)
    assert world.coin_burned == burned


def test_a_week_burns_no_coin_and_loses_none(world, content):
    for _ in range(day_beats(content) * 7):
        run_cycle(world, content, [])
    assert world.coin_burned == pytest.approx(0.0, abs=1.0)  # nothing the realm spends is burned
    ledgers_hold(world)


def test_a_fortnight_with_circulation_off_burns_the_levy_coin(content):
    content.config["economy"]["circulate"] = False
    world = build_world(content, "circulation-off")
    for _ in range(day_beats(content) * 7):
        run_cycle(world, content, [])
    assert world.coin_burned > 1000.0  # the old behaviour: the levy and muster cost leave the economy
    ledgers_hold(world)


def test_long_run_the_coin_in_the_world_barely_changes_over_a_hundred_days(content):
    world = build_world(content, "circulation-long")
    start = total_coin(world)
    for _ in range(day_beats(content) * 100):
        run_cycle(world, content, [])
    ledgers_hold(world)
    assert total_coin(world) > start * 0.9  # loot is minted and a few sinks burn; the world keeps its money
    assert world.coin_burned < start * 0.05
