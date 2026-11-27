"""Shared rules: when an action may run, and what it changes.

Used by NPC decisions and by the cycle, so both play by the same rules.
"""
from __future__ import annotations

from .model import NPC, World, clamp
from .relations import allied

# Effect keys handled directly. Prefixed keys (target_stock_*, stock_*) are handled too.
SIMPLE_EFFECTS = {
    "wealth", "knowledge", "power", "order", "chaos",
    "stability", "defense", "contest", "target_wealth",
}


def entity(world: World, eid: str):
    if eid in world.npcs:
        return world.npcs[eid]
    if eid in world.players:
        return world.players[eid]
    raise KeyError(f"unknown entity {eid!r}")


def _power_of(world: World, actor) -> float:
    """A faction member's power counts toward the faction; a player's is their own."""
    return world.faction_power(actor.faction) if isinstance(actor, NPC) and actor.faction else actor.power


def requirements_met(action: dict, actor, world: World, target_id: str | None = None) -> str | None:
    """Return None if the action may run now, otherwise the reason it can't."""
    req = action.get("requires", {})
    effects = action.get("effects", {})

    if actor.wealth < req.get("wealth_min", 0):
        return "not enough gold"
    for item, need in req.get("stock", {}).items():
        if actor.inventory.get(item, 0) < need:
            return f"not enough {item}"
    if "faction_power_min" in req and _power_of(world, actor) < req["faction_power_min"]:
        return "not strong enough yet"
    if effects.get("contest") and (not isinstance(actor, NPC) or actor.faction is None):
        return "only factions can contest regions"

    kind = action.get("target")
    if kind == "npc_in_region":
        target = world.npcs.get(target_id)
        if target is None:
            return "no such person"
        if target.region != actor.region:
            return "they are not here"
        if target.wealth < req.get("target_wealth_min", 0):
            return "they have nothing worth taking"
    elif kind == "adjacent_enemy_region":
        if target_id not in world.regions[actor.region].neighbors:
            return "not next door"
        if world.regions[target_id].owner == getattr(actor, "faction", None):
            return "already held by them"
    return None


def apply_effects(action: dict, actor, target_id: str | None, world: World, rng) -> dict:
    """Apply an action's effects. Returns what changed hands and any contest outcome."""
    result: dict = {"taken": {}, "contest": None}
    region = world.regions[actor.region]
    target = world.npcs.get(target_id)

    for key, value in action.get("effects", {}).items():
        if key == "wealth":
            actor.wealth = max(0.0, actor.wealth + value)
        elif key == "knowledge":
            actor.knowledge = max(0.0, actor.knowledge + value)
        elif key == "power":
            actor.power = max(0.0, actor.power + value)
        elif key in ("order", "chaos"):
            setattr(world.pressure, key, getattr(world.pressure, key) + value)
        elif key == "stability":
            region.stability = clamp(region.stability + value, 0, 100)
        elif key == "defense":
            region.defense = max(0.0, region.defense + value)
        elif key == "target_wealth":
            taken = min(target.wealth, -value)
            target.wealth -= taken
            actor.wealth += taken
            result["taken"]["gold"] = taken
        elif key.startswith("target_stock_"):
            item = key[len("target_stock_"):]
            taken = min(target.inventory.get(item, 0.0), -value)
            target.inventory[item] = target.inventory.get(item, 0.0) - taken
            actor.inventory[item] = actor.inventory.get(item, 0.0) + taken
            result["taken"][item] = taken
        elif key.startswith("stock_"):
            item = key[len("stock_"):]
            actor.inventory[item] = max(0.0, actor.inventory.get(item, 0.0) + value)
        elif key == "contest":
            result["contest"] = _contest(world, actor, target_id, rng)
        else:
            raise ValueError(f"unknown effect {key!r}")
    return result


def bloc_power(world: World, faction_id: str) -> float:
    """A faction's strength in a fight: its own power plus half of each ally's ("safety in numbers")."""
    threshold = world.settings["factions"]["alliance_threshold"]
    allies = [f for f in world.factions
              if f != faction_id and allied(world, faction_id, f, threshold)]
    return world.faction_power(faction_id) + 0.5 * sum(world.faction_power(a) for a in allies)


def _contest(world: World, actor, region_id: str, rng) -> str:
    region = world.regions[region_id]
    attack = bloc_power(world, actor.faction) + rng.uniform(0, 5)
    if attack > region.defense:
        region.owner = actor.faction
        region.defense = world.faction_power(actor.faction)  # new holders must build their own defences
        return "won"
    actor.power = max(0.0, actor.power - 1)
    return "lost"
