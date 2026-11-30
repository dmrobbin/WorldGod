"""The brood: a monster faction that breeds, feeds on the dead and on fungus, and leaves parts behind.

Queen Maw has one ability no one else has: each cycle there is a small chance she lays a clutch that
hatches without costing food. The hatchlings still eat every cycle, so an unfed brood still dies off.
Every brood creature that falls leaves brood parts, which smiths work into gear that outclasses iron.
"""
from __future__ import annotations

import random

from .model import NPC


def new_hatchling(world, faction: str | None, region_id: str, content) -> NPC:
    """A new brood creature. It starts at hatchling level: too weak to last unless it is fed."""
    from .character import initialise
    hatchling_id = f"hatchling-{world.cycle}-{len(world.npcs) + len(world.dead) + 1}"
    while hatchling_id in world.npcs or hatchling_id in world.dead:
        hatchling_id += "x"
    hatchling = NPC(id=hatchling_id, name="Hatchling", faction=faction, region=region_id,
                    archetype="brood_spawn", protected=False, cls="brood_spawn", order_affinity=5.0)
    initialise(hatchling, content.classes["brood_spawn"], world, content,
               start_level=content.config["brood"]["hatchling_level"])
    world.npcs[hatchling_id] = hatchling
    line_id = content.config["monsters"]["default_line"]
    if line_id:
        from .monsters import start_line
        start_line(content, hatchling, line_id, world.cycle)
    from .mana import max_mana
    hatchling.mp = min(hatchling.mp, max_mana(content, hatchling, world))  # a new creature starts with no more mana than its pool
    return hatchling


def room_in(world, region_id: str) -> bool:
    crowd = sum(1 for n in world.npcs.values() if n.region == region_id)
    return crowd < world.regions[region_id].capacity


def queen_spawns(world, content, n: int) -> list[NPC]:
    """Each queen may lay a clutch this cycle, at no cost in food. Returns the queens who laid."""
    cfg = content.config["brood"]
    rng = random.Random(f"{world.seed}:{n}:queen")
    hatched = []
    for queen in sorted((p for p in world.npcs.values() if p.archetype == "monster_queen"), key=lambda p: p.id):
        if rng.random() >= cfg["queen_rate"] or not room_in(world, queen.region):
            continue
        new_hatchling(world, queen.faction, queen.region, content)
        hatched.append(queen)
    return hatched


def expand(world, content, n: int) -> list[NPC]:
    """A crowded brood spills into the land next to it. Each cycle, a brood creature in brood land with no room
    left may cross into a neighbouring region that is not brood land, if there is room there. Returns the movers."""
    cfg = content.config["brood"]
    rate = cfg.get("expand_rate", 0.0)
    if rate <= 0:
        return []
    monsters = content.config["factions"]["roles"]["monsters"]
    rng = random.Random(f"{world.seed}:{n}:expand")
    moved = []
    for creature in sorted((p for p in world.npcs.values() if p.faction == monsters), key=lambda p: p.id):
        if rng.random() >= rate:
            continue
        home = world.regions[creature.region]
        if home.owner != monsters or room_in(world, home.id):
            continue  # only a creature in brood land, and only when its land is full, goes out
        targets = sorted(r for r in home.neighbors if world.regions[r].owner != monsters)  # invaders do not wait for room
        if not targets:
            continue
        creature.region = rng.choice(targets)
        moved.append(creature)
    return moved


def essence_drop(world, content, npc, n: int) -> str | None:
    """Brood essence a fallen creature leaves, graded by its own threat rating (F to A), or None. Chance is config
    brood.essence_chance, the same for every grade for now."""
    rng = random.Random(f"{world.seed}:{n}:essence:{npc.id}")
    if rng.random() >= content.config["brood"]["essence_chance"]:
        return None
    from .monsters import current_stage
    stage = current_stage(content, npc)
    return (stage or {}).get("rating", "F")


def parts_from_death(content, npc) -> float:
    """What a fallen brood creature leaves for the smiths. A queen leaves far more."""
    cfg = content.config["brood"]
    return cfg["queen_parts"] if npc.archetype == "monster_queen" else cfg["parts_per_death"]
