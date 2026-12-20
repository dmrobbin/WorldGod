"""The G12 instruments (tests/balance/g12_baseline.py, docs/MONSTERS_G12.md T0): the three kits, the stage table, the brood measures and the XP report run, are
stable for a fixed seed, and say what the plan's section 2 says they do. Short: two fights a cell and a few beats, so this is a smoke test, not a balance run."""
import importlib.util
import io
from pathlib import Path

import pytest

from worldgod.content import load_content

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def g12():
    import sys
    sys.path.insert(0, str(ROOT / "tests" / "balance"))
    spec = importlib.util.spec_from_file_location("g12_baseline", ROOT / "tests" / "balance" / "g12_baseline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def content():
    return load_content(ROOT / "content")


def test_the_three_kits_are_graded_and_a_robe_wearer_takes_no_plate(g12, content):
    starter, shop, end = (g12.kit_for(content, "swordsman", k) for k in g12.KITS)
    assert {e["grade"] for e in starter} == {"E"}
    assert {e["grade"] for e in shop} == {"C"} and {e["grade"] for e in end} == {"A"}
    assert len(shop) == len(starter) + 4 and {e["material"] for e in end if e["category"] in g12.EXTRA_PIECES} == {"mythril"}
    robe = g12.kit_for(content, "conjurer", "shop")
    assert all(e["category"] not in g12.EXTRA_PIECES for e in robe)


def test_a_better_kit_is_a_stronger_fighter(g12, content):
    world = g12.build_world(content, "g12-test")
    armour = {}
    for kit in g12.KITS:
        _, c = g12.fighter(world, content, "swordsman", 30, kit=g12.kit_for(content, "swordsman", kit))
        armour[kit] = c.armour
        world.npcs.pop("snap-swordsman-30", None)
    assert armour["starter"] < armour["shop"] < armour["end"]


def test_a_stage_foe_is_built_at_its_stage_and_the_fights_are_repeatable(g12, content):
    monster, foe = g12.stage_foe(content, "marrow_brood", 5)  # the queen's guard
    assert monster.level == 50 and foe.max_hp > 100
    pty = g12.party(content, 30, "shop")
    foes = [foe] * 3
    assert g12.fights(content, pty, foes, 4) == g12.fights(content, pty, foes, 4)


def test_the_stage_table_prints_a_row_per_stage(g12, content):
    out = io.StringIO()
    g12.LEVELS, levels = (10,), g12.LEVELS
    try:
        g12.stages(content, ["zombie"], 2, out)
    finally:
        g12.LEVELS = levels
    rows = [r for r in out.getvalue().splitlines() if r.startswith("zombie/")]
    assert len(rows) == len(content.monsters["zombie"]["stages"])


def test_the_xp_report_names_the_plans_figures(g12, content):
    out = io.StringIO()
    g12.xp(content, out)
    text = out.getvalue()
    assert "264.9" in text and "51100" in text and "'A': 370.4" in text


def test_the_brood_measures_run_for_a_day(g12, content, monkeypatch):
    import worldgod.schedule as schedule
    monkeypatch.setattr(schedule, "day_beats", lambda c: 12)
    res = g12.brood(content, "demo", 1, 2, None)
    assert res["day0"]["members"] == 5 and res["battles"] == 0 and set(res["fights"]) == {10, 20, 30, 40, 50}
    assert res["samples"][1]["members"] >= 5
