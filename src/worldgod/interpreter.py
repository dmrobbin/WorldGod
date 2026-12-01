"""The one interpreter this project runs on: PyPy 3.12.

Every entry point calls require_pypy() before it does any work, so a run on the wrong interpreter stops with a
clear message instead of quietly producing a different age.
"""
from __future__ import annotations

import platform
import sys

REQUIRED_IMPLEMENTATION = "PyPy"
REQUIRED_VERSION = (3, 12)
REQUIRED_NAME = "PyPy 3.12"


def interpreter_problem() -> str | None:
    """Return a message saying what is wrong with this interpreter, or None if it is the required one."""
    implementation = platform.python_implementation()
    version = sys.version_info[:2]
    if implementation == REQUIRED_IMPLEMENTATION and version == REQUIRED_VERSION:
        return None
    return (f"WorldGod must run on {REQUIRED_NAME} (version 3.12.x), but this is "
            f"{implementation} {version[0]}.{version[1]} at {sys.executable}. "
            f"Start it with a PyPy 3.12 interpreter, for example: pypy3.12 play.py")


def require_pypy() -> None:
    """Stop with a clear message unless this is PyPy 3.12."""
    problem = interpreter_problem()
    if problem is not None:
        raise SystemExit(problem)
