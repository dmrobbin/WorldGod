"""A player's character outside the seat (docs/PLAYABLE_PLAN.md, T11): claim an existing person, abandon them back to the
CPU, log off in a town, and become a stand-in when absent too long. Everything is keyed by player id.

  - claim: a player takes up one existing person. Their status and role stay with the person.
  - abandon: the person returns to the CPU at the next beat, with their status as it now is.
  - log off: only in a town. A held character costs nothing: no wages, rent, tax or food while held.
  - stand-in: a character absent past the timeout cannot be affected by other people's actions, but still pays upkeep.
  - death: an automatic abandon. The player is returned to character creation through world.released_players, and the
    character is kept whole in world.dead with a record in world.graves, for a resurrection later.
"""
from __future__ import annotations

from .model import Event


def character_of(world, player_id: str):
    """The person this player controls, or None."""
    return next((n for n in world.npcs.values() if n.controlled_by == player_id), None)


def is_held(person) -> bool:
    return bool(getattr(person, "held", False))


def is_stand_in(person) -> bool:
    return bool(getattr(person, "stand_in", False))


def untouchable(person) -> bool:
    """A held or stand-in character cannot die, and cannot be harmed by a battle or an ordeal (Daryl's decision on the
    king: a player never comes back to a dead character). Orders from the realm still come from them."""
    return is_held(person) or is_stand_in(person) or getattr(person, "asleep_until", -1) >= 0 or bool(getattr(person, "away", "")) or bool(getattr(person, "fall", None))  # a sleeper is safe too, and so is a party inside a dungeon (instance.py), and so is a character whose fall waits on its player (fall.py)


def _say(world, person, text: str) -> None:
    world.events.append(Event(cycle=world.cycle, kind="player", text=text, actor=person.id))


def claim(world, content, player_id: str, npc_id: str) -> str | None:
    """Take up an existing person. Returns None if it worked, or the reason it did not."""
    from .rules import is_human
    if character_of(world, player_id) is not None:
        return "you already control a character"
    person = world.npcs.get(npc_id)
    if person is None:
        return f"there is no one called {npc_id}"
    if person.controlled_by:
        return f"{person.name} is already controlled by another player"
    if not is_human(world, person):
        return f"{person.name} is not a person who can be taken up"
    person.controlled_by = player_id
    person.held = False
    person.stand_in = False
    _say(world, person, f"{player_id} takes up the life of {person.name}.")
    return None


def abandon(world, player_id: str) -> str | None:
    """Give the character back to the CPU. They act again from the next beat, with the status they have now."""
    person = character_of(world, player_id)
    if person is None:
        return "you control no character"
    if person.fall:
        return "your character has fallen: choose whether to continue your legend or fade into history first"  # a fall is not a thing to walk away from (fall.py)
    person.controlled_by = ""
    person.held = False
    person.stand_in = False
    _say(world, person, f"{person.name} returns to the realm, and goes on as before.")
    return None


def log_off_problem(world, person) -> str:
    """"" if this character could log off where they stand, else why not (the rule log_off applies)."""
    if person.held or person.stand_in:
        return "they are already logged off"
    if world.sites:
        from .locations import home_place_id
        from .sleeping import lodging_here
        if not lodging_here(world, world.content, person) and not (person.home and person.place == home_place_id(person)):
            return "a character can only log off at an inn or at home"
    elif not any(s.region == person.region for s in world.settlements.values()):
        return "a character can only log off in a town"
    return ""


def log_off(world, player_id: str) -> str | None:
    """Log off, only in a town. The character is held: it costs nothing until the player logs on again."""
    person = character_of(world, player_id)
    if person is None:
        return "you control no character"
    if person.fall:
        return "your character has fallen: choose whether to continue your legend or fade into history first"
    if world.sites:  # where there are places: at a place that has beds (an inn) or at their own home, not anywhere in a region with a town
        from .locations import home_place_id
        from .sleeping import lodging_here
        if not lodging_here(world, world.content, person) and not (person.home and person.place == home_place_id(person)):
            return "a character can only log off at an inn or at home"
    elif not any(s.region == person.region for s in world.settlements.values()):
        return "a character can only log off in a town"
    person.held = True
    here = world.places[person.place].name if person.place in world.places else world.regions[person.region].name
    _say(world, person, f"You have stopped playing here. {person.name} stays at {here} until you come back.")
    return None


def log_on(world, player_id: str) -> str | None:
    person = character_of(world, player_id)
    if person is None:
        return "you control no character"
    person.held = False
    person.stand_in = False
    _say(world, person, f"{person.name} is back with the player.")
    return None


def mark_stand_in(world, player_id: str) -> str | None:
    """Called once a character has been absent past the timeout: they become a stand-in."""
    person = character_of(world, player_id)
    if person is None:
        return "you control no character"
    person.stand_in = True
    if person.fall:  # nobody is there to answer it, and a stand-in cannot die: they live (fall.py)
        from . import fall
        fall.spare(world, world.content, person)
    _say(world, person, f"{person.name} is absent, and stands in for the player.")
    return None


def grave_of(world, person) -> dict:
    """The record of where and how a player's character fell, and what they carried, for a later resurrection
    (docs/LOCATION_MODEL.md, 6.9). The character themself stays whole in world.dead; this adds what the death scatters.
    The gear ids are the pieces they owned: succession drops them on the ground straight after this is written."""
    from .gear import by_owner
    return {"player": person.controlled_by, "name": person.name, "cycle": world.cycle, "region": person.region,
            "zone": person.zone, "site": person.site, "place": person.place, "cause": person.cause_of_harm,
            "cls": person.cls, "level": person.level, "wealth": person.wealth, "inventory": dict(person.inventory),
            "gear": sorted(g.id for g in by_owner(world).get(person.id, ()))}


def released_on_death(world, person) -> None:
    """A controlled character died: their player is released, and returns to character creation. Their record is kept
    for ever (world.graves, and the person in world.dead), so a character can be restored later and a player can make a
    new one at once."""
    if person.controlled_by:
        world.released_players.append(person.controlled_by)
        world.graves[person.id] = grave_of(world, person)
        _say(world, person, f"{person.name} has fallen, and their player returns to character creation.")
        if person.story is not None or person.controlled_by:  # the last line of their own log (story.py): what happened to them, and why
            cause = f", {person.cause_of_harm}" if person.cause_of_harm else ""
            person.story = list(person.story or []) + [{"beat": world.cycle, "kind": "death", "group": "fights", "text": f"{person.name} has fallen{cause}."}]
