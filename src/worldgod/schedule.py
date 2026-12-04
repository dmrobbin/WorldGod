"""The clocks that decide which systems run on a beat (docs/TIMESCALE_PLAN.md).

Each call to run_cycle is one beat. The beat count is world.cycle. A stage runs only when its clock is due:
  - beat: every beat (player choices, picks and dungeon entry)
  - action: every action_every beats (people decide and act, deaths, skills, recovery, guild adventures, experience)
  - slow: every slow_every beats (payroll, food and starvation, rent and tax, levies, population, raids, wild creatures,
    balance and invariant checks, dungeon regrowth)
  - strategic: every strategic_every beats (goddesses, orders, diplomacy, rumours, the dungeon god, monster evolution,
    relations)
The periods live in config (time.clocks), one value per clock.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Due:
    action: bool
    slow: bool
    strategic: bool


def shielded(person) -> bool:
    """The player shield (docs/TIMESCALE_PLAN.md): a player's own character is exempt from levies and from starvation,
    until the game is more playable. This is the one rule to remove later. CPU people are not shielded."""
    return bool(getattr(person, "controlled_by", ""))


def due_clocks(world, content) -> Due:
    """Which clocks are due on the beat that is about to run (world.cycle has already moved on to it)."""
    clocks = content.config["time"]["clocks"]
    beat = world.cycle
    return Due(
        action=beat % clocks["action_every"] == 0,
        slow=beat % clocks["slow_every"] == 0,
        strategic=beat % clocks["strategic_every"] == 0,
    )
