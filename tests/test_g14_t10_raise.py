"""G14 T10 (docs/CLASS_TREES_G14.md, E10, E11): resurrection in the middle of a fight, and lifesteal as a skill's own effect.

E10: a fallen ally is raised (an ability with `revive`), or a fighter that would fall rises once (the `rise` status, Phoenix). A fall counts only when the fight ends, so
one raised never reaches the result's `fallen` (the list the fall screen is built from) and the outro never says it fell. E11: an ability's `lifesteal` is checked by
the validator, and a passive can give lifesteal to skills only. No content uses any of it yet."""
import copy
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, ability_views, fight, outro_of
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def ability(label, **spec):
    return {"label": label, "kind": "damage", "type": "slashing", "stat": "STR", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], **spec}


def world(content, rounds=1):
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    c.abilities["t_raise"] = ability("Test Raise", kind="heal", scale=0.0, target="one_ally", revive={"share": 0.3})
    c.abilities["t_raise_once"] = ability("Test Raise Once", kind="heal", scale=0.0, target="one_ally", revive={"share": 0.3, "once": True})
    c.abilities["t_raise_all"] = ability("Test Ascension", kind="heal", scale=1.0, target="all_allies", revive={"share": 0.5})
    c.abilities["t_sweep"] = ability("Test Sweep", target="all_enemies")
    c.abilities["t_leech"] = ability("Test Leech", scale=10.0, lifesteal=0.5)
    c.abilities["t_plain"] = ability("Test Plain", scale=10.0)
    return c


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, armour=0.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def downed(key, side, hp=5.0, max_hp=1000.0, **extra):
    """A fighter already close to falling: its best is `max_hp`, its hit points `hp`."""
    c = f(key, side, hp=max_hp, **extra)
    c.hp = hp
    return c


def go(content, party, foes, rounds=1, seed=1, controllers=None):
    live = {"log": []}
    c = world(content, rounds)
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live, controllers=controllers)
    return res, live["events"], c, live


def turns_of(events, key=None):
    return [e for e in events if e["type"] == "turn" and (key is None or e["actor"] == key)]


def names(entries):
    return {s["status"] for s in entries}


TAUNT = {"taunt": {"turns": 50, "amount": 0.0}}


# --- E10: raising a fallen ally -----------------------------------------------------------------------------------------------------------

def raise_fight(content, healer_abilities=("t_raise",), **kw):
    weak = downed("weak", "party", speed=1.0, attack=0.0, status=dict(TAUNT))
    healer = f("healer", "party", speed=5.0, attack=0.0, hp=10000.0, abilities=list(healer_abilities))
    killer = f("killer", "foes", speed=9.0, attack=100.0)
    return go(content, [weak, healer], [killer], **kw)


def test_a_fallen_ally_is_raised_mid_fight_and_is_not_in_the_result_that_the_fall_screen_reads(content):
    res, events, c, live = raise_fight(content)
    assert res.fallen == [] and res.hp["weak"] == pytest.approx(300.0)   # 30% of its best, and it never reaches the list of the fallen
    fell = [t for e in turns_of(events, "killer") for t in e["targets"] if t.get("fell")]
    assert [t["key"] for t in fell] == ["weak"]                         # it did fall, on the tape, before it was raised
    raised = [t for e in turns_of(events, "healer") for t in e["targets"] if t.get("revived")]
    assert [t["key"] for t in raised] == ["weak"] and raised[0]["hp_after"] == pytest.approx(300.0)
    assert "taunt" not in names(raised[0]["status_after"])               # its statuses are cleared
    outro = outro_of(c, events, "weak", live)
    assert not [r for r in outro["fighters"] if r["key"] == "weak"][0]["fell"]   # the page never says it fell


def test_one_still_down_at_the_end_of_the_fight_falls(content):
    weak = downed("weak", "party", speed=1.0, attack=0.0, status=dict(TAUNT))
    res, events, c, live = go(content, [weak, f("healer", "party", speed=5.0, attack=0.0, hp=10000.0)], [f("killer", "foes", speed=9.0, attack=100.0)])
    assert res.fallen == ["weak"] and res.hp["weak"] == 0.0 and res.killers == {"weak": "killer"}
    outro = outro_of(c, events, "weak", live)
    assert [r for r in outro["fighters"] if r["key"] == "weak"][0]["fell"]


def test_the_ability_that_raises_is_once_a_fight_when_it_says_so(content):
    a, b = downed("a", "party", speed=1.0, attack=2.0), downed("b", "party", speed=1.0, attack=1.0)
    for p in (a, b):
        p.status = {}
    healer = f("healer", "party", speed=5.0, attack=0.0, hp=10 ** 9, abilities=["t_raise_once"])
    killer = f("killer", "foes", speed=9.0, attack=0.0, hp=10 ** 9, stats={"STR": 100000.0}, abilities=["t_sweep"])
    calls = []

    def seat(actor, allies, enemies):
        calls.append(1)
        return ("ability", "t_raise_once", a if len(calls) == 1 else b)
    res, events, c, live = go(content, [a, b, healer], [killer], rounds=2, controllers={"healer": seat})
    assert len(calls) == 2
    assert "healer has no more of Test Raise Once this fight." in res.log     # the second try is refused
    assert "b" in res.fallen                                                   # so the second one stays down


def test_a_computer_raises_the_most_powerful_fallen_ally_first_and_only_a_fallen_one(content):
    big, small = downed("big", "party", speed=1.0, attack=50.0), downed("small", "party", speed=1.0, attack=1.0)
    big.status, small.status = {}, {}
    healer = f("healer", "party", speed=5.0, attack=0.0, hp=10 ** 9, abilities=["t_raise"])
    killer = f("killer", "foes", speed=9.0, attack=0.0, hp=10 ** 9, stats={"STR": 100000.0}, abilities=["t_sweep"])
    res, events, c, live = go(content, [big, small, healer], [killer], rounds=1)
    raised = [t["key"] for e in turns_of(events, "healer") for t in e["targets"] if t.get("revived")]
    assert raised == ["big"] and res.fallen == ["small"]
    # nobody has fallen: it does not waste the turn on a raise
    res, events, c, live = go(content, [f("healer", "party", speed=5.0, attack=0.0, hp=10 ** 9, abilities=["t_raise"])], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert not [t for e in turns_of(events, "healer") for t in e["targets"] if t.get("revived")]


def test_an_ability_that_reaches_all_allies_heals_the_living_and_raises_the_fallen(content):
    weak = downed("weak", "party", speed=1.0, attack=0.0, status=dict(TAUNT))
    hurt = downed("hurt", "party", hp=100.0, speed=1.0, attack=0.0)
    healer = f("healer", "party", speed=5.0, attack=0.0, hp=10000.0, abilities=["t_raise_all"])
    res, events, c, live = go(content, [weak, hurt, healer], [f("killer", "foes", speed=9.0, attack=100.0)])
    assert "weak" not in res.fallen and res.hp["weak"] == pytest.approx(500.0)   # 50% of its best
    assert res.hp["hurt"] > 100.0


def test_a_foe_raised_gives_back_its_loot_and_its_kill(content):
    loot = {"hide": 1.0}
    gone = downed("gone", "foes", speed=1.0, attack=0.0, status=dict(TAUNT), loot=dict(loot))
    shaman = f("shaman", "foes", speed=5.0, attack=0.0, hp=10000.0, abilities=["t_raise"])
    res, events, c, live = go(content, [f("me", "party", speed=9.0, attack=100.0, hp=10000.0)], [gone, shaman], rounds=2)   # a foe plans its move at the end of its last turn: the raise comes in round 2
    raised = [t for e in turns_of(events, "shaman") for t in e["targets"] if t.get("revived")]
    assert [t["key"] for t in raised] == ["gone"] and raised[0]["hp_after"] == pytest.approx(300.0)
    if "gone" not in res.fallen:   # (it may be struck down again in round 2: then it is that second fall that counts)
        assert res.loot == {} and "gone" not in res.killers and res.hp["gone"] > 0


def test_a_summoned_creature_that_fell_cannot_be_raised(content):
    weak = downed("weak", "party", speed=1.0, attack=0.0, status=dict(TAUNT))
    c = world(content)
    ally = f("ally", "party", speed=5.0, hp=10000.0, abilities=["t_raise"])
    weak.hp = 0.0
    ghost = f("ghost", "party", hp=0.0, summoned_by="someone")   # a summoned creature that fell: gone for good, never offered
    views = ability_views(c.abilities, ally, [weak, ally, ghost], [f("foe", "foes")], c.config["combat"])
    assert views[0]["targets"] == ["weak"]


def test_the_list_offers_a_raise_only_for_the_fallen_and_says_why_not(content):
    c = world(content)
    healer = f("healer", "party", abilities=["t_raise", "t_raise_once"])
    fallen = f("down", "party", hp=0.0)
    view = ability_views(c.abilities, healer, [healer, fallen], [f("foe", "foes")], c.config["combat"])[0]
    assert view["targets"] == ["down"] and view["usable"] is True
    view = ability_views(c.abilities, healer, [healer, f("up", "party")], [f("foe", "foes")], c.config["combat"])[0]
    assert view["targets"] == [] and view["usable"] is False and view["reason"] == "No ally has fallen."
    healer.spent.add("t_raise_once")
    view = ability_views(c.abilities, healer, [healer, fallen], [f("foe", "foes")], c.config["combat"])[1]
    assert view["usable"] is False and view["reason"] == "Once a fight, and it has been used."


# --- E10: the fighter that rises ---------------------------------------------------------------------------------------------------------

def test_a_fighter_that_would_fall_rises_once_and_the_second_fall_counts(content):
    me = downed("me", "party", hp=50.0, speed=1.0, attack=0.0, status={"rise": {"turns": 50, "amount": 0.5}, "taunt": {"turns": 50, "amount": 0.0}})
    res, events, c, live = go(content, [me], [f("foe", "foes", speed=9.0, attack=600.0)], rounds=1)
    assert res.fallen == [] and res.hp["me"] == pytest.approx(500.0)
    assert "rise" not in names(turns_of(events, "foe")[0]["targets"][0]["status_after"]) and turns_of(events, "foe")[0]["targets"][0]["revived"] is True
    me = downed("me", "party", hp=50.0, speed=1.0, attack=0.0, status={"rise": {"turns": 50, "amount": 0.5}})
    res, events, c, live = go(content, [me], [f("foe", "foes", speed=9.0, attack=600.0)], rounds=2)
    assert res.fallen == ["me"] and res.hp["me"] == 0.0   # 50 -> up to 500 in round 1, felled in round 2, and there is no second rise


def test_a_fighter_that_would_fall_to_a_bleed_rises_too(content):
    me = downed("me", "party", hp=50.0, speed=5.0, attack=0.0, status={"rise": {"turns": 50, "amount": 0.5}, "bleed": {"turns": 5, "amount": 100.0}})
    res, events, c, live = go(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert res.fallen == [] and res.hp["me"] == pytest.approx(500.0, abs=3.0)   # (and the foe's plain blow, after it)
    ticks = [e for e in events if e["type"] == "tick"]
    assert ticks and ticks[0]["fell"] is False


# --- E11: lifesteal ---------------------------------------------------------------------------------------------------------------------

def test_the_lifesteal_share_of_an_ability_heals_the_user(content):
    me = downed("me", "party", hp=500.0, speed=9.0, abilities=["t_leech"])
    res, events, c, live = go(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    first = turns_of(events, "me")[0]
    assert first["targets"][0]["amount"] == pytest.approx(100.0) and first["actor_after"]["hp"] == pytest.approx(550.0)   # half of the 100 it landed
    me = downed("me", "party", hp=500.0, speed=9.0, abilities=["t_plain"])
    res, events, c, live = go(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert turns_of(events, "me")[0]["actor_after"]["hp"] == pytest.approx(500.0)


def test_a_passive_that_gives_lifesteal_to_skills_only_does_not_heal_a_plain_blow_or_a_spell(content):
    scoped = [{"key": "lifesteal", "amount": 0.2, "applies_to": ("skill",), "delivery": ()}]
    me = downed("me", "party", hp=500.0, speed=9.0, abilities=["t_plain"], scoped=list(scoped))
    res, events, c, live = go(content, [me], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert turns_of(events, "me")[0]["actor_after"]["hp"] == pytest.approx(520.0)   # 20% of the 100 a skill landed
    plain = downed("me", "party", hp=500.0, speed=9.0, attack=100.0, scoped=list(scoped))   # a basic blow is not a skill
    res, events, c, live = go(content, [plain], [f("foe", "foes", speed=1.0, attack=0.0)], rounds=1)
    assert turns_of(events, "me")[0]["actor_after"]["hp"] == pytest.approx(500.0)


# --- the validator -----------------------------------------------------------------------------------------------------------------------

def test_the_validator_checks_lifesteal_revive_and_rise(content):
    c = world(content)
    assert [e for e in validate(c) if "t_" in e] == []
    bad = copy.deepcopy(c)
    bad.abilities["t_bad1"] = ability("Bad One", lifesteal=1.5)
    bad.abilities["t_bad2"] = ability("Bad Two", lifesteal=0.0)
    bad.abilities["t_bad3"] = ability("Bad Three", kind="heal", lifesteal=0.2)
    bad.abilities["t_bad4"] = ability("Bad Four", kind="heal", target="one_ally", revive={"share": 0.0})
    bad.abilities["t_bad5"] = ability("Bad Five", kind="heal", target="one_ally", revive={"share": 0.3, "once": "yes"})
    bad.abilities["t_bad6"] = ability("Bad Six", revive={"share": 0.3})                      # a damage ability aimed at an enemy
    bad.abilities["t_bad7"] = {"label": "Bad Seven", "kind": "buff", "stat": "STR", "scale": 0.0, "target": "self", "mp": 0, "effects": [{"status": "rise", "turns": 5, "amount": 2.0}]}
    errors = validate(bad)
    for n in range(1, 8):
        assert any(f"ability t_bad{n}:" in e for e in errors), n
    good = copy.deepcopy(c)
    good.abilities["t_good"] = {"label": "Good", "kind": "buff", "stat": "STR", "scale": 0.0, "target": "self", "mp": 0, "effects": [{"status": "rise", "turns": 50, "amount": 0.5}]}
    assert [e for e in validate(good) if "t_good" in e] == []
