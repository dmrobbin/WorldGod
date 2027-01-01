"""G14 T18 (docs/CLASS_TREES_G14.md): what the Rogue tree needs of the fight, tested with stub abilities.

An opening skill that is always a critical blow (Ambush), a status that makes a skill poison (Envenom), a skill that cannot miss and is a critical blow (Feint), ranged skills that are
critical blows (Steady Breath), dodge after a skill (Hit and Run), hiding again after a kill (Vanishing Lord), starting hidden (Shadow Lord's Veil), a bonus against the foe last hit
(Hunter's Mark), a free ranged skill after a melee one (Skirmish Shot), a bonus against a foe that has attacked (Read the Blade), a bonus after a quiet turn (Patient Hunter), ranged
skills that ignore armour and ward (Long Shot), a floor for counters (Riposte Perfected), scoped bonuses that count only while hidden or against a foe that aimed at the holder (Twilight,
Measure), a kill under a share of hit points (Death Mark), a bleed only from hiding (Shadow Strike), blows counted as from hiding (Shadow Dance), an ability that ignores armour
(Piercing Arrow) and the duel (Perfect Duel). None of it is read for a fighter who holds none of it (the digest tests keep the old fights)."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, fight, opener_ok, spell_cost, stat_mod
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def ab(label, **spec):
    return {"label": label, "kind": "damage", "type": "piercing", "power": 1.0, "target": "one_enemy", "mp": 0, "effects": [], **spec}


def go(content, party, foes, abilities=None, rounds=1, seed=1, **combat_cfg):
    live = {"log": []}
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0, **combat_cfg})
    for aid, spec in (abilities or {}).items():
        c.abilities[aid] = {**spec, "id": aid}
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live)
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


def crits(live):
    return sum(1 for line in live["log"] if "critical attack" in line)


# --- the opener, forced crits --------------------------------------------------------------------------------------------------------------------------

def test_an_opener_is_used_on_the_first_turn_and_never_after(content):
    spec = {"t_amb": ab("Test Ambush", power=1.5, opener=True, crit_sure=True)}
    res, live = go(content, [me(["t_amb"], crit_damage=0.5)], [idle()], spec, rounds=3)
    assert lost(res, "foe") == pytest.approx(20.0 * 1.5 * 1.5 + 20.0 + 20.0) and crits(live) == 1   # a critical Ambush, then plain blows


def test_an_opener_needs_a_first_turn_or_cover(content):
    spec = ab("Test Ambush", opener=True)
    c = me(["t_amb"])
    c.turns = 3
    assert not opener_ok(c, spec)
    c.status["hidden"] = {"turns": 2, "amount": 0.0}
    assert opener_ok(c, spec)
    c.status.clear()
    c.turns = 1
    assert opener_ok(c, spec) and opener_ok(c, ab("Plain"))


def test_a_crit_sure_skill_is_a_critical_blow_with_no_chance_needed(content):
    spec = {"t_sure": ab("Test Sure", crit_sure=True), "t_plain": ab("Test Plain")}
    res, live = go(content, [me(["t_sure"], crit_damage=0.5)], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(30.0) and crits(live) == 1
    res, live = go(content, [me(["t_plain"], crit_damage=0.5)], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0) and crits(live) == 0


def test_feint_makes_the_next_skill_a_sure_critical_blow_and_is_used_up(content):
    spec = {"t_jab": ab("Test Jab")}
    res, live = go(content, [me(["t_jab"], crit_damage=0.5, status={"feint": {"turns": 9, "amount": 0.0}})], [idle()], spec, rounds=2)
    assert lost(res, "foe") == pytest.approx(30.0 + 20.0) and crits(live) == 1


def test_a_missing_skill_is_made_sure_by_a_feint(content):
    spec = {"t_jab": ab("Test Jab")}
    kw = dict(hit_min=0.0, hit_max=0.0, hit_base=0.0)
    res, live = go(content, [me(["t_jab"])], [idle()], spec, **kw)
    assert lost(res, "foe") == pytest.approx(0.0)
    res, live = go(content, [me(["t_jab"], status={"feint": {"turns": 9, "amount": 0.0}})], [idle()], spec, **kw)
    assert lost(res, "foe") == pytest.approx(20.0)


def test_steady_breath_makes_ranged_skills_critical_and_not_melee_ones(content):
    spec = {"t_bow": ab("Test Bow", delivery="ranged"), "t_stab": ab("Test Stab", delivery="melee")}
    held = lambda: {"crit_sure": {"turns": 9, "amount": 0.0}}   # noqa: E731
    res, live = go(content, [me(["t_bow"], crit_damage=0.5, status=held())], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(30.0)
    res, live = go(content, [me(["t_stab"], crit_damage=0.5, status=held())], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0)


# --- poison, dodge, hiding ---------------------------------------------------------------------------------------------------------------------------

def test_an_envenomed_skill_poisons_what_it_hits_and_a_plain_blow_does_not(content):
    spec = {"t_jab": ab("Test Jab")}
    res, live = go(content, [me(["t_jab"], status={"envenom": {"turns": 9, "amount": 0.0}})], [idle()], spec)
    assert any("is poisoned by" in line for line in live["log"])
    res, live = go(content, [me(["t_jab"])], [idle()], spec)
    assert not any("poisoned" in line for line in live["log"])
    res, live = go(content, [me([], status={"envenom": {"turns": 9, "amount": 0.0}})], [idle()])
    assert not any("poisoned" in line for line in live["log"])


def test_a_skill_gives_dodge_until_the_next_turn_for_hit_and_run(content):
    spec = {"t_jab": ab("Test Jab")}
    foe = f("foe", "foes", hp=100000.0, attack=10.0, speed=1.0)
    res, live = go(content, [me(["t_jab"], skill_dodge=1.0)], [foe], spec, rounds=3)   # a dodge of 100%: nothing gets through while it lasts
    assert any("dodges" in line for line in live["log"])
    foe = f("foe", "foes", hp=100000.0, attack=10.0, speed=1.0)
    res2, live2 = go(content, [me(["t_jab"])], [foe], spec, rounds=3)
    assert res.hp["me"] > res2.hp["me"]


def test_a_fighter_with_veil_starts_the_fight_hidden(content):
    res, live = go(content, [me([], start_hidden=True)], [idle()])
    assert any("begins the fight in hiding" in line for line in live["log"])
    res, live = go(content, [me([])], [idle()])
    assert not any("hiding" in line for line in live["log"])


def test_a_skill_that_fells_a_foe_hides_its_user_for_vanishing_lord(content):
    spec = {"t_kill": ab("Test Kill", power=50.0)}
    res, live = go(content, [me(["t_kill"], kill_hide=True)], [idle("a", hp=100.0), idle("b")], spec)
    assert any("slips back into the shadows" in line for line in live["log"])
    res, live = go(content, [me(["t_kill"])], [idle("a", hp=100.0), idle("b")], spec)
    assert not any("shadows" in line for line in live["log"])


# --- foes last hit, read, patient, chain -------------------------------------------------------------------------------------------------------------

def test_skills_do_more_to_the_foe_last_hit_for_hunters_mark(content):
    spec = {"t_jab": ab("Test Jab")}
    res, live = go(content, [me(["t_jab"], focus_last=0.1)], [idle()], spec, rounds=2)
    assert lost(res, "foe") == pytest.approx(20.0 + 22.0)
    res, live = go(content, [me(["t_jab"])], [idle()], spec, rounds=2)
    assert lost(res, "foe") == pytest.approx(40.0)


def test_the_next_skill_on_a_foe_that_attacked_does_more_for_read_the_blade(content):
    spec = {"t_jab": ab("Test Jab")}
    foe = lambda: f("foe", "foes", hp=100000.0, attack=1.0, speed=1.0)   # noqa: E731
    res, live = go(content, [me(["t_jab"], read_blade=0.2)], [foe()], spec, rounds=2)
    assert lost(res, "foe") == pytest.approx(20.0 + 24.0)                  # round 1: it had not attacked yet; round 2: it had
    res, live = go(content, [me(["t_jab"])], [foe()], spec, rounds=2)
    assert lost(res, "foe") == pytest.approx(40.0)
    res, live = go(content, [me(["t_jab"], read_blade=0.2)], [idle()], spec, rounds=2)
    assert lost(res, "foe") == pytest.approx(40.0)                         # a foe that never attacks is never read


def test_a_ranged_skill_after_a_turn_with_no_attack_does_more_for_patient_hunter(content):
    spec = {"t_bow": ab("Test Bow", delivery="ranged", power=1.0),
            "t_wait": {"label": "Test Wait", "kind": "buff", "type": "none", "stat": "STR", "scale": 100.0, "target": "self", "mp": 0, "effects": [{"status": "dodge_up", "turns": 9, "amount": 0.1}]}}
    res, live = go(content, [me(["t_wait", "t_bow"], patient=0.3, stats={"STR": 10.0})], [idle()], spec, rounds=3)
    assert lost(res, "foe") == pytest.approx(26.0 + 20.0)                  # turn 1 waits; turn 2 shoots after a quiet turn (+30%); turn 3 shoots after an attack
    res, live = go(content, [me(["t_wait", "t_bow"], stats={"STR": 10.0})], [idle()], spec, rounds=3)
    assert lost(res, "foe") == pytest.approx(40.0)


def test_a_ranged_skill_right_after_a_melee_skill_costs_no_mana_for_skirmish_shot(content):
    bow, stab = ab("Bow", delivery="ranged", mp=4), ab("Stab", delivery="melee", mp=4)
    c = me([], chain_free=True)
    assert spell_cost(c, bow) == 4
    c.last_skill_delivery = "melee"
    assert spell_cost(c, bow) == 0 and spell_cost(c, stab) == 4
    c.last_skill_delivery = "ranged"
    assert spell_cost(c, bow) == 4
    plain = me([])
    plain.last_skill_delivery = "melee"
    assert spell_cost(plain, bow) == 4


# --- armour, counters, scopes ------------------------------------------------------------------------------------------------------------------------

def test_ranged_skills_ignore_a_share_of_armour_and_a_melee_skill_does_not(content):
    spec = {"t_bow": ab("Test Bow", delivery="ranged"), "t_stab": ab("Test Stab", delivery="melee")}
    foe = idle()
    foe.armour = 10.0
    res, live = go(content, [me(["t_bow"], ranged_pierce=0.5)], [foe], spec)
    assert lost(res, "foe") == pytest.approx(15.0)
    foe = idle()
    foe.armour = 10.0
    res, live = go(content, [me(["t_stab"], ranged_pierce=0.5)], [foe], spec)
    assert lost(res, "foe") == pytest.approx(10.0)


def test_an_ability_with_pierce_ignores_that_share_of_armour(content):
    spec = {"t_arrow": ab("Test Arrow", pierce=1.0)}
    foe = idle()
    foe.armour = 10.0
    res, live = go(content, [me(["t_arrow"])], [foe], spec)
    assert lost(res, "foe") == pytest.approx(20.0)


def test_counters_deal_at_least_the_floor_and_may_crit(content):
    import re
    held = lambda: {"counter": {"turns": 9, "amount": 0.5, "on": "both"}}   # noqa: E731
    attacker = lambda: f("foe", "foes", hp=100000.0, attack=5.0, speed=1.0)   # noqa: E731

    def counters(**extra):
        res, live = go(content, [me([], attack=20.0, status=held(), **extra)], [attacker()], rounds=3)
        return [float(m.group(1)) for line in live["log"] for m in [re.search(r"strikes back at foe for ([0-9]+\.[0-9])", line)] if m]
    assert counters() and set(counters()) == {10.0}                       # 50% of 20
    floored = counters(counter_floor=1.2, crit_damage=0.5)
    assert floored and all(x >= 24.0 for x in floored)                    # at least 120% of 20, and a counter may now be a critical blow


def test_a_scope_that_asks_for_cover_counts_only_while_hidden(content):
    entry = {"key": "crit_damage", "amount": 0.2, "applies_to": ("skill",), "delivery": (), "self_has": ("hidden",)}
    c = me([], scoped=[entry])
    assert stat_mod(c, "crit_damage", "skill") == 0.0
    c.status["hidden"] = {"turns": 2, "amount": 0.0}
    assert stat_mod(c, "crit_damage", "skill") == pytest.approx(0.2)
    c.status.clear()
    c.act["hidden"] = True   # (Shadow Dance: the blow counts as from hiding)
    assert stat_mod(c, "crit_damage", "skill") == pytest.approx(0.2)


def test_a_scope_that_asks_for_a_foe_that_aimed_at_the_holder(content):
    entry = {"key": "crit_damage", "amount": 0.1, "applies_to": (), "delivery": (), "aimed_at_me": True}
    c = me([], scoped=[entry])
    foe = idle()
    assert stat_mod(c, "crit_damage", "skill", None, None, foe) == 0.0
    foe.last_aim = "me"
    assert stat_mod(c, "crit_damage", "skill", None, None, foe) == pytest.approx(0.1)
    foe.last_aim = "someone else"
    assert stat_mod(c, "crit_damage", "skill", None, None, foe) == 0.0


def test_blows_counted_as_from_hiding_get_the_hidden_scope(content):
    entry = {"key": "crit_damage", "amount": 1.0, "applies_to": ("skill",), "delivery": (), "self_has": ("hidden",)}
    spec = {"t_dance": ab("Test Dance", crit_sure=True, from_hiding=True), "t_plain": ab("Test Plain", crit_sure=True)}
    res, live = go(content, [me(["t_dance"], crit_damage=0.5, scoped=[entry])], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0 * 2.5)
    res, live = go(content, [me(["t_plain"], crit_damage=0.5, scoped=[entry])], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0 * 1.5)


# --- slay, bleed from hiding, the duel -----------------------------------------------------------------------------------------------------------------

def test_a_foe_under_the_share_is_killed_outright_and_one_above_it_is_not(content):
    spec = {"t_mark": ab("Test Mark", power=3.0, slay=0.25)}
    weak = idle(hp=100.0)
    weak.hp = 20.0
    weak.armour = 50.0
    res, live = go(content, [me(["t_mark"])], [weak], spec)
    assert res.hp["foe"] <= 0 and any("nearly spent" in line for line in live["log"])
    strong = idle(hp=100.0)
    strong.hp = 80.0
    res, live = go(content, [me(["t_mark"])], [strong], spec)
    assert res.hp["foe"] == pytest.approx(80.0 - 60.0) and not any("nearly spent" in line for line in live["log"])


def test_a_bleed_that_asks_for_cover_lands_only_from_hiding(content):
    spec = {"t_strike": ab("Test Strike", effects=[{"status": "bleed", "turns": 2, "amount": 3, "if_hidden": True}])}
    res, live = go(content, [me(["t_strike"], status={"hidden": {"turns": 2, "amount": 0.0}})], [idle()], spec)
    assert any("is bleed" in line for line in live["log"])
    res, live = go(content, [me(["t_strike"])], [idle()], spec)
    assert not any("is bleed" in line for line in live["log"])


def duel_spec():
    return {"t_duel": {"label": "Test Duel", "kind": "debuff", "type": "none", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "sure": True,
                       "effects": [{"status": "vulnerable", "turns": 5, "amount": 0.5}], "duel": {"turns": 5}}}


def test_in_a_duel_the_pair_strike_only_each_other_and_the_foe_takes_more(content):
    a = f("a", "foes", hp=100000.0, attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})
    b = f("b", "foes", hp=100000.0, attack=10.0, speed=5.0)
    res, live = go(content, [me(["t_duel"], attack=20.0)], [a, b], duel_spec(), rounds=3)
    assert any("bound in a duel" in line for line in live["log"])
    assert res.hp["me"] == pytest.approx(1000.0)                          # b cannot reach it
    assert 100000.0 - res.hp["b"] == 0.0                                    # nor can it be reached
    assert 100000.0 - res.hp["a"] == pytest.approx(2 * 20.0 * 1.5)       # two blows, 50% more each


def test_a_duel_ends_when_one_of_the_pair_falls(content):
    a = f("a", "foes", hp=10.0, attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})
    b = f("b", "foes", hp=100000.0, attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})
    res, live = go(content, [me(["t_duel"], attack=20.0)], [a, b], duel_spec(), rounds=4)
    assert res.hp["a"] <= 0 and 100000.0 - res.hp["b"] > 0


def test_an_ability_that_reaches_all_enemies_leaves_out_a_foe_in_a_duel_with_another(content):
    spec = {**duel_spec(), "t_all": ab("Test All", target="all_enemies", power=1.0)}
    a = f("a", "foes", hp=100000.0, attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})
    b = f("b", "foes", hp=100000.0, attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})
    res, live = go(content, [me(["t_duel"], attack=20.0)], [a, b], spec, rounds=1)
    assert 100000.0 - res.hp["b"] == 0.0


# --- the validator ------------------------------------------------------------------------------------------------------------------------------------

def test_the_validator_accepts_the_new_fields_and_refuses_bad_ones(content):
    assert [e for e in validate(content) if "ability" in e or "skill" in e] == []

    def bad(aid, **spec):
        c = copy.deepcopy(content)
        c.abilities[aid] = {**ab("X"), **spec, "id": aid}
        return [e for e in validate(c) if aid in e]
    assert bad("t_a", opener="yes") and bad("t_b", crit_sure=1) and bad("t_c", pierce=2.0) and bad("t_d", slay=1.0) and bad("t_e", duel={"turns": 0})
    assert bad("t_f", effects=[{"status": "bleed", "turns": 1, "amount": 1, "if_hidden": "yes"}])
    assert not bad("t_g", opener=True, crit_sure=True, pierce=1.0, slay=0.25)
    c = copy.deepcopy(content)
    c.skills["footwork"] = {**c.skills["footwork"], "self_has": ["not_a_status"]}
    assert [e for e in validate(c) if "self_has" in e]
