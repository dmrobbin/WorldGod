"""Where a skill comes from and how it ranks, for the combat skill list (a fight's wait view): each ability and passive a player's character has, with its source, the name of what
teaches it, a rank label and one integer to sort by, so the page groups and orders the list without rules of its own. View only: nothing here changes the game.

source: "class" (a class or a family's training), "spell" (a known spell), "species" (a monster's stage), "mutation" (a body part), "scroll".
rank: a human's class tier ("Basic", "Advanced", "Epic"), a monster's stage rating ("F" to "A"), a part's tier ("T1" to "T3"), a spell's tier.
rank_order: higher is better. A class or spell skill is its tier (1 to 3) times 1000 plus the level it is learned at; a species skill is its stage's rating (F is 1, A is 6) times 1000 plus
the level; a body part is its tier times 10; a scroll is 0. A monster's species skills therefore sort above its parts, and a scroll sorts last."""
from __future__ import annotations

from .names import title_case

TIER_ORDER = {"basic": 1, "advanced": 2, "epic": 3}
RATING_ORDER = {"F": 1, "E": 2, "D": 3, "C": 4, "B": 5, "A": 6}
UNRANKED = {"source": "class", "from": "", "rank": "", "rank_order": 0, "learned_level": None}


def _tier_label(tier: str) -> str:
    return str(tier or "basic").capitalize()


def _class_rank(content, spec: dict) -> dict:
    cls = spec.get("class")
    level = int(spec.get("level", 1))
    if cls in content.classes:
        tier = content.classes[cls].get("tier", "basic")
        return {"source": "class", "from": title_case(cls), "rank": _tier_label(tier), "rank_order": TIER_ORDER.get(tier, 1) * 1000 + level, "learned_level": level}
    family = spec.get("family")
    if family:   # a family's own training: every class of the family can learn it, at the base tier
        return {"source": "class", "from": title_case(family) + " training", "rank": "Basic", "rank_order": TIER_ORDER["basic"] * 1000 + level, "learned_level": level}
    return dict(UNRANKED)


def _species_rank(content, spec: dict) -> dict:
    line = content.monsters.get(spec["monster"]) or {}
    stage = next((s for s in line.get("stages", []) if s.get("id") == spec.get("stage")), {})
    rating = str(stage.get("rating", "") or "")
    level = int(spec.get("level", 1))
    return {"source": "species", "from": title_case(str(stage.get("label") or spec.get("stage") or "")), "rank": rating, "rank_order": RATING_ORDER.get(rating, 0) * 1000 + level, "learned_level": level}


def skill_rank(content, sid: str) -> dict:
    """{"source", "from", "rank", "rank_order", "learned_level"} for a skill of the skill table."""
    spec = content.skills[sid]
    return _species_rank(content, spec) if spec.get("monster") else _class_rank(content, spec)


def spell_rank(content, spell_id: str, scroll: bool = False) -> dict:
    """The same for a spell: its tier and the level that tier needs. A scroll keeps the spell's tier but sorts last."""
    from .spells import level_needed
    spec = content.spells[spell_id]
    tier = spec.get("tier", "basic")
    if scroll:
        return {"source": "scroll", "from": "Scroll", "rank": _tier_label(tier), "rank_order": 0, "learned_level": None}
    level = level_needed(content, spell_id)
    return {"source": "spell", "from": title_case(spec.get("line", "")) or "Spell book", "rank": _tier_label(tier), "rank_order": TIER_ORDER.get(tier, 1) * 1000 + level, "learned_level": level}


def part_rank(content, slot: str, mid: str) -> dict:
    from . import monsters
    spec = content.mutations.get(mid) or {}
    tier = int(spec.get("tier", 1))
    return {"source": "mutation", "from": monsters.slot_label(content, slot), "rank": f"T{tier}", "rank_order": tier * 10, "learned_level": None}


def ability_ranks(world, person) -> dict:
    """{ability id: rank row} for every move the person's skills and spells give. Where several skills share one move (K1) the one learned last gives it its row."""
    from .skills import replaced
    content = world.content
    gone = replaced(content, person)
    out: dict = {}
    for sid in person.skills:   # in the order learned: the last skill on a move names it
        spec = content.skills.get(sid) or {}
        if spec.get("ability") and sid not in gone:
            out[spec["ability"]] = skill_rank(content, sid)
    for spell in getattr(person, "known_spells", ()):
        if spell in content.spells:
            out[spell] = spell_rank(content, spell)
    return out


def passives_of(world, person) -> list[dict]:
    """The person's passive skills, and a monster's body parts, as rows: {"id", "label", "text", "on" (switched on), plus the rank fields}. Highest rank first."""
    from .skills import in_tree, replaced
    from . import monsters
    content = world.content
    gone = replaced(content, person)
    rows = []
    for sid in person.skills:
        spec = content.skills.get(sid) or {}
        if spec.get("kind") != "passive" or sid in gone:
            continue
        if not in_tree(content, person.cls, sid):   # a passive of another line (G13) is off: not listed here (the seat counts it, the Skills window shows it)
            continue
        rows.append({"id": sid, "label": spec.get("label") or title_case(sid), "text": spec.get("description", ""), "on": sid in person.active_skills, **skill_rank(content, sid)})
    for slot, mid in (getattr(person, "mutations", None) or {}).items():
        spec = content.mutations.get(mid)
        if spec:
            rows.append({"id": mid, "label": spec.get("label", mid), "text": monsters.mutation_words(spec), "on": True, **part_rank(content, slot, mid)})
    return sorted(rows, key=lambda r: (-r["rank_order"], r["label"]))
