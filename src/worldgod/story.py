"""The log: a character's own story, kept (docs/MENUS_G7.md, M2).

The page used to show only the last beat or the last timed run. The story is the same text, kept: when the session hands a player their
events (a beat, a counter transaction, an answered offer), the lines that are theirs are written to `person.story` too, newest last, capped.
It is written only for people a player controls and read only by the Log window, never by the simulation, so a world with no player never
writes it and the digests cannot move.

A line is {"beat", "kind", "group", "text"}. The clock and the day are worked out when it is read (schedule.calendar_at), so a line never holds a
time of its own that could disagree with the world's.
"""
from __future__ import annotations

from . import schedule

CAP = 400       # lines kept per character: a few days of play
PAGE = 60       # lines a read returns at most

GROUPS = {      # the chips the Log offers: the kinds of event each holds
    "fights": {"battle", "encounter", "dungeon", "expedition", "boss", "trap", "monster", "wild", "camp", "treasure", "raid", "brood", "death"},
    "travel": {"move", "travel", "sleep", "enter"},
    "people": {"party", "recruit", "guild", "pick", "defection", "crime", "quest"},
    "money": {"deliver", "collect", "commission", "levy", "famine", "stipend"},
    "system": {"level", "class", "rank", "skill", "offer", "goddess", "balance", "number", "system_quest"},
}
ACTION_GROUPS = {   # a plain "action" line is sorted by the group its action belongs to (actions.yaml)
    "work": "money", "craft": "money", "service": "money", "pack": "money", "scholar": "system",
    "realm": "people", "crime": "people", "npc": "people",
}


ACTION_IDS = {      # and some actions belong elsewhere than their group says
    "ask_along": "people", "part_ways": "people", "sign_on_guild": "people", "ask_about": "people", "ask_rumours": "people",
    "read_notice_board": "people", "train_with": "system", "learn_class": "system", "pray": "system", "read_lore": "system",
    "hunt_wild": "fights", "rest_at_inn": "travel", "rest_at_guild": "travel", "treat_wounds": "travel", "drink_potion": "system",
    "system_quest_accept": "system", "system_quest_decline": "system", "system_quest_abandon": "system", "system_quest_seen": "system", "sacred_rite": "system",
}


def group_of(kind: str, action_group: str = "", action_id: str = "") -> str:
    found = next((g for g, kinds in GROUPS.items() if kind in kinds), None)
    if found or kind != "action":
        return found or "other"
    return ACTION_IDS.get(action_id) or ACTION_GROUPS.get(action_group, "other")


def remember(person, rows: list, content=None) -> None:
    """Write the rows that are this person's own story to theirs, then trim to CAP. The same rule as knowledge.players_story: what they did, and
    what names them."""
    mine = [r for r in rows if r["actor"] == person.id or person.name in r["text"]]
    if not mine:
        return
    if person.story is None:
        person.story = []
    person.story.extend({"beat": r["cycle"], "kind": r["kind"], "group": group_of(r["kind"], _action_group(content, r.get("action")), r.get("action") or ""), "text": r["text"]}
                        for r in mine)
    for r in mine:
        if r["actor"] == person.id and r.get("action") in FIRST_HOUR_ON:
            say_once(person, FIRST_HOUR_ON[r["action"]], r["cycle"], content)
    if len(person.story) > CAP:
        del person.story[:len(person.story) - CAP]


FIRST_HOUR_ON = {"sign_on_guild": "signed_on", "ask_along": "companion_on_way"}   # an action that earns a first-hour line (help.yaml first_hour), said once


def say_once(person, line_id: str, beat: int, content) -> str:
    """Write a first-hour line to the character's log the first time only, and return its text ('' when it is unwritten or was said)."""
    from . import help as helptext
    text = helptext.first_hour_line(content, line_id)
    if not text or any(r.get("once") == line_id for r in person.story or []):
        return ""
    if person.story is None:
        person.story = []
    person.story.append({"beat": beat, "kind": "system", "group": "system", "text": text, "once": line_id})
    return text


def _action_group(content, action_id) -> str:
    entry = content.actions.get(action_id) if content is not None and action_id else None
    return (entry or {}).get("group", "") if isinstance(entry, dict) else ""


def view(world, content, person, before: int | None = None, kind: str = "", q: str = "", limit: int = PAGE) -> dict:
    """{"days": [{"label": "Day 3", "lines": [{"clock", "kind", "group", "text"}]}], "more": bool, "count": int, "total": int, "empty": str}.
    Newest day first, each day's lines in order. `before` is a line number from an earlier answer's "next" (older lines than that), `kind` one
    of the GROUPS (or "all"), `q` a word to find."""
    lines = list(person.story or [])
    total = len(lines)
    indexed = [(i, ln) for i, ln in enumerate(lines)]
    if kind and kind != "all":
        indexed = [(i, ln) for i, ln in indexed if ln["group"] == kind]
    needle = q.strip().lower()
    if needle:
        indexed = [(i, ln) for i, ln in indexed if needle in ln["text"].lower()]
    if before is not None:
        indexed = [(i, ln) for i, ln in indexed if i < before]
    limit = max(1, min(int(limit), PAGE))
    chosen = indexed[-limit:]
    more = len(indexed) > len(chosen)
    days: list = []
    for i, ln in reversed(chosen):  # newest first, then each day is put back in order
        cal = schedule.calendar_at(ln["beat"], content)
        label = f"Day {cal.day}"
        if not days or days[-1]["label"] != label:
            days.append({"label": label, "lines": []})
        days[-1]["lines"].insert(0, {"clock": cal.clock, "kind": ln["kind"], "group": ln["group"], "text": ln["text"]})
    out = {"days": days, "more": more, "count": len(chosen), "total": total,
           "empty": ("Nothing matches. Clear the search or the filter to see everything." if (needle or (kind and kind != "all")) and total
                     else "Nothing has happened yet. Choose something to do and it is written here.")}
    if more:
        out["next"] = chosen[0][0]
    return out
