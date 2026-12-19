"""G10, step T15: the people-multiplier for scale runs (tests/balance/scale.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "balance"))

from scale import multiply  # noqa: E402
from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.cycle import run_cycle  # noqa: E402

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _ordinary(world):
    return [n for n in world.npcs.values() if not n.controlled_by and not n.temporary and "wild" not in n.tags and not n.away]


def test_multiplying_by_two_doubles_the_people_with_new_ids_and_one_ruler_each(content):
    world = build_world(content, "scale")
    before = len(_ordinary(world))
    leaders = sorted(n.id for n in world.npcs.values() if n.role == "leader")
    minted = world.coin_minted
    wealth = sum(n.wealth for n in _ordinary(world))
    added = multiply(world, 2)
    assert added == before and len(_ordinary(world)) == 2 * before
    assert len(world.npcs) == len(set(world.npcs))
    assert sorted(n.id for n in world.npcs.values() if n.role == "leader") == leaders
    assert world.coin_minted == pytest.approx(minted + wealth)
    copy = next(n for n in world.npcs.values() if "~" in n.id)
    assert copy.commit is None and copy.home == "" and copy.workplace == ""


def test_a_five_times_world_runs_and_is_the_same_twice(content):
    runs = []
    for _ in range(2):
        world = build_world(content, "scale5")
        multiply(world, 5)
        for _ in range(30):
            run_cycle(world, content, [])
        runs.append((len(world.npcs), round(sum(n.wealth for n in world.npcs.values()), 4), len(world.events)))
    assert runs[0] == runs[1]
    assert runs[0][0] > 3000
