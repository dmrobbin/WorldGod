"""Wild monsters: creatures that roam outside the settlements and dungeons.

A wild creature is weak near a settlement and stronger further out. Its band comes from how many zone steps it is
from the nearest settlement: near (0 to 4 steps), mid (5 to 9) or far (10 or more). Wild creatures are not people:
they belong to no faction and are not counted as brood or Crown members.

Each cycle a region with room may gain one, and wild creatures are brought down by hunters in the same region: the
brood (who eat the meat) and the Crown's guards (who earn the experience). This is a simple resolution for now, not a
fight: a hunter who outmatches a creature has a chance to bring it down, and the kill is recorded.
"""
from __future__ import annotations

import random

from .model import NPC, Event

BANDS = ("near", "mid", "far")
RATING_POWER = {"F": 4.0, "E": 6.0, "D": 9.0, "C": 13.0, "B": 18.0, "A": 25.0}
RATINGS = tuple(RATING_POWER)


def band_for_steps(steps: int) -> str:
    """Near within four zone steps of a settlement, mid within nine, far beyond."""
    if steps <= 4:
        return "near"
    if steps <= 9:
        return "mid"
    return "far"


def steps_from_settlement(world, zone_id: str) -> int:
    """Zone steps (Manhattan) from a zone to the nearest settlement's zone. A world with no settlements is far everywhere."""
    zone = world.zones.get(zone_id)
    spots = [world.zones[s.zone] for s in world.settlements.values() if s.zone in world.zones]
    if zone is None or not spots:
        return 99
    return min(abs(zone.x - spot.x) + abs(zone.y - spot.y) for spot in spots)


def wild_in_zone(world, zone_id: str) -> list[NPC]:
    return [n for n in world.npcs.values() if "wild" in n.tags and n.zone == zone_id]


def spawn_wild(world, content, n: int) -> None:
    """Each region with room may gain a wild creature in a zone that holds no settlement."""
    cfg = content.config["wild"]
    rng = random.Random(f"{world.seed}:{n}:wild")
    for region in sorted(world.regions.values(), key=lambda r: r.id):
        if rng.random() >= cfg["spawn_chance"]:
            continue
        roaming = [w for w in world.npcs.values() if "wild" in w.tags and w.region == region.id]
        if len(roaming) >= cfg["cap_per_region"]:
            continue
        zones = sorted(z for z in region.zones if z in world.zones and not world.zones[z].settlement)
        if not zones:
            continue
        zone_id = rng.choice(zones)
        band = band_for_steps(steps_from_settlement(world, zone_id))
        kinds = sorted(k for k, spec in content.wild.items() if spec.get("band") == band)
        if not kinds:
            continue
        kind_id = rng.choice(kinds)
        spec = content.wild[kind_id]
        pid = f"wild-{n}-{region.id}-{len(roaming)}"
        creature = NPC(id=pid, name=spec["label"], faction=None, region=region.id, archetype="wild",
                       protected=False, power=RATING_POWER[spec["rating"]], tags=["wild", spec["rating"]],
                       cls="brood_spawn")  # a wild creature's power is set by its rating; it does not level
        creature.zone = zone_id
        creature.wild_kind = kind_id  # which wild.yaml entry it is, so it can be fought on the road (encounters.py)
        world.npcs[pid] = creature
        world.events.append(Event(cycle=n, kind="wild", text=f"A {spec['label'].lower()} appears near {world.regions[region.id].name}."))


RATING_LEVEL = {"F": 1, "E": 3, "D": 6, "C": 10, "B": 15, "A": 22}  # the level a wild creature fights at, by its rating


def combatant_of_wild(content, kind_id: str, key: str, name: str, side: str = "foes"):
    """A wild creature as a fighter, from its wild.yaml entry: hit points from its constitution and the level its rating gives,
    a blow from its strength, speed from the same blend of stats people use, the abilities it lists, and a ward from its wisdom.
    It carries no gear, so no armour. Its mana is a plain 20, enough for what a wild creature does."""
    from .combat import Combatant, STATS, max_hp_of
    spec = content.wild[kind_id]
    cfg = content.config["combat"]
    stats = {s: float(spec["stats"].get(s, 0)) for s in STATS}
    level = RATING_LEVEL[spec["rating"]]
    hp = max_hp_of(cfg, stats["CON"], level)
    return Combatant(key=key, name=name, side=side, hp=hp, max_hp=hp, attack=cfg["base_attack"] + cfg["attack_per_str"] * stats["STR"],
                     armour=0.0, speed=sum(share * stats[s] for s, share in cfg["speed_stats"].items()), stats=stats,
                     ward=cfg["ward_base"] + cfg["ward_per_wis"] * stats["WIS"], mp=20.0, mp_max=20.0,
                     abilities=[a for a in spec.get("abilities", []) if a in content.abilities])


def hunters_in(world, region_id: str, monsters_faction: str) -> list[NPC]:
    """The people who hunt wild creatures here: the brood, and the Crown's guards."""
    from .roster import CROWN_GUARD_CLASS
    realm = world.content.config["factions"]["roles"]["realm"]
    return [p for p in sorted(world.npcs.values(), key=lambda p: p.id)
            if p.region == region_id and "wild" not in p.tags
            and (p.faction == monsters_faction or (p.faction == realm and p.cls == CROWN_GUARD_CLASS))]


def resolve_wild(world, content, n: int) -> None:
    """Hunters in a region bring down the wild creatures there, if they outmatch them. The brood eat the meat; the
    killer earns experience."""
    cfg = content.config["wild"]
    rng = random.Random(f"{world.seed}:{n}:hunt")
    monsters = content.config["factions"]["roles"]["monsters"]
    for creature in sorted((w for w in world.npcs.values() if "wild" in w.tags), key=lambda w: w.id):
        hunters = [h for h in hunters_in(world, creature.region, monsters) if h.power > creature.power * 0.8]
        if not hunters or rng.random() >= cfg["kill_chance"]:
            continue
        killer = max(hunters, key=lambda h: (h.power, h.id))
        del world.npcs[creature.id]
        region = world.regions[creature.region]
        if killer.faction == monsters:
            region.stock["meat"] = region.stock.get("meat", 0.0) + cfg["meat"]
        world.pending_xp.append((killer.id, cfg["xp"], None, 1.0))
        world.events.append(Event(cycle=n, kind="wild",
                                  text=f"{killer.name} brings down a {creature.name.lower()} in {region.name}.",
                                  actor=killer.id))


def wild_problems(content) -> list[str]:
    """Everything wrong with the wild monster content. Empty means it is consistent."""
    out = []
    for wid, spec in (content.wild or {}).items():
        if spec.get("rating") not in RATINGS:
            out.append(f"wild {wid}: rating must be one of {', '.join(RATINGS)}")
        if spec.get("band") not in BANDS:
            out.append(f"wild {wid}: band must be near, mid or far")
        for ab in spec.get("abilities", []):
            if ab not in content.abilities:
                out.append(f"wild {wid}: names an ability that does not exist: {ab}")
    return out
