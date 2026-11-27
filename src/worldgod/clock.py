"""Real time to in-game time. Pure functions; the web UI will call these later."""


def in_game_day(hours_elapsed: float, day_hours: float) -> int:
    """Which in-game day (counting from 0) the given real time falls in."""
    if day_hours <= 0:
        raise ValueError("day_hours must be positive")
    return int(hours_elapsed // day_hours)


def cycle_for_day(day: int, cycle_days: int) -> int:
    """Which world cycle (counting from 0) an in-game day belongs to."""
    if cycle_days <= 0:
        raise ValueError("cycle_days must be positive")
    return day // cycle_days


def cycle_length_hours(day_hours: float, cycle_days: int) -> float:
    return day_hours * cycle_days


def hours_until_next_cycle(hours_elapsed: float, day_hours: float, cycle_days: int) -> float:
    """Real hours until the world next updates. Drives the countdown in the UI."""
    length = cycle_length_hours(day_hours, cycle_days)
    return length - (hours_elapsed % length)
