"""`requires_weapon` (docs/EQUIPMENT_G11.md, 3.6, T6): a skill asks for a weapon family or an exact type in the main hand, or `unarmed`, `melee` or `ranged`;
a class's `weapon_default` goes only to physical damage skills; the "Needs ..." line is written from the tag; a combat menu greys what the hand cannot use.
No content carries a tag yet (T9 does), so these tests tag stub skills in a copy of the content."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat, gear, skills
from worldgod.character import initialise
from worldgod.content import build_world, load_content, parse_content
from worldgod.model import NPC
from worldgod.studio import read_texts

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def base():
    return load_content(CONTENT_DIR)


def _swordsman_with(content, kit, skill_ids):
    world = build_world(content, "needs")
    person = NPC(id="n", name="n", faction=None, region="capital", archetype="villager", protected=False, cls="swordsman", order_affinity=50.0)
    initialise(person, content.classes["swordsman"], world, content, start_level=10)
    world.npcs["n"] = person
    for category in kit:
        kind = content.config["gear"]["categories"][category]["kind"]
        gear.make_item(world, "capital", category, "gems" if kind == "focus" else "iron", "E", owner="n")
    for sid in skill_ids:
        if sid not in person.skills:
            person.skills.append(sid)
    return world, person


def _physical_skill(content):
    return next(sid for sid, s in content.skills.items() if s.get("class") == "swordsman" and s.get("ability")
                and content.abilities[s["ability"]]["kind"] == "damage" and content.abilities[s["ability"]]["type"] in combat.PHYSICAL)


def test_a_tag_matches_by_family_by_exact_type_and_by_delivery(base):
    m = lambda ids, cat: gear.weapon_matches(base, ids, cat)
    assert m(["medium_martial"], "martial_weapon") and m(["martial_weapon"], "martial_weapon")
    assert not m(["medium_martial"], "light_weapon") and not m(["medium_martial"], None)
    assert m(["light_martial", "medium_martial"], "light_weapon")                  # any of them
    assert m(["unarmed"], None) and not m(["unarmed"], "martial_weapon")
    assert m(["melee"], None) and m(["melee"], "martial_weapon") and not m(["melee"], "staff")
    assert m(["ranged"], "staff") and not m(["ranged"], None) and not m(["ranged"], "martial_weapon")


def test_the_needs_line_is_written_from_the_tag(base):
    assert gear.needs_line(base, ["ranged"]) == "Needs a ranged weapon."
    assert gear.needs_line(base, ["polearm"]) == "Needs a polearm."
    assert gear.needs_line(base, ["light_martial", "medium_martial"]) == "Needs a light weapon or a medium weapon."
    assert gear.needs_line(base, ["light_martial", "medium_martial", "heavy_martial", "ranged"]) == "Needs a martial weapon or a ranged weapon."
    assert gear.needs_line(base, ["unarmed"]) == "Needs empty hands."
    assert gear.needs_line(base, []) == ""


def test_a_class_default_goes_only_to_physical_damage_skills(base):
    c = copy.deepcopy(base)
    c.classes["swordsman"]["weapon_default"] = ["medium_martial"]
    physical = _physical_skill(c)
    assert skills.required_weapons(c, physical) == ["medium_martial"]
    for sid, s in c.skills.items():
        if s.get("class") != "swordsman" or sid == physical:
            continue
        ability = c.abilities.get(s.get("ability"))
        if s["kind"] == "passive" or (ability and ability["kind"] != "damage"):
            assert skills.required_weapons(c, sid) == [], sid
    c.skills[physical]["requires_weapon"] = []          # a skill may opt out
    assert skills.required_weapons(c, physical) == []
    c.skills[physical]["requires_weapon"] = ["ranged"]  # or name its own
    assert skills.required_weapons(c, physical) == ["ranged"]


def test_the_weapon_in_hand_decides_whether_a_skill_can_be_used(base):
    c = copy.deepcopy(base)
    sid = _physical_skill(c)
    c.skills[sid]["requires_weapon"] = ["light_martial"]
    ability = c.skills[sid]["ability"]
    for kit, usable in ((["light_weapon"], True), (["martial_weapon"], False), ([], False)):
        world, person = _swordsman_with(c, kit, [sid])
        fighter = combat.combatant_of_person(world, person)
        assert (ability in fighter.abilities) == usable, kit
        assert (ability in fighter.locked) == (not usable), kit
        assert skills.usable_now(world, person, sid) == usable
    world, person = _swordsman_with(c, ["martial_weapon"], [sid])
    assert combat.combatant_of_person(world, person).locked[ability] == "Needs a light weapon."


def test_the_combat_menu_greys_a_skill_the_hand_cannot_use_and_says_why(base):
    c = copy.deepcopy(base)
    sid = _physical_skill(c)
    c.skills[sid]["requires_weapon"] = ["ranged"]
    world, person = _swordsman_with(c, ["martial_weapon"], [sid])
    me = combat.combatant_of_person(world, person)
    foe = combat.Combatant(key="f", name="f", side="foes", hp=10, max_hp=10, attack=1, armour=0, speed=1)
    views = {v["id"]: v for v in combat.ability_views(c.abilities, me, [me], [foe], c.config["combat"])}
    view = views[c.skills[sid]["ability"]]
    assert view["usable"] is False and view["reason"] == "Needs a ranged weapon."


def test_a_gear_condition_still_works_beside_a_weapon_tag(base):
    c = copy.deepcopy(base)
    shield_skills = [sid for sid, s in c.skills.items() if s.get("gear") == "shield" and s.get("ability")]
    assert shield_skills
    sid = shield_skills[0]
    cls = c.skills[sid]["class"]
    world = build_world(c, "shield")
    person = NPC(id="n", name="n", faction=None, region="capital", archetype="villager", protected=False, cls=cls, order_affinity=50.0)
    initialise(person, c.classes[cls], world, c, start_level=10)
    world.npcs["n"] = person
    person.skills.append(sid)
    assert c.skills[sid]["ability"] not in combat.combatant_of_person(world, person).abilities
    assert combat.combatant_of_person(world, person).locked[c.skills[sid]["ability"]] == "Needs a shield in your left hand."   # no shield: listed greyed with the reason, never chosen (U3)
    gear.make_item(world, "capital", "shield", "iron", "E", owner="n")
    gear.make_item(world, "capital", "martial_weapon", "iron", "E", owner="n")   # the bash needs a weapon in hand as well
    assert c.skills[sid]["ability"] in combat.combatant_of_person(world, person).abilities


def test_a_default_that_names_nothing_is_a_content_error():
    texts = read_texts(CONTENT_DIR)
    texts["classes.yaml"] = texts["classes.yaml"].replace("  weapon_default: [medium_martial, light_martial, heavy_martial]", "  weapon_default: [warhammer_of_doom]", 1)
    with pytest.raises(ValueError, match="weapon_default names 'warhammer_of_doom'"):
        parse_content(texts)


def test_a_tag_that_names_nothing_or_cannot_be_met_is_a_content_error(base):
    c = copy.deepcopy(base)
    sid = _physical_skill(c)
    c.skills[sid]["requires_weapon"] = ["warhammer_of_doom"]
    assert any("requires_weapon names 'warhammer_of_doom'" in e for e in gear.vocabulary_problems(c))
    c.skills[sid]["requires_weapon"] = ["polearm"]       # a swordsman is not proficient in any polearm
    assert any(sid in e and "no weapon the class swordsman is proficient in" in e for e in gear.vocabulary_problems(c))
    c.skills[sid]["requires_weapon"] = ["medium_martial"]
    assert not any(sid in e for e in gear.vocabulary_problems(c))


def test_every_tagged_skill_says_what_it_needs_in_its_description(base):
    """The words and the rule cannot drift: a skill whose weapon tag (its own, or its class's default) is set carries the generated line, after its
    effect and before its mana line. Nothing is tagged in the content yet, so this holds vacuously until T9 writes the tags and the lines together."""
    wrong = []
    for sid, s in base.skills.items():
        ids = skills.required_weapons(base, sid)
        if not ids or not s.get("description"):
            continue
        line, text = gear.needs_line(base, ids), s["description"]
        if line not in text:
            wrong.append((sid, line))
            continue
        for cost in ("Costs ", " mana toggle", "mana toggle"):
            if cost in text:
                assert text.index(line) < text.index(cost), sid
    assert not wrong, wrong[:5]
