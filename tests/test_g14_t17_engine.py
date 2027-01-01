"""G14 T17 (docs/CLASS_TREES_G14.md): what the Fighter tree needs of the fight, tested with stub abilities.

Blows that each find a foe at random (Dancing Blades, Petal Storm), a blow that also strikes the foe beside (Cleave), a single-target skill that strikes once more (Saint's Grace),
skills that ignore a shield's block and cannot be countered (Unstoppable), that ignore armour (Armour Breaker) and that give their mana back when they land on no one (Relentless),
stat buffs that are worth more (Battle Commander), an aura of skill attack (Warlord's Presence), a bonus for the next ally to act (Press the Attack), skills that cost no mana (Blade
Harmony), stacks that a skill or a dodge builds and a blow or a skill ends (Momentum, Untouchable), a heal that is a share of the best hit points and works once a fight (Second
Wind), a status that comes with a chance (Earthsplitter), a weapon's trait made stronger (Weapon Lore), a flat speed (Heavy Hands) and the three weapon conditions.
None of it is read for a fighter who holds none of it (the digest tests keep the old fights)."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, ability_views, fight
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def ab(label, **spec):
    return {"label": label, "kind": "damage", "type": "slashing", "power": 1.0, "target": "one_enemy", "mp": 0, "effects": [], **spec}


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


# --- scatter, beside, echo -----------------------------------------------------------------------------------------------------------------------

def test_a_scattered_skill_strikes_each_blow_at_a_foe_picked_at_random(content):
    spec = {"t_scatter": ab("Test Scatter", target="all_enemies", power=0.5, hits=6, scatter=True)}
    foes = [idle("a"), idle("b"), idle("c")]
    res, live = go(content, [me(["t_scatter"])], foes, spec)
    taken = [lost(res, k) for k in "abc"]
    assert sum(taken) == pytest.approx(6 * 10.0) and sum(1 for t in taken if t > 0) >= 2            # six blows of 50%, spread over the foes
    res2, live2 = go(content, [me(["t_scatter"])], [idle("a"), idle("b"), idle("c")], spec)
    assert [lost(res2, k) for k in "abc"] == taken                                                  # the same seed finds the same foes
    res3, live3 = go(content, [me(["t_scatter"])], [idle("only")], spec)
    assert lost(res3, "only") == pytest.approx(60.0)


def test_a_scattered_skill_stops_when_no_one_is_left(content):
    spec = {"t_scatter": ab("Test Scatter", target="all_enemies", power=50.0, hits=4, scatter=True)}
    res, live = go(content, [me(["t_scatter"])], [idle("a", hp=100.0), idle("b", hp=100.0)], spec)
    assert res.hp["a"] <= 0 and res.hp["b"] <= 0 and res.winner == "party"


def test_cleave_hits_the_target_and_the_foe_beside_it_at_full_power(content):
    spec = {"t_cleave": ab("Test Cleave", power=0.8, beside=1)}
    res, live = go(content, [me(["t_cleave"])], [idle("a", hp=100000.0), idle("b", hp=100001.0), idle("c", hp=100002.0)], spec)
    hit = sorted(round(100000.0 + i - res.hp["abc"[i]], 1) for i in range(3))
    assert hit == [0.0, 16.0, 16.0]                                                                  # the target and one more, 80% of 20 each


def test_cleave_with_one_foe_is_a_plain_blow(content):
    spec = {"t_cleave": ab("Test Cleave", power=0.8, beside=1)}
    res, live = go(content, [me(["t_cleave"])], [idle("a")], spec)
    assert lost(res, "a") == pytest.approx(16.0)


def test_a_single_target_skill_strikes_once_more_for_the_echo(content):
    spec = {"t_jab": ab("Test Jab", power=1.0), "t_all": ab("Test All", target="all_enemies"), "t_spell": ab("Test Spell", spell=True, type="fire", power=None, stat="INT", scale=1.0)}
    res, live = go(content, [me(["t_jab"], echo=0.4)], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0 + 8.0) and any("strikes again" in line for line in live["log"])
    res, live = go(content, [me(["t_all"], echo=0.4)], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0)                                                   # an area skill does not echo
    res, live = go(content, [me(["t_jab"])], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0)                                                   # nor does a fighter without the passive
    spec["t_spell"].pop("power")
    res, live = go(content, [me(["t_spell"], echo=0.4, stats={"INT": 10.0})], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(10.0)                                                   # a spell does not echo (it is not a skill)


def test_the_echo_is_one_extra_strike_not_one_for_each_hit(content):
    spec = {"t_twin": ab("Test Twin", power=0.5, hits=3)}
    res, live = go(content, [me(["t_twin"], echo=0.4)], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(3 * 10.0 + 4.0)                                      # (40% of one hit's power)


# --- unstoppable, armour, refund ------------------------------------------------------------------------------------------------------------------

def test_an_unstoppable_skill_ignores_a_shields_block_and_a_plain_blow_does_not(content):
    spec = {"t_jab": ab("Test Jab")}
    guarded = lambda: f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0, block=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})   # noqa: E731 (a block that never fails)
    res, live = go(content, [me(["t_jab"], unstoppable=True)], [guarded()], spec)
    assert lost(res, "foe") == pytest.approx(20.0)
    res, live = go(content, [me(["t_jab"])], [guarded()], spec)
    assert lost(res, "foe") == pytest.approx(0.0) and any("blocks" in line for line in live["log"])


def test_an_unstoppable_skill_is_not_answered_by_a_counter(content):
    spec = {"t_jab": ab("Test Jab")}
    counter = lambda: f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}, "counter": {"turns": 9, "amount": 1.0, "uses": 3, "on": "both"}})   # noqa: E731
    res, live = go(content, [me(["t_jab"], unstoppable=True)], [counter()], spec)
    assert res.hp["me"] == pytest.approx(1000.0) and not any("strikes back" in line for line in live["log"])
    res, live = go(content, [me(["t_jab"])], [counter()], spec)
    assert res.hp["me"] < 1000.0 and any("strikes back" in line for line in live["log"])


def test_skills_ignore_a_share_of_armour_and_a_plain_blow_does_not(content):
    spec = {"t_jab": ab("Test Jab", power=2.0)}
    armoured = lambda: Combatant(key="foe", name="foe", side="foes", hp=100000.0, max_hp=100000.0, attack=0.0, armour=20.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})   # noqa: E731
    plain, _ = go(content, [me(["t_jab"])], [armoured()], spec)
    broken, _ = go(content, [me(["t_jab"], skill_pierce=0.5)], [armoured()], spec)
    assert lost(broken, "foe") > lost(plain, "foe")
    blow_only = lambda **k: me([], **k)   # noqa: E731
    a, _ = go(content, [blow_only()], [armoured()])
    b, _ = go(content, [blow_only(skill_pierce=0.5)], [armoured()])
    assert lost(a, "foe") == pytest.approx(lost(b, "foe"))                                           # a basic blow is not a skill


def test_a_skill_that_lands_on_no_one_gives_its_mana_back(content):
    spec = {"t_jab": ab("Test Jab", mp=5)}
    unseen = lambda: f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}, "evasive": {"turns": 99, "amount": 1.0}})   # noqa: E731
    res, live = go(content, [me(["t_jab"], refund_miss=True)], [unseen()], spec)
    assert res.mp["me"] == pytest.approx(1000.0) and any("mana comes back" in line for line in live["log"])
    res, live = go(content, [me(["t_jab"])], [unseen()], spec)
    assert res.mp["me"] == pytest.approx(995.0)
    res, live = go(content, [me(["t_jab"], refund_miss=True)], [idle()], spec)
    assert res.mp["me"] == pytest.approx(995.0)                                                      # it landed: the mana is spent


# --- buffs, the aura, the relay ------------------------------------------------------------------------------------------------------------------

def test_stat_buffs_a_commander_gives_are_worth_more(content):
    spec = {"t_cry": {"label": "Test Cry", "kind": "buff", "type": "none", "stat": "STR", "scale": 1.0, "target": "all_allies", "mp": 0,
                      "effects": [{"status": "attack_up", "turns": 3, "amount": 0.2, "applies_to": ["skill"]}]}}
    mate = f("mate", "party", speed=1.0)
    res, live = go(content, [me(["t_cry"], buff_power=0.25), mate], [idle()], spec)
    assert next(v["amount"] for k, v in mate.status.items() if k.startswith("attack_up")) == pytest.approx(0.25)     # 0.2 and a quarter more
    mate = f("mate", "party", speed=1.0)
    res, live = go(content, [me(["t_cry"]), mate], [idle()], spec)
    assert next(v["amount"] for k, v in mate.status.items() if k.startswith("attack_up")) == pytest.approx(0.2)


def test_an_aura_gives_every_ally_skill_attack_while_its_holder_stands(content):
    spec = {"t_jab": ab("Test Jab")}
    mate = f("mate", "party", attack=20.0, speed=8.0, abilities=["t_jab"], mp=100.0, mp_max=100.0)
    lord = f("lord", "party", attack=0.0, speed=1.0, rally=0.10, status={"asleep": {"turns": 99, "amount": 1.0}})
    res, live = go(content, [mate, lord], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(22.0)                                                   # +10% on a skill
    plain = f("mate", "party", attack=20.0, speed=8.0, abilities=[], mp=100.0, mp_max=100.0)
    res, live = go(content, [plain, f("lord", "party", attack=0.0, speed=1.0, rally=0.10, status={"asleep": {"turns": 99, "amount": 1.0}})], [idle()])
    assert lost(res, "foe") == pytest.approx(20.0)                                                   # a basic blow is not a skill
    mate = f("mate", "party", attack=20.0, speed=8.0, abilities=["t_jab"], mp=100.0, mp_max=100.0)
    dead = f("lord", "party", attack=0.0, speed=1.0, rally=0.10)
    dead.hp = 0.0
    res, live = go(content, [mate, dead], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0)                                                   # the aura ends with its holder


def test_the_aura_is_gone_when_the_fight_is_and_does_not_pile_up(content):
    spec = {"t_jab": ab("Test Jab")}
    mate = f("mate", "party", attack=20.0, speed=8.0, abilities=["t_jab"], mp=100.0, mp_max=100.0)
    lord = f("lord", "party", attack=0.0, speed=1.0, rally=0.10, status={"asleep": {"turns": 99, "amount": 1.0}})
    go(content, [mate, lord], [idle()], spec)
    assert mate.aura_scoped == [] and lord.aura_scoped == []
    res, live = go(content, [mate, lord], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(22.0)                                                   # a second fight with the same fighters: still +10%, not +20%


def test_the_next_ally_to_act_deals_more_after_a_relay(content):
    spec = {"t_press": ab("Test Press", power=1.0, relay=0.5, mp=5)}
    caller = f("caller", "party", attack=20.0, speed=9.0, abilities=["t_press"], mp=5.0, mp_max=5.0)                 # (mana for one call)
    mate = f("mate", "party", attack=20.0, speed=5.0)
    res, live = go(content, [caller, mate], [idle()], spec, rounds=2)
    # round 1: the caller hits for 20 and calls the relay, the mate hits for 30 (the bonus); round 2: the mate hits for 20 (the bonus was used up)
    mate_blows = [line for line in live["log"] if line.startswith("mate's attack hits")]
    assert [round(float(line.split("for ")[1].split(" ")[0])) for line in mate_blows] == [30, 20]


def test_a_relay_is_not_taken_by_the_one_who_called_it(content):
    spec = {"t_press": ab("Test Press", power=1.0, relay=0.5, mp=5)}
    caller = f("caller", "party", attack=20.0, speed=9.0, abilities=["t_press"], mp=5.0, mp_max=5.0)
    res, live = go(content, [caller], [idle()], spec, rounds=2)
    assert lost(res, "foe") == pytest.approx(40.0)


def test_an_ability_can_rally_every_ally_besides_what_it_does(content):
    spec = {"t_storm": ab("Test Storm", target="all_enemies", ally_effects=[{"status": "attack_up", "turns": 2, "amount": 0.1, "applies_to": ["skill"]}])}
    mate = f("mate", "party", speed=1.0)
    res, live = go(content, [me(["t_storm"]), mate], [idle()], spec)
    assert any(k.startswith("attack_up") for k in mate.status) and any("rallies the party" in line for line in live["log"])


# --- skills that cost nothing -------------------------------------------------------------------------------------------------------------------

def test_skills_cost_no_mana_while_the_status_lasts_and_spells_still_do(content):
    spec = {"t_harmony": {"label": "Test Harmony", "kind": "buff", "type": "none", "stat": "STR", "scale": 1.0, "target": "self", "mp": 10, "effects": [{"status": "skills_free", "turns": 3}]},
            "t_jab": ab("Test Jab", mp=6, power=3.0), "t_bolt": ab("Test Bolt", mp=6, spell=True, type="fire", power=None, stat="INT", scale=1.0)}
    spec["t_bolt"].pop("power")
    free = me(["t_jab"], mp=100.0, status={"skills_free": {"turns": 3, "amount": 0.0}})
    res, live = go(content, [free], [idle()], spec, rounds=3)
    assert res.mp["me"] == pytest.approx(100.0) and lost(res, "foe") > 0                             # three jabs, and not a point of mana spent
    paid = me(["t_jab"], mp=100.0)
    res, live = go(content, [paid], [idle()], spec, rounds=3)
    assert res.mp["me"] == pytest.approx(100.0 - 18.0)
    cast = me(["t_harmony"], mp=100.0)
    res, live = go(content, [cast], [idle()], spec, rounds=1)
    assert res.mp["me"] == pytest.approx(90.0) and "skills_free" in cast.status and cast.status["skills_free"]["turns"] >= 1
    c = copy.deepcopy(content)
    c.abilities.update({k: {**v, "id": k} for k, v in spec.items()})
    held = me(["t_jab", "t_bolt"], mp=100.0, status={"skills_free": {"turns": 3, "amount": 0.0}})
    views = {v["id"]: v for v in ability_views(c.abilities, held, [held], [idle()], c.config["combat"])}
    assert views["t_jab"]["mp"] == 0 and views["t_bolt"]["mp"] == 6


# --- stacks ------------------------------------------------------------------------------------------------------------------------------------

def test_each_skill_in_a_row_builds_a_stack_and_a_plain_blow_ends_the_run(content):
    spec = {"t_jab": ab("Test Jab", power=1.0)}
    rule = {"momentum": {"max": 3, "hit": 0, "kill": 0, "heal": 0, "skill": 1, "clear": "blow"}}
    def run_of(mana, rounds):
        holder = me(["t_jab"], stack_rules=rule, mp=mana)
        res, live = go(content, [holder], [idle()], spec, rounds=rounds)
        assert holder.stacks == {}                                                                  # cleared when the fight ends
        return [e["actor_after"]["stacks"][0]["n"] for e in live["events"] if e.get("type") == "turn" and e.get("actor") == "me" and (e.get("actor_after") or {}).get("stacks")]
    spec["t_jab"]["mp"] = 0
    assert run_of(1000.0, 5) == [1, 2, 3, 3, 3]                                                     # one for each skill in a row, and no more than the most
    spec["t_jab"]["mp"] = 5
    assert run_of(10.0, 4) == [1, 2, 0, 0]                                                          # out of mana it falls back to a plain blow, and that ends the run


def test_a_plain_blow_ends_the_stacks_that_end_on_a_blow(content):
    rule = {"momentum": {"max": 5, "hit": 0, "kill": 0, "heal": 0, "skill": 1, "clear": "blow"}}
    c = combat.Combatant(key="x", name="x", side="party", hp=1.0, max_hp=1.0, attack=1.0, armour=0.0, speed=1.0, stack_rules=rule)
    combat.gain_for(c, "skill")
    combat.gain_for(c, "skill")
    assert c.stacks == {"momentum": 2}
    combat.clear_for(c, "skill")
    assert c.stacks == {"momentum": 2}                                                               # a skill does not end what a blow ends
    combat.clear_for(c, "blow")
    assert c.stacks == {"momentum": 0}


def test_a_dodge_builds_a_stack_and_the_next_skill_spends_it(content):
    spec = {"t_jab": ab("Test Jab", power=1.0)}
    rule = {"untouchable": {"max": 5, "hit": 0, "kill": 0, "heal": 0, "dodge": 1, "clear": "skill"}}
    bonus = [{"key": "attack", "amount": 0.10, "applies_to": ("skill",), "delivery": (), "stack": "untouchable"}]
    c = combat.Combatant(key="x", name="x", side="party", hp=1.0, max_hp=1.0, attack=20.0, armour=0.0, speed=1.0, stack_rules=rule, scoped=bonus)
    combat.gain_for(c, "dodge")
    combat.gain_for(c, "dodge")
    assert c.stacks == {"untouchable": 2}
    assert combat.stat_mod(c, "attack", "skill", "melee") == pytest.approx(0.2) and combat.stat_mod(c, "attack", "blow", "melee") == 0.0
    # in a fight: a foe's blow is dodged (the holder always dodges), and the next skill is 10% stronger for it
    holder = me(["t_jab"], stack_rules=rule, scoped=bonus, dodge=1.0)
    hitter = f("foe", "foes", hp=100000.0, attack=50.0, speed=20.0)
    res, live = go(content, [holder], [hitter], spec, rounds=1)
    assert any("dodges" in line for line in live["log"])
    assert holder.stacks == {}                                                                       # (cleared with the fight)
    first = [line for line in live["log"] if line.startswith("me's Test Jab hits")]
    assert first and float(first[0].split("for ")[1].split(" ")[0]) == pytest.approx(22.0)           # 20 and one dodge's 10%


def test_a_passive_stack_rule_reads_the_new_events(content):
    from worldgod.skills import stack_rules
    from worldgod.content import build_world
    from worldgod.creation import build
    world, person, _ = build(content, {"name": "Test", "classes": ["blade_dancer"], "level": 30})
    rules = stack_rules(world, person)
    assert rules["momentum"] == {"max": 5, "hit": 0, "kill": 0, "heal": 0, "skill": 1, "clear": "blow"}
    world, person, _ = build(content, {"name": "Test", "classes": ["sword_saint"], "level": 30})
    assert stack_rules(world, person)["untouchable"]["dodge"] == 1 and stack_rules(world, person)["untouchable"]["clear"] == "skill"
    from worldgod.skills import scoped_effects
    entries = {(e["key"], e.get("stack")): e for e in scoped_effects(world, person)}
    assert entries[("attack", "untouchable")]["amount"] == pytest.approx(0.10) and entries[("attack", "untouchable")]["applies_to"] == ("skill",)
    assert not any(e["key"] == "dodge" for e in scoped_effects(world, person))                       # the +12% dodge is flat, not scoped


# --- the heal, the chance, the speed ------------------------------------------------------------------------------------------------------------

def test_a_heal_of_a_share_works_once_a_fight_and_the_cpu_does_not_use_it_again(content):
    spec = {"t_wind": {"label": "Test Wind", "kind": "heal", "type": "none", "stat": "CON", "scale": 1.0, "target": "self", "mp": 4, "heal_share": 0.15, "once": True, "effects": []}}
    hurt = me(["t_wind"], mp=100.0)
    hurt.hp = 400.0
    res, live = go(content, [hurt], [f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0, status={"asleep": {"turns": 99, "amount": 1.0}})], spec, rounds=3)
    assert res.hp["me"] >= 400.0 + 150.0 - 3.0 and res.hp["me"] <= 400.0 + 150.0 + 1.0                # 15% of 1000, once (a foe's idle blow costs 1)
    assert res.mp["me"] == pytest.approx(96.0)
    c = copy.deepcopy(content)
    c.abilities.update({k: {**v, "id": k} for k, v in spec.items()})
    held = me(["t_wind"], mp=100.0)
    held.spent.add("t_wind")
    view = ability_views(c.abilities, held, [held], [idle()], c.config["combat"])[0]
    assert view["usable"] is False and "Once a fight" in view["reason"]
    held.spent.clear()
    view = ability_views(c.abilities, held, [held], [idle()], c.config["combat"])[0]
    assert view["usable"] is True and view["heal"] == 150


def test_a_status_with_a_chance_lands_only_when_the_chance_does(content):
    sure_stun = {"t_quake": ab("Test Quake", target="all_enemies", effects=[{"status": "stagger", "turns": 2, "chance": 1.0}])}
    foe = f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0)
    res, live = go(content, [me(["t_quake"])], [foe], sure_stun)
    assert any("is staggered for 2 turns" in line for line in live["log"])
    never = {"t_quake": ab("Test Quake", target="all_enemies", effects=[{"status": "stagger", "turns": 2, "chance": 0.0001}])}
    foe = f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0)
    res, live = go(content, [me(["t_quake"])], [foe], never)
    assert not any("is staggered for" in line for line in live["log"])


def test_a_status_with_no_chance_draws_no_die(content):
    plain = {"t_quake": ab("Test Quake", target="all_enemies", effects=[{"status": "slow", "turns": 2, "amount": 0.3}])}
    res, live = go(content, [me(["t_quake"])], [idle()], plain)
    chance = {"t_quake": ab("Test Quake", target="all_enemies", effects=[{"status": "slow", "turns": 2, "amount": 0.3, "chance": 1.0}])}
    res2, live2 = go(content, [me(["t_quake"])], [idle()], chance)
    assert lost(res, "foe") == lost(res2, "foe")                                                     # same fight; only the extra die differs, and nothing else reads it here


# --- the iron colossus, the weapon, the conditions -----------------------------------------------------------------------------------------------

def test_an_iron_colossus_cannot_be_made_to_act_later_but_can_be_staggered(content):
    from worldgod.creation import build
    world, person, _ = build(content, {"name": "Test", "classes": ["dreadnought"], "level": 30})
    c = combat.combatant_of_person(world, person)
    assert c.status_resist.get("act_later") == 1.0 and "stagger" not in c.status_resist
    world, person, _ = build(content, {"name": "Test", "classes": ["ward_knight"], "level": 60})
    c2 = combat.combatant_of_person(world, person)
    assert c2.status_resist.get("act_later") == 1.0 and c2.status_resist.get("stagger") == 1.0           # (the Ward Knight's Steadfast: both)


def test_weapon_lore_makes_the_trait_of_the_right_hand_weapon_stronger(content):
    from worldgod.creation import build
    from worldgod.gear import equip, make_item, trait_totals
    from worldgod.skills import update_passives
    world, person, _ = build(content, {"name": "Test", "classes": ["blademaster"], "level": 30})
    make_item(world, "capital", "longsword", "iron", "C", owner=person.id)
    equip(world, person)
    update_passives(world, content, 0, only=person)
    assert "weapon_lore" in content.skills and "weapon_lore" in person.skills
    traits = trait_totals(world, person)
    world2, other, _ = build(content, {"name": "Test", "classes": ["fighter"], "level": 30})
    make_item(world2, "capital", "longsword", "iron", "C", owner=other.id)
    equip(world2, other)
    update_passives(world2, content, 0, only=other)
    base = trait_totals(world2, other)
    assert traits["hit"] == pytest.approx(base["hit"] * 1.5)
    assert combat.gear_effect(world, person, "hit") == pytest.approx(combat.gear_effect(world2, other, "hit") * 1.5)
    assert combat.gear_effect(world, person, "crit_chance") == pytest.approx(combat.gear_effect(world2, other, "crit_chance") * 1.5 + (combat.gear_effect(world, person, "crit_chance") - combat.gear_effect(world2, other, "crit_chance") * 1.5))


def test_heavy_hands_costs_a_point_of_speed_and_only_with_a_two_hander(content):
    from worldgod.creation import build
    from worldgod.gear import equip, make_item
    from worldgod.skills import update_passives
    world, person, _ = build(content, {"name": "Test", "classes": ["warbreaker"], "level": 30})
    before = combat.speed_of(world, person)
    make_item(world, "capital", "greatsword", "iron", "C", owner=person.id)
    equip(world, person)
    update_passives(world, content, 0, only=person)
    assert "heavy_hands" in person.active_skills
    with_hands = combat.speed_of(world, person)
    person.active_skills.remove("heavy_hands")
    assert with_hands == pytest.approx(combat.speed_of(world, person) - 1.0)                         # the same weapon, a point slower
    world2, other, _ = build(content, {"name": "Test", "classes": ["warbreaker"], "level": 30})
    update_passives(world2, content, 0, only=other)
    assert "heavy_hands" not in other.active_skills and combat.speed_of(world2, other) == pytest.approx(before)    # no two-hander in hand: no price, and no bonus


def test_the_three_weapon_conditions(content):
    from worldgod.creation import build
    from worldgod.gear import equip, make_item
    from worldgod.skills import wearing
    expected = {"longsword": (True, False, True), "dagger": (False, False, True), "greatsword": (False, True, True), "staff": (False, True, False)}
    for category, (medium, two, martial) in expected.items():
        world, person, _ = build(content, {"name": "Test", "classes": ["fighter"], "level": 30})
        make_item(world, "capital", category, "iron", "C", owner=person.id)
        equip(world, person)
        assert (wearing(world, person, "medium_weapon"), wearing(world, person, "two_handed"), wearing(world, person, "martial_weapon")) == (medium, two, martial), category
    world, person, _ = build(content, {"name": "Test", "classes": ["fighter"], "level": 30})
    assert not wearing(world, person, "medium_weapon") and not wearing(world, person, "two_handed") and not wearing(world, person, "martial_weapon")


# --- the validator -----------------------------------------------------------------------------------------------------------------------------

def bad(content, change):
    c = copy.deepcopy(content)
    for (kind, ident), patch in change.items():
        getattr(c, kind)[ident] = {**getattr(c, kind)[ident], **patch}
    return validate(c)


def test_the_validator_checks_the_new_ability_keys(content):
    assert validate(content) == []
    cases = [
        ({("abilities", "second_wind"): {"heal_share": 1.5}}, "heal_share"),
        ({("abilities", "second_wind"): {"once": "yes"}}, "once"),
        ({("abilities", "sword_strike"): {"once": True}}, "once"),
        ({("abilities", "cleave"): {"beside": 0}}, "beside"),
        ({("abilities", "blade_storm"): {"beside": 1}}, "beside"),
        ({("abilities", "dancing_blades"): {"scatter": "yes"}}, "scatter"),
        ({("abilities", "sword_strike"): {"scatter": True}}, "scatter"),
        ({("abilities", "press_the_attack"): {"relay": 0}}, "relay"),
        ({("abilities", "warlords_storm"): {"ally_effects": [{"status": "attack_up"}]}}, "ally effect"),
        ({("abilities", "earthsplitter"): {"effects": [{"status": "stagger", "turns": 1, "chance": 2}]}}, "chance"),
        ({("skills", "untouchable"): {"stack_bonus": {"effect": {"strength": 0.1}}}}, "stack_bonus"),
        ({("skills", "momentum"): {"stack": {"name": "momentum", "max": 5, "skill": 1, "clear": "never"}}}, "clear"),
        ({("skills", "momentum"): {"stack": {"name": "momentum", "max": 5, "skill": -1}}}, "whole numbers"),
        ({("skills", "light_feet"): {"gear": "two_handers"}}, "gear condition"),
    ]
    for change, word in cases:
        assert any(word in error for error in bad(content, change)), (change, word)
