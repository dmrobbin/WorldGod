"""Controlled characters and the per-cycle input log (docs/PLAYABLE_PLAN.md, T1 and T2).

A controlled character is an NPC with a controlled_by player id. The CPU decision loop skips it, and every system that
reads world.npcs still sees it. Each cycle's player choices are kept on the world under their cycle and player id, and
replaying them through run_cycle reproduces the run.
"""
import random
from pathlib import Path

import pytest

from worldgod import inputlog
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, _npc_intents, run_cycle
from worldgod.invariants import check_invariants
from worldgod.money import total_coin
from worldgod.scenarios import SCENARIOS

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def a_villager(world):
    return next(n for n in world.npcs.values() if n.cls == "villager")


def test_a_controlled_character_takes_no_cpu_action(content):
    world = build_world(content, "controlled")
    villager = a_villager(world)
    villager.controlled_by = "player-1"
    intents = []
    for beat in range(content.config["time"]["clocks"]["action_every"]):  # everyone's own beat comes round once in a window
        world.cycle = beat
        intents += _npc_intents(world, content, random.Random(1))
    assert intents  # the others did choose
    assert all(intent.actor_id != villager.id for intent in intents)
    assert all(decision.npc_id != villager.id for decision in world.decisions)


def test_a_controlled_character_is_counted_by_the_ledgers(content):
    world = build_world(content, "ledger")
    coin_before = total_coin(world)
    problems_before = check_invariants(world)
    villager = a_villager(world)
    villager.controlled_by = "player-1"
    assert villager.id in world.npcs  # still a person in the world, so every ledger sees them
    assert total_coin(world) == coin_before
    assert check_invariants(world) == problems_before


def test_a_player_choice_is_logged_under_its_cycle_and_player(content):
    world = build_world(content, "log")
    world.cycle = 4
    mine = Intent(actor_id="a", kind="action", action_id="steal", target_id="b", source="player", player_id="player-1")
    theirs = Intent(actor_id="c", kind="action", action_id="steal", target_id="d", source="player", player_id="player-2")
    cpu = Intent(actor_id="e", kind="action", action_id="steal", target_id="f", source="npc")
    inputlog.record(world, 5, [mine, theirs, cpu])
    assert set(world.input_log[5]) == {"player-1", "player-2"}  # the CPU's choice is not a player's
    assert [i.actor_id for i in inputlog.intents_for(world, 5)] == ["a", "c"]
    assert inputlog.intents_for(world, 4) == []  # other cycles are untouched


def test_the_signature_changes_with_the_choices_and_is_stable(content):
    world = build_world(content, "signature")
    empty = inputlog.signature(world, 1)
    inputlog.record(world, 1, [Intent(actor_id="a", kind="action", action_id="steal", source="player", player_id="p")])
    filled = inputlog.signature(world, 1)
    assert filled != empty
    assert inputlog.signature(world, 1) == filled


def test_replay_puts_two_players_choices_back_in_live_order(content):
    world = build_world(content, "interleave")
    world.cycle = 2
    first = Intent(actor_id="a", kind="action", action_id="steal", source="player", player_id="player-2", timestamp=0.2)
    second = Intent(actor_id="b", kind="action", action_id="steal", source="player", player_id="player-1", timestamp=0.5)
    third = Intent(actor_id="c", kind="action", action_id="steal", source="player", player_id="player-2", timestamp=0.8)
    live = [first, second, third]  # the order the players' choices were made in, interleaved by timestamp
    inputlog.record(world, 3, live)
    replayed = inputlog.intents_for(world, 3)
    assert [(i.actor_id, i.timestamp) for i in replayed] == [("a", 0.2), ("b", 0.5), ("c", 0.8)]
    assert replayed == sorted(live, key=lambda i: (i.timestamp, i.actor_id))  # the order run_cycle applies them


def test_replaying_the_input_log_reproduces_the_run(content):
    scripted = SCENARIOS["blacksmith"]()
    first = build_world(content, "demo")
    for _ in range(6):
        run_cycle(first, content, scripted.get(first.cycle + 1, []))
    assert first.input_log  # the scripted choices were logged

    second = build_world(content, "demo")
    for cycle in range(1, 7):
        run_cycle(second, content, inputlog.intents_for(first, cycle))

    assert [e.text for e in second.events] == [e.text for e in first.events]
    for cycle in range(1, 7):
        assert inputlog.signature(second, cycle) == inputlog.signature(first, cycle)


def test_a_queued_action_for_a_person_who_fell_is_a_logged_failure(content):
    world = build_world(content, "fallen")
    villager = a_villager(world)
    queued = Intent(actor_id=villager.id, kind="action", action_id="steal", target_id=villager.region,
                    source="player", player_id="player-1", timestamp=0.4)
    del world.npcs[villager.id]  # the person fell at the start of the cycle, before their queued choice is applied
    run_cycle(world, content, [queued])  # must not raise
    failed = [e for e in world.events if e.kind == "failed" and e.actor == villager.id]
    assert failed and "fallen" in failed[-1].text


def test_a_queued_delivery_for_a_person_who_fell_is_a_logged_failure(content):
    world = build_world(content, "fallen-deliver")
    world.cycle = 1
    queued = Intent(actor_id="gone-player", kind="deliver", target_id=a_villager(world).id,
                    payload={"items": {"ore": 1}}, source="player", player_id="player-1", timestamp=0.3)
    run_cycle(world, content, [queued])  # must not raise
    failed = [e for e in world.events if e.kind == "failed" and e.actor == "gone-player"]
    assert failed and "fallen" in failed[-1].text


def test_a_queued_collection_for_a_person_who_fell_is_a_logged_failure(content):
    world = build_world(content, "fallen-collect")
    world.cycle = 1
    queued = Intent(actor_id="gone-player", kind="collect", commission_id="com-gone-1", source="player",
                    player_id="player-1", timestamp=0.3)
    run_cycle(world, content, [queued])  # must not raise, even though the commission does not exist
    failed = [e for e in world.events if e.kind == "failed" and e.actor == "gone-player"]
    assert failed and "fallen" in failed[-1].text
