"""G14 T13 (docs/CLASS_TREES_G14.md): what the Spellblade, Runeblade and Archmage need of the fight, tested with stub abilities.

A blade skill right after a spell that costs less (Twin Cast), every third spell free (Spell Weaving), a blade skill that casts the last spell again at no cost (Spellstrike),
imbued attacks that hit harder (Elemental Blade), an ability that strikes several times, one that takes more from a nearly fallen foe, one that is surer to hit, one that ignores
resistance, a larger pool of mana (Mana Sea) and the `blade` gear condition. None of it is read for a fighter who holds none of it (the digest tests keep the old fights as they were)."""
import copy
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight, spell_cost
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def spell(label, **spec):
    return {"label": label, "kind": "damage", "type": "fire", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 4, "effects": [], "spell": True, **spec}


def skill(label, **spec):
    return {"label": label, "kind": "damage", "type": "slashing", "power": 1.0, "target": "one_enemy", "mp": 4, "effects": [], **spec}


def world(content, rounds=1):
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    return c


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def go(content, party, foes, abilities, rounds=1, seed=1, tweak=None):
    live = {"log": []}
    c = world(content, rounds)
    for aid, spec in abilities.items():
        c.abilities[aid] = {**spec, "id": aid}
    if tweak:
        tweak(c)
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live)
    return res, live


def idle(**kw):
    return f("foe", "foes", attack=0.0, speed=1.0, **kw)


def test_twin_cast_takes_a_share_off_a_blade_skill_used_right_after_a_spell():
    me = f("me", "party", twin_cast=0.2)
    cut = skill("Cut", mp=10)
    assert spell_cost(me, cut) == 10                                                        # no spell before it
    me.after_spell = True
    assert spell_cost(me, cut) == pytest.approx(8.0)
    assert spell_cost(me, spell("Bolt", mp=10)) == 10                                       # a spell is not made cheaper by it
    assert spell_cost(f("plain", "party"), cut) == 10


def test_twin_cast_applies_in_a_fight_only_after_a_spell(content):
    cut = skill("Cut", mp=10)
    me = f("me", "party", twin_cast=0.5, abilities=["t_cut"], mp=100.0, mp_max=100.0, speed=9.0)
    res, live = go(content, [me], [idle()], {"t_cut": cut}, rounds=3)
    assert res.mp["me"] == pytest.approx(100.0 - 30.0)                                       # three skills with no spell before any of them
    me = f("me", "party", twin_cast=0.5, abilities=["t_cut"], mp=100.0, mp_max=100.0, speed=9.0, after_spell=True)
    res, live = go(content, [me], [idle()], {"t_cut": cut}, rounds=3)
    assert res.mp["me"] == pytest.approx(100.0 - 5.0 - 10.0 - 10.0)                          # only the first follows a spell; a skill used ends it


def test_every_third_spell_costs_nothing_with_spell_weaving():
    me = f("me", "party", weaving=3)
    bolt = spell("Bolt", mp=10)
    me.spells_cast = 0
    costs = []
    for n in range(6):
        costs.append(spell_cost(me, bolt))
        me.spells_cast += 1
    assert costs == [10, 10, 0.0, 10, 10, 0.0]
    assert spell_cost(me, skill("Cut", mp=10)) == 10


def test_a_spell_counted_by_weaving_is_the_one_cast(content):
    me = f("me", "party", weaving=3, abilities=["t_bolt"], mp=100.0, mp_max=100.0, speed=9.0)
    res, live = go(content, [me], [idle()], {"t_bolt": spell("Bolt", mp=10)}, rounds=6)
    assert res.mp["me"] == pytest.approx(100.0 - 40.0)                                       # six casts, the third and sixth free
    assert me.spells_cast == 0 and me.after_spell is False                                    # what a fight builds up is cleared when it ends


def test_spellstrike_casts_the_last_spell_again_for_nothing_after_a_blade_skill(content):
    cut = skill("Cut", mp=0, power=1.0)
    bolt = spell("Bolt", mp=50, scale=1.0)
    me = f("me", "party", spellstrike=1.0, abilities=["t_cut"], mp=100.0, mp_max=100.0, speed=9.0)
    me.last_spell = "t_bolt"
    res, live = go(content, [me], [idle()], {"t_bolt": bolt, "t_cut": cut}, rounds=1)
    assert res.mp["me"] == 100.0                                                             # the recast spent nothing
    assert any("carries the last spell" in line for line in live["log"])
    assert res.hp["foe"] < 1000.0 - 10.0                                                     # the blade skill and the recast both landed


def test_spellstrike_does_nothing_without_a_last_spell_or_with_no_chance(content):
    for chance, last in ((1.0, ""), (0.0, "t_bolt")):
        me = f("me", "party", spellstrike=chance, abilities=["t_cut"], mp=100.0, mp_max=100.0, speed=9.0)
        me.last_spell = last
        res, live = go(content, [me], [idle()], {"t_bolt": spell("Bolt", mp=50), "t_cut": skill("Cut", mp=0)})
        assert not any("carries the last spell" in line for line in live["log"])


def test_imbue_bonus_adds_to_an_imbued_blow_and_only_to_an_imbued_one(content):
    plain = f("me", "party", attack=10.0, imbue_bonus=0.15)
    res, live = go(content, [plain], [idle()], {})
    assert res.hp["foe"] == pytest.approx(990.0)
    me = f("me", "party", attack=10.0, imbue_bonus=0.15, status={"infuse": {"turns": 3, "amount": 0.5, "type": "ice"}})
    res, live = go(content, [me], [idle()], {})
    assert res.hp["foe"] == pytest.approx(1000.0 - 10.0 * 1.65)


def test_hits_strike_again_and_again_and_stop_when_the_foe_falls(content):
    me = f("me", "party", abilities=["t_flurry"], mp=100.0, mp_max=100.0, speed=9.0)
    res, live = go(content, [me], [idle()], {"t_flurry": skill("Flurry", mp=0, power=0.5, hits=3)})
    assert res.hp["foe"] == pytest.approx(1000.0 - 3 * 5.0)
    me = f("me", "party", abilities=["t_flurry"], mp=100.0, mp_max=100.0, speed=9.0)
    res, live = go(content, [me], [idle(hp=7.0)], {"t_flurry": skill("Flurry", mp=0, power=0.5, hits=3)})
    assert res.hp["foe"] <= 0
    assert sum("Flurry" in line for line in live["log"]) <= 3


def test_execute_adds_damage_only_to_a_foe_below_the_share(content):
    me = f("me", "party", abilities=["t_exec"], mp=100.0, mp_max=100.0, speed=9.0)
    cut = skill("Executioner", mp=0, power=1.0, execute={"below": 0.3, "bonus": 1.0})
    res, live = go(content, [me], [idle()], {"t_exec": cut})
    assert res.hp["foe"] == pytest.approx(990.0)
    me = f("me", "party", abilities=["t_exec"], mp=100.0, mp_max=100.0, speed=9.0)
    foe = idle()
    foe.hp = 200.0
    res, live = go(content, [me], [foe], {"t_exec": cut})
    assert res.hp["foe"] == pytest.approx(200.0 - 20.0)


def test_hit_adds_to_the_chance_to_land_and_resistless_ignores_resistance(content):
    def tweak(c):
        c.config["combat"].update({"hit_min": 0.0, "hit_max": 0.5, "hit_base": 0.0})
    def landed(hit):
        n = 0
        for seed in range(40):
            me = f("me", "party", abilities=["t_sharp"], mp=100.0, mp_max=100.0, speed=9.0)
            res, live = go(content, [me], [idle()], {"t_sharp": skill("Sharp", mp=0, hit=hit)}, seed=seed, tweak=tweak)
            n += res.hp["foe"] < 1000.0
        return n
    assert landed(0.0) == 0 and 8 <= landed(0.3) <= 32 and landed(1.0) >= landed(0.3)       # the table gives no chance at all; the ability's own chance is what lands it (capped at the table's top, 50%)
    me = f("me", "party", abilities=["t_unmake"], mp=100.0, mp_max=100.0, speed=9.0)
    res, live = go(content, [me], [idle(resist={"arcane": 0.5})], {"t_unmake": spell("Unmake", mp=0, type="arcane", scale=1.0, resistless=True)})
    full = 1000.0 - res.hp["foe"]
    me = f("me", "party", abilities=["t_unmake"], mp=100.0, mp_max=100.0, speed=9.0)
    res, live = go(content, [me], [idle(resist={"arcane": 0.5})], {"t_unmake": spell("Unmake", mp=0, type="arcane", scale=1.0)})
    assert full > 1000.0 - res.hp["foe"]


def test_the_validator_accepts_the_new_shapes_and_refuses_bad_ones(content):
    c = copy.deepcopy(content)
    c.abilities["t_good"] = {**skill("Good", hits=3, hit=0.15, execute={"below": 0.3, "bonus": 1.0}), "id": "t_good"}
    c.abilities["t_good2"] = {**spell("Good2", resistless=True), "id": "t_good2"}
    assert [e for e in validate(c) if "t_good" in e] == []
    for bad in ({"hits": 1}, {"hits": "3"}, {"hit": "much"}, {"hit": 2}, {"execute": {"below": 0.3}}, {"execute": {"below": 2, "bonus": 1}}, {"resistless": "yes"}):
        c.abilities["t_bad"] = {**skill("Bad"), **bad, "id": "t_bad"}
        assert any("t_bad" in e for e in validate(c)), bad
