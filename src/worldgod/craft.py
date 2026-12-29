"""The Enhance and Enchant windows (G14 T35): leave a piece of gear with a crafter, seeing first what it would cost, how likely it is to work and what it would give.

There is one window for each service the crafters offer: `commission_enhance` (a smith works gold into a piece, +1 a time) and `commission_enchant` (an enchanter binds a brood essence into it).
The action is the existing one and does exactly what it did: the piece goes into the crafter's keeping at once, `work.crafter_intents` has the crafter do the work after
`gear.enhancement.turnaround_beats` while the place is open, the owner pays then (the coin, and for an enchantment an essence), win or lose, and the piece waits to be collected. This module
only reads: it lists the pieces the service can work on (worn and in the pack, a piece the service cannot improve greyed with the reason), and for the piece chosen gives what the same
numbers the engine will use say: the cost, the chance, what a failure leaves, the time, and the character's numbers before and after (the Equipment screen's compare).

The crafters a place offers are the menu's own targets for the action (`agents._candidate_targets`): a smith's skills change the chance and the cost of an enhancement, an enchanter's
raise the chance and strength of an enchantment, so the window shows the numbers of the one the player picks.
Nothing here draws a random number or changes the world.
"""
from __future__ import annotations

import copy
import dataclasses

from . import costs, equipment, gear, travel
from .rules import coin_of

SERVICES = {"commission_enhance": "enhance", "commission_enchant": "enchant"}
TITLES = {"enhance": "Improve gear", "enchant": "Enchant gear"}


def service_of(action_id: str) -> str:
    return SERVICES.get(action_id, "")


def actions() -> set:
    return set(SERVICES)


def crafters(world, content, person, action_id: str) -> list:
    """The people the menu offers this service from where the character stands, lowest id first."""
    from .agents import _candidate_targets
    ids = [t for t in _candidate_targets(content.actions[action_id], person, world) if t in world.npcs]
    return [world.npcs[t] for t in sorted(ids)]


def gate(world, content, person, action_id: str, target_id=None) -> str:
    """Why this service cannot be asked for now ('' if it can)."""
    if action_id not in SERVICES:
        return "there is nothing to commission here"
    if not getattr(person, "controlled_by", ""):
        return "only a player's character commissions work here"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    if person.place and not travel.is_open(world, content, person.place):
        return "it is shut"
    found = crafters(world, content, person, action_id)
    if not found:
        return "no one here can do it"
    if target_id is not None and target_id not in {c.id for c in found}:
        return "they are not here"
    return ""


def _crafter(world, content, person, action_id: str, target_id):
    found = crafters(world, content, person, action_id)
    return next((c for c in found if c.id == target_id), found[0] if found else None)


def _passive(world, who, key: str) -> float:
    from .skills import passive_total
    return passive_total(world, who, key)


# --- the pieces ------------------------------------------------------------------------------------------------------------------------------------

def _mine(world, person) -> list:
    """What the character owns that is in their hands: worn first, then the pack (a piece with a crafter is not here: the Equipment screen lists it as away)."""
    held = [g for g in gear.by_owner(world).get(person.id, ()) if not (g.custody or g.ready)]
    return sorted(held, key=lambda g: (g.stowed, -gear.value(world, g), g.id))


def _why_not(content, service: str, item) -> str:
    """Why the service cannot work on this piece ('' if it can)."""
    if service == "enhance":
        cap = gear.enhance_cap(content)
        return f"already at +{cap}, the most a piece can take" if item.enhancement >= cap else ""
    if item.enchantment:
        return f"already enchanted ({item.enchant_name}): one enchantment to a piece"
    if not gear.enchant_options_for(content, item):
        return "no enchantment suits this piece"
    return ""


def _row(world, content, person, item, service: str, crafter) -> dict:
    piece = equipment.piece(world, content, person, item)
    reason = _why_not(content, service, item)
    row = {"id": item.id, "name": piece["name"], "kind": piece["family_label"] or (piece["weight_label"] + " armour").strip(), "material": piece["material"], "grade": piece["grade"],
           "bonus": piece["bonus"], "hands": piece["hands"], "worn": not item.stowed, "slot_label": item.slot.replace("_", " ").capitalize(), "enhancement": item.enhancement,
           "enchantment": item.enchant_name, "reason": reason, "note": piece["note"]}
    if service == "enhance" and not reason:
        row.update({"from": item.enhancement, "to": item.enhancement + 1, "cost": round(gear.enhance_cost(content, item.enhancement, world, crafter), 2),
                    "chance": round(gear.enhance_chance(content, item.enhancement, world, crafter), 4)})
    if service == "enchant" and not reason:
        options = gear.enchant_options_for(content, item)
        row.update({"options": len(options), "cost_from": round(min(gear.enchant_cost(content, o) for o in options), 2)})
    return row


def _time(world, content, crafter=None, item=None) -> dict:
    """The wait: the crafter's turnaround, and with a piece and a crafter how long until it is really ready, found by the rule `work.crafter_intents` follows (the smithy's hours, the
    queue the crafter already has): the same estimate the old row gave."""
    beats = int(content.config["gear"]["enhancement"].get("turnaround_beats", 0))
    ready = costs.ready_in(world, content, crafter, item, world.cycle) if crafter is not None and item is not None else None
    return {"beats": beats, "label": costs.duration_label(beats, content) if beats else "no time", "ready_in": ready, "ready_label": costs.duration_label(ready, content) if ready else ""}


def view(world, content, person, action_id: str, target_id=None) -> dict:
    """The window's whole content: who can do it, the character's coin, and each piece with what the service can do for it. Reads only."""
    service = service_of(action_id)
    if not service:
        raise ValueError("there is nothing to commission here")
    refusal = gate(world, content, person, action_id, target_id)
    out = {"action": action_id, "target": target_id, "service": service, "title": TITLES[service], "coin": round(coin_of(world, person), 2), "refusal": refusal, "crafters": [],
           "pieces": [], "essences": [], "time": _time(world, content), "turnaround": content.config["gear"]["enhancement"].get("turnaround_beats", 0)}
    if refusal:
        return out
    chosen = _crafter(world, content, person, action_id, target_id)
    out["target"] = chosen.id
    out["crafters"] = [{"id": c.id, "name": c.name, "level": c.level, "class": c.cls.replace("_", " ").capitalize(), "selected": c.id == chosen.id} for c in crafters(world, content, person, action_id)]
    out["pieces"] = [_row(world, content, person, g, service, chosen) for g in _mine(world, person)]
    if service == "enchant":
        cfg = content.config["gear"]["enchantment"]
        out["essences"] = [{"grade": g, "count": int(person.inventory.get(f"brood_essence_{g}", 0.0)), "strength": cfg["tier_strength"][g]} for g in "FEDCBA"
                           if person.inventory.get(f"brood_essence_{g}", 0.0) >= 1.0]
    return out


# --- what a chosen piece would become --------------------------------------------------------------------------------------------------------------

def _worn_numbers(world, content, person, item) -> dict:
    """The fighter's numbers with this piece worn in its own slot (what is there goes to the pack), as the Equipment screen's compare does, so a piece in the pack is compared too."""
    base = copy.copy(world)
    base.gear = dict(world.gear)
    base.gear[item.id] = item
    wearing = {g.slot: g for g in gear.worn_items(world, person.id) if not (g.custody or g.ready)}
    current = wearing.get(item.slot)
    gone = [current.id] if current is not None and current.id != item.id else []
    other = gear.worn(world, person.id, "left_hand") if (gear.hands_of(content, item.category) >= 2 and item.slot == "right_hand") else None
    if other is not None and other.id != item.id:
        gone.append(other.id)
    return equipment._fighter_if(base, person, item.id, gone, item.slot)


def _compare(world, content, person, before, after) -> dict:
    now, then = _worn_numbers(world, content, person, before), _worn_numbers(world, content, person, after)
    row = equipment.piece(world, content, person, before)
    return {"worn": not before.stowed, "slot_label": before.slot.replace("_", " ").capitalize(), "changes": equipment._table(now, then, equipment._primary(row)),
            "bonus_now": row["bonus"], "bonus_after": equipment.piece(world, content, person, after)["bonus"]}


def _enchant_lines(world, after) -> list:
    return [gear._key_text(key, amount) for key, amount in gear.enchant_effects(world, after).items()]


def detail(world, content, person, action_id: str, target_id, piece_id: str, option: str = "", essence: str = "") -> dict:
    """What leaving this piece with this crafter would cost, how likely it is to work, and what it would become. Reads only."""
    service = service_of(action_id)
    blocked = gate(world, content, person, action_id, target_id)
    if blocked:
        raise ValueError(blocked)
    item = world.gear.get(piece_id)
    if item is None or item.owner != person.id or item.custody or item.ready:
        raise ValueError("you do not have that piece in your hands")
    crafter = _crafter(world, content, person, action_id, target_id)
    reason = _why_not(content, service, item)
    row = _row(world, content, person, item, service, crafter)
    out = {"service": service, "piece": row, "crafter": {"id": crafter.id, "name": crafter.name, "level": crafter.level}, "reason": reason, "time": _time(world, content, crafter, item),
           "coin": round(coin_of(world, person), 2), "refusal": reason, "crafters": []}
    if reason:
        return out
    if service == "enhance":
        cost = gear.enhance_cost(content, item.enhancement, world, crafter)
        chance = gear.enhance_chance(content, item.enhancement, world, crafter)
        after = dataclasses.replace(item, enhancement=item.enhancement + 1)
        double = _passive(world, crafter, "enhance_double")
        refund = _passive(world, crafter, "enhance_refund")
        out.update({"cost": {"coin": round(cost, 2), "essence": None}, "chance": round(chance, 4), "from": item.enhancement, "to": item.enhancement + 1, "double": round(double, 4),
                    "compare": _compare(world, content, person, item, after),
                    "failure": ("The crafter returns your coin and the piece comes back unchanged." if refund else
                                f"You still pay {_c(cost)} coin and the piece comes back unchanged."),
                    "short": round(max(0.0, cost - coin_of(world, person)), 2)})
        out["refusal"] = refusal(world, content, person, action_id, crafter.id, {"piece": piece_id})
        out["crafters"] = [{"id": c.id, "name": c.name, "level": c.level, "selected": c.id == crafter.id, "cost": round(gear.enhance_cost(content, item.enhancement, world, c), 2),
                            "chance": round(gear.enhance_chance(content, item.enhancement, world, c), 4)} for c in crafters(world, content, person, action_id)]
        return out
    cfg = content.config["gear"]["enchantment"]
    options = gear.enchant_options_for(content, item)
    grades = [g for g in "FEDCBA" if person.inventory.get(f"brood_essence_{g}", 0.0) >= 1.0]
    grade = essence if essence in grades else (grades[-1] if grades else "F")
    pick = option if option in options else options[0]
    boost = _passive(world, crafter, "enchant_strength")
    listing = []
    for o in options:
        spec = cfg["options"][o]
        probe = dataclasses.replace(item, enchantment=o, enchant_tier=grade, enchant_name=spec["label"], enchant_boost=boost)
        listing.append({"id": o, "label": spec["label"], "rarity": spec["rarity"], "cost": round(gear.enchant_cost(content, o), 2), "description": spec.get("description", ""),
                        "chance": round(min(1.0, gear.enchant_success(content, o) + _passive(world, crafter, "enchant_success")), 4), "lines": _enchant_lines(world, probe)})
    chosen = next(o for o in listing if o["id"] == pick)
    after = dataclasses.replace(item, enchantment=pick, enchant_tier=grade, enchant_name=chosen["label"], enchant_boost=boost)
    out.update({"options": listing, "option": pick, "grade": grade, "has_essence": bool(grades), "grades": [{"grade": g, "count": int(person.inventory.get(f"brood_essence_{g}", 0.0)),
                "strength": cfg["tier_strength"][g]} for g in grades], "cost": {"coin": chosen["cost"], "essence": {"grade": grade, "count": 1} if grades else None},
                "chance": chosen["chance"], "lines": chosen["lines"], "compare": _compare(world, content, person, item, after),
                "failure": f"You still pay {_c(chosen['cost'])} coin and lose the essence, and the piece comes back without an enchantment.",
                "short": round(max(0.0, chosen["cost"] - coin_of(world, person)), 2)})
    out["refusal"] = refusal(world, content, person, action_id, crafter.id, {"piece": piece_id, "option": pick, "essence": grade}) if grades else "you carry no brood essence to imbue it with"
    out["crafters"] = [{"id": c.id, "name": c.name, "level": c.level, "selected": c.id == crafter.id,
                        "chance": round(min(1.0, gear.enchant_success(content, pick) + _passive(world, c, "enchant_success")), 4), "cost": chosen["cost"]}
                       for c in crafters(world, content, person, action_id)]
    return out


def _c(amount: float) -> str:
    return f"{amount:.2f}".rstrip("0").rstrip(".") or "0"


# --- the refusal ----------------------------------------------------------------------------------------------------------------------------------

def refusal(world, content, person, action_id: str, target_id, choices) -> str:
    """Why this order cannot be given now ('' if it can): the crafter's and the character's state, the piece, then the engine's own requirements with the same choices, so the
    window says what `session.interact` would say."""
    reason = gate(world, content, person, action_id, target_id)
    if reason:
        return reason
    choices = dict(choices or {})
    service = service_of(action_id)
    item = world.gear.get(choices.get("piece") or "")
    if item is None or item.owner != person.id or item.custody or item.ready:
        return "choose a piece to leave"
    reason = _why_not(content, service, item)
    if reason:
        return reason
    from .rules import requirements_met
    action = content.actions[action_id]
    world.choices = choices
    try:
        return requirements_met(action, person, world, target_id) or ""
    finally:
        world.choices = {}
