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

from .combat import DAMAGE_TYPES, STATUSES
from .enchant_keys import known_key
from .model import Event
from .names import title_case

STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")
KINDS = ("passive", "active")
# The effect keys the engine reads (see skills.passive_total and combat.combatant_of_person).
EFFECT_KEYS = {"strength", "attack", "defence", "per_ally", "rally", "craft", "recruit", "persuade", "ward",
               "dodge", "crit_chance", "crit_damage", "yield", "provision"} | set(DAMAGE_TYPES)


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


def unmet(content, person, stage: dict, cycle: int) -> list[str]:
    """What still stands between this monster and the stage. Empty means it can evolve now."""
    req = stage.get("requires", {})
    out = []
    cost = stage.get("cost", 0)
    if person.biomass + 1e-9 < cost:
        out.append(f"{cost:g} bio-mass (has {person.biomass:.1f})")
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


MUTATION_SLOTS = ("head", "torso", "arms", "legs", "left_hand", "right_hand")
TRIGGERS = ("passive", "battle_start", "on_hit_taken", "on_hit_landed", "half_health", "first_hit_landed")


def mutation_problems(content) -> list[str]:
    """Everything wrong with the mutation content, as messages. Empty means it is consistent."""
    out = []
    mutations = content.mutations or {}
    for mid, spec in mutations.items():
        where = f"mutation {mid}"
        if spec.get("slot") not in MUTATION_SLOTS:
            out.append(f"{where}: slot must be one of {', '.join(MUTATION_SLOTS)}")
        if spec.get("trigger", "passive") not in TRIGGERS:
            out.append(f"{where}: trigger must be one of {', '.join(TRIGGERS)}")
        if spec.get("upgrades") and spec["upgrades"] not in mutations:
            out.append(f"{where}: upgrades a mutation that does not exist: {spec['upgrades']}")
        if spec.get("trigger", "passive") != "passive" and not spec.get("status"):
            out.append(f"{where}: a triggered mutation needs a status")
        for key in spec.get("effect", {}):
            if key not in ("armour_flat", "defence") and not known_key(key):  # defence: a body part that hardens
                out.append(f"{where}: unknown effect key {key}")
    return out


_PASSIVE_WORDS = {"dodge": "Harder to hit", "armour_flat": "A thicker hide", "defence": "A thicker hide", "crit_chance": "Strikes true more often", "crit_damage": "Its critical blows hit harder",
                  "attack": "Hits harder", "stat_STR": "Hits harder", "stat_CON": "Hardier", "stat_DEX": "Quicker", "stat_INT": "Quicker", "stat_WIS": "Better warded",
                  "fire_resist": "Shrugs off fire", "cold_resist": "Shrugs off ice", "blind_resist": "Sees through blinding", "poison_on_hit": "Venom in its blows"}
_STATUS_VERB = {"poison": "poison you", "bleed": "make you bleed", "slow": "slow you", "burn": "burn you", "stun": "stun you", "weaken": "weaken you"}
_STRUCK_VERB = {"poison": "poisoned", "slow": "slowed", "weaken": "weakened", "bleed": "made to bleed"}


def mutation_words(spec: dict) -> str:
    """What a mutation does, in a short plain sentence for the fight screens ("Harder to hit." "Its blows can poison you (30%)."). Read from its effect and
    trigger; a part with several effects says each once."""
    trigger, status = spec.get("trigger", "passive"), spec.get("status", "")
    chance = f" ({round(spec.get('chance', 1.0) * 100)}%)" if spec.get("chance", 1.0) < 1 else ""
    parts = []
    for key in spec.get("effect", {}):
        if trigger == "passive" or key not in ("poison_on_hit",):  # a triggered part's own effect list is just its flavour: the trigger says it
            if trigger == "passive":
                word = _PASSIVE_WORDS.get(key, key.replace("_", " "))
                if word not in parts:
                    parts.append(word)
    if trigger == "on_hit_landed":
        parts.append(f"Its blows can {_STATUS_VERB.get(status, status)}{chance}")
    elif trigger == "on_hit_taken":
        parts.append("Gains a shield when struck" + chance if status == "shield" else f"Whoever strikes it may be {_STRUCK_VERB.get(status, status + 'ed')}{chance}")
    elif trigger == "battle_start":
        parts.append(f"Starts the fight {'hasted' if status == 'haste' else status}")
    elif trigger == "half_health":
        parts.append("Recovers hit points once badly hurt" if status == "regenerate" else f"Turns {status} at half health")
    elif trigger == "first_hit_landed":
        parts.append(f"Its first blow can {_STATUS_VERB.get(status, status)}")
    return ". ".join(parts) + "." if parts else ""


def armour_from_growth(content, person) -> float:
    """Flat armour a monster gains from its evolutions: config monsters.armour_per_evolution for each evolution it has
    made in total, counting across rebirths."""
    if line_of(content, person) is None:
        return 0.0
    return float(content.config["monsters"].get("armour_per_evolution", 0.0)) * getattr(person, "evolutions", 0)


def grow_mutation(world, content, person, cycle: int) -> str | None:
    """After an evolution a monster grows config monsters.mutations_per_evolution body parts, one after another. Each
    part is chosen from what it can grow now: a tier-1 part for an open slot, or an upgrade of a part it already has
    (so upgrades are available straight away, not only once every slot is full). A player-controlled creature picks
    through world.settings["mutation_chooser"] if one is set: chooser(world, person, options) -> mutation id or None.
    Returns the last part grown, or None if none could be."""
    count = int(content.config.get("monsters", {}).get("mutations_per_evolution", 1))
    last = None
    for index in range(count):
        pick = _grow_one_mutation(world, content, person, cycle, index)
        if pick is None:
            break
        last = pick
    return last


def _grow_one_mutation(world, content, person, cycle: int, index: int) -> str | None:
    mutations = content.mutations or {}
    if not mutations:
        return None
    rng = random.Random(f"{world.seed}:{cycle}:mutate:{person.id}:{index}")
    line = content.monsters.get(getattr(person, "monster_line", "") or "", {})
    family = line.get("family")  # a creature grows only the parts of its own family
    mine = {m: spec for m, spec in mutations.items() if family is None or spec.get("family", family) == family}
    open_slots = [slot for slot in MUTATION_SLOTS if slot not in person.mutations]
    options = sorted(
        [m for m, spec in mine.items() if spec["slot"] in open_slots and not spec.get("upgrades")]
        + [m for m, spec in mine.items() if spec.get("upgrades") and person.mutations.get(spec["slot"]) == spec["upgrades"]])
    if not options:
        return None
    chooser = world.settings.get("mutation_chooser")
    pick = chooser(world, person, options) if chooser else rng.choice(options)
    if pick is None:
        return None
    slot = mutations[pick]["slot"]
    base = person.mutations.get(slot)
    person.mutations[slot] = pick
    if base is None:
        person.mutation_order.append(pick)
    else:  # an upgrade takes the base part's place in the name, so the name keeps its order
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
    if line is None:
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
        picked = branch_entry(content, person, cycle)
        if picked is not None:
            line_id, entry = picked
            branch(content, person, line_id, entry, cycle)
            world.events.append(Event(cycle=cycle, kind="monster",
                                      text=f"{person.name} branches into {entry.get('label', entry['id'])}.", actor=person.id))
            continue
        nxt = next_stage(content, person)
        if nxt is None and can_rebirth(content, person):
            rebirth(content, person, cycle)
            refresh_name(content, person)
            world.events.append(Event(cycle=cycle, kind="monster",
                                      text=f"{person.name} returns to its base form, stronger.", actor=person.id))
            continue
        if nxt is None or unmet(content, person, nxt, cycle):
            continue
        evolve(content, person, nxt, cycle)
        refresh_name(content, person)
        world.events.append(Event(cycle=cycle, kind="monster", text=f"{person.name} evolves into {nxt.get('label', nxt['id'])}.",
                                  actor=person.id))
        grow_mutation(world, content, person, cycle)  # each evolution grows its body parts, once the evolution is done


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
    for line_id, line in lines.items():
        stages = line.get("stages") or []
        if not stages:
            out.append(f"line {line_id}: needs at least one stage")
            continue
        ids = [s.get("id") for s in stages]
        if len(set(ids)) != len(ids):
            out.append(f"line {line_id}: stage ids repeat")
        if stages[0].get("cost", 0) != 0:
            out.append(f"line {line_id}: the first stage costs nothing")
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
                allowed = {ladder.get(stage.get("rating"))} | (set(content.config["monsters"].get("mythic_levels") or []) if stage.get("rating") == "A" else set())
                if req["level"] not in allowed:
                    out.append(f"{where}: level {req['level']} is not on the ladder for rating {stage.get('rating')} ({ladder.get(stage.get('rating'))}"
                               + (f", or a mythic {content.config['monsters']['mythic_levels']}" if stage.get("rating") == "A" else "") + ")")
            if "row" in stage and stage["row"] not in ("front", "back"):
                out.append(f"{where}: row must be front or back")
            if sum(1 for s in stage.get("skills", []) if s.get("signature")) > 1:
                out.append(f"{where}: at most one skill may be the stage's signature")
            for stat in list(req.get("stats", {})) + list(stage.get("growth", {})):
                if stat not in STATS:
                    out.append(f"{where}: unknown stat {stat}")
            for ref in stage.get("branches", []):
                target, _, sid = ref.partition("/")
                if target not in lines or sid not in {s.get("id") for s in lines[target].get("stages", [])}:
                    out.append(f"{where}: branch {ref} names a stage that does not exist")
            for sid in req.get("skills", []):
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
                    if phase.get("status") and phase["status"] not in STATUSES:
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
