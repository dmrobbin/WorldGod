"""The Rest window: every way to recover in one list, with what it gives, what it costs, and what is missing or where to go (docs/MENUS_G7.md, M6).

Reads only. It filters the player's own menu (the same entries, the same refusals and next steps) to the ways of recovering, orders them by
what the character needs now, and says what each gives back. Taking one is the menu's own action (or, for sleep, its own intent).
"""
from __future__ import annotations

from . import journal, sleeping
from .healing import wounds
from .mana import max_mana

ORDER = ("treat_wounds", "drink_potion", "rest_at_inn", "rest_at_guild", "sleep_at_inn", "sleep_at_home")


def _gives(content, action: str) -> str:
    combat = content.config["combat"]
    share = sleeping.rest_hour(content)["heal"]
    return {"treat_wounds": "Closes all your wounds.",
            "drink_potion": f"Restores {combat['potion_heal']} hit points at once.",
            "rest_at_inn": f"Gives back {round(share * 100)} percent of your hit points and mana.",
            "rest_at_guild": "Gives back all your hit points and mana.",
            "sleep_at_inn": "Gives back all your hit points and mana, and passes the night.",
            "sleep_at_home": "Gives back all your hit points and mana, and passes the night, free."}.get(action, "")


def view(world, content, person, menu: list) -> dict:
    """{"state": {...}, "options": [...], "empty"}. `menu` is the player's menu rows (session.player_view["menu"]): entries for the ways to rest keep
    their own keys (action, target, verb, eligible, reason, time, cost, where, missing, next_step, intent?) and gain "id", "gives" and "rank"."""
    hp, most = wounds(world, person)
    pool = max_mana(content, person, world)
    state = {"hp": {"now": round(hp, 1), "max": round(most, 1)}, "mp": {"now": round(person.mp, 1), "max": round(pool, 1)},
             "hurt": most > 0 and hp < most - 1e-6, "label": "Badly hurt" if most > 0 and hp < most * journal.HURT_BELOW else "Wounded" if most > 0 and hp < most - 1e-6 else "Rested"}
    best: dict = {}
    for entry in menu:
        action = entry["action"]
        if action not in ORDER:
            continue
        if action not in best or (entry["eligible"] and not best[action]["eligible"]):
            best[action] = entry
    options = []
    for action in ORDER:
        entry = best.get(action)
        if entry is None:
            continue
        row = dict(entry)
        row["id"] = action
        row["gives"] = _gives(content, action)
        row["useful"] = state["hurt"] if action in ("treat_wounds", "drink_potion") else True
        options.append(row)
    options.sort(key=lambda r: (not r["eligible"], not r["useful"], ORDER.index(r["id"])))
    return {"state": state, "options": options,
            "empty": "There is nowhere to rest at the moment. Find an inn, the guild hall or an infirmary." if not options else ""}
