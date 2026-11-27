"""Scripted player actions, keyed by the cycle they happen in. Used for demos and tests."""
from __future__ import annotations

from .cycle import Intent


def blacksmith_commission() -> dict[int, list[Intent]]:
    """Player A commissions a weapon; Player B robs the smith the same day; A returns next cycle."""
    return {
        1: [
            Intent(
                actor_id="pa", kind="deliver", target_id="brannoc", source="player", timestamp=0.2,
                payload={
                    "items": {"ore": 1},
                    "commission": {"reward": "weapon", "requires": {"ore": 1, "supplies": 1}},
                },
            ),
            Intent(actor_id="pb", kind="action", action_id="steal", target_id="brannoc",
                   source="player", timestamp=0.7),
        ],
        2: [
            Intent(actor_id="pa", kind="collect", commission_id="com-pa-1", source="player"),
        ],
    }


SCENARIOS = {
    "none": dict,
    "blacksmith": blacksmith_commission,
}
