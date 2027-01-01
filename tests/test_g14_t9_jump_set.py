"""G14 T9 (docs/CLASS_TREES_G14.md, E5, E6): Jump and Set, the two turn-loop stances, each against a stub fight.

E5 Jump: an ability with a `jump` key takes the fighter out of reach for 1 or 2 of its own turns, then lands on its own turn with the ability's blow ("can't be
countered" is a flag on that blow). E6 Set: an ability with a `set` key makes a stance; the holder strikes the first foe to act (or every foe, once each) before it acts,
and not a foe that had already acted when the stance was taken. No content uses either yet, so a fight without them is the fight it was."""
import copy
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, ability_views, fight
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def base(content, rounds=1):
    """No spread in damage, no base crit, a blow that always lands."""
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    return c


def ability(label, **spec):
    return {"label": label, "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], **spec}


def world(content, rounds=1):
    c = base(content, rounds)
    c.abilities["t_jump"] = ability("Test Jump", scale=2.0, jump={"turns": 1})
    c.abilities["t_jump2"] = ability("Test Long Jump", scale=2.0, jump={"turns": 2})
    c.abilities["t_jump_all"] = ability("Test Dive", scale=1.5, target="all_enemies", jump={"turns": 1})
    c.abilities["t_jump_quiet"] = ability("Test Silent Jump", scale=2.0, jump={"turns": 1, "no_counter": True})
    c.abilities["t_jump_rest"] = ability("Test Fall", scale=5.0, jump={"turns": 1, "rest": 0.3})
    c.abilities["t_set"] = ability("Test Set", target="self", set={"turns": 1})
    c.abilities["t_set2"] = ability("Test Long Set", target="self", set={"turns": 2, "every": True})
    c.abilities["t_set_all"] = ability("Test Hedge", target="self", set={"turns": 1, "every": True})
    c.abilities["t_set_stagger"] = ability("Test Shove", target="self", set={"turns": 1}, effects=[{"status": "stagger", "turns": 1}])
    c.abilities["t_sweep"] = ability("Test Sweep", target="all_enemies")
    c.abilities["t_petrify"] = {"label": "Test Gaze", "kind": "debuff", "target": "one_enemy", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [{"status": "petrify", "turns": 2}]}
    return c


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, armour=0.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def go(content, party, foes, rounds=1, seed=1, controllers=None):
    live = {"log": []}
    res = fight(world(content, rounds), random.Random(seed), party, foes, can_flee=False, live=live, controllers=controllers)
    return res, live["events"]


def turns_of(events, key=None):
    return [e for e in events if e["type"] == "turn" and (key is None or e["actor"] == key)]


def names(entries):
    return {s["status"] for s in entries}


def after(events, key, n):
    """The nth action of a fighter, and what it held after it."""
    return turns_of(events, key)[n]["actor_after"]["status"]


# --- E5: Jump -----------------------------------------------------------------------------------------------------------------------------

def test_a_jump_takes_the_fighter_out_of_reach_and_it_lands_on_its_next_turn(content):
    jumper, foe = f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump"]), f("foe", "foes", speed=5.0)
    res, events = go(content, [jumper], [foe], rounds=1)
    assert "airborne" in names(after(events, "jumper", 0))
    assert res.hp["jumper"] == 1000.0 and res.hp["foe"] == 1000.0   # nothing is struck on take-off, and the foe has no one to strike
    assert turns_of(events, "foe") == []
    res, events = go(content, [f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump"])], [f("foe", "foes", speed=5.0)], rounds=2)
    landing = [e for e in turns_of(events, "jumper") if e.get("landing")]
    assert len(landing) == 1 and landing[0]["targets"][0]["amount"] == pytest.approx(20.0)
    assert "airborne" not in names(landing[0]["actor_after"]["status"])
    assert res.hp["foe"] < 1000.0 and res.hp["foe"] == pytest.approx(980.0, abs=10.5)   # the landing, and the foe's blow on the ground after it


def test_a_jump_of_two_turns_spends_a_turn_in_the_air(content):
    kw = dict(speed=9.0, attack=0.0, abilities=["t_jump2"])
    res, events = go(content, [f("jumper", "party", **kw), f("anchor", "party", speed=1.0, attack=0.0)], [f("foe", "foes", speed=0.5, attack=0.0)], rounds=2)
    assert [e["action"] for e in turns_of(events, "jumper")] == ["ability", "airborne"] and res.hp["foe"] > 990.0   # (the anchor's plain blows are the only damage)
    assert "airborne" in names(after(events, "jumper", 1))
    res, events = go(content, [f("jumper", "party", **kw), f("anchor", "party", speed=1.0, attack=0.0)], [f("foe", "foes", speed=0.5, attack=0.0)], rounds=3)
    assert res.hp["foe"] == pytest.approx(980.0, abs=6.0)   # lands in round 3 for 200% (and the anchor's plain blows)
    assert [bool(e.get("landing")) for e in turns_of(events, "jumper")] == [False, False, True]


def test_a_fighter_in_the_air_is_not_a_target_of_a_blow_or_an_area_blow(content):
    jumper, anchor = f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump2"]), f("anchor", "party", speed=1.0, attack=0.0, hp=5000.0)
    sweeper = f("foe", "foes", speed=5.0, attack=10.0, abilities=["t_sweep"])
    res, events = go(content, [jumper, anchor], [sweeper], rounds=2)
    assert res.hp["jumper"] == 1000.0           # in the air for the foe's turns of rounds 1 and 2
    assert res.hp["anchor"] < 5000.0            # the area blow reached the one on the ground
    for e in turns_of(events, "foe"):
        assert "jumper" not in {t["key"] for t in e["targets"]}


def test_a_guard_in_the_air_does_not_take_the_blow(content):
    guard = f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump2"], status={"guard": {"turns": 50, "amount": 0.0}})
    anchor = f("anchor", "party", speed=1.0, attack=0.0, hp=5000.0)
    res, events = go(content, [guard, anchor], [f("foe", "foes", speed=5.0)], rounds=2)
    assert res.hp["jumper"] == 1000.0 and res.hp["anchor"] < 5000.0


def test_a_foe_in_the_air_is_out_of_reach_of_a_computer_and_a_controller(content):
    c = world(content, 1)
    foe = f("jumper", "foes", speed=9.0, attack=0.0, abilities=["t_jump2"])
    other = f("other", "foes", speed=1.0, attack=0.0)
    me = f("me", "party", speed=5.0)

    def seat(actor, allies, enemies):
        return ("blow", foe)   # aimed at the foe in the air
    live = {"log": []}
    res = fight(c, random.Random(1), [me], [foe, other], can_flee=False, live=live, controllers={"me": seat})
    assert res.hp["jumper"] == 1000.0 and res.hp["other"] < 1000.0   # the blow went to the one that could be struck
    # the views of a fighter with an ability list leave it out too
    caster = f("caster", "party", abilities=["t_cut2"])
    c.abilities["t_cut2"] = ability("Test Cut")
    views = ability_views(c.abilities, caster, [caster], [foe_in_the_air(), other], c.config["combat"])
    assert views[0]["targets"] == ["other"]


def foe_in_the_air():
    return f("jumper", "foes", status={"airborne": {"turns": 1, "amount": 0.0, "ability": "t_jump", "target": "x"}})


def test_when_every_foe_is_in_the_air_the_rest_wait_and_nothing_breaks(content):
    res, events = go(content, [f("me", "party", speed=1.0)], [f("jumper", "foes", speed=9.0, attack=0.0, abilities=["t_jump2"])], rounds=2)
    assert turns_of(events, "me") == [] and res.hp["me"] == 1000.0
    res, events = go(content, [f("me", "party", speed=1.0)], [f("jumper", "foes", speed=9.0, attack=0.0, abilities=["t_jump2"])], rounds=3)
    assert res.hp["me"] < 1000.0   # it landed in round 3, and the blow is the ability's


def test_a_jump_at_every_foe_lands_on_each(content):
    res, _ = go(content, [f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump_all"])], [f("a", "foes", speed=1.0, attack=0.0), f("b", "foes", speed=1.0, attack=0.0)], rounds=2)
    assert res.hp["a"] == pytest.approx(985.0) and res.hp["b"] == pytest.approx(985.0)


def test_a_jump_at_one_foe_gives_the_rest_a_share_of_the_landing(content):
    res, _ = go(content, [f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump_rest"])],
                [f("a", "foes", hp=500.0, speed=1.0, attack=0.0), f("b", "foes", speed=1.0, attack=0.0), f("c", "foes", speed=1.0, attack=0.0)], rounds=2)
    assert res.hp["a"] == pytest.approx(450.0) and res.hp["b"] == pytest.approx(985.0) and res.hp["c"] == pytest.approx(985.0)   # 50, then 30% of it for the others


def test_a_landing_goes_to_another_foe_when_the_one_it_chose_has_fallen(content):
    killer = f("killer", "party", speed=7.0, attack=100.0)
    res, events = go(content, [f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump"]), killer],
                     [f("weak", "foes", hp=50.0, speed=1.0, attack=0.0), f("strong", "foes", speed=0.5, attack=0.0)], rounds=2)
    assert res.hp["weak"] == 0.0
    landing = [e for e in turns_of(events, "jumper") if e.get("landing")][0]
    assert [t["key"] for t in landing["targets"]] == ["strong"]


def test_the_landing_of_a_jump_that_cannot_be_countered_is_not_answered(content):
    def run(ability_id):
        counterer = f("foe", "foes", speed=1.0, attack=10.0, counters={"hit": 0.6, "dodge": 0.6})
        _, events = go(content, [f("jumper", "party", speed=9.0, attack=0.0, abilities=[ability_id])], [counterer], rounds=2)
        return [e for e in turns_of(events, "jumper") if e.get("landing")][0]
    answered, quiet = run("t_jump"), run("t_jump_quiet")
    assert any(t.get("countered") for t in answered["targets"])
    assert not any(t.get("countered") for t in quiet["targets"]) and quiet["actor_after"]["hp"] == 1000.0


def test_the_second_action_of_an_act_twice_round_is_not_spent_in_the_air(content):
    jumper = f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump2"], status={"act_twice": {"turns": 50, "amount": 0.0}})
    res, events = go(content, [jumper, f("anchor", "party", speed=1.0, attack=0.0)], [f("foe", "foes", speed=0.5, attack=0.0)], rounds=2)
    assert [e["action"] for e in turns_of(events, "jumper")] == ["ability", "airborne"]   # the take-off, then the turn in the air; neither has a second action


def test_the_stances_end_with_the_fight(content):
    jumper = f("jumper", "party", speed=9.0, attack=0.0, abilities=["t_jump2"])
    holder = f("holder", "party", speed=8.0, attack=0.0, abilities=["t_set2"])
    go(content, [jumper, holder], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert "airborne" not in jumper.status and "set" not in holder.status


# --- E6: Set ------------------------------------------------------------------------------------------------------------------------------

def reactions(events, holder=None):
    return [e for e in events if e["type"] == "turn" and e.get("reaction") == "set" and (holder is None or e["actor"] == holder)]


def test_a_set_strikes_the_first_foe_to_act_before_it_acts(content):
    holder = f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set"])
    a, b = f("a", "foes", speed=6.0, attack=10.0), f("b", "foes", speed=5.0, attack=10.0)
    res, events = go(content, [holder], [a, b], rounds=1)
    assert res.hp["a"] == 990.0 and res.hp["b"] == 1000.0   # the first foe to act, and only the first
    log = [(e["type"], e.get("actor"), e.get("reaction")) for e in events if e["type"] == "turn"]
    assert log[0] == ("turn", "holder", None) and log[1] == ("turn", "holder", "set") and log[2][1] == "a"   # the stance, the strike, then the foe's own action
    assert "set" in names(after(events, "holder", 0))
    assert reactions(events)[0]["targets"][0]["key"] == "a" and reactions(events)[0]["targets"][0]["amount"] == pytest.approx(10.0)


def test_a_set_does_not_strike_a_foe_that_had_already_acted(content):
    def run(rounds):
        holder = f("holder", "party", speed=3.0, attack=0.0, abilities=["t_set"])
        a = f("a", "foes", speed=6.0, attack=0.0)   # acts before the holder takes its stand
        return go(content, [holder], [a], rounds=rounds)
    res, events = run(1)
    assert res.hp["a"] == 1000.0 and reactions(events) == []
    res, events = run(2)   # the next round it is the first foe to act, and the stand is still held
    assert res.hp["a"] == 990.0 and len(reactions(events)) == 1


def test_a_set_that_is_made_part_way_through_a_round_strikes_the_foes_still_to_act(content):
    holder = f("holder", "party", speed=3.0, attack=0.0, abilities=["t_set_all"])
    early, late = f("early", "foes", speed=6.0, attack=0.0), f("late", "foes", speed=1.0, attack=0.0)
    res, events = go(content, [holder], [early, late], rounds=1)
    assert res.hp["early"] == 1000.0 and res.hp["late"] == 990.0


def test_a_set_at_every_foe_strikes_each_foe_once(content):
    foes = [f("a", "foes", speed=6.0, attack=0.0), f("b", "foes", speed=5.0, attack=0.0), f("c", "foes", speed=4.0, attack=0.0)]
    res, events = go(content, [f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set_all"])], foes, rounds=1)
    assert [res.hp[k] for k in "abc"] == [990.0, 990.0, 990.0] and len(reactions(events)) == 3
    # a foe that acts twice is struck once for the round
    twice = f("a", "foes", speed=6.0, attack=0.0, status={"act_twice": {"turns": 50, "amount": 0.0}})
    res, events = go(content, [f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set_all"])], [twice], rounds=1)
    assert res.hp["a"] == 990.0 and len(reactions(events)) == 1


def test_a_set_stands_for_the_turns_it_was_given(content):
    def run(ability_id, rounds):
        calls = []

        def seat(actor, allies, enemies):
            calls.append(1)
            return ("ability", ability_id, actor) if len(calls) == 1 else ("brace",)
        foes = [f("a", "foes", speed=5.0, attack=0.0), f("b", "foes", speed=4.0, attack=0.0)]
        _, events = go(content, [f("holder", "party", speed=9.0, attack=0.0, abilities=[ability_id])], foes, rounds=rounds, controllers={"holder": seat})
        return [e["round"] for e in reactions(events)]
    assert run("t_set_all", 3) == [1, 1]            # one turn: this round's foes, and it is gone when the holder's next turn begins
    assert run("t_set2", 4) == [1, 1, 2, 2]         # two turns: the next round's foes too (every foe, once a round), and then no more


def test_a_set_that_is_not_every_foe_is_spent_on_the_first(content):
    res, events = go(content, [f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set"])], [f("a", "foes", speed=6.0, attack=0.0), f("b", "foes", speed=5.0, attack=0.0)], rounds=1)
    assert len(reactions(events)) == 1 and res.hp["a"] == 990.0 and res.hp["b"] == 1000.0
    assert "set" not in names(reactions(events)[0]["actor_after"]["status"])   # the stand was spent by the strike


def test_a_computer_does_not_take_a_set_again_while_it_holds_one(content):
    holder = f("holder", "party", speed=9.0, attack=10.0, abilities=["t_set2"])
    res, events = go(content, [holder], [f("a", "foes", speed=5.0, attack=0.0)], rounds=2)
    actions = [(e["round"], e["action"]) for e in turns_of(events, "holder") if not e.get("reaction")]
    assert actions == [(1, "ability"), (2, "blow")]   # the stand holds into round 2, so it makes its plain blow instead


def test_a_set_that_kills_the_foe_takes_its_action_from_it(content):
    holder = f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set"])
    res, events = go(content, [holder], [f("a", "foes", hp=5.0, speed=6.0, attack=50.0)], rounds=1)
    assert res.hp["a"] == 0.0 and res.hp["holder"] == 1000.0 and turns_of(events, "a") == []


def test_a_set_that_staggers_sends_the_foe_to_the_back_of_the_round(content):
    holder = f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set_stagger"])
    res, events = go(content, [holder], [f("a", "foes", speed=6.0, attack=50.0), f("b", "foes", speed=5.0, attack=50.0)], rounds=1)
    assert [e["actor"] for e in turns_of(events) if not e.get("reaction")] == ["holder", "b", "a"]   # the foe it caught acts after the one it did not
    assert [e["action"] for e in turns_of(events, "a")] != ["petrified"]   # and it still acts


def test_a_petrified_holder_does_not_strike(content):
    holder = f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set_all"])
    stunner = f("a", "foes", speed=6.0, attack=0.0, abilities=["t_petrify"])
    bystander = f("b", "foes", speed=5.0, attack=0.0)
    res, events = go(content, [holder], [stunner, bystander], rounds=1)
    assert res.hp["a"] == 990.0 and res.hp["b"] == 1000.0   # the petrifier was struck before it acted; it then petrified the holder, who strikes no one more


def test_a_petrified_foe_is_not_struck_and_a_hidden_foe_is_not_either(content):
    holder = f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set"])
    res, _ = go(content, [holder], [f("a", "foes", speed=6.0, attack=0.0, status={"petrify": {"turns": 5, "amount": 0.0}}), f("b", "foes", speed=5.0, attack=0.0)], rounds=1)
    assert res.hp["a"] == 1000.0 and res.hp["b"] == 990.0   # the petrified foe is not acting; the Set waits for one that is
    holder = f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set"])
    res, _ = go(content, [holder], [f("a", "foes", speed=6.0, attack=0.0, status={"hidden": {"turns": 5, "amount": 0.0}}), f("b", "foes", speed=5.0, attack=0.0)], rounds=1)
    assert res.hp["a"] == 1000.0 and res.hp["b"] == 990.0


def test_a_foe_can_hold_a_set_against_the_party(content):
    res, events = go(content, [f("me", "party", speed=6.0, attack=0.0)], [f("holder", "foes", speed=9.0, attack=0.0, abilities=["t_set"])], rounds=1)
    assert res.hp["me"] == 990.0 and len(reactions(events, "holder")) == 1


def test_a_set_has_no_estimate_in_the_list_and_the_view_is_a_self_cast(content):
    c = world(content)
    caster = f("caster", "party", abilities=["t_set"])
    view = ability_views(c.abilities, caster, [caster], [f("a", "foes")], c.config["combat"])[0]
    assert view["targets"] == ["caster"] and "estimate" not in view


def test_the_tape_names_the_stances_and_the_reaction(content):
    holder = f("holder", "party", speed=9.0, attack=0.0, abilities=["t_set_all"])
    _, events = go(content, [holder], [f("a", "foes", speed=6.0, attack=0.0)], rounds=1)
    stance = [s for s in after(events, "holder", 0) if s["status"] == "set"][0]
    assert stance["every"] is True and stance["turns"] >= 1
    assert reactions(events)[0]["label"] == "Test Hedge"


# --- the validator ----------------------------------------------------------------------------------------------------------------------------

def test_the_validator_accepts_a_good_jump_and_set_and_refuses_a_bad_one(content):
    c = world(content)
    assert [e for e in validate(c) if "t_" in e] == []
    bad = copy.deepcopy(c)
    bad.abilities["t_bad1"] = ability("Bad One", jump={"turns": 3})
    bad.abilities["t_bad2"] = ability("Bad Two", kind="heal", jump={"turns": 1})
    bad.abilities["t_bad3"] = ability("Bad Three", target="self", jump={"turns": 1})
    bad.abilities["t_bad4"] = ability("Bad Four", jump={"turns": 1, "rest": 2.0})
    bad.abilities["t_bad5"] = ability("Bad Five", target="all_enemies", jump={"turns": 1, "rest": 0.5})
    bad.abilities["t_bad6"] = ability("Bad Six", target="self", set={"turns": 0})
    bad.abilities["t_bad7"] = ability("Bad Seven", set={"turns": 1})                      # a set is aimed at self
    bad.abilities["t_bad8"] = ability("Bad Eight", target="self", set={"turns": 1, "every": "yes"})
    bad.abilities["t_bad9"] = ability("Bad Nine", jump={"turns": 1}, set={"turns": 1})
    bad.abilities["t_bad10"] = ability("Bad Ten", target="self", set={"turns": 1}, stack_spend={"stack": "x", "per_stack": 1})
    errors = validate(bad)
    for n in range(1, 11):
        assert any(f"ability t_bad{n}:" in e for e in errors), n
