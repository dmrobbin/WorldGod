"""What the gods do on their own schedule: the dungeon god makes dungeons, and word of them spreads.

Gods do not act on people, so none of this changes anyone's mind. A god decides, every few cycles:
  - where: a zone that people can reach (within `max_reach` zones of a settlement), and that lies where the
    people who could reach it are strong enough to clear it. Placed nearest to settlements first;
  - how strong: the rank it aims for is the median rank of the combat-caste people who could reach the site, so the
    dungeon gets harder as they get stronger. Its spend follows from the middle of that rank's band, capped at
    `max_share` of the god's power.
Nothing here is scored like a person's action: it is a plain rule, so it is easy to predict and to tune.
"""
from __future__ import annotations

import random

from . import dungeon_ops, ranks, sitelife
from .dungeon import spend_for
from .model import Event
from .rules import is_human


def _zone_distance(a, b) -> int:
    return abs(a.x - b.x) + abs(a.y - b.y)


def _settlement_zones(world):
    return [world.zones[s.zone] for s in world.settlements.values() if s.zone in world.zones]


def _reachable_regions(world, zone, reach: int) -> set[str]:
    """Regions with a zone within `reach` zones of this one."""
    return {z.region for z in world.zones.values() if _zone_distance(z, zone) <= reach}


def _combat_ranks(world, content, regions: set[str]) -> list[str]:
    return [p.rank for p in world.npcs.values()
            if p.region in regions and is_human(world, p)
            and content.classes[p.cls].get("caste") == "combat"]


def _median_rank(content, rank_list: list[str]) -> str:
    """The rank in the middle of the list (the lower of the two, if it is even)."""
    order = sorted(rank_list, key=lambda r: ranks.index(content, r))
    return order[(len(order) - 1) // 2]


def _site(world, content, god, rng: random.Random):
    """The zone a dungeon should go in, and the median rank of the combat people who could reach it. None if no site."""
    cfg = content.config["dungeons"]
    settled = _settlement_zones(world)
    if not settled:
        return None, None
    taken = {d.zone for d in world.dungeons.values() if d.status == "open"}
    candidates = []
    for zone in world.zones.values():
        if zone.settlement or zone.dungeon or zone.id in taken:
            continue
        distance = min(_zone_distance(zone, s) for s in settled)
        if distance > cfg["max_reach"]:
            continue
        found = _combat_ranks(world, content, _reachable_regions(world, zone, cfg["max_reach"]))
        if not found:
            continue  # no one could reach it, so it would never be cleared
        candidates.append((distance, zone.id, _median_rank(content, found)))
    if not candidates:
        return None, None
    nearest = min(c[0] for c in candidates)
    pick = sorted(c for c in candidates if c[0] == nearest)
    _, zone_id, rank = pick[rng.randrange(len(pick))]
    return world.zones[zone_id], rank


def _spend_for(content, god, rank: str) -> float:
    """The spend that makes a dungeon of this rank, within the god's means. The rank is the one the people who could
    reach it are at, so their own rank is what they can clear."""
    cfg = content.config["dungeons"]
    wanted = spend_for(cfg, ranks.mid_strength(content, rank))
    return min(wanted, god.power * cfg["max_share"])


def god_acts(world, content, n: int) -> list:
    """Each dungeon god that is due makes a dungeon, if it can. Returns the dungeons made this cycle."""
    cfg = content.config["dungeons"]
    made = []
    for god in sorted(world.gods.values(), key=lambda g: g.id):
        if god.domain != "dungeons" or n % cfg["build_interval"] != 0:
            continue
        for k in range(max(1, int(cfg.get("builds_per_tick", 1)))):   # up to `builds_per_tick` dungeons on a tick, each placed after the one before it (it takes its zone)
            open_count = sum(1 for d in world.dungeons.values() if d.god == god.id and d.status == "open")
            if open_count >= cfg["max_open"]:
                break
            tag = "" if k == 0 else f":{k}"   # (the first of a tick keeps the stream and the seed it always had)
            rng = random.Random(f"{world.seed}:god:{god.id}:{n}{tag}")
            zone, rank = _site(world, content, god, rng)
            if zone is None:
                break
            spend = _spend_for(content, god, rank)
            if spend < cfg["min_spend"]:
                break
            themes = sorted(k_ for k_, v in content.dungeons["themes"].items() if not v.get("lair"))
            theme = themes[rng.randrange(len(themes))]
            dungeon = dungeon_ops.create(world, content, god.id, theme, spend, f"{world.seed}:{n}{tag}", created=n)
            dungeon.zone = zone.id
            dungeon.known = [zone.region]
            zone.dungeon = dungeon.id
            sitelife.open_dungeon_site(world, dungeon)  # it is a place people can walk to (docs/LOCATION_MODEL.md, 6.4)
            made.append(dungeon)
            world.events.append(Event(
                cycle=n, kind="dungeon",
                text=f"{god.name} makes a {content.dungeons['themes'][theme]['label']} at "
                     f"{world.regions[zone.region].name} (rank {dungeon.rank}, spend {spend:.1f})."))
    return made


def spread_rumours(world, content) -> None:
    """Word of an open dungeon reaches the neighbours of the regions that already know of it."""
    reach = content.config["dungeons"]["rumour_spread"]
    for dungeon in sorted(world.dungeons.values(), key=lambda d: d.id):
        if dungeon.status != "open":
            continue
        for _ in range(reach):
            heard = set(dungeon.known)
            for rid in list(heard):
                heard.update(world.regions[rid].neighbors)
            new = sorted(r for r in heard if r not in dungeon.known and r in world.regions)
            dungeon.known.extend(new)
