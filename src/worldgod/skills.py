"""Skills: abilities a person learns by levelling up in their class, once they meet the skill's requirements.

Passive skills act on their own while their conditions hold (wearing the right gear, for example). A passive
with an mp cost reserves that mana while it is switched on. A passive with no cost is free to keep.
Active skills are actions: a person uses one, paying its mp cost each time.
"""
from __future__ import annotations

import random

from .gear import worn, worn_items


def skill(content, sid: str) -> dict:
    return content.skills[sid]


def family_of(content, person) -> str | None:
    return content.classes.get(person.cls, {}).get("family")


def available_to(content, person, sid: str) -> bool:
    """A skill is open to a person by their class, or by the family of their class (core skills)."""
    return _open_to_class(content, person.cls, sid)


def _open_to_class(content, cls: str, sid: str) -> bool:
    spec = skill(content, sid)
    if spec.get("class") == cls:
        return True
    families = content.classes.get(cls, {}).get("families", [])  # every family the class belongs to
    return bool(spec.get("family")) and spec["family"] in families


def _pool_for(content, cls: str) -> list[str]:
    """The skills open to a class, in the same sorted order learn() has always used. Built once per content and class,
    so learning scans only the skills a class can take, not every skill in the game."""
    cache = content.__dict__.setdefault("_skill_pool", {})
    if cls not in cache:
        cache[cls] = [sid for sid in sorted(content.skills) if _open_to_class(content, cls, sid)]
    return cache[cls]


def learnable(content, person, sid: str, world=None) -> bool:
    from .gear import effective_stat
    spec = skill(content, sid)
    if not available_to(content, person, sid) or person.level < spec["level"]:
        return False
    if any(prereq not in person.skills for prereq in spec.get("requires_skills", [])):
        return False  # skill trees: some skills need another skill first
    # stat requirements are "more than": a stat of 15 does not meet a requirement of 15
    return all(effective_stat(world, person, stat) > minimum for stat, minimum in spec.get("requires", {}).items())


def replaced(content, person) -> set[str]:
    """Skills a person has upgraded: the base skill is replaced by its upgrade, so it no longer applies."""
    return {content.skills[sid]["upgrade_of"] for sid in person.skills
            if content.skills[sid].get("upgrade_of")}


def forget_specialties(world, person, content) -> list[str]:
    """A class change keeps core skills and forgets the specialty ones. Returns what was forgotten."""
    forgotten = [sid for sid in person.skills if skill(content, sid).get("role", "specialty") != "core"]
    person.skills = [sid for sid in person.skills if sid not in forgotten]
    return forgotten


def learn(world, person, content) -> list[str]:
    """Learn every skill the person now qualifies for. Returns the new skills.

    A choice slot (see skills.yaml, `choice`) gives one skill of several: the person learns one option, picked
    from those they qualify for, and the rest of the slot is closed to them.
    """
    new = []
    found = True
    while found:  # a skill may need another skill learned in the same pass, so repeat until nothing changes
        found = False
        for sid in _pool_for(content, person.cls):
            if sid in person.skills or content.skills[sid]["level"] > person.level:
                continue  # too high a level for this person: cheaper to skip than to test in full
            if not learnable(content, person, sid, world):
                continue
            slot = content.skills[sid].get("choice")
            if slot:
                if any(content.skills[o].get("choice") == slot for o in person.skills):
                    continue  # the slot is already filled
                options = sorted(o for o, s in content.skills.items()
                                 if s.get("choice") == slot and learnable(content, person, o, world))
                pick = random.Random(f"{world.seed}:choice:{person.id}:{slot}").choice(options)
                if sid != pick:
                    continue
            person.skills.append(sid)
            person.skill_levels[sid] = person.level  # the level it was learned at, shown beside it
            new.append(sid)
            person.spell_picks += content.skills[sid].get("spell_picks", 0)  # the spell book grants picks
            person.focus_picks += content.skills[sid].get("focus_picks", 0)  # and the spell focus
            found = True
    return new


def wearing(world, person, condition: str) -> bool:
    """Whether the person's gear meets a passive's gear condition."""
    if condition == "shield":
        item = worn(world, person.id, "left_hand")
        return item is not None and item.category == "shield"
    if condition == "heavy_armour":
        item = worn(world, person.id, "torso")
        return item is not None and item.category == "heavy_armour"
    if condition == "focus":
        return any(g.kind == "focus" for g in worn_items(world, person.id) if g.slot in ("right_hand", "left_hand"))
    if condition == "light_weapon":  # a dagger or short blade in hand
        item = worn(world, person.id, "right_hand")
        return item is not None and item.category == "light_weapon"
    return True


def _active_now(world, person, sid: str) -> bool:
    spec = skill(world.content, sid)
    return spec["kind"] == "passive" and wearing(world, person, spec.get("gear", "any"))


def update_passives(world, content, n: int) -> list[tuple]:
    """Switch passives on or off as their conditions and the person's free mana allow.

    Returns (person, skill id, switched on?) for each change.
    """
    from .mana import pool, reserved
    changes = []
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        for sid in sorted(person.skills):
            spec = skill(content, sid)
            if spec["kind"] != "passive":
                continue
            on = sid in person.active_skills
            wanted = _active_now(world, person, sid)
            if wanted and not on:
                cost = spec.get("mp", 0)
                if cost <= 0 or pool(world, person) - cost >= 0:
                    person.active_skills.append(sid)
                    changes.append((person, sid, True))
            elif on and not wanted:
                person.active_skills.remove(sid)
                changes.append((person, sid, False))
        # the reserve can never be larger than the pool: if it is, switch the most expensive off
        while person.active_skills and reserved(world, person) > max_pool(world, person):
            sid = max(person.active_skills, key=lambda s: (skill(content, s).get("mp", 0), s))
            person.active_skills.remove(sid)
            changes.append((person, sid, False))
    return changes


def max_pool(world, person) -> float:
    from .mana import max_mana
    return max_mana(world.content, person, world)


def passive_total(world, person, key: str) -> float:
    """The sum of one effect over the person's switched-on passives. An upgraded passive counts only as its upgrade."""
    return world.memo(("passive", person.id, key), lambda: _passive_sum(world, person, key))


def _passive_sum(world, person, key: str) -> float:
    gone = replaced(world.content, person)
    return sum(skill(world.content, sid).get("effect", {}).get(key, 0.0)
               for sid in person.active_skills
               if skill(world.content, sid)["kind"] == "passive" and sid not in gone)


def skill_actions(person, content, world=None) -> list[str]:
    """The actions a person can take because of the active skills they know. An upgraded active gives only its upgrade.
    With the world given, an active whose gear condition is not met (a shield bash with no shield) gives no action."""
    gone = replaced(content, person)
    return [content.skills[sid]["action"] for sid in person.skills
            if content.skills[sid]["kind"] == "active" and content.skills[sid].get("action") and sid not in gone
            and (world is None or wearing(world, person, content.skills[sid].get("gear", "any")))]
