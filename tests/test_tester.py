"""The combat tester: matches are built, fight to the end, and a player seat can be driven from outside."""
from pathlib import Path

import pytest

from worldgod import tester
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_a_match_is_built_from_adventurers_against_brood(content):
    match = tester.make_match(content, "tester-build")
    assert len(match.party) == tester.PARTY_SIZE
    assert all(p.cls in tester.adventurer_classes(content) for p in match.party)
    assert all(f.faction == content.config["factions"]["roles"]["monsters"] for f in match.foes)
    assert match.your_key in {p.id for p in match.party}


def test_foes_reach_the_tuned_share_of_the_party_value(content):
    match = tester.make_match(content, "tester-power")
    # foes are added until they reach the tuned share; the last creature can overshoot it
    assert tester.power_ratio(match) >= tester.FOE_SCALE * (1 - tester.MATCH_TOLERANCE)


def test_a_match_plays_to_the_end_with_everyone_on_the_cpu(content):
    match, result = tester.run_headless(content, "tester-cpu")
    assert result.winner in {"party", "foes", "draw"}
    assert result.log


def test_the_player_seat_takes_the_choice_it_is_given(content):
    calls = []

    def chooser(actor, allies, enemies):
        calls.append(actor.key)
        return ("blow", enemies[0])

    match, result = tester.run_headless(content, "tester-seat", controllers=None)
    seat = match.your_key
    match, result = tester.run_headless(content, "tester-seat", controllers={seat: chooser})
    assert calls, "the player's controller should be asked for at least one action"
    assert all(k == seat for k in calls)
