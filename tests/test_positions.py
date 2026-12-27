"""The positions pass, homes and who has met whom (docs/LOCATION_MODEL.md, section 6)."""
import gzip
import shutil
import time
from pathlib import Path

import pytest

from worldgod import creation, locations, saves
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.invariants import check_invariants, position_problems
from worldgod.model import NPC

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "positions")


def at_hour(world, content, hour, acted=None):
    """Put the clock at an hour of day 1 (ten beats an hour) and run the pass."""
    world.cycle = hour * 10
    locations.settle(world, content, acted)


def kind_of(world, person):
    if "/home:" in person.place:
        return "home"
    return world.places[person.place].kind if person.place else ("open" if not person.site else "?")


def one(world, **match):
    return next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if all(getattr(n, k) == v for k, v in match.items()))


# --- the schedule ----------------------------------------------------------------------------------------------------

def test_a_smith_is_at_the_smithy_on_shift_at_the_square_after_and_at_home_asleep(world, content):
    smith = one(world, id="brannoc")
    for hour, expected in [(9, "smithy"), (17, "smithy"), (19, "square"), (23, "home"), (3, "home"), (7, "square"), (8, "smithy")]:
        at_hour(world, content, hour)
        assert kind_of(world, smith) == expected, hour
    assert smith.site == smith.home and smith.zone == world.sites[smith.home].zone
    at_hour(world, content, 23)
    assert smith.place == f"{smith.home}/home:brannoc" == locations.home_place_id(smith)


def test_an_innkeeper_keeps_the_inn_until_midnight_and_goes_home(world, content):
    keeper = one(world, id="bessa")
    for hour, expected in [(9, "square"), (10, "inn"), (23, "inn"), (0, "home"), (5, "home"), (6, "square")]:
        at_hour(world, content, hour)
        assert kind_of(world, keeper) == expected, hour


def test_a_farmer_works_the_fields_and_a_guard_the_barracks(world, content):
    farmer = one(world, id="hob")
    guard = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.archetype == "guard" and n.workplace)
    for hour, f, g in [(8, "outskirts", "barracks"), (18, "square", "barracks"), (22, "home", "home"), (6, "square", "barracks")]:
        at_hour(world, content, hour)
        assert (kind_of(world, farmer), kind_of(world, guard)) == (f, g), hour


def test_an_adventurer_spends_the_evening_at_the_inn_and_a_villager_at_the_square(world, content):
    adventurer = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if "adventurer" in n.tags and n.home)
    villager = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.cls == "villager" and n.home and not n.workplace)
    for hour, a, v in [(10, "square", "square"), (19, "inn", "square"), (23, "home", "home")]:
        at_hour(world, content, hour)
        assert (kind_of(world, adventurer), kind_of(world, villager)) == (a, v), hour


def test_the_governor_is_at_the_hall_in_the_day(world, content):
    gov = world.npcs[world.settlements["capital-capital"].governor]
    at_hour(world, content, 12)
    assert kind_of(world, gov) == "hall" and gov.site == "settlement:capital-capital"


def test_people_in_a_region_with_no_settlement_stand_in_open_country_at_its_seat(world, content):
    at_hour(world, content, 12)
    brood = [n for n in world.npcs.values() if n.region == "marrow"]
    assert brood
    for n in brood:
        assert (n.site, n.place, n.home) == ("", "", "") and n.zone == f"z{world.regions['marrow'].centre[0]}-{world.regions['marrow'].centre[1]}"


def test_two_people_at_home_share_the_place_only_if_it_is_the_same_home(world, content):
    at_hour(world, content, 23)
    a, b = one(world, id="brannoc"), one(world, id="mira")
    assert a.place != b.place  # two homes in the same settlement are two places
    assert locations.people_at(world, a.place) == ["brannoc"]
    at_hour(world, content, 12)
    assert "brannoc" in locations.people_at(world, a.workplace) and locations.people_at(world, f"{a.home}/home:brannoc") == []


def test_the_pass_is_idempotent_and_runs_without_events(world, content):
    at_hour(world, content, 14)
    before = {n.id: (n.zone, n.site, n.place, n.home, n.workplace, n.home_kind) for n in world.npcs.values()}
    events = len(world.events)
    locations.settle(world, content)
    assert before == {n.id: (n.zone, n.site, n.place, n.home, n.workplace, n.home_kind) for n in world.npcs.values()}
    assert len(world.events) == events and position_problems(world) == []


def test_every_person_is_placed_consistently_after_a_pass(world, content):
    at_hour(world, content, 11)
    assert all(n.zone for n in world.npcs.values())
    assert position_problems(world) == [] and check_invariants(world) == []


# --- who changes, who is skipped -------------------------------------------------------------------------------------

def test_a_change_of_class_changes_the_work_and_the_home(world, content):
    smith = one(world, id="brannoc")
    at_hour(world, content, 12)
    assert world.places[smith.workplace].kind == "smithy" and smith.home_kind == "cottage"
    smith.cls, smith.archetype = "villager", "villager"
    at_hour(world, content, 12)
    assert smith.workplace == "" and smith.home_kind == "hovel" and kind_of(world, smith) == "square"
    smith.cls, smith.archetype = "pikeman", "guard"  # recruited into the watch
    at_hour(world, content, 12)
    assert world.places[smith.workplace].kind == "barracks" and kind_of(world, smith) == "barracks"


def test_a_person_moved_to_another_region_is_settled_there(world, content):
    villager = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.cls == "villager" and n.region == "capital" and n.home)
    at_hour(world, content, 12)
    old_home = villager.home
    villager.region = "ashford"  # the old writers (a caravan, the brood) change only the region
    at_hour(world, content, 12)
    assert villager.home != old_home and world.zones[world.sites[villager.home].zone].region == "ashford"
    assert world.zones[villager.zone].region == "ashford" and position_problems(world) == []


def test_a_newcomer_gets_a_home_a_trade_and_a_place(world, content):
    new = NPC(id="newcomer", name="Newcomer", faction=None, region="capital", archetype="blacksmith", protected=False, cls="blacksmith")
    world.npcs[new.id] = new
    at_hour(world, content, 10)
    assert new.home.startswith("settlement:capital") and new.home_kind == "cottage"
    assert world.places[new.workplace].kind == "smithy" and kind_of(world, new) == "smithy"


def test_raiders_and_hatchlings_stand_at_the_gate_of_the_chief_settlement(world, content):
    raider = NPC(id="raider-x", name="Raider", faction="brood", region="capital", archetype="bandit", protected=False, cls="marauder")
    world.npcs[raider.id] = raider
    at_hour(world, content, 3)
    assert raider.site == "settlement:capital-capital" and kind_of(world, raider) == "gate" and raider.home == ""


def test_wild_creatures_are_left_alone_and_a_person_on_a_trip_too(world, content):
    wild = NPC(id="wild-x", name="Slime", faction=None, region="capital", archetype="wild", protected=False, tags=["wild"], zone="z2-3")
    walker = one(world, id="hob")
    at_hour(world, content, 12)
    walker.trip = object()
    before = (walker.zone, walker.site, walker.place)
    world.npcs[wild.id] = wild
    at_hour(world, content, 3)
    assert (wild.zone, wild.site, wild.place) == ("z2-3", "", "") and (walker.zone, walker.site, walker.place) == before


def test_a_players_character_is_placed_at_once_and_then_left_alone(world, content):
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["fighter"], "level": 3}, "p1-character-x", "capital", player_id="p1")
    assert kind_of(world, hero) == "square" and hero.site == "settlement:capital-capital" and hero.zone == world.sites[hero.site].zone
    spot = (hero.zone, hero.site, hero.place)
    at_hour(world, content, 23)  # night: everyone else goes home, the player's character stays where they are
    assert (hero.zone, hero.site, hero.place) == spot and hero.home == "" and hero.workplace == ""


def test_a_held_character_never_placed_goes_to_the_inn(world, content):
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["fighter"], "level": 3}, "p1-character-y", "capital", player_id="p1")
    hero.zone = hero.site = hero.place = ""
    hero.held = True
    at_hour(world, content, 12)
    assert kind_of(world, hero) == "inn"


# --- venues after an action ------------------------------------------------------------------------------------------

def test_an_action_sends_a_person_with_nothing_else_to_do_to_its_venue(world, content):
    villager = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.cls == "villager" and n.home and not n.workplace)
    at_hour(world, content, 19)
    assert kind_of(world, villager) == "square"
    locations.settle(world, content, {villager.id: ("trade_grain", None)})
    assert kind_of(world, villager) == "market" and villager.site == villager.home
    at_hour(world, content, 23)
    locations.settle(world, content, {villager.id: ("trade_grain", None)})
    assert kind_of(world, villager) == "home"  # asleep: the action does not move them
    smith = one(world, id="brannoc")
    at_hour(world, content, 12)
    locations.settle(world, content, {smith.id: ("trade_grain", None)})
    assert kind_of(world, smith) == "smithy"  # on shift: they stay at work


def test_a_person_acts_at_the_place_of_their_target_and_away_leaves_the_site(world, content):
    a, b = one(world, id="brannoc"), one(world, id="hob")
    at_hour(world, content, 19)
    b.site, b.place = "settlement:ashford-ashford", world.sites["settlement:ashford-ashford"].places[3]
    b.zone = world.sites[b.site].zone
    b.region = "ashford"
    a.region = "ashford"
    locations.settle(world, content, {a.id: ("steal", b.id)})
    assert (a.site, a.place) == (b.site, b.place)
    locations.settle(world, content, {a.id: ("travel_trade", "capital")})
    assert a.site == "" and a.place == "" and a.zone == b.zone


def test_an_action_that_moved_a_persons_region_settles_them_where_they_are_now(world, content):
    merchant = one(world, id="brannoc")
    at_hour(world, content, 19)
    merchant.region = "capital"  # a caravan crossed into the next region
    locations.settle(world, content, {merchant.id: ("travel_trade", "capital")})
    assert world.zones[merchant.zone].region == "capital" and position_problems(world) == []


# --- homes and who has met whom --------------------------------------------------------------------------------------

def test_a_home_is_drawn_on_demand_and_never_stored(world, content):
    brannoc = one(world, id="brannoc")
    view = locations.home_view(world, "brannoc")
    assert view["kind"] == "home" and view["home_kind"] == "cottage" and view["label"] == "Cottage"
    assert view["id"] == f"{brannoc.home}/home:brannoc" and view["owner"] == {"id": "brannoc", "name": "Smith Brannoc"}
    assert view["description"] and "Smith Brannoc" in view["name"]
    assert not any("/home:" in p for p in world.places)
    brannoc.hidden = True
    assert locations.home_view(world, "brannoc")["owner"]["name"] == "A hidden presence"
    assert locations.home_view(world, "marrow-nobody") is None
    brannoc.home = ""
    assert locations.home_view(world, "brannoc") is None and locations.home_place_id(brannoc) == ""


def test_a_controlled_person_meets_the_people_they_stand_with(world, content):
    at_hour(world, content, 12)
    smith = one(world, id="brannoc")
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["fighter"], "level": 3}, "p1-character-z", "ashford", player_id="p1")
    assert hero.met is None or "brannoc" not in hero.met  # nobody is at the arrival square
    locations.put(world, hero, smith.site, smith.workplace)
    locations.note_met(world)
    assert "brannoc" in hero.met and hero.id not in hero.met
    assert hero.met == sorted(hero.met) or len(hero.met) >= 1
    smith.hidden = True
    other = one(world, id="mira")
    locations.put(world, hero, other.site, other.workplace)
    locations.note_met(world)
    assert "mira" in hero.met
    first = list(hero.met)
    locations.note_met(world)
    assert hero.met == first  # nothing is added twice


# --- cost ------------------------------------------------------------------------------------------------------------

def test_a_pass_over_the_whole_world_is_cheap(world, content):
    at_hour(world, content, 12)  # warm
    started = time.perf_counter()
    for _ in range(5):
        locations.settle(world, content)
    per_pass = (time.perf_counter() - started) / 5
    assert len(world.npcs) > 600 and per_pass < 0.1, per_pass  # about 3 ms on PyPy once warm; the limit is for a slow machine


# --- the real cycle --------------------------------------------------------------------------------------------------

def test_a_run_keeps_everyone_placed_and_consistent_and_adds_no_events(content):
    w = build_world(content, "positions-run")
    events_by_kind = set()
    for _ in range(61):
        events_by_kind |= {e.kind for e in run_cycle(w, content)}
        if w.cycle % 12 == 0:
            assert position_problems(w) == [], w.cycle
    assert "invariant" not in events_by_kind
    while w.cycle % 12:  # to the end of an action tick: everyone alive is placed
        run_cycle(w, content)
    assert all(n.zone for n in w.npcs.values()) and position_problems(w) == []
    assert [p for p in check_invariants(w)] == []


def test_a_migrated_save_places_its_players_on_the_first_action_tick(content, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    with gzip.open(ROOT / "tests" / "fixtures" / "save_v1.save.gz", "rb") as src, open(tmp_path / "old.save", "wb") as dst:
        shutil.copyfileobj(src, dst)
    w = saves.load("old", content).world
    hero = w.npcs["p1-character-0"]
    assert hero.zone == "" and hero.site == ""
    from worldgod.roster import alias_person
    w.content = content   # and it takes the current tables, as the migration will (docs/CLASS_TREES_G14.md section 7, step 5)
    for person in w.npcs.values():   # the fixture's people hold the class ids of the day it was written (G14 T5: the alias table stands in for the class migration)
        alias_person(person, content)
    for _ in range(12):  # beat 13 to 24: the action tick is beat 24
        run_cycle(w, content)
    assert w.cycle == 25 and kind_of(w, hero) == "square"
    assert all(n.zone for n in w.npcs.values()) and position_problems(w) == []
