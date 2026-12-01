"""Rules the world must always satisfy. Violations are reported, never silently fixed."""
from __future__ import annotations


def check_invariants(world) -> list[str]:
    problems: list[str] = []

    # Playable world: every region must be a service (shop, quest giver...) or next to one,
    # even when occupied. Occupation changes who holds a region, never removes its services.
    # A world may switch this rule off (invariants.service_reach in config) if it has no services at all.
    if world.content.config.get("invariants", {}).get("service_reach", True):
        service_regions = {n.region for n in world.npcs.values() if "service" in n.tags}
        monsters = world.content.config["factions"]["roles"]["monsters"]
        for region in world.regions.values():
            if region.owner == monsters:  # the brood's land has no services by design: it is not a settled realm
                continue
            if not ({region.id, *region.neighbors} & service_regions):
                problems.append(f"{region.name} cannot reach a service")

    for npc in world.npcs.values():
        if npc.wealth < 0 or any(v < 0 for v in npc.inventory.values()):
            problems.append(f"{npc.name} has negative holdings")

    for faction in world.factions.values():
        if faction.treasury < 0:
            problems.append(f"{faction.name} has a negative treasury")

    # Divine power is conserved, like coin: what is in the world is what was minted, less what was burned.
    from .power import total_power
    if abs(total_power(world) - (world.power_minted - world.power_burned)) > 1e-6:
        problems.append("divine power does not add up: power in the world differs from what was minted")

    # Gear is carried by someone living, or lies on the ground: never held by the dead.
    for item in world.gear.values():
        if item.owner is not None and item.owner not in world.npcs:
            problems.append(f"gear {item.id} is carried by someone who is not living")

    return problems
