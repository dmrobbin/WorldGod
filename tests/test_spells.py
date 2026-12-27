"""The spell book and spell focus: picks, tiers, focus, level locks, casting, and what a class change keeps."""
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, ability_power, combatant_of_person, fight
from worldgod.content import load_content
from worldgod.creation import build
from worldgod.progression import change_class
from worldgod.spells import castable, focus_multiplier, focus_spell, pick_spell, spell_problems, usable_by

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def spells_of(line: str, tier: str | None = None) -> list[str]:
    return sorted(s for s, v in CONTENT.spells.items() if v["line"] == line and (tier is None or v["tier"] == tier))


def tier_rule_content(*, advanced: str, level_free: bool = False):
    """A copy of the content in which one spell is of the advanced tier (and, with `level_free`, has no fixed level, so the tier's level rule reads it): the rebuilt trees fix every
    spell at level 1, and no basic class has an advanced spell any more (G14 T16), so the tier rules are read on a spell made so."""
    import copy
    content = copy.deepcopy(CONTENT)
    content.spells[advanced]["tier"] = "advanced"
    if level_free:
        content.spells[advanced].pop("level", None)
    return content


def make(cls: str, level: int):
    """A person of the class at the level, made by the creation screen."""
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level})
    person.known_spells, person.focus, person.spell_picks, person.focus_picks = [], {}, 0, 0  # a computer-played caster spends its picks on the way up (D15): these tests start with a blank book
    return world, person


def test_the_catalogue_is_consistent():
    assert spell_problems(CONTENT) == []


def test_spells_are_cast_like_abilities():
    assert CONTENT.abilities["spark_dart"]["spell"] is True


def test_a_pick_teaches_a_spell_from_the_classes_lists():
    world, person = make("arcanist", 30)
    person.spell_picks = 2
    pick_spell(world, person, CONTENT, "spark_dart")
    assert person.known_spells == ["spark_dart"]
    assert person.spell_picks == 1


def test_a_pick_needs_a_pick_to_spend():
    world, person = make("arcanist", 30)
    person.spell_picks = 0  # the spell book skill itself grants picks on the way up, so spend them all first
    with pytest.raises(ValueError, match="no spell book picks"):
        pick_spell(world, person, CONTENT, "spark_dart")


def test_a_class_cannot_learn_from_a_list_it_does_not_draw_on():
    world, person = make("arcanist", 30)
    person.spell_picks = 1
    with pytest.raises(ValueError, match="cannot learn"):
        pick_spell(world, person, CONTENT, spells_of("warlock")[0])


def test_a_basic_class_cannot_learn_an_advanced_spell_even_from_its_own_list():
    content = tier_rule_content(advanced="honeyed_word")   # the enchanter is basic; its list now holds one advanced spell
    world, person, _ = build(content, {"name": "Test", "classes": ["enchanter"], "level": 30})
    person.spell_picks = 1
    with pytest.raises(ValueError, match="cannot learn"):
        pick_spell(world, person, content, "honeyed_word")


def test_a_spell_cannot_be_learned_twice():
    world, person = make("arcanist", 30)
    person.spell_picks = 2
    pick_spell(world, person, CONTENT, "spark_dart")
    with pytest.raises(ValueError, match="already known"):
        pick_spell(world, person, CONTENT, "spark_dart")


def test_focus_needs_a_known_spell_and_a_pick():
    world, person = make("arcanist", 30)
    person.focus_picks = 1
    with pytest.raises(ValueError, match="only a known spell"):
        focus_spell(world, person, CONTENT, "spark_dart")


def test_focus_makes_a_known_spell_stronger_up_to_the_cap():
    world, person = make("arcanist", 30)
    person.spell_picks = 1
    pick_spell(world, person, CONTENT, "spark_dart")
    cap = CONTENT.config["spells"]["max_focus"]
    person.focus_picks = cap + 2
    for _ in range(cap):
        focus_spell(world, person, CONTENT, "spark_dart")
    assert person.focus == {"spark_dart": cap}
    with pytest.raises(ValueError, match="most focus"):
        focus_spell(world, person, CONTENT, "spark_dart")
    assert person.focus_picks == 2  # the refused tier costs no pick


def test_each_focus_tier_adds_a_share_of_power():
    assert focus_multiplier(CONTENT, 0) == 1.0
    assert focus_multiplier(CONTENT, 2) == pytest.approx(1 + 2 * CONTENT.config["spells"]["focus_bonus"])


def test_a_focused_spell_hits_harder():
    world, person = make("arcanist", 30)
    person.spell_picks = 1
    pick_spell(world, person, CONTENT, "spark_dart")
    base = combatant_of_person(world, person)
    person.focus_picks = 1
    focus_spell(world, person, CONTENT, "spark_dart")
    focused = combatant_of_person(world, person)
    spec = CONTENT.abilities["spark_dart"]
    assert ability_power(focused, spec) == pytest.approx(ability_power(base, spec) * focus_multiplier(CONTENT, 1))


def test_a_known_spell_is_cast_only_at_the_level_its_tier_needs():
    content = tier_rule_content(advanced="blur", level_free=True)   # (the rebuilt trees fix their spells at level 1, so the tier rule is read on a spell with no level of its own)
    world, person, _ = build(content, {"name": "Test", "classes": ["illusionist"], "level": 1})
    person.known_spells, person.focus, person.spell_picks, person.focus_picks = [], {}, 0, 0
    person.skills.append("illusionist_spell_book")  # casting needs the Spell book skill (a level 1 illusionist has not got it yet)
    person.spell_picks = 1
    basic = "battle_hymn"
    pick_spell(world, person, content, basic)
    advanced = "blur"
    person.spell_picks = 1
    pick_spell(world, person, content, advanced)
    basic_level = content.config["spells"]["tier_level"]["basic"]
    advanced_level = content.config["spells"]["tier_level"]["advanced"]
    assert basic in castable(content, person)
    assert advanced not in castable(content, person)
    assert advanced not in combatant_of_person(world, person).abilities
    person.level = advanced_level
    assert advanced in castable(content, person)
    assert basic_level < advanced_level


def test_cleanse_removes_its_statuses_from_an_ally_in_a_fight():
    rng = random.Random("cleanse")
    caster = Combatant(key="caster", name="Caster", side="party", hp=100, max_hp=100, attack=0, armour=0, speed=5,
                       abilities=["cleansing_hymn"], mp=50, mp_max=50,
                       stats={"STR": 0, "DEX": 0, "CON": 0, "INT": 0, "WIS": 0, "CHA": 10})
    ally = Combatant(key="ally", name="Ally", side="party", hp=100, max_hp=100, attack=0, armour=0, speed=1)
    ally.status["bleed"] = {"turns": 5, "amount": 0.0}
    foe = Combatant(key="foe", name="Foe", side="foes", hp=1, max_hp=1, attack=0, armour=0, speed=1)
    live = {"log": []}
    used = {"done": False}

    def controller(actor, allies, enemies):
        if used["done"]:
            return None
        used["done"] = True
        return ("ability", "cleansing_hymn", ally)

    fight(CONTENT, rng, [caster, ally], [foe], can_flee=False, controllers={"caster": controller}, live=live)
    assert any("clears bleed from Ally" in line for line in live["log"])
    assert "bleed" not in ally.status


def test_a_spell_is_not_an_ability_of_someone_who_does_not_know_it():
    world, person = make("arcanist", 30)
    assert "spark_dart" not in combatant_of_person(world, person).abilities


def test_a_class_change_keeps_the_share_of_spells_the_level_allows():
    world, person = make("arcanist", 40)
    conjurer_spells = spells_of("arcanist")
    person.spell_picks = len(conjurer_spells)
    for sid in conjurer_spells:
        pick_spell(world, person, CONTENT, sid)
    change_class(world, CONTENT, person, "enchanter", 0)   # (every rebuilt tree teaches two spells of its own at level 1, on top of what is kept)
    kept = [s for s in person.known_spells if s in conjurer_spells]
    assert len(kept) == int(len(conjurer_spells) * 40 / 100)  # level 40 before the change keeps 40 per cent
    assert set(person.known_spells) - set(kept) <= set(spells_of("enchanter")) and len(person.known_spells) == len(kept) + 2


def test_a_spell_carries_across_lines_but_cannot_be_learned_from_another_line():
    world, person = make("arcanist", 100)  # level 100 keeps every spell
    person.spell_picks = 1
    pick_spell(world, person, CONTENT, "spark_dart")
    change_class(world, CONTENT, person, "runesmith", 0)
    assert "spark_dart" in person.known_spells  # carried over
    assert "spark_dart" in castable(CONTENT, person)  # and still castable by the warlock
    other = next(s for s, v in CONTENT.spells.items() if v["line"] == "arcanist" and s != "spark_dart")
    person.spell_picks = 1
    with pytest.raises(ValueError, match="cannot learn"):
        pick_spell(world, person, CONTENT, other)  # but a runesmith cannot learn a new arcanist spell


def test_focus_carries_with_the_spell_it_is_on():
    world, person = make("arcanist", 100)
    person.spell_picks = 1
    pick_spell(world, person, CONTENT, "spark_dart")
    person.focus = {"spark_dart": 2}
    change_class(world, CONTENT, person, "runesmith", 0)
    assert person.focus == {"spark_dart": 2}


def test_the_spell_book_and_focus_carry_over_a_class_change():
    """The spell book and spell focus are core skills: a reclass keeps them, as warlock needs the arcanist's book."""
    world, person = make("arcanist", 40)
    assert "conjurer_spell_book" in person.skills
    change_class(world, CONTENT, person, "runesmith", 0)
    assert "conjurer_spell_book" in person.skills
    assert "conjurer_spell_focus" in person.skills
    assert "conjurer_spell_book" in person.skills


def test_every_combat_class_has_a_skill_by_level_two():
    """A new character, or one reclassed in, needs a useful skill straight away."""
    combat = [c for c, v in CONTENT.classes.items() if v.get("caste") == "combat" and not v.get("special")]
    late = [c for c in combat if min([s.get("level", 99) for s in CONTENT.skills.values() if s.get("class") == c]
                                     or [99]) > 2]
    assert late == []
