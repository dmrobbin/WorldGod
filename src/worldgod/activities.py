"""Things a player's character does that take a while and hold them for it: a lesson, a treatment, a prayer, a rest (docs/SERVICES_G4.md).

They ride on the shift the odd jobs use (person.shift), so everything that already knows "they are busy until" (the menu, skip, sleep, travel,
the player view) knows these too. A shift made here has a `kind` ("lesson", ...), a `label` ("Learning pikeman at the guild desk") and a `with`
(the person who gives it, if any: a lesson at the guild desk has none); work.finish_shifts hands it to `finish` when its time is up. Nothing here draws a random number.
"""
from __future__ import annotations

from . import costs, schedule, sleeping
from .model import Event
from .progression import change_class, prerequisites_met
from .money import person_account, transfer


def begin(world, content, person, kind: str, beats: int, label: str, with_id: str = "", **payload) -> dict:
    """Hold a character for `beats`: sets person.shift. Returns what the log says: {"shift_until": "12:30"}."""
    until = world.cycle + beats
    person.shift = {"kind": kind, "label": label, "employer": with_id, "place": person.place, "wage": 0.0, "until": until, "fund": "", **payload}
    return {"until": schedule.calendar_at(until, content).clock}


def start_lesson(world, content, person, cls: str) -> dict:
    """The fee goes to the guild desk now (reclass.py); the class is taken when the lesson ends. No master is involved: `employer` stays empty."""
    from . import reclass
    cost = reclass.pay(world, content, person, cls, "training")
    from .names import title_case
    label = f"Learning {title_case(cls)} at the guild desk"
    out = begin(world, content, person, "lesson", costs.beats_of(content, "learn_class"), label, "", cls=cls, paid=cost)
    return {"lesson_until": out["until"], "lesson": cls}


def _day(world, content) -> int:
    return world.cycle // schedule.day_beats(content)


def pray_refusal(world, content, person) -> str:
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    return ""


def start_prayer(world, content, person) -> dict:
    out = begin(world, content, person, "pray", costs.beats_of(content, "pray"), "Praying at the temple", "")
    return {"pray_until": out["until"]}


def start_rite(world, content, person) -> dict:
    """The Sacred Rite (quests.rite_refusal has said it can be done here): an hour of it. What it does, it does when the hour is up (finish)."""
    out = begin(world, content, person, "sacred_rite", costs.time_of(content, content.actions["sacred_rite"], "sacred_rite")["beats"], "Performing the Sacred Rite", "", at=person.place)   # (its own `time:` in actions.yaml)
    return {"rite_until": out["until"]}


def known_bands(world, content, person) -> set:
    """The bands of wild land a character has stood in or beside: where they know there is something to hunt (the near ground is always known)."""
    from .wild import band_for_steps, steps_from_settlement
    zones = person.known_zones if person.known_zones is not None else [z.id for z in world.zones.values() if z.region == person.region]
    return {"near"} | {band_for_steps(steps_from_settlement(world, z)) for z in zones if z in world.zones and not world.zones[z].settlement}


def hunt_bands(world, content, person) -> list:
    """The hunts on offer to this character: the bands they know of and are ready for a kind in (wild.bands_for), near to far."""
    from .wild import bands_for
    ready, known = set(bands_for(content, person.level)), known_bands(world, content, person)
    return [b for b in ("near", "mid", "far") if b in ready and b in known]


def hunt_refusal(world, content, person, band) -> str:
    if band not in hunt_bands(world, content, person):
        return "you have not found game that far out, or are not ready for it"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    from .healing import wounds
    hp, most = wounds(world, person)
    if hp < most * content.config["wild"]["hunt"]["hurt_share"]:
        return "you are too hurt to hunt: have your wounds treated first"
    return ""


def hunt_preview(world, content, person, band) -> dict:
    """What a hunt in this band would be, before the character chooses it: the look of what they may meet (the foe's power over theirs, in the
    bestiary's words, for the kinds they are ready for, at their own level), the kinds, what they leave and that the fight can be left."""
    from . import knowledge, wild
    from .combat import combatant_of_person
    cfg = content.config["wild"]["hunt"]
    used, kinds = wild.ready_kinds(content, band, person.level)
    own = combatant_of_person(world, person)
    powers = []
    for k in kinds:
        f = wild.combatant_of_wild(content, k, "p", k, level=person.level)  # the stage at the hunter's own level, as a hunt will meet it
        powers.append(f.max_hp * f.attack)
    mean = sum(powers) / len(powers) if powers else 0.0
    loot = sorted({item.replace("_", " ") for k in kinds for item in (content.wild[k].get("drops") or {})})
    return {"title": f"Hunt {cfg['bands'][band]}", "look": knowledge.look(content, own.max_hp * max(own.attack, 0.1), mean),
            "may_meet": sorted(wild.stage_spec(content, k)[2].get("label", k) for k in kinds), "may_leave": loot, "beats": costs.beats_of(content, "hunt_wild"),
            "flee": "You can break off the fight on your turn, and nothing is lost."}


def start_hunt(world, content, person, band) -> dict:
    """Set out from the gate: the representative the search will find is drawn now (it was not there before the character looked), and they
    are held for the search. Its warning, if it is an elder, is said at once."""
    import random
    from . import wild
    rng = random.Random(f"{world.seed}:hunt:{person.id}:{world.cycle}")
    rep = wild.representative(world, content, person, band, rng, level=wild.party_level(world, person))
    from .quests import elite_rep
    rep = elite_rep(world, content, person, band) or rep   # an elite the guild asked for, hunted where it was seen: this hunt finds it (quests.py)
    cfg = content.config["wild"]["hunt"]
    out = begin(world, content, person, "hunt", costs.beats_of(content, "hunt_wild"), f"Hunting {cfg['bands'][band]}", "", rep=rep, began=world.cycle)
    return {"hunt_until": out["until"], "hunt_warning": rep["warning"]}


def finish(world, content, person, shift: dict, beat: int) -> None:
    """A held character's time is up (work.finish_shifts calls this for every kind that is not odd jobs)."""
    if shift.get("kind") == "labour":   # a gathering shift or a piece at the bench is over: it is done now, as the action itself (cycle._apply_action, resumed)
        from .cycle import Intent, _Stream, _apply_action
        intent = Intent(actor_id=person.id, kind="action", action_id=shift["action"], target_id=shift.get("target"), timestamp=0.5, source="player", player_id=person.controlled_by,
                        payload={"resume": True})
        world.choices = {"resumed": True, "made_from": shift.get("made_from")}   # (a piece's materials were taken when the work began)
        try:
            _apply_action(intent, world, content, _Stream(world, beat, f"{person.id}:{shift['action']}"), beat)
        finally:
            world.choices = {}
        return
    if shift.get("kind") == "depths_walk":  # a monster of the Depths has walked to another floor's rest area it had reached (depths.py)
        from . import depths
        depths.arrive(world, content, person, shift, beat)
        return
    if shift.get("kind") == "halls_search":  # an adventurer's search of the side passages from a rest area of the Proving Halls (halls_explore.py)
        from . import halls_explore
        halls_explore.finish(world, content, person, shift, beat)
        return
    if shift.get("kind") == "hunt" and shift.get("depths") and shift.get("explore"):  # a monster's Explore from a rest area: the search, a fight a choice started, or a wait (explore.py)
        from . import explore
        explore.finish(world, content, person, shift, beat)
        return
    if shift.get("kind") == "hunt" and shift.get("depths"):  # a monster's hunt from a rest area: one foe, fought as a roadside hunt is (depths.finish_hunt)
        from . import depths
        depths.finish_hunt(world, content, person, shift, beat)
        return
    if shift.get("kind") == "hunt":  # the search is over: what it found is fought (encounters.hunt)
        if shift["rep"]["surprise"] and not shift.get("confirmed"):  # an elder: shown to them first, to press on or turn back (offers.py)
            from .offers import offer_hunt
            offer_hunt(world, content, person, shift["rep"], shift["began"], beat)
            return
        from .encounters import hunt
        hunt(world, content, person, shift["rep"], shift["began"])
        return
    if shift.get("kind") == "pray":  # a small gift of experience, as many times a day as config allows
        cfg = content.config["prayer"]
        today = _day(world, content)
        taken = getattr(person, "prayed_count", 0) if person.prayed_day == today else 0
        gift = taken < cfg["per_day"]
        if gift:
            from .cycle import queue_xp
            queue_xp(world, content, person.id, float(cfg["xp"]), "", 1.0)  # a player's own prayer pays at once
            person.prayed_day = today
            person.prayed_count = taken + 1
        world.events.append(Event(cycle=beat, kind="action", actor=person.id,
                                  text=f"{person.name} rises from prayer" + (", feeling the lamps' warmth." if gift else ".")))
        return
    if shift.get("kind") == "sacred_rite":  # the hour is up: the quest that asked for it is told (it pays what it pays, quests.on_perform)
        from . import quests
        place = world.places.get(shift.get("at") or person.place)
        world.events.append(Event(cycle=beat, kind="action", actor=person.id, text=f"{person.name} finishes the Sacred Rite" + (f" at {place.name}." if place is not None else ".")))
        quests.on_perform(world, content, person, "sacred_rite")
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
        if (getattr(person, "depths", None) or {}).get("pack"):   # a monster's pack rests with it (monster_pack.py)
            from . import monster_pack as pack
            pack.rest(world, content, person, shift.get("heal", cfg["heal"]), shift.get("mana", cfg["mana"]))
        if shift.get("halls"):   # a rest area of the Proving Halls: the companions rest too (halls.py)
            from . import halls
            halls.rested(world, content, person, shift)
        world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="rest", text=f"{person.name} " + shift.get("said", "gets up after an hour's rest.")))
        return
    if shift.get("kind") == "lesson":
        cls = shift["cls"]
        if prerequisites_met(world, person, cls) is not None or person.cls == cls:  # something changed while they studied: the coin comes back
            trainer = world.npcs.get(shift["employer"])
            if trainer is not None:  # a lesson begun with a master before the guild desk took over: the master gives the fee back
                transfer(world, person_account(world, trainer), person_account(world, person), min(shift["paid"], _purse(world, trainer)), "a lesson refunded")
            else:
                from . import reclass
                reclass.refund(world, content, person, shift["paid"])
            world.events.append(Event(cycle=beat, kind="guild", actor=person.id, text=f"{person.name}'s lesson comes to nothing, and the fee is returned."))
            return
        change_class(world, content, person, cls, beat)


def _purse(world, person) -> float:
    from .rules import coin_of
    return coin_of(world, person)
