"""money.collect_levies lists each region's people once and not once per levy, and gives the result the old way gave: the same coin from the same people
to the same places, in the same ledger rows."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import money
from worldgod.content import build_world, load_content
from worldgod.schedule import shielded

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _old_collect(world):
    """The collection as it was: every levy asks humans_with_coin afresh."""
    for due in world.levies_due:
        for p in money.humans_with_coin(world, due["region"]):
            if not shielded(p):
                money.transfer(world, ("person", p.id), due["dst"], due["per_person"], due["reason"])
    world.levies_due = []


def test_a_days_levies_come_to_exactly_what_they_did(content):
    world = build_world(content, "levies")
    rng = random.Random(3)
    for p in world.npcs.values():
        p.wealth = rng.choice([0.0, 0.3, 1.0, 5.0, 40.0])
    leaders = [("treasury", f) for f in world.factions]
    for i in range(300):  # many, of different sizes, some for a person who is also in the region and gains coin as they are paid
        region = rng.choice(sorted(world.regions))
        dst = rng.choice(leaders + [("person", rng.choice(sorted(world.npcs)))])
        money.queue_levy(world, region, rng.choice([0.5, 1.0, 3.0, 12.0]), dst, f"levy: test {i % 4}")
    other = copy.deepcopy(world)
    before = money.total_coin(world)
    got = money.collect_levies(world)
    _old_collect(other)
    assert got > 0
    assert all(world.npcs[i].wealth == other.npcs[i].wealth for i in world.npcs)
    assert all(world.factions[f].treasury == other.factions[f].treasury for f in world.factions)
    assert [(e.cycle, e.metric, e.subject, e.source, e.delta) for e in world.ledger] == [(e.cycle, e.metric, e.subject, e.source, e.delta) for e in other.ledger]
    assert world.levies_due == [] and money.total_coin(world) == pytest.approx(before)
