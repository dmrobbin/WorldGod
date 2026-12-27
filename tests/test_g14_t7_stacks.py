"""G14 T7 (docs/CLASS_TREES_G14.md, E3): stacks. One counter a name on a fighter (`stacks`), built by the passives' `stack_rules` (a gain for a landed blow, a kill and a
heal, and a most), built also by a skill's `stack_gain`, spent by a finisher's `stack_spend`, read by a passive's `per_stack`, shown on the tape, and gone when the
fight ends. Each against a stub fight. No content uses any of it yet, so a fighter with no stack rule fights exactly as before."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.character import initialise
from worldgod.combat import Combatant, fight, gain_stacks, spend_share, stat_mod, strike_estimate
from worldgod.content import build_world, load_content, validate_content as validate
from worldgod.model import NPC

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
COMBO = {"combo": {"max": 5, "hit": 1, "kill": 0, "heal": 0}}


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def sure(content, rounds=1):
    """The content with no spread in damage, no base crit, and a blow that always finds its mark; and the stub abilities the tests use."""
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    c.abilities["t_jab"] = {"label": "Test Jab", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [],
                            "stack_gain": {"combo": 2}}
    c.abilities["t_finish"] = {"label": "Test Finisher", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [],
                               "stack_spend": {"stack": "combo", "per_stack": 0.5}}
    c.abilities["t_finish2"] = {"label": "Test Finisher Two", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [],
                                "stack_spend": {"stack": "combo", "per_stack": 0.5, "count": 2}}
    c.abilities["t_mend"] = {"label": "Test Mend", "kind": "heal", "stat": "WIS", "scale": 1.0, "target": "one_ally", "mp": 0, "effects": []}
    c.abilities["t_mend_spend"] = {"label": "Test Prayer", "kind": "heal", "stat": "WIS", "scale": 1.0, "target": "one_ally", "mp": 0, "effects": [],
                                   "stack_spend": {"stack": "combo", "per_stack": 0.1}}
    return c


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "WIS": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def run(content, party, foes, rounds=1, seed=1):
    live = {"log": []}
    res = fight(sure(content, rounds), random.Random(seed), party, foes, can_flee=False, live=live)
    return res, live["events"]


def held(events, key="me", name="combo"):
    """What the tape says the fighter held after each of its turns."""
    return [next(s["n"] for s in e["actor_after"]["stacks"] if s["name"] == name) for e in events if e["type"] == "turn" and e["actor"] == key]


# --- gain ------------------------------------------------------------------------------------------------------------------------------

def test_a_landed_blow_builds_a_stack_up_to_the_most(content):
    me = f("me", "party", speed=9.0, stack_rules=copy.deepcopy(COMBO))
    _, events = run(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=7)
    assert held(events) == [1, 2, 3, 4, 5, 5, 5]


def test_a_blow_that_misses_builds_nothing(content):
    c = sure(content, 3)
    c.config["combat"].update({"hit_min": 0.0, "hit_max": 1.0, "hit_base": 0.0})
    live = {"log": []}
    me = f("me", "party", speed=9.0, stack_rules=copy.deepcopy(COMBO))
    fight(c, random.Random(1), [me], [f("foe", "foes", speed=1.0, attack=0.0)], can_flee=False, live=live)
    assert held(live["events"]) == [0, 0, 0]


def test_a_kill_builds_the_stacks_a_kill_gives(content):
    rules = {"bloodlust": {"max": 10, "hit": 1, "kill": 3, "heal": 0}}
    me = f("me", "party", speed=9.0, stack_rules=rules)
    foe = f("foe", "foes", hp=15.0, speed=1.0, attack=0.0)   # two blows of 10: the second one kills
    _, events = run(content, [me], [foe], rounds=4)
    assert held(events, name="bloodlust") == [1, 5]   # one for the first hit; one for the second and three for the kill
    # a kill it did not make builds nothing: the foe fell to a bleed
    me = f("me", "party", speed=9.0, attack=0.0, stack_rules=copy.deepcopy(rules))
    dying = f("foe", "foes", hp=2.0, speed=1.0, attack=0.0, status={"bleed": {"turns": 5, "amount": 5.0}})
    _, events = run(content, [me], [dying], rounds=3)
    assert dying.hp <= 0 and all(n <= 1 for n in held(events, name="bloodlust"))


def test_a_heal_builds_the_stacks_a_heal_gives(content):
    rules = {"devotion": {"max": 5, "hit": 0, "kill": 0, "heal": 2}}
    me = f("me", "party", speed=9.0, hp=1000.0, abilities=["t_mend"], stack_rules=rules)
    ally = f("ally", "party", hp=100.0, speed=2.0, attack=0.0)
    ally.hp = 40.0
    foe = f("foe", "foes", speed=1.0, attack=0.0)
    _, events = run(content, [me, ally], [foe], rounds=1)
    assert held(events, name="devotion") == [2]


def test_a_skill_marked_to_build_a_stack_builds_it_on_top_of_the_blow(content):
    me = f("me", "party", speed=9.0, abilities=["t_jab"], stack_rules=copy.deepcopy(COMBO))
    _, events = run(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=2)
    assert held(events)[0] == 3   # one for the landed hit and two for the jab's own mark


def test_a_stack_nobody_can_build_is_not_built_and_a_fighter_without_rules_shows_none(content):
    me = f("me", "party", speed=9.0, abilities=["t_jab"])
    _, events = run(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=2)
    assert all("stacks" not in e["actor_after"] for e in events if e["type"] == "turn")
    assert all("stacks" not in x for x in events[0]["fighters"]) and not me.stacks


# --- spend -----------------------------------------------------------------------------------------------------------------------------

def test_a_finisher_spends_every_stack_and_hits_harder_for_each(content):
    me = f("me", "party", speed=9.0, abilities=["t_finish"], stack_rules=copy.deepcopy(COMBO), stacks={"combo": 4})
    foe = f("foe", "foes", speed=1.0, attack=0.0)
    res, events = run(content, [me], [foe], rounds=1)
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0 * (1 + 4 * 0.5))
    assert held(events) == [1]   # all four spent, then the landed hit builds one
    assert any("spends its combo stacks for 200% more" in line for line in res.log)


def test_a_finisher_with_a_count_spends_only_that_many(content):
    me = f("me", "party", speed=9.0, abilities=["t_finish2"], stack_rules=copy.deepcopy(COMBO), stacks={"combo": 4})
    res, events = run(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0 * (1 + 2 * 0.5)) and held(events) == [3]   # 4 - 2 + 1
    few = f("me", "party", speed=9.0, abilities=["t_finish2"], stack_rules=copy.deepcopy(COMBO), stacks={"combo": 1})
    res, _ = run(content, [few], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0 * 1.5)


def test_a_finisher_with_nothing_to_spend_is_a_plain_hit(content):
    me = f("me", "party", speed=9.0, abilities=["t_finish"], stack_rules=copy.deepcopy(COMBO))
    res, _ = run(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0) and not any("spends" in line for line in res.log)


def test_a_heal_can_spend_stacks_too(content):
    me = f("me", "party", speed=9.0, abilities=["t_mend_spend"], stack_rules=copy.deepcopy(COMBO), stacks={"combo": 5})
    ally = f("ally", "party", hp=1000.0, speed=2.0, attack=0.0)
    ally.hp = 100.0
    run(content, [me, ally], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert ally.hp == pytest.approx(100.0 + 10.0 * 1.5, abs=1.01)   # the heal is the WIS of 10 times 1.5 (the foe's blow may take its 1 hit point back)
    assert me.stacks == {}


def test_the_estimate_counts_the_stacks_a_finisher_would_spend(content):
    c = sure(content)
    cfg = c.config["combat"]
    me = f("me", "party", stack_rules=copy.deepcopy(COMBO), stacks={"combo": 4})
    spec = c.abilities["t_finish"]
    assert spend_share(me, spec) == pytest.approx(2.0) and me.stacks == {"combo": 4}   # asking spends nothing
    power = combat.ability_power(me, spec) * (1 + spend_share(me, spec))
    assert strike_estimate(cfg, me, f("foe", "foes"), power, "slashing")["lo"] == 30
    me.abilities, me.mp, me.mp_max = ["t_finish", "t_mend_spend"], 5.0, 5.0
    views = {v["id"]: v for v in combat.ability_views(c.abilities, me, [me], [f("foe", "foes")], cfg)}
    assert views["t_finish"]["estimate"]["foe"]["lo"] == 30                       # the player sees the finisher's price paid
    assert views["t_mend_spend"]["heal"] == round(10.0 * (1 + 0.1 * 4))


# --- per stack -------------------------------------------------------------------------------------------------------------------------

def test_a_per_stack_bonus_counts_once_for_each_stack_held():
    me = f("me", "party", scoped=[{"key": "armour", "amount": 0.03, "applies_to": (), "delivery": (), "stack": "combo"}], stack_rules=copy.deepcopy(COMBO))
    assert stat_mod(me, "armour", "blow", "melee") == 0.0
    gain_stacks(me, "combo", 4)
    assert stat_mod(me, "armour", "blow", "melee") == pytest.approx(0.12)
    gain_stacks(me, "combo", 9)
    assert me.stacks["combo"] == 5 and stat_mod(me, "armour", "blow", "melee") == pytest.approx(0.15)


def test_a_per_stack_attack_bonus_raises_the_blow_as_the_stacks_build(content):
    me = f("me", "party", speed=9.0, stack_rules=copy.deepcopy(COMBO), scoped=[{"key": "attack", "amount": 0.1, "applies_to": (), "delivery": (), "stack": "combo"}])
    res, events = run(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=3)
    # blow one: no stacks yet (10); blow two: one stack (11); blow three: two stacks (12)
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0 + 11.0 + 12.0)


# --- decay, display, dice ---------------------------------------------------------------------------------------------------------------

def test_stacks_are_gone_when_the_fight_ends(content):
    me = f("me", "party", speed=9.0, stack_rules=copy.deepcopy(COMBO))
    foe = f("foe", "foes", hp=15.0, speed=1.0, attack=0.0)
    res, events = run(content, [me], [foe], rounds=4)
    assert res.winner == "party" and held(events)[-1] > 0   # it held some at its last turn...
    assert me.stacks == {} and foe.stacks == {}              # ...and nothing is carried out


def test_the_tape_shows_what_can_be_built_before_anyone_acts_and_what_is_held_after(content):
    me = f("me", "party", speed=9.0, stack_rules=copy.deepcopy(COMBO))
    _, events = run(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    lineup = next(x for x in events[0]["fighters"] if x["key"] == "me")
    assert lineup["stacks"] == [{"name": "combo", "n": 0, "max": 5}]
    turn = next(e for e in events if e["type"] == "turn" and e["actor"] == "me")
    assert turn["actor_after"]["stacks"] == [{"name": "combo", "n": 1, "max": 5}]
    assert turn["targets"][0].get("stacks_after") is None   # the foe builds none


def test_stacks_change_neither_the_log_nor_the_dice(content):
    """A fighter that builds stacks that nothing reads fights the same fight, drawing the same numbers, as one that builds none."""
    c = sure(content, 6)
    c.config["combat"].update({"hit_min": 0.3, "hit_max": 0.9, "hit_base": 0.7, "variance": 0.2, "crit_base_chance": 0.1})

    def go(extra):
        me = f("me", "party", speed=9.0, hp=400.0, abilities=["t_jab"], dodge=0.2, crit_chance=0.1, **extra)
        foe = f("foe", "foes", speed=1.0, hp=400.0, dodge=0.2, crit_chance=0.1)
        rng = random.Random(11)
        res = fight(c, rng, [me], [foe], can_flee=False)
        return res.log, rng.getstate()

    assert go({"stack_rules": {"combo": {"max": 5, "hit": 1, "kill": 3, "heal": 1}}}) == go({})


# --- from a person's own passives, and the validator -------------------------------------------------------------------------------------

def _person(content, extra_skills):
    c = copy.deepcopy(content)
    c.skills.update({sid: {"level": 99, **spec} for sid, spec in extra_skills.items()})
    world = build_world(c, "t7")
    person = NPC(id="t", name="t", faction=None, region="capital", archetype="villager", protected=False, cls="fighter", order_affinity=50.0)
    initialise(person, c.classes["fighter"], world, c, start_level=5)
    world.npcs["t"] = person
    return c, world, person


def test_a_persons_passives_make_the_rules_and_a_per_stack_passive_is_scoped_by_the_stack():
    from worldgod.skills import passive_total, scoped_effects, stack_rules
    c, world, person = _person(load_content(CONTENT_DIR), {
        "t_hunger": {"class": "fighter", "kind": "passive", "label": "Hunger", "stack": {"name": "bloodlust", "max": 10, "hit": 1, "kill": 3}},
        "t_endless": {"class": "fighter", "kind": "passive", "label": "Endless", "stack": {"name": "bloodlust", "max": 20, "hit": 0, "kill": 1}},
        "t_hide": {"class": "fighter", "kind": "passive", "label": "Hide", "effect": {"armour": 0.03}, "per_stack": "bloodlust"},
    })
    assert stack_rules(world, person) == {}
    person.active_skills += ["t_hunger", "t_endless", "t_hide"]
    assert stack_rules(world, person) == {"bloodlust": {"max": 20, "hit": 1, "kill": 4, "heal": 0}}   # the larger max; the gains add
    assert passive_total(world, person, "armour") == 0.0   # a per-stack bonus is not in the flat total
    assert [(e["key"], e["amount"], e["stack"]) for e in scoped_effects(world, person)] == [("armour", 0.03, "bloodlust")]
    me = combat.combatant_of_person(world, person)
    assert me.stack_rules["bloodlust"]["max"] == 20 and me.stacks == {}


def test_the_validator_checks_stack_shapes(content):
    assert not [e for e in validate(content) if "stack" in e]
    c = copy.deepcopy(content)
    c.skills["t_s1"] = {"class": "fighter", "kind": "passive", "label": "S1", "stack": {"name": "combo", "max": 5, "hit": 1}}
    c.skills["t_s2"] = {"class": "fighter", "kind": "passive", "label": "S2", "stack": {"name": "zero", "max": 0}}
    c.skills["t_s3"] = {"class": "fighter", "kind": "passive", "label": "S3", "effect": {"armour": 0.1}, "per_stack": "nothing"}
    c.abilities["t_a1"] = {"label": "A1", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], "stack_gain": {"nothing": 1}}
    c.abilities["t_a2"] = {"label": "A2", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [], "stack_spend": {"stack": "combo", "per_stack": 0.1}}
    c.abilities["t_a3"] = {"label": "A3", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [],
                           "stack_spend": {"stack": "combo", "per_stack": 0.0}}
    c.abilities["t_ok"] = {"label": "OK", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [],
                           "stack_gain": {"combo": 1}, "stack_spend": {"stack": "combo", "per_stack": 0.5, "count": 2}}
    errors = validate(c)
    assert not any("t_s1" in e or "t_ok" in e for e in errors)
    assert any("t_s2" in e and "max" in e for e in errors)
    assert any("t_s3" in e and "per_stack" in e for e in errors)
    assert any("t_a1" in e and "stack_gain" in e for e in errors)
    assert any("t_a2" in e and "damage or heal" in e for e in errors)
    assert any("t_a3" in e and "per_stack" in e for e in errors)
