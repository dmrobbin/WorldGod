"""T3a of docs/TOWN_AND_TIME.md: a counter transaction (commission, collect) happens at once, between beats, is logged with its place in the
order, and a replay of the logs reproduces the run exactly."""
import copy
from pathlib import Path

import pytest

from worldgod import agents, inputlog, locations, money, session
from worldgod.cycle import Intent, apply_instant

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
SEED = "instant-slice"


def _start(coin=300.0):
    """A fresh session, a character with coin standing in the smithy at nine in the morning. Returns (world, content, hero, smith)."""
    session.start(CONTENT_DIR, SEED, "none")
    session._state["characters"].clear()
    world, content = session.current()
    world.cycle = 90
    made = session.create_character("p1", {"name": "Tess", "classes": ["swordsman"]})
    hero = world.npcs[made["id"]]
    smith = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id)
                 if n.workplace and world.places[n.workplace].kind == "smithy" and not n.controlled_by and n.home)
    world.coin_minted += coin - hero.wealth
    hero.wealth = coin
    locations.put(world, hero, smith.home, smith.workplace)
    locations.settle(world, content)
    locations.put(world, hero, smith.home, smith.workplace)
    return world, content, hero, smith


def _piece(world, hero):
    return next(g for g in world.gear.values() if g.owner == hero.id and g.category == "martial_weapon")


def test_a_commission_is_done_at_once_and_no_beat_passes():
    world, content, hero, smith = _start()
    piece, beat = _piece(world, hero), world.cycle
    others = {n.id: (n.wealth, n.place, n.power) for n in world.npcs.values() if n.id not in (hero.id, smith.id)}
    total = money.total_coin(world)
    done = session.interact("p1", "commission_enhance", smith.id, {"piece": piece.id})
    assert world.cycle == beat and done["beat"] == beat and done["seq"] == 1
    assert piece.custody == smith.id  # the smith has it now
    assert any("commissioned" in row["text"] for row in done["events"]) and all(row["cycle"] == beat for row in done["events"])
    assert {n.id: (n.wealth, n.place, n.power) for n in world.npcs.values() if n.id not in (hero.id, smith.id)} == others  # no one else moved
    assert money.total_coin(world) == pytest.approx(total)
    assert [e["seq"] for e in world.instant_log[beat]] == [1] and world.instant_log[beat][0]["intent"]["action_id"] == "commission_enhance"
    assert world.input_log == {}  # a beat's own log is untouched


def test_what_is_not_a_counter_transaction_is_refused_with_the_reason():
    world, content, hero, smith = _start()
    with pytest.raises(ValueError, match="takes time"):
        session.interact("p1", "work", smith.id)  # a shift is timed
    with pytest.raises(ValueError, match="not on the menu"):
        session.interact("p1", "commission_enhance", "nobody")
    hero.wealth = 10.0
    with pytest.raises(ValueError, match="cannot afford"):
        session.interact("p1", "commission_enhance", smith.id)
    hero.wealth = 300.0
    hero.shift = {"employer": smith.id, "place": hero.place, "wage": 20, "until": world.cycle + 40, "fund": "crown"}
    with pytest.raises(ValueError, match="busy"):
        session.interact("p1", "commission_enhance", smith.id)
    assert world.instant_log == {} and world.instant_seq == 0  # a refusal leaves no trace


def test_a_runaway_client_is_stopped(monkeypatch):
    world, content, hero, smith = _start()
    monkeypatch.setattr(inputlog, "MAX_INSTANTS_PER_BEAT", 2)
    intent = Intent(actor_id=hero.id, kind="action", action_id="commission_enhance", target_id=smith.id, source="player", player_id="p1")
    inputlog.record_instant(world, intent)
    inputlog.record_instant(world, intent)
    with pytest.raises(ValueError, match="too much at once"):
        inputlog.record_instant(world, intent)
    assert [e["seq"] for e in world.instant_log[world.cycle]] == [1, 2]


def test_an_interaction_draws_from_its_own_stream_not_the_beats():
    """The same interaction number at the same beat gives the same result, and the beat's stream is never read."""
    results = []
    for _ in range(2):
        world, content, hero, smith = _start()
        intent = Intent(actor_id=hero.id, kind="action", action_id="commission_enhance", target_id=smith.id, source="player", player_id="p1",
                        payload={"choices": {"piece": _piece(world, hero).id}})
        results.append([(e.kind, e.text) for e in apply_instant(world, content, intent, 7)])
    assert results[0] == results[1] and results[0]


def _run_the_errand():
    """Commission at nine, a shift queued between, collect when it is ready. Returns what a replay must reproduce."""
    world, content, hero, smith = _start()
    piece = _piece(world, hero)
    session.interact("p1", "commission_enhance", smith.id, {"piece": piece.id})
    session.queue_action("p1", "work", smith.id)
    session.advance(1)  # beat 91: the shift begins, and is logged in the beat's own log
    assert hero.shift is not None
    for _ in range(150):
        if piece.ready:
            break
        session.advance(1)
    assert piece.ready, "the smith should have finished the piece"
    while hero.shift:
        session.advance(1)
    session.interact("p1", "collect_gear", piece.id)
    assert piece.custody is None and piece.enhancement >= 0
    return world, content, hero, piece


def _state_of(world, hero, piece):
    return {"events": [(e.cycle, e.kind, e.text) for e in world.events], "wealth": round(hero.wealth, 6),
            "piece": (piece.enhancement, piece.custody, piece.ready, piece.owner), "coin": round(money.total_coin(world), 6),
            "minted": round(world.coin_minted, 6), "cycle": world.cycle, "inventory": sorted(hero.inventory.items())}


def test_a_replay_of_the_logs_reproduces_the_run_exactly():
    world, content, hero, piece = _run_the_errand()
    first = _state_of(world, hero, piece)
    input_log, instant_log = copy.deepcopy(world.input_log), copy.deepcopy(world.instant_log)
    assert len(instant_log[90]) == 1 and 91 in input_log and sum(len(v) for v in instant_log.values()) == 2  # commission at 90, collect later
    assert min(instant_log) == 90 and max(instant_log) > 91

    world2, content2, hero2, smith2 = _start()  # the same start, nothing played
    piece2 = _piece(world2, hero2)
    inputlog.replay(world2, content2, input_log, instant_log, until=first["cycle"])
    assert _state_of(world2, hero2, piece2) == first
    assert world2.instant_log == instant_log and world2.instant_seq == world.instant_seq  # and the log it leaves is the same one


def test_the_order_inside_a_beat_is_kept_by_seq():
    world, content, hero, smith = _start()
    first = Intent(actor_id=hero.id, kind="action", action_id="commission_enhance", target_id=smith.id, source="player", player_id="p1")
    second = Intent(actor_id=hero.id, kind="action", action_id="collect_gear", target_id="x", source="player", player_id="p1")
    inputlog.record_instant(world, first)
    inputlog.record_instant(world, second)
    assert [(seq, i.action_id) for seq, i in inputlog.instants_in(world.instant_log, world.cycle)] == [(1, "commission_enhance"), (2, "collect_gear")]
    assert inputlog.signature_instant(world, world.cycle) != inputlog.signature_instant(world, world.cycle + 1)
    assert inputlog.signature_instant(world, 5) == inputlog.signature_instant(world, 6)  # an empty beat has a fixed signature


@pytest.mark.parametrize("beat", [90, 93, 101, 118, 170])
def test_the_ready_time_on_the_label_is_the_beat_the_piece_is_really_ready(beat):
    """From mid-morning (the smith's next 12-beat tick, so 30 to 41 beats) and from late in the day (the smithy shuts: next morning)."""
    world, content, hero, smith = _start()
    world.cycle = beat
    locations.settle(world, content)
    locations.put(world, hero, smith.home, smith.workplace)
    piece = _piece(world, hero)
    cost = agents_entry(world, content, hero, smith)["cost"]
    assert cost["paid"] == "on_ready" and "paid when it's ready" in cost["label"] and cost["ready_in_beats"]
    session.interact("p1", "commission_enhance", smith.id, {"piece": piece.id})
    handed_in = world.cycle
    for _ in range(400):
        if piece.ready:
            break
        session.advance(1)
    assert piece.ready and world.cycle - handed_in == cost["ready_in_beats"]
    from worldgod import costs
    assert cost["label"].endswith(f"ready in about {costs.duration_label(world.cycle - handed_in, content)}")


def agents_entry(world, content, hero, smith):
    return next(e for e in agents.player_menu(world, content, hero) if e["action"] == "commission_enhance" and e["target"] == smith.id)


def test_a_piece_ahead_in_the_smiths_queue_pushes_the_estimate_back_a_tick():
    world, content, hero, smith = _start()
    mine = _piece(world, hero)
    alone = agents_entry(world, content, hero, smith)["cost"]["ready_in_beats"]
    other = next(g for g in world.gear.values() if g.owner != hero.id and g.id < mine.id) if any(
        g.owner != hero.id and g.id < mine.id for g in world.gear.values()) else None
    assert other is not None
    other.custody, other.commissioned, other.ready = smith.id, world.cycle, False  # a piece handed in at the same time, first in line
    assert agents_entry(world, content, hero, smith)["cost"]["ready_in_beats"] == alone + content.config["time"]["clocks"]["action_every"]
