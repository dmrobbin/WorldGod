"""Regression check: the demo seed must produce the same age on PyPy 3.12 as it did when the digest was recorded.

Named long_run so tests/conftest.py skips it unless RUN_SLOW=1 is set:  RUN_SLOW=1 python -m pytest -q tests/test_determinism_pypy.py
"""
import hashlib
import json
from pathlib import Path

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.scenarios import SCENARIOS

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
SEED = "demo"
CYCLES = 30
SCENARIO = "blacksmith"
EXPECTED_PYPY_312 = "1dde70faf71cfeb0"  # no stat gates (2026-12-11): people are given every skill their class and level allow, so the 30-beat age moved once (was 97accb748e413b08; CPython and PyPy agree). Before that, G4 (a67836ae03222574 -> 97accb748e413b08): the world has masters at every town's trainers' hall and an enchanter at each workshop


def digest_of_age() -> str:
    """Same method as ab.py: each event's text as it happens, then a summary of the live world."""
    content = load_content(CONTENT_DIR)
    world = build_world(content, SEED)
    scripted = SCENARIOS[SCENARIO]()
    h = hashlib.sha256()
    for _ in range(CYCLES):
        for event in run_cycle(world, content, scripted.get(world.cycle + 1, [])):
            h.update(f"{event.cycle}|{event.kind}|{event.text}".encode())
    state = {"npcs": sorted((n.id, round(n.power, 9), n.faction or "", n.region, round(n.xp, 6))
                            for n in world.npcs.values()),
             "factions": sorted((f.id, round(f.treasury, 9)) for f in world.factions.values()),
             "score": round(world.pressure.score, 9)}
    h.update(json.dumps(state, sort_keys=True).encode())
    return h.hexdigest()[:16]


def test_long_run_demo_seed_digest_matches_pypy_312():
    assert digest_of_age() == EXPECTED_PYPY_312
