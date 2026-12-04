from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from beats import one_stage_per_beat
from worldgod.factions import choose_order, wants_allies
from worldgod.relations import allied, get_relation, shift_relation

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content):
    return build_world(content, "factions-test")


def test_brannoc_is_independent_and_not_in_any_faction(content):
    world = fresh(content)
    assert world.npcs["brannoc"].faction is None
    assert "free_smiths" not in world.factions


def test_faction_power_is_the_sum_of_its_members(content):
    world = fresh(content)
    expected = sum(n.power for n in world.npcs.values() if n.faction == "crown")
    assert world.faction_power("crown") == pytest.approx(expected)


def test_every_faction_has_a_leader_who_belongs_to_it(content):
    world = fresh(content)
    for faction in world.factions.values():
        leader = world.npcs[faction.leader_id]
        assert leader.faction == faction.id
        assert leader.role == "leader"


def test_the_crown_always_presses_for_order(content):
    world = fresh(content)
    world.pressure.score = -80  # even in chaos, the Crown wants order
    assert choose_order(world, world.factions["crown"], content) == "press_order"


def test_brood_presses_for_chaos(content):
    world = fresh(content)
    assert choose_order(world, world.factions["brood"], content) == "press_chaos"


def test_kingdom_unites_in_turmoil(content):
    world = fresh(content)
    crown = world.factions["crown"]
    world.pressure.score = -80
    wants, reason = wants_allies(world, crown, content)
    assert wants and reason == "turmoil"


def test_every_faction_issues_an_order_every_cycle(content):
    one_stage_per_beat(content)  # orders are on the strategic tick; this test checks one order per cycle, as before
    world = fresh(content)
    for _ in range(5):
        run_cycle(world, content, [])
    for fid in world.factions:
        orders = [o for o in world.orders if o.faction == fid]
        assert len(orders) == 5, f"{fid} should give an order every cycle"


def test_weak_factions_actually_propose_alliances_over_time(content):
    one_stage_per_beat(content)  # diplomacy is on the strategic tick; this test runs ten cycles, as before
    world = fresh(content)
    for _ in range(10):
        run_cycle(world, content, [])
    proposals = [e for e in world.events if e.kind == "diplomacy"]
    assert proposals, "weak factions should reach for allies, not sit idle"


def test_orders_steer_members_toward_the_order(content):
    from worldgod.agents import choose_action
    import random
    world = fresh(content)
    world.factions["brood"].order_tags = ["chaos"]
    rng = random.Random(1)
    chosen, candidates = choose_action(world.npcs["spawn_a"], world, content, rng)
    directed = [c for c in candidates if c.directive > 0]
    assert directed, "actions tagged with the order should get a directive bonus"
    assert all("chaos" in content.actions[c.action_id].get("tags", []) for c in directed)


def test_shift_relation_between_allies_is_symmetric(content):
    world = fresh(content)
    shift_relation(world, "crown", "iron", 10, "test", cycle=1)
    assert get_relation(world, "iron", "crown") == get_relation(world, "crown", "iron") == 10
