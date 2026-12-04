"""The data model of the location model (docs/LOCATION_MODEL.md, section 3), before any place is built: the new classes
and fields exist with safe defaults, and the position checks hold or fire as the design says."""
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.invariants import check_invariants, position_problems
from worldgod.model import Feature, NPC, Place, Site, Trip

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "location-model")


def test_a_new_person_is_nowhere_in_particular():
    person = NPC(id="x", name="X", faction=None, region="capital", archetype="villager", protected=False)
    assert (person.zone, person.site, person.place) == ("", "", "")
    assert (person.home, person.home_kind, person.workplace) == ("", "", "")
    assert person.trip is None and person.asleep_until == -1 and person.met is None and person.wild_kind == ""


def test_the_new_classes_hold_what_the_design_says():
    site = Site(id="settlement:a-b", kind="settlement", name="B", zone="z1-1", ref="a-b", size="town")
    assert site.places == [] and site.feature == ""
    place = Place(id="settlement:a-b/gate-1", site=site.id, kind="gate", name="The Gate")
    river = Feature(id="river:1", kind="river", name="Axis", title="Axis River", zones=["z1-1"], course=["z1-1"],
                    anchor="z1-1", terrain="river")
    trip = Trip(legs=[["walk", place.id, 2]], ready=5, dest={"type": "place", "id": place.id}, started=3)
    assert river.course == ["z1-1"] and trip.legs[0][2] == 2


def test_a_built_world_has_named_land_and_places(world):
    assert world.sites and world.places and world.graves == {}  # the places are built at world build (T5)
    assert world.features  # the land is named at build (T4)
    assert world.next_character == 0 and world.place_index is None
    assert all(g.place for g in world.guilds.values()) and all(t.place for t in world.temples.values())


def test_a_world_with_no_positions_passes_the_position_checks(world):
    assert position_problems(world) == []
    assert [p for p in check_invariants(world) if "stands" in p] == []


def test_a_zone_that_does_not_exist_is_flagged(world):
    person = next(iter(world.npcs.values()))
    person.zone = "z99-99"
    assert any("does not exist" in p for p in position_problems(world))


def test_a_person_must_stand_in_their_own_region(world):
    person = next(n for n in world.npcs.values() if n.region == "capital")
    other = next(z for z in world.zones.values() if z.region != "capital")
    person.zone = other.id
    assert any("is in region capital but stands in" in p for p in position_problems(world))
    person.zone = world.regions["capital"].zones[0]
    assert position_problems(world) == []


def test_sites_and_places_are_checked_when_they_are_used(world):
    person = next(n for n in world.npcs.values() if n.region == "capital")
    zone = world.regions["capital"].zones[0]
    person.zone = zone
    person.site = "settlement:nowhere"
    assert any("site that does not exist" in p for p in position_problems(world))

    world.sites["settlement:here"] = Site(id="settlement:here", kind="settlement", name="Here", zone=zone)
    person.site = "settlement:here"
    assert any("in no place" in p for p in position_problems(world))

    person.place = "settlement:here/gate-1"
    assert any("is not in settlement:here" in p for p in position_problems(world))
    world.places["settlement:here/gate-1"] = Place(id="settlement:here/gate-1", site="settlement:here", kind="gate", name="Gate")
    assert position_problems(world) == []

    person.site, person.place = "", "settlement:here/gate-1"
    assert any("no site" in p for p in position_problems(world))


def test_a_virtual_home_must_belong_to_a_living_owner_in_that_site(world):
    person = next(n for n in world.npcs.values() if n.region == "capital")
    owner = next(n for n in world.npcs.values() if n.region == "capital" and n.id != person.id)
    zone = world.regions["capital"].zones[0]
    world.sites["settlement:here"] = Site(id="settlement:here", kind="settlement", name="Here", zone=zone)
    person.zone, person.site = zone, "settlement:here"
    person.place = f"settlement:here/home:{owner.id}"
    assert any("not a home of" in p for p in position_problems(world))  # the owner does not live here yet
    owner.home = "settlement:here"
    assert position_problems(world) == []
    person.place = "settlement:here/home:nobody"
    assert any("not a home of" in p for p in position_problems(world))
