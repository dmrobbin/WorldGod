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

equipment(world, content, person) -> [                              # session.player_view puts it under "equipment"; one entry per worn piece, by slot
    {"id": str, "slot": "right_hand" | "torso" | ..., "name": str, "category": str, "kind": "weapon" | "armor" | "focus" | "trinket",
     "material": str, "grade": "F".."A", "enhancement": int, "enchantment": str,
     "condition": "sound" | "with the smith" | "ready to collect",   # gear has no wear yet; this is where the piece is
     "proficiency": 0..1,                                            # 1 when the class is proficient, less if unskilled, 0 if forbidden
     "bonus": {"type": "attack" | "armour" | "stat" | "focus", "amount": float, "stat": "INT"?}}   # what it adds, before skills multiply it
]

location(world, content, person, beat) -> {
    "time":   the calendar (schedule.Calendar.as_dict: beat, day, days_passed, hour, minute, phase, season, clock, label, ...),
    "region": {"id", "name"},
    "zone":   {"id", "x", "y", "terrain", "features": [{"id", "title", "kind"}]},   # the named land the zone is part of
    "site":   {"id", "kind", "size", "name"} | None,                               # None in open country or on the road
    "place":  {"id", "kind", "name", "label", "description", "open": bool, "opens": hour, "closes": hour,
               "home": bool, "owner": {"id", "name"}?} | None,                     # a home is drawn here, not stored
    "here":   [{"id", "name", "role", "known": bool, "services": [{"id", "label", "action": str | None, "provider_kind": str | None}]}],
                                                                                   # people at the same place, staff and people met; a service
                                                                                   # runs the menu action `action` (None: an intent, not an action)
    "crowd":  int,                                                                 # others there that are neither (a crowd of about N)
    "exits":  {"places": [...], "homes": [...], "zones": [...], "sites": [...]},   # travel.exits; sites limited to ones the character knows
    "actions": {"sleep": {"available", "at": ["inn", "home"], "fee", "wakes", "why_not"},
                "wait": {"until": [{"hour": int, "label": str, "beats": int, "places": [place id]}]}},
                                                                                   # wait is a pacing control: the session runs the beats. The label
                                                                                   # names what opens then ("until the smithy opens"); `about` (a place id,
                                                                                   # optional) puts the place asked about first
    "trip":   {"dest": {...}, "beats_left": int, "legs_left": int} | None,
    "asleep": {"until": "06:00", "beats_left": int} | None,
    "shift":  {"employer": {"id", "name"}, "wage": float, "until": "12:00", "beats_left": int} | None,   # odd jobs in progress (work.py)
}

pending_levy(world, content, person) -> {"count": int, "estimate": float, "arrives_in": beats, "arrives": "00:00", "what": [str]} | None
                                  # session.player_view puts it under "pending_levy": coin the character has set up (extort, plunder) that
                                  # lands on the slow clock; when it lands the log says "Levy collected: +X coin (...)"

The work action (menu): {"action": "work", "label": "took odd jobs for {target}", "target": <employer person id>, ...}. It is eligible
only where someone who runs the place is hiring; the reason says why not. A shift pays its wage when it ends, and the log says who paid.
"""
from __future__ import annotations

from . import locations, schedule, sleeping, travel, work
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


def equipment(world, content, person) -> list:
    """Every piece the character wears, in slot order, with what each adds: a weapon its attack, armour its armour value,
    a ring or bracelet a small bonus to a stat. Read straight from the gear and the same sums the fighter's numbers use."""
    from .gear import category_info, label, proficiency, value, worn_items
    combat = content.config["combat"]
    pieces = []
    for item in sorted(worn_items(world, person.id), key=lambda g: (g.slot, g.id)):
        prof = proficiency(content, person, item)
        base = value(world, item) * prof
        info = category_info(content, item.category)
        if item.kind == "weapon" and item.slot == "right_hand":
            bonus = {"type": "attack", "amount": round(combat["weapon_scale"] * base, 1)}
        elif item.kind == "armor":
            bonus = {"type": "armour", "amount": round(combat["armour_scale"] * base, 1)}
        elif info.get("bonus_stat"):
            bonus = {"type": "stat", "stat": info["bonus_stat"], "amount": round(base * info["bonus_scale"], 1)}
        else:
            bonus = {"type": "focus", "amount": round(base, 1)}
        pieces.append({"id": item.id, "slot": item.slot, "name": label(item), "category": item.category, "kind": item.kind,
                       "material": item.material, "grade": item.quality, "enhancement": item.enhancement,
                       "enchantment": item.enchant_name,
                       "condition": "ready to collect" if item.ready else "with the smith" if item.custody else "sound",
                       "proficiency": round(prof, 2), "bonus": bonus})
    return pieces


def pending_levy(world, content, person) -> dict | None:
    """What the character has set up that is not paid yet: levies (extortion, plunder) are taken on the slow clock, not when the
    action runs. `estimate` is the most it can bring, from what the people of the region hold now."""
    from .money import humans_with_coin
    due = [d for d in world.levies_due if d["dst"] == ("person", person.id)]
    if not due:
        return None
    slow = content.config["time"]["clocks"]["slow_every"]
    wait = (-world.cycle) % slow or slow
    estimate = sum(min(d["per_person"], p.wealth) for d in due for p in humans_with_coin(world, d["region"], exclude=person.id))
    return {"count": len(due), "estimate": round(estimate, 1), "arrives_in": wait,
            "arrives": schedule.calendar_at(world.cycle + wait, content).clock, "what": sorted({d["reason"].split(": ", 1)[-1] for d in due})}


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
    return [{"id": sid, "label": services[sid].get("label", sid), "action": services[sid].get("action"),
             "provider_kind": services[sid].get("provider_kind")} for sid in content.places["kinds"][place.kind].get("services") or []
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


def _opening_names(kinds: list, limit: int = 3) -> str:
    """'smithy', 'smithy and market', 'smithy, market and inn', 'smithy, market, inn and 2 more': what a list of place kinds opening together is called."""
    if len(kinds) <= limit:
        return " and ".join(kinds) if len(kinds) < 3 else ", ".join(kinds[:-1]) + " and " + kinds[-1]
    return ", ".join(kinds[:limit]) + f" and {len(kinds) - limit} more"


def _waits(world, content, person, beat: int, about: str | None = None) -> list:
    """Hours the character might wait until: the morning, and when the shut places of this site will open. Each hour is
    named for the places that actually open then, the ones that matter first: the place they asked about (`about`, a place
    id), the one they stand in, then the kinds of place where a service runs an action (a smithy, a workshop, a trainers' hall), then the rest. Asking about a shut place names
    only that place at its hour. Each offer lists the place ids it opens."""
    hours = {sleeping.wake_hour(content): {"label": "until morning", "places": []}}
    site = world.sites.get(person.site)
    opening: dict = {}  # opening hour -> the shut places that open then
    for pid in site.places if site else []:
        if not travel.is_open(world, content, pid):
            opening.setdefault(content.places["kinds"][world.places[pid].kind]["hours"][0], []).append(pid)
    services = content.places.get("services") or {}
    useful = {k for k, spec in content.places["kinds"].items()  # kinds where a person offers a service that runs a menu action
              if any((services.get(sid) or {}).get("action") for sid in spec.get("services") or [])}
    for hour, pids in opening.items():
        pids.sort(key=lambda pid: (pid != about, pid != person.place, world.places[pid].kind not in useful, pid))  # False sorts first
        kinds = []
        for pid in pids if about not in pids else [about]:
            label = content.places["kinds"][world.places[pid].kind]["label"].lower()
            if label not in kinds:
                kinds.append(label)
        names = _opening_names(kinds)
        verb = "opens" if len(kinds) == 1 else "open"
        entry = hours.setdefault(hour, {"label": f"until the {names} {verb}", "places": []})
        entry["places"] = pids
    waits = [{"hour": h, "label": e["label"], "beats": schedule.beats_until(beat, content, h), "places": e["places"]}
             for h, e in hours.items()]
    return sorted(waits, key=lambda w: (w["beats"], w["hour"]))


def location(world, content, person, beat: int, about: str | None = None) -> dict:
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
        "actions": {"sleep": sleeping.options(world, content, person, beat), "wait": {"until": _waits(world, content, person, beat, about)}},
        "trip": None if trip is None else {"dest": trip.dest, "beats_left": max(0, trip.ready - beat) + sum(l[2] for l in trip.legs[1:]),
                                           "legs_left": len(trip.legs)},
        "shift": work.view(world, content, person),
        "asleep": None if person.asleep_until < 0 else {"until": schedule.calendar_at(person.asleep_until, content).clock,
                                                         "beats_left": max(0, person.asleep_until - beat)},
    }
