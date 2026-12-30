"""A CPU companion in a player's party reclasses only within its own class line, stopping at epic (src/worldgod/reclass.py class_line)."""
from pathlib import Path

import pytest

from standins import stand_in
from worldgod import reclass
from worldgod.content import build_world, load_content
from worldgod.progression import class_children

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}
    cfg = c.config["class_choice"]
    cfg.update({"restless_share": 2.0, "consider_chance": 2.0, "min_days_in_class": 0, "min_levels_in_class": 0})
    return c


@pytest.fixture
def world(content):
    return build_world(content, "companion-line-test")


def companion(world, content, cls, leader_in_party=True):
    """A CPU companion of cls, with a player's character as leader when leader_in_party."""
    person = stand_in(world, content, "pat", cls, faction=None, level=20)
    person.protected = False
    person.wealth = 5000.0
    leader = stand_in(world, content, "hero", "villager", faction=None, level=20)
    leader.controlled_by = "player"
    if leader_in_party:
        world.settings["parties"] = {leader.id: [person.id]}
    return person


def expected_line(content, cls):
    return {cid for cid in class_children(content, cls) if content.classes[cid].get("tier") != "hybrid"}


def test_a_companion_is_offered_only_its_own_line(world, content):
    person = companion(world, content, "fighter")
    line = expected_line(content, "fighter")
    assert line  # the fighter has advanced classes to grow into
    assert reclass.class_line(world, content, person) == line
    offered = reclass.options(world, content, person)
    assert offered and set(offered) <= line


def test_a_companion_at_epic_has_no_line_left(world, content):
    epic = next(cid for cid, spec in content.classes.items() if spec.get("tier") == "epic" and not spec.get("special") and spec.get("caste"))
    person = companion(world, content, epic)
    assert reclass.class_line(world, content, person) == set()
    assert reclass.options(world, content, person) == []


def test_a_companion_outside_a_party_is_not_limited(world, content):
    person = companion(world, content, "fighter", leader_in_party=False)
    assert reclass.class_line(world, content, person) is None


def test_a_player_character_is_not_limited(world, content):
    player = stand_in(world, content, "hero", "fighter", faction=None, level=20)
    player.controlled_by = "player"
    assert reclass.class_line(world, content, player) is None


def test_the_guild_trains_a_companion_only_within_its_line(content):
    from worldgod import adventuring
    content.config["guild"]["training"] = ["halberdier"]
    need = content.classes["halberdier"]["prerequisites"]["classes"]["pikeman"]
    world = build_world(content, "companion-line-guild")
    guild = sorted(world.guilds.values(), key=lambda g: g.id)[0]
    person = next(p for p in sorted(world.npcs.values(), key=lambda p: p.id)
                  if content.classes[p.cls].get("caste") == "combat" and p.region == guild.region and not p.controlled_by)
    person.faction = None
    person.cls = "adventurer"
    person.level = 90
    person.power = max(person.power, 1.0)
    person.wealth = 50.0
    person.class_history = {"pikeman": need}
    assert "halberdier" not in expected_line(content, "adventurer")
    leader = stand_in(world, content, "hero", "villager", faction=None, level=20)
    leader.controlled_by = "player"
    world.settings["parties"] = {leader.id: [person.id]}
    assert adventuring.train(world, content, guild, [person], n=1) == []  # in the party: not off its line
    world.settings["parties"] = {}
    assert adventuring.train(world, content, guild, [person], n=2) == [person]  # the same person, out of the party: trains as before
