"""Bandit raids: danger that comes to the realm, and a source of experience for those who meet it.

Each cycle there is a chance that bandit raiders appear in a region held by the target faction.
They stay for a few cycles and then scatter. Guards who drive them off earn experience for dangerous work.
"""
from __future__ import annotations

import random

from .character import initialise
from .model import NPC, Event
from .roster import RAIDER_CLASS


def spawn_and_expire(world, content, n: int) -> None:
    cfg = content.config["raids"]

    for npc in list(world.npcs.values()):
        if npc.temporary and n >= npc.expires_cycle:
            world.scattered[npc.id] = world.npcs.pop(npc.id)
            world.events.append(Event(cycle=n, kind="raid", text=f"Raiders scatter from {world.regions[npc.region].name}."))

    rng = random.Random(f"{world.seed}:raids:{n}")
    raiders_from = content.config["factions"]["roles"]["monsters"]
    if rng.random() >= cfg["chance"] or raiders_from not in world.factions:
        return
    regions = sorted((r for r in world.regions.values() if r.owner == cfg["target_faction"]), key=lambda r: r.id)
    if not regions:
        return
    region = rng.choice(regions)
    for k in range(cfg["count"]):
        pid = f"raider-{n}-{k}"
        raider = NPC(
            id=pid, name="Raider", faction=raiders_from, region=region.id, archetype=cfg["archetype"],
            protected=False, cls=RAIDER_CLASS, temporary=True, expires_cycle=n + cfg["lifespan"],
            order_affinity=20.0,
        )
        initialise(raider, content.classes[RAIDER_CLASS], world, content, start_level=cfg["level"])
        world.npcs[pid] = raider
    world.events.append(Event(cycle=n, kind="raid", text=f"Raiders strike {region.name}."))
