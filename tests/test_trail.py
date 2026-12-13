"""Navigation 2: the location trail. playerview.location carries "trail", where the character stands as a path (region, zone, town, place), each
level with the walk that takes them out to it (the engine's own plan and time) or None. The page draws it with Back; nothing here spends time."""
from pathlib import Path

import pytest

from test_sign_on_flow import PLAYER, _fresh, _halls
from worldgod import locations, session

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


@pytest.fixture
def newcomer():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _trail():
    return session.player_view(PLAYER)["location"]["trail"]


def _place_of(world, hero, kind):
    site = world.sites[hero.site]
    return next(pid for pid in site.places if world.places[pid].kind == kind)


def test_in_a_building_the_trail_runs_region_zone_town_place_and_the_town_leads_to_its_square(newcomer):
    world, content, hero = newcomer
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    trail = _trail()
    assert [t["kind"] for t in trail] == ["region", "zone", "town", "place"]
    assert [t["here"] for t in trail] == [False, False, False, True]
    town = trail[2]
    assert town["name"] == world.sites[hero.site].name and town["go"]["to"] == {"type": "place", "id": _place_of(world, hero, "square")}
    assert town["go"]["beats"] > 0 and town["go"]["time"]["label"]
    assert trail[1]["go"]["to"] == {"type": "zone", "id": hero.zone} and trail[1]["go"]["beats"] >= town["go"]["beats"]   # out through the gate
    assert trail[0]["go"] is None and trail[3]["go"] is None and trail[3]["name"] == hall.name


def test_at_the_square_the_town_has_no_walk_of_its_own_and_the_zone_still_leads_out(newcomer):
    world, content, hero = newcomer
    locations.put(world, hero, hero.site, _place_of(world, hero, "square"))
    trail = _trail()
    assert trail[-1]["kind"] == "place" and trail[-1]["here"]
    assert [t["go"] is None for t in trail if t["kind"] == "town"] == [True]
    assert [t["go"] is not None for t in trail if t["kind"] == "zone"] == [True]


def test_the_walks_on_the_trail_are_the_engines_walks_and_reading_it_changes_nothing(newcomer):
    world, content, hero = newcomer
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    cycle, place = world.cycle, hero.place
    town = next(t for t in _trail() if t["kind"] == "town")
    assert world.cycle == cycle and hero.place == place and hero.trip is None   # reading it moved nobody
    out = session.skip(PLAYER, {"beats": 12}, {"move": town["go"]["to"]})
    for _ in range(40):
        if out["stopped_because"] != "elapsed":
            break
        out = session.skip(PLAYER, {"beats": 12})
    assert hero.place == town["go"]["to"]["id"]
    assert world.cycle - cycle >= town["go"]["beats"]
    assert next(t for t in _trail() if t["kind"] == "town")["go"] is None       # now at the square: that level is here


def test_on_the_road_the_trail_offers_no_walks(newcomer):
    world, content, hero = newcomer
    far = session.player_view(PLAYER)["location"]["exits"]["zones"][0]
    session.skip(PLAYER, {"beats": 1}, {"move": {"type": "zone", "id": far["id"]}})
    if hero.trip is None:
        pytest.skip("the trip ended in one beat")
    assert all(t["go"] is None for t in _trail())


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_page_draws_the_trail_and_back_and_esc_only_closes_things():
    main, core = _src("screen_main.js"), _src("core.js")
    assert "loc.trail" in main and "data-trail-go" in main and "WG.moveTo(JSON.parse(b.dataset.trailGo)" in main
    assert 'id="mainWhere"' in _src("index.html") and "mainWhereTitle" not in _src("index.html")   # the Where card is the bar now
    # Esc closes one layer: an open dialog first (the browser's own cancel), and nothing walks the character
    assert "if (document.querySelector('dialog[open]')) return;" in core
    assert "moveTo" not in core and "trail" not in core
    # Esc in the Main search box clears it before it does anything else
    assert "e.key === 'Escape' && $('townSearch').value" in main
