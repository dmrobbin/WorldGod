"""An experiment, not a rule (docs/MONSTERS_G12.md, section 12.4): what the coin does if only officers call the levy to the banners.

Every Crown member has the faction action `call_the_levy`, and a member who is not a leader pays its 1 coin from their own purse, burned: the soldiers burn the wages
they are paid. This patches the check for one run so that only an officer (militia.is_officer) may call it, and traces the coin as coin_trace.py does.

  python tests/balance/levy_experiment.py --seed demo [--days 100] [--out file.json]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from worldgod import agents, cycle, militia, rules  # noqa: E402

LABEL = "called the levy to the banners"
_original = rules.requirements_met


def officers_only(action, actor, world, target_id=None):
    if action.get("label") == LABEL and not militia.is_officer(world, actor):
        return "only an officer calls the levy"
    return _original(action, actor, world, target_id)


rules.requirements_met = officers_only
agents.requirements_met = officers_only
cycle.requirements_met = officers_only

import coin_trace  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", default="demo")
    parser.add_argument("--days", type=int, default=100)
    parser.add_argument("--out")
    args = parser.parse_args()
    result = coin_trace.run(args.seed, args.days)
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")
    for w in result["weeks"]:
        print(f'd{w["day"]:>3} people {w["people"]:>7} ({w["people_with_coin"]:>3}/{w["humans"]}) purses {w["purses"]:>7} crown {w["treasury"].get("crown", 0):>8} '
              f'unfed {w["unfed"]:>3} starved {w["starved"]:>3} stipend {w["stipend_paid"]:>6} burned {w["burned"]:>6} {w["burned_top"][:2]}')


if __name__ == "__main__":
    main()
