"""Sleep (docs/LOCATION_MODEL.md, 6.6): a controlled person goes to bed at an inn or at home and wakes in the morning, rested.

Sleep is an intent, not an action: it is logged and replays. Wait is only a pacing control in the session and is not in the engine.
  - At an inn the person pays `location.inn.fee` to the inn's keeper, through the ledger. The keeper is the lowest-id living
    person whose workplace is that inn (they need not be on shift: the inn is open all night). No keeper, no lodging.
  - At home it is free, but only at their own home place (a person made fresh has no home and pays an inn).
  - They wake on the first beat of `location.wake_hour` (6). Hit points and mana come back in full, as a rest at the guild gives.
    A person woken early (a `wake` intent) gets nothing back.
  - While asleep they take no other intent, and nothing other people do can touch them (playerchar.untouchable).
Nothing here is drawn at random. CPU adventurers still rest at the guild, and pay the guild: that moves at G10 (task T15).
"""
from __future__ import annotations

from . import costs, locations, schedule
from .model import Event

WAKE_HOUR_DEFAULT = 6
FEE_DEFAULT = 1.0


def _cfg(content) -> dict:
    return content.config.get("location") or {}


def wake_hour(content) -> int:
    return _cfg(content).get("wake_hour", WAKE_HOUR_DEFAULT)


REST_DEFAULT = {"hours": 8, "min_hours": 4, "max_hours": 10}


def wake_beat(content, beat: int) -> int:
    """The beat a person who goes to bed at `beat` wakes. The next wake_hour (06:00) if it is a sensible night away, min_hours to max_hours
    (config location.rest); otherwise `hours` from now. So 22:00 wakes at 06:00, but 06:00 wakes at 14:00 and not a whole day later, and 03:00
    sleeps the 8 hours rather than getting up after 3."""
    rest = {**REST_DEFAULT, **(_cfg(content).get("rest") or {})}
    per_hour = schedule.day_beats(content) / 24
    morning = schedule.beat_of_next(beat, content, wake_hour(content))
    if rest["min_hours"] * per_hour <= morning - beat <= rest["max_hours"] * per_hour:
        return morning
    return beat + round(rest["hours"] * per_hour)


def fee(content) -> float:
    return (_cfg(content).get("inn") or {}).get("fee", FEE_DEFAULT)


def rest_hour(content) -> dict:
    """Config location.rest_hour (with the beats from time.durations.rest_at_inn): the keeper's fee and the share of hit points and mana an hour's rest gives back."""
    from . import costs
    return {"fee": 0.5, "heal": 0.25, "mana": 0.25, **(_cfg(content).get("rest_hour") or {}), "beats": costs.beats_of(content, "rest_at_inn")}


def can_rest(world, content, person) -> str:
    """"" if a controlled person can rest an hour where they stand, else why not: the night's rules (an inn with a keeper), a busy character
    refused, and the hour's own fee."""
    from .money import _balance
    why = can_sleep(world, content, person, "inn", world.cycle)
    if why and why != "you cannot pay for a room":
        return why
    if person.shift:
        return "you are busy"
    if _balance(world, ("person", person.id)) + 1e-9 < rest_hour(content)["fee"]:
        return "you cannot pay for a room"
    return ""


def open_share(content) -> float:
    """Config location.rest_open.share: what an hour in the open gives back, as a share of what an inn's hour gives (half)."""
    return float((_cfg(content).get("rest_open") or {}).get("share", 0.5))


def open_rest_refusal(world, content, person, allow_rested=False) -> str:
    """"" if a controlled person can sit down and rest where they stand, else why not: only a player's character rests by choice, they must be
    free, and there must be something to recover (hit points or mana short of full). A rest area that always offers its rest (the Proving Halls) passes allow_rested."""
    from .healing import wounds
    from .mana import pool
    if not person.controlled_by:
        return "only a player's character rests by choice"
    if person.held or person.stand_in:
        return "they are logged off"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    hp, most = wounds(world, person)
    if not allow_rested and hp >= most - 1e-6 and person.mp >= pool(world, person) - 1e-6 and not depths_below(person):   # a monster in the Depths may rest in its rest area even when already rested
        return "you are already rested"
    return ""


def start_open_rest(world, content, person) -> dict:
    """Hold the character for an hour, for nothing: what they get back (half an inn's share) is given when it ends (activities.finish)."""
    from . import activities
    cfg = rest_hour(content)
    share = 1.0 if depths_below(person) else open_share(content)   # the Depths' rest area is a proper resting place: an hour there gives what an inn's hour does
    out = activities.begin(world, content, person, "rest", costs.beats_of(content, "rest_open"), "Resting in the open" if share < 1.0 else "Resting in the rest area", "", paid=0.0,
                           heal=cfg["heal"] * share, mana=cfg["mana"] * share, said="gets up after an hour's rest in the open.")
    return {"rest_until": out["until"]}


def start_rest(world, content, person) -> dict:
    """Pay the keeper and hold the character for the hour; what they get back is given when it ends (activities.finish)."""
    from . import activities
    from .money import person_account, transfer
    cfg = rest_hour(content)
    keeper = keeper_of(world, person.place)
    transfer(world, person_account(world, person), person_account(world, keeper), cfg["fee"], "an hour's rest at the inn")
    out = activities.begin(world, content, person, "rest", int(cfg["beats"]), f"Resting at {world.places[person.place].name}", keeper.id, paid=cfg["fee"])
    return {"rest_until": out["until"]}


def depths_below(person) -> bool:
    """Whether a player's monster is in the Depths (depths.py): it has no inn, no home and no town."""
    from . import depths
    return depths.is_below(person)


def is_asleep(person) -> bool:
    return person.asleep_until >= 0


def keeper_of(world, place_id: str):
    """The person who keeps an inn: the lowest-id living person who works there, or None."""
    mine = [n for n in world.npcs.values() if n.workplace == place_id and not n.controlled_by]
    return min(mine, key=lambda n: n.id) if mine else None


def lodging_here(world, content, person) -> bool:
    place = world.places.get(person.place)
    return bool(place and content.places["kinds"][place.kind].get("lodging"))


def can_sleep(world, content, person, at: str, beat: int) -> str:
    """"" if a controlled person can go to bed where they are, else the reason they cannot."""
    from .money import _balance
    if not locations.active(world, content):
        return "there is nowhere to sleep"
    if not person.controlled_by:
        return "only a player's character goes to bed by choice"
    if person.held or person.stand_in:
        return "a character who is logged off or standing in cannot sleep"
    if is_asleep(person):
        return "they are already asleep"
    if person.trip is not None:
        return "they are on a trip"
    if at == "depths":  # a monster of the Depths beds down in its floor's rest area: free, and only there (depths.py)
        from . import depths
        return "" if depths.is_below(person) else "you can only sleep here in the Depths"
    if depths_below(person):
        return "there is no inn in the Depths: bed down in the rest area"
    if at == "inn":
        if not lodging_here(world, content, person):
            return "you can only sleep at an inn"
        keeper = keeper_of(world, person.place)
        if keeper is None:
            return "no one keeps this inn"
        if _balance(world, ("person", person.id)) < fee(content):
            return "you cannot pay for a room"
        return ""
    if at == "home":
        if not person.home:
            return "you have no home to sleep in"
        if person.place != locations.home_place_id(person):
            return "you can only sleep at home when you are there"
        return ""
    return f"{at!r} is not somewhere to sleep"


def options(world, content, person, beat: int) -> dict:
    """What the page offers: where the person can sleep now, the fee, and when they wake. Nothing is changed."""
    from . import costs
    bed_time = beat + 1  # a choice is applied on the next beat
    wake = wake_beat(content, bed_time)
    wakes = schedule.calendar_at(wake, content).clock
    places = {at: can_sleep(world, content, person, at, beat) for at in ("inn", "home")}
    at = [name for name, why in places.items() if not why]
    offer = {"available": bool(at), "at": at, "fee": fee(content) if "inn" in at else 0.0, "wakes": wakes,
             "time": {"kind": "timed", "beats": wake - bed_time, "label": costs.duration_label(wake - bed_time, content)},
             "why_not": "" if at else (places["inn"] if lodging_here(world, content, person) or not person.home else places["home"])}
    if at:
        offer["missing"], offer["next_step"] = [], None
    else:
        from .refusals import sleep_refusal
        offer["missing"], offer["next_step"] = sleep_refusal(world, content, person, places)
    return offer


def menu_rows(world, content, person, beat: int) -> list:
    """The verbs of sleep, as rows of the player's menu (they are intents, not actions: `intent` says which and the page calls its own endpoint):
    sleep at the inn, sleep at home (a character with a home), and stop playing here. Each says its time, its cost, where it is done, and when it
    cannot be done what is missing and the next step. Nothing is changed."""
    from . import costs, playerchar, refusals
    from .help import intent_line as help_line
    if depths_below(person):  # a monster of the Depths has one bed: the rest area's
        why = can_sleep(world, content, person, "depths", beat)
        wake = schedule.calendar_at(wake_beat(content, beat + 1), content).clock
        return [{"action": "sleep_at_depths", "label": "slept in the rest area", "target": None, "target_name": "", "verb": f"Sleep here until {wake}", "eligible": not why,
                 "reason": why, "time": {"kind": "timed", "beats": wake_beat(content, beat + 1) - (beat + 1), "label": costs.duration_label(wake_beat(content, beat + 1) - (beat + 1), content)},
                 "cost": costs.cost_block(content), "where": "depths", "group": "service", "intent": {"kind": "sleep", "at": "depths"}, "help": "", "missing": [], "next_step": None}]
    offer = options(world, content, person, beat)
    rows = []
    for at in ("inn", "home"):
        if at == "home" and not person.home:
            continue
        why = can_sleep(world, content, person, at, beat)
        row = {"action": f"sleep_at_{at}", "label": f"slept at {'the inn' if at == 'inn' else 'home'}", "target": None, "target_name": "",
               "verb": f"Sleep {'at the inn' if at == 'inn' else 'at home'} until {offer['wakes']}", "eligible": not why, "reason": why,
               "time": offer["time"], "cost": costs.cost_block(content, coin=fee(content) if at == "inn" else 0.0),
               "where": "inn" if at == "inn" else "home", "group": "service", "intent": {"kind": "sleep", "at": at},
               "help": help_line(content, f"sleep_at_{at}")}
        if why:
            row["missing"], row["next_step"] = refusals.sleep_refusal(world, content, person, {"inn": why if at == "inn" else "", "home": why if at == "home" else ""})
        else:
            row["missing"], row["next_step"] = [], None
        rows.append(row)
    away = playerchar.log_off_problem(world, person)
    rows.append({"action": "log_off", "label": "stopped playing here", "target": None, "target_name": "", "verb": "Stop playing here",
                 "eligible": not away, "reason": away, "time": {"kind": "instant", "beats": 0, "label": costs.INSTANT_LABEL},
                 "cost": costs.cost_block(content), "where": "inn", "group": "service", "intent": {"kind": "log_off"}, "help": help_line(content, "log_off"),
                 "missing": [], "next_step": None})
    if away:
        rows[-1]["missing"], rows[-1]["next_step"] = refusals.sleep_refusal(world, content, person, {"inn": "you can only sleep at an inn", "home": ""})             if away.startswith("a character can only") else ([{"what": "busy", "label": away}], None)
    return rows


def go_to_bed(world, content, person, at: str, beat: int, evolve: dict | None = None, rest_until: str = "") -> str:
    """Put a controlled person to sleep. Returns "" or why they cannot. At an inn the fee is paid first. A player's monster in the Depths may sleep on an evolution (`evolve`: {"to", "picks"},
    docs/LABYRINTHS.md L4): it is checked first, made all at once, and the monster sleeps a whole day."""
    from .money import transfer
    why = can_sleep(world, content, person, at, beat)
    if why:
        return why
    if rest_until:   # a monster in the Depths rests (does not sleep) until the floors refill (docs/LABYRINTHS.md L5a)
        from . import depths
        if at != "depths" or rest_until != "refill":
            return "you can only rest until the floors refill in the Depths"
        why = depths.refill_rest_refusal(world, content, person, beat)
        if why:
            return why
        depths.rest_until_refill(world, content, person, beat)
        return ""
    if evolve:
        from . import monster_player
        if at != "depths":
            return "a monster evolves in the Depths"
        why = monster_player.evolution_refusal(world, content, person, str(evolve.get("to", "")), list(evolve.get("picks") or []))
        if why:
            return why
        monster_player.evolve_now(world, content, person, str(evolve["to"]), list(evolve.get("picks") or []), beat)
        person.asleep_until = beat + schedule.day_beats(content)
        person.depths["evolving_until"] = person.asleep_until
        world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="sleep",
                                  text=f"{person.name} lies down in the rest area and changes, until {schedule.calendar_at(person.asleep_until, content).clock}."))
        return ""
    if at == "inn":
        keeper = keeper_of(world, person.place)
        transfer(world, ("person", person.id), ("person", keeper.id), fee(content), "a room at the inn")
    person.asleep_until = wake_beat(content, beat)
    world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="sleep",
                              text=f"{person.name} goes to bed at {'the inn' if at == 'inn' else 'home' if at == 'home' else 'the rest area'}, until "
                                   f"{schedule.calendar_at(person.asleep_until, content).clock}."))
    return ""


def wake_early(world, content, person, beat: int) -> str:
    if not is_asleep(person):
        return "they are not asleep"
    if beat < (getattr(person, "depths", None) or {}).get("evolving_until", -1):
        return "you are changing: the day is not over"
    person.asleep_until = -1
    world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="wake", text=f"{person.name} wakes before morning."))
    return ""


def wake_due(world, content, beat: int) -> None:
    """Every beat: those whose night is over wake rested."""
    from .combat import full_rest
    from .mana import rest
    for person in sorted((n for n in world.npcs.values() if n.asleep_until >= 0), key=lambda n: n.id):
        if beat >= person.asleep_until:
            full_rest(world, person)
            rest(world, person)
            if (getattr(person, "depths", None) or {}).get("pack"):   # a monster's pack sleeps with it (monster_pack.py)
                from . import monster_pack as pack
                pack.rest(world, content, person)
            person.asleep_until = -1
            world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="wake", text=f"{person.name} wakes, rested."))
