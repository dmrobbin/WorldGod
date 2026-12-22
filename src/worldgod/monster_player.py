"""A monster as a player's character (docs/LABYRINTHS.md, step L2).

A player may begin as a monster: any line whose first stage is rated F (`starting_lines`). The monster is a person of the brood class on a monster line, as every
monster is (monsters.py), controlled by the player: it keeps every menu a human character has. Its Class becomes its Species (the line, the stage, the evolution tree and
what each step still needs) and its Equipment becomes its Mutations (the body's slots and the parts in them). Nothing here changes how a CPU monster lives.

make_monster builds the character, cards says what the creation screen shows, species_view and mutations_view are the two windows, skills_view the Skills window.
"""
from __future__ import annotations

from . import monsters
from .names import title_case, upfirst

STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


def is_monster(person) -> bool:
    """Whether a person is a monster of a line (a player's monster, or any other)."""
    return bool(getattr(person, "monster_line", ""))


def _label(text: str) -> str:
    return title_case(str(text).replace("_", " "))


def starting_lines(content) -> list[str]:
    """The lines a player may begin as: those whose first stage is rated F (the level 1 base stages), in a fixed order (config new_game.monster_start if it names them)."""
    named = (content.config.get("new_game") or {}).get("monster_lines")
    if named:
        return [lid for lid in named if lid in content.monsters]
    return [lid for lid in sorted(content.monsters) if content.monsters[lid]["stages"][0].get("rating") == "F"]


def line_label(content, line_id: str) -> str:
    return _label(content.monsters[line_id].get("label", line_id))


def stage_label(content, line_id: str, stage_id: str) -> str:
    for st in content.monsters[line_id]["stages"]:
        if st["id"] == stage_id:
            return _label(st.get("label", st["id"]))
    return _label(stage_id)


# --- the character -----------------------------------------------------------------------------------------------------------------------

def make_monster(world, content, spec: dict, person_id: str, region: str, player_id: str = ""):
    """Add a player's monster to a world that already exists: the first stage of the line the spec names (`line`), level 1, controlled by the player, on no side (a
    faction of None: the brood's logic never counts it). Returns (person, report). Raises ValueError on a line a player may not begin as, a taken id or an unknown region."""
    from .character import initialise
    from .model import NPC
    from .skills import update_passives
    line_id = spec.get("line")
    if line_id not in starting_lines(content):
        raise ValueError("a new monster begins as one of: " + ", ".join(line_label(content, l) for l in starting_lines(content)))
    if person_id in world.npcs or person_id in world.dead or person_id in world.scattered:
        raise ValueError(f"{person_id} is already in the world")
    if region not in world.regions:
        raise ValueError(f"there is no region called {region}")
    first = content.monsters[line_id]["stages"][0]
    name = str(spec.get("name") or first.get("label") or "Monster")[:40]
    person = NPC(id=person_id, name=name, faction=None, region=region, archetype="brood_spawn", protected=False, cls="brood_spawn",
                 order_affinity=5.0, controlled_by=player_id)
    world.npcs[person.id] = person
    initialise(person, monsters.growth_class(content, content.classes["brood_spawn"], line_id, first["id"]), world, content, int(spec.get("level", 1)))
    monsters.start_line(content, person, line_id, world.cycle)
    monsters.learn_level_skills(content, person)
    monsters.refresh_slots(content, person)
    update_passives(world, content, 0)
    from .mana import max_mana
    person.mp = min(person.mp, max_mana(content, person, world))   # a new creature starts with no more mana than its pool (as a hatchling does)
    from .locations import arrive
    arrive(world, content, person)
    return person, []


# --- what a stage is --------------------------------------------------------------------------------------------------------------------

def skill_rows(content, stage: dict, person=None) -> list[dict]:
    """The skills a stage gives, each {"id", "label", "kind", "level", "description", "learned"}: a skill with a level of its own is learned at it, the rest at once."""
    from .codex import _effect_text
    out = []
    for sk in stage.get("skills", []):
        spec = content.skills.get(sk["id"], {})
        row = {"id": sk["id"], "label": spec.get("label", sk["id"]), "kind": spec.get("kind") or "", "level": spec.get("level", 1),
               "description": spec.get("description", ""), "effects": _effect_text(spec["effect"]) if spec.get("effect") else []}
        if person is not None:
            row["learned"] = sk["id"] in person.skills
        out.append(row)
    return out


def level_floor(content, stage: dict) -> int:
    """The level a player's monster must have reached to become this stage: the stage's own `requires.level`, or the ladder's for its rating (config monsters.player.rank_levels), whichever is
    higher. The content gives the first stage of a branch no level (a red slime asks nothing of a blue one), and a CPU monster takes it as it comes; a player's monster does not
    step into rank E at level 1."""
    table = (content.config.get("monsters", {}).get("player") or {}).get("rank_levels") or {}
    return max(int((stage.get("requires") or {}).get("level", 0)), int(table.get(stage.get("rating", ""), 0)))


def time_text(content, beats: int) -> str:
    """A length of time as the player reads it, never in cycles: "12 min", "2 h", "1 day 6 h" (a beat is the clock's own unit: costs.duration_label)."""
    from . import costs, schedule
    beats = max(0, int(beats))
    day = schedule.day_beats(content)
    if beats >= day:
        days, rest = divmod(beats, day)
        return f"{days} day{'' if days == 1 else 's'}" + (f" {costs.duration_label(rest, content)}" if rest else "")
    return costs.duration_label(beats, content)


def missing(content, person, stage: dict, cycle: int) -> list[str]:
    """What still stands between a player's monster and a stage: `monsters.unmet`, with the level the ladder asks (`level_floor`) in place of the stage's own, and a wait in the clock's
    units (never "cycles")."""
    import re
    out = [re.sub(r"^(\d+) more cycles at this stage$", lambda m: f"{time_text(content, int(m.group(1)))} more at this stage", m)
           for m in monsters.unmet(content, person, stage, cycle) if not m.startswith("level ")]
    floor = level_floor(content, stage)
    if person.level < floor:
        out.append(f"level {floor}")
    return out


def needs_of(content, person, stage: dict, cycle: int) -> list[dict]:
    """What a stage asks of a monster that would become it, each as {"text", "met"} with the progress in words ("Level 5 (you are 3)"): bio-mass, level, stats, skills and the
    time at the stage. For a monster that is not yet anything (a card) pass person=None: every need is unmet."""
    req = stage.get("requires", {})
    out = []
    cost = stage.get("cost", 0)
    if cost:
        have = person.biomass if person is not None else 0.0
        out.append({"text": f"{cost:g} bio-mass" + (f" (you have {have:.1f})" if person is not None else ""), "met": person is not None and have + 1e-9 >= cost})
    floor = level_floor(content, stage)
    if floor > 1:
        out.append({"text": f"Level {floor}" + (f" (you are {person.level})" if person is not None else ""), "met": person is not None and person.level >= floor})
    for stat, minimum in req.get("stats", {}).items():
        have = person.stats.get(stat, 0.0) if person is not None else 0.0
        out.append({"text": f"{stat} above {minimum:g}" + (f" (you have {have:.1f})" if person is not None else ""), "met": person is not None and have > minimum})
    for sid in req.get("skills", []):
        label = content.skills[sid]["label"] if sid in content.skills else sid
        out.append({"text": f"The skill {label}", "met": person is not None and sid in person.skills})
    if "age" in req:
        waited = (cycle - person.stage_cycle) if person is not None else 0
        out.append({"text": f"{time_text(content, req['age'])} at this stage" + (f" ({time_text(content, max(0, waited))} so far)" if person is not None else ""), "met": person is not None and waited >= req["age"]})
    return out


def tree_of(content, line_id: str, index: int = 0, person=None, cycle: int = 0, depth: int = 0, path: frozenset = frozenset()) -> dict:
    """The evolution tree from a stage downward, in the shape the class tree on the page draws (WG.classTree): {"id", "label", "tier", "description", "needs": [{"text"}],
    "requires": [], "children", "current", "qualifies", "gaps"}, and for the root also {"root", "target", "advanced" (whether any stage follows), "nodes"}. A stage's `tier` is basic at the
    root, advanced one step down and epic below that (the page folds a long tree by it). With a person, the stage they are at is marked `current` and a stage they could
    evolve into now `qualifies`; `gaps` lists what a stage still needs."""
    line = content.monsters[line_id]
    stage = line["stages"][index]
    key = f"{line_id}/{stage['id']}"
    needs = needs_of(content, None, stage, cycle)
    node = {"id": key, "label": f"{_label(stage.get('label', stage['id']))} ({stage.get('rating', '?')})", "tier": ("basic", "advanced", "epic")[min(depth, 2)],
            "description": stage.get("description", ""), "needs": [{"text": n["text"]} for n in needs], "requires": [], "children": [], "rating": stage.get("rating", "")}
    if person is not None:
        here = getattr(person, "monster_line", "") == line_id and getattr(person, "stage", "") == stage["id"]
        node["current"] = here
        if not here and depth:
            gaps = missing(content, person, stage, cycle)
            node["qualifies"] = not gaps
            node["gaps"] = [f"Needs {m}" for m in gaps]
    if key in path or depth >= 12:
        return node
    path = path | {key}
    branches = stage.get("branches", [])
    leads_to = {tuple(ref.split("/", 1)) for ref in branches}
    if index + 1 < len(line["stages"]) and (line_id, line["stages"][index + 1]["id"]) not in leads_to:
        node["children"].append(tree_of(content, line_id, index + 1, person, cycle, depth + 1, path))
    for ref in branches:
        branch_line, sid = ref.split("/", 1)
        node["children"].append(tree_of(content, branch_line, monsters.stage_index(content.monsters[branch_line], sid), person, cycle, depth + 1, path))
    return node


def _count(node: dict) -> int:
    return 1 + sum(_count(k) for k in node["children"])


def tree_for(content, line_id: str, index: int = 0, person=None, cycle: int = 0) -> dict:
    """A tree as the class tree widget takes it: the root, the node to open on, whether anything follows, and how many stages it holds."""
    root = tree_of(content, line_id, index, person, cycle)
    target = next((n["id"] for n in _walk(root) if n.get("current")), root["id"])
    return {"root": root, "target": target, "advanced": bool(root["children"]), "nodes": _count(root)}


def _walk(node: dict):
    yield node
    for kid in node["children"]:
        yield from _walk(kid)


# --- the parts a line can grow ----------------------------------------------------------------------------------------------------------

def parts_of_line(content, line_id: str) -> list[dict]:
    """The body parts any monster of the line can come to grow, over all its stages and the stages it may branch into: [{"slot", "label", "parts": [{"id", "label", "tier", "pool",
    "exclusive", "text"}]}], by the kind of slot, parts sorted by tier then label. A part is the line's if a creature at some stage of it would have it in its pools (`part_in_pool`)."""
    from types import SimpleNamespace
    seen: dict = {}
    for stage in _line_stages(content, line_id):
        probe = SimpleNamespace(monster_line=stage[0], stage=stage[1])
        for mid, spec in (content.mutations or {}).items():
            if mid not in seen and monsters.part_in_pool(content, probe, spec):
                seen[mid] = spec
    groups: dict = {}
    for mid, spec in seen.items():
        kind = monsters.slot_kind(spec["slot"])
        groups.setdefault(kind, []).append({"id": mid, "label": spec.get("label", mid), "tier": spec.get("tier", 1), "pool": spec.get("pool", "category"),
                                            "exclusive": spec.get("pool") == "exclusive", "text": monsters.mutation_words(spec), "grants_slot": spec.get("grants_slot")})
    body = monsters.body_slots(content, line_id)
    order = {monsters.slot_kind(s): i for i, s in enumerate(body)}
    return [{"slot": kind, "label": monsters.slot_label(content, kind), "parts": sorted(parts, key=lambda p: (p["tier"], p["label"]))}
            for kind, parts in sorted(groups.items(), key=lambda kv: (order.get(kv[0], 99), kv[0]))]


def _line_stages(content, line_id: str) -> list[tuple]:
    """Every (line, stage) a monster that begins on this line can pass through: down its own stages and through every branch."""
    out, todo = [], [(line_id, 0)]
    done = set()
    while todo:
        lid, i = todo.pop()
        stage = content.monsters[lid]["stages"][i]
        if (lid, stage["id"]) in done:
            continue
        done.add((lid, stage["id"]))
        out.append((lid, stage["id"]))
        if i + 1 < len(content.monsters[lid]["stages"]):
            todo.append((lid, i + 1))
        for ref in stage.get("branches", []):
            bl, sid = ref.split("/", 1)
            todo.append((bl, monsters.stage_index(content.monsters[bl], sid)))
    return out


def cards(content) -> dict:
    """What the create screen shows for each line a player may begin as: {"default", "monsters": [card]}. A card: {"id", "label", "description", "stage", "rating", "categories",
    "strengths" (its best stats), "slots" ([{"id", "label"}] the body it starts with), "abilities" (the stage's skills), "tree", "parts" (what it can grow, by slot), "ends" (the top stage)}."""
    out = []
    for line_id in starting_lines(content):
        line = content.monsters[line_id]
        first = line["stages"][0]
        grades = monsters.growth_class(content, content.classes["brood_spawn"], line_id, first["id"]).get("grades") or {}
        rates = content.config["character"]["grade_rate"]
        ranked = sorted(((stat, (rates[g] if isinstance(g, str) else g)) for stat, g in grades.items()), key=lambda kv: (-kv[1], kv[0]))
        body = monsters.body_slots(content, line_id, first["id"])
        tree = tree_for(content, line_id, 0)
        out.append({"id": line_id, "label": _label(first.get("label", first["id"])), "line_label": line_label(content, line_id), "description": line.get("description", ""),
                    "stage": _label(first.get("label", first["id"])), "rating": first.get("rating", ""), "family": line.get("family", ""),
                    "categories": [_label(c) for c in monsters.categories_of(content, line_id, first["id"])],
                    "strengths": [stat for stat, _ in ranked[:2]],
                    "slots": [{"id": s, "label": monsters.slot_label(content, s)} for s in body],
                    "abilities": skill_rows(content, first), "tree": tree,
                    "parts": parts_of_line(content, line_id),
                    "ends": [n["label"] for n in _walk(tree["root"]) if not n["children"]],
                    "default": False})
    if out:
        out[0]["default"] = True
    return {"default": out[0]["id"] if out else "", "monsters": out}


# --- the windows ------------------------------------------------------------------------------------------------------------------------

def _stage_of(content, person) -> dict:
    return monsters.current_stage(content, person) or {}


def species_name(content, person) -> str:
    """What the page calls the monster's kind in a line: its stage ("Drone"), the word that stands where a human's class does."""
    return _label(_stage_of(content, person).get("label", getattr(person, "stage", "") or ""))


def summary(content, person) -> dict:
    """The short form for the state: {"kind": "monster", "line", "line_label", "stage", "stage_label", "rating"}."""
    stage = _stage_of(content, person)
    return {"kind": "monster", "biomass": round(person.biomass, 1), "line": person.monster_line, "line_label": line_label(content, person.monster_line), "stage": person.stage,
            "stage_label": species_name(content, person), "rating": stage.get("rating", "")}


def _choices(world, content, person) -> list[dict]:
    """The evolutions open to the monster from here: each branch of its stage, then the next stage of its own line (as monster_builder offers them)."""
    cycle = world.cycle
    stage = _stage_of(content, person)
    line = content.monsters[person.monster_line]
    refs = [(ref.split("/", 1)[0], ref.split("/", 1)[1]) for ref in stage.get("branches", [])]
    nxt = monsters.next_stage(content, person)
    if nxt is not None and not any(l == person.monster_line and s == nxt["id"] for l, s in refs):
        refs.append((person.monster_line, nxt["id"]))
    out = []
    for line_id, sid in refs:
        entry = content.monsters[line_id]["stages"][monsters.stage_index(content.monsters[line_id], sid)]
        gaps = missing(content, person, entry, cycle)
        out.append({"to": f"{line_id}/{sid}", "line": line_id, "stage": sid, "label": _label(entry.get("label", sid)), "rating": entry.get("rating", ""),
                    "branch": line_id != person.monster_line, "description": entry.get("description", ""),
                    "needs": needs_of(content, person, entry, cycle), "ready": not gaps, "missing": gaps,
                    "growth": {k: round(v, 2) for k, v in entry.get("growth", {}).items()}, "grants": skill_rows(content, entry)})
    return out


def species_view(world, content, person) -> dict:
    """The Species window: the line and the stage the monster is, its categories and how its stats grow, the evolution tree with each step's needs and progress, the choices open now
    (with what each still needs), and the skills of the stage."""
    if not is_monster(person):
        raise ValueError("this character is not a monster")
    stage = _stage_of(content, person)
    line = content.monsters[person.monster_line]
    index = monsters.stage_index(line, person.stage)
    choices = _choices(world, content, person)
    grades = monsters.person_growth_class(content, person).get("grades") or {}
    rates = content.config["character"]["grade_rate"]
    ranked = sorted(((s, (rates[g] if isinstance(g, str) else g)) for s, g in grades.items()), key=lambda kv: (-kv[1], kv[0]))
    return {"name": person.name, "line": person.monster_line, "line_label": line_label(content, person.monster_line), "stage": person.stage, "stage_label": species_name(content, person),
            "rating": stage.get("rating", ""), "description": stage.get("description", "") or line.get("description", ""), "level": person.level, "rank": person.rank,
            "categories": [_label(c) for c in monsters.categories_of(content, person.monster_line, person.stage)],
            "strengths": [s for s, _ in ranked[:2]], "growth": {k: round(v, 2) for k, v in stage.get("growth", {}).items()},
            "biomass": round(person.biomass, 1), "evolutions": getattr(person, "evolutions", 0), "rebirths": getattr(person, "rebirths", 0),
            "cycles_here": max(0, world.cycle - person.stage_cycle), "time_here": time_text(content, max(0, world.cycle - person.stage_cycle)), "row": getattr(person, "row", "") or monsters.stage_row(content, line, stage),
            "stage_number": index + 1, "stages_in_line": len(line["stages"]), "top": monsters.next_stage(content, person) is None and not stage.get("branches"),
            "tree": tree_for(content, person.monster_line, index, person, world.cycle), "choices": choices, "ready": any(c["ready"] for c in choices),
            "skills": skill_rows(content, stage, person)}


def _part_row(content, slot: str, mid: str | None) -> dict:
    row = {"slot": slot, "label": monsters.slot_label(content, slot), "kind": monsters.slot_kind(slot), "part": None, "empty": mid is None}
    if mid is not None:
        spec = content.mutations.get(mid) or {}
        row["part"] = {"id": mid, "label": spec.get("label", mid), "text": monsters.mutation_words(spec) if spec else "", "tier": spec.get("tier", 1),
                       "pool": spec.get("pool", ""), "exclusive": spec.get("pool") == "exclusive", "grants_slot": spec.get("grants_slot"),
                       "trigger": spec.get("trigger", "passive"), "upgrades": spec.get("upgrades")}
    return row


def mutations_view(world, content, person) -> dict:
    """The Mutations window: the body's slots (each with the part in it and what that part does), the grafts (parts that opened a slot, kept beside the body), the part count and the highest tier
    the stage may grow."""
    if not is_monster(person):
        raise ValueError("this character is not a monster")
    monsters.refresh_slots(content, person)
    held = person.mutations
    slots = [_part_row(content, s, held.get(s)) for s in monsters.slots_of(content, person)]
    grafts = []
    for key, mid in held.items():
        if monsters.is_graft(key):
            row = _part_row(content, key, mid)
            granted = key[len(monsters.GRAFT):]
            row["label"] = f"Graft: {monsters.slot_label(content, granted).lower()}"
            row["granted"] = granted
            grafts.append(row)
    from .gear import mutation_effects
    return {"name": person.name, "stage_label": species_name(content, person), "slots": slots, "grafts": grafts,
            "grown": len([1 for s in slots if not s["empty"]]) + len(grafts), "open": len([1 for s in slots if s["empty"]]),
            "tier_cap": monsters.tier_cap(content, person),
            "per_evolution": int(content.config.get("monsters", {}).get("mutations_per_evolution", 1)),
            "note": "Body parts grow when you evolve: you choose each one." if not held else ""}


def skills_view(world, content, person) -> dict:
    """The Skills window for a monster, in the shape the class skill tree has: the stages it has been through (and the one ahead) as clusters of skills, each learned, available at its
    level, or locked behind a stage it has not reached."""
    from .skilltree import progress
    line = content.monsters[person.monster_line]
    here = monsters.stage_index(line, person.stage)
    clusters = []
    for index, stage in enumerate(line["stages"][:here + 2]):
        nodes = []
        for row in skill_rows(content, stage, person):
            if row["learned"]:
                status, reason = "learned", ""
            elif index > here:
                status, reason = "locked", f"evolve to {_label(stage.get('label', stage['id']))}"
            elif row["level"] > person.level:
                status, reason = "locked", f"level {row['level']}"
            else:
                status, reason = "available", ""
            node = {"id": row["id"], "label": row["label"], "level": row["level"], "kind": _label(row["kind"]) if row["kind"] else "skill", "mp": 0, "status": status, "choice": None,
                    "description": row["description"], "needs": "", "next": False}
            if reason:
                node["reason"] = reason
            nodes.append(node)
        if nodes:
            clusters.append({"label": f"{_label(stage.get('label', stage['id']))} ({stage.get('rating', '?')})" + (" - your stage" if index == here else " - next" if index > here else ""),
                             "open": index == here, "nodes": nodes})
    return {"tree": {"family": person.monster_line, "spine": [], "branch": {"label": f"{species_name(content, person)} skills", "clusters": clusters}, "progress": progress(person)}}


def allowed_actions(content, person):
    """The actions a player's monster may take (config monsters.player.actions), or None for anyone else: a human's menu is the whole list."""
    if not is_monster(person) or not getattr(person, "controlled_by", ""):
        return None
    return set((content.config.get("monsters", {}).get("player") or {}).get("actions") or ())
