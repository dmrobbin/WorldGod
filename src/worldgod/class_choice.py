"""What class a computer-played person takes up at the guild desk, and when (docs/MONSTERS_G12.md, section 10).

Before this, `train_with` scored the same for every class on offer and nothing held a person back, so on the second day nearly every villager
spent its coin on a class picked by noise, from the ten martial and fourteen noble basics, and left the work that fed the realm: the next week's food
check found them broke and hungry. Now a person:

  1. settles first: it has been in its class `min_days_in_class` days (a start class counts from the first beat), and has gained `min_levels_in_class` levels;
  2. only a share of people are restless at all (`restless_share`, drawn once for the person from their own stream), and a restless one thinks of changing on
     a given day with chance `consider_chance` (a draw of the person's own for that day, so the same day gives the same answer however often it is asked);
  3. has comfortable coin: the fee times `coin_margin` plus `coin_reserve`, so the lesson never leaves them unable to eat;
  4. and then picks one class by weight, drawn from the same stream: the class's weight is
        line (a next step of its own classes: `line_bonus`; the same caste: `caste_stay`)
      x taste (what its nature favours: most prefer a safe trade, and only a bold person, or one already a fighter, takes a martial class)
      x need (what its region lacks: food, fighters)
      x fit (how well the class's grades match the person's own best stats).
Every number is in config `class_choice`. Nothing here uses the shared dice. A player's character is not touched (its desk list is its own).
"""
from __future__ import annotations

import math
import random

from .schedule import day_beats

STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


def cfg(content) -> dict:
    return content.config.get("class_choice") or {}


def enabled(content) -> bool:
    return bool(cfg(content).get("enabled"))


def _day(world, content) -> int:
    return world.cycle // max(1, day_beats(content))


def _nature(world, person) -> tuple[float, float]:
    """The person's own two draws, fixed for life: (restlessness, boldness), each from 0 to 1."""
    rng = random.Random(f"{world.seed}:class-nature:{person.id}")
    return rng.random(), rng.random()


def settled(world, content, person) -> bool:
    """Whether the person has been in their class long enough, and gained enough levels in it, to think of another."""
    c = cfg(content)
    since = getattr(person, "class_since", 0)
    if world.cycle - since < c["min_days_in_class"] * day_beats(content):
        return False
    gained = person.level - (person.class_log[-1][1] if person.class_log else 1) + 1
    return gained >= c["min_levels_in_class"]


def comfortable(content, person, fee: float) -> bool:
    c = cfg(content)
    return person.wealth >= fee * c["coin_margin"] + c["coin_reserve"]


def considers(world, content, person) -> bool:
    """Whether the person thinks of changing class today: a restless person, on a day their own draw says so."""
    restless, _ = _nature(world, person)
    c = cfg(content)
    if restless >= c["restless_share"]:
        return False
    return random.Random(f"{world.seed}:class-day:{person.id}:{_day(world, content)}").random() < c["consider_chance"]


def _need_factors(world, content) -> dict:
    """What the realm lacks today, as the measures the config's `need` entries read: the days of food in store, and the share of people who fight."""
    def compute():
        from .economy import FOOD, food_stock
        from .population import region_population
        people = sum(region_population(world, rid) for rid in world.regions)
        per = content.config["map"]["food_per_person"]
        days = sum(food_stock(r) for r in world.regions.values()) / max(1e-9, people * per)
        fighters = sum(1 for n in world.npcs.values() if "adventurer" in n.tags or content.classes.get(n.cls, {}).get("caste") == "combat")
        return {"food_days": days, "martial_share": fighters / max(1, people)}
    return world.memo(("class_need", _day(world, content)), compute)


def need_of(world, content, cls_id: str) -> float:
    c = cfg(content)
    measures = _need_factors(world, content)
    spec = content.classes[cls_id]
    factor = 1.0
    for rule in (c.get("need") or {}).values():
        value = measures[rule["measure"]]
        if value >= rule["below"]:
            continue
        if cls_id in (rule.get("classes") or []) or (rule.get("caste") and spec.get("caste") == rule["caste"] and spec.get("tier", "basic") in rule.get("tiers", ["basic"])):
            factor *= rule["bonus"]
    return factor


def fit_of(content, person, cls_id: str) -> float:
    """1 for a person whose stats are even; more for a class that grows the stats they are best at, less for one that grows their worst."""
    c = cfg(content)
    rates = content.config["character"]["grade_rate"]
    grades = content.classes[cls_id].get("grades") or {}
    if not grades or not person.stats:
        return 1.0
    mean_stat = sum(person.stats.get(s, 0.0) for s in STATS) / len(STATS)
    mean_rate = sum(rates[grades[s]] for s in STATS if s in grades) / max(1, len([s for s in STATS if s in grades]))
    score = sum((person.stats.get(s, 0.0) - mean_stat) * (rates[grades[s]] - mean_rate) for s in STATS if s in grades) / (len(STATS) * max(1.0, mean_stat) * max(1e-9, max(rates.values())))
    return min(c["fit_max"], max(c["fit_min"], 1.0 + c["fit_weight"] * score))


def weight(world, content, person, cls_id: str, steps: set) -> float:
    c = cfg(content)
    spec = content.classes[cls_id]
    here = content.classes.get(person.cls, {})
    caste = spec.get("caste", "")
    _, boldness = _nature(world, person)
    w = 1.0
    if cls_id in steps:
        w *= c["line_bonus"]
    elif caste and caste == here.get("caste"):
        w *= c["caste_stay"]
    bold = boldness < c["bold_share"]
    martial = bold or here.get("caste") == "combat"
    w *= c["taste"]["martial" if martial else "safe"].get(caste, 1.0)
    w *= need_of(world, content, cls_id)
    w *= fit_of(content, person, cls_id) ** c["fit_power"]
    return w


def pick(world, content, person, options: list[str]) -> str | None:
    """The one class this person takes up today out of the classes they could, by weight, drawn from their own stream for the day; None if none can be."""
    if not options:
        return None
    from .reclass import next_steps
    steps = set(next_steps(world, content, person))
    weights = [max(0.0, weight(world, content, person, cid, steps)) for cid in options]
    total = sum(weights)
    if total <= 0:
        return None
    rng = random.Random(f"{world.seed}:class-pick:{person.id}:{_day(world, content)}")
    return rng.choices(options, weights)[0]
