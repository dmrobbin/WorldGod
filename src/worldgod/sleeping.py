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

from . import locations, schedule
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


def go_to_bed(world, content, person, at: str, beat: int) -> str:
    """Put a controlled person to sleep. Returns "" or why they cannot. At an inn the fee is paid first."""
    from .money import transfer
    why = can_sleep(world, content, person, at, beat)
    if why:
        return why
    if at == "inn":
        keeper = keeper_of(world, person.place)
        transfer(world, ("person", person.id), ("person", keeper.id), fee(content), "a room at the inn")
    person.asleep_until = wake_beat(content, beat)
    world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="sleep",
                              text=f"{person.name} goes to bed at {'the inn' if at == 'inn' else 'home'}, until "
                                   f"{schedule.calendar_at(person.asleep_until, content).clock}."))
    return ""


def wake_early(world, content, person, beat: int) -> str:
    if not is_asleep(person):
        return "they are not asleep"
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
            person.asleep_until = -1
            world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="wake", text=f"{person.name} wakes, rested."))
