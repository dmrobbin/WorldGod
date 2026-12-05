"""Moving about the world (docs/LOCATION_MODEL.md, section 7): the zone graph, a trip as state on a person, a player's `move`
intent, and a visit to someone's home.

The zone grid is the graph: a zone joins its four neighbours. A step costs the mean of the two terrains' beats (config
location.travel.beats_per_zone), rounded up, so it costs the same each way. A trip is a list of legs:
    walk  ["walk", place id, beats]    to a place inside the site the person is in (a home id for a visit)
    exit  ["exit", "", 0]              out of the site into the open country of its zone
    road  ["road", zone id, beats]     one step to the next zone
    enter ["enter", site id, 0]        in at the gate of a site on this zone
Each beat, advance_trips completes the legs that are due. A leg that costs nothing completes in the beat of the leg before it, so
a trip takes one beat for each leg that costs something. The player's choice is the destination only; the route is a pure function
of the world, so a replay from the input log gives the same trip.

No random draws here. (Encounters on the road are drawn in their own stream, keyed by person and beat, in encounters.py.)
"""
from __future__ import annotations

import heapq

from . import locations, schedule
from .features import DIRECTIONS
from .model import Event, Trip
from .placebuild import SETTLEMENT, site_id

DEFAULT_WALK = 1
DEFAULT_ZONE_BEATS = 10


def _cfg(content) -> dict:
    return (content.config.get("location") or {}).get("travel") or {}


def walk_beats(world, content, site) -> int:
    return _cfg(content).get("walk_beats", {}).get(site.size, DEFAULT_WALK)


def visit_extra(content) -> int:
    return ((content.config.get("location") or {}).get("visit") or {}).get("extra_walk_beats", 0)


# --- the zone graph --------------------------------------------------------------------------------------------------

def step_cost(world, content, a: str, b: str) -> int:
    """Beats to step between two neighbouring zones: the mean of the two terrains' costs, rounded up. The same both ways."""
    costs = _cfg(content).get("beats_per_zone", {})
    ca = costs.get(world.zones[a].terrain, DEFAULT_ZONE_BEATS)
    cb = costs.get(world.zones[b].terrain, DEFAULT_ZONE_BEATS)
    return (ca + cb + 1) // 2


def neighbours(world, zone_id: str):
    zone = world.zones[zone_id]
    for dx, dy in DIRECTIONS:
        other = f"z{zone.x + dx}-{zone.y + dy}"
        if other in world.zones:
            yield other


def route(world, content, start: str, goal: str) -> list[tuple[str, int]]:
    """The cheapest way over the zones from start to goal, as [(zone id, beats of that step)]. Empty if they are the same zone.
    Ties are broken by zone id, so the same world always gives the same route."""
    best = {start: 0}
    parent: dict[str, str] = {}
    queue = [(0, start)]
    while queue:
        dist, zid = heapq.heappop(queue)
        if dist > best.get(zid, dist):
            continue
        if zid == goal:
            break
        for other in sorted(neighbours(world, zid)):
            nd = dist + step_cost(world, content, zid, other)
            if nd < best.get(other, nd + 1) or (nd == best.get(other) and zid < parent.get(other, "~")):
                best[other] = nd
                parent[other] = zid
                heapq.heappush(queue, (nd, other))
    if goal not in best:
        return []
    path, cur = [], goal
    while cur != start:
        path.append((cur, step_cost(world, content, parent[cur], cur)))
        cur = parent[cur]
    return path[::-1]


def travel_beats(world, content, start: str, goal: str) -> int:
    return sum(b for _, b in route(world, content, start, goal))


# --- planning a trip -------------------------------------------------------------------------------------------------

def gate_of(world, site) -> str:
    """The place a site is entered at: its gate, or a dungeon's mouth."""
    for kind in ("gate", "mouth"):
        for pid in site.places:
            if world.places[pid].kind == kind:
                return pid
    return site.places[0]


def plan(world, content, person, to: dict) -> tuple[list | None, str]:
    """The legs to get a controlled person where `to` says, or (None, why not). `to` is {"type": "place" | "home" | "site" | "zone",
    "id": ...}. Nothing is changed."""
    if not locations.active(world, content):
        return None, "there is nowhere to go: the world has no places"
    kind, ident = to.get("type"), to.get("id", "")
    extra = visit_extra(content)
    dest_site, final = None, None
    if kind == "place":
        place = world.places.get(ident)
        if place is None:
            return None, "there is no such place"
        dest_site, final = world.sites[place.site], place.id
    elif kind == "home":
        owner = world.npcs.get(ident)
        if owner is None or not owner.home or owner.home_kind == "":
            return None, "that person has no home to visit"
        if ident not in (person.met or []):
            return None, "you do not know that person"
        if owner.home != person.site:
            return None, "their home is not in this settlement"
        dest_site, final = world.sites[owner.home], locations.home_place_id(owner)
    elif kind == "site":
        dest_site = world.sites.get(ident)
        if dest_site is None:
            return None, "there is no such site"
        final = gate_of(world, dest_site)
    elif kind == "zone":
        if ident not in world.zones:
            return None, "there is no such zone"
    else:
        return None, f"{kind!r} is not somewhere to go"
    if person.zone not in world.zones:  # not placed yet: a person the world has just made gets a place at the next action tick
        return None, "they are not anywhere yet"
    legs: list = []
    if dest_site is not None and dest_site.id == person.site:  # a walk inside the site
        if final == person.place:
            return None, "you are already there"
        return [["walk", final, walk_beats(world, content, dest_site) + (extra if kind == "home" else 0)]], ""
    if person.site:  # out through the gate
        here = world.sites[person.site]
        gate = gate_of(world, here)
        if person.place != gate:
            legs.append(["walk", gate, walk_beats(world, content, here)])
        legs.append(["exit", "", 0])
    goal = dest_site.zone if dest_site is not None else ident
    legs.extend(["road", z, b] for z, b in route(world, content, person.zone, goal))
    if dest_site is not None:
        legs.append(["enter", dest_site.id, 0])
        if final != gate_of(world, dest_site):
            legs.append(["walk", final, walk_beats(world, content, dest_site)])
    if not legs:
        return None, "you are already there"
    return legs, ""


def describe(world, to: dict) -> str:
    kind, ident = to.get("type"), to.get("id", "")
    if kind == "place" and ident in world.places:
        p = world.places[ident]
        return f"{p.name} in {world.sites[p.site].name}" if world.sites[p.site].kind == SETTLEMENT else p.name
    if kind == "home" and ident in world.npcs:
        return f"{world.npcs[ident].name}'s door"
    if kind == "site" and ident in world.sites:
        return world.sites[ident].name
    if kind == "zone" and ident in world.zones:
        return f"the {world.zones[ident].terrain} at {ident}"
    return "somewhere"


def _hours(world, content, beats: int) -> str:
    hours = beats * 24 / schedule.day_beats(content)
    return "less than an hour" if hours < 1 else f"about {round(hours)} hour{'s' if round(hours) != 1 else ''}"


def _say(world, person, text: str, kind: str = "travel") -> None:
    world.events.append(Event(cycle=world.cycle, kind=kind, text=text, actor=person.id, action="move"))


def start_move(world, content, person, to: dict, beat: int) -> str:
    """Apply a player's `move`: set the person off. Returns "" or the reason it could not be done. A move to {"type": "stop"} ends
    the trip where the person stands; a new move replaces one in progress."""
    if not person.controlled_by:
        return "only a player's character moves by choice"
    if person.held or person.stand_in:
        return "a character who is logged off or standing in cannot move"
    if person.asleep_until >= beat:
        return "they are asleep"
    if to.get("type") == "stop":
        if person.trip is None:
            return "they are not on a trip"
        person.trip = None
        _say(world, person, f"{person.name} stops.")
        locations.invalidate(world)
        return ""
    legs, why = plan(world, content, person, to)
    if legs is None:
        return why
    person.trip = Trip(legs=legs, ready=beat + legs[0][2], dest=dict(to), started=beat)
    total = sum(leg[2] for leg in legs)
    site = world.sites.get(to.get("id", "")) if to.get("type") == "site" else None
    if site is not None and site.kind == "dungeon":  # on the way to a dungeon: the guilds leave it be (reservations.py)
        from . import reservations
        reservations.reserve(world, content, person, site.ref, total)
    _say(world, person, f"{person.name} sets out for {describe(world, to)}, {_hours(world, content, total)}.")
    return ""


# --- the beat --------------------------------------------------------------------------------------------------------

def _complete(world, content, person, leg: list) -> str:
    """Do one leg. Returns "" or why the trip ends here (it is then dropped)."""
    kind, target = leg[0], leg[1]
    if kind == "enter" and target not in world.sites:
        return "the way there is gone"   # a dungeon cleared or collapsed while they were on the road
    if kind == "walk" and target not in world.places and not locations.home_owner_id(target):
        return "that place is gone"
    if kind == "walk":
        owner_id = locations.home_owner_id(target)
        if owner_id:  # a visit: someone has to be in
            owner = world.npcs.get(owner_id)
            if owner is None or owner.place != target:
                return f"no one answers at {owner.name if owner else 'that'}'s door"
        person.place = target
    elif kind == "exit":
        person.site = person.place = ""
    elif kind == "road":
        locations.set_zone(world, person, target)
    elif kind == "enter":
        locations.put(world, person, target, gate_of(world, world.sites[target]))
    locations.invalidate(world)
    return ""


def advance_trips(world, content, beat: int) -> None:
    """Complete the legs that fall due on this beat, for everyone on a trip. Called every beat, not only on the action clock."""
    if not world.sites:
        return
    for person in sorted((n for n in world.npcs.values() if n.trip is not None), key=lambda n: n.id):
        trip = person.trip
        if trip.dest.get("type") == "site" and trip.dest.get("id") not in world.sites:  # a dungeon cleared or collapsed while they were on the road
            _say(world, person, f"{person.name} could not go on: what they were heading for is gone.", kind="failed")
            person.trip = None
            continue
        while trip.legs and beat >= trip.ready:
            leg = trip.legs[0]
            came_from = person.zone
            failed = _complete(world, content, person, leg)
            if failed:
                _say(world, person, f"{person.name} could not go on: {failed}.", kind="failed")
                person.trip = None
                break
            trip.legs.pop(0)
            if leg[0] == "road":
                on_road(world, content, person, leg[1], came_from, beat)
                if person.trip is None:
                    break
            if trip.legs:
                trip.ready = beat + trip.legs[0][2]
        else:
            if not trip.legs:
                person.trip = None
                _say(world, person, f"{person.name} arrives at {describe(world, trip.dest)}.")
    from . import party
    party.follow(world, content, beat)  # a party's followers stand where its leader now stands
    locations.note_met(world)


def on_road(world, content, person, zone_id: str, came_from: str, beat: int) -> None:
    """A step of the road is done and the person stands in a new zone: they may meet something (encounters.py)."""
    from .encounters import meet
    meet(world, content, person, zone_id, came_from, beat)


# --- where a person can go from here ---------------------------------------------------------------------------------

def is_open(world, content, place_id: str) -> bool:
    place = world.places.get(place_id)
    if place is None:
        return False
    lo, hi = content.places["kinds"][place.kind]["hours"]
    hour = schedule.calendar(world, content).hour
    return hour >= lo or hour < hi if lo > hi else lo <= hour < hi


def exits(world, content, person, known=None) -> dict:
    """What a controlled person can walk, ride or go to from where they stand, with the beats each costs. {} if the model is off.
    With `known` (a set of site ids, locations.known_sites) only those sites are listed; without it, every site."""
    if not locations.active(world, content):
        return {}
    out = {"places": [], "homes": [], "zones": [], "sites": []}
    here = world.sites.get(person.site)
    if here is not None:
        walk = walk_beats(world, content, here)
        for pid in here.places:
            if pid != person.place:
                p = world.places[pid]
                opening = is_open(world, content, pid)
                lo = content.places["kinds"][p.kind]["hours"][0]
                out["places"].append({"id": pid, "kind": p.kind, "name": p.name, "beats": walk, "open": opening,
                                      "opens": lo, "opens_in": None if opening else schedule.beats_until(world.cycle, content, lo)})
        for other_id in person.met or []:
            owner = world.npcs.get(other_id)
            if owner is not None and owner.home == person.site and owner.home_kind and locations.home_place_id(owner) != person.place:
                out["homes"].append({"person": owner.id, "name": owner.name, "home_kind": owner.home_kind, "beats": walk + visit_extra(content)})
    for zid in sorted(neighbours(world, person.zone)):
        spot = next((s.id for s in world.sites.values() if s.zone == zid and s.kind == SETTLEMENT), None)
        out["zones"].append({"id": zid, "terrain": world.zones[zid].terrain, "beats": step_cost(world, content, person.zone, zid), "site": spot})
    for sid in sorted(world.sites):
        site = world.sites[sid]
        if sid != person.site and (known is None or sid in known):
            legs, _ = plan(world, content, person, {"type": "site", "id": sid})
            if legs is not None:
                entry = {"id": sid, "name": site.name, "kind": site.kind, "beats": sum(leg[2] for leg in legs)}
                if site.kind == "dungeon":  # the way to the mouth: the dungeon's own id and rank, so the page can offer "enter" on arrival
                    d = world.dungeons.get(site.ref)
                    entry.update(dungeon=site.ref, rank=d.rank if d is not None else "")
                out["sites"].append(entry)
    out["sites"].sort(key=lambda s: (s["beats"], s["id"]))
    return out
