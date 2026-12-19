"""The balance harness (tests/balance/harness.py) keeps its original columns and adds the G10 instruments (docs/CPUS_G10.md, 5.2).

A short day (a dozen beats) keeps this quick; the harness reads the day's length through day_beats, so the shape of the rows is the same."""
import importlib.util
from pathlib import Path

import pytest

from worldgod.content import load_content

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = {"seed", "day", "population", "famine_events", "realm_score", "treasuries", "deaths"}
INSTRUMENTS = {"region_population", "births", "actions", "groups", "coin", "mean_wealth", "adventurer_level", "guild_purses", "commitments", "seconds",
               "seconds_by_stage"}


@pytest.fixture(scope="module")
def harness():
    spec = importlib.util.spec_from_file_location("balance_harness", ROOT / "tests" / "balance" / "harness.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.day_beats = lambda content: 12
    return module


@pytest.fixture(scope="module")
def content():
    return load_content(ROOT / "content")


def _steady(row):
    return {k: v for k, v in row.items() if k not in ("seconds", "seconds_by_stage")}  # clocks are the only thing that differs between runs


def test_a_row_has_every_original_column_and_every_instrument(harness, content):
    row = harness.run_seed(content, "demo", 1)[0]
    assert ORIGINAL <= set(row) and INSTRUMENTS <= set(row)
    assert set(row["coin"]) >= {"burned", "minted", "total_minted", "total_burned", "burned_by"}
    assert sum(row["region_population"].values()) == row["population"]
    assert sum(row["actions"].values()) == sum(row["groups"].values())


def test_without_instruments_a_row_has_only_the_original_columns_and_the_time(harness, content):
    row = harness.run_seed(content, "demo", 1, instruments=False)[0]
    assert set(row) == ORIGINAL | {"seconds"}


def test_instruments_do_not_change_the_world(harness, content):
    with_it = harness.run_seed(content, "demo", 2)
    without = harness.run_seed(content, "demo", 2, instruments=False)
    for a, b in zip(with_it, without):
        assert all(a[k] == b[k] for k in ORIGINAL)


def test_the_same_seed_gives_the_same_rows(harness, content):
    first = [_steady(r) for r in harness.run_seed(content, "alpha", 2)]
    again = [_steady(r) for r in harness.run_seed(content, "alpha", 2)]
    assert first == again


def test_the_wrappers_come_off_afterwards(harness, content):
    from worldgod import cycle
    before = (cycle._apply_action, cycle._Progress.stage)
    harness.run_seed(content, "demo", 1)
    assert (cycle._apply_action, cycle._Progress.stage) == before
