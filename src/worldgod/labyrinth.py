"""What every labyrinth shares: the Depths (a player's monster, depths.py) and the Proving Halls (a player's adventurer, halls.py). A labyrinth's floor is a dungeon of line monsters of its
rank, made from a theme, a strength and a foe level with no coin or hoard in it; a run through it is an instance (instance.py) played out through `expedition.run` with the `labyrinth` policy
(the rooms it clears stay cleared, a safe room mends, nothing is told to the world). Nothing in this file knows what a monster is, or an adventurer: the callers pass the rest."""
from __future__ import annotations

from . import dungeon, expedition, instance
from .model import Dungeon, Party


def build_floor(world, content, theme: str, strength: float, foe_level: int, pace: float, key: str) -> Dungeon:
    """A floor: a dungeon of `theme` at `strength`, its monsters at `foe_level`, no coin or treasure anywhere in it, its foes' hit points and blows scaled by `pace` (a share of what the
    stage has at its level, as a hunt's pace is). `key` names the layout (the same theme, strength and key make the same floor)."""
    spend = dungeon.spend_for(content.config["dungeons"], float(strength))
    floor = dungeon.generate(content, theme, spend, world.seed, key, foe_level=int(foe_level))
    floor.treasury = 0.0
    for room in floor.rooms:
        for foe in (room, *getattr(room, "adds", ())):
            foe.coin, foe.hoard = 0.0, False
            foe.hp, foe.attack = foe.hp * pace, foe.attack * pace
        if room.kind == "treasure":
            room.label = "an empty vault" if room.locked else "an empty chamber"
    return floor


def instance_beats(content, rooms: int) -> int:
    """How long a run through `rooms` rooms takes: config dungeons.time, as a dungeon's own does."""
    cfg = (content.config.get("dungeons") or {}).get("time") or {}
    return max(int(cfg.get("min_beats", 6)), int(cfg.get("beats_per_room", 3)) * max(1, rooms))


def busy(world, person) -> str:
    """Why a person cannot start anything in a labyrinth now (a fall waiting, a shift, a trip, an instance, sleep), or ''."""
    if person.fall:
        return "your fall waits on you"
    if person.away or person.trip is not None or person.shift:
        return "you are busy"
    if person.asleep_until >= 0:
        return "you are asleep"
    return ""


def play(world, content, floor: Dungeon, party: Party, rng, n: int, rec: dict, lab: dict, policy: dict | None = None) -> dict:
    """The run's time is up (instance.come_back): play `floor` through `expedition.run` with the labyrinth policy `lab` ({"cleared": set, "cause", "where"}), then stand the party back
    in the world and drop it. Returns the run's record with `away` and `entered_by` set; the caller adds what is its own."""
    try:
        record = expedition.run(world, content, floor, party, rng, cycle=n, policy={"labyrinth": lab, **(policy or {})})
    finally:
        instance.leave(world, party.id)
        world.parties.pop(party.id, None)
    record["away"] = {"entered": rec["entered"], "returned": n, "beats": n - rec["entered"]}
    record["entered_by"] = rec["payload"]["person"]
    record["theme"] = floor.theme
    return record
