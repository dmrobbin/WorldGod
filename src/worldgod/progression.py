"""Class progression: changing class, and what a change takes away and gives.

A person may change class once they meet the new class's prerequisites and can pay its training cost to a
trainer of that class in the same region. Protected people cannot change class.

Prerequisites name classes, not skills: a class may need a person to have reached a level in another class at any
time in their life (see class_history). A person keeps that history for good, even after they change class.

What a change does:
  - the person's level falls to the reset level (progression.reset_level in config). Levels above it are forgotten,
    and with them the stat growth those levels gave. Levels up to it keep their growth.
  - the new class grows the person from the reset level on, so its stat increases arrive at the next level-ups.
  - worn gear is taken off into the person's stash.
  - every skill is kept (G13). A skill of another line (a different basic class) is greyed out: it stays in the book, its passive stops and its action is
    locked with the reason, and all of it wakes if the person comes back to that line. Core skills work in every line.
  - active passives are switched off, and the mana pool is recalculated for the new class.
  - a champion's blessing is kept only if the goddess can still use the new class (see decide_blessing).
"""
from __future__ import annotations

import random

from .model import Event
from .roster import canonical_class


# --- class history ----------------------------------------------------------------

def reached_level(person, cls_name: str) -> int:
    """The highest level this person has reached while in this class, at any time in their life. The class they are in
    now counts with their current level."""
    best = getattr(person, "class_history", {}).get(cls_name, 0)
    if person.cls == cls_name:
        best = max(best, person.level)
    return best


def record_level(person, cls_name: str, level: int) -> None:
    """Note that the person has reached this level in this class. The history is never trimmed."""
    history = person.class_history
    history[cls_name] = max(history.get(cls_name, 0), level)


def class_at(person, level: int) -> str:
    """The class a person was in when they reached this level."""
    current = person.cls
    for cls, first_level in person.class_log:
        if first_level <= level:
            current = cls
    return current


def rebuild_stats(world, person, content) -> None:
    """Replay a person's stat growth from level 1, using the class each level belongs to.

    This is what makes a class change exact: stats are whatever the person's levels, and their classes, produce.
    """
    from .character import START_STAT, STATS, _cfg, grow
    person.stats = {stat: START_STAT for stat in STATS}
    cfg = _cfg(content)
    for level in range(2, person.level + 1):
        rng = random.Random(f"{world.seed}:{person.id}:{level}")
        grow(person, content.classes[class_at(person, level)], rng, cfg)


# --- prerequisites ----------------------------------------------------------------

def royal_heir_class(monarch_cls: str) -> str | None:
    """The class a monarch's named heir takes: a king names a prince, a queen a princess."""
    from .roster import ROYAL_HEIRS
    return next((heir for heir, monarch in ROYAL_HEIRS.items() if monarch == monarch_cls), None)


def proclaimable(world, person) -> bool:
    """A noble of the realm who a king or queen may name heir. Royal classes are never named again."""
    content = world.content
    spec = content.classes.get(person.cls, {})
    return (spec.get("caste") == "noble" and not spec.get("special", False)
            and not getattr(person, "monster_line", "") and person.faction is not None)


def class_label(cls_name: str) -> str:
    """A class's name as the page writes it: "fencing_master" is "Fencing Master"."""
    from .names import title_case
    return title_case(cls_name)


def class_need_text(required: str, level: int, have: int) -> str:
    """What a missing class level reads as, in a refusal and on the "learn a class" screen: "Fighter level 10 (you have 6)"."""
    return f"{class_label(required)} level {level} (you have {have})"


def class_needs(spec: dict) -> tuple[dict, str]:
    """The class levels a class asks for, and how: ({class: level}, "all" | "any"). Three shapes (G14 E14): `prerequisites.classes` (what every class asked for until now:
    one class for an advanced or epic class, two or more for a hybrid; all of them are needed), `prerequisites_all` (all of the listed classes: the Elementalist needs
    all three mages) and `prerequisites_any` (one of them will do: the Archmage needs any element mage at 25). Every reader of "which classes lead to this one" asks here."""
    if spec.get("prerequisites_any"):   # (a value that is not a mapping is the validator's to refuse, not this function's to fail on)
        return (dict(spec["prerequisites_any"]) if isinstance(spec["prerequisites_any"], dict) else {}), "any"
    if spec.get("prerequisites_all"):
        return (dict(spec["prerequisites_all"]) if isinstance(spec["prerequisites_all"], dict) else {}), "all"
    return dict((spec.get("prerequisites") or {}).get("classes") or {}), "all"


def _need_options(person, needs: dict) -> str:
    """The levels an any-of class asks for, as a refusal says them: "Fire Mage level 25 (you have 3), Ice Mage level 25 (you have 0)"."""
    return ", ".join(class_need_text(required, level, reached_level(person, required)) for required, level in needs.items())


def prerequisites_met(world, person, cls_name: str) -> str | None:
    """None if the person may take this class; otherwise the reason they may not. An advanced class asks for a level reached in one basic class and an epic
    class for a level reached in one advanced class (content.validate_content holds each to that); there is no separate character level to reach."""
    content = world.content
    cls_name = canonical_class(cls_name, content)
    if content.classes[cls_name].get("special"):
        if content.classes[cls_name].get("unlocked_by"):   # a class a quest opens (the Sacred Armsman): open to whoever the quest opened it to
            from .sacred import unlocked
            return None if cls_name in unlocked(person) else "opened only by a quest"
        return "a royal class is granted by proclamation, not taught"  # special classes have no prerequisites, only the proclamation
    spec = content.classes[cls_name].get("prerequisites", {})
    from .gear import worn
    for category in spec.get("equipped", []):
        item = worn(world, person.id, "right_hand")
        if item is None or item.category != category:
            return f"needs a {category.replace('_', ' ')} in hand"
    for category, count in spec.get("kills", {}).items():
        if person.kills.get(category, 0) < count:
            return f"needs {count} kill{'s' if count != 1 else ''} with a {category.replace('_', ' ')}"
    needs, mode = class_needs(content.classes[cls_name])
    if mode == "any":   # one of the listed classes, at its level, will do
        if needs and not any(reached_level(person, required) >= level for required, level in needs.items()):
            return "needs one of: " + _need_options(person, needs)
        return None
    for required, level in needs.items():  # an advanced class needs a level reached in another class (a hybrid or an all-of class, in each of them)
        have = reached_level(person, required)
        if have < level:
            return "needs " + class_need_text(required, level, have)
    return None


def prerequisite_gaps(world, person, cls_name: str) -> list:
    """What this person lacks for a class, one row each: {"what": "weapon" | "kills" | "class" | "special", "label", "need"?, "have"?, "class"?}.
    Empty when prerequisites_met would say None. The refusal's `missing` is made of these."""
    content = world.content
    spec = content.classes[cls_name]
    if spec.get("special"):
        if spec.get("unlocked_by"):
            from .sacred import unlocked
            return [] if cls_name in unlocked(person) else [{"what": "special", "label": "Opened only by a quest"}]
        return [{"what": "special", "label": "A royal class is granted by proclamation, not taught"}]
    req = spec.get("prerequisites", {})
    from .gear import worn
    out = []
    for category in req.get("equipped", []):
        item = worn(world, person.id, "right_hand")
        if item is None or item.category != category:
            out.append({"what": "weapon", "label": f"You need a {category.replace('_', ' ')} in hand"})
    for category, count in req.get("kills", {}).items():
        have = person.kills.get(category, 0)
        if have < count:
            out.append({"what": "kills", "need": count, "have": have, "label": f"{count} kill{'s' if count != 1 else ''} with a {category.replace('_', ' ')} needed; you have {have}"})
    needs, mode = class_needs(spec)
    if mode == "any":
        if needs and not any(reached_level(person, required) >= level for required, level in needs.items()):
            out.append({"what": "class_any", "options": [{"class": required, "need": level, "have": reached_level(person, required)} for required, level in needs.items()],
                        "label": "Needs one of: " + _need_options(person, needs)})
        return out
    for required, level in needs.items():
        have = reached_level(person, required)
        if have < level:
            out.append({"what": "class", "class": required, "need": level, "have": have, "label": "Needs " + class_need_text(required, level, have)})
    return out


def blessing_after(world, person, new_cls: str) -> str:
    """What a change of class would do to a blessing, without doing it: "" (none), "kept" or "abandoned" (decide_blessing's rule, read only)."""
    champion = next((c for c in world.champions if c.npc_id == person.id), None)
    if champion is None:
        return ""
    goddess = world.goddesses[champion.goddess_id]
    side = world.content.classes[new_cls].get("side", "neutral")
    return "kept" if side in (goddess.alignment, "neutral") or goddess.alignment == "discord" else "abandoned"


def class_children(content, cls_name: str) -> list[str]:
    """The classes that name this one as their prerequisite class: the advanced classes a basic class unlocks, the epic classes an advanced one unlocks. Royal
    (special) classes are granted by proclamation and are no one's branch. Ordered by the level they ask for, then by name."""
    kids = [cid for cid, spec in content.classes.items() if not spec.get("special") and cls_name in class_needs(spec)[0]]
    return sorted(kids, key=lambda cid: (class_needs(content.classes[cid])[0][cls_name], class_label(cid)))


def class_root(content, cls_name: str) -> str:
    """The basic class a class grows from: itself if it is basic, else the one it needs, and so on up (a class with no prerequisite class is its own root)."""
    seen = set()
    cls_name = canonical_class(cls_name, content)
    while cls_name not in seen:
        seen.add(cls_name)
        parents = list(class_needs(content.classes[cls_name])[0])
        if not parents:
            break
        cls_name = parents[0]
    return cls_name


def class_tree(content, cls_name: str, person=None, world=None) -> dict:
    """The tree a class grows in, for the class screens: its basic class, the advanced classes that basic class unlocks, and the epic classes each of those unlocks.
    {"root": node, "target": cls_name, "advanced": n (how many advanced classes the root unlocks), "nodes": n (all of them)}. A node is {"id", "label", "tier",
    "description", "needs": [{"class", "level", "text": "Fighter 8"}] (the class level it asks for), "requires": [what else it asks, in words, and the class
    level as the codex writes it], "children": [node]}. Given a person (and their world) each node also says "current" (the class they are in now), "qualifies"
    (they may take it now: prerequisites_met says so) and "gaps" (what they lack, as prerequisite_gaps words it). Nothing here is a second copy of a gate: the
    needs are the content's prerequisites, and who qualifies is prerequisites_met itself. Every class is shown to everyone (the codex and the class screens hide
    none, and the skill trees of other classes are visible by decision G6-7), so nothing is "???"."""
    from .codex import _prereq_text

    from .playerview import class_growth
    cls_name = canonical_class(cls_name, content)

    def node(cid: str, seen: frozenset) -> dict:
        spec = content.classes[cid]
        pre = spec.get("prerequisites") or {}
        needs, mode = class_needs(spec)
        out = {"id": cid, "label": class_label(cid), "tier": spec.get("tier", "basic"), "description": spec.get("description", ""),
               "needs": [{"class": c, "level": lv, "text": f"{class_label(c)} {lv}"} for c, lv in needs.items()], "needs_mode": mode,
               "requires": _prereq_text(content, pre, spec) if (pre or needs) else [], "growth": class_growth(content, cid)}
        if person is not None and world is not None:
            gaps = prerequisite_gaps(world, person, cid)
            out.update(current=(person.cls == cid), qualifies=(person.cls != cid and not gaps), gaps=[g["label"] for g in gaps])
        out["children"] = [node(kid, seen | {cid}) for kid in class_children(content, cid) if kid not in seen]
        return out

    root = node(class_root(content, cls_name), frozenset())

    def count(n: dict) -> int:
        return 1 + sum(count(c) for c in n["children"])
    return {"root": root, "target": cls_name, "advanced": len(root["children"]), "nodes": count(root)}


def preview(world, content, person, cls_name: str) -> dict:
    """What taking a class would do, in words and small numbers, before anything is changed (the player's own numbers are theirs to see):
    {"cls", "label", "description", "level_now", "level_after", "stats_kept" (percent), "gear_stowed" (count), "trained_in" (words), "gear_line" (what the empty hands mean, or ''), "blessing", "archetype"
    (the work they would be given), "changes" (classes changed so far)}. Reads only."""
    from .gear import trained_lines, worn_items
    from .playerview import class_growth, growth_grades
    cls_name = canonical_class(cls_name, content)
    spec = content.classes[cls_name]
    reclass = getattr(person, "reclasses", 0) + 1
    return {"cls": cls_name, "label": class_label(cls_name), "description": spec.get("description", ""),
            "level_now": person.level, "level_after": min(person.level, content.config["progression"]["reset_level"]),
            "stats_kept": round(retained_share(content, reclass) * 100), "gear_stowed": len(worn_items(world, person.id)),
            "blessing": blessing_after(world, person, cls_name), "archetype": spec.get("archetype", person.archetype),
            "changes": getattr(person, "reclasses", 0), "tree": class_tree(content, cls_name, person, world), "skills": skill_changes(content, person, cls_name),
            "growth": class_growth(content, cls_name), "growth_now": growth_grades(content, person),   # how fast each stat would grow, against how it grows now
            "trained_in": trained_lines(content, spec), "gear_line": _hands_line(content, spec, len(worn_items(world, person.id))),
            **verbs_changed(content, person, spec.get("archetype", person.archetype))}


def skill_changes(content, person, cls_name: str) -> dict:
    """What taking a class does to the skills a person holds (G13): {"line_now", "line_new" (the lines' names), "same_line", "greyed" [skill labels that stop working],
    "woken" [skill labels the new line gives back]}. A class in the same line (a Fighter becoming a Blademaster) changes nothing. Reads only."""
    from .skills import in_tree, line_label, tree_root
    now, new = tree_root(content, person.cls), tree_root(content, cls_name)

    def labels(ids):
        return [content.skills[s].get("label", s) for s in ids]
    held = [s for s in person.skills if s in content.skills]
    greyed = [s for s in held if in_tree(content, person.cls, s) and not in_tree(content, cls_name, s)]
    woken = [s for s in held if not in_tree(content, person.cls, s) and in_tree(content, cls_name, s)]
    return {"line_now": line_label(content, now), "line_new": line_label(content, new), "same_line": now == new,
            "greyed": labels(greyed), "woken": labels(woken)}


def _hands_line(content, spec: dict, stowed: int) -> str:
    """What a change of class does to the hands, for the class card: the worn pieces are put away, so the main hand is empty and a weapon skill has nothing
    to use until a weapon of the new class's kind is put on ('' when nothing is worn, or the class lists no weapons)."""
    if not stowed or not spec.get("weapons"):
        return ""
    first = spec["weapons"][0]
    families = (getattr(content, "gear", None) or {}).get("families") or {}
    name = (families[first].get("label") or first).lower() if first in families else first.replace("_", " ")
    return f"Your hands will be empty. This class is trained in {name}: put one on before you fight, or its weapon skills will not work."


def verbs_changed(content, person, new_archetype: str) -> dict:
    """The work a player would gain and lose by taking an archetype, as the words on the buttons: {"verbs_gained": [{"action", "label"}], "verbs_lost": [...]}.
    Only what an adventurer is shown (not the realm's levers, crime, research: config menu.adventure_hides), in the order the archetype lists them."""
    from . import costs
    hidden = set((content.config.get("menu") or {}).get("adventure_hides") or [])
    now = set(content.archetypes[person.archetype]["actions"]) if person.archetype in content.archetypes else set()
    after = list(content.archetypes[new_archetype]["actions"]) if new_archetype in content.archetypes else []

    def shown(ids):
        return [{"action": a, "label": costs.plain_verb(content, a)} for a in ids if a in content.actions and costs.group_of(content, a) not in hidden]
    return {"verbs_gained": shown([a for a in after if a not in now]), "verbs_lost": shown([a for a in content.archetypes[person.archetype]["actions"] if a not in after]) if person.archetype in content.archetypes else []}


def training_cost(content, cls_name: str) -> float:
    """What taking up a class costs at the guild desk: its own `training_cost`, else the default; a noble basic class (caste noble, no prerequisites: open
    to anyone who can pay) is a flat `progression.noble_basic_cost` whoever asks."""
    spec = content.classes[cls_name]
    cfg = content.config["progression"]
    if spec.get("caste") == "noble" and spec.get("tier", "basic") == "basic" and not spec.get("prerequisites") and "noble_basic_cost" in cfg:
        return cfg["noble_basic_cost"]
    return spec.get("training_cost", cfg["default_cost"])


# --- the change -------------------------------------------------------------------

def decide_blessing(world, person, new_cls: str) -> str:
    """The goddess decides whether a champion keeps their blessing. Returns "kept", "abandoned" or ""."""
    champion = next((c for c in world.champions if c.npc_id == person.id), None)
    if champion is None:
        return ""
    goddess = world.goddesses[champion.goddess_id]
    side = world.content.classes[new_cls].get("side", "neutral")
    if side in (goddess.alignment, "neutral") or goddess.alignment == "discord":
        return "kept"
    world.champions.remove(champion)
    goddess.power += champion.cost * world.content.config["goddesses"]["death_refund"]
    return "abandoned"


def retained_share(content, reclass_number: int) -> float:
    """The share of their stats a person keeps on a change of class. It depends on how many changes they have
    made: the first keeps all of it, the second most of it, and every later one a half (the last entry of the list
    applies to all the rest)."""
    shares = content.config["progression"]["retained_stats"]
    if not isinstance(shares, list):
        return float(shares)
    return float(shares[min(reclass_number, len(shares)) - 1])


def spells_kept(level: int, known: int) -> int:
    """How many spells a person keeps on a class change: their level as a share of what they know (level 100 keeps
    all of them, level 50 keeps half)."""
    return min(known, int(known * min(level, 100) / 100))


def keep_spells(world, person, content, spells: list[str], pre_level: int) -> list[str]:
    """Keep the share of spells the level allows, out of every spell known. Spells carry across lines: a warlock
    keeps an arcanist's spell, but cannot learn new ones from the arcanist's list. The rest are forgotten. A player picks
    them through world.settings["spell_chooser"], called as chooser(world, person, spells, count) and returning the ids
    kept; a computer keeps a random set."""
    from .spells import keep
    count = spells_kept(pre_level, len(spells))
    if not spells or count <= 0:
        kept = []
    else:
        chooser = world.settings.get("spell_chooser")
        if chooser is not None:
            kept = list(chooser(world, person, spells, count))[:count]
        else:
            kept = random.Random(f"{world.seed}:{person.id}:keep").sample(spells, count)
    keep(person, content, kept)
    return kept


def change_class(world, content, person, new_cls: str, n: int) -> None:
    """Move a person into a new class, applying everything above. Assumes the change has been checked."""
    from .character import _cfg, derive_power, xp_to_reach
    from .gear import stow_all
    from .mana import max_mana
    from .skills import learn
    new_cls = canonical_class(new_cls, content)
    old_cls = person.cls
    from .commitments import interrupt
    interrupt(person, "class")  # the options they chose from are not the ones they now have
    pre_level = person.level  # spells kept on a change depend on the level reached before it
    spells = list(person.known_spells)  # the spells a person knows are kept by level on a change, as the share below says
    person.reclasses = getattr(person, "reclasses", 0) + 1  # the more classes, the harder to kill
    blessing = decide_blessing(world, person, new_cls)
    record_level(person, old_cls, person.level)  # the peak reached in the old class stays on record
    person.level = min(person.level, content.config["progression"]["reset_level"])
    person.class_log = [(c, first) for c, first in person.class_log if first <= person.level]
    person.class_log.append((new_cls, person.level + 1))
    person.cls = new_cls
    person.class_since = n  # the beat they took it up: a computer-played person settles before another change (class_choice.py)
    record_level(person, new_cls, person.level)
    person.archetype = content.classes[new_cls].get("archetype", person.archetype)  # and its work
    before = dict(person.stats)
    rebuild_stats(world, person, content)
    keep = retained_share(content, person.reclasses)
    for stat in person.stats:  # a share of what they were is kept, so reclassing is never a total loss
        person.stats[stat] += keep * before.get(stat, 0.0)
    from .legacy import own_families
    for family in own_families(content.classes[new_cls]):  # every reclass is a level of legacy in each family the class names itself (a class of two families adds to both)
        person.legacy[family] = person.legacy.get(family, 0) + 1
    cfg = _cfg(content)
    person.xp = xp_to_reach(person.level, cfg)
    derive_power(person, cfg)
    person.power = person.base_power
    stow_all(world, person)
    person.active_skills = []   # the passives are recomputed below: a skill of the old line stays in the book but its passive stops (G13)
    keep_spells(world, person, content, spells, pre_level)
    learn(world, person, content)
    person.mp = min(person.mp, max_mana(content, person, world))
    world.events.append(Event(cycle=n, kind="class", actor=person.id,
                              text=f"{person.name} becomes a {new_cls} (was {old_cls}), "
                                   f"and is now level {person.level}."))
    if blessing == "abandoned":
        world.events.append(Event(cycle=n, kind="goddess", actor=person.id,
                                  text=f"The goddess abandons {person.name}, who no longer serves her cause."))
    if getattr(person, "controlled_by", ""):  # a player's passives follow their new class at once (the change took them off with the old gear)
        from .cycle import refresh_passives
        refresh_passives(world, content, person, n)
