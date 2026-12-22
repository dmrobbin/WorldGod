"""G12 T6: find each stage's `scale` so that three of it, built at its ladder level, are an even fight for the shop-kit party of that level (docs/MONSTERS_G12.md, 3.1 and 3.2).

  python tests/balance/g12_tune.py --lines marrow_brood spinner_brood [--fights 40] [--target 0.5] [--out scales.json] [--ratings D C B A] [--min 0.2 --max 4]

For each stage of the named lines (of the named ratings) it searches the stage's `scale` on a log scale (a stronger scale grows the stats faster, so the party's win rate
falls as the scale rises) with the same fights for every scale (seeded alike), and writes {"line/stage": {"scale": s, "win": w}}. A stage that cannot be brought into
the band at the ends of the range is written with `"flag"`. It changes no content on disk: `apply` copies the numbers into content/monsters.yaml.

  python tests/balance/g12_tune.py apply scales.json [more.json ...]
"""
import argparse
import copy
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "balance"))

from g12_baseline import FOES, fights, party  # noqa: E402
from worldgod import wild  # noqa: E402
from worldgod.content import load_content  # noqa: E402


def win_at(content, line: str, index: int, level: int, scale: float, pty, n: int) -> float:
    content.monsters[line]["stages"][index]["scale"] = scale
    wild._FOUNDRIES.clear()   # the templates are kept by (line, stage, level): a new scale is a new creature
    template = wild._build_template(content, line, index, level)
    foes = [copy.deepcopy(template) for _ in range(FOES)]
    return fights(content, pty, foes, n)[0]


def tune_stage(content, line: str, index: int, level: int, pty, n: int, target: float, lo: float, hi: float, start: float) -> dict:
    cache: dict = {}

    def w(s: float) -> float:
        s = round(s, 3)
        if s not in cache:
            cache[s] = win_at(content, line, index, level, s, pty, n)
        return cache[s]

    a, b = lo, hi
    # the win rate falls as the scale rises: find a bracket from the current scale, then bisect on the log of the scale
    s = min(max(start, lo), hi)
    if w(s) > target:
        a = s
        probe = s
        while probe < hi and w(probe) > target:
            a, probe = probe, min(hi, probe * 1.6)
        b = probe
    else:
        b = s
        probe = s
        while probe > lo and w(probe) <= target:
            b, probe = probe, max(lo, probe / 1.6)
        a = probe
    if w(b) > target + 0.15:
        return {"scale": round(b, 3), "win": w(b), "flag": "too easy even at the top of the range"}
    if w(a) < target - 0.15:
        return {"scale": round(a, 3), "win": w(a), "flag": "too hard even at the bottom of the range"}
    for _ in range(5):
        mid = math.sqrt(a * b)
        if w(mid) > target:
            a = mid
        else:
            b = mid
    best = min(cache, key=lambda s: (abs(cache[s] - target), s))
    return {"scale": best, "win": round(cache[best], 3)}


def apply(paths: list[str]) -> None:
    scales: dict = {}
    for p in paths:
        scales.update({k: (v["scale"] if isinstance(v, dict) else v) for k, v in json.loads(Path(p).read_text(encoding="utf-8")).items()})
    target = ROOT / "content" / "monsters.yaml"
    lines = target.read_text(encoding="utf-8").split("\n")
    out, line_id, stage_id, done = [], None, None, set()
    i = 0
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^  ([a-z_]+):\s*$", ln)
        if m:
            line_id = m.group(1)
        m = re.match(r"^    - id: ([a-z_]+)\s*$", ln)
        if m:
            stage_id = m.group(1)
        key = f"{line_id}/{stage_id}"
        if re.match(r"^      scale: ", ln) and key in scales:
            comment = "   # stat growth of this stage against its category (T5, T6: puts it at an even fight on the ladder)"
            out.append(f"      scale: {scales[key]:g}{comment}")
            done.add(key)
        else:
            out.append(ln)
            if re.match(r"^      rating: ", ln) and key in scales and not (i + 1 < len(lines) and re.match(r"^      scale: ", lines[i + 1])):
                out.append(f"      scale: {scales[key]:g}   # stat growth of this stage against its category (T6: puts it at an even fight on the ladder)")
                done.add(key)
        i += 1
    target.write_text("\n".join(out), encoding="utf-8", newline="")
    missing = sorted(set(scales) - done)
    print(f"{len(done)} scales written" + (f"; not found: {missing}" if missing else ""))


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "apply":
        apply(sys.argv[2:])
        return
    parser = argparse.ArgumentParser()
    parser.add_argument("--lines", nargs="*")
    parser.add_argument("--stages", nargs="*", help="only these stage ids")
    parser.add_argument("--ratings", nargs="*", default=["D", "C", "B", "A"])
    parser.add_argument("--fights", type=int, default=40)
    parser.add_argument("--target", type=float, default=0.5)
    parser.add_argument("--min", type=float, default=0.2, dest="lo")
    parser.add_argument("--max", type=float, default=4.0, dest="hi")
    parser.add_argument("--kit", default="shop")
    parser.add_argument("--out")
    args = parser.parse_args()
    content = load_content(ROOT / "content")
    cfg = content.config["monsters"]
    pcache: dict = {}
    result: dict = {}
    for line in args.lines or sorted(content.monsters):
        for index, st in enumerate(content.monsters[line]["stages"]):
            if st["rating"] not in args.ratings or (args.stages and st["id"] not in args.stages):
                continue
            level = int((st.get("requires") or {}).get("level") or cfg["ladder"][st["rating"]])
            level = max(level, cfg["ladder"][st["rating"]]) if st["rating"] != "F" else level
            if (level, args.kit) not in pcache:
                pcache[(level, args.kit)] = party(content, level, args.kit)
            info = tune_stage(content, line, index, level, pcache[(level, args.kit)], args.fights, args.target, args.lo, args.hi, float(st.get("scale", 1.0)))
            result[f"{line}/{st['id']}"] = info
            print(f"{line}/{st['id']:<20} L{level:<3} scale {info['scale']:>6} win {info['win'] * 100:3.0f}%" + (f"  FLAG {info['flag']}" if info.get("flag") else ""), flush=True)
            if args.out:
                Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
