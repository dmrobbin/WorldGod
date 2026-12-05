"""A player's claim on a dungeon, so the computer's guild parties do not clear it before the player gets there.

The guilds' parties go into the open dungeons of the highest rank they can field (adventuring._choose_party), and a rank F dungeon is
usually cleared within a day of becoming known: faster than a new character can hear of it, walk to its mouth and go in. The smallest fair
rule: a player who hears of a dungeon they could take (the notice board, the rumour at the inn) or sets out for one holds it for
`dungeons.player_reserve_beats` (two days by default), and the guild parties leave it alone meanwhile. Everything else is as it was: the
guilds clear every other dungeon, a reservation runs out, it goes when the player goes in, and a player holds one dungeon at a time (a new
claim replaces the old one), so a player cannot shut the guilds out of the sim.

It lives in `world.settings["reservations"]`, {person id: {"dungeon", "until"}}, written only by a player's own choices (an instant action
and a trip, both logged, so a replay holds the same claim) and read by the guilds. A world with no player has no table, and nothing changes.
"""
from __future__ import annotations


def reserve(world, content, person, dungeon_id: str, extra: int = 0) -> None:
    """The person holds this dungeon for the reserve time (plus `extra` beats, a trip's length)."""
    beats = content.config["dungeons"].get("player_reserve_beats", 0)
    if beats > 0 and person.controlled_by:
        world.settings.setdefault("reservations", {})[person.id] = {"dungeon": dungeon_id, "until": world.cycle + extra + beats}


def release(world, person_id: str) -> None:
    table = world.settings.get("reservations")
    if table and table.pop(person_id, None) is not None and not table:
        world.settings.pop("reservations", None)


def held(world) -> set:
    """The dungeons a player is holding now: the claim has not run out and its holder is still in the world."""
    return {r["dungeon"] for pid, r in (world.settings.get("reservations") or {}).items() if r["until"] > world.cycle and pid in world.npcs}
