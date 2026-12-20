"""W7 of docs/WILD_FIGHTS.md: with the lines growing only as the world grows them, a newcomer's hunts almost never meet a surprise, and later ones now and then.

The numbers are measured by tests/playtest/wild_hunt_balance.py (100 days of the wild creatures' daily work, a hunter of each level in each region each day).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "playtest"))
import wild_hunt_balance as harness  # noqa: E402


@pytest.fixture(scope="module", params=["demo", "alpha", "beta"])
def measured(request):
    return harness.measure(100, request.param)


def test_a_newcomer_meets_a_surprise_in_under_five_hunts_in_a_hundred(measured):
    for level in (1, 3, 5):
        n, k = measured["hunts"][level]
        assert k / n < 0.05, (level, k, n)


def test_a_later_hunter_meets_one_every_few_dozen_hunts_not_never_and_not_often(measured):
    n = sum(measured["hunts"][level][0] for level in (12, 22, 35))
    k = sum(measured["hunts"][level][1] for level in (12, 22, 35))
    assert 1 / 100 <= k / n <= 1 / 12, (k, n)


def test_no_line_runs_away(measured):
    assert max(measured["lines"]) <= 1.5 + 0.3 + 1e-9 and sum(measured["lines"]) / len(measured["lines"]) < 0.5
