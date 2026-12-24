"""Experience that follows the ladder (docs/MONSTERS_G12.md, 3.8 and 3.10): the total-level divider and the tier rule.

Two switches in config `xp`, both off until the 100-day check (T11), so turning neither on changes nothing:

  total_level_divider  experience earned is divided by 1 + total_level / per, so a character who has been through several classes climbs a little slower.
                       Total level is the sum of the peak level in every class (character.total_level); it is derived, never stored.
  tier_rule            what a kill pays follows the tier of the foe against the tier of the character (total level), not the creature's rating: a whole level
                       (one level's cost at the character's level) from a foe a tier or more above them, `shares` of it for a foe of their own tier or below,
                       and a fight pays at most `cap_levels` levels in all.
"""
from __future__ import annotations

from .character import total_level, xp_cost


def cfg(content) -> dict:
    return content.config.get("xp") or {}


def divider_on(content) -> bool:
    return bool((cfg(content).get("total_level_divider") or {}).get("enabled"))


def tier_rule_on(content) -> bool:
    return bool((cfg(content).get("tier_rule") or {}).get("enabled"))


def punch_up_cfg(content) -> dict:
    return cfg(content).get("punch_up") or {}


def punch_up_mult(content, person, foe_level) -> float:
    """What a kill of a foe of this level is multiplied by for this person: 1 + `per_level` for each level the foe stands above their own, up to `max` (config xp.punch_up).
    1.0 when the rule is off, when the foe is at or below their level, or when it is for players only and they are a CPU person (controlled_by is empty)."""
    p = punch_up_cfg(content)
    if not p.get("enabled"):
        return 1.0
    if p.get("players_only", True) and not getattr(person, "controlled_by", ""):
        return 1.0
    gap = int(foe_level or 0) - int(person.level)
    if gap <= 0:
        return 1.0
    return min(float(p.get("max", 2.0)), 1.0 + float(p.get("per_level", 0.1)) * gap)


def punch_up_biomass(content, person, foe_level) -> float:
    """The same multiplier for the bio-mass a monster player takes from a kill (1.0 when config xp.punch_up.biomass is off)."""
    return punch_up_mult(content, person, foe_level) if punch_up_cfg(content).get("biomass", True) else 1.0


def punch_up_text(mult: float) -> str:
    """The note the page shows beside experience that was multiplied: "x1.3 for beating a stronger foe" (the multiplication sign is U+00D7); "" when there was no bonus."""
    if mult <= 1.0 + 1e-9:
        return ""
    return f"\u00d7{mult:.2f}".rstrip("0").rstrip(".") + " for beating a stronger foe"


def global_multiplier(content) -> float:
    """Every experience gain is multiplied by this (config xp.global_multiplier, 1.0 = as before). Applied once, where experience is paid (cycle._grant_xp)."""
    return float(cfg(content).get("global_multiplier", 1.0))


def divider(content, person) -> float:
    """What the experience a person earns is divided by: 1 when the divider is off."""
    if not divider_on(content):
        return 1.0
    return 1.0 + total_level(person) / float(cfg(content)["total_level_divider"]["per"])


def tier_of_level(content, level: int) -> int:
    """The tier a level stands in: the number of tier floors it has reached, less one (0 is the lowest tier)."""
    floors = cfg(content)["tier_rule"]["tiers"]
    return max(0, sum(1 for f in floors if level >= f) - 1)


def rank_tier(content, rank: str) -> int:
    """The tier a rank letter stands for (F is 0, E 1, ... A 5)."""
    from . import ranks
    return ranks.index(content, rank)


def foe_tier(content, rating: str = "", stage_level: int = 0) -> int:
    """The tier of a foe: the higher of its rating's tier and the tier of the level its stage asks of a monster (a mythic stage, above A, reaches the tiers above A)."""
    return max(rank_tier(content, rating) if rating else 0, tier_of_level(content, stage_level) if stage_level else 0)


def share(content, person, foe: int) -> float:
    """The part of one level's cost a kill of a foe of this tier pays this person: by how many tiers the foe stands above (positive) or below them (their total level's tier)."""
    shares = cfg(content)["tier_rule"]["shares"]
    gap = foe - tier_of_level(content, total_level(person))
    if gap >= 1:
        return float(shares["above"])
    return float(shares["same"] if gap == 0 else shares["below1"] if gap == -1 else shares["below2"])


def pay(content, person, foe: int) -> float:
    """What one foe of this tier pays this person: its share of the cost of their next level."""
    return share(content, person, foe) * xp_cost(person.level, content.config["character"])


def cap(content, person) -> float:
    """The most one fight pays this person."""
    return float(cfg(content)["tier_rule"]["cap_levels"]) * xp_cost(person.level, content.config["character"])
