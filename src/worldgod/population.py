"""Population: the people who live in each land.

Commoners are born in proportion to how many people a region already holds, and the growth slows as
the region fills toward its capacity. A faction's population is the people living in the land it holds.
Rulers consider it: a faction short of people focuses on recruiting (see factions.choose_focus), and
recruiting turns commoners in the faction's own land into militia.

Commoners are people, not soldiers, so they count toward population but not toward faction power.
"""
from __future__ import annotations

import random

from .character import initialise
from .model import NPC, Event
from .rules import is_human


def humans_in(world, region_id: str) -> list:
    return [n for n in world.npcs.values() if n.region == region_id and is_human(world, n)]


def region_population(world, region_id: str) -> int:
    return len(humans_in(world, region_id))


def faction_population(world, faction_id: str) -> int:
    return sum(region_population(world, r.id) for r in world.regions.values() if r.owner == faction_id)


def faction_capacity(world, faction_id: str) -> int:
    return sum(r.capacity for r in world.regions.values() if r.owner == faction_id)


def new_commoner(world, content, region_id: str, n: int, k: int, level: int) -> NPC:
    """A villager, born or present at the start, who belongs to no faction."""
    from .names import name_person
    pid = f"commoner-{region_id}-{n}-{k}"
    person = NPC(
        id=pid, name=name_person(world, content, pid) or "Villager", faction=None, region=region_id, archetype="villager",
        protected=False, cls="villager", order_affinity=50.0,
    )
    initialise(person, content.classes["villager"], world, content, start_level=level)
    world.npcs[pid] = person
    return person


def grow(world, content, n: int) -> None:
    """Each region may gain people this cycle, fewer as it fills toward its capacity."""
    cfg = content.config["population"]
    for region in sorted(world.regions.values(), key=lambda r: r.id):
        pop = region_population(world, region.id)
        if pop == 0 or region.capacity <= 0:
            continue
        # room is shared with every creature in the land (the brood included), so births leave space for hatchlings
        crowd = sum(1 for n in world.npcs.values() if n.region == region.id)
        room = max(0.0, 1 - crowd / region.capacity)
        expected = cfg["birth_rate"] * pop * room
        rng = random.Random(f"{world.seed}:births:{n}:{region.id}")
        births = int(expected) + (1 if rng.random() < expected - int(expected) else 0)
        for k in range(births):
            new_commoner(world, content, region.id, n, k, level=content.config["population"]["birth_level"])
        if births:
            world.events.append(Event(cycle=n, kind="population",
                                      text=f"{births} {'child is' if births == 1 else 'children are'} born in {region.name}."))
