"""Sites that come and go while the world runs (docs/LOCATION_MODEL.md, 6.4): dungeons, destroyed settlements and temples."""
import random
from pathlib import Path

import pytest

from worldgod import creation, dungeon_ops, gods, locations, succession
from worldgod.content import build_world, load_content
from worldgod.invariants import check_invariants, place_problems, position_problems
from worldgod.rules import apply_effects

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "site-life")


def _make_dungeon(world, content):
    made = gods.god_acts(world, content, content.config["dungeons"]["build_interval"])
    assert made, "the god made no dungeon in this world"
    return made[0]


def test_a_dungeon_made_at_run_time_is_a_site_with_a_mouth(world, content):
    dungeon = _make_dungeon(world, content)
    site = world.sites[f"dungeon:{dungeon.id}"]
    assert site.kind == "dungeon" and site.zone == dungeon.zone and site.ref == dungeon.id
    assert [world.places[p].kind for p in site.places] == ["mouth"] and world.zones[site.zone].dungeon == dungeon.id
    assert site.feature in ("", *world.features)
    assert place_problems(world) == [] and check_invariants(world) == []


def test_a_new_dungeon_site_does_not_change_the_sites_already_there(world, content):
    before = {k: (s.feature, tuple(s.places), s.name) for k, s in world.sites.items()}
    places_before = dict(world.places)
    dungeon = _make_dungeon(world, content)
    assert {k: (s.feature, tuple(s.places), s.name) for k, s in world.sites.items() if k in before} == before
    assert all(world.places[k] == v for k, v in places_before.items()) and f"dungeon:{dungeon.id}" in world.sites


def test_the_same_seed_makes_the_same_dungeon_site(content):
    a, b = build_world(content, "same"), build_world(content, "same")
    da, db = _make_dungeon(a, content), _make_dungeon(b, content)
    assert a.sites[f"dungeon:{da.id}"] == b.sites[f"dungeon:{db.id}"]
    assert {p: v for p, v in a.places.items() if p.startswith("dungeon:")} == {p: v for p, v in b.places.items() if p.startswith("dungeon:")}


def test_when_a_dungeon_ends_its_site_goes_and_people_at_the_mouth_are_in_open_country(world, content):
    dungeon = _make_dungeon(world, content)
    sid = f"dungeon:{dungeon.id}"
    mouth = world.sites[sid].places[0]
    cpu = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.cls == "villager" and n.region == world.zones[dungeon.zone].region)
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 3}, "p1-character-x", "capital", player_id="p1")
    for person in (cpu, hero):
        locations.put(world, person, sid, mouth)
    assert position_problems(world) == []
    dungeon_ops.collapse(world, dungeon, "it ends")
    assert sid not in world.sites and mouth not in world.places
    for person in (cpu, hero):
        assert (person.site, person.place, person.zone) == ("", "", dungeon.zone)
    assert place_problems(world) == [] and position_problems(world) == []


def test_a_dungeon_that_runs_out_of_time_loses_its_site_too(world, content):
    dungeon = _make_dungeon(world, content)
    dungeon.expires = world.cycle
    dungeon_ops.expire_due(world, world.cycle)
    assert f"dungeon:{dungeon.id}" not in world.sites and dungeon.status == "collapsed"


def test_the_permanent_lair_has_its_site_from_the_start_and_loses_it_when_cleared(world, content):
    lair = world.dungeons["lair-brood"]
    assert "dungeon:lair-brood" in world.sites
    dungeon_ops.collapse(world, lair, "cleared")
    assert "dungeon:lair-brood" not in world.sites and place_problems(world) == []


def test_a_destroyed_settlement_leaves_no_site_place_home_or_workplace(world, content, monkeypatch):
    spot = world.settlements["ashford-stonebridge"]
    sid = f"settlement:{spot.id}"
    places = set(world.sites[sid].places)
    residents = [n for n in world.npcs.values() if n.home == sid]
    workers = [n for n in world.npcs.values() if n.workplace in places]
    locations.settle(world, content)
    standing = [n for n in world.npcs.values() if n.site == sid]
    assert residents and standing
    monkeypatch.setattr(succession, "_closest", lambda *a, **k: None)  # no one is left to govern it
    succession._settlement_governors(world, world.npcs[spot.governor], world.cycle)
    assert spot.id not in world.settlements and sid not in world.sites and not (places & set(world.places))
    assert all(n.home == "" and n.workplace == "" for n in residents) and all(n.workplace not in places for n in workers)
    assert all(n.site == "" and n.place == "" for n in standing)
    assert place_problems(world) == [] and position_problems(world) == []
    locations.settle(world, content)  # the next pass gives them homes elsewhere in the region
    assert all(world.sites[n.home].kind == "settlement" and n.home != sid for n in residents if n.region == "ashford")
    assert position_problems(world) == [] and place_problems(world) == []


def test_a_temple_built_in_a_settled_region_gets_a_temple_place(world, content):
    before = len([p for p in world.places.values() if p.kind == "temple"])
    builder = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.faction == "crown" and n.region == "lowmere")
    result = apply_effects(content.actions["raise_temple"], builder, None, world, random.Random(1))
    temple = world.temples[result["built"]]
    assert world.places[temple.place].kind == "temple" and world.places[temple.place].site == "settlement:lowmere-lowmere"
    assert len([p for p in world.places.values() if p.kind == "temple"]) in (before, before + 1)
    assert place_problems(world) == []


def test_a_temple_built_where_there_is_no_settlement_is_a_lone_shrine_and_goes_when_it_is_torn_down(world, content):
    builder = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.faction == "brood" and n.region == "marrow")
    result = apply_effects(content.actions["raise_temple"], builder, None, world, random.Random(1))
    temple = world.temples[result["built"]]
    site = world.sites[f"landmark:{temple.id}"]
    assert site.kind == "landmark" and world.places[temple.place].kind == "shrine" and site.name == world.places[temple.place].name
    assert world.zones[site.zone].region == "marrow" and place_problems(world) == []
    keeper = next(iter(world.npcs.values()))
    locations.put(world, keeper, site.id, temple.place)
    temple.condition = 0.01
    destroyed = apply_effects({"label": "x", "effects": {"temple_damage": 1}}, builder, temple.id, world, random.Random(1))
    assert destroyed["destroyed"] == temple.id and temple.place == ""
    assert f"landmark:{temple.id}" not in world.sites and (keeper.site, keeper.place) == ("", "")
    assert place_problems(world) == []


def test_tearing_down_a_temple_in_a_settlement_keeps_the_place_for_the_next_one(world, content):
    temple = world.temples["capital_shrine"]
    place = temple.place
    temple.condition = 0.01
    builder = next(n for n in world.npcs.values() if n.faction == "crown")
    apply_effects({"label": "x", "effects": {"temple_damage": 1}}, builder, temple.id, world, random.Random(1))
    assert "capital_shrine" not in world.temples and place in world.places
    builder2 = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.faction == "crown" and n.region == "capital")
    result = apply_effects(content.actions["raise_temple"], builder2, None, world, random.Random(1))
    assert world.temples[result["built"]].place in world.places and place_problems(world) == []


def test_a_world_with_the_model_off_is_untouched(content):
    import copy
    off = copy.deepcopy(content)
    off.config["location"]["enabled"] = False
    w = build_world(off, "off")
    assert w.sites == {}
    gods.god_acts(w, off, off.config["dungeons"]["build_interval"])
    assert w.sites == {} and w.places == {}
