"""A settlement always has a governor. When one falls, the next noble of the realm takes over, then the next character,
and a settlement with no one left to govern it is destroyed."""
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.succession import resolve_deaths

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_a_fallen_governor_is_replaced_by_someone_of_the_realm(content):
    world = build_world(content, "gov-replace")
    spot = next(s for s in world.settlements.values() if s.region == "capital")
    old = spot.governor
    world.npcs[old].power = 0
    resolve_deaths(world, content, 1)
    new = world.settlements[spot.id].governor
    assert new and new != old
    assert world.npcs[new].faction == world.regions["capital"].owner


def test_a_noble_is_preferred_over_another_character(content):
    world = build_world(content, "gov-noble")
    spot = next(s for s in world.settlements.values() if s.region == "capital")
    old = spot.governor
    for p in world.npcs.values():  # the region's characters: one noble and one commoner, both high level
        if p.region == "capital" and p.faction == "crown" and p.id != old:
            p.cls, p.level = "villager", 1
    noble = next(p for p in world.npcs.values() if p.region == "capital" and p.id != old)
    noble.cls, noble.level = "young_noble", 3
    world.npcs[old].power = 0
    resolve_deaths(world, content, 1)
    assert world.settlements[spot.id].governor == noble.id


def test_a_settlement_with_no_one_left_is_destroyed(content):
    from worldgod.succession import _settlement_governors
    world = build_world(content, "gov-destroy")
    spot = next(s for s in world.settlements.values() if s.region == "lowmere")
    fallen = world.npcs[spot.governor]
    for p in list(world.npcs.values()):  # the whole realm is gone, so no one is left to govern
        if p.faction == world.regions["lowmere"].owner and p.id != fallen.id:
            del world.npcs[p.id]
    del world.npcs[fallen.id]
    _settlement_governors(world, fallen, 1)
    assert spot.id not in world.settlements
