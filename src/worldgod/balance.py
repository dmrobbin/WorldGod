"""Order/Chaos balance and faction damping, applied once per cycle.

Pressure drifts back toward equilibrium. When one side gets too strong, counter-pressure
pushes back, so the world keeps swinging instead of settling on a winner.
"""
from __future__ import annotations

from .model import BalanceRecord
from .model import clamp


def update_balance(world, content) -> tuple[list[str], BalanceRecord]:
    """Apply decay and counter-pressure. Returns (player-facing messages, full record)."""
    cfg = content.config["balance"]
    messages: list[str] = []

    # People's power drifts back to their own base, so no one snowballs forever.
    for npc in world.npcs.values():
        npc.power += (npc.base_power - npc.power) * cfg["faction_decay"]

    p = world.pressure
    order_before, chaos_before = p.order, p.chaos
    for attr in ("order", "chaos"):
        value = getattr(p, attr)
        setattr(p, attr, value + (cfg["equilibrium"] - value) * cfg["decay"])

    counter = None
    push = cfg["counter_strength"]
    if p.order > cfg["threshold"]:
        p.order -= push
        p.chaos += push
        counter = "rebellion"
        messages.append("Order is hardening, and rebels stir in the shadows.")
    if p.chaos > cfg["threshold"]:
        p.chaos -= push
        p.order += push
        counter = "crackdown"
        messages.append("Lawlessness is spreading, and hunters ride out against it.")

    p.order = clamp(p.order, 0, 100)
    p.chaos = clamp(p.chaos, 0, 100)
    record = BalanceRecord(
        cycle=world.cycle,
        order_before=order_before, chaos_before=chaos_before,
        order_after=p.order, chaos_after=p.chaos,
        counter=counter,
    )
    return messages, record
