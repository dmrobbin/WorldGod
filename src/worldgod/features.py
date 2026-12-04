"""Land features: the named rivers, lakes, hills, mountains, woods and marshes of the map (docs/LOCATION_MODEL.md, 4.7).

They are derived from zone terrain when the world is built. Terrain itself is never changed: it decides yields, stock and
famine, so changing it would move the balance. A feature names things (a settlement beside the Axis River may be Axisford,
a smithy there The Axis Anvil) and is drawn on the map (topomap.py reads world.features). It is not somewhere a person stands.

Everything here is a pure function of the zones, the seed and places.yaml. No shared random stream is used: each feature
draws its name from its own stream, random.Random(f"{seed}:feature:{id}"), and each auto-named settlement from
random.Random(f"{seed}:settlement:{region}:{n}"). Iteration is sorted, so the same seed always gives the same features.
"""
from __future__ import annotations

import random
from collections import deque

from .model import Feature
from .names import apply_pattern, make_name

DIRECTIONS = ((0, -1), (-1, 0), (1, 0), (0, 1))   # the four neighbours, in a fixed order, so ties always break the same way
LINKED_KIND, LAKE_KIND = "river", "lake"          # river-terrain patches that lie close together are one river, or a lake


def enabled(content) -> bool:
    """The features are built only when places.yaml is present and the location model is on."""
    places = getattr(content, "places", None)
    return bool(places and places.get("features")) and bool((content.config.get("location") or {"enabled": True}).get("enabled", True))


# --- the grid ---------------------------------------------------------------------------------------------------------

def _grid(world) -> dict:
    return {(z.x, z.y): z for z in world.zones.values()}


def _neighbours(zone, by_pos):
    for dx, dy in DIRECTIONS:
        other = by_pos.get((zone.x + dx, zone.y + dy))
        if other is not None:
            yield other


def _components(zones, by_pos) -> list[list]:
    """Four-neighbour components of a set of zones, each sorted by id, in order of their first zone's id."""
    members = {z.id for z in zones}
    seen, out = set(), []
    for start in sorted(zones, key=lambda z: z.id):
        if start.id in seen:
            continue
        group, stack = [], [start]
        seen.add(start.id)
        while stack:
            cur = stack.pop()
            group.append(cur)
            for n in _neighbours(cur, by_pos):
                if n.id in members and n.id not in seen:
                    seen.add(n.id)
                    stack.append(n)
        out.append(sorted(group, key=lambda z: z.id))
    return out


def _distance(a, b) -> int:
    return abs(a.x - b.x) + abs(a.y - b.y)


def _bfs_path(start, goal, by_pos) -> list:
    """The shortest four-neighbour path from start to goal, as zones (both ends included). Ties break by DIRECTIONS order."""
    parent = {start.id: None}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        if cur.id == goal.id:
            break
        for n in _neighbours(cur, by_pos):
            if n.id not in parent:
                parent[n.id] = cur
                queue.append(n)
    path, cur = [], goal
    while cur is not None:
        path.append(cur)
        cur = parent[cur.id]
    return path[::-1]


def _farthest(start, members: dict, by_pos) -> tuple:
    """Breadth-first over `members` from start: the farthest zone (ties: the smaller id) and the parent map."""
    parent = {start.id: None}
    dist = {start.id: 0}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for n in _neighbours(cur, by_pos):
            if n.id in members and n.id not in parent:
                parent[n.id] = cur
                dist[n.id] = dist[cur.id] + 1
                queue.append(n)
    far = min(dist, key=lambda i: (-dist[i], i))
    return members[far], parent


def _river_course(patches: list[list], by_pos) -> tuple[list, list]:
    """Join the patches of one river into a single connected set, and find its course. Returns (course, joined zones).

    The patches are joined with the shortest zone paths between their closest zones, nearest first (ties: the smaller ids).
    The course is the longest shortest path through the joined set (two sweeps), listed from the end with the smaller
    (y, x). It has no flow direction."""
    joined = {z.id: z for z in patches[0]}
    lookup = {z.id: z for patch in patches for z in patch}
    waiting = [p for p in patches[1:]]
    while waiting:
        best = None
        for index, patch in enumerate(waiting):
            for a in sorted(joined.values(), key=lambda z: z.id):
                for b in patch:
                    key = (_distance(a, b), a.id, b.id, index)
                    if best is None or key < best:
                        best = key
        _, a_id, b_id, index = best
        for z in _bfs_path(joined[a_id], lookup[b_id], by_pos):
            joined[z.id] = z
        for z in waiting.pop(index):
            joined[z.id] = z
    first, _ = _farthest(min(joined.values(), key=lambda z: z.id), joined, by_pos)
    last, parent = _farthest(first, joined, by_pos)
    course, cur = [], last
    while cur is not None:
        course.append(cur)
        cur = parent[cur.id]
    if (course[0].y, course[0].x) > (course[-1].y, course[-1].x):
        course.reverse()
    return course, sorted(joined.values(), key=lambda z: z.id)


def _is_compact(group, by_pos) -> bool:
    ids = {z.id for z in group}
    return all(sum(n.id in ids for n in _neighbours(z, by_pos)) >= 2 for z in group)


def _anchor(zones, course) -> str:
    """Where a label goes: the middle of a river's course, else the zone nearest the centre of the feature."""
    if course:
        return course[len(course) // 2].id
    cx, cy = sum(z.x for z in zones) / len(zones), sum(z.y for z in zones) / len(zones)
    return min(zones, key=lambda z: ((z.x - cx) ** 2 + (z.y - cy) ** 2, z.id)).id


# --- building ---------------------------------------------------------------------------------------------------------

def _shapes(world, rules: dict) -> list[tuple]:
    """(kind, terrain, covered zones, course) for every feature the terrain gives, before ids and names."""
    by_pos = _grid(world)
    kinds = rules["kinds"]
    shapes = []
    for kind, spec in kinds.items():
        if kind in (LINKED_KIND, LAKE_KIND):
            continue
        for group in _components([z for z in world.zones.values() if z.terrain == spec["terrain"]], by_pos):
            if len(group) >= spec["min"]:
                shapes.append((kind, spec["terrain"], group, []))
    if LINKED_KIND in kinds:   # river patches within link_gap of each other are one river; a compact blob is a lake
        river, lake = kinds[LINKED_KIND], kinds.get(LAKE_KIND)
        patches = _components([z for z in world.zones.values() if z.terrain == river["terrain"]], by_pos)
        parent = list(range(len(patches)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in range(len(patches)):
            for j in range(i + 1, len(patches)):
                if find(i) != find(j) and min(_distance(a, b) for a in patches[i] for b in patches[j]) <= rules["link_gap"]:
                    parent[find(j)] = find(i)
        groups: dict[int, list] = {}
        for i, patch in enumerate(patches):
            groups.setdefault(find(i), []).append(patch)
        for members in groups.values():
            zones = sorted((z for patch in members for z in patch), key=lambda z: z.id)
            if lake is not None and len(zones) >= lake["min"] and _is_compact(zones, by_pos):
                shapes.append((LAKE_KIND, lake["terrain"], zones, []))
            elif len(zones) >= river["min"]:
                course, _ = _river_course(sorted(members, key=lambda p: p[0].id), by_pos)
                shapes.append((LINKED_KIND, river["terrain"], zones, course))
    return shapes


def taken_names(world, content, built: bool = False) -> set:
    """Every name a feature or an auto-named settlement must not repeat: regions, factions, and the authored settlements.
    With `built`, also the settlements already made in the world (an auto name must not repeat one of those)."""
    names = {r.name for r in world.regions.values()} | {f.name for f in world.factions.values()}
    for r in ((content.world or {}).get("regions") or {}).values():   # authored settlements, built or not
        names |= {spot["name"] for spot in r.get("settlements") or [] if spot.get("name") != "auto"}
    if built:
        names |= {s.name for s in world.settlements.values()}
    return names


def build_features(world, content) -> dict:
    """The world's named land features, from its zones, its seed and places.yaml. {} when the model is dormant. Terrain is
    not touched, and nothing here uses a shared random stream."""
    if not enabled(content):
        return {}
    rules = content.places["features"]
    shapes = sorted(_shapes(world, rules), key=lambda s: (s[0], s[2][0].id))
    counts: dict[str, int] = {}
    used = set(taken_names(world, content))
    avoid = rules.get("avoid") or []
    features = {}
    for kind, terrain, zones, course in shapes:
        counts[kind] = counts.get(kind, 0) + 1
        fid = f"{kind}:{counts[kind]}"
        rng = random.Random(f"{world.seed}:feature:{fid}")
        name = make_name(rng, rules["syllables"], avoid, used)
        used.add(name)
        title = apply_pattern(rng.choice(rules["kinds"][kind]["titles"]), name)
        features[fid] = Feature(id=fid, kind=kind, name=name, title=title, zones=sorted(z.id for z in zones),
                                course=[z.id for z in course], anchor=_anchor(zones, course), terrain=terrain)
    return features


# --- using them -------------------------------------------------------------------------------------------------------

def ranked_features(world, zone_id: str, reach: int) -> list[str]:
    """The ids of the features within `reach` zone steps of a zone, nearest first. Distance is to the nearest zone of the feature
    (its course counts). Ties: water before land (the order of the kinds in places.yaml), then id."""
    zone = world.zones.get(zone_id)
    if zone is None:
        return []
    order = list(world.content.places["features"]["kinds"]) if getattr(world.content, "places", None) else []
    ranked = []
    for fid in sorted(world.features):
        f = world.features[fid]
        d = min(_distance(zone, world.zones[z]) for z in set(f.zones) | set(f.course))
        if d <= reach:
            ranked.append(((d, order.index(f.kind) if f.kind in order else len(order), fid), fid))
    return [fid for _, fid in sorted(ranked)]


def nearest_feature(world, zone_id: str, reach: int) -> str:
    """The id of the nearest feature to a zone within `reach` zone steps, or ""."""
    ranked = ranked_features(world, zone_id, reach)
    return ranked[0] if ranked else ""


def assign_features(world, reach: int, groups: list[list[str]]) -> dict[str, str]:
    """Which feature names the place on each zone, so one feature does not name every settlement near it. The zones come in
    groups (settlements, then dungeons, then lone temples). Inside a group the most features possible are each given to one zone
    (a matching, tried zone by zone in the order fewest features in reach first, then zone id, nearest feature first), so no feature
    names two zones while another feature in reach is free. A zone left over takes the nearest feature in reach, shared. {zone id:
    feature id}, with "" where nothing is in reach. The same groups always give the same answer, and a later group never changes
    an earlier one, so a world built now and a save migrated later agree."""
    taken: set[str] = set()
    out: dict[str, str] = {}
    for group in groups:
        ranked = {zid: ranked_features(world, zid, reach) for zid in group}
        options = {zid: [f for f in ranked[zid] if f not in taken] for zid in group}
        owner: dict[str, str] = {}   # feature -> the zone that holds it

        def place(zid, seen) -> bool:   # an augmenting path: take a free feature, or move whoever holds one to another
            for f in options[zid]:
                if f in seen:
                    continue
                seen.add(f)
                if f not in owner or place(owner[f], seen):
                    owner[f] = zid
                    return True
            return False

        order = sorted(group, key=lambda z: (len(ranked[z]), z))
        for zid in order:
            place(zid, set())
        held = {zid: f for f, zid in owner.items()}
        for zid in order:
            out[zid] = held.get(zid) or (ranked[zid][0] if ranked[zid] else "")
        taken |= set(owner)
    return out


def auto_settlement_name(world, content, region_id: str, n: int, zone_id: str, taken: set, fid: str | None = None) -> str:
    """A name for a settlement set to `name: auto`, from the feature beside it (Axis, Axis Town, Axisford) or, with none in
    reach, a name of its own. `fid` is the feature the settlement was assigned (assign_features); without it, the nearest.
    A name that is taken is replaced by another pattern, then "Upper" or "Lower" is put in front."""
    rules = content.places["features"]
    patterns = rules["settlement_names"]
    rng = random.Random(f"{world.seed}:settlement:{region_id}:{n}")
    if fid is None:
        fid = nearest_feature(world, zone_id, rules["reach"]) if world.features else ""
    if fid:
        base, options = world.features[fid].name, list(patterns[world.features[fid].kind])
    else:
        base = make_name(rng, rules["syllables"], rules.get("avoid") or [], taken)
        options = list(patterns["plain"])
    rng.shuffle(options)
    used = {t.lower() for t in taken}
    candidates = [apply_pattern(p, base) for p in options]
    candidates += [f"{prefix} {c}" for prefix in ("Upper", "Lower") for c in candidates]
    for candidate in candidates:
        if candidate.lower() not in used:
            return candidate
    raise ValueError(f"no free name for a settlement beside {base} in {region_id}")
