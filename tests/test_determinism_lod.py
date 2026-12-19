"""G10, step T15: a world run with the level of detail on (far people, lumps) gives the same events and the same state on CPython and on PyPy.

Named long_run so tests/conftest.py skips it unless RUN_SLOW=1 is set:  RUN_SLOW=1 python -m pytest -q tests/test_determinism_lod.py
The demo seed for one in-game day (240 beats) with the level of detail centred on lowmere and nothing near but that region, so most of the
world is far and lumps are in play. One pin serves both interpreters.
"""
import copy
import hashlib
import json
from pathlib import Path

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
EXPECTED = "492441052813e859"  # 2026-12-18 (G10 T15): first pin, the same on CPython 3.13 and PyPy 3.12. (Before the pin was taken a far person whose action moved their region was left standing in the old one: dee26ccda9440420.)


def digest_of_lod_day() -> str:
    c = copy.deepcopy(load_content(CONTENT_DIR))
    c.config["lod"] = {**c.config["lod"], "focus": "regions", "focus_regions": ["lowmere"], "near_steps": 0}
    world = build_world(c, "demo")
    h = hashlib.sha256()
    for _ in range(240):
        for event in run_cycle(world, c, []):
            h.update(f"{event.cycle}|{event.kind}|{event.text}".encode())
    state = {"npcs": sorted((n.id, round(n.power, 6), n.faction or "", n.region, round(n.xp, 4), round(n.wealth, 4)) for n in world.npcs.values()),
             "factions": sorted((f.id, round(f.treasury, 6)) for f in world.factions.values()), "lod": world.lod}
    h.update(json.dumps(state, sort_keys=True).encode())
    return h.hexdigest()[:16]


def test_long_run_lod_day_digest_matches_on_both_interpreters():
    assert digest_of_lod_day() == EXPECTED
