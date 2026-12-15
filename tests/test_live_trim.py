"""The daily trim of adventure play (session._daily_trim): it keeps a long session's logs from growing without bound and must change nothing
the simulation or the player can see. The proof is a comparison: the same character waits through three in-game days with the trim and
without it, and every beat's events, the people's numbers, the recent ledger and what the character is told as news come out identical."""
import copy
import json

import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import lore, session
from worldgod.model import Event

DAYS = 3


def _play(monkeypatch, trim: bool):
    monkeypatch.setattr(session, "LIVE_TRIM", trim)
    world, content, hero = _fresh()
    session.set_mode("adventure")
    day = content.config["time"]["clocks"]["slow_every"]
    target = DAYS * day + 30
    far = next(r.name for r in world.regions.values() if r.name != world.regions[hero.region].name)
    injected = False
    while world.cycle < target:
        before = world.cycle
        done = session.skip(PLAYER, until={"beats": 60})
        assert world.cycle > before, f"the skip made no progress: {done['stopped_because']}"
        if not injected and world.cycle >= 60:   # a minor-kind event that only the news reads, days later
            world.events.append(Event(cycle=world.cycle, kind="wild", text=f"A feral slime appears near {far}.", actor=None))
            injected = True
    return world, content, hero, far


def _digest(world, content, hero):
    history = [(r["cycle"], [(e["kind"], e["text"], e["actor"]) for e in r["events"]]) for r in session._state["history"]]
    people = sorted((n.id, round(n.power, 6), n.level, round(n.wealth, 6), n.region, n.place, n.faction) for n in world.npcs.values())
    recent = world.cycle - content.config["time"]["clocks"]["slow_every"]
    ledger = sorted((e.cycle, e.metric, e.subject, e.source, round(e.delta, 6)) for e in world.ledger if e.cycle > recent)
    told = lore.news(world, content, copy.deepcopy(hero), 200)
    return json.dumps({"history": history, "people": people, "ledger": ledger, "news": told, "cycle": world.cycle, "minted": round(world.coin_minted, 6),
                       "pressure": round(world.pressure.score, 6), "treasuries": sorted((f.id, round(f.treasury, 6)) for f in world.factions.values())}, default=str)


def test_three_days_with_the_trim_are_identical_to_three_days_without(monkeypatch):
    plain_world, content, plain_hero, far = _play(monkeypatch, trim=False)
    plain = _digest(plain_world, content, plain_hero)
    plain_sizes = (len(plain_world.events), len(plain_world.decisions), len(plain_world.ledger))
    session._state["characters"].clear()
    world, content, hero, _ = _play(monkeypatch, trim=True)
    trimmed = _digest(world, content, hero)
    sizes = (len(world.events), len(world.decisions), len(world.ledger))
    session._state["characters"].clear()
    assert trimmed == plain
    assert f"A feral slime has been seen near {far}." in json.loads(plain)["news"]       # the minor event the default 240-beat window would have lost
    assert sizes[0] == plain_sizes[0]                                                       # all three days of events are inside the news window: kept
    # The decisions keep each person's last few chosen ones (a count, not a time), and with commitments there are about 6x fewer decisions, so the
    # window holds more of them than it did: they are trimmed, but not to under half.
    assert sizes[1] < plain_sizes[1] and sizes[2] < plain_sizes[2] / 2, (sizes, plain_sizes)   # the decisions and the ledger were trimmed


def test_the_trim_runs_only_in_adventure_play_at_the_day_boundary(monkeypatch):
    world, content, hero = _fresh()
    calls = []
    from worldgod import retention
    monkeypatch.setattr(retention, "trim", lambda w, policy=None: calls.append((w.cycle, policy)))
    day = content.config["time"]["clocks"]["slow_every"]
    world.cycle = day
    session.set_mode("world")
    session._daily_trim(world, content)
    assert calls == []                                                                     # World mode keeps its logs for the designer
    session.set_mode("adventure")
    world.cycle = day + 1
    session._daily_trim(world, content)
    assert calls == []                                                                     # not at a boundary
    world.cycle = 2 * day
    session._daily_trim(world, content)
    window = content.config["knowledge"]["news"]["window_days"] * day + 1
    assert calls == [(2 * day, {"events_beats": window})]                                  # the events are kept as long as the news reads them
    session._state["characters"].clear()
