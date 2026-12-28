"""The spell book and spell focus: arcane people learn spells from the lists their class may draw on, and can focus a
spell they know to make it stronger.

A spell is in content.spells (spells.yaml). It is merged into content.abilities when the content loads, so the fight,
the builder and the play screens cast it like any other ability. What a person knows is person.known_spells. The picks
they have not spent are person.spell_picks (granted by a skill's spell_picks) and person.focus_picks (granted by a
skill's focus_picks), given when the skill is learned (skills.learn).

A class names the spell lists it may learn from with spell_lines (classes.yaml). A spell's tier must not be higher than
the class's tier. A spell is cast once the person reaches the level its tier needs (config spells.tier_level).
"""
from __future__ import annotations

TIER_RANK = {"basic": 0, "advanced": 1, "epic": 2}
KINDS = ("damage", "heal", "buff", "debuff", "cleanse")
TARGETS = ("one_enemy", "all_enemies", "one_ally", "all_allies", "self")
DAMAGE_TYPES = ("slashing", "piercing", "bludgeoning", "fire", "ice", "lightning", "poison", "arcane", "void",
                "force", "radiant", "necrotic", "psychic")


def split_effects(effects) -> tuple[list[str], list[dict]]:
    """A spell's effects as (statuses it removes, statuses it applies). A cleanse spell writes its effects as a mapping
    with `cleanse` and `apply`; every other spell lists the statuses it applies."""
    if isinstance(effects, dict):
        return list(effects.get("cleanse", []) or []), list(effects.get("apply", []) or [])
    return [], list(effects or [])


def usable_by(content, cls: str, spell_id: str) -> bool:
    """Whether the class may learn and cast the spell: its list is one the class draws on, and its tier is not above the class's."""
    spell = content.spells.get(spell_id)
    spec = content.classes.get(cls)
    if spell is None or spec is None:
        return False
    if spell["line"] not in spec.get("spell_lines", []):
        return False
    return TIER_RANK[spell["tier"]] <= TIER_RANK[spec.get("tier", "basic")]


def level_needed(content, spell_id: str) -> int:
    """The level a spell can be cast at: its own `level` where the spell names one (the element trees' spells, which their level 1 Spell Book teaches), else its tier's."""
    spell = content.spells[spell_id]
    return int(spell["level"]) if "level" in spell else int(content.config["spells"]["tier_level"][spell["tier"]])


def has_spell_book(content, person) -> bool:
    """Whether the person has a Spell book skill (any class's: a skill that grants spell picks). A book can teach a spell to anyone, but only
    someone with the skill can cast what they know."""
    return any(content.skills.get(sid, {}).get("spell_picks", 0) > 0 for sid in person.skills)


def castable(content, person) -> list[str]:
    """The spells the person can cast now: every spell they know, at the level its tier needs, if they have a Spell book skill. A spell carried over
    from another line stays castable; only picks are limited to the lists the class draws on (usable_by)."""
    if not has_spell_book(content, person):
        return []
    return [s for s in person.known_spells if s in content.spells and person.level >= level_needed(content, s)]


def uncastable(content, person) -> dict[str, str]:
    """The spells the person knows and cannot cast now, each with the reason in words: {spell id: "Needs the Spell book skill."}. They stay in the book."""
    book = has_spell_book(content, person)
    out = {}
    for s in person.known_spells:
        if s not in content.spells:
            continue
        if not book:
            out[s] = "Needs the Spell book skill."
        elif person.level < level_needed(content, s):
            out[s] = f"Needs level {level_needed(content, s)}."
    return out


def focus_multiplier(content, tiers: int) -> float:
    """The power a spell gets from its focus: each tier adds a share of its base power."""
    return 1 + content.config["spells"]["focus_bonus"] * tiers


def pick_spell(world, person, content, spell_id: str) -> None:
    """Spend a spell book pick on a spell. Raises ValueError with the reason if it cannot be learned."""
    if person.spell_picks <= 0:
        raise ValueError("no spell book picks to spend")
    if spell_id not in content.spells:
        raise ValueError("there is no such spell")
    if spell_id in person.known_spells:
        raise ValueError("the spell is already known")
    if not usable_by(content, person.cls, spell_id):
        raise ValueError(f"a {person.cls.replace('_', ' ')} cannot learn {content.spells[spell_id]['label']}")
    person.known_spells.append(spell_id)
    person.spell_picks -= 1


def focus_spell(world, person, content, spell_id: str) -> None:
    """Spend a spell focus pick on a known spell, making it stronger. Raises ValueError if it cannot."""
    if person.focus_picks <= 0:
        raise ValueError("no spell focus picks to spend")
    if spell_id not in person.known_spells:
        raise ValueError("only a known spell can take focus")
    cap = content.config["spells"]["max_focus"]
    if person.focus.get(spell_id, 0) >= cap:
        raise ValueError(f"{content.spells[spell_id]['label']} already has its most focus")
    person.focus[spell_id] = person.focus.get(spell_id, 0) + 1
    person.focus_picks -= 1


# What a computer-played caster learns: the kinds in this proportion (a damage spell for every two others), so a book of two gives a damage spell and a
# heal where its lists have one, and a later book adds more of what the person has least of.
KIND_SHARE = {"damage": 2.0, "heal": 1.0, "buff": 1.0, "debuff": 1.0, "cleanse": 0.5}
KIND_ORDER = {kind: i for i, kind in enumerate(KINDS)}


def spend_picks(world, person, content) -> None:
    """Spend a computer-played person's spell book and spell focus picks, as a sensible player would (nothing else ever does: a player's own picks wait for
    their answer). A spell pick goes to a spell the person can cast now (a pick with none to learn waits for a later level), of the kind they have least of
    against KIND_SHARE and, within a kind, the strongest; a focus pick goes to the strongest damage spell they know that can take more, then the next."""
    abilities = content.abilities
    while person.spell_picks > 0:
        options = [sid for sid in sorted(content.spells) if sid not in person.known_spells and usable_by(content, person.cls, sid)
                   and person.level >= level_needed(content, sid)]
        if not options:
            break
        have = {kind: sum(1 for s in person.known_spells if s in content.spells and content.spells[s]["kind"] == kind) for kind in KINDS}
        prefer = (content.classes.get(person.cls) or {}).get("spell_prefer")   # a class may name the kind its computer-played people pick first (the Order Cleric's heal)
        best = min(options, key=lambda sid: (have[content.spells[sid]["kind"]] / KIND_SHARE[content.spells[sid]["kind"]], content.spells[sid]["kind"] != prefer,
                                             KIND_ORDER[content.spells[sid]["kind"]], -float(abilities[sid].get("scale", 0.0)), sid))
        person.known_spells.append(best)
        person.spell_picks -= 1
    cap = content.config["spells"]["max_focus"]
    while person.focus_picks > 0:
        known = [s for s in person.known_spells if s in content.spells and person.focus.get(s, 0) < cap and person.level >= level_needed(content, s)]
        if not known:
            break
        best = min(known, key=lambda sid: (content.spells[sid]["kind"] != "damage", -float(abilities[sid].get("scale", 0.0)), person.focus.get(sid, 0), sid))
        person.focus[best] = person.focus.get(best, 0) + 1
        person.focus_picks -= 1


def keep(person, content, kept: list[str]) -> None:
    """Keep only the spells on this list: the rest are forgotten, and so is their focus."""
    person.known_spells = [s for s in kept if s in content.spells]
    person.focus = {s: n for s, n in person.focus.items() if s in person.known_spells}


def spell_problems(content) -> list[str]:
    """What is wrong with the spell catalogue, as readable lines. Empty means it is consistent."""
    errors = []
    lines_taught = {line for spec in content.classes.values() for line in spec.get("spell_lines", [])}
    for sid, s in sorted(content.spells.items()):
        where = f"spell {sid}"
        if s.get("line") not in lines_taught:
            errors.append(f"{where}: no class draws on the {s.get('line')} list")
        if s.get("tier") not in TIER_RANK:
            errors.append(f"{where}: unknown tier {s.get('tier')}")
        if s.get("kind") not in KINDS:
            errors.append(f"{where}: unknown kind {s.get('kind')}")
        if s.get("target") not in TARGETS:
            errors.append(f"{where}: unknown target {s.get('target')}")
        if s.get("kind") == "damage" and s.get("type") not in DAMAGE_TYPES:
            errors.append(f"{where}: a damage spell needs a damage type, not {s.get('type')}")
        if s.get("kind") != "damage" and not isinstance(s.get("effects", []), (list, dict)):
            errors.append(f"{where}: effects must be a list or a mapping")
        if isinstance(s.get("effects"), dict) and s.get("kind") not in ("cleanse", "heal"):
            errors.append(f"{where}: only a cleanse or heal spell writes effects as a mapping")
        if "level" in s and (isinstance(s["level"], bool) or not isinstance(s["level"], int) or not 1 <= s["level"] <= 100):
            errors.append(f"{where}: level is a whole number from 1 to 100")
    return errors
