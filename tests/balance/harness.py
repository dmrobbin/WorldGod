"""Balance harness: run several seeds for a fixed span and report the numbers a rate change moves.

It is not part of the everyday test suite. Use it before and after a change to the rates, and compare the two reports.

For each seed and each in-game day it reports:
  - population (people alive at the end of the day)
  - famine events in that day
  - realm score
  - each faction's treasury
  - deaths in that day
and, for the CPU-in-the-world work (docs/CPUS_G10.md, 5.2), with the instruments on (the default):
  - region_population: people per region at the end of the day
  - births: population events that day
  - actions / groups: NPC actions applied that day, by action id and by group
  - coin: coin burned and minted that day, and the burned coin by reason
  - mean_wealth, adventurer_level (mean level of people tagged adventurer), guild_purses
  - commitments: decisions, repeats, idle and interrupts that day
  - seconds: real seconds the day took, and seconds_by_stage (the cycle's own stages)
`--time-only` runs with no instruments at all and prints only seconds per day, for a clean speed figure.

Run it:
  python tests/balance/harness.py                    (3 seeds, 3 days each, the default content)
  python tests/balance/harness.py --seeds demo alpha --days 5
  python tests/balance/harness.py --content content_staging --out before.json
  python tests/balance/harness.py --time-only --seeds demo --days 3

A day is 240 beats, so 3 days is 720 beats. The output is printed as a table and, with --out, saved as JSON.
"""
import argparse
import collections
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod import commitments, cycle  # noqa: E402
from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.cycle import run_cycle  # noqa: E402
from worldgod.schedule import calendar, day_beats  # noqa: E402

DEFAULT_SEEDS = ["demo", "alpha", "beta"]
DEFAULT_DAYS = 3


def _reason(source: str) -> str:
    """A ledger source without the actor's name or the numbers, so the same action sums together (as coinflow.py does)."""
    source = re.sub(r"^[^:]*: ", "", source)
    return re.sub(r"\d+(\.\d+)?", "#", source)[:60]


class _Instruments:
    """Counts what a day did without changing it: wraps cycle._apply_action (for NPC intents) and the cycle's stage marker, and reads the
    world's own records. Install it before a run and remove it after."""

    def __init__(self, content):
        self.content = content
        self.actions: collections.Counter = collections.Counter()
        self.stage_seconds: collections.Counter = collections.Counter()
        self._stage = None
        self._began = 0.0
        self._orig_apply = cycle._apply_action
        self._orig_stage = cycle._Progress.stage

    def install(self):
        inst = self

        def apply(intent, world, content, rng, n):
            if intent.source == "npc":
                inst.actions[intent.action_id] += 1
            return inst._orig_apply(intent, world, content, rng, n)

        def stage(progress, label):
            now = time.perf_counter()
            if inst._stage is not None:
                inst.stage_seconds[inst._stage] += now - inst._began
            inst._stage, inst._began = label, now
            return inst._orig_stage(progress, label)

        cycle._apply_action = apply
        cycle._Progress.stage = stage

    def end_beat(self):
        """The last stage of a beat ends with the beat."""
        if self._stage is not None:
            self.stage_seconds[self._stage] += time.perf_counter() - self._began
            self._stage = None

    def remove(self):
        cycle._apply_action = self._orig_apply
        cycle._Progress.stage = self._orig_stage

    def take(self):
        got = dict(self.actions), {k: round(v, 3) for k, v in self.stage_seconds.items()}
        self.actions.clear()
        self.stage_seconds.clear()
        return got


def run_seed(content, seed: str, days: int, instruments: bool = True) -> list[dict]:
    """One row per in-game day for one seed. With `instruments` the rows also carry the extra figures listed at the top of this file."""
    world = build_world(content, seed)
    rows = []
    famine_seen = 0
    dead_seen = 0
    ledger_seen = 0
    minted_seen = world.coin_minted
    events_seen = 0
    stats_before = collections.Counter(commitments.STATS)
    inst = _Instruments(content) if instruments else None
    if inst:
        inst.install()
    try:
        for _ in range(days):
            began = time.perf_counter()
            for _ in range(day_beats(content)):  # a day is the length config gives it (240 beats), read in one place
                run_cycle(world, content, [])
                if inst:
                    inst.end_beat()
            seconds = time.perf_counter() - began
            day = calendar(world, content).days_passed  # the days the world has been run for: 1, 2, 3, ...
            famines = [e for e in world.events if e.kind == "famine"]
            new_famines = len(famines) - famine_seen
            famine_seen = len(famines)
            dead_now = len(world.dead)
            row = {
                "seed": seed,
                "day": day,
                "population": len(world.npcs),
                "famine_events": new_famines,
                "realm_score": round(world.pressure.score, 2),
                "treasuries": {f.id: round(f.treasury, 1) for f in world.factions.values()},
                "deaths": dead_now - dead_seen,
            }
            dead_seen = dead_now
            if inst:
                actions, stages = inst.take()
                groups: collections.Counter = collections.Counter()
                for action_id, count in actions.items():
                    groups[content.actions[action_id].get("group", "?")] += count
                burned: collections.Counter = collections.Counter()
                spent = 0.0
                for entry in world.ledger[ledger_seen:]:
                    if entry.metric == "coin" and entry.subject == "burned":
                        burned[_reason(entry.source)] += entry.delta
                        spent += entry.delta
                ledger_seen = len(world.ledger)
                minted = world.coin_minted - minted_seen  # coin enters the world only by being minted (the endowment, loot): the world's own counter
                minted_seen = world.coin_minted
                events_now = world.events[events_seen:]  # (a world nobody trims keeps every event; the position holds)
                events_seen = len(world.events)
                stats_now = collections.Counter(commitments.STATS)
                delta = {k: v - stats_before[k] for k, v in stats_now.items() if v - stats_before[k]}
                stats_before = stats_now
                humans = [p for p in world.npcs.values() if "wild" not in p.tags]
                adventurers = [p.level for p in humans if "adventurer" in p.tags]
                region_pop: collections.Counter = collections.Counter(p.region for p in world.npcs.values())
                row.update({
                    "region_population": dict(sorted(region_pop.items())),
                    "births": sum(1 for e in events_now if e.kind == "population"),
                    "actions": dict(sorted(actions.items())),
                    "groups": dict(sorted(groups.items())),
                    "coin": {"burned": round(spent, 1), "minted": round(minted, 1), "total_minted": round(world.coin_minted, 1),
                             "total_burned": round(world.coin_burned, 1),
                             "burned_by": {k: round(v, 1) for k, v in burned.most_common(12)}},
                    "mean_wealth": round(sum(p.wealth for p in humans) / max(1, len(humans)), 2),
                    "adventurer_level": round(sum(adventurers) / len(adventurers), 2) if adventurers else 0.0,
                    "guild_purses": {g.id: round(g.purse, 1) for g in world.guilds.values()},
                    "commitments": dict(sorted(delta.items())),
                    "seconds": round(seconds, 2),
                    "seconds_by_stage": stages,
                })
            else:
                row["seconds"] = round(seconds, 2)
            rows.append(row)
    finally:
        if inst:
            inst.remove()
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
            "seconds_per_day": round(sum(r["seconds"] for r in items) / len(items), 2),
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
    parser.add_argument("--time-only", action="store_true", help="no instruments: print only the seconds each day took")
    args = parser.parse_args()
    content = load_content(Path(args.content))
    rows = []
    for seed in args.seeds:
        rows.extend(run_seed(content, seed, args.days, instruments=not args.time_only))
    if args.time_only:
        for r in rows:
            print(f"{r['seed']:12} day {r['day']:>3}  {r['seconds']:6.2f} s  population {r['population']}")
        print("mean seconds per day:", round(sum(r["seconds"] for r in rows) / len(rows), 2), " (warm days, days 2 on):",
              round(sum(r["seconds"] for r in rows if r["day"] > 1) / max(1, sum(1 for r in rows if r["day"] > 1)), 2))
        return
    print_table(rows)
    print()
    for seed, figures in summarise(rows).items():
        print(seed, figures)
    if args.out:
        Path(args.out).write_text(json.dumps({"rows": rows, "summary": summarise(rows)}, indent=2), encoding="utf-8")
        print("saved", args.out)


if __name__ == "__main__":
    main()
