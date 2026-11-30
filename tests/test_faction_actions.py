from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.goddess import has_affinity
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
POWER_GAINS = {"power"}


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_every_faction_has_its_own_actions(content):
    for fid in content.world["factions"]:
        own = content.world["factions"][fid].get("actions", [])
        assert len(own) >= 2, f"{fid} needs its own actions"


def test_faction_actions_are_unique_to_their_faction(content):
    seen = {}
    shared = {"raise_temple", "recruit_commoner", "lay_low"}  # every faction may do these; they are not unique
    for fid, f in content.world["factions"].items():
        for aid in [a for a in f.get("actions", []) if a not in shared]:
            assert aid not in seen, f"{aid} is shared by {seen.get(aid)} and {fid}"
            seen[aid] = fid


def test_every_faction_has_a_way_to_gain_power(content):
    for fid in content.world["factions"]:
        gains = [a for a in content.world["factions"][fid]["actions"]
                 if content.actions[a]["effects"].get("power", 0) > 0
                 or content.actions[a]["effects"].get("hatch")]  # hatching adds a member to the faction
        assert gains, f"{fid} has no action that gains power"


def test_every_faction_actually_gains_or_loses_power_over_time(content):
    world = build_world(content, "power-test")
    start = {fid: world.faction_power(fid) for fid in world.factions}
    for _ in range(100):
        run_cycle(world, content, [])
    # a faction whose leader keeps pressing a side may choose that over growing its power
    pressing = {o.faction for o in world.orders if o.name.startswith("press")}
    for fid in world.factions:
        moved = abs(world.faction_power(fid) - start[fid])
        assert moved > 0.5 or fid in pressing, f"{fid} power did not move at all ({start[fid]:.1f} -> {world.faction_power(fid):.1f})"


def test_region_stability_requirement_blocks_the_levy(content):
    world = build_world(content, "levy")
    action = content.actions["call_the_levy"]
    world.regions["capital"].stability = 10
    king = world.npcs["aldren"]
    assert requirements_met(action, king, world) == "the region is too unsettled"


def test_knowledge_requirement_blocks_transmutation(content):
    from standins import stand_in
    world = build_world(content, "lore")
    action = content.actions["transmute_knowledge"]
    apprentice = stand_in(world, content, "apprentice", "conjurer", "crown", "capital", level=5)
    assert requirements_met(action, apprentice, world) == "not learned enough"


def test_affinity_threshold_is_fifty_percent():
    class Person:
        def __init__(self, a):
            self.order_affinity = a
    assert has_affinity(Person(50), "order") and not has_affinity(Person(49), "order")
    assert has_affinity(Person(50), "chaos") and not has_affinity(Person(51), "chaos")


def test_goddess_never_blesses_someone_below_fifty_percent_affinity(content):
    from worldgod.goddess import assess
    world = build_world(content, "affinity")
    world.goddesses["chaos"].power = 200
    world.goddesses["order"].power = 200
    for n in range(1, 8):      # alternate dire for each goddess
        world.pressure.score = -60 if n % 2 else 75  # low is dire for order, high is dire for chaos
        assess(world, content, n)
    for champ in world.champions:
        person = world.npcs[champ.npc_id]
        alignment = champ.side or world.goddesses[champ.goddess_id].alignment
        assert has_affinity(person, alignment), f"{person.name} blessed without enough {alignment} affinity"
