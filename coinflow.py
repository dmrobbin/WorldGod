"""Where the world's coin comes from and goes: sums the coin ledger by reason over N days.

Usage: <pypy> coinflow.py [days=14] [seed=demo]    (14 days takes about 3 minutes on PyPy)
Prints what was minted (the starting endowment plus dungeon loot) and what was burned, grouped by action.
See docs/GAME_PLAN.md, Issues: "The sim economy drains coin".
"""
import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.cycle import run_cycle  # noqa: E402


def _reason(source: str) -> str:
    source = re.sub(r"^[^:]*: ", "", source)  # drop the actor's name, so the same action sums together
    return re.sub(r"\d+(\.\d+)?", "#", source)[:60]


def main() -> None:
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 14
    seed = sys.argv[2] if len(sys.argv) > 2 else "demo"
    content = load_content(Path(__file__).resolve().parent / "content")
    world = build_world(content, seed)
    endowment = world.coin_minted
    beats = content.config["time"]["clocks"]["slow_every"] * days
    for _ in range(beats):
        run_cycle(world, content, [])
    burned = collections.Counter()
    for entry in world.ledger:
        if entry.metric == "coin" and entry.subject == "burned":
            burned[_reason(entry.source)] += entry.delta
    print(f"{seed}, {days} days: endowment {endowment:.0f}, loot minted {world.coin_minted - endowment:.0f}, "
          f"burned {world.coin_burned:.0f}, left {world.coin_minted - world.coin_burned:.0f}")
    for reason, amount in burned.most_common(10):
        print(f"  {amount:9.0f}  {reason}")


if __name__ == "__main__":
    main()
