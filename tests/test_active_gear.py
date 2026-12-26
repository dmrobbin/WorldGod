"""An active skill's gear condition is enforced: Shield Bash needs a shield, and it gives no fight ability or world
action without one. Passives already worked this way."""
from pathlib import Path

import pytest

from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content
from worldgod.gear import equip, make_item
from worldgod.skills import skill_actions

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def knight(content, seed="active-gear"):
    world = build_world(content, seed)
    person = next(iter(world.npcs.values()))
    person.cls = "sentinel"   # G13: a skill works only in its own line
    person.skills = ["sentinels_bash"]
    person.inventory = {}
    return world, person


def test_shield_bash_is_not_in_a_fight_without_a_shield(content):
    world, person = knight(content)
    assert content.skills["sentinels_bash"]["ability"] not in combatant_of_person(world, person).abilities


def test_shield_bash_is_in_a_fight_with_a_shield(content):
    world, person = knight(content)
    make_item(world, "capital", "shield", "iron", "C", owner=person.id)
    make_item(world, "capital", "martial_weapon", "iron", "C", owner=person.id)   # a bash needs a medium weapon in hand as well as the shield
    equip(world, person)
    assert content.skills["sentinels_bash"]["ability"] in combatant_of_person(world, person).abilities


def test_shield_bash_gives_no_world_action_without_a_shield(content):
    world, person = knight(content)
    action = content.skills["sentinels_bash"]["action"]
    assert action not in skill_actions(person, content, world)
    assert action in skill_actions(person, content)  # without the world there is no gear check
