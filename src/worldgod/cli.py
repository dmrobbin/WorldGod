"""Run a simulated age and print what happened. Tune content/*.yaml, then rerun."""
from __future__ import annotations

import argparse
import webbrowser
from pathlib import Path

from .clock import cycle_length_hours
from .content import build_world, load_content
from .cycle import run_cycle
from .interpreter import require_pypy
from .report import render_report
from .scenarios import SCENARIOS

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> None:
    import sys
    require_pypy()
    args_in = sys.argv[1:] if argv is None else argv
    if args_in[:1] == ["dungeon"]:  # the dungeon sandbox: make dungeons alone and look at them
        return _dungeon_sandbox(args_in[1:])
    if args_in[:1] == ["codex"]:  # the codex: every class and skill, as clickable pages
        return _codex(args_in[1:])
    if args_in[:1] == ["designer"]:  # the designer: a page for drafting classes, skills and abilities
        return _designer(args_in[1:])
    parser = argparse.ArgumentParser(description="Simulate the world without a web UI.")
    parser.add_argument("--cycles", type=int, default=100, help="how many world cycles to run")
    parser.add_argument("--seed", default="demo", help="same seed + same content = same age")
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), default="blacksmith")
    parser.add_argument("--content", type=Path, default=ROOT / "content")
    parser.add_argument("--report", type=Path, default=None,
                        help="where to write the HTML report (default: reports/<seed>.html)")
    parser.add_argument("--no-open", action="store_true",
                        help="write the report but don't open it in the browser")
    args = parser.parse_args(argv)

    content = load_content(args.content)
    world = build_world(content, args.seed)
    scripted = SCENARIOS[args.scenario]()

    t = content.config["time"]
    print(f"Day = {t['day_hours']} real hours. Cycle = {t['cycle_days']} in-game day(s), "
          f"{cycle_length_hours(t['day_hours'], t['cycle_days'])} real hours.")

    for _ in range(args.cycles):
        upcoming = scripted.get(world.cycle + 1, [])
        events = run_cycle(world, content, upcoming)
        print(f"\nCycle {world.cycle}")
        if not events:
            print("  (quiet)")
        for event in events:
            print(f"  [{event.kind}] {event.text}")

    print("\n--- Summary ---")
    for region in world.regions.values():
        owner = world.factions[region.owner].name
        print(f"{region.name}: held by {owner}, defense {region.defense:.1f}, stability {region.stability:.0f}")
    print("Factions: " + ", ".join(f"{f.name} {world.faction_power(f.id):.1f}" for f in world.factions.values()))
    print(f"Order/chaos score: {world.pressure.score:+.1f} (-100 is full chaos, +100 is full order)")
    print(f"Echoes in the world: {len(world.echoes)}")
    for quest in world.quests:
        print(f"Quest for {world.players[quest['player_id']].name}: {quest['kind']} ({quest['status']})")
    for commission in world.commissions.values():
        print(f"Commission {commission.id}: {commission.status}")
    problems = [e for e in world.events if e.kind == "invariant"]
    print(f"Invariant violations: {len(problems)}")

    report_path = args.report or ROOT / "reports" / f"{args.seed}.html"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_report(world, content, f"Age {args.seed}"), encoding="utf-8")
    from .chronicle import chronicle_markdown
    story_path = report_path.with_name(f"{report_path.stem}-chronicle.md")
    story_path.write_text(chronicle_markdown(world, content), encoding="utf-8")
    print(f"\nReport written to {report_path}")
    print(f"Chronicle written to {story_path}")
    if not args.no_open:
        webbrowser.open(report_path.resolve().as_uri())


def _dungeon_sandbox(argv: list[str]) -> None:
    from .sandbox import run
    parser = argparse.ArgumentParser(prog="simulate.py dungeon",
                                     description="Make dungeons on their own and describe them.")
    parser.add_argument("--theme", default="undead", help="a theme from content/dungeons.yaml")
    parser.add_argument("--spend", type=float, default=None,
                        help="power the god spends (30 is standard). Default: the middle of the --rank band")
    parser.add_argument("--seed", default="demo", help="same seed, theme and spend = same dungeon")
    parser.add_argument("--count", type=int, default=1, help="how many dungeons to make")
    parser.add_argument("--content", type=Path, default=ROOT / "content")
    parser.add_argument("--party", type=int, default=0,
                        help="send a party of this many combat-caste people through the dungeon, many times")
    parser.add_argument("--level", type=int, default=4, help="the party's level (its rank must reach the dungeon's)")
    parser.add_argument("--runs", type=int, default=50, help="how many runs to make, with --party")
    parser.add_argument("--potions", type=int, default=0, help="healing potions each party member carries")
    parser.add_argument("--rank", default="F", help="the party's rank, F to A")
    parser.add_argument("--camp", action="store_true", help="each party member carries a camp kit (one kit heals the party in a safe room)")
    parser.add_argument("--campaign", type=int, default=0,
                        help="instead of many runs, one party tries the dungeon up to this many times, resting between")
    args = parser.parse_args(argv)
    content = load_content(args.content)
    from . import ranks
    from .dungeon import spend_for
    if args.spend is None:  # by default, a dungeon of the rank being tested
        args.spend = spend_for(content.config["dungeons"], ranks.mid_strength(content, args.rank))
    if args.campaign:
        from .sandbox import campaign
        print(campaign(content, args.theme, args.spend, args.seed, size=args.party or 4, level=args.level,
                       rank=args.rank, attempts=args.campaign))
        return
    if args.party:
        from .sandbox import party_trials
        print(party_trials(content, args.theme, args.spend, args.seed, size=args.party, level=args.level,
                           runs=args.runs, potions=args.potions, camp_kit=args.camp, rank=args.rank))
        return
    print(run(content, args.theme, args.spend, args.seed, args.count))


def _designer(argv: list[str]) -> None:
    from .designer import build
    parser = argparse.ArgumentParser(prog="simulate.py designer",
                                     description="Write the designer page, for drafting classes and skills.")
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "designer" / "index.html")
    parser.add_argument("--content", type=Path, default=ROOT / "content")
    parser.add_argument("--no-open", action="store_true", help="write the page without opening it")
    args = parser.parse_args(argv)
    content = load_content(args.content)
    page = build(content, args.out)
    print(f"Designer written: {page}")
    if not args.no_open:
        webbrowser.open(page.resolve().as_uri())


def _codex(argv: list[str]) -> None:
    from .codex import build
    parser = argparse.ArgumentParser(prog="simulate.py codex",
                                     description="Write the clickable class and skill reference.")
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "codex")
    parser.add_argument("--content", type=Path, default=ROOT / "content")
    parser.add_argument("--no-open", action="store_true", help="write the pages without opening the index")
    args = parser.parse_args(argv)
    content = load_content(args.content)
    counts = build(content, args.out)
    index = args.out / "index.html"
    print(f"Codex written: {counts['classes']} classes, {counts['skills']} skills, {counts['pages']} pages.")
    print(f"Open {index}")
    if not args.no_open:
        webbrowser.open(index.resolve().as_uri())

