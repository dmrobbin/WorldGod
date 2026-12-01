"""Spells on a class change: a person keeps the share of their spells their level allows."""
from pathlib import Path

import pytest

from worldgod.progression import spells_kept


@pytest.mark.parametrize("level,known,expected", [(100, 10, 10), (50, 10, 5), (25, 8, 2), (1, 10, 0), (100, 0, 0)])
def test_the_level_sets_the_share_of_spells_kept(level, known, expected):
    assert spells_kept(level, known) == expected


def test_a_level_100_person_keeps_every_usable_spell_and_a_level_50_keeps_half():
    from worldgod.content import build_world, load_content
    from worldgod.progression import keep_spells
    content = load_content(Path(__file__).resolve().parents[1] / "content")
    world = build_world(content, "spell-keep")
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.cls = "conjurer"  # the conjurer's list
    person.skills = []
    conjurer = sorted(s for s, v in content.spells.items() if v["line"] == "conjurer")
    world.settings["spell_chooser"] = lambda w, p, spells, count: spells[:count]
    kept = keep_spells(world, person, content, conjurer, 100)
    assert kept == conjurer
    assert person.known_spells == conjurer
    half = keep_spells(world, person, content, conjurer, 50)
    assert len(half) == len(conjurer) // 2
    assert person.known_spells == half
