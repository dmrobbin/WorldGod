"""The entry points refuse to run anywhere but PyPy 3.12."""
import platform
import sys

import pytest

from worldgod import interpreter


def test_pypy_312_is_accepted(monkeypatch):
    monkeypatch.setattr(platform, "python_implementation", lambda: "PyPy")
    monkeypatch.setattr(sys, "version_info", (3, 12, 15, "final", 0))
    assert interpreter.interpreter_problem() is None
    interpreter.require_pypy()  # no exception


@pytest.mark.parametrize("implementation, version", [
    ("CPython", (3, 12, 15, "final", 0)),
    ("CPython", (3, 13, 0, "final", 0)),
    ("PyPy", (3, 11, 9, "final", 0)),
    ("PyPy", (3, 13, 0, "final", 0)),
])
def test_other_interpreters_are_refused(monkeypatch, implementation, version):
    monkeypatch.setattr(platform, "python_implementation", lambda: implementation)
    monkeypatch.setattr(sys, "version_info", version)
    with pytest.raises(SystemExit) as refused:
        interpreter.require_pypy()
    message = str(refused.value)
    assert "PyPy 3.12" in message
    assert implementation in message
    assert f"{version[0]}.{version[1]}" in message
