"""Every place coin is burned, with the amounts over the first days (docs/MONSTERS_G12.md, section 13): the ledger's "burned" entries by label, plus who paid.

  python tests/balance/burn_list.py [--seed demo] [--days 7]
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from coin_trace import bucket  # noqa: E402
from worldgod.content import build_world, load_content  # noqa: E402
from worldgod.cycle import run_cycle  # noqa: E402
from worldgod.schedule import day_beats  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", default="demo")
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    content = load_content(ROOT / "content")
    world = build_world(content, args.seed)
    for _ in range(day_beats(content) * args.days):
        run_cycle(world, content, [])
    burned = Counter()
    for e in world.ledger:
        if e.metric == "coin" and e.subject == "burned":
            burned[bucket(e.source)] += e.delta
    print(f"coin burned in {args.days} days: {sum(burned.values()):.0f} of {world.coin_minted:.0f} minted")
    for label, amount in burned.most_common():
        print(f"{amount:>9.1f}  {label}")


if __name__ == "__main__":
    main()
