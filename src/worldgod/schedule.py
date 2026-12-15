"""The clocks that decide which systems run on a beat (docs/TIMESCALE_PLAN.md).

Each call to run_cycle is one beat. The beat count is world.cycle. A stage runs only when its clock is due:
  - beat: every beat (player choices, picks and dungeon entry)
  - action: every action_every beats (each person acts on their own beat of the window, a CPU person re-deciding only when their commitment ends
    or is interrupted: commitments.py; passives, mana, wound recovery, experience)
  - slow (a day): every slow_every beats (payroll, levies, deaths, guild adventures, monster evolution, population, raids, wild creatures,
    balance and invariant checks, dungeon regrowth)
  - strategic: every strategic_every beats (goddesses, rumours, the dungeon god)
  - weekly: every weekly_every beats (food, eating and famine, rent and tax, faction orders and diplomacy, relations drifting back to neutral)
The periods live in config (time.clocks), one value per clock. A weekly system works in whole weeks: what it did each day it now does in one go,
with its amounts multiplied by `week_days` (7), so the rate over a week is the one it had.

The calendar (docs/LOCATION_MODEL.md, 6.8) is also here: the day count, the time of day, a phase of the day, and room for
seasons. It stores nothing. It is a pure function of the beat and config, so it needs no save change.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass


@dataclass(frozen=True)
class Due:
    action: bool
    slow: bool
    strategic: bool
    weekly: bool = False


def shielded(person) -> bool:
    """The player shield (docs/TIMESCALE_PLAN.md): a player's own character is exempt from levies and from starvation, and is not
    one of the customers whose coin CPU trade draws on (money.humans_with_coin), until the game is more playable. A player still
    pays for what they choose to buy. This is the one rule to remove later. CPU people are not shielded."""
    return bool(getattr(person, "controlled_by", ""))


def due_clocks(world, content) -> Due:
    """Which clocks are due on the beat that is about to run (world.cycle has already moved on to it)."""
    clocks = content.config["time"]["clocks"]
    beat = world.cycle
    weekly = clocks.get("weekly_every", clocks["slow_every"])  # content with no weekly clock has its weekly systems on the slow one
    return Due(
        action=beat % clocks["action_every"] == 0,
        slow=beat % clocks["slow_every"] == 0,
        strategic=beat % clocks["strategic_every"] == 0,
        weekly=beat % weekly == 0,
    )


def week_days(content) -> float:
    """How many slow ticks (days) one weekly tick stands for: what a daily system's amounts are multiplied by to run weekly (7 with the shipped
    clocks; 1 where there is no weekly clock, or where a test puts every clock on every beat)."""
    clocks = content.config["time"]["clocks"]
    return clocks.get("weekly_every", clocks["slow_every"]) / clocks["slow_every"]


# --- the calendar -----------------------------------------------------------------------------------------------------

# What the calendar reads from config (the `calendar:` section). A config with no such section gets these, so older content
# and hand-made test content keep working.
DEFAULT_CALENDAR = {
    "start_day": 1,       # the day number at beat 0
    "start_hour": 0,      # the in-game hour at beat 0 (players join a world already running, so this rarely matters)
    "year_days": 360,     # days in a year: room for seasons
    "phases": {"night": [22, 5], "dawn": [5, 8], "morning": [8, 12], "afternoon": [12, 18], "evening": [18, 22]},
    "seasons": [],        # empty for now. Later: [{"id": "spring", "from_day": 1, "to_day": 90}, ...] tiling year_days
}
MINUTES_PER_DAY = 24 * 60


@dataclass(frozen=True)
class Calendar:
    """What the clock reads on one beat. Six in-game minutes a beat, by default (a day is 240 beats)."""
    beat: int            # world.cycle
    day: int             # the day number, counting from start_day: "Day 3". It turns over at midnight.
    days_passed: int     # whole days of simulation since beat 0 (beat // day_beats): what the balance bar and reports count
    hour: int            # 0..23
    minute: int          # 0..59
    phase: str           # "night" | "dawn" | "morning" | "afternoon" | "evening" (as configured)
    day_of_year: int     # 1..year_days
    year: int            # 1, 2, ...
    season: str          # "" until seasons are configured

    @property
    def clock(self) -> str:
        return f"{self.hour:02d}:{self.minute:02d}"

    @property
    def label(self) -> str:
        return f"Day {self.day}, {self.clock}"

    def as_dict(self) -> dict:
        """The `time` block the page reads, so it never works the day out for itself."""
        return {"beat": self.beat, "day": self.day, "days_passed": self.days_passed, "hour": self.hour,
                "minute": self.minute, "phase": self.phase, "day_of_year": self.day_of_year, "year": self.year,
                "season": self.season, "clock": self.clock, "label": self.label}


def merged_calendar(config: dict) -> dict:
    """The calendar section of a config dict, with defaults for anything it leaves out."""
    merged = copy.deepcopy(DEFAULT_CALENDAR)
    merged.update({k: copy.deepcopy(v) for k, v in (config.get("calendar") or {}).items()})
    return merged


def calendar_config(content) -> dict:
    """The calendar section of the content's config, with defaults for anything it leaves out."""
    return merged_calendar(content.config if content is not None else {})


def day_beats(content) -> int:
    """Beats in one in-game day: the real length of a day over the length of a beat. 240 with the shipped config.
    The one place this is worked out (session.time_units and the balance harness read it here)."""
    t = content.config["time"]
    return round(t["day_hours"] * 3600 / t["clocks"]["beat_seconds"])


def _in_phase(hour: int, span) -> bool:
    start, end = span
    return start <= hour < end if start < end else (hour >= start or hour < end)  # a span that wraps midnight: night


def phase_of(hour: int, cfg: dict) -> str:
    for name in sorted(cfg["phases"]):  # sorted, so an overlap (rejected by calendar_problems) would still be deterministic
        if _in_phase(hour, cfg["phases"][name]):
            return name
    return ""


def calendar_at(beat: int, content) -> Calendar:
    """The calendar on a beat, from config alone."""
    cfg = calendar_config(content)
    per_day = day_beats(content)
    elapsed = beat * MINUTES_PER_DAY // per_day + cfg["start_hour"] * 60  # in-game minutes since the calendar's first midnight
    day_index, minute_of_day = divmod(elapsed, MINUTES_PER_DAY)
    day = cfg["start_day"] + day_index
    year, day_of_year = divmod(day - 1, cfg["year_days"])
    season = ""
    for s in cfg["seasons"]:
        if s["from_day"] <= day_of_year + 1 <= s["to_day"]:
            season = s["id"]
            break
    hour = minute_of_day // 60
    return Calendar(beat=beat, day=day, days_passed=beat // per_day, hour=hour, minute=minute_of_day % 60,
                    phase=phase_of(hour, cfg), day_of_year=day_of_year + 1, year=year + 1, season=season)


def calendar(world, content=None) -> Calendar:
    """The calendar now: the world's beat counter read through config."""
    return calendar_at(world.cycle, content if content is not None else world.content)


def beat_of_next(beat: int, content, hour: int) -> int:
    """The first beat after `beat` at which the clock reads the start of `hour` (a beat whose time is that hour, or the first
    one past it if beats do not land on it exactly). Used for Sleep's wake beat and for "wait until the smithy opens"."""
    per_day = day_beats(content)
    cfg = calendar_config(content)
    now = (beat * MINUTES_PER_DAY // per_day + cfg["start_hour"] * 60) % MINUTES_PER_DAY
    ahead = (hour * 60 - now) % MINUTES_PER_DAY or MINUTES_PER_DAY  # already at that minute: the next day's
    return beat + -(-ahead * per_day // MINUTES_PER_DAY)           # ceiling, in beats


def beats_until(beat: int, content, hour: int) -> int:
    return beat_of_next(beat, content, hour) - beat


def hours_until(beat: int, content, hour: int) -> float:
    """In-game hours until the clock next reads the start of `hour`."""
    return beats_until(beat, content, hour) * 24 / day_beats(content)


def calendar_problems(config: dict) -> list[str]:
    """Everything wrong with the calendar section (validation rule 20). Empty means it is consistent. Called from
    content.validate_content with content.config, so the checks stay with the calendar."""
    out: list[str] = []
    time = config.get("time") or {}
    try:
        per_day = round(time["day_hours"] * 3600 / time["clocks"]["beat_seconds"])
        if per_day < 24:
            out.append(f"calendar: a day of {per_day} beats has fewer beats than hours")
    except (KeyError, TypeError, ZeroDivisionError):
        out.append("calendar: time.day_hours and time.clocks.beat_seconds are needed to work out a day")
    given = config.get("calendar") or {}
    for key in given:
        if key not in DEFAULT_CALENDAR:
            out.append(f"calendar: unknown key {key!r}")
    cfg = merged_calendar(config)
    for key in ("start_day", "start_hour", "year_days"):
        if not isinstance(cfg[key], int) or isinstance(cfg[key], bool):
            out.append(f"calendar: {key} must be a whole number")
    if isinstance(cfg["start_hour"], int) and not 0 <= cfg["start_hour"] < 24:
        out.append("calendar: start_hour must be 0 to 23")
    if isinstance(cfg["year_days"], int) and cfg["year_days"] < 1:
        out.append("calendar: year_days must be 1 or more")
    phases = cfg["phases"]
    if not isinstance(phases, dict) or not phases:
        out.append("calendar: phases must name at least one phase")
    else:
        bad = [n for n, s in phases.items() if not (isinstance(s, (list, tuple)) and len(s) == 2
                                                    and all(isinstance(h, int) and 0 <= h <= 24 for h in s))]
        for name in bad:
            out.append(f"calendar: phase {name!r} must be [from_hour, to_hour], whole hours 0 to 24")
        if not bad:
            for hour in range(24):
                owners = [n for n in sorted(phases) if _in_phase(hour, phases[n])]
                if len(owners) != 1:
                    out.append(f"calendar: hour {hour} belongs to {len(owners)} phases ({', '.join(owners) or 'none'}); "
                               f"each hour needs exactly one")
                    break
    seasons = cfg["seasons"]
    if not isinstance(seasons, list):
        out.append("calendar: seasons must be a list")
    elif seasons and isinstance(cfg["year_days"], int):
        nxt, names = 1, set()
        for s in sorted((s for s in seasons if isinstance(s, dict)), key=lambda s: s.get("from_day", 0)):
            if not {"id", "from_day", "to_day"} <= set(s) or s["id"] in names:
                out.append(f"calendar: a season needs a unique id, from_day and to_day ({s!r})")
                break
            names.add(s["id"])
            if s["from_day"] != nxt or s["to_day"] < s["from_day"]:
                out.append(f"calendar: season {s['id']!r} must start on day {nxt} and end on or after it; seasons tile the year")
                break
            nxt = s["to_day"] + 1
        else:
            if nxt != cfg["year_days"] + 1:
                out.append(f"calendar: seasons end on day {nxt - 1}, but the year is {cfg['year_days']} days")
        if len(seasons) != len([s for s in seasons if isinstance(s, dict)]):
            out.append("calendar: every season must be a mapping")
    return out
