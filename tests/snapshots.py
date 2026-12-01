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
import pickle
from pathlib import Path

from worldgod.content import build_world
from worldgod.cycle import run_cycle
from worldgod.model import World
from worldgod.scenarios import blacksmith_commission

ROOT = Path(__file__).resolve().parents[1]
CACHE_ROOT = ROOT / ".testcache"
_fingerprint: str | None = None
_blobs: dict[tuple, bytes] = {}  # the slimmed age for each (seed, cycles), as pickled bytes


def _code_fingerprint() -> str:
    """A hash of every source and content file. Any edit to them gives a new cache folder."""
    global _fingerprint
    if _fingerprint is None:
        digest = hashlib.sha256()
        for path in sorted([*(ROOT / "src" / "worldgod").glob("*.py"), *(ROOT / "content").glob("*.yaml")]):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
        _fingerprint = digest.hexdigest()[:20]
    return _fingerprint


def _folder() -> Path:
    folder = CACHE_ROOT / _code_fingerprint()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _file(seed: str, cycles: int) -> Path:
    return _folder() / f"{seed}-{cycles}.pkl"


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
        path = _file(seed, cycles)
        if path.exists():
            blob = path.read_bytes()
        else:
            start = _nearest_earlier(seed, cycles)
            if start is None:
                world = build_world(content, seed)
            else:
                world = pickle.loads(_file(seed, start).read_bytes())
            scripted = blacksmith_commission()
            for _ in range(cycles - world.cycle):
                run_cycle(world, content, scripted.get(world.cycle + 1, []))
            blob = _slim(world)
            path.write_bytes(blob)
        _blobs[key] = blob
    return pickle.loads(_blobs[key])


def _nearest_earlier(seed: str, cycles: int) -> int | None:
    """The longest cached age for this seed that is shorter than `cycles`, if there is one."""
    best = None
    for path in _folder().glob(f"{seed}-*.pkl"):
        try:
            n = int(path.stem.rsplit("-", 1)[1])
        except ValueError:
            continue
        if n < cycles and (best is None or n > best):
            best = n
    return best
