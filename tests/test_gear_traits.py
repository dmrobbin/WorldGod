"""The gear traits (docs/EQUIPMENT_G11.md, T8): hit, speed, armour pierce, first strike, double strike, cleave, ignore guard, ignore block, disarm and the
off-hand share, each against a stub fight, and read from a type's `effect` by combatant_of_person."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat, gear
from worldgod.character import initialise
from worldgod.combat import Combatant, fight, strike_estimate
from worldgod.content import build_world, load_content
from worldgod.model import NPC

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def f(key, side, hp=500.0, attack=6.0, speed=5.0, armour=0.0, **extra):
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def run(content, party, foes, rounds=1, seed=1):
    c = copy.deepcopy(content)
    c.config["combat"]["max_rounds"] = rounds
    return fight(c, random.Random(seed), party, foes, can_flee=False)


def test_hit_bonus_adds_points_to_the_chance_to_hit(content):
    cfg = content.config["combat"]
    plain = strike_estimate(cfg, f("a", "party"), f("x", "foes"), 10, "slashing")["hit"]
    keen = strike_estimate(cfg, f("a", "party", hit_bonus=0.05), f("x", "foes"), 10, "slashing")["hit"]
    assert keen - plain == 5


def test_armour_pierce_ignores_a_share_of_armour(content):
    cfg = content.config["combat"]
    target = f("x", "foes", armour=8.0)
    plain = strike_estimate(cfg, f("a", "party"), target, 12, "piercing")
    pierced = strike_estimate(cfg, f("a", "party", armour_pierce=0.5), target, 12, "piercing")
    assert pierced["lo"] > plain["lo"] and pierced["hi"] - plain["hi"] == 4
    magic = strike_estimate(cfg, f("a", "party", armour_pierce=0.5), f("x", "foes", armour=8.0), 12, "fire")
    assert magic == strike_estimate(cfg, f("a", "party"), f("x", "foes", armour=8.0), 12, "fire")   # armour never stood in a spell's way


def test_first_strike_acts_first_in_round_one_only(content):
    slow = f("slow", "party", speed=1.0, first_strike=True)
    res = run(content, [slow], [f("quick", "foes", speed=9.0)], rounds=2)
    blows = [l for l in res.log if "attack" in l]
    assert blows[0].startswith("slow") and blows[1].startswith("quick")
    assert blows[2].startswith("quick")                      # round 2: speed rules again


def test_double_strike_strikes_twice_at_a_share_each(content):
    me = f("me", "party", attack=10.0, double_strike=0.55, speed=9.0)
    res = run(content, [me], [f("x", "foes", hp=900.0, speed=1.0, attack=0.1)], rounds=1, seed=3)
    mine = [l for l in res.log if l.startswith("me's")]
    assert len(mine) == 2 and "second attack" in mine[1]


def test_cleave_strikes_a_second_foe(content):
    me = f("me", "party", attack=10.0, cleave=0.4, speed=9.0)
    res = run(content, [me], [f("a", "foes", speed=1.0, attack=0.1), f("b", "foes", speed=1.0, attack=0.1)], rounds=3, seed=2)
    assert any("cleaving attack" in l for l in res.log)
    plain = run(content, [f("me", "party", attack=10.0, speed=9.0)], [f("a", "foes", speed=1.0, attack=0.1), f("b", "foes", speed=1.0, attack=0.1)], rounds=3, seed=2)
    assert not any("cleaving" in l for l in plain.log)


def test_ignore_guard_goes_past_a_guard_and_a_taunt(content):
    def run_with(ignore):
        guard = f("guard", "foes", speed=1.0, attack=0.1, status={"guard": {"turns": 9, "amount": 0.0}})
        weak = f("weak", "foes", hp=5.0, speed=1.0, attack=0.1)
        taunter = f("taunt", "foes", speed=1.0, attack=0.1, status={"taunt": {"turns": 9, "amount": 0.0}})
        me = f("me", "party", attack=40.0, speed=9.0, ignore_guard=ignore)
        return run(content, [me], [guard, weak, taunter], rounds=6, seed=4)
    assert "weak" in run_with(True).fallen


def test_ignore_block_beats_a_shield(content):
    held = run(content, [f("h", "party", block=1.0)], [f("x", "foes", speed=9.0, attack=6.0)], rounds=4)
    assert held.hp["h"] == 500.0
    broke = run(content, [f("h", "party", block=1.0)], [f("x", "foes", speed=9.0, attack=6.0, ignore_block=True)], rounds=4)
    assert broke.hp["h"] < 500.0


def test_disarm_weakens_the_target_for_a_turn(content):
    me = f("me", "party", speed=9.0, disarm_on_hit=1.0)
    foe = f("x", "foes", speed=1.0)
    res = run(content, [me], [foe], rounds=1, seed=1)
    assert any("is disarmed by me" in l for l in res.log)


def _wearer(content, category, cls="fighter"):
    world = build_world(content, "traits")
    person = NPC(id="t", name="t", faction=None, region="capital", archetype="villager", protected=False, cls=cls, order_affinity=50.0)
    initialise(person, content.classes[cls], world, content, start_level=5)
    world.npcs["t"] = person
    item = gear.make_item(world, "capital", category, "iron", "E", owner="t")
    return world, person, item


def test_a_types_effect_reaches_the_fighter(content):
    c = copy.deepcopy(content)
    c.config["gear"]["categories"]["martial_weapon"]["effect"] = {"hit": 0.05, "speed": 1.5, "armour_pierce": 0.25, "first_strike": 1, "double_strike": 0.55,
                                                                     "cleave": 0.4, "ignore_guard": 1, "ignore_block": 1, "disarm_on_hit": 0.2}
    world, person, _ = _wearer(c, "martial_weapon")
    bare_world, bare_person, _ = _wearer(content, "martial_weapon")
    bare = combat.combatant_of_person(bare_world, bare_person)
    me = combat.combatant_of_person(world, person)
    assert me.hit_bonus == 0.05 and me.armour_pierce == 0.25 and me.first_strike and me.double_strike == 0.55 and me.cleave == 0.4
    assert me.ignore_guard and me.ignore_block and me.disarm_on_hit == 0.2
    assert me.speed == pytest.approx(bare.speed + 1.5)
    assert not (bare.first_strike or bare.hit_bonus or bare.cleave)


def test_an_offhand_weapon_adds_a_share_of_its_value_to_the_blow(content):
    c = copy.deepcopy(content)
    c.config["gear"]["categories"]["hatchet_test"] = {"family": "offhand", "slot": "left_hand", "kind": "weapon", "scale": 0.8, "effect": {"offhand_share": 0.3}}
    world, person, _ = _wearer(c, "martial_weapon")
    before = combat.combatant_of_person(world, person).attack
    gear.make_item(world, "capital", "hatchet_test", "iron", "E", owner="t")
    after = combat.combatant_of_person(world, person)
    assert after.attack > before
