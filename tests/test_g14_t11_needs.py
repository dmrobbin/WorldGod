"""G14 T11 (docs/CLASS_TREES_G14.md, E14, E15): any-of and all-of class prerequisites, and an ability's power as a share of a basic blow.

E14: a class may ask for one class (`prerequisites.classes`, as ever), for all of several (`prerequisites_all`: the Elementalist needs all three mages) or for any one of
several (`prerequisites_any`: the Archmage needs any element mage at 25). The validator accepts the three shapes; `progression.prerequisites_met`, `class_children`,
`class_root`, `class_tree` and the pages read them through `progression.class_needs`, so `reclass.py` (the desk and `next_steps`) and `class_choice.py` (a computer's pick)
follow. E15: `power: 1.4` is 140% of the fighter's own basic blow. No content uses either yet; the stub classes below are in a copy of the content."""
import copy
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import progression, reclass
from worldgod.combat import Combatant, ability_power, ability_views, fight
from worldgod.content import build_world, load_content, validate_content as validate
from worldgod.progression import class_children, class_needs, class_root, class_tree, prerequisite_gaps, prerequisites_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture(scope="module")
def stub(content):
    """A copy of the content with three advanced classes (the 'mages') and two epic ones: one asks for any of them, one for all of them."""
    c = copy.deepcopy(content)
    for name in ("zz_fire", "zz_ice", "zz_bolt"):
        spec = copy.deepcopy(c.classes["fencing_master"])
        spec["prerequisites"] = {"classes": {"fighter": 10}}
        c.classes[name] = spec
    epic = copy.deepcopy(c.classes["fencing_master"])
    epic["tier"] = "epic"
    c.classes["zz_archmage"] = {**copy.deepcopy(epic), "prerequisites": {}, "prerequisites_any": {"zz_fire": 25, "zz_ice": 25, "zz_bolt": 25}}
    c.classes["zz_elementalist"] = {**copy.deepcopy(epic), "prerequisites": {}, "prerequisites_all": {"zz_fire": 25, "zz_ice": 25, "zz_bolt": 25}}
    return c


def mine(errors, *names):
    return [e for e in errors if any(f"class {n}:" in e for n in names)]


def person(history=None, cls="fighter", level=1):
    return SimpleNamespace(id="p", cls=cls, level=level, kills={}, class_history=dict(history or {}))


def stub_world(c):
    return SimpleNamespace(content=c, memo=lambda key, fn: fn())


# --- the validator ----------------------------------------------------------------------------------------------------------------------

def test_the_validator_accepts_the_three_shapes(stub):
    errors = validate(stub)
    assert mine(errors, "zz_fire", "zz_ice", "zz_bolt", "zz_archmage", "zz_elementalist") == []
    assert class_needs(stub.classes["zz_fire"]) == ({"fighter": 10}, "all")
    assert class_needs(stub.classes["zz_archmage"])[1] == "any" and class_needs(stub.classes["zz_elementalist"])[1] == "all"


def test_the_validator_refuses_a_bad_shape(stub):
    bad = copy.deepcopy(stub)
    bad.classes["zz_b1"] = {**copy.deepcopy(bad.classes["zz_archmage"]), "prerequisites": {"classes": {"zz_fire": 25}}}                       # two ways at once
    bad.classes["zz_b2"] = {**copy.deepcopy(bad.classes["zz_archmage"]), "prerequisites_any": {"zz_fire": 25}}                                 # one class is a plain prerequisite
    bad.classes["zz_b3"] = {**copy.deepcopy(bad.classes["zz_archmage"]), "prerequisites_any": {"zz_fire": 25, "fighter": 25}}                 # a basic class under an epic one
    bad.classes["zz_b4"] = {**copy.deepcopy(bad.classes["zz_archmage"]), "prerequisites_all": {"zz_fire": 25, "nope": 25}, "prerequisites_any": {}}   # a class that does not exist
    bad.classes["zz_b5"] = {**copy.deepcopy(bad.classes["zz_archmage"]), "prerequisites_any": {"zz_fire": 0, "zz_ice": 25}}                   # a level of zero
    bad.classes["zz_b6"] = {**copy.deepcopy(bad.classes["zz_archmage"]), "prerequisites_any": ["zz_fire", "zz_ice"]}                           # not a class and a level each
    errors = validate(bad)
    for n in range(1, 7):
        assert mine(errors, f"zz_b{n}"), n
    assert any("more than one way" in e for e in mine(errors, "zz_b1"))
    assert any("does not exist: nope" in e for e in mine(errors, "zz_b4"))


def test_an_advanced_class_still_needs_exactly_one_basic_class_in_the_old_shape(stub):
    bad = copy.deepcopy(stub)
    bad.classes["zz_b7"] = {**copy.deepcopy(bad.classes["zz_fire"]), "prerequisites": {"classes": {"fighter": 10, "rogue": 10}}}
    assert any("exactly one" in e for e in mine(validate(bad), "zz_b7"))


# --- who qualifies -----------------------------------------------------------------------------------------------------------------------

def test_the_elementalist_needs_all_three_mages(stub):
    w = stub_world(stub)
    two = person({"zz_fire": 25, "zz_ice": 25})
    assert prerequisites_met(w, two, "zz_elementalist") == "needs Zz Bolt level 25 (you have 0)"
    assert prerequisites_met(w, person({"zz_fire": 25, "zz_ice": 25, "zz_bolt": 25}), "zz_elementalist") is None
    assert prerequisites_met(w, person({"zz_fire": 25, "zz_ice": 25, "zz_bolt": 24}), "zz_elementalist") is not None   # one level short of one of them


def test_the_archmage_needs_any_one_of_them(stub):
    w = stub_world(stub)
    assert prerequisites_met(w, person({"zz_ice": 25}), "zz_archmage") is None
    assert prerequisites_met(w, person({"zz_bolt": 30}), "zz_archmage") is None
    nearly = prerequisites_met(w, person({"zz_fire": 24, "zz_ice": 3}), "zz_archmage")
    assert nearly.startswith("needs one of:") and "Zz Fire level 25 (you have 24)" in nearly and "Zz Bolt level 25 (you have 0)" in nearly
    assert prerequisites_met(w, person({}), "zz_archmage") is not None
    assert prerequisites_met(w, person({"zz_fire": 25}, cls="zz_fire", level=25), "zz_archmage") is None     # the class they are in counts at its level


def test_the_gaps_say_what_is_missing(stub):
    w = stub_world(stub)
    all_gaps = prerequisite_gaps(w, person({"zz_fire": 25}), "zz_elementalist")
    assert [g["class"] for g in all_gaps] == ["zz_ice", "zz_bolt"] and all(g["what"] == "class" for g in all_gaps)
    any_gaps = prerequisite_gaps(w, person({"zz_fire": 3}), "zz_archmage")
    assert len(any_gaps) == 1 and any_gaps[0]["what"] == "class_any" and [o["class"] for o in any_gaps[0]["options"]] == ["zz_fire", "zz_ice", "zz_bolt"]
    assert prerequisite_gaps(w, person({"zz_ice": 25}), "zz_archmage") == []


# --- the readers: the tree, the desk and a computer's choice ----------------------------------------------------------------------------------

def test_the_classes_a_class_leads_to_include_both_kinds(stub):
    assert class_children(stub, "zz_fire") == ["zz_archmage", "zz_elementalist"]
    assert class_root(stub, "zz_archmage") == "fighter" and class_root(stub, "zz_elementalist") == "fighter"
    tree = class_tree(stub, "zz_archmage")
    mages = {k["id"]: k for k in tree["root"]["children"]}
    assert "zz_fire" in mages
    epic = {k["id"]: k for k in mages["zz_fire"]["children"]}
    assert epic["zz_archmage"]["needs_mode"] == "any" and epic["zz_elementalist"]["needs_mode"] == "all"
    assert [n["class"] for n in epic["zz_archmage"]["needs"]] == ["zz_fire", "zz_ice", "zz_bolt"]
    assert any("or" in line for line in epic["zz_archmage"]["requires"]) and len(epic["zz_elementalist"]["requires"]) == 3


def test_the_pages_that_write_prerequisites_say_one_of_and_all_of(stub):
    from worldgod.codex import _prereq_text
    assert _prereq_text(stub, {}, stub.classes["zz_archmage"]) == ["Reach level 25 as a zz fire or level 25 as a zz ice or level 25 as a zz bolt."]
    assert len(_prereq_text(stub, {}, stub.classes["zz_elementalist"])) == 3
    assert _prereq_text(stub, {"classes": {"fighter": 10}}, stub.classes["zz_fire"]) == ["Reach level 10 as a fighter."]


def test_the_desk_and_a_computers_pick_follow_both_shapes(stub):
    world = build_world(stub, "t11")
    npc = sorted(world.npcs.values(), key=lambda n: n.id)[0]
    npc.cls, npc.level, npc.class_history = "zz_fire", 25, {"zz_fire": 25}
    assert {"zz_archmage", "zz_elementalist"} <= set(reclass.next_steps(world, stub, npc))   # both are steps after the Fire Mage
    assert prerequisites_met(world, npc, "zz_archmage") is None and prerequisites_met(world, npc, "zz_elementalist") is not None
    from worldgod import class_choice
    assert class_choice.pick(world, stub, npc, ["zz_archmage"]) in ("zz_archmage", None)   # the weights are the content's; it must not fail on an any-of class
    held = {"zz_fire": 25, "zz_ice": 25, "zz_bolt": 25}
    npc.class_history = dict(held)
    assert prerequisites_met(world, npc, "zz_elementalist") is None


# --- E15: power as a share of a basic blow -------------------------------------------------------------------------------------------------

def ability(label, **spec):
    return {"label": label, "kind": "damage", "type": "piercing", "target": "one_enemy", "mp": 0, "effects": [], **spec}


def test_a_share_skill_hits_at_the_stated_percent(content):
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": 1, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    c.abilities["t_thrust"] = ability("Test Thrust", power=1.4)
    me = Combatant(key="me", name="me", side="party", hp=1000.0, max_hp=1000.0, attack=20.0, armour=0.0, speed=9.0, stats={"STR": 999.0}, abilities=["t_thrust"], might=3.0)
    foe = Combatant(key="foe", name="foe", side="foes", hp=1000.0, max_hp=1000.0, attack=0.0, armour=0.0, speed=1.0, stats={"STR": 1.0})
    live = {"log": []}
    fight(c, random.Random(1), [me], [foe], can_flee=False, live=live)
    hit = [e for e in live["events"] if e["type"] == "turn" and e["actor"] == "me"][0]["targets"][0]
    assert hit["amount"] == pytest.approx(28.0)   # 140% of a basic blow of 20, whatever its stats and might
    assert ability_power(me, c.abilities["t_thrust"]) == pytest.approx(28.0)


def test_a_share_skill_follows_what_the_fighters_blow_follows(content):
    c = copy.deepcopy(content)
    c.abilities["t_thrust"] = ability("Test Thrust", power=1.4)
    weak = Combatant(key="a", name="a", side="party", hp=10.0, max_hp=10.0, attack=10.0, armour=0.0, speed=1.0, abilities=["t_thrust"])
    strong = Combatant(key="b", name="b", side="party", hp=10.0, max_hp=10.0, attack=50.0, armour=0.0, speed=1.0, abilities=["t_thrust"])
    foe = Combatant(key="f", name="f", side="foes", hp=10.0, max_hp=10.0, attack=1.0, armour=0.0, speed=1.0)
    est = lambda who: ability_views(c.abilities, who, [who], [foe], c.config["combat"])[0]["estimate"]["f"]
    assert est(strong)["hi"] > est(weak)["hi"] * 4   # the list's estimate reads the same number


def test_the_validator_checks_power(content, stub):
    c = copy.deepcopy(content)
    c.abilities["t_ok"] = ability("Ok", power=1.4)
    assert [e for e in validate(c) if "t_ok" in e] == []
    bad = copy.deepcopy(c)
    bad.abilities["t_b1"] = ability("B1", power=0)
    bad.abilities["t_b2"] = ability("B2", power="lots")
    bad.abilities["t_b3"] = ability("B3", power=1.4, scale=1.0)
    bad.abilities["t_b4"] = ability("B4", kind="heal", target="one_ally", power=1.4)
    errors = validate(bad)
    for n in range(1, 5):
        assert any(f"ability t_b{n}:" in e for e in errors), n
