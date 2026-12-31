"""What the gods do on their own schedule: the dungeon god makes dungeons, and word of them spreads.

Gods do not act on people, so none of this changes anyone's mind. On each strategic tick the dungeon god makes `dungeons.builds_per_tick` dungeons. For each:
  - which rank: a draw from `dungeons.rank_weights` (lower ranks more common), except that a rank not built for `dungeons.rank_every_days` days is built ahead of the draw
    (T48b: no rank goes longer than that without a dungeon). `world.rank_built` is the beat each rank was last built;
  - how strong: the spend that puts the dungeon in the middle of that rank's band. It is not capped down to a lower rank: a rank the god cannot pay for is not built, and a rank
    that is due stays due, and the god builds nothing else until it can pay for it (the power and income in world.yaml are set so that this does not happen in a normal age);
  - where: a zone that someone could reach (within `max_reach` zones of a settlement). The rank sets how far out: the lowest ranks take the nearest free zones, the highest the farthest.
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


def _site(world, content, god, rng: random.Random, rank: str):
    """The zone a dungeon of this rank should go in, or None if there is no site. A zone must be free and within `max_reach` of a settlement, with someone of the combat caste
    who could reach it (so it could be cleared). The rank sets the distance: the lowest rank takes the nearest free zones, the highest the farthest, the ranks between them by step."""
    cfg = content.config["dungeons"]
    settled = _settlement_zones(world)
    if not settled:
        return None
    taken = {d.zone for d in world.dungeons.values() if d.status == "open"}
    candidates = []
    for zone in sorted(world.zones.values(), key=lambda z: z.id):
        if zone.settlement or zone.dungeon or zone.id in taken:
            continue
        distance = min(_zone_distance(zone, s) for s in settled)
        if distance > cfg["max_reach"]:
            continue
        if not _combat_ranks(world, content, _reachable_regions(world, zone, cfg["max_reach"])):
            continue  # no one could reach it, so it would never be cleared
        candidates.append((distance, zone.id))
    if not candidates:
        return None
    distances = sorted({d for d, _ in candidates})
    order = ranks.letters(content)
    share = order.index(rank) / max(1, len(order) - 1)
    wanted = distances[round(share * (len(distances) - 1))]
    pick = sorted(z for d, z in candidates if d == wanted)
    return world.zones[pick[rng.randrange(len(pick))]]


def rank_spend(content, rank: str) -> float:
    """The spend that puts a dungeon in the middle of this rank's band (strength is rank.mid_strength; the inverse of dungeon.strength_of)."""
    return spend_for(content.config["dungeons"], ranks.mid_strength(content, rank))


def _spend_for(content, god, rank: str) -> float:
    """The spend that makes a dungeon of this rank, within the god's means: capped at `max_share` of his power. (The starter dungeon uses this; the god's own builds do not, because a
    cap would quietly make a lower rank of them: see god_acts.)"""
    cfg = content.config["dungeons"]
    return min(rank_spend(content, rank), god.power * cfg["max_share"])


def window_beats(content) -> int:
    """How long a rank may go unbuilt: `dungeons.rank_every_days` days."""
    from .schedule import day_beats
    return int(content.config["dungeons"]["rank_every_days"]) * day_beats(content)


def _draw_rank(content, rng: random.Random, allowed: list[str]) -> str:
    """A rank from `allowed`, by `dungeons.rank_weights`."""
    weights = content.config["dungeons"]["rank_weights"]
    total = sum(weights[r] for r in allowed)
    pick = rng.random() * total
    for rank in allowed:
        pick -= weights[rank]
        if pick < 0:
            return rank
    return allowed[-1]


def due_ranks(world, content, n: int) -> list[str]:
    """The ranks that cannot wait for the next strategic tick, earliest deadline first: built at the latest on this tick, they stay within `rank_every_days` days. A rank never built
    starts its clock one tick before the god first looks (the world's start), so the guarantee holds from the start: the ranks fall due one tick apart, lowest first (the last two share the last
    tick that is inside the window), and no tick has more ranks due than `builds_per_tick` can build."""
    tick = content.config["time"]["clocks"]["strategic_every"]
    window = window_beats(content)
    last = max(1, window // tick)
    for i, rank in enumerate(ranks.letters(content)):
        world.rank_built.setdefault(rank, n - tick + tick * min(i + 1, last) - window)
    due = [(world.rank_built[r] + window, ranks.index(content, r), r) for r in ranks.letters(content) if world.rank_built[r] + window < n + tick]
    return [r for _, _, r in sorted(due)]


def supply_problems(content) -> list[str]:
    """Content check: `dungeons.rank_weights` names every rank with a positive weight, and `rank_every_days` leaves room for every rank to be built in that time (the ticks in it
    times `builds_per_tick` reach the number of ranks)."""
    cfg = content.config.get("dungeons") or {}
    out: list[str] = []
    letters = list(content.config["ranks"]["letters"])
    weights = cfg.get("rank_weights")
    if not isinstance(weights, dict) or sorted(weights) != sorted(letters) or any(not isinstance(v, (int, float)) or v <= 0 for v in weights.values()):
        out.append(f"config dungeons.rank_weights: needs a positive number for each rank {letters}")
    days, per_tick = cfg.get("rank_every_days"), cfg.get("builds_per_tick", 1)
    if not isinstance(days, int) or days < 1 or not isinstance(per_tick, int) or per_tick < 1:
        out.append("config dungeons.rank_every_days and builds_per_tick: must be whole numbers, 1 or more")
    else:
        from .schedule import day_beats
        ticks = (days * day_beats(content)) // content.config["time"]["clocks"]["strategic_every"]
        if ticks * per_tick < len(letters):
            out.append(f"config dungeons.rank_every_days {days}: {ticks} strategic ticks of {per_tick} builds cannot give each of the {len(letters)} ranks a dungeon")
    return out


def god_acts(world, content, n: int) -> list:
    """Each dungeon god that is due makes its dungeons, if it can. Returns the dungeons made this cycle."""
    cfg = content.config["dungeons"]
    made = []
    for god in sorted(world.gods.values(), key=lambda g: g.id):
        if god.domain != "dungeons" or n % cfg["build_interval"] != 0:
            continue
        due = due_ranks(world, content, n)
        for k in range(max(1, int(cfg.get("builds_per_tick", 1)))):   # up to `builds_per_tick` dungeons on a tick, each placed after the one before it (it takes its zone)
            open_count = sum(1 for d in world.dungeons.values() if d.god == god.id and d.status == "open")
            if open_count >= cfg["max_open"] and not due:   # a rank that is due is built even past `max_open`: the guarantee comes before the cap
                break
            tag = "" if k == 0 else f":{k}"
            rng = random.Random(f"{world.seed}:god:{god.id}:{n}{tag}")
            afford = [r for r in ranks.letters(content) if cfg["min_spend"] <= rank_spend(content, r) <= god.power * cfg["max_share"] + 1e-9]
            rank = next((r for r in due if r in afford), None)   # a rank that is due is built ahead of the draw (the first of them that the god can pay for)
            if rank is None:
                if not afford or due:   # a rank that is due and not yet paid for makes the god save: nothing cheaper is built until its power is there (the guarantee is not spent on other ranks)
                    break
                rank = _draw_rank(content, random.Random(f"{world.seed}:god:{god.id}:{n}{tag}:rank"), afford)   # (a stream of its own: the site and the theme keep theirs)
            zone = _site(world, content, god, rng, rank)
            if zone is None:
                break
            spend = rank_spend(content, rank)
            if spend < cfg["min_spend"]:
                break
            themes = sorted(k_ for k_, v in content.dungeons["themes"].items() if not v.get("lair"))
            theme = themes[rng.randrange(len(themes))]
            dungeon = dungeon_ops.create(world, content, god.id, theme, spend, f"{world.seed}:{n}{tag}", created=n)
            dungeon.zone = zone.id
            dungeon.known = [zone.region]
            zone.dungeon = dungeon.id
            world.rank_built[dungeon.rank] = n
            due = [r for r in due if r != dungeon.rank]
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
