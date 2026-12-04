"""Proper names, made from the syllable lists in places.yaml (docs/LOCATION_MODEL.md, 4.7).

A name is an onset, a vowel, sometimes a coda, and an ending: "Thorin" is not one, but "Dravis" and "Kelmor" are the shape. The
lists are original. A designer edits them in content/places.yaml, and fills `avoid` with names that must never come out.
Nothing here draws from a shared stream: every caller hands in its own random.Random, keyed by what the name is for.
"""
from __future__ import annotations

MIN_LENGTH, MAX_LENGTH = 4, 9
VOWELS = "aeiouy"
TRIES = 50   # redraws before a name gives up: a clash is rare, so this is a safety limit, not a plan


def is_usable(word: str, avoid=()) -> bool:
    """4 to 9 letters, no letter three times in a row, and not a name that must never come out."""
    if not MIN_LENGTH <= len(word) <= MAX_LENGTH:
        return False
    if any(a == b == c for a, b, c in zip(word, word[1:], word[2:])):
        return False
    return word.lower() not in {a.lower() for a in avoid}


def make_name(rng, syllables: dict, avoid=(), taken=()) -> str:
    """One capitalised name from the syllable lists. `taken` is every name already in use (any case), and is never repeated.
    A coda goes in about half the time, and always where the nucleus and the ending would otherwise run two vowels together
    (so "Zean" becomes "Zenan"). Raises ValueError after TRIES redraws, which means the lists are too small."""
    used = {t.lower() for t in taken}
    for _ in range(TRIES):
        onset, nucleus, ending = rng.choice(syllables["onset"]), rng.choice(syllables["nucleus"]), rng.choice(syllables["ending"])
        coda = rng.choice(syllables["coda"])
        keep_coda = rng.random() < 0.5 or (nucleus[-1] in VOWELS and ending[0] in VOWELS)
        word = onset + nucleus + (coda if keep_coda else "") + ending
        if is_usable(word, avoid) and word.lower() not in used:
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
