"""The fall of a player's character: a choice, then a wheel, then a life or an ending (docs/IDEAS_PLAN.md, 11).

Every time a player's character is beaten down to nothing, in a dungeon run, a hunt, on the road, in a battle or by a blow, the world stops and the
player is asked: *Continue your legend* (a wheel is spun against the character's chance of death), or *Fade into history* (the character dies).
Nothing is decided by anyone but the player and the wheel. CPU people never come here: they roll as they always did (expedition.death_chance).

How it is kept honest:
  - The chance is fixed when the character falls (`expedition.death_chance`: the same one a dungeon uses, lowered for each class change), and
    is shown as it is ("1 in 3").
  - The wheel's result is drawn when the character falls, from random.Random(f"{world.seed}:fall:{person.id}:{kind}:{beat}"), and kept on the
    record. It does not depend on when the player chooses, how many times the page is reloaded, or whether the game is saved and loaded around
    it: the same fall always lands the same way, so it cannot be saved-scummed.
  - The record lives on the character (`person.fall`), so it is saved with the world, and a character whose fall is waiting is untouchable
    (playerchar.untouchable): nothing in the world can hurt, move or kill them until their player has chosen. The world's clock waits too
    (session._advance), and so does everything else the player could do (session._no_fall_waiting).
  - The choice is a logged instant (cycle.apply_instant, kind "fall"), so a replay makes it at the same beat.

The record: {"id": "<kind>:<beat>", "kind", "beat", "cause": what to write on the grave, "where": the line the screen says, "chance", "roll"}.
Falling does not move or heal anyone: that waits for the answer. On a life the character is carried out as the kind of fall says (below); on a
death they go through succession._die, so the grave, the history, the fallen note and character creation are exactly what any death does.
"""
from __future__ import annotations

import random

from .model import Event
from .names import title_case

# What a surviving character is left with, by kind of fall. "dungeon", "struck" and "battle" leave them where they stand, at one hit point; "hunt"
# carries them back to the gate they set out from; "road" wakes them at the nearest gate.
KINDS = ("dungeon", "hunt", "road", "battle", "struck")


def eligible(person) -> bool:
    """A character a player is playing and is present for: only they are asked. A held or stand-in character cannot die at all
    (playerchar.untouchable), so a fall leaves them as it always did."""
    from .playerchar import is_held, is_stand_in
    return bool(getattr(person, "controlled_by", "")) and not is_held(person) and not is_stand_in(person)


def chance_of(content, person) -> float:
    """The chance the wheel kills: the dungeon's, lowered by each class change (expedition.death_chance), for every kind of fall."""
    from . import expedition
    return float(expedition.death_chance(content, person))


def odds_text(chance: float) -> str:
    """The chance as people say it: "1 in 3" when it is that, and a whole percent when it is not."""
    if chance <= 0:
        return "never"
    if chance >= 1:
        return "certain"
    k = round(1.0 / chance)
    if k >= 2 and abs(1.0 / k - chance) < 0.002:
        return f"1 in {k}"
    return f"{round(chance * 100)} in 100"


def _roll(world, person, kind: str, beat: int) -> float:
    return random.Random(f"{world.seed}:fall:{person.id}:{kind}:{beat}").random()


def begin(world, content, person, kind: str, cause: str, where: str) -> bool:
    """A character has fallen. If a player is playing them this stops the world for their choice and returns True; for anyone else it does
    nothing and returns False (the caller does what it always did). `cause` goes on the grave if they die ("from wounds taken in the crypt");
    `where` is the line the screen tells ("You fell in the Sunken Crypt.")."""
    if kind not in KINDS:
        raise ValueError(f"not a kind of fall: {kind!r}")
    if not eligible(person):
        return False
    if person.fall:  # already waiting on the wheel: a second blow does not make a second fall
        return True
    chance = chance_of(content, person)
    person.hp = 0.0
    person.fall = {"id": f"{kind}:{world.cycle}", "kind": kind, "beat": world.cycle, "cause": cause, "where": where,
                   "chance": chance, "roll": _roll(world, person, kind, world.cycle)}
    world.events.append(Event(cycle=world.cycle, kind="player", actor=person.id, text=f"{person.name} has fallen. Their fate waits on the wheel."))
    return True


def pending(world) -> list:
    """The characters whose falls wait on their players, by id."""
    return sorted((p for p in world.npcs.values() if getattr(p, "fall", None) and eligible(p)), key=lambda p: p.id)


def spare(world, content, person) -> None:
    """A fall no player is there to answer: the character has become a stand-in (playerchar.mark_stand_in), who cannot die. They live, carried out as the
    kind of fall says, and the world is not held up for them."""
    record = getattr(person, "fall", None)
    if record:
        person.fall = None
        _carry_out(world, content, person, record)


def view(world, content, person) -> dict | None:
    """What the page shows for a fall that is waiting, or None. The wheel's result is not in it: the page learns it when the player chooses."""
    record = getattr(person, "fall", None)
    if not record:
        return None
    chance = record["chance"]
    from .monster_pack import members
    from .playerview import species_of
    from . import monster_player, wild
    crew = [m for m in members(person) if m.power > 0]   # a monster's pack (monster_pack.py): the wheel is the monster's alone; the pack waits with it, and scatters if the wheel takes it
    pack = (f"{' and '.join(m.name for m in crew)} {'waits' if len(crew) == 1 else 'wait'} with you. If your legend goes on, they stay at your side; if the wheel takes you, they scatter into the dark.") if crew else ""
    return {"id": record["id"], "kind": record["kind"], "where": record["where"], "name": person.name, "level": person.level, "pack": pack,
            "class": species_of(content, person) or title_case(person.cls),   # a monster is its species, not the brood class
            "line": wild.line_tag(wild.line_label(content, person.monster_line), person.name) if monster_player.is_monster(person) else "",   # a monster's line, unless its name already says it
            "chance": round(chance, 4), "odds": odds_text(chance), "percent": round(chance * 100, 1),
            "continue": {"label": "Continue your legend", "hint": f"Spin the wheel. {odds_text(chance).capitalize()} chance that this is the end."},
            "fade": {"label": "Fade into history", "hint": "Your character dies and their story goes into the world's history."}}


def apply(world, content, actor_id: str, fall_id: str, choice: str) -> list:
    """The player's answer, as an instant (cycle.apply_instant). Returns the events it made. A choice that does not fit what is waiting
    (a stale page, an answer twice) does nothing."""
    start = len(world.events)
    person = world.npcs.get(actor_id)
    record = getattr(person, "fall", None) if person is not None else None
    if not record or record["id"] != fall_id or choice not in ("continue", "fade"):
        return []
    fades = choice == "fade"
    dies = fades or record["roll"] < record["chance"]
    person.fall = None  # from here the character is an ordinary one again, or about to be a dead one
    person.last_fall = {"id": record["id"], "choice": choice, "died": dies, "roll": round(record["roll"], 4), "chance": round(record["chance"], 4)}
    if dies:
        person.cause_of_harm = record["cause"]
        person.power = 0.0
        world.events.append(Event(cycle=world.cycle, kind="player", actor=person.id,
                                  text=f"{person.name} {'fades into history' if fades else 'spins the wheel, and it lands on the end'}."))
        from .succession import _die
        _die(world, content, person, world.cycle)
    else:
        world.events.append(Event(cycle=world.cycle, kind="player", actor=person.id, text=f"{person.name} spins the wheel, and their legend goes on."))
        _carry_out(world, content, person, record)
    return world.events[start:]


def _carry_out(world, content, person, record: dict) -> None:
    """A life: where the kind of fall leaves them, and at how many hit points."""
    kind = record["kind"]
    person.hp = 1.0
    if kind == "road":
        from . import encounters, locations
        site, gate = encounters._nearest_gate(world, person)
        person.trip = None
        locations.put(world, person, site.id, gate)
        locations.invalidate(world)
        text = f"{person.name} wakes at the gate of {site.name}, barely alive."
    elif kind == "hunt":
        text = f"{person.name} is carried back to the gate, barely alive."
    elif kind == "dungeon":
        text = f"{person.name} is carried out of the dungeon, barely alive."
    else:
        text = f"{person.name} is carried from the field, barely alive."
    world.events.append(Event(cycle=world.cycle, kind="encounter" if kind in ("road", "hunt") else "player", actor=person.id, text=text,
                              action="move" if kind in ("road", "hunt") else None))
