"""Fresh characters placed in a world (T7) and the town action menu built from the CPU's candidate list (T8)."""
import random
from pathlib import Path

import pytest

from worldgod.agents import available_actions, choose_action, player_menu
from worldgod.content import build_world, load_content
from worldgod.creation import make_into

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def placed(content, seed="placement"):
    world = build_world(content, seed)
    spec = {"name": "Mira", "classes": ["villager"], "level": 3}
    person, _ = make_into(world, content, spec, person_id="pc-1", region="capital", player_id="player-1")
    return world, person


def test_creation_places_one_controlled_character_in_a_region(content):
    world, person = placed(content)
    assert world.npcs["pc-1"] is person
    assert person.controlled_by == "player-1"
    assert person.region == "capital"
    assert person.level == 3


def test_placing_a_character_refuses_a_taken_id_and_an_unknown_region(content):
    world, _ = placed(content)
    with pytest.raises(ValueError):
        make_into(world, content, {"classes": ["villager"]}, person_id="pc-1", region="capital")
    with pytest.raises(ValueError):
        make_into(world, content, {"classes": ["villager"]}, person_id="pc-2", region="nowhere")


def test_the_menu_lists_the_same_candidates_the_cpu_scores(content):
    world, person = placed(content)
    menu = player_menu(world, content, person)
    _, candidates = choose_action(person, world, content, random.Random(0))
    # (an entry with no target for an action that needs one is the menu telling a player where to find a provider)
    listed = {(e["action"], e["target"]) for e in menu if e["target"] is not None or content.actions[e["action"]].get("target") is None}
    assert listed == {(c.action_id, c.target_id) for c in candidates}
    assert set(available_actions(person, world, content)) >= {e["action"] for e in menu}


def test_the_menu_puts_the_eligible_actions_first_and_says_why_the_rest_are_not(content):
    world, person = placed(content)
    menu = player_menu(world, content, person)
    flags = [e["eligible"] for e in menu]
    assert flags == sorted(flags, reverse=True)  # every eligible entry comes before every ineligible one
    for entry in menu:
        assert entry["eligible"] == (entry["reason"] == "")
