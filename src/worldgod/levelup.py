"""The Level Up screen's data: what a player's character was before a run of level-ups and what they are now.

The server works out both snapshots (the page never subtracts): when experience is paid to a player's character and it is enough for a new level,
`note_before` keeps how they stood just before (once, however many levels follow), and `note_after` writes the finished record.
Levels earned before the player has seen the screen add to one record: it keeps the first "before" and the newest "after", so three levels in a
row read "Level 3 -> 6", not three screens. Experience is paid in cycle._grant_xp, so a player's dungeon experience (paid after each fight of the run, X1; a computer's party is paid when it comes out) lands
there too, and the record waits until the page asks for it.

The record is plain data in `world.settings["level_ups"]` (a saved world keeps it) and nothing in the simulation reads it: `acknowledge` removes it
(POST /api/player/level_up) and is not part of the replay.

record(world, content, person_id) -> None or {
    "name", "class", "class_label", "level_from", "level_to", "levels": int, "beat",
    "stats":  [{"id": "STR", "name": "Strength", "from": 8.0, "to": 9.1, "change": 1.1, "changed": True, "notable": True}],   # base stats, in the sheet's order
                                                                        # (stats grow in fractions: an F grade adds about 0.15 a level; "changed" is that the shown number moved,
                                                                        # "notable" that it grew by a quarter point a level or more: the page dims the rest)
    "hp":     {"from": 33.0, "to": 39.0, "change": 6.0, "changed": True},                                    # the most hit points they can have
    "mp":     {"from": 8.0, "to": 10.0, "change": 2.0, "changed": True},                                     # the whole mana pool
    "skills": [{"id", "label", "kind", "level", "description", "new": bool}],                                  # everything they know now, newest first
    "new_skills": [ids],
}"""
from __future__ import annotations

from .names import title_case

STAT_NAMES = {"STR": "Strength", "DEX": "Dexterity", "CON": "Constitution", "INT": "Intelligence", "WIS": "Wisdom", "CHA": "Charisma"}
STAT_ORDER = ("STR", "DEX", "CON", "INT", "WIS", "CHA")
SMALL = 0.05   # a change under this is shown as no change: the page shows one decimal
NOTABLE_PER_LEVEL = 0.25   # a stat that grew by less than this for each level gained is "quiet": the page dims it (an F grade grows about 0.15 a level, an E about 0.25)


def _store(world) -> dict:
    return world.settings.setdefault("level_ups", {})


def snapshot(world, content, person) -> dict:
    """How the character stands now, as plain data: level, class, base stats, the biggest hit point and mana numbers, and every skill they know."""
    from .combat import combatant_of_person
    from .mana import max_mana
    fighter = combatant_of_person(world, person)
    return {"level": person.level, "cls": person.cls,
            "stats": {s: round(person.stats.get(s, 0.0), 1) for s in STAT_ORDER},
            "hp": round(fighter.max_hp, 1), "mp": round(max_mana(content, person, world), 1),
            "skills": sorted(person.skills)}


def would_level(content, person, amount: float) -> bool:
    """Whether this much experience takes the character to a new level."""
    from .character import xp_to_reach
    cfg = content.config["character"]
    return person.level < cfg["max_level"] and person.xp + amount >= xp_to_reach(person.level + 1, cfg)


def note_before(world, content, person, amount: float):
    """Called before experience is added to a player's character. Returns what the character was like before, if this will level them and no screen
    is waiting yet (the one waiting keeps its own first "before"), else None."""
    if not getattr(person, "controlled_by", "") or person.id in _store(world) or not would_level(content, person, amount):
        return None
    return snapshot(world, content, person)


def note_after(world, content, person, before) -> None:
    """Called after the experience is added and the levels applied. Writes (or extends) the record when the character gained a level."""
    store = _store(world)
    pending = store.get(person.id)
    if pending is not None:
        if person.level <= pending["after"]["level"]:
            return   # no new level since the record was written
        before = pending["before"]
    if before is None:
        return
    after = snapshot(world, content, person)
    if after["level"] <= before["level"]:
        return
    store[person.id] = {"before": before, "after": after, "beat": world.cycle}


def acknowledge(world, person_id: str) -> bool:
    """The player has seen the screen: take the record away. False if none was waiting."""
    return _store(world).pop(person_id, None) is not None


def pending(world, person_id: str) -> bool:
    return person_id in world.settings.get("level_ups", {})


def _change(a: float, b: float, levels: int = 1) -> dict:
    change = round(b - a, 1)
    return {"from": a, "to": b, "change": change, "changed": abs(change) >= SMALL, "notable": change >= NOTABLE_PER_LEVEL * levels - 1e-9}


def _kind_label(content, person, cls: str) -> str:
    """What the character is, beside their name: a monster's species stage ("Evil Chicken"), never the brood class every line monster is under; a human's class."""
    from .playerview import species_of
    return species_of(content, person) or title_case(cls)


def record(world, content, person_id: str) -> dict | None:
    """The screen for the player's character, or None when there is nothing waiting."""
    found = world.settings.get("level_ups", {}).get(person_id)
    person = world.npcs.get(person_id)
    if found is None or person is None:
        return None
    before, after = found["before"], found["after"]
    old = set(before["skills"])
    new_ids = [s for s in after["skills"] if s not in old and s in content.skills]

    def row(sid: str) -> dict:
        spec = content.skills[sid]
        return {"id": sid, "label": spec.get("label", sid), "kind": spec.get("kind", "passive"), "level": int(spec.get("level", 1)),
                "description": spec.get("description", ""), "new": sid in new_ids}
    skills = [row(s) for s in after["skills"] if s in content.skills]
    skills.sort(key=lambda r: (not r["new"], r["level"], r["label"]))   # the new ones first, then in the order they are learned
    levels = after["level"] - before["level"]
    from .playerview import growth_grades
    growth = growth_grades(content, person)   # the grades the character grows on now
    return {"name": person.name, "class": after["cls"], "class_label": _kind_label(content, person, after["cls"]),
            "level_from": before["level"], "level_to": after["level"], "levels": levels, "beat": found["beat"],
            "stats": [{"id": s, "name": STAT_NAMES[s], **growth.get(s, {}), **_change(before["stats"][s], after["stats"][s], levels)} for s in STAT_ORDER],
            "hp": _change(before["hp"], after["hp"]), "mp": _change(before["mp"], after["mp"]),
            "skills": skills, "new_skills": new_ids}
