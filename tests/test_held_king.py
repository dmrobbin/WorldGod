"""A player who is the king logs off (Daryl's decision): the king is held, the realm's orders keep coming from him, he cannot
die, and on log-on he is back with the same status and his role is still his."""
from pathlib import Path

import pytest

from worldgod import battle, playerchar, succession
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def held_king(content, seed):
    world = build_world(content, seed)
    king = world.npcs["aldren"]
    assert king.cls == "king"
    assert playerchar.claim(world, content, "p1", king.id) is None
    from worldgod import locations
    locations.put(world, king, king.home, locations.home_place_id(king))  # he logs off at home
    assert playerchar.log_off(world, "p1") is None
    assert king.held is True
    return world, king


def test_while_held_the_faction_keeps_issuing_orders_each_tick(content):
    from beats import one_stage_per_beat
    one_stage_per_beat(content)  # every clock on every beat, so each tick of the faction's orders can be counted
    world, king = held_king(content, "held-orders")
    faction = king.faction
    before = len([o for o in world.orders if o.faction == faction])
    for _ in range(3):
        run_cycle(world, content, [])
    after = len([o for o in world.orders if o.faction == faction])
    assert after - before == 3  # one order from the faction on each tick, with the king still in the realm
    assert king.id in world.npcs


def test_a_held_king_at_the_death_threshold_survives(content):
    world, king = held_king(content, "held-survives")
    king.power = 0.0  # below the death threshold
    succession.resolve_deaths(world, content, 1)
    assert king.id in world.npcs and king.id not in world.dead
    assert not battle._standing(world, king)  # and a battle does not draw him in


def test_on_log_on_the_king_is_back_with_the_same_status_and_role(content):
    world, king = held_king(content, "held-back")
    before = {"cls": king.cls, "faction": king.faction, "region": king.region, "power": king.power,
              "wealth": king.wealth, "level": king.level, "stats": dict(king.stats)}
    assert playerchar.log_on(world, "p1") is None
    assert king.held is False
    assert {"cls": king.cls, "faction": king.faction, "region": king.region, "power": king.power,
            "wealth": king.wealth, "level": king.level, "stats": dict(king.stats)} == before
    assert king.controlled_by == "p1"
