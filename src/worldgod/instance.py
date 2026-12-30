"""A dungeon run is its own instance, and the world goes on without the party (docs/TIME_G9.md, Daryl's decision 1).

While a party is inside a dungeon its people are *away*: out of the world's simulation. No hunger, rent or levy, no offer, no CPU action, no
wage, no healing and no world event reaches them, and nobody can find, talk to, rob, hire or recruit them (their `away` field names the
dungeon; the places that choose or list people leave them out, and a menu or a rule that would name them says "away in ..." instead).
The world itself does not wait: the run takes world time (config `dungeons.time`: so many beats a room, never fewer than a minimum), the
beats go by with the party gone, and when the time is up the party comes out and the run is played out and settled *then*: the dungeon's
status (cleared, its loot, its chests), the experience, the coin, the hold on it, the rank board, and any death, all land at the exit, in
the world as it stands by then. While they are inside the dungeon is *occupied*: no other party may go in, and it neither collapses nor
refills.

For a player the play-through happens in the instance: they choose to go in, the world's beats go by (the page waits, "away"), and the
rooms are played one after another (a fight waits on the player's seat inside that one call), then they stand back in the world and
are shown "While you were away" (how long it was, what the world did).

    send(world, content, party, members, dungeon, beat, kind, payload)   the party goes in: they are away and the dungeon is occupied
    note_room(world, party_id, room, rooms)                              the run's own progress, for the page ("room 3 of 5")
    due(world)                                                           the parties whose time is up on this beat
    arrive(world, party_id)                                              their time is up: what the world did to them meanwhile is reported
    leave(world, party_id)                                               the run is settled and they stand back in the world

The record lives in `world.settings["instances"]` (kept with a saved world, removed when they come out); the dungeon's `occupied_by` and
each person's `away` are the flags the rest of the engine reads. `inside(world, person_id)` says which dungeon a person is in.
"""
from __future__ import annotations

KEY = "instances"


class InstanceBroken(RuntimeError):
    """A party was sent in twice, or came out of an instance it was not in: a bug in whatever called."""


def _table(world) -> dict:
    return world.settings.get(KEY) or {}


def duration(content, dungeon) -> int:
    """The beats a run through this dungeon takes: `beats_per_room` for each room, and never fewer than `min_beats`."""
    cfg = (content.config.get("dungeons") or {}).get("time") or {}
    return max(int(cfg.get("min_beats", 6)), int(cfg.get("beats_per_room", 3)) * len(dungeon.rooms))


def _held_of(person) -> dict:
    """What the world's own beat would change for this person if it reached them, written down at the door and compared on the way out."""
    return {"region": person.region, "zone": person.zone, "place": person.place, "site": person.site, "asleep_until": person.asleep_until,
            "shift": bool(person.shift), "trip": person.trip is not None, "hp": person.hp, "mp": person.mp, "wealth": round(person.wealth, 9),
            "inventory": dict(person.inventory), "faction": person.faction, "cls": person.cls, "level": person.level, "power": person.power}


def send(world, content, party, members: list, dungeon, beat: int, kind: str, payload: dict | None = None, beats: int | None = None) -> dict:
    """The party goes in at `beat`. They are away until `beat` plus the run's duration, and the dungeon is occupied. `kind` is "player" (the
    run is played through a seat), "guild" (the computer's party) or "depths" (a player's monster on a floor of the Depths: the floor is not in
    the world, so it is not marked occupied; depths.py), "halls" (the same, for the Proving Halls) or "trial" (a goddess's trial, trials.py); `payload` is what the exit needs (the choices, the guild, ...). `beats` is how long the run takes
    when it is not the dungeon's own (a floor part cleared is shorter).
    Raises InstanceBroken if a member is already inside a dungeon or the dungeon is occupied."""
    if dungeon.occupied_by and kind not in ("depths", "halls", "trial"):
        raise InstanceBroken(f"{dungeon.id} is already occupied by {dungeon.occupied_by}")
    for person in members:
        if person.away:
            raise InstanceBroken(f"{person.name} is already inside {person.away}")
    table = world.settings.setdefault(KEY, {})
    table[party.id] = {"kind": kind, "dungeon": dungeon.id, "party": party.id, "members": [m.id for m in members], "entered": beat,
                       "return_at": beat + (duration(content, dungeon) if beats is None else max(1, int(beats))), "room": 0, "rooms": len(dungeon.rooms),
                       "held": {m.id: _held_of(m) for m in members}, "payload": dict(payload or {})}
    from .commitments import interrupt
    for person in members:
        person.away = dungeon.id
        interrupt(person, "away")
    if kind not in ("depths", "halls", "trial"):
        dungeon.occupied_by = party.id
        dungeon.last_entered = beat  # regeneration waits until no one has entered for a while: they have
    from . import locations
    locations.invalidate(world)  # nobody stands where they stood
    return table[party.id]


def note_room(world, party_id: str, room: int, rooms: int, explored: bool = False) -> None:
    """The run's own progress: the room the party is in (1 to `rooms`) in a line of rooms, or, on a map (`explored`), how many of the `rooms` it has been in."""
    record = _table(world).get(party_id)
    if record is not None:
        record["room"], record["rooms"] = room, rooms
        if explored:
            record["map"] = True


def due(world) -> list:
    """The records whose time is up on this beat, in a fixed order (time up first, then the party's name)."""
    return sorted((r for r in _table(world).values() if r["return_at"] <= world.cycle and not r.get("playing")),
                  key=lambda r: (r["return_at"], r["party"]))


def arrive(world, party_id: str) -> dict:
    """The party's time is up: they are at the dungeon's far door, about to be played out. Marks the record "playing" (they stay away and the
    dungeon stays occupied until `leave`) and returns it with "touched": what the world changed for anyone in it while they were away (a list of
    "name: field", empty when the instance held). The caller then settles the run and calls `leave`."""
    record = _table(world).get(party_id)
    if record is None:
        raise InstanceBroken(f"{party_id} was not inside a dungeon")
    touched = []
    for pid in record["members"]:
        person = world.npcs.get(pid)
        if person is None:
            touched.append(f"{pid}: gone from the world")
            continue
        now = _held_of(person)
        touched += [f"{person.name}: {k}" for k in now if now[k] != record["held"][pid][k]]
    record["playing"] = True
    record["touched"] = touched
    return record


def leave(world, party_id: str) -> dict:
    """The party stands back in the world: they are no longer away, the dungeon is free, and the record is removed. Returns the record."""
    table = world.settings.get(KEY) or {}
    record = table.pop(party_id, None)
    if not table:
        world.settings.pop(KEY, None)
    if record is None:
        raise InstanceBroken(f"{party_id} was not inside a dungeon")
    for pid in record["members"]:
        person = world.npcs.get(pid)
        if person is not None:
            person.away = ""
    dungeon = world.dungeons.get(record["dungeon"])
    if dungeon is not None and dungeon.occupied_by == party_id:
        dungeon.occupied_by = ""
    from . import locations
    locations.invalidate(world)
    return record


def inside(world, person_id: str) -> str | None:
    """The dungeon a person is inside right now, or None."""
    person = world.npcs.get(person_id)
    return (person.away or None) if person is not None else None


def view(world, person_id: str) -> dict | None:
    """What the page is told while the character is inside: {"dungeon": id, "room": n, "rooms": m, "playing": bool}; never a beat or a clock. None when they are out.
    `room` is 0 until the run is being played ("away" until then)."""
    for record in _table(world).values():
        if person_id in record["members"]:
            return {"dungeon": record["dungeon"], "room": record["room"], "rooms": record["rooms"], "playing": bool(record.get("playing")),
                    **({"map": True} if record.get("map") else {})}  # on a map `room` is the number of rooms explored so far
    return None


def occupied(world, dungeon_id: str) -> bool:
    dungeon = world.dungeons.get(dungeon_id)
    return bool(dungeon is not None and dungeon.occupied_by)


def away_note(world, person) -> str:
    """"away in Sunken Crypt", for a person who is inside a dungeon; empty for anyone in the world."""
    if not person.away:
        return ""
    dungeon = world.dungeons.get(person.away)
    theme = dungeon.theme if dungeon is not None else person.away
    from .names import title_case
    return f"away in {title_case(world.content.dungeons['themes'].get(theme, {}).get('label', theme.replace('_', ' ')))}"


def come_back(world, content, n: int) -> list:
    """Every beat: each party whose time is up comes out. The world is checked first (nothing may have touched them while they were away: any
    that did is reported as an "invariant" event), then the run is played out and settled, then they stand back in the world with the run's
    result on them. Returns the records of the runs settled."""
    from .model import Event
    out = []
    for rec in due(world):
        arrive(world, rec["party"])
        for line in rec["touched"]:
            world.events.append(Event(cycle=n, kind="invariant", text=f"the world touched someone inside a dungeon ({line})"))
        if rec["kind"] == "player":
            from .dungeon_choices import finish_run
        elif rec["kind"] == "depths":
            from .depths import finish_run
        elif rec["kind"] == "halls":
            from .halls import finish_run
        elif rec["kind"] == "trial":
            from .trials import finish_run
        else:
            from .adventuring import finish_run
        record = finish_run(world, content, rec)
        if rec["kind"] in ("depths", "halls", "trial"):  # a floor of the Depths or the Halls is nobody else's news, and a death is resolved as the player's own run's is
            if record.get("died"):
                from .succession import resolve_deaths
                resolve_deaths(world, content, n)
            out.append(record)
            continue
        if rec["kind"] == "player":
            leader = world.npcs.get(rec["payload"]["person"])
            if record.get("outcome") not in ("refused", "closed") and leader is not None:
                record["away"]["news"] = news_while_away(world, content, leader, rec["entered"], n)
            name = _name(world, content, record)
            world.events.append(Event(cycle=n, kind="dungeon", actor=rec["payload"]["person"], action="enter",
                                      text=f"{leader.name if leader is not None else 'The party'} comes out of {name}: {record.get('outcome', '')}."))
        if rec["kind"] == "player" and record.get("died"):  # a player's run: those who fell in it are taken out of the world now, so the result and the party agree
            from .succession import resolve_deaths
            resolve_deaths(world, content, n)
        out.append(record)
    return out


def _name(world, content, record: dict) -> str:
    """"Sunken Crypt, rank F": the dungeon by its name (its site is gone once it is cleared)."""
    import string
    dungeon = world.dungeons.get(record.get("dungeon"))
    if dungeon is None:
        return str(record.get("dungeon", "the dungeon"))
    return f"{string.capwords(content.dungeons['themes'].get(dungeon.theme, {}).get('label', dungeon.theme))}, rank {dungeon.rank}"


def news_while_away(world, content, person, entered: int, returned: int, limit: int = 4) -> list:
    """What the world did while the party was away, as lines the page can show under "While you were away": the news kinds the lore screen
    passes on (famine, a notable death, brood, wild creatures, a new dungeon), newest first, none twice, and the other parties that went into
    dungeons. Nothing is heard twice (`news_heard`)."""
    from . import lore
    heard = set(person.news_heard or [])
    lines = []
    for event in reversed(world.events):
        if event.cycle <= entered:
            break
        if event.cycle > returned or event.kind not in lore._KINDS + ("expedition",):
            continue
        if event.kind == "expedition":  # "Party x (rank F) went into y (rank F): cleared, ..." : who cleared what, in words
            if ": cleared, " not in event.text or person.id in event.text:
                continue
            line = "Another party cleared a dungeon."
        else:
            line = lore._news_line(world, event, "")
        if line is None or line in lines or line in heard:
            continue
        lines.append(line)
        if len(lines) >= limit:
            break
    return lines
