"""Level of detail (docs/CPUS_G10.md, section 4): who the world is looking at, and so how closely it looks at everyone else.

A focus is where an awake player's character stands (its site, or in open country its zone), where their trip is heading next, and the
mouth of the dungeon they are inside. Held (logged off) and stand-in characters do not count. Every person then has a tier:

  0  present   in a focus site or zone: everything, as the same-place rule says
  1  near      in a region that holds a focus, or within `near_steps` zones of one: everything the world does today
  2  far       everyone else

T12 only works the tiers out and keeps them; nothing reads them yet (T13 is where far people are looked at less often). The tiers are worked
out once per action window, on its first beat, from state the input log already reproduces (positions, trips, dungeons), so a replay or a save
gives the same ones. `world.lod` holds, per site, zone and near region, the last beat it was in focus; a place stays that close for
`demote_after` beats after the last time, so a player stepping between two sites does not make a town flicker. Nothing is held per person.

With no focus at all (no player, `focus: none`, or `enabled: false`) there are no tiers: everyone is tier 1, which is the world as it was.
A world nobody is in is not coarsened by surprise. `focus: regions` names regions as the centre instead, for the studio and for scale runs.
"""
from __future__ import annotations

import zlib
from collections import Counter

DEFAULTS = {"enabled": True, "focus": "players", "focus_regions": [], "near_steps": 4, "far_every": 240, "demote_after": 60, "lumpable": []}
LUMP_EFFECTS = ("earn", "stability", "region_produce", "region_consume")  # the effects a lump can carry: each is the same amount again for each repeat
FOCUS_MODES = ("players", "regions", "none")


def settings(world) -> dict:
    """Config `lod`, with a default for anything it leaves out (a save made before G10 carries a config with no `lod` at all)."""
    return {**DEFAULTS, **((world.settings or {}).get("lod") or {})}


def active(world) -> bool:
    """Whether there are tiers at all: switched on, and a focus to measure from. Otherwise everyone is tier 1."""
    cfg = settings(world)
    return bool(cfg["enabled"]) and cfg["focus"] != "none" and bool(world.lod) and bool(world.lod.get("live"))


def _next_stop(world, person):
    """The site or zone the next leg of a trip ends at, as ("site", id) or ("zone", id), or None."""
    trip = person.trip
    for leg in (trip.legs if trip is not None else []):
        kind, target = leg[0], leg[1]
        if not target:
            continue
        if kind == "walk" and target in world.places:
            return "site", world.places[target].site
        if kind == "enter" and target in world.sites:
            return "site", target
        if kind == "road" and target in world.zones:
            return "zone", target
    return None


def foci(world) -> tuple[set, set]:
    """The sites and the zones the world is looking at now."""
    cfg = settings(world)
    sites: set = set()
    zones: set = set()
    if not cfg["enabled"] or cfg["focus"] == "none":
        return sites, zones
    if cfg["focus"] == "regions":
        from .placebuild import SETTLEMENT, primary_settlement, site_id
        for region_id in cfg["focus_regions"]:
            chief = primary_settlement(world, region_id)
            sid = site_id(SETTLEMENT, chief.id) if chief is not None else ""
            if sid in world.sites:
                sites.add(sid)
        return sites, zones
    for person in world.npcs.values():
        if not person.controlled_by or person.held or person.stand_in:
            continue
        if person.away:  # inside a dungeon: the world around its mouth is where they will come out
            dungeon = world.dungeons.get(person.away)
            if dungeon is not None and dungeon.zone in world.zones:
                zones.add(dungeon.zone)
            continue
        if person.site:
            sites.add(person.site)
        elif person.zone:
            zones.add(person.zone)
        stop = _next_stop(world, person)
        if stop is not None:
            (sites if stop[0] == "site" else zones).add(stop[1])
    return sites, zones


def _near_regions(world, sites: set, zones: set, steps: int) -> set:
    """The regions that hold a focus, and every region with a zone within `steps` squares of one."""
    spots = {world.sites[s].zone for s in sites if s in world.sites} | {z for z in zones if z in world.zones}
    here = [(world.zones[z].x, world.zones[z].y) for z in spots if z in world.zones]
    regions = {world.zones[z].region for z in spots if z in world.zones}
    if not here:
        return regions
    for zone in world.zones.values():
        if zone.region in regions:
            continue
        if any(max(abs(zone.x - x), abs(zone.y - y)) <= steps for x, y in here):
            regions.add(zone.region)
    return regions


def update(world, content, beat: int) -> None:
    """The window's first beat: take the foci, remember each as of now, and let go of what has been out of focus for `demote_after` beats."""
    cfg = settings(world)
    sites, zones = foci(world)
    if not sites and not zones and not world.lod:
        return
    lod = world.lod or {"beat": beat, "sites": {}, "zones": {}, "regions": {}}
    was_far = _far_regions(world)
    lod["beat"] = beat
    for s in sites:
        lod["sites"][s] = beat
    for z in zones:
        lod["zones"][z] = beat
    for r in _near_regions(world, sites, zones, int(cfg["near_steps"])):
        lod["regions"][r] = beat
    keep = int(cfg["demote_after"])
    for table in ("sites", "zones", "regions"):
        lod[table] = {k: last for k, last in lod[table].items() if beat - last <= keep}
    lod["live"] = bool(lod["sites"] or lod["zones"])
    world.lod = lod
    promote(world, was_far - _far_regions(world))


def _far_regions(world) -> set:
    """The regions whose people are tier 2 right now (none when there are no tiers)."""
    if not active(world):
        return set()
    return {r for r in world.regions if r not in world.lod["regions"]}


def promote(world, regions: set) -> None:
    """Far people whose region has come near: they stop what they were committed to and decide afresh on their own beat (4.4). They keep their
    own beat (`decide_offset`), and the positions pass places them where the clock says in this same window. Nothing that "would have happened"
    while they were away is invented: the far tier applied the same effects."""
    if not regions:
        return
    from . import commitments
    for person in world.npcs.values():
        if person.region in regions and not person.controlled_by:
            commitments.interrupt(person, "promoted")


def far_length(world, content, person, first: bool) -> int:
    """How many beats a far person's choice holds them for (docs/CPUS_G10.md, 4.3): `far_every`, so they are scored once in that long. A person
    who has no commitment at all (they have only just gone far, or an interrupt ended it) takes a first stretch of a length of their own, between
    one window and `far_every`, so a day's far decisions spread over the whole day and not onto one beat in a day."""
    if not first:
        return int(settings(world)["far_every"])
    every = content.config["time"]["clocks"]["action_every"]
    slots = max(1, int(settings(world)["far_every"]) // every)
    return every * (1 + zlib.crc32(f"{world.seed}:{person.id}:far".encode()) % slots)


def lump_size(world, content, person, action_id: str, until: int, beat: int) -> int:
    """For a far person who has just chosen `action_id` and is held until `until`: how many of their repeats one application stands for (4.3). 1 is an
    ordinary application. A lump is only for an action the config lists as lumpable, and it stops at what the region has to give: a repeat that
    consumes stock is not owed more than the stock would have allowed one by one."""
    if action_id not in settings(world)["lumpable"]:
        return 1
    every = content.config["time"]["clocks"]["action_every"]
    k = max(1, (until - beat) // every)
    action = content.actions[action_id]
    region = world.regions[person.region]
    for item, amount in ((action.get("effects") or {}).get("region_consume") or {}).items():
        if amount > 0:
            k = min(k, int(region.stock.get(item, 0.0) // amount))
    return max(1, k)


def is_far(world, person) -> bool:
    """Whether a person is tier 2 now. Cheap when there are no tiers."""
    return active(world) and tier_of(world, person) == 2


def tier_of(world, person) -> int:
    """0, 1 or 2 for a person (see the top of this file). A controlled person is always 0."""
    if getattr(person, "controlled_by", ""):
        return 0
    if not active(world):
        return 1
    from .locations import site_of
    lod = world.lod
    site = site_of(person)
    if site:
        if site in lod["sites"]:
            return 0
    elif person.zone in lod["zones"]:
        return 0
    return 1 if person.region in lod["regions"] else 2


def census(world) -> dict:
    """How many people are in each tier now: {0: n, 1: n, 2: n}."""
    counts = Counter(tier_of(world, n) for n in world.npcs.values() if not n.controlled_by)
    return {tier: counts.get(tier, 0) for tier in (0, 1, 2)}
