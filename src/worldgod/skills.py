"""Skills: abilities a person learns by levelling up in their class (the right class at the right level; no stat is needed).

Passive skills act on their own while their conditions hold (wearing the right gear, for example). A passive
with an mp cost reserves that mana while it is switched on. A passive with no cost is free to keep.
Active skills are actions: a person uses one, paying its mp cost each time.
"""
from __future__ import annotations

import random

from .gear import family_of as gear_family, weapon_met, weight_of, worn, worn_items
from .model import Event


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
    """A skill is learned by being the right class at the right level. No stat is needed (Daryl, 2026-12-05). A skill that names
    another skill first (requires_skills, a skill tree) waits for it. `world` is kept for callers that pass it."""
    if sid not in content.skills:   # an id the content no longer defines (an old save's pending pick) is not learnable
        return False
    spec = skill(content, sid)
    if not available_to(content, person, sid) or person.level < spec["level"]:
        return False
    if spec.get("sworn") and getattr(person, "sworn", "") != spec["sworn"]:   # a skill of one oath (the Sacred Armsman's: Order's or Chaos's), for whoever swore it (sacred.py)
        return False
    return all(prereq in person.skills for prereq in spec.get("requires_skills", []))  # skill trees: some skills need another skill first


def replaced(content, person) -> set[str]:
    """Skills a person has upgraded: the base skill is replaced by its upgrade, so it no longer applies."""
    return {content.skills[sid]["upgrade_of"] for sid in person.skills
            if content.skills[sid].get("upgrade_of")}


def forget_specialties(world, person, content) -> list[str]:
    """Kept for the callers that still name it. G13: a class change forgets nothing. A skill of another line stays in the book,
    greyed out, and wakes when the person comes back (docs/CLASS_TREES_G14.md section 3). Always returns an empty list."""
    return []


# --- G13: which line a skill belongs to, and whether it works in the person's class now ------------------------------------

def tree_root(content, cls: str) -> str:
    """The line a class belongs to: its basic class (progression.class_root). Cached per content."""
    cache = content.__dict__.setdefault("_tree_root", {})
    if cls not in cache:
        from .progression import class_root
        cache[cls] = class_root(content, cls) if cls in content.classes else cls
    return cache[cls]


def is_core(content, sid: str) -> bool:
    """A core skill works in every line (`role: core`). A monster's skill is not a class skill: it follows the creature's stages, so it is never greyed by a line."""
    spec = content.skills[sid]
    return spec.get("role") == "core" or bool(spec.get("monster"))


def skill_line(content, sid: str) -> str | None:
    """The line (a basic class) a class skill belongs to, or None for a skill that belongs to no line (core, a monster's, or open to a family only)."""
    spec = content.skills[sid]
    if is_core(content, sid) or not spec.get("class"):
        return None
    return tree_root(content, spec["class"])


def in_tree(content, cls: str, sid: str) -> bool:
    """Whether a class is in the line a skill belongs to, so the skill works for its holder now. A core skill works in every class. A class skill works in any
    class that grows from the same basic class (a Fighter's skill still works for a Blademaster). A family skill works in any class of that family."""
    spec = content.skills[sid]
    if is_core(content, sid):
        return True
    owner = spec.get("class")
    if owner and tree_root(content, owner) == tree_root(content, cls):
        return True
    family = spec.get("family")
    if family:
        return family in content.classes.get(cls, {}).get("families", [])
    return not owner   # no class and no family: open to everyone


def off_line_skills(world, person) -> list[str]:
    """The skills a person holds that belong to another line than their class (G13), not counting a skill an upgrade has replaced. They stay in the book and are off."""
    content = world.content
    gone = replaced(content, person)
    return [sid for sid in person.skills if sid in content.skills and sid not in gone and not in_tree(content, person.cls, sid)]


def line_label(content, root: str) -> str:
    from .names import title_case
    return content.classes.get(root, {}).get("label") or title_case(root.replace("_", " "))


def tree_line(content, sid: str) -> str:
    """Why a skill of another line is greyed out: "Needs the Fighter line." (a family skill: "Needs a martial class.")."""
    spec = content.skills[sid]
    line = skill_line(content, sid)
    if line:
        return f"Needs the {line_label(content, line)} line."
    return f"Needs a {str(spec.get('family') or 'matching').replace('_', ' ')} class." if spec.get("family") else ""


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
                if is_controlled(person):  # a player's character is asked, not chosen for: the pick waits for an answer
                    _offer_slot(person, slot, options, content)
                    continue
                pick = random.Random(f"{world.seed}:choice:{person.id}:{slot}").choice(options)
                if sid != pick:
                    continue
            _grant(world, person, content, sid)
            new.append(sid)
            found = True
    if (person.spell_picks or person.focus_picks) and not is_controlled(person):
        from .spells import spend_picks  # a computer-played caster spends its picks as soon as it can cast what it picks
        spend_picks(world, person, content)
    return new


def is_controlled(person) -> bool:
    """True for a person a player controls. Players (the seats in world.players) and CPU people have no such choice."""
    return bool(getattr(person, "controlled_by", ""))


def _grant(world, person, content, sid: str) -> None:
    """Give a person a skill and what it carries. A spell book grants spell picks, and the spell focus grants focus picks.
    A player's character is offered its spell picks as pending picks, rather than being given them."""
    person.skills.append(sid)
    person.skill_levels[sid] = person.level  # the level it was learned at, shown beside it
    spell_picks = content.skills[sid].get("spell_picks", 0)
    if is_controlled(person):
        for _ in range(spell_picks):
            _offer_spell(person, content)
    else:
        person.spell_picks += spell_picks
    person.focus_picks += content.skills[sid].get("focus_picks", 0)


def _offer_slot(person, slot: str, options: list[str], content) -> None:
    """Offer a controlled person the choice of one skill in a slot, once. The answer comes back as a pick on an intent."""
    pid = f"slot:{slot}"
    if any(p["id"] == pid for p in person.pending_picks):
        return
    person.pending_picks.append({
        "id": pid, "kind": "skill", "label": f"Choose a {slot.replace('_', ' ')} skill",
        "options": [{"id": o, "label": content.skills[o]["label"]} for o in options],
    })


def _offer_spell(person, content) -> None:
    """Offer a controlled person one spell from the lists their class may draw on, that they do not know yet."""
    from .spells import level_needed, usable_by
    options = sorted(s for s in content.spells if usable_by(content, person.cls, s)
                     and s not in person.known_spells and person.level >= level_needed(content, s))
    if not options:
        return  # nothing to offer, so the pick is not kept
    count = sum(1 for p in person.pending_picks if p["kind"] == "spell")
    person.pending_picks.append({
        "id": f"spell:{len(person.known_spells)}:{count + 1}", "kind": "spell", "label": "Choose a spell",
        "options": [{"id": s, "label": content.spells[s]["label"]} for s in options],
    })


def apply_picks(world, content, intents, n: int) -> None:
    """Apply the answers to pending picks that came in on this cycle's intents, before the cycle's level-ups. An answer
    names the pending pick and one of its options, as payload choices {"pick": {"id": ..., "choice": ...}}. A bad answer
    is a logged failure, and the pick stays pending. (The play page answers a pick at once, between two beats, through
    cycle.apply_instant, which calls apply_pick; this loop is for a scripted or replayed answer that rides on a beat.)"""
    for intent in intents:
        apply_pick(world, content, intent, n)


def apply_pick(world, content, intent, n: int) -> bool:
    """Apply one pick answer now. True if it was taken; a bad answer is a logged failure and the pick stays pending. A skill
    or spell learnt here may be a passive, so the character's passives are recomputed at once (cycle.refresh_passives)."""
    answer = ((intent.payload or {}).get("choices") or {}).get("pick")
    if not answer:
        return False
    person = world.npcs.get(intent.actor_id)
    if person is None or not is_controlled(person):
        _pick_failed(world, n, intent.actor_id, "no pick is waiting for them")
        return False
    pending = next((p for p in person.pending_picks if p["id"] == answer.get("id")), None)
    if pending is None:
        _pick_failed(world, n, person.id, "that pick is no longer waiting")
        return False
    choice = answer.get("choice")
    if choice not in {o["id"] for o in pending["options"]}:
        _pick_failed(world, n, person.id, "that is not one of the options")
        return False
    if pending["kind"] == "skill":
        if choice in person.skills or not learnable(content, person, choice, world):
            _pick_failed(world, n, person.id, "they do not qualify for it")
            return False
        _grant(world, person, content, choice)
        text = f"{person.name} learns {content.skills[choice]['label']}."
    else:
        person.known_spells.append(choice)
        text = f"{person.name} learns the spell {content.spells[choice]['label']}."
    person.pending_picks.remove(pending)
    world.events.append(Event(cycle=n, kind="pick", text=text, actor=person.id))
    from .cycle import refresh_passives
    refresh_passives(world, content, person, n)
    return True


def _pick_failed(world, n: int, actor_id: str, reason: str) -> None:
    world.events.append(Event(cycle=n, kind="failed", text=f"{actor_id} could not choose: {reason}.", actor=actor_id))


def required_weapons(content, sid: str) -> list[str]:
    """The weapon ids a skill asks of the main hand (`requires_weapon`): its own tag, else, for a physical damage skill, its class's `weapon_default`.
    Healing, buffs, spells and passives inherit nothing. An empty list asks nothing; a skill may say `requires_weapon: []` to opt out of the default."""
    spec = content.skills[sid]
    if "requires_weapon" in spec:
        return list(spec["requires_weapon"] or [])
    if not spec.get("ability"):
        return []
    from .combat import PHYSICAL
    ability = content.abilities.get(spec["ability"])
    if ability and ability.get("kind") == "damage" and not ability.get("spell") and ability.get("type") in PHYSICAL:
        return list(content.classes.get(spec.get("class"), {}).get("weapon_default") or [])
    return []


def usable_now(world, person, sid: str) -> bool:
    """Whether a skill works for the person now: they are in its line (G13), their gear meets its `gear` condition and they hold the weapon it requires."""
    spec = world.content.skills[sid]
    return (in_tree(world.content, person.cls, sid) and wearing(world, person, spec.get("gear", "any"))
            and weapon_met(world, person, required_weapons(world.content, sid)))


def wearing(world, person, condition: str) -> bool:
    """Whether the person's gear meets a passive's gear condition."""
    if condition == "shield":
        item = worn(world, person.id, "left_hand")
        return item is not None and gear_family(world.content, item.category) == "shield"
    if condition == "heavy_armour":
        item = worn(world, person.id, "torso")
        return item is not None and (item.category == "heavy_armour" or weight_of(world.content, item.category) == "heavy")
    if condition == "focus":
        return any(g.kind == "focus" for g in worn_items(world, person.id) if g.slot in ("right_hand", "left_hand"))
    if condition == "light_weapon":  # a dagger or short blade in hand
        item = worn(world, person.id, "right_hand")
        return item is not None and (item.category == "light_weapon" or gear_family(world.content, item.category) == "light_martial")
    if condition == "polearm":   # a polearm or a spear in the right hand (the Pikeman's Long Arm, the Dragoon's Sky Lancer)
        item = worn(world, person.id, "right_hand")
        return item is not None and (item.category == "spear" or gear_family(world.content, item.category) == "polearm")
    if condition == "medium_weapon":   # a medium weapon in the right hand (the Blademaster's)
        item = worn(world, person.id, "right_hand")
        return item is not None and gear_family(world.content, item.category) == "medium_martial"
    if condition == "two_handed":   # a weapon that takes both hands (the Warbreaker's Heavy Hands)
        from .gear import worn_two_hander
        return worn_two_hander(world, person.id) is not None
    if condition == "martial_weapon":   # any martial weapon in the right hand (the Fighter's Weapon Versatility)
        item = worn(world, person.id, "right_hand")
        return item is not None and (item.category == "light_weapon" or gear_family(world.content, item.category) in ("light_martial", "medium_martial", "heavy_martial"))
    if condition == "blade":  # a light or medium weapon in the right hand: the "blade" of the Spellblade and the Runeblade (G14 T13; there is no blade category, the two martial families are the nearest)
        item = worn(world, person.id, "right_hand")
        return item is not None and (item.category == "light_weapon" or gear_family(world.content, item.category) in ("light_martial", "medium_martial"))
    if condition == "relic":   # a blessed weapon in the right hand (gear.yaml relics: the Sacred Armsman's)
        item = worn(world, person.id, "right_hand")
        return item is not None and bool(getattr(item, "relic", ""))
    return True


GEAR_REASONS = {"relic": "Needs a blessed weapon in your right hand.","polearm": "Needs a polearm or a spear in your right hand.", "shield": "Needs a shield in your left hand.", "heavy_armour": "Needs heavy armour on your torso.", "focus": "Needs a focus in hand.", "light_weapon": "Needs a light weapon in your right hand.", "blade": "Needs a light or medium weapon in your right hand.",
               "medium_weapon": "Needs a medium weapon in your right hand.", "two_handed": "Needs a two-handed weapon in your right hand.", "martial_weapon": "Needs a martial weapon in your right hand."}   # a skill greyed in a fight: what the gear it asks for is
GEAR_NEEDS = {"relic": "Needs a blessed weapon.", "polearm": "Needs a polearm or a spear.", "shield": "Needs a shield.", "heavy_armour": "Needs heavy armour.", "focus": "Needs a focus in hand.", "light_weapon": "Needs a light weapon.", "blade": "Needs a light weapon or a medium weapon.",
              "medium_weapon": "Needs a medium weapon.", "two_handed": "Needs a two-handed weapon.", "martial_weapon": "Needs a martial weapon."}


def weapon_line(content, sid: str) -> str:
    """What a skill asks of the gear, in a line ("Needs a medium weapon."), or '' when it asks nothing: its gear condition, else its weapon tag."""
    from .gear import needs_line
    cond = content.skills[sid].get("gear", "any")
    return GEAR_NEEDS.get(cond) or needs_line(content, required_weapons(content, sid))


def unmet_line(world, person, sid: str) -> str:
    """Why a skill does not work for the person now: the line it belongs to ("Needs the Fighter line.") or the gear it asks for ("Needs a shield."), or '' when it works."""
    if not in_tree(world.content, person.cls, sid):
        return tree_line(world.content, sid)
    return "" if usable_now(world, person, sid) else weapon_line(world.content, sid)


def _active_now(world, person, sid: str) -> bool:
    spec = skill(world.content, sid)
    return spec["kind"] == "passive" and usable_now(world, person, sid)


def update_passives(world, content, n: int, only=None) -> list[tuple]:
    """Switch passives on or off as their conditions and the person's free mana allow. With `only` (one person) it works for them alone:
    a player's character has theirs recomputed the moment their gear, skills or class change (cycle.refresh_passives).

    Returns (person, skill id, switched on?) for each change.
    """
    from .mana import pool, reserved
    changes = []
    for person in ([only] if only is not None else sorted(world.npcs.values(), key=lambda p: p.id)):
        if person.away:
            continue  # inside a dungeon: nothing in the world reaches them (instance.py)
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


def passive_sources(world, person, key: str) -> list:
    """Which of the person's switched-on passives give a flat effect, and how much each: [(skill label, amount)], biggest first. `passive_total` is their sum; this is for a card
    that says where a bonus came from."""
    gone = replaced(world.content, person)
    out = []
    for sid in person.active_skills:
        spec = skill(world.content, sid)
        amount = spec.get("effect", {}).get(key, 0.0)
        if amount and spec["kind"] == "passive" and sid not in gone and not _is_scoped(spec):
            out.append((spec["label"], amount))
    return sorted(out, key=lambda row: (-row[1], row[0]))


def _is_scoped(spec: dict) -> bool:
    """A passive that names `applies_to` (blow, skill, spell) or `delivery` (melee, ranged) counts only for a blow of that kind (G14 E1): its effects are not in the
    flat totals but in `scoped_effects`, which the fight reads blow by blow. A passive with `per_stack` (the name of a stack) counts once for each stack held (G14 E3)."""
    return bool(spec.get("applies_to") or spec.get("delivery") or spec.get("per_stack") or spec.get("types") or spec.get("foe_has") or spec.get("self_has") or spec.get("aimed_at_me")
                or spec.get("weapon") or spec.get("area") or spec.get("ally_front") or spec.get("self_hp_below") or spec.get("ally_beside") or spec.get("foe_acted") or spec.get("vs_row") or spec.get("first_skill") or spec.get("foe_hp_below") or spec.get("with_stack") or spec.get("her_foes"))


def _passive_sum(world, person, key: str) -> float:
    from .combat import SCOPABLE
    gone = replaced(world.content, person)
    flat = key not in SCOPABLE   # a scoped passive's scopable keys are read by the blow (scoped_effects), not here
    return sum(skill(world.content, sid).get("effect", {}).get(key, 0.0)
               for sid in person.active_skills
               if skill(world.content, sid)["kind"] == "passive" and sid not in gone and (flat or not _is_scoped(skill(world.content, sid))))


def scoped_effects(world, person) -> list[dict]:
    """The scoped bonuses a person's switched-on passives give, one entry per scopable key: {"key", "amount", "applies_to", "delivery"} (the last two are
    tuples, empty for any). The fight reads them through `combat.stat_mod`. Empty when no passive is scoped, which is every passive of the content today."""
    return world.memo(("scoped", person.id), lambda: _scoped_sum(world, person))


def _scoped_sum(world, person) -> list[dict]:
    from .combat import SCOPABLE
    gone = replaced(world.content, person)
    out = []
    for sid in person.active_skills:
        spec = skill(world.content, sid)
        if spec["kind"] == "passive" and sid not in gone and spec.get("stack_bonus"):   # Untouchable: a bonus for each stack held, scoped on its own (the passive's own effect stays flat)
            bonus = spec["stack_bonus"]
            for key, amount in bonus["effect"].items():
                out.append({"key": key, "amount": amount, "applies_to": tuple(bonus.get("applies_to") or ()), "delivery": (), "stack": spec["stack"]["name"]})
        if spec["kind"] != "passive" or sid in gone or not _is_scoped(spec):
            continue
        if spec.get("weapon") and not weapon_met(world, person, spec["weapon"]):   # Iron Fists: only with bare hands, knuckles or claws (the weapon in the main hand is read when the fighter is built)
            continue
        foe_side = ""
        if spec.get("her_foes"):   # Her Chosen Foe: against the side opposed to the holder's oath (sacred.py); nothing for someone who has sworn none
            oath = getattr(person, "sworn", "")
            if oath not in ("order", "chaos"):
                continue
            foe_side = "chaos" if oath == "order" else "order"
        for key, amount in spec.get("effect", {}).items():
            if key in SCOPABLE and amount:
                out.append({"key": key, "amount": amount, "applies_to": tuple(spec.get("applies_to") or ()), "delivery": tuple(spec.get("delivery") or ()),
                            **({"types": tuple(spec["types"])} if spec.get("types") else {}), **({"foe_has": tuple(spec["foe_has"])} if spec.get("foe_has") else {}),
                            **({"self_has": tuple(spec["self_has"])} if spec.get("self_has") else {}), **({"aimed_at_me": True} if spec.get("aimed_at_me") else {}),
                            **({"area": True} if spec.get("area") else {}), **({"ally_front": True} if spec.get("ally_front") else {}), **({"hp_below": spec["self_hp_below"]} if spec.get("self_hp_below") else {}),
                            **({"ally_beside": True} if spec.get("ally_beside") else {}), **({"foe_acted": True} if spec.get("foe_acted") else {}), **({"vs_row": spec["vs_row"]} if spec.get("vs_row") else {}),
                            **({"first_skill": True} if spec.get("first_skill") else {}), **({"foe_hp_below": spec["foe_hp_below"]} if spec.get("foe_hp_below") else {}),
                            **({"with_stack": spec["with_stack"]} if spec.get("with_stack") else {}), **({"foe_side": foe_side} if foe_side else {}),
                            **({"stack": spec["per_stack"]} if spec.get("per_stack") else {})})
    return out


def stack_rules(world, person) -> dict:
    """The stacks a person's switched-on passives let them build (G14 E3): name -> {"max", "hit", "kill", "heal"}. A passive says `stack: {name, max, hit, kill, heal}`
    (the gain for a landed blow, a kill and a heal; each 0 when left out). Two passives for one name add their gains and the larger `max` holds, so a later passive can
    raise the limit. Empty for everyone today."""
    return world.memo(("stacks", person.id), lambda: _stack_sum(world, person))


def _stack_sum(world, person) -> dict:
    gone = replaced(world.content, person)
    rules: dict = {}
    for sid in person.active_skills:
        spec = skill(world.content, sid)
        if spec["kind"] != "passive" or sid in gone or not spec.get("stack"):
            continue
        rule = spec["stack"]
        got = rules.setdefault(rule["name"], {"max": 0, "hit": 0, "kill": 0, "heal": 0})
        got["max"] = max(got["max"], int(rule.get("max", 0)))
        for event in ("hit", "kill", "heal", "skill", "dodge"):   # (skill: a skill was used, Momentum; dodge: it dodged a blow, Untouchable)
            if event in rule or event in got:
                got[event] = got.get(event, 0) + int(rule.get(event, 0))
        if rule.get("fade_step"):   # a stack that loses this many at the end of each turn with none built (Bloodlust)
            got["fade_step"] = got.get("fade_step", 0) + int(rule["fade_step"])
        if rule.get("fade") or "hold" in rule:   # a stack that goes when the holder's turn passes with none built (Combo); `hold` is the idle turns it survives (Inner Focus)
            got["fade"] = got.get("fade", False) or bool(rule.get("fade"))
            got["hold"] = got.get("hold", 0) + int(rule.get("hold", 0))
        if rule.get("clear"):   # the stack goes back to nothing when the fighter makes a plain blow ("blow") or uses a skill ("skill")
            got["clear"] = rule["clear"]
        for limit in ("applies_to", "types"):   # a stack built only by a blow of one source or damage type (Storm Surge: lightning spells)
            if rule.get(limit):
                got[limit] = tuple(rule[limit])
    return rules


def arcane_effects(world, person) -> dict:
    """The flat passive keys of the element trees (G14 T12: `combat.ELEMENT_KEYS`), summed over the person's switched-on passives: {key: total}, only for the keys they hold. One
    pass, memoised, so a fighter is built with one lookup for all of them."""
    return world.memo(("arcane", person.id), lambda: _arcane_sum(world, person))


def _arcane_sum(world, person) -> dict:
    from .combat import ELEMENT_KEYS
    gone = replaced(world.content, person)
    out: dict = {}
    for sid in person.active_skills:
        spec = skill(world.content, sid)
        if spec["kind"] != "passive" or sid in gone:
            continue
        for key, amount in spec.get("effect", {}).items():
            if key in ELEMENT_KEYS and amount:
                out[key] = out.get(key, 0.0) + amount
    return out


def skill_actions(person, content, world=None) -> list[str]:
    """The actions a person can take because of the active skills they know. An upgraded active gives only its upgrade.
    With the world given, an active whose gear condition is not met (a shield bash with no shield) gives no action."""
    gone = replaced(content, person)
    return [content.skills[sid]["action"] for sid in person.skills
            if content.skills[sid]["kind"] == "active" and content.skills[sid].get("action") and sid not in gone
            and (world is None or usable_now(world, person, sid))]
