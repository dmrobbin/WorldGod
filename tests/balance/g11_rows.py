"""Rows on versus off, fight by fight (docs/EQUIPMENT_G11.md, R1 and T15): a party of four class lines against three foes of the same level, many seeds, the
same fights with `combat.rows.enabled` off and on. It reports the party's win rate, and for each member how often they were standing at the end, so
the caster lines' gain from standing in the back is read directly. It is a script, not a test.

  python tests/balance/g11_rows.py [--fights 300]
"""
import argparse
import copy
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "balance"))

from g11_baseline import fighter  # noqa: E402
from worldgod import combat  # noqa: E402
from worldgod.content import build_world, load_content  # noqa: E402

PARTIES = {
    "mixed (swordsman, pikeman, conjurer, warder)": ["swordsman", "pikeman", "conjurer", "warder"],
    "casters (conjurer, enchanter, warder, priest)": ["conjurer", "enchanter", "warder", "priest"],
    "melee (swordsman, brawler, pikeman, sentinel)": ["swordsman", "brawler", "pikeman", "sentinel"],
    "ranged (archer-kit duelist x2, conjurer, swordsman)": ["duelist", "duelist", "conjurer", "swordsman"],
}
FOES = ["swordsman", "brawler", "marauder"]   # melee foes, so the rows have something to protect from


def make(content, classes, level):
    """The party and the foes as fighters, made once (a world is slow to build); every fight takes copies."""
    world = build_world(content, "rows")
    party, foes = [], []
    for i, cls in enumerate(classes):
        world.npcs.pop(f"snap-{cls}-{level}", None)
        _, c = fighter(world, content, cls, level)
        c.key, c.side = f"p{i}", "party"
        party.append(c)
    for i, cls in enumerate(FOES):
        world.npcs.pop(f"snap-{cls}-{level}", None)
        _, c = fighter(world, content, cls, level)
        c.key, c.side = f"f{i}", "foes"
        foes.append(c)
    return party, foes


def run(content, made, classes, fights, rows_on):
    content.config["combat"]["rows"]["enabled"] = rows_on
    wins = 0
    up = {f"{i}:{c}": 0 for i, c in enumerate(classes)}
    for n in range(fights):
        party, foes = copy.deepcopy(made[0]), copy.deepcopy(made[1])
        result = combat.fight(content, random.Random(f"rows-{n}"), party, foes, can_flee=False)
        wins += result.winner == "party"
        for i, c in enumerate(party):
            if c.key not in result.fallen:
                up[f"{i}:{classes[i]}"] += 1
    back = {f"{i}:{classes[i]}": c.row == "back" for i, c in enumerate(made[0])}
    return wins / fights, {k: v / fights for k, v in up.items()}, back


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fights", type=int, default=150)
    args = parser.parse_args()
    content = load_content(ROOT / "content")
    for level in (10, 30):
        for name, classes in PARTIES.items():
            made = make(content, classes, level)
            off = run(content, made, classes, args.fights, False)
            on = run(content, made, classes, args.fights, True)
            print(f"level {level}  {name}: party wins {off[0]*100:.0f}% off, {on[0]*100:.0f}% on")
            for k in off[1]:
                print(f"    {k:<22} standing at the end {off[1][k]*100:3.0f}% off {on[1][k]*100:3.0f}% on" + ("   (back row)" if on[2][k] else ""))
            sys.stdout.flush()


if __name__ == "__main__":
    main()
