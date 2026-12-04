"""A person's region follows where they stand (docs/LOCATION_MODEL.md, I2): over a run, on several seeds, after every action tick,
everyone's region is the region of their zone, and every site and place they are in is a real one."""
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.invariants import position_problems

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.mark.parametrize("seed", ["alpha", "beta", "gamma"])
def test_region_follows_zone_for_everyone_after_every_action_tick(seed):
    content = load_content(CONTENT_DIR)
    world = build_world(content, seed)
    every = content.config["time"]["clocks"]["action_every"]
    for _ in range(5 * every):
        run_cycle(world, content)
        if world.cycle % every == 0:
            assert position_problems(world) == [], (seed, world.cycle)
            assert all(world.zones[n.zone].region == n.region for n in world.npcs.values()), (seed, world.cycle)
