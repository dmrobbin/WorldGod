"""Who the CPU people are over time (docs/MONSTERS_G12.md, section 10, CPU class choice): a 100-day run that counts, on chosen days, the people by caste
(laborer: villagers apart from the laborer trades; noble; combat), the adventurers (the tag), the holders of a spell book, the classes taken up, the famine
and death counts of the first weeks, and the computer parties that went into dungeons.

  python tests/balance/class_report.py --seed demo [--days 100] [--out file.json]

Since G14 T24 the report also splits the deaths: `fallen` (the "has fallen" events), `deaths_by_class`, `deaths_by_cause` and `deaths_by_caste`.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.cycle import run_cycle  # noqa: E402
from worldgod.schedule import day_beats  # noqa: E402

SAMPLES = (0, 1, 2, 3, 7, 8, 14, 21, 30, 50, 75, 100)


def census(world, content) -> dict:
    people = [n for n in world.npcs.values() if not n.temporary and "wild" not in n.tags and n.faction != "brood" and n.cls in content.classes
              and content.classes[n.cls].get("caste")]
    castes = Counter()
    for n in people:
        spec = content.classes[n.cls]
        castes["villager" if n.cls == "villager" else spec["caste"]] += 1
    book = sum(1 for n in people if any(content.skills.get(s, {}).get("spell_picks") for s in n.skills))
    brood = [n for n in world.npcs.values() if n.faction == "brood"]
    crown = [n for n in world.npcs.values() if n.faction == "crown"]
    return {"crown_members": len(crown), "pikemen": sum(1 for n in world.npcs.values() if n.cls == "pikeman"),
            "crown_soldiers": sum(1 for n in crown if content.classes.get(n.cls, {}).get("caste") == "combat"),
            "brood_creatures": len(brood), "brood_power": round(sum(n.power for n in brood), 1),
            "people": len(people), "castes": dict(castes), "adventurers": sum(1 for n in people if "adventurer" in n.tags),
            "book_holders": book, "classes": dict(Counter(n.cls for n in people).most_common(14))}


def run(seed: str, days: int, keep: float | None = None, old_choice: bool = False) -> dict:
    content = load_content(ROOT / "content")
    if old_choice:
        content.config["class_choice"]["enabled"] = False
    if keep is not None:
        content.config["militia"]["keep_commoners"] = keep
    world = build_world(content, seed)
    out = {"seed": seed, "days": {}, "reclass_by_day": {}}
    seen = 0
    for day in range(0, days + 1):
        if day:
            for _ in range(day_beats(content)):
                run_cycle(world, content, [])
            new = [e for e in world.events[seen:] if e.kind == "class"]
            seen = len(world.events)
            out["reclass_by_day"][day] = len(new)
        if day in SAMPLES:
            out["days"][day] = census(world, content)
    famine = [e for e in world.events if e.kind == "famine"]
    deaths = [e for e in world.events if e.kind == "death"]
    out["famine_events"] = len(famine)
    out["deaths"] = len(deaths)
    fallen = [world.dead[e.actor] for e in deaths if e.actor in world.dead and "has fallen" in e.text]
    out["fallen"] = len(fallen)   # the "has fallen" events (`deaths` also counts a settlement's governor changing)
    out["deaths_by_class"] = dict(Counter(("brood:" + n.cls if n.faction == "brood" else n.cls) for n in fallen).most_common())
    out["deaths_by_cause"] = dict(Counter(("starved" if "starved" in e.text else "the wild" if world.dead[e.actor].faction == "brood" else "fighting") for e in deaths
                                          if e.actor in world.dead and "has fallen" in e.text))
    out["deaths_by_caste"] = dict(Counter(content.classes.get(n.cls, {}).get("caste") or ("brood" if n.faction == "brood" else "none") for n in fallen))
    out["starved_by_day"] = dict(Counter(e.cycle // day_beats(content) + 1 for e in deaths if "starved" in e.text))
    exp = [e for e in world.events if e.kind == "expedition"]
    out["expeditions"] = len(exp)
    out["expeditions_by_30_days"] = dict(Counter((e.cycle // day_beats(content)) // 30 for e in exp))
    out["recruit_actions"] = sum(1 for e in world.events if e.action == "recruit_commoner")
    out["class_events"] = sum(out["reclass_by_day"].values())
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", default="demo")
    parser.add_argument("--days", type=int, default=100)
    parser.add_argument("--keep", type=float, help="config militia.keep_commoners for this run")
    parser.add_argument("--old-choice", action="store_true", help="switch class_choice off: every affordable class on offer, as before")
    parser.add_argument("--out")
    args = parser.parse_args()
    result = run(args.seed, args.days, args.keep, args.old_choice)
    text = json.dumps(result, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
