"""Wild monsters: bands by distance from a settlement, and the rule that they are not people."""
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content, validate_content
from worldgod.rules import is_human
from worldgod.wild import band_for_steps, spawn_wild, wild_problems

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_bands_rise_with_distance_from_a_settlement():
    assert band_for_steps(0) == "near"
    assert band_for_steps(4) == "near"
    assert band_for_steps(5) == "mid"
    assert band_for_steps(9) == "mid"
    assert band_for_steps(10) == "far"


def test_the_shipped_wild_monsters_are_consistent(content):
    assert wild_problems(content) == []
    assert validate_content(content) == []


def test_a_wild_creature_is_not_a_person(content):
    world = build_world(content, "wild-person")
    for n in range(1, 40):
        spawn_wild(world, content, n)
    wild = [w for w in world.npcs.values() if "wild" in w.tags]
    assert wild, "the world should have roamed creatures after a few spawns"
    assert all(not is_human(world, w) for w in wild)
    assert all(w.faction is None for w in wild)
