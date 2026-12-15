"""Test helper: run every clock on every beat, so a test that counts cycles still sees each system once per cycle.

The timescale (docs/TIMESCALE_PLAN.md) puts systems on slower clocks. A test that only needs the effect of a stage, not
its real pace, calls one_stage_per_beat before it builds the world.
"""


def one_stage_per_beat(content) -> None:
    clocks = content.config["time"]["clocks"]
    clocks["action_every"] = 1
    clocks["slow_every"] = 1
    clocks["strategic_every"] = 1
    clocks["weekly_every"] = 1
    ((content.config.get("npc") or {}).get("commit") or {})["enabled"] = False  # and everyone chooses afresh every beat: no commitments (commitments.py)
