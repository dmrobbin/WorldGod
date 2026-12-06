"""Things a player's character does that take a while and hold them for it: a lesson, a treatment, a prayer, a rest (docs/SERVICES_G4.md).

They ride on the shift the odd jobs use (person.shift), so everything that already knows "they are busy until" (the menu, skip, sleep, travel,
the player view) knows these too. A shift made here has a `kind` ("lesson", ...), a `label` ("Learning pikeman from Master Villager") and a `with`
(the person who gives it); work.finish_shifts hands it to `finish` when its time is up. Nothing here draws a random number.
"""
from __future__ import annotations

from . import refusals, schedule, sleeping
from .model import Event
from .progression import change_class, prerequisites_met, training_cost
from .money import person_account, transfer


def begin(world, content, person, kind: str, beats: int, label: str, with_id: str = "", **payload) -> dict:
    """Hold a character for `beats`: sets person.shift. Returns what the log says: {"shift_until": "12:30"}."""
    until = world.cycle + beats
    person.shift = {"kind": kind, "label": label, "employer": with_id, "place": person.place, "wage": 0.0, "until": until, "fund": "", **payload}
    return {"until": schedule.calendar_at(until, content).clock}


def teaches(world, content, trainer) -> bool:
    """Whether this person gives lessons to a player: they work at a kind of place that offers the teach_class service, are of an ordinary class and
    are there. (A royal class is granted, not taught.)"""
    place = world.places.get(trainer.workplace)
    return (place is not None and trainer.place == place.id and place.kind in refusals.provider_place_kinds(content, "trainer_in_region")
            and not content.classes[trainer.cls].get("special"))


def start_lesson(world, content, person, trainer) -> dict:
    """The coin goes to the trainer now; the class is taken when the lesson ends."""
    cost = training_cost(content, trainer.cls)
    transfer(world, person_account(world, person), person_account(world, trainer), cost, "training")
    label = f"Learning {trainer.cls.replace('_', ' ')} from {trainer.name}"
    out = begin(world, content, person, "lesson", content.config["progression"]["lesson_beats"], label, trainer.id, cls=trainer.cls, paid=cost)
    return {"lesson_until": out["until"], "lesson": trainer.cls}


def _day(world, content) -> int:
    return world.cycle // schedule.day_beats(content)


def pray_refusal(world, content, person) -> str:
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    return ""


def start_prayer(world, content, person) -> dict:
    out = begin(world, content, person, "pray", int(content.config["prayer"]["beats"]), "Praying at the temple", "")
    return {"pray_until": out["until"]}


def finish(world, content, person, shift: dict, beat: int) -> None:
    """A held character's time is up (work.finish_shifts calls this for every kind that is not odd jobs)."""
    if shift.get("kind") == "pray":  # a small gift of experience, as many times a day as config allows
        cfg = content.config["prayer"]
        today = _day(world, content)
        taken = getattr(person, "prayed_count", 0) if person.prayed_day == today else 0
        gift = taken < cfg["per_day"]
        if gift:
            world.pending_xp.append((person.id, float(cfg["xp"]), "", 1.0))
            person.prayed_day = today
            person.prayed_count = taken + 1
        world.events.append(Event(cycle=beat, kind="action", actor=person.id,
                                  text=f"{person.name} rises from prayer" + (", feeling the lamps' warmth." if gift else ".")))
        return
    if shift.get("kind") == "treat":  # the wounds are closed
        from .healing import heal
        heal(world, person)
        world.events.append(Event(cycle=beat, kind="guild", actor=person.id, text=f"{person.name}'s wounds are treated, and they are on their feet."))
        return
    if shift.get("kind") == "rest":  # an hour on a bed: a share of hit points and mana
        from .healing import heal, wounds
        from .mana import pool
        cfg = sleeping.rest_hour(content)
        _, most = wounds(world, person)
        heal(world, person, shift.get("heal", cfg["heal"]) * most)
        full = pool(world, person)
        person.mp = min(full, person.mp + shift.get("mana", cfg["mana"]) * full)
        world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="rest", text=f"{person.name} gets up after an hour's rest."))
        return
    if shift.get("kind") == "lesson":
        cls = shift["cls"]
        if prerequisites_met(world, person, cls) is not None or person.cls == cls:  # something changed while they studied: the coin comes back
            trainer = world.npcs.get(shift["employer"])
            if trainer is not None:
                transfer(world, person_account(world, trainer), person_account(world, person), min(shift["paid"], _purse(world, trainer)), "a lesson refunded")
            world.events.append(Event(cycle=beat, kind="guild", actor=person.id, text=f"{person.name}'s lesson comes to nothing, and the fee is returned."))
            return
        change_class(world, content, person, cls, beat)


def _purse(world, person) -> float:
    from .rules import coin_of
    return coin_of(world, person)
