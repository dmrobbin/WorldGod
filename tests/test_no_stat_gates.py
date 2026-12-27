"""No stat gates (Daryl, 2026-12-05): a skill is learned by class and level only; a basic class has no requirement; an advanced or epic class needs
only a level reached in another class (and the character level it names); a special class keeps its own rules. Nothing asks for a stat."""
from __future__ import annotations

from pathlib import Path

import pytest

from worldgod import adventuring, creation, skills
from worldgod.content import build_world, load_content, validate_content
from worldgod.progression import class_needs, prerequisite_gaps, prerequisites_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _own_pool(content, cls):
    """The skills a class is taught by name and the family core ones: what `learn` may give it."""
    return [sid for sid in sorted(content.skills) if skills._open_to_class(content, cls, sid)]


def _is_expected_at(content, sid, level):
    spec = content.skills[sid]
    return spec["level"] <= level and not spec.get("choice") and not spec.get("requires_skills")


def test_no_skill_asks_for_a_stat_and_no_class_prerequisite_has_stats(content):
    assert [sid for sid, spec in content.skills.items() if "requires" in spec] == []
    assert [cid for cid, spec in content.classes.items() if "stats" in (spec.get("prerequisites") or {})] == []
    assert validate_content(content) == []


def test_the_content_check_refuses_a_stat_on_a_skill_or_a_class(content):
    world = build_world(content, "no-stat-gates")
    sid = next(iter(content.skills))
    content.skills[sid]["requires"] = {"STR": 12}
    try:
        assert any(sid in error and "no stat" in error for error in validate_content(content))
    finally:
        del content.skills[sid]["requires"]
    cid = next(c for c, spec in content.classes.items() if spec.get("prerequisites"))
    content.classes[cid]["prerequisites"]["stats"] = {"STR": 12}
    try:
        assert any(cid in error and "no stat" in error for error in validate_content(content))
    finally:
        del content.classes[cid]["prerequisites"]["stats"]
    assert validate_content(content) == [] and world


@pytest.mark.parametrize("level", [1, 3])
def test_a_new_character_has_the_classs_abilities_of_their_level_at_once(content, level):
    world = build_world(content, "no-stat-gates-new")
    region = sorted(world.regions)[0]
    for number, cls in enumerate(creation.starting_classes(content)):
        person, _ = creation.make_into(world, content, {"name": "Tess", "classes": [cls], "level": level}, f"p1-character-{number + 100}", region, player_id="p1")
        # the weakest person there is: stats cannot be what held a skill back
        expected = [sid for sid in _own_pool(content, cls) if _is_expected_at(content, sid, level)]
        assert expected or level == 1, cls
        missing = [sid for sid in expected if sid not in person.skills]
        assert missing == [], (cls, level, missing)


def test_the_creation_cards_have_no_may_not_unlock_flag_and_every_card_ability_is_theirs_at_the_start(content):
    world = build_world(content, "no-stat-gates-cards")
    region = sorted(world.regions)[0]
    for number, card in enumerate(creation.starting_cards(content)["classes"]):
        person, _ = creation.make_into(world, content, {"name": "Tess", "classes": [card["id"]], "level": creation.START_LEVEL}, f"p1-character-{number + 200}", region, player_id="p1")
        for ability in card["abilities"]:
            assert "sure" not in ability, (card["id"], ability["id"])
            spec = content.skills[ability["id"]]
            if not spec.get("choice"):  # a choice slot gives one of its options, asked of the player
                assert ability["id"] in person.skills, (card["id"], ability["id"])


def test_a_skill_waits_only_for_the_skill_it_names(content):
    world = build_world(content, "no-stat-gates-chain")
    chained = next(sid for sid, spec in sorted(content.skills.items()) if spec.get("requires_skills") and not spec.get("choice"))
    spec = content.skills[chained]
    person = next(p for p in world.npcs.values() if skills.available_to(content, p, chained))
    person.stats = {stat: 1.0 for stat in STATS}
    person.level = max(person.level, spec["level"])
    person.skills = [s for s in person.skills if s not in spec["requires_skills"] and s != chained]
    assert not skills.learnable(content, person, chained, world)
    person.skills += spec["requires_skills"]
    assert skills.learnable(content, person, chained, world)


def test_every_advanced_and_epic_class_needs_only_levels_never_a_stat(content):
    world = build_world(content, "no-stat-gates-classes")
    person = next(p for p in world.npcs.values() if not p.controlled_by)
    person.stats = {stat: 1.0 for stat in STATS}
    for cid, spec in sorted(content.classes.items()):
        if spec.get("special") or spec.get("tier", "basic") == "basic":
            continue
        req = {"classes": class_needs(spec)[0]}   # (G14 T12: the Elementalist asks for three classes, all of them: the all-of shape)
        mode = class_needs(spec)[1]               # (G14 T13: the Archmage asks for one of three: the any-of shape, tested in tests/test_g14_t13_classes.py)
        person.level = max(list(req.get("classes", {}).values()) + [1])
        person.class_history = dict(req.get("classes", {}))
        if mode == "any":
            person.class_history = dict(list(req["classes"].items())[:1])
            assert prerequisites_met(world, person, cid) is None, cid
            assert not any(row["what"] == "stat" for row in prerequisite_gaps(world, person, cid)), cid
            continue
        assert prerequisites_met(world, person, cid) is None, cid
        assert not any(row["what"] == "stat" for row in prerequisite_gaps(world, person, cid)), cid
        # one level short of the class it asks for: refused for that, in words, and still no stat
        for needed, level in req.get("classes", {}).items():
            person.class_history = {**req["classes"], needed: level - 1}
            reason = prerequisites_met(world, person, cid)
            assert reason == f"needs {needed.replace('_', ' ').title()} level {level} (you have {level - 1})", (cid, reason)


def test_a_special_class_keeps_its_own_rule(content):
    world = build_world(content, "no-stat-gates-special")
    person = next(p for p in world.npcs.values() if not p.controlled_by)
    special = next(cid for cid, spec in content.classes.items() if spec.get("special"))
    assert prerequisites_met(world, person, special) == "a royal class is granted by proclamation, not taught"


def test_the_guild_trains_a_cpu_fighter_who_has_the_level_but_no_strength(content):
    world = build_world(content, "no-stat-gates-guild")
    guild = sorted(world.guilds.values(), key=lambda g: g.id)[0]
    person = next(p for p in sorted(world.npcs.values(), key=lambda p: p.id)
                  if content.classes[p.cls].get("caste") == "combat" and p.region == guild.region and not p.controlled_by)
    person.faction = None
    person.cls = "adventurer"
    person.level = 12
    person.power = max(person.power, 1.0)
    person.wealth = 50.0
    person.stats = {stat: 1.0 for stat in STATS}  # the weakest person there is
    trained = adventuring.train(world, content, guild, [person], n=1)
    assert trained == [person] and person.cls in content.config["guild"]["training"]


def test_the_page_says_neither_may_not_unlock_yet_nor_nothing_happened_in_this_beat():
    player = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
    page = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player_page.html"
    assert "may not unlock yet" not in (player / "screen_start.js").read_text(encoding="utf-8")
    for source in (player / "shell.js", page):
        text = source.read_text(encoding="utf-8")
        assert "Nothing happened to your character in this beat" not in text and "Quiet." in text, source.name
