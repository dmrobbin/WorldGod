"""The player's map: the topographic map of their part of the world, fogged to what they know, with where they stand, the places they can
go, and the way to one of them drawn on top (docs/GAME_PLAN.md, G3). Built from topomap.py, which draws; this module decides what the player
knows and ties each marker to the destination the travel code already offers, so a click on the map and a button in `exits.sites` are the same
choice.

view(world, content, person, to=None, scale="auto", palette="scan", embed=False) returns:

    {"svg": "<svg ...>",                       # the map, the fog and the route drawn; `html` instead wraps it for a phone when embed=True
     "scale": "region" | "world", "region": id | None, "size": {"w": viewBox width, "h": viewBox height},
     "you": {"zone", "zone_name", "site": id | None, "place": id | None, "x", "y", "sx", "sy"},
     "places": [{"id": the id the travel code uses (a key of exits.sites, "settlement:..." or "dungeon:...") or None when it cannot be
                          travelled to from here, "name", "kind": "city" | "town" | "village" | "dungeon", "zone", "zone_name", "region_name",
                 "status", "rank", "here": bool (the character is in it), "can_go": bool, "beats", "time": {"kind", "beats", "label"} | None,
                 "route": bool (it is the chosen destination), "label", "x", "y", "sx", "sy"}],
     "features": [{"id", "name", "feature_kind", "x", "y", "sx", "sy"}],     # named land: rivers, hills, woods (not somewhere to go)
     "route": {"to": id, "name", "zones": [zone ids from here], "beats", "time", "label"} | None}

x and y are the place's centre as a fraction of the map; sx and sy the same as a fraction of the whole SVG (the map has padding), for laying
a hit target over the image. `places[i].id` for a place that can be gone to is exactly an `exits.sites[i].id`; to ask for the way, pass that id
as `to`. Everything here only reads.
"""
from __future__ import annotations

from . import costs, locations, topomap, travel
from .dungeon_choices import known_to
from .names import upfirst
from .placebuild import SETTLEMENT, site_id


def known_zones(world, content, person, extra=()) -> set:
    """The zones the character has a picture of: those they have stood in or seen from a step away (person.known_zones, lore.visit), the zone of
    every site they know (a settlement they have stood in or heard of, a dungeon rumour has reached them about, the settlements of the country
    they began in), where they stand and the zones next to it, and whatever `extra` adds. A character with no list yet (one made before the
    list existed, and never moved) has their whole country, as they always had."""
    zones = {z.id for z in world.zones.values() if z.region == person.region} if person.known_zones is None else set(person.known_zones)
    for sid in locations.known_sites(world, person):
        site = world.sites.get(sid)
        if site is not None:
            zones.add(site.zone)
    if person.zone in world.zones:
        zones.add(person.zone)
        zones.update(travel.neighbours(world, person.zone))
    zones.update(z for z in extra if z in world.zones)
    return zones


def _destination_id(place: dict) -> str | None:
    """The id of the site a map place stands for, as travel.exits names it."""
    if place["kind"] == "dungeon":
        return site_id("dungeon", place["id"])
    if place["kind"] in ("city", "town", "village"):
        return site_id(SETTLEMENT, place["id"])
    return None


def view(world, content, person, to: str | None = None, scale: str = "auto", palette: str = "scan", embed: bool = False) -> dict:
    """The map for this character. `to` is a site id from exits.sites: the way there is drawn and returned. Raises ValueError for a destination
    that is not one of those."""
    if not world.zones or person.zone not in world.zones:
        raise ValueError("there is no map to show")
    if scale not in ("auto", *topomap.SCALES):
        raise ValueError(f"scale is one of auto, {', '.join(topomap.SCALES)}")
    exits = travel.exits(world, content, person, known=locations.known_sites(world, person)) if locations.active(world, content) else {}
    reach = {s["id"]: s for s in exits.get("sites", [])}
    route = None
    zones: list = []
    if to:
        if to not in reach:
            raise ValueError("that is not somewhere you can go from here")
        site = world.sites[to]
        steps = travel.route(world, content, person.zone, site.zone)
        zones = [person.zone] + [z for z, _ in steps]
        beats = reach[to]["beats"]
        label = costs.duration_label(beats, content)
        route = {"to": to, "name": site.name, "zones": zones, "beats": beats,
                 "time": {"kind": "timed", "beats": beats, "label": label}, "label": f"{site.name}, {label}"}
    known = known_zones(world, content, person, zones)
    heard = {d.id for d in world.dungeons.values() if known_to(person, d)}  # a dungeon in a zone they know is drawn only if word of it has reached them
    region_view = topomap.make_view(world, "region", person.region)
    if scale == "auto":
        # the region's own view while everything they know of and are heading for lies inside it; the whole world once it does not
        scale = "region" if all(region_view.has(world.zones[z]) for z in [*zones, *(world.sites[s].zone for s in reach)]) else "world"
    region = person.region if scale == "region" else None
    svg = topomap.topo_svg(world, palette=palette, scale=scale, known=known, region=region, route=zones or None, uid="player-map", dungeons=heard)
    view_ = topomap.make_view(world, scale, region)
    lay = topomap.layout(view_, True, bool(topomap.world_features(world)))
    names = locations.zone_names(world)

    def at(zone) -> tuple:
        x, y = (zone.x + 0.5 - view_.x0) / view_.w, (zone.y + 0.5 - view_.y0) / view_.h
        return x, y, (lay["ox"] + x * lay["map_w"]) / lay["total_w"], (lay["oy"] + y * lay["map_h"]) / lay["total_h"]

    places, features = [], []
    for p in topomap.map_places(world, known=known, region=region, dungeons=heard):
        if p["kind"] == "feature":
            features.append({"id": p["id"], "name": p["name"], "feature_kind": p["feature_kind"],
                             "x": p["x"], "y": p["y"], "sx": p["sx"], "sy": p["sy"]})
            continue
        dest = _destination_id(p)
        here = dest is not None and dest == person.site
        if dest is not None and (dest in reach):
            way = reach[dest]
        else:
            way = None
            if not here:
                dest = None  # not known to the travel code, or no way there: it is on the map but not a destination
        name = p["name"]
        if p["kind"] == "dungeon" and site_id("dungeon", p["id"]) in world.sites:  # the name the way there uses (a dungeon's site is named for its theme)
            name = f"{upfirst(world.sites[site_id('dungeon', p['id'])].name)}, rank {p['rank']}"
        places.append({"id": dest, "name": name, "kind": p["kind"], "zone": p["zone"], "zone_name": names.get(p["zone"], p["zone"]),
                       "region_name": p["region_name"], "status": p["status"], "rank": p["rank"], "here": here,
                       "can_go": way is not None, "beats": way["beats"] if way else 0,
                       "time": {"kind": "timed", "beats": way["beats"], "label": costs.duration_label(way["beats"], content)} if way else None,
                       "route": bool(route and dest == route["to"]), "label": p["label"],
                       "x": p["x"], "y": p["y"], "sx": p["sx"], "sy": p["sy"]})
    zone = world.zones[person.zone]
    x, y, sx, sy = at(zone)
    out = {"scale": scale, "region": region, "size": {"w": lay["total_w"], "h": lay["total_h"]},
           "you": {"zone": zone.id, "zone_name": names.get(zone.id, zone.id), "site": person.site or None, "place": person.place or None,
                   "x": x, "y": y, "sx": sx, "sy": sy},
           "places": places, "features": features, "route": route}
    if embed:
        out["html"] = topomap.embed(svg, "Your map")
    else:
        out["svg"] = svg
    return out
