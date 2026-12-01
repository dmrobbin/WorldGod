"""Shared test settings.

The long runs (a full age of the world, or 200 duels that each build a world) take minutes each. They are skipped
by default so the everyday run stays quick. Run them with:  RUN_SLOW=1 python -m pytest -q
"""
import os

import pytest

SLOW_MARKERS = ("full_age", "masterwork", "long_run")


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_SLOW"):
        return
    skip = pytest.mark.skip(reason="slow long run: set RUN_SLOW=1 to include it")
    for item in items:
        if any(marker in item.name for marker in SLOW_MARKERS):
            item.add_marker(skip)
