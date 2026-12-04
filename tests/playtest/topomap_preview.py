"""Draw the topographic map in every palette and view, into reports/topomap_preview.html and one page per view.

Run it:  python tests/playtest/topomap_preview.py [seed]
Then open reports/topomap_preview.html, or screenshot a view (Edge, headless):
  msedge --headless --screenshot=C:\\...\\reports\\topomap_scan.png --window-size=1100,840 file:///.../reports/topomap_view_scan.html

Views written as reports/topomap_view_<name>.html:
  scan, ember, paper     the world in each palette
  fog                    the world with only the area near the capital known
  region_<id>            a region zoomed, with the edges of its neighbours (capital, deepwood, thornpass)
  route                  the world with a route drawn from the capital through Ashford to Thornpass, and fog
  region_route           the capital region with the first leg of that route
  features_world         the world with fixture land features (rivers, hills, mountains, woods, marshes; the demo
                         seed has no lake, so lakes are drawn only in the tests)
  features_<palette>     the same in ember and paper
  features_region        a region with features (Ashford, where a river runs)
  features_fog           the world with features and fog: unknown features hidden, names only where the anchor is known
  region_captions        a region with the optional per-zone terrain captions turned on
  height                 the raw height field
  phone                  the way to embed it at 375 px: a scroll container per map, an unscrolled world map, the same
                         scrolled sideways, and the region map with its text list (the better phone view)
It also prints how long each render takes, with and without the cache.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from worldgod import topomap  # noqa: E402
from worldgod.content import build_world, load_content  # noqa: E402
from topomap_fixtures import with_features  # noqa: E402
from worldgod.topomap import PALETTES, debug_height_svg, embed, map_places, topo_svg  # noqa: E402

CONTENT_DIR = ROOT / "content"
OUT = ROOT / "reports" / "topomap_preview.html"
REGION_VIEWS = ("capital", "deepwood", "thornpass")


def explored(world, home: str = "capital", reach: int = 7) -> set:
    """A made-up fog test: every zone within `reach` zones (by steps) of the home region's centre."""
    cx, cy = world.regions[home].centre
    return {z.id for z in world.zones.values() if abs(z.x - cx) + abs(z.y - cy) <= reach}


def walk(world, a: str, b: str) -> list:
    """The zones from a to b, one step at a time (diagonals allowed), a made-up route."""
    za, zb = world.zones[a], world.zones[b]
    x, y, out = za.x, za.y, [a]
    while (x, y) != (zb.x, zb.y):
        x += (zb.x > x) - (zb.x < x)
        y += (zb.y > y) - (zb.y < y)
        out.append(f"z{x}-{y}")
    return out


def site_zone(world, name: str) -> str:
    return next(s.zone for s in world.settlements.values() if s.name == name)


def timed(fn, n: int = 5) -> float:
    fn()
    best = 1e9
    for _ in range(n):
        start = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - start)
    return best * 1000


def places_list(world, region=None, known=None) -> str:
    items = "".join(f"<li><b>{p['name']}</b>, {p['kind']}"
                    f"{' (' + p['status'] + ')' if p['status'] else ''}, {p['region_name']}"
                    f"{'' if p['in_region'] else ' (neighbour)'}</li>" for p in map_places(world, known, region))
    return f"<ul class='places'>{items}</ul>"


def page(title: str, body: str, bg: str = "#0b0f12", extra_css: str = "") -> str:
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{title}</title><style>"
            f"body{{margin:0;background:{bg};color:#cfe;font:14px system-ui,sans-serif}}{extra_css}</style></head><body>{body}</body></html>")


def main() -> None:
    seed = sys.argv[1] if len(sys.argv) > 1 else "demo"
    world = build_world(load_content(CONTENT_DIR), seed)
    known = explored(world)
    capital, ashford, thornpass = (site_zone(world, n) for n in ("Capital", "Ashford", "Thornpass"))
    route = walk(world, capital, ashford) + walk(world, ashford, thornpass)[1:]

    # --- timings ---
    def cold(fn):
        def run():
            topomap.clear_cache()
            return fn()
        return run
    print(f"world, nothing cached        {timed(cold(lambda: topo_svg(world))):7.1f} ms")
    topo_svg(world)
    print(f"world, terrain cached        {timed(lambda: topo_svg(world)):7.1f} ms")
    print(f"world, fog changed (cached)  {timed(lambda: topo_svg(world, known=known)):7.1f} ms")
    print(f"world, route added (cached)  {timed(lambda: topo_svg(world, route=route)):7.1f} ms")
    print(f"region, nothing cached       {timed(cold(lambda: topo_svg(world, scale='region', region='capital'))):7.1f} ms")
    print(f"region, route added (cached) {timed(lambda: topo_svg(world, scale='region', region='capital', route=route)):7.1f} ms")

    views = {}
    for name in PALETTES:
        views[name] = topo_svg(world, name)
    views["fog"] = topo_svg(world, "scan", known=known, uid="topo-fog")
    for rid in REGION_VIEWS:
        views[f"region_{rid}"] = topo_svg(world, "scan", scale="region", region=rid, uid=f"topo-r-{rid}")
    views["route"] = topo_svg(world, "scan", known=known | set(route), route=route, uid="topo-route")
    views["region_route"] = topo_svg(world, "scan", scale="region", region="capital", route=route, uid="topo-rr")
    views["region_captions"] = topo_svg(world, "scan", scale="region", region="capital", zone_captions=True, uid="topo-rc")
    fworld = with_features(build_world(load_content(CONTENT_DIR), seed))
    views["features_world"] = topo_svg(fworld, "scan", uid="topo-fw")
    views["features_ember"] = topo_svg(fworld, "ember", uid="topo-fe")
    views["features_paper"] = topo_svg(fworld, "paper", uid="topo-fp")
    views["features_region"] = topo_svg(fworld, "scan", scale="region", region="ashford", uid="topo-fr")
    views["features_fog"] = topo_svg(fworld, "scan", known=explored(fworld, reach=8), uid="topo-ff")
    print(f"world with {len(fworld.features)} features, nothing cached "
          f"{timed(cold(lambda: topo_svg(fworld))):7.1f} ms; terrain and features cached {timed(lambda: topo_svg(fworld)):5.1f} ms")
    views["height"] = debug_height_svg(world)

    # --- the overview page ---
    css = (".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(520px,1fr));gap:20px;padding:20px}"
           "h1{font-size:18px;margin:20px 20px 0}h2{font-size:14px;margin:0 0 8px;font-weight:600}"
           ".panel{border:1px solid #234;border-radius:6px;overflow:hidden;padding:10px;background:#101820}"
           ".panel.light{background:#e4e8e6;color:#123}")
    cards = []
    for name, svg in views.items():
        palette = PALETTES.get(name.replace("features_", ""))
        light = " light" if palette and not palette["dark"] else ""
        cards.append(f"<section class='panel{light}'><h2>{name}, {len(svg) // 1024} KB</h2>{svg}</section>")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(page(f"Topographic map preview, seed {seed}",
                        f"<h1>Topographic map preview, seed {seed}</h1><div class='grid'>{''.join(cards)}</div>", extra_css=css),
                   encoding="utf-8")
    print(f"wrote {OUT}")

    # --- one page per view, for screenshots ---
    for name, svg in views.items():
        bg = "#000" if name == "height" else PALETTES.get(name.replace("features_", ""), PALETTES["scan"])["bg"]
        (OUT.parent / f"topomap_view_{name}.html").write_text(page(name, svg, bg), encoding="utf-8")

    # --- the phone page: three 375 px columns, each map in its scroll container ---
    phone_css = (".row{display:flex;gap:24px;padding:16px;align-items:flex-start}"
                 ".phone{width:375px;flex:none;border:1px solid #2b3b57;background:#080a0f;padding:0}"
                 ".phone h2{font:600 12px ui-monospace,Consolas,monospace;letter-spacing:.1em;text-transform:uppercase;color:#9db0ca;margin:8px 10px}"
                 ".places{margin:8px 10px 12px;padding:0;list-style:none;font-size:14px;line-height:1.6;color:#e9eef7}"
                 ".places li{border-top:1px solid #1b2638;padding:2px 0}"
                 ".topo-scroll:focus-visible{outline:2px solid #ffb224;outline-offset:-3px}")
    world_svg = topo_svg(world, "scan", uid="p-world")
    world_svg2 = topo_svg(world, "scan", uid="p-world2")
    region_svg = topo_svg(world, "scan", scale="region", region="capital", route=route[:6], uid="p-region", legend=False)
    cols = (f"<div class='phone'><h2>World, at the start of its scroll</h2>{embed(world_svg, 'World map')}</div>"
            f"<div class='phone'><h2>World, scrolled sideways</h2><div id='b'>{embed(world_svg2, 'World map')}</div></div>"
            f"<div class='phone'><h2>Capital region, with its list</h2>{embed(region_svg, 'Capital region map')}"
            f"{places_list(world, 'capital')}</div>")
    script = "<script>document.querySelector('#b .topo-scroll').scrollLeft=330;</script>"
    (OUT.parent / "topomap_view_phone.html").write_text(
        page("phone", f"<div class='row'>{cols}</div>{script}", "#05070b", phone_css), encoding="utf-8")


if __name__ == "__main__":
    main()
