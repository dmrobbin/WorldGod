"""Does the Crown still answer the brood? A brood surge (extra creatures where the brood is) on a chosen day, and the garrison targets and drafts around it
(docs/MONSTERS_G12.md, section 11).

  python tests/balance/militia_surge.py [--seed demo] [--days 21] [--surge-day 8] [--surge 150]
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod import militia  # noqa: E402
from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.cycle import run_cycle  # noqa: E402
from worldgod.schedule import day_beats  # noqa: E402

REGIONS = ("ashford", "thornpass", "capital", "lowmere")


def row(world, tag):
    drafts = sum(1 for e in world.events if e.action == "recruit_commoner" and "persuaded" not in e.text)
    cells = "  ".join(f"{r[:4]} g{militia.garrison_share(world, r):.2f}/t{militia.target_share(world, r):.2f}" for r in REGIONS)
    brood = sum(1 for n in world.npcs.values() if n.faction == "brood")
    print(f"{tag:>10}  {cells}  brood {brood:>3}  drafted so far {drafts:>4}  pikemen {sum(1 for n in world.npcs.values() if n.cls == 'pikeman'):>3}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", default="demo")
    parser.add_argument("--days", type=int, default=21)
    parser.add_argument("--surge-day", type=int, default=8)
    parser.add_argument("--surge", type=int, default=150)
    args = parser.parse_args()
    content = load_content(ROOT / "content")
    world = build_world(content, args.seed)
    print("g = garrison share, t = target share (garrison / target), per region")
    row(world, "day 0")
    for day in range(1, args.days + 1):
        if day == args.surge_day:
            from worldgod.brood import new_hatchling
            for _ in range(args.surge):  # hatchlings, made the way the queen makes them
                hatchling = new_hatchling(world, "brood", "marrow", content)
                world.npcs[hatchling.id] = hatchling
            print(f"-- day {day}: {args.surge} more brood creatures in marrow --")
        for _ in range(day_beats(content)):
            run_cycle(world, content, [])
        row(world, f"day {day}")


if __name__ == "__main__":
    main()
