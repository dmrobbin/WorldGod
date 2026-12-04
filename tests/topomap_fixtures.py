"""Land features for the topographic map's tests and preview, derived from a world's terrain by the rules in
docs/LOCATION_MODEL.md section 4.7 (a simplified version: the engine's own `features.build_features` replaces this when
it exists). They are real `model.Feature` objects with real zone ids, so the renderer is tested against the data shape
it will get.

Rivers: river-terrain zones within `link_gap` steps of each other are one group; the zones between them join the
course. A compact group of four or more zones is a lake. Hills, mountains, woods and marshes are four-neighbour
components of their terrain, with a minimum size. Names come from a fixed list so the fixtures never change.
"""
from worldgod.model import Feature

NAMES = ["Axis", "Brannel", "Thessa", "Orrin", "Vael", "Dunmoor", "Kestrel", "Ilsa", "Marrow", "Sable", "Torren", "Wynne",
         "Ember", "Halden", "Ostra", "Pell", "Quill", "Rushmere", "Sorrel", "Tamsin", "Ulric", "Vesper", "Willow", "Yarrow"]
TITLES = {
    "river": "{name} River", "lake": "Lake {name}", "hills": "{name} Hills", "mountains": "The {name} Mountains",
    "wood": "{name} Wood", "marsh": "{name} Fen",
}
AREA_KINDS = {"hills": ("hills", 3), "mountains": ("mountains", 2), "forest": ("wood", 4), "marsh": ("marsh", 2)}
LINK_GAP = 3


def _neighbours(z, by_pos):
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        other = by_pos.get((z.x + dx, z.y + dy))
        if other is not None:
            yield other


def _components(zones, by_pos, same):
    seen, out = set(), []
    for z in sorted(zones, key=lambda z: (z.y, z.x)):
        if z.id in seen:
            continue
        group, stack = [], [z]
        seen.add(z.id)
        while stack:
            cur = stack.pop()
            group.append(cur)
            for n in _neighbours(cur, by_pos):
                if n.id not in seen and same(n):
                    seen.add(n.id)
                    stack.append(n)
        out.append(sorted(group, key=lambda z: (z.y, z.x)))
    return out


def _step_path(a, b, by_pos):
    """The zones from a to b exclusive of a, one step at a time (diagonals allowed)."""
    x, y, out = a.x, a.y, []
    while (x, y) != (b.x, b.y):
        x += (b.x > x) - (b.x < x)
        y += (b.y > y) - (b.y < y)
        out.append(by_pos[(x, y)])
    return out


def _bfs(start, by_xy):
    """Breadth-first over the zones in by_xy (8 neighbours): the distance and the step back, for every zone reached."""
    dist, back, order = {start.id: 0}, {start.id: None}, [start]
    for cur in order:                      # the list grows as it is walked
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = by_xy.get((cur.x + dx, cur.y + dy))
                if n is not None and n.id not in dist:
                    dist[n.id], back[n.id] = dist[cur.id] + 1, cur
                    order.append(n)
    return order, back


def _course(group, by_pos):
    """The course of a river: the group's zones joined by a walk (nearest next, gaps filled in), then the longest
    simple path through the zones that walk covers, found by two breadth-first sweeps. A walk can go out along a spur
    and come back over the same zones; a simple path cannot, so a course never doubles back or jumps a gap."""
    left = sorted(group, key=lambda z: (z.y, z.x))
    cur = left.pop(0)
    walk = [cur]
    while left:
        nxt = min(left, key=lambda z: (abs(z.x - cur.x) + abs(z.y - cur.y), z.y, z.x))
        left.remove(nxt)
        walk.extend(_step_path(cur, nxt, by_pos))
        cur = nxt
    by_xy = {(z.x, z.y): z for z in walk}
    first = min(walk, key=lambda z: (z.y, z.x))
    order, _ = _bfs(first, by_xy)
    end1 = order[-1]                       # the breadth-first order is by distance, so the last zone is a farthest one
    order2, back = _bfs(end1, by_xy)
    path, z = [], order2[-1]
    while z is not None:
        path.append(z)
        z = back[z.id]
    return path if (path[0].y, path[0].x) <= (path[-1].y, path[-1].x) else path[::-1]


def derive_features(world) -> dict:
    by_pos = {(z.x, z.y): z for z in world.zones.values()}
    raw = []   # (kind, terrain, zones, course)
    for terrain, (kind, minimum) in AREA_KINDS.items():
        for group in _components([z for z in world.zones.values() if z.terrain == terrain], by_pos, lambda n, t=terrain: n.terrain == t):
            if len(group) >= minimum:
                raw.append((kind, terrain, group, []))
    rivers = sorted((z for z in world.zones.values() if z.terrain == "river"), key=lambda z: (z.y, z.x))
    parent = {z.id: z.id for z in rivers}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(rivers):
        for b in rivers[i + 1:]:
            if abs(a.x - b.x) + abs(a.y - b.y) <= LINK_GAP:
                parent[find(b.id)] = find(a.id)
    groups = {}
    for z in rivers:
        groups.setdefault(find(z.id), []).append(z)
    for group in groups.values():
        if len(group) < 2:
            continue
        ids = {z.id for z in group}
        compact = len(group) >= 4 and all(sum(n.id in ids for n in _neighbours(z, by_pos)) >= 2 for z in group)
        if compact:
            raw.append(("lake", "river", sorted(group, key=lambda z: (z.y, z.x)), []))
        else:
            raw.append(("river", "river", sorted(group, key=lambda z: (z.y, z.x)), _course(group, by_pos)))
    raw.sort(key=lambda r: (r[0], r[2][0].id))
    features, counts = {}, {}
    for kind, terrain, group, course in raw:
        counts[kind] = counts.get(kind, 0) + 1
        fid = f"{kind}:{counts[kind]}"
        name = NAMES[(len(features)) % len(NAMES)]
        if course:
            anchor = course[len(course) // 2].id
        else:
            cx, cy = sum(z.x for z in group) / len(group), sum(z.y for z in group) / len(group)
            anchor = min(group, key=lambda z: ((z.x - cx) ** 2 + (z.y - cy) ** 2, z.id)).id
        features[fid] = Feature(id=fid, kind=kind, name=name, title=TITLES[kind].format(name=name),
                                zones=sorted(z.id for z in group), course=[z.id for z in course], anchor=anchor, terrain=terrain)
    return features


def with_features(world):
    """The world, with fixture features set on it."""
    world.features = derive_features(world)
    return world
