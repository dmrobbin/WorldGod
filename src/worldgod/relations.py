"""Faction-to-faction relations: how each pair of factions feels about each other.

Relations run from -100 (at war) to +100 (allied) and start at 0 (neutral).
They only move for a reason. Every deliberate change is logged with its cause,
and every cycle they drift slowly back toward neutral.

Current causes:
  - a faction raids a region held by another faction (won or lost)
  - an NPC steals from an NPC of another faction
"""
from __future__ import annotations

from .model import RelationChange, World, clamp


def pair_key(a: str, b: str) -> str:
    return "|".join(sorted((a, b)))


def get_relation(world: World, a: str, b: str) -> float:
    return world.relations.get(pair_key(a, b), 0.0)


def allied(world: World, a: str, b: str, threshold: float) -> bool:
    return a != b and get_relation(world, a, b) >= threshold


def stance(value: float) -> str:
    if value >= 50:
        return "allied"
    if value >= 20:
        return "friendly"
    if value > -20:
        return "neutral"
    if value > -50:
        return "hostile"
    return "at war"


def shift_relation(world: World, a: str | None, b: str | None, delta: float, cause: str, cycle: int) -> None:
    """Move two factions' relation by delta and log why. Same-faction changes are ignored."""
    if a is None or b is None or a == b:
        return
    key = pair_key(a, b)
    value = clamp(world.relations.get(key, 0.0) + delta, -100, 100)
    world.relations[key] = value
    world.relation_log.append(RelationChange(cycle=cycle, a=a, b=b, delta=delta, value=value, cause=cause))


def decay_relations(world: World, decay: float) -> None:
    """Drift every relation a little toward neutral. Not logged: it's the default, not a cause."""
    for key, value in world.relations.items():
        if key in world.fixed_relations:
            continue  # standing feuds (such as vampires and humans) do not fade with time
        world.relations[key] = value - value * decay
