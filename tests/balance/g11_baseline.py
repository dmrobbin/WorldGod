"""G11 baselines (docs/EQUIPMENT_G11.md, 4.1): what every class is as a fighter in its starting kit, and a table of what each weapon does.

Not part of the everyday suite. `snapshot` writes (or, with --check, compares against) a JSON of `combatant_of_person` for every class at levels 1, 10 and 30
in its starting kit: the parity tests of T1 to T7 held the numbers to `before_g11_classes.json` to the last digit. From T9 on the kits and the proficiencies differ by design (159 of the
225 rows moved), so the file to hold to is `after_g11_classes.json`. `table` prints the family table: the damage per turn each weapon
category gives at levels 10 and 30 against three reference foes. `kit` prints the starting-kit check on the content.

  python tests/balance/g11_baseline.py snapshot --out tests/balance/before_g11_classes.json
  python tests/balance/g11_baseline.py snapshot --check tests/balance/before_g11_classes.json
  python tests/balance/g11_baseline.py snapshot --check tests/balance/before_g14_classes.json --map conjurer=arcanist,swordsman=fighter,skirmisher=rogue
  python tests/balance/g11_baseline.py table
  python tests/balance/g11_baseline.py kit
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod import combat, creation, gear, kitcheck  # noqa: E402
from worldgod.character import initialise  # noqa: E402
from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.model import NPC  # noqa: E402

LEVELS = (1, 10, 30)
FIELDS = ("max_hp", "attack", "armour", "ward", "speed", "dodge", "crit_chance", "crit_damage", "attack_type", "might", "mp_max")


def fighter(world, content, cls: str, level: int, kit=None, pid_as: str = ""):
    """A person of this class and level, in the kit (default: the class's starting kit), as a fighter. `pid_as` names the class the person's id is made from: the
    stat rolls are seeded by the person id, so a class that was only renamed (G14 T5) is held to its old numbers by giving it its old id."""
    pid = f"snap-{pid_as or cls}-{level}"
    person = NPC(id=pid, name=pid, faction=None, region="capital", archetype="villager", protected=False, cls=cls, order_affinity=50.0)
    initialise(person, content.classes[cls], world, content, start_level=level)
    world.npcs[pid] = person
    for entry in (creation.starting_kit(content, cls) if kit is None else kit):
        gear.make_item(world, "capital", entry["category"], entry["material"], entry["grade"], owner=pid)
    return person, combat.combatant_of_person(world, person)


def snapshot(content, seed: str = "g11", ids_as: dict | None = None) -> dict:
    out = {}
    for cls in sorted(content.classes):
        for level in LEVELS:
            world = build_world(content, seed)
            _, c = fighter(world, content, cls, level, pid_as=(ids_as or {}).get(cls, ""))
            row = {f: round(getattr(c, f), 6) if isinstance(getattr(c, f), float) else getattr(c, f) for f in FIELDS}
            row["abilities"] = sorted(c.abilities)
            row["weapon_bonus"] = {k: round(v, 6) for k, v in sorted(c.weapon_bonus.items()) if v}
            out[f"{cls}@{level}"] = row
    return out


def table(content, seed: str = "g11") -> list[str]:
    """Damage per turn of a basic blow, by weapon category, at grade E and C in iron (gems for a focus), with the stat the weapon scales with at the level's value, against three foes."""
    import copy
    cfg = content.config["combat"]
    content = copy.deepcopy(content)   # the table compares what the weapons do, not who is trained: the two reference classes are trained in every weapon and focus
    for cls, kinds in (("fighter", ("weapon",)), ("arcanist", ("focus",))):
        content.classes[cls]["weapons"] = [c for c, s in content.config["gear"]["categories"].items() if s["kind"] in kinds]
    content.classes["fighter"]["grades"]["DEX"] = content.classes["fighter"]["grades"]["STR"]   # and its strength and dexterity are level, so a bow and a sword compare by the weapon
    content.classes["arcanist"]["grades"]["WIS"] = content.classes["arcanist"]["grades"]["INT"]   # likewise a caster's wisdom and intelligence, so a crook and a wand do
    lines = ["weapon            grade level   vs armour 0     5    12   (damage per turn: a blow that lands x hit chance x crit; the class is the one used)"]
    for category, spec in sorted(content.config["gear"]["categories"].items()):
        if spec["kind"] not in ("weapon", "focus") or spec["slot"] != "right_hand":
            continue
        for grade in "EC":
            for level in (10, 30):
                world = build_world(content, seed)
                cls = "arcanist" if spec["kind"] == "focus" else "fighter"   # one class for the weapons and one for the foci, so the rows compare
                person, c = fighter(world, content, cls, level, kit=[{"category": category, "material": "iron" if spec["kind"] in content.config["gear"]["materials"]["iron"] else "gems", "grade": grade}])
                row = []
                for armour in (0.0, 5.0, 12.0):
                    foe = combat.Combatant(key="foe", name="foe", side="foes", hp=100, max_hp=100, attack=1, armour=armour, speed=c.speed)
                    share = c.double_strike or 1.0   # gear that strikes twice makes two blows at that share each
                    est = combat.strike_estimate(cfg, c, foe, c.attack * share, c.attack_type)
                    row.append(est["hit"] / 100.0 * (est["lo"] + est["hi"]) / 2 * (1 + est["crit"] / 100.0 * c.crit_damage) * (2 if c.double_strike else 1))   # a cleave's extra target does not count
                lines.append(f"{category:<17} {grade:<5} {level:<5}        " + "  ".join(f"{x:5.1f}" for x in row) + f"   ({cls})")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["snapshot", "table", "kit"])
    parser.add_argument("--out", default="")
    parser.add_argument("--check", default="")
    parser.add_argument("--map", default="", help="with --check: old=new,old=new class ids; a row of the old file is compared as the new id (a rename holds the numbers)")
    parser.add_argument("--content", default=str(ROOT / "content"))
    args = parser.parse_args()
    content = load_content(Path(args.content))
    if args.what == "kit":
        found = kitcheck.report(content)
        print("\n".join(found) if found else "every class can use its kit and its first skills")
        sys.exit(1 if found else 0)
    if args.what == "table":
        print("\n".join(table(content)))
        return
    renames = dict(pair.split("=") for pair in args.map.split(",") if pair)
    got = snapshot(content, ids_as={new: old for old, new in renames.items()})   # a renamed class gets its old person id, so its seeded rolls are the old ones
    if args.check:
        want = json.loads(Path(args.check).read_text(encoding="utf-8"))
        want = {f"{renames.get(k.split('@')[0], k.split('@')[0])}@{k.split('@')[1]}": v for k, v in want.items()}
        bad = [k for k in sorted(set(want) | set(got)) if want.get(k) != got.get(k)]
        print(f"{len(got)} rows checked, {len(bad)} differ" + ("" if not bad else ": " + ", ".join(bad[:10])))
        sys.exit(1 if bad else 0)
    text = json.dumps(got, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {len(got)} rows to {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
