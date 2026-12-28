"""The format 13 migration (docs/CLASS_TREES_G14.md, section 7): an old world takes the G14 class, skill, spell, ability and action tables.

A save carries its own content, so an old world keeps working on the content it was written with; this moves it forward when it is loaded with the
current content. What it does, in order:

1. Each person's class, class history and class log go through the class map (conjurer to arcanist, swordsman to fighter, skirmisher and duelist to
   rogue; two old classes that became one keep the higher level), their skills are renamed where an id was renamed and dropped where it no longer
   exists, and a spell that no longer exists is forgotten and refunded as a pick (its focus as focus picks), so nothing is lost.
2. The carried content takes the current classes, skills, abilities, spells, actions and monster lines, and the few config keys the new engine reads.
3. Every other string that names an old class id (the config's training and retiree lists, the adventurer mix, the starting world) is rewritten.
4. Each living person learns the skills their class and level now qualify for.

A world given no current content is left on its own consistent old content and marked `g14_pending`; a later load that has the content runs it.
"""
from __future__ import annotations

import copy

from .roster import CLASS_ALIASES, SKILL_ALIASES, alias_person

TABLES = ("classes", "skills", "abilities", "spells", "actions", "monsters")   # the carried tables the new trees rewrote
MONSTER_SKILL_RENAMES = {"called_shot": "armed_called_shot"}   # a skill id a monster line owned that a class skill now uses (the armed ape's Called Shot)
LIST_UNIONS = (("gear", "enchantment", "enchanters"), ("gear", "enhancement", "crafters"))   # lists the new classes were added to


def adopt(world, content) -> None:
    """Move `world` to the G14 tables of `content`, in place. Without a whole content the world is only marked as waiting."""
    if content is None or not all(isinstance(getattr(content, name, None), dict) for name in ("classes", "skills", "abilities", "spells", "actions", "config")):
        world.g14_pending = True   # nothing (or no whole content, as a stub from a tool) to take the trees from
        return
    from .saves import _fill_missing, rewrite_strings
    from .skills import learn, update_passives
    mine = world.content
    people = list(world.npcs.values()) + list(world.dead.values()) + list(world.scattered.values())
    for person in people:
        _person(world, person, mine, content)
    for name in TABLES:
        if hasattr(content, name):
            setattr(mine, name, copy.deepcopy(getattr(content, name)))
    for key in [k for k in vars(mine) if k.startswith("_")]:   # what was worked out from the old tables (the skill pools, the tree roots) is worked out again
        del vars(mine)[key]
    rewrite_strings(world, lambda text: CLASS_ALIASES.get(text, text))   # the other places an old class id is named (config lists, the adventurer mix, the start world)
    _fill_missing(mine.config, content.config)
    for path in LIST_UNIONS:
        have, want = _walk(mine.config, path), _walk(content.config, path)
        if isinstance(have, list) and isinstance(want, list):
            have.extend(x for x in want if x not in have)
    _home_rules(mine, content)
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        learn(world, person, mine)
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        if getattr(person, "controlled_by", ""):
            update_passives(world, mine, world.cycle, only=person)
    world.g14_pending = False
    world.g14_migrated = True


def _home_rules(mine, content) -> None:
    """The home rules that name a family (the faith priests of rank keep their manor and townhouse, T21): the carried places take the ones they lack, each before
    the first of its caste's rules that names no family, so a rebuild of an old world's places gives the same homes as a fresh build."""
    want = ((getattr(content, "places", None) or {}).get("homes") or {}).get("by_class") or []
    have = ((getattr(mine, "places", None) or {}).get("homes") or {}).get("by_class")
    if not isinstance(have, list) or not have:
        return
    for rule in want:
        if "family" not in rule or rule in have:
            continue
        at = next((i for i, r in enumerate(have) if r.get("caste") == rule.get("caste") and "family" not in r), len(have) - 1)
        have.insert(at, copy.deepcopy(rule))


def _walk(tree, path):
    for key in path:
        if not isinstance(tree, dict) or key not in tree:
            return None
        tree = tree[key]
    return tree


def _person(world, person, old, content) -> None:
    """One person's classes, skills, spells and pending picks, moved to the current ids."""
    for old_id, new_id in MONSTER_SKILL_RENAMES.items():
        if old_id in person.skills and (old.skills.get(old_id) or {}).get("class") is None and new_id in content.skills:
            person.skills = [new_id if s == old_id else s for s in person.skills]
            person.active_skills = [new_id if s == old_id else s for s in person.active_skills]
            if old_id in person.skill_levels:
                person.skill_levels[new_id] = person.skill_levels.pop(old_id)
    alias_person(person, content)
    log: list = []
    for cls, first in person.class_log:   # two stretches in what is now one class are one stretch
        if not log or log[-1][0] != cls:
            log.append((cls, first))
    person.class_log = log
    _spells(person, content)
    _pending(person, content)


def _spells(person, content) -> None:
    gone = [s for s in dict.fromkeys(person.known_spells) if s not in content.spells]
    person.known_spells = [s for s in dict.fromkeys(person.known_spells) if s in content.spells]
    focus = sum(n for s, n in person.focus.items() if s in gone)
    person.focus = {s: n for s, n in person.focus.items() if s in person.known_spells}
    person.focus_picks += focus
    if not gone:
        return
    if getattr(person, "controlled_by", ""):   # a player's pick is offered, as a level-up offers it
        for _ in gone:
            _offer(person, content)
    else:
        person.spell_picks += len(gone)


def _offer(person, content) -> None:
    """Offer a player one more spell pick, under an id no waiting pick has."""
    from .skills import _offer_spell
    before = len(person.pending_picks)
    _offer_spell(person, content)
    if len(person.pending_picks) > before:
        new = person.pending_picks[-1]
        taken = {p["id"] for p in person.pending_picks[:-1]}
        while new["id"] in taken:
            new["id"] += "r"


def _pending(person, content) -> None:
    """A pick that waits for an answer keeps only the options that still exist; one left with none is dropped (a spell pick is offered again from the
    lists the class draws on, a skill slot when the person next learns)."""
    kept = []
    refund = 0
    for pick in person.pending_picks:
        table = content.spells if pick.get("kind") == "spell" else content.skills
        options = [o for o in pick.get("options", []) if o["id"] in table]
        if options:
            pick["options"] = options
            kept.append(pick)
        elif pick.get("kind") == "spell":
            refund += 1
    person.pending_picks = kept
    if refund and getattr(person, "controlled_by", ""):
        for _ in range(refund):
            _offer(person, content)
