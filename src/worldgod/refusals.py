"""A refusal that says what is missing and what to do about it (docs/TOWN_AND_TIME.md, T1a).

The menu used to give a dead end ("cannot afford the attempt"). explain() adds two things to every ineligible entry, read from the
game's state and never written to it:

    missing:   [{"what": "coin" | "place" | "here" | "hiring" | "open" | "early" | "late" | ..., "label": str, "need"?: x, "have"?: x}]
    next_step: None | {"kind": "action" | "move" | "wait" | "info", "label": str, ...}   (shapes: worldgod.playerview)

`reason` (the old one-line string, from rules.requirements_met) is kept as it was. The page never works any of this out.
"""
from __future__ import annotations

from . import costs, locations, schedule, travel, work
from .rules import coin_of, venue_gap


def _here_places(world, person) -> list:
    site = world.sites.get(person.site)
    return [world.places[pid] for pid in site.places if pid != person.place] if site is not None else []


def _go(world, content, person, place, why: str) -> dict:
    """A step that walks to a place in this settlement."""
    site = world.sites[place.site]
    beats = travel.walk_beats(world, content, site)
    spec = content.places["kinds"][place.kind]
    lo = spec["hours"][0]
    step = {"kind": "move", "label": f"{why}: walk to the {spec['label'].lower()} ({costs.duration_label(beats, content)})",
            "to": {"type": "place", "id": place.id}, "beats": beats, "open": travel.is_open(world, content, place.id)}
    if not step["open"]:
        step["label"] = f"{why}: the {spec['label'].lower()} opens at {lo:02d}:00"
        step["opens"] = lo
    return step


def _nearest(world, content, person, kinds) -> object | None:
    """The place of one of these kinds in this settlement, open ones first, then by id."""
    options = [p for p in _here_places(world, person) if p.kind in kinds]
    return min(options, key=lambda p: (not travel.is_open(world, content, p.id), p.id), default=None)


def _wait_step(world, content, hour: int, why: str) -> dict:
    beats = schedule.beats_until(world.cycle, content, hour % 24)
    return {"kind": "wait", "label": f"{why}: wait until {hour % 24:02d}:00 ({costs.duration_label(beats, content)})", "hour": hour % 24, "beats": beats}


def provider_place_kinds(content, provider_kind: str) -> set:
    """The kinds of place where a service runs with this kind of provider (a smith_in_region is found at a smithy)."""
    services = content.places.get("services") or {}
    sids = {sid for sid, spec in services.items() if spec.get("provider_kind") == provider_kind}
    return {kind for kind, spec in content.places["kinds"].items() if sids & set(spec.get("services") or [])}


def _earn_step(world, content, person, memo: dict) -> dict | None:
    """What to do to earn coin: take odd jobs here if someone is hiring, else wait for them, else walk to where they hire."""
    if "earn" in memo:
        return memo["earn"]
    step = None
    if "work" in content.actions and locations.active(world, content):
        employers = work.employers(world, content, person)
        if employers:
            blocked = work.blocker(world, content, person, employers[0])
            if blocked is None:
                info = costs.describe(world, content, person, "work", employers[0])
                step = {"kind": "action", "action": "work", "target": employers[0], "time": info["time"], "cost": info["cost"],
                        "label": f"Earn it here: take odd jobs ({info['time']['label']}, {info['cost']['label']})"}
            elif blocked[0] in ("early", "open"):
                lo = work.config(content)["hours"][0]
                place = world.places.get(person.place)
                hour = lo if blocked[0] == "early" else content.places["kinds"][place.kind]["hours"][0]
                step = _wait_step(world, content, hour, "Odd jobs are not open yet")
            elif blocked[0] == "late":
                step = _wait_step(world, content, work.config(content)["hours"][0], "Too late for odd jobs today")
            else:
                step = {"kind": "info", "label": f"Odd jobs: {blocked[1]}"}
        else:
            place = _nearest(world, content, person, set(work.config(content)["kinds"]))
            if place is not None:
                step = _go(world, content, person, place, "Earn coin with odd jobs")
    memo["earn"] = step
    return step


def explain(world, content, person, action_id: str, target_id, reason: str, memo: dict | None = None) -> tuple[list, dict | None]:
    """(missing, next_step) for an action the person cannot take now. `reason` is requirements_met's answer. `memo` is shared across one
    menu so a step that every entry would repeat is worked out once."""
    memo = {} if memo is None else memo
    action = content.actions[action_id]
    info = costs.describe(world, content, person, action_id, target_id)
    missing: list = []
    step = None
    kind_at = venue_gap(action, person, world)
    if kind_at:
        label = content.places["kinds"][kind_at]["label"]
        here = world.places.get(person.place)
        missing.append({"what": "place", "need": label, "have": here.name if here is not None else "outside",
                        "label": f"You need to be at the {label.lower()}"})
        place = _nearest(world, content, person, {kind_at})
        step = _go(world, content, person, place, "Go there") if place is not None else {"kind": "info", "label": locations.where_to_find(world, content, kind_at)}
    target = world.npcs.get(target_id) if target_id else None
    kind = action.get("target")
    if target_id is None and kind in ("smith_in_region", "enchanter_in_region", "trainer_in_region") and not kind_at:
        missing.append({"what": "here", "label": reason})  # no one here offers it
        place = _nearest(world, content, person, provider_place_kinds(content, kind))
        step = _go(world, content, person, place, "Find one") if place is not None else {"kind": "info", "label": reason}
    elif target_id is None and kind == "employer_here":
        missing.append({"what": "hiring", "label": reason})
        step = _earn_step(world, content, person, memo)
    effects = action.get("effects", {})
    if effects.get("work") and target is not None:
        blocked = work.blocker(world, content, person, target_id)
        if blocked is not None:
            missing.append({"what": blocked[0], "label": blocked[1]})
            if blocked[0] in ("early", "open", "late"):
                step = _earn_step(world, content, person, memo)
    need = max(info["cost"]["coin"], action.get("requires", {}).get("wealth_min", 0))
    have = coin_of(world, person)
    if need > 0 and have + 1e-9 < need:
        missing.append({"what": "coin", "need": round(need, 2), "have": round(have, 2),
                        "label": f"You have {costs._num(have)} of {costs._num(need)} coin"})
        if step is None:
            step = _earn_step(world, content, person, memo)
    if not missing:  # the refusal is one the page has no word for yet: say it plainly rather than nothing
        missing.append({"what": "other", "label": reason})
    return missing, step


def for_entry(world, content, person, entry: dict, memo: dict | None = None) -> dict:
    """The new keys of one menu entry: its time and cost, and (if it is ineligible) what is missing and the next step."""
    out = {}
    if entry["action"] in content.actions:
        info = costs.describe(world, content, person, entry["action"], entry["target"])
        out["time"], out["cost"] = info["time"], info["cost"]
    if entry["eligible"]:
        out["missing"], out["next_step"] = [], None
    else:
        out["missing"], out["next_step"] = explain(world, content, person, entry["action"], entry["target"], entry["reason"], memo)
    return out
