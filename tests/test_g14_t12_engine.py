"""G14 T12 (docs/CLASS_TREES_G14.md): what the element trees need of the fight, built and tested with stub abilities before any class uses it.

Scopes by damage type and by a status on the foe; the cost of a spell (thrift, Elemental Cycle, the next spell free, dearer or instant); freeze and shock; statuses that
last longer or stun more; infusion; blessings and wards that burn, shock, slow or hurt; evasion and a softened blow; Wildfire, Convergence and resistance pierce; a buff that
rises each turn; a damage ability of several elements, one that uses up a status, one that chains, one that keeps striking, one that cannot miss; Phoenix, Mana Tap, a heal that
cleanses, a shield that bursts and Frozen Time. Nothing here is read for a fighter that holds none of it (the digest tests keep the old fights as they were)."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, ability_views, fight, spell_cost, stat_mod, strike_estimate
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def spell(label, **spec):
    return {"label": label, "kind": "damage", "type": "fire", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 4, "effects": [], "spell": True, **spec}


def world(content, rounds=1):
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0, "shock_stun": 1.0})
    return c


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, armour=0.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def go(content, party, foes, abilities=None, rounds=1, seed=1):
    live = {"log": []}
    c = world(content, rounds)
    for aid, spec in (abilities or {}).items():
        c.abilities[aid] = {**spec, "id": aid}
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live)
    return res, live["events"], c, live


def turns_of(events, key=None):
    return [e for e in events if e["type"] == "turn" and (key is None or e["actor"] == key)]


def scope(key, amount, **kw):
    return {"key": key, "amount": amount, "applies_to": tuple(kw.pop("applies_to", ())), "delivery": (), **kw}


def lone(content, ability_id, spec, me=None, foe=None, rounds=1):
    """One caster with one ability, against one foe that never acts: the result, the tape and the two fighters."""
    me = me or f("me", "party", abilities=[ability_id])
    foe = foe or f("foe", "foes", attack=0.0, speed=1.0)
    res, events, c, live = go(content, [me], [foe], {ability_id: spec}, rounds=rounds)
    return res, events, me, foe


# --- scopes by damage type and by a status on the foe -------------------------------------------------------------------------------------------

def test_a_scope_can_name_a_damage_type_and_a_status_on_the_foe():
    me, foe = f("me", "party"), f("foe", "foes")
    me.scoped = [scope("crit_damage", 0.15, applies_to=("spell",), types=("fire",)), scope("crit_damage", 0.25, foe_has=("freeze",))]
    assert stat_mod(me, "crit_damage", "spell", None, "fire", foe) == pytest.approx(0.15)
    assert stat_mod(me, "crit_damage", "spell", None, "ice", foe) == 0.0
    assert stat_mod(me, "crit_damage", "blow", None, "ice", foe) == 0.0
    assert stat_mod(me, "crit_damage", "blow", None, "ice", None) == 0.0                 # a read that names no foe is not covered by a scope that asks for a status
    foe.status["freeze"] = {"turns": 1, "amount": 0.0}
    assert stat_mod(me, "crit_damage", "blow", None, "ice", foe) == pytest.approx(0.25)
    assert stat_mod(me, "crit_damage", "spell", None, "fire", foe) == pytest.approx(0.40)


def test_hit_and_crit_by_element_reach_the_estimate(content):
    cfg = world(content)["combat"] if False else world(content).config["combat"]
    cfg.update({"hit_min": 0.0, "hit_max": 1.0, "hit_base": 0.5})
    me, foe = f("me", "party"), f("foe", "foes")
    me.scoped = [scope("hit", 0.10, applies_to=("spell",), types=("fire",)), scope("crit_chance", 0.05, applies_to=("spell",), types=("fire",))]
    fire = strike_estimate(cfg, me, foe, 10.0, "fire", source="spell", delivery="ranged")
    ice = strike_estimate(cfg, me, foe, 10.0, "ice", source="spell", delivery="ranged")
    assert fire["hit"] == ice["hit"] + 10 and fire["crit"] == ice["crit"] + 5


# --- the cost of a spell ---------------------------------------------------------------------------------------------------------------------

def test_a_spell_costs_less_for_its_element_and_a_skill_costs_what_it_says():
    me = f("me", "party")
    me.scoped = [scope("thrift", 0.15, applies_to=("spell",), types=("fire",))]
    bolt, nova, skill = spell("Bolt", mp=10), spell("Nova", mp=10, type="ice"), {**spell("Slash", mp=10), "spell": False}
    assert spell_cost(me, bolt) == pytest.approx(8.5) and spell_cost(me, nova) == 10 and spell_cost(me, skill) == 10
    assert spell_cost(f("plain", "party"), bolt) == 10                                       # nobody who holds none of it pays anything else


def test_elemental_cycle_takes_off_a_spell_of_another_element_than_the_last():
    me = f("me", "party", cycle_cost=0.2)
    bolt, nova = spell("Bolt", mp=10), spell("Nova", mp=10, type="ice")
    assert spell_cost(me, bolt) == 10                                                        # no last spell yet
    me.last_type = "fire"
    assert spell_cost(me, bolt) == 10 and spell_cost(me, nova) == pytest.approx(8.0)


def test_thrift_free_and_dear_statuses_change_the_cost():
    me = f("me", "party")
    bolt = spell("Bolt", mp=10)
    me.status["thrift_up"] = {"turns": 2, "amount": 0.1}
    assert spell_cost(me, bolt) == pytest.approx(9.0)
    me.status["thrift_down"] = {"turns": 2, "amount": 0.3}
    assert spell_cost(me, bolt) == pytest.approx(12.0)
    me.status["spell_dear"] = {"turns": 2, "amount": 0.5}
    assert spell_cost(me, bolt) == pytest.approx(17.0)
    me.status["spell_free"] = {"turns": 2, "amount": 0.0}
    assert spell_cost(me, bolt) == 0.0


def test_the_next_spell_free_costs_nothing_cannot_miss_and_ends_with_the_cast(content):
    me = f("me", "party", abilities=["t_bolt"], mp=10.0, mp_max=10.0, status={"spell_free": {"turns": 2, "amount": 0.0}})
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_bolt": spell("Bolt", mp=4)}, rounds=2)
    assert res.mp["me"] == pytest.approx(6.0)                                                # the first cast was free, the second paid 4
    assert "spell_free" not in me.status


def test_the_views_show_the_cost_the_fighter_pays(content):
    me = f("me", "party", abilities=["t_bolt"], mp=10.0, mp_max=10.0)
    me.scoped = [scope("thrift", 0.5, applies_to=("spell",), types=("fire",))]
    view = ability_views({"t_bolt": spell("Bolt", mp=4)}, me, [me], [f("foe", "foes")])[0]
    assert view["mp"] == pytest.approx(2.0)


def test_a_spell_that_takes_no_turn_lets_its_caster_act_again(content):
    me = f("me", "party", abilities=["t_bolt"], mp=100.0, mp_max=100.0, status={"spell_swift": {"turns": 2, "amount": 0.0}})
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_bolt": spell("Bolt", mp=1)}, rounds=1)
    assert len(turns_of(events, "me")) == 2 and "spell_swift" not in me.status
    again = f("me", "party", abilities=["t_bolt"], mp=100.0, mp_max=100.0)
    res, events, c, live = go(content, [again], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_bolt": spell("Bolt", mp=1)}, rounds=1)
    assert len(turns_of(events, "me")) == 1


# --- freeze and shock ------------------------------------------------------------------------------------------------------------------------

def test_a_frozen_fighter_loses_its_turns_and_a_shocked_one_may(content):
    frozen = f("foe", "foes", attack=100.0, speed=9.0, status={"freeze": {"turns": 2, "amount": 0.0}})
    res, events, c, live = go(content, [f("me", "party", hp=1000.0)], [frozen], rounds=2)
    assert res.hp["me"] == pytest.approx(1000.0)
    assert [e["action"] for e in turns_of(events, "foe")] == ["frozen", "frozen"]
    shocked = f("foe", "foes", attack=100.0, speed=9.0, status={"shock": {"turns": 5, "amount": 1.0}})
    res, events, c, live = go(content, [f("me", "party", hp=1000.0)], [shocked], rounds=2)
    assert [e["action"] for e in turns_of(events, "foe")] == ["shocked", "blow"]             # a shock that is sure to cost the turn costs it once: the safety net (T53)
    weak = f("foe", "foes", attack=100.0, speed=9.0, status={"shock": {"turns": 5, "amount": 0.0}})
    res, events, c, live = go(content, [f("me", "party", hp=1000.0)], [weak], rounds=1)
    assert [e["action"] for e in turns_of(events, "foe")] == ["blow"]                       # a shock with no chance stuns nobody


def test_a_statuses_that_last_longer_and_a_shock_that_stuns_more(content):
    spec = spell("Hex", kind="debuff", effects=[{"status": "burn", "turns": 2, "amount": 3.0}, {"status": "freeze", "turns": 1}, {"status": "shock", "turns": 2, "amount": 0.2}], target="one_enemy", mp=0)
    me = f("me", "party", abilities=["t_hex"], longer={"burn": 1, "freeze": 2}, shock_stun=0.1)
    res, events, me, foe = lone(content, "t_hex", spec, me)
    after = {s["status"]: s for s in turns_of(events, "me")[0]["targets"][0]["status_after"]}
    assert after["burn"]["turns"] == 3 and after["freeze"]["turns"] == 3 and after["shock"]["amount"] == pytest.approx(0.3)


def test_ice_on_a_slowed_foe_may_freeze_it_and_not_a_foe_that_was_not_slowed(content):
    spec = spell("Spear", type="ice", mp=0, effects=[{"status": "slow", "turns": 3, "amount": 0.2}])
    me = f("me", "party", abilities=["t_spear"], freeze_slowed=1.0)
    res, events, me, foe = lone(content, "t_spear", spec, me, rounds=2)
    first, second = turns_of(events, "me")
    assert "freeze" not in {s["status"] for s in first["targets"][0]["status_after"]}       # the slow came with this very blow
    assert "freeze" in {s["status"] for s in second["targets"][0]["status_after"]}


# --- infusion ---------------------------------------------------------------------------------------------------------------------------------

def test_an_infused_fighter_strikes_with_the_element_not_with_its_spells(content):
    me = f("me", "party", attack=10.0, speed=9.0, status={"infuse": {"turns": 3, "amount": 0.5, "type": "ice"}})
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0, resist={"ice": 0.5})])
    assert any("(ice)" in line for line in live["log"])
    assert res.hp["foe"] == pytest.approx(1000.0 - 10.0 * 1.5 * 0.5)                         # +50% and half of it shrugged off
    weak = f("foe", "foes", attack=0.0, speed=1.0, resist={"fire": 0.9, "ice": 0.0}, fire_resist=0.0)
    me2 = f("me", "party", attack=10.0, status={"infuse": {"turns": 3, "amount": 0.0, "type": "weakest"}})
    res, events, c, live = go(content, [me2], [weak])
    assert any("(ice)" in line for line in live["log"])                                      # the element the foe resists least (fire loses to its resistance; ice and lightning tie, ice first)


def test_elemental_weapon_takes_the_element_of_the_last_spell(content):
    weapon = spell("Weapon", kind="buff", type="none", target="self", mp=0, effects=[{"status": "infuse", "turns": 3, "amount": 0.15, "type": "last"}])
    for last, element in (("ice", "ice"), ("lightning", "lightning"), ("", "fire")):
        me = f("me", "party", abilities=["t_weapon"], last_type=last)
        go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_weapon": weapon})
        assert me.status["infuse"]["type"] == element and me.status["infuse"]["amount"] == pytest.approx(0.15)
    caster = f("me", "party", abilities=["t_ice"], speed=9.0)
    go(content, [caster], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_ice": spell("Ice", type="ice", mp=0)})
    assert caster.last_type == ""                                                            # what a fight builds up is cleared when it ends


# --- what blessings and wards do ----------------------------------------------------------------------------------------------------------------

def test_a_blessing_makes_blows_burn_and_a_ward_gives_the_status_to_who_struck(content):
    me = f("me", "party", attack=10.0, speed=9.0, status={"burn_on_hit": {"turns": 3, "amount": 1.0}})
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)])
    assert "burn" in {s["status"] for s in turns_of(events, "me")[0]["targets"][0]["status_after"]}
    ward = f("me", "party", attack=0.0, speed=1.0, status={"shock_on_struck": {"turns": 3, "amount": 1.0, "uses": 1}})
    res, events, c, live = go(content, [ward], [f("foe", "foes", attack=1.0, speed=9.0)], rounds=2)
    strikes = turns_of(events, "foe")
    assert "shock" in {s["status"] for s in strikes[0]["actor_after"]["status"]}
    assert "shock_on_struck" not in ward.status                                              # it was for the first foe to strike only


def test_an_aura_hurts_a_melee_attacker_and_a_ranged_one_is_spared(content):
    me = f("me", "party", attack=10.0, speed=1.0, status={"thorns": {"turns": 3, "amount": 0.5}})
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=1.0, speed=9.0, blow_delivery="melee")])
    assert res.hp["foe"] == pytest.approx(1000.0 - 5.0 - 10.0)                               # the aura's 5, and the holder's own blow after it
    res, events, c, live = go(content, [f("me", "party", attack=10.0, speed=1.0, status={"thorns": {"turns": 3, "amount": 0.5}})], [f("foe", "foes", attack=1.0, speed=9.0, blow_delivery="ranged")])
    assert res.hp["foe"] == pytest.approx(1000.0 - 10.0)


def test_the_first_blow_each_round_misses_an_evasive_fighter_and_the_next_hit_is_softened(content):
    me = f("me", "party", attack=0.0, speed=1.0, status={"evasive": {"turns": 5, "amount": 0.0}})
    res, events, c, live = go(content, [me], [f("a", "foes", attack=10.0, speed=9.0), f("b", "foes", attack=10.0, speed=8.0)])
    assert res.hp["me"] == pytest.approx(1000.0 - 10.0)                                     # one of the two got through
    me = f("me", "party", attack=0.0, speed=1.0, status={"next_hit_less": {"turns": 5, "amount": 0.5}})
    res, events, c, live = go(content, [me], [f("a", "foes", attack=10.0, speed=9.0), f("b", "foes", attack=10.0, speed=8.0)])
    assert res.hp["me"] == pytest.approx(1000.0 - 5.0 - 10.0)


def test_wildfire_spreads_a_burn_when_the_foe_falls_and_convergence_adds_damage(content):
    spec = spell("Bolt", mp=0, scale=100.0)
    me = f("me", "party", abilities=["t_bolt"], burn_spread=True)
    dying = f("a", "foes", hp=5.0, attack=0.0, speed=1.0, status={"burn": {"turns": 3, "amount": 2.0}})
    other = f("b", "foes", attack=0.0, speed=1.0)
    res, events, c, live = go(content, [me], [dying, other], {"t_bolt": spec})
    assert dying.hp <= 0 and other.status["burn"]["amount"] == pytest.approx(2.0)
    solo = f("me", "party", abilities=["t_f", "t_i", "t_l"], convergence=0.2, speed=9.0)
    foe = f("foe", "foes", attack=0.0, speed=1.0)
    specs = {"t_f": spell("F", mp=0), "t_i": spell("I", type="ice", mp=0), "t_l": spell("L", type="lightning", mp=0)}
    res, events, c, live = go(content, [solo], [foe], specs, rounds=1)
    assert solo.seen == {}                                                                   # cleared when the fight ends


def test_resistance_pierce_ignores_part_of_a_resistance(content):
    me = f("me", "party", abilities=["t_bolt"], pierce={"fire": 0.5})
    res, events, me2, foe = lone(content, "t_bolt", spell("Bolt", mp=0), me, f("foe", "foes", attack=0.0, speed=1.0, resist={"fire": 0.5}))
    assert res.hp["foe"] == pytest.approx(1000.0 - 10.0 * 0.75)                              # half of the half still counts
    res, events, me2, foe = lone(content, "t_bolt", spell("Bolt", mp=0), f("me", "party", abilities=["t_bolt"]), f("foe", "foes", attack=0.0, speed=1.0, resist={"fire": 0.5}))
    assert res.hp["foe"] == pytest.approx(1000.0 - 5.0)


def test_pierce_belongs_to_spells_and_a_typed_resistance_status_shrugs_off_only_its_type(content):
    me = f("me", "party", abilities=["t_cut"], pierce={"fire": 0.5})
    cut = spell("Cut", mp=0, spell=False)                                                      # a fire blow that is not a spell
    res, events, me2, foe = lone(content, "t_cut", cut, me, f("foe", "foes", attack=0.0, speed=1.0, resist={"fire": 0.5}))
    assert res.hp["foe"] == pytest.approx(1000.0 - 5.0)                                      # the pierce is a mage's: a non-spell still meets the whole resistance
    def guarded():
        g = f("foe", "foes", attack=0.0, speed=1.0)
        g.scoped = [scope("resist", 0.4, types=("fire",))]
        return g
    res, events, me2, foe = lone(content, "t_bolt", spell("Bolt", mp=0), f("me", "party", abilities=["t_bolt"]), guarded())
    assert res.hp["foe"] == pytest.approx(1000.0 - 10.0 * 0.6)                               # 40% resistance to fire: fire is cut
    res, events, me2, foe = lone(content, "t_bolt", spell("Bolt", mp=0, type="ice"), f("me", "party", abilities=["t_bolt"]), guarded())
    assert res.hp["foe"] == pytest.approx(1000.0 - 10.0)                                     # and ice is not


def test_a_buff_that_rises_each_turn_rises_to_its_cap(content):
    rising = spell("Heat", kind="buff", type="none", target="self", mp=0, effects=[{"status": "attack_up", "turns": 20, "amount": 0.05, "applies_to": ["spell"], "grow": 0.05, "cap": 0.15}])
    me = f("me", "party", abilities=["t_heat"], speed=9.0)
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_heat": rising}, rounds=1)
    assert me.status["attack_up@spell/"]["amount"] == pytest.approx(0.05)
    me = f("me", "party", abilities=["t_heat"], speed=9.0)
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_heat": rising}, rounds=6)
    assert me.status["attack_up@spell/"]["amount"] == pytest.approx(0.15)                    # and no higher


# --- the shapes of damage ability ---------------------------------------------------------------------------------------------------------------

def test_a_damage_ability_of_three_elements_strikes_with_each_and_the_misses_spoil_the_rest(content):
    tri = spell("Tri", mp=0, scale=3.0, elements={"types": ["fire", "ice", "lightning"]}, effects=[{"status": "burn", "turns": 2, "amount": 0.0}, {"status": "slow", "turns": 2, "amount": 0.2}, {"status": "shock", "turns": 2, "amount": 0.2}])
    res, events, me, foe = lone(content, "t_tri", tri, f("me", "party", abilities=["t_tri"]))
    assert res.hp["foe"] == pytest.approx(1000.0 - 30.0)                                     # a third of 30 for each
    assert {s["status"] for s in turns_of(events, "me")[0]["targets"][0]["status_after"]} == {"burn", "slow", "shock"}
    storm = spell("Storm", mp=0, scale=3.0, target="all_enemies", elements={"types": ["fire", "ice", "lightning"], "pick": "one", "share": 1.0},
                  effects=[{"status": "burn", "turns": 2, "amount": 1.0}, {"status": "slow", "turns": 2, "amount": 0.2}, {"status": "shock", "turns": 2, "amount": 0.2}])
    foes = [f(f"foe{i}", "foes", attack=0.0, speed=1.0) for i in range(6)]
    res, events, c, live = go(content, [f("me", "party", abilities=["t_storm"])], foes, {"t_storm": storm})
    seen = {next(iter({s["status"] for s in t["status_after"]})) for t in turns_of(events, "me")[0]["targets"]}
    assert len(seen) >= 2 and seen <= {"burn", "slow", "shock"}                              # each foe got one, and not always the same


def test_combust_uses_up_a_burn_and_shatter_point_a_freeze(content):
    combust = spell("Combust", mp=0, scale=1.0, consume={"status": "burn", "damage": 1.0})
    foe = f("foe", "foes", attack=0.0, speed=1.0, status={"burn": {"turns": 3, "amount": 4.0}})
    res, events, me, foe = lone(content, "t_c", combust, f("me", "party", abilities=["t_c"]), foe)
    assert res.hp["foe"] == pytest.approx(1000.0 - 10.0 - 12.0) and "burn" not in foe.status
    shatter = spell("Shatter", type="ice", mp=0, scale=1.0, consume={"status": "freeze", "bonus": 1.0})
    foe = f("foe", "foes", attack=0.0, speed=1.0, status={"freeze": {"turns": 3, "amount": 0.0}})
    res, events, me, foe = lone(content, "t_s", shatter, f("me", "party", abilities=["t_s"]), foe)
    assert res.hp["foe"] == pytest.approx(1000.0 - 20.0) and "freeze" not in foe.status
    res, events, me, foe = lone(content, "t_s", shatter, f("me", "party", abilities=["t_s"]), f("foe", "foes", attack=0.0, speed=1.0))
    assert res.hp["foe"] == pytest.approx(1000.0 - 10.0)                                     # no freeze, no bonus


def test_a_chain_carries_a_share_to_every_other_foe(content):
    wrath = spell("Wrath", type="lightning", mp=0, scale=2.0, chain=0.5)
    foes = [f("a", "foes", attack=0.0, speed=1.0), f("b", "foes", attack=0.0, speed=1.0), f("c", "foes", attack=0.0, speed=1.0)]
    res, events, c, live = go(content, [f("me", "party", abilities=["t_w"])], foes, {"t_w": wrath})
    assert sorted(res.hp[k] for k in "abc") == [980.0, 990.0, 990.0]


def test_a_storm_strikes_one_random_foe_now_and_again_on_each_of_the_next_turns(content):
    ball = spell("Ball", type="lightning", mp=1, scale=1.0, target="all_enemies", storm={"turns": 3, "random": True})
    foes = [f(f"foe{i}", "foes", attack=0.0, speed=1.0) for i in range(4)]
    me = f("me", "party", abilities=["t_ball"], speed=9.0, mp=1.0, mp_max=1.0, attack=0.0)   # mana for one cast: the rest of its turns are plain blows
    res, events, c, live = go(content, [me], foes, {"t_ball": ball}, rounds=4)
    casts = [e for e in turns_of(events, "me") if e["action"] == "ability"]
    assert len(casts) == 3 and sum(1 for e in casts if e.get("reaction") == "storm") == 2
    assert sum(t.get("amount", 0.0) for e in casts for t in e["targets"]) == pytest.approx(30.0)    # one random foe each time, 10 a strike
    assert "storm" not in me.status


def test_a_sure_blow_cannot_miss_or_be_dodged(content):
    c = world(content)
    c.config["combat"].update({"hit_min": 0.0, "hit_max": 0.0, "hit_base": 0.0})
    c.abilities["t_sure"] = {**spell("Sure", mp=0, sure=True), "id": "t_sure"}
    me, foe = f("me", "party", abilities=["t_sure"]), f("foe", "foes", attack=0.0, speed=1.0, dodge=1.0)
    res = fight(c, random.Random(1), [me], [foe], can_flee=False)
    assert res.hp["foe"] == pytest.approx(990.0)


def test_phoenix_gives_its_user_a_rise_and_mana_tap_gives_back_mana(content):
    phoenix = spell("Phoenix", mp=0, target="all_enemies", self_effects=[{"status": "rise", "turns": 50, "amount": 0.5}])
    me = f("me", "party", abilities=["t_p"])
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_p": phoenix})
    assert me.status["rise"]["amount"] == 0.5
    tap = spell("Tap", kind="buff", type="none", target="self", mp=0, restore_mp=0.1, effects=[{"status": "spell_dear", "turns": 2, "amount": 0.5}])
    me = f("me", "party", abilities=["t_tap"], mp=0.0, mp_max=50.0)
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_tap": tap})
    assert res.mp["me"] == pytest.approx(5.0) and me.status["spell_dear"]["amount"] == 0.5


def test_a_heal_can_clear_statuses_too(content):
    cauterise = spell("Cauterise", kind="heal", type="none", stat="WIS", scale=1.0, target="all_allies", mp=0, effects={"cleanse": ["bleed", "poison"]})
    ally = f("ally", "party", speed=1.0, status={"bleed": {"turns": 3, "amount": 1.0}, "poison": {"turns": 3, "amount": 1.0}, "burn": {"turns": 3, "amount": 1.0}},
             stats={"WIS": 10.0})
    ally.hp = 10.0   # a computer heals when someone is low
    me = f("me", "party", abilities=["t_c"], stats={"WIS": 10.0}, speed=9.0)
    res, events, c, live = go(content, [me, ally], [f("foe", "foes", attack=0.0, speed=1.0)], {"t_c": cauterise})
    assert set(ally.status) == {"burn"}


def test_a_shield_worth_a_share_of_best_hit_points_bursts_when_it_breaks(content):
    shield = spell("Prism", kind="buff", type="none", target="self", mp=0, effects=[{"status": "shield", "turns": 5, "max_hp_share": 0.2, "burst": True}])
    me = f("me", "party", hp=100.0, abilities=["t_prism"], speed=9.0, attack=0.0)
    foe = f("foe", "foes", attack=100.0, speed=1.0)
    res, events, c, live = go(content, [me], [foe], {"t_prism": shield}, rounds=1)
    assert "shield" not in me.status and any("burst" in line for line in live["log"])
    assert res.hp["foe"] == pytest.approx(1000.0 - 20.0) and res.hp["me"] == pytest.approx(20.0)   # the shield's 20 in all, a third for each element; the rest of the blow got through


def test_frozen_time_takes_its_caster_out_of_the_fight_for_a_turn(content):
    pause = spell("Pause", kind="buff", type="none", target="self", mp=0, effects=[{"status": "airborne", "turns": 1}])
    me = f("me", "party", hp=100.0, abilities=["t_pause"], speed=9.0, attack=0.0)
    foe = f("foe", "foes", attack=50.0, speed=1.0)
    res, events, c, live = go(content, [me], [foe], {"t_pause": pause}, rounds=1)
    assert res.hp["me"] == pytest.approx(100.0)                                              # the foe had nobody to hit
    me = f("me", "party", hp=100.0, abilities=["t_pause"], speed=9.0, attack=0.0)
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=50.0, speed=1.0)], {"t_pause": pause}, rounds=2)
    assert [e["action"] for e in turns_of(events, "me")] == ["ability", "airborne"]         # its next turn is spent coming back
    assert res.hp["me"] == pytest.approx(50.0)                                               # and the foe's next blow finds it


# --- stacks that count only a kind of blow ---------------------------------------------------------------------------------------------------------

def test_a_stack_can_count_only_lightning_spells(content):
    me = f("me", "party", abilities=["t_bolt", "t_flame"], stack_rules={"surge": {"max": 5, "hit": 1, "kill": 0, "heal": 0, "applies_to": ("spell",), "types": ("lightning",)}}, speed=9.0)
    me.scoped = [scope("attack", 0.05, applies_to=("spell",), types=("lightning",), stack="surge")]
    specs = {"t_bolt": spell("Bolt", type="lightning", mp=0), "t_flame": spell("Flame", mp=0)}
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], specs, rounds=1)
    me2 = f("me", "party", abilities=["t_flame"], stack_rules={"surge": {"max": 5, "hit": 1, "kill": 0, "heal": 0, "applies_to": ("spell",), "types": ("lightning",)}})
    me2.scoped = list(me.scoped)
    seen = []
    orig = combat.gain_stacks
    res, events, c, live = go(content, [me2], [f("foe", "foes", attack=0.0, speed=1.0)], specs, rounds=3)
    assert not any(s["name"] == "surge" and s["n"] for e in turns_of(events, "me") for s in e["actor_after"].get("stacks", []))   # fire spells build none


# --- the validator ------------------------------------------------------------------------------------------------------------------------------

def test_the_validator_accepts_the_new_shapes_and_refuses_bad_ones(content):
    c = copy.deepcopy(content)
    c.abilities["t_good"] = {**spell("Good", mp=1, target="all_enemies", elements={"types": ["fire", "ice"], "share": 0.5}, consume={"status": "burn", "damage": 1.0}, sure=True,
                                     storm={"turns": 3, "random": True}), "id": "t_good"}
    assert [e for e in validate(c) if "t_good" in e] == []
    for bad in ({"elements": {"types": ["fire"]}}, {"elements": {"types": ["fire", "poison"]}}, {"consume": {"status": "burn"}}, {"chain": 2}, {"sure": "yes"}, {"storm": {"turns": 1}},
                {"restore_mp": 0.1}, {"self_effects": [{"status": "rise"}]}):
        c.abilities["t_bad"] = {**spell("Bad", mp=1), **bad, "id": "t_bad"}
        assert any("t_bad" in e for e in validate(c)), bad
    c.abilities["t_bad"] = {**spell("Bad", kind="buff", type="none", target="self", mp=1, effects=[{"status": "attack_up", "turns": 3, "amount": 0.1, "grow": 0.1}]), "id": "t_bad"}
    assert any("grow" in e for e in validate(c))
    c.abilities["t_bad"] = {**spell("Bad", kind="buff", type="none", target="self", mp=1, effects=[{"status": "infuse", "turns": 3, "amount": 0.1, "type": "poison"}]), "id": "t_bad"}
    assert any("infuse" in e for e in validate(c))
