from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.goddess import assess, discord_against, has_affinity

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content):
    return build_world(content, "discord-test")


def last_discord(world):
    return [r for r in world.goddess_log if r.goddess == "discord"][-1]


def test_discord_starts_against_the_lean_of_the_balance():
    assert discord_against(30) == "chaos"    # the realm leans order, so she pushes chaos
    assert discord_against(-30) == "order"   # the realm leans chaos, so she pushes order


def test_discord_gains_more_power_the_more_unstable_the_realm(content):
    world = fresh(content)
    d = world.goddesses["discord"]
    world.pressure.score = 0
    before = d.power
    assess(world, content, 1)
    calm_gain = d.power - before
    world.pressure.score = 100
    before = d.power
    assess(world, content, 2)
    extreme_gain = d.power - before
    assert extreme_gain > calm_gain


def test_discord_keeps_her_side_until_it_reaches_its_extreme(content):
    world = fresh(content)
    d = world.goddesses["discord"]
    d.power = 500
    world.pressure.score = 40          # leaning order: she starts on chaos
    assess(world, content, 1)
    assert d.side == "chaos" and d.phase == "push"
    world.pressure.score = -50         # the balance has swung toward chaos, but not to -80
    assess(world, content, 2)
    assert d.side == "chaos" and d.phase == "push"


def test_discord_relents_at_the_extreme_and_waits(content):
    world = fresh(content)
    d = world.goddesses["discord"]
    d.power = 500
    world.pressure.score = 40
    assess(world, content, 1)
    world.pressure.score = -85         # chaos has been pushed to its extreme
    assess(world, content, 2)
    assert d.phase == "relent" and d.side == "chaos"
    assert last_discord(world).action == "waits"


def test_discord_stays_relenting_until_the_balance_swings_back_to_plus_fifteen(content):
    world = fresh(content)
    d = world.goddesses["discord"]
    d.power = 500
    d.side, d.phase = "chaos", "relent"  # she has already pushed chaos to its extreme
    world.pressure.score = -85
    assess(world, content, 1)
    world.pressure.score = 10          # not far enough back
    assess(world, content, 2)
    assert d.side == "chaos" and d.phase == "relent"
    world.pressure.score = 15          # the balance has swung back to +15
    assess(world, content, 3)
    assert d.side == "order" and d.phase == "push"


def test_discord_switches_sides_only_after_relenting_at_the_other_extreme(content):
    world = fresh(content)
    d = world.goddesses["discord"]
    d.power = 500
    d.side, d.phase = "order", "relent"  # she has just pushed order to +80 and relented
    world.pressure.score = -10
    assess(world, content, 1)
    assert d.side == "order"            # not yet -15
    world.pressure.score = -15
    assess(world, content, 2)
    assert d.side == "chaos" and d.phase == "push"


def test_discord_champions_belong_to_factions_that_want_her_side(content):
    world = fresh(content)
    world.goddesses["discord"].power = 500
    world.pressure.score = -30         # she favours order
    assess(world, content, 1)
    blessed = [c for c in world.champions if c.goddess_id == "discord" and c.tier != "minor"]
    assert blessed
    for c in blessed:
        faction = world.factions[world.npcs[c.npc_id].faction]
        assert faction.desired_score > 0, f"{faction.name} does not want order"


def test_discord_never_changes_the_score_directly(content):
    world = fresh(content)
    world.goddesses["discord"].power = 500
    world.pressure.score = 20
    before = world.pressure.score
    assess(world, content, 1)
    assert world.pressure.score == before


def test_discord_runs_in_a_full_age_without_breaking_anything(content):
    world = fresh(content)
    # a cycle is a beat now, and the goddesses act on the strategic clock (schedule.py): run until it has come round once
    for _ in range(content.config["time"]["clocks"]["strategic_every"] + 1):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert any(r.goddess == "discord" for r in world.goddess_log)
    assert all(-100 <= s.score <= 100 for s in world.snapshots)
