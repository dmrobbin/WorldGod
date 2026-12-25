"""What the page is told about the player's own character: their numbers and where they are (worldgod.playerview)."""
from pathlib import Path

import pytest

from worldgod import creation, locations, playerview, session, travel

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"


@pytest.fixture
def started():
    session.start(CONTENT_DIR, "player-view", "none")
    session._state["characters"].clear()
    classes = creation.options(session.current()[1])["classes"]
    session.create_character("p1", {"name": "Tess", "classes": [classes[0]["id"]]})
    world, content = session.current()
    yield world, content, world.npcs[session._state["characters"]["p1"]]
    session._state["characters"].clear()


def test_the_view_carries_all_of_the_characters_own_numbers(started):
    world, content, hero = started
    n = session.player_view("p1")["numbers"]
    assert set(n) == {"level", "class", "species", "rank", "power", "coin", "pack", "consumables", "rank_next", "conditions", "hp", "mp", "xp", "stats", "combat"}
    assert n["level"] == hero.level and n["class"] == hero.cls and n["rank"] == "F" and n["coin"] == round(hero.wealth, 1)
    assert n["hp"]["now"] == n["hp"]["max"] > 0  # a fresh character is unhurt
    assert set(n["mp"]) == {"now", "max", "reserved"} and n["mp"]["now"] <= n["mp"]["max"]
    assert set(n["stats"]) == {"STR", "DEX", "CON", "INT", "WIS", "CHA"}
    assert all(set(v) == {"base", "effective", "grade", "rate"} and v["effective"] >= 0 for v in n["stats"].values())   # grade and rate: the stat's growth (F to A)
    assert {"attack", "armour", "ward", "speed", "might", "dodge", "crit_chance", "crit_damage", "resist"} == set(n["combat"])
    assert n["combat"]["attack"] > 0 and n["combat"]["speed"] > 0 and isinstance(n["combat"]["resist"], dict)


def test_experience_is_shown_as_where_they_are_and_what_is_left_to_the_next_level(started):
    world, content, hero = started
    from worldgod.character import xp_to_reach
    cfg = content.config["character"]
    hero.xp = xp_to_reach(hero.level, cfg) + 5.0
    xp = playerview.numbers(world, content, hero)["xp"]
    assert xp["now"] == round(hero.xp, 1) and xp["level_start"] == round(xp_to_reach(hero.level, cfg), 1)
    assert xp["next"] == round(xp_to_reach(hero.level + 1, cfg), 1) and xp["to_next"] == round(xp["next"] - xp["now"], 1)
    assert 0 < xp["share"] < 1
    hero.level = cfg["max_level"]
    top = playerview.numbers(world, content, hero)["xp"]
    assert top["next"] is None and top["to_next"] is None and top["share"] is None


def test_hurt_and_spent_numbers_show_as_they_are(started):
    world, content, hero = started
    hero.hp, hero.mp = 3.0, 0.0
    n = playerview.numbers(world, content, hero)
    assert n["hp"]["now"] == 3.0 and n["hp"]["max"] > 3.0 and n["mp"]["now"] == 0.0


def test_the_view_says_where_the_character_is_and_what_is_around(started):
    world, content, hero = started
    loc = session.player_view("p1")["location"]
    assert set(loc) == {"time", "region", "zone", "site", "place", "trail", "map", "here", "crowd", "exits", "actions", "trip", "shift", "party", "asleep"}
    assert loc["region"]["id"] == "capital" and loc["site"]["id"] == CAPITAL and loc["site"]["size"] == "city"
    assert loc["place"]["kind"] == "square" and loc["place"]["open"] is True and loc["place"]["home"] is False
    assert loc["time"]["label"].startswith("Day 1") and loc["trip"] is None and loc["asleep"] is None
    assert {"places", "homes", "zones", "sites"} == set(loc["exits"]) and loc["exits"]["places"]
    assert isinstance(loc["crowd"], int) and all({"id", "name", "role", "known", "look", "services"} == set(p) for p in loc["here"])


def test_the_people_with_a_trade_here_are_named_with_what_they_offer_and_the_rest_are_a_crowd(started):
    world, content, hero = started
    smithy = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "smithy" and any(n.workplace == p for n in world.npcs.values()))
    world.cycle = 90
    locations.settle(world, content)
    locations.put(world, hero, CAPITAL, smithy)
    loc = playerview.location(world, content, hero, world.cycle)
    smiths = [p for p in loc["here"] if p["services"]]
    assert smiths and smiths[0]["services"][0]["id"] == "enhance_gear" and smiths[0]["services"][0]["label"] == "Improve gear"
    assert smiths[0]["services"][0]["action"] == "commission_enhance" and smiths[0]["services"][0]["provider_kind"] == "smith_in_region"
    assert all({"id", "label", "action", "provider_kind", "price", "time"} == set(sv) for p in loc["here"] for sv in p["services"])  # price and time: T1
    assert loc["place"]["kind"] == "smithy" and loc["place"]["opens"] == 8 and loc["place"]["closes"] == 18


def test_a_crowd_is_counted_not_listed(started):
    world, content, hero = started
    world.cycle = 120
    locations.settle(world, content)
    locations.put(world, hero, CAPITAL, locations.first_place(world, world.sites[CAPITAL], "square"))
    loc = playerview.location(world, content, hero, world.cycle)
    assert loc["crowd"] > 20 and len(loc["here"]) < loc["crowd"]


def test_the_exits_list_only_the_sites_the_character_knows(started):
    world, content, hero = started
    sites = {s["id"] for s in session.player_view("p1")["location"]["exits"]["sites"]}
    assert "settlement:capital-millbrook" in sites  # a settlement of their own region
    assert "settlement:thornpass-thornpass" not in sites and "settlement:lowmere-lowmere" not in sites
    hero.known_sites = (hero.known_sites or []) + ["settlement:lowmere-lowmere"]  # heard of, or been to
    assert "settlement:lowmere-lowmere" in {s["id"] for s in playerview.location(world, content, hero, world.cycle)["exits"]["sites"]}
    full = {s["id"] for s in travel.exits(world, content, hero)["sites"]}
    assert "settlement:thornpass-thornpass" in full  # the engine can still route there; the page is only told of what is known


def test_a_dungeon_that_word_has_reached_is_known(started):
    world, content, hero = started
    from worldgod import gods
    made = gods.god_acts(world, content, content.config["dungeons"]["build_interval"])[0]
    made.known = ["capital"]
    assert f"dungeon:{made.id}" in {s["id"] for s in playerview.location(world, content, hero, world.cycle)["exits"]["sites"]}
    made.known = ["thornpass"]
    assert f"dungeon:{made.id}" not in {s["id"] for s in playerview.location(world, content, hero, world.cycle)["exits"]["sites"]}


def test_the_sleep_and_wait_offers_follow_where_the_character_is(started):
    world, content, hero = started
    world.cycle = 200
    loc = playerview.location(world, content, hero, 200)
    assert loc["actions"]["sleep"]["available"] is False and loc["actions"]["sleep"]["why_not"]
    waits = loc["actions"]["wait"]["until"]
    assert {"hour": 6, "label": "until morning", "beats": 100, "places": [], "time": {"kind": "timed", "beats": 100, "label": "10 h"}, "group": "clock", "id": "morning"} in waits
    assert any(w["label"].startswith("until the ") and w["label"].endswith("opens") for w in waits)  # the shut shops of the site
    assert [w["beats"] for w in waits] == sorted(w["beats"] for w in waits)
    inn = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "inn" and any(n.workplace == p for n in world.npcs.values()))
    locations.put(world, hero, CAPITAL, inn)
    hero.wealth = 20.0
    sleep = playerview.location(world, content, hero, 200)["actions"]["sleep"]
    assert {k: sleep[k] for k in ("available", "at", "fee", "wakes", "why_not", "missing", "next_step")} == {
        "available": True, "at": ["inn"], "fee": 1.0, "wakes": "06:00", "why_not": "", "missing": [], "next_step": None}
    assert sleep["time"]["kind"] == "timed" and sleep["time"]["beats"] == 99


def test_a_trip_and_a_sleeper_show_in_the_view(started):
    world, content, hero = started
    travel.start_move(world, content, hero, {"type": "site", "id": "settlement:capital-millbrook"}, world.cycle)
    loc = playerview.location(world, content, hero, world.cycle)
    assert loc["trip"]["dest"] == {"type": "site", "id": "settlement:capital-millbrook"} and loc["trip"]["beats_left"] == sum(leg[2] for leg in hero.trip.legs) and loc["trip"]["legs_left"] == len(hero.trip.legs)
    assert loc["exits"] == {}  # on a trip there is nothing to choose
    hero.trip = None
    hero.asleep_until = 300
    assert playerview.location(world, content, hero, 250)["asleep"] == {"until": "06:00", "beats_left": 50}


def test_a_home_is_in_the_view_as_a_drawn_place(started):
    world, content, hero = started
    owner = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.home == CAPITAL and n.home_kind)
    locations.put(world, hero, CAPITAL, locations.home_place_id(owner))
    owner.place, owner.site, owner.zone = locations.home_place_id(owner), CAPITAL, hero.zone
    place = playerview.location(world, content, hero, world.cycle)["place"]
    assert place["home"] is True and place["kind"] == "home" and place["owner"]["id"] == owner.id and place["description"]


def test_a_world_with_no_places_gives_no_location_block():
    session.start(CONTENT_DIR, "no-places", "none")
    world, content = session.current()
    world.sites.clear()
    session._state["characters"].clear()
    classes = creation.options(content)["classes"]
    session.create_character("p1", {"name": "Tess", "classes": [classes[0]["id"]]})
    view = session.player_view("p1")
    assert view["location"] is None and view["numbers"]["hp"]["max"] > 0


def test_a_wait_offer_names_what_opens_then_and_the_place_asked_about_comes_first(started):
    world, content, hero = started
    world.cycle = 200  # 20:00: every day shop is shut until 08:00, the fields until 07:00
    kinds = {world.places[p].kind for p in world.sites[CAPITAL].places}
    assert {"smithy", "market"} <= kinds
    waits = {w["hour"]: w for w in playerview.location(world, content, hero, 200)["actions"]["wait"]["until"]}
    assert waits[7]["label"] == "until the fields opens" and waits[8]["label"].startswith("until the ")
    assert "smithy" in waits[8]["label"] and waits[8]["label"].endswith(" open"), waits[8]["label"]  # several shops open together
    assert all(world.places[p].kind != "gate" for w in waits.values() for p in w["places"])
    smithy = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "smithy")
    asked = {w["hour"]: w for w in playerview.location(world, content, hero, 200, about=smithy)["actions"]["wait"]["until"]}
    assert asked[8]["label"] == "until the smithy opens" and asked[8]["places"][0] == smithy
    assert asked[8]["beats"] == 120 == waits[8]["beats"]


def test_a_shut_place_in_the_exits_says_when_it_opens(started):
    world, content, hero = started
    world.cycle = 200
    places = {p["kind"]: p for p in travel.exits(world, content, hero)["places"]}
    assert places["smithy"]["open"] is False and places["smithy"]["opens"] == 8 and places["smithy"]["opens_in"] == 120
    assert places["gate"]["open"] is True and places["gate"]["opens_in"] is None


def test_each_place_in_town_lists_what_it_offers_with_who_and_whether_it_is_open(started):
    world, content, hero = started
    square = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "square")
    smithy = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "smithy" and any(n.workplace == p for n in world.npcs.values()))
    world.cycle = 90  # nine in the morning: the smithy is open
    locations.settle(world, content)
    locations.put(world, hero, CAPITAL, square)
    places = {p["id"]: p for p in playerview.location(world, content, hero, world.cycle)["exits"]["places"]}
    assert set(places[smithy]) >= {"services"}
    gear = next(sv for sv in places[smithy]["services"] if sv["id"] == "enhance_gear")
    assert gear["label"] == "Improve gear" and gear["action"] == "commission_enhance" and gear["open"] is True
    assert gear["provider"]["id"] in world.npcs and gear["provider"]["name"] == world.npcs[gear["provider"]["id"]].name
    assert gear["present"] is (world.npcs[gear["provider"]["id"]].place == smithy)
    from worldgod.gear import enhance_cost
    assert gear["price"]["coin"] == pytest.approx(enhance_cost(content, 0, world, world.npcs[gear["provider"]["id"]]))  # this smith's price (their skills take a share off)
    assert gear["price"]["label"].endswith("ready in about 3 h") and gear["time"]["label"] == "No time passes"
    assert all(isinstance(p["services"], list) for p in places.values())  # [] where a place offers nothing
    assert len({sv["id"] for sv in places[smithy]["services"]}) == len(places[smithy]["services"])  # one row per service
    world.cycle = 50  # five in the morning: the same place, shut
    locations.settle(world, content)
    shut = {p["id"]: p for p in playerview.location(world, content, hero, world.cycle)["exits"]["places"]}
    assert next(sv for sv in shut[smithy]["services"] if sv["id"] == "enhance_gear")["open"] is False
