"""The Sacred Armsman: the oath a character swears at the Sacred Rite, the class it opens, and the goddess's favour (the Holy Champion System quest).

The quest (quests.py) ends in `swear`: the character swears to the goddess whose blessed weapon they carry. The oath is kept on the person (`sworn`, the side;
`sworn_to`, the goddess), they take her faith, and the Sacred Armsman opens in their Reclass list (`unlocked_classes`). Taking the class is an ordinary reclass:
the usual level reset and retained share.

Favour (Whims of the Goddess, v1: counted and shown, nothing acts on it yet). Every act a sworn character takes that is tagged with her side raises it by
FAVOUR_GAIN, every act tagged with the other side lowers it by FAVOUR_LOSS; it is held to -FAVOUR_CAP..FAVOUR_CAP and drifts back toward 0 by FAVOUR_DRIFT a day,
worked out when it is next read or changed, so no clock runs it. Only a sworn character is touched, and only a player's character swears, so the world's
history is the same with or without this module.
"""
from __future__ import annotations

from .model import Event

CLASS_ID = "sacred_armsman"
FAVOUR_GAIN = 1.0
FAVOUR_LOSS = 2.0
FAVOUR_CAP = 20.0
FAVOUR_DRIFT = 1.0
SIDES = ("order", "chaos")


def side_of(world, goddess_id: str) -> str:
    """The side a goddess stands for ("order" or "chaos"); a goddess of discord stands for the side she has taken, if any. "" for none."""
    goddess = world.goddesses.get(goddess_id)
    if goddess is None:
        return ""
    side = goddess.alignment if goddess.alignment != "discord" else getattr(goddess, "side", "")
    return side if side in SIDES else ""


def unlocked(person) -> set:
    """The special classes a quest has opened to this person."""
    return set(getattr(person, "unlocked_classes", ()) or ())


def unlock(person, cls_id: str) -> None:
    """Open a special class to this person (it shows in their Reclass list). Idempotent."""
    if cls_id not in unlocked(person):
        person.unlocked_classes = tuple(getattr(person, "unlocked_classes", ()) or ()) + (cls_id,)


def swear(world, content, person, goddess_id: str) -> str:
    """The Sacred Rite: the person swears themself to the goddess. Sets the oath and her faith, opens the Sacred Armsman to them, and returns the line the
    quest's completion screen shows. ValueError for a goddess who is not of the world or stands for neither side."""
    side = side_of(world, goddess_id)
    if not side:
        raise ValueError(f"{goddess_id!r} is not a goddess of order or chaos")
    goddess = world.goddesses[goddess_id]
    person.sworn, person.sworn_to, person.faith = side, goddess_id, goddess_id
    person.favour, person.favour_day = 0.0, _day(world, content)
    unlock(person, CLASS_ID)
    world.events.append(Event(cycle=world.cycle, kind="sacred", actor=person.id,
                              text=f"{person.name} swears themself to {goddess.name}."))
    return f"You are sworn to {goddess.name}. The Sacred Armsman is open to you in Reclass."


def adopt(world, content) -> None:
    """A world carries its own content: give one saved before the Sacred Armsman the class, its skills, their abilities and actions, and the monster lines' sides,
    from the current content (saves.load calls it, as it does gear.adopt_relics). Idempotent; what the carried content already has is not touched."""
    # a partial content (a migration given only some sections), or a carried content without the class tables, is left as it is
    if content is None or CLASS_ID not in (getattr(content, "classes", None) or {}):
        return
    mine = getattr(world, "content", None)
    if mine is None or not all(isinstance(getattr(mine, t, None), dict) for t in ("classes", "skills", "abilities", "actions")):
        return
    import copy
    theirs_abilities = getattr(content, "abilities", None) or {}
    for cls_id in sorted(c for c, spec in content.classes.items() if spec.get("special") and spec.get("unlocked_by")):   # every class a quest opens (the Sacred Armsman, the Elemental Avatar)
        if cls_id not in mine.classes:
            mine.classes[cls_id] = copy.deepcopy(content.classes[cls_id])
        for sid, spec in (getattr(content, "skills", None) or {}).items():
            if spec.get("class") == cls_id and sid not in mine.skills:
                mine.skills[sid] = copy.deepcopy(spec)
                for key, table, theirs in (("ability", mine.abilities, theirs_abilities), ("action", mine.actions, getattr(content, "actions", None) or {})):
                    ref = spec.get(key)
                    if ref and ref not in table and ref in theirs:
                        table[ref] = copy.deepcopy(theirs[ref])
        if isinstance(getattr(mine, "spells", None), dict):   # the class's own spell list (spells.yaml `line` = the class), and the abilities the loader made of them
            for sid, spell in (getattr(content, "spells", None) or {}).items():
                if spell.get("line") == cls_id and sid not in mine.spells:
                    mine.spells[sid] = copy.deepcopy(spell)
                    if sid in theirs_abilities and sid not in mine.abilities:
                        mine.abilities[sid] = copy.deepcopy(theirs_abilities[sid])
    for table in ("quests", "system_quests"):   # the board's and the System's quests added since the save was made (the elite hunts, the Elemental Avatar)
        theirs, ours = getattr(content, table, None), getattr(mine, table, None)
        if isinstance(theirs, dict) and isinstance(ours, dict):
            for qid, spec in theirs.items():
                ours.setdefault(qid, copy.deepcopy(spec))
    conf_q, ours_q = (getattr(content, "config", None) or {}).get("quests") or {}, (getattr(mine, "config", None) or {}).get("quests")
    if isinstance(ours_q, dict) and "elite" in conf_q and "elite" not in ours_q:
        ours_q["elite"] = copy.deepcopy(conf_q["elite"])
    for lid, line in (getattr(content, "monsters", None) or {}).items():
        if line.get("side") and lid in (getattr(mine, "monsters", None) or {}) and "side" not in mine.monsters[lid]:
            mine.monsters[lid]["side"] = line["side"]


# --- favour ------------------------------------------------------------------------------------------------------------------------------------

def _day(world, content) -> int:
    from .schedule import day_beats
    return world.cycle // max(1, day_beats(content))


def _drift(world, content, person) -> None:
    """Bring the favour up to date: FAVOUR_DRIFT toward 0 for each day since it was last brought up to date."""
    today = _day(world, content)
    days = today - getattr(person, "favour_day", today)
    if days > 0 and person.favour:
        step = min(abs(person.favour), FAVOUR_DRIFT * days)
        person.favour += -step if person.favour > 0 else step
    person.favour_day = today


def favour(world, content, person) -> float:
    """Her favour now (after its drift), or 0 for someone who has sworn no oath."""
    if not getattr(person, "sworn", ""):
        return 0.0
    _drift(world, content, person)
    return person.favour


def count_act(world, content, person, action: dict, times: int = 1) -> None:
    """A sworn character has acted: an act tagged with her side raises her favour, one tagged with the other side lowers it (each `times` over). Nothing for
    anyone else, or an act tagged with neither."""
    side = getattr(person, "sworn", "")
    if not side:
        return
    tags = set(action.get("tags") or [])
    other = "chaos" if side == "order" else "order"
    change = (FAVOUR_GAIN if side in tags else 0.0) - (FAVOUR_LOSS if other in tags else 0.0)
    if not change:
        return
    _drift(world, content, person)
    person.favour = max(-FAVOUR_CAP, min(FAVOUR_CAP, person.favour + change * max(1, int(times))))


def favour_word(value: float) -> str:
    """Her favour in a word, for the class card."""
    if value >= 10:
        return "Exalted"
    if value >= 3:
        return "Pleased"
    if value > -3:
        return "Watchful"
    if value > -10:
        return "Displeased"
    return "Wrathful"


def oath_view(world, content, person) -> dict | None:
    """The oath as the Class screen shows it: {"goddess" (her name), "side", "favour" (rounded), "cap", "word"}; None for someone who has sworn no oath."""
    if not getattr(person, "sworn", ""):
        return None
    goddess = world.goddesses.get(getattr(person, "sworn_to", ""))
    value = favour(world, content, person)
    return {"goddess": goddess.name if goddess is not None else "", "side": person.sworn, "favour": round(value, 1), "cap": FAVOUR_CAP, "word": favour_word(value)}
