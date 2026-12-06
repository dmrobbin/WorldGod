"""The journal: what the character is after and what they have been told (docs/MENUS_G7.md, M1).

Everything here is read from state the engine already keeps. Nothing is written, nothing is random, and a world with no player never calls it,
so the digests cannot move. It owns three things the page used to guess or not show:

    goals(...)      the next sensible steps, in order. The first is the goal line on every screen (player_view["goal"]).
    orders(...)     the pieces the character has handed to a crafter: with the smith, or ready to collect.
    heard(...)      the dungeons they have heard of and the news they have been told.

A goal is {"id", "text", "step"}: `step` is a step in the shape the menu's refusals use (refusals.py: action, move, wait, party or info), so the
page runs it the way it runs any other next step. A character always has at least one goal.
"""
from __future__ import annotations

from . import costs, counter, ranks, refusals, travel
from .healing import wounds

HURT_BELOW = 0.6   # the share of hit points under which mending is the next sensible thing


def rank_next(world, content, person) -> dict | None:
    """What it takes to reach the next rank, in words: {"rank", "needs": [str]}; None at the top."""
    order = ranks.letters(content)
    i = order.index(person.rank) if person.rank in order else 0
    if i + 1 >= len(order):
        return None
    need = content.config["ranks"]["clears_to_promote"]
    left = max(0, need - person.clears)
    plural = "dungeon" if left == 1 else "dungeons"
    return {"rank": order[i + 1], "needs": [f"Clear {left} more rank {person.rank} {plural}" if left else f"Clear one more rank {person.rank} dungeon"]}


def conditions(world, content, person) -> list:
    """What is true of the character now that they might not see on a bar: [{"id", "label", "blurb"}]."""
    out = []
    hp, most = wounds(world, person)
    if most > 0 and hp < most * HURT_BELOW:
        out.append({"id": "hurt", "label": "Badly hurt", "blurb": "Mend your wounds at an infirmary or an inn before you fight."})
    elif most > 0 and hp < most - 1e-6:
        out.append({"id": "wounded", "label": "Wounded", "blurb": "Not at full strength. Rest or be treated."})
    if any(c.npc_id == person.id for c in world.champions):
        out.append({"id": "blessed", "label": "Blessed", "blurb": "A goddess favours you for now."})
    if counter.signed_on(person):
        out.append({"id": "signed_on", "label": "Signed on", "blurb": "The adventurers' guild will take you into its dungeons."})
    elif counter.sign_on_cfg(content)["required"]:
        out.append({"id": "unsigned", "label": "Not signed on", "blurb": "You must sign on at a guild hall to go into a dungeon."})
    if person.held or person.stand_in:
        out.append({"id": "away", "label": "Away", "blurb": "Your character is held while you are away."})
    return out


def orders(world, content, person) -> list:
    """Pieces handed to a crafter, [{"id", "name", "where", "place", "state", "ready_in"?, "step"}]: "with the smith" or "ready to collect"."""
    from .gear import label
    out = []
    for item in sorted((g for g in world.gear.values() if g.owner == person.id and (g.custody or g.ready)), key=lambda g: g.id):
        crafter = world.npcs.get(item.custody) if item.custody else None
        place = world.places.get(crafter.workplace) if crafter is not None and crafter.workplace else None
        row = {"id": item.id, "name": label(item), "state": "ready to collect" if item.ready else "with the smith",
               "where": _where(world, place), "place": place.id if place is not None else None}
        if not item.ready and crafter is not None and item.commissioned >= 0:
            beats = costs.ready_in(world, content, crafter, item, item.commissioned)
            if beats is not None:
                row["ready_in"] = {"beats": max(0, item.commissioned + beats - world.cycle), "label": costs.duration_label(max(0, item.commissioned + beats - world.cycle), content)}
        row["step"] = _walk_to(world, content, person, place, "Collect it" if item.ready else "Go to the smithy") if place is not None else None
        out.append(row)
    return out


def _where(world, place) -> str:
    if place is None:
        return ""
    site = world.sites.get(place.site)
    return f"{place.name} in {site.name}" if site is not None and site.kind == "settlement" else place.name


def _walk_to(world, content, person, place, why: str) -> dict | None:
    """A move step to a known place (this settlement's walk, or the trip), or None when the person is already there."""
    if place is None or person.place == place.id:
        return None
    if place.site == person.site:
        return refusals._go(world, content, person, place, why)
    legs, _ = travel.plan(world, content, person, {"type": "place", "id": place.id})
    if not legs:
        return None
    beats = sum(leg[2] for leg in legs)
    label = costs.duration_label(beats, content)
    return {"kind": "move", "label": f"{why} in {world.sites[place.site].name} ({label})", "to": {"type": "place", "id": place.id}, "beats": beats,
            "open": travel.is_open(world, content, place.id), "time": {"kind": "timed", "beats": beats, "label": label}}


def goals(world, content, person, options: dict | None = None, offers: list | None = None) -> list:
    """The next sensible steps, first the most pressing: [{"id", "text", "step"}]. `options` is session.dungeon_options for the player (it already
    knows the party and the sign-on) and `offers` is offers.view; both are worked out once by the caller."""
    out: list = []
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return out  # busy: the page says what they are doing, and nothing else is theirs to do now
    for o in offers or []:
        if o["kind"] != "sign_on":  # a class offer or an elder's hunt waits on an answer
            out.append({"id": f"offer:{o['id']}", "text": f"Answer the offer waiting for you: {o['label']}", "step": None})
    hp, most = wounds(world, person)
    if most > 0 and hp < most * HURT_BELOW:
        out.append({"id": "mend", "text": "Mend your wounds", "step": refusals._heal_step(world, content, person)})
    for order in orders(world, content, person):
        if order["state"] == "ready to collect":
            out.append({"id": f"collect:{order['id']}", "text": f"Collect your {order['name']}" + (f" at the {order['where']}" if order["where"] else ""),
                        "step": order["step"] or {"kind": "action", "action": "collect_gear", "target": None, "label": "Collect it"}})
    dungeons = (options or {}).get("dungeons") or []
    if counter.sign_on_cfg(content)["required"] and not counter.signed_on(person):
        missing, step = refusals.enter_refusal(world, content, person, _any_dungeon(world), "sign on at the guild hall first")
        out.append({"id": "sign_on", "text": "Sign on with the adventurers' guild", "step": step})
    elif not dungeons:
        missing, step = refusals.discovery_refusal(world, content, person)
        out.append({"id": "hear_of_a_dungeon", "text": "Hear of a dungeon", "step": step})
    else:
        first = next((d for d in dungeons if d["can_enter"]), dungeons[0])
        party = first.get("party") or {}
        if not party.get("ok", True):
            out.append({"id": "party", "text": f"Find companions: a dungeon takes {party['min']} to {party['max']}", "step": party.get("next_step")})
        elif first["can_enter"]:
            out.append({"id": "enter", "text": f"Go into {first['name']}", "step": {"kind": "info", "label": "Choose the companions and the run in the Dungeons window"}})
        else:
            out.append({"id": "reach", "text": f"Travel to {first['name']}", "step": first.get("next_step")})
    for order in orders(world, content, person):
        if order["state"] != "ready to collect":
            ready = f", ready in about {order['ready_in']['label']}" if order.get("ready_in") else ""
            out.append({"id": f"wait:{order['id']}", "text": f"Your {order['name']} is with the smith{ready}", "step": order["step"]})
    if not out:
        out.append(_idle(world, content, person))
    return out


def _any_dungeon(world):
    """enter_refusal wants a dungeon to name; the sign-on branch never reads it, so any one will do."""
    from types import SimpleNamespace
    return next(iter(world.dungeons.values()), SimpleNamespace(id="", rank="F"))


def _idle(world, content, person) -> dict:
    """With nothing pressing, a suggestion: never an empty goal line."""
    here = world.places.get(person.place)
    if here is not None and here.kind == "guild_hall" and "read_notice_board" in content.actions:
        info = costs.describe(world, content, person, "read_notice_board", None)
        return {"id": "idle", "text": "The guild board might have work", "step": {"kind": "action", "action": "read_notice_board", "target": None,
                                                                                     "time": info["time"], "cost": info["cost"], "label": "Read the notice board"}}
    step = refusals.step_to(world, content, person, {"guild_hall"}, "The guild board might have work: go to the guild hall")
    return {"id": "idle", "text": "The guild board might have work", "step": step or {"kind": "info", "label": "Ask around at an inn for work"}}


def heard(world, content, person, options: dict | None = None, limit: int = 30) -> list:
    """What they have been told, newest first: the dungeons they know of (with the step toward each) and the news from elsewhere."""
    out = []
    for d in (options or {}).get("dungeons") or []:
        out.append({"kind": "dungeon", "id": d["id"], "text": f"{d['name']}: {d['feel']}" if d.get("feel") else d["name"], "rank": d["rank"],
                    "step": d.get("next_step"), "can_enter": d["can_enter"]})
    for line in reversed(person.news_heard or []):
        out.append({"kind": "news", "text": line})
    return out[:limit]


def view(world, content, person, options: dict | None = None, offers: list | None = None) -> dict:
    """The journal window: {"goal", "goals", "heard", "orders", "held"?, "empty": {...}}. Reads only."""
    from . import reservations
    all_goals = goals(world, content, person, options, offers)
    goal = all_goals[0] if all_goals else None
    out = {"goal": goal, "goals": all_goals, "heard": heard(world, content, person, options), "orders": orders(world, content, person),
           "empty": {"heard": "Nothing yet. Read the notice board at the guild hall, or listen at an inn.",
                     "orders": "No orders. A smith or an enchanter takes commissions at their shop."}}
    held = [d for d in ((options or {}).get("dungeons") or []) if d["id"] in reservations.held(world)]
    if held:
        out["held"] = {"id": held[0]["id"], "name": held[0]["name"]}
    return out
