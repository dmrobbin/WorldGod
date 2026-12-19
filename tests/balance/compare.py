"""Compare two balance-harness runs against the G10 tolerances (docs/CPUS_G10.md, 5.2).

  python tests/balance/compare.py tests/balance/before_g10.json after.json [--days N]

Both files come from `harness.py --out`. Rows are matched by seed and day; the comparison runs to the last day both have (or `--days`).
It is a script, not a test: it prints every check and exits 1 if one fails. Where a check cannot be read from the JSON it says so.

Checks (per seed, run against the baseline of the same seed):
  population    within 5% at day 10 (10% from day 100); no region the baseline holds 10 or more people in is empty (the brood-only wilds hold one to three, and a roll decides them)
  famine        total famine events no more than 1.5 times the baseline's
  treasuries    each faction within 20% at the last day (a faction the baseline keeps under 10% of its day-1 treasury is skipped)
  deaths        mean deaths per day over days 4 to the last, within 30%; also shown with the famine days left out (for reading, not judged: it is about one a day)
  action mix    no group's share of NPC actions moves by more than 10 points; the baseline's ten most used actions are still used
  coin          mean coin burned per day within 20%; total minted within 20%
  time          warm seconds per day (day 2 on) no more than 25% above the baseline's (the machine's noise is about 15%, so read the figures too)
Not read from the JSON: the coin ledger's conservation (the engine's invariant check runs every cycle) and a region famine the baseline lacks.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict


def _rows(path: str) -> dict:
    out: dict = defaultdict(dict)
    for row in json.load(open(path))["rows"]:
        out[row["seed"]][row["day"]] = row
    return out


def _within(new: float, old: float, share: float) -> bool:
    return abs(new - old) <= share * abs(old) if old else abs(new) <= 1e-9


def _mean(values) -> float:
    values = list(values)
    return statistics.mean(values) if values else 0.0


def compare(before: dict, after: dict, last_day: int | None = None) -> list[tuple[str, str, bool, str]]:
    """(seed, check, ok, detail) for each check."""
    results = []

    def add(seed, check, ok, detail):
        results.append((seed, check, bool(ok), detail))

    for seed in sorted(set(before) & set(after)):
        a, b = before[seed], after[seed]
        days = sorted(set(a) & set(b))
        if last_day:
            days = [d for d in days if d <= last_day]
        end = days[-1]
        share = 0.10 if end >= 100 else 0.05
        add(seed, "population", _within(b[end]["population"], a[end]["population"], share) and all(
            b[end]["region_population"].get(r, 0) > 0 for r, n in a[end]["region_population"].items() if n >= 10),
            f"day {end}: {a[end]['population']} -> {b[end]['population']} (limit {share:.0%})")
        fam_a, fam_b = sum(a[d]["famine_events"] for d in days), sum(b[d]["famine_events"] for d in days)
        add(seed, "famine", fam_b <= 1.5 * fam_a if fam_a else fam_b == 0, f"events {fam_a} -> {fam_b}")
        for faction, start in a[days[0]]["treasuries"].items():
            old, new = a[end]["treasuries"].get(faction, 0.0), b[end]["treasuries"].get(faction, 0.0)
            if old < 0.1 * start:
                continue
            add(seed, f"treasury {faction}", _within(new, old, 0.20), f"day {end}: {old:g} -> {new:g}")
        window = [d for d in days if d >= 4]
        if window:
            famine_days = {d for d in window if a[d]["famine_events"] or b[d]["famine_events"]}
            add(seed, "deaths per day", _within(_mean(b[d]["deaths"] for d in window), _mean(a[d]["deaths"] for d in window), 0.30),
                f"days {window[0]}-{end}: {_mean(a[d]['deaths'] for d in window):.2f} -> {_mean(b[d]['deaths'] for d in window):.2f}")
            rest = [d for d in window if d not in famine_days]
            if rest and famine_days:
                new, old = _mean(b[d]["deaths"] for d in rest), _mean(a[d]["deaths"] for d in rest)
                add(seed, "deaths, famine days out", True,  # shown, not judged: about one a day, so 30% is a fraction of a person
                    f"{len(rest)} days: {old:.2f} -> {new:.2f} ({'within' if _within(new, old, 0.30) else 'outside'} 30%; for reading only)")
        groups_a, groups_b, acts_a, acts_b = Counter(), Counter(), Counter(), Counter()
        for d in days:
            groups_a.update(a[d]["groups"]); groups_b.update(b[d]["groups"]); acts_a.update(a[d]["actions"]); acts_b.update(b[d]["actions"])
        ta, tb = sum(groups_a.values()) or 1, sum(groups_b.values()) or 1
        moved = {g: 100 * (groups_b[g] / tb - groups_a[g] / ta) for g in set(groups_a) | set(groups_b)}
        worst = max(moved, key=lambda g: abs(moved[g]))
        add(seed, "action groups", abs(moved[worst]) <= 10, f"largest move {worst} {moved[worst]:+.1f} points")
        lost = [x for x, _ in acts_a.most_common(10) if not acts_b[x]]
        add(seed, "top-10 actions used", not lost, "all still used" if not lost else "no longer used: " + ", ".join(lost))
        burn_a, burn_b = _mean(a[d]["coin"]["burned"] for d in days), _mean(b[d]["coin"]["burned"] for d in days)
        add(seed, "coin burned per day", _within(burn_b, burn_a, 0.20), f"{burn_a:.0f} -> {burn_b:.0f}")
        add(seed, "coin minted (total)", _within(b[end]["coin"]["total_minted"], a[end]["coin"]["total_minted"], 0.20),
            f"{a[end]['coin']['total_minted']:.0f} -> {b[end]['coin']['total_minted']:.0f}")
        warm = [d for d in days if d >= 2]
        if warm:
            sa, sb = _mean(a[d]["seconds"] for d in warm), _mean(b[d]["seconds"] for d in warm)
            add(seed, "seconds per warm day", sb <= 1.25 * sa, f"{sa:.2f} -> {sb:.2f}")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--days", type=int, default=0)
    args = parser.parse_args()
    results = compare(_rows(args.before), _rows(args.after), args.days or None)
    for seed, check, ok, detail in results:
        print(f"{'ok  ' if ok else 'FAIL'} {seed:8} {check:26} {detail}")
    failed = [r for r in results if not r[2]]
    print(f"{len(results) - len(failed)} of {len(results)} checks pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
