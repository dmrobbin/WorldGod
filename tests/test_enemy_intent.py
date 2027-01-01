"""Enemy intent (docs/COMBAT_FEEL.md, step 5): a foe chooses its next action when its last turn ends, says it if it is a boss, a foe far beyond the party or
one about to use a big ability, and carries it out on its next turn unless it has lost the turn (petrified, frozen, shocked, charmed or asleep) or the target has fallen. An afraid foe carries out a plain attack instead. Brace halves what lands."""
from __future__ import annotations

import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import knowledge
from worldgod.combat import Combatant, combatant_of_monster, fight, strike_estimate
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


class MidRng:
    """A rng with no surprises: every roll is 0.5 (a blow lands, no crit, no spread), a choice is the first, so two fights differ only in what they are told to do."""

    def random(self):
        return 0.5

    def choice(self, seq):
        return seq[0]


def mk(key, side, hp, attack, speed, **extra):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=2.0, speed=speed, **extra)


def run(content, party, foes, rng=None, controllers=None, can_flee=False):
    live = {"log": [], "round": 0, "kind": "room"}
    result = fight(content, rng or random.Random(5), party, foes, can_flee=can_flee, live=live, controllers=controllers)
    return result, live["events"]


def intents(events):
    return [e for e in events if e["type"] == "intent"]


def test_a_boss_says_its_blow_before_the_first_round_and_again_after_each_of_its_turns(content):
    party = [mk("tess", "party", 60, 6, 12), mk("rusar", "party", 60, 6, 10)]
    boss = mk("brood", "foes", 150, 12, 11, boss=True)
    _, events = run(content, party, [boss])
    first = events[1]
    assert first["type"] == "intent" and first["actor"] == "brood" and first["why"] == "boss" and events[2]["type"] == "round_start"
    turns = [i for i, e in enumerate(events) if e["type"] == "turn" and e["actor"] == "brood"]
    assert turns
    for at in turns:
        after = [e for e in events[at + 1:] if e["type"] in ("intent", "turn")]
        if events[-1]["type"] == "end" and all(e["type"] != "intent" for e in after):
            continue  # the last turn of the fight: the fight is over
        assert after[0]["type"] == "intent" and after[0]["actor"] == "brood"


def test_the_foe_does_what_it_said_when_its_turn_comes(content):
    party = [mk("tess", "party", 400, 4, 12), mk("rusar", "party", 400, 4, 10), mk("wen", "party", 400, 4, 9)]
    boss = mk("brood", "foes", 300, 12, 11, boss=True)
    _, events = run(content, party, [boss])
    said = None
    checked = 0
    for e in events:
        if e["type"] == "intent":
            said = e
        elif e["type"] == "turn" and e["actor"] == "brood" and said is not None:
            assert [t["key"] for t in e["targets"]] == said["targets"] and e["action"] == said["action"]
            checked += 1
            said = None
    assert checked >= 3


def test_an_ordinary_foe_says_nothing(content):
    party = [mk("tess", "party", 60, 6, 12)]
    foe = mk("rat", "foes", 40, 5, 11)
    result, events = run(content, party, [foe])
    assert intents(events) == [] and result.rounds > 1


def test_a_foe_far_beyond_the_party_says_its_blow(content):
    party = [mk("tess", "party", 30, 3, 12)]
    giant = mk("giant", "foes", 400, 20, 11)  # power 8000 against 90: far beyond
    _, events = run(content, party, [giant])
    assert intents(events) and {e["why"] for e in intents(events)} == {"far_above"}


def test_a_big_ability_is_said_and_a_small_one_is_not(content):
    damage = sorted(a for a, spec in content.abilities.items() if spec["kind"] == "damage" and spec["target"] == "one_enemy" and spec["mp"] <= 4)
    assert damage
    party = [mk("tess", "party", 200, 4, 12)]
    big = mk("mage", "foes", 120, 1, 10, abilities=[damage[0]], mp=50, mp_max=50, stats={"INT": 30, "STR": 30, "DEX": 30, "WIS": 30})
    _, events = run(content, party, [big])
    assert intents(events) and intents(events)[0]["why"] == "big_ability" and intents(events)[0]["id"] == damage[0]
    small = mk("pet", "foes", 120, 400, 10, abilities=[damage[0]], mp=50, mp_max=50, stats={"INT": 1, "STR": 1, "DEX": 1, "WIS": 1})
    _, events = run(content, [mk("tess", "party", 20000, 4, 12)], [small])
    assert intents(events) == []


def test_recording_the_intents_changes_nothing_about_the_fight(content):
    def play(live):
        party = [mk("tess", "party", 60, 6, 12), mk("rusar", "party", 60, 6, 10)]
        boss = mk("brood", "foes", 150, 12, 11, boss=True)
        return fight(content, random.Random(11), party, [boss], can_flee=False, live=live)

    plain, recorded = play(None), play({"log": [], "round": 0})
    assert (plain.winner, plain.rounds, plain.hp, plain.log) == (recorded.winner, recorded.rounds, recorded.hp, recorded.log)


def test_brace_halves_the_blow_the_boss_aimed_and_the_intent_says_by_how_much(content):
    def first_boss_blow(controller):
        party = [mk("tess", "party", 100, 3, 12)]
        boss = mk("brood", "foes", 500, 14, 11, boss=True)
        _, events = run(content, party, [boss], rng=MidRng(), controllers={"tess": controller})
        said = intents(events)[0]
        hit = next(e for e in events if e["type"] == "turn" and e["actor"] == "brood")
        return said, hit["targets"][0]["amount"]

    said, plain = first_boss_blow(lambda actor, allies, enemies: ("blow", enemies[0]))
    said_again, braced = first_boss_blow(lambda actor, allies, enemies: ("brace",))
    assert braced == pytest.approx(plain * content.config["combat"]["defend_share"]) and braced < plain
    (row,) = said["estimates"]
    assert row["key"] == "tess" and row["lo"] <= plain <= row["hi"] and row["braced_lo"] <= braced <= row["braced_hi"]
    assert row["braced_hi"] <= (row["hi"] + 1) // 2 + 1


def test_the_estimate_can_be_asked_both_ways(content):
    cfg = content.config["combat"]
    boss, tess = mk("brood", "foes", 100, 14, 11), mk("tess", "party", 50, 4, 12)
    plain, braced = strike_estimate(cfg, boss, tess, 14, "bludgeoning", braced=False), strike_estimate(cfg, boss, tess, 14, "bludgeoning", braced=True)
    assert braced["hi"] < plain["hi"] and braced["lo"] < plain["lo"]
    tess.defending = True
    assert strike_estimate(cfg, boss, tess, 14, "bludgeoning") == braced  # no override: whatever they are doing now


def test_a_petrified_boss_loses_what_it_meant_to_do_and_says_something_new(content):
    party = [mk("tess", "party", 80, 4, 12)]
    boss = mk("brood", "foes", 300, 12, 11, boss=True, status={"petrify": {"turns": 1, "amount": 1.0}})
    _, events = run(content, party, [boss], rng=MidRng())
    names = [(e["type"], e.get("action")) for e in events if e["type"] in ("intent", "turn") and e.get("actor") in ("brood", None) or e["type"] == "intent"]
    first_turn = next(e for e in events if e["type"] == "turn" and e["actor"] == "brood")
    assert first_turn["action"] == "petrified"
    after = [e for e in events if e["seq"] > first_turn["seq"] and e["type"] in ("intent", "turn")]
    assert after[0]["type"] == "intent" and names


def test_a_staggered_boss_still_does_what_it_meant_to_do(content):
    party = [mk("tess", "party", 80, 4, 12)]
    boss = mk("brood", "foes", 300, 12, 11, boss=True, status={"stagger": {"turns": 1, "amount": 1.0}})
    _, events = run(content, party, [boss], rng=MidRng())
    first_turn = next(e for e in events if e["type"] == "turn" and e["actor"] == "brood")
    assert first_turn["action"] in ("blow", "ability")


def test_an_afraid_boss_makes_a_plain_attack_and_no_skill(content):
    party = [mk("tess", "party", 80, 4, 12)]
    boss = mk("brood", "foes", 300, 12, 11, boss=True, status={"fear": {"turns": 9, "amount": 1.0}})
    _, events = run(content, party, [boss], rng=MidRng())
    turns = [e for e in events if e["type"] == "turn" and e["actor"] == "brood"]
    assert turns and all(e["action"] in ("blow", "brace") for e in turns)


def test_a_target_that_has_fallen_is_not_hit_the_foe_chooses_again(content):
    party = [mk("a", "party", 2, 1, 9), mk("b", "party", 200, 1, 9)]
    boss = mk("boss", "foes", 600, 14, 10, boss=True)
    minion = mk("imp", "foes", 30, 40, 12)  # acts first and finishes `a`
    _, events = run(content, party, [boss, minion], rng=MidRng())
    said = next(e for e in events if e["type"] == "intent" and e["actor"] == "boss")
    assert said["targets"] == ["a"]
    boss_turn = next(e for e in events if e["type"] == "turn" and e["actor"] == "boss")
    assert [t["key"] for t in boss_turn["targets"]] == ["b"]


def test_the_page_is_sent_the_intent_as_it_is(content):
    party = [mk("tess", "party", 60, 6, 12)]
    boss = mk("brood", "foes", 150, 12, 11, boss=True)
    _, events = run(content, party, [boss])
    shown = knowledge.combat_events_for_player(content, events, "tess")
    said = [e for e in shown if e["type"] == "intent"]
    assert said and all(set(e) >= {"actor", "action", "label", "targets", "why", "estimates"} and "hp" not in e and "max_hp" not in e for e in said)


def test_only_a_boss_room_makes_a_boss():
    boss = combatant_of_monster(SimpleNamespace(kind="boss", hp=10, attack=2, armour=1, speed=5, loot={}), "9-foe", "Brood Mother")
    plain = combatant_of_monster(SimpleNamespace(kind="encounter", hp=10, attack=2, armour=1, speed=5, loot={}), "1-foe", "ghoul")
    assert boss.boss and not plain.boss


def test_the_page_shows_an_intent_as_a_tag_on_the_foe_and_never_as_a_turn():
    """One foe turn is one row in the log. What a foe means to do next is a forecast: a "Next" tag on the foe and a line on the player's turn, with no log
    row and no action card of its own (it read as the monster spending a turn "aiming")."""
    js = (Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player" / "screen_combat.js").read_text(encoding="utf-8")
    start = js.index("else if (e.type === 'intent') {")
    branch = js[start:js.index("else if (e.type === 'turn')", start)]
    assert "f.intent = e" in branch and "refreshAll()" in branch      # the tag on the foe
    assert "addLog" not in branch and "setCard" not in branch         # no row, no card
    assert "fx-intent" in js and "aiming at you" in js                # the tag, and the player's-turn line, are still there
    assert "e.type === 'intent') return u * 0.15" in js               # and a forecast does not hold the show up like a turn
