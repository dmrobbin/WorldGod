"""G14 T15 (docs/CLASS_TREES_G14.md): what the Warder family needs of the fight, tested with stub abilities.

Shields that absorb more (Steady Wards) or a share of the caster's hit points (Ward), a blow that would fell an ally taken once by another (Interpose), an aura that makes allies
take less (Shielding Presence, Aegis Aura), a burden shared with an ally (Shared Burden), a spell absorbed whole (Spell Wall), a ward that sends part of a spell back (Retribution
Ward), a taunted foe that deals less (Bastion), a foe that takes more from the party once it strikes (Retribution), less damage when nearly down (Last Bastion), no damage at all
(Eternal Aegis) and damage by the enchantments on the foe's gear (Runic Overload). None of it is read for a fighter who holds none of it (the digest tests keep the old fights)."""
import copy
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
def taunt(**more):
    """A fresh taunt record each time (a status is a dict a fight counts down in place)."""
    return {"taunt": {"turns": 9, "amount": 1.0}, **more}



@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def spell(label, **spec):
    return {"label": label, "kind": "damage", "type": "force", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], "spell": True, **spec}


def go(content, party, foes, abilities=None, rounds=1, seed=1):
    live = {"log": []}
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    for aid, spec in (abilities or {}).items():
        c.abilities[aid] = {**spec, "id": aid}
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live)
    return res, live


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def hitter(attack=50.0, **kw):
    return f("hitter", "foes", attack=attack, speed=1.0, **kw)


def test_a_shield_is_a_share_of_the_casters_hit_points_and_the_bonus_adds_to_it(content):
    ward = spell("Ward", kind="buff", type="none", target="one_ally", effects=[{"status": "shield", "turns": 3, "caster_hp_share": 0.15}])
    for bonus, expected in ((0.0, 150.0), (0.15, 172.5)):
        me = f("me", "party", hp=1000.0, abilities=["t_ward"], mp=50.0, mp_max=50.0, speed=9.0, shield_bonus=bonus)
        ally = f("ally", "party", hp=400.0, attack=0.0, speed=2.0)
        foe = f("foe", "foes", attack=0.0, speed=1.0)
        go(content, [me, ally], [foe], {"t_ward": ward})
        assert ally.status["shield"]["amount"] == pytest.approx(expected, abs=2.0), bonus                     # (the idle foe's chip of a point or so)


def test_interpose_takes_the_killing_blow_aimed_at_an_ally_once(content):
    saw = False
    for seed in range(12):
        weak = f("weak", "party", hp=30.0, attack=0.0, speed=2.0)
        tank = f("tank", "party", hp=1000.0, attack=0.0, speed=2.0, interpose=True)
        res, live = go(content, [weak, tank], [hitter()], seed=seed)
        assert "weak" not in res.fallen, seed
        saw = saw or any("steps in front of weak" in line for line in live["log"])
    assert saw
    fell = False
    for seed in range(12):
        weak = f("weak", "party", hp=30.0, attack=0.0, speed=2.0)
        tank = f("tank", "party", hp=1000.0, attack=0.0, speed=2.0)
        res, live = go(content, [weak, tank], [hitter()], seed=seed)
        fell = fell or "weak" in res.fallen
    assert fell                                                                                          # without the passive the same fights end with the weak ally down
    weak = f("weak", "party", hp=30.0, attack=0.0, speed=2.0, status=taunt())
    tank = f("tank", "party", hp=1000.0, attack=0.0, speed=2.0, interpose=True)
    res, live = go(content, [weak, tank], [hitter()], rounds=3)
    assert sum("steps in front" in line for line in live["log"]) == 1 and "weak" in res.fallen            # once a fight: the second killing blow lands


def test_an_aura_makes_the_others_in_the_row_or_the_whole_party_take_less(content):
    def loss(holder_auras, holder_row="front", victim_row="front", victim_is_holder=False):
        holder = f("holder", "party", attack=0.0, speed=2.0, auras=holder_auras, row=holder_row, status=taunt() if victim_is_holder else {})
        victim = f("victim", "party", attack=0.0, speed=2.0, row=victim_row, status={} if victim_is_holder else taunt())
        res, live = go(content, [holder, victim], [hitter()])
        return 1000.0 - res.hp["holder" if victim_is_holder else "victim"]
    assert loss([]) == pytest.approx(50.0)
    assert loss([(0.10, "row")]) == pytest.approx(45.0)                                                  # beside the holder
    assert loss([(0.10, "row")], victim_row="back") == pytest.approx(50.0)                               # in the other row
    assert loss([(0.10, "row")], victim_is_holder=True) == pytest.approx(50.0)                           # not the holder itself
    assert loss([(0.08, "party")]) == pytest.approx(46.0)
    assert loss([(0.08, "party")], holder_row="back", victim_row="front") == pytest.approx(46.0)
    assert loss([(0.08, "party")], victim_is_holder=True) == pytest.approx(46.0)                         # the holder is part of its party


def test_last_bastion_invulnerable_and_burden(content):
    nearly = f("victim", "party", hp=1000.0, attack=0.0, speed=2.0, last_bastion=0.30, status=taunt())
    nearly.hp = 200.0
    res, _ = go(content, [nearly], [hitter()])
    assert 200.0 - res.hp["victim"] == pytest.approx(35.0)
    healthy = f("victim", "party", hp=1000.0, attack=0.0, speed=2.0, last_bastion=0.30, status=taunt())
    res, _ = go(content, [healthy], [hitter()])
    assert 1000.0 - res.hp["victim"] == pytest.approx(50.0)
    safe = f("victim", "party", hp=1000.0, attack=0.0, speed=2.0, status={**taunt(), "invulnerable": {"turns": 3, "amount": 0.0}})
    res, _ = go(content, [safe], [hitter()])
    assert res.hp["victim"] == pytest.approx(1000.0)
    ally = f("ally", "party", hp=1000.0, attack=0.0, speed=2.0, status={**taunt(), "burden": {"turns": 3, "amount": 0.5, "by": "tank"}})
    tank = f("tank", "party", hp=1000.0, attack=0.0, speed=2.0)
    res, live = go(content, [ally, tank], [hitter()])
    assert 1000.0 - res.hp["ally"] == pytest.approx(25.0) and 1000.0 - res.hp["tank"] == pytest.approx(25.0)
    alone = f("ally", "party", hp=1000.0, attack=0.0, speed=2.0, status={**taunt(), "burden": {"turns": 3, "amount": 0.5, "by": "gone"}})
    res, live = go(content, [alone], [hitter()])
    assert 1000.0 - res.hp["ally"] == pytest.approx(50.0)                                                # no one to bear it: the whole blow lands


def test_a_spell_wall_absorbs_the_next_spell_whole(content):
    bolt = spell("Bolt", scale=5.0, effects=[{"status": "weaken", "turns": 2, "amount": 0.5}])
    foe = f("foe", "foes", attack=0.0, speed=1.0, abilities=["t_bolt"], mp=50.0, mp_max=50.0)
    holder = f("me", "party", attack=0.0, speed=2.0, status={**taunt(), "spell_wall": {"turns": 3, "amount": 0.0}})
    res, live = go(content, [holder], [foe], {"t_bolt": bolt})
    assert any("absorbs foe's" in line for line in live["log"]) and "spell_wall" not in holder.status and "weaken" not in holder.status
    assert res.hp["me"] == pytest.approx(1000.0)


def test_a_ward_sends_part_of_what_it_took_off_a_spell_back(content):
    bolt = spell("Bolt", type="fire", scale=5.0)                                                         # 5 x INT 10 = 50 raw
    foe = f("foe", "foes", attack=0.0, speed=1.0, abilities=["t_bolt"], mp=50.0, mp_max=50.0)
    plain = f("me", "party", attack=0.0, speed=2.0, ward=20.0, status=taunt())
    go(content, [plain], [foe], {"t_bolt": bolt})
    assert foe.hp == pytest.approx(1000.0, abs=1.5)
    foe = f("foe", "foes", attack=0.0, speed=1.0, abilities=["t_bolt"], mp=50.0, mp_max=50.0)
    warded = f("me", "party", attack=0.0, speed=2.0, ward=20.0, ward_reflect=0.5, status=taunt())
    res, live = go(content, [warded], [foe], {"t_bolt": bolt})
    assert 1000.0 - foe.hp == pytest.approx(11.0, abs=1.5) and res.hp["me"] == pytest.approx(1000.0 - 30.0)       # 20 of the 50 taken off, half of that sent back (and the knight's own chip of a point)
    assert any("ward sends" in line for line in live["log"])


def test_the_foes_deal_less_while_the_holder_of_bastion_holds_a_taunt_and_a_struck_holder_marks_the_foe(content):
    knight = f("knight", "party", attack=0.0, speed=2.0, bastion=0.10, status=taunt())
    res, _ = go(content, [knight], [hitter()])
    assert 1000.0 - res.hp["knight"] == pytest.approx(45.0)
    ally = f("ally", "party", attack=0.0, speed=2.0, status=taunt())
    res, _ = go(content, [f("knight", "party", attack=0.0, speed=2.0, bastion=0.10), ally], [hitter()])
    assert 1000.0 - res.hp["ally"] == pytest.approx(50.0)                                                # no taunt held by the knight: no one is drawn, nothing is lessened
    knight = f("knight", "party", attack=0.0, speed=2.0, retribution=0.15, status=taunt())
    foe = hitter()
    go(content, [knight], [foe])
    assert foe.status["vulnerable"]["amount"] == pytest.approx(0.15)


def test_runic_overload_does_more_for_each_enchantment_on_the_foes_gear(content):
    overload = spell("Overload", scale=2.0, per_enchant=0.5)
    for n, expected in ((0, 20.0), (3, 50.0)):
        foe = f("foe", "foes", attack=0.0, speed=1.0, enchants=n)
        me = f("me", "party", attack=0.0, speed=9.0, abilities=["t_over"], mp=50.0, mp_max=50.0)
        res, live = go(content, [me], [foe], {"t_over": overload})
        assert 1000.0 - res.hp["foe"] == pytest.approx(expected, abs=1.5), n


def test_the_validator_accepts_the_new_shapes_and_refuses_bad_ones(content):
    c = copy.deepcopy(content)
    c.abilities["t_good"] = {**spell("Good", per_enchant=0.5), "id": "t_good"}
    c.abilities["t_good2"] = {**spell("Good2", kind="buff", type="none", target="one_ally", effects=[{"status": "shield", "turns": 3, "caster_hp_share": 0.15}]), "id": "t_good2"}
    c.abilities["t_good3"] = {**spell("Good3", kind="buff", type="none", target="one_ally", effects=[{"status": "burden", "turns": 3, "amount": 0.5, "by": "caster"}]), "id": "t_good3"}
    assert [e for e in validate(c) if "t_good" in e] == []
    for bad in ({"per_enchant": 0}, {"per_enchant": "a lot"}, {"kind": "buff", "type": "none", "per_enchant": 0.5},
                {"kind": "buff", "type": "none", "target": "one_ally", "effects": [{"status": "shield", "turns": 3, "caster_hp_share": 0}]},
                {"kind": "buff", "type": "none", "target": "one_ally", "effects": [{"status": "armour_up", "turns": 3, "amount": 0.1, "caster_hp_share": 0.1}]},
                {"kind": "buff", "type": "none", "target": "one_ally", "effects": [{"status": "burden", "turns": 3, "amount": 0.5, "by": "someone"}]},
                {"kind": "buff", "type": "none", "target": "one_ally", "effects": [{"status": "shield", "turns": 3, "amount": 5, "by": "caster"}]}):
        c.abilities["t_bad"] = {**spell("Bad"), **bad, "id": "t_bad"}
        assert any("t_bad" in e for e in validate(c)), bad
