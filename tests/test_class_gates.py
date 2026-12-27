"""Class gates (Daryl, 2026-12-11): an advanced class needs a minimum level in one specific basic class, an epic class a minimum level in one specific
advanced class, and nothing else of level: no separate character level. Special (royal) classes keep their own rule, the proclamation."""
import copy
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content, validate_content
from worldgod.progression import class_needs, prerequisite_gaps, prerequisites_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def gated(content):
    return [(cid, spec) for cid, spec in sorted(content.classes.items()) if spec.get("tier") in ("advanced", "epic") and not spec.get("special")]


# --- the content ------------------------------------------------------------------------------------------------------

def test_every_advanced_class_needs_one_basic_class_and_every_epic_one_advanced_class(content):
    checked = 0
    for cid, spec in gated(content):
        needs, mode = class_needs(spec)
        if "prerequisites_all" in spec or "prerequisites_any" in spec:   # G14 E14: an epic class that asks for several advanced classes (the Elementalist's three mages)
            assert spec["tier"] == "epic" and len(needs) >= 2, cid
        else:
            assert len(needs) == 1, f"{cid} must name exactly one class, it names {sorted(needs)}"
        for required, level in needs.items():
            assert content.classes[required]["tier"] == ("basic" if spec["tier"] == "advanced" else "advanced"), f"{cid} builds on {required}"
            assert isinstance(level, int) and level >= 1
        checked += 1
    assert checked >= 40  # advanced and epic classes alike


def test_no_class_asks_for_a_character_level(content):
    assert not [cid for cid, spec in content.classes.items() if "level" in (spec.get("prerequisites") or {})]


def test_the_special_classes_have_no_class_gate(content):
    special = [cid for cid, spec in content.classes.items() if spec.get("special")]
    assert special and all(not (content.classes[cid].get("prerequisites") or {}).get("classes") for cid in special)


def test_an_epic_class_asks_for_more_than_the_advanced_class_it_builds_on_asked_for_in_its_own(content):
    """The ladder climbs: the level an epic class wants in an advanced class is higher than the level that advanced class wanted in its basic class."""
    for cid, spec in gated(content):
        if spec["tier"] != "epic":
            continue
        for below, level in class_needs(spec)[0].items():
            (_, below_level), = class_needs(content.classes[below])[0].items()
            assert level > below_level, (cid, below)


def test_the_shipped_content_validates(content):
    assert validate_content(content) == []


# --- the validator ----------------------------------------------------------------------------------------------------

def test_a_character_level_gate_is_reported(content):
    content.classes["blademaster"]["prerequisites"]["level"] = 8
    assert any("blademaster" in e and "prerequisites.level" in e for e in validate_content(content))


def test_an_advanced_class_with_two_prerequisite_classes_is_reported(content):
    content.classes["blademaster"]["prerequisites"]["classes"]["pikeman"] = 3
    assert any("blademaster" in e and "exactly one basic class" in e for e in validate_content(content))


def test_an_advanced_class_built_on_the_wrong_tier_is_reported(content):
    content.classes["blademaster"]["prerequisites"]["classes"] = {"warlock": 8}  # an advanced class
    assert any("blademaster" in e and "builds on a basic class" in e for e in validate_content(content))


def test_an_epic_class_built_on_a_basic_class_is_reported(content):
    content.classes["warlord_of_blades"]["prerequisites"]["classes"] = {"fighter": 20}
    assert any("warlord_of_blades" in e and "builds on a advanced class" in e for e in validate_content(content))


def test_an_epic_class_with_no_prerequisite_class_is_reported(content):
    content.classes["warlord_of_blades"]["prerequisites"] = {}
    assert any("warlord_of_blades" in e for e in validate_content(content))


# --- taking a class ---------------------------------------------------------------------------------------------------

def a_person(content, seed="class-gates"):
    world = build_world(content, seed)
    person = next(p for p in world.npcs.values() if not p.controlled_by)
    person.class_history = {}
    return world, person


def test_a_high_character_level_does_not_open_an_advanced_class(content):
    world, person = a_person(content)
    person.cls, person.level = "villager", 60
    need = content.classes["blademaster"]["prerequisites"]["classes"]["fighter"]
    assert prerequisites_met(world, person, "blademaster") == f"needs Fighter level {need} (you have 0)"


def test_the_class_level_is_the_whole_gate_for_an_advanced_class(content):
    world, person = a_person(content)
    need = content.classes["blademaster"]["prerequisites"]["classes"]["fighter"]
    person.cls, person.level = "villager", 1  # a level-1 villager who once reached the level as a fighter
    person.class_history = {"fighter": need - 1}
    assert prerequisites_met(world, person, "blademaster") == f"needs Fighter level {need} (you have {need - 1})"
    person.class_history = {"fighter": need}
    assert prerequisites_met(world, person, "blademaster") is None
    person.cls, person.level = "fighter", need  # or the class they are in now, at that level
    person.class_history = {}
    assert prerequisites_met(world, person, "blademaster") is None


def test_an_epic_class_needs_the_advanced_class_not_the_basic_one(content):
    world, person = a_person(content)
    spec = content.classes["warlord_of_blades"]["prerequisites"]["classes"]
    (below, level), = spec.items()
    assert below == "blademaster"
    person.cls, person.level = "villager", 80
    person.class_history = {"fighter": 80}
    assert prerequisites_met(world, person, "warlord_of_blades") == f"needs Blademaster level {level} (you have 0)"
    person.class_history = {"blademaster": level}
    assert prerequisites_met(world, person, "warlord_of_blades") is None


def test_the_refusal_rows_name_the_class_and_the_levels(content):
    world, person = a_person(content)
    person.cls, person.level = "fighter", 3
    need = content.classes["blademaster"]["prerequisites"]["classes"]["fighter"]
    rows = prerequisite_gaps(world, person, "blademaster")
    assert rows == [{"what": "class", "class": "fighter", "need": need, "have": 3, "label": f"Needs Fighter level {need} (you have 3)"}]
    assert not any(row["what"] == "level" for row in rows)  # there is no character-level row any more
    person.level = need
    assert prerequisite_gaps(world, person, "blademaster") == []


def test_the_guild_trains_into_an_advanced_class_only_at_the_class_level(content):
    from worldgod import adventuring
    content.config["guild"]["training"] = ["halberdier"]
    need = content.classes["halberdier"]["prerequisites"]["classes"]["pikeman"]
    world = build_world(content, "class-gates-guild")
    guild = sorted(world.guilds.values(), key=lambda g: g.id)[0]
    person = next(p for p in sorted(world.npcs.values(), key=lambda p: p.id)
                  if content.classes[p.cls].get("caste") == "combat" and p.region == guild.region and not p.controlled_by)
    person.faction = None
    person.cls = "adventurer"
    person.level = 90  # a very high character level is no help
    person.power = max(person.power, 1.0)
    person.wealth = 50.0
    person.class_history = {"pikeman": need - 1}
    assert adventuring.train(world, content, guild, [person], n=1) == []
    person.class_history = {"pikeman": need}
    assert adventuring.train(world, content, guild, [person], n=2) == [person] and person.cls == "halberdier"
