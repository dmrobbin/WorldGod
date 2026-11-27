"""Rules the world must always satisfy. Violations are reported, never silently fixed."""
from __future__ import annotations


def check_invariants(world) -> list[str]:
    problems: list[str] = []

    # Playable world: every region must be a service (shop, quest giver...) or next to one,
    # even when occupied. Occupation changes who holds a region, never removes its services.
    service_regions = {n.region for n in world.npcs.values() if "service" in n.tags}
    for region in world.regions.values():
        if not ({region.id, *region.neighbors} & service_regions):
            problems.append(f"{region.name} cannot reach a service")

    for npc in world.npcs.values():
        if npc.wealth < 0 or any(v < 0 for v in npc.inventory.values()):
            problems.append(f"{npc.name} has negative holdings")

    return problems
