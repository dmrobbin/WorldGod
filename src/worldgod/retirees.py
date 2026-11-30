"""Retired adventurers: one per class family, at level 50, who train the advanced classes of their family.

A retiree is protected (no one may harm them), and lives in the first city, housed by its guild. They pay no rent,
tax or food: the guild keeps them, and spends only on them. A class of the basic tier needs no trainer; a class of
the advanced tier (or higher) needs a living trainer of its family in the realm.
"""
from __future__ import annotations

from .character import initialise
from .model import NPC


def trainer_for(world, cls_name: str):
    """A living trainer who can teach this class, or None. Basic classes need no trainer, so they always pass."""
    content = world.content
    spec = content.classes[cls_name]
    if spec.get("tier", "basic") == "basic":
        return True
    families = set(spec.get("families") or [])
    return next((p for p in world.npcs.values()
                 if "trainer" in p.tags and families & set(content.classes[p.cls].get("families") or [])), None)


def seed(world, content) -> list:
    """Make one retiree for each family, in the first city. Done once, when the world is made."""
    cfg = content.config["retirees"]
    cities = sorted(r.region for r in world.settlements.values() if r.kind == "city")
    home = cities[0] if cities else sorted(world.regions)[0]
    made = []
    for family in sorted(cfg["classes"]):
        cls = cfg["classes"][family]
        pid = f"retired-{family}"
        person = NPC(id=pid, name=f"Master {cls.replace('_', ' ').title()}", faction=None, region=home,
                     archetype="villager", protected=True, cls=cls, order_affinity=50.0)
        initialise(person, content.classes[cls], world, content, start_level=cfg["level"])
        person.rank = content.config["ranks"]["letters"][-1]
        person.tags.extend(["retired", "trainer"])
        world.npcs[pid] = person
        made.append(person)
    return made


def is_retired(person) -> bool:
    return "retired" in person.tags
