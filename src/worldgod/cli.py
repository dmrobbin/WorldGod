"""Run a simulated age and print what happened. Tune content/*.yaml, then rerun."""
from __future__ import annotations

import argparse
import webbrowser
from pathlib import Path

from .clock import cycle_length_hours
from .content import build_world, load_content
from .cycle import run_cycle
from .report import render_report
from .scenarios import SCENARIOS

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Simulate the world without a web UI.")
    parser.add_argument("--cycles", type=int, default=10, help="how many world cycles to run")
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
    print("Factions: " + ", ".join(f"{f.name} {f.power:.1f}" for f in world.factions.values()))
    print(f"Pressure: order {world.pressure.order:.1f}, chaos {world.pressure.chaos:.1f}")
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
    print(f"\nReport written to {report_path}")
    if not args.no_open:
        webbrowser.open(report_path.resolve().as_uri())
