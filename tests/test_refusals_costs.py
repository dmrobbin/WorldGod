"""T1 of docs/TOWN_AND_TIME.md: a refusal says what is missing and what to do next, and every menu entry and service says what it
takes and costs. All of it is read-only."""
import copy
from pathlib import Path

import pytest

from worldgod import agents, costs, creation, locations, money, playerview
from worldgod.content import build_world, load_content, validate_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def _hero(world, content, coin=50.0):
    smith = world.npcs["brannoc"]
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 5,
                                                  "gear": creation.starting_kit(content, "swordsman")}, "p1-character-x", "ashford", player_id="p1")
    locations.put(world, hero, smith.home, smith.workplace)
    world.coin_minted += coin - hero.wealth
    hero.wealth = coin
    return smith, hero


def _setup(world, content, hour, coin=50.0):
    """The hero at the smithy at this hour of the day, with this much coin. Returns (smith, hero)."""
    world.cycle = hour * 10
    locations.settle(world, content)
    return _hero(world, content, coin)


def _entry(world, content, hero, action, target="any"):
    rows = [e for e in agents.player_menu(world, content, hero) if e["action"] == action and (target == "any" or e["target"] == target)]
    assert rows, f"no {action} entry on the menu"
    return rows[0]


def test_short_of_coin_says_how_much_and_offers_odd_jobs_here(world, content):
    smith, hero = _setup(world, content, 9)
    entry = _entry(world, content, hero, "commission_enhance", smith.id)
    assert not entry["eligible"] and entry["reason"] == "cannot afford the attempt"  # the old words stay
    coin = next(m for m in entry["missing"] if m["what"] == "coin")
    assert (coin["need"], coin["have"], coin["label"]) == (100, 50, "You have 50 of 100 coin")
    step = entry["next_step"]
    assert step["kind"] == "action" and step["action"] == "work" and step["target"] in work_employers(world, content, hero)
    assert step["label"].startswith("Earn it here: take odd jobs (4 h, about ") and step["time"]["label"] == "4 h"
    assert 14 <= step["cost"]["earns"] <= 26
    work_entry = _entry(world, content, hero, "work", step["target"])  # the step is something the menu can really queue
    assert work_entry["eligible"] and work_entry["missing"] == [] and work_entry["next_step"] is None


def work_employers(world, content, hero):
    from worldgod import work
    return work.employers(world, content, hero)


def test_a_commission_is_instant_and_says_its_price_and_when_it_is_ready(world, content):
    smith, hero = _setup(world, content, 9, coin=150.0)
    entry = _entry(world, content, hero, "commission_enhance", smith.id)
    assert entry["eligible"] and entry["missing"] == [] and entry["next_step"] is None
    assert entry["time"] == {"kind": "instant", "beats": 0, "label": "No time passes"}
    assert entry["cost"] == {"coin": 100, "earns": 0, "ready_in_beats": 30, "paid": "on_ready",
                             "label": "100 coin, paid when it's ready · ready in about 3 h"}
    shift = _entry(world, content, hero, "work", smith.id)
    assert shift["time"] == {"kind": "timed", "beats": 40, "label": "4 h"} and shift["cost"]["label"].startswith("about ")
    plain = _entry(world, content, hero, "patrol") if any(e["action"] == "patrol" for e in agents.player_menu(world, content, hero)) else None
    if plain:
        assert plain["time"]["kind"] == "timed" and plain["time"]["beats"] == costs.DEFAULT_BEATS and plain["cost"]["label"] == ""


def test_the_service_row_carries_the_price_and_the_time(world, content):
    smith, hero = _setup(world, content, 9)
    row = next(s for p in playerview.location(world, content, hero, world.cycle)["here"] for s in p["services"] if s["id"] == "enhance_gear")
    assert row["price"]["label"] == "100 coin, paid when it's ready · ready in about 3 h" and row["price"]["coin"] == 100
    assert row["time"]["label"] == "No time passes"


def test_in_the_wrong_place_the_step_is_to_walk_to_the_right_one(world, content):
    smith, hero = _setup(world, content, 9, coin=500.0)
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind == "square")
    locations.put(world, hero, hero.site, square)
    entry = _entry(world, content, hero, "commission_enhance", None)
    assert not entry["eligible"] and entry["missing"][0]["what"] == "here"
    step = entry["next_step"]
    assert step["kind"] == "move" and world.places[step["to"]["id"]].kind == "smithy" and step["beats"] > 0 and step["open"] is True
    assert "walk to the smithy" in step["label"]
    buy = [e for e in agents.player_menu(world, content, hero) if e["action"] == "buy_supplies"]
    if buy:  # a venue the character is not at: the missing place, and the way there
        assert buy[0]["missing"][0]["what"] == "place" and buy[0]["next_step"]["to"]["type"] == "place"


def test_too_late_for_a_shift_says_when_to_come_back(world, content):
    smith, hero = _setup(world, content, 17)
    entry = _entry(world, content, hero, "work", smith.id)
    assert not entry["eligible"] and any(m["what"] == "late" for m in entry["missing"])
    assert entry["next_step"]["kind"] == "wait" and entry["next_step"]["hour"] == 8 and entry["next_step"]["beats"] > 0
    assert "wait until 08:00" in entry["next_step"]["label"]


def test_a_shut_place_with_no_one_to_hire_points_to_where_odd_jobs_are(world, content):
    smith, hero = _setup(world, content, 9)
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind == "square")
    locations.put(world, hero, hero.site, square)
    entry = _entry(world, content, hero, "work", None)
    assert entry["missing"][0]["what"] == "hiring"
    assert entry["next_step"]["kind"] == "move" and world.places[entry["next_step"]["to"]["id"]].kind in ("smithy", "workshop", "inn", "market", "infirmary")


def test_a_refusal_with_no_remedy_still_says_what_is_wrong(world, content):
    smith, hero = _setup(world, content, 9, coin=500.0)
    for gear in [g for g in world.gear.values() if g.owner == hero.id]:
        gear.owner = None  # nothing to hand over
    entry = _entry(world, content, hero, "commission_enhance", smith.id)
    assert not entry["eligible"] and entry["missing"] == [{"what": "other", "label": "they have no gear to be enhanced"}]
    assert entry["next_step"] is None


def test_every_menu_entry_has_the_new_keys_and_building_it_changes_nothing(world, content):
    smith, hero = _setup(world, content, 9)
    agents.player_menu(world, content, hero)  # the first ask of a day sets that day's wage fund (work.fund_left), as it always did; ask once so it is set
    before = (world.cycle, money.total_coin(world), len(world.events), repr(sorted(world.__dict__.get("work_fund", {}).items())),
              {n.id: (n.wealth, n.place) for n in world.npcs.values()})
    menu = agents.player_menu(world, content, hero)
    after = (world.cycle, money.total_coin(world), len(world.events), repr(sorted(world.__dict__.get("work_fund", {}).items())),
             {n.id: (n.wealth, n.place) for n in world.npcs.values()})
    assert before == after
    assert menu == agents.player_menu(world, content, hero)  # and it answers the same twice
    for entry in menu:
        assert {"time", "cost", "missing", "next_step"} <= set(entry)
        assert entry["time"]["kind"] in costs.TIME_KINDS and set(entry["cost"]) == {"coin", "earns", "ready_in_beats", "paid", "label"}
        assert bool(entry["missing"]) == (not entry["eligible"])
        if entry["next_step"]:
            assert entry["next_step"]["kind"] in ("action", "move", "wait", "info") and entry["next_step"]["label"]


def test_durations_read_in_hours_and_minutes(content):
    assert [costs.duration_label(b, content) for b in (1, 3, 10, 15, 30, 40, 240)] == ["6 min", "18 min", "1 h", "1 h 30 min", "3 h", "4 h", "24 h"]
    assert costs.time_of(content, {})["beats"] == costs.DEFAULT_BEATS
    assert costs.time_of(content, {"time": {"kind": "timed", "beats": 5}})["label"] == "30 min"


def test_the_time_and_cost_declarations_are_checked(content):
    assert costs.time_problems(content) == []
    bad = copy.deepcopy(content)
    bad.actions["a1"] = {"time": {"kind": "soon"}}
    bad.actions["a2"] = {"time": {"kind": "instant", "beats": 3}}
    bad.actions["a3"] = {"time": {"beats": 0}}
    bad.actions["a4"] = {"time": {"beats_from": "location.nothing"}}
    bad.actions["a5"] = {"time": {"beats": 2, "beats_from": "location.work.shift_beats"}}
    bad.actions["a6"] = {"cost": {"coin": -1, "gold": 2}}
    bad.actions["a7"] = {"time": "4 h"}
    problems = " | ".join(costs.time_problems(bad))
    for aid in ("a1", "a2", "a3", "a4", "a5", "a6", "a7"):
        assert f"action {aid}:" in problems, aid
    ok = copy.deepcopy(content)
    ok.actions["flat"] = {"time": {"beats": 6}, "cost": {"coin": 5, "ready_in_beats": 12}}
    assert costs.time_problems(ok) == []


def test_a_flat_cost_in_yaml_prices_an_action_nothing_else_prices(world, content):
    smith, hero = _setup(world, content, 9)
    flat = copy.deepcopy(content)
    flat.actions["flat"] = {"label": "x", "time": {"kind": "instant"}, "cost": {"coin": 5, "ready_in_beats": 12}}
    info = costs.describe(world, flat, hero, "flat")
    assert info["cost"]["label"] == "5 coin · ready in about 1 h 12 min"
    assert info["time"]["label"] == "No time passes"


def test_the_real_content_validates():
    assert not [e for e in validate_content(load_content(CONTENT_DIR)) if "time" in e or "cost" in e]
