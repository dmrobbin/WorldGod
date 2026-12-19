"""Counters, block, lifesteal on skills and Reach (docs/EQUIPMENT_G11.md, 3.8 and 3.9): the engine, with stub fighters and stub abilities."""
import copy
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def f(key, side, row="front", hp=60.0, attack=6.0, speed=5.0, **extra):
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, row=row, **extra)


def counter_status(amount=1.0, on="both", uses="unlimited", crit=False, turns=50):
    return {"counter": {"turns": turns, "amount": amount, "on": on, "uses": uses, "crit": crit}}


def one_round(content, party, foes, seed=1, rounds=1):
    c = copy.deepcopy(content)
    c.config["combat"]["max_rounds"] = rounds
    return fight(c, random.Random(seed), party, foes, can_flee=False)


def counters_in(result):
    return [line for line in result.log if "strikes back" in line]


def test_a_counter_answers_a_landed_melee_blow(content):
    holder, hitter = f("h", "party", status=counter_status(on="hit")), f("x", "foes", speed=9.0)
    res = one_round(content, [holder], [hitter], rounds=6)
    assert counters_in(res)
    assert res.hp["x"] < 60.0                     # the attacker took damage on its own turn
    assert res.log.index(next(l for l in res.log if "hits h" in l)) < res.log.index(counters_in(res)[0])


def test_a_counter_answers_a_dodged_blow_only_when_it_says_dodge(content):
    for on, expect in (("dodge", True), ("both", True), ("hit", False)):
        holder = f("h", "party", dodge=1.0, status=counter_status(on=on))
        res = one_round(content, [holder], [f("x", "foes", speed=9.0)], rounds=6)
        assert any("dodges" in l for l in res.log)
        assert bool(counters_in(res)) == expect, on


def test_a_counter_does_not_answer_a_ranged_blow_or_a_spell(content):
    holder = f("h", "party", status=counter_status())
    assert not counters_in(one_round(content, [holder], [f("x", "foes", speed=9.0, blow_delivery="ranged")]))
    c = copy.deepcopy(content)
    c.abilities["stub_bolt"] = {"label": "Stub Bolt", "kind": "damage", "type": "fire", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 0,
                                "effects": [], "spell": True}
    c.config["combat"]["max_rounds"] = 1
    mage = f("x", "foes", speed=9.0, abilities=["stub_bolt"], stats={"INT": 10.0}, mp=5.0, mp_max=5.0)
    res = fight(c, random.Random(1), [f("h", "party", status=counter_status())], [mage], can_flee=False)
    assert any("Stub Bolt" in l and "hits" in l for l in res.log) and not counters_in(res)


def test_a_counter_never_sets_off_another(content):
    a = f("a", "party", speed=9.0, status=counter_status(on="hit"))
    b = f("b", "foes", speed=1.0, status=counter_status(on="hit"))
    res = one_round(content, [a], [b])
    # a strikes first: b is hit and strikes back once; a is hit by that counter and does not answer it
    assert len(counters_in(res)) <= 2
    lines = res.log
    for i, line in enumerate(lines):
        if "strikes back" in line:
            assert not (i + 1 < len(lines) and "strikes back" in lines[i + 1])


def test_a_counter_needs_the_holder_standing(content):
    holder = f("h", "party", hp=1.0, status=counter_status())
    res = one_round(content, [holder], [f("x", "foes", attack=500.0, speed=9.0)], rounds=6)
    assert "h" in res.fallen and not counters_in(res)


def test_a_counter_with_uses_runs_out(content):
    holder = f("h", "party", hp=500.0, status=counter_status(uses=1))
    res = one_round(content, [holder], [f("x", "foes", hp=500.0, speed=9.0)], rounds=5)
    assert len(counters_in(res)) == 1


def test_a_counter_on_a_turn_answers_once_a_round(content):
    holder = f("h", "party", hp=500.0, status=counter_status(uses="turn"))
    res = one_round(content, [holder], [f("x", "foes", hp=500.0, speed=9.0), f("y", "foes", hp=500.0, speed=8.0)], rounds=3)
    assert len(counters_in(res)) == 3


def test_a_passive_counter_answers_once_a_round(content):
    holder = f("h", "party", hp=500.0, counters={"hit": 0.5})
    res = one_round(content, [holder], [f("x", "foes", hp=500.0, speed=9.0), f("y", "foes", hp=500.0, speed=8.0)], rounds=2)
    assert len(counters_in(res)) == 2


def test_a_counter_is_not_a_blow_it_does_not_miss_or_get_dodged(content):
    holder = f("h", "party", hp=500.0, status=counter_status(on="hit"))
    foe = f("x", "foes", hp=500.0, speed=9.0, dodge=1.0)
    res = one_round(content, [holder], [foe], rounds=10)
    assert counters_in(res) and not any("dodges h" in l and "strikes" in l for l in res.log)
    assert all("misses" not in l for l in counters_in(res))


def test_a_counter_draws_nothing_when_there_is_none(content):
    plain = lambda: one_round(content, [f("h", "party")], [f("x", "foes", speed=9.0)], seed=3, rounds=4)
    assert plain().log == plain().log
    with_none = one_round(content, [f("h", "party", counters={})], [f("x", "foes", speed=9.0)], seed=3, rounds=4)
    assert with_none.log == plain().log


def test_two_counter_users_finish_in_good_time(content):
    a = f("a", "party", hp=60.0, status=counter_status(amount=1.5, turns=999))
    b = f("b", "foes", hp=60.0, status=counter_status(amount=1.5, turns=999))
    res = fight(content, random.Random(4), [a], [b], can_flee=False)
    assert res.winner in ("party", "foes") and res.rounds < 30


def test_a_counter_status_comes_from_an_ability_with_its_parameters(content):
    c = copy.deepcopy(content)
    c.abilities["stub_stance"] = {"label": "Stub Stance", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0,
                                  "effects": [{"status": "counter", "turns": 3, "amount": 1.5, "on": "hit", "uses": 1, "crit": True}]}
    c.config["combat"]["max_rounds"] = 1
    holder = f("h", "party", abilities=["stub_stance"], speed=9.0, mp=5.0, mp_max=5.0)
    res = fight(c, random.Random(2), [holder], [f("x", "foes", speed=1.0, hp=500.0)], can_flee=False)
    assert counters_in(res)
    assert holder.status["counter"]["on"] == "hit" and holder.status["counter"]["uses"] == 1 and holder.status["counter"]["used"] == 1


def test_block_stops_a_physical_blow_but_not_a_spell_or_magic(content):
    holder = f("h", "party", hp=500.0, block=1.0)
    res = one_round(content, [holder], [f("x", "foes", speed=9.0)], rounds=3)
    assert res.hp["h"] == 500.0 and any("blocks" in l for l in res.log)
    c = copy.deepcopy(content)
    c.abilities["stub_bolt"] = {"label": "Stub Bolt", "kind": "damage", "type": "bludgeoning", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 0,
                                "effects": [], "spell": True}
    c.abilities["stub_fire"] = {"label": "Stub Fire", "kind": "damage", "type": "fire", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": []}
    c.config["combat"]["max_rounds"] = 1
    for ability in ("stub_bolt", "stub_fire"):
        mage = f("x", "foes", speed=9.0, abilities=[ability], stats={"INT": 10.0}, mp=5.0, mp_max=5.0)
        res = fight(c, random.Random(1), [f("h", "party", hp=500.0, block=1.0)], [mage], can_flee=False)
        assert res.hp["h"] < 500.0, ability


def test_block_chance_is_a_chance(content):
    blocked = 0
    for seed in range(200):
        res = one_round(content, [f("h", "party", hp=500.0, block=0.25)], [f("x", "foes", speed=9.0)], seed=seed)
        blocked += any("blocks" in l for l in res.log)
    assert 25 < blocked < 80


def test_an_abilitys_lifesteal_heals_a_share_of_what_it_lands(content):
    c = copy.deepcopy(content)
    c.abilities["stub_drain"] = {"label": "Stub Drain", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0,
                                 "effects": [], "lifesteal": 0.5}
    c.config["combat"]["max_rounds"] = 1
    me = f("h", "party", hp=100.0, speed=9.0, abilities=["stub_drain"], stats={"STR": 20.0}, might=1.0, mp=5.0, mp_max=5.0)
    me.hp = 40.0
    res = fight(c, random.Random(1), [me], [f("x", "foes", hp=500.0, attack=0.1, speed=1.0)], can_flee=False)
    assert any("takes back" in l for l in res.log) and res.hp["h"] > 40.0


def test_reach_ignores_the_back_row(content):
    c = copy.deepcopy(content)
    c.config["combat"]["rows"]["enabled"] = True
    c.config["combat"]["max_rounds"] = 30

    def misses(reach):
        n = 0
        for seed in range(30):
            party = [f("a", "party", hp=9999.0), f("b", "party", "back", hp=9999.0)]
            res = fight(c, random.Random(seed), party, [f("x", "foes", hp=9999.0, reach=reach)], can_flee=False)
            n += sum(1 for l in res.log if l.endswith("misses b."))
        return n
    assert misses(True) < misses(False)
