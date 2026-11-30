"""Defence of land: what a region gives its defenders when it is attacked.

A region's defence is made of four things:
  - fortification, built by the 'fortify' action and lost when land changes hands;
  - terrain: hills and mountains are hard to take. Terrain only protects land that has a settlement on it,
    because wild land has nothing to hold;
  - settlements: each town or village adds its defence;
  - garrison: the power of the owner's people standing in the region.
Attackers must beat the whole of it. The battle system (battle.py) uses the land part for the defenders'
bonus, and the garrison is the defenders themselves.
"""
from __future__ import annotations


def settlements_in(world, region_id: str) -> list:
    return [s for s in world.settlements.values() if s.region == region_id]


def terrain_defence(world, content, region) -> float:
    cfg = content.config["defence"]
    if not region.zones or not settlements_in(world, region.id):
        return 0.0
    points = [cfg["terrain"].get(world.zones[z].terrain, 0) for z in region.zones]
    return sum(points) / len(points) * cfg["terrain_scale"]


def settlement_defence(world, region) -> float:
    return sum(s.defence for s in settlements_in(world, region.id))


def land_defence(world, content, region) -> float:
    """Everything the land itself gives its defenders: fortification, terrain, and settlements."""
    return region.defense + terrain_defence(world, content, region) + settlement_defence(world, region)


def garrison(world, content, region) -> float:
    if region.owner not in world.factions:
        return 0.0
    return sum(n.power for n in world.npcs.values()
               if n.region == region.id and n.faction == region.owner) * content.config["defence"]["garrison_weight"]


def region_defence(world, content, region) -> float:
    return land_defence(world, content, region) + garrison(world, content, region)
