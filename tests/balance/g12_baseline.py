"""G12 baselines and instruments (docs/MONSTERS_G12.md, 4.1 and T0): what the monsters are as foes against geared characters, what the brood does in 100 days,
and the experience and coin they pay. Not part of the everyday suite; the numbers it prints are the "before" side of every G12 step.

  python tests/balance/g12_baseline.py stages  [--lines marrow_brood ...] [--fights 30] [--out file.txt]
        every stage of every line (or the named lines), three of it against a geared party of four at levels 10, 30 and 50, in three kits: the party's win rate
  python tests/balance/g12_baseline.py levels  [--fights 40]
        the same stages built at higher levels (what re-levelling alone does), in the shop kit
  python tests/balance/g12_baseline.py ladder  [--fights 30] [--out file.txt]
        every stage built at its ladder level (T5) against the party of that level, in each kit
  python tests/balance/g12_baseline.py brood   --seed demo [--days 100] [--out file.json]
        the brood's roster, power against the Crown, battles, deaths and its day-100 units as fighters against geared parties
  python tests/balance/g12_baseline.py xp
        what a level costs, what a hunt and a dungeon pay, what a drop sells for, and the coin sinks
  python tests/balance/g12_baseline.py kits
        what the three kits give a class at levels 30 and 50 (attack, armour, speed, dodge)

The kits ("geared" in the G12 plan): `starter` is the G11 starting kit; `shop` is the same pieces at grade C in iron with a helmet, gauntlets, greaves and
boots (what a smithy commission gives); `end` is grade A mythril in the same pieces (the best a level 50 character can have). The party is a swordsman, a
pikeman, a conjurer and a warder, and the foes are always three of a stage. A fight is the CPU's (no player choices).
"""
import argparse
import copy
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "balance"))

from g11_baseline import fighter  # noqa: E402
from worldgod import combat, creation  # noqa: E402
from worldgod.content import build_world, load_content  # noqa: E402

PARTY = ["swordsman", "pikeman", "conjurer", "warder"]
KITS = ("starter", "shop", "end")
EXTRA_PIECES = ["helmet", "gauntlets", "greaves", "boots"]
LEVELS = (10, 30, 50)
FOES = 3


def kit_for(content, cls: str, kit: str) -> list[dict]:
    """The pieces a class wears in a kit: `starter` (the G11 starting kit), `shop` (grade C iron and the four extra armour pieces) or `end` (grade A mythril)."""
    pieces = [dict(e) for e in creation.starting_kit(content, cls)]
    if kit == "starter":
        return pieces
    grade, material = ("C", "iron") if kit == "shop" else ("A", "mythril")
    for e in pieces:
        e["grade"] = grade
        if e["material"] == "iron":
            e["material"] = material
    if all(e["category"] != "robe" for e in pieces):  # a robe wearer takes no plate
        pieces += [{"category": c, "material": material, "grade": grade} for c in EXTRA_PIECES]
    return pieces


def party(content, level: int, kit: str) -> list:
    """The party as fighters at this level in this kit, keyed p0 to p3 on the party side, with the spells and focus a computer-played caster takes on its own (`spells.spend_picks`, D15)."""
    world = build_world(content, "g12")
    out = []
    for i, cls in enumerate(PARTY):
        person, _ = fighter(world, content, cls, level, kit=kit_for(content, cls, kit))
        c = combat.combatant_of_person(world, person)
        c.key, c.side = f"p{i}", "party"
        out.append(c)
    return out


def fights(content, pty: list, foes: list, n: int, tag: str = "g12") -> tuple[float, float]:
    """(share of fights the party wins, mean members standing at the end) over n seeded fights."""
    wins = alive = 0
    for k in range(n):
        p, f = copy.deepcopy(pty), copy.deepcopy(foes)
        for i, c in enumerate(f):
            c.key, c.side = f"f{i}", "foes"
        result = combat.fight(content, random.Random(f"{tag}{k}"), p, f, can_flee=False)
        wins += result.winner == "party"
        alive += sum(1 for c in p if c.key not in result.fallen)
    return wins / n, alive / n


def stage_foe(content, line: str, index: int):
    """(the monster person, its fighter) for a stage built at its own requirement level (`monster_creation.build_monster`)."""
    from worldgod.combat import combatant_of_person
    from worldgod.monster_creation import build_monster
    world, monster = build_monster(content, {"line": line, "stage": index, "specimen": True})   # the parts of the stage's typical creature, as a hunt builds it (G12 T7)
    return monster, combatant_of_person(world, monster, side="foes")


def stages(content, lines: list[str], n: int, out) -> None:
    parties = {(lv, k): party(content, lv, k) for lv in LEVELS for k in KITS}
    heads = "  ".join(f"L{lv} {k[:4]}" for lv in LEVELS for k in KITS)
    print(f"stage  rating level hp attack armour speed | party win rate / standing, three foes, by party level and kit: {heads}", file=out)
    for line in lines:
        for index, st in enumerate(content.monsters[line]["stages"]):
            try:
                monster, c = stage_foe(content, line, index)
            except Exception as error:  # a stage that cannot be built is a finding, not a crash
                print(f"{line}/{st['id']}: cannot be built: {error}", file=out)
                continue
            foes = [copy.deepcopy(c) for _ in range(FOES)]
            cells = []
            for lv in LEVELS:
                for k in KITS:
                    win, alive = fights(content, parties[(lv, k)], foes, n)
                    cells.append(f"{win * 100:3.0f}%/{alive:.1f}")
            print(f"{line}/{st['id']:<18} {st.get('rating', '?')} L{monster.level:<3} hp{c.max_hp:6.0f} atk{c.attack:6.1f} arm{c.armour:5.1f} spd{c.speed:5.1f} | "
                  + "  ".join(cells), file=out, flush=True)


def ladder(content, lines: list[str], n: int, out) -> None:
    """The T5 table: every stage built at its ladder level (config monsters.ladder for its rating, or its own mythic level), three of it against the party at
    that same level in each kit. Even fights are 50%; the plan's band is 50% plus or minus 15 in the shop kit."""
    from worldgod import wild
    cfg = content.config["monsters"]
    cache: dict = {}
    print(f"stage  rating level | three foes built at the ladder level against the party of that level: {'  '.join(KITS)}", file=out)
    for line in lines:
        for index, st in enumerate(content.monsters[line]["stages"]):
            lv = int((st.get("requires") or {}).get("level") or cfg["ladder"][st["rating"]])
            lv = max(lv, cfg["ladder"][st["rating"]]) if st["rating"] != "F" else lv
            t = wild._build_template(content, line, index, lv)
            foes = [copy.deepcopy(t) for _ in range(FOES)]
            cells = []
            for k in KITS:
                if (lv, k) not in cache:
                    cache[(lv, k)] = party(content, lv, k)
                win, alive = fights(content, cache[(lv, k)], foes, n)
                cells.append(f"{win * 100:3.0f}%/{alive:.1f}")
            print(f"{line}/{st['id']:<18} {st['rating']} L{lv:<3} hp{t.max_hp:6.0f} atk{t.attack:6.1f} arm{t.armour:5.1f} spd{t.speed:5.1f} | " + "  ".join(cells), file=out, flush=True)


CASES = [("marrow_brood", 3, "spitter C", [7, 12, 22, 35]), ("marrow_brood", 4, "guardian B", [11, 22, 35, 50]),
         ("marrow_brood", 5, "queens_guard A", [16, 30, 50, 75, 100]), ("serpent_line", 3, "wyrm A", [16, 30, 50, 75, 100])]
PARTY_LEVELS = (10, 22, 35, 50, 75, 100)


def levels(content, n: int, out) -> None:
    from worldgod import wild
    pts = {lv: party(content, lv, "shop") for lv in PARTY_LEVELS}
    print(f"three foes of the stage, built at a level, against the shop-kit party at party level {PARTY_LEVELS}", file=out)
    for line, index, label, built in CASES:
        for lv in built:
            t = wild._build_template(content, line, index, lv)
            foes = [copy.deepcopy(t) for _ in range(FOES)]
            row = " ".join(f"L{p}:{fights(content, pts[p], foes, n)[0] * 100:3.0f}%" for p in PARTY_LEVELS)
            print(f"{label:<16} at L{lv:<3} hp{t.max_hp:5.0f} atk{t.attack:5.1f} arm{t.armour:4.1f} abilities{len(t.abilities)} | {row}", file=out, flush=True)


def brood(content, seed: str, days: int, n: int, out_json: str | None) -> dict:
    from worldgod import monsters
    from worldgod.combat import combatant_of_person
    from worldgod.cycle import run_cycle
    from worldgod.schedule import day_beats

    world = build_world(content, seed)

    def members(faction):
        return [p for p in world.npcs.values() if p.power > 0 and p.faction == faction]

    def roster() -> dict:
        mem = members("brood")
        stage_count: dict = {}
        for p in mem:
            st = (monsters.current_stage(content, p) or {}).get("id", "(" + p.cls + ")")
            stage_count[st] = stage_count.get(st, 0) + 1
        return {"members": len(mem), "power": round(sum(p.power for p in mem), 1), "mean_level": round(sum(p.level for p in mem) / max(1, len(mem)), 1),
                "top_levels": sorted((p.level for p in mem), reverse=True)[:8], "stages": stage_count}

    result = {"seed": seed, "days": days, "day0": roster(), "samples": {}}
    owners0 = {r.id: r.owner for r in world.regions.values()}
    for day in range(1, days + 1):
        for _ in range(day_beats(content)):
            run_cycle(world, content, [])
        if day % 25 == 0 or day == days:
            result["samples"][day] = roster()
    result["crown"] = {"members": len(members("crown")), "power": round(sum(p.power for p in members("crown")), 1)}
    result["power_ratio"] = round(result["samples"][days]["power"] / max(1.0, result["crown"]["power"]), 3)
    result["battles"] = len(world.battles)
    result["regions_changed"] = {r.id: [owners0[r.id], r.owner] for r in world.regions.values() if r.owner != owners0[r.id]}
    deaths = [e.text for e in world.events if e.kind == "death"]
    result["deaths"] = len(deaths)
    result["deaths_naming_brood"] = sum(1 for t in deaths if any(w in t.lower() for w in ("spitter", "guardian", "warrior", "drone", "queen maw", "larva", "warden", "spawn", "brood")))
    result["treasuries"] = {k: round(v, 1) for k, v in _treasuries(world).items()}
    mem = sorted(members("brood"), key=lambda p: -p.power)
    foes_all = [combatant_of_person(world, p, side="foes") for p in mem]
    result["top_units"] = [{"name": p.name[:40], "stage": (monsters.current_stage(content, p) or {}).get("id", p.cls), "level": p.level,
                            "hp": round(c.max_hp), "attack": round(c.attack, 1), "armour": round(c.armour, 1)} for p, c in zip(mem[:12], foes_all)]
    groups = {"top3": foes_all[:3], "top6": foes_all[:6]}
    result["fights"] = {}
    for lv in (10, 20, 30, 40, 50):
        pty = party(content, lv, "shop")
        result["fights"][lv] = {k: round(fights(content, pty, g, n, "bf")[0], 3) for k, g in groups.items()}
    if out_json:
        Path(out_json).write_text(json.dumps(result, indent=1, sort_keys=True), encoding="utf-8")
    return result


def _treasuries(world) -> dict:
    return {f.id: f.treasury for f in world.factions.values()}


def xp(content, out) -> None:
    from worldgod.character import xp_cost
    cfg = content.config
    hunt = cfg["wild"]["hunt"]
    print("level cost (xp to climb one level):", {lv: round(xp_cost(lv, cfg["character"])) for lv in (1, 10, 16, 30, 50, 75, 100)}, file=out)
    print("hunt xp for one kill by rating, at the stage's own level (no gap rule):", file=out)
    stage_level = {"F": 3, "E": 3, "D": 4, "C": 7, "B": 11, "A": 16}
    for rating, mult in hunt["xp_by_rating"].items():
        lv = stage_level[rating]
        print(f"  {rating}: level {lv}  {xp_cost(lv, cfg['character']) * hunt['xp_level_share'] * mult:6.1f} xp   drops x{hunt['drops_by_rating'][rating]}", file=out)
    d = cfg["dungeons"]
    print("dungeon treasure at rank-floor strengths (coin):", {r: round(d["reference_treasure"] * (d["reference_spend"] * s ** (1 / d["strength_exponent"]) / d["reference_spend"]) ** d["reward_exponent"], 1)
                                                                for r, s in cfg["ranks"]["strength_floor"].items() if s > 0}, file=out)
    prices = cfg["market"]["base_prices"]
    print("material prices:", {k: prices[k] for k in ("bone", "ichor", "chitin", "feather", "fang", "hide", "ember_dust", "gems", "mythril") if k in prices}, file=out)
    e = cfg["gear"]["enhancement"]
    print("enhancement attempt costs:", e["cost"], "sum", sum(e["cost"]), file=out)


def kits(content, out) -> None:
    for cls in ("swordsman", "sentinel", "conjurer"):
        for lv in (30, 50):
            for k in KITS:
                world = build_world(content, "g12k")
                _, c = fighter(world, content, cls, lv, kit=kit_for(content, cls, k))
                print(f"{cls:<10} L{lv} {k:<8} hp{c.max_hp:6.0f} atk{c.attack:6.1f} arm{c.armour:6.2f} ward{c.ward:5.2f} spd{c.speed:5.1f} dodge{c.dodge:5.2f}", file=out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["stages", "levels", "ladder", "brood", "xp", "kits"])
    parser.add_argument("--lines", nargs="*")
    parser.add_argument("--fights", type=int, default=30)
    parser.add_argument("--seed", default="demo")
    parser.add_argument("--days", type=int, default=100)
    parser.add_argument("--out")
    parser.add_argument("--content", default=str(ROOT / "content"))
    args = parser.parse_args()
    content = load_content(Path(args.content))
    sink = open(args.out, "w", encoding="utf-8") if args.out and args.what != "brood" else sys.stdout
    if args.what == "stages":
        stages(content, args.lines or sorted(content.monsters), args.fights, sink)
    elif args.what == "levels":
        levels(content, args.fights, sink)
    elif args.what == "ladder":
        ladder(content, args.lines or sorted(content.monsters), args.fights, sink)
    elif args.what == "xp":
        xp(content, sink)
    elif args.what == "kits":
        kits(content, sink)
    else:
        res = brood(content, args.seed, args.days, args.fights, args.out)
        print(json.dumps(res, indent=1, sort_keys=True))
    if sink is not sys.stdout:
        sink.close()


if __name__ == "__main__":
    main()
