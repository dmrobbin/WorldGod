"""Aged worlds for the tests: a world built from a seed and run for a number of cycles, kept on disk so the next test
that needs the same age (or an earlier one, to run on from) does not simulate it again.

A cached age is only used when the code and the content that made it are unchanged: the cache folder is named by a
hash of every source file and every content file. Editing any of them starts a fresh cache, so a stale age can't be
used. Only this machine writes these files, and only this machine reads them, so pickle is safe here.

What is kept of the decisions: only each person's last few choices that the goddess check reads (the window in
config). Everything else a test can see is kept as it was.
"""
from __future__ import annotations

import hashlib
import os
import pickle
import sys
from pathlib import Path

from worldgod.content import build_world
from worldgod.cycle import run_cycle
from worldgod.model import World
from worldgod.scenarios import blacksmith_commission

ROOT = Path(__file__).resolve().parents[1]
CACHE_ROOT = ROOT / ".testcache"
_blobs: dict[tuple, bytes] = {}  # the slimmed age for each (seed, cycles), as pickled bytes


def _code_fingerprint() -> str:
    """A hash of every source and content file, as they are on disk now, and of the interpreter that runs them. Any edit to them gives a new cache
    folder, and so does a different interpreter: CPython and PyPy round a few float operations differently (the same age differs in the last digit of a
    person's power, tests/test_determinism_pypy.py rounds for that reason), so an age built by one must not be continued by the other. It is worked out afresh for each
    age that is not in memory (a few hundred small files), never kept for the life of the process: a suite that runs for the better part of an hour
    while the files are edited, or while another run starts, must not file an age built from newer files under the folder of older ones."""
    digest = hashlib.sha256(f"{sys.implementation.name} {sys.version}".encode())
    for path in sorted([*(ROOT / "src" / "worldgod").glob("*.py"), *(ROOT / "content").glob("*.yaml")]):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:20]


def _folder(fingerprint: str) -> Path:
    folder = CACHE_ROOT / fingerprint
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _file(seed: str, cycles: int, fingerprint: str) -> Path:
    return _folder(fingerprint) / f"{seed}-{cycles}.pkl"


def _slim(world: World) -> bytes:
    """The world as it is saved: the decisions the goddess check reads are kept, and older ones are dropped."""
    window = world.settings["goddesses"]["cooperation_window"]
    kept: dict[str, list] = {}
    for d in reversed(world.decisions):
        if d.chosen is not None and len(kept.setdefault(d.npc_id, [])) < window:
            kept[d.npc_id].append(d)
    all_decisions = world.decisions
    world.decisions = sorted((d for ds in kept.values() for d in ds), key=lambda d: (d.cycle, d.npc_id))
    try:
        return pickle.dumps(world, protocol=pickle.HIGHEST_PROTOCOL)
    finally:
        world.decisions = all_decisions


def aged_world(content, seed: str, cycles: int) -> World:
    """The demo world for `seed` after `cycles` cycles of the blacksmith scenario. Each call gets its own copy."""
    key = (seed, cycles)
    if key not in _blobs:
        fingerprint = _code_fingerprint()
        path = _file(seed, cycles, fingerprint)
        if path.exists():
            blob = path.read_bytes()
        else:
            start = _nearest_earlier(seed, cycles, fingerprint)
            if start is None:
                world = build_world(content, seed)
            else:
                world = pickle.loads(_file(seed, start, fingerprint).read_bytes())
            scripted = blacksmith_commission()
            for _ in range(cycles - world.cycle):
                run_cycle(world, content, scripted.get(world.cycle + 1, []))
            blob = _slim(world)
            if _code_fingerprint() == fingerprint:  # the files did not change while it was built: only then is it filed under their name
                scratch = path.with_name(f"{path.name}.{os.getpid()}.tmp")
                scratch.write_bytes(blob)
                os.replace(scratch, path)  # whole or not at all: another run reading the folder never sees half a file
        _blobs[key] = blob
    return pickle.loads(_blobs[key])


def _nearest_earlier(seed: str, cycles: int, fingerprint: str) -> int | None:
    """The longest cached age for this seed that is shorter than `cycles`, if there is one."""
    best = None
    for path in _folder(fingerprint).glob(f"{seed}-*.pkl"):
        try:
            n = int(path.stem.rsplit("-", 1)[1])
        except ValueError:
            continue
        if n < cycles and (best is None or n > best):
            best = n
    return best
