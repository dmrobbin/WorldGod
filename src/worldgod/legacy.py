"""Legacy: what a person's reclasses into a class family are worth.

Each reclass into a class adds one legacy level to each family that class names itself (classes.yaml `family`; most name one, the Sacred Armsman
names two; a family a class only inherits from a class it requires does not count). A person's legacy bonus is their legacy levels in the
families of the class they have now, added up, times `legacy.per_level`. It adds to their attack in combat and to their strength in battle. So someone who
masters several disciplines of one family is stronger than someone who has changed families. The levels are kept when a person changes class, so they are never lost.
"""
from __future__ import annotations


def own_families(cls: dict) -> list:
    """The families a class names itself, in order (content `own_families`); a class from content made before that field reads its one family."""
    return list(cls.get("own_families") or ([cls["family"]] if cls.get("family") else []))


def levels(world, person) -> int:
    """The person's legacy levels in the families of their current class, added up."""
    mine = own_families(world.content.classes.get(person.cls, {}))
    return sum(person.legacy.get(family, 0) for family in mine)


def bonus(world, person) -> float:
    """The share added to attack and strength: the legacy per level times the person's legacy levels in the families their current class names."""
    return world.content.config["legacy"]["per_level"] * levels(world, person)
