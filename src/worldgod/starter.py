"""A starter dungeon for a new character: a rank F dungeon a few hours' walk from where they begin, so the first run is never out of reach.

The dungeon gods place dungeons where the people who could reach them are strong enough (gods.py), which for a rank F newcomer may be far off or
already above them. So when a character still at the lowest rank asks at the inn or reads the guild's board (rumours.py) and no open dungeon of
their rank lies within `dungeons.starter.zones` zones of the settlement they begin in, one is made then: in the free zone with the shortest walk
from them, at most `dungeons.starter.max_beats` of it (48 beats is about 5 hours). It is made the way a god makes any dungeon
(dungeon_ops.create, the god's power spent) and is the first one posted. When it is cleared or collapses, the next time the character asks there
is another, so a newcomer is never told there is nothing within reach.

Making it at the asking, not at the character's creation, is why nothing else moves: nobody can know of it before they ask (no region has heard
of it: `known` is empty), so it is not visible a moment earlier than if it had been there all along, and a world where no one asks never makes
one. The non-player digests, and the scripted playtests (which never ask), do not move. Because no region knows it, no guild party goes for it;
it is held for the character as well (reservations.py), so if word of it spreads or a guild is told, the party still leaves it to them for a while.
"""
from __future__ import annotations

import random

from . import dungeon_ops, ranks, reservations, sitelife, travel
from .gods import _settlement_zones, _spend_for, _zone_distance
from .model import Event


def _cfg(content) -> dict:
    return content.config["dungeons"].get("starter") or {}


def _newcomers(world, content) -> list:
    lowest = ranks.letters(content)[0]
    return [p for p in sorted(world.npcs.values(), key=lambda n: n.id)
            if p.controlled_by and not p.held and not p.stand_in and ranks.party_rank(content, [p]) == lowest and p.zone in world.zones]


def _anchor(world, person):
    """The settlement zone they begin from: the one they stand in, or else the nearest to where they are."""
    here = world.zones[person.zone]
    settled = _settlement_zones(world)
    return min(settled, key=lambda z: (_zone_distance(z, here), z.id)) if settled else None


def _has_one_near(world, content, anchor, lowest: str) -> bool:
    limit = _cfg(content)["zones"]
    for d in world.dungeons.values():
        if d.status == "open" and d.zone in world.zones and ranks.index(content, d.rank) <= ranks.index(content, lowest) \
                and _zone_distance(world.zones[d.zone], anchor) <= limit and f"dungeon:{d.id}" in world.sites:
            return True
    return False


def _zone_for(world, content, person, anchor):
    """The free zone near the anchor with the shortest walk from the character, within the cap. None if there is none."""
    cfg = _cfg(content)
    taken = {d.zone for d in world.dungeons.values() if d.status == "open"}
    found = []
    for zone in world.zones.values():
        if zone.settlement or zone.dungeon or zone.id in taken or _zone_distance(zone, anchor) > cfg["zones"]:
            continue
        legs, _why = travel.plan(world, content, person, {"type": "zone", "id": zone.id})
        if legs is None:
            continue
        beats = sum(leg[2] for leg in legs)
        if beats <= cfg["max_beats"]:
            found.append((beats, zone.id))
    return world.zones[min(found)[1]] if found else None


def ensure_for(world, content, person) -> list:
    """Make a starter dungeon for this character if they are at the lowest rank and none is within reach. Returns the dungeons made."""
    cfg = _cfg(content)
    lowest = ranks.letters(content)[0]
    if not cfg or not world.sites or not person.controlled_by or person.zone not in world.zones             or ranks.party_rank(content, [person]) != lowest:
        return []
    anchor = _anchor(world, person)
    if anchor is None or _has_one_near(world, content, anchor, lowest):
        return []
    god = next((g for g in sorted(world.gods.values(), key=lambda g: g.id) if g.domain == "dungeons"), None)
    zone = _zone_for(world, content, person, anchor)
    if god is None or zone is None:
        return []
    spend = _spend_for(content, god, lowest)
    if spend < content.config["dungeons"]["min_spend"] or god.power + 1e-9 < spend:
        return []
    n = world.cycle
    rng = random.Random(f"{world.seed}:starter:{person.id}:{n}")
    themes = sorted(k for k, v in content.dungeons["themes"].items() if not v.get("lair"))
    theme = themes[rng.randrange(len(themes))]
    dungeon = dungeon_ops.create(world, content, god.id, theme, spend, f"{world.seed}:starter:{n}", created=n)
    dungeon.zone = zone.id
    dungeon.known = []  # no region has heard of it: no guild party goes for it, and the character has just been told
    zone.dungeon = dungeon.id
    sitelife.open_dungeon_site(world, dungeon)
    reservations.reserve(world, content, person, dungeon.id)  # theirs to take first, whatever word spreads
    world.events.append(Event(cycle=n, kind="dungeon",
                              text=f"{god.name} makes a {content.dungeons['themes'][theme]['label']} at {world.regions[zone.region].name} "
                                   f"(rank {dungeon.rank}, spend {spend:.1f})."))
    return [dungeon]
