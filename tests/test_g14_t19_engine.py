"""G14 T19 (docs/CLASS_TREES_G14.md): what the Archer and Brawler trees need of the fight, tested with stub abilities.

Scoped bonuses for area skills, while an ally stands in the front row and while below a share of hit points (Broad Arrows, Keep Distance, Brawler's Grit); ranged skills that ignore armour,
sharpen with each blow in a row on one foe, or are critical after a quiet turn (Weak Spot, Focus, Patient Aim); skills that hit all enemies and cost less (Barrage); every third skill free
(Way of the Fist); a stack that fades unless built (Combo, Inner Focus); a stack built once for a whole cast, or for each foe (Ground Shaker, Earthshaker); no stun at enough stacks (Immovable);
a finisher that ignores armour (Colossal Strength); a stun on a critical blow or on spending enough stacks (Headshot, Titan's Crush); a covering shot (Covering Fire); every other foe hit
too (Hail of Steel); ranged skills that cannot miss (Bullseye); a storm that strikes every foe (Blot Out the Sun). None of it is read for a fighter who holds none of it."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, fight, spell_cost, stat_mod
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
COMBO = {"combo": {"max": 5, "hit": 0, "kill": 0, "heal": 0}}


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def ab(label, **spec):
    return {"label": label, "kind": "damage", "type": "piercing", "power": 1.0, "target": "one_enemy", "mp": 0, "effects": [], **spec}


def go(content, party, foes, abilities=None, rounds=1, seed=1, controllers=None, **combat_cfg):
    live = {"log": []}
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0, **combat_cfg})
    for aid, spec in (abilities or {}).items():
        c.abilities[aid] = {**spec, "id": aid}
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live, controllers=controllers or {})
    return res, live


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "CON": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def idle(key="foe", hp=100000.0, **extra):
    """A foe that does nothing and cannot be hurt much: asleep for the whole fight."""
    extra.setdefault("status", {"asleep": {"turns": 99, "amount": 1.0}})
    return f(key, "foes", hp=hp, attack=0.0, speed=1.0, **extra)


def me(abilities, attack=20.0, mp=1000.0, **extra):
    return f("me", "party", hp=1000.0, attack=attack, speed=9.0, abilities=list(abilities), mp=mp, mp_max=1000.0, **extra)


def lost(res, key, start=100000.0):
    return start - res.hp[key]


def script(*steps):
    """A controller that plays the steps in order: ("ability", id) or ("blow",), each aimed at the first foe standing."""
    plan = list(steps)

    def play(actor, allies, enemies):
        step = plan.pop(0) if plan else ("blow",)
        target = sorted((e for e in enemies if e.hp > 0), key=lambda e: e.key)[0]
        return (*step, target) if step[0] == "blow" else (step[0], step[1], target)
    return {"me": play}


# --- scopes ---------------------------------------------------------------------------------------------------------------------------------------------

def test_an_area_scope_counts_only_for_a_skill_that_hits_all_enemies(content):
    entry = {"key": "attack", "amount": 0.5, "applies_to": ("skill",), "delivery": (), "area": True}
    spec = {"t_area": ab("Test Area", target="all_enemies"), "t_one": ab("Test One")}
    res, _ = go(content, [me(["t_area"], scoped=[entry])], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(30.0)
    res, _ = go(content, [me(["t_one"], scoped=[entry])], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0)


def test_an_ally_front_scope_counts_only_while_an_ally_stands_in_the_front_row(content):
    entry = {"key": "resist", "amount": 0.1, "applies_to": (), "delivery": ("melee",), "ally_front": True}
    holder = me([], scoped=[entry], row="back")
    mate = f("mate", "party", row="front")
    assert stat_mod(holder, "resist", "blow", "melee") == 0.0                      # alone (no team)
    holder.team = [holder, mate]
    assert stat_mod(holder, "resist", "blow", "melee") == pytest.approx(0.1)
    assert stat_mod(holder, "resist", "blow", "ranged") == 0.0                     # a ranged blow is not covered
    mate.row = "back"
    assert stat_mod(holder, "resist", "blow", "melee") == 0.0
    mate.row, mate.hp = "front", 0.0
    assert stat_mod(holder, "resist", "blow", "melee") == 0.0                      # an ally who has fallen does not stand there


def test_a_hit_point_scope_counts_only_below_the_share(content):
    entry = {"key": "attack", "amount": 0.1, "applies_to": ("skill",), "delivery": (), "hp_below": 0.5}
    c = me([], scoped=[entry])
    assert stat_mod(c, "attack", "skill") == 0.0
    c.hp = 499.0
    assert stat_mod(c, "attack", "skill") == pytest.approx(0.1)
    c.hp = 500.0
    assert stat_mod(c, "attack", "skill") == 0.0


# --- armour, focus, patient aim, cost -------------------------------------------------------------------------------------------------------------------

def test_ranged_skills_ignore_a_share_of_armour_for_weak_spot_and_a_melee_skill_does_not(content):
    spec = {"t_bow": ab("Test Bow", delivery="ranged"), "t_stab": ab("Test Stab", delivery="melee")}
    foe = idle()
    foe.armour = 40.0
    res, _ = go(content, [me(["t_bow"], attack=100.0, ak={"ranged_armour_pierce": 0.5})], [foe], spec)
    assert lost(res, "foe") == pytest.approx(100.0 - 20.0)
    foe = idle()
    foe.armour = 40.0
    res, _ = go(content, [me(["t_stab"], attack=100.0, ak={"ranged_armour_pierce": 0.5})], [foe], spec)
    assert lost(res, "foe") == pytest.approx(100.0 - 40.0)


def test_armour_is_never_pierced_past_nothing(content):
    spec = {"t_arrow": ab("Test Arrow", delivery="ranged", pierce=1.0)}
    foe = idle()
    foe.armour = 40.0
    res, _ = go(content, [me(["t_arrow"], attack=100.0, ak={"ranged_armour_pierce": 0.5}, ranged_pierce=0.3)], [foe], spec)
    assert lost(res, "foe") == pytest.approx(100.0)                                 # (the shares add past 1: the armour is gone, it is not turned into extra damage)


def test_each_blow_in_a_row_on_one_foe_sharpens_the_next_ranged_skill_for_focus(content):
    spec = {"t_bow": ab("Test Bow", delivery="ranged")}
    res, _ = go(content, [me(["t_bow"], ak={"focus_shot": 0.1})], [idle()], spec, rounds=5)
    assert lost(res, "foe") == pytest.approx(20.0 + 22.0 + 24.0 + 26.0 + 26.0)      # up to three steps
    res, _ = go(content, [me(["t_bow"])], [idle()], spec, rounds=3)
    assert lost(res, "foe") == pytest.approx(60.0)


def test_focus_starts_again_on_another_foe(content):
    spec = {"t_bow": ab("Test Bow", delivery="ranged")}
    foes = [idle("a"), idle("b")]
    plan = script(("ability", "t_bow"), ("ability", "t_bow"))
    steps = {"me": lambda actor, allies, enemies: ("ability", "t_bow", next(e for e in enemies if e.key == ("a" if plan_count[0] < 2 else "b")))}
    plan_count = [0]
    base = steps["me"]

    def pick(actor, allies, enemies):
        out = base(actor, allies, enemies)
        plan_count[0] += 1
        return out
    res, _ = go(content, [me(["t_bow"], ak={"focus_shot": 0.1})], foes, spec, rounds=3, controllers={"me": pick})
    assert lost(res, "a") == pytest.approx(20.0 + 22.0) and lost(res, "b", 100000.0) == pytest.approx(20.0)


def test_a_ranged_skill_after_a_quiet_turn_is_a_critical_blow_for_patient_aim(content):
    spec = {"t_bow": ab("Test Bow", delivery="ranged", power=1.0),
            "t_wait": {"label": "Test Wait", "kind": "buff", "type": "none", "stat": "STR", "scale": 100.0, "target": "self", "mp": 0, "effects": [{"status": "dodge_up", "turns": 9, "amount": 0.1}]}}
    res, live = go(content, [me(["t_wait", "t_bow"], ak={"patient_aim": 1}, crit_damage=0.5, stats={"STR": 10.0})], [idle()], spec, rounds=3)
    assert lost(res, "foe") == pytest.approx(30.0 + 20.0) and sum(1 for line in live["log"] if "critical attack" in line) == 1
    res, _ = go(content, [me(["t_wait", "t_bow"], crit_damage=0.5, stats={"STR": 10.0})], [idle()], spec, rounds=3)
    assert lost(res, "foe") == pytest.approx(40.0)


def test_skills_that_hit_all_enemies_cost_less_for_barrage(content):
    area, single = ab("Area", target="all_enemies", mp=10), ab("One", mp=10)
    c = me([], ak={"area_cost": 0.2})
    assert spell_cost(c, area) == pytest.approx(8.0) and spell_cost(c, single) == 10
    c = me([], ak={"area_cost": 0.45})
    assert spell_cost(c, area) == pytest.approx(5.5)
    assert spell_cost(me([]), area) == 10
    spell = ab("Spell", target="all_enemies", mp=10, spell=True)
    assert spell_cost(me([], ak={"area_cost": 0.2}), spell) == 10                     # a spell is not a skill


def test_every_third_skill_is_free_and_builds_a_combo_for_way_of_the_fist(content):
    spec = {"t_jab": ab("Test Jab", mp=4), "t_fin": ab("Test Finisher", stack_spend={"stack": "combo", "per_stack": 1.0, "count": "all"})}
    c = me(["t_jab", "t_fin"], ak={"third_free": 1}, stack_rules=copy.deepcopy(COMBO))
    res, _ = go(content, [c], [idle()], spec, rounds=4, controllers=script(("ability", "t_jab"), ("ability", "t_jab"), ("ability", "t_jab"), ("ability", "t_fin")))
    assert res.mp["me"] == pytest.approx(1000.0 - 8.0)                              # the third jab cost nothing
    assert lost(res, "foe") == pytest.approx(20.0 * 3 + 40.0)                       # and built one Combo, which the finisher spent
    c = me(["t_jab", "t_fin"], stack_rules=copy.deepcopy(COMBO))
    res, _ = go(content, [c], [idle()], spec, rounds=4, controllers=script(("ability", "t_jab"), ("ability", "t_jab"), ("ability", "t_jab"), ("ability", "t_fin")))
    assert res.mp["me"] == pytest.approx(1000.0 - 12.0) and lost(res, "foe") == pytest.approx(80.0)


# --- stacks: fading, a cast, a foe, stun -----------------------------------------------------------------------------------------------------------------

def fader(hold=0):
    return {"combo": {"max": 5, "hit": 0, "kill": 0, "heal": 0, "fade": True, "hold": hold}}


def test_combo_is_lost_when_a_turn_builds_none(content):
    spec = {"t_jab": ab("Test Jab", stack_gain={"combo": 1}), "t_fin": ab("Test Finisher", stack_spend={"stack": "combo", "per_stack": 1.0, "count": "all"})}
    c = me(["t_jab", "t_fin"], stack_rules=fader())
    res, live = go(content, [c], [idle()], spec, rounds=3, controllers=script(("ability", "t_jab"), ("blow",), ("ability", "t_fin")))
    assert lost(res, "foe") == pytest.approx(20.0 + 20.0 + 20.0) and any("combo fades" in line for line in live["log"])
    c = me(["t_jab", "t_fin"], stack_rules=fader())
    res, _ = go(content, [c], [idle()], spec, rounds=2, controllers=script(("ability", "t_jab"), ("ability", "t_fin")))
    assert lost(res, "foe") == pytest.approx(20.0 + 40.0)                            # built, then spent at once: nothing lost


def test_inner_focus_keeps_combo_for_one_more_turn(content):
    spec = {"t_jab": ab("Test Jab", stack_gain={"combo": 1}), "t_fin": ab("Test Finisher", stack_spend={"stack": "combo", "per_stack": 1.0, "count": "all"})}
    c = me(["t_jab", "t_fin"], stack_rules=fader(hold=1))
    res, _ = go(content, [c], [idle()], spec, rounds=3, controllers=script(("ability", "t_jab"), ("blow",), ("ability", "t_fin")))
    assert lost(res, "foe") == pytest.approx(20.0 + 20.0 + 40.0)
    c = me(["t_jab", "t_fin"], stack_rules=fader(hold=1))
    res, live = go(content, [c], [idle()], spec, rounds=4, controllers=script(("ability", "t_jab"), ("blow",), ("blow",), ("ability", "t_fin")))
    assert lost(res, "foe") == pytest.approx(20.0 * 3 + 20.0) and any("combo fades" in line for line in live["log"])   # a second idle turn: gone


def test_a_combo_that_does_not_fade_stays(content):
    spec = {"t_jab": ab("Test Jab", stack_gain={"combo": 1}), "t_fin": ab("Test Finisher", stack_spend={"stack": "combo", "per_stack": 1.0, "count": "all"})}
    c = me(["t_jab", "t_fin"], stack_rules=copy.deepcopy(COMBO))
    res, _ = go(content, [c], [idle()], spec, rounds=4, controllers=script(("ability", "t_jab"), ("blow",), ("blow",), ("ability", "t_fin")))
    assert lost(res, "foe") == pytest.approx(20.0 * 3 + 40.0)


def test_a_stack_marked_to_build_once_builds_once_for_the_whole_cast_and_earthshaker_builds_one_for_each_foe(content):
    spec = {"t_quake": ab("Test Quake", target="all_enemies", stack_gain={"combo": 1}, stack_cast=True), "t_each": ab("Test Each", target="all_enemies", stack_gain={"combo": 1}),
            "t_fin": ab("Test Finisher", stack_spend={"stack": "combo", "per_stack": 1.0, "count": "all"})}
    plan = (("ability", "t_quake"), ("ability", "t_fin"))
    foes = lambda: [idle("a"), idle("b"), idle("c")]   # noqa: E731
    res, _ = go(content, [me(["t_quake", "t_fin"], stack_rules=copy.deepcopy(COMBO))], foes(), spec, rounds=2, controllers=script(*plan))
    assert lost(res, "a") == pytest.approx(20.0 + 40.0)                              # one Combo for the cast
    res, _ = go(content, [me(["t_quake", "t_fin"], stack_rules=copy.deepcopy(COMBO), ak={"earthshaker": 3})], foes(), spec, rounds=2, controllers=script(*plan))
    assert lost(res, "a") == pytest.approx(20.0 + 80.0)                              # three foes landed on: three Combo
    res, _ = go(content, [me(["t_quake", "t_fin"], stack_rules=copy.deepcopy(COMBO), ak={"earthshaker": 2})], foes(), spec, rounds=2, controllers=script(*plan))
    assert lost(res, "a") == pytest.approx(20.0 + 60.0)                              # up to its limit
    plain = (("ability", "t_each"), ("ability", "t_fin"))
    res, _ = go(content, [me(["t_each", "t_fin"], stack_rules=copy.deepcopy(COMBO))], foes(), spec, rounds=2, controllers=script(*plain))
    assert lost(res, "a") == pytest.approx(20.0 + 80.0)                              # an unmarked-for-once skill still builds on each blow, as before


def test_earthshaker_builds_for_an_area_skill_that_has_no_mark(content):
    spec = {"t_slam": ab("Test Slam", target="all_enemies"), "t_fin": ab("Test Finisher", stack_spend={"stack": "combo", "per_stack": 1.0, "count": "all"})}
    foes = [idle("a"), idle("b")]
    res, _ = go(content, [me(["t_slam", "t_fin"], stack_rules=copy.deepcopy(COMBO), ak={"earthshaker": 3})], foes, spec, rounds=2, controllers=script(("ability", "t_slam"), ("ability", "t_fin")))
    assert lost(res, "a") == pytest.approx(20.0 + 60.0)


def test_a_stack_scoped_to_area_skills_adds_for_each_stack_held_for_saturation(content):
    entry = {"key": "attack", "amount": 0.1, "applies_to": ("skill",), "delivery": (), "area": True, "stack": "saturation"}
    rules = {"saturation": {"max": 3, "hit": 0, "kill": 0, "heal": 0}}
    spec = {"t_hail": ab("Test Hail", target="all_enemies", stack_gain={"saturation": 1}, stack_cast=True)}
    res, _ = go(content, [me(["t_hail"], scoped=[entry], stack_rules=rules)], [idle()], spec, rounds=5)
    assert lost(res, "foe") == pytest.approx(20.0 + 22.0 + 24.0 + 26.0 + 26.0)


def test_a_holder_with_enough_combo_cannot_be_stunned_for_immovable(content):
    c = me([], ak={"immovable": 3}, stack_rules=copy.deepcopy(COMBO))
    c.stacks["combo"] = 3
    combat._apply_status(c, "stagger", 2, 1.0)
    assert "stagger" not in c.status
    c.stacks["combo"] = 2
    combat._apply_status(c, "stagger", 2, 1.0)
    assert "stagger" in c.status
    plain = me([])
    combat._apply_status(plain, "stagger", 2, 1.0)
    assert "stagger" in plain.status


def test_a_finisher_ignores_a_share_of_armour_for_colossal_strength(content):
    spec = {"t_fin": ab("Test Finisher", stack_spend={"stack": "combo", "per_stack": 1.0, "count": "all"}), "t_hit": ab("Test Hit")}
    foe = idle()
    foe.armour = 40.0
    res, _ = go(content, [me(["t_fin"], attack=100.0, ak={"finisher_pierce": 0.25}, stack_rules=copy.deepcopy(COMBO))], [foe], spec)
    assert lost(res, "foe") == pytest.approx(100.0 - 30.0)
    foe = idle()
    foe.armour = 40.0
    res, _ = go(content, [me(["t_hit"], attack=100.0, ak={"finisher_pierce": 0.25})], [foe], spec)
    assert lost(res, "foe") == pytest.approx(100.0 - 40.0)                          # only a finisher


# --- effect conditions -----------------------------------------------------------------------------------------------------------------------------------

def test_an_effect_that_asks_for_a_critical_blow_lands_only_on_one(content):
    spec = {"t_head": ab("Test Headshot", crit_sure=True, effects=[{"status": "stagger", "turns": 1, "if_crit": True}]), "t_plain": ab("Test Plain", effects=[{"status": "stagger", "turns": 1, "if_crit": True}])}
    foe = lambda: f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0)   # noqa: E731
    res, live = go(content, [me(["t_head"])], [foe()], spec)
    assert any("foe is staggered" in line for line in live["log"])
    res, live = go(content, [me(["t_plain"])], [foe()], spec)
    assert not any("foe is staggered" in line for line in live["log"])


def test_an_effect_that_asks_for_stacks_spent_lands_only_when_enough_were(content):
    spec = {"t_crush": ab("Test Crush", stack_spend={"stack": "combo", "per_stack": 0.4, "count": "all"}, effects=[{"status": "stagger", "turns": 1, "if_spent": 3}])}
    foe = lambda: f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0)   # noqa: E731
    for held, stunned in ((3, True), (5, True), (2, False), (0, False)):
        c = me(["t_crush"], stack_rules=copy.deepcopy(COMBO))
        c.stacks["combo"] = held
        res, live = go(content, [c], [foe()], spec)
        assert any("foe is staggered" in line for line in live["log"]) == stunned, held


# --- statuses: cover, hail, bullseye, and a storm that strikes every foe -------------------------------------------------------------------------------

def test_a_covering_archer_shoots_a_foe_that_strikes_a_front_row_ally(content):
    tank = f("tank", "party", hp=100000.0, attack=0.0, speed=2.0, row="front")
    archer = me([], attack=20.0, row="back", status={"cover": {"turns": 99, "amount": 0.5}})
    foe = f("foe", "foes", hp=100000.0, attack=5.0, speed=3.0)
    res, live = go(content, [tank, archer], [foe], rounds=6)
    on_tank = sum(1 for line in live["log"] if "foe's attack hits tank" in line)
    covers = [line for line in live["log"] if "covers tank" in line]
    assert on_tank > 0 and len(covers) == on_tank
    assert any("me's covering shot hits foe for 10.0" in line for line in live["log"])
    plain = me([], attack=20.0, row="back")
    res, live = go(content, [f("tank", "party", hp=100000.0, attack=0.0, speed=2.0, row="front"), plain], [f("foe", "foes", hp=100000.0, attack=5.0, speed=3.0)], rounds=6)
    assert not any("covering shot" in line for line in live["log"])


def test_a_hail_status_makes_a_single_target_skill_hit_every_other_foe_too(content):
    spec = {"t_jab": ab("Test Jab")}
    foes = [idle("a"), idle("b"), idle("c")]
    res, _ = go(content, [me(["t_jab"], status={"hail": {"turns": 9, "amount": 0.4}})], foes, spec)
    assert sorted(lost(res, k) for k in "abc") == pytest.approx([8.0, 8.0, 20.0])
    foes = [idle("a"), idle("b")]
    res, _ = go(content, [me(["t_jab"])], foes, spec)
    assert sorted(lost(res, k) for k in "ab") == pytest.approx([0.0, 20.0])


def test_a_bullseye_makes_a_ranged_skill_unable_to_miss_and_a_melee_skill_still_can(content):
    spec = {"t_bow": ab("Test Bow", delivery="ranged"), "t_stab": ab("Test Stab", delivery="melee")}
    miss = {"hit_min": 0.0, "hit_max": 0.0, "hit_base": 0.0}
    res, _ = go(content, [me(["t_bow"], status={"bullseye": {"turns": 9, "amount": 0.0}})], [idle()], spec, **miss)
    assert lost(res, "foe") == pytest.approx(20.0)
    res, _ = go(content, [me(["t_stab"], status={"bullseye": {"turns": 9, "amount": 0.0}})], [idle()], spec, **miss)
    assert lost(res, "foe") == 0.0
    res, _ = go(content, [me(["t_bow"])], [idle()], spec, **miss)
    assert lost(res, "foe") == 0.0


def test_a_storm_that_strikes_every_foe_comes_back_each_turn(content):
    plan = (("ability", "t_sun"), ("blow",), ("blow",))   # (the blows go to the first foe, so the second shows only the storm)
    spec = {"t_sun": ab("Test Sun", target="all_enemies", power=1.0, sure=True, storm={"turns": 3, "all": True})}
    res, _ = go(content, [me(["t_sun"])], [idle("a"), idle("b")], spec, rounds=3, controllers=script(*plan))
    assert lost(res, "b") == pytest.approx(60.0) and lost(res, "a") == pytest.approx(60.0 + 40.0)
    spec = {"t_sun": ab("Test Sun", target="all_enemies", power=1.0, sure=True, storm={"turns": 3})}
    res, _ = go(content, [me(["t_sun"])], [idle("a"), idle("b")], spec, rounds=3, controllers=script(*plan))
    assert lost(res, "a") + lost(res, "b") == pytest.approx(60.0 + 20.0 + 40.0)   # without `all` each follow-up picks one foe at random: the old storm


# --- the validator ----------------------------------------------------------------------------------------------------------------------------------------

def test_the_validator_checks_the_new_fields(content):
    c = copy.deepcopy(content)
    c.skills["iron_fists"]["weapon"] = "unarmed"
    c.skills["brawlers_grit"]["self_hp_below"] = 2
    c.skills["keep_distance"]["ally_front"] = "yes"
    c.skills["inner_focus"]["stack"] = {"name": "combo", "max": 5, "hold": -1}
    c.skills["iron_fists"]["stack"] = {"name": "combo", "max": 5, "fade": "sometimes"}
    c.abilities["jab"]["stack_cast"] = "yes"
    c.abilities["blot_out_the_sun"]["storm"] = {"turns": 3, "all": "yes"}
    c.abilities["headshot"]["effects"] = [{"status": "stagger", "turns": 1, "if_crit": "yes"}]
    c.abilities["jab"]["effects"] = [{"status": "stagger", "turns": 1, "if_spent": 2}]
    errors = "\n".join(validate(c))
    for needle in ("skill iron_fists: weapon", "skill brawlers_grit: weapon", "skill keep_distance: weapon", "skill inner_focus: a stack's fade", "skill iron_fists: a stack's fade", "ability jab: stack_cast",
                   "ability blot_out_the_sun: storm", "ability headshot: if_crit", "ability jab: if_spent"):
        assert needle in errors, needle
