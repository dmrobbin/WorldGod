"""G12 T6: what a roadside hunt meets at a given level (docs/MONSTERS_G12.md, section 14): per band on offer, the kinds a hunter of that level can be sent
against (wild.ready_kinds), the group sizes the band allows (config wild.hunt.group) and how a shop-kit party of four of that level fares against each
kind, in each group size. A kind is drawn by weight (1 + living creatures); here every kind is weighed alike.

  python tests/balance/g12_hunts.py [--levels 1 12 22 35] [--fights 20] [--kit shop] [--solo] [--out file.txt]
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "balance"))

from g12_baseline import fights, party  # noqa: E402
from worldgod import wild  # noqa: E402
from worldgod.content import load_content  # noqa: E402


def sizes(content, band: str, level: int) -> list[int]:
    """The group sizes a hunt of this band can be (the creature drawn and its adds), for a hunter of this level."""
    cfg = wild.hunt_cfg(content)["group"]
    low, high = cfg["adds"][band]
    if level <= wild.hunt_cfg(content)["newbie_levels"]:
        high = min(high, cfg["newbie_max_adds"])
    return [1 + n for n in range(low, high + 1)]


def hunt(content, kind: str, band: str, level: int, size: int, pty: list, n: int) -> tuple[float, float]:
    rep = wild._member(content, kind, content.wild[kind]["stage"], level, "")
    rep.update({"band": band, "warning": "", "adds": [wild._member(content, kind, rep["stage"], level, "") for _ in range(size - 1)]})
    return fights(content, pty, wild.foes_of_rep(content, rep, "f"), n, tag=f"hunt-{kind}-{size}-")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", nargs="*", type=int, default=[1, 12, 22, 35])
    ap.add_argument("--fights", type=int, default=20)
    ap.add_argument("--kit", default="shop")
    ap.add_argument("--solo", action="store_true", help="the swordsman alone instead of the party of four")
    ap.add_argument("--content", default=str(ROOT / "content"), help="another content directory (the T5 content, to compare)")
    ap.add_argument("--out")
    args = ap.parse_args()
    content = load_content(Path(args.content))
    lines = []
    for level in args.levels:
        pty = party(content, level, args.kit)[:1] if args.solo else party(content, level, args.kit)
        lines.append(f"\nlevel {level}: bands on offer {wild.bands_for(content, level)}  ({"the swordsman alone" if args.solo else "party of four"}, {args.kit} kit, {args.fights} fights per cell)")
        for band in wild.bands_for(content, level):
            used, kinds = wild.ready_kinds(content, band, level)
            if used != band:
                continue
            gs = sizes(content, band, level)
            lines.append(f"  {band} ({wild.hunt_cfg(content)['bands'][band]}): group sizes {gs}, {len(kinds)} kinds")
            totals = {g: [] for g in gs}
            for kind in kinds:
                row = {g: hunt(content, kind, band, level, g, pty, args.fights)[0] for g in gs}
                for g, w in row.items():
                    totals[g].append(w)
                lines.append(f"    {kind:<18} {content.wild[kind]['stage']:<16} {content.wild[kind]['rating']}  " + "  ".join(f"x{g} {100 * w:3.0f}%" for g, w in row.items()))
            lines.append("    all kinds alike:    " + "  ".join(f"x{g} {100 * sum(v) / len(v):3.0f}%" for g, v in totals.items()) + f"   mean {100 * sum(sum(v) for v in totals.values()) / sum(len(v) for v in totals.values()):3.0f}%")
    text = "\n".join(lines)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
