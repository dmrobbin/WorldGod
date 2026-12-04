"""Balance harness: run several seeds for a fixed span and report the numbers a rate change moves.

It is not part of the everyday test suite. Use it before and after a change to the rates, and compare the two reports.

For each seed and each in-game day it reports:
  - population (people alive at the end of the day)
  - famine events in that day
  - realm score
  - each faction's treasury
  - deaths in that day

Run it:
  python tests/balance/harness.py                    (3 seeds, 3 days each, the default content)
  python tests/balance/harness.py --seeds demo alpha --days 5
  python tests/balance/harness.py --content content_staging --out before.json

A day is 240 beats, so 3 days is 720 beats. The output is printed as a table and, with --out, saved as JSON.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.cycle import run_cycle  # noqa: E402
from worldgod.schedule import calendar, day_beats  # noqa: E402

DEFAULT_SEEDS = ["demo", "alpha", "beta"]
DEFAULT_DAYS = 3


def run_seed(content, seed: str, days: int) -> list[dict]:
    """One row per in-game day for one seed."""
    world = build_world(content, seed)
    rows = []
    famine_seen = 0
    dead_seen = 0
    for _ in range(days):
        for _ in range(day_beats(content)):  # a day is the length config gives it (240 beats), read in one place
            run_cycle(world, content, [])
        day = calendar(world, content).days_passed  # the days the world has been run for: 1, 2, 3, ...
        famines = [e for e in world.events if e.kind == "famine"]
        new_famines = len(famines) - famine_seen
        famine_seen = len(famines)
        dead_now = len(world.dead)
        rows.append({
            "seed": seed,
            "day": day,
            "population": len(world.npcs),
            "famine_events": new_famines,
            "realm_score": round(world.pressure.score, 2),
            "treasuries": {f.id: round(f.treasury, 1) for f in world.factions.values()},
            "deaths": dead_now - dead_seen,
        })
        dead_seen = dead_now
    return rows


def summarise(rows: list[dict]) -> dict:
    """The per-seed and total figures a comparison needs: the last day's population, and the totals over the run."""
    by_seed = {}
    for row in rows:
        by_seed.setdefault(row["seed"], []).append(row)
    summary = {}
    for seed, items in by_seed.items():
        summary[seed] = {
            "population_end": items[-1]["population"],
            "famine_total": sum(r["famine_events"] for r in items),
            "deaths_total": sum(r["deaths"] for r in items),
            "realm_score_end": items[-1]["realm_score"],
        }
    return summary


def print_table(rows: list[dict]) -> None:
    print(f"{'seed':12} {'day':>3} {'pop':>6} {'famine':>6} {'realm':>8} {'deaths':>6}  treasuries")
    for r in rows:
        treas = ", ".join(f"{k} {v:g}" for k, v in r["treasuries"].items())
        print(f"{r['seed']:12} {r['day']:>3} {r['population']:>6} {r['famine_events']:>6} "
              f"{r['realm_score']:>8.2f} {r['deaths']:>6}  {treas}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run seeds for a fixed span and report the balance numbers.")
    parser.add_argument("--seeds", nargs="+", default=DEFAULT_SEEDS)
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    parser.add_argument("--content", default=str(ROOT / "content"))
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    content = load_content(Path(args.content))
    rows = []
    for seed in args.seeds:
        rows.extend(run_seed(content, seed, args.days))
    print_table(rows)
    print()
    for seed, figures in summarise(rows).items():
        print(seed, figures)
    if args.out:
        Path(args.out).write_text(json.dumps({"rows": rows, "summary": summarise(rows)}, indent=2), encoding="utf-8")
        print("saved", args.out)


if __name__ == "__main__":
    main()
