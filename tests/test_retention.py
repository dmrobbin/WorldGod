"""The logs are kept to a window, so a long run doesn't grow without limit."""
from pathlib import Path

from worldgod import retention
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.scenarios import blacksmith_commission

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def test_the_ledger_and_the_event_log_keep_only_their_window():
    content = load_content(CONTENT_DIR)
    world = build_world(content, "retention")
    scripted = blacksmith_commission()
    for _ in range(6):
        run_cycle(world, content, scripted.get(world.cycle + 1, []))
    retention.trim(world, {"ledger_beats": 2, "events_beats": 2, "major_events": 10})
    assert all(e.cycle > world.cycle - 2 for e in world.ledger)  # nothing older than the window is kept
    old = [e for e in world.events if e.cycle <= world.cycle - 2]
    assert len(old) <= 10  # only the major events from before the window are kept


def test_the_goddess_window_of_decisions_survives_a_trim():
    content = load_content(CONTENT_DIR)
    world = build_world(content, "retention-decisions")
    scripted = blacksmith_commission()
    for _ in range(12):
        run_cycle(world, content, scripted.get(world.cycle + 1, []))
    window = world.settings["goddesses"]["cooperation_window"]
    before = [d for d in world.decisions if d.chosen is not None]
    retention.trim(world)
    per_npc = {}
    for d in world.decisions:
        per_npc[d.npc_id] = per_npc.get(d.npc_id, 0) + 1
    assert all(count <= window for count in per_npc.values())
    assert len(world.decisions) <= len(before)
