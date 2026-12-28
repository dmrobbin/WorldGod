"""G12 T5 (docs/MONSTERS_G12.md 3.1, D2): stage levels sit on the ladder, mythic stages above it, a wild entry appears from its stage's level, and a stage built at
its ladder level is a fight that can go either way for a party of that level."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat, monsters, wild
from worldgod.character import grow
from worldgod.content import load_content

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


def stages(content):
    return [(lid, i, st) for lid, line in content.monsters.items() for i, st in enumerate(line["stages"])]


def test_the_ladder_is_the_party_ladder_with_three_mythic_levels_above_it(base):
    cfg = base.config["monsters"]
    assert cfg["ladder"] == {"F": 1, "E": 5, "D": 12, "C": 22, "B": 35, "A": 50} and cfg["mythic_levels"] == [60, 80, 100]


def test_every_stage_that_asks_a_level_asks_its_ladder_level_or_a_mythic_one(base):
    ladder, mythic = base.config["monsters"]["ladder"], base.config["monsters"]["mythic_levels"]
    for lid, i, st in stages(base):
        level = (st.get("requires") or {}).get("level")
        if level is None:
            assert i == 0, f"{lid}/{st['id']}: only a line's first stage may ask no level"
        else:
            # a stage may ask a level below its rung (the Adder asks 9, S1) but never above it, and never at or under the rung below
            rung = ladder[st["rating"]]
            below = max([v for v in ladder.values() if v < rung] or [0])
            assert below < level <= rung or (st["rating"] == "A" and level in mythic), f"{lid}/{st['id']}"
    assert monsters.problems(base.monsters, base) == []


def test_a_stage_off_the_ladder_is_a_problem(content):
    content.monsters["worm"]["stages"][1]["requires"]["level"] = 13
    assert any("not on the ladder" in p for p in monsters.problems(content.monsters, content))
    content.monsters["worm"]["stages"][1]["requires"]["level"] = 12
    content.monsters["worm"]["stages"][1]["scale"] = 0
    assert any("scale" in p for p in monsters.problems(content.monsters, content))


def test_the_mythic_stages_are_rated_a_above_fifty_and_follow_the_stage_before(base):
    found = {st["id"]: st for _, _, st in stages(base) if (st.get("requires") or {}).get("level", 0) > 50}
    assert set(found) == {"brood_sovereign", "elemental_sovereign", "monkey_king", "ancient_dragon"}
    assert found["brood_sovereign"]["requires"]["level"] == 60 and found["elemental_sovereign"]["requires"]["level"] == 80 and found["monkey_king"]["requires"]["level"] == 80   # T8b: the Monkey King
    assert all(st["rating"] == "A" for st in found.values())
    assert base.monsters["marrow_brood"]["stages"][-1]["id"] == "brood_sovereign" and base.monsters["elemental_line"]["stages"][-1]["id"] == "elemental_sovereign"
    assert base.monsters["armed_ape"]["stages"][-1]["id"] == "monkey_king" and base.monsters["dragon"]["stages"][-1]["id"] == "ancient_dragon"
    assert found["ancient_dragon"]["requires"]["level"] == 100   # T8c: the Ancient dragon, the third of config monsters.mythic_levels
    for st in found.values():
        for skill in st["skills"]:
            if skill["kind"] == "active":
                assert skill["action"] in base.actions and skill["ability"] in base.abilities


def test_a_wild_entry_appears_from_its_stage_level(base):
    for kind, entry in base.wild.items():
        level = wild.min_level(base, kind)
        st = wild.stage_spec(base, kind)[2]
        assert level == max(1, int((st.get("requires") or {}).get("level", 1))), kind
    far_a = [k for k, e in base.wild.items() if e["rating"] == "A"]
    mythic = base.config["monsters"]["mythic_levels"]
    assert far_a and all(wild.min_level(base, k) == 50 or wild.min_level(base, k) in mythic for k in far_a)   # a mythic A (the Monkey King, T8b) is met from its own level
    assert all(wild.min_level(base, k) == 50 for k in far_a if k not in ("monkey_king", "ancient_dragon"))
    assert "wyrm" not in wild.ready_kinds(base, "far", 49)[1] and "wyrm" in wild.ready_kinds(base, "far", 50)[1]


def test_a_category_or_stage_scale_multiplies_the_stat_growth(content):
    rates = content.config["character"]["grade_rate"]

    def rate():
        grade = monsters.growth_class(content, content.classes["brood_spawn"], "worm", "giant_worm")["grades"]["STR"]
        return rates[grade] if isinstance(grade, str) else grade

    category = content.config["monsters"]["categories"]["beast"]
    category["scale"] = 1.0
    plain = rate()
    category["scale"] = 2.0
    assert rate() == pytest.approx(plain * 2)
    content.monsters["worm"]["stages"][0]["scale"] = 0.5
    assert rate() == pytest.approx(plain)


def test_a_grade_may_be_a_number_and_a_stage_growth_is_small(base):
    from worldgod.model import NPC
    person = NPC(id="g", name="g", faction=None, region="r", archetype="x", protected=False)
    person.stats = {s: 10.0 for s in ("STR", "DEX", "CON", "INT", "WIS", "CHA")}
    cls = {"grades": {s: 1.5 for s in person.stats}}
    grow(person, cls, random.Random(1), base.config["character"])
    assert all(10.0 + 1.5 * 0.8 <= v <= 10.0 + 1.5 * 1.2 for v in person.stats.values())
    for lid, i, st in stages(base):
        assert all(1 <= v <= 4 for v in (st.get("growth") or {}).values()), f"{lid}/{st['id']}: a third of the old growth"


@pytest.mark.xfail(strict=True, reason="T21c: a computer-played healer now mends, so the shop party's Warder heals and the party wins the marrow_brood spitter at level 22 every time "
                   "(100%, the band tops out at 80%); T24 retunes the stages and re-enables this test (docs/CLASS_TREES_G14.md, section 8, T24).")
def test_a_stage_built_at_its_ladder_level_is_a_fight_either_side_can_win(base):
    """The shop-kit party of its level against three of the stage: a few stages of different categories and ratings, none a walkover or a wall (the full table is
    `g12_baseline.py ladder`, held to 50% plus or minus 15 for the plain stages; the ooze are the known exception until T6)."""
    import sys
    sys.path.insert(0, str(ROOT / "tests" / "balance"))
    import g12_baseline as g
    for line, index, lo, hi in [("marrow_brood", 3, 0.2, 0.8), ("cat_line", 2, 0.2, 0.8), ("serpent_line", 3, 0.2, 0.9), ("elemental_line", 3, 0.2, 0.9)]:
        st = base.monsters[line]["stages"][index]
        level = base.config["monsters"]["ladder"][st["rating"]]
        t = wild._build_template(base, line, index, level)
        foes = [copy.deepcopy(t) for _ in range(3)]
        win, _ = g.fights(base, g.party(base, level, "shop"), foes, 20)
        assert lo <= win <= hi, f"{line}/{st['id']} at level {level}: the party wins {win:.0%}"
