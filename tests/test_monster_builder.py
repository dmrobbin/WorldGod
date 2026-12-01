"""The monster builder mirrors the character builder: it starts at level 1, levels one at a time, evolves when ready,
chooses body parts as it evolves, prestiges at the top of a flagged line, and fights."""
from pathlib import Path

import pytest

from worldgod.content import load_content
from worldgod.monster_builder import MonsterBuilder

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def levelled(line="marrow_brood", levels=12, seed="mb"):
    b = MonsterBuilder(CONTENT, line, seed=seed)
    for _ in range(levels):
        b.level_up()
    return b


def test_a_monster_starts_at_level_one_as_the_first_stage_of_its_line():
    b = MonsterBuilder(CONTENT, "marrow_brood", seed="mb-start")
    s = b.state()
    assert s["level"] == 1
    assert s["stage_index"] == 0
    assert s["skills"] == [] or all(sk["learned_at"] == 1 for sk in s["skills"])


def test_levelling_is_one_level_at_a_time_and_reports_the_change():
    b = MonsterBuilder(CONTENT, "marrow_brood", seed="mb-level")
    r = b.level_up()
    assert r["level_from"] == 1 and r["level_to"] == 2
    assert set(r["stats"]) == {"STR", "DEX", "CON", "INT", "WIS", "CHA"}


def test_skills_are_learned_as_the_monster_levels():
    b = levelled(levels=12, seed="mb-skills")
    skills = b.state()["skills"]
    assert skills and all(sk["learned_at"] is not None and sk["learned_at"] <= b.state()["level"] for sk in skills)


def test_an_evolution_is_refused_until_its_requirements_are_met():
    b = MonsterBuilder(CONTENT, "marrow_brood", seed="mb-refuse")
    nxt = next(e for e in b.state()["evolutions"] if not e["ready"])
    assert nxt["missing"]
    with pytest.raises(ValueError, match="not ready"):
        b.evolve(nxt["to"])


def test_an_evolution_then_its_body_parts_are_chosen_one_at_a_time():
    b = levelled(levels=20, seed="mb-evolve")
    ready = next(e for e in b.state()["evolutions"] if e["ready"])
    s = b.evolve(ready["to"])
    assert s["pending_parts"] == CONTENT.config["monsters"]["mutations_per_evolution"]
    before = s["pending_parts"]
    s = b.pick_part(s["part_choices"][0]["id"])
    assert s["pending_parts"] == before - 1


def test_a_part_cannot_be_chosen_when_no_evolution_is_waiting():
    b = MonsterBuilder(CONTENT, "marrow_brood", seed="mb-nopart")
    with pytest.raises(ValueError, match="no evolution"):
        b.pick_part("compound_eyes")


def test_prestige_needs_the_top_of_a_flagged_line():
    b = MonsterBuilder(CONTENT, "marrow_brood", seed="mb-prestige")
    with pytest.raises(ValueError, match="only a monster"):
        b.prestige()


def test_a_fight_draws_the_monster_into_a_party():
    b = levelled(levels=5, seed="mb-fight")
    match = b.fight(allies=2)
    assert len(match.party) == 3
    assert match.party[0].id == b.monster.id
    assert match.foes
