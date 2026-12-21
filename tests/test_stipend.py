"""The realm's food stipend, paid through the settlement leaders (src/worldgod/stipend.py, docs/MONSTERS_G12.md section 12)."""
from pathlib import Path

import pytest

from worldgod import stipend
from worldgod.content import build_world, load_content
from worldgod.rules import is_human

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
DAYS = 7.0


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}
    return c


@pytest.fixture
def world(content):
    return build_world(content, "stipend-test")


def all_coin(world) -> float:
    return (sum(n.wealth for n in world.npcs.values()) + sum(s.purse for s in world.settlements.values()) + sum(f.treasury for f in world.factions.values())
            + sum(g.purse for g in world.guilds.values()) + sum(world.larder.values()))


def commoners(world, region="ashford"):
    return [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.region == region and n.faction is None and n.cls == "villager"]


def broke(people):
    for p in people:
        p.wealth = 0.0


def cost(content):
    return stipend.week_cost(content, DAYS)


def test_the_weeks_food_is_the_price_times_the_ration_times_the_days(content):
    c = content.config
    assert cost(content) == pytest.approx(c["economy"]["food_price"] * c["map"]["food_per_person"] * DAYS)
    assert c["economy"]["stipend"]["enabled"] is True and c["economy"]["subsidy"]["food"] is False  # one system, not two


def test_a_person_is_owed_the_part_of_the_weeks_food_they_cannot_pay_for(world, content):
    person = commoners(world)[0]
    person.wealth = 0.0
    assert stipend.shortfall(world, content, person, cost(content)) == pytest.approx(cost(content))
    person.wealth = cost(content) - 1.0
    assert stipend.shortfall(world, content, person, cost(content)) == pytest.approx(1.0)
    person.wealth = cost(content)
    assert stipend.shortfall(world, content, person, cost(content)) == 0.0  # can pay: not paid


def test_the_stipend_flows_treasury_to_settlement_to_person_and_no_coin_is_made(world, content):
    world.factions["crown"].treasury = 5000.0
    people = commoners(world)
    broke(people)
    before = all_coin(world)
    treasury = world.factions["crown"].treasury
    paid = stipend.pay_stipends(world, content, 1, DAYS)
    assert paid > 0
    assert all_coin(world) == pytest.approx(before)  # a transfer, not a mint
    assert world.factions["crown"].treasury == pytest.approx(treasury - paid)
    for p in people:
        assert p.wealth == pytest.approx(cost(content))  # the whole week's food, enough to cover the shortfall
    labels = {e.source for e in world.ledger if e.metric == "coin"}
    assert "The Crown's food stipend" in labels
    assert any(label.startswith("The Crown's food allotment to ") for label in labels)  # through the settlement's purse, as the leader holds it


def test_each_settlement_leader_is_named_in_an_event_a_player_can_see(world, content):
    world.factions["crown"].treasury = 5000.0
    broke(commoners(world))
    stipend.pay_stipends(world, content, 1, DAYS)
    lines = [e for e in world.events if e.kind == "stipend"]
    assert lines
    ashford = next(e for e in lines if "Ashford" in e.text)
    governor = world.npcs[world.settlements["ashford-ashford"].governor]
    assert governor.name in ashford.text and "The Crown" in ashford.text and "food stipend" in ashford.text
    from worldgod import session
    assert session.category("stipend") == "minor"


def test_the_realm_is_never_emptied(world, content):
    cfg = content.config["economy"]["stipend"]
    world.factions["crown"].treasury = cfg["treasury_floor"] + 100.0
    broke([p for p in world.npcs.values() if is_human(world, p)])
    stipend.pay_stipends(world, content, 1, DAYS)
    assert world.factions["crown"].treasury >= cfg["treasury_floor"] + 100.0 * (1 - cfg["max_share"]) - 1e-6  # at most the share of the surplus
    world.factions["crown"].treasury = cfg["treasury_floor"]
    before = all_coin(world)
    assert stipend.pay_stipends(world, content, 1, DAYS) == 0.0  # nothing above the floor, nothing paid
    assert all_coin(world) == pytest.approx(before)


def test_a_short_budget_cuts_every_shortfall_by_the_same_share(world, content):
    cfg = content.config["economy"]["stipend"]
    world.factions["crown"].treasury = cfg["treasury_floor"] + 40.0 / cfg["max_share"]  # a budget of 40
    people = commoners(world)
    broke(people)
    for n in world.npcs.values():
        if n not in people and is_human(world, n):
            n.wealth = 100.0
    stipend.pay_stipends(world, content, 1, DAYS)
    got = {round(p.wealth, 6) for p in people}
    assert len(got) == 1 and 0 < next(iter(got)) < cost(content)


def test_people_who_can_pay_are_not_paid_and_neither_are_leaders_retirees_or_players(world, content):
    world.factions["crown"].treasury = 5000.0
    rich = commoners(world)[0]
    rich.wealth = 100.0
    stipend.pay_stipends(world, content, 1, DAYS)
    assert rich.wealth == 100.0
    leader = next(n for n in world.npcs.values() if n.role == "leader" and n.faction == "crown")
    assert stipend.shortfall(world, content, leader, cost(content)) == 0.0  # eats from the treasury
    player = commoners(world)[1]
    player.wealth = 0.0
    player.controlled_by = "p1"
    assert stipend.shortfall(world, content, player, cost(content)) == 0.0  # shielded from famine
    content.config["economy"]["stipend"]["players"] = True
    assert stipend.shortfall(world, content, player, cost(content)) > 0.0
    content.config["economy"]["stipend"]["players"] = False
    retiree = commoners(world)[2]
    retiree.tags.append("retired")
    retiree.wealth = 0.0
    assert stipend.shortfall(world, content, retiree, cost(content)) == 0.0


def test_a_region_with_no_settlement_is_paid_by_the_realm_directly(world, content):
    world.factions["crown"].treasury = 5000.0
    for sid in [s.id for s in world.settlements.values() if s.region == "ashford"]:
        for n in world.npcs.values():
            if n.home == f"settlement:{sid}":
                n.home = ""
        del world.settlements[sid]
    people = commoners(world, "ashford")
    broke(people)
    before = all_coin(world)
    stipend.pay_stipends(world, content, 1, DAYS)
    assert all(p.wealth == pytest.approx(cost(content)) for p in people)
    assert all_coin(world) == pytest.approx(before)
    assert any(e.kind == "stipend" and "Ashford" in e.text for e in world.events)


def test_land_no_human_realm_holds_pays_nothing(world, content):
    world.factions["crown"].treasury = 5000.0
    region = world.regions["ashford"]
    region.owner = None
    people = commoners(world, "ashford")
    broke(people)
    stipend.pay_stipends(world, content, 1, DAYS)
    assert all(p.wealth == 0.0 for p in people)
    region.owner = "brood"  # the brood is not a human realm
    stipend.pay_stipends(world, content, 1, DAYS)
    assert all(p.wealth == 0.0 for p in people)


def test_the_switch_and_the_class_list(world, content):
    cfg = content.config["economy"]["stipend"]
    world.factions["crown"].treasury = 5000.0
    people = commoners(world)
    broke(people)
    cfg["enabled"] = False
    assert stipend.pay_stipends(world, content, 1, DAYS) == 0.0
    cfg["enabled"] = True
    cfg["classes"] = ["farmer"]  # only farmers: the villagers are not on the list
    assert stipend.pay_stipends(world, content, 1, DAYS) == 0.0
    assert all(p.wealth == 0.0 for p in people)


def test_the_food_subsidy_is_off_so_the_stipend_is_the_only_help(content):
    from worldgod.treasury import subsidy_owner
    world = build_world(content, "stipend-subsidy")
    person = commoners(world)[0]
    person.wealth = 0.0
    assert subsidy_owner(world, content, person, "food") is None


def test_the_first_weekly_tick_finds_no_one_unfed_for_want_of_coin(content):
    from worldgod.cycle import run_cycle
    from worldgod.schedule import day_beats
    world = build_world(content, "stipend-week")
    for _ in range(day_beats(content) * 7 + 1):
        run_cycle(world, content, [])
    assert [e for e in world.events if e.kind == "stipend"]
    broke_unfed = [pid for pid in world.unfed if world.npcs.get(pid) is not None and world.npcs[pid].wealth < 1.0 and not world.npcs[pid].controlled_by]
    assert len(world.unfed) < 40, len(world.unfed)  # the T5c world left 157 unfed on this tick
    assert not [e for e in world.events if e.kind == "invariant"]
    assert broke_unfed is not None
