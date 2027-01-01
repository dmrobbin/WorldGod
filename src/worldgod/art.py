"""The game's pictures: a monster stage's 64 x 64 image, where one has been drawn.

Images live in the repo's `art/` folder, one per stage at `art/monsters/<line id>/<stage id>.png`. The page is sent an address (`/art/monsters/...`)
only for an image that is there, so a stage with no art looks as it always has. A stage's name can change; its image goes by its id."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

ART_DIR = Path(__file__).resolve().parents[2] / "art"
ART_TYPES = {".png": "image/png"}
_PART = re.compile(r"[a-z0-9_]+")


@lru_cache(maxsize=None)
def monster_art(line_id: str, stage_id: str) -> str:
    """The address of a line stage's image ("/art/monsters/chick/chick.png"), or "" when none is drawn."""
    if not (line_id and stage_id and _PART.fullmatch(line_id) and _PART.fullmatch(stage_id)):
        return ""
    return f"/art/monsters/{line_id}/{stage_id}.png" if (ART_DIR / "monsters" / line_id / f"{stage_id}.png").is_file() else ""


def art_of(person) -> str:
    """A person's image: a monster's stage's, else "" (people have no portraits yet)."""
    return monster_art(str(getattr(person, "monster_line", "") or ""), str(getattr(person, "stage", "") or ""))


def art_file(path: str) -> Path | None:
    """The file an `/art/...` address names, or None when the address is not one of ours (a wrong folder, a `..`, another file type) or nothing is there."""
    parts = path.split("/")
    if len(parts) != 3 or parts[0] != "monsters" or not _PART.fullmatch(parts[1]):
        return None
    stem, dot, ext = parts[2].rpartition(".")
    if not dot or not _PART.fullmatch(stem) or f".{ext}" not in ART_TYPES:
        return None
    target = ART_DIR / "monsters" / parts[1] / parts[2]
    return target if target.is_file() else None
