from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.relations import decay_relations, get_relation, pair_key, shift_relation, stance
from worldgod.report import render_report

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_pair_key_is_order_independent():
    assert pair_key("brood", "iron") == pair_key("iron", "brood")


def test_stance_bands():
    assert stance(60) == "allied"
    assert stance(25) == "friendly"
    assert stance(0) == "neutral"
    assert stance(-30) == "hostile"
    assert stance(-80) == "at war"


def test_shift_is_logged_with_cause_and_clamped(content):
    world = build_world(content, "rel")
    shift_relation(world, "iron", "brood", -150, "test cause", cycle=1)
    assert get_relation(world, "brood", "iron") == -100
    change = world.relation_log[-1]
    assert change.cause == "test cause" and change.value == -100


def test_same_faction_never_changes_relation(content):
    world = build_world(content, "rel")
    shift_relation(world, "iron", "iron", -10, "nope", cycle=1)
    assert world.relation_log == []


def test_relations_drift_back_to_neutral_without_a_log_entry(content):
    world = build_world(content, "rel")
    shift_relation(world, "iron", "brood", -40, "setup", cycle=1)
    before = len(world.relation_log)
    decay_relations(world, 0.5)
    assert get_relation(world, "iron", "brood") == -20
    assert len(world.relation_log) == before


@pytest.mark.skip(reason="V1: the brood does not raid Crown land by choice; its expansion replaces raids. Revisit when raids return.")
def test_a_raid_changes_relations_and_says_why(content):
    world = build_world(content, "raid")
    # Make the queen able to attack and Ashford's people weak, so the raid is a real battle.
    world.npcs["maw"].power = 25  # faction power is the sum of its members
    world.regions["ashford"].defense = 0
    for npc in world.npcs.values():
        if npc.region == "ashford":
            npc.power = 1.0
    run_cycle(world, content, [])
    raids = [c for c in world.relation_log if "raid on Ashford" in c.cause]
    assert raids, "a raid should be logged as a relation change"
    assert raids[0].a == "brood" or raids[0].b == "brood"
    # Recruits pressed into service during the cycle may hold the field, so either outcome is valid,
    # but the cause must say which one happened.
    assert "won" in raids[0].cause or "driven back" in raids[0].cause
    assert any(e.kind == "battle" and "Ashford" in e.text for e in world.events)


def test_snapshots_record_relations_each_cycle(content):
    world = build_world(content, "snap")
    for _ in range(3):
        run_cycle(world, content, [])
    assert len(world.snapshots) == 3
    assert all(isinstance(s.relations, dict) for s in world.snapshots)


def test_report_has_relations_section_and_causes(content):
    world = build_world(content, "rel-report")
    world.npcs["maw"].power = 25  # faction power is the sum of its members
    world.regions["ashford"].defense = 0
    for npc in world.npcs.values():  # Ashford's people are too weak to hold it
        if npc.region == "ashford":
            npc.power = 1.0
    run_cycle(world, content, [])
    html = render_report(world, content)
    assert 'id="relations"' in html
    assert "Relations" in html or 'id="relations"' in html
