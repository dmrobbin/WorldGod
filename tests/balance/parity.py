"""The level-of-detail parity check (docs/CPUS_G10.md, 5.3): the same seeds run with the level of detail off and with it centred on a region,
compared region by region.

  python tests/balance/parity.py off.json focused.json [--near region ...] [--day N]

Both files come from `harness.py --out` (the focused one with `--focus REGION [--near-steps N]`). `--near` names the regions the focus keeps near;
the rest are the far ones. Prints, per seed, each region's population at the last day both runs share, and the share it moved by, then exits 1 if

  - a region the off-run holds 10 or more people in is empty in the focused run, or
  - a region's population moved by more than 10% (a region under 30 people: by more than 3 people), or
  - the whole population moved by more than 5%.

The whole-world tolerances (treasuries, deaths, action mix, coin, time) are `compare.py`'s: run it on the same two files.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict


def _rows(path):
    out = defaultdict(dict)
    for row in json.load(open(path))["rows"]:
        out[row["seed"]][row["day"]] = row
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("off")
    parser.add_argument("focused")
    parser.add_argument("--near", nargs="*", default=[])
    parser.add_argument("--day", type=int, default=0, help="compare at this day (the last day both runs share if left out)")
    args = parser.parse_args()
    off, focused = _rows(args.off), _rows(args.focused)
    failed = 0
    for seed in sorted(set(off) & set(focused)):
        day = min(max(off[seed]), max(focused[seed]), args.day or 10**9)
        a, b = off[seed][day], focused[seed][day]
        print(f"{seed}, day {day}: population {a['population']} off, {b['population']} focused ({(b['population'] - a['population']) / a['population']:+.1%})")
        if abs(b["population"] - a["population"]) > 0.05 * a["population"]:
            failed += 1
            print("  FAIL whole population moved by more than 5%")
        for region in sorted(a["region_population"]):
            x, y = a["region_population"][region], b["region_population"].get(region, 0)
            kind = "near" if region in args.near else "far"
            move = (y - x) / x if x else 0.0
            bad = (x >= 10 and y == 0) or (abs(y - x) > (0.10 * x if x >= 30 else 3))
            failed += bad
            print(f"  {region:12} {kind:4} {x:>5} {y:>5} {move:+7.1%}{'  FAIL' if bad else ''}")
    print("parity", "FAILED" if failed else "ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
