"""G14 T21 (docs/CLASS_TREES_G14.md): what the Cleric trees need of the fight, tested with stub abilities.

Heals that restore more (Radiance, Blessed Hands), more to an ally nearly down (Shepherd), and leave a ward (Faithful Shield); a heal that jumps on to the most hurt allies (Prayer of Mending)
and one that makes every ally whole (Ascension); allies that mend at the start of their turns (Blessed Ground); allies that take less (Halo); a foe that takes more for each blow it strikes
(Penance); scopes for a foe below a share of its hit points (Sentence) and for a stack held (Zeal); and the Devotion stack, built by a heal or a smite and spent by a prayer. None of it is read
for a fighter who holds none of it."""
import copy
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight, stat_mod
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
DEVOTION = {"devotion": {"max": 5, "hit": 0, "kill": 0, "heal": 1}}


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def ab(label, **spec):
    return {"label": label, "kind": "damage", "type": "radiant", "stat": "WIS", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], **spec}


def heal(label, **spec):
    return ab(label, **{"kind": "heal", "type": "none", "target": "one_ally", **spec})


def go(content, party, foes, abilities=None, rounds=1, seed=1, controllers=None):
    live = {"log": []}
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    for aid, spec in (abilities or {}).items():
        c.abilities[aid] = {**spec, "id": aid}
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live, controllers=controllers or {})
    return res, live


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, armour=0.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "CON": 10.0, "WIS": 20.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def hurt(key, hp, max_hp=1000.0, **extra):
    c = f(key, "party", hp=max_hp, attack=0.0, speed=1.0, **extra)
    c.hp = hp
    return c


def idle(key="foe", hp=100000.0, **extra):
    extra.setdefault("status", {"asleep": {"turns": 99, "amount": 1.0}})
    return f(key, "foes", hp=hp, attack=0.0, speed=1.0, **extra)


def me(abilities, mp=1000.0, **extra):
    return f("me", "party", hp=1000.0, attack=10.0, speed=9.0, abilities=list(abilities), mp=mp, mp_max=1000.0, **extra)


def said(live, text):
    return any(text in line for line in live["log"])


def script(*steps):
    """A controller that plays the steps in order: (ability id, the key of who it is aimed at) or ("blow",); anything left is a blow at the first foe."""
    plan = list(steps)

    def play(actor, allies, enemies):
        step = plan.pop(0) if plan else ("blow",)
        everyone = {c.key: c for c in list(allies) + list(enemies)}
        first = sorted((e for e in enemies if e.hp > 0), key=lambda e: e.key)[0]
        if step[0] == "blow":
            return ("blow", first)
        return ("ability", step[0], everyone[step[1]] if len(step) > 1 else first)
    return {"me": play}


# --- heals --------------------------------------------------------------------------------------------------------------------------------------------

def test_a_heal_restores_more_with_heal_power(content):
    spec = {"t_heal": heal("Test Heal")}
    res, _ = go(content, [me(["t_heal"]), hurt("a", 100.0)], [idle()], spec, controllers=script(("t_heal", "a")))
    assert res.hp["a"] == pytest.approx(120.0)
    res, _ = go(content, [me(["t_heal"], ak={"heal_power": 0.5}), hurt("a", 100.0)], [idle()], spec, controllers=script(("t_heal", "a")))
    assert res.hp["a"] == pytest.approx(130.0)


def test_heal_power_does_not_touch_a_damage_ability(content):
    spec = {"t_hit": ab("Test Hit")}
    one, _ = go(content, [me(["t_hit"])], [idle()], spec, controllers=script(("t_hit",)))
    two, _ = go(content, [me(["t_hit"], ak={"heal_power": 0.5})], [idle()], spec, controllers=script(("t_hit",)))
    assert one.hp["foe"] == two.hp["foe"]


def test_shepherd_makes_a_heal_stronger_for_an_ally_below_thirty_percent(content):
    spec = {"t_heal": heal("Test Heal")}
    res, _ = go(content, [me(["t_heal"], ak={"shepherd": 0.3}), hurt("a", 200.0)], [idle()], spec, controllers=script(("t_heal", "a")))
    assert res.hp["a"] == pytest.approx(226.0)
    res, _ = go(content, [me(["t_heal"], ak={"shepherd": 0.3}), hurt("a", 500.0)], [idle()], spec, controllers=script(("t_heal", "a")))
    assert res.hp["a"] == pytest.approx(520.0)


def test_a_heal_leaves_a_ward_with_heal_ward(content):
    spec = {"t_heal": heal("Test Heal")}
    ally = hurt("a", 100.0)
    go(content, [me(["t_heal"], ak={"heal_ward": 0.2}), ally], [idle()], spec, controllers=script(("t_heal", "a")))
    assert ally.status["shield"]["amount"] == pytest.approx(4.0)
    ally = hurt("a", 100.0)
    go(content, [me(["t_heal"]), ally], [idle()], spec, controllers=script(("t_heal", "a")))
    assert "shield" not in ally.status


def test_a_heal_that_jumps_reaches_the_most_hurt_of_the_others(content):
    spec = {"t_jump": heal("Test Jump", heal_jump=2)}
    party = [me(["t_jump"]), hurt("a1", 100.0), hurt("a2", 200.0), hurt("a3", 300.0), hurt("a4", 400.0)]
    res, _ = go(content, party, [idle()], spec, controllers=script(("t_jump", "a4")))
    assert res.hp["a4"] == pytest.approx(420.0) and res.hp["a1"] == pytest.approx(120.0) and res.hp["a2"] == pytest.approx(220.0)
    assert res.hp["a3"] == pytest.approx(300.0)


def test_a_heal_that_makes_every_ally_whole(content):
    spec = {"t_full": heal("Test Full", target="all_allies", heal_full=True)}
    res, _ = go(content, [me(["t_full"]), hurt("a", 10.0), hurt("b", 400.0)], [idle()], spec, controllers=script(("t_full",)))
    assert res.hp["a"] == pytest.approx(1000.0) and res.hp["b"] == pytest.approx(1000.0)


def test_allies_mend_at_the_start_of_their_turns_with_ally_regen(content):
    ally = hurt("a", 500.0)
    res, live = go(content, [me([], ak={"ally_regen": 0.1}), ally], [idle()])
    assert res.hp["a"] == pytest.approx(600.0)
    assert said(live, "from the blessed ground")
    res, _ = go(content, [me([]), hurt("a", 500.0)], [idle()])
    assert res.hp["a"] == pytest.approx(500.0)


def test_halo_makes_every_ally_take_less(content):
    def taken(halo):
        party = [me([], ak={"halo": halo} if halo else {}), f("a", "party", attack=0.0, speed=1.0)]
        foe = f("foe", "foes", hp=100000.0, attack=100.0, speed=20.0)
        res, _ = go(content, party, [foe])
        return 2000.0 - res.hp["me"] - res.hp["a"]
    plain, haloed = taken(0.0), taken(0.1)
    assert plain > 0 and haloed == pytest.approx(plain * 0.9)


# --- Penance ------------------------------------------------------------------------------------------------------------------------------------------

def test_a_foe_under_penance_takes_more_for_each_blow_it_strikes(content):
    spec = {"t_hit": ab("Test Hit")}

    def lost(rounds, status):
        victim = f("foe", "foes", hp=100000.0, attack=1.0, speed=1.0, status=status)
        res, _ = go(content, [me(["t_hit"]), f("tank", "party", attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})], [victim], spec, rounds=rounds, controllers=script(*[("t_hit",)] * rounds))
        return 100000.0 - res.hp["foe"]
    held = {"penance": {"turns": 9, "amount": 0.1}}
    assert lost(3, {}) == pytest.approx(60.0)
    # each blow the foe strikes adds 10% to what it takes: 20, then 20 x 1.1 after one blow, then 20 x 1.2 after two
    assert lost(3, held) == pytest.approx(20.0 + 22.0 + 24.0)


# --- scopes ---------------------------------------------------------------------------------------------------------------------------------------------

def test_a_foe_hp_scope_counts_only_against_a_foe_below_the_share():
    entry = {"key": "attack", "amount": 0.25, "applies_to": (), "delivery": (), "foe_hp_below": 0.5}
    holder = f("h", "party", scoped=[entry])
    healthy, weak = f("a", "foes"), f("b", "foes")
    weak.hp = 400.0
    assert stat_mod(holder, "attack", "skill", "melee", "radiant", healthy) == 0
    assert stat_mod(holder, "attack", "skill", "melee", "radiant", weak) == pytest.approx(0.25)
    assert stat_mod(holder, "attack", "skill", "melee", "radiant") == 0   # no foe named


def test_a_stack_scope_counts_only_while_the_stack_is_held():
    entry = {"key": "attack", "amount": 0.1, "applies_to": ("skill",), "delivery": (), "with_stack": "devotion"}
    holder = f("h", "party", scoped=[entry])
    assert stat_mod(holder, "attack", "skill") == 0
    holder.stacks["devotion"] = 1
    assert stat_mod(holder, "attack", "skill") == pytest.approx(0.1)
    assert stat_mod(holder, "attack", "blow") == 0


# --- Devotion ------------------------------------------------------------------------------------------------------------------------------------------

def test_a_heal_builds_devotion_and_a_prayer_spends_it(content):
    spec = {"t_heal": heal("Test Heal"), "t_prayer": heal("Test Prayer", target="all_allies", stack_spend={"stack": "devotion", "per_stack": 0.1, "count": "all"})}
    ally = hurt("a", 100.0)
    one, live = go(content, [me(["t_heal", "t_prayer"], stack_rules=DEVOTION), ally], [idle()], spec, rounds=1, controllers=script(("t_heal", "a")))
    plain, _ = go(content, [me(["t_prayer"], stack_rules=DEVOTION), hurt("a", 100.0)], [idle()], spec, controllers=script(("t_prayer",)))
    three, live = go(content, [me(["t_heal", "t_prayer"], stack_rules=DEVOTION), hurt("a", 100.0)], [idle()], spec, rounds=3,
                     controllers=script(("t_heal", "a"), ("t_heal", "a"), ("t_prayer",)))
    assert plain.hp["a"] == pytest.approx(120.0)
    assert three.hp["a"] == pytest.approx(100.0 + 20.0 + 20.0 + 20.0 * 1.2)
    assert said(live, "spends its devotion stacks")


def test_a_smite_marked_with_stack_gain_builds_devotion_only_for_who_has_the_rule(content):
    spec = {"t_smite": ab("Test Smite", stack_gain={"devotion": 1}), "t_wrath": ab("Test Wrath", target="all_enemies", stack_spend={"stack": "devotion", "per_stack": 0.15, "count": "all"})}
    rule = {"devotion": {"max": 5, "hit": 0, "kill": 0, "heal": 0}}
    wrath, _ = go(content, [me(["t_wrath"], stack_rules=rule)], [idle()], spec, controllers=script(("t_wrath",)))
    both, live = go(content, [me(["t_smite", "t_wrath"], stack_rules=rule)], [idle()], spec, rounds=2, controllers=script(("t_smite",), ("t_wrath",)))
    smite_only, _ = go(content, [me(["t_smite"], stack_rules=rule)], [idle()], spec, controllers=script(("t_smite",)))
    extra = (100000.0 - both.hp["foe"]) - (100000.0 - smite_only.hp["foe"])
    assert extra == pytest.approx((100000.0 - wrath.hp["foe"]) * 1.15)
    none, _ = go(content, [me(["t_smite", "t_wrath"])], [idle()], spec, rounds=2, controllers=script(("t_smite",), ("t_wrath",)))
    assert (100000.0 - none.hp["foe"]) == pytest.approx((100000.0 - smite_only.hp["foe"]) + (100000.0 - wrath.hp["foe"]))   # no rule, no stack: the wrath is plain


# --- nothing happens for a fighter who holds none of it ---------------------------------------------------------------------------------------------------

def test_none_of_it_is_read_by_a_fighter_who_holds_none_of_it(content):
    spec = {"t_heal": heal("Test Heal"), "t_hit": ab("Test Hit")}
    res, live = go(content, [me(["t_heal", "t_hit"]), hurt("a", 100.0)], [idle()], spec, rounds=2, controllers=script(("t_heal", "a"), ("t_hit",)))
    assert res.hp["a"] == pytest.approx(120.0)
    assert not said(live, "blessed ground") and not said(live, "warded by")


def test_the_new_fields_are_validated(content):
    assert validate(content) == []
    c = copy.deepcopy(content)
    c.skills["sentence"]["foe_hp_below"] = 1.5
    c.skills["zeal"]["with_stack"] = "glory"
    c.abilities["prayer_of_mending"]["heal_jump"] = 0
    c.abilities["healing_light"]["heal_full"] = True
    errors = validate(c)
    for needle in ("sentence", "zeal", "prayer_of_mending", "healing_light"):
        assert any(needle in e for e in errors), needle
