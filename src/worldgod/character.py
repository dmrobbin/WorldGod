"""Characters: stats, levels, experience, and the power they produce.

Everyone, premade or generated, uses this one system:
  - Six stats (STR, DEX, CON, INT, WIS, CHA), starting at 10 and capped at 999.
  - Levels from 1 to 100. Experience is cumulative; the cost per level grows exponentially up to
    the knee and then faster, so ordinary people plateau and exceptional ones are rare.
  - Each level gained grows every stat by a rate set by the class's grade for that stat (F to A),
    with bounded randomness. Growth never subtracts.
  - Power is derived from level and stats. Faction power is the sum of its members' power,
    so a faction gains power from its members' levels.
  - Experience comes mostly from a person's job, with a larger share for dangerous work they survive,
    and it is scaled by faith: a goddess's favoured acts earn more, and her opposed acts earn less.
"""
from __future__ import annotations

import random

STATS = ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
START_STAT = 10.0
THREAT = {"low": 1.0, "medium": 5.0, "high": 20.0}
ALIGNMENT_TAGS = {"order": ["order"], "chaos": ["chaos"]}


def _cfg(content) -> dict:
    return content.config["character"]


def xp_cost(level: int, cfg: dict) -> float:
    """Experience needed to go from `level` to `level + 1`."""
    base, growth, knee = cfg["xp_base"], cfg["xp_growth"], cfg["xp_knee"]
    if level <= knee:
        return base * growth ** (level - 1)
    return base * growth ** (knee - 1) * (level / knee) ** 2


def xp_to_reach(level: int, cfg: dict) -> float:
    """Total experience a person needs to stand at `level`. Level 1 needs none."""
    return sum(xp_cost(k, cfg) for k in range(1, level))


def total_level(person) -> int:
    """The levels a person has climbed in all: the peak level in each class they have been in (`class_history`) plus where they stand now in the current one.
    Derived, never stored. Going back to a class keeps only its best peak, so it is not a way to gain levels. (docs/MONSTERS_G12.md, 3.10)"""
    history = getattr(person, "class_history", None) or {}
    now = max(history.get(person.cls, 0), person.level)
    return now + sum(level for cls, level in history.items() if cls != person.cls)


def grow(person, cls: dict, rng: random.Random, cfg: dict) -> None:
    """Grow each stat by its class grade for one level gained, with bounded randomness."""
    rates = cfg["grade_rate"]
    for stat in STATS:
        grade = cls["grades"][stat]
        rate = grade if isinstance(grade, (int, float)) else rates[grade]   # a monster category may give the rate itself (config monsters.categories), for a finer step than a letter
        person.stats[stat] = min(cfg["stat_ceiling"], person.stats[stat] + rate * rng.uniform(0.8, 1.2))


def derive_power(person, cfg: dict) -> None:
    """Power comes from level and stats: a level-1 person with average stats has power of about power_scale."""
    mean_ratio = sum(person.stats.values()) / (START_STAT * len(STATS))
    person.base_power = cfg["power_scale"] * person.level * mean_ratio


def initialise(person, cls: dict, world, content, start_level: int) -> None:
    """Give a person a class, a starting level, and the stats that level implies.

    The starting level is reached by simulating every level-up from 1, so a king at level 30
    has the growth of thirty levels in his class.
    """
    cfg = _cfg(content)
    person.stats = {stat: START_STAT for stat in STATS}
    person.level = 1
    for level in range(2, start_level + 1):
        rng = random.Random(f"{world.seed}:{person.id}:{level}")
        person.level = level
        grow(person, cls, rng, cfg)
    person.level = start_level
    person.class_log = [(person.cls, 1)]  # the class each stretch of levels belongs to
    person.class_history = {person.cls: start_level}
    person.xp = xp_to_reach(person.level, cfg)
    derive_power(person, cfg)
    person.power = person.base_power
    from .mana import max_mana
    from .skills import learn
    person.mp = max_mana(content, person, world)  # a new person starts with a full pool
    learn(world, person, content)           # and knows any skill their level and stats already earn


def job_factor(cls: dict, tags: set[str], threat: float, cfg: dict) -> float:
    if cls.get("any_action") or tags & set(cls["jobs"]):  # some classes learn from everything they do
        return 1.0
    if threat >= THREAT["medium"]:
        return cfg["dangerous_outside_job"]
    return cfg["outside_job"]


def goddess_factor(world, person, tags: set[str], cfg: dict) -> float:
    """Faith scales experience: favoured acts earn more, opposed acts earn less. Blessings add to it."""
    if not getattr(person, "faith", "") or person.faith not in world.goddesses:
        return 1.0
    goddess = world.goddesses[person.faith]
    side = goddess.alignment if goddess.alignment != "discord" else goddess.side
    if side not in ALIGNMENT_TAGS:
        return 1.0
    opposed = "chaos" if side == "order" else "order"
    blessed = any(c.npc_id == person.id and c.goddess_id == goddess.id for c in world.champions)
    if tags & set(ALIGNMENT_TAGS[side]):
        return 1 + cfg["faith_bonus"] + (cfg["blessing_bonus"] if blessed else 0.0)
    if tags & set(ALIGNMENT_TAGS[opposed]):
        return max(0.1, 1 - cfg["faith_penalty"] - (cfg["blessing_penalty"] if blessed else 0.0))
    return 1.0


def xp_breakdown(world, content, person, action: dict) -> tuple[float, float, str]:
    """(experience, goddess multiplier, goddess id). The multiplier is 1.0 when no goddess is involved."""
    cfg = _cfg(content)
    cls = content.classes[person.cls]
    tags = set(action.get("tags", []))
    threat = THREAT[action.get("threat", "low")]
    faith = goddess_factor(world, person, tags, cfg)
    amount = cfg["xp_per_action"] * threat * job_factor(cls, tags, threat, cfg) * faith * cls.get("xp_multiplier", 1.0)
    return amount, faith, (person.faith if faith != 1.0 else "")


def experience_for(world, content, person, action: dict) -> float:
    """The experience one completed action is worth to this person."""
    return xp_breakdown(world, content, person, action)[0]


def levels_after(person, content, gained: float) -> list[int]:
    """The levels the person would reach if `gained` more experience were paid to them now (nothing changes): what advance would return."""
    cfg = _cfg(content)
    level, xp, reached = person.level, person.xp + gained, []
    while level < cfg["max_level"] and xp >= xp_to_reach(level + 1, cfg):
        level += 1
        reached.append(level)
    return reached


def advance(person, content, world) -> list[int]:
    """Apply any level-ups the person's experience has earned. Returns the levels reached."""
    cfg = _cfg(content)
    from .monsters import person_growth_class
    cls = person_growth_class(content, person)  # a monster grows on its category's grades (config monsters.categories); anyone else on their class's
    reached = []
    while person.level < cfg["max_level"] and person.xp >= xp_to_reach(person.level + 1, cfg):
        person.level += 1
        rng = random.Random(f"{world.seed}:{person.id}:{person.level}")
        grow(person, cls, rng, cfg)
        reached.append(person.level)
    if reached:
        from .progression import record_level
        record_level(person, person.cls, person.level)
    from .skills import learn
    learn(world, person, content)  # levelling up can unlock skills
    if reached and getattr(person, "monster_line", ""):
        from .monsters import learn_level_skills
        learn_level_skills(content, person)  # and a monster's stage skills that ask for a level (docs/MONSTERS_G12.md 3.2)
    if reached:
        before = person.base_power
        derive_power(person, cfg)
        person.power += max(0.0, person.base_power - before)  # a new level adds its power at once
    return reached
