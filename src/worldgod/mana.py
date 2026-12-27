"""Mana: the resource skills are paid from.

Each person's pool comes from their class's mana stat (WIS for most, INT for casters), scaled by the class's
mana multiplier. Mana regenerates each cycle up to the pool. A passive skill that is switched on reserves its
mana for as long as it stays on: the reserved amount is taken off the pool, and only returns when the skill
switches off. An active skill spends its mana once, when it is used.
"""
from __future__ import annotations

from .gear import class_of


def max_mana(content, person, world=None) -> float:
    """The pool: from the class's mana stat (with any accessory bonus, when the world is known). A monster's
    essence is set by its stage instead."""
    from .monsters import current_stage
    stage = current_stage(content, person)
    if stage is not None:
        return float(stage.get("essence", 0))
    from .gear import effective_stat
    cfg = content.config["mana"]
    cls = class_of(content, person)
    stat = cls.get("mana_stat", "WIS")
    value = effective_stat(world, person, stat) if world is not None else person.stats.get(stat, 10)
    pool = (cfg["base"] + cfg["per_point"] * value) * cls.get("mana_multiplier", 1)
    if world is not None:   # Mana Sea (G14 T13): a share more, from the passives that raise the pool
        from .skills import arcane_effects
        pool *= 1 + arcane_effects(world, person).get("mana_bonus", 0)
    return pool


def reserved(world, person) -> float:
    """Mana locked up by passives that are switched on."""
    return sum(world.content.skills[sid].get("mp", 0) for sid in person.active_skills)


def pool(world, person) -> float:
    """Mana the person can spend or reserve: their maximum, less what is reserved."""
    return max(0.0, max_mana(world.content, person, world) - reserved(world, person))


def rest(world, person) -> None:
    """A rest at a camp, an inn or home: all mana that is not reserved comes back."""
    person.mp = pool(world, person)


def regenerate(world, content) -> None:
    """Each cycle, every person recovers mana up to their pool (what is not reserved)."""
    for person in world.npcs.values():
        if person.away:
            continue  # inside a dungeon: nothing in the world reaches them (instance.py)
        person.mp = min(pool(world, person), person.mp + content.config["mana"]["regen"])
        if (getattr(person, "depths", None) or {}).get("pack"):   # a monster's pack gets its mana back as it does (monster_pack.py)
            from .monster_pack import regen
            regen(world, content, person, content.config["mana"]["regen"])
