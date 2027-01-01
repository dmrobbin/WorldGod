"""G14 T26 (docs/CLASS_TREES_G14.md, CLASS_TREES.md "Phalanx Spear"): the Phalanx Spear (advanced, from the Pikeman) and the Phalanx Marshal (epic, from the Phalanx Spear).

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; the classes open where the design says; the cards render; the
new passives and abilities do what they say: a block while Set (Braced Spear), cover for the back row (Unbroken Line), armour and block for the row (Marshal's Line), a Set that strikes every foe at
a share (Hedge of Spears), a buff for the front row only (Locked Shields, Unbreakable Phalanx), a counter for the front row, a spear volley that reaches the back row, a Set of two turns that strikes every foe."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import Combatant, combatant_of_person, fight, stat_mod
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.progression import class_needs
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "phalanx_spear": {"Braced Spear": (1, True), "Spear Wall Thrust": (1, False), "Receive the Charge": (8, True), "Locked Shields": (15, False), "Unbroken Line": (22, True),
                      "Impaling Thrust": (30, False)},
    "phalanx_marshal": {"Marshal's Line": (1, True), "Driving Thrust": (1, False), "Hedge of Spears": (10, True), "Unshaken": (20, True), "Javelin Volley": (35, False),
                        "Unbreakable Phalanx": (50, False), "Thousand Spears": (100, False)},
}
PATH = {"phalanx_spear": ["pikeman", "phalanx_spear"], "phalanx_marshal": ["pikeman", "phalanx_spear", "phalanx_marshal"]}
OPENS = {"phalanx_spear": {"pikeman": 10}, "phalanx_marshal": {"phalanx_spear": 25}}
TIERS = {"phalanx_spear": "advanced", "phalanx_marshal": "epic"}


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def armed(cls, level, shield=True):
    from worldgod.gear import equip, make_item
    from worldgod.skills import update_passives
    world, person, _ = build(CONTENT, {"name": "Test", "classes": PATH[cls], "level": level})
    make_item(world, "capital", "spear", "iron", "C", owner=person.id)
    if shield:
        make_item(world, "capital", "medium_shield", "iron", "C", owner=person.id)
    equip(world, person)
    update_passives(world, CONTENT, 0, only=person)
    return world, person


def hero(cls, level, shield=True):
    world, person = armed(cls, level, shield)
    return combatant_of_person(world, person)


def foe(key="dummy", hp=100000.0, stunned=True, **extra):
    if stunned:
        extra.setdefault("status", {"asleep": {"turns": 99, "amount": 1.0}})
    return Combatant(key=key, name=key, side="foes", hp=hp, max_hp=hp, attack=0.0, armour=0.0, speed=1.0, stats={"STR": 10.0, "CON": 10.0}, **extra)


def play(c, steps, foes=None, allies=(), rounds=None, seed=1):
    """A fight of one hero doing the steps in order, ("ability", id) or ("blow",), against sleeping dummies unless given foes."""
    c.crit_chance = 0.0
    c.scoped = [e for e in c.scoped if e["key"] != "crit_chance"]
    c.mp = c.mp_max = 1000.0
    c.abilities = sorted({s[1] for s in steps if s[0] == "ability"})
    foes = foes or [foe()]
    plan = list(steps)

    def pick(actor, allies_, enemies):
        step = plan.pop(0) if plan else ("blow",)
        target = sorted((e for e in enemies if e.hp > 0), key=lambda e: e.key)[0]
        return (*step, target) if step[0] == "blow" else (step[0], step[1], target)
    live = {"log": []}
    content = copy.deepcopy(CONTENT)
    content.config["combat"].update({"max_rounds": rounds or len(steps), "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    res = fight(content, random.Random(seed), [c, *allies], foes, can_flee=False, live=live, controllers={c.key: pick})
    return res, live


def took(res, key="dummy", start=100000.0):
    return start - res.hp[key]


def test_the_content_is_valid():
    assert validate_content(CONTENT) == []


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_has_the_skills_of_the_design_at_their_levels_and_its_starred_core(cls):
    have = {label: (level, core) for label, (level, core, _) in skills_of(cls).items()}
    assert have == DESIGN[cls]
    assert sum(1 for core in DESIGN[cls].values() if core[1]) >= 3


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_every_active_skill_has_its_action_and_ability_and_says_what_it_needs(cls):
    for label, (level, core, sid) in skills_of(cls).items():
        spec = CONTENT.skills[sid]
        assert spec["description"] and not spec["description"].endswith(" ")
        if spec["kind"] == "active":
            assert spec["action"] in CONTENT.actions and spec["ability"] in CONTENT.abilities
            assert CONTENT.actions[spec["action"]]["requires"]["skill"] == sid and CONTENT.actions[spec["action"]]["effects"]["ability_hit"] == spec["ability"]
            ability = CONTENT.abilities[spec["ability"]]
            assert ability["mp"] == spec["mp"] == CONTENT.actions[spec["action"]]["requires"]["mp"]
            assert ability["description"] == spec["description"] == CONTENT.actions[spec["action"]]["description"]
            assert spec["description"].endswith(f"Costs {spec['mp']:g} mana.")
            if ability["kind"] == "damage":
                assert "Needs a spear." in spec["description"], sid
            if level == 100:
                assert spec["mp"] == 30
        else:
            assert spec["mp"] == 0


def test_the_names_are_unique_and_stand_firm_stays_the_ward_knights():
    assert not label_collisions(CONTENT)
    assert [s["class"] for s in CONTENT.skills.values() if s["label"] == "Unshaken"] == ["phalanx_marshal"]
    assert not any(s["label"] == "Stand Firm" for s in CONTENT.skills.values())


def test_the_classes_open_where_the_design_says():
    for cls, tier in TIERS.items():
        assert CONTENT.classes[cls]["tier"] == tier and CONTENT.classes[cls]["family"] == "martial"
    for cls, needs in OPENS.items():
        assert class_needs(CONTENT.classes[cls]) == (needs, "all"), cls


def test_the_marshals_signature_skill_is_level_100():
    assert CONTENT.skills["thousand_spears"]["level"] == 100
    _, person, _ = build(CONTENT, {"name": "Test", "classes": PATH["phalanx_marshal"], "level": 99})
    assert "thousand_spears" not in person.skills
    _, person, _ = build(CONTENT, {"name": "Test", "classes": PATH["phalanx_marshal"], "level": 100})
    assert "thousand_spears" in person.skills


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": PATH[cls][:-1], "level": 30})
    assert progression.preview(world, CONTENT, person, cls)
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


# --- the passives ---------------------------------------------------------------------------------------------------------------------------------

def test_the_passives_are_built_into_the_hero():
    s = hero("phalanx_spear", 30)
    assert s.counters.get("hit") == pytest.approx(0.6) and s.ak.get("back_cover") == pytest.approx(0.25)
    m = hero("phalanx_marshal", 30)
    assert m.ak.get("beside_armour") == pytest.approx(0.1) and m.ak.get("beside_block") == pytest.approx(0.1) and m.ak.get("set_every") == pytest.approx(0.8)
    assert m.ak.get("no_fear") and m.ak.get("no_delay")


def test_braced_spear_blocks_more_only_while_set_and_with_a_shield():
    c = hero("phalanx_spear", 30)
    plain = stat_mod(c, "block", "blow", "melee")
    c.status["set"] = {"turns": 1, "amount": 0.0, "ability": "x", "every": False, "round": 1, "acted": [], "hit": {}}
    assert stat_mod(c, "block", "blow", "melee") - plain == pytest.approx(0.15)
    bare = hero("phalanx_spear", 30, shield=False)
    bare.status["set"] = dict(c.status["set"])
    assert stat_mod(bare, "block", "blow", "melee") == 0


# --- the abilities --------------------------------------------------------------------------------------------------------------------------------

def test_the_thrusts_hit_and_leave_their_status():
    for cls, ability, status in (("phalanx_spear", "spear_wall_thrust", "act_later"), ("phalanx_spear", "impaling_thrust", "root"), ("phalanx_marshal", "driving_thrust", "act_last")):
        res, live = play(hero(cls, 30), [("ability", ability)])
        assert took(res) > 0 and any(f"dummy is {status} for 1 turns." in line for line in live["log"]), ability


def test_javelin_volley_reaches_the_back_row_at_full_strength():
    front, back = foe("a"), foe("b", row="back")
    res, _ = play(hero("phalanx_marshal", 40), [("ability", "javelin_volley")], foes=[front, back])
    assert took(res, "a") > 0 and took(res, "a") == pytest.approx(took(res, "b"))


def _party(front_key="front", back_key="back"):
    return (Combatant(key=front_key, name=front_key, side="party", hp=1000.0, max_hp=1000.0, attack=0.0, armour=0.0, speed=1.0, stats={"STR": 10.0, "CON": 10.0}),
            Combatant(key=back_key, name=back_key, side="party", hp=1000.0, max_hp=1000.0, attack=0.0, armour=0.0, speed=1.0, stats={"STR": 10.0, "CON": 10.0}, row="back"))


def test_locked_shields_and_the_phalanx_buff_only_the_front_row():
    front, back = _party()
    c = hero("phalanx_spear", 30)
    play(c, [("ability", "locked_shields")], allies=[front, back])
    assert "resist_up" in front.status and "resist_up" in c.status and not back.status
    front, back = _party()
    m = hero("phalanx_marshal", 60)
    play(m, [("ability", "unbreakable_phalanx")], allies=[front, back])
    assert front.status["counter"]["amount"] == pytest.approx(0.6) and not back.status


def test_a_set_of_one_turn_strikes_one_foe_and_with_hedge_of_spears_every_foe_at_80_percent():
    def thrust(hedge):
        c = hero("phalanx_marshal", 30)
        if not hedge:
            c.ak.pop("set_every")
        foes = [foe("a", stunned=False), foe("b", stunned=False)]
        res, live = play(c, [("ability", "set_for_charge")], foes=foes, rounds=1)
        return {k: float(line.rpartition(" for ")[2].split(" ")[0]) for line in live["log"] if "Set for Charge hits" in line for k in "ab" if f"hits {k} for" in line}
    one, two = thrust(False), thrust(True)
    assert list(one) == ["a"] and sorted(two) == ["a", "b"]
    assert two["a"] == pytest.approx(0.8 * one["a"], abs=0.1) and two["b"] == pytest.approx(two["a"])


def test_thousand_spears_strikes_every_foe_that_acts_for_two_turns():
    foes = [foe("a", stunned=False), foe("b", stunned=False)]
    res, live = play(hero("phalanx_marshal", 100), [("ability", "thousand_spears")], foes=foes, rounds=2)
    assert took(res, "a") > 0 and took(res, "b") > 0
