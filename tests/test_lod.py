"""G10, step T12: who the world is looking at, and the tiers that follow (lod.py; docs/CPUS_G10.md, 4). Nothing reads the tiers yet: this
is the engine and its bookkeeping."""
import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import creation, lod, locations, saves
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.model import Trip

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    c = load_content(CONTENT_DIR)
    return c


def _world(content, seed="lod", **settings):
    c = copy.deepcopy(content)
    c.config["lod"] = {**c.config["lod"], "near_steps": 1, **settings}
    return build_world(c, seed), c


def _hero(world, content, site_id, pid="p1-character-x", player="p1"):
    region = world.zones[world.sites[site_id].zone].region
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 5}, pid, region, player_id=player)
    locations.put(world, hero, site_id, world.sites[site_id].places[0])
    return hero


def _settlements(world):
    return sorted((s for s in world.sites.values() if s.kind == "settlement"), key=lambda s: s.id)


def _cpus(world):
    return [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by]


def _tiers(world):
    return {n.id: lod.tier_of(world, n) for n in _cpus(world)}


def test_the_shipped_settings_are_the_ones_the_design_names(content):
    assert {k: content.config["lod"][k] for k in ("enabled", "focus", "near_steps", "far_every", "demote_after")} == \
        {"enabled": True, "focus": "players", "near_steps": 4, "far_every": 240, "demote_after": 60}


def test_with_no_player_there_are_no_tiers_and_everyone_is_near(content):
    world, c = _world(content)
    lod.update(world, c, 12)
    assert world.lod is None and set(_tiers(world).values()) == {1}


def test_switched_off_or_focused_on_nothing_everyone_is_near_even_with_a_player(content):
    for setting in ({"enabled": False}, {"focus": "none"}):
        world, c = _world(content, **setting)
        _hero(world, c, _settlements(world)[0].id)
        lod.update(world, c, 12)
        assert world.lod is None and set(_tiers(world).values()) == {1}


def test_a_player_makes_their_site_present_their_region_near_and_the_rest_far(content):
    world, c = _world(content)
    site = _settlements(world)[0]
    hero = _hero(world, c, site.id)
    lod.update(world, c, 12)
    tiers = _tiers(world)
    assert lod.tier_of(world, hero) == 0
    for person in _cpus(world):
        if locations.site_of(person) == site.id:
            assert tiers[person.id] == 0
        elif person.region == hero.region:
            assert tiers[person.id] == 1
    assert set(tiers.values()) == {0, 1, 2}, "the demo map has people beyond one square of the player"
    counts = lod.census(world)
    assert sum(counts.values()) == len(_cpus(world)) and all(counts[t] for t in (0, 1, 2))


def test_near_steps_widens_what_counts_as_near(content):
    small, c1 = _world(content, near_steps=0)
    big, c2 = _world(content, near_steps=40)
    for world, c in ((small, c1), (big, c2)):
        _hero(world, c, _settlements(world)[0].id)
        lod.update(world, c, 12)
    assert lod.census(small)[2] > lod.census(big)[2] == 0


def test_held_and_stand_in_characters_do_not_count(content):
    world, c = _world(content)
    site = _settlements(world)[0].id
    hero = _hero(world, c, site)
    hero.held = True
    lod.update(world, c, 12)
    assert world.lod is None
    hero.held, hero.stand_in = False, True
    lod.update(world, c, 24)
    assert world.lod is None
    hero.stand_in = False
    lod.update(world, c, 36)
    assert site in world.lod["sites"]


def test_a_trips_next_stop_is_in_focus_before_the_player_arrives(content):
    world, c = _world(content)
    here, there = _settlements(world)[0], _settlements(world)[-1]
    hero = _hero(world, c, here.id)
    hero.trip = Trip(legs=[["walk", there.places[0], 3]], ready=20, dest={"type": "place", "id": there.places[0]}, started=10)
    lod.update(world, c, 12)
    assert here.id in world.lod["sites"] and there.id in world.lod["sites"]
    open_ground = next(z for z in world.zones if not world.zones[z].settlement)
    hero.trip = Trip(legs=[["exit", "", 0], ["road", open_ground, 4]], ready=20, dest={"type": "zone", "id": open_ground}, started=10)
    lod.update(world, c, 24)
    assert open_ground in world.lod["zones"]


def test_a_dungeon_mouth_is_in_focus_while_the_party_is_inside(content):
    world, c = _world(content)
    hero = _hero(world, c, _settlements(world)[0].id)
    mouth = next(z for z in world.zones if not world.zones[z].settlement)
    world.dungeons["d-test"] = SimpleNamespace(zone=mouth)
    hero.away = "d-test"
    lod.update(world, c, 12)
    assert mouth in world.lod["zones"]
    assert _settlements(world)[0].id not in (world.lod or {}).get("sites", {})  # inside, the town they left is not the centre


def test_two_players_are_the_union_of_their_places(content):
    world, c = _world(content)
    sites = _settlements(world)
    _hero(world, c, sites[0].id)
    _hero(world, c, sites[-1].id, pid="p2-character-x", player="p2")
    lod.update(world, c, 12)
    assert {sites[0].id, sites[-1].id} <= set(world.lod["sites"])


def test_a_place_stays_close_for_demote_after_beats_then_lets_go(content):
    world, c = _world(content, demote_after=24)
    a, b = _settlements(world)[0], _settlements(world)[-1]
    hero = _hero(world, c, a.id)
    lod.update(world, c, 12)
    locations.put(world, hero, b.id, b.places[0])
    lod.update(world, c, 24)
    assert a.id in world.lod["sites"] and b.id in world.lod["sites"]  # the old town does not flicker out at once
    lod.update(world, c, 36)
    assert a.id in world.lod["sites"]  # 24 beats since: still within the delay
    lod.update(world, c, 48)
    assert a.id not in world.lod["sites"] and b.id in world.lod["sites"]


def test_focus_on_regions_makes_those_regions_the_centre(content):
    world, c = _world(content, focus="regions", focus_regions=["lowmere"])
    lod.update(world, c, 12)
    tiers = _tiers(world)
    assert all(tiers[n.id] <= 1 for n in _cpus(world) if n.region == "lowmere")
    assert any(t == 0 for t in tiers.values()) and any(t == 2 for t in tiers.values())


def test_the_same_seed_and_player_give_the_same_tiers_in_a_run(content):
    runs = []
    for _ in range(2):
        world, c = _world(content, "lod-replay")
        _hero(world, c, _settlements(world)[0].id)
        for _ in range(26):
            run_cycle(world, c, [])
        runs.append((world.lod, _tiers(world)))
    assert runs[0] == runs[1] and runs[0][0] is not None


def test_the_tiers_are_saved_and_a_load_resumes_them(content, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, c = _world(content)
    _hero(world, c, _settlements(world)[0].id)
    lod.update(world, c, 12)
    before = _tiers(world)
    saves.save(world, "tiers")
    loaded = saves.load("tiers", c).world
    assert loaded.lod == world.lod and _tiers(loaded) == before


def test_a_world_with_no_lod_record_is_all_near(content):
    world, c = _world(content)
    world.lod = None
    assert set(_tiers(world).values()) == {1}


def test_the_config_checks_refuse_a_bad_lod_block(content):
    from worldgod import places
    for bad, word in (({"focus": "everyone"}, "focus"), ({"near_steps": -1}, "near_steps"), ({"far_every": 100}, "far_every"),
                      ({"focus_regions": ["nowhere"]}, "nowhere"), ({"speed": 3}, "speed")):
        c = copy.deepcopy(content)
        c.config["lod"] = {**c.config["lod"], **bad}
        assert any(word in line for line in places.places_problems(c)), bad
