"""A cached age must continue exactly like a live run, or the tests that use the cache would be testing something else."""
from pathlib import Path

import pytest

from snapshots import aged_world
from worldgod.content import load_content
from worldgod.cycle import run_cycle
from worldgod.scenarios import blacksmith_commission

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def _people(world):
    return sorted((n.id, repr(n.power), repr(n.xp), repr(n.wealth), n.faction, n.region) for n in world.npcs.values())


def test_a_cached_age_continues_like_a_live_run(content):
    from worldgod.content import build_world
    live = build_world(content, "snap-check")
    scripted = blacksmith_commission()
    for _ in range(12):
        live_events = run_cycle(live, content, scripted.get(live.cycle + 1, []))

    cached = aged_world(content, "snap-check", 10)
    scripted = blacksmith_commission()
    for _ in range(2):
        cached_events = run_cycle(cached, content, scripted.get(cached.cycle + 1, []))

    assert cached.cycle == live.cycle == 12
    assert [e.text for e in cached_events] == [e.text for e in live_events]
    assert _people(cached) == _people(live)


def test_each_call_gets_its_own_copy(content):
    first = aged_world(content, "snap-copy", 3)
    second = aged_world(content, "snap-copy", 3)
    first.npcs.clear()
    assert second.npcs
