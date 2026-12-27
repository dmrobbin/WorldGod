"""G14 T6 (docs/CLASS_TREES_G14.md, E1 and E2): scoped buffs and the stat-buff statuses, each against a stub fight.

E1: a passive may name `applies_to` (blow, skill, spell) and `delivery` (melee, ranged); its crit, dodge, hit, block, armour, ward and attack count only for a
blow of that kind. E2: seven statuses (attack_up, crit_up, dodge_up, hit_up, armour_up, ward_up, block_up) and their mirrors (`_down`), with an amount and turns,
read by the blow, by the estimate the player sees and by the tape. No content uses any of it yet, so a fighter that holds none fights exactly as before."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.character import initialise
from worldgod.combat import STAT_OF, Combatant, fight, stat_mod, strike_estimate
from worldgod.content import build_world, load_content, validate_content as validate
from worldgod.model import NPC

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def sure(content, rounds=1):
    """A copy of the content where nothing is left to chance but the draws the test wants: no spread in damage, no base crit, and a blow always finds its mark."""
    c = copy.deepcopy(content)
    cfg = c.config["combat"]
    cfg.update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    c.abilities["t_bolt"] = {"label": "Test Bolt", "kind": "damage", "type": "arcane", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], "spell": True}
    c.abilities["t_cut"] = {"label": "Test Cut", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": []}
    c.abilities["t_arrow"] = {"label": "Test Arrow", "kind": "damage", "type": "piercing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], "delivery": "ranged"}
    return c


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, armour=0.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def buff(status, amount, turns=50, **scope):
    return {status: {"turns": turns, "amount": amount, **scope}}


def strike_of(content, move, attacker_extra=None, target_extra=None, seed=1):
    """One action of the attacker (a basic blow, or the named ability) against a target who does nothing: what the target lost, and the fight."""
    c = sure(content)
    me = f("me", "party", speed=9.0, attack=10.0, abilities=[move] if move != "blow" else [], mp=5.0, mp_max=5.0, **(attacker_extra or {}))
    foe = f("foe", "foes", speed=1.0, attack=0.0, **(target_extra or {}))
    res = fight(c, random.Random(seed), [me], [foe], can_flee=False)
    return 1000.0 - res.hp["foe"], res


# --- the read-through: the scope decides ---------------------------------------------------------------------------------------------------

def test_a_stat_mod_is_nothing_for_a_fighter_with_none():
    me = f("me", "party")
    assert all(stat_mod(me, key, source, how) == 0.0 for key in ("attack", "crit_chance", "dodge", "hit", "armour", "ward", "block")
               for source in ("blow", "skill", "spell") for how in ("melee", "ranged", None))


def test_a_scope_covers_only_the_blows_it_names():
    spells = f("a", "party", scoped=[{"key": "attack", "amount": 0.3, "applies_to": ("spell",), "delivery": ()}])
    assert stat_mod(spells, "attack", "spell", "ranged") == pytest.approx(0.3)
    assert stat_mod(spells, "attack", "skill", "ranged") == 0.0 and stat_mod(spells, "attack", "blow", "melee") == 0.0
    ranged = f("b", "party", scoped=[{"key": "hit", "amount": 0.1, "applies_to": (), "delivery": ("ranged",)}])
    assert stat_mod(ranged, "hit", "blow", "ranged") == pytest.approx(0.1) and stat_mod(ranged, "hit", "spell", "ranged") == pytest.approx(0.1)
    assert stat_mod(ranged, "hit", "blow", "melee") == 0.0 and stat_mod(ranged, "hit", "blow", None) == 0.0
    both = f("c", "party", status=buff("crit_up", 0.2, applies_to=["skill"], delivery=["melee"]))
    assert stat_mod(both, "crit_chance", "skill", "melee") == pytest.approx(0.2)
    assert stat_mod(both, "crit_chance", "skill", "ranged") == 0.0 and stat_mod(both, "crit_chance", "spell", "melee") == 0.0


def test_a_buff_and_its_mirror_net_out_and_an_expired_one_counts_for_nothing():
    me = f("me", "party", status={**buff("armour_up", 0.5), **buff("armour_down", 0.2)})
    assert stat_mod(me, "armour", "blow", "melee") == pytest.approx(0.3)
    me.status["armour_up"]["turns"] = 0
    assert stat_mod(me, "armour", "blow", "melee") == pytest.approx(-0.2)


def test_every_stat_status_has_a_mirror_and_reads_one_stat():
    assert len(STAT_OF) == 18   # (14 until T12 added thrift and resist)
    for up in combat.STAT_BUFFS:
        key, sign = STAT_OF[up]
        assert sign == 1 and STAT_OF[up.replace("_up", "_down")] == (key, -1)
    assert {STAT_OF[s][0] for s in combat.STAT_BUFFS} == {"attack", "crit_chance", "dodge", "hit", "armour", "ward", "block", "thrift", "resist"}


# --- each key, in a fight ------------------------------------------------------------------------------------------------------------------

def test_attack_up_and_down_scale_a_blow(content):
    base, _ = strike_of(content, "blow")
    assert base == pytest.approx(10.0)
    up, _ = strike_of(content, "blow", {"status": buff("attack_up", 0.5)})
    down, _ = strike_of(content, "blow", {"status": buff("attack_down", 0.25)})
    assert up == pytest.approx(15.0) and down == pytest.approx(7.5)
    gone, _ = strike_of(content, "blow", {"status": buff("attack_down", 3.0)})
    assert gone == pytest.approx(1.0)   # never below the least a blow does


def test_a_spells_only_buff_does_not_touch_a_blow_or_a_skill(content):
    status = buff("attack_up", 0.5, applies_to=["spell"])
    blow, _ = strike_of(content, "blow", {"status": copy.deepcopy(status)})
    skill, _ = strike_of(content, "t_cut", {"status": copy.deepcopy(status)})
    spell, _ = strike_of(content, "t_bolt", {"status": copy.deepcopy(status)})
    plain_blow, _ = strike_of(content, "blow")
    plain_skill, _ = strike_of(content, "t_cut")
    plain_spell, _ = strike_of(content, "t_bolt")
    assert blow == pytest.approx(plain_blow) and skill == pytest.approx(plain_skill)
    assert spell == pytest.approx(plain_spell * 1.5)


def test_a_skills_only_buff_does_not_touch_a_blow_or_a_spell(content):
    status = buff("attack_up", 0.5, applies_to=["skill"])
    assert strike_of(content, "blow", {"status": copy.deepcopy(status)})[0] == pytest.approx(strike_of(content, "blow")[0])
    assert strike_of(content, "t_bolt", {"status": copy.deepcopy(status)})[0] == pytest.approx(strike_of(content, "t_bolt")[0])
    assert strike_of(content, "t_cut", {"status": copy.deepcopy(status)})[0] == pytest.approx(strike_of(content, "t_cut")[0] * 1.5)


def test_a_delivery_scope_reads_the_blow_that_is_struck(content):
    status = buff("attack_up", 1.0, delivery=["ranged"])
    assert strike_of(content, "t_arrow", {"status": copy.deepcopy(status)})[0] == pytest.approx(strike_of(content, "t_arrow")[0] * 2)
    assert strike_of(content, "t_cut", {"status": copy.deepcopy(status)})[0] == pytest.approx(strike_of(content, "t_cut")[0])
    assert strike_of(content, "blow", {"status": copy.deepcopy(status)}, )[0] == pytest.approx(strike_of(content, "blow")[0])   # a basic blow in melee
    assert strike_of(content, "blow", {"status": copy.deepcopy(status), "blow_delivery": "ranged"})[0] == pytest.approx(strike_of(content, "blow", {"blow_delivery": "ranged"})[0] * 2)


def test_crit_up_makes_a_blow_critical_and_crit_down_takes_it_away(content):
    _, res = strike_of(content, "blow", {"status": buff("crit_up", 1.0)})
    assert any("critical" in line for line in res.log)
    dmg, _ = strike_of(content, "blow", {"status": buff("crit_up", 1.0), "crit_damage": 0.5})
    assert dmg == pytest.approx(15.0)
    _, res = strike_of(content, "blow", {"crit_chance": 1.0, "status": buff("crit_down", 1.0)})
    assert not any("critical" in line for line in res.log)


def test_crit_up_for_spells_leaves_a_blow_alone(content):
    _, res = strike_of(content, "blow", {"status": buff("crit_up", 1.0, applies_to=["spell"])})
    assert not any("critical" in line for line in res.log)
    _, res = strike_of(content, "t_bolt", {"status": buff("crit_up", 1.0, applies_to=["spell"])})
    assert any("critical" in line for line in res.log)


def test_dodge_up_avoids_blows_and_dodge_down_takes_the_dodge_away(content):
    dmg, res = strike_of(content, "blow", None, {"status": buff("dodge_up", 1.0)})
    assert dmg == 0.0 and any("dodges" in line for line in res.log)
    dmg, res = strike_of(content, "blow", None, {"dodge": 1.0, "status": buff("dodge_down", 1.0)})
    assert dmg == pytest.approx(10.0) and not any("dodges" in line for line in res.log)


def test_a_dodge_scoped_to_melee_does_not_stop_an_arrow(content):
    target = {"status": buff("dodge_up", 1.0, delivery=["melee"])}
    assert strike_of(content, "blow", None, copy.deepcopy(target))[0] == 0.0
    assert strike_of(content, "t_arrow", None, copy.deepcopy(target))[0] > 0.0


def test_hit_up_and_down_move_the_chance_to_hit(content):
    c = sure(content)
    cfg = c.config["combat"]
    cfg.update({"hit_min": 0.0, "hit_max": 1.0, "hit_base": 0.5})
    a, d = f("a", "party"), f("d", "foes")
    assert combat._hit_chance(cfg, a, d) == pytest.approx(0.5)
    a.status = buff("hit_up", 0.25)
    assert combat._hit_chance(cfg, a, d) == pytest.approx(0.75)
    a.status = buff("hit_down", 0.25)
    assert combat._hit_chance(cfg, a, d) == pytest.approx(0.25)
    a.status = buff("hit_up", 0.25, applies_to=["spell"])
    assert combat._hit_chance(cfg, a, d) == pytest.approx(0.5) and combat._hit_chance(cfg, a, d, 0.0, "spell", "ranged") == pytest.approx(0.75)
    # in a fight: a blow that would always miss lands with hit_up
    cfg.update({"hit_base": 0.0})
    miss = f("me", "party", speed=9.0)
    foe = f("foe", "foes", speed=1.0, attack=0.0)
    assert fight(c, random.Random(1), [miss], [foe], can_flee=False).hp["foe"] == 1000.0
    up = f("me", "party", speed=9.0, status=buff("hit_up", 1.0))
    foe = f("foe", "foes", speed=1.0, attack=0.0)
    assert fight(c, random.Random(1), [up], [foe], can_flee=False).hp["foe"] < 1000.0


def test_armour_up_and_down_change_what_armour_stops(content):
    plain, _ = strike_of(content, "blow", None, {"armour": 4.0})
    up, _ = strike_of(content, "blow", None, {"armour": 4.0, "status": buff("armour_up", 0.5)})
    down, _ = strike_of(content, "blow", None, {"armour": 4.0, "status": buff("armour_down", 0.5)})
    assert plain == pytest.approx(6.0) and up == pytest.approx(4.0) and down == pytest.approx(8.0)
    spell, _ = strike_of(content, "t_bolt", None, {"armour": 4.0, "status": buff("armour_up", 0.5)})
    assert spell == pytest.approx(10.0)   # armour never stood in a spell's way


def test_ward_up_and_down_change_what_ward_stops(content):
    plain, _ = strike_of(content, "t_bolt", None, {"ward": 4.0})
    up, _ = strike_of(content, "t_bolt", None, {"ward": 4.0, "status": buff("ward_up", 0.5)})
    down, _ = strike_of(content, "t_bolt", None, {"ward": 4.0, "status": buff("ward_down", 0.5)})
    assert plain == pytest.approx(6.0) and up == pytest.approx(4.0) and down == pytest.approx(8.0)
    assert strike_of(content, "blow", None, {"ward": 4.0, "status": buff("ward_up", 1.0)})[0] == pytest.approx(10.0)   # a blow is stopped by armour, not ward


def test_block_up_stops_a_physical_blow_but_not_a_spell(content):
    dmg, res = strike_of(content, "blow", None, {"status": buff("block_up", 1.0)})
    assert dmg == 0.0 and any("blocks" in line for line in res.log)
    assert strike_of(content, "t_bolt", None, {"status": buff("block_up", 1.0)})[0] == pytest.approx(10.0)
    dmg, res = strike_of(content, "blow", None, {"block": 1.0, "status": buff("block_down", 1.0)})
    assert dmg == pytest.approx(10.0) and not any("blocks" in line for line in res.log)


# --- the estimate the player sees ---------------------------------------------------------------------------------------------------------

def test_the_estimate_reads_the_same_buffs_as_the_blow(content):
    cfg = sure(content).config["combat"]
    me, foe = f("me", "party", status=buff("attack_up", 1.0, applies_to=["spell"])), f("foe", "foes", armour=2.0)
    blow = strike_estimate(cfg, me, foe, 10.0, "slashing")
    spell = strike_estimate(cfg, me, foe, 10.0, "arcane", source="spell", delivery="ranged")
    assert blow["lo"] == blow["hi"] == 8 and spell["lo"] == spell["hi"] == 20
    me.status = buff("crit_up", 0.4)
    assert strike_estimate(cfg, me, foe, 10.0, "slashing")["crit"] == 40
    foe.status = buff("dodge_up", 0.2)
    assert strike_estimate(cfg, me, foe, 10.0, "slashing")["hit"] == 80


# --- landing, lasting, showing --------------------------------------------------------------------------------------------------------------

def test_a_stat_status_lands_in_its_own_scope_and_within_a_scope_the_stronger_landing_wins():
    c = f("a", "party")
    combat._apply_status(c, "attack_up", 3, 0.2, applies_to=["spell"])
    assert c.status["attack_up@spell/"] == {"turns": 3, "amount": 0.2, "applies_to": ["spell"]}
    combat._apply_status(c, "attack_up", 5, 0.1, applies_to=["spell"])   # the same scope, weaker: only the turns are refreshed
    assert c.status["attack_up@spell/"] == {"turns": 5, "amount": 0.2, "applies_to": ["spell"]}
    combat._apply_status(c, "attack_up", 2, 0.4, applies_to=["spell"])   # the same scope, stronger: it replaces
    assert c.status["attack_up@spell/"] == {"turns": 5, "amount": 0.4, "applies_to": ["spell"]}
    combat._apply_status(c, "attack_up", 2, 0.1)                          # another scope (none): a record of its own, nothing is overwritten
    assert c.status["attack_up"] == {"turns": 2, "amount": 0.1} and c.status["attack_up@spell/"]["amount"] == 0.4
    combat._apply_status(c, "attack_up", 2, 0.3, applies_to=["spell"], delivery=["ranged", "melee"])   # the order of a scope's words does not matter
    combat._apply_status(c, "attack_up", 2, 0.5, applies_to=["spell"], delivery=["melee", "ranged"])
    assert c.status["attack_up@spell/melee,ranged"]["amount"] == 0.5 and len(c.status) == 3


def test_two_scopes_of_one_stat_hold_at_once_and_add_for_a_blow_both_cover(content):
    both = {**buff("attack_up", 0.2), **buff("attack_up@spell/", 0.5, applies_to=["spell"])}   # one from an ally for every blow, one from another for spells
    me = f("me", "party", status=both)
    assert stat_mod(me, "attack", "blow", "melee") == pytest.approx(0.2)
    assert stat_mod(me, "attack", "skill", "melee") == pytest.approx(0.2)
    assert stat_mod(me, "attack", "spell", "ranged") == pytest.approx(0.7)
    # in a fight, landed by two buff abilities of two allies
    c = sure(content, rounds=4)
    c.abilities["t_all"] = {"label": "Test All", "kind": "buff", "target": "all_allies", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [{"status": "attack_up", "turns": 9, "amount": 0.2}]}
    c.abilities["t_spells"] = {"label": "Test Spells", "kind": "buff", "target": "all_allies", "mp": 0, "stat": "STR", "scale": 0.0,
                               "effects": [{"status": "attack_up", "turns": 9, "amount": 0.5, "applies_to": ["spell"]}]}
    c.abilities["t_bolt"] = {"label": "Test Bolt", "kind": "damage", "type": "arcane", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], "spell": True}
    hero = f("hero", "party", speed=1.0, abilities=["t_bolt"], mp=9.0, mp_max=9.0)
    a1 = f("a1", "party", speed=9.0, abilities=["t_all"], attack=0.0)
    a2 = f("a2", "party", speed=8.0, abilities=["t_spells"], attack=0.0)
    live = {"log": []}
    foe = f("foe", "foes", speed=0.5, attack=0.0)
    res = fight(c, random.Random(1), [hero, a1, a2], [foe], can_flee=False, live=live)
    heroes = [e for e in live["events"] if e["type"] == "turn" and e["actor"] == "hero"]
    after = heroes[0]["actor_after"]["status"]
    assert any(s["status"] == "attack_up" and "applies_to" not in s and s["amount"] == 0.2 for s in after)   # the unscoped record is still there beside the scoped one
    assert any(s["status"] == "attack_up" and s.get("applies_to") == ["spell"] and s["amount"] == 0.5 for s in after)   # the tape carries each record
    # the allies cast once each, not again and again: the computer sees the record in its own scope
    assert sum(1 for line in res.log if "Test All leaves hero" in line) == 1 and sum(1 for line in res.log if "Test Spells leaves hero" in line) == 1
    # a spell lands for 10 * 1.7, and the estimate the player sees says the same
    cfg = c.config["combat"]
    hero.status = {k: dict(v) for k, v in both.items()}
    est = strike_estimate(cfg, hero, f("foe2", "foes"), 10.0, "arcane", source="spell", delivery="ranged")
    assert est["lo"] == est["hi"] == 17
    assert strike_estimate(cfg, hero, f("foe2", "foes"), 10.0, "slashing")["lo"] == 12


def test_a_cleanse_clears_a_status_in_every_scope(content):
    me = f("me", "party", status={**buff("armour_down", 0.2), **buff("armour_down@/melee", 0.3, delivery=["melee"]), **buff("haste", 1.0)})
    assert combat.clear_status(me, "armour_down") and set(me.status) == {"haste"}
    assert not combat.clear_status(me, "armour_down")


def test_content_effects_carry_their_scope():
    eff = {"status": "crit_up", "turns": 3, "amount": 0.2, "applies_to": ["spell"], "delivery": ["ranged"], "junk": 1}
    assert combat._params(eff) == {"applies_to": ["spell"], "delivery": ["ranged"]}
    assert combat._params({"status": "attack_up", "turns": 3, "amount": 0.2}) == {}


def buff_ability(content, **scope):
    c = sure(content, rounds=4)
    c.abilities["t_rally"] = {"label": "Test Rally", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0,
                              "effects": [{"status": "attack_up", "turns": 2, "amount": 0.5, **scope}]}
    return c


def test_a_buff_ability_lands_lasts_its_turns_and_shows_on_the_tape(content):
    c = buff_ability(content, applies_to=["spell"])
    me = f("me", "party", speed=9.0, abilities=["t_rally"])
    foe = f("foe", "foes", speed=1.0, attack=0.0)
    live = {"log": []}
    res = fight(c, random.Random(1), [me], [foe], can_flee=False, live=live)
    assert any("attack up 50% (spells only) for 2 turns" in line for line in res.log)
    turns = [e for e in live["events"] if e["type"] == "turn" and e["actor"] == "me"]
    first = turns[0]
    assert first["action"] == "ability" and first["targets"][0]["statuses"] == [{"status": "attack_up", "turns": 2, "amount": 0.5, "applies_to": ["spell"]}]
    # it counts down with its holder's turns: landed with 2 on the turn it was cast, so one is left when that turn ends
    after = [t["actor_after"]["status"] for t in turns]
    assert after[0] == [{"status": "attack_up", "turns": 1, "amount": 0.5, "applies_to": ["spell"]}]
    assert after[1] == []   # the second turn is a blow, and the buff is spent
    # and the lineup of a fighter that starts with one carries the amount and scope too
    held = f("me", "party", status=buff("armour_down", 0.3, delivery=["melee"], turns=2))
    live = {"log": []}
    fight(sure(content), random.Random(1), [held], [f("foe", "foes", attack=0.0)], can_flee=False, live=live)
    lineup = live["events"][0]
    assert {"status": "armour_down", "turns": 2, "amount": 0.3, "delivery": ["melee"]} in next(x for x in lineup["fighters"] if x["key"] == "me")["status"]


def test_a_buff_that_is_held_is_not_cast_again_by_the_computer(content):
    c = buff_ability(content)
    me = f("me", "party", speed=9.0, abilities=["t_rally"], status=buff("attack_up", 0.5))
    res = fight(c, random.Random(1), [me], [f("foe", "foes", speed=1.0, attack=0.0)], can_flee=False)
    assert not any("Test Rally" in line for line in res.log)


def test_a_debuff_ability_reaches_the_foe_and_weakens_its_blow(content):
    c = sure(content, rounds=2)
    c.abilities["t_sunder"] = {"label": "Test Sunder", "kind": "debuff", "target": "one_enemy", "mp": 0, "stat": "STR", "scale": 0.0,
                               "effects": [{"status": "armour_down", "turns": 3, "amount": 0.5}]}
    me = f("me", "party", speed=9.0, abilities=["t_sunder"])
    foe = f("foe", "foes", speed=1.0, attack=0.0, armour=4.0)
    res = fight(c, random.Random(1), [me], [foe], can_flee=False)
    assert any("armour down 50% for 3 turns" in line for line in res.log)
    assert 1000.0 - res.hp["foe"] == pytest.approx(8.0)   # the second round's blow meets half the armour


# --- nothing held, nothing changes ---------------------------------------------------------------------------------------------------------

def test_a_scope_that_never_applies_changes_neither_the_fight_nor_the_dice(content):
    c = sure(content, rounds=6)
    c.config["combat"].update({"hit_min": 0.3, "hit_max": 0.9, "hit_base": 0.7, "variance": 0.2, "crit_base_chance": 0.1})

    def run(spare):
        me = f("me", "party", speed=9.0, hp=400.0, dodge=0.2, block=0.2, crit_chance=0.1, **spare)
        foe = f("foe", "foes", speed=1.0, hp=400.0, dodge=0.2, block=0.2, crit_chance=0.1)
        rng = random.Random(7)
        res = fight(c, rng, [me], [foe], can_flee=False)
        return res.log, rng.getstate()

    plain = run({})
    dormant = run({"scoped": [{"key": k, "amount": 0.5, "applies_to": ("spell",), "delivery": ()} for k in ("attack", "crit_chance", "hit", "dodge", "block", "armour", "ward")],
                   "status": {}})
    assert dormant == plain   # the same log and the same place in the stream: a scope that covers no blow in the fight draws nothing


def test_a_fighter_with_no_dodge_draws_no_die_until_it_holds_dodge_up(content):
    c = sure(content, rounds=3)

    def draws(status):
        rng = random.Random(3)
        calls = []
        real = rng.random
        rng.random = lambda: (calls.append(1), real())[1]
        fight(c, rng, [f("me", "party", speed=9.0)], [f("foe", "foes", speed=1.0, attack=0.0, status=status)], can_flee=False)
        return len(calls)

    assert draws({}) < draws(buff("dodge_up", 0.5))


# --- E1 from a person's own passives ----------------------------------------------------------------------------------------------------------

def _person(content, extra_skills):
    c = copy.deepcopy(content)
    c.skills.update({sid: {"level": 99, **spec} for sid, spec in extra_skills.items()})   # none is learned by itself: the test switches them on
    world = build_world(c, "t6")
    person = NPC(id="t", name="t", faction=None, region="capital", archetype="villager", protected=False, cls="fighter", order_affinity=50.0)
    initialise(person, c.classes["fighter"], world, c, start_level=5)
    world.npcs["t"] = person
    return c, world, person


def test_a_scoped_passive_is_read_by_the_blow_not_the_flat_totals(content):
    from worldgod.skills import passive_total, scoped_effects
    _, world, person = _person(content, {
        "t_flat": {"class": "fighter", "kind": "passive", "label": "Flat", "effect": {"crit_chance": 0.1}},
        "t_spells": {"class": "fighter", "kind": "passive", "label": "Spells", "effect": {"crit_chance": 0.2, "attack": 0.3}, "applies_to": ["spell"]},
        "t_ranged": {"class": "fighter", "kind": "passive", "label": "Ranged", "effect": {"dodge": 0.15}, "delivery": ["ranged"]},
    })
    bare = combat.combatant_of_person(world, person)
    person.active_skills += ["t_flat", "t_spells", "t_ranged"]
    me = combat.combatant_of_person(world, person)
    assert passive_total(world, person, "crit_chance") == pytest.approx(0.1) and passive_total(world, person, "attack") == 0.0   # the scoped ones are not in the flat totals
    assert passive_total(world, person, "dodge") == 0.0
    assert me.crit_chance == pytest.approx(bare.crit_chance + 0.1)
    assert {(e["key"], e["amount"], e["applies_to"], e["delivery"]) for e in scoped_effects(world, person)} == {
        ("crit_chance", 0.2, ("spell",), ()), ("attack", 0.3, ("spell",), ()), ("dodge", 0.15, (), ("ranged",))}
    assert stat_mod(me, "crit_chance", "spell", "ranged") == pytest.approx(0.2) and stat_mod(me, "crit_chance", "blow", "melee") == 0.0
    assert stat_mod(me, "dodge", "blow", "ranged") == pytest.approx(0.15) and stat_mod(me, "dodge", "blow", "melee") == 0.0
    assert bare.scoped == []


# --- the content validator ---------------------------------------------------------------------------------------------------------------

def test_the_validator_accepts_the_shipped_content_and_names_a_bad_scope(content):
    assert not [e for e in validate(content) if "applies_to" in e or "delivery" in e or "_up" in e or "_down" in e]
    c = copy.deepcopy(content)
    c.skills["t_bad1"] = {"class": "fighter", "kind": "passive", "label": "Bad", "effect": {"crit_chance": 0.1}, "applies_to": ["wish"]}
    c.skills["t_bad2"] = {"class": "fighter", "kind": "passive", "label": "Bad", "effect": {"strength": 0.1}, "applies_to": ["spell"]}
    c.abilities["t_bad3"] = {"label": "Bad", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [{"status": "attack_up", "turns": 2, "amount": 0.0}]}
    c.abilities["t_bad4"] = {"label": "Bad", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0,
                             "effects": [{"status": "attack_up", "turns": 2, "amount": 0.2, "delivery": ["flying"]}]}
    errors = validate(c)
    assert any("t_bad1" in e and "applies_to" in e for e in errors)
    assert any("t_bad2" in e and "may only scope" in e for e in errors)
    assert any("t_bad3" in e and "attack_up" in e for e in errors)
    assert any("t_bad4" in e and "delivery" in e for e in errors)
