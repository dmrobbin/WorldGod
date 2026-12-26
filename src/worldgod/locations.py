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
HOME_MARK = "/home:"
BENCH_KINDS = ("smith_in_region", "enchanter_in_region", "healer_in_region")  # services done at a bench: the provider must be at work, and the work place open
PERSON_TARGETS = ("npc_in_region", "human_in_region", "hostile_in_region", "smith_in_region",
                  "enchanter_in_region", "healer_in_region", "commoner_in_region", "noble_in_region")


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

def _below(person) -> bool:
    """A player's monster in the Depths (depths.py) stands in no place of the world: nobody sees it, finds it or meets it."""
    state = getattr(person, "depths", None)
    return (bool(state) and not state.get("emerged")) or bool((getattr(person, "halls", None) or {}).get("run"))   # (an adventurer in the Proving Halls stands nowhere either: halls.py)


def invalidate(world) -> None:
    world.place_index = None


def place_index(world) -> dict:
    """{place id (a home id too): the ids of the people there, sorted}. Derived from where people stand, rebuilt when asked
    after anyone has moved, and never saved."""
    if world.place_index is None:
        index: dict[str, list] = {}
        for pid in sorted(world.npcs):
            place = world.npcs[pid].place
            if place and not world.npcs[pid].away and not _below(world.npcs[pid]):  # a party inside a dungeon is not standing anywhere in the world (instance.py), nor is a monster in the Depths (depths.py)
                index.setdefault(place, []).append(pid)
        world.place_index = index
        world.site_index = None  # the site index is rebuilt whenever the place index is
    return world.place_index


def site_index(world) -> dict:
    """{site id: the ids of the people of the site, sorted}: those standing there and those who live there (`site_of`). Derived like the
    place index (it is dropped when that is, and never saved), so a lookup by site is a dictionary read, not a scan of everyone."""
    place_index(world)  # settles whether anyone has moved since the last build
    if world.site_index is None:
        index: dict[str, list] = {}
        for pid in sorted(world.npcs):
            person = world.npcs[pid]
            if site_of(person) and not person.away and not _below(person):
                index.setdefault(site_of(person), []).append(pid)
        world.site_index = index
    return world.site_index


def people_on_site(world, site_id: str) -> list:
    return list(site_index(world).get(site_id, []))


def people_at(world, place_id: str) -> list:
    return list(place_index(world).get(place_id, []))


def set_zone(world, person, zone_id: str) -> None:
    """The one writer of a controlled person's zone: it moves their region with it and puts them in open country."""
    person.zone = zone_id
    person.region = world.zones[zone_id].region
    person.site = person.place = ""
    invalidate(world)
    if person.controlled_by:
        from . import lore, offers
        lore.visit(world, person)
        offers.lapse(person)  # a hunt's offer or a put-off sign-on belongs to the place it was made in


def put(world, person, site: str, place: str) -> None:
    """Stand a person in a place of a site (or, with no site, in open country on that zone). Region follows the zone."""
    s = world.sites[site]
    person.zone, person.site, person.place = s.zone, site, place
    person.region = world.zones[s.zone].region
    invalidate(world)
    if person.controlled_by:
        from . import lore, offers
        lore.visit(world, person)
        offers.lapse(person)  # a hunt's offer or a put-off sign-on belongs to the place it was made in


def seat_zone(world, region_id: str) -> str:
    return placebuild._seat_zone(world, region_id)


def first_place(world, site, kind: str) -> str:
    return next((p for p in site.places if world.places[p].kind == kind), "")


def arrive(world, content, person, held: bool = False) -> None:
    """Put a controlled person somewhere the first time: the arrival kind of place (the square) in their region's chief
    settlement, or the first inn if they are held, or open country if the region has no settlement."""
    if not active(world, content):
        return
    if not person.home_region:
        person.home_region = person.region  # the country they begin in: its settlements are the ones they know from the start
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
    for person in sorted((n for n in world.npcs.values() if n.controlled_by and n.place and not _below(n)), key=lambda n: n.id):   # a monster below meets no one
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
                if person.seen is None:  # where they last stood with them: the people book (people.py); never read by the simulation
                    person.seen = {}
                person.seen[other_id] = {"site": person.site, "place": person.place, "beat": world.cycle}


def staff_arrival(world, content, place_id: str, provides=None):
    """(person, beat) for the next of this place's own staff to turn up, or None. A CPU worker is put at their workplace by the positions pass,
    which runs on the action tick, so they arrive on the first tick that falls inside the shift (a shop that opens at 08:00 has its smith
    at 08:24 when the tick is every 12 beats: the hours are not the minute they arrive). Only people who are not here now, are not away on a
    trip, and have a workplace here count; `provides` (a function of a person) picks the ones that offer the service asked about, if any
    do. Looks a day ahead. A read: nothing is changed."""
    place = world.places.get(place_id)
    if place is None:
        return None
    spec = content.places["kinds"][place.kind]
    lo, hi = spec.get("shift") or spec["hours"]
    staff = sorted((n for n in world.npcs.values() if n.workplace == place_id and n.place != place_id and n.trip is None
                    and not n.controlled_by and "wild" not in n.tags and not n.hidden and n.asleep_until < 0), key=lambda n: n.id)
    if provides is not None and any(provides(n) for n in staff):
        staff = [n for n in staff if provides(n)]
    if not staff:
        return None
    every = content.config["time"]["clocks"]["action_every"]
    beat = (world.cycle // every + 1) * every
    for tick in range(beat, world.cycle + schedule.day_beats(content) + 1, every):
        hour = schedule.calendar_at(tick, content).hour
        if hour >= lo or hour < hi if lo > hi else lo <= hour < hi:
            return staff[0], tick
    return None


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


def _far_stand(ctx: _Pass, person) -> None:
    """A far person (tier 2) is not worked out by the clock: they keep the place they were last given, except that nobody far is behind their
    own door or asleep in bed, so the same-place rule does not hold a far smith or a far target out of reach for ever on the strength of the
    hour they were last looked at. At work if they have a workplace, else in the square of the site they belong to. When they come near
    again the ordinary pass places them where the clock says."""
    if not person.place or HOME_MARK in person.place:
        work = ctx.world.places.get(person.workplace)
        site = ctx.world.sites.get(person.home)
        if work is not None and work.site == person.home:
            _stand(ctx.world, person, site, work.id)
        elif site is not None:
            _stand(ctx.world, person, site, ctx.first(site, "square") or ctx.first(site, "inn") or site.places[0])


def _venue_kinds(content, venue: str) -> list[str]:
    """The kinds of place an action's venue can mean: the kind itself, or for "desk" the kinds that keep the guild desk, best first (reclass.py)."""
    if venue == "desk":
        from .reclass import desk_kinds
        return desk_kinds(content)
    return [venue]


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
    place = next((p for p in (ctx.first(site, k) for k in _venue_kinds(world.content, venue)) if p), "")
    if place:
        _stand(world, person, site, place)


def settle(world, content, acted: dict | None = None) -> None:
    """Run the positions pass. With `acted` ({person id: (action id, target id)}) it is the second pass of a tick and moves only
    those who acted; without it, it is the first, and sets every CPU person's position from the clock. Nothing is drawn at random
    and nothing is reported."""
    if not active(world, content):
        return
    ctx = _Pass(world, content)
    from . import lod, party
    tiers = lod.active(world)
    following = party.followers(world)  # a party's followers stay where their leader is (party.follow), whatever the clock says
    if acted is None:
        for person in sorted(world.npcs.values(), key=lambda n: n.id):
            if "wild" in person.tags or person.trip is not None or person.id in following or person.away:  # (a party inside a dungeon stays where it went in)
                continue
            if person.controlled_by:
                if not person.zone:  # never placed (a migrated save): held people to the inn, the rest to the arrival place
                    arrive(world, content, person, held=person.held)
                continue
            if tiers and person.zone and world.zones[person.zone].region == person.region and lod.tier_of(world, person) == 2:
                _far_stand(ctx, person)  # a far person is not placed by the clock (docs/CPUS_G10.md, 4.3); one whose region changed is (a spreading brood)
            else:
                _schedule(ctx, person)
    else:
        for person in sorted(world.npcs.values(), key=lambda n: n.id):  # anyone the actions just made (a hatchling) is placed now
            if not person.zone and not person.controlled_by and "wild" not in person.tags and not person.away:
                _schedule(ctx, person)
        for pid in sorted(acted):
            person = world.npcs.get(pid)
            if person is None or person.controlled_by or "wild" in person.tags or person.trip is not None or pid in following or person.away:
                continue
            if not person.zone or world.zones[person.zone].region != person.region:
                _schedule(ctx, person)  # the action moved their region (a caravan, a spreading brood): settle them again where they are now, far or near
            elif tiers and lod.tier_of(world, person) == 2:
                continue  # a far person acts without going anywhere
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
    if not hasattr(actor, "site"):  # the older Player record (the scripted age's two players) stands nowhere: it keeps the region's rule
        return "region"
    rules = (world.settings.get("location") or {}).get("rules") or {}
    return (rules.get("player" if getattr(actor, "controlled_by", "") else "cpu") or {}).get(kind, "region")


def site_of(person) -> str:
    """The site a person belongs to for the same-site rule: the one they stand in, else the one they live in. The two are the same for
    nearly everyone (the pass puts a CPU person in their home's site), so a person who is not placed (the far tier, 4.3 of docs/CPUS_G10.md)
    is still found where they live. "" for someone in open country with no home."""
    return person.site or person.home


def reachable(world, other, kind: str) -> bool:
    """Whether a CPU can deal with `other` where they stand now (G10, 2.1): not behind their own door, and for a service that is done at
    a bench (the smith, the enchanter, the healer) at their workplace with the place open: the rule a player's commission already
    follows (work.py), so an off-shift smith cannot be commissioned by anyone."""
    place = other.place
    if place and HOME_MARK in place:
        return False
    if kind in BENCH_KINDS:
        from . import travel
        return bool(other.workplace) and place == other.workplace and travel.is_open(world, world.content, other.workplace)
    return True


def in_scope(world, actor, other, scope: str) -> bool:
    """Whether `other` is as close to `actor` as the scope asks. For a CPU the site is the site they belong to (`site_of`), and in a
    land with no settlement (open country, no home) the same zone."""
    if scope == "region":
        return other.region == actor.region
    if scope == "zone":
        return bool(actor.zone) and other.zone == actor.zone
    if scope == "site":
        if getattr(actor, "controlled_by", ""):
            return bool(actor.site) and other.site == actor.site
        mine = site_of(actor)
        if mine:
            return site_of(other) == mine
        return bool(actor.zone) and other.zone == actor.zone and not site_of(other)
    return bool(actor.place) and other.place == actor.place


def here_ok(world, actor, other, kind: str) -> bool:
    """Whether a person is where `actor` can deal with them, for a target kind. With the kind's scope at "region" this is exactly
    the old test, `other.region == actor.region`. A CPU at scope "site" must also be able to reach them (`reachable`)."""
    scope = scope_for(world, actor, kind)
    if scope == "region":
        return other.region == actor.region
    if not in_scope(world, actor, other, scope):
        return False
    return reachable(world, other, kind) if scope == "site" and not getattr(actor, "controlled_by", "") else True


def temple_in_site(world, actor, temple) -> bool:
    """Whether a shrine stands in the site the actor belongs to (a CPU's scope "site" for `rival_temple`)."""
    place = world.places.get(temple.place)
    return place is not None and bool(site_of(actor)) and place.site == site_of(actor)


def go_before(world, actor, action: dict, target_id) -> None:
    """G10's "go, then do" (docs/CPUS_G10.md, 2.1): a CPU whose rule for this action is the site stands at the target's place, or at
    the kind of place the action is done at, before the action applies. The move is instant. It is not made by someone asleep at home,
    by a player's character, or when the other person is not in the actor's site; being on shift does not stop it (D2). Nothing is
    drawn at random."""
    if getattr(actor, "controlled_by", "") or not actor.zone or HOME_MARK in actor.place:
        return
    from . import lod
    if lod.is_far(world, actor):
        return  # a far person does not go anywhere first
    kind = action.get("target")
    if kind == "rival_temple" and scope_for(world, actor, kind) == "site":
        temple = world.temples.get(target_id)
        if temple is not None and temple_in_site(world, actor, temple):
            put_here(world, actor, world.places[temple.place].site, temple.place)
        return
    if kind in PERSON_TARGETS and scope_for(world, actor, kind) == "site":
        target = world.npcs.get(target_id)
        if target is not None and target.site and target.place and site_of(target) == site_of(actor) and HOME_MARK not in target.place:
            put_here(world, actor, target.site, target.place)
        return
    venue = action.get("venue")
    if not venue or venue in ("away", "target") or scope_for(world, actor, "venue") != "site":
        return
    site = world.sites.get(site_of(actor))
    if site is None:
        return
    place = (actor.workplace if venue == "work" and actor.workplace in world.places
             else next((p for p in (first_place(world, site, k) for k in _venue_kinds(world.content, venue)) if p), "") if venue != "work" else "")
    if place:
        put_here(world, actor, site.id, place)


def put_here(world, person, site: str, place: str) -> None:
    """Stand a CPU person at a place of a site, at once. (`put` is the player's: it also records visits.)"""
    s = world.sites[site]
    if person.site == site and person.place == place:
        return
    person.zone, person.site, person.place = s.zone, site, place
    invalidate(world)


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
    """The sites a controlled person knows of, which the page offers as places to go: those they have stood in or been told of
    (person.known_sites), the homes of people they have met, the settlements of the country they began in, and the open dungeons rumour has
    reached the country they are in. A settlement of any other country is known by going there or being told (lore.py). The page only ever
    shows what this returns."""
    known = set(person.known_sites or [])
    for other_id in person.met or []:
        other = world.npcs.get(other_id)
        if other is not None and other.home:
            known.add(other.home)
    home = person.home_region or person.region  # (a character from before home regions began reads as at home where they stand)
    for sid, site in world.sites.items():
        if site.kind == "settlement" and site.zone in world.zones and world.zones[site.zone].region == home:
            known.add(sid)
        elif site.kind == "dungeon":
            dungeon = world.dungeons.get(site.ref)
            if dungeon is not None and dungeon.status == "open" and person.region in dungeon.known:
                known.add(sid)
    return known


# --- the names of zones ------------------------------------------------------------------------------------------------

TERRAIN_WORDS = {"plains": "Plains", "forest": "Forest", "hills": "Hills", "mountains": "Mountains", "marsh": "Marsh", "river": "River lands"}


def direction(frm, to) -> str:
    """The compass word from one zone to another, by the larger of the two differences (north is up the map: smaller y)."""
    dx, dy = to.x - frm.x, to.y - frm.y
    if abs(dx) >= abs(dy):
        return "east" if dx > 0 else "west"
    return "south" if dy > 0 else "north"


def _base_zone_name(world, zone_id: str):
    """(name, feature) for a zone before names are made unique: the settlement, the named land (and which feature it is), or terrain and bearing."""
    zone = world.zones[zone_id]
    for site_id in sorted(world.sites):
        site = world.sites[site_id]
        if site.kind == SETTLEMENT and site.zone == zone_id:
            return site.name, None
    land = sorted((f for f in world.features.values() if zone_id in f.zones or zone_id in f.course), key=lambda f: (f.kind == "river", f.id))
    if land:
        return land[0].title, land[0]
    terrain = TERRAIN_WORDS.get(zone.terrain, zone.terrain.capitalize())
    near = [(abs(world.zones[s.zone].x - zone.x) + abs(world.zones[s.zone].y - zone.y), s.id, s) for s in world.sites.values()
            if s.kind == SETTLEMENT and s.zone in world.zones]
    if not near:
        return f"Open {terrain.lower()}", None
    _, _, site = min(near)
    return f"{terrain} {direction(world.zones[site.zone], zone)} of {site.name}", None


def _qualify(world, names: dict, features: dict) -> dict:
    """Make the names unique, so no two zones in the world read the same. Zones that share a name are told apart in steps, each step used only
    on a group still alike. Along a river (its course runs from the north end): Upper / Middle / Lower for up to three zones, else the reach
    ("Axis River, reach 7"). Over a wider piece of land: the side of it they lie on (North, South, East, West, Central), then the settlement
    they are nearest ("Fothys Forest near Ashford"). Bare terrain ("Plains west of Capital"): the nearest keeps the name, the others become
    "Farther" and "Far" ones, then a number. A number is the last resort for any name still taken."""
    out = dict(names)
    sites = [s for s in world.sites.values() if s.kind == SETTLEMENT and s.zone in world.zones]

    def reach(zid):
        z = world.zones[zid]
        return min((abs(world.zones[s.zone].x - z.x) + abs(world.zones[s.zone].y - z.y), s.id) for s in sites) if sites else (0, "")

    def with_word(word, name):
        return f"{word} {name[4:] if name.startswith('The ') else name}"

    def along(zids, feature):
        course = [world.zones[z] for z in feature.course]
        def where(zid):
            if zid in feature.course:
                return feature.course.index(zid)
            z = world.zones[zid]
            return min(range(len(course)), key=lambda k: (abs(course[k].x - z.x) + abs(course[k].y - z.y), k))
        order = sorted(zids, key=lambda z: (where(z), z))
        if len(order) <= 3:
            words = ["Upper", "Lower"] if len(order) == 2 else ["Upper", "Middle", "Lower"]
            return {zid: with_word(word, out[zid]) for zid, word in zip(order, words)}
        return {zid: f"{out[zid]}, {'reach' if zid in feature.course else 'off reach'} {where(zid) + 1}" for zid in order}  # a joined zone lies beside the course

    def side(zids, feature):
        cx = sum(world.zones[z].x for z in zids) / len(zids)
        cy = sum(world.zones[z].y for z in zids) / len(zids)
        result = {}
        for zid in zids:
            dx, dy = world.zones[zid].x - cx, world.zones[zid].y - cy
            word = "Central" if abs(dx) < 0.5 and abs(dy) < 0.5 else ("East" if dx > 0 else "West") if abs(dx) >= abs(dy) else ("South" if dy > 0 else "North")
            result[zid] = with_word(word, out[zid])
        return result

    def near(zids, feature):
        by_site = {s.id: s for s in sites}
        return {zid: f"{out[zid]} near {by_site[reach(zid)[1]].name}" for zid in zids} if sites else {}

    def rank(zids, feature):
        result = {}
        for k, zid in enumerate(sorted(zids, key=lambda z: (reach(z)[0], z))):
            if k == 0:
                result[zid] = out[zid]
            elif feature is None and k <= 2:
                result[zid] = f"{('Farther', 'Far')[k - 1]} {out[zid][0].lower()}{out[zid][1:]}"
            else:
                result[zid] = f"{out[zid]} ({k + 1})"
        return result

    steps = {True: (along, rank), False: (side, near, rank)}  # a feature with a course, and one without; a bare zone goes straight to rank
    used: dict = {}
    for _ in range(4):
        groups: dict = {}
        for zid, name in out.items():
            groups.setdefault(name, []).append(zid)
        dup = [sorted(z) for z in groups.values() if len(z) > 1]
        if not dup:
            break
        for zids in sorted(dup):
            feature = features.get(zids[0])
            chain = steps[bool(feature.course)] if feature is not None else (rank,)
            stage = used.get(zids[0], 0)
            for zid, name in chain[min(stage, len(chain) - 1)](zids, feature).items():
                out[zid] = name
                used[zid] = stage + 1
    taken: dict = {}
    for zid in sorted(out):  # a last guard: a number for any name still taken
        taken.setdefault(out[zid], []).append(zid)
    for name, zids in taken.items():
        for k, zid in enumerate(zids[1:], 2):
            out[zid] = f"{name} ({k})"
    return out


def zone_names(world) -> dict:
    """{zone id: the name a player calls it}, every one different. A settlement's zone is the settlement's name; a zone that is part of a
    named piece of land is that land ("Derkum Hills", "Axis River"), with Upper / Lower or a compass word where the land covers several zones;
    any other is its terrain and where it lies from the nearest settlement ("Forest east of Ashford"). Worked out from the map each time and
    never stored, so it cannot drift from the world. Zones nobody can name read "Open <terrain>"."""
    names, features = {}, {}
    for zid in world.zones:
        names[zid], features[zid] = _base_zone_name(world, zid)
    return _qualify(world, names, features)


def zone_name(world, zone_id: str) -> str:
    """One zone's name from zone_names (the whole map is named together so that no two names are the same)."""
    return zone_names(world).get(zone_id, zone_id)
