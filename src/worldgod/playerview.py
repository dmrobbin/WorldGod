"""What the player page is told about the player's own character (docs/LOCATION_MODEL.md, 8.4; Daryl's rule: a player always sees
their own numbers). Two blocks, both plain JSON-able dicts, built from the world and never changing it:

numbers(world, content, person) -> {
    "level": int, "class": str, "rank": "F".."A", "power": float, "coin": float,
    "hp":  {"now": float, "max": float},
    "mp":  {"now": float, "max": float, "reserved": float},       # max is the whole pool; what the passives hold back is "reserved"
    "xp":  {"now": float, "level_start": float, "next": float | None, "to_next": float | None, "share": float | None},
                                                                  # next is the total needed for level + 1; None at the top level
    "stats": {"STR": {"base": float, "effective": float}, ... DEX, CON, INT, WIS, CHA},   # effective adds gear, skills, a blessing
    "combat": {"attack": float, "armour": float, "ward": float, "speed": float, "might": float,
               "dodge": float, "crit_chance": float, "crit_damage": float,
               "resist": {"fire": 0.1, ...}}                      # only the damage types the character resists, as a share 0..1
}

location(world, content, person, beat) -> {
    "time":   the calendar (schedule.Calendar.as_dict: beat, day, days_passed, hour, minute, phase, season, clock, label, ...),
    "region": {"id", "name"},
    "zone":   {"id", "x", "y", "terrain", "features": [{"id", "title", "kind"}]},   # the named land the zone is part of
    "site":   {"id", "kind", "size", "name"} | None,                               # None in open country or on the road
    "place":  {"id", "kind", "name", "label", "description", "open": bool, "opens": hour, "closes": hour,
               "home": bool, "owner": {"id", "name"}?} | None,                     # a home is drawn here, not stored
    "here":   [{"id", "name", "role", "known": bool, "services": [{"id", "label"}]}],  # people at the same place, staff and people met
    "crowd":  int,                                                                 # others there that are neither (a crowd of about N)
    "exits":  {"places": [...], "homes": [...], "zones": [...], "sites": [...]},   # travel.exits; sites limited to ones the character knows
    "actions": {"sleep": {"available", "at": ["inn", "home"], "fee", "wakes", "why_not"},
                "wait": {"until": [{"hour": int, "label": str, "beats": int}]}},   # wait is a pacing control: the session runs the beats
    "trip":   {"dest": {...}, "beats_left": int, "legs_left": int} | None,
    "asleep": {"until": "06:00", "beats_left": int} | None,
}
"""
from __future__ import annotations

from . import locations, schedule, sleeping, travel
from .character import xp_to_reach
from .combat import STATS, combatant_of_person
from .gear import effective_stat
from .mana import max_mana, reserved


def numbers(world, content, person) -> dict:
    fighter = combatant_of_person(world, person)
    cfg = content.config["character"]
    top = person.level >= cfg["max_level"]
    start, nxt = xp_to_reach(person.level, cfg), (None if top else xp_to_reach(person.level + 1, cfg))
    pool = max_mana(content, person, world)
    held = reserved(world, person)
    return {
        "level": person.level, "class": person.cls, "rank": person.rank, "power": round(person.power, 1),
        "coin": round(person.wealth, 1),
        "hp": {"now": round(fighter.hp, 1), "max": round(fighter.max_hp, 1)},
        "mp": {"now": round(fighter.mp, 1), "max": round(pool, 1), "reserved": round(held, 1)},
        "xp": {"now": round(person.xp, 1), "level_start": round(start, 1), "next": None if nxt is None else round(nxt, 1),
               "to_next": None if nxt is None else round(max(0.0, nxt - person.xp), 1),
               "share": None if nxt is None else round(min(1.0, max(0.0, (person.xp - start) / (nxt - start))), 3)},
        "stats": {s: {"base": round(person.stats.get(s, 0.0), 1), "effective": round(effective_stat(world, person, s), 1)} for s in STATS},
        "combat": {"attack": round(fighter.attack, 1), "armour": round(fighter.armour, 1), "ward": round(fighter.ward, 1),
                   "speed": round(fighter.speed, 1), "might": round(fighter.might, 2), "dodge": round(fighter.dodge, 3),
                   "crit_chance": round(fighter.crit_chance, 3), "crit_damage": round(fighter.crit_damage, 2),
                   "resist": {t: round(v, 3) for t, v in sorted(fighter.resist.items()) if v}},
    }


def _place(world, content, person) -> dict | None:
    if not person.place:
        return None
    if "/home:" in person.place:
        home = locations.home_view(world, locations.home_owner_id(person.place))
        return None if home is None else {**home, "home": True, "opens": 0, "closes": 24}
    place = world.places.get(person.place)
    if place is None:
        return None
    spec = content.places["kinds"][place.kind]
    lo, hi = spec["hours"]
    return {"id": place.id, "kind": place.kind, "name": place.name, "label": spec["label"], "description": spec.get("description", ""),
            "open": travel.is_open(world, content, place.id), "opens": lo, "closes": hi, "home": False}


def _services(world, content, other, place_id: str) -> list:
    """What a person offers where they stand: the services of the kind of place they work at, if it is this one."""
    place = world.places.get(other.workplace)
    if place is None or place.id != place_id:
        return []
    services = content.places.get("services") or {}
    return [{"id": sid, "label": services[sid].get("label", sid)} for sid in content.places["kinds"][place.kind].get("services") or []
            if sid in services]


def _here(world, content, person) -> tuple[list, int]:
    """The people with the character: staff of the place and people they have met are named, the rest are a crowd."""
    named, crowd = [], 0
    met = set(person.met or [])
    for other_id in locations.people_at(world, person.place) if person.place else []:
        other = world.npcs[other_id]
        if other_id == person.id or other.hidden or "wild" in other.tags:
            continue
        services = _services(world, content, other, person.place)
        if services or other_id in met or other.controlled_by:
            named.append({"id": other.id, "name": other.name, "role": other.cls.replace("_", " "), "known": other_id in met,
                          "services": services})
        else:
            crowd += 1
    return named, crowd


def _waits(world, content, person, beat: int) -> list:
    """Hours the character might wait until: the morning, and when the places of this site that are shut will open."""
    hours = {sleeping.wake_hour(content): "until morning"}
    site = world.sites.get(person.site)
    for pid in site.places if site else []:
        place = world.places[pid]
        spec = content.places["kinds"][place.kind]
        if not travel.is_open(world, content, pid):
            hours.setdefault(spec["hours"][0], f"until the {spec['label'].lower()} opens")
    waits = [{"hour": h, "label": label, "beats": schedule.beats_until(beat, content, h)} for h, label in hours.items()]
    return sorted(waits, key=lambda w: (w["beats"], w["hour"]))


def location(world, content, person, beat: int) -> dict:
    cal = schedule.calendar_at(beat, content)
    zone = world.zones[person.zone] if person.zone in world.zones else None
    region = world.regions.get(person.region)
    site = world.sites.get(person.site)
    named_land = [{"id": f.id, "title": f.title, "kind": f.kind} for f in world.features.values()
                  if zone is not None and (zone.id in f.zones or zone.id in f.course)]
    here, crowd = _here(world, content, person)
    exits = travel.exits(world, content, person, known=locations.known_sites(world, person)) if person.zone and not person.trip else {}
    trip = person.trip
    return {
        "time": cal.as_dict(),
        "region": {"id": person.region, "name": region.name if region else person.region},
        "zone": None if zone is None else {"id": zone.id, "x": zone.x, "y": zone.y, "terrain": zone.terrain, "features": named_land},
        "site": None if site is None else {"id": site.id, "kind": site.kind, "size": site.size, "name": site.name},
        "place": _place(world, content, person),
        "here": here, "crowd": crowd, "exits": exits,
        "actions": {"sleep": sleeping.options(world, content, person, beat), "wait": {"until": _waits(world, content, person, beat)}},
        "trip": None if trip is None else {"dest": trip.dest, "beats_left": max(0, trip.ready - beat) + sum(l[2] for l in trip.legs[1:]),
                                           "legs_left": len(trip.legs)},
        "asleep": None if person.asleep_until < 0 else {"until": schedule.calendar_at(person.asleep_until, content).clock,
                                                         "beats_left": max(0, person.asleep_until - beat)},
    }
