"""The map and economy: zones yield resources by terrain, regions hold stock, people eat, and goods are made.

The land is a grid of zones. Each zone has a terrain, and the terrain decides what it yields each cycle.
Each region owns the zones nearest its centre, so what a region can produce follows from its land.
Everything a person needs has to come from stock: food for their bodies, and materials and goods for
the work they do. A region without enough food suffers famine, and its people weaken.
"""
from __future__ import annotations

import math
import random

from .model import Event, Zone, Region

FOOD = ("grain", "fish", "livestock", "game")
BROOD_FOOD = ("meat", "fungus")  # what the brood eats first: the dead, and the fungus that grows in the marshes


def pooled(world, item: str) -> float:
    """What the realm holds of an item. Until roads and trade exist, stock is pooled across the realm,
    while what each zone can yield still depends on its terrain."""
    return math.fsum(r.stock.get(item, 0.0) for r in world.regions.values())  # fsum: the same last digit on CPython (whose sum() is compensated from 3.12) and PyPy; a limit such as `realm_below: grain: 200` is met at exactly that figure


def food_available(world) -> float:
    """Food the realm can eat or hatch from, including the meat of the defeated and the brood's fungus."""
    return sum(pooled(world, item) for item in FOOD + BROOD_FOOD)


def take_food(world, amount: float, prefer: str) -> bool:
    """Take food for a hatching or the brood's upkeep: meat and fungus first, then the ordinary food.

    Returns False, and takes nothing, if there is not enough.
    """
    if food_available(world) < amount:
        return False
    remaining = amount
    for item in BROOD_FOOD + FOOD:
        here = min(pooled(world, item), remaining)
        if here > 0:
            take_pooled(world, item, here, prefer)
            remaining -= here
        if remaining <= 1e-9:
            break
    return True


def take_pooled(world, item: str, amount: float, prefer: str) -> None:
    """Take an amount of an item from the realm's stock, starting with the preferred region."""
    order = [prefer] + sorted(rid for rid in world.regions if rid != prefer)
    remaining = amount
    for rid in order:
        stock = world.regions[rid].stock
        taken = min(stock.get(item, 0.0), remaining)
        if taken > 0:
            stock[item] -= taken
            remaining -= taken
        if remaining <= 1e-9:
            break


def generate(world, content) -> None:
    """Lay out zones from the seed and assign them to regions. Deterministic for a given seed.

    Each region owns the zones nearest its centre. Each zone's terrain follows its region's character,
    so the Empire's hills and mountains hold iron and coal, and the capital's plains hold grain.
    """
    cfg = content.config["map"]
    width, height = cfg["width"], cfg["height"]
    rng = random.Random(f"{world.seed}:map")
    centres = {rid: tuple(r["centre"]) for rid, r in content.world["regions"].items() if "centre" in r}
    default = cfg["terrain_weights"]
    for x in range(width):
        for y in range(height):
            owner = min(centres, key=lambda rid: ((x - centres[rid][0]) ** 2 + (y - centres[rid][1]) ** 2, rid))
            weights = content.world["regions"][owner].get("terrain", default)
            terrains = sorted(weights)
            terrain = rng.choices(terrains, [weights[t] for t in terrains])[0]
            zone_id = f"z{x}-{y}"
            world.zones[zone_id] = Zone(
                id=zone_id, x=x, y=y, terrain=terrain,
                yields=dict(content.config["terrain"][terrain]), region=owner,
            )
    for rid, region in world.regions.items():
        region.zones = sorted(z.id for z in world.zones.values() if z.region == rid)
        region.centre = centres.get(rid, (0, 0))
        region.stock = {}
        for zone_id in region.zones:
            for item, amount in world.zones[zone_id].yields.items():
                region.stock[item] = region.stock.get(item, 0.0) + amount * cfg["start_stock_cycles"]
        for item, amount in content.world["regions"][rid].get("stock", {}).items():  # a region's start stock, set by the content
            region.stock[item] = float(amount)


def land_of(world, faction_id: str) -> list[Region]:
    return [r for r in world.regions.values() if r.owner == faction_id]


def food_stock(region: Region) -> float:
    return sum(region.stock.get(item, 0.0) for item in FOOD)


def region_yield_bonus(world, content, rid: str) -> float:
    """The extra output the people working in a region add to its land: the sum of their yield passives, capped."""
    from .skills import passive_total
    total = sum(passive_total(world, p, "yield") for p in world.npcs.values() if p.region == rid)
    return min(content.config["map"]["yield_cap"], total)


def produce_and_eat(world, content, n: int, days: float = 1.0) -> None:
    """The weekly tick (cycle.run_cycle): `days` days at once (7 with the shipped clocks, schedule.week_days). Stored food spoils a little each day
    (compounded), zones yield into their region's stock, and people eat, all in the daily amounts times `days`: the same rates over the week, in one go."""
    from .population import region_population
    cfg = content.config["map"]
    for region in world.regions.values():
        for item in FOOD + ("fungus",):
            if item in region.stock:
                region.stock[item] *= (1 - cfg["spoilage"]) ** days
    for rid, region in world.regions.items():  # land that replenishes a little each day (a region's "regrow" in world.yaml)
        for item, amount in content.world["regions"][rid].get("regrow", {}).items():
            region.stock[item] = region.stock.get(item, 0.0) + amount * days
    bonus = {rid: region_yield_bonus(world, content, rid) for rid in world.regions}
    for zone in world.zones.values():
        region = world.regions[zone.region]
        for item, amount in zone.yields.items():  # workers with a yield passive make their region's land produce more
            region.stock[item] = region.stock.get(item, 0.0) + amount * cfg["yield_scale"] * (1 + bonus[zone.region]) * days

    _feed_brood(world, content, n, days)
    people = sum(region_population(world, rid) for rid in world.regions)
    need = people * cfg["food_per_person"] * days
    if need <= 0:
        return
    from .treasury import buy_food
    available = sum(food_stock(r) for r in world.regions.values())
    eaten = buy_food(world, content, cfg["food_per_person"] * days, min(available, need))  # people pay for what they eat
    for item in FOOD:
        share = eaten * (pooled(world, item) / available) if available else 0.0
        if share > 0:
            take_pooled(world, item, share, prefer="capital")
    if eaten < need - 1e-9:
        _famine(world, content, n, days)


def _feed_brood(world, content, n: int, days: float = 1.0) -> None:
    """Brood creatures eat meat first, then food. Any that go unfed weaken."""
    from .rules import is_human  # noqa: F401
    brood = [p for p in world.npcs.values() if p.faction == content.config["factions"]["roles"]["monsters"]]
    if not brood:
        return
    cfg = content.config["brood"]
    daily = len(brood) * cfg["upkeep"]
    fed = days if take_food(world, daily * days, prefer="marrow") else 0.0
    if not fed and days > 1:  # the week's food is not all there: the brood eats for as many of the days as it can, and goes hungry for the rest
        fed = min(days - 1, float(int(food_available(world) / daily + 1e-9)))
        if fed > 0:
            take_food(world, daily * fed, prefer="marrow")
    if fed:
        from .monsters import feed
        feed(content, brood, cfg["upkeep"] * fed)  # the food the brood eats becomes bio-mass for its monsters
    if fed < days:
        for person in brood:
            person.power = max(0.0, person.power - cfg["starve"] * (days - fed))
        world.events.append(Event(cycle=n, kind="brood", text="The brood goes hungry, and its young weaken."))


def _famine(world, content, n: int, days: float = 1.0) -> None:
    """Famine takes hold of a region only when a significant share of its people are starving."""
    from .rules import is_human
    cfg = content.config["map"]
    for region in world.regions.values():
        people = [p for p in world.npcs.values() if p.region == region.id and is_human(world, p)]
        if not people:
            continue
        hungry = [p for p in people if p.id in world.unfed]
        if len(hungry) / len(people) < cfg["famine_threshold"]:
            continue
        for person in hungry:
            from .schedule import shielded
            if not person.protected and not shielded(person):  # the named are fed first; a player's character is shielded
                person.cause_of_harm = f"starved in the famine in {region.name}"
                person.power = max(0.0, person.power - cfg["famine_damage"] * min(days, world.hungry_days.get(person.id, days)))
        world.events.append(Event(cycle=n, kind="famine",
                                  text=f"Famine grips {region.name}: {len(hungry)} of {len(people)} people are starving."))
