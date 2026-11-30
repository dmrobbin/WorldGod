"""The ledger of divine power, kept like the ledger of coin (money.py).

Power lives in two kinds of account:
  - a god's pool (world.gods[id].power): what they can spend now;
  - a reserve (world.power_reserves[holder]): power a god has committed to something, such as a dungeon,
    which it returns to the god when that thing ends.

Power enters the world only as starting power or a god's income (world.power_minted). It leaves only by
burning (world.power_burned). Everything else is a transfer. So at all times:
    total power == power_minted - power_burned
The invariant check in invariants.py enforces this every cycle.
"""
from __future__ import annotations


def total_power(world) -> float:
    """All the power in the world: in gods' pools and in reserves."""
    return sum(g.power for g in world.gods.values()) + sum(world.power_reserves.values())


def income(world, god_id: str, reason: str) -> float:
    """A god gains their income for the cycle. This is the only way power enters the world after the start."""
    god = world.gods[god_id]
    amount = god.income
    if amount <= 0:
        return 0.0
    god.power += amount
    world.power_minted += amount
    world.record("power", god_id, reason, amount)
    return amount


def commit(world, god_id: str, holder: str, amount: float, reason: str) -> float:
    """A god commits up to `amount` of their power to a holder (e.g. a dungeon). Returns what was committed."""
    god = world.gods[god_id]
    moved = min(amount, max(0.0, god.power))
    if moved <= 0:
        return 0.0
    god.power -= moved
    world.power_reserves[holder] = world.power_reserves.get(holder, 0.0) + moved
    world.record("power", holder, reason, moved)
    return moved


def release(world, holder: str, god_id: str, amount: float, reason: str) -> float:
    """A holder returns up to `amount` of its reserve to the god who committed it. Returns what came back."""
    held = world.power_reserves.get(holder, 0.0)
    back = min(amount, held)
    if back <= 0:
        return 0.0
    world.power_reserves[holder] = held - back
    if world.power_reserves[holder] <= 1e-9:
        del world.power_reserves[holder]
    world.gods[god_id].power += back
    world.record("power", god_id, reason, back)
    return back


def burn(world, holder: str, amount: float, reason: str) -> float:
    """Power spent for good out of a reserve, e.g. on a dungeon's fittings. It leaves the world."""
    held = world.power_reserves.get(holder, 0.0)
    gone = min(amount, held)
    if gone <= 0:
        return 0.0
    world.power_reserves[holder] = held - gone
    if world.power_reserves[holder] <= 1e-9:
        del world.power_reserves[holder]
    world.power_burned += gone
    world.record("power", "burned", reason, gone)
    return gone
