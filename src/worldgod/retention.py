"""Keeping the world's logs from growing without limit.

Every beat adds to several logs: the coin ledger (every coin movement), the event log, each choice's record, the
per-beat snapshots, the balance and experience logs. The simulation itself only reads the recent parts of these, so
after each beat the session trims them to a window:

  - ledger: the last `ledger_beats` beats (one day by default). The reports' charts use the same window.
  - events: the last `events_beats` beats in full, and up to `major_events` major events from before that.
  - decisions: each person's last few chosen decisions, the window the goddess check reads (the same rule as a save).
  - snapshots, balance_log, xp_log, relation_log: the last `series_points` entries each.

Nothing here ever touches world.dead or world.graves. A player's dead character is kept for ever, so that a resurrection can
restore it later (docs/LOCATION_MODEL.md, 6.9). tests/test_graves.py pins that.

Trimming never changes what the simulation does next: it only drops entries nothing will read again. The coin
conservation check reads the coin balances, not this log, so it is unaffected.
"""
from __future__ import annotations

from .model import World

DEFAULTS = {
    "ledger_beats": 240,
    "events_beats": 240,
    "major_events": 5000,
    "series_points": 2000,
}


def trim(world: World, policy: dict | None = None) -> dict:
    """Trim the world's logs in place. Returns how many entries were dropped from each."""
    from .session import MAJOR_KINDS  # imported here: the session imports this module
    cfg = {**DEFAULTS, **(policy or {})}
    beat = world.cycle
    dropped: dict[str, int] = {}

    before = len(world.ledger)
    cutoff = beat - cfg["ledger_beats"]
    world.ledger[:] = [e for e in world.ledger if e.cycle > cutoff]
    world.ledger_index = {(e.cycle, e.metric, e.subject, e.source): e for e in world.ledger}
    dropped["ledger"] = before - len(world.ledger)

    before = len(world.events)
    recent_from = beat - cfg["events_beats"]
    older = [e for e in world.events if e.cycle <= recent_from]
    older_major = [e for e in older if e.kind in MAJOR_KINDS][-cfg["major_events"]:]
    recent = [e for e in world.events if e.cycle > recent_from]
    world.events[:] = older_major + recent
    dropped["events"] = before - len(world.events)

    before = len(world.decisions)
    window = world.settings["goddesses"]["cooperation_window"]
    kept: dict[str, list] = {}
    for d in reversed(world.decisions):
        if d.chosen is not None and len(kept.setdefault(d.npc_id, [])) < window:
            kept[d.npc_id].append(d)
    world.decisions[:] = sorted((d for ds in kept.values() for d in ds), key=lambda d: (d.cycle, d.npc_id))
    dropped["decisions"] = before - len(world.decisions)

    for name in ("snapshots", "balance_log", "xp_log", "relation_log"):
        series = getattr(world, name)
        before = len(series)
        if before > cfg["series_points"]:
            del series[: before - cfg["series_points"]]
        dropped[name] = before - len(series)
    return dropped
