"""A refusal that says what is missing and what to do about it (docs/TOWN_AND_TIME.md, T1a).

The menu used to give a dead end ("cannot afford the attempt"). explain() adds two things to every ineligible entry, read from the
game's state and never written to it:

    missing:   [{"what": "coin" | "place" | "here" | "hiring" | "open" | "early" | "late" | ..., "label": str, "need"?: x, "have"?: x}]
    next_step: None | {"kind": "action" | "move" | "wait" | "info", "label": str, ...}   (shapes: worldgod.playerview)

`reason` (the old one-line string, from rules.requirements_met) is kept as it was. The page never works any of this out.
"""
from __future__ import annotations

import math

from . import costs, locations, potions, schedule, travel, work
from .names import upfirst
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


_far_memo: dict = {}


def _far(world, content, person, kinds):
    """(place, legs) of the nearest place of one of these kinds in ANY settlement the person can reach, or (None, None). Halls in settlements the
    character has been to come before those they have not; then the shorter trip; then the id."""
    key = (id(world), world.cycle, person.id, person.zone, person.site, person.place, tuple(sorted(kinds)))
    if key in _far_memo:
        return _far_memo[key]
    known = locations.known_sites(world, person)
    best = None
    for place in sorted(world.places.values(), key=lambda p: p.id):
        if place.kind not in kinds or place.site == person.site:
            continue
        legs, _ = travel.plan(world, content, person, {"type": "place", "id": place.id})
        if not legs:
            continue
        rank = (place.site not in known, sum(leg[2] for leg in legs), place.id)
        if best is None or rank < best[0]:
            best = (rank, place, legs)
    if len(_far_memo) > 64:
        _far_memo.clear()
    _far_memo[key] = (best[1], best[2]) if best else (None, None)
    return _far_memo[key]


def step_to(world, content, person, kinds, why: str) -> dict | None:
    """A move step to the nearest place of one of these kinds: in this settlement if there is one (the walk), else the nearest in any other
    (the trip: "Sign on at the guild hall in Ashford (2 h 10 min)"). None only when none can be reached at all."""
    place = _nearest(world, content, person, kinds)
    if place is not None:
        return _go(world, content, person, place, why)
    place, legs = _far(world, content, person, kinds)
    if place is None:
        return None
    beats = sum(leg[2] for leg in legs)
    label = costs.duration_label(beats, content)
    return {"kind": "move", "label": f"{why} in {world.sites[place.site].name} ({label})", "to": {"type": "place", "id": place.id}, "beats": beats,
            "open": travel.is_open(world, content, place.id), "time": {"kind": "timed", "beats": beats, "label": label}}


def _heal_step(world, content, person) -> dict:
    """Where to mend wounds: the infirmary of this settlement, else its inn, else whichever of the two is the shorter trip in any other. At
    either of them the step says what to do there."""
    here = world.places.get(person.place)
    if here is not None and here.kind == "infirmary":
        return {"kind": "info", "label": "Have your wounds treated here: the healer takes the fee, or rest at an inn"}
    if here is not None and here.kind == "inn":
        return {"kind": "info", "label": "Rest at this inn to mend your wounds"}
    for kind, why in (("infirmary", "Have your wounds treated at the infirmary"), ("inn", "Rest at the inn to mend your wounds")):
        place = _nearest(world, content, person, {kind})
        if place is not None:
            return _go(world, content, person, place, why)
    trips = []
    for kind, why in (("infirmary", "Have your wounds treated at the infirmary"), ("inn", "Rest at the inn to mend your wounds")):
        step = step_to(world, content, person, {kind}, why)
        if step is not None:
            trips.append(step)
    return min(trips, key=lambda t: t["beats"]) if trips else {"kind": "info", "label": "Have your wounds treated at an infirmary, or rest at an inn"}


def _wait_step(world, content, hour: int, why: str) -> dict:
    beats = schedule.beats_until(world.cycle, content, hour % 24)
    return {"kind": "wait", "label": f"{why}: wait until {hour % 24:02d}:00 ({costs.duration_label(beats, content)})", "hour": hour % 24, "beats": beats}


def arrival_offer(world, content, person, provides=None) -> dict | None:
    """Who of the staff of the place the person stands in has yet to arrive, and when: {"id", "name", "beat", "beats", "clock"}, or None."""
    found = locations.staff_arrival(world, content, person.place, provides) if person.place and "/home:" not in person.place else None
    if found is None:
        return None
    who, tick = found
    return {"id": who.id, "name": who.name, "beat": tick, "beats": tick - world.cycle, "clock": schedule.calendar_at(tick, content).clock}


def _arrival_step(offer: dict, content, why: str = "") -> dict:
    """The wait that ends when the provider or employer turns up, worded for a button ("Wait until Brenna arrives (08:24)")."""
    text = f"until {offer['name']} arrives ({offer['clock']})"
    return {"kind": "wait", "label": f"{why}: wait {text}" if why else f"Wait {text}", "beats": offer["beats"],
            "hour": int(offer["clock"][:2]), "arrives": {"id": offer["id"], "name": offer["name"], "clock": offer["clock"]}}


def _provides(world, content, kind: str):
    """Who of the staff counts as the provider of a service: a crafter for a smith's work, an enchanter for an enchanter's."""
    from . import gear
    return {"smith_in_region": lambda n: gear.can_enhance(content, n), "enchanter_in_region": lambda n: gear.can_enchant(content, n),
            "healer_in_region": lambda n: potions.can_sell(content, n)}.get(kind)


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
            here = world.places.get(person.place)
            offer = arrival_offer(world, content, person) if here is not None and work.stat_at(content, here.kind) is not None else None
            if offer is not None:  # the work is here and its employer has not turned up yet
                step = _arrival_step(offer, content, "Odd jobs")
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
        from .reclass import desk_kinds
        at_kinds = set(desk_kinds(content)) if action.get("target") == "class_to_take" else {kind_at}  # a desk is kept by several kinds of place
        place = _nearest(world, content, person, at_kinds)
        step = (_go(world, content, person, place, "Go there") if place is not None
                else (step_to(world, content, person, {kind_at}, "Go to the " + content.places["kinds"][kind_at]["label"].lower()) if kind_at == "guild_hall" else None)
                or {"kind": "info", "label": locations.where_to_find(world, content, kind_at)})
    target = world.npcs.get(target_id) if target_id else None
    kind = action.get("target")
    if target_id is None and kind in ("smith_in_region", "enchanter_in_region", "healer_in_region") and not kind_at:
        missing.append({"what": "here", "label": reason})  # no one here offers it
        here = world.places.get(person.place)
        offer = arrival_offer(world, content, person, _provides(world, content, kind)) if here is not None and here.kind in provider_place_kinds(content, kind) else None
        if offer is not None:  # at the right place and the provider is on the way: wait for them
            missing[-1].update(what="here", label=f"{offer['name']} has not arrived yet", arrives={"id": offer["id"], "name": offer["name"], "clock": offer["clock"]})
            step = _arrival_step(offer, content)
        else:
            place = _nearest(world, content, person, provider_place_kinds(content, kind))
            step = _go(world, content, person, place, "Find one") if place is not None else {"kind": "info", "label": reason}
    elif target_id is None and (kind == "companion_here" or action.get("effects", {}).get("recruit")):   # (the Recruit row says what the per-person rows said)
        missing.append({"what": "here", "label": reason})
        here = world.places.get(person.place)
        if here is not None and here.kind in ("guild_hall", "inn"):
            step = {"kind": "info", "label": "Ask again later, or at the guild hall, where its roster lists the fighters"}
        else:
            hall = _nearest(world, content, person, {"guild_hall", "inn"})
            step = (_go(world, content, person, hall, "Find fighters") if hall is not None
                    else step_to(world, content, person, {"guild_hall"}, "Find fighters at the guild hall") or {"kind": "info", "label": reason})
    elif target_id is None and kind == "employer_here":
        missing.append({"what": "hiring", "label": reason})
        step = _earn_step(world, content, person, memo)
        if step is not None and step.get("arrives"):
            missing[-1].update(label=f"{step['arrives']['name']} has not arrived yet", arrives=step["arrives"])
    effects = action.get("effects", {})
    if effects.get("lesson") and target_id is None and reason.startswith("sign on at the guild"):  # the desk lists nothing until they are signed on
        missing.append({"what": "guild", "label": "Sign on at the guild first"})
        here = world.places.get(person.place)
        if here is not None and here.kind == "guild_hall":
            step = {"kind": "action", "action": "sign_on_guild", "target": None, "label": "Sign on with the guild"}
        else:  # signing on is done at an adventurers' guild hall, which may be in another settlement
            step = step_to(world, content, person, {"guild_hall"}, "Go to the guild hall to sign on") or step
    if effects.get("lesson") and target_id in content.classes:  # a class at the guild desk the character does not qualify for yet: what is missing
        from .progression import prerequisite_gaps
        gaps = prerequisite_gaps(world, person, target_id)
        missing.extend(gaps)
        advice = {"level": "Gain levels in dungeons: every cleared room is experience",
                  "weapon": "Equip one from your pack", "kills": "Fight with that weapon in a dungeon", "class": "Take that class first and reach the level",
                  "special": "It cannot be taught"}
        if gaps and step is None:
            step = {"kind": "info", "label": advice.get(gaps[0]["what"], "Not yet")}
    if effects.get("rest") and not kind_at and reason != "you cannot pay for a room":  # an inn with no keeper says so, and where one is kept
        rows, bed = sleep_refusal(world, content, person, {"inn": reason, "home": ""})
        missing.extend(rows)
        step = bed or step
    if effects.get("hunt") and not kind_at and reason.startswith("you are too hurt"):
        missing.append({"what": "hp", "label": "You are too hurt to hunt"})
        step = _heal_step(world, content, person)
    if effects.get("sell_goods") and not kind_at:
        if reason in ("the market is shut",):
            step = _wait_step(world, content, content.places["kinds"]["market"]["hours"][0], "The market is shut")
        elif "cannot pay" in reason:
            step = {"kind": "info", "label": "Try the other counter (the market or the guild hall), or come back when it has coin again"}
    if effects.get("buy_essence") and not kind_at and reason == "the market has no brood essence":
        missing.append({"what": "stock", "label": "The market has no brood essence"})
        step = {"kind": "info", "label": "Brood essence comes from the brood's monsters: it reaches the market when the region holds some"}
    if effects.get("guild_rest") and reason == "sign on at the guild first":
        missing.append({"what": "guild", "label": "Sign on at the guild first"})
        step = {"kind": "action", "action": "sign_on_guild", "target": None, "label": "Sign on with the guild"}
    if effects.get("drink_potion") and reason == "you carry no healing potion":
        missing.append({"what": "item", "need": 1, "have": 0, "label": "You carry no healing potion"})
        here = world.places.get(person.place)
        if here is not None and here.kind == "infirmary":
            step = {"kind": "info", "label": "Buy one from the healer here"}
        else:
            place = _nearest(world, content, person, {"infirmary"})
            step = _go(world, content, person, place, "Buy one at the infirmary") if place is not None else {"kind": "info", "label": "Healers sell them at an infirmary"}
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
                        "label": f"You have {costs._num(math.floor(have + 1e-9))} of {costs._num(math.ceil(need - 1e-9))} coin"})
        if step is None:
            step = _earn_step(world, content, person, memo)
    if not missing:  # the refusal is one the page has no word for yet: say it plainly rather than nothing
        missing.append({"what": "other", "label": reason})
    return missing, step


def for_entry(world, content, person, entry: dict, memo: dict | None = None) -> dict:
    """The new keys of one menu entry: its button words (verb), its time and cost, and (if it is ineligible) what is missing and the next step."""
    out = {}
    if entry["action"] in content.actions:
        out["verb"] = costs.verb_for(world, content, person, entry["action"], entry["target"])
        info = costs.describe(world, content, person, entry["action"], entry["target"])
        out["time"], out["cost"] = info["time"], info["cost"]
        from .help import line
        out["help"] = line(content, entry["action"])
    if entry["eligible"]:
        out["missing"], out["next_step"] = [], None
    else:
        out["missing"], out["next_step"] = explain(world, content, person, entry["action"], entry["target"], entry["reason"], memo)
    return out


def sleep_refusal(world, content, person, places: dict) -> tuple[list, dict | None]:
    """(missing, next_step) for a character who cannot go to bed now. `places` is sleeping.can_sleep's answer for "inn" and for "home"."""
    from . import sleeping
    memo: dict = {}
    why_inn, why_home = places["inn"], places["home"]
    for busy in ("there is nowhere to sleep", "only a player's character goes to bed by choice", "a character who is logged off or standing in cannot sleep",
                 "they are already asleep", "they are on a trip"):
        if busy in (why_inn, why_home):
            return [{"what": "busy", "label": busy}], None
    missing: list = []
    step = None
    fee = sleeping.fee(content)
    lodgings = {k for k, spec in content.places["kinds"].items() if spec.get("lodging")}
    if why_inn == "you cannot pay for a room":  # at an inn with a keeper, short of the fee
        have = coin_of(world, person)
        missing.append({"what": "coin", "need": fee, "have": round(have, 2), "label": f"You have {costs._num(math.floor(have + 1e-9))} of {costs._num(math.ceil(fee - 1e-9))} coin"})
        return missing, _earn_step(world, content, person, memo)
    homeward = None
    if person.home and person.home == person.site and why_home == "you can only sleep at home when you are there":
        legs, _ = travel.plan(world, content, person, {"type": "home", "id": person.id})
        if legs is not None:
            beats = sum(leg[2] for leg in legs)
            homeward = {"kind": "move", "label": f"Go home ({costs.duration_label(beats, content)})", "to": {"type": "home", "id": person.id}, "beats": beats, "open": True}
    if why_inn == "no one keeps this inn":
        missing.append({"what": "here", "label": why_inn})
    elif why_inn == "you can only sleep at an inn":
        missing.append({"what": "place", "label": "You need to be at an inn" + (" or at home" if person.home else "")})
    else:
        missing.append({"what": "other", "label": why_inn or why_home})
    if why_inn in ("you can only sleep at an inn", "no one keeps this inn"):
        kept = [p for p in _here_places(world, person) if p.kind in lodgings and sleeping.keeper_of(world, p.id) is not None]
        inn = min(kept, key=lambda p: (not travel.is_open(world, content, p.id), p.id), default=None)
        beds = homeward or (_go(world, content, person, inn, "Find a bed") if inn is not None else None)
        step = beds if beds is not None else {"kind": "info", "label": "There is no inn here: find one in another settlement"}
    return missing, step


def enter_refusal(world, content, person, dungeon, why: str) -> tuple[list, dict | None]:
    """(missing, next_step) for a dungeon the person cannot go into now. `why` is the old one-line reason. Away from the mouth the next step is
    the trip there (to the dungeon's site, which `exits.sites` lists with the same id); too high a rank says what rank is needed; busy says so."""
    if person.trip is not None or person.shift or person.asleep_until >= 0 or person.away:
        return [{"what": "busy", "label": why}], None
    if dungeon.occupied_by:
        return [{"what": "other", "label": upfirst(why)}], None  # another party is inside: nothing to do but wait
    site = world.sites.get(f"dungeon:{dungeon.id}")
    if "mouth" in why and site is not None:
        have = world.sites[person.site].name if person.site in world.sites else "the open country"
        missing = [{"what": "place", "need": f"the mouth of {site.name}", "have": have, "label": upfirst(why)}]
        legs, reason = travel.plan(world, content, person, {"type": "site", "id": site.id})
        if legs is None:
            return missing, {"kind": "info", "label": reason or "You cannot get there from here"}
        beats = sum(leg[2] for leg in legs)
        return missing, {"kind": "move", "label": f"Travel to the mouth of {site.name} ({costs.duration_label(beats, content)})",
                         "to": {"type": "site", "id": site.id}, "beats": beats, "open": True,
                         "time": {"kind": "timed", "beats": beats, "label": costs.duration_label(beats, content)}}
    if "sign on" in why:
        from . import counter
        missing = [{"what": "guild", "label": upfirst(why)}]
        here = world.places.get(person.place)
        if here is not None and here.kind == "guild_hall":  # at the counter: the step is the sign-on itself
            why_not = counter.sign_on_refusal(world, content, person)
            if why_not:
                return missing, {"kind": "info", "label": f"Sign on at the counter here: {why_not}"}
            info = costs.describe(world, content, person, "sign_on_guild", None)
            return missing, {"kind": "action", "action": "sign_on_guild", "target": None, "time": info["time"], "cost": info["cost"],
                             "label": "Sign on with the guild"}
        step = step_to(world, content, person, {"guild_hall"}, "Sign on at the guild hall")
        return missing, step or {"kind": "info", "label": "Sign on at the adventurers' guild: no guild hall can be reached from here"}
    if "rank" in why:
        return [{"what": "rank", "need": dungeon.rank, "label": upfirst(why)}], {"kind": "info", "label": f"Train until you reach rank {dungeon.rank}"}
    return [{"what": "other", "label": why}], None


def entry_warnings(content, dungeon_rank: str, party_rank: str, size: int) -> list[str]:
    """The DANGER lines a dungeon entry carries. They never stop the party going in: a rank above theirs, or a party under the guild's
    minimum, is a risk they take on, not a refusal (a party over the maximum is still refused, in the callers)."""
    from . import ranks
    out = []
    if ranks.index(content, dungeon_rank) > ranks.index(content, party_rank):
        out.append(f"DANGER!// This dungeon is rank {dungeon_rank} and you are rank {party_rank}. Enter at your own risk")
    minimum = content.config["guild"]["min_party"]
    if size < minimum:
        out.append("DANGER!// Entering the dungeon alone." if size == 1 else f"DANGER!// Entering with {size} members, below the guild's minimum of {minimum}.")
    return out


def party_refusal(world, content, person, have: int) -> tuple[list, dict | None]:
    """(missing, next_step) for a dungeon entry with too few in the party: a party of min to the leader's limit goes in (guild.min_party, party.limit),
    `have` counts the character and whoever stands with them. The step walks to the guild hall of this settlement, where adventurers gather."""
    from . import party
    need, most = content.config["guild"]["min_party"], party.limit(world, content, person)
    missing = [{"what": "party", "need": need, "max": most, "have": have, "label": f"A dungeon needs a party of {need} to {most}: you have {have}"}]
    here = world.places.get(person.place)
    if here is not None and here.kind == "guild_hall":
        return missing, {"kind": "info", "label": "Find companions: the adventurers at this hall can join you (take them along from the party screen)"}
    step = step_to(world, content, person, {"guild_hall"}, "Find companions at the guild hall")
    return missing, step or {"kind": "info", "label": "Find companions: the adventurers' guild of a city takes on fighters"}


def companion_refusal(world, content, person, absent: list, present: list) -> tuple[list, dict | None, dict | None]:
    """(missing, next_step, alternative) for companions named who are not standing with the character. A companion already on the way (the party
    was formed with them: party.py) is waited for, to the minute they arrive; one who was never asked is sent for (a "party" step: they walk to
    the character, and the page shows how long). The alternative is to go without them, if the party is still big enough."""
    from . import party
    need = content.config["guild"]["min_party"]
    absent = [c for c in absent if c in world.npcs]
    names = " and ".join(world.npcs[c].name for c in absent)
    coming = {c: party.arrives_in(world, c) for c in absent if party.arrives_in(world, c)}
    missing = [{"what": "companion", "id": c, "name": world.npcs[c].name,
                "label": f"{world.npcs[c].name} is on the way, about {costs.duration_label(coming[c], content)}" if c in coming
                else f"{world.npcs[c].name} is not here"} for c in absent]
    without = {"kind": "action", "action": "enter", "label": f"Go without {names}", "companions": list(present)}
    step = None
    if coming and len(coming) == len(absent):
        beats = max(coming.values()) + 1  # they stand with the character on the beat after the last of them is due
        step = {"kind": "wait", "label": f"Wait for {names} (about {costs.duration_label(beats, content)})", "beats": beats,
                "time": {"kind": "timed", "beats": beats, "label": costs.duration_label(beats, content)}}
    else:
        asked = [c for c in absent if c not in coming]
        trips = {c: party.walk_beats(world, content, person, world.npcs[c])[0] for c in asked}
        most = content.config["dungeons"].get("gather_max_beats", 60)
        if all(b is not None and b <= most for b in trips.values()):
            beats = max([b for b in trips.values()] + list(coming.values()) + [0])
            ids = list(dict.fromkeys(party.members(world, person.id) + list(present) + absent))
            step = {"kind": "party", "label": f"Send for {names} (about {costs.duration_label(beats, content)})", "companions": ids,
                    "beats": beats, "time": {"kind": "timed", "beats": beats, "label": costs.duration_label(beats, content)}}
    if step is None:
        step = {"kind": "info", "label": f"Find {names}: they are too far away to come"}
    return missing, step, (without if 1 + len(present) >= need else None)


def discovery_refusal(world, content, person) -> tuple[list, dict | None]:
    """(missing, next_step) for a character who has heard of no dungeon: read the notice board at the guild hall or ask at the inn, whichever is
    here (the action, to take now), or else the walk to the nearest of them in this settlement."""
    missing = [{"what": "dungeon", "label": "You have not heard of a dungeon yet"}]
    here = world.places.get(person.place)
    for kind, action in (("guild_hall", "read_notice_board"), ("inn", "ask_rumours")):
        if here is not None and here.kind == kind and action in content.actions:
            info = costs.describe(world, content, person, action, None)
            return missing, {"kind": "action", "action": action, "target": None, "time": info["time"], "cost": info["cost"],
                             "label": f"Hear of a dungeon: {costs.verb_for(world, content, person, action).lower()} ({info['time']['label'].lower()})"}
    place = _nearest(world, content, person, {"guild_hall"}) or _nearest(world, content, person, {"inn"})
    if place is not None:
        return missing, _go(world, content, person, place, "Hear of a dungeon")
    far = step_to(world, content, person, {"guild_hall"}, "Hear of a dungeon at the guild hall")
    return missing, far or {"kind": "info", "label": "Hear of a dungeon: ask at an inn or the guild in a settlement"}
