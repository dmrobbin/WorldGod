"""D1: a body part's description is facts in the house style of a skill's description: the number, the trigger, the time, and nothing else.

The words are checked against what combat does (tests below), so each number is true."""
import random
import re
from pathlib import Path

import pytest

from worldgod import combat, monsters
from worldgod.combat import Combatant, fire_mutation_triggers
from worldgod.content import load_content
from worldgod.monsters import STATUS_SPEED_SHARE, mutation_words

ROOT = Path(__file__).resolve().parents[1]
CONTENT = load_content(ROOT / "content")

# the texts Daryl approved (a slow reads as the share combat gives every slow, and a first-hit part rolls on every hit until it lands once: both said as combat does them)
APPROVED = {
    "rotting_flesh": "At half hit points: regenerates 3 hit points a turn for 3 turns. Once per fight.",
    "bone_plating": "+0.5 armour.",
    "unwearying_legs": "+2 Constitution.",
    "hardy": "+2 Constitution, +0.4 armour.",
    "intelligent": "+2 Intelligence, +1 Wisdom.",
    "keen": "+4% critical chance.",
    "stubborn": "+4% defence.",
    "swift": "+4% dodge.",
    "feral": "+4% basic attack damage.",
    "hollow_gaze": "On hit: 30% chance to weaken the target, cutting their damage by 20% for 2 turns. Once per fight.",
    "cold_grip": "On hit: 20% chance to slow the target by 30% for 2 turns.",
    "grave_chill": "When struck: 20% chance to slow the attacker by 30% for 1 turn.",
}
FLAVOUR = ("hardier", "thicker hide", "harder to hit", "hits harder", "strikes true", "sharper-witted", "better warded", "quicker", "more commanding", "shrugs off", "sees through",
           "venom in the blows", "whoever strikes", "blows can", "recovers hit points", "grafts on", "starts the fight", "gains a shield when struck")


def test_the_approved_examples_read_exactly():
    for mid, text in APPROVED.items():
        assert mutation_words(CONTENT.mutations[mid]) == text, mid


def test_every_part_names_a_number_and_uses_no_flavour_or_it():
    it = re.compile(r"\b(it|its|it's)\b", re.IGNORECASE)
    for mid, spec in CONTENT.mutations.items():
        words = mutation_words(spec)
        assert words.endswith("."), (mid, words)
        assert re.search(r"\d", words) or spec.get("grants_slot") and "slot" in words, (mid, words)
        low = words.lower()
        assert not it.search(words), (mid, words)
        assert not any(f in low for f in FLAVOUR), (mid, words)
        assert "you" not in low.split() and "the foe" not in low, (mid, words)


def test_a_trigger_says_when_how_often_and_for_how_long():
    for mid, spec in CONTENT.mutations.items():
        trigger = spec.get("trigger", "passive")
        if trigger == "passive":
            continue
        words = mutation_words(spec)
        lead = {"on_hit_landed": "On hit: ", "first_hit_landed": "On hit: ", "on_hit_taken": "When struck: ", "battle_start": "At the start of the fight: ", "half_health": "At half hit points: "}[trigger]
        assert words.startswith(lead), (mid, words)
        assert re.search(r"for \d+ turns?", words), (mid, words)
        chance = spec.get("chance", 1.0)
        assert (f"{round(chance * 100)}% chance" in words) == (chance < 1), (mid, words)
        assert words.endswith("Once per fight.") == (trigger in ("half_health", "first_hit_landed")), (mid, words)


def test_a_part_that_grants_a_slot_says_so():
    assert mutation_words(CONTENT.mutations["twin_heads"]) == "+1 Intelligence. Adds a second head slot; the head part stays."
    assert mutation_words(CONTENT.mutations["gland_cluster"]) == "+1 Constitution. Adds an organ slot; the torso part stays."


def test_a_slow_and_a_haste_are_worded_as_the_share_combat_gives_them():
    cfg = CONTENT.config["combat"]
    assert STATUS_SPEED_SHARE == {"slow": cfg["slow_share"], "haste": cfg["haste_share"]}


def test_every_status_a_part_gives_is_one_combat_knows():
    for mid, spec in CONTENT.mutations.items():
        if spec.get("trigger", "passive") != "passive":
            assert spec["status"] in combat.STATUSES, mid


def _fighter(key, side, mutations=()):
    return Combatant(key=key, name=key, side=side, hp=50.0, max_hp=50.0, attack=5.0, armour=0.0, speed=10.0, mutations=list(mutations))


@pytest.mark.parametrize("mid", ["breakaway_armour", "shedding_armour"])
def test_a_shield_a_part_gives_when_struck_shields_the_one_struck(mid):
    spec = dict(CONTENT.mutations[mid], chance=1.0)
    holder, attacker = _fighter("holder", "foes", [spec]), _fighter("attacker", "party")
    fire_mutation_triggers(attacker, holder, 3.0, random.Random(1))
    assert holder.status["shield"]["amount"] == spec["amount"] and "shield" not in attacker.status


def test_a_slowing_part_when_struck_slows_the_attacker():
    spec = dict(CONTENT.mutations["grave_chill"], chance=1.0)
    holder, attacker = _fighter("holder", "foes", [spec]), _fighter("attacker", "party")
    fire_mutation_triggers(attacker, holder, 3.0, random.Random(1))
    assert "slow" in attacker.status and "slow" not in holder.status


def test_a_weakening_part_cuts_the_damage_by_its_share_for_its_turns():
    spec = dict(CONTENT.mutations["hollow_gaze"], chance=1.0)
    attacker, target = _fighter("attacker", "party", [spec]), _fighter("target", "foes")
    fire_mutation_triggers(attacker, target, 3.0, random.Random(1))
    assert target.status["weaken"] == {"turns": spec["turns"], "amount": spec["amount"]}
    cfg = CONTENT.config["combat"]
    other = _fighter("other", "party")
    weakened = combat.strike_estimate(cfg, target, other, 100.0, "bludgeoning")   # the weakened one's blow...
    fresh = combat.strike_estimate(cfg, _fighter("fresh", "foes"), other, 100.0, "bludgeoning")   # ...and an unweakened one's
    assert abs(weakened["hi"] - fresh["hi"] * (1 - spec["amount"])) <= 1
