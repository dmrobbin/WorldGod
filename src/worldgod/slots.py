"""The save slots a player sees (docs/MENUS_G7.md, M9): two rotating autosaves and three manual slots.

A slot is a save (saves.save with trim and compress: the logs nothing reads again are dropped and the rest is compressed) and a small JSON
file beside it, so listing the slots never reads a world. The slot names are fixed, so a name a player types never reaches the file system.

The sidecar says what a card shows: where and when in the game, who, how big, and what built it. A card that cannot be loaded says why
(damaged, or written by a newer game) and a card from another build says that loading it runs the game as it was then.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import saves, schedule

AUTO = ("auto-1", "auto-2")
MANUAL = ("slot-1", "slot-2", "slot-3")
LABELS = {"auto-1": "Autosave 1", "auto-2": "Autosave 2", "slot-1": "Slot 1", "slot-2": "Slot 2", "slot-3": "Slot 3"}
WARNING = "Loading replaces the whole world with this save. Everything that has happened since it was made is lost."


def valid(slot: str) -> bool:
    return slot in LABELS


def _sidecar(slot: str) -> Path:
    return saves.SAVES_DIR / f"{slot}.json"


def _read_meta(slot: str) -> dict | None:
    try:
        meta = json.loads(_sidecar(slot).read_text(encoding="utf-8"))
        return meta if isinstance(meta, dict) else None
    except (OSError, ValueError):
        return None


def _where(world, person) -> str:
    place = world.places.get(person.place) if person.place else None
    site = world.sites.get(person.site) if person.site else None
    if place is not None and site is not None and site.kind == "settlement":
        return f"{place.name} in {site.name}"
    return place.name if place is not None else site.name if site is not None else ""


def _kind(content, person) -> str:
    """What a card calls a character where a human has a class: a monster's stage ("Blue Slime"), else the class id."""
    from .playerview import species_of
    return species_of(content, person) or person.cls


def write(world, content, slot: str, person, reason: str) -> dict:
    """Save the world into this slot, with its card. `person` is the character the card names. Returns the card."""
    if not valid(slot):
        raise ValueError("that is not a save slot")
    began = time.perf_counter()
    path = saves.save(world, slot, trim=True, compress=True)
    meta = {"slot": slot, "kind": "auto" if slot in AUTO else "manual", "reason": reason,
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"), "beat": world.cycle, "when": schedule.calendar_at(world.cycle, content).label,
            "character": {"name": person.name, "cls": _kind(content, person), "level": person.level, "rank": person.rank}, "where": _where(world, person),
            "format": saves.FORMAT_VERSION, "build": saves.build_fingerprint(), "bytes": path.stat().st_size, "seconds": round(time.perf_counter() - began, 2)}
    tmp = _sidecar(slot).with_suffix(".tmp")
    tmp.write_text(json.dumps(meta), encoding="utf-8")
    tmp.replace(_sidecar(slot))
    return meta


def next_auto() -> str:
    """The autosave slot to write: an empty one first, else the older of the two."""
    saved = {}
    for slot in AUTO:
        meta = _read_meta(slot)
        saved[slot] = (meta or {}).get("beat", -1) if saves.save_path(slot).exists() and meta else -1
    return min(AUTO, key=lambda s: (saved[s], s))


def card(slot: str, build: str | None = None) -> dict:
    """One slot as the window shows it: {"slot", "label", "kind", "empty", ...}. A slot that holds something has its sidecar's fields, and "ok",
    "same_build", "warning" and, when it cannot be loaded, "problem"."""
    build = build or saves.build_fingerprint()
    row = {"slot": slot, "label": LABELS[slot], "kind": "auto" if slot in AUTO else "manual", "empty": True}
    path = saves.save_path(slot)
    meta = _read_meta(slot)
    if not path.exists():
        if meta is not None:
            row.update(empty=False, ok=False, problem="The save file is gone; only its card is left.")
        return row
    row["empty"] = False
    size = path.stat().st_size
    if meta is None:
        row.update(ok=size > 0, bytes=size, same_build=None, warning=WARNING,
                   **({} if size > 0 else {"problem": "This save is empty."}),
                   **({"note": "Its details were not saved, so its time and place are not known."} if size > 0 else {}))
        return row
    row.update({k: meta.get(k) for k in ("reason", "saved_at", "beat", "when", "character", "where", "format", "seconds")}, bytes=size)
    row["same_build"] = meta.get("build") == build
    row["ok"], row["warning"] = True, WARNING
    if not isinstance(meta.get("format"), int) or meta["format"] > saves.FORMAT_VERSION:
        row["ok"] = False
        row["problem"] = f"Saved by a newer version of the game (format {meta.get('format')}); this one reads up to {saves.FORMAT_VERSION}."
    elif size <= 0 or meta.get("bytes") not in (None, size):
        row["ok"] = False
        row["problem"] = "The save file does not match its card: it may be damaged."
    elif not row["same_build"]:
        row["warning"] = WARNING + " It was made by a different version of the game, so it plays as that version did."
    return row


def listing() -> dict:
    build = saves.build_fingerprint()
    return {"slots": [card(s, build) for s in MANUAL], "auto": [card(s, build) for s in AUTO]}
