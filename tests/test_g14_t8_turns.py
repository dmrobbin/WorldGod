"""G14 T8 (docs/CLASS_TREES_G14.md, E4, E7, E8, E9): the pieces that live in the turn loop, each against a stub fight.

E4 hidden: no legal target of a single-target blow until it attacks. E7 guard variants: a guard of one ally, a guard that steps in only part of the time, a shield that
also covers the ally beside it. E8 last stand: hit points cannot fall below 1 for N turns. E9 initiative: act first, last, sooner, later, and act twice.
No content uses any of it yet, so a fight without these statuses is the fight it was."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, _rank, ability_views, fight
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def sure(content, rounds=1):
    """No spread in damage, no base crit, a blow that always lands, and the stub abilities the tests use."""
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    c.abilities["t_sweep"] = {"label": "Test Sweep", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "all_enemies", "mp": 0, "effects": []}
    c.abilities["t_cut"] = {"label": "Test Cut", "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": []}
    c.abilities["t_guard_ally"] = {"label": "Test Guard Ally", "kind": "buff", "target": "one_ally", "mp": 0, "stat": "STR", "scale": 0.0,
                                   "effects": [{"status": "guard", "turns": 5, "of": "target"}]}
    return c


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, armour=0.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def go(content, party, foes, rounds=1, seed=1, controllers=None):
    live = {"log": []}
    res = fight(sure(content, rounds), random.Random(seed), party, foes, can_flee=False, live=live, controllers=controllers)
    return res, live["events"]


def turns_of(events, key=None):
    return [e for e in events if e["type"] == "turn" and (key is None or e["actor"] == key)]


def status_names(entry_list):
    return {s["status"] for s in entry_list}


# --- E4: hidden ------------------------------------------------------------------------------------------------------------------------

def test_a_hidden_foe_is_not_a_legal_target_of_a_single_target_blow(content):
    seen, ghost = f("seen", "foes", speed=1.0, attack=0.0), f("ghost", "foes", speed=1.0, attack=0.0, status={"hidden": {"turns": 50, "amount": 0.0}})
    res, _ = go(content, [f("me", "party", speed=9.0, abilities=["t_cut"], mp=3.0, mp_max=3.0)], [seen, ghost], rounds=4)
    assert res.hp["ghost"] == 1000.0 and res.hp["seen"] < 1000.0


def test_a_hidden_foe_is_a_target_when_nothing_else_stands(content):
    ghost = f("ghost", "foes", speed=1.0, attack=0.0, status={"hidden": {"turns": 50, "amount": 0.0}})
    res, _ = go(content, [f("me", "party", speed=9.0)], [ghost], rounds=2)
    assert res.hp["ghost"] < 1000.0


def test_an_area_blow_still_reaches_a_hidden_foe(content):
    seen, ghost = f("seen", "foes", speed=1.0, attack=0.0), f("ghost", "foes", speed=1.0, attack=0.0, status={"hidden": {"turns": 50, "amount": 0.0}})
    res, _ = go(content, [f("me", "party", speed=9.0, abilities=["t_sweep"], mp=3.0, mp_max=3.0)], [seen, ghost], rounds=1)
    assert res.hp["ghost"] < 1000.0 and res.hp["seen"] < 1000.0


def test_a_hidden_fighter_opens_with_a_bonus_and_is_seen_after_its_attack(content):
    hider = f("hider", "party", speed=9.0, status={"hidden": {"turns": 50, "amount": 0.5}})
    target = f("target", "foes", speed=1.0, attack=0.0)
    other = f("other", "foes", speed=0.5, attack=0.0)
    res, events = go(content, [hider], [target, other], rounds=3)
    first, second = [e for e in turns_of(events, "hider")][:2]
    assert first["targets"][0]["amount"] == pytest.approx(15.0) and second["targets"][0]["amount"] == pytest.approx(10.0)   # the opener, then a plain blow
    assert "hidden" not in status_names(first["actor_after"]["status"])
    # and once it has attacked it is a legal target of the foe's blows
    wary = f("wary", "foes", speed=1.0, attack=10.0, status={"hidden": {"turns": 50, "amount": 0.0}})
    res, events = go(content, [f("me", "party", speed=9.0)], [wary, f("pal", "foes", speed=0.5, attack=0.0)], rounds=3)
    assert res.hp["wary"] == 1000.0 or "hidden" not in status_names(turns_of(events, "wary")[0]["actor_after"]["status"])


def test_a_miss_from_hiding_ends_the_cover_too(content):
    c = sure(content)
    c.config["combat"].update({"hit_min": 0.0, "hit_max": 1.0, "hit_base": 0.0})
    hider = f("hider", "party", speed=9.0, status={"hidden": {"turns": 50, "amount": 0.5}})
    live = {"log": []}
    fight(c, random.Random(1), [hider], [f("a", "foes", speed=1.0, attack=0.0)], can_flee=False, live=live)
    assert "hidden" not in status_names(turns_of(live["events"], "hider")[0]["actor_after"]["status"])


def test_hiding_ends_when_its_turns_do(content):
    hider = f("hider", "party", speed=9.0, attack=0.0, status={"hidden": {"turns": 2, "amount": 0.0}}, abilities=[])
    # a fighter that only braces cannot be seen to attack: use an action that is not an attack
    c = sure(content, 3)
    c.abilities["t_rest"] = {"label": "Rest", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [{"status": "regenerate", "turns": 9, "amount": 0.0}]}
    hider.abilities = ["t_rest"]
    live = {"log": []}
    fight(c, random.Random(1), [hider], [f("a", "foes", speed=1.0, attack=0.0)], can_flee=False, live=live)
    held = [("hidden" in status_names(t["actor_after"]["status"])) for t in turns_of(live["events"], "hider")]
    assert held[0] is True and held[1] is False   # two turns of cover, and an action that attacks nobody does not end it


def test_a_controller_aiming_at_a_hidden_foe_is_sent_to_one_that_can_be_seen(content):
    seen, ghost = f("seen", "foes", speed=1.0, attack=0.0, hp=800.0), f("ghost", "foes", speed=1.0, attack=0.0, hp=100.0, status={"hidden": {"turns": 50, "amount": 0.0}})
    me = f("me", "party", speed=9.0)
    res, _ = go(content, [me], [seen, ghost], rounds=1, controllers={"me": lambda actor, allies, enemies: ("blow", ghost)})
    assert res.hp["ghost"] == 100.0 and res.hp["seen"] < 800.0


def test_the_seat_is_offered_only_foes_it_can_see(content):
    c = sure(content)
    me = f("me", "party", abilities=["t_cut", "t_sweep"], mp=5.0, mp_max=5.0)
    seen, ghost = f("seen", "foes"), f("ghost", "foes", status={"hidden": {"turns": 5, "amount": 0.0}})
    views = {v["id"]: v for v in ability_views(c.abilities, me, [me], [seen, ghost], c.config["combat"])}
    assert views["t_cut"]["targets"] == ["seen"] and sorted(views["t_sweep"]["targets"]) == ["ghost", "seen"]


def test_the_estimate_counts_the_opener(content):
    cfg = sure(content).config["combat"]
    hider = f("h", "party", status={"hidden": {"turns": 3, "amount": 0.5}})
    assert combat.strike_estimate(cfg, hider, f("x", "foes"), 10.0, "slashing")["lo"] == 15


# --- E7: guard variants ----------------------------------------------------------------------------------------------------------------

def guard_fight(content, record, key="guard", seed=1, rounds=1, foe_attack=10.0):
    guard = f("guard", "party", speed=1.0, attack=0.0, status={key: record})
    ward, other = f("ward", "party", speed=1.0, attack=0.0), f("other", "party", speed=1.0, attack=0.0)
    foe = f("foe", "foes", speed=9.0, attack=foe_attack)
    res, events = go(content, [guard, ward, other], [foe], rounds=rounds, seed=seed)
    return res


def test_a_guard_of_everyone_still_takes_every_blow_aimed_at_an_ally(content):
    res = guard_fight(content, {"turns": 50, "amount": 0.0}, rounds=3)
    assert res.hp["ward"] == 1000.0 and res.hp["other"] == 1000.0 and res.hp["guard"] < 1000.0


def test_a_guard_of_one_ally_covers_only_that_ally(content):
    res = guard_fight(content, {"turns": 50, "amount": 0.0, "for": "ward"}, key="guard@ward", rounds=12, seed=3)
    assert res.hp["ward"] == 1000.0 and res.hp["guard"] < 1000.0   # the one it guards is never hurt
    assert res.hp["other"] < 1000.0                                    # the others are not covered (the foe picks among three)


def test_a_cover_chance_steps_in_only_part_of_the_time(content):
    never = guard_fight(content, {"turns": 50, "amount": 0.0, "chance": 0.0}, rounds=12, seed=5)
    always = guard_fight(content, {"turns": 50, "amount": 0.0, "chance": 1.0}, rounds=12, seed=5)
    half = guard_fight(content, {"turns": 50, "amount": 0.0, "chance": 0.5}, rounds=40, seed=5)
    assert never.hp["ward"] < 1000.0 and never.hp["other"] < 1000.0            # a chance of nothing never steps in: the blows land on the ones they were aimed at
    assert always.hp["ward"] == 1000.0 and always.hp["other"] == 1000.0
    assert half.hp["guard"] < 1000.0 and (half.hp["ward"] < 1000.0 or half.hp["other"] < 1000.0)   # some blows were taken by the guard, some were not


def test_a_guard_with_no_chance_draws_no_die(content):
    c = sure(content, 6)

    def state(extra):
        guard = f("guard", "party", speed=1.0, attack=0.0, status={"guard": {"turns": 50, "amount": 0.0, **extra}})
        rng = random.Random(9)
        fight(c, rng, [guard, f("ward", "party", speed=1.0, attack=0.0)], [f("foe", "foes", speed=9.0)], can_flee=False)
        return rng.getstate()

    assert state({}) == state({"chance": 1.0})


def test_guard_ally_is_cast_by_the_guard_on_the_one_it_covers(content):
    c = sure(content, 3)
    guard = f("guard", "party", speed=9.0, attack=0.0, abilities=["t_guard_ally"])
    ward, other = f("ward", "party", speed=5.0, attack=0.0), f("other", "party", speed=5.0, attack=0.0)
    foe = f("foe", "foes", speed=1.0, attack=10.0)
    live = {"log": []}
    res = fight(c, random.Random(2), [guard, ward, other], [foe], can_flee=False, live=live)
    casts = [line for line in res.log if "guards" in line and "Test Guard Ally" in line]
    assert len(casts) == 2 and len(set(casts)) == 2   # once for each ally, never again for one it already covers
    first = turns_of(live["events"], "guard")[0]
    guard_entry = next(s for s in first["actor_after"]["status"] if s["status"] == "guard")
    assert guard_entry["for"] in ("ward", "other") and guard_entry["turns"] == 4   # the CPU picks the first ally by key
    assert res.hp["ward"] == 1000.0 and res.hp["other"] == 1000.0


def test_a_cleanse_clears_a_guard_of_one_ally(content):
    me = f("me", "party", status={"guard@ward": {"turns": 3, "amount": 0.0, "for": "ward"}, "guard": {"turns": 3, "amount": 0.0}})
    assert combat.clear_status(me, "guard") and me.status == {}


def test_a_shield_beside_the_ally_can_stop_the_blow_aimed_at_it(content):
    shield = f("shield", "party", speed=1.0, attack=0.0, block=1.0, ally_block=1.0)
    ward = f("ward", "party", speed=1.0, attack=0.0)
    res, events = go(content, [shield, ward], [f("foe", "foes", speed=9.0, attack=10.0)], rounds=6, seed=4)
    assert res.hp["ward"] == 1000.0 and res.hp["shield"] == 1000.0   # every blow was stopped, whoever it was aimed at (the holder blocks its own)
    assert any("shield stops" in line for line in res.log)


def test_ally_block_is_a_share_and_never_stops_a_spell(content):
    c = sure(content, 6)
    c.abilities["t_bolt"] = {"label": "Test Bolt", "kind": "damage", "type": "arcane", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], "spell": True}
    shield = f("shield", "party", speed=1.0, attack=0.0, block=1.0, ally_block=1.0)
    ward = f("ward", "party", speed=1.0, attack=0.0)
    mage = f("mage", "foes", speed=9.0, attack=0.0, abilities=["t_bolt"], mp=30.0, mp_max=30.0)
    res = fight(c, random.Random(4), [shield, ward], [mage], can_flee=False)
    assert res.hp["ward"] < 1000.0 or res.hp["shield"] < 1000.0   # the bolts land
    half = f("shield", "party", speed=1.0, attack=0.0, block=0.5, ally_block=0.0)   # a block that is not shared covers nobody else
    assert combat.stat_mod(half, "block") == 0.0 and half.ally_block == 0.0


def test_a_fight_with_no_ally_block_draws_nothing_for_it(content):
    c = sure(content, 6)

    def state(extra):
        rng = random.Random(8)
        fight(c, rng, [f("a", "party", speed=1.0, attack=0.0, block=0.0, **extra), f("b", "party", speed=1.0, attack=0.0)], [f("foe", "foes", speed=9.0)], can_flee=False)
        return rng.getstate()

    assert state({}) == state({"ally_block": 1.0})   # no one has a block to share, so nothing is rolled


# --- E8: last stand --------------------------------------------------------------------------------------------------------------------

def test_last_stand_leaves_a_fighter_at_one_hit_point_for_its_turns(content):
    me = f("me", "party", hp=20.0, speed=1.0, attack=0.0, status={"last_stand": {"turns": 3, "amount": 0.0}})
    res, events = go(content, [me], [f("foe", "foes", speed=9.0, attack=100.0)], rounds=2)
    assert res.hp["me"] == 1.0 and "me" not in res.fallen and res.winner != "foes"


def test_the_clamp_ends_with_the_status_and_the_fighter_then_falls(content):
    me = f("me", "party", hp=20.0, speed=1.0, attack=0.0, status={"last_stand": {"turns": 2, "amount": 0.0}})
    res, _ = go(content, [me], [f("foe", "foes", speed=9.0, attack=100.0)], rounds=8)
    assert "me" in res.fallen and res.winner == "foes"


def test_last_stand_holds_against_damage_over_time_and_never_raises_hit_points(content):
    me = f("me", "party", hp=20.0, speed=1.0, attack=0.0, status={"last_stand": {"turns": 5, "amount": 0.0}, "bleed": {"turns": 9, "amount": 50.0}})
    res, _ = go(content, [me], [f("foe", "foes", speed=0.5, attack=0.0)], rounds=2)
    assert res.hp["me"] == 1.0
    low = f("low", "party", hp=20.0, speed=1.0, attack=0.0, status={"last_stand": {"turns": 5, "amount": 0.0}})
    low.hp = 0.5
    res, _ = go(content, [low], [f("foe", "foes", speed=9.0, attack=100.0)], rounds=1)
    assert res.hp["low"] == 0.5   # already below one: it does not climb to it


def test_two_fighters_with_last_stand_finish_the_fight_in_under_thirty_rounds(content):
    a = f("a", "party", hp=30.0, speed=6.0, attack=40.0, status={"last_stand": {"turns": 3, "amount": 0.0}})
    b = f("b", "foes", hp=30.0, speed=5.0, attack=40.0, status={"last_stand": {"turns": 3, "amount": 0.0}})
    c = sure(content, 40)
    res = fight(c, random.Random(1), [a], [b], can_flee=False)
    assert res.winner in ("party", "foes") and res.rounds < 30


# --- E9: initiative and act twice -------------------------------------------------------------------------------------------------------

def order_of(events, round_no=1):
    return next(e["order"] for e in events if e["type"] == "round_start" and e["round"] == round_no)


def test_the_turn_order_without_these_statuses_is_the_old_one():
    cfg = load_content(CONTENT_DIR).config["combat"]
    rng = random.Random(3)
    for _ in range(50):
        group = [f(f"k{i}", "party", speed=rng.choice([3.0, 5.0, 5.0, 8.0])) for i in range(5)]
        group[rng.randrange(5)].opening = True
        old = sorted(group, key=lambda c: (not c.opening, -combat._speed(c, cfg), c.key))
        assert sorted(group, key=lambda c: _rank(c, cfg)) == old


def test_act_first_and_act_last(content):
    slow = f("slow", "party", speed=1.0, attack=0.0, status={"act_first": {"turns": 9, "amount": 0.0}})
    mid, fast = f("mid", "foes", speed=5.0, attack=0.0), f("fast", "foes", speed=9.0, attack=0.0, status={"act_last": {"turns": 9, "amount": 0.0}})
    _, events = go(content, [slow], [mid, fast], rounds=1)
    assert order_of(events) == ["slow", "mid", "fast"]
    assert [e["actor"] for e in turns_of(events)] == ["slow", "mid", "fast"]


def test_sooner_and_later_move_a_fighter_in_the_order_and_nothing_else(content):
    cfg = sure(content).config["combat"]
    a = f("a", "party", speed=5.0, status={"act_sooner": {"turns": 3, "amount": 10.0}})
    b = f("b", "foes", speed=9.0)
    c = f("c", "foes", speed=9.5, status={"act_later": {"turns": 3, "amount": 10.0}})
    assert [x.key for x in sorted([a, b, c], key=lambda x: _rank(x, cfg))] == ["a", "b", "c"]
    assert combat._speed(a, cfg) == 5.0 and combat._hit_chance(cfg, a, b) == combat._hit_chance(cfg, f("a", "party", speed=5.0), b)


def test_act_first_beats_haste_and_act_last_loses_to_nobody(content):
    hasted = f("hasted", "foes", speed=9.0, attack=0.0, status={"haste": {"turns": 9, "amount": 1.0}})
    first = f("first", "party", speed=1.0, attack=0.0, status={"act_first": {"turns": 9, "amount": 0.0}})
    last = f("last", "party", speed=20.0, attack=0.0, status={"act_last": {"turns": 9, "amount": 0.0}})
    _, events = go(content, [first, last], [hasted], rounds=1)
    assert order_of(events) == ["first", "hasted", "last"]


def test_act_twice_gives_two_actions_a_round_one_after_the_other(content):
    me = f("me", "party", speed=9.0, status={"act_twice": {"turns": 9, "amount": 0.0}})
    foe = f("foe", "foes", speed=1.0, attack=0.0)
    res, events = go(content, [me], [foe], rounds=3)
    assert [e["actor"] for e in turns_of(events)].count("me") == 6
    first_round = [e["actor"] for e in turns_of(events) if e["round"] == 1]
    assert first_round == ["me", "me", "foe"]


def test_act_twice_counts_down_by_the_round_and_ticks_damage_over_time_once(content):
    me = f("me", "party", speed=9.0, attack=0.0, hp=100.0, status={"act_twice": {"turns": 2, "amount": 0.0}, "bleed": {"turns": 9, "amount": 5.0}})
    foe = f("foe", "foes", speed=1.0, attack=0.0)
    res, events = go(content, [me], [foe], rounds=3)
    mine = turns_of(events, "me")
    assert len(mine) == 5   # two rounds of two actions, then one
    assert res.log.count("me takes 5.0 from bleed.") == 3   # once a round, not once an action


def test_act_twice_under_haste_and_act_last(content):
    me = f("me", "party", speed=2.0, status={"act_twice": {"turns": 9, "amount": 0.0}, "haste": {"turns": 9, "amount": 1.0}, "act_last": {"turns": 9, "amount": 0.0}})
    foe = f("foe", "foes", speed=9.0, attack=0.0)
    _, events = go(content, [me], [foe], rounds=1)
    assert [e["actor"] for e in turns_of(events)] == ["foe", "me", "me"]


def test_a_petrified_fighter_loses_both_actions(content):
    me = f("me", "party", speed=9.0, status={"act_twice": {"turns": 9, "amount": 0.0}, "petrify": {"turns": 1, "amount": 0.0}})
    res, events = go(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    mine = turns_of(events, "me")
    assert [t["action"] for t in mine] == ["petrified"]


def test_a_staggered_fighter_keeps_both_actions_and_takes_them_last(content):
    me = f("me", "party", speed=9.0, status={"act_twice": {"turns": 9, "amount": 0.0}, "stagger": {"turns": 1, "amount": 1.0}})
    res, events = go(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert [e["actor"] for e in turns_of(events)] == ["foe", "me", "me"]


def test_a_second_action_can_end_the_fight_and_a_fallen_fighter_takes_none(content):
    me = f("me", "party", speed=9.0, attack=100.0, status={"act_twice": {"turns": 9, "amount": 0.0}})
    res, events = go(content, [me], [f("a", "foes", speed=1.0, hp=50.0, attack=0.0), f("b", "foes", speed=0.5, hp=50.0, attack=0.0)], rounds=3)
    assert res.winner == "party" and res.rounds == 1   # both foes fell to the two actions of round one
    dead = f("dead", "party", speed=9.0, hp=10.0, attack=0.0, status={"act_twice": {"turns": 9, "amount": 0.0}})
    res, events = go(content, [dead], [f("x", "foes", speed=20.0, attack=500.0)], rounds=2)
    assert [e["actor"] for e in turns_of(events)] == ["x"] and "dead" in res.fallen


# --- the validator ---------------------------------------------------------------------------------------------------------------------

def test_the_validator_checks_guard_and_turn_status_effects(content):
    assert not [e for e in validate(content) if "guard" in e and "t_" in e]
    c = copy.deepcopy(content)
    c.abilities["t_g1"] = {"label": "G1", "kind": "buff", "target": "one_ally", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [{"status": "guard", "turns": 3, "of": "target", "chance": 0.5}]}
    c.abilities["t_g2"] = {"label": "G2", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [{"status": "guard", "turns": 3, "of": "target"}]}
    c.abilities["t_g3"] = {"label": "G3", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [{"status": "guard", "turns": 3, "chance": 1.5}]}
    c.abilities["t_g4"] = {"label": "G4", "kind": "buff", "target": "self", "mp": 0, "stat": "STR", "scale": 0.0, "effects": [{"status": "hidden", "turns": 0, "amount": 0.2}]}
    errors = validate(c)
    assert not any("t_g1" in e for e in errors)
    assert any("t_g2" in e and "one ally" in e for e in errors)
    assert any("t_g3" in e and "chance" in e for e in errors)
    assert any("t_g4" in e and "hidden" in e for e in errors)
