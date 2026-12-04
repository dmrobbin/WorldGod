"""The topographic map: the world drawn as a scan of contour lines, in SVG, from the world's zones.

World in, SVG string out. Nothing here touches the simulation, and nothing is random except the world's seed, so the
same world always draws the same map.

How it works:
  1. Each zone gets a height from its terrain (TERRAIN below), a little jitter, and a roughness.
  2. The zone heights are smoothed across zone borders onto a finer grid of samples (several per zone), and seeded
     value noise adds detail, more of it on rough ground such as mountains.
  3. Marching squares turns the grid into contour lines (and into filled shapes for water, forest, marsh, hypsometric
     tint, hillshade, the fog of what the viewer does not know, and the borders between regions). Every line is joined
     into paths, smoothed with Chaikin's corner cutting and simplified with Douglas-Peucker.
  4. Markers, labels (with a halo, placed so they do not overlap where there is room), a legend and a frame go on top.

Palettes are plain data (PALETTES). Every text and marker colour is checked against its background for WCAG AA in
tests/test_topomap.py.
"""
from __future__ import annotations

import hashlib
import html
import math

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

SCALES = {"world": CELL}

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
PALETTES = {
    # The default: a scan from the System. Dark glass, cool cyan lines, amber for danger.
    "scan": {
        "title": "System scan",
        "dark": True,
        "bg": "#07121a", "grid": "#0e2733", "frame": "#2a8ea3",
        "water": "#0a3a4d", "shore": "#86f2ff", "bathy": "#1f7d96",
        "contour": "#2d93a8", "index": "#4fc3d6", "tint": "#35b9cd",
        "wood": "#3aa58c", "wet": "#5aa3bb",
        "shade_light": "#c8f6ff", "shade_dark": "#01070b",
        "border": "#9bc7d3", "fog": "#050d13",
        "label": "#e8fbff", "label_dim": "#8fcad8", "halo": "#07121a",
        "city": "#f2feff", "town": "#7ff0ff", "village": "#7ff0ff",
        "dungeon": "#ffb347", "cleared": "#8fe3a2", "collapsed": "#ff7a8c",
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
    """A grid of samples over the zones. Sample (i, j) sits at (i / spz, j / spz) in zone units, so the grid spans the
    whole map corner to corner. Values are stored row by row in flat lists."""

    def __init__(self, width: int, height: int, spz: int):
        self.width, self.height, self.spz = width, height, spz
        self.nx, self.ny = width * spz + 1, height * spz + 1


def _kernel(n_samples: int, n_zones: int, spz: int, radius: float):
    """For each sample along one axis: the zones near enough to count and their weights (a biweight bump)."""
    out = []
    for i in range(n_samples):
        pos = i / spz
        row = []
        for z in range(max(0, int(pos - radius)), min(n_zones, int(pos + radius) + 2)):
            d = abs(pos - (z + 0.5)) / radius
            if d < 1.0:
                w = (1.0 - d * d) ** 2
                row.append((z, w))
        out.append(row)
    return out


def smooth(grid: list[list[float | None]], field: Field, radius: float = KERNEL_RADIUS, default: float = 0.0) -> list[float]:
    """Spread per-zone values (grid[y][x], None for no zone) onto the sample grid, blended across zone borders."""
    kx = _kernel(field.nx, field.width, field.spz, radius)
    ky = _kernel(field.ny, field.height, field.spz, radius)
    # pass 1: along x, for each zone row
    mid = []
    for zy in range(field.height):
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
        mid.append((out_v, out_w))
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


def _zone_grid(world, fn):
    width = max(z.x for z in world.zones.values()) + 1
    height = max(z.y for z in world.zones.values()) + 1
    grid = [[None] * width for _ in range(height)]
    for zone in world.zones.values():
        grid[zone.y][zone.x] = fn(zone)
    return grid, width, height


def build_heights(world, spz: int = 6) -> tuple[Field, list[float]]:
    """The height of the land at every sample: terrain, smoothed, plus seeded detail. Roughly 0..1."""
    seed = seed_int(world.seed)
    grid_h, width, height = _zone_grid(
        world, lambda z: TERRAIN.get(z.terrain, FALLBACK_TERRAIN)[0]
        + (_lattice(z.x, z.y, seed ^ 0x5bd1) - 0.5) * 0.10)
    grid_r, _, _ = _zone_grid(world, lambda z: TERRAIN.get(z.terrain, FALLBACK_TERRAIN)[1])
    field = Field(width, height, spz)
    base = smooth(grid_h, field, default=FALLBACK_TERRAIN[0])
    rough = smooth(grid_r, field, default=FALLBACK_TERRAIN[1])
    heights = []
    nx = field.nx
    for k, b in enumerate(base):
        x, y = (k % nx) / spz, (k // nx) / spz
        # broad swells that break up the zone grid, then finer detail that grows with roughness
        swell = fbm(x * 0.55, y * 0.55, seed + 11, 2)
        detail = fbm(x * 1.7, y * 1.7, seed + 23, 3)
        r = rough[k]
        heights.append(b + swell * 0.16 + detail * 0.20 * r)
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
# The map
# ---------------------------------------------------------------------------------------------------------------------

def esc(value) -> str:
    return html.escape(str(value), quote=True)


def _cover_grid(world, kind):
    return _zone_grid(world, lambda z: 1.0 if COVER.get(z.terrain) == kind else 0.0)[0]


def _overlap(a, b) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _text_box(x, y, text, size, anchor, spacing=0.0):
    width = len(text) * (size * 0.58 + spacing)
    if anchor == "middle":
        x0 = x - width / 2
    elif anchor == "end":
        x0 = x - width
    else:
        x0 = x
    return (x0 - 2, y - size, x0 + width + 2, y + size * 0.3)


def topo_svg(world, palette: str = "scan", scale: str = "world", known=None, samples_per_zone: int = 6,
             legend: bool = True, uid: str = "") -> str:
    """The world as a topographic scan, as an SVG string.

    palette: a key of PALETTES. scale: "world" (the only scale so far). known: None to show everything, or a set of
    zone ids the viewer knows; the rest is fogged and its markers and names are left out. samples_per_zone: the grid
    detail (6 is smooth; more is slower). legend: draw the key under the map. uid: a prefix for element ids, needed
    only when two maps share a page and use the same palette."""
    if palette not in PALETTES:
        raise ValueError(f"unknown palette {palette!r}; choose one of {', '.join(PALETTES)}")
    if scale not in SCALES:
        raise ValueError(f"unknown scale {scale!r}; choose one of {', '.join(SCALES)}")
    pal = PALETTES[palette]
    dark = pal["dark"]
    uid = uid or f"topo-{palette}"
    cell = SCALES[scale]
    spz = max(2, int(samples_per_zone))

    if not world.zones:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 120" role="img" aria-labelledby="{uid}-t">'
                f'<title id="{uid}-t">Map of the realm: nothing mapped yet</title>'
                f'<rect width="320" height="120" fill="{pal["bg"]}"/>'
                f'<text x="160" y="64" text-anchor="middle" font-family="{FONT_SANS}" font-size="14" '
                f'fill="{pal["label_dim"]}">No map yet</text></svg>')

    field, h = build_heights(world, spz)
    nx, ny = field.nx, field.ny
    sx = cell / spz                      # pixels per sample
    pad_l, pad_r, pad_t = 16, 16, 30
    pad_b = 50 if legend else 18
    ox, oy = pad_l, pad_t
    map_w, map_h = field.width * cell, field.height * cell
    total_w, total_h = map_w + pad_l + pad_r, map_h + pad_t + pad_b
    seed = seed_int(world.seed)
    known_set = None if known is None else set(known)

    def rule(field_values, level, **kw) -> str:
        return path_data(march(field_values, nx, ny, level), sx, ox, oy, **kw)

    def fill(field_values, level=0.0, **kw) -> str:
        return path_data(march_filled(field_values, nx, ny, level), sx, ox, oy, **kw)

    defs = [
        f'<clipPath id="{uid}-clip"><rect x="{ox}" y="{oy}" width="{map_w}" height="{map_h}"/></clipPath>',
        f'<pattern id="{uid}-wood" width="8" height="8" patternUnits="userSpaceOnUse">'
        f'<circle cx="2" cy="2" r="0.9" fill="{pal["wood"]}"/><circle cx="6" cy="6" r="0.9" fill="{pal["wood"]}"/></pattern>',
        f'<pattern id="{uid}-wet" width="9" height="7" patternUnits="userSpaceOnUse">'
        f'<path d="M1 2h4M5 5.5h3" stroke="{pal["wet"]}" stroke-width="0.9" stroke-linecap="round" fill="none"/></pattern>',
    ]
    body: list[str] = []

    # --- the ground: grid, water, hypsometric tint, texture, hillshade ---
    body.append(f'<rect x="{ox}" y="{oy}" width="{map_w}" height="{map_h}" fill="{pal["bg"]}"/>')
    grid_d = "".join(f"M{ox + k * cell} {oy}v{map_h}" for k in range(1, field.width)) + \
        "".join(f"M{ox} {oy + k * cell}h{map_w}" for k in range(1, field.height))
    body.append(f'<path d="{grid_d}" stroke="{pal["grid"]}" stroke-width="0.6" fill="none"/>')

    water = [WATER_LEVEL - v for v in h]
    water_d = fill(water, 0.0, min_len=cell * 0.35)
    if water_d:
        body.append(f'<path d="{water_d}" fill="{pal["water"]}" fill-rule="evenodd"/>')
    tint_d = [fill([v - lv for v in h], 0.0, min_len=cell * 0.5, rounds=1, eps=0.3) for lv in TINT_LEVELS]
    tint = "".join(f'<path d="{d}" fill-rule="evenodd"/>' for d in tint_d if d)
    if tint:
        body.append(f'<g fill="{pal["tint"]}" fill-opacity="{TINT_ALPHA[dark]}">{tint}</g>')
    for kind, label in (("wood", "wood"), ("wet", "wet")):
        cover = smooth(_cover_grid(world, kind), field, radius=1.05)
        cover = [c + fbm((k % nx) / spz * 1.3, (k // nx) / spz * 1.3, seed + 31 + len(kind)) * 0.45 - (0.06 if kind == "wet" else 0)
                 for k, c in enumerate(cover)]
        # cover is not drawn on water
        cover = [c if v > WATER_LEVEL + 0.01 else -1.0 for c, v in zip(cover, h)] if kind == "wood" else cover
        d = fill(cover, 0.5, min_len=cell * 0.6)
        if d:
            body.append(f'<path d="{d}" fill="url(#{uid}-{kind})" fill-rule="evenodd" opacity="{0.85 if dark else 0.9}"/>')

    # hillshade: light from the north-west, as lit and shadowed bands
    shade = [0.0] * (nx * ny)
    for j in range(1, ny - 1):
        for i in range(1, nx - 1):
            k = j * nx + i
            gx = (h[k + 1] - h[k - 1]) * spz * 0.5
            gy = (h[k + nx] - h[k - nx]) * spz * 0.5
            shade[k] = (gx + gy) * 0.7071
    light_a, dark_a = SHADE_ALPHA[dark]
    lit = fill(shade, SHADE_LEVEL, min_len=cell * 0.3, rounds=1, eps=0.3)
    shadow = fill([-s for s in shade], SHADE_LEVEL, min_len=cell * 0.3, rounds=1, eps=0.3)
    if lit:
        body.append(f'<path d="{lit}" fill="{pal["shade_light"]}" fill-opacity="{light_a}" fill-rule="evenodd"/>')
    if shadow:
        body.append(f'<path d="{shadow}" fill="{pal["shade_dark"]}" fill-opacity="{dark_a}" fill-rule="evenodd"/>')

    # --- contour lines ---
    minor, index, bathy = [], [], []
    levels = [round(CONTOUR_STEP * k, 4) for k in range(1, int(1.0 / CONTOUR_STEP))]
    lo, hi = min(h), max(h)
    for k, lv in enumerate(levels, start=1):
        if lv < lo or lv > hi or abs(lv - WATER_LEVEL) < 1e-6:
            continue
        d = rule(h, lv, min_len=cell * 0.3)
        if not d:
            continue
        if lv < WATER_LEVEL:
            bathy.append(d)
        elif k % INDEX_EVERY == 0:
            index.append(d)
        else:
            minor.append(d)
    if bathy:
        body.append(f'<path d="{"".join(bathy)}" fill="none" stroke="{pal["bathy"]}" stroke-width="0.7" stroke-linejoin="round"/>')
    if minor:
        body.append(f'<path d="{"".join(minor)}" fill="none" stroke="{pal["contour"]}" stroke-width="0.7" '
                    f'stroke-opacity="0.8" stroke-linejoin="round"/>')
    if index:
        body.append(f'<path d="{"".join(index)}" fill="none" stroke="{pal["index"]}" stroke-width="1.25" '
                    f'stroke-linejoin="round"/>')
    shore = rule(h, WATER_LEVEL, min_len=cell * 0.35)
    if shore:
        body.append(f'<path d="{shore}" fill="none" stroke="{pal["shore"]}" stroke-width="1.5" stroke-linejoin="round"/>')

    # --- region borders: the 50% line of each region's smoothed share of the ground ---
    region_ids = sorted({z.region for z in world.zones.values()})
    border_d = []
    if len(region_ids) > 1:
        for rid in region_ids:
            share = smooth(_zone_grid(world, lambda z, r=rid: 1.0 if z.region == r else 0.0)[0], field, radius=0.9)
            share = [s + (value_noise((k % nx) / spz * 1.6, (k // nx) / spz * 1.6, seed + 47) - 0.5) * 0.10
                     for k, s in enumerate(share)]
            d = rule(share, 0.5, min_len=cell * 0.8)
            if d:
                border_d.append(d)
    if border_d:
        body.append(f'<path d="{"".join(border_d)}" fill="none" stroke="{pal["border"]}" stroke-width="1.1" '
                    f'stroke-dasharray="5 4" stroke-opacity="0.75" stroke-linejoin="round"/>')

    # --- fog: what the viewer does not know ---
    if known_set is not None:
        k_grid = _zone_grid(world, lambda z: 1.0 if z.id in known_set else 0.0)[0]
        k_field = smooth(k_grid, field, radius=0.8)
        k_field = [v + (value_noise((k % nx) / spz * 2.0, (k // nx) / spz * 2.0, seed + 59) - 0.5) * 0.18
                   for k, v in enumerate(k_field)]
        unknown = [0.5 - v for v in k_field]
        fog_d = fill(unknown, 0.0, min_len=cell * 0.3)
        edge_d = rule(k_field, 0.5, min_len=cell * 0.3)
        if fog_d:
            body.append(f'<path d="{fog_d}" fill="{pal["fog"]}" fill-opacity="{FOG_ALPHA[dark]}" fill-rule="evenodd"/>')
        if edge_d:
            body.append(f'<path d="{edge_d}" fill="none" stroke="{pal["shore"]}" stroke-width="1" stroke-dasharray="2 4" '
                        f'stroke-opacity="0.7"/>')

    # --- markers ---
    def zone_xy(zone):
        return ox + (zone.x + 0.5) * cell, oy + (zone.y + 0.5) * cell

    def visible(zone) -> bool:
        return known_set is None or zone.id in known_set

    by_zone = {s.zone: s for s in world.settlements.values()}
    zones = sorted(world.zones.values(), key=lambda z: (z.y, z.x))
    sites = []   # (priority, kind, x, y, name, zone, status)
    for zone in zones:
        if not visible(zone):
            continue
        x, y = zone_xy(zone)
        if zone.settlement or zone.id in by_zone:
            s = by_zone.get(zone.id)
            kind = zone.settlement or (s.kind if s else "village")
            name = s.name if s else kind.title()
            sites.append(({"city": 0, "town": 1}.get(kind, 3), kind, x, y, name, zone.id, ""))
        if zone.dungeon:
            d = world.dungeons.get(zone.dungeon)
            status = d.status if d else "open"
            name = f"{(d.theme if d else 'dungeon').replace('_', ' ').title()}" + (f", rank {d.rank}" if d and d.rank else "")
            sites.append((2, "dungeon", x, y, name, zone.id, status))

    radius = {"city": 12, "town": 7, "village": 5, "dungeon": 9}
    obstacles = [(x - radius[k] - 3, y - radius[k] - 3, x + radius[k] + 3, y + radius[k] + 3) for _, k, x, y, *_ in sites]
    marks, labels = [], []
    size_for = {"city": 12, "town": 11, "village": 10, "dungeon": 10}
    weight_for = {"city": 700, "town": 600, "village": 400, "dungeon": 600}
    map_box = (ox + 2, oy + 2, ox + map_w - 2, oy + map_h - 2)

    for prio, kind, x, y, name, zid, status in sorted(sites, key=lambda s: (s[0], s[3], s[2])):
        r = radius[kind]
        text = name
        size = size_for[kind]
        placed = None
        for anchor, lx, ly in (("start", x + r + 5, y + 4), ("end", x - r - 5, y + 4),
                               ("middle", x, y - r - 5), ("middle", x, y + r + size + 3)):
            box = _text_box(lx, ly, text, size, anchor)
            if box[0] < map_box[0] or box[2] > map_box[2] or box[1] < map_box[1] or box[3] > map_box[3]:
                continue
            if any(_overlap(box, o) for o in obstacles):
                continue
            placed = (anchor, lx, ly, box)
            break
        if placed:
            obstacles.append(placed[3])
            anchor, lx, ly, _ = placed
            labels.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="{size}" '
                          f'font-weight="{weight_for[kind]}">{esc(text)}</text>')

    halo, bg = pal["halo"], pal["bg"]
    for prio, kind, x, y, name, zid, status in sorted(sites, key=lambda s: (s[3], s[2])):
        data = f'data-zone="{esc(zid)}" data-kind="{kind}"' + (f' data-status="{esc(status)}"' if status else "")
        if kind == "city":
            shape = (f'<circle r="12" fill="{bg}" fill-opacity="0.8"/><circle r="9.5" fill="none" stroke="{pal["city"]}" stroke-width="1.6"/>'
                     f'<circle r="4.6" fill="{pal["city"]}"/>')
            title = f"{name}, a city"
        elif kind == "town":
            shape = (f'<rect x="-8" y="-8" width="16" height="16" rx="3" fill="{bg}" fill-opacity="0.8"/>'
                     f'<rect x="-5.5" y="-5.5" width="11" height="11" rx="1.5" fill="{pal["town"]}"/>')
            title = f"{name}, a town"
        elif kind == "village":
            shape = (f'<circle r="6.5" fill="{bg}" fill-opacity="0.8"/>'
                     f'<circle r="3.4" fill="{bg}" stroke="{pal["village"]}" stroke-width="1.8"/>')
            title = f"{name}, a village"
        else:
            colour = pal.get({"cleared": "cleared", "collapsed": "collapsed"}.get(status, "dungeon"))
            diamond = "M0 -9L9 0L0 9L-9 0Z"
            back = f'<path d="M0 -12L12 0L0 12L-12 0Z" fill="{bg}" fill-opacity="0.8"/>'
            if status == "cleared":
                shape = back + f'<path d="{diamond}" fill="none" stroke="{colour}" stroke-width="2"/>'
            elif status == "collapsed":
                shape = (back + f'<path d="{diamond}" fill="none" stroke="{colour}" stroke-width="1.6" stroke-dasharray="3 2"/>'
                         f'<path d="M-3.5 -3.5L3.5 3.5M3.5 -3.5L-3.5 3.5" stroke="{colour}" stroke-width="1.8" stroke-linecap="round"/>')
            else:
                shape = back + f'<path d="{diamond}" fill="{colour}"/><circle r="2.6" fill="{bg}"/>'
            title = f"{name}: a dungeon, {status}"
        marks.append(f'<g transform="translate({x:.1f} {y:.1f})" class="topo-marker" {data}>'
                     f'<title>{esc(title)}</title>{shape}</g>')

    # region names: large, quiet, spaced out; placed clear of the markers and names when there is room
    region_texts = []
    for rid in region_ids:
        region = world.regions.get(rid)
        if region is None:
            continue
        mine = [z for z in zones if z.region == rid and visible(z)]
        if not mine:
            continue
        cx, cy = region.centre
        cz = [z for z in mine if (z.x, z.y) == (cx, cy)]
        if cz:
            px, py = zone_xy(cz[0])
        else:
            px, py = sum(zone_xy(z)[0] for z in mine) / len(mine), sum(zone_xy(z)[1] for z in mine) / len(mine)
        text = region.name.upper()
        size, spacing = 12, 3.0
        best = None
        for dx, dy in ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0), (0, -2), (0, 2), (-2, 0), (2, 0), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            lx, ly = px + dx * cell * 0.9, py + dy * cell * 0.62 + 4
            box = _text_box(lx, ly, text, size, "middle", spacing)
            if box[0] < map_box[0] or box[2] > map_box[2] or box[1] < map_box[1] or box[3] > map_box[3]:
                continue
            if any(_overlap(box, o) for o in obstacles):
                continue
            best = (lx, ly, box)
            break
        if best is None:
            best = (min(max(px, map_box[0] + 60), map_box[2] - 60), py + 4, None)
        if best[2] is not None:
            obstacles.append(best[2])
        region_texts.append(f'<text x="{best[0]:.1f}" y="{best[1]:.1f}" text-anchor="middle">{esc(text)}</text>')

    text_halo = f'stroke="{halo}" stroke-width="3.2" stroke-linejoin="round" paint-order="stroke"'
    if region_texts:
        body.append(f'<g font-family="{FONT_MONO}" font-size="12" font-weight="600" letter-spacing="3" fill="{pal["label_dim"]}" '
                    f'{text_halo} class="topo-regions">{"".join(region_texts)}</g>')
    body.append(f'<g class="topo-markers">{"".join(marks)}</g>')
    body.append(f'<g font-family="{FONT_SANS}" fill="{pal["label"]}" {text_halo} class="topo-labels">{"".join(labels)}</g>')

    # --- frame, corner brackets, caption and legend (outside the clip) ---
    clipped = f'<g clip-path="url(#{uid}-clip)">{"".join(body)}</g>'
    x0, y0, x1, y1 = ox, oy, ox + map_w, oy + map_h
    b = 12
    brackets = (f"M{x0} {y0 + b}V{y0}H{x0 + b}M{x1 - b} {y0}H{x1}V{y0 + b}M{x1} {y1 - b}V{y1}H{x1 - b}"
                f"M{x0 + b} {y1}H{x0}V{y1 - b}")
    ticks = "".join(f"M{ox + k * cell} {y0 - 4}v4M{ox + k * cell} {y1}v4" for k in range(0, field.width + 1, 5)) + \
        "".join(f"M{x0 - 4} {oy + k * cell}h4M{x1} {oy + k * cell}h4" for k in range(0, field.height + 1, 5))
    chrome = [
        f'<rect x="{x0}" y="{y0}" width="{map_w}" height="{map_h}" fill="none" stroke="{pal["frame"]}" stroke-opacity="0.45" stroke-width="1"/>',
        f'<path d="{ticks}" stroke="{pal["frame"]}" stroke-width="1" fill="none"/>',
        f'<path d="{brackets}" stroke="{pal["frame"]}" stroke-width="2.2" fill="none" stroke-linecap="square"/>',
        f'<text x="{x0}" y="{y0 - 10}" font-family="{FONT_MONO}" font-size="11" letter-spacing="1.5" fill="{pal["label_dim"]}">'
        f'{esc(pal["title"].upper())} // {esc(str(world.seed).upper())} // {field.width}x{field.height}</text>',
    ]
    if legend:
        chrome.append(_legend(pal, x0, y1 + 12, sites, bg, uid, known_set is not None))

    # --- the document ---
    counts = {}
    for _, kind, *_ in sites:
        counts[kind] = counts.get(kind, 0) + 1
    parts = [f"{n} {kind if n == 1 else kind + 's'}" for kind, n in sorted(counts.items())]
    desc = (f"A topographic map of {field.width} by {field.height} zones, with contour lines, water, forest and marsh, "
            f"and the borders of {len(region_ids)} regions. It marks " + (", ".join(parts) if parts else "no places")
            + (f". {len(known_set)} zones are known to the viewer; the rest is fogged." if known_set is not None else ".")
            + " Each marker carries its name, and the places are named in the labels.")
    title = f"Map of the realm, {esc(world.seed)} ({pal['title']} palette)"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" role="img" '
            f'aria-labelledby="{uid}-title {uid}-desc" class="topo-map" data-palette="{palette}" '
            f'style="display:block;width:100%;height:auto;background:{pal["bg"]}">'
            f'<title id="{uid}-title">{title}</title><desc id="{uid}-desc">{esc(desc)}</desc>'
            f'<defs>{"".join(defs)}</defs>'
            f'<rect width="{total_w}" height="{total_h}" fill="{pal["bg"]}"/>'
            f'{clipped}{"".join(chrome)}</svg>')


def _legend(pal, x, y, sites, bg, uid, fogged) -> str:
    """The key under the map: one entry per kind of marker that is drawn."""
    kinds = []
    present = {(k, st) for _, k, _, _, _, _, st in sites}
    entries = [("city", "", "City"), ("town", "", "Town"), ("village", "", "Village"),
               ("dungeon", "open", "Dungeon"), ("dungeon", "cleared", "Cleared"), ("dungeon", "collapsed", "Collapsed")]
    for kind, st, label in entries:
        if kind != "dungeon" or any(k == "dungeon" and (st == s or (st == "open" and s not in ("cleared", "collapsed"))) for k, s in present):
            kinds.append((kind, st, label))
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
    # second row: the lines and textures
    row2, cx2, y2 = [], x + 8, y + 27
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
