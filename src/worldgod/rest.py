"""The Rest window: every way to recover in one list, with what it gives, what it costs, and what is missing or where to go (docs/MENUS_G7.md, M6).

Reads only. It filters the player's own menu (the same entries, the same refusals and next steps) to the ways of recovering, orders them by
what the character needs now, and says what each gives back. Taking one is the menu's own action (or, for sleep, its own intent).
"""
from __future__ import annotations

import math

from . import costs, journal, schedule, sleeping
from .healing import wounds
from .mana import max_mana

ORDER = ("treat_wounds", "drink_potion", "rest_open", "rest_at_inn", "rest_at_guild", "sleep_at_inn", "sleep_at_home")
REPEATABLE = ("rest_open", "rest_at_inn")   # an hour of rest that can be taken again and again: these also offer "rest until"


def _gives(content, action: str) -> str:
    combat = content.config["combat"]
    share = sleeping.rest_hour(content)["heal"]
    open_share = f"{share * sleeping.open_share(content) * 100:g}"
    return {"treat_wounds": "Closes all your wounds.",
            "rest_open": f"Free, wherever you are. Gives back {open_share} percent of your hit points and mana each hour.",
            "drink_potion": f"Restores {combat['potion_heal']} hit points at once.",
            "rest_at_inn": f"Gives back {round(share * 100)} percent of your hit points and mana.",
            "rest_at_guild": "Gives back all your hit points and mana.",
            "sleep_at_inn": "Gives back all your hit points and mana, and passes the night.",
            "sleep_at_home": "Gives back all your hit points and mana, and passes the night, free."}.get(action, "")


def until_rows(world, content, person, action: str) -> list:
    """What "rest until" offers for a repeatable hour of rest: [{"id": "healed" | "rested" | "morning", "label", "hours", "beats", "fee", "time"}], with
    how many hours of this rest it takes (rounded up: each hour gives back a fixed share) and what the keeper charges for them. A row that would
    do nothing (nothing to heal, nothing short, the morning already here) is left out."""
    cfg = sleeping.rest_hour(content)
    hour_beats = costs.beats_of(content, action)
    heal_rate = cfg["heal"] * (sleeping.open_share(content) if action == "rest_open" else 1.0)
    mana_rate = cfg["mana"] * (sleeping.open_share(content) if action == "rest_open" else 1.0)
    hp, most = wounds(world, person)
    full = max_mana(content, person, world)
    short_hp = (most - hp) / most if most > 0 else 0.0
    short_mp = (full - person.mp) / full if full > 0 else 0.0

    def hours_for(share: float, rate: float) -> int:
        return 0 if share <= 1e-6 or rate <= 0 else max(1, math.ceil(share / rate - 1e-9))

    rows = []
    want = {"healed": hours_for(short_hp, heal_rate), "rested": max(hours_for(short_hp, heal_rate), hours_for(short_mp, mana_rate))}
    morning = schedule.beats_until(world.cycle, content, sleeping.wake_hour(content))
    want["morning"] = max(1, math.ceil(morning / hour_beats))
    labels = {"healed": "Until healed", "rested": "Until rested", "morning": "Until morning"}
    for key in ("healed", "rested", "morning"):
        hours = want[key]
        if not hours or (key == "rested" and short_mp <= 1e-6):  # nothing to offer; "rested" is the same as "healed" when only hit points are short
            continue
        beats = hours * hour_beats
        rows.append({"id": key, "label": labels[key], "hours": hours, "beats": beats,
                     "fee": round(hours * (cfg["fee"] if action == "rest_at_inn" else 0.0), 2),
                     "time": {"kind": "timed", "beats": beats, "label": costs.duration_label(beats, content)}})
    return rows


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
        if action in REPEATABLE and row["eligible"]:
            row["until"] = until_rows(world, content, person, action)
        options.append(row)
    options.sort(key=lambda r: (not r["eligible"], not r["useful"], ORDER.index(r["id"])))
    return {"state": state, "options": options,
            "empty": "There is nowhere to rest at the moment. Find an inn, the guild hall or an infirmary." if not options else ""}
