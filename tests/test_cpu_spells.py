"""A computer-played caster spends its spell book and spell focus picks (docs/MONSTERS_G12.md, D15). Before this nothing did, so no CPU caster ever cast."""
from pathlib import Path

import pytest

from worldgod import spells
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content
from worldgod.skills import learn

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def caster(content, cls: str, level: int, seed="cpu-spells", controlled_by=""):
    world = build_world(content, seed)
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.cls, person.level = cls, level
    person.stats = {s: 40.0 for s in STATS}
    person.skills, person.skill_levels, person.known_spells, person.focus = [], {}, [], {}
    person.spell_picks = person.focus_picks = 0
    person.controlled_by = controlled_by
    return world, person


def test_a_cpu_arcanist_learns_a_damage_spell_and_a_buff_and_focuses_the_damage(content):
    world, person = caster(content, "arcanist", 10)
    learn(world, person, content)
    kinds = sorted(content.spells[s]["kind"] for s in person.known_spells)
    assert kinds == ["buff", "damage"] and person.spell_picks == 0 and person.focus_picks == 0   # G14 T12: the Arcanist has no heal (was ["damage", "heal"]); the second pick is the buff its lists offer
    damage = next(s for s in person.known_spells if content.spells[s]["kind"] == "damage")
    assert person.focus == {damage: 1}
    assert spells.castable(content, person) == person.known_spells  # it can cast both, and its fighter has them as abilities
    assert set(person.known_spells) <= set(combatant_of_person(world, person).abilities)


def test_it_takes_the_strongest_damage_spell_its_class_may_learn_and_can_cast(content):
    world, person = caster(content, "arcanist", 10)
    learn(world, person, content)
    damage = [s for s in person.known_spells if content.spells[s]["kind"] == "damage"][0]
    usable = [s for s in content.spells if spells.usable_by(content, "arcanist", s) and content.spells[s]["kind"] == "damage"
              and person.level >= spells.level_needed(content, s)]
    assert content.abilities[damage]["scale"] == max(content.abilities[s]["scale"] for s in usable)


def test_a_caster_with_no_damage_spell_in_its_lists_learns_what_it_has(content):
    world, person = caster(content, "enchanter", 10)
    learn(world, person, content)
    assert len(person.known_spells) == 2 and all(content.spells[s]["kind"] != "damage" for s in person.known_spells)


def test_a_pick_with_nothing_castable_waits_for_the_level(content):
    world, person = caster(content, "warlock", 20)
    learn(world, person, content)
    assert person.spell_picks == 0 and len(person.known_spells) == 2  # an advanced class at its book's level: advanced spells need level 20
    world, person = caster(content, "arcanist", 10)
    person.spell_picks = 1
    person.known_spells = [s for s in content.spells if spells.usable_by(content, "arcanist", s)]  # nothing left to learn
    spells.spend_picks(world, person, content)
    assert person.spell_picks == 1  # kept, not lost


def test_spending_is_deterministic_and_never_exceeds_the_focus_cap(content):
    world, person = caster(content, "arcanist", 10)
    learn(world, person, content)
    person.focus_picks = 10
    spells.spend_picks(world, person, content)
    cap = content.config["spells"]["max_focus"]
    assert person.focus == {s: cap for s in person.known_spells} and person.focus_picks == 10 - (2 * cap - 1)  # both spells at the cap, the rest kept
    world2, other = caster(content, "arcanist", 10)
    learn(world2, other, content)
    assert other.known_spells == person.known_spells


def test_a_players_character_is_not_given_its_picks(content):
    world, person = caster(content, "arcanist", 10, controlled_by="p1")
    learn(world, person, content)
    assert person.known_spells == [] and person.spell_picks == 0  # offered as pending picks instead
    assert any(p["kind"] == "spell" for p in person.pending_picks)
