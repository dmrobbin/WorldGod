"""A chart of every monster line, for tracking art and rethinking the lines: reports/monster_lines.png (and .html beside it).

    python tests/playtest/monster_lines_chart.py

Each family is a band. Each line is a row of its stages in order, left to right. A stage card shows its picture (art/monsters/<line>/<stage>.png) or a
dashed "needs art" box, its name, rank and id. An arrow between two cards is the line's own next stage. An evolution across lines is written on the card:
"into" (where this stage can also go) and "from" (what else evolves into it). Reads the content and the art folder as they are now: run it again after either changes.
Needs Microsoft Edge (Playwright drives it to take the picture).
"""
from __future__ import annotations

import base64
import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod.content import load_content  # noqa: E402
from worldgod.monster_player import starting_lines  # noqa: E402
from worldgod.names import title_case  # noqa: E402

ART = ROOT / "art" / "monsters"
OUT = ROOT / "reports" / "monster_lines"
RANK_ORDER = "FEDCBA"
FAMILY_ORDER = ["bird", "slime", "bug", "brood", "ape", "undead", "wolf", "serpent", "cat", "dragon", "elemental", "host"]


def label(stage: dict) -> str:
    return title_case(str(stage.get("label", stage["id"])).replace("_", " "))


def build(content) -> tuple[str, dict]:
    lines = content.monsters
    names = {(lid, s["id"]): label(s) for lid, line in lines.items() for s in line["stages"]}
    line_names = {lid: str(line.get("label") or lid) for lid, line in lines.items()}
    incoming: dict = {}   # (line, stage) -> [(from line, from stage)] for evolutions across lines
    for lid, line in lines.items():
        for s in line["stages"]:
            for ref in s.get("branches") or []:
                tl, _, ts = ref.partition("/")
                if tl != lid:
                    incoming.setdefault((tl, ts), []).append((lid, s["id"]))
    starts = set(starting_lines(content))
    total = drawn = 0

    def where(key) -> str:
        name, line_name = names.get(key, key[1]), line_names.get(key[0], key[0])
        return html.escape(name) + ("" if line_name.lower() == name.lower() else f" <i>({html.escape(line_name)})</i>")   # "Red Slime", not "Red Slime (Red slime)"

    def card(lid: str, s: dict) -> str:
        nonlocal total, drawn
        key = (lid, s["id"])
        path = ART / lid / f"{s['id']}.png"
        total += 1
        if path.is_file():
            drawn += 1
            pic = f'<img src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}" width="64" height="64" alt="">'
        else:
            pic = '<div class="noart">needs<br>art</div>'
        rank = str(s.get("rating") or "?")
        outs = [ref.partition("/") for ref in s.get("branches") or []]
        into = [(tl, ts) for tl, _, ts in outs if tl != lid]
        extra = "".join(f'<li class="into"><b>into</b> {where(k)}</li>' for k in into)
        extra += "".join(f'<li class="from"><b>from</b> {where(k)}</li>' for k in incoming.get(key, []))
        fams = s.get("families")
        if fams:
            extra += f'<li class="fam">also {" + ".join(html.escape(f) for f in fams if f != lines[lid].get("family"))} family</li>'
        return (f'<div class="card{" has" if path.is_file() else ""}"><div class="pic">{pic}</div><div class="txt">'
                f'<div class="nm">{html.escape(names[key])}</div><div class="meta"><span class="rk r{rank}">{rank}</span><code>{html.escape(s["id"])}</code></div>'
                f'{f"<ul>{extra}</ul>" if extra else ""}</div></div>')

    families: dict = {}
    for lid, line in lines.items():
        families.setdefault(str(line.get("family") or "other"), []).append(lid)
    order = [f for f in FAMILY_ORDER if f in families] + sorted(f for f in families if f not in FAMILY_ORDER)
    bands = []
    for fam in order:
        rows = []
        for lid in sorted(families[fam], key=lambda l: (RANK_ORDER.index(lines[l]["stages"][0].get("rating", "F")), l)):
            line = lines[lid]
            tags = ("<span class='tag start'>start</span>" if lid in starts else "") + ("<span class='tag trial'>trial only</span>" if line.get("trial_only") else "")
            chain = '<span class="arrow">&#8594;</span>'.join(card(lid, s) for s in line["stages"])
            rows.append(f'<div class="row"><div class="ln"><b>{html.escape(line_names[lid])}</b><code>{html.escape(lid)}</code>{tags}</div><div class="chain">{chain}</div></div>')
        have = sum((ART / lid / f"{s['id']}.png").is_file() for lid in families[fam] for s in lines[lid]["stages"])
        of = sum(len(lines[lid]["stages"]) for lid in families[fam])
        bands.append(f'<section><h2>{html.escape(fam.capitalize())} <span>{len(families[fam])} line{"s" if len(families[fam]) != 1 else ""} · {have} of {of} drawn</span></h2>{"".join(rows)}</section>')
    page = PAGE.replace("{{BODY}}", "".join(bands)).replace("{{SUMMARY}}", f"{drawn} of {total} stages drawn · {len(lines)} lines · {len(order)} families")
    return page, {"drawn": drawn, "total": total}


PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Monster lines</title><style>
:root { --bg:#0b0f16; --panel:#121a26; --line:#24324a; --ink:#e6edf7; --muted:#8a9bb5; --good:#4ade80; --warn:#f5b02e; --accent:#5aa9ff; }
* { box-sizing: border-box; }
body { margin: 0; padding: 28px 32px 36px; background: var(--bg); color: var(--ink); font: 14px/1.35 "Segoe UI", system-ui, sans-serif; width: max-content; min-width: 1200px; }
header { display: flex; align-items: baseline; gap: 20px; margin-bottom: 18px; }
h1 { margin: 0; font-size: 26px; letter-spacing: .02em; }
header .sum { color: var(--warn); font: 600 14px Consolas, monospace; }
.key { display: flex; gap: 18px; color: var(--muted); font-size: 12px; margin-left: auto; align-items: center; }
.key i { display: inline-block; width: 14px; height: 14px; vertical-align: -2px; margin-right: 6px; }
section { margin-top: 18px; border: 1px solid var(--line); background: rgba(255,255,255,.015); }
h2 { margin: 0; padding: 8px 14px; font: 700 15px Consolas, monospace; letter-spacing: .08em; text-transform: uppercase; color: var(--accent); background: #101827; border-bottom: 1px solid var(--line); }
h2 span { color: var(--muted); font-weight: 500; text-transform: none; letter-spacing: 0; margin-left: 10px; }
.row { display: grid; grid-template-columns: 170px auto; gap: 14px; padding: 10px 14px; border-top: 1px dashed #1c2638; align-items: start; }
.row:first-of-type { border-top: 0; }
.ln { padding-top: 6px; }
.ln b { display: block; font-size: 15px; }
.ln code { display: block; color: var(--muted); font-size: 11px; }
.tag { display: inline-block; margin: 5px 4px 0 0; padding: 0 6px; font: 600 10px Consolas, monospace; text-transform: uppercase; letter-spacing: .06em; border: 1px solid; }
.tag.start { color: var(--good); } .tag.trial { color: #c084fc; }
.chain { display: flex; align-items: flex-start; flex-wrap: nowrap; }
.arrow { color: var(--muted); font-size: 22px; padding: 26px 6px 0; }
.card { display: flex; gap: 8px; width: 236px; padding: 6px; background: var(--panel); border: 1px solid var(--line); border-left: 3px solid var(--warn); }
.card.has { border-left-color: var(--good); }
.pic img, .noart { display: block; width: 64px; height: 64px; image-rendering: pixelated; border: 1px solid var(--line); background: rgba(255,255,255,.03); }
.noart { border: 1px dashed var(--warn); color: var(--warn); font: 700 11px/1.15 Consolas, monospace; text-transform: uppercase; display: flex; align-items: center; justify-content: center; text-align: center; }
.txt { min-width: 0; flex: 1; }
.nm { font-weight: 700; font-size: 14px; }
.meta { display: flex; gap: 6px; align-items: center; margin-top: 2px; }
.meta code { color: var(--muted); font-size: 10.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rk { display: inline-block; min-width: 20px; text-align: center; font: 800 12px Consolas, monospace; padding: 1px 4px; color: #0b0f16; }
.rF { background:#9aa5b5; } .rE { background:#7ad27a; } .rD { background:#5aa9ff; } .rC { background:#b48cff; } .rB { background:#ffb347; } .rA { background:#ff6b6b; }
ul { list-style: none; margin: 5px 0 0; padding: 0; font-size: 11.5px; }
li { margin-top: 1px; } li i { color: var(--muted); font-style: normal; }
li.into { color: #b9d7ff; } li b { font-weight: 700; }
li.from { color: #bff0cf; }
li.fam { color: #c084fc; }
</style></head><body>
<header><h1>Monster lines</h1><span class="sum">{{SUMMARY}}</span>
<div class="key"><span><i style="background:var(--good)"></i>has art</span><span><i style="border:1px dashed var(--warn)"></i>needs art</span>
<span>&#8594; next stage in its line</span><span style="color:#b9d7ff"><b>into</b>: also evolves into (another line)</span><span style="color:#bff0cf"><b>from</b>: also reached from (another line)</span>
<span class="rk rF">F</span><span class="rk rE">E</span><span class="rk rD">D</span><span class="rk rC">C</span><span class="rk rB">B</span><span class="rk rA">A</span></div></header>
{{BODY}}
</body></html>"""


def main() -> None:
    content = load_content(ROOT / "content")
    page, counts = build(content)
    OUT.parent.mkdir(exist_ok=True)
    OUT.with_suffix(".html").write_text(page, encoding="utf-8")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        tab = browser.new_page(viewport={"width": 1400, "height": 900})
        tab.set_content(page)
        tab.screenshot(path=str(OUT.with_suffix(".png")), full_page=True)
        browser.close()
    print(f"{OUT.with_suffix('.png')}  ({counts['drawn']} of {counts['total']} stages drawn)")


if __name__ == "__main__":
    main()
