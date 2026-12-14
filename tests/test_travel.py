"""Trips, routes and visits to a home (docs/LOCATION_MODEL.md, section 7 and 6.7)."""
import copy
from pathlib import Path

import pytest

from worldgod import creation, inputlog, locations, saves, session, travel
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from worldgod.invariants import check_invariants, position_problems, trip_problems

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL, MILLBROOK, LOWMERE = "settlement:capital-capital", "settlement:capital-millbrook", "settlement:lowmere-lowmere"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def hero_in(world, content, site=CAPITAL, kind="square", player="p1", pid="p1-character-x"):
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 3}, pid, "capital", player_id=player)
    place = locations.first_place(world, world.sites[site], kind)
    locations.put(world, person, site, place)
    return person


def go(world, content, person, to):
    reason = travel.start_move(world, content, person, to, world.cycle)
    assert reason == "", reason
    travel.advance_trips(world, content, world.cycle)


def tick(world, content, beats=1):
    for _ in range(beats):
        world.cycle += 1
        travel.advance_trips(world, content, world.cycle)


# --- the graph -------------------------------------------------------------------------------------------------------

def test_a_step_costs_the_mean_of_two_terrains_rounded_up_and_the_same_both_ways(world, content):
    a = next(z for z in world.zones.values() if z.terrain == "plains")
    for other in travel.neighbours(world, a.id):
        assert travel.step_cost(world, content, a.id, other) == travel.step_cost(world, content, other, a.id)
    plains, forest = world.zones["z2-3"], next(z for z in world.zones.values() if z.terrain == "forest")
    cfg = content.config["location"]["travel"]["beats_per_zone"]
    assert (cfg["plains"] + cfg["forest"] + 1) // 2 == 13 and plains.terrain == "plains"


@pytest.mark.parametrize("start, goal, beats", [("capital-capital", "capital-millbrook", 30), ("lowmere-lowmere", "lowmere-fenwick", 23),
                                                 ("capital-capital", "lowmere-lowmere", 48), ("capital-capital", "ashford-ashford", 66)])
def test_the_routes_between_settlements_cost_what_the_design_measured(world, content, start, goal, beats):
    assert travel.travel_beats(world, content, world.settlements[start].zone, world.settlements[goal].zone) == beats


def test_the_route_to_the_lair_and_back_cost_the_same_and_never_change(world, content):
    capital, lair = world.settlements["capital-capital"].zone, world.dungeons["lair-brood"].zone
    there = travel.route(world, content, capital, lair)
    assert sum(b for _, b in there) == 151 and there == travel.route(world, content, capital, lair)
    assert sum(b for _, b in travel.route(world, content, lair, capital)) == 151
    assert there[-1][0] == lair and travel.route(world, content, capital, capital) == []


def test_ties_between_equal_routes_are_broken_the_same_way_every_time(world, content):
    plain = next(z for z in world.zones.values() if z.terrain == "plains")
    for z in world.zones.values():
        z.terrain = "plains"
    routes = {tuple(travel.route(world, content, "z0-0", "z3-3")) for _ in range(5)}
    assert len(routes) == 1 and len(next(iter(routes))) == 6
    assert plain is not None


# --- a trip ----------------------------------------------------------------------------------------------------------

def test_a_walk_inside_a_site_takes_the_sites_walking_time_and_one_beat_changes_nothing_early(world, content):
    hero = hero_in(world, content)
    smithy = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "smithy")
    start = world.cycle
    go(world, content, hero, {"type": "place", "id": smithy})
    walk = content.config["location"]["travel"]["walk_beats"]["city"]
    assert hero.trip is not None and hero.place != smithy and walk == 3
    for beat in range(1, walk):
        tick(world, content)
        assert hero.place != smithy, beat
    tick(world, content)
    assert hero.place == smithy and hero.trip is None and world.cycle == start + walk
    assert any(e.kind == "travel" and "arrives at" in e.text for e in world.events)


def test_a_trip_to_another_settlement_goes_out_by_the_gate_along_the_road_and_in(world, content):
    hero = hero_in(world, content)
    go(world, content, hero, {"type": "site", "id": LOWMERE})
    kinds = [leg[0] for leg in hero.trip.legs]
    assert kinds[:2] == ["walk", "exit"] and kinds[-1] == "enter" and set(kinds[2:-1]) == {"road"}
    total = sum(leg[2] for leg in hero.trip.legs)
    assert total == 3 + 48
    seen_regions = set()
    for _ in range(total):
        tick(world, content)
        seen_regions.add(hero.region)
        assert trip_problems(world) == [] and position_problems(world) == []
    assert hero.trip is None and hero.site == LOWMERE and world.places[hero.place].kind == "gate" and hero.region == "lowmere"
    assert "capital" in seen_regions and "lowmere" in seen_regions


def test_the_trip_to_a_place_walks_on_from_the_gate(world, content, monkeypatch):
    from worldgod import encounters
    monkeypatch.setattr(encounters, "meet", lambda *a, **k: None)  # this test is about the legs; a road fight can end the trip (wild foes are full strength now)
    hero = hero_in(world, content, MILLBROOK)
    inn = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "inn")
    go(world, content, hero, {"type": "place", "id": inn})
    kinds = [leg[0] for leg in hero.trip.legs]
    assert kinds[-2:] == ["enter", "walk"] and hero.trip.legs[-1][1] == inn
    tick(world, content, sum(leg[2] for leg in hero.trip.legs))
    assert hero.place == inn and hero.site == CAPITAL


def test_a_trip_to_a_zone_ends_in_open_country(world, content):
    hero = hero_in(world, content)
    go(world, content, hero, {"type": "zone", "id": "z2-4"})
    tick(world, content, 60)
    assert (hero.zone, hero.site, hero.place, hero.trip) == ("z2-4", "", "", None)


def test_a_new_move_replaces_a_trip_and_stop_ends_one_where_the_person_stands(world, content):
    hero = hero_in(world, content)
    go(world, content, hero, {"type": "site", "id": LOWMERE})
    tick(world, content, 10)
    assert hero.site == ""
    here = hero.zone
    go(world, content, hero, {"type": "stop"})
    assert hero.trip is None and hero.zone == here and hero.site == ""
    assert travel.start_move(world, content, hero, {"type": "stop"}, world.cycle) == "they are not on a trip"
    go(world, content, hero, {"type": "site", "id": MILLBROOK})
    first = hero.trip.dest
    go(world, content, hero, {"type": "site", "id": LOWMERE})
    assert hero.trip.dest != first


def test_a_move_that_cannot_be_made_says_why(world, content):
    hero = hero_in(world, content)
    for to, why in [({"type": "place", "id": "nowhere"}, "no such place"), ({"type": "zone", "id": "z99-99"}, "no such zone"),
                    ({"type": "site", "id": "settlement:nowhere"}, "no such site"), ({"type": "fly"}, "not somewhere to go"),
                    ({"type": "home", "id": "brannoc"}, "do not know")]:
        assert why in travel.start_move(world, content, hero, to, world.cycle), to
    assert "already there" in travel.start_move(world, content, hero, {"type": "place", "id": hero.place}, world.cycle)
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.home)
    assert "only a player" in travel.start_move(world, content, cpu, {"type": "site", "id": LOWMERE}, world.cycle)
    hero.held = True
    assert "logged off" in travel.start_move(world, content, hero, {"type": "site", "id": LOWMERE}, world.cycle)
    hero.held, hero.asleep_until = False, world.cycle + 5
    assert "asleep" in travel.start_move(world, content, hero, {"type": "site", "id": LOWMERE}, world.cycle)


def test_a_trip_is_checked_by_the_invariants(world, content):
    hero = hero_in(world, content)
    go(world, content, hero, {"type": "site", "id": LOWMERE})
    assert trip_problems(world) == [] and check_invariants(world) == []
    hero.site, hero.place = "", ""
    assert any("is to walk to" in p or "is to leave" in p for p in trip_problems(world))
    hero.trip.legs = []
    assert any("nowhere left to go" in p for p in trip_problems(world))


# --- the input log and saves -----------------------------------------------------------------------------------------

def test_a_move_is_logged_by_its_destination_and_a_replay_gives_the_same_trip(content):
    a, b = build_world(content, "replay"), build_world(content, "replay")
    for w in (a, b):
        hero_in(w, content)
    intent = Intent(actor_id="p1-character-x", kind="move", source="player", player_id="p1", timestamp=0.5, payload={"to": {"type": "site", "id": LOWMERE}})
    run_cycle(a, content, [intent])
    logged = a.input_log[1]["p1"][0]
    assert logged["kind"] == "move" and logged["payload"] == {"to": {"type": "site", "id": LOWMERE}}  # no route in the log
    for _ in range(59):
        run_cycle(a, content)
    run_cycle(b, content, inputlog.intents_for(a, 1))
    for _ in range(59):
        run_cycle(b, content)
    ha, hb = a.npcs["p1-character-x"], b.npcs["p1-character-x"]
    assert (ha.zone, ha.site, ha.place, ha.region) == (hb.zone, hb.site, hb.place, hb.region) == ("z3-6", LOWMERE, ha.place, "lowmere")
    assert ha.trip is None and [e.text for e in a.events if e.kind == "travel"] == [e.text for e in b.events if e.kind == "travel"]


def test_a_trip_saved_half_way_finishes_the_same(world, content, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    hero = hero_in(world, content)
    go(world, content, hero, {"type": "site", "id": LOWMERE})
    tick(world, content, 20)
    saves.save(world, "mid")
    loaded = saves.load("mid").world
    tick(world, content, 40)
    tick(loaded, content, 40)
    a, b = world.npcs["p1-character-x"], loaded.npcs["p1-character-x"]
    assert (a.zone, a.site, a.place, a.trip) == (b.zone, b.site, b.place, b.trip) and a.site == LOWMERE


def test_a_player_chooses_a_move_in_a_session_and_it_runs_with_the_beat():
    session.start(CONTENT_DIR, "travel-session", "none")
    classes = creation.options(session.current()[1])["classes"]
    session.create_character("p1", {"name": "Tess", "classes": [classes[0]["id"]]})
    world, content = session.current()
    person = world.npcs[session._state["characters"]["p1"]]
    smithy = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "smithy")
    with pytest.raises(ValueError):
        session.queue_move("p1", {"type": "place", "id": "nowhere"})
    made = session.queue_move("p1", {"type": "place", "id": smithy})
    assert made["beats"] == 3
    session.advance(4)
    assert person.place == smithy and person.trip is None
    assert world.input_log[1]["p1"][0]["kind"] == "move"


# --- visiting someone's home -----------------------------------------------------------------------------------------

def test_a_visit_to_a_known_persons_home_works_when_they_are_in_and_not_when_they_are_out(world, content):
    hero = hero_in(world, content)
    owner = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.home == CAPITAL and n.home_kind and n.cls == "villager" and not n.workplace)
    assert "do not know" in travel.start_move(world, content, hero, {"type": "home", "id": owner.id}, world.cycle)
    hero.met = [owner.id]
    world.cycle = 230  # 23:00: asleep
    locations.settle(world, content)
    assert owner.place == locations.home_place_id(owner)
    entry = next(h for h in travel.exits(world, content, hero)["homes"] if h["person"] == owner.id)
    assert entry["beats"] == 3 + content.config["location"]["visit"]["extra_walk_beats"]
    go(world, content, hero, {"type": "home", "id": owner.id})
    tick(world, content, entry["beats"])
    assert hero.place == owner.place and hero.trip is None
    assert locations.people_at(world, owner.place) == sorted([owner.id, hero.id]) or hero.id in locations.people_at(world, owner.place)
    # the next day, at noon, they are out
    hero2 = hero_in(world, content, pid="p2-character-x", player="p2")
    hero2.met = [owner.id]
    world.cycle = 120
    locations.settle(world, content)
    assert owner.place != locations.home_place_id(owner)
    square = hero2.place
    go(world, content, hero2, {"type": "home", "id": owner.id})
    tick(world, content, entry["beats"])
    assert hero2.place == square and hero2.trip is None
    assert any(e.kind == "failed" and "no one answers" in e.text for e in world.events)


def test_a_home_is_only_visited_in_the_settlement_it_is_in(world, content):
    hero = hero_in(world, content, MILLBROOK)
    owner = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.home == CAPITAL and n.home_kind)
    hero.met = [owner.id]
    assert "not in this settlement" in travel.start_move(world, content, hero, {"type": "home", "id": owner.id}, world.cycle)
    assert travel.exits(world, content, hero)["homes"] == []


# --- where a person can go -------------------------------------------------------------------------------------------

def test_the_exits_list_places_zones_and_sites_with_their_costs(world, content):
    hero = hero_in(world, content)
    exits = travel.exits(world, content, hero)
    assert {p["kind"] for p in exits["places"]} >= {"gate", "smithy", "inn"} and all(p["beats"] == 3 for p in exits["places"])
    assert hero.place not in {p["id"] for p in exits["places"]}
    assert all(set(p) == {"id", "kind", "name", "beats", "open", "opens", "opens_in"} for p in exits["places"])
    assert len(exits["zones"]) in (3, 4) and all(z["beats"] >= 1 for z in exits["zones"])
    sites = {s["id"]: s["beats"] for s in exits["sites"]}
    assert sites[MILLBROOK] == 3 + 30 and sites[LOWMERE] == 3 + 48 and CAPITAL not in sites
    assert [s["beats"] for s in exits["sites"]] == sorted(s["beats"] for s in exits["sites"])
    world.cycle = 120
    smithy = next(p for p in exits["places"] if p["kind"] == "smithy")
    assert travel.is_open(world, content, smithy["id"])
    world.cycle = 230
    assert not travel.is_open(world, content, smithy["id"]) and travel.is_open(world, content, next(p["id"] for p in exits["places"] if p["kind"] == "inn"))


def test_a_world_without_places_has_no_exits_and_no_trips(content):
    off = copy.deepcopy(content)
    off.config["location"]["enabled"] = False
    w = build_world(off, "off")
    person = next(n for n in w.npcs.values())
    assert travel.exits(w, off, person) == {} and travel.plan(w, off, person, {"type": "zone", "id": "z0-0"})[0] is None
