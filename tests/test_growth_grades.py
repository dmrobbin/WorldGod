"""Each stat's growth grade (F to A) is shown wherever the player's stats are: the Status sheet (playerview.numbers) and the Level Up screen (levelup.record).
A human's grade is their class's letter; a monster's is its category's rate times its stage's scale, shown as the nearest letter, with the exact rate beside it."""
from pathlib import Path

import pytest

from worldgod import levelup, monster_player as mp, playerview
from worldgod.combat import STATS
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture(scope="module")
def world(content):
    return build_world(content, "growth-grades")


def test_a_human_shows_their_class_letters(content, world):
    person = next(n for n in world.npcs.values() if n.cls == "swordsman")
    shown = playerview.growth_grades(content, person)
    assert {s: g["grade"] for s, g in shown.items()} == content.classes["swordsman"]["grades"]
    rates = content.config["character"]["grade_rate"]
    assert all(g["rate"] == round(rates[g["grade"]], 2) for g in shown.values())


def test_a_monster_shows_the_nearest_letter_to_the_rate_it_grows_on(content, world):
    person, _ = mp.make_monster(world, content, {"line": "serpent_line"}, "p1-character-gg1", "capital", "p1")
    person.stage = "adder"   # its category's letters times the stage's scale (0.812): rates between two letters
    rates = content.config["character"]["grade_rate"]
    shown = playerview.growth_grades(content, person)
    assert set(shown) == set(STATS)
    for g in shown.values():
        assert g["grade"] in rates and g["rate"] > 0
        nearest = min(rates, key=lambda k: abs(rates[k] - g["rate"]) / rates[k])
        assert g["grade"] == nearest or abs(rates[g["grade"]] - g["rate"]) / rates[g["grade"]] < 0.5


def test_the_status_sheet_and_the_level_up_screen_carry_the_grades(content, world):
    person, _ = mp.make_monster(world, content, {"line": "chick", "name": "Cluck"}, "p1-character-gg2", "capital", "p1")
    grades = playerview.growth_grades(content, person)
    sheet = playerview.numbers(world, content, person)["stats"]
    assert all(sheet[s]["grade"] == grades[s]["grade"] and sheet[s]["rate"] == grades[s]["rate"] for s in STATS)
    before = levelup.snapshot(world, content, person)
    person.level += 1
    levelup.note_after(world, content, person, before)
    rows = levelup.record(world, content, person.id)["stats"]
    assert all(r["grade"] == grades[r["id"]]["grade"] for r in rows)
