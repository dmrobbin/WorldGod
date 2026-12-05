"""Sites that come and go while the world runs (docs/LOCATION_MODEL.md, 6.4): a dungeon the god makes and a dungeon that ends, a
settlement that is destroyed, a temple that is built or torn down. world.sites and world.places are made at build (placebuild.py);
these keep them true afterwards. Every function does nothing in a world with no sites, so a world with the model off is untouched.

Ids are never renumbered or reused: a new place takes the next number of its kind in its site. Names come from a stream keyed by the
place, so adding one place does not change the names of the others. Nobody is ever left standing in a site or place that is gone:
they are put in open country on the same zone, and the next positions pass settles them.
"""
from __future__ import annotations

import random
import string

from . import placebuild
from .features import ranked_features
from .model import Place, Site
from .placebuild import DUNGEON, LANDMARK, SETTLEMENT, _draw_name, _key, place_id, site_id


def _active(world) -> bool:
    return bool(world.sites) and bool(getattr(world.content, "places", None))


def _reach(world) -> int:
    return ((world.content.places.get("features") or {}).get("reach", placebuild.REACH_DEFAULT))


def _feature_for(world, zone_id: str) -> str:
    """A feature in reach of a zone that no site has taken yet, else the nearest. A new site never changes an old site's feature."""
    if not world.features:
        return ""
    ranked = ranked_features(world, zone_id, _reach(world))
    taken = {s.feature for s in world.sites.values()}
    return next((f for f in ranked if f not in taken), ranked[0] if ranked else "")


def _add_place(world, site: Site, kind: str) -> Place:
    """The next place of a kind in a site: numbered after the highest number the site has had, named from its own stream."""
    spec = world.content.places["kinds"][kind]
    used = [int(p.rsplit("-", 1)[1]) for p in world.places if p.startswith(f"{site.id}/{kind}-")]
    pid = place_id(site.id, kind, max(used, default=0) + 1)
    rng = random.Random(f"{world.seed}:places:{pid}")
    feature = world.features[site.feature].name if site.feature else ""
    taken = {_key(world.places[p].name) for p in site.places}
    place = Place(id=pid, site=site.id, kind=kind, name=_draw_name(rng, spec, feature, taken, spec["label"]))
    world.places[pid] = place
    site.places.append(pid)
    return place


def _empty(world, site: Site) -> None:
    """Take everyone out of a site that is going: into open country on its zone. Their work there and any home site go too."""
    gone = set(site.places)
    for person in world.npcs.values():
        if person.site == site.id:
            person.site = person.place = ""
        if person.workplace in gone:
            person.workplace = ""
        if site.kind == SETTLEMENT and person.home == site.id:
            person.home = person.home_kind = person.workplace = ""  # re-homed in the region by the next pass
    world.place_index = None


def _remove(world, site: Site) -> None:
    for pid in site.places:
        world.places.pop(pid, None)
    world.sites.pop(site.id, None)


# --- dungeons --------------------------------------------------------------------------------------------------------

def open_dungeon_site(world, dungeon) -> None:
    """A dungeon has been made: it is a site on its zone with its one place, the mouth."""
    if not _active(world) or not dungeon.zone or site_id(DUNGEON, dungeon.id) in world.sites:
        return
    themes = (world.content.dungeons or {}).get("themes", {})
    label = themes.get(dungeon.theme, {}).get("label", dungeon.id)
    site = Site(id=site_id(DUNGEON, dungeon.id), kind=DUNGEON, name=string.capwords(label),  # a place's name is a name: "Sunken Crypt"
                zone=dungeon.zone, ref=dungeon.id, feature=_feature_for(world, dungeon.zone))
    world.sites[site.id] = site
    for kind, count in world.content.places["plans"].get("dungeon", {}).items():
        for _ in range(count):
            _add_place(world, site, kind)
    world.place_index = None


def close_dungeon_site(world, dungeon) -> None:
    """A dungeon has ended (cleared, collapsed or run out of time): its site goes, and anyone standing at it is in open country."""
    site = world.sites.get(site_id(DUNGEON, dungeon.id))
    if site is None:
        return
    _empty(world, site)
    _remove(world, site)


# --- settlements -----------------------------------------------------------------------------------------------------

def close_settlement_site(world, settlement) -> None:
    """A settlement has been destroyed: its site and every place in it go. Its people are put in open country and lose their home
    and work there; the next pass gives them a home in the region (or leaves them in open country if it has no settlement)."""
    site = world.sites.get(site_id(SETTLEMENT, settlement.id))
    if site is None:
        return
    gone = set(site.places)
    _empty(world, site)
    _remove(world, site)
    for guild in world.guilds.values():
        if guild.place in gone:
            guild.place = ""
    for temple in world.temples.values():
        if temple.place in gone:
            temple.place = ""


# --- temples ---------------------------------------------------------------------------------------------------------

def add_temple_place(world, temple) -> None:
    """A temple has been built: it gets a temple place in its region's chief settlement, or, in a region with no settlement, a site
    of its own with a shrine."""
    if not _active(world) or temple.place in world.places:
        return
    chief = placebuild.primary_settlement(world, temple.region)
    if chief is not None:
        site = world.sites[site_id(SETTLEMENT, chief.id)]
        held = {x.place for x in world.temples.values() if x is not temple}
        free = [p for p in site.places if world.places[p].kind == "temple" and p not in held]
        temple.place = free[0] if free else _add_place(world, site, "temple").id  # a temple place with no temple of its own first
    else:
        site = world.sites.get(site_id(LANDMARK, temple.id))
        if site is None:
            site = Site(id=site_id(LANDMARK, temple.id), kind=LANDMARK, name=temple.id, zone=placebuild._seat_zone(world, temple.region))
            site.feature = _feature_for(world, site.zone)
            world.sites[site.id] = site
        place = _add_place(world, site, "shrine")
        site.name = place.name
        temple.place = place.id
    world.place_index = None


def remove_temple_place(world, temple) -> None:
    """A temple has been torn down. A shrine standing alone goes with its site. A temple place in a settlement stays: the priests
    who work there still have it, and it is just not any goddess's temple any more."""
    place = world.places.get(temple.place)
    if place is None:
        return
    site = world.sites.get(place.site)
    if site is not None and site.kind == LANDMARK:
        _empty(world, site)
        _remove(world, site)
    temple.place = ""
