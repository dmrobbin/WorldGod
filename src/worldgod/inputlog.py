"""The per-cycle input log (docs/PLAYABLE_PLAN.md, M1).

Every choice a player makes for a cycle is kept on the world, keyed by cycle number and then by player id. Replaying
the log through run_cycle reproduces the cycle exactly, and signature() gives a short fingerprint of one cycle's
choices. Several players' choices can sit side by side in the same cycle, because each one is kept under its own id.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import asdict


def record(world, cycle: int, intents) -> None:
    """Keep the player intents that go into a cycle, under the player who made them."""
    players = [intent for intent in intents if intent.source == "player"]
    if not players:
        return
    by_player = world.input_log.setdefault(cycle, {})
    for intent in players:
        by_player.setdefault(intent.player_id, []).append(asdict(intent))


def intents_in(log: dict, cycle: int) -> list:
    """The player intents a log holds for a cycle, ready to pass to run_cycle. They come back in the order run_cycle
    applies them, (timestamp, actor_id), so a replay matches the live run even when players' choices interleave."""
    from .cycle import Intent
    out = []
    for player_id in sorted(log.get(cycle, {})):
        out.extend(Intent(**entry) for entry in log[cycle][player_id])
    out.sort(key=lambda intent: (intent.timestamp, intent.actor_id))
    return out


def intents_for(world, cycle: int) -> list:
    """The player intents recorded on this world for a cycle (see intents_in)."""
    return intents_in(world.input_log, cycle)


# --- instant interactions (docs/TOWN_AND_TIME.md, T3a) ---------------------------------------------------------------------
# A counter transaction (commission, collect, buy, sell) resolves at once, while the world stands still between two beats. It is logged
# under the beat the world stands at: instant_log[b] means "applied after run_cycle(b) and before run_cycle(b + 1)" (b = 0: before the
# first beat). Within a beat they are ordered by seq, one counter for the whole world. A beat's own choices stay in input_log, so a beat's
# signature() does not change; replay() puts the two together.

MAX_INSTANTS_PER_BEAT = 200  # a guard against a runaway client filling the log: a player can do a great deal at a counter, not endlessly


def record_instant(world, intent) -> int:
    """Number an instant interaction and keep it. Returns its seq."""
    beat = world.cycle
    if len(world.instant_log.get(beat, [])) >= MAX_INSTANTS_PER_BEAT:
        raise ValueError("too much at once: let some time pass")
    world.instant_seq += 1
    world.instant_log.setdefault(beat, []).append({"seq": world.instant_seq, "player_id": intent.player_id, "intent": asdict(intent)})
    return world.instant_seq


def instants_in(log: dict, beat: int) -> list:
    """The (seq, intent) pairs logged for a beat, in the order they were made."""
    from .cycle import Intent
    return [(entry["seq"], Intent(**entry["intent"])) for entry in sorted(log.get(beat, []), key=lambda e: e["seq"])]


def signature_instant(world, beat: int) -> str:
    """A short fingerprint of the instant interactions made at a beat. An empty beat has a fixed signature."""
    text = json.dumps(world.instant_log.get(beat, []), sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def replay(world, content, input_log: dict, instant_log: dict, until: int, scripted=None) -> list:
    """Play a fresh world forward to beat `until` with the choices a recorded one was given: each beat's own intents through run_cycle,
    each beat's instants after it, in seq order. Anything else that happened to the original (a character created, a prompt answered
    outside the logs) the caller does the same way first. Returns the events, in order."""
    from .cycle import apply_instant, run_cycle
    scripted = scripted or {}
    events = []

    def instants_at(beat: int) -> None:
        for entry in sorted(instant_log.get(beat, []), key=lambda e: e["seq"]):
            from .cycle import Intent
            events.extend(apply_instant(world, content, Intent(**entry["intent"]), entry["seq"]))
            world.instant_log.setdefault(beat, []).append(copy.deepcopy(entry))  # the replayed world keeps the same log
            world.instant_seq = max(world.instant_seq, entry["seq"])

    instants_at(world.cycle)
    while world.cycle < until:
        beat = world.cycle + 1
        events.extend(run_cycle(world, content, scripted.get(beat, []) + intents_in(input_log, beat)))
        instants_at(world.cycle)
    return events


def signature(world, cycle: int) -> str:
    """A short fingerprint of the choices made in one cycle. An empty cycle has a fixed signature."""
    text = json.dumps(world.input_log.get(cycle, {}), sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
