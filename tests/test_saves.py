"""A save loads to the same world: the same people, and the same cycles afterwards."""
from pathlib import Path

import pytest

from worldgod import saves
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.scenarios import blacksmith_commission

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def save_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    return tmp_path


def _people(world):
    return sorted((n.id, repr(n.power), repr(n.xp), repr(n.wealth)) for n in world.npcs.values())


def test_a_loaded_save_carries_on_like_the_original(content, save_dir):
    world = build_world(content, "save-test")
    scripted = blacksmith_commission()
    for _ in range(3):
        run_cycle(world, content, scripted.get(world.cycle + 1, []))
    saves.save(world, "midway")

    loaded = saves.load("midway")
    assert loaded.same_build
    assert loaded.world.cycle == 3

    for _ in range(3):
        run_cycle(world, content, scripted.get(world.cycle + 1, []))
        run_cycle(loaded.world, content, scripted.get(loaded.world.cycle + 1, []))
    assert _people(loaded.world) == _people(world)


def test_names_that_could_escape_the_saves_folder_are_refused(save_dir):
    for name in ["../escape", "a/b", ".hidden", "", "c:x"]:
        with pytest.raises(ValueError):
            saves.save_path(name)


def test_a_missing_save_says_so(save_dir):
    with pytest.raises(FileNotFoundError):
        saves.load("nothing-here")


def test_saves_are_listed_by_name(content, save_dir):
    world = build_world(content, "list-test")
    saves.save(world, "first")
    saves.save(world, "second")
    assert saves.list_saves() == ["first", "second"]


def test_a_world_with_seats_saves_and_keeps_its_seats(content, save_dir):
    from worldgod.seat import Seat
    world = build_world(content, "seat-save")
    seat = Seat()
    world.settings["seats"] = {"p1": seat}
    saves.save(world, "with-seats")
    assert world.settings["seats"]["p1"] is seat  # still there after saving
    loaded = saves.load("with-seats").world
    assert "seats" not in loaded.settings  # the session puts seats back when it resumes a save
