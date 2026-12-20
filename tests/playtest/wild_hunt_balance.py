"""W7 of docs/WILD_FIGHTS.md: how often does a hunt meet a surprise, if the wild lines grow only as the world grows them?

Run:  python tests/playtest/wild_hunt_balance.py [days] [seed] [record_key=value ...]          (from the repo root, with src on the path)
It builds a world, runs the wild creatures' daily work for each day (spawn_wild, resolve_wild, clash: the same calls cycle.py makes once a slow tick) and
each day draws a hunt's representative for a hunter of each level in each region (the near band up to level 5, the mid band to level 10, the far band after).
No player fights, so nothing the players do moves the record: this is the natural growth alone. Prints, by level, the share of hunts that were
a surprise and how far (stage over the hunter) they stood, and how strong the strongest line of each region got.
"""
import random
import sys
from pathlib import Path
from types import SimpleNamespace

from worldgod import wild
from worldgod.content import build_world, load_content
from worldgod.schedule import day_beats

ROOT = Path(__file__).resolve().parents[2]
LEVELS = (1, 3, 5, 12, 22, 35)   # G12 T5: the ladder's levels (a mid band from 12, a far one from 35)


def band_for(level: int) -> str:
    return "near" if level < 12 else "mid" if level < 35 else "far"


def measure(days: int = 100, seed: str = "demo", **record) -> dict:
    """Run the days and return {"hunts": {level: [hunts, surprises]}, "peak": {region: (kind, strength)}, "lines": [strength of every line at the end], "meat": the stores}."""
    content = load_content(ROOT / "content")
    content.config["wild"]["record"].update({k: float(v) for k, v in record.items()})  # try other numbers: clash=0.2 decay_per_day=0.01
    world = build_world(content, seed)
    day = day_beats(content)
    hunts = {level: [0, 0] for level in LEVELS}  # hunts, surprises
    peak: dict = {}
    for d in range(1, days + 1):
        world.cycle = d * day
        wild.spawn_wild(world, content, world.cycle)
        wild.resolve_wild(world, content, world.cycle)
        wild.clash(world, content, world.cycle)
        for region in sorted(world.regions):
            for level in LEVELS:
                hunter = SimpleNamespace(level=level, region=region)
                rep = wild.representative(world, content, hunter, band_for(level), random.Random(f"balance:{d}:{region}:{level}"))
                hunts[level][0] += 1
                hunts[level][1] += rep["surprise"]
            for kind in content.wild:
                s = wild.strength(world, content, region, kind)
                if s > peak.get(region, ("", 0.0))[1]:
                    peak[region] = (kind, round(s, 2))
    lines = [wild.strength(world, content, r, k) for r in world.regions for k in content.wild]
    return {"hunts": hunts, "peak": peak, "lines": lines, "meat": sum(r.stock.get("meat", 0.0) for r in world.regions.values())}


def main(days: int = 100, seed: str = "demo", **record) -> None:
    got = measure(days, seed, **record)
    hunts, peak, spread = got["hunts"], got["peak"], got["lines"]
    print(f"{days} days, seed {seed}: hunts that met a surprise, by hunter level (natural growth only)")
    for level in LEVELS:
        n, k = hunts[level]
        print(f"  level {level:>2} ({band_for(level):>4} band): {k:>4} of {n} hunts = {100 * k / n:4.1f}%  (one in {n / k:.0f})" if k else f"  level {level:>2} ({band_for(level):>4} band): 0 of {n} hunts")
    print(f"all {len(spread)} lines at the end: mean {sum(spread) / len(spread):.2f}, over 0.5: {sum(x > 0.5 for x in spread)}, over 1.0: {sum(x > 1.0 for x in spread)}")
    print("strongest line any region held:", ", ".join(f"{r} {k} {s}" for r, (k, s) in sorted(peak.items())))
    print("meat in stores (the brood's food from the hunters' kills):", round(got["meat"], 1))


if __name__ == "__main__":
    extra = dict(a.split("=", 1) for a in sys.argv[3:])
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100, sys.argv[2] if len(sys.argv) > 2 else "demo", **extra)
