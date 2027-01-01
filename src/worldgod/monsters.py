"""Monsters evolve along a line instead of changing class.

A monster belongs to a line (content/monsters.yaml) and is at one of its stages. It stores bio-mass: each cycle the brood
eats, the monsters on a line gain bio-mass (config monsters.biomass_per_food per unit eaten). Evolving to the next stage
needs the stage's requirements met, and spends its bio-mass cost. Essence is a monster's mana: the stage sets the pool.

A stage teaches its own skills (defined in monsters.yaml and merged into the skill table with `monster` and `stage`
keys), so abilities and passives work through the same engine as people's skills.

Lines are kept in one line for now; the code takes a line id everywhere so more lines can come later.
"""
from __future__ import annotations

import random

from .combat import DAMAGE_TYPES, SELF_STATUSES, STAT_STATUSES, STATUSES, TURN_STATUSES
from .enchant_keys import known_key
from .model import Event
from .names import title_case

STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")
KINDS = ("passive", "active")
# The effect keys the engine reads (see skills.passive_total and combat.combatant_of_person).
EFFECT_KEYS = {"strength", "attack", "defence", "per_ally", "rally", "craft", "recruit", "persuade", "ward",
               "dodge", "crit_chance", "crit_damage", "yield", "provision", "max_hp"} | set(DAMAGE_TYPES)


def derived_row(content, stage: dict, before: str = "front") -> str:
    """The row a stage takes by the G11 rule when it names none: back when every damaging active it has is a spell or ranged (a magic damage type, or a delivery
    of ranged), or when it breathes (an ability marked `breath`); front otherwise. A stage with no active at all keeps the row of the stage before it (`before`)."""
    from .combat import ability_delivery
    actives = [content.abilities[s["ability"]] for s in stage.get("skills", []) if s.get("kind") == "active" and s.get("ability") in content.abilities]
    if not actives:
        return before
    if any(a.get("breath") for a in actives):
        return "back"
    damaging = [a for a in actives if a.get("kind") == "damage"]
    return "back" if damaging and all(ability_delivery(a) == "ranged" for a in damaging) else "front"


def stage_row(content, line: dict, stage: dict) -> str:
    """The row a stage stands in: its own `row`, else the one the rule gives (`derived_row`; docs/MONSTERS_G12.md 3.6)."""
    if stage.get("row") in ("front", "back"):
        return stage["row"]
    before = "front"
    for st in line["stages"]:
        if st is stage:
            break
        before = st.get("row") if st.get("row") in ("front", "back") else derived_row(content, st, before)
    return derived_row(content, stage, before)


def line_of(content, person) -> dict | None:
    """The line a monster belongs to, or None for anyone who has not joined one."""
    if not getattr(person, "monster_line", ""):
        return None
    return content.monsters.get(person.monster_line)


def stage_index(line: dict, stage_id: str) -> int:
    for i, stage in enumerate(line["stages"]):
        if stage["id"] == stage_id:
            return i
    return -1


def current_stage(content, person) -> dict | None:
    line = line_of(content, person)
    if line is None:
        return None
    i = stage_index(line, person.stage)
    return line["stages"][i] if i >= 0 else None


def categories_of(content, line_id: str, stage_id: str | None = None) -> list[str]:
    """What a monster of this line is at this stage, as category ids (config monsters.categories): the line's own, replaced by the `categories` of the
    latest stage up to this one that names any (the wyrm is a dragon and a beast; its line began as a beast). The first one sets how its stats grow."""
    line = content.monsters[line_id]
    found = list(line.get("categories") or [])
    if stage_id is not None:
        for stage in line["stages"][:stage_index(line, stage_id) + 1]:
            found = list(stage.get("categories") or found)
    return found


def families_of(content, line_id: str | None, stage_id: str | None = None) -> list[str]:
    """The families a creature of this line is at this stage (`family` of the line, or the `families` of the latest stage up to this one that names any): the mutation pools it draws from
    (T54: the Basilisk, the Gorgon and the Medusa are a bird and a serpent). The first is its main one. Empty for a line with no family."""
    line = content.monsters.get(line_id or "") or {}
    found = [line["family"]] if line.get("family") else []
    if stage_id is not None:
        for stage in line.get("stages", [])[:stage_index(line, stage_id) + 1]:
            found = list(stage.get("families") or found)
    return found


def growth_class(content, cls: dict, line_id: str | None, stage_id: str | None = None) -> dict:
    """A class record whose stat grades are those of the monster's first category (config monsters.categories[...].grades), so the monster grows as what it
    is rather than on one shape for every line. With no line, or a category with no grades, the class as it was."""
    if not line_id or line_id not in content.monsters:
        return cls
    table = content.config.get("monsters", {}).get("categories") or {}
    first = (categories_of(content, line_id, stage_id) or [None])[0]
    record = table.get(first) or {}
    grades = record.get("grades")
    if not grades:
        return cls
    scale = record.get("scale", 1.0)   # the whole category runs this many times as fast as its letters say: the knob that moves a category up or down the ladder
    stage = next((s for s in content.monsters[line_id]["stages"] if s.get("id") == stage_id), None) if stage_id else None
    scale *= (stage or {}).get("scale", 1.0)   # and a stage may set its own (T5: what puts each stage at an even fight on the ladder)
    if scale != 1:
        rates = content.config["character"]["grade_rate"]
        return {**cls, "grades": {stat: (rates[g] if isinstance(g, str) else g) * scale for stat, g in grades.items()}}
    return {**cls, "grades": dict(grades)}


def person_growth_class(content, person) -> dict:
    """The class record a person grows on: their class, with a line monster's category grades."""
    cls = content.classes[person.cls]
    return growth_class(content, cls, getattr(person, "monster_line", "") or None, getattr(person, "stage", None) or None)


def next_stage(content, person) -> dict | None:
    line = line_of(content, person)
    if line is None:
        return None
    i = stage_index(line, person.stage)
    return line["stages"][i + 1] if 0 <= i < len(line["stages"]) - 1 else None


def requirement_blocks(stage: dict) -> list[dict]:
    """The ways into a stage, each as one requirement block (level, age, stats, skills). A stage with `requires_any` (T54: the Basilisk is reached from the Cockatrice or from the
    Adder, the Abomination from the Gorgon or from the Chimera) is open to a monster that meets `requires` (what every road asks) and any one block of `requires_any`; each block
    here is `requires` with that block's own stats and skills added to it. A stage without it has one block, its `requires`."""
    base = stage.get("requires") or {}
    any_of = stage.get("requires_any") or []
    if not any_of:
        return [dict(base)]
    out = []
    for block in any_of:
        merged = {k: v for k, v in base.items() if k not in ("stats", "skills")}
        for key in ("level", "age"):
            if key in block:
                merged[key] = max(merged.get(key, 0), block[key])
        merged["stats"] = {**(base.get("stats") or {}), **(block.get("stats") or {})}
        merged["skills"] = list(base.get("skills") or []) + [s for s in (block.get("skills") or []) if s not in (base.get("skills") or [])]
        out.append(merged)
    return out


def _gaps(content, person, req: dict, cycle: int) -> list[str]:
    out = []
    if "level" in req and person.level < req["level"]:
        out.append(f"level {req['level']}")
    for stat, minimum in req.get("stats", {}).items():
        if not person.stats.get(stat, 0.0) > minimum:
            out.append(f"{stat} above {minimum}")
    for sid in req.get("skills", []):
        if sid not in person.skills:
            out.append(f"the skill {content.skills[sid]['label']}")
    if "age" in req:
        waited = cycle - person.stage_cycle
        if waited < req["age"]:
            out.append(f"{req['age'] - waited} more cycles at this stage")
    return out


def road_words(content, block: dict) -> str:
    """One road of a stage's `requires_any` in words, for a page: "WIS above 11 and the skill Petrifying Gaze"."""
    parts = [f"{stat} above {minimum:g}" for stat, minimum in (block.get("stats") or {}).items()]
    parts += [f"the skill {content.skills[sid]['label'] if sid in content.skills else sid}" for sid in block.get("skills") or []]
    return " and ".join(parts) or "nothing more"


def roads_of(content, stage: dict) -> list[str]:
    """The roads into a stage (`requires_any`) as words, one each; empty for a stage with one road."""
    return [road_words(content, b) for b in stage.get("requires_any") or []]


def road_met(person, block: dict) -> bool:
    """Whether a monster has the stats and skills a road asks (its level and age are the stage's, not the road's)."""
    return all(person.stats.get(stat, 0.0) > minimum for stat, minimum in (block.get("stats") or {}).items()) and all(sid in person.skills for sid in block.get("skills") or [])


def requirement_for(content, person, stage: dict, cycle: int = 0) -> dict:
    """The block of a stage's requirements a monster is nearest to meeting (the only one for most stages): the one with the fewest gaps, the earlier one on a tie."""
    blocks = requirement_blocks(stage)
    return min(blocks, key=lambda b: len(_gaps(content, person, b, cycle))) if len(blocks) > 1 else blocks[0]


def unmet(content, person, stage: dict, cycle: int) -> list[str]:
    """What still stands between this monster and the stage. Empty means it can evolve now. A stage with several roads (`requires_any`) lists the gaps of the road the monster is
    nearest to."""
    out = []
    cost = stage.get("cost", 0)
    if person.biomass + 1e-9 < cost:
        out.append(f"{cost:g} bio-mass (has {person.biomass:.1f})")
    return out + _gaps(content, person, requirement_for(content, person, stage, cycle), cycle)


def teach_stage(person, stage: dict) -> None:
    """Teach a stage's skills: those with no `level` of their own at once (as it has always been), the others from the level they name (`learn_level_skills`
    teaches them as the monster climbs). docs/MONSTERS_G12.md 3.2: abilities come with level, not only with evolution."""
    for skill in stage.get("skills", []):
        if skill["id"] not in person.skills and skill.get("level", 0) <= person.level:
            person.skills.append(skill["id"])


def learn_level_skills(content, person) -> list[str]:
    """After a level-up: the skills of the stages the monster has been through that name a level it has now reached (a skill of an earlier stage that asked for
    a higher level than the monster had then). Returns the new skill ids."""
    line = line_of(content, person)
    if line is None:
        return []
    before = set(person.skills)
    for stage in line["stages"][:stage_index(line, person.stage) + 1]:
        teach_stage(person, stage)
    return [sid for sid in person.skills if sid not in before]


def start_line(content, person, line_id: str, cycle: int) -> None:
    """Put a creature on a line at its first stage, and teach it that stage's skills."""
    line = content.monsters[line_id]
    first = line["stages"][0]
    person.monster_line = line_id
    person.stage = first["id"]
    person.stage_cycle = cycle
    for stat, amount in (first.get("start_stats") or {}).items():   # what a line's first stage is born with, once (S1); rebirth does not call this, so it is not given again
        person.stats[stat] = person.stats.get(stat, 0.0) + amount
    teach_stage(person, first)


def rebirth_multiplier(content, person) -> float:
    """How much each stage's growth is multiplied after a monster's rebirths: the first rebirth gives first_growth, each
    later one adds one more. A monster that has not been reborn grows at 1."""
    n = getattr(person, "rebirths", 0)
    if n <= 0:
        return 1.0
    return float(content.config["monsters"]["rebirth"]["first_growth"]) + (n - 1)


def rebirth_label(content, n: int) -> str:
    """The name of a monster's n-th rebirth: the configured names, then 'rebirth n'."""
    cfg = content.config["monsters"]["rebirth"]
    names = cfg["names"]
    return names[n - 1] if 1 <= n <= len(names) else cfg["beyond"].format(n=n)


def can_rebirth(content, person) -> bool:
    """A monster on a line that allows rebirth, at the line's top stage, can return to its base form."""
    line = line_of(content, person)
    return bool(line and line.get("rebirth") and current_stage(content, person) is not None
                and next_stage(content, person) is None)


def rebirth(content, person, cycle: int) -> None:
    """Return a top-stage monster to its line's first stage. It keeps its stats and skills, loses its mutations, and
    its later growth is multiplied by its rebirth multiplier."""
    line = line_of(content, person)
    person.rebirths = getattr(person, "rebirths", 0) + 1
    person.mutations = {}
    person.mutation_order = []
    person.stage = line["stages"][0]["id"]
    person.stage_cycle = cycle


def evolve(content, person, stage: dict, cycle: int) -> None:
    """Spend the bio-mass, move to the stage, grow its stats once, and teach it its skills."""
    person.evolutions = getattr(person, "evolutions", 0) + 1  # counted across rebirths
    person.biomass -= stage.get("cost", 0)
    person.stage = stage["id"]
    person.stage_cycle = cycle
    multiplier = rebirth_multiplier(content, person)
    for stat, amount in stage.get("growth", {}).items():
        person.stats[stat] = person.stats.get(stat, 0.0) + amount * multiplier
    teach_stage(person, stage)


def feed(content, persons, units: float) -> None:
    """Monsters on a line gain bio-mass for food they have eaten."""
    per = content.config["monsters"]["biomass_per_food"]
    for person in persons:
        if getattr(person, "monster_line", ""):
            person.biomass += units * per


def branch_entry(content, person, cycle: int):
    """The first branch of the current stage whose entry requirements the monster meets, as (line id, entry stage).
    A stage lists its branches as "line/stage" references, in the order they are tried. None if no branch qualifies."""
    stage = current_stage(content, person)
    for ref in (stage or {}).get("branches", []):
        line_id, sid = ref.split("/", 1)
        line = content.monsters[line_id]
        entry = line["stages"][stage_index(line, sid)]
        if not unmet(content, person, entry, cycle):
            return line_id, entry
    return None


def branch(content, person, line_id: str, entry: dict, cycle: int) -> None:
    """Move the monster onto another line, at its entry stage, and teach that stage's skills."""
    person.biomass -= entry.get("cost", 0)
    person.monster_line = line_id
    person.stage = entry["id"]
    person.stage_cycle = cycle
    teach_stage(person, entry)


MUTATION_SLOTS = ("head", "torso", "arms", "legs", "left_hand", "right_hand")   # the body before G12 T7: now only the fallback for a creature whose line and categories name no slots
TRIGGERS = ("passive", "battle_start", "on_hit_taken", "on_hit_landed", "half_health", "first_hit_landed")
POOLS = ("general", "category", "exclusive")   # who may grow a part: any monster, the monsters of one category, or only the one stage named in `exclusive` (docs/MONSTERS_G12.md 3.4, section 15)


# --- the body: slots are data (G12 T7) -----------------------------------------------------------------------------------------------------------

GRAFT = "graft:"   # a part that grants a slot (a graft) is kept in `person.mutations` under this and the slot it grants (graft:head_2), not in a body slot (G12 T7b)


def is_graft(slot: str) -> bool:
    """Whether a key of `person.mutations` is a graft's: not a slot of the body, never filled by a part of the draw."""
    return slot.startswith(GRAFT)


def slot_kind(slot: str) -> str:
    """The kind of a slot: its id without a number after it (head_2, a second head a part grants, is a slot of the kind head, so head parts fit it). A graft's key is of the kind graft."""
    if is_graft(slot):
        return "graft"
    head, sep, tail = slot.rpartition("_")
    return head if sep and tail.isdigit() and head else slot


def slot_label(content, slot: str) -> str:
    """What a slot is called on a page: config monsters.slot_labels for its kind, with "Second", "Third" and so on before a numbered one (head_2 reads "Second head")."""
    labels = content.config.get("monsters", {}).get("slot_labels") or {}
    if slot in labels:   # a numbered slot with a name of its own (T54b: the Medusa's forelimbs_2 reads "Arms")
        return labels[slot]
    kind = slot_kind(slot)
    name = labels.get(kind, kind.replace("_", " ").capitalize())
    if kind == slot or is_graft(slot):
        return name
    number = int(slot[len(kind) + 1:])
    return f"{('Second', 'Third', 'Fourth', 'Fifth')[number - 2] if 2 <= number <= 5 else f'No. {number}'} {name.lower()}"


def category_slots(content, categories: list[str]) -> list[str]:
    """The slots of some categories (config monsters.categories.<id>.slots), the first category's first, each slot once."""
    table = content.config.get("monsters", {}).get("categories") or {}
    out: list = []
    for cat in categories:
        for slot in (table.get(cat) or {}).get("slots") or ():
            if slot not in out:
                out.append(slot)
    return out


def body_slots(content, line_id: str | None, stage_id: str | None = None) -> list[str]:
    """The slots of a creature of a line before any part grants more: the stage's own `slots` (T54b: the Medusa's body), else the line's own `slots`, else the union of its categories'
    at that stage, else the old six; then the universal slots every body has (config monsters.universal_slots, where a general part goes). A numbered slot (forelimbs_2) is of
    the kind of the one without the number, so it draws from the same parts."""
    line = content.monsters.get(line_id or "") or {}
    own = next((list(s["slots"]) for s in line.get("stages", []) if s.get("id") == stage_id and s.get("slots")), None) if stage_id else None
    base = own or list(line.get("slots") or ()) or (category_slots(content, categories_of(content, line_id, stage_id)) if line_id in content.monsters else []) or list(MUTATION_SLOTS)
    for slot in content.config.get("monsters", {}).get("universal_slots") or ():
        if slot not in base:
            base.append(slot)
    return base


def slots_of(content, person) -> list[str]:
    """Every slot a creature has: its body (`body_slots`) and the slots its grafts grant (`grants_slot`), in the order they came. A graft's own key is not a slot."""
    out = body_slots(content, getattr(person, "monster_line", "") or None, getattr(person, "stage", None) or None)
    for _ in range(3):   # a part in a granted slot may grant one in turn
        for mid in list(getattr(person, "mutations", {}).values()):
            slot = (content.mutations.get(mid) or {}).get("grants_slot")
            if slot and slot not in out:
                out.append(slot)
    return out


def refresh_slots(content, person) -> None:
    """Move a part kept under a slot the creature's body no longer has to the slot config monsters.legacy_slots names for its category, if that slot is free (a save
    from before the body was data keeps its parts in the six old slots). A part with nowhere to go stays where it is: a fight reads the parts, not the slots, so it still works."""
    held = getattr(person, "mutations", None)
    if not held:
        return
    # a part that grants a slot, kept in a body slot by a save from before T7b, is a graft now: it moves to its own key and frees the slot
    for slot in [s for s, m in held.items() if not is_graft(s) and (content.mutations.get(m) or {}).get("grants_slot")]:
        mid = held.pop(slot)
        held[GRAFT + content.mutations[mid]["grants_slot"]] = mid
    slots = set(slots_of(content, person))
    stale = [s for s in held if s not in slots and not is_graft(s)]
    if not stale:
        order = {mid: i for i, mid in enumerate(getattr(person, "mutation_order", []))}
        person.mutations = dict(sorted(held.items(), key=lambda kv: order.get(kv[1], len(order))))
        return
    cats = categories_of(content, getattr(person, "monster_line", "") or "", getattr(person, "stage", None) or None) if getattr(person, "monster_line", "") in content.monsters else []
    legacy = (content.config.get("monsters", {}).get("legacy_slots") or {}).get(cats[0] if cats else "", {})
    for slot in stale:
        target = legacy.get(slot)
        if target and target in slots and target not in held:
            held.update({target: held[slot]})
            del held[slot]
    # keep the dict in the order the parts were grown
    order = {mid: i for i, mid in enumerate(getattr(person, "mutation_order", []))}
    person.mutations = dict(sorted(held.items(), key=lambda kv: order.get(kv[1], len(order))))


def tier_cap(content, person) -> int:
    """The highest tier of part a creature may be dealt now: config monsters.part_tiers for the rating of its stage (F and E tier 1, D and C tier 2, B and A tier 3)."""
    table = content.config.get("monsters", {}).get("part_tiers") or {}
    stage = current_stage(content, person) or {}
    return int(table.get(stage.get("rating"), max(table.values(), default=99)))


def _ancestors(mutations: dict, mid: str) -> set:
    """The part and every part it improves, up the chain."""
    out = set()
    while mid and mid not in out:
        out.add(mid)
        mid = (mutations.get(mid) or {}).get("upgrades") or ""
    return out


def part_in_pool(content, person, spec: dict) -> bool:
    """Whether a creature's stage may grow this part by its pool: a general part, a category part of one of the stage's categories (and, when it names a family, of the line's
    family or of its own category's), or an exclusive part of exactly this stage. A part with no pool (an older one) is the line family's, as before."""
    line_id = getattr(person, "monster_line", "") or ""
    families = families_of(content, line_id, getattr(person, "stage", None) or None) if line_id in content.monsters else []
    pool = spec.get("pool")
    if pool == "general":
        return True
    if pool == "category":
        cats = categories_of(content, line_id, getattr(person, "stage", None) or None) if line_id in content.monsters else []
        return spec.get("category") in cats and spec.get("family") in (None, *families, spec.get("category"))
    if pool == "exclusive":
        return spec.get("exclusive") == f"{line_id}/{getattr(person, 'stage', '')}"
    return not families or spec.get("family", families[0]) in families


def part_slot(content, person, mid: str) -> str | None:
    """The slot a part would go in on this creature, or None when it cannot be grown now: an upgrade goes where the part it improves is; a base part in the first open
    slot of its kind; an exclusive part in an open slot of its kind or, if there is none, in place of an ordinary part there. A part that grants a slot is a graft: it takes
    no slot and replaces nothing, it is kept under its own key (`GRAFT` + the slot it grants), and the creature needs a slot of the part's own kind to carry it."""
    spec = content.mutations[mid]
    held = person.mutations
    if spec.get("upgrades"):
        return next((s for s, m in held.items() if m == spec["upgrades"]), None)
    slots = [s for s in slots_of(content, person) if slot_kind(s) == slot_kind(spec["slot"])]
    if spec.get("grants_slot"):
        key = GRAFT + spec["grants_slot"]
        return key if slots and key not in held else None
    free = next((s for s in slots if s not in held), None)
    if free is not None or spec.get("pool") != "exclusive":
        return free
    return next((s for s in slots if not _fixed(content, held[s])), None)   # grafted on: takes the place of an ordinary part


def _fixed(content, mid: str) -> bool:
    """A part that an exclusive part does not replace: another exclusive part."""
    spec = content.mutations.get(mid) or {}
    return bool(spec.get("exclusive"))


def part_options(content, person, allow_general: bool = True) -> list[str]:
    """The ids of the parts a creature may grow now, sorted: those of its pools (`part_in_pool`) up to the tier its stage allows (`tier_cap`) that have a slot (`part_slot`),
    leaving out a part it holds or has improved, and leaving out the general pool when `allow_general` is false (an evolution grows at most one general part)."""
    mutations = content.mutations or {}
    if not mutations:
        return []
    refresh_slots(content, person)
    cap = tier_cap(content, person)
    owned = set()
    for mid in person.mutations.values():
        owned |= _ancestors(mutations, mid)
    out = []
    for mid, spec in mutations.items():
        if mid in owned or spec.get("tier", 1) > cap or not part_in_pool(content, person, spec):
            continue
        if spec.get("pool") == "general" and not allow_general:
            continue
        if part_slot(content, person, mid) is not None:
            out.append(mid)
    return sorted(out)


def mark_of(content, mid: str, slot: str | None = None) -> dict:
    """A part as a fight screen or a page lists it: {"id", "label", "text"}, and "slot" (its label) when it is known, "exclusive": True for an exclusive part."""
    spec = content.mutations[mid]
    out = {"id": mid, "label": spec.get("label", mid), "text": mutation_words(spec)}
    if slot:
        out["slot"] = slot_label(content, slot)
    if spec.get("pool") == "exclusive":
        out["exclusive"] = True
    return out


def part_marks(content, person) -> list[dict]:
    """A creature's body parts as `mark_of` lists them, in the order grown (what a fight screen shows beside a foe)."""
    held = {m: s for s, m in person.mutations.items()}
    ids = [m for m in getattr(person, "mutation_order", []) if m in held and m in content.mutations]
    return [mark_of(content, m, held[m]) for m in ids]


def _pool_slots(content, spec: dict) -> set:
    """The slot kinds a part of a pool can have a place for: a general part, the universal slots; a category part, its category's slots and those of the lines of its family;
    an exclusive part, the slots of its line; and any slot some part grants."""
    mcfg = content.config.get("monsters", {})
    kinds = {slot_kind(s) for s in mcfg.get("universal_slots") or ()} if spec.get("pool") == "general" else set()
    if spec.get("pool") == "category":
        kinds |= {slot_kind(s) for s in category_slots(content, [spec.get("category")])}
        kinds |= {slot_kind(s) for ln in content.monsters.values() if spec.get("family") in {ln.get("family"), *(f for st in ln.get("stages", []) for f in st.get("families") or ())} for s in ln.get("slots") or ()}
    if spec.get("pool") == "exclusive":
        line_id, _, stage_id = str(spec.get("exclusive", "")).partition("/")
        if line_id in content.monsters:
            kinds |= {slot_kind(s) for s in body_slots(content, line_id, stage_id)}
    if spec.get("pool") != "general":   # a general part has only the universal slots: a granted head slot is for head parts
        kinds |= {slot_kind(m["grants_slot"]) for m in (content.mutations or {}).values() if m.get("grants_slot")}
    return kinds


def mutation_problems(content) -> list[str]:
    """Everything wrong with the mutation content, as messages. Empty means it is consistent."""
    out = []
    mutations = content.mutations or {}
    mcfg = content.config.get("monsters", {})
    cats = mcfg.get("categories") or {}
    tiers = mcfg.get("part_tiers") or {}
    for cid, cat in cats.items():
        if not cat.get("slots"):
            out.append(f"config monsters.categories.{cid}: needs slots (the body of a creature of the category)")
    for lid, line in content.monsters.items():
        if "slots" in line and not (isinstance(line["slots"], list) and line["slots"]):
            out.append(f"monster line {lid}: slots must be a list")
        for stage in line.get("stages") or []:
            if "slots" in stage and not (isinstance(stage["slots"], list) and stage["slots"] and all(isinstance(s, str) for s in stage["slots"])):
                out.append(f"monster line {lid}, stage {stage.get('id')}: slots must be a list of slot ids")
    for mid, spec in mutations.items():
        where = f"mutation {mid}"
        pool = spec.get("pool")
        if pool not in POOLS:
            out.append(f"{where}: pool must be one of {', '.join(POOLS)}")
        elif not spec.get("slot") or slot_kind(spec["slot"]) not in _pool_slots(content, spec):
            out.append(f"{where}: slot {spec.get('slot')} is not a body slot of its pool")
        if pool == "category" and spec.get("category") not in cats:
            out.append(f"{where}: a category part names a category (config monsters.categories): {spec.get('category')}")
        if pool == "exclusive":
            ref = str(spec.get("exclusive", ""))
            line_id, _, stage_id = ref.partition("/")
            stage = next((s for s in content.monsters.get(line_id, {}).get("stages", []) if s["id"] == stage_id), None)
            if stage is None:
                out.append(f"{where}: exclusive names a line/stage that does not exist: {ref}")
            elif tiers and spec.get("tier", 1) > tiers.get(stage.get("rating"), 99):
                out.append(f"{where}: tier {spec.get('tier', 1)} is more than a {stage.get('rating')} stage is dealt (config monsters.part_tiers)")
        elif spec.get("exclusive"):
            out.append(f"{where}: only an exclusive part names the stage that grows it")
        if spec.get("trigger", "passive") not in TRIGGERS:
            out.append(f"{where}: trigger must be one of {', '.join(TRIGGERS)}")
        if spec.get("upgrades"):
            base = mutations.get(spec["upgrades"])
            if base is None:
                out.append(f"{where}: upgrades a mutation that does not exist: {spec['upgrades']}")
            else:
                if base.get("pool") != pool or base.get("category") != spec.get("category") or slot_kind(base.get("slot", "")) != slot_kind(spec.get("slot", "")):
                    out.append(f"{where}: an upgrade stays in its base's pool, category and slot")
                if spec.get("tier", 1) <= base.get("tier", 1):
                    out.append(f"{where}: an upgrade is a higher tier than the part it improves")
                if base.get("grants_slot") and base["grants_slot"] != spec.get("grants_slot"):
                    out.append(f"{where}: an upgrade of a part that grants a slot grants it too")
        if spec.get("grants_slot") and not isinstance(spec["grants_slot"], str):
            out.append(f"{where}: grants_slot must be a slot id")
        if spec.get("trigger", "passive") != "passive" and not spec.get("status"):
            out.append(f"{where}: a triggered mutation needs a status")
        for key in spec.get("effect", {}):
            if key not in ("armour_flat", "defence") and not known_key(key):  # defence: a body part that hardens
                out.append(f"{where}: unknown effect key {key}")
    return out


# What a body part's effects mean in a fight, as facts (D1): a number, a trigger, a length of time, and nothing else. Each passive effect key reads as "+N% word" or "+N word" (a stat),
# worded by what combat does with it: `attack` scales the blow a fighter makes without an ability, `defence` scales its armour (and gives a few points at base), `armour_flat` adds armour points,
# `crit_chance` adds to the chance of a critical blow, `crit_damage` to the extra damage one does, `dodge` is the chance a blow misses, and a resist cuts that damage type taken.
_STAT_NAMES = {"STR": "Strength", "DEX": "Dexterity", "CON": "Constitution", "INT": "Intelligence", "WIS": "Wisdom", "CHA": "Charisma"}
_SHARE_WORDS = {"attack": "basic attack damage", "defence": "defence", "dodge": "dodge", "crit_chance": "critical chance", "crit_damage": "critical damage",
                "fire_resist": "fire resistance", "cold_resist": "cold resistance", "blind_resist": "blind resistance"}
# Combat gives every slow and every haste the same share of speed (config combat.slow_share and haste_share) whatever amount the part carries: the words must say what happens.
# tests/test_mutation_words.py keeps these two equal to the config.
STATUS_SPEED_SHARE = {"slow": 0.3, "haste": 0.3}
_TRIGGER_WORDS = {"on_hit_landed": "On hit", "on_hit_taken": "When struck", "battle_start": "At the start of the fight", "half_health": "At half hit points", "first_hit_landed": "On hit"}
# A status as a verb: (what it reads as after "chance to", what it reads as with no chance). `{who}` is the target or the attacker, or empty when the holder gains it.
_STATUS_CLAUSE = {
    "weaken": ("weaken {who}, cutting their damage by {pct}", "weakens {who}, cutting their damage by {pct}"),
    "slow": ("slow {who} by {speed}", "slows {who} by {speed}"),
    "bleed": ("make {who} bleed for {n} damage a turn", "makes {who} bleed for {n} damage a turn"),
    "burn": ("burn {who} for {n} damage a turn", "burns {who} for {n} damage a turn"),
    "poison": ("poison {who} for {n} damage a turn", "poisons {who} for {n} damage a turn"),
    "stagger": ("stagger {who}", "staggers {who}"),
    "petrify": ("petrify {who}", "petrifies {who}"),
    "root": ("root {who}", "roots {who}"),
}
_HOLDER_CLAUSE = {   # a status a part gives to whoever carries it
    "haste": ("gain {speed} more speed", "gains {speed} more speed"),
    "shield": ("gain a shield that absorbs {n} damage", "gains a shield that absorbs {n} damage"),
    "regenerate": ("regenerate {n} hit points a turn", "regenerates {n} hit points a turn"),
}


def _num(x: float) -> str:
    """A number without a trailing zero: 3, 0.4, 2.5."""
    return f"{round(float(x), 2):g}"


def _pct(share: float) -> str:
    return f"{_num(share * 100)}%"


def _turns(n: int) -> str:
    return f"{n} turn" + ("" if n == 1 else "s")


def _passive_fact(key: str, amount: float) -> str:
    """One passive effect as a fact: "+4% dodge", "+2 Constitution", "+0.5 armour"."""
    if key.startswith("stat_"):
        return f"+{_num(amount)} {_STAT_NAMES.get(key[5:], key[5:])}"
    if key == "armour_flat":
        return f"+{_num(amount)} armour"
    if key == "poison_on_hit":
        return f"On hit: {_pct(amount)} chance to poison the target for 1 damage a turn for 3 turns"
    if key == "poison_retaliation":
        return f"When struck: {_pct(amount)} chance to poison the attacker for 1 damage a turn for 3 turns"
    return f"+{_pct(amount)} {_SHARE_WORDS.get(key, key.replace('_', ' '))}"


def mutation_words(spec: dict, own: bool = False) -> str:
    """What a mutation does, as plain facts in the house style of a skill's description: the number, the trigger, the time, and nothing else
    ("+4% dodge." "On hit: 25% chance to slow the target by 30% for 2 turns."). Read from its effect and trigger; a part with several effects says each once, joined with commas.
    A triggered part reads "Trigger: N% chance to <status> the target or the attacker for N turns." (the chance is left out when it is certain), and "Once per fight." where the
    trigger fires once. One text for every reader, so it speaks of "the target" and "the attacker"; `own` is kept so the callers that pass it still work, and changes nothing.
    A part that grants a slot says so. Never "it" and never "its": the words are about the part."""
    trigger, status = spec.get("trigger", "passive"), spec.get("status", "")
    sentences = []
    facts = [_passive_fact(k, v) for k, v in spec.get("effect", {}).items()] if trigger == "passive" else []   # a triggered part's own effect list is just a leftover: the trigger says it
    plain = [f for f in facts if not f.startswith(("On hit:", "When struck:"))]
    if plain:
        sentences.append(", ".join(plain))
    sentences += [f for f in facts if f.startswith(("On hit:", "When struck:"))]
    if trigger != "passive" and status:
        chance = float(spec.get("chance", 1.0))
        turns, amount = int(spec.get("turns", 3)), float(spec.get("amount", 1.0))
        holder = status in _HOLDER_CLAUSE
        who = "" if holder else ("the attacker" if trigger == "on_hit_taken" else "the target")
        pair = _HOLDER_CLAUSE.get(status) or _STATUS_CLAUSE.get(status) or (f"{status} {{who}}", f"{status}s {{who}}")
        speed = _pct(STATUS_SPEED_SHARE.get(status, amount))
        clause = pair[0 if chance < 1 else 1].format(who=who, pct=_pct(amount), speed=speed, n=_num(amount)).replace("  ", " ").strip()
        clause += f" for {_turns(turns)}"
        lead = _TRIGGER_WORDS.get(trigger, trigger.replace("_", " "))
        text = f"{lead}: " + (f"{_pct(chance)} chance to {clause}" if chance < 1 else clause)
        if trigger in ("half_health", "first_hit_landed"):
            text += ". Once per fight"
        sentences.append(text)
    if spec.get("grants_slot"):
        kind = slot_kind(spec["grants_slot"]).replace("_", " ")
        same = slot_kind(spec.get("slot", "")) == slot_kind(spec["grants_slot"])
        stays = slot_kind(spec.get("slot", "body")).replace("_", " ")
        sentences.append(f"Adds a second {kind} slot; the {stays} part stays" if same else f"Adds {'an' if kind[0] in 'aeiou' else 'a'} {kind} slot; the {stays} part stays")
    return ". ".join(sentences) + "." if sentences else ""


def armour_from_growth(content, person) -> float:
    """Flat armour a monster gains from its evolutions: config monsters.armour_per_evolution for each evolution it has
    made in total, counting across rebirths."""
    if line_of(content, person) is None:
        return 0.0
    return float(content.config["monsters"].get("armour_per_evolution", 0.0)) * getattr(person, "evolutions", 0)


def grow_mutation(world, content, person, cycle: int, specimen: bool = False) -> str | None:
    """After an evolution a monster grows config monsters.mutations_per_evolution body parts, one after another, at most one of them from the general pool. Each part is
    drawn from what the creature can grow now (`part_options`: its pools, up to the tier its stage allows, with a slot for it: a new part for an open slot, an upgrade of
    a part it holds, an exclusive part of the stage it has just reached). A player-controlled creature picks through world.settings["mutation_chooser"] if one is set:
    chooser(world, person, options) -> mutation id or None. Returns the last part grown, or None if none could be.

    `specimen` draws from a stream of the line and stage alone (not the world's seed, the person or the cycle): the parts of the typical creature of a stage, which is the creature a hunt,
    a dungeon room and the ladder table build (`wild._build_template`, `monster_creation.build_monster` with `specimen`), the same in every world."""
    count = int(content.config.get("monsters", {}).get("mutations_per_evolution", 1))
    last, general = None, False
    for index in range(count):
        pick = _grow_one_mutation(world, content, person, cycle, index, allow_general=not general, specimen=specimen)
        if pick is None:
            break
        general = general or content.mutations[pick].get("pool") == "general"
        last = pick
    return last


def _grow_one_mutation(world, content, person, cycle: int, index: int, allow_general: bool = True, specimen: bool = False) -> str | None:
    mutations = content.mutations or {}
    if not mutations:
        return None
    rng = random.Random(f"specimen:{person.monster_line}:{person.stage}:{index}" if specimen else f"{world.seed}:{cycle}:mutate:{person.id}:{index}")
    options = part_options(content, person, allow_general)
    if not options:
        return None
    chooser = world.settings.get("mutation_chooser")
    if chooser:
        pick = chooser(world, person, options)
    else:
        if index == 0 and content.config.get("monsters", {}).get("exclusive_first"):   # a stage's own part comes first when it has one
            options = [m for m in options if mutations[m].get("pool") == "exclusive"] or options
        pick = rng.choice(options)
    if pick is None:
        return None
    slot = part_slot(content, person, pick)
    base = person.mutations.get(slot)
    person.mutations[slot] = pick
    if base is None:
        person.mutation_order.append(pick)
    else:  # an upgrade (or an exclusive part) takes the part it replaces' place in the name, so the name keeps its order
        person.mutation_order[person.mutation_order.index(base)] = pick
    refresh_name(content, person)
    world.events.append(Event(cycle=cycle, kind="monster", text=f"{person.name} grows {mutations[pick].get('label', pick)}.",
                              actor=person.id))
    return pick


def refresh_name(content, person) -> None:
    """A monster's name is three parts: its title (the rebirth, such as Elite, if it has been reborn), its prefix (the
    adjectives of its body parts, in the order they were grown, as in gliding-hooked-raking), and its base (its current
    form, such as Basilisk). A creature with no line keeps its name."""
    line = content.monsters.get(getattr(person, "monster_line", "") or "")
    if line is None or getattr(person, "controlled_by", "") or (getattr(person, "depths", None) or {}).get("pack_of"):   # a player's monster keeps the name its player gave it, and so does a member of its pack (pack.py)
        return
    stage = current_stage(content, person) or {}
    adjectives = [content.mutations[m].get("adjective", content.mutations[m].get("label", m)).lower()
                  for m in person.mutation_order if m in content.mutations]
    title = title_case(rebirth_label(content, person.rebirths)) if getattr(person, "rebirths", 0) else ""
    prefix = "-".join(adjectives)
    base = title_case(stage.get("label", stage.get("id", "")))
    person.name = " ".join(part for part in (title, prefix, base) if part)


def evolve_monsters(world, content, cycle: int) -> None:
    """Each monster that is ready evolves, and the realm's record says so. A stage's branches are tried first, in order;
    the next stage of the monster's own line is the fallback."""
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        if person.controlled_by:   # a player's monster evolves when its player chooses to, and picks its parts (monster_player.py); the world never does it for them
            continue
        evolve_one(world, content, person, cycle)


def evolve_one(world, content, person, cycle: int) -> bool:
    """One monster's turn at evolving, by the same rules for everyone the computer plays (the world's brood above, and a player's pack, monster_pack.py): a branch first, then the next stage of its
    own line, or a return to its base form at the top of a line that allows it. True if it changed."""
    picked = branch_entry(content, person, cycle)
    if picked is not None:
        line_id, entry = picked
        branch(content, person, line_id, entry, cycle)
        world.events.append(Event(cycle=cycle, kind="monster",
                                  text=f"{person.name} branches into {entry.get('label', entry['id'])}.", actor=person.id))
        return True
    nxt = next_stage(content, person)
    if nxt is None and can_rebirth(content, person):
        rebirth(content, person, cycle)
        refresh_name(content, person)
        world.events.append(Event(cycle=cycle, kind="monster",
                                  text=f"{person.name} returns to its base form, stronger.", actor=person.id))
        return True
    if nxt is None or unmet(content, person, nxt, cycle):
        return False
    evolve(content, person, nxt, cycle)
    refresh_name(content, person)
    world.events.append(Event(cycle=cycle, kind="monster", text=f"{person.name} evolves into {nxt.get('label', nxt['id'])}.",
                              actor=person.id))
    grow_mutation(world, content, person, cycle)  # each evolution grows its body parts, once the evolution is done
    return True


def merge_into_skills(lines: dict, skills: dict) -> None:
    """Add every stage's skills to the skill table, marked with their line and stage."""
    for line_id, line in lines.items():
        for stage in line.get("stages", []):
            for skill in stage.get("skills", []):
                entry = {k: v for k, v in skill.items() if k != "id"}
                entry["monster"] = line_id
                entry["stage"] = stage["id"]
                entry["level"] = skill.get("level", stage.get("requires", {}).get("level", 1))  # a skill may be learnt later than its stage: at its own level
                skills[skill["id"]] = entry


def problems(lines: dict, content) -> list[str]:
    """Everything wrong with the monster lines, as a list of messages. Empty means they are consistent."""
    out = []
    if content.config.get("monsters", {}).get("default_line", "") not in ("", *lines):
        out.append("monsters.default_line names a line that does not exist")
    entries = {ref for line in lines.values() for stage in line.get("stages") or [] for ref in stage.get("branches") or []}   # "line/stage" of every stage another line branches into
    for line_id, line in lines.items():
        stages = line.get("stages") or []
        if not stages:
            out.append(f"line {line_id}: needs at least one stage")
            continue
        ids = [s.get("id") for s in stages]
        if len(set(ids)) != len(ids):
            out.append(f"line {line_id}: stage ids repeat")
        if stages[0].get("cost", 0) != 0 and f"{line_id}/{stages[0].get('id')}" not in entries:
            out.append(f"line {line_id}: the first stage costs nothing")
        for index, stage in enumerate(stages):   # no stage a monster evolves into is free: the minimum is 1 bio-mass (a line's own first stage, where a monster begins, is the one that costs nothing)
            if (index > 0 or f"{line_id}/{stage.get('id')}" in entries) and stage.get("cost", 0) < 1:
                out.append(f"line {line_id}, stage {stage.get('id')}: a stage a monster evolves into costs at least 1 bio-mass")
        known = content.config.get("monsters", {}).get("categories") or {}
        for owner, cats in [(f"line {line_id}", line.get("categories") or [])] + [(f"line {line_id}, stage {s.get('id')}", s.get("categories") or []) for s in stages]:
            for cat in cats:
                if known and cat not in known:
                    out.append(f"{owner}: category {cat} is not one of config monsters.categories")
        for stage in stages:
            where = f"line {line_id}, stage {stage.get('id')}"
            if not stage.get("id"):
                out.append(f"line {line_id}: a stage has no id")
            if stage.get("cost", 0) < 0 or stage.get("essence", 0) < 0:
                out.append(f"{where}: cost and essence must be zero or more")
            if "scale" in stage and not (isinstance(stage["scale"], (int, float)) and 0 < stage["scale"] <= 5):
                out.append(f"{where}: scale must be a number above 0 and at most 5")
            req = stage.get("requires", {})
            ladder = content.config.get("monsters", {}).get("ladder") or {}
            if "level" in req and ladder and stage.get("rating") in ladder:
                # A stage may ask a level below its rating's rung (the Adder asks 9 where D's rung is 12) but never above it, and never at or under the rung below (S1)
                rung = ladder.get(stage.get("rating"))
                below = max([v for v in ladder.values() if v < rung] or [0])
                mythic = set(content.config["monsters"].get("mythic_levels") or []) if stage.get("rating") == "A" else set()
                if not (isinstance(req["level"], int) and (below < req["level"] <= rung or req["level"] in mythic)):
                    out.append(f"{where}: level {req['level']} is not on the ladder for rating {stage.get('rating')} (above {below} and up to {rung}"
                               + (f", or a mythic {content.config['monsters']['mythic_levels']}" if stage.get("rating") == "A" else "") + ")")
            if "start_stats" in stage:
                start = stage["start_stats"]
                if not isinstance(start, dict) or not all(s in STATS and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for s, v in start.items()):
                    out.append(f"{where}: start_stats must be a mapping of stat names to numbers above 0")
            if "row" in stage and stage["row"] not in ("front", "back"):
                out.append(f"{where}: row must be front or back")
            if sum(1 for s in stage.get("skills", []) if s.get("signature")) > 1:
                out.append(f"{where}: at most one skill may be the stage's signature")
            any_of = stage.get("requires_any")
            if any_of is not None and not (isinstance(any_of, list) and len(any_of) >= 2 and all(isinstance(b, dict) and set(b) <= {"level", "age", "stats", "skills"} for b in any_of)):
                out.append(f"{where}: requires_any must be a list of two or more blocks, each with only level, age, stats and skills")
            if "families" in stage and not (isinstance(stage["families"], list) and stage["families"] and all(isinstance(f, str) for f in stage["families"])):
                out.append(f"{where}: families must be a list of family names")
            blocks = requirement_blocks(stage) if isinstance(any_of or [], list) and all(isinstance(b, dict) for b in (any_of or [])) else [req]
            for stat in [s for b in blocks for s in b.get("stats", {})] + list(stage.get("growth", {})):
                if stat not in STATS:
                    out.append(f"{where}: unknown stat {stat}")
            for ref in stage.get("branches", []):
                target, _, sid = ref.partition("/")
                if target not in lines or sid not in {s.get("id") for s in lines[target].get("stages", [])}:
                    out.append(f"{where}: branch {ref} names a stage that does not exist")
            for sid in dict.fromkeys(s for b in blocks for s in b.get("skills", [])):
                if sid not in content.skills and sid not in {s["id"] for st in stages for s in st.get("skills", [])}:
                    out.append(f"{where}: needs a skill that does not exist: {sid}")
            for skill in stage.get("skills", []):
                sid = skill.get("id")
                if not sid:
                    out.append(f"{where}: a skill has no id")
                    continue
                if skill.get("kind") not in KINDS:
                    out.append(f"{where}: skill {sid} must be passive or active")
                if skill.get("signature") and skill.get("kind") != "active":
                    out.append(f"{where}: skill {sid} is a signature, which must be an active")
                if "level" in skill and (not isinstance(skill["level"], int) or skill["level"] < 1):
                    out.append(f"{where}: skill {sid} level must be a whole number from 1")
                phase = skill.get("phase")
                if phase is not None:
                    if not (0 < phase.get("below", 0) < 1):
                        out.append(f"{where}: skill {sid} phase needs `below`, a share of its hit points between 0 and 1")
                    if not (phase.get("status") or phase.get("ability")):
                        out.append(f"{where}: skill {sid} phase must give a status or an ability")
                    if phase.get("status") and phase["status"] not in STATUSES and phase["status"] not in STAT_STATUSES and phase["status"] not in TURN_STATUSES:
                        out.append(f"{where}: skill {sid} phase names an unknown status {phase['status']}")
                    if phase.get("ability") and phase["ability"] not in content.abilities:
                        out.append(f"{where}: skill {sid} phase names an ability that does not exist: {phase['ability']}")
                if skill.get("kind") == "active" and skill.get("ability") not in content.abilities:
                    out.append(f"{where}: skill {sid} names an ability that does not exist: {skill.get('ability')}")
                if skill.get("kind") == "passive":
                    for key in skill.get("effect", {}):
                        if key not in EFFECT_KEYS:
                            out.append(f"{where}: skill {sid} has an unknown effect {key}")
    return out
