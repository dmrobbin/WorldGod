"""Where the coin is, week by week (docs/MONSTERS_G12.md, section 12): coin held by people, settlement purses, guild purses, the realms' treasuries and larders;
what was burned and minted that week and by what; the people left unfed at the weekly tick; the starved; and what the Crown's food stipend paid.

  python tests/balance/coin_trace.py --seed demo [--days 100] [--out file.json]
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.cycle import run_cycle  # noqa: E402
from worldgod.money import total_coin  # noqa: E402
from worldgod.rules import is_human  # noqa: E402
from worldgod.schedule import day_beats  # noqa: E402


FLOWS = ("public spending", "wages", "food stipend", "food allotment", "realm subsidy", "remitted to the king", "governor's salary", "food bought", "rent", "tax", "taken out of the larder", "set aside")


def bucket(label: str) -> str:
    """A ledger label without names and numbers, so the same kind of spending adds up."""
    label = re.sub(r"^[A-Z][^:]*: ", "", label)
    label = re.sub(r"\b[A-Z][a-z]+( the [A-Z][a-z]+| [A-Z][a-z]+)* (buys|enchants|enhances)\b", r"X \2", label)
    label = re.sub(r"[A-Z][a-z]+ [A-Z][a-z]+'s", "X's", label)
    return label[:48]


def state(world) -> dict:
    humans = [n for n in world.npcs.values() if is_human(world, n)]
    return {"people": round(sum(n.wealth for n in humans), 1), "people_with_coin": sum(1 for n in humans if n.wealth >= 1.0), "humans": len(humans),
            "purses": round(sum(s.purse for s in world.settlements.values()), 1),
            "guilds": round(sum(g.purse for g in world.guilds.values()), 1),
            "treasury": {f.id: round(f.treasury, 1) for f in world.factions.values()},
            "larders": round(sum(world.larder.values()), 1),
            "dead": round(sum(p.wealth for p in world.dead.values()), 1),
            "players": round(sum(p.wealth for p in world.players.values()), 1),
            "total": round(total_coin(world), 1), "minted_cum": round(world.coin_minted, 1), "burned_cum": round(world.coin_burned, 1),
            "adventurers": sum(1 for n in humans if "adventurer" in n.tags),
            "book_holders": sum(1 for n in humans if any(world.content.skills.get(s, {}).get("spell_picks") for s in n.skills))}


def run(seed: str, days: int, switch: dict | None = None) -> dict:
    content = load_content(ROOT / "content")
    for path, value in (switch or {}).items():
        node = content.config
        keys = path.split(".")
        for k in keys[:-1]:
            node = node[k]
        node[keys[-1]] = value
    world = build_world(content, seed)
    db = day_beats(content)
    out = {"seed": seed, "weeks": []}
    seen_events = 0
    seen_ledger = 0
    for day in range(1, days + 1):
        for _ in range(db):
            run_cycle(world, content, [])
        if day % 7 and day != days:
            continue
        burned, minted, stipend = defaultdict(float), defaultdict(float), 0.0
        crown_in, flows = defaultdict(float), defaultdict(float)
        for e in world.ledger[seen_ledger:]:
            if e.metric != "coin":
                continue
            if e.subject == "treasury:crown" and e.delta > 0:
                crown_in[bucket(e.source)] += e.delta
            if e.delta > 0 and e.subject != "burned" and any(k in e.source for k in FLOWS):
                flows[next(k for k in FLOWS if k in e.source)] += e.delta
            if e.subject == "burned":
                burned[bucket(e.source)] += e.delta
            elif e.delta > 0 and e.subject.split(":")[0] in ("person", "treasury", "purse", "guild", "larder") and "food stipend" in e.source:
                stipend += e.delta
            if e.subject != "burned" and e.source.startswith(("a noble's purse",)) is False and ("mint" in e.source or "loot" in e.source or "dungeon" in e.source):
                minted[bucket(e.source)] += e.delta
        seen_ledger = len(world.ledger)
        events = world.events[seen_events:]
        seen_events = len(world.events)
        row = {"day": day, **state(world),
               "unfed": len(world.unfed), "starved": sum(1 for e in events if e.kind == "death" and "starved" in e.text),
               "deaths": sum(1 for e in events if e.kind == "death"), "famine_events": sum(1 for e in events if e.kind == "famine"),
               "stipend_paid": round(stipend, 1),
               "burned": round(sum(burned.values()), 1), "burned_top": [(k, round(v, 1)) for k, v in Counter(burned).most_common(6)],
               "minted": round(sum(minted.values()), 1),
               "crown_in": [(k, round(v, 1)) for k, v in Counter(crown_in).most_common(5)],
               "flows": {k: round(v, 1) for k, v in flows.items()}}
        row["expeditions"] = sum(1 for e in events if e.kind == "expedition")
        row["stipend_events"] = sum(1 for e in events if "food stipend" in e.text)
        out["weeks"].append(row)
    out["coin_minted_total"] = round(world.coin_minted, 1)
    out["coin_burned_total"] = round(world.coin_burned, 1)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", default="demo")
    parser.add_argument("--days", type=int, default=100)
    parser.add_argument("--set", action="append", default=[], help="config path=value (JSON), e.g. economy.stipend.enabled=false")
    parser.add_argument("--out")
    args = parser.parse_args()
    switch = {k: json.loads(v) for k, v in (s.split("=", 1) for s in args.set)}
    result = run(args.seed, args.days, switch)
    text = json.dumps(result, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    for w in result["weeks"]:
        print(f'd{w["day"]:>3} people {w["people"]:>7} ({w["people_with_coin"]:>3}/{w["humans"]}) purses {w["purses"]:>7} guilds {w["guilds"]:>6} crown {w["treasury"].get("crown", 0):>8} '
              f'unfed {w["unfed"]:>3} starved {w["starved"]:>3} burned {w["burned"]:>6} total {w["total"]:>8} dead {w["dead"]:>6} adv {w["adventurers"]:>3} stipend {w["stipend_paid"]:>7}')


if __name__ == "__main__":
    main()
