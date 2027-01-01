"""A monster as a player's character (docs/LABYRINTHS.md, step L2).

A player may begin as a monster: any line whose first stage is rated F (`starting_lines`). The monster is a person of the brood class on a monster line, as every
monster is (monsters.py), controlled by the player: it keeps every menu a human character has. Its Class becomes its Species (the line, the stage, the evolution tree and
what each step still needs) and its Equipment becomes its Mutations (the body's slots and the parts in them). Nothing here changes how a CPU monster lives.

make_monster builds the character, cards says what the creation screen shows, species_view and mutations_view are the two windows, skills_view the Skills window.
"""
from __future__ import annotations

from . import monsters
from .art import art_of, monster_art
from .model import Event
from .names import title_case, upfirst

STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


def is_monster(person) -> bool:
    """Whether a person is a monster of a line (a player's monster, or any other)."""
    return bool(getattr(person, "monster_line", ""))


def _label(text: str) -> str:
    return title_case(str(text).replace("_", " "))


def starting_lines(content) -> list[str]:
    """The lines a player may begin as: those whose first stage is rated F (the level 1 base stages) and are not `trial_only`, in a fixed order (config new_game.monster_start if it names them)."""
    named = (content.config.get("new_game") or {}).get("monster_lines")
    if named:
        return [lid for lid in named if lid in content.monsters]
    return [lid for lid in sorted(content.monsters) if content.monsters[lid]["stages"][0].get("rating") == "F" and not content.monsters[lid].get("trial_only")]   # (not the goddesses' hosts: trials.py)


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
    """The level a player's monster must have reached to become this stage: the stage's own `requires.level` when it states one (it may sit below its rating's rung: S1 lowered the
    Adder to 9), else the ladder's for its rating (config monsters.player.rank_levels). The content gives the first stage of a branch no level (a red slime asks nothing of a blue one),
    and a CPU monster takes it as it comes; a player's monster does not step into rank E at level 1."""
    own = (stage.get("requires") or {}).get("level")
    if own is not None:
        return int(own)
    table = (content.config.get("monsters", {}).get("player") or {}).get("rank_levels") or {}
    return int(table.get(stage.get("rating", ""), 0))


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
    roads = monsters.roads_of(content, stage)   # a stage with two roads in (T54): one line names them, and it is met when a monster has what either asks
    if roads:
        out.append({"text": "Either " + ", or ".join(roads), "met": person is not None and any(monsters.road_met(person, b) for b in stage["requires_any"])})
    if "age" in req:
        waited = (cycle - person.stage_cycle) if person is not None else 0
        out.append({"text": f"{time_text(content, req['age'])} at this stage" + (f" ({time_text(content, max(0, waited))} so far)" if person is not None else ""), "met": person is not None and waited >= req["age"]})
    return out


def tree_of(content, line_id: str, index: int = 0, person=None, cycle: int = 0, depth: int = 0, path: frozenset = frozenset()) -> dict:
    """The evolution tree from a stage downward, in the shape the class tree on the page draws (WG.classTree): {"id", "label", "tier", "description", "needs": [{"text"}],
    "requires": [], "children", "current", "qualifies", "gaps"}, and for the root also {"root", "target", "advanced" (whether any stage follows), "nodes"}. A stage's `tier` is basic at the
    root, advanced one step down and epic below that (the page folds a long tree by it). With a person, the stage they are at is marked `current` and a stage they could
    evolve into now `qualifies`; `gaps` lists what a stage still needs."""
    from .playerview import stage_growth
    line = content.monsters[line_id]
    stage = line["stages"][index]
    key = f"{line_id}/{stage['id']}"
    needs = needs_of(content, None, stage, cycle)
    node = {"id": key, "label": f"{_label(stage.get('label', stage['id']))} ({stage.get('rating', '?')})", "tier": ("basic", "advanced", "epic")[min(depth, 2)],
            "description": stage.get("description", ""), "needs": [{"text": n["text"]} for n in needs], "requires": [], "children": [], "rating": stage.get("rating", ""),
            "growth": stage_growth(content, line_id, stage["id"])}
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
    """What the create screen shows for each line a player may begin as: {"default", "monsters": [card]}. A card: {"id", "label", "line_label", "line_kind" (how a foe card names the line: "Bug line", "Marrow brood"), "description", "stage", "rating", "categories",
    "strengths" (its best stats), "slots" ([{"id", "label"}] the body it starts with), "abilities" (the stage's skills), "tree", "parts" (what it can grow, by slot), "ends" (the top stage)}."""
    from .playerview import stage_growth
    from .wild import line_label as kind_of_line
    out = []
    for line_id in starting_lines(content):
        line = content.monsters[line_id]
        first = line["stages"][0]
        grades = monsters.growth_class(content, content.classes["brood_spawn"], line_id, first["id"]).get("grades") or {}
        rates = content.config["character"]["grade_rate"]
        ranked = sorted(((stat, (rates[g] if isinstance(g, str) else g)) for stat, g in grades.items()), key=lambda kv: (-kv[1], kv[0]))
        body = monsters.body_slots(content, line_id, first["id"])
        tree = tree_for(content, line_id, 0)
        out.append({"id": line_id, "label": _label(first.get("label", first["id"])), "line_label": line_label(content, line_id), "line_kind": kind_of_line(content, line_id), "description": line.get("description", ""),
                    "stage": _label(first.get("label", first["id"])), "rating": first.get("rating", ""), "family": line.get("family", ""), "art": monster_art(line_id, first["id"]),
                    "categories": [_label(c) for c in monsters.categories_of(content, line_id, first["id"])],
                    "strengths": [stat for stat, _ in ranked[:2]], "growth": stage_growth(content, line_id, first["id"]),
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


def evolve_cost(content, person) -> float | None:
    """The bio-mass the cheapest evolution open from here costs (the next stage of the line, or a branch): what the monster must have to evolve. None at the end of the line."""
    stage = _stage_of(content, person)
    line = content.monsters.get(person.monster_line) or {}
    refs = [tuple(ref.split("/", 1)) for ref in stage.get("branches", [])]
    nxt = monsters.next_stage(content, person)
    if nxt is not None and not any(l == person.monster_line and s == nxt["id"] for l, s in refs):
        refs.append((person.monster_line, nxt["id"]))
    costs = []
    for line_id, sid in refs:
        entry = content.monsters[line_id]["stages"][monsters.stage_index(content.monsters[line_id], sid)]
        costs.append(float(entry.get("cost", 0)))
    return min(costs) if costs else None


def display_rank(content, person) -> str:
    """The rank a page shows for a character: a monster's rating (its stage's letter, "B" for a dark eagle) where a human shows the adventurer rank,
    else the person's own adventurer rank. Only the page reads this; the rank that sets a fight's bonus or a dungeon's door stays `person.rank`."""
    if content is None or not is_monster(person):
        return getattr(person, "rank", "") or ""
    return _stage_of(content, person).get("rating") or getattr(person, "rank", "") or ""


def summary(content, person) -> dict:
    """The short form for the state: {"kind": "monster", "biomass", "need" (the bio-mass the next evolution costs, or None), "line", "line_label", "stage", "stage_label", "rating"}."""
    stage = _stage_of(content, person)
    need = evolve_cost(content, person)
    return {"kind": "monster", "biomass": round(person.biomass, 1), "need": need, "line": person.monster_line, "line_label": line_label(content, person.monster_line), "stage": person.stage,
            "stage_label": species_name(content, person), "rating": stage.get("rating", ""), "art": art_of(person)}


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
        out.append({"to": f"{line_id}/{sid}", "line": line_id, "stage": sid, "label": _label(entry.get("label", sid)), "rating": entry.get("rating", ""), "art": monster_art(line_id, sid),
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
    return {"name": person.name, "line": person.monster_line, "line_label": line_label(content, person.monster_line), "stage": person.stage, "stage_label": species_name(content, person), "art": art_of(person),
            "rating": stage.get("rating", ""), "description": stage.get("description", "") or line.get("description", ""), "level": person.level, "rank": display_rank(content, person),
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
        row["part"] = {"id": mid, "label": spec.get("label", mid), "text": monsters.mutation_words(spec, own=True) if spec else "", "tier": spec.get("tier", 1),
                       "pool": spec.get("pool", ""), "exclusive": spec.get("pool") == "exclusive", "grants_slot": spec.get("grants_slot"),
                       "trigger": spec.get("trigger", "passive"), "upgrades": spec.get("upgrades")}
    return row


def _category(content, person) -> tuple[str, str]:
    """What the monster is at its stage, as the first of its categories: (id, label). The pages draw a body outline for it."""
    line = getattr(person, "monster_line", "") or ""
    if line not in content.monsters:
        return "", ""
    cats = monsters.categories_of(content, line, getattr(person, "stage", None) or None)
    cid = cats[0] if cats else ""
    return cid, ((content.config.get("monsters", {}).get("categories") or {}).get(cid) or {}).get("label", cid)


def _brief(content, mid: str) -> dict:
    spec = content.mutations[mid]
    grants = spec.get("grants_slot")
    return {"id": mid, "label": spec.get("label", mid), "tier": spec.get("tier", 1), "text": monsters.mutation_words(spec), "exclusive": spec.get("pool") == "exclusive",
            "graft": bool(grants), "opens": monsters.slot_label(content, grants) if grants else None}


def _slot_parts(content, person) -> dict:
    """What each slot of the body could take now, as the pick screens would offer it (`monsters.part_options`: the line's pools, up to the stage's tier, owned parts left out):
    {slot: {"grows": [parts that improve the part held there], "options": [the other parts that fit there: a part for an open slot, an exclusive part that would take the place of the
    one held, a graft that opens a slot of its own (listed with the first slot of its kind)]}}. Each part is {"id", "label", "tier", "text", "exclusive", "graft", "opens"}."""
    slots = monsters.slots_of(content, person)
    out = {s: {"grows": [], "options": []} for s in slots}
    for mid in monsters.part_options(content, person):
        spec = content.mutations[mid]
        where = monsters.part_slot(content, person, mid)
        if where is None:
            continue
        if monsters.is_graft(where):
            where = next((s for s in slots if monsters.slot_kind(s) == monsters.slot_kind(spec["slot"])), None)
            if where is None:
                continue
        if where in out:
            out[where]["grows" if spec.get("upgrades") else "options"].append(_brief(content, mid))
    for parts in out.values():
        for key in parts:
            parts[key].sort(key=lambda r: (r["tier"], r["label"]))
    return out


def part_totals(content, person, triggered_too: bool = True) -> list[str]:
    """What a monster's parts add up to, as short facts: the passive effects summed ("+2 Strength", "+9% defence"), then (unless `triggered_too` is False) each part that works on a trigger in
    its own words. The body views leave the triggers out: they stay in their slot's box and card."""
    total: dict = {}
    triggered = []
    for mid in getattr(person, "mutations", {}).values():
        spec = (content.mutations or {}).get(mid) or {}
        if spec.get("trigger", "passive") == "passive":
            for key, amount in (spec.get("effect") or {}).items():
                total[key] = total.get(key, 0.0) + amount
        else:
            triggered.append(monsters.mutation_words(spec).rstrip("."))
    return [monsters._passive_fact(k, v).rstrip(".") for k, v in total.items()] + ([t for t in triggered if t] if triggered_too else [])


def body_view(content, base, final, made: list[dict]) -> dict:
    """The body a pick screen draws: the slots the monster will have (`final`, after the stage step and the picks), each with the part it holds before the picks (`base`) and the pick
    that lands in it: {"slot", "label", "kind", "empty", "part" (as `_part_row`), "opened" (a slot the picks open), "pick"}. Beside the slots: "name" and "rating" of the stage the monster becomes, and
    "totals" (what the body's parts add up to once the picks are in, as `part_totals` without the triggered effects). A pick is {"id", "label", "tier", "text", "kind" ("new" for an
    open slot, "up" for an improved part, "swap" for a part taken out), "extra"}; a graft is in "grafts" instead, and opens a slot. Nothing is changed."""
    held = base.mutations
    had = set(monsters.slots_of(content, base))
    picks: dict = {}
    grafts = []
    for row in made:
        pick = {"id": row["id"], "label": row["label"], "tier": row["tier"], "text": row["text"], "extra": bool(row.get("extra")),
                "kind": "up" if row.get("upgrade") else "swap" if row.get("replaces") else "new"}
        if row.get("graft"):
            grafts.append({**pick, "kind": "graft", "opens": monsters.slot_label(content, content.mutations[row["id"]]["grants_slot"])})
            continue
        before = picks.get(row.get("slot_key"))
        if before and pick["kind"] == "up":
            pick["kind"] = before["kind"]   # improved after it was put there in this same evolution: the slot is still what the first pick made it
        picks[row.get("slot_key")] = pick
    slots = []
    for slot in monsters.slots_of(content, final):
        slot_row = _part_row(content, slot, held.get(slot))
        slot_row.update({"opened": slot not in had, "pick": picks.get(slot)})
        slots.append(slot_row)
    category, category_label = _category(content, final)
    return {"category": category, "category_label": category_label, "name": species_name(content, final), "rating": _stage_of(content, final).get("rating", ""), "totals": part_totals(content, final, False),
            "slots": slots, "grafts": grafts, "tier_cap": monsters.tier_cap(content, final)}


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
    choices = _slot_parts(content, person)
    for row in slots:
        row.update(choices.get(row["slot"], {"grows": [], "options": []}))
    category, category_label = _category(content, person)
    return {"name": person.name, "category": category, "category_label": category_label, "totals": part_totals(content, person, False), "stage_label": species_name(content, person),
            "rating": _stage_of(content, person).get("rating", ""), "slots": slots, "grafts": grafts,
            "grown": len([1 for s in slots if not s["empty"]]) + len(grafts) + len(strays(content, person)), "open": len([1 for s in slots if s["empty"]]),
            "tier_cap": monsters.tier_cap(content, person), "strays": strays(content, person),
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


# --- evolving (docs/LABYRINTHS.md, L4) ---------------------------------------------------------------------------------------------------
#
# A player's monster evolves when it chooses to: it picks the path (when more than one is ready), then each part it grows, then confirms. The engine does the work (`monsters.evolve` or
# `monsters.branch`, then `monsters.grow_mutation` with a `mutation_chooser` that answers with the player's picks, as monster_builder does): nothing here is a second set of rules. Every
# pick is shown from a copy of the monster that has already taken the choices before it, so a later pick sees the slots an earlier one opened or filled. The change is made all at once
# when the monster goes to bed (`sleeping.go_to_bed`, the intent's payload carries the choice), and the day it sleeps is the day it takes.

class _Sim:
    """What the part draw needs of a world, for a monster that is only being tried: the seed, the settings and somewhere to write the events it would have made."""
    def __init__(self, world):
        self.seed, self.cycle, self.settings, self.events = world.seed, world.cycle, {}, []


def _ready_choice(world, content, person, to: str) -> dict:
    choice = next((c for c in _choices(world, content, person) if c["to"] == to), None)
    if choice is None:
        raise ValueError("that is not a path you can evolve along")
    if not choice["ready"]:
        raise ValueError("you are not ready to evolve into " + choice["label"] + ": you need " + ", ".join(choice["missing"]))
    return choice


def _step_into(content, person, choice: dict, cycle: int) -> None:
    """The evolution itself, as the engine has it: a branch moves the monster onto another line at its entry stage, the line's next stage is an evolution."""
    if choice["branch"]:
        line_id, sid = choice["to"].split("/", 1)
        monsters.branch(content, person, line_id, content.monsters[line_id]["stages"][monsters.stage_index(content.monsters[line_id], sid)], cycle)
    else:
        monsters.evolve(content, person, monsters.next_stage(content, person), cycle)


def part_option(content, person, mid: str) -> dict:
    """A part a monster may grow now, as the pick lists it: {"id", "label", "text", "tier", "slot" (where it would go, in words), "slot_kind", "exclusive", "graft", "general", "upgrade" (the part it
    improves), "replaces" (the part an exclusive part takes the place of)}."""
    spec = content.mutations[mid]
    slot = monsters.part_slot(content, person, mid) or spec["slot"]
    held = person.mutations
    graft = monsters.is_graft(slot)
    base = content.mutations.get(spec.get("upgrades") or "") or {}
    old = held.get(slot) if not graft else None
    where = f"Graft: {monsters.slot_label(content, slot[len(monsters.GRAFT):]).lower()}" if graft else monsters.slot_label(content, slot)
    return {"id": mid, "label": spec.get("label", mid), "text": monsters.mutation_words(spec, own=True), "tier": spec.get("tier", 1), "slot": where, "slot_kind": monsters.slot_kind(spec["slot"]), "slot_key": slot,
            "exclusive": spec.get("pool") == "exclusive", "graft": graft, "general": spec.get("pool") == "general",
            "upgrade": base.get("label", spec.get("upgrades")) if spec.get("upgrades") else None,
            "replaces": (content.mutations.get(old) or {}).get("label", old) if old and not spec.get("upgrades") else None}


def _options(content, person, general_taken: bool) -> list[dict]:
    """The full list of what the monster may grow now, by the slot of its body (the body's order, grafts last), then tier, then name."""
    order = {monsters.slot_kind(s): i for i, s in enumerate(monsters.slots_of(content, person))}
    rows = [part_option(content, person, mid) for mid in monsters.part_options(content, person, allow_general=not general_taken)]
    return sorted(rows, key=lambda r: (order.get(r["slot_kind"], 99), r["graft"], r["tier"], r["label"]))


def extra_settings(content, person) -> dict | None:
    """config monsters.extra_parts for this monster, or None when it may not buy extra parts (switched off, or players only and the monster is not a player's)."""
    cfg = (content.config.get("monsters") or {}).get("extra_parts") or {}
    if not cfg.get("enabled") or (cfg.get("players_only", True) and not getattr(person, "controlled_by", "")):
        return None
    return cfg


def extra_price(cfg: dict | None, rating: str, bought: int) -> float | None:
    """What the next extra part costs in bio-mass when `bought` extras are already in this evolution: the base for the rating of the stage being evolved into, a further `growth` share
    more for each one before it, rounded to one decimal (2, 3, 4.5, 6.8, ...). None when no extra is offered for that rating (nothing evolves into F)."""
    base = ((cfg or {}).get("base") or {}).get(rating)
    if base is None:
        return None
    return round(float(base) * (1 + float((cfg or {}).get("growth", 0.5))) ** bought, 1)


def _plan_walk(world, content, person, to: str, picks: list[str]) -> dict:
    """Take the path and the picks on a copy of the monster: the evolution's normal parts (config monsters.mutations_per_evolution), then any extras bought with the bio-mass left after
    the stage's cost. Returns {"sim" (the copy), "made" (the picks as options were listed when they were made; an extra carries "extra": True and its "price"), "options" (for the next
    normal pick), "done" (the normal picks are all made), "extra" (what a further part would cost and whether it can be bought: see evolution_plan)}.
    Raises ValueError for a path that is not ready, a pick that is not in the list at its turn, or an extra that is not affordable."""
    import copy
    choice = _ready_choice(world, content, person, to)
    sim, ghost = copy.deepcopy(person), _Sim(world)
    _step_into(content, sim, choice, world.cycle)
    stage_cost = round(person.biomass - sim.biomass, 6)
    base = copy.deepcopy(sim)   # the body as the new stage has it, before a part is picked: the figure on the pick screens draws the picks over it
    monsters.refresh_slots(content, base)
    count = int(content.config.get("monsters", {}).get("mutations_per_evolution", 1))
    cfg = extra_settings(content, person)
    made, general = [], False
    closed = {"open": cfg is not None, "bought": 0, "spent": 0.0, "price": None, "have": round(sim.biomass, 1), "can_buy": False, "reason": "", "stage_cost": stage_cost, "rating": choice["rating"]}
    for index in range(count):
        options = _options(content, sim, general)
        if not options:
            closed["reason"] = "there is nothing left to grow"
            return {"sim": sim, "base": base, "made": made, "options": [], "done": True, "extra": closed}
        if index >= len(picks):
            return {"sim": sim, "base": base, "made": made, "options": options, "done": False, "extra": closed}
        row = next((o for o in options if o["id"] == picks[index]), None)
        if row is None:
            raise ValueError(f"pick {index + 1} is not a part you can grow there")
        ghost.settings["mutation_chooser"] = lambda w, p, opts, mid=row["id"]: mid if mid in opts else None
        monsters._grow_one_mutation(ghost, content, sim, world.cycle, index, allow_general=not general)
        general = general or row["general"]
        made.append(row)
    extras = list(picks[count:])
    if extras and cfg is None:
        raise ValueError(f"an evolution grows {count} parts, not {len(picks)}")
    spent = 0.0
    for k, mid in enumerate(extras):
        price = extra_price(cfg, choice["rating"], k)
        if price is None:
            raise ValueError("there are no extra parts to buy on this path")
        if price > sim.biomass + 1e-9:
            raise ValueError(f"extra part {k + 1} costs {price:g} bio-mass and you have {max(0.0, sim.biomass):.1f} left")
        options = _options(content, sim, general)
        row = next((o for o in options if o["id"] == mid), None)
        if row is None:
            raise ValueError(f"extra part {k + 1} is not a part you can grow there")
        ghost.settings["mutation_chooser"] = lambda w, p, opts, m=mid: m if m in opts else None
        monsters._grow_one_mutation(ghost, content, sim, world.cycle, count + k, allow_general=not general)
        general = general or row["general"]
        sim.biomass -= price
        spent += price
        made.append({**row, "extra": True, "price": price})
    info = {**closed, "bought": len(extras), "spent": round(spent, 1), "have": round(sim.biomass, 1)}
    if cfg is None:
        info["reason"] = "only a player's monster can buy extra parts"
    else:
        nxt = extra_price(cfg, choice["rating"], len(extras))
        left = _options(content, sim, general)
        info["price"] = nxt
        if nxt is None:
            info["reason"] = "there are no extra parts to buy on this path"
        elif not left:
            info["reason"] = "there is nothing left to grow"
        elif nxt > sim.biomass + 1e-9:
            info["reason"] = f"the next part costs {nxt:g} bio-mass and you have {max(0.0, sim.biomass):.1f} left"
        else:
            info["can_buy"] = True
        info["options"] = left if info["can_buy"] else []
    return {"sim": sim, "base": base, "made": made, "options": [], "done": True, "extra": info}


def _try(world, content, person, to: str, picks: list[str]):
    """`_plan_walk`, as the tuple the older callers read: (the copy, the picks made, the options for the next normal pick, whether the normal picks are all made)."""
    w = _plan_walk(world, content, person, to, picks)
    return w["sim"], w["made"], w["options"], w["done"]


def strays(content, person) -> list[dict]:
    """The parts a monster holds under a slot its body no longer has (a branch onto a line with fewer slots): they keep working in a fight, but have no place in the body. [{"part", "slot"}]."""
    have = set(monsters.slots_of(content, person))
    return [{"part": (content.mutations.get(mid) or {}).get("label", mid), "slot": monsters.slot_label(content, slot)}
            for slot, mid in person.mutations.items() if not monsters.is_graft(slot) and slot not in have]


def _slot_words(content, person) -> list[str]:
    return [monsters.slot_label(content, s) for s in monsters.slots_of(content, person)]


def _changes(world, content, before, after, made: list[dict]) -> dict:
    """What an evolution changed, from a monster before it and the same after: the stage, the stats, the skills gained and lost, the parts grown, the slots opened or closed and the parts that moved to another."""
    from .monsters import armour_from_growth
    from .playerview import growth_grades
    old_stage, new_stage = _stage_of(content, before), _stage_of(content, after)
    from .gear import mutation_effects
    fx_before, fx_after = mutation_effects(world, before), mutation_effects(world, after)

    def stat_row(s):
        # "before"/"after"/"delta" are the stage's own stat (what levels and the new stage give); "from_parts" is what the parts the monster holds add to it, after minus before (a part
        # lost to a replacement counts against it); "total" is both together, the change the monster will feel.
        base = round(after.stats.get(s, 0.0) - before.stats.get(s, 0.0), 1)
        held_before, held_after = fx_before.get(f"stat_{s}", 0.0), fx_after.get(f"stat_{s}", 0.0)   # what the parts held add to the stat, before and after
        parts = round(held_after - held_before, 1)
        return {"stat": s, "before": round(before.stats.get(s, 0.0), 1), "after": round(after.stats.get(s, 0.0), 1), "delta": base, "parts_before": round(held_before, 1), "parts_after": round(held_after, 1),
                "from_parts": parts, "total": round(base + parts, 1)}
    stats = [stat_row(s) for s in STATS]
    gained = [sid for sid in after.skills if sid not in before.skills]
    lost = [sid for sid in before.skills if sid not in after.skills]

    def skill(sid):
        spec = content.skills.get(sid, {})
        return {"id": sid, "label": spec.get("label", sid), "kind": spec.get("kind") or "", "description": spec.get("description", "")}
    old_slots, new_slots = _slot_words(content, before), _slot_words(content, after)
    moved = []
    for slot, mid in before.mutations.items():
        now = next((s for s, m in after.mutations.items() if m == mid), None)
        if now is not None and now != slot and not monsters.is_graft(slot):
            moved.append({"part": (content.mutations.get(mid) or {}).get("label", mid), "from": monsters.slot_label(content, slot), "to": monsters.slot_label(content, now)})
    return {"from": {"line": before.monster_line, "line_label": line_label(content, before.monster_line), "stage": before.stage, "stage_label": species_name(content, before), "rating": old_stage.get("rating", "")},
            "to": {"line": after.monster_line, "line_label": line_label(content, after.monster_line), "stage": after.stage, "stage_label": species_name(content, after), "rating": new_stage.get("rating", "")},
            "line_changed": before.monster_line != after.monster_line,
            "stats": stats, "growth_before": growth_grades(content, before), "growth": growth_grades(content, after), "armour": round(armour_from_growth(content, after) - armour_from_growth(content, before), 2),
            "biomass_spent": round(before.biomass - after.biomass, 1),
            "skills_gained": [skill(s) for s in gained], "skills_lost": [skill(s) for s in lost],
            "parts": made, "slots_opened": [s for s in new_slots if s not in old_slots], "slots_closed": [s for s in old_slots if s not in new_slots], "parts_moved": moved,
            "parts_stray": strays(content, after)}


def evolution_plan(world, content, person, to: str, picks: list[str], want_extra: bool = False) -> dict:
    """Where a player's evolution has got to: {"to" (the path), "picks" (made, as they were listed; an extra one has "extra": True and its "price"), "step" (the next pick's number), "of" (how many
    parts it grows), "options" (the full list for the next pick, empty when done), "done", "extra" (the parts bought with spare bio-mass: "open", "bought", "spent", "price" of the next one,
    "have" (bio-mass left after the stage's cost and the extras), "can_buy", "reason" when not, "stage_cost", and with `want_extra` the "options" for the next extra), "changes" (what it would
    change, with the picks made so far)}. Nothing is changed. Raises ValueError for a path or a pick that is not open, or an extra that cannot be paid for."""
    w = _plan_walk(world, content, person, to, list(picks))
    choice = _ready_choice(world, content, person, to)
    count = int(content.config.get("monsters", {}).get("mutations_per_evolution", 1))
    extra = dict(w["extra"])
    if not want_extra:
        extra.pop("options", None)
    return {"to": {k: choice[k] for k in ("to", "line", "stage", "label", "rating", "branch", "description")}, "picks": w["made"], "step": len(w["made"]) + 1, "of": count, "options": w["options"],
            "done": w["done"], "extra": extra, "changes": _changes(world, content, person, w["sim"], w["made"]), "body": body_view(content, w["base"], w["sim"], w["made"])}


def evolution_refusal(world, content, person, to: str, picks: list[str]) -> str:
    """"" if the monster may sleep on this choice now, else why not: a path that is not ready, a pick that is not open, picks left to make, or a bed it cannot lie in."""
    from . import sleeping
    if not is_monster(person) or not getattr(person, "controlled_by", ""):
        return "only a player's monster evolves by choice"
    why = sleeping.can_sleep(world, content, person, "depths", world.cycle + 1)
    if why:
        return why
    try:
        _sim, _made, _options_left, done = _try(world, content, person, to, list(picks))
    except ValueError as error:
        return str(error)
    return "" if done else "choose every part before you evolve"


def _maxes(world, content, person) -> dict:
    from .healing import wounds
    from .mana import max_mana
    return {"hp": round(wounds(world, person)[1], 1), "mp": round(max_mana(content, person, world), 1)}


def evolve_now(world, content, person, to: str, picks: list[str], beat: int) -> dict:
    """The evolution, made: the engine's own steps, on the monster, with its picks as the chooser's answers. Returns the wake-up report (also kept in `person.depths["report"]` until read)."""
    import copy
    before, was = copy.deepcopy(person), _maxes(world, content, person)
    walked = _plan_walk(world, content, person, to, list(picks))   # the picks as they were listed when each was made, and the extras checked against the bio-mass in hand now
    made, done = walked["made"], walked["done"]
    if not done:
        raise ValueError("choose every part before you evolve")
    choice = _ready_choice(world, content, person, to)
    _step_into(content, person, choice, beat)
    queue = list(picks)

    def chooser(_world, _person, options):
        pick = queue.pop(0) if queue else None
        return pick if pick in options else None
    world.settings["mutation_chooser"] = chooser
    try:
        monsters.grow_mutation(world, content, person, beat)
        count = int(content.config.get("monsters", {}).get("mutations_per_evolution", 1))
        general = any(row["general"] for row in made[:count])
        for k, row in enumerate(r for r in made if r.get("extra")):   # the parts bought with spare bio-mass, after the normal ones, each paid for as it is grown
            monsters._grow_one_mutation(world, content, person, beat, count + k, allow_general=not general)
            general = general or row["general"]
            person.biomass -= row["price"]
    finally:
        world.settings.pop("mutation_chooser", None)
    monsters.refresh_slots(content, person)
    from .skills import update_passives
    update_passives(world, content, beat, only=person)
    report = _changes(world, content, before, person, made)
    now = _maxes(world, content, person)
    bought = [{"label": row["label"], "price": row["price"]} for row in made if row.get("extra")]
    report.update({"stage_cost": walked["extra"]["stage_cost"], "extras": bought, "extra_spent": round(sum(b["price"] for b in bought), 1), "biomass_left": round(person.biomass, 1)})
    report.update({"hp": {"before": was["hp"], "after": now["hp"]}, "mp": {"before": was["mp"], "after": now["mp"]}, "name": person.name, "beat": beat,
                   "text": str((content.config.get("depths", {}).get("text") or {}).get("evolved") or "")})
    state = getattr(person, "depths", None)
    if isinstance(state, dict):
        state["report"], state["report_told"] = report, False
    world.events.append(Event(cycle=beat, kind="monster", actor=person.id, text=f"{person.name} becomes {report['to']['stage_label']}."))
    return report
