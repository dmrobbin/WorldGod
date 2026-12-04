"""Where people are (docs/LOCATION_MODEL.md, section 6): the positions pass, homes that are drawn only on a visit, and who has
met whom.

The pass runs on the action clock, twice in a tick: before people decide (so they are where the clock says) and after their
actions apply (a few actions send a person somewhere). It is a pure function of the world and the beat: no random draws, no
events, nothing saved that cannot be rebuilt. For a CPU person `region` is still the truth until G10: if something moved their
region (a caravan, the brood spreading), the pass finds that their home is in another region and settles them again, so the old
writers needed no change. A controlled person's position is theirs: the pass leaves them where they are (and puts them
somewhere the first time, if they have never been placed).

A home is not a place. A person at home has place "<site>/home:<person id>", a string made by home_place_id(). Two people share a
place exactly when they have the same string, so every same-place check works unchanged. home_view() draws the home, on a visit.
"""
from __future__ import annotations

from collections import Counter

from . import placebuild, schedule
from .placebuild import HALL, SETTLEMENT, home_kind_of, pick_home, primary_settlement, site_id, workplace_kind_of

SLEEP_DEFAULT = (22, 6)
MEET_LIMIT = 12      # a room this full is a crowd: standing in it meets only those who work there
EVENING = (18, 22)   # adventurers spend the evening at the inn
PERSON_TARGETS = ("npc_in_region", "human_in_region", "hostile_in_region", "trainer_in_region", "smith_in_region",
                  "enchanter_in_region", "commoner_in_region", "noble_in_region")


def active(world, content) -> bool:
    """The pass runs only once sites exist and the model is on."""
    return bool(world.sites) and placebuild.enabled(content)


# --- homes -----------------------------------------------------------------------------------------------------------

def home_place_id(person) -> str:
    """The place id of a person's home: where they are when they are at home. "" for someone who lives nowhere."""
    return f"{person.home}/home:{person.id}" if person.home else ""


def home_owner_id(place_id: str) -> str:
    """The person a home place id belongs to, or "" if it is not a home id."""
    return place_id.rsplit("/home:", 1)[1] if "/home:" in place_id else ""


def home_view(world, person_id: str) -> dict | None:
    """A place-shaped view of a person's home, made on the spot for a visit and never stored. None if they have none."""
    owner = world.npcs.get(person_id)
    places = getattr(world.content, "places", None) or {}
    kind = (places.get("homes") or {}).get("kinds", {}).get(getattr(owner, "home_kind", ""))
    if owner is None or not owner.home or kind is None:
        return None
    who = "A hidden presence" if owner.hidden else owner.name
    return {"id": home_place_id(owner), "site": owner.home, "kind": "home", "home_kind": owner.home_kind, "label": kind["label"],
            "description": kind["description"], "name": f"{who}'s {kind['label'].lower()}",
            "owner": {"id": owner.id, "name": who}, "open": True}


# --- standing somewhere ----------------------------------------------------------------------------------------------

def invalidate(world) -> None:
    world.place_index = None


def place_index(world) -> dict:
    """{place id (a home id too): the ids of the people there, sorted}. Derived from where people stand, rebuilt when asked
    after anyone has moved, and never saved."""
    if world.place_index is None:
        index: dict[str, list] = {}
        for pid in sorted(world.npcs):
            place = world.npcs[pid].place
            if place:
                index.setdefault(place, []).append(pid)
        world.place_index = index
    return world.place_index


def people_at(world, place_id: str) -> list:
    return list(place_index(world).get(place_id, []))


def set_zone(world, person, zone_id: str) -> None:
    """The one writer of a controlled person's zone: it moves their region with it and puts them in open country."""
    person.zone = zone_id
    person.region = world.zones[zone_id].region
    person.site = person.place = ""
    invalidate(world)


def put(world, person, site: str, place: str) -> None:
    """Stand a person in a place of a site (or, with no site, in open country on that zone). Region follows the zone."""
    s = world.sites[site]
    person.zone, person.site, person.place = s.zone, site, place
    person.region = world.zones[s.zone].region
    invalidate(world)


def seat_zone(world, region_id: str) -> str:
    return placebuild._seat_zone(world, region_id)


def first_place(world, site, kind: str) -> str:
    return next((p for p in site.places if world.places[p].kind == kind), "")


def arrive(world, content, person, held: bool = False) -> None:
    """Put a controlled person somewhere the first time: the arrival kind of place (the square) in their region's chief
    settlement, or the first inn if they are held, or open country if the region has no settlement."""
    if not active(world, content):
        return
    home = primary_settlement(world, person.region)
    if home is None:
        set_zone(world, person, seat_zone(world, person.region))
        return
    site = world.sites[site_id(SETTLEMENT, home.id)]
    wanted = "inn" if held else (content.config.get("location") or {}).get("arrival", "square")
    place = first_place(world, site, wanted) or first_place(world, site, "square") or site.places[0]
    put(world, person, site.id, place)
    note_met(world)


def note_met(world) -> None:
    """A controlled person has met everyone they stand with, unless the place is a crowd (more than MEET_LIMIT people), when they
    meet only those who work there. Ids are added in the order met (sorted within one moment). They have also now stood in the
    site they are in."""
    index = place_index(world)
    for person in sorted((n for n in world.npcs.values() if n.controlled_by and n.place), key=lambda n: n.id):
        if person.site:
            if person.known_sites is None:
                person.known_sites = []
            if person.site not in person.known_sites:
                person.known_sites.append(person.site)
        mates = index.get(person.place, [])
        for other_id in mates:
            other = world.npcs[other_id]
            if len(mates) > MEET_LIMIT and other.workplace != person.place:
                continue  # in a crowd you only get to know the people whose place it is, not everyone in the square
            if other_id != person.id and not other.hidden and "wild" not in other.tags:
                if person.met is None:
                    person.met = []
                if other_id not in person.met:
                    person.met.append(other_id)


# --- the pass --------------------------------------------------------------------------------------------------------

class _Pass:
    """What one run of the pass looks up again and again, worked out once."""

    def __init__(self, world, content):
        self.world, self.content = world, content
        cfg = content.config.get("location") or {}
        self.hour = schedule.calendar(world, content).hour
        lo, hi = cfg.get("sleep", SLEEP_DEFAULT)
        self.sleeping = self.hour >= lo or self.hour < hi if lo > hi else lo <= self.hour < hi
        self.kinds = content.places["kinds"]
        self.plans, self.weights = content.places["plans"], content.places["weights"]
        self.settlements: dict[str, list] = {}
        for sid in sorted(world.sites):
            s = world.sites[sid]
            if s.kind == SETTLEMENT and s.zone in world.zones:
                self.settlements.setdefault(world.zones[s.zone].region, []).append(s)
        self.governs = placebuild.governors(world)
        self.load = Counter(n.workplace for n in world.npcs.values() if n.workplace)
        self._kind: dict = {}
        self._home: dict = {}
        self._first: dict = {}

    def workplace_kind(self, person) -> str:
        key = (person.cls, person.archetype, person.faction, tuple(person.tags))
        if key not in self._kind:
            self._kind[key] = workplace_kind_of(person, self.content)
        return self._kind[key]

    def home_kind(self, person) -> str:
        key = (person.cls, person.base_wealth)
        if key not in self._home:
            self._home[key] = home_kind_of(person, self.content)
        return self._home[key]

    def first(self, site, kind: str) -> str:
        key = (site.id, kind)
        if key not in self._first:
            self._first[key] = first_place(self.world, site, kind)
        return self._first[key]

    def on_shift(self, kind: str) -> bool:
        spec = self.kinds[kind]
        lo, hi = spec.get("shift") or spec["hours"]
        return self.hour >= lo or self.hour < hi if lo > hi else lo <= self.hour < hi


def _stand(world, person, site, place: str) -> None:
    person.zone, person.site, person.place = site.zone, site.id, place


def _open_country(world, person, zone_id: str) -> None:
    person.zone, person.site, person.place = zone_id, "", ""


def _schedule(ctx: _Pass, person) -> None:
    """Where a CPU person is at this hour: at work on shift, at home asleep, at the inn in the evening if they are an adventurer,
    otherwise in the square. People who live nowhere stand at the chief settlement's gate, or in open country."""
    from .rules import is_human  # rules imports this module for the same-place rule, so it is imported here, not at the top
    world = ctx.world
    options = ctx.settlements.get(person.region)
    if not options:  # a region with no settlement: open country at its seat zone
        person.home = person.home_kind = person.workplace = ""
        _open_country(world, person, seat_zone(world, person.region))
        return
    if not is_human(world, person):  # the brood and raiders: at the gate of the chief settlement
        person.home = person.home_kind = person.workplace = ""
        site = world.sites[site_id(SETTLEMENT, primary_settlement(world, person.region).id)]
        _stand(world, person, site, ctx.first(site, "gate") or site.places[0])
        return
    home = world.sites.get(person.home)
    if home is None or home.kind != SETTLEMENT or world.zones[home.zone].region != person.region:
        chosen = pick_home(world, ctx.content, person, ctx.workplace_kind(person), options, world.sites, ctx.plans, ctx.weights,
                           ctx.governs)  # a newcomer, or someone whose region changed: a home in the region they are in
        person.home, home = chosen.id, chosen
        person.workplace = ""
    person.home_kind = ctx.home_kind(person)
    kind = "" if person.controlled_by else (HALL if ctx.governs.get(person.id) == person.home else ctx.workplace_kind(person))
    current = world.places.get(person.workplace)
    if not (current and kind and current.kind == kind and current.site == person.home):
        if current:
            ctx.load[current.id] -= 1
        mine = [p for p in home.places if world.places[p].kind == kind] if kind else []
        person.workplace = min(mine, key=lambda p: (ctx.load[p], p)) if mine else ""
        if person.workplace:
            ctx.load[person.workplace] += 1
    work = world.places.get(person.workplace)
    if work and ctx.on_shift(work.kind):
        _stand(world, person, home, work.id)
    elif ctx.sleeping:
        _stand(world, person, home, home_place_id(person))
    elif "adventurer" in person.tags and EVENING[0] <= ctx.hour < EVENING[1]:
        _stand(world, person, home, ctx.first(home, "inn") or ctx.first(home, "square") or home.places[0])
    else:
        _stand(world, person, home, ctx.first(home, "square") or ctx.first(home, "inn") or home.places[0])


def _venue(ctx: _Pass, person, action: dict, target_id) -> None:
    """After an action: some actions send a person to the kind of place they are done at, or to their target. Only a person with
    nothing else to do: on shift they stay at work, and asleep they stay at home (the order of 6.1)."""
    world = ctx.world
    work = world.places.get(person.workplace)
    if ctx.sleeping or (work and ctx.on_shift(work.kind)):
        return
    venue = action.get("venue") or ("target" if action.get("target") in PERSON_TARGETS else "")
    if not venue:
        return
    if venue == "away":
        _open_country(world, person, person.zone)
        return
    if venue == "target":
        target = world.npcs.get(target_id)
        if target is None or not target.zone or target.zone not in world.zones or world.zones[target.zone].region != person.region:
            return
        if target.site and "/home:" not in target.place:
            _stand(world, person, world.sites[target.site], target.place)
        elif target.site:  # not into someone's home: they wait at the door
            site = world.sites[target.site]
            _stand(world, person, site, ctx.first(site, "square") or site.places[0])
        else:
            _open_country(world, person, target.zone)
        return
    site = world.sites.get(person.site) or world.sites.get(person.home)
    if site is None:
        return
    if venue == "work":
        if person.workplace in world.places:
            _stand(world, person, site, person.workplace)
        return
    place = ctx.first(site, venue)
    if place:
        _stand(world, person, site, place)


def settle(world, content, acted: dict | None = None) -> None:
    """Run the positions pass. With `acted` ({person id: (action id, target id)}) it is the second pass of a tick and moves only
    those who acted; without it, it is the first, and sets every CPU person's position from the clock. Nothing is drawn at random
    and nothing is reported."""
    if not active(world, content):
        return
    ctx = _Pass(world, content)
    if acted is None:
        for person in sorted(world.npcs.values(), key=lambda n: n.id):
            if "wild" in person.tags or person.trip is not None:
                continue
            if person.controlled_by:
                if not person.zone:  # never placed (a migrated save): held people to the inn, the rest to the arrival place
                    arrive(world, content, person, held=person.held)
                continue
            _schedule(ctx, person)
    else:
        for person in sorted(world.npcs.values(), key=lambda n: n.id):  # anyone the actions just made (a hatchling) is placed now
            if not person.zone and not person.controlled_by and "wild" not in person.tags:
                _schedule(ctx, person)
        for pid in sorted(acted):
            person = world.npcs.get(pid)
            if person is None or person.controlled_by or "wild" in person.tags or person.trip is not None:
                continue
            if not person.zone or world.zones[person.zone].region != person.region:
                _schedule(ctx, person)  # the action moved their region (a caravan): settle them again where they are now
            else:
                action_id, target_id = acted[pid]
                _venue(ctx, person, content.actions[action_id], target_id)
    invalidate(world)
    note_met(world)


# --- the same-place rule (docs/LOCATION_MODEL.md, section 8) ---------------------------------------------------------

SCOPES = ("region", "zone", "site", "place")


def scope_for(world, actor, kind: str) -> str:
    """How close two people must be for a target kind (or "venue"): region, zone, site or place. Players and CPUs have their own
    lists in config location.rules; a kind not listed is "region", which is the rule the game had before the model."""
    rules = (world.settings.get("location") or {}).get("rules") or {}
    return (rules.get("player" if getattr(actor, "controlled_by", "") else "cpu") or {}).get(kind, "region")


def in_scope(world, actor, other, scope: str) -> bool:
    """Whether `other` is as close to `actor` as the scope asks."""
    if scope == "region":
        return other.region == actor.region
    if scope == "zone":
        return bool(actor.zone) and other.zone == actor.zone
    if scope == "site":
        return bool(actor.site) and other.site == actor.site
    return bool(actor.place) and other.place == actor.place


def here_ok(world, actor, other, kind: str) -> bool:
    """Whether a person is where `actor` can deal with them, for a target kind. With the kind's scope at "region" this is exactly
    the old test, `other.region == actor.region`."""
    scope = scope_for(world, actor, kind)
    return other.region == actor.region if scope == "region" else in_scope(world, actor, other, scope)


def where_to_find(world, content, kind: str) -> str:
    """Where a kind of provider is to be found, for a menu that has none here: "find one at the Smithy, open 08:00 to 18:00"."""
    places = getattr(content, "places", None) or {}
    out = []
    for sid, spec in (places.get("services") or {}).items():
        if spec.get("provider_kind") != kind:
            continue
        for pkind, pspec in places["kinds"].items():
            if sid in (pspec.get("services") or []):
                lo, hi = pspec.get("shift") or pspec["hours"]
                out.append(f"the {pspec['label'].lower()}, open {lo:02d}:00 to {hi % 24:02d}:00" if (lo, hi) != (0, 24) else f"the {pspec['label'].lower()}")
    return "none here: " + (f"find one at {' or '.join(sorted(set(out)))}" if out else "go to where they work")


def known_sites(world, person) -> set:
    """The sites a controlled person knows of, which the page offers as places to go: those they have stood in, the homes of
    people they have met, the settlements of the region they are in, and the open dungeons rumour has reached that region. The
    knowledge model (W3) replaces this; the page only ever shows what this returns."""
    known = set(person.known_sites or [])
    for other_id in person.met or []:
        other = world.npcs.get(other_id)
        if other is not None and other.home:
            known.add(other.home)
    for sid, site in world.sites.items():
        if site.kind == "settlement" and site.zone in world.zones and world.zones[site.zone].region == person.region:
            known.add(sid)
        elif site.kind == "dungeon":
            dungeon = world.dungeons.get(site.ref)
            if dungeon is not None and dungeon.status == "open" and person.region in dungeon.known:
                known.add(sid)
    return known
