"""docs/WILD_FIGHTS.md, section 0: how often does a character beat each wild entry (a monster line's stage), built as a hunt builds it?

Run:  python tests/playtest/wild_calibration.py [trials]          (from the repo root, with src on the path)
Each trial is a fresh fight (combat.fight, the CPU playing the character, who starts in their class's basic kit) with its own seed. It
changes nothing in the game: it only prints win rates by class, level and wild entry, and the hit points the winner had left. The creature stands at the
character's own level and in full (config wild.hunt.pace); an entry whose stage asks for more level than the character has is shown as a dash.
"""
import random
import sys
from pathlib import Path

from worldgod import creation
from worldgod.combat import combatant_of_person, fight
from worldgod.content import build_world, load_content
from worldgod.wild import combatant_of_wild, min_level

ROOT = Path(__file__).resolve().parents[2]
CLASSES = ("swordsman", "skirmisher", "conjurer", "priest")
LEVELS = (1, 3, 5, 8, 11)


def win_rate(content, person, world, kinds, trials: int) -> tuple[float, float]:
    """(share of trials won, average share of hit points left among the wins) against a list of wild kinds fought together."""
    wins, left = 0, 0.0
    for t in range(trials):
        hero = combatant_of_person(world, person)
        foes = [combatant_of_wild(content, k, f"f{i}", content.wild[k]["label"], level=person.level) for i, k in enumerate(kinds)]
        result = fight(content, random.Random(f"calibrate:{person.cls}:{person.level}:{kinds}:{t}"), [hero], foes, can_flee=False)
        if result.winner == "party":
            wins += 1
            left += result.hp.get(person.id, 0.0) / max(hero.max_hp, 1.0)
    return wins / trials, (left / wins if wins else 0.0)


def main(trials: int = 100) -> None:
    content = load_content(ROOT / "content")
    world = build_world(content, "calibrate")
    kinds = sorted(content.wild, key=lambda k: (min_level(content, k), k))
    print(f"win rate (and hit points left on a win) of a level-matched character against one wild kind, {trials} fights each")
    for cls in CLASSES:
        print(f"\n{cls}")
        print("level  " + "  ".join(f"{k[:11]:>11}" for k in kinds))
        print("       " + "  ".join(f"{content.wild[k]['rating'] + '/' + content.wild[k]['band'][:3]:>11}" for k in kinds))
        for level in LEVELS:
            person, _ = creation.make_into(world, content, {"name": "Cal", "classes": [cls], "level": level}, f"cal-{cls}-{level}", "capital")
            row = [win_rate(content, person, world, [k], trials) if min_level(content, k) <= level else None for k in kinds]
            print(f"{level:>5}  " + "  ".join(f"{'-':>11}" if r is None else f"{r[0] * 100:>5.0f}%/{r[1] * 100:>3.0f}" for r in row))
            del world.npcs[person.id]


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
