"""A dungeon's map: square rooms on a grid, a start room at one end and the end zone, where the boss waits, at the other.

The layout is made with the dungeon (`build`, from the dungeon's seed), so it never changes. Room 0 is the start, the rooms after it are the dungeon's
ordinary rooms (numbered by how far they lie from the start, so a higher number is deeper in), then a castle's sealed rooms, and the boss is last.
Rules a test holds on every generated map:
  - every room joins the start: the map is one piece;
  - the boss's room is a dead end of the map, so every other room can be visited before it (backtracking if need be);
  - a castle's sealed rooms are a chain: guard room, guard room, vault, boss, with one way in from the ordinary rooms.

The rest of this module is what the run needs to move a party about: which doors lead on (`exits`), what the party can tell about a room it has not
entered (`signs`), what the page is shown (`view`), and how the party chooses (`pick`: each voter's favourite, the count, and a coin flip for a tie).
"""
from __future__ import annotations

import random
from collections import deque

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _free(cells: list, at: tuple) -> list:
    """The free squares next to `at`, in a fixed order."""
    taken = set(cells)
    return [(at[0] + dx, at[1] + dy) for dx, dy in DIRS if (at[0] + dx, at[1] + dy) not in taken]


def _walk_out(cells: list, at: tuple, length: int, rng: random.Random) -> list | None:
    """A path of `length` free squares leaving `at` one square at a time (each next to the one before), or None when there is none. Depth first, tried in
    an order drawn from rng, so a long arm is found whenever one exists."""
    if length == 0:
        return []
    options = _free(cells, at)
    rng.shuffle(options)
    for step in options:
        rest = _walk_out(cells + [step], step, length - 1, rng)
        if rest is not None:
            return [step] + rest
    return None


def build(rng: random.Random, body: int, chain: int, cfg: dict | None = None) -> dict:
    """The layout for a dungeon with `body` ordinary rooms and `chain` sealed rooms in front of the boss (a castle). Returns {"cells", "links"}: cell n is
    [x, y] for room n, links are [a, b] pairs with a < b. Rooms are numbered 0 (start), 1..body, then the chain, then the boss."""
    cfg = cfg or {}
    arm_chance = float(cfg.get("arm_chance", 0.4))
    loop_chance = float(cfg.get("loop_chance", 0.25))
    cells = [(0, 0)]
    tree: list[tuple[int, int]] = []
    for new in range(1, body + 1):  # the start and the ordinary rooms grow outwards from the start, one room at a time
        last = new - 1
        if rng.random() < arm_chance and _free(cells, cells[last]):  # a long arm: build on the room just made
            parent = last
        else:
            open_ = [i for i, c in enumerate(cells) if _free(cells, c)]
            parent = rng.choice(open_)
        spot = rng.choice(_free(cells, cells[parent]))
        cells.append(spot)
        tree.append((parent, new))
    links = {tuple(sorted(e)) for e in tree}
    for i in range(len(cells)):  # loops: some neighbouring rooms that are not joined are given a door
        for j in range(i + 1, len(cells)):
            if abs(cells[i][0] - cells[j][0]) + abs(cells[i][1] - cells[j][1]) == 1 and (i, j) not in links and rng.random() < loop_chance:
                links.add((i, j))
    # number the ordinary rooms by distance from the start (the start stays 0), so "deeper" means a higher number
    adj = _adjacency(len(cells), links)
    dist = _distances(adj, 0)
    order = [0] + sorted(range(1, len(cells)), key=lambda i: (dist[i], i))
    renumber = {old: new for new, old in enumerate(order)}
    cells = [cells[old] for old in order]
    links = {tuple(sorted((renumber[a], renumber[b]))) for a, b in links}
    dist = {renumber[k]: v for k, v in dist.items()}
    # the end zone: a path of `chain` sealed rooms and then the boss, leaving the room farthest from the start that has room for it
    anchors = sorted(range(len(cells)), key=lambda i: (-dist[i], rng.random()))
    tail = None
    for anchor in anchors:
        tail = _walk_out(list(cells), cells[anchor], chain + 1, rng)
        if tail is not None:
            break
    if tail is None:  # cannot happen (the room farthest out on the grid always has a straight free run), but never leave a dungeon without a boss
        far = max(cells)
        anchor = cells.index(far)
        tail = [(far[0] + 1 + n, far[1]) for n in range(chain + 1)]
    previous = anchor
    for spot in tail:
        cells.append(spot)
        links.add((previous, len(cells) - 1))
        previous = len(cells) - 1
    low_x = min(c[0] for c in cells)
    low_y = min(c[1] for c in cells)
    return {"cells": [[x - low_x, y - low_y] for x, y in cells], "links": [list(e) for e in sorted(links)]}


def _adjacency(count: int, links) -> dict:
    adj = {i: [] for i in range(count)}
    for a, b in links:
        adj[a].append(b)
        adj[b].append(a)
    return {k: sorted(v) for k, v in adj.items()}


def _distances(adj: dict, source: int, blocked: set | frozenset = frozenset()) -> dict:
    """Doors from `source` to every room that can be reached without going through a blocked room."""
    dist = {source: 0}
    queue = deque([source])
    while queue:
        here = queue.popleft()
        for there in adj[here]:
            if there not in dist and there not in blocked:
                dist[there] = dist[here] + 1
                queue.append(there)
    return dist


def adjacency(layout: dict) -> dict:
    """room -> the rooms it has a door to, in order."""
    return _adjacency(len(layout["cells"]), layout["links"])


def is_mapped(dungeon) -> bool:
    """Whether a dungeon has a map (one made before maps is a line of rooms, and so is one whose rooms were changed without a map to match)."""
    layout = getattr(dungeon, "layout", None) or {}
    return bool(layout.get("links")) and len(layout.get("cells", ())) == len(dungeon.rooms)


def reachable_before_boss(layout: dict) -> set:
    """Every room the party can reach from the start without going through the boss's room (the map's rules say this is every room but the boss)."""
    adj = adjacency(layout)
    boss = len(layout["cells"]) - 1
    return set(_distances(adj, 0, frozenset({boss})))


def exits(dungeon, here: int, entered: set, sealed: bool) -> list[int]:
    """The rooms a party in room `here` may go to next. Once a sealed room has been entered the doors behind it are shut: only a sealed room not yet
    entered can follow."""
    adj = adjacency(dungeon.layout)[here]
    if sealed:
        return [r for r in adj if dungeon.rooms[r].locked and r not in entered]
    return list(adj)


def signs(dungeon, room: int) -> list[str]:
    """What can be told of a room from next door: "monsters" (noise), "treasure" (a glint), "camp" (a warm light). A trap gives no sign. The boss's room
    is the end zone and is known from the start, so it is not told this way."""
    from .dungeon import foes_of, has_hoard
    r = dungeon.rooms[room]
    out = []
    if foes_of(r):
        out.append("monsters")
    if has_hoard(r):
        out.append("treasure")
    if r.kind == "camp":
        out.append("camp")
    return out


def known(dungeon, entered: set) -> set:
    """The rooms whose signs the party can read: the ones next to a room it has entered."""
    adj = adjacency(dungeon.layout)
    return {n for e in entered for n in adj[e]}


def view(dungeon, here: int, entered: set, sealed: bool, cleared: set | None = None, fled: set | None = None) -> dict:
    """What the page draws: every room's place, which doors are known (a door is known once the party has entered either side of it), and for each
    room how much the party knows of it: "here", "entered" (its contents, now met), "sign" (next to a room entered: its signs), or "unknown"."""
    layout = dungeon.layout
    near = known(dungeon, entered)
    last = len(layout["cells"]) - 1
    rooms = []
    for i, (x, y) in enumerate(layout["cells"]):
        r = dungeon.rooms[i]
        state = "here" if i == here else "entered" if i in entered else "sign" if i in near else "unknown"
        item = {"i": i, "x": x, "y": y, "state": state, "start": i == 0, "end": i == last, "sealed": bool(r.locked)}
        if state in ("here", "entered"):
            item["kind"] = r.kind
            item["label"] = r.label
            from .dungeon import foes_of, has_hoard, has_trap
            item["foes"], item["trap"], item["treasure"] = bool(foes_of(r)), has_trap(r), has_hoard(r)
            if fled and i in fled:
                item["fled"] = True   # the party broke away from a fight here: it is not cleared
        elif state == "sign":
            item["signs"] = signs(dungeon, i) if i != last else []
        rooms.append(item)
    doors = [list(e) for e in layout["links"] if e[0] in entered or e[1] in entered]
    return {"rooms": rooms, "doors": doors, "here": here,
            "width": max(c[0] for c in layout["cells"]) + 1, "height": max(c[1] for c in layout["cells"]) + 1}


# --- choosing where to go ----------------------------------------------------------------------------

def preference(dungeon, here: int, options: list, entered: set, sealed: bool, hp_share: float, cfg: dict, retreat_ok: bool, rng: random.Random | None = None) -> list:
    """A computer voter's choices in order of liking, as strings (a room number, or "retreat"). Unexplored rooms come first; the boss waits until nothing
    else is left to see. A voter who is hurt wants the rooms that show a warm light (a camp) or a glint (treasure) first, and below `retreat_below` wants
    to go back to the start and leave (the way there first, then "retreat"). Rooms the voter likes equally are put in an order drawn from `rng`
    (so a party can disagree about which of two equal rooms to try), or by room number with no rng."""
    adj = adjacency(dungeon.layout)
    boss = len(dungeon.layout["cells"]) - 1
    free = frozenset({boss})
    unseen = [i for i in range(boss) if i not in entered]
    hurt = hp_share < float(cfg.get("hurt_below", 0.6))
    leaving = hp_share < float(cfg.get("retreat_below", 0.35)) and not sealed
    if leaving and retreat_ok and here == 0:
        return ["retreat"]
    goals = list(unseen)
    if hurt:
        known_rooms = known(dungeon, entered)
        wanted = [i for i in unseen if i in known_rooms and ("camp" in signs(dungeon, i) or "treasure" in signs(dungeon, i))]
        if wanted:
            goals = wanted
    if leaving:
        goals = [0]
    elif not goals:
        goals = [boss]
    far = max(len(dungeon.layout["cells"]), 1) * 10
    scored = []
    for o in options:
        d = _distances(adj, o, frozenset() if boss in goals or o == boss else free)
        reach = [d[g] for g in goals if g in d]
        score = -(min(reach) if reach else far)
        if o == boss and boss not in goals:
            score -= far  # the end zone is for last
        scored.append((score, rng.random() if rng else o, o))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [str(o) for _, _, o in scored]


def back_toward_start(dungeon, here: int, options: list[int]) -> int | None:
    """The door that leads back toward the start (what a party does when no one is there to choose)."""
    adj = adjacency(dungeon.layout)
    dist = _distances(adj, 0)
    best = [o for o in options if o in dist]
    return min(best, key=lambda o: (dist[o], o)) if best else None


def tally(votes: dict, rng: random.Random) -> tuple[str, bool]:
    """The choice with most votes among {voter: choice}; a tie is settled by a coin flip (a seeded draw among the tied choices, in a fixed order). Returns
    (choice, whether a coin was flipped)."""
    counts: dict[str, int] = {}
    for choice in votes.values():
        counts[choice] = counts.get(choice, 0) + 1
    top = max(counts.values())
    tied = sorted((c for c, n in counts.items() if n == top), key=lambda c: (c == "retreat", int(c) if c.isdigit() else 0))
    if len(tied) == 1:
        return tied[0], False
    return rng.choice(tied), True
