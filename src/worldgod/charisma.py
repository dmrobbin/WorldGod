"""Charisma: how well a person persuades, trades, rallies and negotiates.

Charisma is measured against an average (config charisma.base). Above it, a person does better in each of the
uses below; below it, they do worse. The effective CHA counts accessories (see gear.py).

  - recruiting: a commoner is more willing to join the more charismatic the recruiter;
  - trade: economic gains are larger and costs smaller;
  - persuasion: the bard's Silver Tongue, and other persuasion, succeed more often;
  - rally: a faction leader lifts every fighter on their side in battle, when they have charisma above a threshold;
  - diplomacy: a leader with charisma finds an alliance proposal easier to accept.
"""
from __future__ import annotations

from .gear import effective_stat
from .skills import passive_total


def _cfg(world) -> dict:
    return world.settings["charisma"]


def surplus(world, person) -> float:
    """How far a person's effective charisma is above the average. Negative means below it."""
    return effective_stat(world, person, "CHA") - _cfg(world)["base"]


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def recruit_chance(world, person) -> float:
    from .skills import passive_total
    cfg = _cfg(world)
    return _clamp(cfg["recruit_chance"] + cfg["recruit_per_point"] * surplus(world, person)
                  + passive_total(world, person, "recruit"))


def persuade_chance(world, person, base: float) -> float:
    """The chance persuasion works, from its base chance and the persuader's charisma."""
    from .skills import passive_total
    return _clamp(base + _cfg(world)["persuade_per_point"] * surplus(world, person)
                  + passive_total(world, person, "persuade"))


def trade_factor(world, person, amount: float) -> float:
    """Scales an economic gain (amount > 0) up, or a cost (amount < 0) down, for the person's charisma."""
    cfg = _cfg(world)
    share = cfg["trade_per_point"] * surplus(world, person)
    if amount > 0:
        return max(0.0, 1 + share)
    return max(0.5, 1 - share)  # a cost never falls below half


def rally(world, person) -> float:
    """What a leader adds to every fighter on their side. Only leaders rally."""
    if person.role != "leader":
        return 0.0
    cfg = _cfg(world)
    from_charisma = max(0.0, effective_stat(world, person, "CHA") - cfg["rally_threshold"]) * cfg["rally_per_point"]
    return from_charisma + passive_total(world, person, "rally")


def diplomacy_relief(world, person) -> float:
    """How many relation points a leader's charisma lowers the bar for an alliance by."""
    return max(0.0, surplus(world, person)) * _cfg(world)["diplomacy_per_point"]
