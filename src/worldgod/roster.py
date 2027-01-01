"""The class roster's target shape: how many classes each caste, family and tier must have.

The targets come from docs/CLASS_REDESIGN_GOAL.md (section 0.1). A roster that does not match them is reported by
problems(), so a batch that is missing a class, or has one too many, fails validation.
"""
from __future__ import annotations

from collections import Counter

# (caste, family): {tier: number of classes}
TARGETS: dict[tuple[str, str], dict[str, int]] = {
    ("combat", "martial"): {"basic": 7, "advanced": 16, "epic": 15},   # Holy Champion (2026-12-29): advanced 15 to 16 for the Sacred Armsman (a special class of martial and faith, counted under its first family); G14 T26 (2026-12-27): advanced 14 to 15 for the Phalanx Spear, epic 14 to 15 for the Phalanx Marshal; G14 T20 (2026-12-27): advanced 13 to 14 for the Vanguard, epic 11 to 14 for the Dragoon, the Ravager and the Lord of the Line (T21 moves it again); G14 T19 (2026-12-27): basic 6 to 7 for the Archer, advanced 10 to 13 for the Sharpshooter, the Warbow and the Martial Artist, epic 8 to 11 for the Marksman, the Arrowstorm and the Grandmaster (T20 and T21 move it again); G14 T18 (2026-12-27): advanced 9 to 10 for the Ranger, epic 6 to 8 for the Blade Virtuoso and the Deadeye (T19 to T21 move it again); G14 T17 (2026-12-27): was advanced 7, epic 4; the Blade Dancer and the Warbreaker are two more advanced classes, the Sword Saint and the Dreadnought two more epic ones (T18 to T21 move it again)
    ("combat", "arcane"): {"basic": 3, "advanced": 9, "epic": 12},   # (2026-12-31: epic 11 to 12 for the Elemental Avatar, a special class its quest opens) G14 T12 (2026-12-27): was advanced 6, epic 3; the Fire, Ice and Lightning Mage are three more advanced classes, the Pyromancer, Cryosorcerer, Stormcaster and Elementalist four more epic ones ; G14 T13 (2026-12-27): epic 7 to 8 for the Runeblade, a new epic class (T14 to T16 move it again); G14 T15 (2026-12-27): epic 8 to 9 for the Rune Master; G14 T16 (2026-12-27): epic 9 to 11 for the Phantasmist and the Dominator
    ("noble", "social"): {"basic": 5, "advanced": 3, "epic": 3},
    ("noble", "succession"): {"basic": 3, "advanced": 2, "epic": 2},
    ("noble", "faith"): {"basic": 6, "advanced": 1, "epic": 0},   # G14 T21 (2026-12-27): the High Priest, Inquisitor, Saint and Grand Inquisitor became the combat Clerics (advanced 3 to 1, epic 2 to 0); the old priest basics and the Evangelist stay
    ("combat", "faith"): {"basic": 2, "advanced": 2, "epic": 2},   # G14 T21: the Order Cleric, High Priest, Saint; the Chaos Cleric, Inquisitor, Grand Inquisitor
    ("laborer", "labor"): {"basic": 1, "advanced": 6, "epic": 6},
}


# The classes the engine falls back on or creates by itself. Changing the roster means changing these, not hunting
# for class names through the code.
DEFAULT_CLASS = "fighter"       # a person with no class named (the player and the untagged)
RAIDER_CLASS = "reaver"           # bandit raiders who strike a region
MILITIA_CLASS = "pikeman"         # militia the realm raises
CROWN_GUARD_CLASS = "sentinel"    # the crown's own guards

# Royal succession (goal doc section 4). An heir of this class takes the monarch class when the monarch dies.
ROYAL_HEIRS: dict[str, str] = {"prince": "king", "princess": "queen"}
# TEMPORARY (G14 T5): the class ids that were renamed, old to new. `canonical_class` lets an old id given from outside (an API call, a script,
# an old tool) find its class. Content and saves carry their own ids, so nothing inside the engine looks at this. Remove it once nothing outside
# names an old id (the migration step of docs/CLASS_TREES_G14.md section 7 moves the saves).
CLASS_ALIASES: dict[str, str] = {"conjurer": "arcanist", "swordsman": "fighter", "skirmisher": "rogue", "duelist": "rogue"}   # the Duelist merged into the Rogue (T5b)


def canonical_class(cid, content=None):
    """The current id of a class named by an old id (the temporary alias table); any other id comes back unchanged. Given the content, an id that content
    itself defines is left alone: a world carries its own content (an old save keeps the ids it was written with), and the alias is only for an id the content lacks."""
    if not isinstance(cid, str) or (content is not None and cid in content.classes):
        return cid
    return CLASS_ALIASES.get(cid, cid)


SKILL_ALIASES: dict[str, str] = {"swordsmans_drill": "fighters_drill"}  # the skills whose ids carried a class id; `conjurer_identity` (Spark Mind) is gone from the content (G14 T12), so it is not mapped: alias_person drops it


def alias_person(person, content) -> None:
    """Rewrite what a person holds from the old class and skill ids to the current ones (the temporary alias tables; the save migration of docs/CLASS_TREES_G14.md
    section 7 will do this for a whole world). An id the content defines is left alone; a skill id the content no longer defines (and no alias maps) is dropped, so an old
    save does not carry a dead id (G14 T12: Spark Mind)."""
    def cid(c):
        return canonical_class(c, content)

    def sid(s):
        return s if s in content.skills else SKILL_ALIASES.get(s)   # None: the content has no such skill any more
    person.cls = cid(person.cls)
    history: dict[str, int] = {}
    for c, n in (person.class_history or {}).items():   # two old classes that became one keep the higher level (a prerequisite once met stays met)
        history[cid(c)] = max(n, history.get(cid(c), 0))
    person.class_history = history
    person.class_log = [(cid(c), n) for c, n in (person.class_log or [])]
    skills: list[str] = []
    for s in person.skills:   # a skill two old ids became is held once
        if sid(s) and sid(s) not in skills:
            skills.append(sid(s))
    person.skills = skills
    person.active_skills = list(dict.fromkeys(sid(s) for s in person.active_skills if sid(s)))
    levels: dict[str, int] = {}
    for s, n in (person.skill_levels or {}).items():
        if sid(s):
            levels[sid(s)] = min(n, levels.get(sid(s), n))
    person.skill_levels = levels


MONARCH = "king"  # the fallback monarch class when no heir is alive and a Succession member takes the throne
SUCCESSION_FAMILY = "succession"


def total() -> int:
    """How many classes the whole roster should have."""
    return sum(sum(tiers.values()) for tiers in TARGETS.values())


def problems(content) -> list[str]:
    """Where the classes differ from the targets. Monsters (no caste) are not part of the roster and are skipped."""
    actual: Counter = Counter()
    for cid, cls in content.classes.items():
        caste = cls.get("caste")
        if not caste:
            continue
        actual[(caste, cls.get("family"), cls.get("tier", "basic"))] += 1
    out = []
    for (caste, family), tiers in TARGETS.items():
        for tier, want in tiers.items():
            have = actual.get((caste, family, tier), 0)
            if have != want:
                out.append(f"roster: {caste}/{family}/{tier} has {have} classes, the target is {want}")
    known = {(c, f, t) for (c, f), tiers in TARGETS.items() for t in tiers}
    for key, have in actual.items():
        if key not in known:
            out.append(f"roster: {key[0]}/{key[1]}/{key[2]} has {have} classes, which the roster does not allow")
    return out
