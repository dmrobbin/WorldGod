"""T53 (docs/CONTROL_REWORK.md): the control rework. Stun is gone: stagger keeps the turn but acts last and deals less; fear keeps the turn but allows only an attack or a brace
and deals less; petrify (and freeze, shock, charm) take the turn, and a fighter that has lost a turn is steady for its next, so none of the four can land and no one loses two in a
row. Each against a stub fight, with no spread in the damage."""
import copy
import random
import re
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, ability_views, fight
from worldgod.content import load_content, validate_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def _spec(label, status=None, turns=2, kind="debuff", target="one_enemy", **more):
    return {"label": label, "kind": kind, "type": "slashing", "stat": "STR", "scale": 0.0 if kind == "debuff" else 1.0, "target": target, "mp": 0,
            "effects": [{"status": status, "turns": turns}] if status else [], **more}


@pytest.fixture(scope="module")
def content():
    c = load_content(CONTENT_DIR)
    c.abilities["t_stagger"] = _spec("Test Stagger", "stagger")
    c.abilities["t_freeze"] = _spec("Test Freeze", "freeze", 1)
    c.abilities["t_petrify"] = _spec("Test Gaze", "petrify", 1)
    c.abilities["t_cut"] = _spec("Test Cut", kind="damage", scale=1.0)
    c.abilities["t_pick2"] = _spec("Test Gaze Two", kind="damage", scale=1.0, target="all_enemies", targets=2)
    c.abilities["t_pick9"] = _spec("Test Gaze Nine", kind="damage", scale=1.0, target="all_enemies", targets=9)
    return c


def sure(content, rounds=1):
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    return c


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def go(content, party, foes, rounds=1, seed=1, controllers=None):
    live = {"log": []}
    res = fight(sure(content, rounds), random.Random(seed), party, foes, can_flee=False, live=live, controllers=controllers)
    return res, live["events"], live["log"]


def turns_of(events, key=None):
    return [e for e in events if e["type"] == "turn" and (key is None or e["actor"] == key) and not e.get("reaction")]


def acts(events, key):
    return [e["action"] for e in turns_of(events, key)]


def st(turns=9, amount=1.0):
    return {"turns": turns, "amount": amount}


# --- stagger ---------------------------------------------------------------------------------------------------------------------------------------

def test_a_staggered_fighter_deals_a_quarter_less_and_an_unstaggered_one_does_not(content):
    res, _, _ = go(content, [f("me", "party", attack=100.0, speed=9.0)], [f("foe", "foes", attack=0.0, speed=1.0)])
    assert res.hp["foe"] == pytest.approx(900.0)
    res, _, _ = go(content, [f("me", "party", attack=100.0, speed=9.0, status={"stagger": st()})], [f("foe", "foes", attack=0.0, speed=1.0)])
    assert res.hp["foe"] == pytest.approx(925.0)


def test_the_cut_covers_a_skill_as_well(content):
    me = lambda **k: f("me", "party", attack=100.0, speed=9.0, abilities=["t_cut"], mp=9.0, mp_max=9.0, **k)   # noqa: E731
    plain, _, _ = go(content, [me()], [f("foe", "foes", attack=0.0, speed=1.0)])
    cut, _, _ = go(content, [me(status={"stagger": st()})], [f("foe", "foes", attack=0.0, speed=1.0)])
    assert 1000.0 - cut.hp["foe"] == pytest.approx(0.75 * (1000.0 - plain.hp["foe"]))


def test_a_stagger_landed_in_the_round_sends_the_foe_to_the_back_of_it(content):
    hero = f("hero", "party", attack=0.0, speed=9.0, abilities=["t_stagger"], mp=9.0, mp_max=9.0)
    quick, slow = f("quick", "foes", attack=0.0, speed=8.0), f("slow", "foes", attack=0.0, speed=2.0)
    controllers = {"hero": lambda actor, allies, enemies: ("ability", "t_stagger", next(e for e in enemies if e.key == "quick"))}
    _, events, _ = go(content, [hero], [quick, slow], controllers=controllers)
    assert [e["actor"] for e in turns_of(events)] == ["hero", "slow", "quick"]   # (without the stagger: hero, quick, slow)
    assert acts(events, "quick") != ["petrified"]   # and it still takes its turn


def test_a_fighter_staggered_after_it_has_acted_is_last_the_next_round(content):
    foe = f("foe", "foes", attack=0.0, speed=8.0, status={"stagger": st(1)})
    _, events, _ = go(content, [f("me", "party", attack=0.0, speed=5.0)], [foe])
    assert [e["actor"] for e in turns_of(events)] == ["me", "foe"]


# --- fear ------------------------------------------------------------------------------------------------------------------------------------------

def test_an_afraid_fighter_keeps_its_turn_and_deals_less(content):
    res, events, _ = go(content, [f("me", "party", attack=100.0, speed=9.0, status={"fear": st()})], [f("foe", "foes", attack=0.0, speed=1.0)])
    assert acts(events, "me") == ["blow"] and res.hp["foe"] == pytest.approx(915.0)


def test_an_afraid_fighter_uses_no_skill_whoever_picks_it(content):
    me = f("me", "party", attack=10.0, speed=9.0, abilities=["t_cut"], mp=9.0, mp_max=9.0, status={"fear": st()})
    _, events, log = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], controllers={"me": lambda a, al, en: ("ability", "t_cut", en[0])})
    assert acts(events, "me") == ["blow"]   # a player's skill is taken for an attack
    me = f("me", "party", attack=10.0, speed=9.0, abilities=["t_cut"], mp=9.0, mp_max=9.0, status={"fear": st()})
    _, events, _ = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)])
    assert acts(events, "me") == ["blow"]   # and the computer's own pick
    foe = f("foe", "foes", attack=10.0, speed=9.0, abilities=["t_cut"], mp=9.0, mp_max=9.0, status={"fear": st()})
    _, events, _ = go(content, [f("me", "party", attack=0.0, speed=1.0)], [foe], rounds=3)
    assert set(acts(events, "foe")) == {"blow"}   # a foe's announced skill becomes an attack


def test_a_badly_hurt_afraid_foe_defends(content):
    foe = f("foe", "foes", hp=1000.0, attack=10.0, speed=9.0, status={"fear": st()})
    foe.hp = 100.0
    _, events, _ = go(content, [f("me", "party", attack=0.0, speed=1.0)], [foe])
    assert acts(events, "foe") == ["brace"]


def test_the_seat_is_told_a_skill_cannot_be_used_while_afraid(content):
    me = f("me", "party", abilities=["t_cut"], mp=9.0, mp_max=9.0, status={"fear": st()})
    c = sure(content)
    views = ability_views(c.abilities, me, [me], [f("foe", "foes")], c.config["combat"])
    assert views[0]["usable"] is False and "Afraid" in views[0]["reason"]
    calm = f("me", "party", abilities=["t_cut"], mp=9.0, mp_max=9.0)
    assert ability_views(c.abilities, calm, [calm], [f("foe", "foes")], c.config["combat"])[0]["usable"] is True


# --- petrify ---------------------------------------------------------------------------------------------------------------------------------------

def test_a_petrified_fighter_loses_its_turn_and_takes_less(content):
    foe = f("foe", "foes", attack=50.0, speed=1.0, status={"petrify": st(1)})
    res, events, _ = go(content, [f("me", "party", attack=100.0, speed=9.0)], [foe])
    assert acts(events, "foe") == ["petrified"] and res.hp["me"] == 1000.0
    assert res.hp["foe"] == pytest.approx(930.0)   # stone: 30% less


# --- the safety net --------------------------------------------------------------------------------------------------------------------------------

def test_a_fighter_that_lost_a_turn_is_steady_and_nothing_lands_until_it_has_acted(content):
    hero = f("hero", "party", attack=0.0, speed=9.0, abilities=["t_freeze"], mp=99.0, mp_max=99.0)
    foe = f("foe", "foes", attack=1.0, speed=1.0)
    controllers = {"hero": lambda a, al, en: ("ability", "t_freeze", en[0])}
    _, events, log = go(content, [hero], [foe], rounds=4, controllers=controllers)
    assert acts(events, "foe") == ["frozen", "blow", "frozen", "blow"]   # never two lost turns in a row
    assert any("foe steadies" in line for line in log)


def test_the_page_is_told_a_fighter_is_steady_on_the_turn_it_lost(content):
    foe = f("foe", "foes", attack=1.0, speed=1.0, status={"freeze": st(1, 0.0)})
    _, events, _ = go(content, [f("me", "party", attack=0.0, speed=9.0)], [foe], rounds=2)
    lost = next(e for e in events if e.get("type") == "turn" and e["actor"] == "foe" and e["action"] == "frozen")
    assert "steady" in [s["status"] for s in lost["actor_after"]["status"]]


def test_a_hold_of_two_turns_runs_its_course_and_the_net_follows_it(content):
    foe = f("foe", "foes", attack=1.0, speed=1.0, status={"freeze": st(2, 0.0)})
    _, events, _ = go(content, [f("me", "party", attack=0.0, speed=9.0)], [foe], rounds=4)
    assert acts(events, "foe") == ["frozen", "frozen", "blow", "blow"]
    foe = f("foe", "foes", attack=1.0, speed=1.0, status={"charm": st(2, 0.0)})
    _, events, _ = go(content, [f("me", "party", attack=0.0, speed=9.0)], [foe], rounds=3, controllers={"me": lambda a, al, en: ("brace",)})   # (a blow that hurts would end the charm)
    assert acts(events, "foe")[:3] == ["charmed", "charmed", "blow"]


def test_a_shock_that_cannot_miss_costs_the_turn_every_other_time(content):
    foe = f("foe", "foes", attack=1.0, speed=1.0, status={"shock": st(9, 1.0)})
    _, events, _ = go(content, [f("me", "party", attack=0.0, speed=9.0)], [foe], rounds=4)
    assert acts(events, "foe") == ["shocked", "blow", "shocked", "blow"]


def test_petrify_cannot_land_on_a_steady_fighter_and_lands_on_one_that_is_not(content):
    steady = f("s", "party", status={"steady": st(1, 0.0)})
    combat._apply_status(steady, "petrify", 1, 1.0)
    combat._apply_status(steady, "freeze", 1, 0.0)
    combat._apply_status(steady, "shock", 1, 0.5)
    combat._apply_status(steady, "charm", 1, 1.0)
    assert set(steady.status) == {"steady"}
    combat._apply_status(steady, "stagger", 1, 1.0)
    combat._apply_status(steady, "fear", 1, 1.0)
    assert {"stagger", "fear"} <= set(steady.status)   # stagger and fear are not turn-losers
    plain = f("p", "party")
    combat._apply_status(plain, "petrify", 1, 1.0)
    assert "petrify" in plain.status


def test_the_sleepers_lose_their_turns_and_the_net_does_not_cover_them(content):
    foe = f("foe", "foes", attack=1.0, speed=1.0, status={"asleep": st(2, 0.0)})
    _, events, _ = go(content, [f("me", "party", attack=0.0, speed=9.0)], [foe], rounds=3)
    assert acts(events, "foe") == ["asleep", "asleep", "blow"]


# --- targets: N ------------------------------------------------------------------------------------------------------------------------------------

def test_an_ability_with_targets_hits_that_many_different_foes_at_random(content):
    controllers = {"me": lambda a, al, en: ("ability", "t_pick2", en[0])}
    seen = set()
    for seed in range(12):
        me = f("me", "party", attack=10.0, speed=9.0, abilities=["t_pick2"], mp=9.0, mp_max=9.0)
        foes = [f(k, "foes", attack=0.0, speed=1.0) for k in ("a", "b", "c", "d")]
        res, _, _ = go(content, [me], foes, seed=seed, controllers=controllers)
        hit = tuple(k for k in "abcd" if res.hp[k] < 1000.0)
        assert len(hit) == 2
        seen.add(hit)
    assert len(seen) > 1   # drawn, not the first two


def test_fewer_foes_than_targets_are_all_hit(content):
    controllers = {"me": lambda a, al, en: ("ability", "t_pick9", en[0])}
    me = f("me", "party", attack=10.0, speed=9.0, abilities=["t_pick9"], mp=9.0, mp_max=9.0)
    res, _, _ = go(content, [me], [f("a", "foes", attack=0.0, speed=1.0), f("b", "foes", attack=0.0, speed=1.0)], controllers=controllers)
    assert res.hp["a"] < 1000.0 and res.hp["b"] < 1000.0


def test_targets_belongs_to_an_all_enemies_ability():
    c = load_content(CONTENT_DIR)
    c.abilities["t_bad"] = _spec("Bad", kind="damage", scale=1.0, target="one_enemy", targets=2)
    assert any("targets" in e and "t_bad" in e for e in validate_content(c))


# --- the content ---------------------------------------------------------------------------------------------------------------------------------

def test_no_content_says_stun_any_more(content):
    word = re.compile(r"\bstun(s|ned|ning)?\b", re.I)
    said = []
    for name in ("abilities", "skills", "spells", "monsters", "mutations", "wild", "classes"):
        for key, row in getattr(content, name).items():
            if word.search(repr(row)):
                said.append((name, key))
    assert not said, said[:10]


def test_every_description_that_staggers_says_so(content):
    for name in ("abilities", "spells"):
        for key, ab in getattr(content, name).items():
            if key.startswith("t_"):
                continue
            effs = [e["status"] for e in ab.get("effects") or [] if isinstance(e, dict)]
            if "stagger" in effs and "set" not in ab:
                assert "stagger" in ab.get("description", "").lower(), (name, key)
            if "petrify" in effs:
                assert "petrif" in ab.get("description", "").lower(), (name, key)


def test_the_help_explains_each_new_status(content):
    from worldgod import help as helpmod
    terms = {t["id"]: t for t in helpmod.data(content)["terms"]}
    for term in ("stagger", "afraid", "petrified", "steady"):
        assert term in terms
        text = helpmod.fill(content, terms[term]["text"])
        assert "{" not in text and "%" in text or term == "steady"


def test_the_numbers_are_in_the_config(content):
    cfg = content.config["combat"]
    assert cfg["stagger_damage"] == 0.25 and cfg["fear_damage"] == 0.15 and cfg["petrify_taken"] == 0.30 and cfg["steady_turns"] == 1


def test_the_fight_page_keeps_the_new_chips_short_and_says_why_the_player_is_afraid():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player" / "screen_combat.js").read_text(encoding="utf-8")
    assert "NAME_ONLY = new Set(['stagger', 'fear', 'petrify', 'steady'])" in js
    assert "is afraid: attack or defend only." in js and "You are afraid: only Strike or Brace this turn." in js and "afraidNow() ? 'Afraid'" in js
