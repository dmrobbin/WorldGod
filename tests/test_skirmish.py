"""An ability used outside a fight wounds hit points, not power. Wounds never down a person, and they close a little
each cycle."""
from pathlib import Path

import pytest

from worldgod.combat import ability_hit, recover_wounds
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def pair(content, seed="skirmish"):
    world = build_world(content, seed)
    people = list(world.npcs.values())
    actor, target = people[0], people[1]
    actor.stats = {"STR": 10.0, "DEX": 10.0, "CON": 10.0, "INT": 14.0, "WIS": 10.0, "CHA": 10.0}
    actor.skills = []
    actor.known_spells = ["spark_dart"]  # a current spell: its ability is merged into the abilities at load
    actor.active_skills = []
    target.hp = -1.0
    return world, actor, target


def test_an_ability_wounds_hit_points_and_leaves_power_alone(content):
    world, actor, target = pair(content)
    power_before = target.power
    taken = ability_hit(world, actor, target, "spark_dart")
    assert taken > 0
    assert target.hp > 0 and target.power == power_before


def test_wounds_recover_a_little_each_cycle(content):
    world, actor, target = pair(content)
    target.hp = 2.0
    recover_wounds(world)
    assert target.hp > 2.0


def test_no_world_action_still_lowers_power_for_an_ability(content):
    for aid, action in content.actions.items():
        skill = (action.get("requires") or {}).get("skill")
        ability = content.skills.get(skill, {}).get("ability") if skill else None
        if ability and content.abilities[ability]["kind"] == "damage":
            effects = action.get("effects", {})
            assert "target_power" not in effects, aid
            assert effects.get("ability_hit") == ability, aid


def test_a_hit_that_drops_someone_to_zero_rolls_for_death(content, monkeypatch):
    import worldgod.expedition as expedition
    world, actor, target = pair(content)
    target.hp = 1.0
    monkeypatch.setattr(expedition, "death_chance", lambda content, person: 1.0)
    ability_hit(world, actor, target, "greater_firebolt")
    assert target.hp == 0.0 and target.power == 0.0


def test_a_hit_that_drops_someone_to_zero_can_leave_them_alive(content, monkeypatch):
    import worldgod.expedition as expedition
    world, actor, target = pair(content)
    target.hp = 1.0
    power_before = target.power
    monkeypatch.setattr(expedition, "death_chance", lambda content, person: 0.0)
    ability_hit(world, actor, target, "greater_firebolt")
    assert target.hp == 0.0 and target.power == power_before
