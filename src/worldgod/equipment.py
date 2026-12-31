"""The Equipment window: every slot, what is worn in it, what could replace it, and what is stowed or away (docs/MENUS_G7.md, M4).

Reads only. Changing a piece is the two instant actions equip_piece and stow_piece (actions.yaml; rules.py effects), taken as a counter
transaction (session.interact), so it is logged and a replay does the same. The window says when it cannot be done and why (`can_change`,
`why_not`): never in a fight, on a trip, on a shift or asleep.

A piece: {"id", "slot", "name", "category", "kind", "material", "grade", "enhancement", "enchantment", "condition", "proficiency", "bonus",
"usable", "note", "worn", "state_label", "condition_label", "family", "weight" ("" unless armour), "hands", "family_label", "weight_label", "trait" (the type's one-line effect, or "")}. An option for a slot also has "change": {"amount", "type", "text"} against what is worn there,
"changes" (the table: [{"stat", "label", "now", "new", "delta", "better", "unit"}] worked out from the fighter's own numbers with and without the piece),
"proficiency" ({"now", "new", "label"}), "blocked" (why it cannot be put on for the hands it needs, or ""), "also_takes_off" (the left-hand piece a two-hander puts
away, or "") and "step", the action. A worn piece has "changes_if_off", what the table would lose.
"""
from __future__ import annotations

import copy
import dataclasses

from . import costs, journal
from .combat import STATS, combatant_of_person
from .gear import category_info, family_of, fit_slots, hands_blocked, hands_of, label, proficiency, relic_spec, stash_items, type_trait, value, wear_slots, weight_of, worn, worn_items


CONDITION_LABELS = {"sound": "In good order", "with the smith": "With the smith", "ready to collect": "Ready to collect"}   # gear does not wear out yet
TABLE = (("attack", "Attack", 1.0, ""), ("armour", "Armour", 1.0, ""), ("ward", "Ward", 1.0, ""), ("speed", "Speed", 1.0, ""),
         ("crit_chance", "Crit chance", 100.0, "%"), ("dodge", "Dodge", 100.0, "%"), ("max_hp", "Hit points", 1.0, ""))   # (the fighter's field, its label, scale, unit)
STAT_NAMES = {"STR": "Strength", "DEX": "Dexterity", "CON": "Constitution", "INT": "Intelligence", "WIS": "Wisdom", "CHA": "Charisma"}


def bonus_of(world, content, person, item) -> tuple[dict, float]:
    """(the bonus the character gets from this piece, the proficiency it is worn at)."""
    combat = content.config["combat"]
    prof = proficiency(content, person, item)
    base = value(world, item) * prof
    info = category_info(content, item.category)
    if item.kind == "weapon" and item.slot == "right_hand":
        return {"type": "attack", "amount": round(combat["weapon_scale"] * base, 1)}, prof
    if item.kind == "armor":
        return {"type": "armour", "amount": round(combat["armour_scale"] * base, 1)}, prof
    if info.get("bonus_stat"):
        return {"type": "stat", "stat": info["bonus_stat"], "amount": round(base * info["bonus_scale"], 1)}, prof
    return {"type": "focus", "amount": round(base, 1)}, prof


def _family_label(content, category: str) -> str:
    """The family's name for the window ("Medium martial weapons"), or '' for content with none."""
    families = (getattr(content, "gear", None) or {}).get("families", {})
    return families.get(family_of(content, category), {}).get("label", "")


def _weight_label(content, category: str) -> str:
    """"Heavy" for a piece of heavy armour, '' for anything that is not armour."""
    weight = weight_of(content, category)
    return ((getattr(content, "gear", None) or {}).get("weights", {}).get(weight, {}).get("label", "")) if weight else ""


def piece(world, content, person, item) -> dict:
    bonus, prof = bonus_of(world, content, person, item)
    note = ""
    if prof <= 0:
        note = "Your class cannot use this."
    elif prof < 1:
        note = f"Unskilled: you get {round(prof * 100)} percent of its worth."
    condition = "ready to collect" if item.ready else "with the smith" if item.custody else "sound"
    return {"id": item.id, "slot": item.slot, "name": label(item), "category": item.category, "kind": item.kind, "material": item.material,
            "grade": item.quality, "enhancement": item.enhancement, "enchantment": item.enchant_name,
            "condition": condition, "condition_label": CONDITION_LABELS[condition], "worn": not item.stowed, "state_label": "Worn" if not item.stowed else "In your pack",
            "proficiency": round(prof, 2), "bonus": bonus, "usable": prof > 0, "note": note,
            "family": family_of(content, item.category), "weight": weight_of(content, item.category), "hands": hands_of(content, item.category),
            "family_label": _family_label(content, item.category), "weight_label": _weight_label(content, item.category),
            "trait": type_trait(content, item), "fits": fit_slots(content, item.category), **_relic_lines(world, content, item), **_made_by(world, item)}


def _made_by(world, item) -> dict:
    """The maker's mark on a piece: {"made_by": name} for a piece someone made (a player's own work carries their name), nothing for gear nobody made (a chest's, a starting kit's)."""
    maker = world.npcs.get(item.maker) if world is not None and getattr(item, "maker", "") else None
    return {"made_by": maker.name} if maker is not None else {}


def _relic_lines(world, content, item) -> dict:
    """What a blessed weapon adds to its card: {"relic": {"goddess", "edict"}}, the goddess by her name in the world; nothing for ordinary gear."""
    spec = relic_spec(content, item)
    if not spec:
        return {}
    goddess = getattr(world.goddesses.get(spec.get("goddess", "")), "name", "") if world is not None else ""
    return {"relic": {"goddess": goddess or spec.get("goddess", ""), "edict": spec.get("edict", "")}}


def _numbers(fighter) -> dict:
    out = {name: getattr(fighter, name) * scale for name, _label, scale, _unit in TABLE}
    out.update({f"stat:{s}": fighter.stats.get(s, 0.0) for s in STATS})
    return out


def _fighter_if(world, person, put_on: str | None, take_off: list, slot: str | None = None) -> dict:
    """The fighter's numbers as if this piece were put on (and these taken off), without touching the world: the gear table of a shallow copy of
    the world is changed, never the real one."""
    clone = copy.copy(world)
    clone.gear = dict(world.gear)
    for gid in take_off:
        clone.gear[gid] = dataclasses.replace(world.gear[gid], stowed=True)
    if put_on is not None:
        clone.gear[put_on] = dataclasses.replace(world.gear[put_on], stowed=False, **({"slot": slot} if slot else {}))
    return _numbers(combatant_of_person(clone, person))


def _table(now: dict, then: dict, primary: str) -> list:
    """[{"stat", "label", "now", "new", "delta", "better", "unit"}] for what changes between two sets of numbers, and always the piece's own stat."""
    rows = []
    labels = {name: (label, unit) for name, label, _scale, unit in TABLE}
    labels.update({f"stat:{s}": (STAT_NAMES[s], "") for s in STATS})
    for key in (*(n for n, *_ in TABLE), *(f"stat:{s}" for s in STATS)):
        delta = round(then[key] - now[key], 1)
        if delta != 0 or key == primary:
            label, unit = labels[key]
            rows.append({"stat": key.replace("stat:", ""), "label": label, "now": round(now[key], 1), "new": round(then[key], 1), "delta": delta,
                         "better": delta > 0, "unit": unit})
    rows.sort(key=lambda r: (r["stat"] != primary.replace("stat:", ""), r["label"]))
    return rows


def _primary(row: dict) -> str:
    bonus = row["bonus"]
    return {"attack": "attack", "armour": "armour", "stat": f"stat:{bonus.get('stat', 'STR')}"}.get(bonus["type"], "attack")


def _proficiency(now: dict | None, row: dict) -> dict:
    new = row["proficiency"]
    pct = lambda x: f"{round(x * 100)} percent"
    label = "Your class cannot use this" if new <= 0 else "Trained: its full worth" if new >= 1 else f"Unskilled: {pct(new)} of its worth"
    if now is not None and abs(now["proficiency"] - new) > 1e-9:
        label += f" (the piece you wear gives {pct(now['proficiency'])})"
    return {"now": None if now is None else now["proficiency"], "new": new, "label": label}


def _bonus_word(bonus: dict) -> str:
    return bonus.get("stat", bonus["type"]) if bonus["type"] != "focus" else "focus"


def _change(row: dict, current: dict | None) -> dict:
    """What swapping this piece in would change, against what is worn in the slot (or against nothing)."""
    have = current["bonus"]["amount"] if current is not None and current["bonus"]["type"] == row["bonus"]["type"] else 0.0
    amount = round(row["bonus"]["amount"] - have, 1)
    word = _bonus_word(row["bonus"])
    text = f"{amount:+g} {word}" if amount else f"no change to {word}"
    return {"amount": amount, "type": row["bonus"]["type"], "text": text}


def why_not(world, person, fighting: bool = False) -> str:
    """The reason pieces cannot be changed now, or ''."""
    if person.held or person.stand_in:
        return "Your character is logged off."
    if fighting:
        return "You are in the middle of a fight or a dungeon run: finish or leave it first."
    if person.shift:
        return "You are on a shift."
    if person.trip is not None:
        return "You are on the road."
    if person.asleep_until >= 0:
        return "You are asleep."
    return ""


def view(world, content, person, fighting: bool = False) -> dict:
    """{"slots": [...], "stowed": [...], "away": [...], "can_change", "why_not", "empty"}. Every slot of the content is listed, in order."""
    reason = why_not(world, person, fighting)
    wanted = set(wear_slots(content, person))
    wearing = {g.slot: g for g in worn_items(world, person.id) if not (g.custody or g.ready)}
    stowed = [g for g in sorted(stash_items(world, person.id), key=lambda g: (g.slot, g.id)) if not (g.custody or g.ready)]
    stowed_rows = [piece(world, content, person, g) for g in stowed]
    slots = []
    now = _numbers(combatant_of_person(world, person))
    for slot in content.config["gear"]["slots"]:
        current = piece(world, content, person, wearing[slot]) if slot in wearing else None
        if current is not None:
            current["changes_if_off"] = _table(now, _fighter_if(world, person, None, [current["id"]]), _primary(current))
            current["step"] = None if reason else {"kind": "action", "action": "stow_piece", "target": current["id"], "label": f"Take off {current['name']}",
                                                   **_timing(world, content, person, "stow_piece", current["id"])}
        options = []
        for row in stowed_rows:
            item = world.gear[row["id"]]
            if slot not in fit_slots(content, item.category):   # a ring or a bracelet is offered in each ring slot it fits: the player picks which it goes in
                continue
            row = {**row, "slot": slot}
            gone = [current["id"]] if current is not None else []
            blocked = hands_blocked(world, person, item)
            other = worn(world, person.id, "left_hand") if (row["hands"] >= 2 and slot == "right_hand") else None   # a two-hander puts the left hand's piece away
            if other is not None:
                gone.append(other.id)
            opt = {**row, "change": _change(row, current), "changes": _table(now, _fighter_if(world, person, row["id"], gone, slot), _primary(row)),
                   "blocked": blocked, "also_takes_off": label(other) if other is not None else ""}
            opt["proficiency"] = _proficiency(current, row)
            opt["proficiency_value"] = row["proficiency"]
            opt["step"] = None if (reason or not row["usable"] or blocked) else {"kind": "action", "action": "equip_piece", "target": row["id"],
                                                                      "label": f"Put on {row['name']}", **_timing(world, content, person, "equip_piece", row["id"])}
            options.append(opt)
        slots.append({"slot": slot, "label": slot.replace("_", " ").capitalize(), "wanted": slot in wanted, "worn": current, "options": options,
                      "empty": "" if current is not None else ("Nothing worn. Your class wears something here." if slot in wanted else "Nothing worn.")})
    return {"slots": slots, "stowed": stowed_rows, "away": journal.orders(world, content, person), "can_change": not reason, "why_not": reason,
            "empty": {"stowed": "Nothing put away. Take a piece off and it waits here.", "away": "Nothing is with a smith or an enchanter."}}


def compare_for_sale(world, content, person, item) -> dict:
    """What buying this piece (on a counter, or one that would be made to order) would change on the person, were they to put it on: for each slot it fits, what is worn there now
    and the numbers that move. Reads only: the piece is tried on a copy of the gear table."""
    row = piece(world, content, person, item)
    base = copy.copy(world)
    base.gear = dict(world.gear)
    base.gear[item.id] = dataclasses.replace(item, owner=person.id, stowed=True, custody=None, ready=False)
    wearing = {g.slot: g for g in worn_items(world, person.id) if not (g.custody or g.ready)}
    now = _numbers(combatant_of_person(world, person))
    slots = []
    for slot in fit_slots(content, item.category):
        current = wearing.get(slot)
        gone = [current.id] if current is not None else []
        other = worn(world, person.id, "left_hand") if (row["hands"] >= 2 and slot == "right_hand") else None
        if other is not None:
            gone.append(other.id)
        slots.append({"slot": slot, "label": slot.replace("_", " ").capitalize(), "worn": label(current) if current is not None else "", "also_takes_off": label(other) if other is not None else "",
                      "change": _change(row, piece(world, content, person, current) if current is not None else None),
                      "changes": _table(now, _fighter_if(base, person, item.id, gone, slot), _primary(row))})
    return {"name": row["name"], "kind": row["family_label"] or (row["weight_label"] + " armour" if row["weight_label"] else ""), "material": row["material"], "grade": row["grade"],
            "bonus": row["bonus"], "trait": row["trait"], "hands": row["hands"], "note": row["note"], "usable": row["usable"], "proficiency": _proficiency(None, row), "slots": slots}


def _timing(world, content, person, action_id: str, target: str) -> dict:
    info = costs.describe(world, content, person, action_id, target)
    return {"time": info["time"], "cost": info["cost"]}


def loss_if_sold(world, content, person, item) -> dict:
    """What parting with this piece would take from the person: for a worn piece the numbers that fall (as the Equipment screen's "taking off" table), for one in the pack nothing.
    Reads only."""
    row = piece(world, content, person, item)
    worn_now = not item.stowed
    changes = _table(_numbers(combatant_of_person(world, person)), _fighter_if(world, person, None, [item.id]), _primary(row)) if worn_now else []
    return {"name": row["name"], "kind": row["family_label"] or (row["weight_label"] + " armour" if row["weight_label"] else ""), "material": row["material"], "grade": row["grade"],
            "bonus": row["bonus"], "trait": row["trait"], "hands": row["hands"], "worn": worn_now, "slot": item.slot, "slot_label": item.slot.replace("_", " ").capitalize(), "changes": changes}
