"""G14 T20 (docs/CLASS_TREES_G14.md): what the Pikeman, Reaver and Sentinel trees need of the fight, tested with stub abilities.

Scopes for an ally in the holder's row, a foe that has acted, a foe in one row and the first skill of a fight (Hold the Line, Halberd Mastery, Dragon's Reach, Spearhead); a foe that is held
back, or stripped of its shield and guard, by the blows it takes (Keep Them Back, Hook and Pull); a Set blow that hits harder and may stun (Bulwark of Steel); a Jump landing that ignores armour
(Aerial Mastery); a foe felled that sprays the foes beside it, or gives the mana back (Blood Spray, Killing Spree); healing doubled when nearly down (Death Wish); a stack that ebbs, and one
that makes a skill hit harder (Bloodlust, Ravaging Strike); a block that heals, doubles when nearly down or with a status, and adds to the chance to hit (Iron Wall, Last Stand, Unbreakable Wall,
Iron Advance); a cover that takes blows aimed at an ally (Cover); a block after a skill (Momentum Guard); a stun that rallies the party (Rally Point); armour for the allies in a row (Phalanx);
an act sooner at enough stacks (Frenzy); a thrust at a foe that strikes the front row (Shield of Spears). None of it is read for a fighter who holds none of it."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, fight, stat_mod
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
BLOODLUST = {"bloodlust": {"max": 10, "hit": 1, "kill": 3, "heal": 0, "fade_step": 1}}


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def ab(label, **spec):
    return {"label": label, "kind": "damage", "type": "piercing", "power": 1.0, "target": "one_enemy", "mp": 0, "effects": [], **spec}


def go(content, party, foes, abilities=None, rounds=1, seed=1, controllers=None, **combat_cfg):
    live = {"log": []}
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0, **combat_cfg})
    for aid, spec in (abilities or {}).items():
        c.abilities[aid] = {**spec, "id": aid}
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live, controllers=controllers or {})
    return res, live


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, armour=0.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "CON": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def idle(key="foe", hp=100000.0, **extra):
    """A foe that does nothing and cannot be hurt much: asleep for the whole fight."""
    extra.setdefault("status", {"asleep": {"turns": 99, "amount": 1.0}})
    return f(key, "foes", hp=hp, attack=0.0, speed=1.0, **extra)


def me(abilities, attack=20.0, mp=1000.0, **extra):
    return f("me", "party", hp=1000.0, attack=attack, speed=9.0, abilities=list(abilities), mp=mp, mp_max=1000.0, **extra)


def lost(res, key, start=100000.0):
    return start - res.hp[key]


def said(live, text):
    return any(text in line for line in live["log"])


def script(*steps):
    """A controller that plays the steps in order: ("ability", id) or ("blow",), each aimed at the first foe standing."""
    plan = list(steps)

    def play(actor, allies, enemies):
        step = plan.pop(0) if plan else ("blow",)
        target = sorted((e for e in enemies if e.hp > 0), key=lambda e: e.key)[0]
        return (*step, target) if step[0] == "blow" else (step[0], step[1], target)
    return {"me": play}


# --- scopes ---------------------------------------------------------------------------------------------------------------------------------------------

def test_an_ally_beside_scope_counts_only_while_an_ally_stands_in_the_holders_row():
    entry = {"key": "armour", "amount": 0.1, "applies_to": (), "delivery": (), "ally_beside": True}
    a, b, c = f("a", "party", scoped=[entry]), f("b", "party"), f("c", "party", row="back")
    a.team = [a]
    assert stat_mod(a, "armour") == 0
    a.team = [a, b]
    assert stat_mod(a, "armour") == pytest.approx(0.1)
    a.team = [a, c]   # one in the back row is not beside it
    assert stat_mod(a, "armour") == 0
    b.hp = 0.0
    a.team = [a, b]
    assert stat_mod(a, "armour") == 0


def test_a_foe_acted_scope_counts_only_against_a_foe_that_has_acted_this_round():
    entry = {"key": "attack", "amount": 0.1, "applies_to": ("skill",), "delivery": (), "foe_acted": True}
    holder, foe = f("h", "party", scoped=[entry]), f("f", "foes")
    holder.now = 3
    foe.acted_in = 2
    assert stat_mod(holder, "attack", "skill", "melee", "slashing", foe) == 0
    foe.acted_in = 3
    assert stat_mod(holder, "attack", "skill", "melee", "slashing", foe) == pytest.approx(0.1)
    assert stat_mod(holder, "attack", "skill", "melee", "slashing") == 0   # no foe named


def test_a_foe_that_has_acted_is_counted_in_a_fight(content):
    entry = {"key": "attack", "amount": 0.5, "applies_to": ("skill",), "delivery": (), "foe_acted": True}
    spec = {"t_hit": ab("Test Hit")}
    quick = f("quick", "foes", hp=100000.0, attack=0.0, speed=20.0)   # acts before the holder
    res, _ = go(content, [me(["t_hit"], scoped=[entry])], [quick], spec)
    assert lost(res, "quick") == pytest.approx(30.0)
    slow = f("slow", "foes", hp=100000.0, attack=0.0, speed=1.0)   # acts after it: it has not acted yet
    res, _ = go(content, [me(["t_hit"], scoped=[entry])], [slow], spec)
    assert lost(res, "slow") == pytest.approx(20.0)


def test_a_row_scope_counts_only_against_a_foe_in_that_row():
    entry = {"key": "hit", "amount": 0.15, "applies_to": (), "delivery": (), "vs_row": "back"}
    holder = f("h", "party", scoped=[entry])
    front, back = f("a", "foes"), f("b", "foes", row="back")
    assert stat_mod(holder, "hit", "blow", "melee", None, front) == 0
    assert stat_mod(holder, "hit", "blow", "melee", None, back) == pytest.approx(0.15)


def test_a_first_skill_scope_counts_only_for_the_first_skill_of_the_fight(content):
    entry = {"key": "attack", "amount": 0.5, "applies_to": ("skill",), "delivery": (), "first_skill": True}
    spec = {"t_hit": ab("Test Hit")}
    res, _ = go(content, [me(["t_hit"], scoped=[entry])], [idle()], spec, rounds=1)
    assert lost(res, "foe") == pytest.approx(30.0)
    res, _ = go(content, [me(["t_hit"], scoped=[entry])], [idle()], spec, rounds=2)
    assert lost(res, "foe") == pytest.approx(30.0 + 20.0)


# --- what a blow does to the foe ---------------------------------------------------------------------------------------------------------------------------

def test_a_foe_that_is_hit_acts_later(content):
    res, live = go(content, [me(["t_hit"], ak={"keep_back": 10.0})], [idle()], {"t_hit": ab("Test Hit")})
    assert said(live, "is held back by me's reach")
    res, live = go(content, [me(["t_hit"])], [idle()], {"t_hit": ab("Test Hit")})
    assert not said(live, "held back")


def test_a_hit_pulls_the_shield_and_the_guard_from_the_foe(content):
    foe = idle(status={"asleep": {"turns": 99, "amount": 1.0}, "shield": {"turns": 5, "amount": 1000.0}, "guard": {"turns": 5, "amount": 1.0}})
    res, live = go(content, [me(["t_hit"], ak={"strip_guard": 1.0})], [foe], {"t_hit": ab("Test Hit")})
    assert said(live, "pulls the shield") and said(live, "pulls the guard")
    assert "shield" not in foe.status and "guard" not in foe.status


def test_a_set_blow_does_more_and_may_stun_the_foe_it_catches(content):
    spec = {"t_set": ab("Test Set", target="self", set={"turns": 1})}
    plain = f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0)
    res, _ = go(content, [me(["t_set"])], [plain], spec)
    base = lost(res, "foe")
    assert base == pytest.approx(20.0)
    res, live = go(content, [me(["t_set"], ak={"set_power": 0.5})], [f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0)], spec)
    assert lost(res, "foe") == pytest.approx(30.0) and not said(live, "is staggered by")
    res, live = go(content, [me(["t_set"], ak={"set_stagger": 1.0})], [f("foe", "foes", hp=100000.0, attack=0.0, speed=1.0)], spec)
    assert said(live, "foe is staggered by me's")


def test_a_jump_landing_ignores_armour_with_aerial_mastery(content):
    spec = {"t_jump": ab("Test Jump", power=2.0, jump={"turns": 1})}

    def landing(ak):
        foe = idle(armour=60.0)
        res, live = go(content, [me(["t_jump"], ak=ak)], [foe], spec, rounds=2)
        return lost(res, "foe")
    assert landing({"aerial": 0.5}) > landing({})


def test_a_foe_that_falls_sprays_the_foes_in_its_row(content):
    spec = {"t_hit": ab("Test Hit", power=5.0)}
    weak = idle("a", hp=10.0)
    row = idle("b")
    back = idle("c", row="back")
    res, live = go(content, [me(["t_hit"], ak={"blood_spray": 0.5})], [weak, row, back], spec)
    assert said(live, "spray of a's fall")
    assert 0 < lost(res, "b") <= 0.5 * 100.0 + 1e-6 and lost(res, "c") == 0.0
    res, live = go(content, [me(["t_hit"])], [idle("a", hp=10.0), idle("b")], spec)
    assert lost(res, "b") == 0.0


def test_a_skill_that_fells_a_foe_gives_its_mana_back(content):
    spec = {"t_hit": ab("Test Hit", mp=5, power=5.0)}
    res, live = go(content, [me(["t_hit"], mp=50.0, ak={"kill_refund": 1.0})], [idle(hp=10.0)], spec)
    assert res.mp["me"] == pytest.approx(50.0) and said(live, "gives the mana")
    res, live = go(content, [me(["t_hit"], mp=50.0)], [idle(hp=10.0)], spec)
    assert res.mp["me"] == pytest.approx(45.0)
    res, live = go(content, [me(["t_hit"], mp=50.0, ak={"kill_refund": 1.0})], [idle()], spec)   # no one fell
    assert res.mp["me"] == pytest.approx(45.0)


def test_healing_from_skills_is_doubled_below_the_share(content):
    entry = {"key": "lifesteal", "amount": 0.1, "applies_to": ("skill",), "delivery": ()}
    spec = {"t_hit": ab("Test Hit")}
    hero = me(["t_hit"], scoped=[entry], ak={"feast_double": 0.6})
    hero.hp = 500.0
    res, _ = go(content, [hero], [idle()], spec)
    assert res.hp["me"] - 500.0 == pytest.approx(4.0)
    hero = me(["t_hit"], scoped=[entry], ak={"feast_double": 0.4})
    hero.hp = 500.0
    res, _ = go(content, [hero], [idle()], spec)
    assert res.hp["me"] - 500.0 == pytest.approx(2.0)


def test_a_stack_that_ebbs_loses_one_at_the_end_of_a_turn_with_none_built(content):
    buff = {"kind": "buff", "type": "none", "stat": "STR", "scale": 0.0, "target": "self", "mp": 0, "effects": [{"status": "regenerate", "turns": 1, "amount": 0.0}]}
    hero = me(["t_buff"], stack_rules=copy.deepcopy(BLOODLUST), stacks={"bloodlust": 3})
    res, live = go(content, [hero], [idle()], {"t_buff": {"label": "Test Buff", **buff}}, rounds=2)
    assert sum(1 for line in live["log"] if "bloodlust ebbs" in line) == 2
    hero = me([], stack_rules=copy.deepcopy(BLOODLUST), stacks={"bloodlust": 3})   # a blow lands each turn: it builds, so it does not ebb
    res, live = go(content, [hero], [idle()], rounds=2)
    assert not said(live, "ebbs")


def test_a_skill_does_more_for_each_stack_held_and_spends_none(content):
    spec = {"t_hit": ab("Test Hit", stack_power={"stack": "bloodlust", "per_stack": 0.05})}
    hero = me(["t_hit"], stack_rules=copy.deepcopy(BLOODLUST), stacks={"bloodlust": 4})
    res, live = go(content, [hero], [idle()], spec)
    assert lost(res, "foe") == pytest.approx(20.0 * 1.2)
    assert not said(live, "spends")


# --- the shield ---------------------------------------------------------------------------------------------------------------------------------------

def test_a_blocked_blow_heals_the_holder(content):
    foe = f("foe", "foes", hp=100000.0, attack=50.0, speed=1.0)
    hero = f("me", "party", hp=1000.0, attack=1.0, speed=9.0, block=1.0, ak={"block_heal": 0.05})
    hero.hp = 500.0
    res, live = go(content, [hero], [foe])
    assert said(live, "blocks") and res.hp["me"] == pytest.approx(550.0)


def test_block_doubles_when_nearly_down_and_with_the_status():
    c = f("c", "party", block=0.2, ak={"block_low": 0.25})
    assert combat._block_of(c, "blow", "melee") == pytest.approx(0.2)
    c.hp = 100.0
    assert combat._block_of(c, "blow", "melee") == pytest.approx(0.4)
    c.hp = 1000.0
    c.status["block_double"] = {"turns": 3, "amount": 0.0}
    assert combat._block_of(c, "blow", "melee") == pytest.approx(0.4)
    c.hp = 100.0
    assert combat._block_of(c, "blow", "melee") == pytest.approx(0.8)
    assert combat._block_of(f("d", "party", block=0.7, status={"block_double": {"turns": 1, "amount": 0.0}}), "blow", "melee") == 1.0   # never above one


def test_the_chance_to_block_is_added_to_the_chance_to_hit(content):
    cfg = dict(content.config["combat"], hit_base=0.5, hit_per_speed=0.0, hit_min=0.0, hit_max=1.0)
    plain, keen, foe = f("a", "party", block=0.3), f("b", "party", block=0.3, ak={"block_to_hit": 1.0}), f("c", "foes")
    assert combat._hit_chance(cfg, plain, foe) == pytest.approx(0.5)
    assert combat._hit_chance(cfg, keen, foe) == pytest.approx(0.8)


def test_a_cover_takes_the_blow_aimed_at_an_ally(content):
    tank = f("tank", "party", hp=100000.0, attack=0.0, speed=9.0, ak={"cover_chance": 1.0})
    weak = f("weak", "party", hp=1000.0, attack=0.0, speed=9.0)
    foe = f("foe", "foes", hp=100000.0, attack=20.0, speed=1.0)
    res, live = go(content, [tank, weak], [foe], rounds=6)
    assert res.hp["weak"] == 1000.0 and res.hp["tank"] < 100000.0
    weak = f("weak", "party", hp=1000.0, attack=0.0, speed=9.0)
    foe = f("foe", "foes", hp=100000.0, attack=20.0, speed=1.0)
    res, live = go(content, [f("tank", "party", hp=100000.0, attack=0.0, speed=9.0), weak], [foe], rounds=6)   # no cover: the weak one is hit sometimes
    assert res.hp["weak"] < 1000.0


def test_a_skill_gives_block_until_the_next_turn(content):
    hero = me(["t_hit"], ak={"skill_block": 0.15})
    res, live = go(content, [hero], [idle()], {"t_hit": ab("Test Hit")})
    assert hero.status["block_up"]["amount"] == pytest.approx(0.15)
    hero = me([], ak={"skill_block": 0.15})   # a plain blow is no skill
    res, live = go(content, [hero], [idle()])
    assert "block_up" not in hero.status


def test_a_stun_rallies_the_party_up_to_three_times(content):
    stun = {"t_stun": ab("Test Stun", effects=[{"status": "stagger", "turns": 1}])}
    hero, friend = me(["t_stun"], ak={"rally_stagger": 0.05}), f("friend", "party", hp=1000.0, attack=0.0, speed=2.0)
    go(content, [hero, friend], [idle()], stun, rounds=1)
    assert friend.status["attack_up"]["amount"] == pytest.approx(0.05)
    hero, friend = me(["t_stun"], ak={"rally_stagger": 0.05}), f("friend", "party", hp=1000.0, attack=0.0, speed=2.0)
    go(content, [hero, friend], [idle()], stun, rounds=5)
    assert friend.status["attack_up"]["amount"] == pytest.approx(0.15)   # three, and no more
    hero, friend = me(["t_stun"]), f("friend", "party", hp=1000.0, attack=0.0, speed=2.0)
    go(content, [hero, friend], [idle()], stun, rounds=3)
    assert "attack_up" not in friend.status


def test_the_allies_in_the_holders_row_have_armour(content):
    seen = {}

    def watch(actor, allies, enemies):
        seen["row"] = stat_mod(next(a for a in allies if a.key == "mate"), "armour")
        seen["back"] = stat_mod(next(a for a in allies if a.key == "rear"), "armour")
        seen["self"] = stat_mod(actor, "armour")
        return ("blow", enemies[0])
    hero = me([], ak={"beside_armour": 0.1})
    mate, rear = f("mate", "party", speed=2.0), f("rear", "party", speed=2.0, row="back")
    go(content, [hero, mate, rear], [idle()], controllers={"me": watch})
    assert seen == {"row": pytest.approx(0.1), "back": 0, "self": 0}


def test_an_enemy_acts_sooner_with_enough_stacks():
    cfg = {"haste_share": 0.3, "slow_share": 0.3}
    a, b = f("a", "party", speed=5.0), f("b", "party", speed=5.0, ak={"frenzy": 5.0}, stacks={"bloodlust": 5})
    assert combat._rank(b, cfg) < combat._rank(a, cfg)
    b.stacks["bloodlust"] = 4
    assert combat._rank(a, cfg) < combat._rank(b, cfg)


def test_a_fighter_that_covers_with_spears_thrusts_at_a_foe_that_strikes_the_front_row(content):
    tank = f("tank", "party", hp=100000.0, attack=0.0, speed=9.0)
    pike = f("pike", "party", hp=100000.0, attack=20.0, speed=9.0, row="back", status={"spears": {"turns": 99, "amount": 0.3}})
    foe = f("foe", "foes", hp=100000.0, attack=5.0, speed=1.0)
    res, live = go(content, [tank, pike], [foe], rounds=3)
    assert said(live, "pike covers tank with a thrust at foe") and said(live, "spear wall")


def test_none_of_it_is_read_by_a_fighter_who_holds_none_of_it(content):
    spec = {"t_hit": ab("Test Hit")}
    one, live_one = go(content, [me(["t_hit"])], [idle()], spec, rounds=3)
    two, live_two = go(content, [me(["t_hit"], ak={})], [idle()], spec, rounds=3)
    assert one.hp == two.hp and live_one["log"] == live_two["log"]


# --- the validator ---------------------------------------------------------------------------------------------------------------------------------------

def test_the_new_fields_are_validated(content):
    assert validate(content) == []
    c = copy.deepcopy(content)
    c.skills["hold_the_line"]["ally_beside"] = "yes"
    c.skills["dragons_reach"]["vs_row"] = "middle"
    c.skills["halberd_mastery"]["foe_acted"] = 1
    c.skills["blood_hunger"]["stack"]["fade_step"] = 0
    c.abilities["ravaging_strike"]["stack_power"] = {"stack": "bloodlust", "per_stack": 0}
    c.skills["long_arm"]["gear"] = "pole"
    errors = validate(c)
    for needle in ("hold_the_line", "dragons_reach", "halberd_mastery", "blood_hunger", "ravaging_strike", "long_arm"):
        assert any(needle in e for e in errors), needle
