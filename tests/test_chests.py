"""Treasure chests (docs/CHEST_DESIGN.md): rolled from the extra gold, due when a party first goes in, opened when their room
is cleared, settled by the run's outcome, and the god goes into debt when it cannot pay the tax."""
from pathlib import Path

import pytest

from worldgod import chests, dungeon_ops, expedition
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.money import total_coin
from worldgod.power import total_power
from worldgod.tester import make_allies

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="chests-test"):
    world = build_world(content, seed)
    content.config["dungeons"]["build_interval"] = 10**6  # the god makes no dungeons of its own during these tests
    return world


def party_in(world, content, size=2, level=20):
    """Adventurers of the combat caste (a party can only be made of them), ranked high enough for these dungeons."""
    from worldgod.model import NPC
    members = []
    for k in range(size):
        p = NPC(id=f"chest-hero-{k}", name=f"Hero {k + 1}", faction="crown", region="capital", archetype="guard",
                protected=False, cls="swordsman")
        initialise(p, content.classes["swordsman"], world, content, level)
        p.rank = "A"
        world.npcs[p.id] = p
        members.append(p)
    return members


def ledgers_hold(world):
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)
    assert total_power(world) == pytest.approx(world.power_minted - world.power_burned)


def test_the_extra_gold_is_the_4x_rate_less_the_old_rate(content):
    old = content.config["dungeons"]["reference_treasure"]  # treasure_of(reference_spend) at the old rate
    spend = content.config["dungeons"]["reference_spend"]
    assert chests.extra_gold(content, spend) == pytest.approx(old * 3)


def test_chests_are_rolled_from_the_extra_gold_and_never_exceed_it(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    due = chests.come_due(world, content, dungeon, cycle=1)
    assert due["chests"] > 0
    assert due["coin"] <= dungeon.chest_budget + 1e-6
    placed = sum(1 for r in dungeon.rooms for c in r.chests if c["kind"] != "spell")
    assert placed == due["chests"]


def test_chests_come_due_once_when_a_party_first_goes_in(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    first = chests.come_due(world, content, dungeon, cycle=1)
    second = chests.come_due(world, content, dungeon, cycle=2)
    assert first["chests"] > 0 and second["chests"] == 0


def test_a_dungeon_nobody_enters_costs_the_god_no_chest_power(content):
    world = fresh(content)
    god = world.gods["dungeon_god"]
    before = god.power
    dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    assert god.power == pytest.approx(before - 30)  # only the spend; no chest tax until someone goes in
    ledgers_hold(world)


def test_a_god_in_debt_cannot_make_a_dungeon(content):
    world = fresh(content)
    world.gods["dungeon_god"].power = -5.0
    with pytest.raises(ValueError, match="in debt"):
        dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)


def test_a_god_that_cannot_pay_the_tax_goes_into_debt(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    world.gods["dungeon_god"].power = 0.0  # nothing left to pay the tax with
    due = chests.come_due(world, content, dungeon, cycle=1)
    assert due["debt"] > 0
    assert chests.in_debt(world, "dungeon_god")


def test_a_run_settles_its_chests_by_outcome_and_keeps_the_ledgers(content):
    import random
    for seed in range(1, 7):
        world = fresh(content, seed=f"chest-run-{seed}")
        dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
        allies = party_in(world, content)
        party = expedition.form_party(world, content, [a.id for a in allies])
        record = expedition.run(world, content, dungeon, party, random.Random(seed), cycle=2)
        due = record.get("chests", 0)
        left = sum(1 for r in dungeon.rooms for c in r.chests if c["kind"] != "spell")  # a spell book or scroll is left where it lies by a party with no player in it
        if record["outcome"] == "cleared":
            assert left == 0  # every room was cleared, so every chest was opened and settled
        elif record["outcome"] == "wiped":
            assert left == due  # the chests the run opened went back to their rooms
        ledgers_hold(world)
