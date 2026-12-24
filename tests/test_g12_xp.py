"""G12 T1 and T2 (docs/MONSTERS_G12.md, 3.8 and 3.10): total level, the experience divider and the tier rule. Both switches ship off, and off changes nothing."""
import copy
from pathlib import Path

import pytest

from worldgod import wild, xp_rules
from worldgod.character import initialise, total_level, xp_cost
from worldgod.content import build_world, load_content
from worldgod.model import NPC

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


def person(world, content, cls="swordsman", level=30, history=None):
    p = NPC(id=f"x-{cls}-{level}", name="x", faction=None, region="capital", archetype="villager", protected=False, cls=cls, order_affinity=50.0)
    initialise(p, content.classes[cls], world, content, start_level=level)
    if history is not None:
        p.class_history = dict(history)
    world.npcs[p.id] = p
    return p


def test_the_switches_ship_off(base):
    assert not xp_rules.divider_on(base) and not xp_rules.tier_rule_on(base)


def test_total_level_is_the_peak_in_every_class_plus_where_you_stand(content):
    world = build_world(content, "xp")
    p = person(world, content, "sentinel", 5, {"swordsman": 30, "sentinel": 20})
    assert total_level(p) == 50 and p.level == 5            # the class peak counts, not the level they are at now
    p.class_history = {"swordsman": 30}
    assert total_level(p) == 35                              # a class not yet in the history counts at the present level
    p.class_history = {}
    assert total_level(p) == p.level
    q = person(world, content, "swordsman", 30)
    assert total_level(q) >= 30


def test_the_divider_is_one_when_off_and_one_plus_total_over_per_when_on(content):
    world = build_world(content, "xp")
    p = person(world, content, "sentinel", 5, {"swordsman": 50, "sentinel": 50})
    assert xp_rules.divider(content, p) == 1.0
    content.config["xp"]["total_level_divider"]["enabled"] = True
    assert xp_rules.divider(content, p) == pytest.approx(1.5)
    p.class_history = {"a": 100, "b": 100, "c": 100}
    p.cls = "swordsman"
    assert xp_rules.divider(content, p) == pytest.approx(1 + total_level(p) / 200)


def test_the_divider_slows_the_experience_a_person_is_paid(content):
    from worldgod.cycle import _grant_xp
    world = build_world(content, "xp")
    a, b = person(world, content, "swordsman", 10, {"swordsman": 10, "sentinel": 190}), person(world, content, "pikeman", 10)
    b.class_history = dict(a.class_history, **{})
    b.cls = "swordsman"
    a.cls = "swordsman"
    for who in (a, b):
        who.xp = 0.0
    content.config["xp"]["total_level_divider"]["enabled"] = True
    content.config["xp"]["global_multiplier"] = 1.0   # this test is about the divider alone; the shipped multiplier (config) is tested elsewhere
    world.pending_xp.append((a.id, 100.0, "", 1.0))
    _grant_xp(world, content, world.cycle)
    assert a.xp == pytest.approx(100.0 / (1 + total_level(a) / 200))
    content.config["xp"]["total_level_divider"]["enabled"] = False
    a.xp = 0.0
    world.pending_xp.append((a.id, 100.0, "", 1.0))
    _grant_xp(world, content, world.cycle)
    assert a.xp == pytest.approx(100.0)


def test_tiers_by_level_and_foe_tier(content):
    t = lambda lv: xp_rules.tier_of_level(content, lv)  # noqa: E731
    assert [t(1), t(4), t(5), t(11), t(12), t(22), t(35), t(50), t(69), t(70), t(85), t(100)] == [0, 0, 1, 1, 2, 3, 4, 5, 5, 6, 7, 7]
    assert xp_rules.foe_tier(content, "A", 40) == 5 and xp_rules.foe_tier(content, "A", 80) == 6 and xp_rules.foe_tier(content, "E", 3) == 1
    assert xp_rules.foe_tier(content, "", 0) == 0


def test_a_whole_level_only_from_a_tier_above(content):
    world = build_world(content, "xp")
    p = person(world, content, "swordsman", 30)             # total level 30: tier C (3)
    cost = xp_cost(p.level, content.config["character"])
    pay = lambda tier: xp_rules.pay(content, p, tier)       # noqa: E731
    assert pay(4) == pytest.approx(cost) and pay(5) == pytest.approx(cost)       # B and A are above C
    assert pay(3) == pytest.approx(cost * 0.35)             # the same tier
    assert pay(2) == pytest.approx(cost * 0.10) and pay(1) == pytest.approx(cost * 0.02) and pay(0) == pytest.approx(cost * 0.02)
    assert xp_rules.cap(content, p) == pytest.approx(cost)


def rep_of(content, kind):
    spec = content.wild[kind]
    line, index, st = wild.stage_spec(content, kind)
    return {"kind": kind, "line": line, "stage": st["id"], "name": kind, "label": kind, "rating": st.get("rating") or spec["rating"], "level": 12, "pace": 1.0, "surprise": False}


def test_a_hunt_pays_as_it_did_with_the_rule_off_and_by_tier_with_it_on(content):
    world = build_world(content, "xp")
    p = person(world, content, "swordsman", 12)
    far = next(k for k, v in content.wild.items() if v["rating"] == "A")
    rep = rep_of(content, far)
    old = wild.kill_xp(content, p, rep)
    assert old == pytest.approx(xp_cost(rep["level"], content.config["character"]) * 0.5 * 3.2 * (0.25 if p.level - rep["level"] >= 4 else 1.0))
    content.config["xp"]["tier_rule"]["enabled"] = True
    assert wild.kill_xp(content, p, rep) == pytest.approx(xp_cost(12, content.config["character"]))   # rank A is above a level 12 hunter's tier
    near = next(k for k, v in content.wild.items() if v["rating"] == "E")
    low = wild.kill_xp(content, p, rep_of(content, near))
    assert low < xp_cost(12, content.config["character"]) * 0.12   # an E creature is two tiers below a D hunter (12 is tier D): the lowest share


def test_a_fight_pays_at_most_a_level(content):
    world = build_world(content, "xp")
    p = person(world, content, "swordsman", 12)
    far = next(k for k, v in content.wild.items() if v["rating"] == "A")
    members = [rep_of(content, far)] * 3
    plain = wild.fight_xp(content, p, members, 1.0)
    assert plain == pytest.approx(sum(wild.kill_xp(content, p, m) for m in members))
    content.config["xp"]["tier_rule"]["enabled"] = True
    assert wild.fight_xp(content, p, members, 1.0) == pytest.approx(xp_cost(12, content.config["character"]))   # three foes, still one level


def _run(content, level, rule):
    import random
    from test_ranks_and_xp import combat_people
    from worldgod import dungeon_ops, expedition
    content.config["xp"]["tier_rule"]["enabled"] = rule
    world = build_world(content, "xp-run")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "xp", created=0)
    ids = combat_people(world, content, 2, level=level, rank="E")
    party = expedition.form_party(world, content, ids)
    record = expedition.run(world, content, dungeon, party, random.Random(1), cycle=1)
    return world, ids, record


def test_a_dungeon_run_pays_a_fight_at_most_a_level_each_with_the_rule_on(content):
    world, ids, record = _run(content, 8, True)
    assert record["xp"] > 0
    cost = xp_cost(8, content.config["character"])
    for pid in ids:
        assert record["xp_by"].get(pid, 0.0) <= cost * (len(record["rooms"]) + 1) + 1e-6   # a level for each fight at the very most


def test_a_dungeon_run_is_unchanged_with_the_rule_off(content):
    a = _run(copy.deepcopy(content), 8, False)[2]
    b = _run(copy.deepcopy(content), 8, False)[2]
    assert a["xp"] == b["xp"] > 0
