"""Faction leaders set the collective order, and factions reach for allies when threatened.

Every faction issues an order every cycle, so every faction acts, not only the strong ones.
Members of a faction weight their actions toward the order (see agents.choose_action).
"""
from __future__ import annotations

from .model import Event, OrderRecord
from .relations import allied, get_relation, shift_relation

ORDERS = {
    "press_order": ("press for order", ["order"]),
    "press_chaos": ("press for chaos", ["chaos"]),
    "raid": ("raid a hostile neighbour", ["raid"]),
    "muster": ("muster new recruits", ["recruit"]),
}


def _say(world, n: int, kind: str, text: str, actor: str | None = None, action: str | None = None) -> None:
    world.events.append(Event(cycle=n, kind=kind, text=text, actor=actor, action=action))


def _leader(world, faction):
    return world.npcs[faction.leader_id]


def _hostile_neighbour(world, faction, cfg) -> bool:
    for region in world.regions.values():
        if region.owner != faction.id:
            continue
        for neighbour_id in region.neighbors:
            owner = world.regions[neighbour_id].owner
            if owner != faction.id and get_relation(world, faction.id, owner) <= cfg["hostile_threshold"]:
                return True
    return False


def choose_order(world, faction, content) -> str:
    """The leader's read of the world: out of tolerance means act, otherwise hold or raid."""
    gap = world.pressure.order - world.pressure.chaos
    if gap < faction.desired_gap - faction.tolerance:
        return "press_order"
    if gap > faction.desired_gap + faction.tolerance:
        return "press_chaos"
    if _hostile_neighbour(world, faction, content.config["factions"]):
        return "raid"
    return "muster"


def wants_allies(world, faction, content) -> tuple[bool, str]:
    """Weak factions seek safety in numbers; order-loving factions unite when chaos rises."""
    cfg = content.config
    rivals = [f for f in world.factions if f != faction.id]
    strongest = max((world.faction_power(r) for r in rivals), default=0.0)
    if world.faction_power(faction.id) * cfg["factions"]["threat_ratio"] < strongest:
        return True, "safety in numbers"
    if world.pressure.chaos > cfg["balance"]["threshold"] and faction.desired_gap > 0:
        return True, "turmoil"
    return False, ""


def decide_orders(world, content, n: int) -> None:
    for faction in world.factions.values():
        key = choose_order(world, faction, content)
        verb, tags = ORDERS[key]
        leader = _leader(world, faction)
        faction.order_name = key
        faction.order_tags = list(tags)
        text = f"{leader.name} orders the {faction.name} to {verb}."
        world.orders.append(OrderRecord(cycle=n, faction=faction.id, name=key, tags=list(tags), text=text))
        _say(world, n, "order", text, actor=leader.id, action=key)


def run_diplomacy(world, content, n: int) -> None:
    cfg = content.config["factions"]
    for faction in world.factions.values():
        wants, reason = wants_allies(world, faction, content)
        if not wants or not faction.can_ally:
            continue
        leader = _leader(world, faction)
        partners = [
            g for g in world.factions.values()
            if g.id != faction.id and g.can_ally
            and not allied(world, faction.id, g.id, cfg["alliance_threshold"])
            and get_relation(world, faction.id, g.id) > cfg["hostile_threshold"]
        ]
        if not partners:
            _say(world, n, "diplomacy",
                 f"{faction.name} seeks allies ({reason}), but no one will stand with it.",
                 actor=leader.id)
            continue

        partner = max(partners, key=lambda g: (get_relation(world, faction.id, g.id), g.id))
        partner_wants, _ = wants_allies(world, partner, content)
        accepted = partner_wants or get_relation(world, partner.id, faction.id) >= cfg["accept_threshold"]
        if accepted:
            shift_relation(world, faction.id, partner.id, cfg["alliance_gain"],
                           f"alliance formed ({reason})", n)
            _say(world, n, "diplomacy",
                 f"{faction.name} and {partner.name} form an alliance ({reason}).", actor=leader.id)
        else:
            _say(world, n, "diplomacy",
                 f"{partner.name} declines {faction.name}'s offer of an alliance.", actor=leader.id)
