"""The topographic map: the world drawn as a scan of contour lines, in SVG, from the world's zones.

World in, SVG string out. Nothing here touches the simulation, and nothing is random except the world's seed, so the
same world always draws the same map.

Public functions:
  topo_svg(world, palette, scale, known, samples_per_zone, legend, uid, region, route, min_width)  the map as SVG
  map_places(world, known, region)                                                  the places on it, as data
  embed(svg, label)                                                                 the scroll container for phones
  debug_height_svg(world)                                                           the raw height field

How it works:
  1. Each zone gets a height from its terrain (TERRAIN below), a little jitter, and a roughness.
  2. The zone heights are smoothed across zone borders onto a finer grid of samples (several per zone), and seeded
     value noise adds detail, more of it on rough ground such as mountains. The height at a point depends only on the
     point's position in the world, so a zoomed region view (scale="region") has the same hills as the world view,
     only with more samples between them.
  3. Marching squares turns the grid into contour lines (and into filled shapes for water, forest, marsh, hypsometric
     tint, hillshade, the fog of what the viewer does not know, and the borders between regions). Every line is joined
     into paths, smoothed with Chaikin's corner cutting and simplified with Douglas-Peucker.
  4. A route, markers, labels (with a halo, placed so they do not overlap where there is room), a legend and a frame
     go on top.
  5. The height field and the finished terrain layers are cached per world (see "The cache"), so changing the fog or
     the route re-draws only what changed.

Palettes are plain data (PALETTES). Every text and marker colour is checked against its background for WCAG AA in
tests/test_topomap.py. The "scan" palette uses the colours of the player UI's "Tactical Frame" direction: steel-blue
lines, amber only for the route (the goal), and the foe pink for dungeons.
"""
from __future__ import annotations

import hashlib
import html
import math
from .names import title_case

# ---------------------------------------------------------------------------------------------------------------------
# Data: terrain, palettes
# ---------------------------------------------------------------------------------------------------------------------

# terrain -> (height 0..1, roughness). Height decides which contours the zone sits between; roughness scales how much
# noise detail the ground gets. A terrain missing from this table is drawn as plain ground (see FALLBACK_TERRAIN) and
# tests/test_topomap.py fails until it is added, so a new terrain in config.yaml gets a deliberate look.
TERRAIN = {
    "mountains": (0.86, 1.5),
    "hills": (0.62, 0.9),
    "forest": (0.47, 0.5),
    "plains": (0.40, 0.3),
    "marsh": (0.33, 0.2),
    "river": (0.12, 0.7),
}
FALLBACK_TERRAIN = (0.42, 0.4)
COVER = {"forest": "wood", "marsh": "wet"}   # terrains that get a texture on top of the contours

WATER_LEVEL = 0.28        # below this height the land is under water (a multiple of CONTOUR_STEP)
CONTOUR_STEP = 0.04       # a contour line every step; every INDEX_EVERY-th is an index contour
INDEX_EVERY = 4
TINT_LEVELS = [0.40, 0.48, 0.56, 0.64, 0.72, 0.80]   # the hypsometric bands: each deeper band adds a little tint
SHADE_LEVEL = 0.10        # hillshade: slope (height per zone) lit or shadowed beyond this
KERNEL_RADIUS = 1.35      # how far a zone's height reaches, in zones
CELL = 44                 # pixels per zone at the "world" scale
CUT = 12                  # the angled corners of the frame, as in the player UI

SCALES = ("world", "region")
# Per scale: sample density, marker size, and label sizes (px in the SVG's own units).
LOOK = {
    "world": {"spz": 6, "mark": 1.0, "size": {"city": 12, "town": 11, "village": 10, "dungeon": 10}, "region": 12},
    "region": {"spz": 10, "mark": 1.3, "size": {"city": 15, "town": 14, "village": 13, "dungeon": 13}, "region": 15},
}
REGION_MAX = (880, 760)   # the most a region view's map may take, in px
MIN_LABEL_PX = 9.5        # the smallest a place label may be rendered (see topo_svg's min_width)
# Land features (docs/LOCATION_MODEL.md 4.7): a label style per kind. size is in px at the world scale (it grows with
# the zoom), colour is a palette key, and a kind not listed here gets FEATURE_FALLBACK, as an unknown terrain gets
# FALLBACK_TERRAIN. Water is italic in the water-label colour. Ranges and hills are quiet: smaller, regular weight,
# title case, in label_range, so that they never read as the bold spaced region names (label_dim, see topo_svg).
# Woods and marshes are italic.
FEATURE_STYLE = {
    "river": {"size": 11, "italic": True, "caps": False, "spacing": 0.8, "weight": 400, "colour": "label_water"},
    "lake": {"size": 11.5, "italic": True, "caps": False, "spacing": 1.2, "weight": 400, "colour": "label_water"},
    "mountains": {"size": 10, "italic": False, "caps": False, "spacing": 0.6, "weight": 500, "colour": "label_range"},
    "hills": {"size": 9.5, "italic": False, "caps": False, "spacing": 0.5, "weight": 400, "colour": "label_range"},
    "wood": {"size": 11, "italic": True, "caps": False, "spacing": 0.8, "weight": 400, "colour": "label_dim"},
    "marsh": {"size": 10.5, "italic": True, "caps": False, "spacing": 0.8, "weight": 400, "colour": "label_dim"},
}
FEATURE_FALLBACK = {"size": 10.5, "italic": True, "caps": False, "spacing": 0.8, "weight": 400, "colour": "label_dim"}
FEATURE_WORD = {"river": "river", "lake": "lake", "hills": "range of hills", "mountains": "mountain range", "wood": "wood",
                "marsh": "marsh"}
FEATURE_LABEL_ORDER = {"lake": 0, "river": 1, "mountains": 2, "hills": 3, "wood": 4, "marsh": 5}   # who is labelled first
WORLD_LABEL_MIN_ZONES = 3   # on the world map a feature covering fewer zones than this is not named (declutter)
WATER_KINDS = ("river", "lake")   # drawn as water; every other kind gets a faint outline of its extent
REGION_MARGIN = 1         # zones of the neighbours kept around a region
SITE_ORDER = {"city": 0, "town": 1, "village": 2, "dungeon": 3, "feature": 4}   # order in lists
LABEL_PRIORITY = {"city": 0, "town": 1, "dungeon": 2, "village": 3}   # who gets a label first

# Colour keys, in the order they are used:
#   title (its name), dark (is the background dark)
#   bg, grid, frame            the panel, its faint grid and its frame
#   water, shore, bathy        the water fill, its shoreline and the depth lines inside it
#   contour, index, tint       minor and index contours; the hypsometric tint (many thin layers of it)
#   wood, wet                  texture colours for forest and marsh
#   shade_light, shade_dark    hillshade highlights and shadows (colour; alpha is in SHADE_ALPHA)
#   border                     region borders
#   fog                        what the viewer does not know
#   label, label_dim, halo     text, quieter text (regions, caption), and the halo that keeps text readable
#   city, town, village        settlement markers
#   dungeon, cleared, collapsed  dungeon markers by status
#   label_water                the labels of rivers and lakes (a cool tone; AA like label_dim)
#   label_range                the labels of hills and ranges: quieter than label_dim, still AA (about 5 : 1)
#   route                      the highlighted route
PALETTES = {
    # The default, beside the player UI's Tactical Frame: ink-black glass, steel-blue lines, pink for foes, amber for
    # the route (the goal).
    "scan": {
        "title": "System scan",
        "dark": True,
        "bg": "#080a0f", "grid": "#121a27", "frame": "#5aa9ff",
        "water": "#0a2238", "shore": "#9fd2ff", "bathy": "#235584",
        "contour": "#3d70ab", "index": "#5aa9ff", "tint": "#4a90e2",
        "wood": "#3fb3a0", "wet": "#6d9bd2",
        "shade_light": "#d0e5ff", "shade_dark": "#01030a",
        "border": "#9db0ca", "fog": "#05070b",
        "label": "#e9eef7", "label_dim": "#9db0ca", "halo": "#080a0f",
        "city": "#e9eef7", "town": "#5aa9ff", "village": "#8cc6ff",
        "dungeon": "#ff7d86", "cleared": "#6fdc9a", "collapsed": "#9db0ca",
        "route": "#ffb224", "label_water": "#8cc6ff", "label_range": "#738296",
    },
    # A warmer dark: dusk on a survey table.
    "ember": {
        "title": "Ember",
        "dark": True,
        "bg": "#15100c", "grid": "#271c14", "frame": "#b9803f",
        "water": "#12303a", "shore": "#6bc0d4", "bathy": "#2c6b7b",
        "contour": "#a8743a", "index": "#f0b463", "tint": "#d19248",
        "wood": "#8ca35a", "wet": "#7aa5a0",
        "shade_light": "#ffe2b4", "shade_dark": "#0a0503",
        "border": "#d8b98a", "fog": "#0e0a07",
        "label": "#fff0d8", "label_dim": "#d3b48a", "halo": "#15100c",
        "city": "#fff4df", "town": "#ffc872", "village": "#ffc872",
        "dungeon": "#ff7058", "cleared": "#9bd68a", "collapsed": "#ff9fb0",
        "route": "#6fdcff", "label_water": "#8fd6ea", "label_range": "#968062",
    },
    # Light: a printed survey sheet, for bright rooms.
    "paper": {
        "title": "Paper",
        "dark": False,
        "bg": "#eef2ef", "grid": "#dbe3df", "frame": "#2d5f68",
        "water": "#c3dfea", "shore": "#2b7f9b", "bathy": "#7fb1c4",
        "contour": "#7a9ea3", "index": "#2d5f68", "tint": "#2d5f68",
        "wood": "#3f8a63", "wet": "#4f87a0",
        "shade_light": "#ffffff", "shade_dark": "#17353b",
        "border": "#4c6f76", "fog": "#eef2ef",
        "label": "#10303a", "label_dim": "#3a6570", "halo": "#eef2ef",
        "city": "#0b3b46", "town": "#16606f", "village": "#16606f",
        "dungeon": "#b3261e", "cleared": "#2e7d46", "collapsed": "#8c2f6b",
        "route": "#b45f00", "label_water": "#1f6a8a", "label_range": "#456d78",
    },
}
# Per palette strengths that depend on a dark or light background.
SHADE_ALPHA = {True: (0.06, 0.20), False: (0.55, 0.11)}     # (highlight, shadow) opacity by "dark"
TINT_ALPHA = {True: 0.050, False: 0.040}
FOG_ALPHA = {True: 0.84, False: 0.80}

FONT_SANS = "'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"
FONT_MONO = "'Cascadia Mono', ui-monospace, Consolas, 'DejaVu Sans Mono', monospace"


def terrain_names(world) -> list[str]:
    """The terrain names the world uses: the config's list when the world carries its content, else those in its zones."""
    content = getattr(world, "content", None)
    names = list(getattr(content, "config", {}).get("terrain", {})) if content is not None else []
    return names or sorted({z.terrain for z in world.zones.values()})


# ---------------------------------------------------------------------------------------------------------------------
# Seeded value noise, in pure Python (no hash() of strings: that is salted per run)
# ---------------------------------------------------------------------------------------------------------------------

_M = 0xFFFFFFFF


def seed_int(seed) -> int:
    return int(hashlib.sha256(str(seed).encode("utf-8")).hexdigest()[:8], 16)


def _lattice(ix: int, iy: int, s: int) -> float:
    h = (ix * 374761393 + iy * 668265263 + s * 1442695041) & _M
    h = ((h ^ (h >> 13)) * 1274126177) & _M
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


def value_noise(x: float, y: float, s: int) -> float:
    """Smooth noise in 0..1 with one lattice point per unit."""
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    u = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    v = fy * fy * fy * (fy * (fy * 6 - 15) + 10)
    a, b = _lattice(ix, iy, s), _lattice(ix + 1, iy, s)
    c, d = _lattice(ix, iy + 1, s), _lattice(ix + 1, iy + 1, s)
    top = a + (b - a) * u
    return top + (c + (d - c) * u - top) * v


def fbm(x: float, y: float, s: int, octaves: int = 3) -> float:
    """Fractal noise, roughly -0.5..0.5."""
    total, amp, freq, norm = 0.0, 1.0, 1.0, 0.0
    for o in range(octaves):
        total += (value_noise(x * freq, y * freq, s + o * 7919) - 0.5) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm


# ---------------------------------------------------------------------------------------------------------------------
# The height field
# ---------------------------------------------------------------------------------------------------------------------

class Field:
    """A grid of samples over a window of the world. Sample (i, j) sits at (x0 + i / spz, y0 + j / spz) in zone units,
    so the grid spans the window corner to corner. `zw` and `zh` are the whole world's size in zones; the window is
    `width` by `height` zones from (x0, y0). Values are stored row by row in flat lists."""

    def __init__(self, width: int, height: int, spz: int, x0: int = 0, y0: int = 0, zw: int | None = None, zh: int | None = None):
        self.width, self.height, self.spz = width, height, spz
        self.x0, self.y0 = x0, y0
        self.zw = zw if zw is not None else x0 + width
        self.zh = zh if zh is not None else y0 + height
        self.nx, self.ny = width * spz + 1, height * spz + 1

    def pos(self, k: int) -> tuple[float, float]:
        """The world position, in zones, of sample number k."""
        return self.x0 + (k % self.nx) / self.spz, self.y0 + (k // self.nx) / self.spz


def _kernel(n_samples: int, n_zones: int, spz: int, radius: float, origin: int = 0):
    """For each sample along one axis: the zones near enough to count and their weights (a biweight bump)."""
    out = []
    for i in range(n_samples):
        pos = origin + i / spz
        row = []
        for z in range(max(0, int(pos - radius)), min(n_zones, int(pos + radius) + 2)):
            d = abs(pos - (z + 0.5)) / radius
            if d < 1.0:
                w = (1.0 - d * d) ** 2
                row.append((z, w))
        out.append(row)
    return out


def smooth(grid: list[list[float | None]], field: Field, radius: float = KERNEL_RADIUS, default: float = 0.0) -> list[float]:
    """Spread per-zone values (grid[y][x] over the whole world, None for no zone) onto the field's sample grid, blended
    across zone borders."""
    kx = _kernel(field.nx, field.zw, field.spz, radius, field.x0)
    ky = _kernel(field.ny, field.zh, field.spz, radius, field.y0)
    rows = sorted({zy for taps in ky for zy, _ in taps})
    mid = {}
    for zy in rows:        # pass 1: along x, for each zone row that reaches the window
        row = grid[zy]
        out_v, out_w = [], []
        for taps in kx:
            sv = sw = 0.0
            for zx, w in taps:
                v = row[zx]
                if v is not None:
                    sv += v * w
                    sw += w
            out_v.append(sv)
            out_w.append(sw)
        mid[zy] = (out_v, out_w)
    values = []
    for taps in ky:
        for i in range(field.nx):
            sv = sw = 0.0
            for zy, wy in taps:
                mv, mw = mid[zy]
                sv += mv[i] * wy
                sw += mw[i] * wy
            values.append(sv / sw if sw > 1e-9 else default)
    return values


def _world_size(world) -> tuple[int, int]:
    return max(z.x for z in world.zones.values()) + 1, max(z.y for z in world.zones.values()) + 1


def _zone_grid(world, fn):
    width, height = _world_size(world)
    grid = [[None] * width for _ in range(height)]
    for zone in world.zones.values():
        grid[zone.y][zone.x] = fn(zone)
    return grid, width, height


def build_heights(world, spz: int = 6, window: tuple | None = None) -> tuple[Field, list[float]]:
    """The height of the land at every sample: terrain, smoothed, plus seeded detail. Roughly 0..1.
    `window` is (x0, y0, width, height) in zones; the default is the whole world. A point's height depends only on its
    position, so a window shows the same land as the whole, just sampled more finely."""
    seed = seed_int(world.seed)
    grid_h, zw, zh = _zone_grid(
        world, lambda z: TERRAIN.get(z.terrain, FALLBACK_TERRAIN)[0]
        + (_lattice(z.x, z.y, seed ^ 0x5bd1) - 0.5) * 0.10)
    grid_r, _, _ = _zone_grid(world, lambda z: TERRAIN.get(z.terrain, FALLBACK_TERRAIN)[1])
    x0, y0, w, h = window if window else (0, 0, zw, zh)
    field = Field(w, h, spz, x0, y0, zw, zh)
    base = smooth(grid_h, field, default=FALLBACK_TERRAIN[0])
    rough = smooth(grid_r, field, default=FALLBACK_TERRAIN[1])
    heights = []
    for k, b in enumerate(base):
        x, y = field.pos(k)
        # broad swells that break up the zone grid, then finer detail that grows with roughness
        swell = fbm(x * 0.55, y * 0.55, seed + 11, 2)
        detail = fbm(x * 1.7, y * 1.7, seed + 23, 3)
        heights.append(b + swell * 0.16 + detail * 0.20 * rough[k])
    return field, heights


# ---------------------------------------------------------------------------------------------------------------------
# Marching squares, joined into polylines
# ---------------------------------------------------------------------------------------------------------------------

# corner bits: top-left 8, top-right 4, bottom-right 2, bottom-left 1. Edges: T(op) R(ight) B(ottom) L(eft).
_SEGMENTS = {
    1: [("L", "B")], 2: [("B", "R")], 3: [("L", "R")], 4: [("T", "R")], 6: [("T", "B")], 7: [("T", "L")],
    8: [("T", "L")], 9: [("T", "B")], 11: [("T", "R")], 12: [("L", "R")], 13: [("B", "R")], 14: [("L", "B")],
}


def march(values: list[float], nx: int, ny: int, level: float):
    """Contour the grid where values cross `level` (inside is value >= level). Returns a list of (points, closed),
    points in sample coordinates (x along the row, y down the rows), with interpolation along each cell edge."""
    pts: dict[int, tuple[float, float]] = {}
    adj: dict[int, list[int]] = {}

    def edge(kind: str, i: int, j: int) -> int:
        # kind T: horizontal edge from (i,j) to (i+1,j); B: the same one row down; L: vertical edge (i,j)-(i,j+1);
        # R: the same one column right. Edges are numbered so two cells that share one agree on it.
        if kind == "T":
            key = (j * nx + i) * 2
            if key not in pts:
                a, b = values[j * nx + i], values[j * nx + i + 1]
                pts[key] = (i + (level - a) / (b - a), float(j))
        elif kind == "B":
            key = ((j + 1) * nx + i) * 2
            if key not in pts:
                a, b = values[(j + 1) * nx + i], values[(j + 1) * nx + i + 1]
                pts[key] = (i + (level - a) / (b - a), float(j + 1))
        elif kind == "L":
            key = (j * nx + i) * 2 + 1
            if key not in pts:
                a, b = values[j * nx + i], values[(j + 1) * nx + i]
                pts[key] = (float(i), j + (level - a) / (b - a))
        else:
            key = (j * nx + i + 1) * 2 + 1
            if key not in pts:
                a, b = values[j * nx + i + 1], values[(j + 1) * nx + i + 1]
                pts[key] = (float(i + 1), j + (level - a) / (b - a))
        return key

    def link(a: int, b: int) -> None:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)

    for j in range(ny - 1):
        row, below = j * nx, (j + 1) * nx
        for i in range(nx - 1):
            tl, tr, bl, br = values[row + i], values[row + i + 1], values[below + i], values[below + i + 1]
            case = (8 if tl >= level else 0) | (4 if tr >= level else 0) | (2 if br >= level else 0) | (1 if bl >= level else 0)
            if case == 0 or case == 15:
                continue
            if case == 5 or case == 10:
                centre_in = (tl + tr + bl + br) * 0.25 >= level
                if case == 5:   # top-right and bottom-left are inside
                    segs = [("T", "L"), ("B", "R")] if centre_in else [("T", "R"), ("L", "B")]
                else:           # top-left and bottom-right are inside
                    segs = [("T", "R"), ("L", "B")] if centre_in else [("T", "L"), ("B", "R")]
            else:
                segs = _SEGMENTS[case]
            for a, b in segs:
                link(edge(a, i, j), edge(b, i, j))

    lines = []
    seen: set[int] = set()
    for start in sorted(k for k, v in adj.items() if len(v) == 1):   # open lines start and end at the grid's border
        if start in seen:
            continue
        path, prev, cur = [start], -1, start
        seen.add(start)
        while True:
            nxt = [n for n in adj[cur] if n != prev]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            path.append(cur)
        lines.append(([pts[k] for k in path], False))
    for start in sorted(adj):                                          # what remains is closed loops
        if start in seen:
            continue
        path, prev, cur = [start], -1, start
        seen.add(start)
        while True:
            nxt = [n for n in adj[cur] if n != prev and (n not in seen or n == start)]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            if cur == start:
                break
            seen.add(cur)
            path.append(cur)
        if len(path) >= 3:
            lines.append(([pts[k] for k in path], True))
    return lines


def march_filled(values: list[float], nx: int, ny: int, level: float):
    """Closed outlines of the area where values >= level, with the grid's border closing the shapes (the grid is
    padded with a far-below value, so the outline runs along the edge samples)."""
    px, py = nx + 2, ny + 2
    pad = [-1e6] * (px * py)
    for j in range(ny):
        pad[(j + 1) * px + 1:(j + 1) * px + 1 + nx] = values[j * nx:(j + 1) * nx]
    out = []
    for points, closed in march(pad, px, py, level):
        out.append(([(x - 1.0, y - 1.0) for x, y in points], closed))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Making lines smooth and light
# ---------------------------------------------------------------------------------------------------------------------

def chaikin(points, closed: bool, rounds: int = 2):
    for _ in range(rounds):
        if len(points) < 3:
            break
        out = []
        n = len(points)
        if not closed:
            out.append(points[0])
        for k in range(n if closed else n - 1):
            ax, ay = points[k]
            bx, by = points[(k + 1) % n]
            out.append((0.75 * ax + 0.25 * bx, 0.75 * ay + 0.25 * by))
            out.append((0.25 * ax + 0.75 * bx, 0.25 * ay + 0.75 * by))
        if not closed:
            out.append(points[-1])
        points = out
    return points


def simplify(points, eps: float):
    """Douglas-Peucker, without recursion."""
    n = len(points)
    if n < 3:
        return points
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = points[a]
        bx, by = points[b]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy)
        far, far_d = -1, eps
        for k in range(a + 1, b):
            px, py = points[k]
            d = (abs(dy * (px - ax) - dx * (py - ay)) / norm) if norm > 1e-12 else math.hypot(px - ax, py - ay)
            if d > far_d:
                far, far_d = k, d
        if far >= 0:
            keep[far] = True
            stack.append((a, far))
            stack.append((far, b))
    return [p for p, k in zip(points, keep) if k]


def _length(points, closed: bool) -> float:
    total = sum(math.hypot(points[k + 1][0] - points[k][0], points[k + 1][1] - points[k][1]) for k in range(len(points) - 1))
    if closed:
        total += math.hypot(points[0][0] - points[-1][0], points[0][1] - points[-1][1])
    return total


def path_data(lines, sx: float, ox: float, oy: float, min_len: float = 0.0, rounds: int = 2, eps: float = 0.18) -> str:
    """SVG path data for polylines from march(): scaled to pixels, tiny loops dropped, smoothed and simplified."""
    parts = []
    for points, closed in lines:
        px = [(ox + x * sx, oy + y * sx) for x, y in points]
        if closed and _length(px, True) < min_len:
            continue
        if len(px) < 2:
            continue
        px = chaikin(px, closed, rounds)
        px = simplify(px + [px[0]], eps)[:-1] if closed and len(px) > 3 else simplify(px, eps)
        if len(px) < 2:
            continue
        parts.append("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in px) + ("Z" if closed else ""))
    return "".join(parts)


# ---------------------------------------------------------------------------------------------------------------------
# Contrast, for the palettes (also used by the tests)
# ---------------------------------------------------------------------------------------------------------------------

def _linear(c: int) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(colour: str) -> float:
    r, g, b = (int(colour[k:k + 2], 16) for k in (1, 3, 5))
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two #rrggbb colours."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------------------------------------------------------------
# The cache: what costs time is the terrain, and it does not change when the fog or the route does
# ---------------------------------------------------------------------------------------------------------------------

_CACHE: dict = {}
_CACHE_LIMIT = 24
cache_stats = {"hits": 0, "misses": 0}


def clear_cache() -> None:
    _CACHE.clear()
    cache_stats["hits"] = cache_stats["misses"] = 0


def _memo(key, make):
    if key in _CACHE:
        cache_stats["hits"] += 1
        return _CACHE[key]
    cache_stats["misses"] += 1
    value = _CACHE[key] = make()
    while len(_CACHE) > _CACHE_LIMIT:
        del _CACHE[next(iter(_CACHE))]
    return value


def world_signature(world) -> tuple:
    """What the terrain layers depend on: the seed, the map size, and each zone's terrain and region. If a zone's terrain
    changes, so does this, and the cache misses."""
    digest = hashlib.sha1()
    for z in sorted(world.zones.values(), key=lambda z: (z.y, z.x)):
        digest.update(f"{z.x},{z.y},{z.terrain},{z.region};".encode("utf-8"))
    return (str(world.seed), _world_size(world), digest.hexdigest())


# ---------------------------------------------------------------------------------------------------------------------
# Views: which part of the world a map shows, and where it sits in the SVG
# ---------------------------------------------------------------------------------------------------------------------

class View:
    """A window onto the world: zones x0..x0+w, y0..y0+h, drawn `cell` pixels per zone."""

    def __init__(self, scale: str, region: str | None, x0: int, y0: int, w: int, h: int, cell: int, spz: int):
        self.scale, self.region = scale, region
        self.x0, self.y0, self.w, self.h, self.cell, self.spz = x0, y0, w, h, cell, spz

    @property
    def key(self):
        return (self.scale, self.region, self.x0, self.y0, self.w, self.h, self.cell, self.spz)

    def has(self, zone) -> bool:
        return self.x0 <= zone.x < self.x0 + self.w and self.y0 <= zone.y < self.y0 + self.h


def make_view(world, scale: str = "world", region: str | None = None, samples_per_zone: int | None = None) -> View:
    if scale not in SCALES:
        raise ValueError(f"unknown scale {scale!r}; choose one of {', '.join(SCALES)}")
    spz = max(2, int(samples_per_zone)) if samples_per_zone else LOOK[scale]["spz"]
    zw, zh = _world_size(world)
    if scale == "world":
        return View("world", None, 0, 0, zw, zh, CELL, spz)
    if not region:
        raise ValueError('scale="region" needs a region id')
    mine = [z for z in world.zones.values() if z.region == region]
    if not mine:
        raise ValueError(f"unknown region {region!r}; choose one of {', '.join(sorted({z.region for z in world.zones.values()}))}")
    x0 = max(0, min(z.x for z in mine) - REGION_MARGIN)
    y0 = max(0, min(z.y for z in mine) - REGION_MARGIN)
    x1 = min(zw, max(z.x for z in mine) + 1 + REGION_MARGIN)
    y1 = min(zh, max(z.y for z in mine) + 1 + REGION_MARGIN)
    w, h = x1 - x0, y1 - y0
    cell = max(CELL, min(110, REGION_MAX[0] // w, REGION_MAX[1] // h))
    return View("region", region, x0, y0, w, h, cell, spz)


def layout(view: View, legend: bool = True, features: bool = False) -> dict:
    """Where the map sits inside the SVG's viewBox: padding for the caption above and the legend below (a third legend
    row when the world has land features)."""
    pad_l, pad_r, pad_t = 16, 16, 30
    pad_b = (66 if features else 50) if legend else 18
    map_w, map_h = view.w * view.cell, view.h * view.cell
    return {"ox": pad_l, "oy": pad_t, "map_w": map_w, "map_h": map_h,
            "total_w": map_w + pad_l + pad_r, "total_h": map_h + pad_t + pad_b}


# ---------------------------------------------------------------------------------------------------------------------
# Places: what is on the map, as data
# ---------------------------------------------------------------------------------------------------------------------

def _sites(world, view: View, known_set, dungeon_set=None) -> list[dict]:
    """The settlements and dungeons inside the view that the viewer knows, in a fixed order. `dungeon_set` (dungeon ids), when given, says which dungeons
    the viewer has heard of: a dungeon in a known zone that is not in it is not drawn."""
    by_zone = {s.zone: s for s in world.settlements.values()}
    out = []
    for zone in sorted(world.zones.values(), key=lambda z: (z.y, z.x)):
        if not view.has(zone) or (known_set is not None and zone.id not in known_set):
            continue
        region = world.regions.get(zone.region)
        common = {"zone": zone.id, "region": zone.region, "region_name": region.name if region else zone.region,
                  "terrain": zone.terrain, "zx": zone.x, "zy": zone.y,
                  "in_region": view.region is None or zone.region == view.region}
        if zone.settlement or zone.id in by_zone:
            s = by_zone.get(zone.id)
            kind = zone.settlement or (s.kind if s else "village")
            name = s.name if s else kind.title()
            out.append({**common, "id": s.id if s else zone.id, "name": name, "kind": kind, "status": "", "rank": "",
                        "label": f"{name}, a {kind} in {common['region_name']}"})
        if zone.dungeon and (dungeon_set is None or zone.dungeon in dungeon_set):
            d = world.dungeons.get(zone.dungeon)
            status = d.status if d else "open"
            rank = d.rank if d else ""
            name = title_case(d.theme if d else "dungeon") + (f", rank {rank}" if rank else "")
            out.append({**common, "id": zone.dungeon, "name": name, "kind": "dungeon", "status": status, "rank": rank,
                        "label": f"{name}: a dungeon ({status}) in {common['region_name']}"})
    return out


def map_places(world, known=None, region: str | None = None, legend: bool = True, dungeons=None) -> list[dict]:
    """The places on the map as data, for an accessible list beside it and for hit targets over it.

    known: None for everything, or a set of zone ids (fog applies exactly as it does in topo_svg). region: a region id
    for the places in that region's zoomed view (its own and the edges of its neighbours'; `in_region` says which),
    or None for the whole world. Each place is a dict:
      id, name, kind ("city" | "town" | "village" | "dungeon" | "feature"), zone, region, region_name, terrain, status (a dungeon's:
      "open" | "cleared" | "collapsed"; empty for settlements), rank (a dungeon's), in_region, label (one readable
      sentence for a list), x and y (the place's centre as a fraction of the map, 0..1 from the top left), and sx and
      sy (the same as a fraction of the whole SVG, which has padding around the map; use these to lay a hit target
      over the SVG's box).
    A land feature (a river, lake, hills, mountains, wood or marsh) is a place of kind "feature", with its title as the
    name, its anchor zone as the zone, and `feature_kind` giving what it is. It is listed only when its anchor zone is
    known and in the view. Ordered cities, towns, villages, dungeons, then features, and by region and name within each."""
    if not world.zones:
        return []
    view = make_view(world, "region" if region else "world", region)
    lay = layout(view, legend, bool(world_features(world)))
    known_set = None if known is None else set(known)
    places = []
    for f, label_ok in _features_in_view(world, view, known_set):
        if not label_ok:
            continue
        zone = world.zones[f.anchor]
        region = world.regions.get(zone.region)
        rname = region.name if region else zone.region
        x, y = (zone.x + 0.5 - view.x0) / view.w, (zone.y + 0.5 - view.y0) / view.h
        places.append({"id": f.id, "name": f.title, "kind": "feature", "feature_kind": f.kind, "zone": f.anchor,
                       "region": zone.region, "region_name": rname, "terrain": f.terrain, "status": "", "rank": "",
                       "in_region": view.region is None or zone.region == view.region,
                       "label": f"{f.title}, a {FEATURE_WORD.get(f.kind, f.kind)} near {rname}", "x": x, "y": y,
                       "sx": (lay["ox"] + x * lay["map_w"]) / lay["total_w"], "sy": (lay["oy"] + y * lay["map_h"]) / lay["total_h"]})
    for site in _sites(world, view, known_set, dungeons):
        x = (site["zx"] + 0.5 - view.x0) / view.w
        y = (site["zy"] + 0.5 - view.y0) / view.h
        places.append({"id": site["id"], "name": site["name"], "kind": site["kind"], "zone": site["zone"],
                       "region": site["region"], "region_name": site["region_name"], "terrain": site["terrain"],
                       "status": site["status"], "rank": site["rank"], "in_region": site["in_region"],
                       "label": site["label"], "x": x, "y": y,
                       "sx": (lay["ox"] + x * lay["map_w"]) / lay["total_w"],
                       "sy": (lay["oy"] + y * lay["map_h"]) / lay["total_h"]})
    places.sort(key=lambda p: (SITE_ORDER.get(p["kind"], 9), not p["in_region"], p["region_name"], p["name"]))
    return places


# ---------------------------------------------------------------------------------------------------------------------
# Land features
# ---------------------------------------------------------------------------------------------------------------------

def world_features(world) -> list:
    """The world's land features in id order (`world.features`, which an old world may not have), leaving out any whose
    anchor is not a zone."""
    found = getattr(world, "features", None) or {}
    return [f for _, f in sorted(found.items()) if f.anchor in world.zones]


def _feature_zones(world, f) -> set:
    return {z for z in list(f.zones) + list(f.course) if z in world.zones}


def _features_in_view(world, view: View, known_set) -> list[tuple]:
    """(feature, label_ok) for each feature the viewer can see in the view. A feature with no known zone is not there at
    all; its label is drawn only when its anchor zone is known and in the view."""
    out = []
    for f in world_features(world):
        zs = _feature_zones(world, f)
        if not any(view.has(world.zones[z]) for z in zs):
            continue
        if known_set is not None and not (zs & known_set):
            continue
        anchor = world.zones[f.anchor]
        out.append((f, view.has(anchor) and (known_set is None or f.anchor in known_set)))
    return out


def _features_signature(world) -> str:
    digest = hashlib.sha1()
    for f in world_features(world):
        digest.update(f"{f.id}|{f.kind}|{f.title}|{','.join(f.zones)}|{','.join(f.course)}|{f.anchor};".encode("utf-8"))
    return digest.hexdigest()


MEANDER_AMP = 0.35     # the most a river is pushed sideways from its zone centres, in zones
MEANDER_WAVE = 2.2     # zones along a river per wave of the meander


def _meander(pts, cell: float, seed: int, amp: float = MEANDER_AMP, wave: float = MEANDER_WAVE):
    """A river's course with bends. The course is resampled every half zone and each point is pushed across the course
    by seeded noise along its length, so a run of zones in a straight row still bends. The two ends stay where they
    are, so a river still meets the water or the map edge it meets; the push fades in over one zone from each end."""
    if len(pts) < 2:
        return list(pts)
    step = cell * 0.5
    dense = [pts[0]]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) // step))
        for k in range(1, n + 1):
            t = k / n
            dense.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
    arc = [0.0]
    for a, b in zip(dense, dense[1:]):
        arc.append(arc[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    out = [dense[0]]
    for k in range(1, len(dense) - 1):
        (ax, ay), (bx, by) = dense[k - 1], dense[k + 1]
        tx, ty = bx - ax, by - ay
        length = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / length, tx / length
        s = arc[k]
        push = (value_noise(s / (cell * wave), 0.5, seed) - 0.5) * 2 * amp * cell
        fade = min(1.0, s / cell, (arc[-1] - s) / cell)
        x, y = dense[k]
        out.append((x + nx * push * fade, y + ny * push * fade))
    out.append(dense[-1])
    return out


def _course_segments(course: list) -> list:
    """A river's course cut into the passes that are drawn: each zone pair is drawn once, and a step that repeats a pair
    ends the pass, so a course that doubles back over its own zones comes out as a main line and its branches. A simple
    course is one pass."""
    segments, current, drawn = [], [course[0]], set()
    for a, b in zip(course, course[1:]):
        key = frozenset((a, b))
        if key in drawn:
            if len(current) > 1:
                segments.append(current)
            current = [b]
            continue
        drawn.add(key)
        current.append(b)
    if len(current) > 1:
        segments.append(current)
    return segments


def _feature_geometry(world, view: View, features: list, sig, fsig) -> dict:
    """Per feature: its river course as smoothed points and path data, and the outline of its extent. Cached; fog only
    chooses which of these are drawn."""
    def make():
        field = _fields(world, view, sig)["field"]
        lay = layout(view)
        ox, oy, cell, spz = lay["ox"], lay["oy"], view.cell, view.spz
        zw, zh = _world_size(world)
        out = {f.id: {"course": [], "course_d": "", "outline": ""} for f in features}

        def river_line(seg, seed: int) -> list:
            """One pass of a river through these zones: zone centres, a run off the map's edge at either end, the
            meander, and the smoothing."""
            pts = [(ox + (z.x - view.x0 + 0.5) * cell, oy + (z.y - view.y0 + 0.5) * cell) for z in seg]
            for end, z in ((0, seg[0]), (-1, seg[-1])):    # a river that ends on the map's edge runs off it
                dx = -1 if z.x == 0 else 1 if z.x == zw - 1 else 0
                dy = -1 if z.y == 0 else 1 if z.y == zh - 1 else 0
                if dx or dy:
                    px, py = pts[end]
                    edge = (px + dx * cell / 2, py + dy * cell / 2)
                    pts = [edge] + pts if end == 0 else pts + [edge]
            return chaikin(_meander(pts, cell, seed), False, 2)

        for f in features:
            zones = [world.zones[z] for z in f.course if z in world.zones]
            if len(zones) < 2:
                continue
            lines = []
            for n, seg in enumerate(_course_segments([z.id for z in zones])):
                lines.append(river_line([world.zones[z] for z in seg], seed_int(f"{world.seed}:{f.id}:meander:{n}")))
            lines.sort(key=len, reverse=True)           # the main line first: labels follow it
            out[f.id]["course"] = lines[0]
            out[f.id]["course_d"] = "".join("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in line) for line in lines)
        by_pos = {(z.x, z.y): z.id for z in world.zones.values()}
        seed = seed_int(world.seed)
        kinds = {}
        for f in features:
            if f.kind not in WATER_KINDS:
                kinds.setdefault(f.kind, []).append(f)
        for kind in sorted(kinds):
            owner = {z: f.id for f in kinds[kind] for z in f.zones if z in world.zones}
            grid = _zone_grid(world, lambda z, o=owner: 1.0 if z.id in o else 0.0)[0]
            values = smooth(grid, field, radius=0.9)
            values = [v + (value_noise(*[c * 1.6 for c in field.pos(k)], seed + 71) - 0.5) * 0.10 for k, v in enumerate(values)]
            for points, closed in march(values, field.nx, field.ny, 0.5):
                votes = {}
                for px, py in points[::max(1, len(points) // 12)]:
                    fid = owner.get(by_pos.get((math.floor(field.x0 + px / spz), math.floor(field.y0 + py / spz))))
                    if fid:
                        votes[fid] = votes.get(fid, 0) + 1
                if votes:
                    fid = max(sorted(votes), key=votes.get)
                    out[fid]["outline"] += path_data([(points, closed)], cell / spz, ox, oy, min_len=cell * 0.5)
        return out
    return _memo(("features", sig, view.key, fsig), make)


def _slice(points, cum, t0, t1):
    """The part of a polyline between arc lengths t0 and t1, with its end points interpolated."""
    def at(t):
        for k in range(1, len(points)):
            if cum[k] >= t:
                seg = cum[k] - cum[k - 1]
                f = (t - cum[k - 1]) / seg if seg > 1e-9 else 0.0
                return (points[k - 1][0] + (points[k][0] - points[k - 1][0]) * f, points[k - 1][1] + (points[k][1] - points[k - 1][1]) * f)
        return points[-1]
    inner = [points[k] for k in range(len(points)) if t0 < cum[k] < t1]
    return [at(t0)] + inner + [at(t1)]


# ---------------------------------------------------------------------------------------------------------------------
# The map
# ---------------------------------------------------------------------------------------------------------------------

def esc(value) -> str:
    return html.escape(str(value), quote=True)


def _overlap(a, b) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _pad(box, m: float):
    return (box[0] - m, box[1] - m, box[2] + m, box[3] + m)


def _text_box(x, y, text, size, anchor, spacing=0.0, glyph=0.58):
    """The box a line of text takes up. `glyph` is the average advance per em: about 0.58 for mixed case, about 0.70
    for capitals."""
    width = len(text) * (size * glyph + spacing)
    if anchor == "middle":
        x0 = x - width / 2
    elif anchor == "end":
        x0 = x - width
    else:
        x0 = x
    return (x0 - 2, y - size, x0 + width + 2, y + size * 0.3)


def _fields(world, view: View, sig) -> dict:
    """The samples every terrain layer is drawn from: heights, hillshade, forest and marsh cover, and each nearby
    region's share of the ground. Cached per world and view; independent of palette, fog and route."""
    def make():
        field, h = build_heights(world, view.spz, (view.x0, view.y0, view.w, view.h))
        nx, ny, spz = field.nx, field.ny, view.spz
        seed = seed_int(world.seed)
        shade = [0.0] * (nx * ny)
        for j in range(1, ny - 1):
            for i in range(1, nx - 1):
                k = j * nx + i
                shade[k] = ((h[k + 1] - h[k - 1]) + (h[k + nx] - h[k - nx])) * spz * 0.5 * 0.7071
        cover = {}
        for kind in ("wood", "wet"):
            grid = _zone_grid(world, lambda z, kind=kind: 1.0 if COVER.get(z.terrain) == kind else 0.0)[0]
            values = smooth(grid, field, radius=1.05)
            out = []
            for k, c in enumerate(values):
                x, y = field.pos(k)
                c += fbm(x * 1.3, y * 1.3, seed + 31 + len(kind)) * 0.45 - (0.06 if kind == "wet" else 0)
                if kind == "wood" and h[k] <= WATER_LEVEL + 0.01:
                    c = -1.0       # forest is not drawn on water
                out.append(c)
            cover[kind] = out
        # regions whose land reaches the window (or comes within two zones of it)
        near = {z.region for z in world.zones.values()
                if view.x0 - 2 <= z.x < view.x0 + view.w + 2 and view.y0 - 2 <= z.y < view.y0 + view.h + 2}
        shares = {}
        if len(near) > 1 or view.scale == "region":
            for rid in sorted(near | ({view.region} if view.region else set())):
                grid = _zone_grid(world, lambda z, r=rid: 1.0 if z.region == r else 0.0)[0]
                values = smooth(grid, field, radius=0.9)
                shares[rid] = [s + (value_noise(*[c * 1.6 for c in field.pos(k)], seed + 47) - 0.5) * 0.10
                               for k, s in enumerate(values)]
        return {"field": field, "h": h, "shade": shade, "cover": cover, "shares": shares}
    return _memo(("fields", sig, view.key), make)


class _Ink:
    """Turns sample grids into SVG path data for one view."""

    def __init__(self, field: Field, view: View, ox: float, oy: float):
        self.nx, self.ny, self.sx, self.ox, self.oy = field.nx, field.ny, view.cell / view.spz, ox, oy

    def rule(self, values, level, **kw) -> str:
        return path_data(march(values, self.nx, self.ny, level), self.sx, self.ox, self.oy, **kw)

    def fill(self, values, level=0.0, **kw) -> str:
        return path_data(march_filled(values, self.nx, self.ny, level), self.sx, self.ox, self.oy, **kw)


def _frame_polygon(x0, y0, x1, y1, cut=CUT) -> str:
    """The map's outline, with two angled corners (top right, bottom left), as in the player UI's frames."""
    return f"{x0},{y0} {x1 - cut},{y0} {x1},{y0 + cut} {x1},{y1} {x0 + cut},{y1} {x0},{y1 - cut}"


def _ground(world, view: View, palette: str, uid: str, sig) -> tuple[list[str], str]:
    """The terrain layers: grid, water, tint, forest and marsh, hillshade, contours, region borders. Returns (defs, svg).
    This is the slow part, and it is cached: the fog, the route, the markers and the labels go on top of it."""
    def make():
        pal = PALETTES[palette]
        dark = pal["dark"]
        fl = _fields(world, view, sig)
        field, h = fl["field"], fl["h"]
        lay = layout(view)
        ox, oy, map_w, map_h = lay["ox"], lay["oy"], lay["map_w"], lay["map_h"]
        cell = view.cell
        ink = _Ink(field, view, ox, oy)
        body: list[str] = []
        defs = [
            f'<pattern id="{uid}-wood" width="8" height="8" patternUnits="userSpaceOnUse">'
            f'<circle cx="2" cy="2" r="0.9" fill="{pal["wood"]}"/><circle cx="6" cy="6" r="0.9" fill="{pal["wood"]}"/></pattern>',
            f'<pattern id="{uid}-wet" width="9" height="7" patternUnits="userSpaceOnUse">'
            f'<path d="M1 2h4M5 5.5h3" stroke="{pal["wet"]}" stroke-width="0.9" stroke-linecap="round" fill="none"/></pattern>',
        ]
        body.append(f'<rect x="{ox}" y="{oy}" width="{map_w}" height="{map_h}" fill="{pal["bg"]}"/>')
        grid_d = "".join(f"M{ox + k * cell} {oy}v{map_h}" for k in range(1, view.w)) + \
            "".join(f"M{ox} {oy + k * cell}h{map_w}" for k in range(1, view.h))
        body.append(f'<path d="{grid_d}" stroke="{pal["grid"]}" stroke-width="0.6" fill="none"/>')

        water_d = ink.fill([WATER_LEVEL - v for v in h], 0.0, min_len=cell * 0.35)
        if water_d:
            body.append(f'<path d="{water_d}" fill="{pal["water"]}" fill-rule="evenodd"/>')
        tint = "".join(f'<path d="{d}" fill-rule="evenodd"/>' for d in
                       (ink.fill([v - lv for v in h], 0.0, min_len=cell * 0.5, rounds=1, eps=0.3) for lv in TINT_LEVELS) if d)
        if tint:
            body.append(f'<g fill="{pal["tint"]}" fill-opacity="{TINT_ALPHA[dark]}">{tint}</g>')
        for kind in ("wood", "wet"):
            d = ink.fill(fl["cover"][kind], 0.5, min_len=cell * 0.6)
            if d:
                body.append(f'<path d="{d}" fill="url(#{uid}-{kind})" fill-rule="evenodd" opacity="{0.85 if dark else 0.9}"/>')

        shade = fl["shade"]
        light_a, dark_a = SHADE_ALPHA[dark]
        lit = ink.fill(shade, SHADE_LEVEL, min_len=cell * 0.3, rounds=1, eps=0.3)
        shadow = ink.fill([-s for s in shade], SHADE_LEVEL, min_len=cell * 0.3, rounds=1, eps=0.3)
        if lit:
            body.append(f'<path d="{lit}" fill="{pal["shade_light"]}" fill-opacity="{light_a}" fill-rule="evenodd"/>')
        if shadow:
            body.append(f'<path d="{shadow}" fill="{pal["shade_dark"]}" fill-opacity="{dark_a}" fill-rule="evenodd"/>')

        minor, index, bathy = [], [], []
        levels = [round(CONTOUR_STEP * k, 4) for k in range(1, int(1.0 / CONTOUR_STEP))]
        lo, hi = min(h), max(h)
        for k, lv in enumerate(levels, start=1):
            if lv < lo or lv > hi or abs(lv - WATER_LEVEL) < 1e-6:
                continue
            d = ink.rule(h, lv, min_len=cell * 0.3)
            if not d:
                continue
            (bathy if lv < WATER_LEVEL else index if k % INDEX_EVERY == 0 else minor).append(d)
        if bathy:
            body.append(f'<path d="{"".join(bathy)}" fill="none" stroke="{pal["bathy"]}" stroke-width="0.7" stroke-linejoin="round"/>')
        if minor:
            body.append(f'<path d="{"".join(minor)}" fill="none" stroke="{pal["contour"]}" stroke-width="0.7" '
                        f'stroke-opacity="0.8" stroke-linejoin="round"/>')
        if index:
            body.append(f'<path d="{"".join(index)}" fill="none" stroke="{pal["index"]}" stroke-width="1.25" stroke-linejoin="round"/>')
        shore = ink.rule(h, WATER_LEVEL, min_len=cell * 0.35)
        if shore:
            body.append(f'<path d="{shore}" fill="none" stroke="{pal["shore"]}" stroke-width="1.5" stroke-linejoin="round"/>')

        # region borders: the 50% line of each region's smoothed share of the ground
        shares = fl["shares"]
        border_d = [d for rid in sorted(shares) if (d := ink.rule(shares[rid], 0.5, min_len=cell * 0.8))]
        if border_d:
            body.append(f'<path d="{"".join(border_d)}" fill="none" stroke="{pal["border"]}" stroke-width="1.1" '
                        f'stroke-dasharray="5 4" stroke-opacity="0.75" stroke-linejoin="round"/>')
        if view.region and view.region in shares:
            own = shares[view.region]
            veil = ink.fill([0.5 - s for s in own], 0.0, min_len=cell * 0.5)
            if veil:     # the neighbours' land, quieter
                body.append(f'<path d="{veil}" fill="{pal["fog"]}" fill-opacity="0.50" fill-rule="evenodd"/>')
            outline = ink.rule(own, 0.5, min_len=cell * 0.8)
            if outline:
                body.append(f'<path d="{outline}" fill="none" stroke="{pal["index"]}" stroke-width="1.4" stroke-opacity="0.55" '
                            f'stroke-linejoin="round"/>')
        return defs, "".join(body)
    return _memo(("ground", sig, view.key, palette, uid), make)


def topo_svg(world, palette: str = "scan", scale: str = "world", known=None, samples_per_zone: int | None = None,
             legend: bool = True, uid: str = "", region: str | None = None, route=None, min_width="auto",
             zone_captions: bool = False, dungeons=None) -> str:
    """The world, or one region of it, as a topographic scan, as an SVG string.

    palette: a key of PALETTES.
    scale: "world" (the whole map) or "region" (zoomed to the region named by `region`, with the edges of its
      neighbours: the same land, with every settlement and dungeon labelled).
    Land features (`world.features`, if the world has any): river courses are drawn as lines through their zones,
      hills, mountains, woods and marshes get a faint outline, and every feature is named at its anchor in a style
      for its kind. A feature with no known zone is not drawn; its name needs its anchor zone to be known.
    known: None to show everything, or a set of zone ids the viewer knows; the rest is fogged and its markers and names
      are left out.
    route: an optional list of zone ids, drawn as a highlighted path with arrows, over the terrain and under the
      markers. Ids that are not zones are ignored.
    samples_per_zone: the grid detail (default 6 for the world, 10 for a region; more is slower).
    legend: draw the key under the map. uid: a prefix for element ids, needed only when two maps share a page and use
      the same palette.
    zone_captions: in a region view, write each zone's terrain name in its corner (off by default: it reads as a debug
      grid, and the textures and the places list already say it).
    min_width: the narrowest the SVG is allowed to render, in px. "auto" picks the width at which the smallest place
      label (a village's) renders at MIN_LABEL_PX, which is 95% of the viewBox for the world and about 73% for a
      region; None for no minimum. Below it the SVG stops shrinking and its container scrolls: put it in embed()."""
    if palette not in PALETTES:
        raise ValueError(f"unknown palette {palette!r}; choose one of {', '.join(PALETTES)}")
    pal = PALETTES[palette]
    dark = pal["dark"]
    uid = uid or f"topo-{palette}"
    if scale not in SCALES:
        raise ValueError(f"unknown scale {scale!r}; choose one of {', '.join(SCALES)}")

    if not world.zones:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 120" role="img" aria-labelledby="{uid}-t">'
                f'<title id="{uid}-t">Map of the realm: nothing mapped yet</title>'
                f'<rect width="320" height="120" fill="{pal["bg"]}"/>'
                f'<text x="160" y="64" text-anchor="middle" font-family="{FONT_SANS}" font-size="14" '
                f'fill="{pal["label_dim"]}">No map yet</text></svg>')

    view = make_view(world, scale, region, samples_per_zone)
    look = LOOK[view.scale]
    sig = world_signature(world)
    defs, ground = _ground(world, view, palette, uid, sig)
    fl = _fields(world, view, sig)
    field = fl["field"]
    features = world_features(world)
    lay = layout(view, legend, bool(features))
    ox, oy, map_w, map_h = lay["ox"], lay["oy"], lay["map_w"], lay["map_h"]
    total_w, total_h = lay["total_w"], lay["total_h"]
    cell = view.cell
    seed = seed_int(world.seed)
    known_set = None if known is None else set(known)
    ink = _Ink(field, view, ox, oy)
    nx = field.nx
    halo, bg = pal["halo"], pal["bg"]
    body: list[str] = [ground]

    def zone_xy(zone):
        return ox + (zone.x - view.x0 + 0.5) * cell, oy + (zone.y - view.y0 + 0.5) * cell

    def visible(zone) -> bool:
        return view.has(zone) and (known_set is None or zone.id in known_set)

    # --- land features: river courses and outlines, under the fog so that fog dims what is partly known ---
    seen_features = _features_in_view(world, view, known_set) if features else []
    # the geometry covers every feature, not only the ones this fog shows, so that its cache key does not depend on the fog
    geometry = _feature_geometry(world, view, features, sig, _features_signature(world)) if seen_features else {}
    outlines = "".join(geometry[f.id]["outline"] for f, _ in seen_features)
    rivers = [geometry[f.id]["course_d"] for f, _ in seen_features if geometry[f.id]["course_d"]]
    if outlines:
        body.append(f'<path d="{outlines}" fill="none" stroke="{pal["label_dim"]}" stroke-opacity="0.55" stroke-width="1" '
                    f'stroke-dasharray="1.5 3.5" stroke-linecap="round" stroke-linejoin="round" class="topo-extents"/>')
    if rivers:
        sw = cell / CELL
        body.append(f'<g fill="none" stroke-linecap="round" stroke-linejoin="round" class="topo-rivers">'
                    f'<path d="{"".join(rivers)}" stroke="{pal["shore"]}" stroke-opacity="0.65" stroke-width="{4.6 * sw:.1f}"/>'
                    f'<path d="{"".join(rivers)}" stroke="{pal["water"]}" stroke-width="{2.8 * sw:.1f}"/></g>')

    # --- fog: what the viewer does not know ---
    if known_set is not None:
        grid = _zone_grid(world, lambda z: 1.0 if z.id in known_set else 0.0)[0]
        k_field = smooth(grid, field, radius=0.8)
        k_field = [v + (value_noise(*[c * 2.0 for c in field.pos(k)], seed + 59) - 0.5) * 0.18 for k, v in enumerate(k_field)]
        fog_d = ink.fill([0.5 - v for v in k_field], 0.0, min_len=cell * 0.3)
        edge_d = ink.rule(k_field, 0.5, min_len=cell * 0.3)
        if fog_d:
            body.append(f'<path d="{fog_d}" fill="{pal["fog"]}" fill-opacity="{FOG_ALPHA[dark]}" fill-rule="evenodd"/>')
        if edge_d:
            body.append(f'<path d="{edge_d}" fill="none" stroke="{pal["shore"]}" stroke-width="1" stroke-dasharray="2 4" '
                        f'stroke-opacity="0.7"/>')

    sites = _sites(world, view, known_set, dungeons)
    zones = [z for z in sorted(world.zones.values(), key=lambda z: (z.y, z.x)) if visible(z)]
    for s in sites:
        s["x"], s["y"] = ox + (s["zx"] - view.x0 + 0.5) * cell, oy + (s["zy"] - view.y0 + 0.5) * cell
    mk = look["mark"]
    radius = {k: v * mk for k, v in {"city": 12, "town": 7, "village": 5, "dungeon": 9}.items()}
    obstacles = [(s["x"] - radius[s["kind"]] - 3, s["y"] - radius[s["kind"]] - 3,
                  s["x"] + radius[s["kind"]] + 3, s["y"] + radius[s["kind"]] + 3) for s in sites]
    weight_for = {"city": 700, "town": 600, "village": 400, "dungeon": 600}
    map_box = (ox + 2, oy + 2, ox + map_w - 2, oy + map_h - 2)

    def inside(box) -> bool:
        return not (box[0] < map_box[0] or box[2] > map_box[2] or box[1] < map_box[1] or box[3] > map_box[3])

    # --- the route: a highlighted path through the zone centres, under the markers ---
    route_ids = [zid for zid in (route or []) if zid in world.zones]
    route_pts = []
    for zid in route_ids:
        p = zone_xy(world.zones[zid])
        if not route_pts or p != route_pts[-1]:
            route_pts.append(p)
    route_bits = []
    if route_pts:
        smooth_pts = chaikin(route_pts, False, 2)
        d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in smooth_pts)
        rc = pal["route"]
        if len(route_pts) > 1:
            route_bits.append(f'<path d="{d}" fill="none" stroke="{bg}" stroke-opacity="0.75" stroke-width="8" '
                              f'stroke-linecap="round" stroke-linejoin="round"/>')
            route_bits.append(f'<path d="{d}" fill="none" stroke="{rc}" stroke-width="3" stroke-linecap="round" '
                              f'stroke-linejoin="round" stroke-dasharray="1 0"/>')
            for (ax, ay), (bx, by) in zip(route_pts, route_pts[1:]):       # an arrow on each leg, pointing the way
                if math.hypot(bx - ax, by - ay) < 16:
                    continue
                ang = math.degrees(math.atan2(by - ay, bx - ax))
                route_bits.append(f'<path transform="translate({(ax + bx) / 2:.1f} {(ay + by) / 2:.1f}) rotate({ang:.0f})" '
                                  f'd="M-4 -5L3 0L-4 5" fill="none" stroke="{bg}" stroke-width="4.5" stroke-linejoin="round" stroke-linecap="round"/>'
                                  f'<path transform="translate({(ax + bx) / 2:.1f} {(ay + by) / 2:.1f}) rotate({ang:.0f})" '
                                  f'd="M-4 -5L3 0L-4 5" fill="none" stroke="{rc}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
            ex, ey = route_pts[-1]
            px, py = route_pts[-2]
            ang = math.degrees(math.atan2(ey - py, ex - px))
            route_bits.append(f'<path transform="translate({ex:.1f} {ey:.1f}) rotate({ang:.0f})" d="M-9 -8L9 0L-9 8Z" '
                              f'fill="{rc}" stroke="{bg}" stroke-width="2" stroke-linejoin="round"/>')
        sx_, sy_ = route_pts[0]
        route_bits.append(f'<circle cx="{sx_:.1f}" cy="{sy_:.1f}" r="6" fill="{bg}" stroke="{rc}" stroke-width="3"/>')

    route_boxes = []     # labels keep off the route if there is any other place to go
    for (ax, ay), (bx, by) in zip(route_pts, route_pts[1:]):
        steps = max(1, int(math.hypot(bx - ax, by - ay) // 8))
        for k in range(steps + 1):
            px, py = ax + (bx - ax) * k / steps, ay + (by - ay) * k / steps
            route_boxes.append((px - 5, py - 5, px + 5, py + 5))

    # --- labels: placed one at a time, clear of the markers and of each other when there is room ---
    labels = []
    for s in sorted(sites, key=lambda s: (LABEL_PRIORITY.get(s["kind"], 9), s["y"], s["x"])):
        kind, x, y = s["kind"], s["x"], s["y"]
        r = radius[kind]
        size = look["size"][kind]
        d = r * 0.7 + 4
        spots = (("start", x + r + 5, y + 4), ("end", x - r - 5, y + 4), ("middle", x, y - r - 5), ("middle", x, y + r + size + 3),
                 ("start", x + d, y - d), ("start", x + d, y + d + size - 4), ("end", x - d, y - d), ("end", x - d, y + d + size - 4))
        for avoid_route in (True, False):
            placed = False
            for anchor, lx, ly in spots:
                box = _text_box(lx, ly, s["name"], size, anchor)
                if not inside(box) or any(_overlap(box, o) for o in obstacles):
                    continue
                if avoid_route and any(_overlap(box, o) for o in route_boxes):
                    continue
                obstacles.append(box)
                labels.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="{size}" '
                              f'font-weight="{weight_for[kind]}">{esc(s["name"])}</text>')
                placed = True
                break
            if placed:
                break

    # --- feature names: below the settlements in priority, at the feature's anchor ---
    feature_texts, feature_defs = [], []
    zoom = look["size"]["village"] / 10
    for n, (f, label_ok) in enumerate(sorted(seen_features, key=lambda t: (FEATURE_LABEL_ORDER.get(t[0].kind, 9), t[0].id))):
        if not label_ok:
            continue
        if view.scale == "world" and len(_feature_zones(world, f)) < WORLD_LABEL_MIN_ZONES:
            continue       # too small to name on the whole map (the region view names it, and so does the list)
        st = FEATURE_STYLE.get(f.kind, FEATURE_FALLBACK)
        size, spacing = st["size"] * zoom, st["spacing"]
        text = f.title.upper() if st["caps"] else f.title
        glyph = 0.70 if st["caps"] else 0.58     # capitals are wider; the box must not understate them
        width = len(text) * (size * glyph + spacing)
        anchor_zone = world.zones[f.anchor]
        ax, ay = zone_xy(anchor_zone)
        attrs = (f'font-size="{size:.1f}" font-weight="{st["weight"]}"' + (' font-style="italic"' if st["italic"] else "")
                 + (f' letter-spacing="{spacing}"' if spacing else "") + f' fill="{pal[st["colour"]]}"')
        data = f'data-feature="{esc(f.id)}" data-kind="{esc(f.kind)}" data-zone="{esc(f.anchor)}"'
        title = f"<title>{esc(f.title)}, a {FEATURE_WORD.get(f.kind, esc(f.kind))}</title>"
        course = geometry[f.id]["course"]
        total = 0.0
        if f.kind == "river" and len(course) > 1:
            cum = [0.0]
            for (x1, y1), (x2, y2) in zip(course, course[1:]):
                cum.append(cum[-1] + math.hypot(x2 - x1, y2 - y1))
            total = cum[-1]
        done = False
        if total > width * 1.15:       # text along the river, a little above the line
            t_anchor = min(range(len(course)), key=lambda k: (course[k][0] - ax) ** 2 + (course[k][1] - ay) ** 2)
            t_anchor = cum[t_anchor]
            step = max(width * 0.35, 12)
            shifts = [0.0]
            for k in range(1, int(total / step) + 2):
                shifts += [k * step, -k * step]
            for avoid_route in (True, False):
                for shift in shifts:
                    t0 = t_anchor + shift - width / 2
                    if t0 < 2 or t0 + width > total - 2:
                        continue
                    seg = _slice(course, cum, t0, t0 + width)
                    boxes = []
                    for (x1, y1), (x2, y2) in zip(seg, seg[1:]):
                        for k in range(max(1, int(math.hypot(x2 - x1, y2 - y1) // 6)) + 1):
                            t = k / max(1, int(math.hypot(x2 - x1, y2 - y1) // 6))
                            bx, by = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
                            boxes.append((bx - size * 0.7, by - size * 1.5, bx + size * 0.7, by + size * 0.5))
                    if not all(inside(b) for b in boxes) or any(_overlap(b, o) for b in boxes for o in obstacles):
                        continue
                    if avoid_route and any(_overlap(b, o) for b in boxes for o in route_boxes):
                        continue
                    if seg[-1][0] < seg[0][0]:
                        seg = seg[::-1]            # read left to right
                    pid = f"{uid}-fr{n}"
                    feature_defs.append(f'<path id="{pid}" d="M{"L".join(f"{x:.1f} {y:.1f}" for x, y in seg)}"/>')
                    feature_texts.append(f'<text {attrs} dy="-4" {data}>{title}<textPath href="#{pid}" xlink:href="#{pid}" '
                                         f'startOffset="50%" text-anchor="middle">{esc(text)}</textPath></text>')
                    obstacles.extend(_pad(b, 2) for b in boxes)
                    done = True
                    break
                if done:
                    break
            if done:
                continue
        for avoid_route in (True, False):                        # otherwise level text near the anchor
            for dx, dy in ((0, 0), (0, -0.3), (0, 0.3), (-0.5, 0), (0.5, 0), (-0.5, -0.3), (0.5, -0.3), (-0.5, 0.3), (0.5, 0.3),
                           (0, -0.6), (0, 0.6)):
                lx, ly = ax + dx * cell, ay + dy * cell + size * 0.35
                box = _text_box(lx, ly, text, size, "middle", spacing, glyph)
                if not inside(box) or any(_overlap(box, o) for o in obstacles):
                    continue
                if avoid_route and any(_overlap(box, o) for o in route_boxes):
                    continue
                obstacles.append(_pad(box, 2))
                feature_texts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" {attrs} {data}>{title}{esc(text)}</text>')
                done = True
                break
            if done:
                break

    markers = []
    for s in sorted(sites, key=lambda s: (s["y"], s["x"])):
        kind, status, name = s["kind"], s["status"], s["name"]
        data = (f'data-zone="{esc(s["zone"])}" data-kind="{kind}" data-region="{esc(s["region"])}"'
                + (f' data-status="{esc(status)}"' if status else ""))
        shape, title = _marker_shape(pal, kind, status), s["label"]
        markers.append(f'<g transform="translate({s["x"]:.1f} {s["y"]:.1f}) scale({mk})" class="topo-marker" {data}>'
                       f'<title>{esc(title)}</title>{shape}</g>')

    # --- region names: large, quiet, spaced out ---
    region_texts = []
    size, spacing = look["region"], 3.0
    shown = sorted({z.region for z in zones})
    for rid in shown:
        region = world.regions.get(rid)
        if region is None:
            continue
        mine = [z for z in zones if z.region == rid]
        cx, cy = region.centre
        cz = [z for z in mine if (z.x, z.y) == (cx, cy)]
        if cz:
            px, py = zone_xy(cz[0])
        else:
            px, py = sum(zone_xy(z)[0] for z in mine) / len(mine), sum(zone_xy(z)[1] for z in mine) / len(mine)
        text = region.name.upper()
        best = None
        for dx, dy in ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0), (0, -2), (0, 2), (-2, 0), (2, 0), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            lx, ly = px + dx * cell * 0.9, py + dy * cell * 0.62 + 4
            box = _text_box(lx, ly, text, size, "middle", spacing)
            if inside(box) and not any(_overlap(box, o) for o in obstacles + route_boxes):
                best = (lx, ly, box)
                break
        if best is None:
            best = (min(max(px, map_box[0] + 60), map_box[2] - 60), py + 4, None)
        if best[2] is not None:
            obstacles.append(best[2])
        region_texts.append(f'<text x="{best[0]:.1f}" y="{best[1]:.1f}" text-anchor="middle">{esc(text)}</text>')

    # --- zone captions (region view): the terrain of each zone, in the corner, where there is room ---
    captions = []
    if view.scale == "region" and zone_captions:
        for z in zones:
            zx0, zy1 = ox + (z.x - view.x0) * cell, oy + (z.y - view.y0 + 1) * cell
            text = z.terrain
            box = _text_box(zx0 + 5, zy1 - 6, text, 9.5, "start")
            if inside(box) and not any(_overlap(box, o) for o in obstacles + route_boxes):
                obstacles.append(box)
                captions.append(f'<text x="{zx0 + 5:.1f}" y="{zy1 - 6:.1f}">{esc(text)}</text>')

    text_halo = f'stroke="{halo}" stroke-width="3.2" stroke-linejoin="round" paint-order="stroke"'
    if captions:
        body.append(f'<g font-family="{FONT_MONO}" font-size="9.5" fill="{pal["label_dim"]}" {text_halo} '
                    f'class="topo-captions">{"".join(captions)}</g>')
    if route_bits:
        body.append(f'<g class="topo-route" data-zones="{esc(" ".join(route_ids))}">{"".join(route_bits)}</g>')
    if region_texts:
        body.append(f'<g font-family="{FONT_MONO}" font-size="{size}" font-weight="600" letter-spacing="3" fill="{pal["label_dim"]}" '
                    f'{text_halo} class="topo-regions">{"".join(region_texts)}</g>')
    if feature_texts:
        body.append(f'<g font-family="{FONT_SANS}" {text_halo} class="topo-features">{"".join(feature_texts)}</g>')
    body.append(f'<g class="topo-markers">{"".join(markers)}</g>')
    body.append(f'<g font-family="{FONT_SANS}" fill="{pal["label"]}" {text_halo} class="topo-labels">{"".join(labels)}</g>')

    # --- frame, ticks, caption and legend (outside the clip) ---
    x0, y0, x1, y1 = ox, oy, ox + map_w, oy + map_h
    poly = _frame_polygon(x0, y0, x1, y1)
    step = 1 if view.w <= 12 else 5
    ticks = "".join(f"M{ox + k * cell} {y0 - 4}v4M{ox + k * cell} {y1}v4" for k in range(0, view.w + 1, step)) + \
        "".join(f"M{x0 - 4} {oy + k * cell}h4M{x1} {oy + k * cell}h4" for k in range(0, view.h + 1, step))
    here = f"{esc(world.regions[view.region].name.upper())} · " if view.region and view.region in world.regions else ""
    chrome = [
        f'<polygon points="{poly}" fill="none" stroke="{pal["frame"]}" stroke-width="1.6" stroke-linejoin="miter"/>',
        f'<path d="{ticks}" stroke="{pal["frame"]}" stroke-opacity="0.7" stroke-width="1" fill="none"/>',
        f'<text x="{x0}" y="{y0 - 10}" font-family="{FONT_MONO}" font-size="11" font-weight="600" letter-spacing="1.5" fill="{pal["label_dim"]}">'
        f'<tspan fill="{pal["frame"]}">//</tspan> {esc(pal["title"].upper())} · {here}{esc(str(world.seed).upper())} · {view.w}x{view.h}</text>',
    ]
    if legend:
        present = {(s["kind"], s["status"]) for s in sites}
        chrome.append(_legend(pal, x0, y1 + 12, present, bg, uid, known_set is not None, bool(route_pts),
                              (bool(rivers), bool(outlines)) if features else None))

    # --- the document ---
    counts = {}
    for s in sites:
        counts[s["kind"]] = counts.get(s["kind"], 0) + 1
    parts = [f"{n} {kind if n == 1 else kind + 's'}" for kind, n in sorted(counts.items())]
    n_regions = len(shown)
    if view.scale == "region":
        rname = world.regions[view.region].name if view.region in world.regions else view.region
        subject = (f"A zoomed topographic map of the {rname} region, {view.w} by {view.h} zones, with the edges of its "
                   f"neighbours")
        title = f"Map of {rname}, {esc(world.seed)} ({pal['title']} palette)"
    else:
        subject = f"A topographic map of {view.w} by {view.h} zones, with the borders of {n_regions} regions"
        title = f"Map of the realm, {esc(world.seed)} ({pal['title']} palette)"
    desc = (f"{subject}, with contour lines, water, forest and marsh. It marks " + (", ".join(parts) if parts else "no places")
            + (f". It names {len(feature_texts)} land features: " + ", ".join(sorted({f.title for f, ok in seen_features if ok}))
               if feature_texts else "")
            + (f". {len(known_set)} zones are known to the viewer; the rest is fogged" if known_set is not None else "")
            + (f". A route of {len(route_ids)} zones is highlighted, from {route_ids[0]} to {route_ids[-1]}" if len(route_ids) > 1 else "")
            + ". Each marker carries its name; the same places are listed beside the map.")
    if min_width == "auto":
        min_w = round(total_w * min(1.0, MIN_LABEL_PX / look["size"]["village"]))
    else:
        min_w = int(min_width) if min_width else 0
    min_css = f"min-width:{min_w}px;" if min_w else ""
    fx, fy, fw, fh = ox / total_w, oy / total_h, map_w / total_w, map_h / total_h
    xlink = ' xmlns:xlink="http://www.w3.org/1999/xlink"' if feature_defs else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg"{xlink} viewBox="0 0 {total_w} {total_h}" preserveAspectRatio="xMidYMin meet" '
            f'role="img" aria-labelledby="{uid}-title {uid}-desc" class="topo-map" data-palette="{palette}" data-scale="{view.scale}" '
            f'data-map="{fx:.4f} {fy:.4f} {fw:.4f} {fh:.4f}" '
            f'style="display:block;width:100%;{min_css}height:auto;background:{bg}">'
            f'<title id="{uid}-title">{title}</title><desc id="{uid}-desc">{esc(desc)}</desc>'
            f'<defs><clipPath id="{uid}-clip"><polygon points="{poly}"/></clipPath>{"".join(defs)}{"".join(feature_defs)}</defs>'
            f'<rect width="{total_w}" height="{total_h}" fill="{bg}"/>'
            f'<g clip-path="url(#{uid}-clip)">{"".join(body)}</g>{"".join(chrome)}</svg>')


def embed(svg: str, label: str = "Map") -> str:
    """The SVG in a container that scrolls sideways when the screen is narrower than the map's minimum width (a phone),
    and does nothing on a wide one. The container can take the keyboard's focus so it scrolls with the arrow keys."""
    return (f'<div class="topo-scroll" role="region" aria-label="{esc(label)} (scrolls sideways on a narrow screen)" tabindex="0" '
            f'style="overflow-x:auto;overflow-y:hidden;max-width:100%;overscroll-behavior-x:contain;-webkit-overflow-scrolling:touch">'
            f'{svg}</div>')


def _marker_shape(pal, kind: str, status: str) -> str:
    bg = pal["bg"]
    if kind == "city":
        return (f'<circle r="12" fill="{bg}" fill-opacity="0.8"/><circle r="9.5" fill="none" stroke="{pal["city"]}" stroke-width="1.6"/>'
                f'<circle r="4.6" fill="{pal["city"]}"/>')
    if kind == "town":
        return (f'<rect x="-8" y="-8" width="16" height="16" rx="3" fill="{bg}" fill-opacity="0.8"/>'
                f'<rect x="-5.5" y="-5.5" width="11" height="11" rx="1.5" fill="{pal["town"]}"/>')
    if kind == "village":
        return (f'<circle r="6.5" fill="{bg}" fill-opacity="0.8"/>'
                f'<circle r="3.4" fill="{bg}" stroke="{pal["village"]}" stroke-width="1.8"/>')
    colour = pal["cleared" if status == "cleared" else "collapsed" if status == "collapsed" else "dungeon"]
    diamond = "M0 -9L9 0L0 9L-9 0Z"
    back = f'<path d="M0 -12L12 0L0 12L-12 0Z" fill="{bg}" fill-opacity="0.8"/>'
    if status == "cleared":
        return back + f'<path d="{diamond}" fill="none" stroke="{colour}" stroke-width="2"/>'
    if status == "collapsed":
        return (back + f'<path d="{diamond}" fill="none" stroke="{colour}" stroke-width="1.6" stroke-dasharray="3 2"/>'
                f'<path d="M-3.5 -3.5L3.5 3.5M3.5 -3.5L-3.5 3.5" stroke="{colour}" stroke-width="1.8" stroke-linecap="round"/>')
    return back + f'<path d="{diamond}" fill="{colour}"/><circle r="2.6" fill="{bg}"/>'


def _legend(pal, x, y, present, bg, uid, fogged, routed, feature_keys=None) -> str:
    """The key under the map: one entry per kind of marker that is drawn, then the lines and textures."""
    entries = [("city", "", "City"), ("town", "", "Town"), ("village", "", "Village"),
               ("dungeon", "open", "Dungeon"), ("dungeon", "cleared", "Cleared"), ("dungeon", "collapsed", "Collapsed")]
    kinds = [(k, st, label) for k, st, label in entries
             if k != "dungeon" or any(pk == "dungeon" and (st == ps or (st == "open" and ps not in ("cleared", "collapsed")))
                                      for pk, ps in present)]
    out, cx = [], x + 8
    for kind, st, label in kinds:
        if kind == "city":
            glyph = f'<circle r="7" fill="none" stroke="{pal["city"]}" stroke-width="1.4"/><circle r="3.4" fill="{pal["city"]}"/>'
        elif kind == "town":
            glyph = f'<rect x="-4.5" y="-4.5" width="9" height="9" rx="1.2" fill="{pal["town"]}"/>'
        elif kind == "village":
            glyph = f'<circle r="3" fill="none" stroke="{pal["village"]}" stroke-width="1.6"/>'
        else:
            d = "M0 -7L7 0L0 7L-7 0Z"
            colour = pal["cleared" if st == "cleared" else "collapsed" if st == "collapsed" else "dungeon"]
            if st == "cleared":
                glyph = f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="1.6"/>'
            elif st == "collapsed":
                glyph = (f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="1.4" stroke-dasharray="2.5 1.8"/>'
                         f'<path d="M-2.8 -2.8L2.8 2.8M2.8 -2.8L-2.8 2.8" stroke="{colour}" stroke-width="1.5"/>')
            else:
                glyph = f'<path d="{d}" fill="{colour}"/><circle r="2" fill="{bg}"/>'
        out.append(f'<g transform="translate({cx} {y + 9})">{glyph}</g>'
                   f'<text x="{cx + 12}" y="{y + 13}">{esc(label)}</text>')
        cx += 24 + len(label) * 6.4 + 14
    if routed:
        out.append(f'<g transform="translate({cx} {y + 9})"><path d="M-8 0H5" stroke="{pal["route"]}" stroke-width="3" stroke-linecap="round"/>'
                   f'<path d="M3 -5L10 0L3 5Z" fill="{pal["route"]}"/></g><text x="{cx + 16}" y="{y + 13}">Route</text>')
    row2, cx2, y2 = [], x + 8, y + 27

    def start_row(baseline):
        nonlocal cx2, y2
        cx2, y2 = x + 8, baseline

    def item(glyph, label, width):
        nonlocal cx2
        row2.append(f'<g transform="translate({cx2} {y2 - 4})">{glyph}</g><text x="{cx2 + 30}" y="{y2}">{esc(label)}</text>')
        cx2 += 30 + width + 16

    item(f'<path d="M0 -3H22" stroke="{pal["contour"]}" stroke-width="0.8"/><path d="M0 3H22" stroke="{pal["index"]}" stroke-width="1.4"/>',
         f"Contours, heavier every {INDEX_EVERY}th", 170)
    item(f'<rect y="-5" width="22" height="10" rx="2" fill="{pal["water"]}" stroke="{pal["shore"]}" stroke-width="1.3"/>', "Water", 34)
    item(f'<rect y="-5" width="22" height="10" fill="url(#{uid}-wood)"/>', "Forest", 38)
    item(f'<rect y="-5" width="22" height="10" fill="url(#{uid}-wet)"/>', "Marsh", 36)
    item(f'<path d="M0 0H22" stroke="{pal["border"]}" stroke-width="1.2" stroke-dasharray="5 4"/>', "Region border", 76)
    if fogged:
        item(f'<rect y="-5" width="22" height="10" fill="{pal["fog"]}" stroke="{pal["shore"]}" stroke-dasharray="2 3" stroke-opacity="0.8"/>',
             "Not yet explored", 90)
    if feature_keys is not None:      # a third row: what the land features look like
        start_row(y + 45)
        if feature_keys[0]:
            item(f'<path d="M0 0H22" stroke="{pal["shore"]}" stroke-opacity="0.65" stroke-width="4.6" stroke-linecap="round"/>'
                 f'<path d="M0 0H22" stroke="{pal["water"]}" stroke-width="2.8" stroke-linecap="round"/>', "River", 34)
        if feature_keys[1]:
            item(f'<path d="M0 0H22" stroke="{pal["label_dim"]}" stroke-opacity="0.55" stroke-width="1.2" stroke-dasharray="1.5 3.5" stroke-linecap="round"/>',
                 "Outline of hills, woods, marshes and mountains", 250)
        item(f'<text font-style="italic" y="4" fill="{pal["label_water"]}">Aa</text>', "Water and woods in italics, hills and ranges in small type", 250)
    return (f'<g font-family="{FONT_SANS}" font-size="11" fill="{pal["label"]}">{"".join(out)}</g>'
            f'<g font-family="{FONT_SANS}" font-size="11" fill="{pal["label_dim"]}">{"".join(row2)}</g>')


def debug_height_svg(world, samples_per_zone: int = 4, cell: int = 30) -> str:
    """The raw height field as a grey-and-colour image with the contour levels over it, for looking at the generator.
    Blue is below the water level, then green to white as the ground rises."""
    field, h = build_heights(world, samples_per_zone)
    nx, ny, spz = field.nx, field.ny, samples_per_zone
    step = cell / spz
    rects = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            v = h[j * nx + i]
            if v < WATER_LEVEL:
                t = max(0.0, min(1.0, v / WATER_LEVEL))
                colour = f"rgb({int(10 + 20 * t)},{int(40 + 60 * t)},{int(110 + 90 * t)})"
            else:
                t = max(0.0, min(1.0, (v - WATER_LEVEL) / (1.0 - WATER_LEVEL)))
                colour = f"rgb({int(40 + 215 * t)},{int(110 + 130 * t)},{int(60 + 190 * t)})"
            rects.append(f'<rect x="{i * step:.2f}" y="{j * step:.2f}" width="{step + 0.4:.2f}" height="{step + 0.4:.2f}" fill="{colour}"/>')
    lines = "".join(path_data(march(h, nx, ny, lv), step, 0, 0) for lv in (WATER_LEVEL, 0.5, 0.75))
    w, ht = field.width * cell, field.height * cell
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {ht}" role="img" aria-label="Height field, for debugging" '
            f'style="display:block;width:100%;height:auto">{"".join(rects)}'
            f'<path d="{lines}" fill="none" stroke="#000" stroke-opacity="0.55" stroke-width="0.8"/></svg>')
