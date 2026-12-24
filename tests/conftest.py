"""Shared test settings.

The long runs (a full age of the world, or 200 duels that each build a world) take minutes each. They are skipped
by default so the everyday run stays quick. Run them with:  RUN_SLOW=1 python -m pytest -q
"""
import os

import pytest

SLOW_MARKERS = ("full_age", "masterwork", "long_run")


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_SLOW"):
        return
    skip = pytest.mark.skip(reason="slow long run: set RUN_SLOW=1 to include it")
    for item in items:
        if any(marker in item.name for marker in SLOW_MARKERS):
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def neutral_xp_multiplier(monkeypatch):
    """The shipped `xp.global_multiplier` (config) is a lever for tuning the feel of the game and is free to change: no test's arithmetic may depend on it, so tests run with
    experience paid at face value (1.0). A test of the multiplier itself would undo this with `monkeypatch.undo()` or set it on its own content."""
    from worldgod import xp_rules
    monkeypatch.setattr(xp_rules, "global_multiplier", lambda content: 1.0)


@pytest.fixture
def xp_paid(monkeypatch):
    """Every share of experience a fight or action pays, as (person id, amount). A player's own share is paid at once (cycle.queue_xp) and a CPU
    person's waits for the action tick, so the pending list alone no longer tells the whole story: this watches the door they both go through."""
    from worldgod import cycle
    paid = []
    real = cycle.queue_xp

    def spy(world, content, person_id, amount, gid="", faith=1.0):
        paid.append((person_id, amount))
        return real(world, content, person_id, amount, gid, faith)

    monkeypatch.setattr(cycle, "queue_xp", spy)
    return paid
