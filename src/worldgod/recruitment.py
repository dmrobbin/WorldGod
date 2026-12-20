"""Adventurers entering the realm, to fill the gaps.

An adventurer is a status, not a class: anyone tagged `adventurer`. The realm keeps about one adventurer for every
`adventurers.ratio` villagers (one in five by default). When there are fewer, new ones arrive, at most
`new_per_cycle` a cycle, and no more come while there is a surplus. The realm starts with its adventurers already in
place (`seed`), so the early game has someone to fight.

A new adventurer starts as a basic class of the martial, arcane or faith family, from a weighted list. A small share
are nobles, who start with a purse paid from the realm's treasury (so no coin is made). They carry basic gear, and are
either independent (they join the guilds' parties) or loyal to a major faction (they fight in its wars). They start at
rank F.
"""
from __future__ import annotations

import random

from .character import initialise
from .gear import make_item
from .model import Event, NPC
from .money import transfer
from .names import name_person

NAMES = ["Aldric", "Brenna", "Corwin", "Dessa", "Edric", "Fenna", "Garrick", "Hollis", "Isolde", "Jory",
         "Kestrel", "Lysa", "Marrek", "Nessa", "Oswin", "Perrin", "Rowan", "Sela", "Tobin", "Wren"]


def adventurer_count(world) -> int:
    return sum(1 for p in world.npcs.values() if "adventurer" in p.tags)


def villager_count(world) -> int:
    return sum(1 for p in world.npcs.values() if p.cls == "villager")


def deficit(world, content) -> int:
    """How many more adventurers the realm needs to reach its ratio. Zero or less means a surplus."""
    cfg = content.config["adventurers"]
    return int(round(villager_count(world) * cfg["ratio"])) - adventurer_count(world)


def start_class(content, rng: random.Random) -> str:
    """A basic class for a new adventurer, weighted by the config."""
    classes = sorted(content.config["adventurers"]["classes"])
    weights = [content.config["adventurers"]["classes"][c] for c in classes]
    return rng.choices(classes, weights)[0]


def _home(world) -> str:
    """Where a new adventurer arrives: the region with the most villagers, then the most people, then by id."""
    counts = {rid: 0 for rid in world.regions}
    for p in world.npcs.values():
        counts[p.region] = counts.get(p.region, 0) + (2 if p.cls == "villager" else 1)
    return max(sorted(counts), key=lambda rid: counts[rid])


def new_adventurer(world, content, n: int, k: int) -> NPC:
    """Create one adventurer who enters the realm, with a class, a loyalty, a level, and basic gear."""
    cfg = content.config["adventurers"]
    rng = random.Random(f"{world.seed}:recruit:{n}:{k}")
    region = _home(world)
    noble = rng.random() < cfg["noble_chance"]
    cls = cfg["noble_class"] if noble else start_class(content, rng)
    loyal_pool = [f for f in cfg["loyal_factions"] if f in world.factions and not world.factions[f].extinct]
    faction = rng.choice(sorted(loyal_pool)) if loyal_pool and rng.random() < cfg["loyal_share"] else None
    low, high = cfg["start_level"]
    level = rng.randint(low, high)
    pid = f"adventurer-{n}-{k}"
    while pid in world.npcs:
        k += 1
        pid = f"adventurer-{n}-{k}"
    stock_name = rng.choice(NAMES)  # still drawn, so the run's stream does not move; the name itself is now a person's own
    person = NPC(id=pid, name=name_person(world, content, pid) or stock_name, faction=faction, region=region,
                 archetype="villager", protected=False, cls=cls, order_affinity=50.0)
    initialise(person, content.classes[cls], world, content, start_level=level)
    person.rank = content.config["ranks"]["letters"][0]
    person.tags.append("adventurer")
    world.npcs[pid] = person
    for category, material, quality in adventurer_kit(content, cls):
        make_item(world, region, category, material, quality, owner=pid)
    if noble:  # a noble hero is not poor: the realm pays their purse from its treasury
        owner = world.regions[region].owner
        if owner in world.factions:
            transfer(world, ("treasury", owner), ("person", pid), cfg["noble_purse"], "a noble's purse")
        person.tags.append("noble")
        world.events.append(Event(cycle=n, kind="recruit", actor=pid,
                                  text=f"{person.name}, a noble of level {person.level}, comes to the realm."))
    return person


def adventurer_kit(content, cls: str) -> list[tuple]:
    """What a new adventurer of this class carries, as (category, material, grade): the class's own basic kit (its kind of weapon, its armour, a shield or
    a focus where its skills need one: creation.starting_kit) for a class that lists `weapons`; the plain kit of config adventurers.gear for any other."""
    if "weapons" in content.classes[cls] and getattr(content, "gear", None):
        from .creation import starting_kit
        return [(e["category"], e["material"], e["grade"]) for e in starting_kit(content, cls)]
    return [tuple(entry) for entry in content.config["adventurers"]["gear"]]


def regulate(world, content, n: int) -> list:
    """Adventurers enter the realm while it is short of its ratio, at most `new_per_cycle` a cycle."""
    cfg = content.config["adventurers"]
    arrived = []
    short = min(cfg["new_per_cycle"], deficit(world, content))
    for k in range(max(0, short)):
        person = new_adventurer(world, content, n, k)
        arrived.append(person)
        where = world.regions[person.region].name
        allegiance = f"loyal to {world.factions[person.faction].name}" if person.faction else "independent"
        if "noble" not in person.tags:
            world.events.append(Event(cycle=n, kind="recruit", actor=person.id,
                                      text=f"{person.name}, a {person.cls} of level {person.level}, enters {where}, {allegiance}."))
    return arrived


def seed(world, content) -> list:
    """The realm's starting adventurers: enough to meet the ratio at the start of the age."""
    arrived = []
    k = 0
    while deficit(world, content) > 0:
        arrived.append(new_adventurer(world, content, 0, k))
        k += 1
    return arrived
