"""Monster creation, and the matchmaking in reverse: a party of humans drawn against a built monster."""
from pathlib import Path

import pytest

from worldgod.content import load_content
from worldgod.monster_creation import build_monster, human_party_for, make_monster_match, run_monster_match, \
    monster_lines
from worldgod.monsters import line_of, stage_index

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def test_every_line_can_be_built_at_its_first_stage():
    for line_id in monster_lines(CONTENT):
        world, monster = build_monster(CONTENT, {"line": line_id, "stage": 0}, seed=f"mc-{line_id}")
        assert monster.monster_line == line_id
        assert stage_index(line_of(CONTENT, monster), monster.stage) == 0


def test_a_monster_is_built_at_the_stage_asked_for():
    world, monster = build_monster(CONTENT, {"line": "marrow_brood", "stage": 2}, seed="mc-stage")
    assert stage_index(line_of(CONTENT, monster), monster.stage) == 2


def test_explicit_body_parts_are_the_ones_given():
    parts = ["thicker_chitin", "thicker_chitin_ii"]
    world, monster = build_monster(CONTENT, {"line": "marrow_brood", "stage": 0, "mutations": parts}, seed="mc-parts")
    assert monster.mutation_order == ["thicker_chitin_ii"]  # the upgrade replaces its base in the same slot
    assert monster.mutations["torso"] == "thicker_chitin_ii"


def test_an_upgrade_without_its_base_is_refused():
    with pytest.raises(ValueError, match="improves"):
        build_monster(CONTENT, {"line": "marrow_brood", "stage": 0, "mutations": ["thicker_chitin_ii"]}, seed="mc-bad")


def test_a_rebirth_is_built_on_a_flagged_line():
    world, monster = build_monster(CONTENT, {"line": "marrow_brood", "stage": 1, "rebirths": 1}, seed="mc-rebirth")
    assert monster.rebirths == 1
    assert stage_index(line_of(CONTENT, monster), monster.stage) == 1


def test_a_rebirth_on_an_unflagged_line_is_refused():
    unflagged = next(k for k, v in CONTENT.monsters.items() if not v.get("rebirth"))
    with pytest.raises(ValueError, match="does not allow rebirth"):
        build_monster(CONTENT, {"line": unflagged, "stage": 0, "rebirths": 1}, seed="mc-unflagged")


def test_humans_are_drawn_against_the_monster():
    world, monster = build_monster(CONTENT, {"line": "marrow_brood", "stage": 2}, seed="mc-humans")
    party = human_party_for(CONTENT, world, monster, "mc-humans")
    assert 1 <= len(party) <= 4
    assert all(CONTENT.classes[p.cls].get("caste") in ("combat", "noble", "laborer") for p in party)


def test_a_built_monster_fights_a_drawn_party_to_an_end():
    match, result = run_monster_match(CONTENT, {"line": "marrow_brood", "stage": 2}, seed="mc-fight")
    assert result.winner in ("party", "foes", "draw")
    assert match.foes[0].monster_line == "marrow_brood"
