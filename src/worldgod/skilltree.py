"""The skill tree, as the skill screen draws it: a family's shared spine, a branch for each class, and what one person has
learned so far.

Built from the content as it is. Clusters are not in the content yet, so a class's own skills are grouped into level
bands of ten (1 to 10, 11 to 20, ...) until the content gets a cluster field. A cluster opens once its first node is
learned.
"""
from __future__ import annotations

from .names import title_case
from .skills import learnable, unmet_line, weapon_line

BAND = 10


def _node(content, sid: str, spec: dict) -> dict:
    return {
        "id": sid,
        "label": spec.get("label", sid),
        "kind": spec.get("kind", "passive"),
        "level": int(spec.get("level", 1)),
        "requires_skills": list(spec.get("requires_skills", [])),
        "choice": spec.get("choice") or None,
        "upgrade_of": spec.get("upgrade_of") or None,
        "family_core": bool(spec.get("family") and not spec.get("class")),
        "mp": int(spec.get("mp", 0) or 0),
        "description": spec.get("description", ""),
        "needs": weapon_line(content, sid),   # what it asks of the gear ("Needs a medium weapon."), or ''
    }


def _sorted(nodes: list[dict]) -> list[dict]:
    return sorted(nodes, key=lambda n: (n["level"], n["id"]))


def spine(content, family: str) -> list[dict]:
    """The family's shared skills: the core skills of that family, in level order."""
    return _sorted([_node(content, sid, s) for sid, s in content.skills.items()
                    if s.get("family") == family and not s.get("class")])


def class_branch(content, cid: str) -> dict:
    """One class's own skills, in clusters of level bands."""
    spec = content.classes[cid]
    own = [_node(content, sid, s) for sid, s in content.skills.items() if s.get("class") == cid]
    bands: dict[int, list[dict]] = {}
    for node in _sorted(own):
        bands.setdefault((node["level"] - 1) // BAND, []).append(node)
    clusters = []
    for band in sorted(bands):
        nodes = bands[band]
        clusters.append({
            "id": f"{cid}-{band + 1}",
            "label": f"Levels {band * BAND + 1} to {(band + 1) * BAND}",
            "nodes": nodes,
        })
    return {
        "class": cid,
        "label": spec.get("label", title_case(cid)),
        "tier": spec.get("tier", "basic"),
        "start": [n["id"] for n in own if n["level"] == min((m["level"] for m in own), default=1)],
        "clusters": clusters,
    }


def family_tree(content, family: str) -> dict:
    classes = [class_branch(content, cid) for cid, c in content.classes.items()
               if c.get("family") == family or family in (c.get("families") or [])]
    return {"family": family, "spine": spine(content, family), "classes": classes}


def progress(person) -> dict:
    return {
        "skills": list(person.skills),
        "learned_at": dict(person.skill_levels),
        "spell_picks": person.spell_picks,
        "focus_picks": person.focus_picks,
        "known_spells": list(person.known_spells),
    }


def _state_of(world, content, person, node: dict, learned: set[str], taken_by: dict[str, str]) -> dict:
    sid = node["id"]
    if sid in learned:
        return {"status": "learned"}
    if node["choice"] and node["choice"] in taken_by:
        return {"status": "closed", "taken": taken_by[node["choice"]]}
    if node["level"] > person.level:
        return {"status": "locked", "reason": f"level {node['level']}"}
    if learnable(content, person, sid, world):
        return {"status": "available"}
    return {"status": "locked", "reason": _why_locked(world, content, person, sid)}


def _why_locked(world, content, person, sid: str) -> str:
    """What the person still lacks for a skill whose level they have reached: any skill that must come first, in words a player can act on.
    (No stat is ever asked for.)"""
    from .skills import skill
    spec = skill(content, sid)
    short = []
    for prereq in spec.get("requires_skills", []):
        if prereq not in person.skills:
            short.append(f"the skill {content.skills.get(prereq, {}).get('label', prereq)} first")
    return "needs " + ", ".join(short) if short else "not open to your class"


def other_lines(world, content, person) -> list[dict]:
    """The skills a person holds that belong to another line than their class (G13): kept in the book, greyed out, each with the line it needs. Grouped by line,
    {"line", "label", "nodes"}, the lines in name order and a line's skills in level order. Empty for someone who has never left a line."""
    from .skills import in_tree, line_label, skill_line, tree_line
    groups: dict[str, list[dict]] = {}
    for sid in person.skills:
        spec = content.skills.get(sid)
        if spec is None or in_tree(content, person.cls, sid):
            continue
        line = skill_line(content, sid) or "family:" + str(spec.get("family") or "")
        groups.setdefault(line, []).append({**_node(content, sid, spec), "status": "learned", "unmet": tree_line(content, sid),
                                           "learned_at": person.skill_levels.get(sid)})
    out = [{"line": line, "label": line_label(content, line) if not line.startswith("family:") else line[7:].replace("_", " ").title() + " skills",
            "nodes": _sorted(nodes)} for line, nodes in groups.items()]
    return sorted(out, key=lambda g: g["label"])


def annotate(world, content, person, branch: dict) -> dict:
    """The branch with each node's state for this person, and the next node marked."""
    learned = set(person.skills)
    taken_by: dict[str, str] = {}  # choice group -> the label of the node they took
    for node in (n for c in branch["clusters"] for n in c["nodes"]):
        if node["choice"] and node["id"] in learned:
            taken_by[node["choice"]] = node["label"]
    next_marked = False
    clusters = []
    for cluster in branch["clusters"]:
        nodes = []
        for node in cluster["nodes"]:
            state = _state_of(world, content, person, node, learned, taken_by)
            if state["status"] == "available" and not next_marked:
                state["next"] = True
                next_marked = True
            unmet = unmet_line(world, person, node["id"]) if node["needs"] and state["status"] == "learned" else ""   # a learned skill the gear in hand cannot use now
            nodes.append({**node, **state, **({"unmet": unmet} if unmet else {})})
        opened = any(n["status"] == "learned" for n in nodes)
        clusters.append({**cluster, "open": opened or any(n["status"] == "available" for n in nodes), "nodes": nodes})
    return {**branch, "clusters": clusters}


def spell_book(world, content, person) -> list[dict]:
    """The spells the person knows, for the Skills window's Spells section: [{"id", "label", "line" (the spell list it belongs to), "line_label", "tier", "level" (the level it is cast at),
    "mp", "description" (the fact line, ending "Costs N mana."), "castable", "reason" (why not, in words: no Spell book skill, or a level not yet reached), "other_line" (not on a list
    this class draws on: kept from another line, and cast all the same)}]. Sorted by line (the lists of the person's class first, in its order, then the rest by name), then level."""
    from .spells import level_needed, uncastable
    why = uncastable(content, person)
    lists = list(content.classes.get(person.cls, {}).get("spell_lines", []))
    out = []
    for spell_id in person.known_spells:
        spec = content.spells.get(spell_id)
        if spec is None:
            continue
        line = spec.get("line", "")
        out.append({"id": spell_id, "label": spec["label"], "line": line, "line_label": title_case(line), "tier": spec.get("tier", "basic"), "level": level_needed(content, spell_id),
                    "mp": spec.get("mp", 0), "description": spec.get("description", ""), "castable": spell_id not in why, "reason": why.get(spell_id, ""), "other_line": line not in lists})
    out.sort(key=lambda s: (lists.index(s["line"]) if s["line"] in lists else len(lists), s["line_label"], s["level"], s["label"]))
    return out
