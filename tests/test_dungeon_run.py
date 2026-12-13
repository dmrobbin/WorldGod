"""A scripted dungeon run (docs/PLAYABLE_PLAN.md, M5): a blademaster party enters a rank F dungeon known to the capital. The entry
is one beat ("goes into ..."); the party is away while the world runs on (instance.py, G9), and the beat its time is up an event says
how the run ended ("comes out of ...: cleared."). The dungeon is made by the test, so the run does not wait on the dungeon god's
spawn rate. Long, so it runs with RUN_SLOW=1 only."""
from pathlib import Path

import pytest

from worldgod import dungeon_ops
from worldgod.content import build_world, load_content
from worldgod.creation import make_into
from worldgod.cycle import Intent, run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
OUTCOMES = ("cleared", "wiped", "fled", "refused", "closed")


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_long_run_a_blademaster_party_enters_a_dungeon_and_reaches_an_outcome(content):
    content.config["dungeons"]["build_interval"] = 10 ** 6  # the dungeon god makes nothing here; the test makes its own
    world = build_world(content, "dungeon-run")
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 20}, "pc-ren", "capital",
                        player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 20}, "npc-sol", "capital")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "dungeon-run", created=0)
    dungeon.rank = "F"  # a party of rank F may enter it
    dungeon.known = ["capital"]  # the rumour has reached the capital

    intent = Intent(actor_id=hero.id, kind="enter", source="player", player_id="player-1", timestamp=0.5,
                    payload={"dungeon": dungeon.id, "companions": [mate.id], "choices": {}})
    events = run_cycle(world, content, [intent])
    entered = [e for e in events if e.actor == hero.id and e.kind in ("dungeon", "failed")]
    assert entered, "the entry left no event in the last cycle"
    assert entered[-1].kind == "dungeon", f"the entry was refused: {entered[-1].text}"
    assert "goes into" in entered[-1].text and not any(f": {outcome}." in entered[-1].text for outcome in OUTCOMES), "the entry is not the outcome"
    out = None
    for _ in range(400):   # the party is away for the run's time (3 beats a room, 6 at least); the world keeps running
        out = next((e for e in run_cycle(world, content, []) if e.actor == hero.id and e.kind == "dungeon" and "comes out of" in e.text), None)
        if out is not None:
            break
    assert out is not None, "the party never came out"
    assert any(f": {outcome}." in out.text for outcome in OUTCOMES), f"no outcome in: {out.text}"
