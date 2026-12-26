"""The place map: what the Main page draws for where the character stands. Read-only, no sim effect, no draws from the world's own random
streams (the layout's variety comes from a hash of the world seed and the site, so the same world always draws the same map).

build(world, content, person, exits, zone_names) -> {"kind": "town" | "wild" | "interior", ...} | None

Every map has two layouts, "wide" (the desktop drawing) and "tall" (the phone's), as a grid of cells: {"cols", "rows"} and for each thing an
"at": [col, row, w, h] in cells (fractions allowed). The page scales the cells to the drawing; the server only decides who sits where.

town      the settlement as a slot grid: the square in the middle, the gate at the foot, the fields in a corner, every other place in a slot,
          the nearest slots to the square going to the places that matter most. Roads run through the square. A tile has its short label,
          a sub-label that tells same-kind places apart, its time and whether it is open. Edges are the open-country routes out.
wild      open country (or a landmark in it): the sites of this zone the character knows (a settlement, a dungeon mouth, a landmark) in slots round the middle, a "you" spot,
          the four edge routes, and a seed for the page's contours.
interior  the inside of a place: a template for its kind (decor, a door out, and numbered station slots that the page fills with the place's
          actions in the order its list shows them).
"""
from __future__ import annotations

import hashlib
import random

from . import costs, locations, travel

# what a tile says, short: the kind's own long label does not fit a cell
SHORT = {"trainer_hall": "Trainers", "hall": "Hall", "guild_hall": "Guild", "smithy": "Smithy", "workshop": "Workshop", "inn": "Inn",
         "market": "Market", "infirmary": "Infirmary", "temple": "Temple", "barracks": "Barracks", "outskirts": "Fields", "gate": "Gate",
         "square": "Square", "shrine": "Shrine", "mouth": "Mouth", "proving_halls": "Halls"}
# nearest the square first
PRIORITY = ["guild_hall", "hall", "trainer_hall", "smithy", "market", "inn", "infirmary", "temple", "workshop", "barracks", "proving_halls"]
GRIDS = [(5, 3), (5, 5), (7, 5), (7, 7)]   # the wide grid by how many places there are to seat: the smallest that fits
LINE_MAX = {"wide": 11, "tall": 12}         # characters that fit one line of a tile at the drawing's type size
DIRS = {"north": "n", "east": "e", "south": "s", "west": "w"}
STOP = {"the", "of", "a", "an", "and", "at", "in"}
OUTDOORS = {"square", "gate", "outskirts"}   # the town map itself: every other place has an inside


def _rng(world, *key) -> random.Random:
    """A stream of our own, from the seed of the world and what is being drawn. Nothing here touches the world's streams."""
    digest = hashlib.sha256(":".join([str(world.seed), "map", *map(str, key)]).encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


def _words(name: str) -> list:
    return [w for w in name.replace("'", "").replace("-", " ").split() if w.lower() not in STOP]


def subs(names: dict, avoid: str = "") -> dict:
    """{id: sub-label}: the word of a name that tells it from the others of its kind ("Hollow", "Zunda", "Fearkys"). Every sub-label is
    distinct and fits a tile line. A word no other name has comes first; a word that just repeats the kind (`avoid`: "market") comes last;
    a number only when no word is left."""
    width = LINE_MAX["wide"]
    toks = {i: _words(n) for i, n in names.items()}

    def cands(i):
        others = [w.lower() for j in names if j != i for w in set(toks[j])]
        ranked = sorted(set(toks[i]), key=lambda w: (w.lower() == avoid.lower(), others.count(w.lower()), toks[i].index(w)))
        return [w for w in ranked if len(w) <= width]

    def best(i):
        c = cands(i)
        others = [w.lower() for j in names if j != i for w in set(toks[j])]
        return (others.count(c[0].lower()) if c else 99, i)

    out, taken = {}, set()
    for i in sorted(names, key=best):          # the names with a word of their own choose first
        choice = next((w for w in cands(i) if w.lower() not in taken), None)
        if choice is None:
            base = (toks[i][-1] if toks[i] else "Place")[:width - 3]
            n = 2
            while f"{base} {n}".lower() in taken:
                n += 1
            choice = f"{base} {n}"
        taken.add(choice.lower())
        out[i] = choice
    return out


def _lines(text: str, width: int) -> list:
    """The text on at most two lines of `width` characters, broken at a space; a word that is too long is cut."""
    if len(text) <= width:
        return [text]
    cut = text.rfind(" ", 0, width + 1)
    if cut <= 0:
        return [text[:width - 1] + "."]
    rest = text[cut + 1:]
    return [text[:cut], rest if len(rest) <= width else rest[:width - 1] + "."]


def _grid_wide(count: int) -> tuple:
    for cols, rows in GRIDS:
        if cols * rows - 3 >= count:
            return cols, rows
    return GRIDS[-1]


def _grid_tall(count: int) -> tuple:
    rows = max(3, -(-(count + 3) // 3))
    return 3, rows + (1 - rows % 2)   # an odd number of rows keeps the square in the middle


def _seat(cols: int, rows: int, ordered: list, rng) -> tuple:
    """Seat `ordered` (most important first) in the slots nearest the square. -> ({id: (col, row)}, square, gate, fields)."""
    cx, cy = cols // 2, rows // 2
    reserved = {(cx, cy), (cx, rows - 1), (0, rows - 1)}
    free = [(c, r) for r in range(rows) for c in range(cols) if (c, r) not in reserved]
    free.sort(key=lambda s: (abs(s[0] - cx) * 1.0 + abs(s[1] - cy) * 1.3, rng.random()))
    return {pid: free[i] for i, pid in enumerate(ordered)}, (cx, cy), (cx, rows - 1), (0, rows - 1)


def _town(world, content, person, exits, zone_names) -> dict | None:
    site = world.sites.get(person.site)
    if site is None or site.kind != travel.SETTLEMENT:
        return None
    places = [world.places[p] for p in site.places]
    by_kind: dict = {}
    for p in places:
        by_kind.setdefault(p.kind, []).append(p)
    walk = travel.walk_beats(world, content, site)
    peers = {}
    for kind, group in by_kind.items():
        if len(group) > 1 and kind not in OUTDOORS:
            peers.update(subs({p.id: p.name for p in group}, SHORT.get(kind, "")))
    rng = _rng(world, site.id)
    bld = [p for p in places if p.kind not in OUTDOORS]
    order = sorted(bld, key=lambda p: (PRIORITY.index(p.kind) if p.kind in PRIORITY else len(PRIORITY), rng.random(), p.id))
    ids = [p.id for p in order]
    special = {p.kind: p for p in places if p.kind in OUTDOORS}
    tiles = []
    for p in places:
        spec = content.places["kinds"][p.kind]
        tiles.append({"id": p.id, "kind": p.kind, "name": p.name, "label": SHORT.get(p.kind, spec["label"]), "sub": peers.get(p.id, ""),
                      "open": travel.is_open(world, content, p.id), "opens": spec["hours"][0], "closes": spec["hours"][1], "here": p.id == person.place,
                      "beats": 0 if p.id == person.place else walk,
                      "time": None if p.id == person.place else {"kind": "timed", "beats": walk, "label": costs.duration_label(walk, content)},
                      "to": {"type": "place", "id": p.id}})
    byid = {t["id"]: t for t in tiles}
    layouts = {}
    for mode, (cols, rows) in (("wide", _grid_wide(len(bld))), ("tall", _grid_tall(len(bld)))):
        seat, sq, gate, fields = _seat(cols, rows, ids, _rng(world, site.id, mode))
        at = {pid: [c, r, 1, 1] for pid, (c, r) in seat.items()}
        for kind, spot in (("square", sq), ("gate", gate), ("outskirts", fields)):
            if kind in special:
                at[special[kind].id] = [spot[0], spot[1], 1, 1]
        roads = [[0, sq[1] + .5, cols, sq[1] + .5], [sq[0] + .5, 0, sq[0] + .5, rows]]
        layouts[mode] = {"cols": cols, "rows": rows, "at": at, "roads": roads, "line": LINE_MAX[mode],
                         "lines": {pid: [_lines(byid[pid]["label"], LINE_MAX[mode]), _lines(byid[pid]["sub"], LINE_MAX[mode]) if byid[pid]["sub"] else []] for pid in at}}
    return {"kind": "town", "title": site.name, "sub": f"{site.size.capitalize()} · {len(places)} places", "tiles": tiles, "layouts": layouts,
            "edges": _edges(exits), "seed": _rng(world, site.id, "decor").randrange(1 << 30)}


def _edges(exits) -> dict:
    """The routes out into the neighbouring country, by compass side: {"n"|"e"|"s"|"w": {"id", "name", "beats", "time"} | None}. Where two
    zones lie on one side (it can happen), the nearer is on the edge and the rest are still in the page's list."""
    out = {"n": None, "e": None, "s": None, "w": None}
    for z in sorted((exits or {}).get("zones", []), key=lambda z: (z["beats"], z["id"])):
        side = DIRS.get(z.get("dir", ""))
        if side and out[side] is None:
            out[side] = {"id": z["id"], "name": z.get("name", z["id"]), "beats": z["beats"], "time": z.get("time"), "terrain": z.get("terrain", ""),
                         "to": {"type": "zone", "id": z["id"]}}
    return out


# ---- open country -------------------------------------------------------------------------------------------------------------------
WILD_SLOTS = {"wide": (7, 5, [(1, 0), (5, 0), (0, 2), (6, 2), (2, 3), (4, 3), (3, 0), (3, 4)], (3, 2)),    # cols, rows, poi slots, you
              "tall": (3, 7, [(0, 1), (2, 1), (0, 3), (2, 3), (0, 5), (2, 5)], (1, 3))}


def _wild(world, content, person, exits, zone_names) -> dict | None:
    zone = world.zones.get(person.zone)
    if zone is None:
        return None
    known = {s["id"]: s for s in (exits or {}).get("sites", [])}
    pois = []
    for sid in sorted(world.sites):
        s = world.sites[sid]
        if s.zone == person.zone and (sid in known or sid == person.site):
            info = known.get(sid, {"beats": 0, "time": None})
            pois.append({"id": sid, "kind": {"settlement": "town", "dungeon": "dungeon"}.get(s.kind, "landmark"), "name": s.name, "sub": "",
                         "here": sid == person.site, "beats": info["beats"], "time": info.get("time"), "rank": info.get("rank", ""),
                         "to": {"type": "site", "id": sid}})
    rng = _rng(world, person.zone, "wild")
    order = sorted(pois, key=lambda p: (not p["here"], ["town", "dungeon", "landmark"].index(p["kind"]), rng.random(), p["id"]))   # what does not fit is in the list
    layouts = {}
    for mode, (cols, rows, slots, you) in WILD_SLOTS.items():
        spots = list(slots)
        _rng(world, person.zone, mode).shuffle(spots)
        at = {p["id"]: [spots[i][0], spots[i][1], 1, 1] for i, p in enumerate(order[:len(spots)])}
        layouts[mode] = {"cols": cols, "rows": rows, "at": at, "you": list(you), "line": LINE_MAX[mode], "more": [p["id"] for p in order[len(spots):]],
                         "lines": {p["id"]: [_lines(p["name"], LINE_MAX[mode]), []] for p in order if p["id"] in at}}
    features = sorted(f.title for f in world.features.values() if zone.id in f.zones or zone.id in f.course)
    return {"kind": "wild", "title": zone_names.get(zone.id, zone.id), "sub": f"Open country · {zone.terrain}", "terrain": zone.terrain, "features": features,
            "tiles": pois, "layouts": layouts, "edges": _edges(exits), "seed": _rng(world, person.zone, "decor").randrange(1 << 30)}


# ---- interiors ----------------------------------------------------------------------------------------------------------------------
# Three plans, by how the kind is used: a counter (a smith, a shop, an inn), a hall (a place of meeting and teaching) and a floor (work and rest).
# Each station slot is [col, row, w, h] in the plan's cells, numbered in the order the page's action list shows its actions; a place with more
# actions than slots says "more in the list". "people" are spots for those who are there, "you" is where the character stands.
PLANS = {
    "counter": {"wide": {"cols": 6, "rows": 4, "decor": [0.1, 0.1, 2.2, 1.1],
                         "stations": [[2.5, 0.1, 3.4, 1.1], [0.1, 1.4, 1.9, 1.2], [2.1, 1.4, 1.9, 1.2], [4.1, 1.4, 1.8, 1.2], [0.1, 2.75, 1.9, 0.65], [4.1, 2.75, 1.8, 0.65]],
                         "people": [[0.7, 3.7], [1.5, 3.7], [4.6, 3.7]], "you": [3.0, 3.0], "door": [2.0, 3.45, 2.0, 0.5]},
                "tall": {"cols": 3, "rows": 7, "decor": [0, 0, 3, 0.8],
                         "stations": [[0, 0.9, 3, 1.0], [0, 2.0, 1.5, 1.0], [1.5, 2.0, 1.5, 1.0], [0, 3.1, 1.5, 1.0], [1.5, 3.1, 1.5, 1.0], [0, 4.2, 3, 0.9]],
                         "people": [[0.4, 6.0], [2.6, 6.0]], "you": [1.5, 5.65], "door": [0.5, 6.5, 2.0, 0.5]}},
    "hall": {"wide": {"cols": 6, "rows": 4, "decor": [2.1, 0.1, 1.8, 1.3],
                      "stations": [[0.1, 0.1, 1.8, 1.0], [0.1, 1.2, 1.8, 1.0], [0.1, 2.3, 1.8, 1.0], [4.1, 0.1, 1.8, 1.0], [4.1, 1.2, 1.8, 1.0], [4.1, 2.3, 1.8, 1.0]],
                      "people": [[2.45, 2.9], [3.55, 2.9]], "you": [3.0, 2.2], "door": [2.0, 3.45, 2.0, 0.5]},
             "tall": {"cols": 3, "rows": 7, "decor": [0.5, 0, 2, 0.7],
                      "stations": [[0, 0.8, 1.5, 1.1], [1.5, 0.8, 1.5, 1.1], [0, 2.0, 1.5, 1.1], [1.5, 2.0, 1.5, 1.1], [0, 3.2, 1.5, 1.1], [1.5, 3.2, 1.5, 1.1]],
                      "people": [[0.5, 6.0], [2.5, 6.0]], "you": [1.5, 5.2], "door": [0.5, 6.5, 2.0, 0.5]}},
    "floor": {"wide": {"cols": 6, "rows": 4, "decor": [0.1, 0.1, 5.8, 0.7],
                       "stations": [[0.1, 0.95, 1.8, 1.2], [2.1, 0.95, 1.8, 1.2], [4.1, 0.95, 1.8, 1.2], [0.1, 2.25, 1.8, 1.1], [2.1, 2.25, 1.8, 1.1], [4.1, 2.25, 1.8, 1.1]],
                       "people": [[0.7, 3.7], [1.5, 3.7], [5.3, 3.7]], "you": [4.6, 3.7], "door": [2.0, 3.45, 2.0, 0.5]},
              "tall": {"cols": 3, "rows": 7, "decor": [0, 0, 3, 0.7],
                       "stations": [[0, 0.8, 1.5, 1.1], [1.5, 0.8, 1.5, 1.1], [0, 2.0, 1.5, 1.1], [1.5, 2.0, 1.5, 1.1], [0, 3.2, 1.5, 1.1], [1.5, 3.2, 1.5, 1.1]],
                       "people": [[0.5, 6.0], [2.5, 6.0]], "you": [1.5, 5.2], "door": [0.5, 6.5, 2.0, 0.5]}},
}
KINDS = {  # kind -> (plan, the decor's name, how the place feels)
    "smithy": ("counter", "Forge", "Heat, hammers and the smell of iron."), "market": ("counter", "Stalls", "Stalls, scales and haggling."),
    "inn": ("counter", "Hearth", "A warm room, a long bar and the clink of cups."), "infirmary": ("counter", "Beds", "Clean linen and low voices."),
    "workshop": ("floor", "Benches", "Benches, thread and the hum of work."), "temple": ("hall", "Altar", "Quiet, candlelight and a scent of wax."),
    "hall": ("hall", "Dais", "A long hall with a raised seat at the end."), "guild_hall": ("hall", "Notice board", "Boards of work, maps and a busy roster."),
    "trainer_hall": ("hall", "Practice floor", "Wooden swords, chalk marks and sweat."), "barracks": ("floor", "Racks", "Racks of arms and bunks in rows."),
    "shrine": ("hall", "Altar", "A small, lonely place. Someone still leaves a candle burning."), "mouth": ("hall", "The dark", "A dark opening in the ground."),
    "proving_halls": ("hall", "The great door", "A great door of old stone, scratched with tallies."),
}


def _interior(world, content, person) -> dict | None:
    home = bool(person.place and "/home:" in person.place)
    place = None if home else world.places.get(person.place)
    if place is None and not home:
        return None
    if place is not None and place.kind in OUTDOORS:
        return None
    plan, decor, feel = KINDS.get(place.kind if place else "", ("floor", "Hearth", "A home, lived in."))
    spec = content.places["kinds"].get(place.kind, {}) if place else {}
    site = world.sites.get(person.site)
    square = locations.first_place(world, site, "square") if site is not None else ""
    out = None if not square else {"to": {"type": "place", "id": square}, "name": "Square", "beats": travel.walk_beats(world, content, site)}
    if out is not None:
        out["time"] = {"kind": "timed", "beats": out["beats"], "label": costs.duration_label(out["beats"], content)}
    return {"kind": "interior", "exit": out, "plan": plan, "place_kind": place.kind if place else "home", "decor": decor, "feel": feel,
            "layouts": {mode: dict(PLANS[plan][mode]) for mode in ("wide", "tall")},
            "title": place.name if place else "A home", "sub": spec.get("label", "Home") if place else "Home"}


# What a menu entry is to the room it is done in, for the stations on a room's map and the order of the list beside it:
#   "service"  what this place itself offers (the action's venue is this kind of place, or it is a thing or person here: a crafter's finished work)
#   "job"      the odd jobs here (menu group "work")
#   "general"  what can be done anywhere or with anyone (take off gear, rest in the open, ask someone along): in the list, with no station
COMPANION_TARGETS = ("companion_here", "follower_here")


def slot_of(content, entry: dict, place_kind: str) -> str:
    """The class of a menu entry in the place of `place_kind` ("home" at a home). Read from the entry's own `where` and `group` (agents.player_menu) and
    the action's target in actions.yaml: nothing here lists an action by name."""
    if entry.get("group") == "work":
        return "job"
    where = entry.get("where")
    if where == place_kind:
        return "service"
    action = content.actions.get(entry.get("action"), {})
    if where == "here" and action.get("target") not in COMPANION_TARGETS:
        return "service"
    return "general"


def build(world, content, person, exits, zone_names) -> dict | None:
    """The map for where the person stands, or None where there is nothing to draw (a dungeon, a trip, a world with no places)."""
    if not person.zone or person.trip is not None or person.zone not in world.zones:
        return None
    site = world.sites.get(person.site)
    if site is None or site.kind == "landmark":   # open country, or a landmark standing in it
        return _wild(world, content, person, exits, zone_names)
    if site.kind == travel.SETTLEMENT:
        return _interior(world, content, person) or _town(world, content, person, exits, zone_names)
    return None
