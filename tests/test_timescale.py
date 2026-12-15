"""The timescale (docs/TIMESCALE_PLAN.md): each stage runs only when its clock is due, player choices apply on every beat,
and a player's character is shielded from levies and famine."""
import random
from pathlib import Path

import pytest

from worldgod import economy, money
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.model import NPC
from worldgod.schedule import Due, due_clocks, shielded

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def small_clocks(content):
    """Tiny periods, so a test can run every clock in a few beats: action every 2, slow every 4, strategic every 8."""
    content.config["time"]["clocks"] = dict(content.config["time"]["clocks"], action_every=2, slow_every=4,
                                            strategic_every=8)


def test_each_clock_is_due_on_its_own_beats(content):
    world = build_world(content, "clocks")
    clocks = content.config["time"]["clocks"]
    world.cycle = 1
    assert due_clocks(world, content) == Due(action=False, slow=False, strategic=False)
    world.cycle = clocks["action_every"]
    assert due_clocks(world, content).action is True
    world.cycle = clocks["slow_every"]
    assert due_clocks(world, content).slow is True
    world.cycle = clocks["strategic_every"]
    assert due_clocks(world, content).strategic is True


def test_people_decide_only_on_their_own_beat_of_the_action_window(content):
    # Everyone's decision beat is offset by a seeded per-person value (commitments.py): each person is scored on their own beat of the action
    # window, once per window, and no one is scored on a beat that is not theirs.
    from worldgod import commitments
    small_clocks(content)
    world = build_world(content, "decide")
    window = content.config["time"]["clocks"]["action_every"]
    run_cycle(world, content, [])  # beat 1
    run_cycle(world, content, [])  # beat 2: the window is complete
    assert world.decisions
    seen = [d.npc_id for d in world.decisions]
    assert len(seen) == len(set(seen)), "no one is scored twice in one window"
    for d in world.decisions:
        assert (d.cycle - commitments.offset(world, content, world.npcs[d.npc_id])) % window == 0
    assert {d.cycle for d in world.decisions} == {1, 2}, "the offsets spread the deciding over both beats of the window"


def test_a_snapshot_is_taken_every_beat(content):
    small_clocks(content)
    world = build_world(content, "snapshots")
    for _ in range(3):
        run_cycle(world, content, [])
    assert len(world.snapshots) == 3  # the live view needs the full series, so the snapshot is not on a clock


def test_a_levy_is_collected_only_on_the_slow_tick(content, monkeypatch):
    from worldgod import money, rules
    small_clocks(content)
    world = build_world(content, "levy-slow")
    collected_on_beats = []
    real = money.collect_levies

    def recording(w):
        collected_on_beats.append(w.cycle)
        return real(w)

    monkeypatch.setattr(money, "collect_levies", recording)
    payer = next(n for n in world.npcs.values() if n.cls == "villager" and not n.protected)
    payer.wealth = 1_000_000.0
    world.cycle = 0
    action = {"label": "levy the region", "effects": {"levy": 5.0}}
    rules.apply_effects(action, payer, None, world, random.Random(0))  # the action sets the levy up
    mine = [d for d in world.levies_due if d["reason"] == f"{payer.name}: levy the region"]
    assert mine, "the action should have set a levy up"
    for _ in range(3):  # beats 1 to 3: not the slow tick
        run_cycle(world, content, [])
    assert collected_on_beats == []  # nothing is collected on those beats
    assert [d for d in world.levies_due if d["reason"] == f"{payer.name}: levy the region"]  # and the levy is still waiting
    run_cycle(world, content, [])  # beat 4: the slow tick
    assert collected_on_beats == [4]
    assert not [d for d in world.levies_due if d["reason"] == f"{payer.name}: levy the region"]


def test_a_player_choice_applies_on_a_beat_that_is_not_an_action_tick(content):
    small_clocks(content)
    world = build_world(content, "beat-choice")
    world.cycle = 0
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = "player-1"
    person.pending_picks = [{"id": "spell:0:1", "kind": "spell", "label": "Choose a spell",
                             "options": [{"id": "mage_ward", "label": "Mage Ward"}]}]
    person.level = 30
    person.known_spells = []
    intent_pick = {"id": "spell:0:1", "choice": "mage_ward"}
    from worldgod.cycle import Intent
    intent = Intent(actor_id=person.id, kind="pick", source="player", player_id="player-1",
                    payload={"choices": {"pick": intent_pick}})
    run_cycle(world, content, [intent])  # beat 1 is not an action tick, and the choice still lands
    assert "mage_ward" in person.known_spells


def test_a_controlled_character_keeps_their_coin_through_a_levy(content):
    world = build_world(content, "levy")
    player_person = next(n for n in world.npcs.values() if n.cls == "villager")
    player_person.controlled_by = "player-1"
    cpu_person = next(n for n in world.npcs.values() if n.cls == "villager" and n is not player_person)
    cpu_person.region = player_person.region
    assert shielded(player_person) and not shielded(cpu_person)
    before_player = money._balance(world, money.person_account(world, player_person))
    before_cpu = money._balance(world, money.person_account(world, cpu_person))
    money.levy(world, player_person.region, 5.0, money.person_account(world, cpu_person), "a test levy")
    assert money._balance(world, money.person_account(world, player_person)) == pytest.approx(before_player)
    assert money._balance(world, money.person_account(world, cpu_person)) >= before_cpu


def test_a_controlled_character_keeps_their_power_through_a_famine(content):
    world = build_world(content, "famine")
    player_person = next(n for n in world.npcs.values() if n.cls == "villager")
    player_person.controlled_by = "player-1"
    player_person.protected = False
    cpu_person = next(n for n in world.npcs.values() if n.cls == "villager" and n is not player_person)
    cpu_person.region = player_person.region
    cpu_person.protected = False
    world.unfed = {player_person.id, cpu_person.id}
    for person in world.npcs.values():
        if person.region == player_person.region and person.id not in world.unfed:
            world.unfed.add(person.id)  # every person in the region is hungry, so the famine takes hold
    before_player, before_cpu = player_person.power, cpu_person.power
    economy._famine(world, content, 1)
    assert player_person.power == pytest.approx(before_player)
    assert cpu_person.power < before_cpu
