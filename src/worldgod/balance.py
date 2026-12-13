"""The order/chaos balance, applied once per cycle.

The realm has one score from -100 (full chaos) to +100 (full order). It drifts back toward the
middle each cycle. If it goes past the order threshold, rebellion pushes it back toward chaos;
if it drops below the chaos threshold, a crackdown pushes it back toward order. So the realm
keeps swinging instead of settling on a winner.
"""
from __future__ import annotations

from .model import BalanceRecord


def update_balance(world, content) -> tuple[list[str], BalanceRecord]:
    """Apply decay and counter-pressure. Returns (player-facing messages, full record)."""
    cfg = content.config["balance"]
    messages: list[str] = []

    # People's power and coin drift back to their own starting values, so no one snowballs forever.
    # A blessed person drifts back to base plus the blessing's boost, so the boost holds while the blessing does.
    for npc in world.npcs.values():
        if npc.away:
            continue  # inside a dungeon: nothing in the world reaches them (instance.py)
        blessing_boost = sum(c.boost for c in world.champions if c.npc_id == npc.id)
        target = npc.base_power + blessing_boost
        npc.power += (target - npc.power) * cfg["faction_decay"]

    p = world.pressure
    before = p.score
    drift = p.shift((cfg["equilibrium"] - p.score) * cfg["decay"])
    world.record("score", "", "drift toward equilibrium", drift)

    counter = None
    # counter-pressure grows with how far past its threshold the realm has been pushed
    if p.score > cfg["threshold"]:
        push = cfg["counter_strength"] + cfg["counter_gain"] * (p.score - cfg["threshold"])
        moved = p.shift(-push)
        counter = "rebellion"
        world.record("score", "", "counter-pressure: rebellion", moved)
        messages.append("Order is hardening, and rebels stir in the shadows.")
    elif p.score < cfg["chaos_threshold"]:
        push = cfg["counter_strength"] + cfg["counter_gain"] * (cfg["chaos_threshold"] - p.score)
        moved = p.shift(push)
        counter = "crackdown"
        world.record("score", "", "counter-pressure: crackdown", moved)
        messages.append("Lawlessness is spreading, and hunters ride out against it.")

    record = BalanceRecord(
        cycle=world.cycle,
        score_before=before, score_after=p.score,
        counter=counter,
    )
    return messages, record
