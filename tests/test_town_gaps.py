"""Gaps Lumi found in the town screens: zone names, sleep that explains itself and sleeps a sensible night, and a button verb for every action."""
import copy
from pathlib import Path
import re

import pytest

from test_instant import _start
from worldgod import agents, locations, playerview, schedule, session, sleeping
from worldgod.content import validate_content
from worldgod.model import Trip


# --- zone names ---------------------------------------------------------------------------------------------------------

def test_every_zone_has_a_name_a_player_can_read():
    world, content, hero, smith = _start()
    names = {zid: locations.zone_name(world, zid) for zid in world.zones}
    assert all(name and not re.fullmatch(r"z\d+-\d+", name) for name in names.values())
    site = next(s for s in world.sites.values() if s.kind == "settlement")
    assert names[site.zone] == site.name  # a settlement's zone is the settlement
    feature = next(f for f in world.features.values() if f.kind != "river" and not any(
        s.kind == "settlement" and s.zone in f.zones for s in world.sites.values()))
    bare = feature.title.removeprefix("The ")
    assert all(bare in names[z] for z in feature.zones if names[z] != site.name)  # named for the land (told apart by a side, a town or a number)
    plain = next(z for z in world.zones if not any(z in f.zones or z in f.course for f in world.features.values())
                 and not any(s.zone == z for s in world.sites.values()))
    assert re.fullmatch(r"[A-Z][\w ]+ (north|south|east|west) of \w+", names[plain]), names[plain]
    assert names == {zid: locations.zone_name(world, zid) for zid in world.zones}  # worked out the same every time


def test_the_view_gives_the_zone_and_each_exit_a_name_and_a_direction():
    world, content, hero, smith = _start()
    loc = playerview.location(world, content, hero, world.cycle)
    assert loc["zone"]["name"] == locations.zone_name(world, hero.zone)
    exits = loc["exits"]["zones"]
    assert exits and all(e["name"] == locations.zone_name(world, e["id"]) and e["dir"] in ("north", "south", "east", "west") for e in exits)
    assert all(e["name"] != e["id"] for e in exits)


@pytest.mark.parametrize("seed", ["sleep", "a", "b", "c", "d", "e", "f", "g", "h", "test-seed-1", "test-seed-2"])
def test_no_two_zones_in_a_world_share_a_name(seed):
    from worldgod.content import build_world, load_content
    CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
    world = build_world(load_content(CONTENT_DIR), seed)
    names = locations.zone_names(world)
    assert set(names) == set(world.zones)
    clash = sorted({n for n in names.values() if list(names.values()).count(n) > 1})
    assert not clash, clash
    assert all(not re.search(r"(near .*){2}", n) for n in names.values())  # a qualifier is never stacked on itself


def test_a_river_over_several_zones_is_told_apart_along_its_course():
    from worldgod.content import build_world, load_content
    CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
    world = build_world(load_content(CONTENT_DIR), "e")
    names = locations.zone_names(world)
    river = max((f for f in world.features.values() if f.course), key=lambda f: len(f.course))
    along = [names[z] for z in river.course if river.title in names[z]]  # (the course also crosses towns and other named land)
    assert len(along) > 3 and len(set(along)) == len(along)
    assert all(re.fullmatch(rf"{river.title}, reach \d+", n) for n in along)  # numbered from the north end
    two = next((f for f in world.features.values() if f.course and len({*f.zones} | {*f.course}) == 2), None)
    if two is not None:
        assert {names[z].split()[0] for z in two.zones} == {"Upper", "Lower"}


# --- sleep ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("hour,wakes", [(22, 6), (23, 6), (0, 6), (20, 6), (6, 14), (3, 11), (5, 13), (12, 20), (19, 3), (21, 6)])
def test_a_night_is_about_eight_hours_and_wakes_in_the_morning_only_when_that_is_sensible(hour, wakes):
    world, content, hero, smith = _start()
    beat = hour * 10
    wake = sleeping.wake_beat(content, beat)
    assert schedule.calendar_at(wake, content).hour == wakes
    assert 4 * 10 <= wake - beat <= 10 * 10  # never less than four hours or more than ten


def test_the_offer_shows_the_real_wake_time_and_how_long_it_is():
    world, content, hero, smith = _start()
    keeper = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.workplace and world.places[n.workplace].kind == "inn")
    locations.put(world, hero, world.places[keeper.workplace].site, keeper.workplace)
    world.cycle = 59  # the choice lands on the next beat: 06:00
    offer = sleeping.options(world, content, hero, world.cycle)
    assert offer["available"] and offer["wakes"] == "14:00" and offer["time"]["label"] == "8 h" and offer["missing"] == [] and offer["next_step"] is None
    world.cycle = 219  # 22:00
    assert sleeping.options(world, content, hero, world.cycle)["wakes"] == "06:00"
    world.cycle = 59
    assert sleeping.go_to_bed(world, content, hero, "inn", 60) == ""
    assert hero.asleep_until == 140  # 06:00 + 8 h


def _hero_at_square(world, content, hero):
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind == "square")
    locations.put(world, hero, hero.site, square)
    return square


def test_nowhere_to_sleep_here_says_where_the_inn_is():
    world, content, hero, smith = _start()
    world.cycle = 219
    keeper = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.workplace and world.places[n.workplace].kind == "inn")
    site = world.places[keeper.workplace].site
    locations.put(world, hero, site, next(p for p in world.sites[site].places if world.places[p].kind == "square"))
    offer = sleeping.options(world, content, hero, world.cycle)
    assert not offer["available"] and offer["why_not"]
    assert offer["missing"][0]["what"] == "place" and "inn" in offer["missing"][0]["label"]
    step = offer["next_step"]
    assert step["kind"] == "move" and world.places[step["to"]["id"]].kind == "inn" and "walk to the inn" in step["label"]
    session_step_beats = step["beats"]
    assert session_step_beats > 0


def test_short_of_the_fee_says_how_much_and_busy_has_no_step():
    world, content, hero, smith = _start()
    world.cycle = 219
    keeper = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.workplace and world.places[n.workplace].kind == "inn")
    locations.put(world, hero, world.places[keeper.workplace].site, keeper.workplace)
    hero.wealth = 0.0
    offer = sleeping.options(world, content, hero, world.cycle)
    coin = next(m for m in offer["missing"] if m["what"] == "coin")
    assert not offer["available"] and coin["need"] == sleeping.fee(content) and coin["have"] == 0 and coin["label"].startswith("You have 0 of")
    hero.wealth = 20.0
    hero.asleep_until = 300
    busy = sleeping.options(world, content, hero, world.cycle)
    assert busy["missing"] == [{"what": "busy", "label": "they are already asleep"}] and busy["next_step"] is None


def test_the_rest_setting_is_checked(content=None):
    from worldgod.content import load_content
    from test_instant import CONTENT_DIR
    good = load_content(CONTENT_DIR)
    assert not [e for e in validate_content(good) if "rest" in e]
    bad = copy.deepcopy(good)
    bad.config["location"]["rest"] = {"hours": 12, "min_hours": 4, "max_hours": 10}
    assert any("location.rest" in e for e in validate_content(bad))


# --- the button verb ------------------------------------------------------------------------------------------------------

def test_every_action_has_a_verb_that_is_not_its_log_line():
    world, content, hero, smith = _start()
    assert all(a.get("verb") and a["verb"] != a["label"] for a in content.actions.values())
    assert content.actions["sword_strike"]["verb"] == "Use sword strike on {target}"
    from worldgod.content import load_content
    from test_instant import CONTENT_DIR
    bad = load_content(CONTENT_DIR)
    bad.actions["work"].pop("verb")
    assert any("action work: needs a verb" in e for e in validate_content(bad))
    same = load_content(CONTENT_DIR)
    same.actions["work"]["verb"] = same.actions["work"]["label"]
    assert any("same as its past-tense label" in e for e in validate_content(same))


def test_the_menu_shows_the_verb_with_the_target_and_the_levels_filled_in():
    world, content, hero, smith = _start()
    menu = agents.player_menu(world, content, hero)
    shift = next(e for e in menu if e["action"] == "work" and e["target"] == smith.id)
    assert shift["verb"] == f"Take odd jobs for {smith.name}" and shift["label"] == "took odd jobs for {target}"
    commission = next(e for e in menu if e["action"] == "commission_enhance" and e["target"] == smith.id)
    assert commission["verb"] == "Improve gear (+0 → +1)"
    assert all("{" not in e["verb"] for e in menu)
    nobody = next((e for e in menu if e["target"] is None and "{target}" in content.actions[e["action"]]["verb"]), None)
    if nobody:
        assert "someone" in nobody["verb"]
    for g in world.gear.values():
        if g.owner == hero.id:
            g.owner = None
    assert next(e for e in agents.player_menu(world, content, hero) if e["action"] == "commission_enhance" and e["target"] == smith.id)["verb"] == "Improve gear"


# --- staff who have not arrived yet -----------------------------------------------------------------------------------------

def _before_the_smith_arrives():
    """The hero at the smithy at 08:00, when it is open and its smith, who comes on the first action tick (08:24), is not there yet."""
    world, content, hero, smith = _start()
    world.cycle = 80
    for n in world.npcs.values():  # the smithy keeps two staff: neither is in yet
        if n.workplace == smith.workplace:
            n.place = ""
    locations.invalidate(world)
    return world, content, hero, smith


def test_the_wait_offers_name_the_staff_who_are_about_to_arrive():
    world, content, hero, smith = _before_the_smith_arrives()
    waits = playerview.location(world, content, hero, world.cycle)["actions"]["wait"]["until"]
    arrival = next(w for w in waits if w.get("arrives"))
    assert arrival["label"] == f"until {smith.name} arrives (08:24)" and arrival["beats"] == 4 and arrival["time"]["label"] == "24 min"
    assert arrival["arrives"] == {"id": smith.id, "name": smith.name, "clock": "08:24"}
    # waiting that long really does bring the smith
    session.skip("p1", {"beats": arrival["beats"]})
    assert world.npcs[smith.id].place == smith.workplace
    waits = playerview.location(world, content, hero, world.cycle)["actions"]["wait"]["until"]
    assert not any(w.get("arrives") for w in waits)  # no one is left to wait for


def test_a_refusal_for_an_absent_provider_waits_for_their_arrival():
    world, content, hero, smith = _before_the_smith_arrives()
    entries = [e for e in agents.player_menu(world, content, hero) if e["action"] == "commission_enhance"]
    entry = next(e for e in entries if not e["eligible"])
    assert entry["target"] is None
    step = entry["next_step"]
    assert step["kind"] == "wait" and step["beats"] == 4 and smith.name in step["label"] and "08:24" in step["label"]
    assert entry["missing"][0]["what"] == "here" and entry["missing"][0]["arrives"]["clock"] == "08:24"
    assert entry["verb"] == "Improve gear" or entry["verb"].startswith("Improve gear")


def test_an_absent_employer_gives_a_verb_naming_the_place_and_an_arrival_wait():
    world, content, hero, smith = _before_the_smith_arrives()
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "work")
    assert not entry["eligible"] and entry["target"] is None
    assert entry["verb"] == f"Take odd jobs at {world.places[smith.workplace].name}" and "someone" not in entry["verb"]
    assert entry["next_step"]["kind"] == "wait" and entry["next_step"]["arrives"]["name"] == smith.name
    assert entry["missing"][0]["what"] == "hiring" and entry["missing"][0]["arrives"]["clock"] == "08:24"
    # when the employer is here the verb names them as before
    world.cycle = 90
    smith.place = smith.workplace
    locations.invalidate(world)
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "work")
    assert entry["target"] == smith.id and entry["verb"] == f"Take odd jobs for {smith.name}"


def test_no_arrival_is_offered_where_no_one_is_due():
    world, content, hero, smith = _start()  # 09:00, the smith is in
    waits = playerview.location(world, content, hero, world.cycle)["actions"]["wait"]["until"]
    assert not any(w.get("arrives") for w in waits)
    world.cycle = 200  # evening: the smithy shuts at 18:00 and the staff go home; nothing opens a smithy until the morning, and then it is a wait for the hour
    smith.place = ""
    locations.invalidate(world)
    assert locations.staff_arrival(world, content, smith.workplace)[1] > world.cycle
