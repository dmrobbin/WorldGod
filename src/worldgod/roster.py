"""The class roster's target shape: how many classes each caste, family and tier must have.

The targets come from docs/CLASS_REDESIGN_GOAL.md (section 0.1). A roster that does not match them is reported by
problems(), so a batch that is missing a class, or has one too many, fails validation.
"""
from __future__ import annotations

from collections import Counter

# (caste, family): {tier: number of classes}
TARGETS: dict[tuple[str, str], dict[str, int]] = {
    ("combat", "martial"): {"basic": 7, "advanced": 7, "epic": 4},
    ("combat", "arcane"): {"basic": 3, "advanced": 6, "epic": 3},
    ("noble", "social"): {"basic": 5, "advanced": 3, "epic": 3},
    ("noble", "succession"): {"basic": 3, "advanced": 2, "epic": 2},
    ("noble", "faith"): {"basic": 6, "advanced": 3, "epic": 2},
    ("laborer", "labor"): {"basic": 1, "advanced": 6, "epic": 6},
}


# The classes the engine falls back on or creates by itself. Changing the roster means changing these, not hunting
# for class names through the code.
DEFAULT_CLASS = "swordsman"       # a person with no class named (the player and the untagged)
RAIDER_CLASS = "reaver"           # bandit raiders who strike a region
MILITIA_CLASS = "pikeman"         # militia the realm raises
CROWN_GUARD_CLASS = "sentinel"    # the crown's own guards

# Royal succession (goal doc section 4). An heir of this class takes the monarch class when the monarch dies.
ROYAL_HEIRS: dict[str, str] = {"prince": "king", "princess": "queen"}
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


def draft_open(world, region_id: str) -> bool:
    """Whether the realm may take another commoner of this region into the militia: config `militia.keep_commoners` is the share of a region's people who are
    left at their work (0 means no limit, as it was). The villagers are the ones who farm, mine and fish; a militia drawn from all of them leaves no one to feed it."""
    keep = (world.settings.get("militia") or {}).get("keep_commoners", 0.0)
    if keep <= 0:
        return True
    people = world.people_in(region_id)
    commoners = sum(1 for p in people if p.faction is None and p.cls == "villager")
    return commoners - 1 >= keep * len(people)
