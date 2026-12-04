"""Draw the topographic map in every palette, side by side, into reports/topomap_preview.html.

Run it:  python tests/playtest/topomap_preview.py [seed]
Then open reports/topomap_preview.html, or screenshot it:
  msedge --headless --screenshot=reports/topomap_scan.png --window-size=1400,1000 reports/topomap_preview.html
The page has the three palettes, the "scan" palette with fog (a made-up explored area), and the raw height field.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.topomap import PALETTES, debug_height_svg, topo_svg  # noqa: E402

CONTENT_DIR = ROOT / "content"
OUT = ROOT / "reports" / "topomap_preview.html"


def explored(world, home: str = "capital", reach: int = 7) -> set:
    """A made-up fog test: every zone within `reach` zones of the home region's centre, plus the sites of its neighbours."""
    cx, cy = world.regions[home].centre
    return {z.id for z in world.zones.values() if abs(z.x - cx) + abs(z.y - cy) <= reach}


def main() -> None:
    seed = sys.argv[1] if len(sys.argv) > 1 else "demo"
    content = load_content(CONTENT_DIR)
    world = build_world(content, seed)
    panels = []
    for name in PALETTES:
        start = time.perf_counter()
        svg = topo_svg(world, name)
        ms = (time.perf_counter() - start) * 1000
        panels.append((f'{PALETTES[name]["title"]} ({name}), {ms:.0f} ms, {len(svg) // 1024} KB', svg, name))
    fog = topo_svg(world, "scan", known=explored(world), uid="topo-scan-fog")
    panels.append(("System scan with fog: only the area near the capital is known", fog, "scan"))
    debug = debug_height_svg(world)
    page = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Topographic map preview, seed {seed}</title><style>"
            "body{margin:0;padding:20px;background:#0b0f12;color:#cfe;font:14px system-ui,sans-serif}"
            "h1{font-size:18px;margin:0 0 16px}h2{font-size:14px;margin:0 0 8px;font-weight:600}"
            ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(520px,1fr));gap:20px}"
            ".panel{border:1px solid #234;border-radius:6px;overflow:hidden;padding:10px;background:#101820}"
            ".panel.wide{grid-column:1/-1}.panel.light{background:#e4e8e6;color:#123}"
            "</style></head><body>",
            f"<h1>Topographic map preview, seed {seed}</h1><div class='grid'>"]
    for title, svg, name in panels:
        light = " light" if not PALETTES[name]["dark"] else ""
        page.append(f"<section class='panel{light}'><h2>{title}</h2>{svg}</section>")
    page.append(f"<section class='panel'><h2>Height field (blue below the water level; lines at water, 0.5, 0.75)</h2>{debug}</section>")
    page.append("</div></body></html>")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("".join(page), encoding="utf-8")
    print(f"wrote {OUT}")
    # one page per view at full width, for screenshots: reports/topomap_view_<name>.html
    views = {name: svg for (_, svg, name) in panels[:len(PALETTES)]}
    views["fog"], views["height"] = fog, debug
    for name, svg in views.items():
        bg = "#000" if name == "height" else PALETTES.get(name, PALETTES["scan"])["bg"]
        (OUT.parent / f"topomap_view_{name}.html").write_text(
            f"<!doctype html><meta charset='utf-8'><title>{name}</title><body style='margin:0;background:{bg}'>{svg}</body>",
            encoding="utf-8")


if __name__ == "__main__":
    main()
