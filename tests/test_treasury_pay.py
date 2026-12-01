"""A realm's cost can be paid from its treasury, and it is refused when that would leave the treasury below its floor."""
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def setup_member(content, treasury):
    world = build_world(content, "treasury-pay")
    member = next(n for n in world.npcs.values() if n.faction and n.faction in world.factions)
    member.role = "member"
    member.wealth = 0.0  # a poor recruiter: the realm, not the purse, pays
    world.factions[member.faction].treasury = treasury
    return world, member


ACTION = {"label": "recruit", "effects": {"treasury_pay": 1.0, "recruit_commoner": True}, "requires": {}}


def test_a_treasury_payment_is_refused_below_the_floor(content):
    world, member = setup_member(content, treasury=content.config["economy"]["subsidy"]["treasury_floor"])
    assert requirements_met(ACTION, member, world) == "the realm's treasury is too low to pay for it"


def test_a_treasury_payment_comes_out_of_the_treasury_when_it_is_above_the_floor(content):
    floor = content.config["economy"]["subsidy"]["treasury_floor"]
    world, member = setup_member(content, treasury=floor + 50)
    assert requirements_met(ACTION, member, world) is None
    before = world.factions[member.faction].treasury
    import random
    other = next(n.id for n in world.npcs.values() if n.id != member.id)
    pay_only = {"label": "pay", "effects": {"treasury_pay": 1.0}, "requires": {}}
    apply_effects(pay_only, member, other, world, random.Random(0))
    assert world.factions[member.faction].treasury == pytest.approx(before - 1.0)


def test_a_refused_recruit_costs_the_treasury_nothing(content):
    import random
    floor = content.config["economy"]["subsidy"]["treasury_floor"]
    world, member = setup_member(content, treasury=floor + 50)
    member.stats["CHA"] = 10.0  # an average charisma: a high one makes every recruit certain, so none can be refused
    before = world.factions[member.faction].treasury
    other = next(n.id for n in world.npcs.values() if n.id != member.id)

    class Refuses(random.Random):
        def random(self):
            return 0.999999  # above any recruit chance: the commoner will not be persuaded

    apply_effects(ACTION, member, other, world, Refuses(0))
    assert world.factions[member.faction].treasury == pytest.approx(before)


def test_a_successful_recruit_is_paid_from_the_treasury(content):
    import random
    floor = content.config["economy"]["subsidy"]["treasury_floor"]
    world, member = setup_member(content, treasury=floor + 50)
    before = world.factions[member.faction].treasury
    other = next(n.id for n in world.npcs.values() if n.id != member.id)

    class Accepts(random.Random):
        def random(self):
            return 0.0  # always persuaded

    apply_effects(ACTION, member, other, world, Accepts(0))
    assert world.factions[member.faction].treasury == pytest.approx(before - 1.0)


def test_a_realm_cannot_recruit_when_its_treasury_cannot_cover_the_payroll(content):
    floor = content.config["economy"]["subsidy"]["treasury_floor"]
    world, member = setup_member(content, treasury=floor + 50)  # above the floor, but not ten cycles of the payroll
    gated = {"label": "recruit", "effects": {"recruit_commoner": True}, "requires": {"payroll_cover": 10}}
    assert requirements_met(gated, member, world) == "the realm cannot pay the wages of another man"
    world.factions[member.faction].treasury = 1e9
    assert requirements_met(gated, member, world) is None
