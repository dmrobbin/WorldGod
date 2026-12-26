"""The character builder: a character grown one level at a time, with level ups, reclasses, gear and fights.

A builder starts at level 1 in a basic class. Each level up shows what changed. A reclass checks the new class's
prerequisites, and the player picks a trainer of that class as the confirmation (gold is unlimited for now). A reclass
drops the character to the reset level and keeps stats by the carry-over rule. A fight generates up to three allies at
the character's level and matches a brood foe party to them.
"""
from __future__ import annotations

import random

from .names import title_case
from .character import advance, initialise, xp_to_reach
from .codex import _effect_text
from .combat import combatant_of_person
from .content import build_world
from .creation import MAX_RECLASSES, _equip
from .gear import stash_items
from .model import NPC
from .progression import change_class, prerequisites_met, retained_share
from .skills import learn, update_passives
from .spells import TIER_RANK, castable, focus_spell, level_needed, pick_spell, usable_by
from .tester import build_match, make_allies

MAX_ALLIES = 3
MAX_LEVEL = 100
STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")
DERIVED = ("max_hp", "attack", "armour", "ward", "crit_chance", "crit_damage", "dodge", "speed")


def trainer_id(cls: str) -> str:
    return f"trainer-{cls}"


HUMAN_CASTES = ("combat", "noble", "laborer")  # every caste a person can be; monsters have none


def valid_classes(content) -> list[str]:
    """The classes a character can be in: every human caste (combat, noble, laborer), not special, basic or advanced or epic."""
    return sorted(c for c, spec in content.classes.items()
                  if spec.get("caste") in HUMAN_CASTES and not spec.get("special") and spec.get("tier", "basic") in
                  ("basic", "advanced", "epic"))


def basic_classes(content) -> list[str]:
    return [c for c in valid_classes(content) if content.classes[c].get("tier", "basic") == "basic"]


def gear_breakdown(world, person, item) -> dict:
    """What a piece of gear is worth, step by step: its material, category, grade, enhancement, proficiency and
    enchantment, what it adds to the basic blow, and what it adds to each skill type it shares."""
    from . import gear
    from .gear import enchant_effects, enchant_lines, label, proficiency, value
    content = world.content
    cfg = content.config["gear"]
    base = cfg["materials"].get(item.material, {}).get(item.kind, 0.0)
    scale = cfg["categories"][item.category]["scale"]
    grade_mod = cfg["quality_modifier"][item.quality]
    enhance_mult = (1 + cfg["enhancement"]["step"]) ** item.enhancement
    prof = proficiency(content, person, item)
    worth = value(world, item)
    steps = [
        {"step": "material", "detail": f"{item.material.replace('_', ' ')} base for a {item.kind}", "value": base},
        {"step": "category", "detail": f"{item.category.replace('_', ' ')} scales it", "multiplier": scale},
        {"step": "grade", "detail": f"grade {item.quality}", "multiplier": round(1 + grade_mod, 3)},
        {"step": "enhancement", "detail": f"+{item.enhancement}", "multiplier": round(enhance_mult, 3)},
        {"step": "value", "detail": "base x category x grade x enhancement", "value": round(worth, 2)},
        *([{"step": "worth in coin", "detail": f"value x {item.material.replace('_', ' ')} tier step", "value": round(gear.worth(world, item), 2)}]
          if gear.tier_step(content.config, item.material) != 1.0 else []),
        {"step": "proficiency", "detail": "proficient" if prof == 1.0 else
         ("unskilled" if prof > 0 else "forbidden to this class"), "multiplier": prof},
        {"step": "effective value", "detail": "value x proficiency", "value": round(worth * prof, 2)},
    ]
    weapon_stats = cfg["weapon_stats"].get(item.category, [])
    types = cfg["ability_types"].get(item.category, [])
    weapon_scale = content.config["combat"]["weapon_scale"]
    basic = {"stat": "/".join(weapon_stats) if weapon_stats else "STR",
             "versatile": len(weapon_stats) > 1,
             "blow_adds": round(weapon_scale * worth * prof, 2) if item.slot == "right_hand" else 0.0}
    skill_types = {t: round(weapon_scale * worth * prof, 2) for t in types}
    magical_types = ("fire", "ice", "lightning", "arcane", "void", "force", "radiant", "necrotic", "psychic")
    enchant = None
    if item.enchantment:
        enchant = {"name": item.enchant_name, "option": item.enchantment, "tier": item.enchant_tier,
                   "lines": enchant_lines(cfg, item.enchantment, item.enchant_tier),
                   "description": cfg["enchantment"]["options"][item.enchantment].get("description", ""),
                   "effects": {k: round(v, 3) for k, v in enchant_effects(world, item).items()}}
    return {"label": label(item), "name": item.name, "slot": item.slot, "kind": item.kind, "category": item.category,
            "material": item.material, "grade": item.quality, "enhancement": item.enhancement,
            "value": round(worth, 2), "effective_value": round(worth * prof, 2), "steps": steps,
            "basic_blow": basic, "skill_types": skill_types, "enchantment": enchant,
            "tags": {"kind": item.kind, "versatile": basic["versatile"],
                     "magical": bool(types) and all(t in magical_types for t in types)}}


def preview_gear(world, person, entry: dict) -> dict | None:
    """The breakdown of a piece of gear as it would be, without putting it into the world. None means an empty slot."""
    from .model import Gear
    from .creation import GRADES
    content = world.content
    category = entry.get("category")
    if category in (None, "", "none"):
        return None
    if category not in content.config["gear"]["categories"]:
        raise ValueError(f"unknown gear category {category}")
    grade = entry.get("grade", "D")
    if grade not in GRADES:
        raise ValueError(f"unknown grade {grade}")
    info = content.config["gear"]["categories"][category]
    item = Gear(id="preview", kind=info["kind"], category=category, slot=entry.get("slot", info["slot"]),
                material=entry.get("material", "iron"), quality=grade, region=person.region, owner=person.id,
                made_cycle=world.cycle)
    item.enhancement = max(0, min(int(entry.get("enhancement", 0)), content.config["gear"]["enhancement"]["max"]))
    item.name = entry.get("name") or ""
    enchant = entry.get("enchantment")
    if enchant and enchant.get("option"):
        item.enchantment = enchant["option"]
        item.enchant_tier = enchant.get("tier", "F")
        item.enchant_name = content.config["gear"]["enchantment"]["options"][enchant["option"]]["label"]
    return gear_breakdown(world, person, item)


class Builder:
    def __init__(self, content, name: str, start_class: str, seed: str = "builder"):
        if start_class not in basic_classes(content):
            raise ValueError("a character starts in a basic combat class")
        self.content = content
        self.seed = seed
        self.world = build_world(content, seed)
        self.person = NPC(id="you", name=name[:40] or "Adventurer", faction="crown", region="capital",
                          archetype=content.classes[start_class].get("archetype", "guard"), protected=False,
                          cls=start_class)
        self.world.npcs[self.person.id] = self.person
        initialise(self.person, content.classes[start_class], self.world, content, 1)
        update_passives(self.world, content, 0)
        self.history = [start_class]
        self.log: list[str] = []
        self._ensure_trainers()

    def _ensure_trainers(self) -> None:
        """A trainer of every valid class, in the capital, so every class can be reached."""
        for cls in valid_classes(self.content):
            tid = trainer_id(cls)
            if tid in self.world.npcs:
                continue
            trainer = NPC(id=tid, name=f"Trainer of {title_case(cls)}", faction="crown", region="capital",
                          archetype="guard", protected=True, cls=cls)
            trainer.tags.append("trainer")
            initialise(trainer, self.content.classes[cls], self.world, self.content, 5)  # trainers are level 5
            self.world.npcs[tid] = trainer

    # --- what the character looks like ---------------------------------------------------------

    def _numbers(self) -> dict:
        ct = combatant_of_person(self.world, self.person, side="party")
        out = {"power": round(self.person.base_power, 1), "mp": round(ct.mp_max, 1)}
        out.update({"max_hp": round(ct.max_hp, 1), "attack": round(ct.attack, 1), "armour": round(ct.armour, 1),
                    "ward": round(ct.ward, 1), "crit_chance": round(ct.crit_chance, 3),
                    "crit_damage": round(ct.crit_damage, 2), "dodge": round(ct.dodge, 3), "speed": round(ct.speed, 1)})
        return out

    def _abilities(self) -> list[dict]:
        """Every ability the character can use right now: what it does, and the numbers behind it."""
        from .combat import ability_power
        from .explain import ability as explain_ability, granting_skill
        ct = combatant_of_person(self.world, self.person, side="party")
        out = []
        for aid in ct.abilities:
            spec = self.content.abilities[aid]
            detail = explain_ability(self.content, ct, spec, aid)
            detail["skill"] = granting_skill(self.content, self.person, aid)
            out.append({
                "id": aid, "label": spec.get("label", aid), "description": spec.get("description", ""),
                "kind": spec.get("kind"), "type": spec.get("type"), "stat": spec.get("stat"),
                "scale": spec.get("scale"), "target": spec.get("target"), "mp": spec.get("mp"),
                "effects": spec.get("effects", []),
                "power": round(ability_power(ct, spec), 2),
                "weapon_bonus": round(ct.weapon_bonus.get(spec.get("type"), 0.0), 2),
                "detail": detail,
            })
        return out

    def _character_detail(self) -> dict:
        """The character's numbers explained: each stat and what it drives, mitigation, and what its gear does on hit."""
        from .explain import character
        ct = combatant_of_person(self.world, self.person, side="party")
        return character(self.content, self.person, ct)

    def grades(self) -> dict:
        """Each stat's class grade, and the growth that grade gives per level."""
        rates = self.content.config["character"]["grade_rate"]
        grades = self.content.classes[self.person.cls].get("grades", {})
        return {s: {"grade": grades.get(s, "F"), "per_level": rates.get(grades.get(s, "F"), 0.0)} for s in STATS}

    def gear_slots(self) -> list[dict]:
        """Every gear slot, with what is in it now and the class's own slot marking."""
        from .gear import worn
        spec = self.content.classes[self.person.cls]
        out = []
        for slot in self.content.config["gear"]["slots"]:
            item = worn(self.world, self.person.id, slot)
            out.append({"slot": slot, "worn_by_class": slot in spec.get("wear", ["right_hand", "torso"]),
                        "item": gear_breakdown(self.world, self.person, item) if item else None})
        return out

    def state(self) -> dict:
        p = self.person
        slots = self.gear_slots()
        return {
            "name": p.name, "class": p.cls, "level": p.level, "max_level": MAX_LEVEL,
            "stats": {s: round(p.stats.get(s, 0.0), 1) for s in STATS},
            "grades": self.grades(),
            "numbers": self._numbers(),
            "abilities": self._abilities(),
            "character": self._character_detail(),
            "skills": sorted(p.skills),
            "skill_details": self._skill_details(),
            "spells": self._spells(),
            "gear_slots": slots,
            "gear": [{"slot": g["slot"], "item": g["item"]} for g in slots if g["item"]],
            "history": list(self.history),
            "reclasses": max(0, len(self.history) - 1),
            "reclass_limit": MAX_RECLASSES,
            "log": list(self.log),
        }

    def _skill_details(self) -> list[dict]:
        """Every skill the person has, with what it is and the level they learned it at (the same for any class)."""
        p = self.person
        out = []
        for sid in sorted(p.skills, key=lambda s: (p.skill_levels.get(s, 0), s)):
            sk = self.content.skills.get(sid, {})
            out.append({"id": sid, "label": sk.get("label", sid), "level": sk.get("level"),
                        "learned_at": p.skill_levels.get(sid), "kind": sk.get("kind"),
                        "description": sk.get("description", ""), "choice": sk.get("choice"),
                        "kept": sk.get("role") == "core",
                        "from_class": sk.get("class"),  # the class that teaches it, which may not be the current one
                        "effects": _effect_text(sk["effect"]) if sk.get("effect") else []})  # what it does in plain words
        return out

    def _spell_detail(self, sid: str) -> dict:
        spell = self.content.spells[sid]
        return {"id": sid, "label": spell["label"], "description": spell.get("description", ""),
                "line": spell["line"], "tier": spell["tier"], "kind": spell["kind"], "type": spell.get("type"),
                "target": spell["target"], "mp": spell["mp"], "level_needed": level_needed(self.content, sid),
                "focus": self.person.focus.get(sid, 0)}

    def _spells(self) -> dict:
        """The spell book and spell focus: what is known, what can still be picked, and the picks waiting to be spent."""
        p = self.person
        cap = self.content.config["spells"]["max_focus"]
        options = [s for s in self.content.spells
                   if s not in p.known_spells and usable_by(self.content, p.cls, s)]
        options.sort(key=lambda s: (TIER_RANK[self.content.spells[s]["tier"]], self.content.spells[s]["label"]))
        return {
            "picks": p.spell_picks, "focus_picks": p.focus_picks, "max_focus": cap,
            "known": [self._spell_detail(s) for s in p.known_spells],
            "castable": castable(self.content, p),
            "options": [self._spell_detail(s) for s in options],
            "focusable": [self._spell_detail(s) for s in p.known_spells if p.focus.get(s, 0) < cap],
        }

    def pick_spell(self, spell_id: str) -> dict:
        """Spend a spell book pick on a spell the class may learn."""
        pick_spell(self.world, self.person, self.content, spell_id)
        self.log.append(f"learned the spell {self.content.spells[spell_id]['label']}")
        return self.state()

    def focus_spell(self, spell_id: str) -> dict:
        """Spend a spell focus pick, making a known spell stronger."""
        focus_spell(self.world, self.person, self.content, spell_id)
        self.log.append(f"focused {self.content.spells[spell_id]['label']} to tier {self.person.focus[spell_id]}")
        return self.state()

    def _snapshot(self) -> dict:
        return {"stats": {s: self.person.stats.get(s, 0.0) for s in STATS}, "numbers": self._numbers(),
                "level": self.person.level, "cls": self.person.cls,
                "skills": set(self.person.skills), "abilities": {a["id"] for a in self._abilities()}}

    def _delta(self, before: dict) -> dict:
        after = self._snapshot()
        return {
            "level_from": before["level"], "level_to": after["level"],
            "class_from": before["cls"], "class_to": after["cls"],
            "stats": {s: {"from": round(before["stats"][s], 1), "to": round(after["stats"][s], 1),
                          "change": round(after["stats"][s] - before["stats"][s], 1)} for s in STATS},
            "numbers": {k: {"from": before["numbers"][k], "to": after["numbers"][k]} for k in DERIVED + ("power", "mp")},
            "new_skills": sorted(after["skills"] - before["skills"]),
            "new_abilities": sorted(after["abilities"] - before["abilities"]),
            "lost_abilities": sorted(before["abilities"] - after["abilities"]),
        }

    # --- level ups ---------------------------------------------------------------------------

    def level_up(self) -> dict:
        p = self.person
        if p.level >= MAX_LEVEL:
            raise ValueError("the character is already at the highest level")
        before = self._snapshot()
        cfg = self.content.config["character"]
        p.xp = max(p.xp, xp_to_reach(p.level + 1, cfg))
        advance(p, self.content, self.world)
        learn(self.world, p, self.content)
        update_passives(self.world, self.content, 0)
        report = self._delta(before)
        self.log.append(f"level {report['level_to']}")
        return report

    # --- reclasses ---------------------------------------------------------------------------

    def reclass_options(self) -> list[dict]:
        """Every valid class, with whether the character may move into it. Classes they cannot reach are shown greyed
        out with the reason."""
        out = []
        for cls in valid_classes(self.content):
            if cls == self.person.cls:
                continue
            reason = prerequisites_met(self.world, self.person, cls)
            trainer = self.world.npcs.get(trainer_id(cls))
            available = reason is None and trainer is not None
            if trainer is None:
                reason = "there is no trainer of this class"
            out.append({"class": cls, "tier": self.content.classes[cls].get("tier", "basic"),
                        "available": available, "reason": None if available else reason,
                        "trainer": trainer_id(cls) if trainer else None})
        return out

    def reclass(self, cls: str, trainer: str) -> dict:
        if len(self.history) - 1 >= MAX_RECLASSES:
            raise ValueError(f"at most {MAX_RECLASSES} class changes are allowed")
        options = {o["class"]: o for o in self.reclass_options()}
        if cls not in options:
            raise ValueError("that class is not a choice")
        if not options[cls]["available"]:
            raise ValueError(options[cls]["reason"] or "that class is not available")
        if trainer != trainer_id(cls) or self.world.npcs.get(trainer) is None:
            raise ValueError("choose the trainer of that class to confirm the change")
        before = self._snapshot()
        number = len(self.history)
        share = retained_share(self.content, number)
        change_class(self.world, self.content, self.person, cls, 0)  # gold is unlimited for now: no cost
        cfg = self.content.config["character"]
        self.person.xp = max(self.person.xp, xp_to_reach(self.person.level, cfg))
        advance(self.person, self.content, self.world)
        learn(self.world, self.person, self.content)
        update_passives(self.world, self.content, 0)
        self.history.append(cls)
        report = self._delta(before)
        report["retained"] = share
        report["change_number"] = number
        self.log.append(f"reclassed to {cls} (keeps {round(share * 100)}% of stats)")
        return report

    # --- gear --------------------------------------------------------------------------------

    def preview(self, entry: dict) -> dict | None:
        """What one piece of gear would be worth on this character, for the screen to show as it's adjusted."""
        return preview_gear(self.world, self.person, entry)

    def set_gear(self, entries: list) -> dict:
        """Save gear for the slots the entries name. Each named slot takes its new item (or is emptied for None);
        every other slot keeps what it has, so a slot can be saved on its own."""
        named = {e.get("slot") for e in entries if e.get("slot")}
        for item in list(self.world.gear.values()):
            if item.owner == self.person.id and item.slot in named:
                del self.world.gear[item.id]
        _equip(self.world, self.content, self.person, entries)
        update_passives(self.world, self.content, 0)
        self.log.append("changed gear")
        return self.state()

    # --- fights ------------------------------------------------------------------------------

    def fight(self, allies: int, seed: str | None = None):
        """Generate the allies (up to three, at this character's level), match brood foes to them, and return the
        match. The character's hit points are full at the start."""
        if not 0 <= allies <= MAX_ALLIES:
            raise ValueError(f"allies must be between 0 and {MAX_ALLIES}")
        rng = random.Random(f"{self.seed}:{seed or self.person.level}:fight")
        self.person.hp = -1.0
        party = [self.person] + make_allies(self.content, self.world, allies, self.person.level, rng)
        return build_match(self.content, self.world, party, self.person.id, f"{self.seed}:fight", rng)
