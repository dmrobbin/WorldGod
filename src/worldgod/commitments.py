"""How often a CPU person decides what to do: commitments, and a stagger across the action window.

A CPU person used to re-score every option on every action tick (every 12 beats): about 0.6 ms each, 80% of the cost of an in-game day. Now:

  - STAGGER. Each person has a beat of their own inside the 12-beat window, a seeded offset (`offset`). They act on the beats that fall on it, not all
    on the one beat in twelve. The work of deciding is spread over every beat of the window instead of landing in one.
  - COMMITMENT. A choice commits the person to it for a time (`duration`): the action's own beats where config time.durations gives it some (hunt_wild,
    learn_class, pray, rest, work), else the default for its group (npc.commit.groups), else npc.commit.default. While committed, on each of their own
    beats they DO THE SAME ACTION AGAIN without scoring the options again (a "repeat": cycle._npc_intents). The action is applied exactly as often as
    before, so what repeats (the earnings of a trade, the levy a realm raises, the stock a smith lays in) accrues at the rate it had; only the
    re-scoring is saved. A repeat whose requirement no longer holds ends the commitment, and they decide afresh on their next beat.
  - A choice of nothing (nothing cleared the act threshold) is a short commitment too (npc.commit.idle), so a person with nothing to do is not
    re-scored on every beat of theirs.

A commitment ends when its time is up, or on an INTERRUPT. The list is short, and every entry is a call to `interrupt` at the place it happens:
  attacked     a blow of power or hit points lands on them (rules.py: a drained target)
  unpaid       the daily payroll left them unpaid (`daily_check`: they are in world.refusing)
  broke        at the daily check their purse is below npc.commit.broke_below (`daily_check`)
  hungry       the weekly food left them unfed (`weekly_check`: world.unfed)
  order        their faction's order changed at the weekly orders (factions.decide_orders)
  offer        a player asked them along, or handed them materials: a party joined or broke up (party.apply), a commission (cycle._deliver)
  class        their class changed (progression.change_class): the options are not the ones they chose from
  away         they went into a dungeon (instance.send), or were found away at their beat
The tick types that are not about one person (a faction's order, the daily payroll, the weekly food) reach them through the list above.

`STATS` counts decisions, repeats and interrupts (for measuring; never saved and never read by the simulation).
"""
from __future__ import annotations

import zlib
from collections import Counter

STATS: Counter = Counter()


def cfg(content) -> dict:
    return (content.config.get("npc") or {}).get("commit") or {}


def enabled(content) -> bool:
    return bool(cfg(content).get("enabled", False))


def offset(world, content, npc) -> int:
    """The beat of the action window this person acts on: a number 0 to action_every - 1, seeded by the world's seed and their id, so it is the
    same in every run and every replay, and the same for them whenever they are asked. With npc.commit.stagger off every offset is 0 (all act on
    one beat, as before)."""
    every = content.config["time"]["clocks"]["action_every"]
    if not cfg(content).get("stagger", True):
        return 0
    if npc.decide_offset < 0:
        npc.decide_offset = zlib.crc32(f"{world.seed}:{npc.id}:stagger".encode()) % every
    return npc.decide_offset % every


def acts_this_beat(world, content, npc, beat: int) -> bool:
    every = content.config["time"]["clocks"]["action_every"]
    return (beat - offset(world, content, npc)) % every == 0


def duration(content, action_id: str) -> int:
    """How many beats a choice of this action commits a person for. 0 means it does not commit (they decide afresh on their next beat)."""
    c = cfg(content)
    action = content.actions[action_id]
    if (action.get("time") or {}).get("kind") == "instant":
        return 0  # a transaction at a counter: done, not a stretch of time
    if any(key in (c.get("reactive_effects") or []) for key in (action.get("effects") or {})):
        return 0  # a fight, or a contest for a region: the situation moves, so it is scored again each time
    own = (action.get("time") or {}).get("beats")
    if own:
        return int(own)
    timed = (content.config["time"].get("durations") or {}).get(action_id)
    if timed:
        return int(timed)
    groups = c.get("groups") or {}
    return int(groups.get(action.get("group"), c.get("default", 0)))


def commit(world, content, npc, action_id, target_id, beat: int, far: int = 0) -> None:
    """Commit a person to what they just chose, for its duration. A choice that lasts no longer than the window commits to nothing: they
    will decide afresh on their next beat in any case. `action_id` None is the choice of nothing (idle).
    A far person (`far` > 0: the beats a far choice holds them for, lod.far_length; docs/CPUS_G10.md 4.3) who chooses an action that commits is held
    to it for that long at least (it is done again on each of their beats, as before, and the config's lumpable ones are done once for the stretch).
    A choice that does not commit (a counter, a fight, a contest: its situation moves) and a choice of nothing are as for everyone: they are scored
    again on their next beat, so a far region keeps its fights and its trade at the rate it had. An interrupt ends a commitment, and they are scored
    on their next beat."""
    every = content.config["time"]["clocks"]["action_every"]
    d = int(cfg(content).get("idle", 0)) if action_id is None else duration(content, action_id)
    if far and action_id is not None and d > every:
        npc.commit = {"action": action_id, "target": target_id, "until": beat + max(d, far)}
        return
    if d <= every:
        npc.commit = None
        return
    npc.commit = {"action": action_id or "", "target": target_id, "until": beat + d}


def active(npc, beat: int) -> bool:
    c = npc.commit
    return bool(c) and beat < c["until"]


def interrupt(npc, reason: str) -> None:
    """End a person's commitment now: they decide afresh on their next beat."""
    if getattr(npc, "commit", None):
        npc.commit = None
        STATS["interrupt:" + reason] += 1


def daily_check(world, content) -> None:
    """After the payroll: those it left unpaid, and those whose purse is nearly empty, stop what they were doing and decide afresh."""
    from .agents import coin_of
    floor = cfg(content).get("broke_below", 0.0)
    for npc in world.npcs.values():
        if not npc.commit:
            continue
        if npc.id in world.refusing:
            interrupt(npc, "unpaid")
        elif floor and coin_of(world, npc) < floor:
            interrupt(npc, "broke")


def weekly_check(world, content) -> None:
    """After the weekly food: those it left hungry stop and decide afresh (to find food or coin)."""
    for pid in world.unfed:
        npc = world.npcs.get(pid)
        if npc is not None:
            interrupt(npc, "hungry")
