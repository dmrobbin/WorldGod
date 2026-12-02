"""The per-cycle input log (docs/PLAYABLE_PLAN.md, M1).

Every choice a player makes for a cycle is kept on the world, keyed by cycle number and then by player id. Replaying
the log through run_cycle reproduces the cycle exactly, and signature() gives a short fingerprint of one cycle's
choices. Several players' choices can sit side by side in the same cycle, because each one is kept under its own id.
"""
from __future__ import annotations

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


def intents_for(world, cycle: int) -> list:
    """The player intents recorded for a cycle, ready to pass to run_cycle again. They come back in the order run_cycle
    applies them, (timestamp, actor_id), so a replay matches the live run even when players' choices interleave."""
    from .cycle import Intent
    out = []
    for player_id in sorted(world.input_log.get(cycle, {})):
        out.extend(Intent(**entry) for entry in world.input_log[cycle][player_id])
    out.sort(key=lambda intent: (intent.timestamp, intent.actor_id))
    return out


def signature(world, cycle: int) -> str:
    """A short fingerprint of the choices made in one cycle. An empty cycle has a fixed signature."""
    text = json.dumps(world.input_log.get(cycle, {}), sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
