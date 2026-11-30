"""A dungeon's safe room: one camp kit, carried by someone in the party, heals everyone in it and is used up.
Mana comes back for everyone, kit or no kit."""
from pathlib import Path

import pytest

from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content
from worldgod.expedition import rest_in_safe_room

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def party(content, seed="safe-room"):
    world = build_world(content, seed)
    people = list(world.npcs.values())[:3]
    fighters = []
    for person in people:
        person.hp = 1.0
        person.mp = 0.0
        fighters.append(combatant_of_person(world, person))
    return world, people, fighters


def test_one_kit_heals_everyone_in_the_room_and_is_used_up(content):
    world, people, fighters = party(content)
    cfg = content.config["combat"]
    people[0].inventory[cfg["camp_item"]] = 2
    used = rest_in_safe_room(world, cfg, fighters, {p.id: p for p in people})
    assert used is True
    assert people[0].inventory[cfg["camp_item"]] == 1
    for f in fighters:
        assert f.hp > 1.0  # everyone is healed, not only the one who carried the kit


def test_no_kit_no_healing_but_mana_still_comes_back(content):
    world, people, fighters = party(content)
    cfg = content.config["combat"]
    used = rest_in_safe_room(world, cfg, fighters, {p.id: p for p in people})
    assert used is False
    assert all(f.hp == pytest.approx(1.0) for f in fighters)
    assert all(p.mp > 0.0 for p in people)
