"""The Recruit window (G14 T33): everyone a player's character could ask along from where they stand, with what decides the choice, in one list.

Reads only. Asking is still the menu's own action, `ask_along` (party.py), and the window's Ask button sends it: nothing here adds a rule, a chance or a cost. A person is
listed when `ask_along` would take them as a target if the party had room (party.problem for that person alone); whether the party has room is a second fact on each
row, so a full party shows the same list with every Ask refused for that one reason. The menu's own per-person rows (`menu.companions.menu_max`) show only the first few by
closeness; the window shows everyone.

A row: {"id", "name", "level", "cls", "cls_label", "rank", "here", "walk" (how long they take to reach the character, "" when they are here), "fit_label", "look",
"slots": [{"slot", "label", "name", "grade", "bonus": {"type", "amount", "text"}, "trait"}], "stats": {...}, "hp", "max_hp", "mp", "max_mp", "ask": {"ok", "reason"}}.
The `recruit` action only opens the window: it is eligible wherever `ask_along` could be asked (the guild hall or an inn), and the page opens the window instead of doing it.
"""
from __future__ import annotations

from . import costs, equipment, party
from .combat import combatant_of_person
from .gear import label, worn_items

UNLISTED = frozenset({"ask_along"})   # the menu marks these `unlisted`: the lists show the one Recruit row, and the window sends the ask (the action stays on the menu)
NOT_THERE = "fighters are asked at the guild hall or an inn"
STATS = (("attack", "Attack", 1.0, ""), ("armour", "Armour", 1.0, ""), ("ward", "Ward", 1.0, ""), ("dodge", "Dodge", 100.0, "%"), ("speed", "Speed", 1.0, ""))


def gate(world, content, person) -> str:
    """Why nobody can be asked from here ("" when someone can): not at a guild hall or an inn, or the character is busy. The same reasons `ask_along` gives."""
    if not party.asking_place(world, content, person):
        return NOT_THERE
    return party.problem(world, content, person, [])


def places_label(content) -> str:
    kinds = (content.config.get("companions") or {}).get("places", ["guild_hall", "inn"])
    return " or ".join(content.places["kinds"][k]["label"].lower() for k in kinds if k in content.places["kinds"])


def eligible(world, content, leader) -> list:
    """Everyone `ask_along` would take as a target if there were room, sorted by level (highest first), then name. Reads only."""
    from . import knowledge
    if gate(world, content, leader):
        return []
    follows = set(party.members(world, leader.id))
    out = []
    for oid in sorted(knowledge.known_people(world, content, leader)):
        other = world.npcs.get(oid)
        if other is None or oid in follows or oid == leader.id or other.controlled_by:
            continue
        if party.problem(world, content, leader, [oid], room=False):
            continue
        out.append(other)
    out.sort(key=lambda o: (-o.level, o.name.casefold(), o.id))
    return out


def _bonus_text(bonus: dict) -> str:
    amount = round(bonus["amount"], 1)
    return {"attack": f"Attack {amount:g}", "armour": f"Armour {amount:g}", "stat": f"{bonus.get('stat', '')} +{amount:g}"}.get(bonus["type"], f"Focus +{amount:g}")


def _slots(world, content, other) -> list:
    order = {slot: n for n, slot in enumerate(content.config["gear"]["slots"])}
    rows = []
    for item in sorted((g for g in worn_items(world, other.id) if not (g.custody or g.ready)), key=lambda g: (order.get(g.slot, 99), g.id)):
        piece = equipment.piece(world, content, other, item)
        rows.append({"slot": item.slot, "label": item.slot.replace("_", " ").capitalize(), "name": label(item), "grade": item.quality, "material": item.material,
                     "bonus": {**piece["bonus"], "text": _bonus_text(piece["bonus"])}, "trait": piece["trait"], "hands": piece["hands"]})
    return rows


def _row(world, content, leader, other, room: bool) -> dict:
    from . import monster_player
    from .mana import pool
    fighter = combatant_of_person(world, other)
    here = other.place == leader.place and other.site == leader.site
    walk = ""
    if not here:
        beats, _why = party.walk_beats(world, content, leader, other)
        walk = costs.duration_label(beats, content) if beats is not None else ""
    ask = {"ok": room, "reason": "" if room else party.problem(world, content, leader, party.members(world, leader.id) + [other.id])}
    return {"id": other.id, "name": other.name, "level": other.level, "cls": other.cls, "cls_label": other.cls.replace("_", " ").capitalize(),
            "caste": party.caste_of(content, other), "caste_label": party.caste_label(content, other),
            "rank": monster_player.display_rank(content, other), "here": here, "walk": walk, "fit_label": party.fit(content, leader, other)["fit_label"],
            "slots": _slots(world, content, other),
            "stats": {key: round(getattr(fighter, key) * scale, 1 if key != "dodge" else 0) for key, _l, scale, _u in STATS},
            "hp": round(fighter.hp, 1), "max_hp": round(fighter.max_hp, 1), "mp": round(fighter.mp, 1),
            "max_mp": round(pool(world, other), 1), "ask": ask}


def view(world, content, person) -> dict:
    """The window's whole content: {"ok", "refusal", "where", "party": {"size", "max", "room", "min", "members"}, "people": [rows], "terms", "empty"}."""
    members = party.members(world, person.id)
    now = party.standing(world, content, person)
    size, most = now["size"], now["limit"]
    room = not now["full"]
    refusal = gate(world, content, person)
    people = [_row(world, content, person, other, room) for other in eligible(world, content, person)]
    where = places_label(content)
    fee = float((content.config.get("companions") or {}).get("fee", 0) or 0)
    return {"ok": True, "refusal": refusal, "where": where,
            "castes": [{"id": c, "label": party.CASTE_LABELS.get(c, c.title()) + "s"} for c in party.companion_castes(content)],
            "party": {"size": size, "max": most, "room": max(0, most - size), "min": content.config["guild"]["min_party"], "leadership": now["leadership"], "base": now["base"],
                      "full": now["full"], "over": now["over"], "why": now["why"],
                      "members": [{"id": m, "name": world.npcs[m].name} for m in members]},
            "people": people, "stats": [{"key": k, "label": lab, "unit": unit} for k, lab, _s, unit in STATS],
            "terms": {"fee": fee, "beats": 0},   # asking is `ask_along`: its cost and its time, which are none
            "empty": ("" if people else
                      "At a guild hall the roster lists every fighter in the region; at an inn, people you have met or who are standing here can be asked.")}


def problems(content) -> list:
    """Content check: the `recruit` action is instant (so the window costs no time) and ask_along is the action the window sends."""
    out = []
    spec = content.actions.get("recruit")
    if spec is None:
        return out
    if (spec.get("time") or {}).get("kind") != "instant":
        out.append("action recruit: the Recruit window takes no time: its time must be instant")
    if "ask_along" not in content.actions:
        out.append("action recruit: the window asks people along with ask_along, which is not an action")
    return out


def menu_entry(world, content, person, target_id):
    """The `ask_along` entry for someone the character knows but the menu does not list (it lists the few nearest in level: `companions.menu_max`), so the window can ask any of its
    people: {"time", "eligible", "reason"} as the menu's own entry would say, from the same requirements. None for someone the character could not name."""
    from . import knowledge
    from .rules import requirements_met
    other = world.npcs.get(target_id or "")
    if other is None or other.controlled_by or other.id == person.id or other.id not in knowledge.known_people(world, content, person):
        return None
    reason = requirements_met(content.actions["ask_along"], person, world, target_id)
    return {"action": "ask_along", "target": target_id, "time": {"kind": "instant"}, "eligible": reason is None, "reason": reason or ""}
