"""Save format 2 (docs/LOCATION_MODEL.md, 9.2): a format 1 save loads, is migrated, and runs on.

tests/fixtures/save_v1.save.gz was made ONCE by the code before the location model, by writing a world with two player
characters (one alive, one dead) after 13 beats. It is a real format 1 file, so it is the case the migration must handle:
a pickled world that carries its own old Content and settings, and has none of the new fields.
"""
import gzip
import pickle
import shutil
import types
from pathlib import Path

import pytest

from worldgod import saves
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.invariants import check_invariants

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "save_v1.save.gz"
CONTENT_DIR = ROOT / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def save_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    return tmp_path


def _alias_classes(world, content):
    from worldgod.roster import alias_person
    world.content = content   # and it takes the current tables, as the migration will (docs/CLASS_TREES_G14.md section 7, step 5)
    for person in world.npcs.values():
        alias_person(person, content)


@pytest.fixture
def v1(save_dir):
    with gzip.open(FIXTURE, "rb") as src, open(save_dir / "old.save", "wb") as dst:
        shutil.copyfileobj(src, dst)
    return "old"


def test_the_format_is_three_and_the_fixture_is_format_one():
    assert saves.FORMAT_VERSION == 12
    with gzip.open(FIXTURE, "rb") as f:
        assert pickle.loads(f.read())["format"] == 1


def test_a_format_1_save_loads_and_is_migrated(v1):
    loaded = saves.load(v1)
    world = loaded.world
    assert loaded.migrated_from == 1
    assert not loaded.same_build  # older code made it
    assert world.cycle == 13
    assert world.sites == {} and world.places == {} and world.features == {}
    assert list(world.graves) == ["p2-character-1"]  # the dead player character gets a grave (T8)
    assert world.next_character == 0 and world.place_index is None
    person = world.npcs["p1-character-0"]  # a person from the old file reads the new fields as their defaults
    assert (person.site, person.place, person.home, person.home_kind, person.workplace) == ("", "", "", "", "")
    assert person.trip is None and person.asleep_until == -1 and person.met is None and person.wild_kind == ""
    assert person.controlled_by == "p1"
    assert "p2-character-1" in world.dead and world.released_players == ["p2"]  # the dead player is kept


def test_a_migrated_world_runs_on_and_passes_its_checks(v1, content):
    world = saves.load(v1, content).world
    _alias_classes(world, content)   # the fixture's people hold the class ids of the day it was written (G14 T5: the alias table stands in for the class migration)
    for _ in range(14):  # past an action tick (beat 24)
        run_cycle(world, content)
    assert world.cycle == 27
    assert [p for p in check_invariants(world) if "position" in p or "stands in" in p] == []


def test_a_migration_adds_only_the_new_sections_it_is_given(v1):
    newer = types.SimpleNamespace(config={"calendar": {"year_days": 360}, "location": {"enabled": True}, "time": {"nope": 1}},
                                  places={"kinds": {"gate": {}}})
    world = saves.load(v1, newer).world
    assert world.settings["calendar"] == {"year_days": 360}
    assert world.settings["location"] == {"enabled": True}
    assert world.settings["time"] != {"nope": 1}  # what the save already had is not replaced
    assert world.content.places == {"kinds": {"gate": {}}}


def test_a_migration_without_content_still_loads(v1):
    world = saves.load(v1).world
    assert "location" not in world.settings  # nothing to copy from, and nothing needed to run


def test_a_newer_or_unknown_format_is_refused(save_dir, content):
    world = build_world(content, "format-test")
    for bad in (99, 0, "two", None):
        (save_dir / "bad.save").write_bytes(pickle.dumps({"format": bad, "build": "x", "world": world}))
        with pytest.raises(ValueError):
            saves.load("bad")


def test_a_current_save_round_trips_and_does_not_keep_the_derived_index(save_dir, content):
    world = build_world(content, "round-trip")
    world.place_index = {"somewhere": ["someone"]}
    world.site_index = {"somewhere-wider": ["someone"]}
    saves.save(world, "now")
    assert world.place_index == {"somewhere": ["someone"]}  # still there after saving
    assert world.site_index == {"somewhere-wider": ["someone"]}
    loaded = saves.load("now")
    assert loaded.migrated_from == saves.FORMAT_VERSION
    assert loaded.world.place_index is None and loaded.world.site_index is None  # derived, so rebuilt, never saved
    assert loaded.world.sites == world.sites and loaded.world.graves == {}  # the places a build made are saved


def test_a_format_2_character_keeps_their_regions_map_and_starts_with_an_empty_bestiary(content):
    world = build_world(content, "format-2")
    hero = next(p for p in world.npcs.values() if p.region)
    hero.controlled_by = "p1"
    hero.known_zones = hero.bestiary = hero.news_heard = None  # what a format 2 file reads as
    other = next(p for p in world.npcs.values() if p is not hero)
    saves.migrate(world, 2, content)
    assert set(hero.known_zones) == {z.id for z in world.zones.values() if z.region == hero.region} and hero.known_zones
    assert hero.bestiary == {} and hero.news_heard == []
    assert other.known_zones is None  # only a person a player controls keeps a picture of the world
