"""Legacy: what a person's reclasses into a class family are worth.

Each reclass into a class of a family adds one legacy level to that family. A person's legacy bonus is their legacy
level in the family they belong to now, times `legacy.per_level`. It adds to their attack in combat and to their
strength in battle. So someone who masters several disciplines of one family is stronger than someone who has
changed families. The levels are kept when a person changes class, so they are never lost.
"""
from __future__ import annotations


def bonus(world, person) -> float:
    """The share added to attack and strength: the person's legacy in their current class family."""
    family = world.content.classes.get(person.cls, {}).get("family")
    if not family:
        return 0.0
    return world.content.config["legacy"]["per_level"] * person.legacy.get(family, 0)
