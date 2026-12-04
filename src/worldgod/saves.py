"""Saving and loading a world to a file under the project's saves folder.

A save holds the whole world, history included, so a loaded world carries on exactly as the saved one would have.
It also records a format version and a fingerprint of the code and content that made it. A save from a different
build still loads, but the result says so, because the same cycles may no longer give the same age.

Saves are pickled. Only load files this machine wrote: a pickle from anyone else can run code.
"""
from __future__ import annotations

import hashlib
import pickle
from dataclasses import dataclass
from pathlib import Path

from .model import World

ROOT = Path(__file__).resolve().parents[2]
SAVES_DIR = ROOT / "saves"
FORMAT_VERSION = 1


@dataclass
class Loaded:
    world: World
    same_build: bool  # False if the save was made by different code or content


def build_fingerprint(root: Path = ROOT) -> str:
    """A hash of the source and the content. Two saves with the same fingerprint came from the same build."""
    digest = hashlib.sha256()
    for path in sorted([*(root / "src" / "worldgod").glob("*.py"), *(root / "content").glob("*.yaml")]):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:20]


def save_path(name: str) -> Path:
    if not name or any(ch in name for ch in '\\/:*?"<>|') or name.startswith("."):
        raise ValueError(f"not a usable save name: {name!r}")
    return SAVES_DIR / f"{name}.save"


def save(world: World, name: str) -> Path:
    """Write the world to saves\\<name>.save, replacing any save with that name."""
    path = save_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"format": FORMAT_VERSION, "build": build_fingerprint(), "world": world}
    seats = world.settings.pop("seats", None)  # seats hold a queue and a lock, which can't be saved; the session puts them back
    try:
        data = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
    finally:
        if seats is not None:
            world.settings["seats"] = seats
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)  # written to a temporary file first, so a crash never leaves a half-written save
    return path


def load(name: str) -> Loaded:
    path = save_path(name)
    if not path.exists():
        raise FileNotFoundError(f"no save called {name!r}")
    payload = pickle.loads(path.read_bytes())
    if payload.get("format") != FORMAT_VERSION:
        raise ValueError(f"save {name!r} is format {payload.get('format')}, this build reads {FORMAT_VERSION}")
    return Loaded(world=payload["world"], same_build=payload.get("build") == build_fingerprint())


def list_saves() -> list[str]:
    if not SAVES_DIR.exists():
        return []
    return sorted(p.stem for p in SAVES_DIR.glob("*.save"))
