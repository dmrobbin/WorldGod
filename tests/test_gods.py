"""Gods: finite power, a ledger that conserves it, and no direct hand in the lives of people."""
from pathlib import Path

import pytest

from worldgod import power
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from beats import one_stage_per_beat
from worldgod.invariants import check_invariants
from worldgod.power import total_power

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="gods-test"):
    return build_world(content, seed)


def test_the_dungeon_god_starts_with_power_and_its_power_is_minted(content):
    world = fresh(content)
    god = world.gods["dungeon_god"]
    assert god.power == content.world["gods"]["dungeon_god"]["power"]
    assert world.power_minted == pytest.approx(god.power)
    assert total_power(world) == pytest.approx(world.power_minted)


def test_a_god_gains_income_each_cycle_and_power_stays_conserved(content):
    one_stage_per_beat(content)  # gods gain income on the strategic tick; this test counts five cycles of income, as before
    world = fresh(content)
    god = world.gods["dungeon_god"]
    start = god.power
    for _ in range(5):
        run_cycle(world, content, [])
    # what the god holds, in its pool and in the dungeons it has made, is what it started with plus its income
    held = god.power + sum(world.power_reserves.get(d.id, 0.0) for d in world.dungeons.values() if d.god == god.id)
    assert held == pytest.approx(start + 5 * god.income - world.power_burned)
    assert total_power(world) == pytest.approx(world.power_minted - world.power_burned)
    assert not [e for e in world.events if e.kind == "invariant"]


def test_a_god_cannot_commit_more_power_than_they_have(content):
    world = fresh(content)
    god = world.gods["dungeon_god"]
    start = god.power
    moved = power.commit(world, "dungeon_god", "holder-a", start + 500, "test")
    assert moved == pytest.approx(start)  # all of it, and no more
    assert god.power == pytest.approx(0.0)
    assert power.commit(world, "dungeon_god", "holder-b", 10, "test") == 0.0


def test_committed_power_returns_to_the_god_and_the_ledger_balances(content):
    world = fresh(content)
    before = world.gods["dungeon_god"].power
    power.commit(world, "dungeon_god", "holder-a", 40, "test")
    assert world.power_reserves["holder-a"] == pytest.approx(40)
    back = power.release(world, "holder-a", "dungeon_god", 40, "test")
    assert back == pytest.approx(40)
    assert "holder-a" not in world.power_reserves
    assert world.gods["dungeon_god"].power == pytest.approx(before)
    assert total_power(world) == pytest.approx(world.power_minted - world.power_burned)


def test_power_that_is_burned_leaves_the_world_and_is_counted(content):
    world = fresh(content)
    power.commit(world, "dungeon_god", "holder-a", 40, "test")
    gone = power.burn(world, "holder-a", 15, "test")
    assert gone == pytest.approx(15)
    assert world.power_burned == pytest.approx(15)
    assert total_power(world) == pytest.approx(world.power_minted - world.power_burned)


def test_a_broken_ledger_is_reported_by_the_invariants(content):
    world = fresh(content)
    world.gods["dungeon_god"].power += 7.0  # power from nowhere
    problems = check_invariants(world)
    assert any("divine power" in p for p in problems)


def test_a_god_is_not_a_person_in_the_world(content):
    world = fresh(content)
    assert "dungeon_god" not in world.npcs and "dungeon_god" not in world.players
    assert "dungeon_god" not in world.goddesses


def test_a_god_with_negative_power_is_rejected_by_validation(content):
    from worldgod.content import validate_content
    content.world["gods"]["dungeon_god"]["power"] = -1
    assert any("god dungeon_god" in e for e in validate_content(content))
