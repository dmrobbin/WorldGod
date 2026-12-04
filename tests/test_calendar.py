"""The calendar (docs/LOCATION_MODEL.md, 6.8): a day count and a time of day, read from the beat and config alone."""
import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import schedule, session
from worldgod.content import build_world, load_content
from worldgod.schedule import calendar_at

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _with(content, **calendar):
    """The content with some calendar keys changed. A copy, so no other test sees it."""
    config = copy.deepcopy(content.config)
    config.setdefault("calendar", {}).update(calendar)
    return SimpleNamespace(config=config)


def test_a_day_is_240_beats_and_a_beat_is_six_minutes(content):
    assert schedule.day_beats(content) == 240
    assert calendar_at(1, content).minute == 6 and calendar_at(10, content).hour == 1


def test_beat_zero_is_the_first_midnight(content):
    c = calendar_at(0, content)
    assert (c.day, c.days_passed, c.hour, c.minute, c.phase) == (1, 0, 0, 0, "night")
    assert (c.year, c.day_of_year, c.season) == (1, 1, "")
    assert c.label == "Day 1, 00:00" and c.clock == "00:00"


@pytest.mark.parametrize("beat, day, hour, minute, phase", [
    (49, 1, 4, 54, "night"),
    (50, 1, 5, 0, "dawn"),
    (80, 1, 8, 0, "morning"),
    (100, 1, 10, 0, "morning"),
    (120, 1, 12, 0, "afternoon"),
    (180, 1, 18, 0, "evening"),
    (239, 1, 23, 54, "night"),
    (240, 2, 0, 0, "night"),
    (240 * 3 + 215, 4, 21, 30, "evening"),
])
def test_the_time_of_day_at_some_beats(content, beat, day, hour, minute, phase):
    c = calendar_at(beat, content)
    assert (c.day, c.hour, c.minute, c.phase) == (day, hour, minute, phase)


def test_every_hour_has_one_phase_and_the_boundaries_are_where_config_says(content):
    cfg = schedule.calendar_config(content)
    phases = [schedule.phase_of(h, cfg) for h in range(24)]
    assert all(phases)
    assert (phases[4], phases[5], phases[7], phases[8], phases[11], phases[12]) == (
        "night", "dawn", "dawn", "morning", "morning", "afternoon")
    assert (phases[17], phases[18], phases[21], phases[22], phases[0]) == ("afternoon", "evening", "evening", "night", "night")


def test_days_passed_counts_the_days_the_world_has_run(content):
    for beat, days in [(0, 0), (239, 0), (240, 1), (719, 2), (720, 3)]:
        assert calendar_at(beat, content).days_passed == days


def test_a_start_hour_moves_the_clock_but_not_the_days_passed(content):
    late = _with(content, start_hour=6)
    c = calendar_at(0, late)
    assert (c.hour, c.phase, c.day, c.days_passed) == (6, "dawn", 1, 0)
    assert calendar_at(179, late).day == 1 and calendar_at(180, late).day == 2  # the date turns over at midnight, beat 180
    assert calendar_at(180, late).days_passed == 0 and calendar_at(240, late).days_passed == 1  # the beat count's days do not


def test_the_first_day_number_is_config(content):
    assert calendar_at(0, _with(content, start_day=41)).day == 41


def test_the_year_rolls_over_and_seasons_stay_empty_until_configured(content):
    c = calendar_at(360 * 240, content)  # day 361
    assert (c.day, c.year, c.day_of_year) == (361, 2, 1)
    assert calendar_at(359 * 240, content).year == 1 and calendar_at(359 * 240, content).day_of_year == 360
    seasons = [{"id": "spring", "from_day": 1, "to_day": 180}, {"id": "autumn", "from_day": 181, "to_day": 360}]
    configured = _with(content, seasons=seasons)
    assert calendar_at(0, configured).season == "spring"
    assert calendar_at(179 * 240, configured).season == "spring" and calendar_at(180 * 240, configured).season == "autumn"
    assert calendar_at(360 * 240, configured).season == "spring"  # the next year


def test_beat_of_next_finds_the_first_beat_of_an_hour(content):
    assert schedule.beat_of_next(0, content, 6) == 60                 # midnight to six: 60 beats
    assert schedule.beat_of_next(60, content, 6) == 300               # already six: tomorrow's
    assert schedule.beat_of_next(230, content, 6) == 300              # 23:00 across midnight
    assert schedule.beat_of_next(3, content, 0) == 240
    assert schedule.beats_until(0, content, 8) == 80
    assert schedule.hours_until(0, content, 8) == 8.0
    c = calendar_at(schedule.beat_of_next(137, content, 6), content)
    assert (c.hour, c.minute) == (6, 0)


def test_beat_of_next_follows_the_start_hour(content):
    late = _with(content, start_hour=6)
    assert schedule.beat_of_next(0, late, 6) == 240  # it is already 06:00 at beat 0
    assert schedule.beat_of_next(0, late, 8) == 20


def test_a_config_with_no_calendar_section_gets_the_defaults():
    bare = SimpleNamespace(config={"time": {"day_hours": 0.333, "clocks": {"beat_seconds": 5}}})
    assert calendar_at(10, bare).hour == 1
    assert schedule.calendar_config(bare) == schedule.DEFAULT_CALENDAR


def test_the_shipped_calendar_is_valid(content):
    assert schedule.calendar_problems(content.config) == []


def test_a_bad_calendar_is_described(content):
    def problems(**calendar):
        return schedule.calendar_problems(_with(content, **calendar).config)

    assert any("unknown key" in p for p in problems(weeks=7))
    assert any("hour" in p and "none" in p for p in problems(phases={"day": [5, 20]}))  # 20 to 5 belongs to nothing
    assert any("hour" in p for p in problems(phases={"a": [0, 12], "b": [10, 24]}))     # 10 and 11 belong to two
    assert any("phase" in p for p in problems(phases={"a": [0, "noon"]}))
    assert any("start_hour" in p for p in problems(start_hour=24))
    assert any("year_days" in p for p in problems(year_days=0))
    assert any("tile" in p or "year is" in p for p in problems(seasons=[{"id": "x", "from_day": 1, "to_day": 90}]))
    assert any("start on day" in p for p in problems(seasons=[{"id": "x", "from_day": 5, "to_day": 360}]))
    assert problems(seasons=[{"id": "x", "from_day": 1, "to_day": 360}]) == []
    config = copy.deepcopy(content.config)
    config["time"]["day_hours"] = 0.02
    assert any("fewer beats than hours" in p for p in schedule.calendar_problems(config))


def test_the_calendar_of_a_world_follows_its_beat_counter(content):
    world = build_world(content, "calendar-world")
    world.cycle = 100
    assert schedule.calendar(world).hour == 10 and schedule.calendar(world, content).label == "Day 1, 10:00"
    assert schedule.calendar(world).as_dict()["phase"] == "morning"


def test_the_time_scales_and_the_page_read_the_one_day_length(content):
    session.start(CONTENT_DIR, "calendar-session", "none")
    assert session.time_units()["day"]["beats"] == schedule.day_beats(content)
    session.advance(7)
    block = session.state()["time"]
    assert block["beat"] == 7 and (block["hour"], block["minute"]) == (0, 42) and block["label"] == "Day 1, 00:42"
    assert set(block) >= {"day", "days_passed", "hour", "minute", "phase", "season", "year", "day_of_year", "clock", "label"}


def test_content_validation_reports_a_bad_calendar():
    from worldgod.content import parse_content
    from worldgod.content import FILES
    texts = {name: (CONTENT_DIR / name).read_text(encoding="utf-8") for name in FILES if (CONTENT_DIR / name).exists()}
    texts["config.yaml"] = texts["config.yaml"].replace("    night: [22, 5]\n", "    night: [23, 5]\n")
    with pytest.raises(ValueError, match="hour 22"):
        parse_content(texts)
