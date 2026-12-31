"""The Party window and the People book (docs/MENUS_G7.md, M5).

Reads only. The party is who follows the character (party.py); the book is everyone they have met, with where they last stood with each
(`person.seen`, written by locations.note_met for player characters and never read by the simulation). Asking someone along and parting
ways are the menu's own actions (ask_along, part_ways); a row carries the step for each.
"""
from __future__ import annotations

from . import journal, knowledge, monster_player, party, refusals, schedule
from .healing import wounds

PAGE = 60
WHERE = ("here", "party", "elsewhere")


def _condition(world, other) -> dict:
    hp, most = wounds(world, other)
    label = "Badly hurt" if most > 0 and hp < most * journal.HURT_BELOW else "Wounded" if most > 0 and hp < most - 1e-6 else "Unhurt"
    return {"hp": round(hp, 1), "max": round(most, 1), "label": label}


def _act(world, content, person, action_id: str, target: str, label: str) -> dict | None:
    from .agents import player_menu
    entry = next((e for e in player_menu(world, content, person, adventure=True) if e["action"] == action_id and e["target"] == target), None)
    if entry is None or not entry["eligible"]:
        return None
    return {"kind": "action", "action": action_id, "target": target, "time": entry["time"], "cost": entry["cost"], "label": label}


def party_view(world, content, person) -> dict:
    """{"members": [...], "size", "min", "max", "room", "asking": {"here", "where", "candidates": [...]}, "empty"}. A candidate is someone
    the character could ask along from where they stand; each has the ask step. A member has the part-ways step."""
    from .recruit import STATS
    now = party.standing(world, content, person)
    members = party.view(world, person.id, content)
    for row in members:
        row["step"] = _act(world, content, person, "part_ways", row["id"], f"Part ways with {row['name']}")
    size = 1 + len(members)
    asking = party.asking_place(world, content, person)
    candidates = []
    for cid in party.candidates(world, content, person):
        other = world.npcs[cid]
        candidates.append({"id": cid, "name": other.name, "cls": other.cls, "caste_label": party.caste_label(content, other), "rank": monster_player.display_rank(content, other), "level": other.level,
                           "here": other.place == person.place and other.site == person.site,
                           **party.fit(content, person, other), "condition": _condition(world, other),
                           "step": _act(world, content, person, "ask_along", cid, f"Ask {other.name} to come along")})
    kinds = (content.config.get("companions") or {}).get("places", ["guild_hall", "inn"])
    where = " or ".join(content.places["kinds"][k]["label"].lower() for k in kinds if k in content.places["kinds"])
    stats = [{"key": key, "label": label, "unit": unit} for key, label, _scale, unit in STATS]
    return {"members": members, "stats": stats, "size": size, "min": content.config["guild"]["min_party"], "max": now["limit"], "room": max(0, now["limit"] - size),
            "leadership": now["leadership"], "base": now["base"], "full": now["full"], "over": now["over"], "why": now["why"],
            "asking": {"here": asking, "where": where, "candidates": candidates,
                       "next_step": None if asking else refusals.step_to(world, content, person, set(kinds), "Find companions")},
            "empty": {"members": "You go alone. A dungeon takes at least " + str(content.config["guild"]["min_party"]) + ", so ask someone along at the " + where + ".",
                      "candidates": now["why"] if asking and now["full"] else "No one here is free to come along." if asking else f"Companions are asked at the {where}."}}


def _row(world, content, person, other, seen: dict | None) -> dict:
    follows = other.id in party.members(world, person.id)
    row = {"id": other.id, "name": other.name, "role": other.cls.replace("_", " "), "rank": monster_player.display_rank(content, other), "level": other.level,
           "here": other.place == person.place and other.site == person.site,
           "in_party": follows, "look": knowledge.look(content, person.power, other.power), "condition": _condition(world, other),
           "last_seen": None, "step": None}
    if other.away:  # inside a dungeon: not here, cannot be looked for, and the book says where they are
        from .instance import away_note
        row["here"], row["away"] = False, away_note(world, other)
    if seen:
        site = world.sites.get(seen["site"])
        place = world.places.get(seen["place"])
        cal = schedule.calendar_at(seen["beat"], content)
        where = (f"{place.name} in {site.name}" if place is not None and site is not None and site.kind == "settlement"
                 else place.name if place is not None else site.name if site is not None else "")
        row["last_seen"] = {"where": where, "beat": seen["beat"], "when": cal.label}
        if not row["here"] and place is not None and not other.away:
            row["step"] = journal._walk_to(world, content, person, place, f"Look for {other.name}")
    return row


def people_view(world, content, person, q: str = "", where: str = "", limit: int = PAGE) -> dict:
    """{"rows", "count", "more", "total", "empty"}: everyone met who is still in the world, those with the character first, then those here, then
    by when they were last seen. `where` is here, party or elsewhere; `q` a word in the name or role. The fallen are listed last as fallen."""
    if where and where != "all" and where not in WHERE:
        raise ValueError(f"where must be one of {', '.join(WHERE)}")
    met = list(person.met or [])
    met += [fid for fid in party.members(world, person.id) if fid not in met]   # whoever follows is known, met or not
    seen = person.seen or {}
    rows = []
    for oid in met:
        other = world.npcs.get(oid)
        if other is not None and not other.hidden:
            rows.append(_row(world, content, person, other, seen.get(oid)))
        elif oid in world.dead:
            gone = world.dead[oid]
            rows.append({"id": oid, "name": gone.name, "role": gone.cls.replace("_", " "), "rank": monster_player.display_rank(content, gone), "level": gone.level, "here": False,
                         "in_party": False, "look": "", "condition": None, "last_seen": None, "step": None, "fallen": True})
    total = len(rows)
    needle = q.strip().lower()
    if needle:
        rows = [r for r in rows if needle in r["name"].lower() or needle in r["role"]]
    if where == "here":
        rows = [r for r in rows if r["here"]]
    elif where == "party":
        rows = [r for r in rows if r["in_party"]]
    elif where == "elsewhere":
        rows = [r for r in rows if not r["here"] and not r["in_party"] and not r.get("fallen")]
    rows.sort(key=lambda r: (bool(r.get("fallen")), not r["in_party"], not r["here"], -(r["last_seen"] or {}).get("beat", -1), r["name"]))
    limit = max(1, min(int(limit), PAGE))
    return {"rows": rows[:limit], "count": len(rows), "more": len(rows) > limit, "total": total,
            "empty": ("You have not met anyone yet. People you stand with are written here." if not total
                      else "Nobody matches. Clear the search or the filter to see everyone you have met.")}
