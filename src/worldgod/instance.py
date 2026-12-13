"""A dungeon run is its own instance of time (docs/TIME_G9.md, decision 1).

While a player's party is inside a dungeon the world's clock does not move for them: no beat is counted, no hunger, no levy, no offer, no
CPU action and no world event reaches them. The run has its own count of rooms (shown as "room 3 of 5") and never shows a beat. When
the party comes out it stands back in the world at the beat it went in at; the run costs the one beat the entry was made in (the beat's own
later stages then see the party at the mouth again, as they always did).

How the engine keeps this true: the run is one call (expedition.run) made inside one stage of one beat, and a seated fight waits on the
player *inside that call*, so nothing else in the simulation runs while the party is in. This module makes it explicit and checkable:

    enter(world, party_id, members, dungeon_id, beat)   the party goes in: written down, with what the world held for each of them
    note_room(world, party_id, room, rooms)             the run's own progress, for the page ("room 3 of 5")
    leave(world, party_id)                              they come out: checks that nothing in the world moved for them meanwhile

`inside(world, person_id)` says whether a person is in an instance now: the choices that would act on them from outside (a queued action, a
walk, a counter transaction, a change of party, entering a second dungeon) are refused with a word. The record lives only while the run
does (in world.settings["instances"], removed on the way out, so a saved or hashed world carries no trace of it).
"""
from __future__ import annotations

KEY = "instances"


class InstanceBroken(RuntimeError):
    """The world moved for a party that was inside a dungeon: a bug in whatever ran meanwhile."""


def _table(world) -> dict:
    return world.settings.get(KEY) or {}


def _held_of(world, person) -> dict:
    """What the world's own beat would change for this person, written down at the door and compared at the way out."""
    return {"region": person.region, "asleep_until": person.asleep_until, "shift": bool(person.shift), "trip": person.trip is not None,
            "hungry": person.id in world.unfed}   # (where they stand is not here: the run itself moves them off a mouth that closes behind them)


def enter(world, party_id: str, members: list, dungeon_id: str, beat: int) -> dict:
    """The party goes in. Raises InstanceBroken if one of them is already in an instance (a person is in one place at a time)."""
    for person in members:
        if inside(world, person.id):
            raise InstanceBroken(f"{person.name} is already inside a dungeon")
    table = world.settings.setdefault(KEY, {})
    table[party_id] = {"dungeon": dungeon_id, "beat": beat, "members": [m.id for m in members], "room": 0, "rooms": 0,
                       "held": {m.id: _held_of(world, m) for m in members}, "cycle": world.cycle}
    return table[party_id]


def note_room(world, party_id: str, room: int, rooms: int) -> None:
    """The run's own progress: the room the party is in (1 to `rooms`)."""
    record = _table(world).get(party_id)
    if record is not None:
        record["room"], record["rooms"] = room, rooms


def leave(world, party_id: str) -> dict:
    """The party comes out. Returns {"beat": the beat they went in at, "rooms": the rooms the run counted}. Raises InstanceBroken if the world's
    clock moved, or the world's own beat touched any of them, while they were in. The record is removed either way."""
    table = world.settings.get(KEY) or {}
    record = table.pop(party_id, None)
    if not table:
        world.settings.pop(KEY, None)
    if record is None:
        raise InstanceBroken(f"{party_id} was not inside a dungeon")
    if world.cycle != record["cycle"]:
        raise InstanceBroken(f"the world's clock moved from beat {record['cycle']} to {world.cycle} while {party_id} was inside")
    for pid in record["members"]:
        person = world.npcs.get(pid)
        if person is None:
            continue  # fallen in the run: the run's own doing
        now = _held_of(world, person)
        if now != record["held"][pid]:
            changed = sorted(k for k in now if now[k] != record["held"][pid][k])
            raise InstanceBroken(f"{person.name} was changed by the world ({', '.join(changed)}) while inside the dungeon")
    return {"beat": record["beat"], "rooms": record["rooms"]}


def inside(world, person_id: str) -> str | None:
    """The dungeon a person is inside right now, or None."""
    for record in _table(world).values():
        if person_id in record["members"]:
            return record["dungeon"]
    return None


def view(world, person_id: str) -> dict | None:
    """What the page is told while the character is inside: {"dungeon": id, "room": n, "rooms": m}; never a beat or a clock. None when they are out."""
    for record in _table(world).values():
        if person_id in record["members"]:
            return {"dungeon": record["dungeon"], "room": record["room"], "rooms": record["rooms"]}
    return None
