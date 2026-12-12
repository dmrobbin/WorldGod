"""Proper names, made from the syllable lists in places.yaml (docs/LOCATION_MODEL.md, 4.7) and, for people, config.yaml `names:`.

A name is an onset, a vowel, sometimes a coda, and an ending: "Thorin" is not one, but "Dravis" and "Kelmor" are the shape. The
lists are original. A designer edits them in content/places.yaml, and fills `avoid` with names that must never come out.
Nothing here draws from a shared stream: every caller hands in its own random.Random, keyed by what the name is for.
"""
from __future__ import annotations

import random
import re

MIN_LENGTH, MAX_LENGTH = 4, 9
VOWELS = "aeiouy"
TRIES = 50   # redraws before a name gives up: a clash is rare, so this is a safety limit, not a plan


def upfirst(text: str) -> str:
    """The first letter a capital and the rest as it was: str.capitalize() would lower rank letters ("Rank a ... rank f")."""
    return text[:1].upper() + text[1:]


_SMALL = frozenset("a an and as at but by for in nor of on or the to vs".split())


def title_case(text: str) -> str:
    """A name or label in title case the way it is written in English: "warlord_of_blades" is "Warlord of Blades", "queen's guard" is "Queen's Guard" (str.title() gives
    "Warlord Of Blades" and "Queen'S Guard"). Underscores are spaces; small words stay lower case except the first; a hyphenated word is capitalised part by part."""
    words = text.replace("_", " ").split(" ")
    out = []
    for i, w in enumerate(words):
        if i and w.lower() in _SMALL:
            out.append(w.lower())
        else:
            out.append("-".join(p[:1].upper() + p[1:].lower() for p in w.split("-")))
    return " ".join(out)


def is_usable(word: str, avoid=()) -> bool:
    """4 to 9 letters, no letter three times in a row, and not a name that must never come out."""
    if not MIN_LENGTH <= len(word) <= MAX_LENGTH:
        return False
    if any(a == b == c for a, b, c in zip(word, word[1:], word[2:])):
        return False
    return word.lower() not in {a.lower() for a in avoid}


def make_name(rng, syllables: dict, avoid=(), taken=(), ok=None) -> str:
    """One capitalised name from the syllable lists. `taken` is every name already in use (any case), and is never repeated.
    A coda goes in about half the time, and always where the nucleus and the ending would otherwise run two vowels together
    (so "Zean" becomes "Zenan"). Raises ValueError after TRIES redraws, which means the lists are too small."""
    used = {t.lower() for t in taken}
    for _ in range(TRIES):
        onset, nucleus, ending = rng.choice(syllables["onset"]), rng.choice(syllables["nucleus"]), rng.choice(syllables["ending"])
        coda = rng.choice(syllables["coda"])
        keep_coda = rng.random() < 0.5 or (nucleus[-1] in VOWELS and ending[0] in VOWELS)
        word = onset + nucleus + (coda if keep_coda else "") + ending
        if is_usable(word, avoid) and word.lower() not in used and (ok is None or ok(word)):
            return word.capitalize()
    raise ValueError(f"no free name after {TRIES} tries: the syllable lists are too small for the names already used")


def join(name: str, suffix: str) -> str:
    """A name and a suffix, with a doubled letter at the join dropped: Axis + ford is Axisford, Axis + stead is Axistead."""
    if name and suffix and name[-1].lower() == suffix[0].lower():
        suffix = suffix[1:]
    return name + suffix


def apply_pattern(pattern: str, name: str) -> str:
    """Fill a pattern that has {name} in it. A suffix written straight after {name} ("{name}ford") is joined, so no letter
    doubles; a space after it keeps the words apart ("{name} Town"). Other tokens are left for the caller."""
    before, _, after = pattern.partition("{name}")
    if after and after[0].isalpha():
        return before + join(name, after)
    return before + name + after


# --- people ------------------------------------------------------------------------

PLACEHOLDER = re.compile(r"^.+ \d+ of .+$")   # "Blacksmith 21 of Capital": the stand-in name a generated townsperson was given


def person_config(content) -> dict | None:
    """The `names:` section of config.yaml: given and family syllable lists, bynames, byname_chance and avoid. None if the
    content has none, and then generated people keep whatever name they were made with."""
    return content.config.get("names") or None


def taken_person_names(world) -> set:
    """Every name a person holds or has held, lower case: the living, the dead and the scattered."""
    return {p.name.lower() for group in (world.npcs, world.dead, world.scattered) for p in group.values()}


def easy_to_say(word: str) -> bool:
    """No run of three consonants or three vowels (y counts as a vowel): the join of two syllables is often where a name goes wrong."""
    kinds = ["v" if ch in VOWELS else "c" for ch in word.lower()]
    return not any(a == b == c for a, b, c in zip(kinds, kinds[1:], kinds[2:]))


def person_name(rng, cfg: dict, taken=()) -> str:
    """A given name and a family name or byname ("Dravis Kelmore", "Brenna the Quiet"), whole name never one in `taken`.
    Given names may repeat among people; the whole name may not. Raises ValueError if the lists are too small."""
    avoid = cfg.get("avoid") or ()
    used = {t.lower() for t in taken}
    for _ in range(TRIES):
        given = make_name(rng, cfg["given"], avoid, ok=easy_to_say)
        if cfg.get("bynames") and rng.random() < cfg.get("byname_chance", 0.0):
            family = rng.choice(cfg["bynames"])
        else:
            family = make_name(rng, cfg["family"], avoid, ok=easy_to_say)
        name = f"{given} {family}"
        if name.lower() not in used:
            return name
    raise ValueError(f"no free person name after {TRIES} tries: the name lists are too small for the people in the world")


def name_person(world, content, person_id: str, taken: set | None = None) -> str | None:
    """The name a generated person gets, drawn from a stream of their own (keyed by the world's seed and their id, so no
    other stream moves and the same person always gets the same name). `taken` is the running set of names in use: pass it
    when naming many people in a row, and the new name is added to it. None if the content has no `names:` section."""
    cfg = person_config(content)
    if cfg is None:
        return None
    if taken is None:
        taken = taken_person_names(world)
    name = person_name(random.Random(f"{world.seed}:person:{person_id}"), cfg, taken)
    taken.add(name.lower())
    return name
