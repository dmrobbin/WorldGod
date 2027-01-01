"""The monster builder: mirrors the character builder. A monster starts at level 1 as the first stage of a base line, and
is levelled one level at a time. As it levels it learns its stage's skills. When its requirements are met it chooses
its next evolution (the next stage, or a branch onto another line), and on each evolution it chooses the body parts it
grows. At its top stage a flagged line lets it prestige: return to the base form as its next rebirth (elite, scion, ...).

Bio-mass, the wait at a stage and the cost of an evolution are not limits here, just as a character's gold is not in
the character builder: the builder is for testing the system.
"""
from __future__ import annotations

from .names import title_case
from .character import advance, initialise, xp_to_reach
from .combat import combatant_of_person
from .content import build_world
from .model import NPC
from .monsters import (road_met, roads_of, _grow_one_mutation, is_graft, mark_of, part_options, part_slot, slot_label, slots_of, branch, branch_entry, can_rebirth, evolve, line_of,
                       next_stage, refresh_name, rebirth, stage_index, start_line, unmet)
from .codex import _effect_text
from .skills import learn, update_passives
from .tester import build_match, make_allies

MAX_ALLIES = 3
MAX_LEVEL = 100
STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")
BIG = 1e9  # bio-mass the builder is given, so an evolution is never held back by its cost


def _label(text: str) -> str:
    """A display name with each word's first letter capitalised, leaving the rest as written (Queen's, not Queen'S)."""
    return " ".join(w[:1].upper() + w[1:] for w in str(text).replace("_", " ").split())


class MonsterBuilder:
    def __init__(self, content, line: str, seed: str = "monster-builder"):
        if line not in content.monsters:
            raise ValueError("a monster needs a real line")
        self.content = content
        self.seed = seed
        self.world = build_world(content, seed)
        self.monster = NPC(id="monster", name="New monster", faction=content.config["factions"]["roles"]["monsters"],
                           region="marrow", archetype="brood_spawn", protected=False, cls="brood_spawn",
                           order_affinity=5.0)
        initialise(self.monster, content.classes["brood_spawn"], self.world, content, start_level=1)
        self.world.npcs[self.monster.id] = self.monster
        start_line(content, self.monster, line, 0)
        for sid in self.monster.skills:  # the base form's skills are known from the start
            self.monster.skill_levels.setdefault(sid, 1)
        refresh_name(content, self.monster)  # the name follows the line and stage from the start
        self.pending_parts = 0  # body parts still to choose for the evolution just made
        self.general_taken = False  # a general part has been chosen for the evolution just made (at most one)
        self.log: list[str] = [f"made a level 1 {self._line_label()}"]

    # --- helpers --------------------------------------------------------------------------------

    def _m(self) -> NPC:
        return self.monster

    def _line_label(self) -> str:
        return title_case(self.content.monsters[self._m().monster_line].get("label", self._m().monster_line))

    def _top_up(self) -> None:
        """Bio-mass is unlimited for the builder and an evolution does not wait for a stage's age."""
        self._m().biomass = BIG
        self._m().stage_cycle = -10 ** 6

    def _stage_label(self, line_id: str, stage_id: str) -> str:
        stage = self.content.monsters[line_id]["stages"][stage_index(self.content.monsters[line_id], stage_id)]
        return title_case(stage.get("label", stage_id))

    # --- what the screen shows ------------------------------------------------------------------

    def options(self) -> dict:
        return self.line_options(self.content)

    @staticmethod
    def line_options(content) -> dict:
        """The base species a monster can start from, grouped by family. Each species is the first stage of its line,
        shown as a tree: its next stage and every branch it can take, and their evolutions in turn. Reads the content only."""
        lines = []
        families: dict[str, list] = {}
        for line_id, line in sorted(content.monsters.items()):
            first = line["stages"][0]
            species = {"id": line_id, "label": _label(line.get("label", line_id)),
                       "start_stage": _label(first.get("label", first["id"])),
                       "top_stage": title_case(line["stages"][-1].get("label", line["stages"][-1]["id"])),
                       "prestige": bool(line.get("rebirth")),
                       "tree": MonsterBuilder._tree(content, line_id, 0, frozenset(), 0)}
            lines.append(species)
            families.setdefault(line.get("family") or "other", []).append(species)
        grouped = [{"family": fam, "label": title_case(fam), "species": members}
                   for fam, members in sorted(families.items())]
        return {"lines": lines, "families": grouped, "max_level": MAX_LEVEL, "max_allies": MAX_ALLIES}

    @staticmethod
    def _stage_info(content, line_id: str, index: int) -> dict:
        """Everything the species screen shows about one stage: its rating, what it needs, what it grows, what it teaches
        (with what each skill does), and whether it is the top of its line."""
        from .codex import _effect_text
        line = content.monsters[line_id]
        stage = line["stages"][index]
        req = stage.get("requires", {})
        needs = []
        if "level" in req:
            needs.append({"text": f"Level {req['level']}"})
        for stat, minimum in req.get("stats", {}).items():
            needs.append({"text": f"{stat} above {minimum}"})
        for sid in req.get("skills", []):
            needs.append({"text": f"The skill {content.skills[sid]['label'] if sid in content.skills else sid}"})
        roads = roads_of(content, stage)
        if roads:
            needs.append({"text": "Either " + ", or ".join(roads)})
        skills = []
        for sk in stage.get("skills", []):
            spec = content.skills.get(sk["id"], {})
            skills.append({"id": sk["id"], "label": spec.get("label", sk["id"]),
                           "kind": spec.get("kind"), "description": spec.get("description", ""),
                           "effects": _effect_text(spec["effect"]) if spec.get("effect") else []})
        return {"label": _label(stage.get("label", stage["id"])), "line": line_id,
                "line_label": _label(line.get("label", line_id)), "family": line.get("family"),
                "rating": stage.get("rating"), "needs": needs,
                "growth": {k: round(v, 2) for k, v in stage.get("growth", {}).items()},
                "skills": skills, "top": index == len(line["stages"]) - 1,
                "can_prestige": bool(line.get("rebirth")) and index == len(line["stages"]) - 1}

    @staticmethod
    def _tree(content, line_id: str, index: int, path: frozenset, depth: int) -> dict:
        """One stage of the evolution chart and, beneath it, the stages it can evolve into (in turn)."""
        line = content.monsters[line_id]
        stage = line["stages"][index]
        key = (line_id, stage["id"])
        needs = []
        req = stage.get("requires", {})
        if "level" in req:
            needs.append(f"Level {req['level']}")
        for stat, minimum in req.get("stats", {}).items():
            needs.append(f"{stat} {minimum}+")
        for sid in req.get("skills", []):
            needs.append(f"Skill: {content.skills[sid]['label'] if sid in content.skills else sid}")
        roads = roads_of(content, stage)
        if roads:
            needs.append("Either " + ", or ".join(roads))
        node = {"line": line_id, "stage": stage["id"], "label": _label(stage.get("label", stage["id"])),
                "rating": stage.get("rating"), "needs": needs, "top": index == len(line["stages"]) - 1,
                "key": f"{line_id}/{stage['id']}", "info": MonsterBuilder._stage_info(content, line_id, index),
                "children": []}
        if key in path or depth >= 12:
            return node
        path = path | {key}
        branches = stage.get("branches", [])
        leads_to = {tuple(ref.split("/", 1)) for ref in branches}
        if index + 1 < len(line["stages"]) and (line_id, line["stages"][index + 1]["id"]) not in leads_to:
            node["children"].append(MonsterBuilder._tree(content, line_id, index + 1, path, depth + 1))  # a branch already leads there
        for ref in branches:
            branch_line, sid = ref.split("/", 1)
            target = stage_index(content.monsters[branch_line], sid)
            node["children"].append(MonsterBuilder._tree(content, branch_line, target, path, depth + 1))
        return node

    def _next_choices(self) -> list[dict]:
        """The evolutions the monster can choose now: its branches, then the next stage of its own line. Each says
        whether it is ready, and what is still missing if it is not."""
        m = self._m()
        cycle = self.world.cycle
        choices = []
        stage = self.content.monsters[m.monster_line]["stages"][stage_index(self.content.monsters[m.monster_line], m.stage)]
        for ref in stage.get("branches", []):
            line_id, sid = ref.split("/", 1)
            entry = self.content.monsters[line_id]["stages"][stage_index(self.content.monsters[line_id], sid)]
            choices.append(self._choice(ref, entry, line_id, True, cycle))
        nxt = next_stage(self.content, m)
        if nxt is not None and not any(c["to"] == f"{m.monster_line}/{nxt['id']}" for c in choices):
            choices.append(self._choice(nxt["id"], nxt, m.monster_line, False, cycle))
        return choices

    def _choice(self, to: str, entry: dict, line_id: str, branch: bool, cycle: int) -> dict:
        """One evolution, with everything the screen shows: what it needs, what it grows, and what it teaches."""
        m = self._m()
        missing = unmet(self.content, m, entry, cycle)
        req = entry.get("requires", {})
        needs = []
        if "level" in req:
            needs.append({"text": f"Level {req['level']}", "met": m.level >= req["level"]})
        for stat, minimum in req.get("stats", {}).items():
            needs.append({"text": f"{stat} above {minimum}", "met": m.stats.get(stat, 0.0) > minimum})
        for sid in req.get("skills", []):
            label = self.content.skills[sid]["label"] if sid in self.content.skills else sid
            needs.append({"text": f"The skill {label}", "met": sid in m.skills})
        roads = roads_of(self.content, entry)
        if roads:
            needs.append({"text": "Either " + ", or ".join(roads), "met": any(road_met(m, b) for b in entry["requires_any"])})
        grants = []
        for sk in entry.get("skills", []):
            spec = self.content.skills.get(sk["id"], {})
            grants.append({"id": sk["id"], "label": spec.get("label", sk["id"]), "description": spec.get("description", ""),
                           "effects": _effect_text(spec["effect"]) if spec.get("effect") else []})
        return {"to": to, "label": title_case(entry.get("label", to.split("/")[-1])), "line": line_id, "branch": branch,
                "rating": entry.get("rating"), "ready": not missing, "missing": missing, "needs": needs,
                "growth": {k: round(v, 2) for k, v in entry.get("growth", {}).items()}, "grants": grants}

    def _part_choices(self) -> list[dict]:
        """The body parts the monster may grow now (`monsters.part_options`: its pools, up to the tier its stage allows, with a slot for them): a new part for an open slot, an upgrade
        of a part it holds, an exclusive part of its stage. At most one general part to an evolution."""
        m = self._m()
        out = []
        for mid in part_options(self.content, m, allow_general=not self.general_taken):
            spec = self.content.mutations[mid]
            slot = part_slot(self.content, m, mid)
            out.append({"id": mid, "label": spec.get("label", mid), "slot": slot, "slot_label": slot_label(self.content, slot), "pool": spec.get("pool"), "tier": spec.get("tier", 1),
                        "exclusive": bool(spec.get("exclusive")), "grants_slot": spec.get("grants_slot"), "upgrades": spec.get("upgrades"),
                        "text": mark_of(self.content, mid)["text"], "effect": spec.get("effect", {})})
        return out

    def _skills(self) -> list[dict]:
        m = self._m()
        out = []
        for sid in sorted(m.skills, key=lambda s: (m.skill_levels.get(s, 0), s)):
            sk = self.content.skills.get(sid, {})
            out.append({"id": sid, "label": sk.get("label", sid), "learned_at": m.skill_levels.get(sid),
                        "level": sk.get("level"), "kind": sk.get("kind"),
                        "description": sk.get("description", ""),
                        "effects": _effect_text(sk["effect"]) if sk.get("effect") else []})
        return out

    def state(self) -> dict:
        m = self._m()
        ct = combatant_of_person(self.world, m, side="foes")
        cfg = self.content.config["character"]
        into = xp_to_reach(m.level + 1, cfg) if m.level < MAX_LEVEL else None
        prev = xp_to_reach(m.level, cfg)
        line = line_of(self.content, m)
        stage = self.content.monsters[m.monster_line]["stages"][stage_index(line, m.stage)]
        return {
            "name": m.name, "line": m.monster_line, "line_label": self._line_label(),
            "stage": title_case(stage.get("label", stage["id"])), "stage_index": stage_index(line, m.stage),
            "top_stage": len(line["stages"]) - 1, "level": m.level, "max_level": MAX_LEVEL,
            "xp": round(m.xp, 1), "xp_progress": round((m.xp - prev) / (into - prev), 3) if into else 1.0,
            "stats": {s: round(m.stats.get(s, 0.0), 1) for s in STATS},
            "numbers": {"max_hp": round(ct.max_hp, 1), "attack": round(ct.attack, 1), "armour": round(ct.armour, 2),
                        "ward": round(ct.ward, 1), "speed": round(ct.speed, 1)},
            "skills": self._skills(),
            "sheet": self._sheet(ct),
            "parts": [{"slot": s, "slot_label": slot_label(self.content, s), "part": m.mutations.get(s),
                       "label": self.content.mutations[m.mutations[s]].get("label", m.mutations[s]) if m.mutations.get(s) else None,
                       "exclusive": bool(m.mutations.get(s) and self.content.mutations[m.mutations[s]].get("exclusive"))}
                      for s in slots_of(self.content, m)]
                     + [{"slot": s, "slot_label": slot_label(self.content, s), "part": mid, "label": self.content.mutations[mid].get("label", mid), "exclusive": False}
                        for s, mid in m.mutations.items() if is_graft(s)],   # the grafts: parts that opened a slot, kept beside the body (G12 T7b)
            "evolutions": self._next_choices(),
            "pending_parts": self.pending_parts,
            "part_choices": self._part_choices() if self.pending_parts else [],
            "can_prestige": can_rebirth(self.content, m) and self.pending_parts == 0,
            "rebirths": m.rebirths,
            "log": list(self.log[-14:]),
        }

    def _sheet(self, ct) -> dict:
        """The monster sheet: its stats explained, its defence and effects on hit, each ability with its numbers, and what
        its body parts add in total."""
        from .explain import ability as explain_ability, character
        from .gear import mutation_effects
        m = self._m()
        from .explain import granting_skill
        abilities = [explain_ability(self.content, ct, self.content.abilities[aid], aid) for aid in ct.abilities]
        for ab in abilities:
            ab["skill"] = granting_skill(self.content, m, ab["id"])
        body = mutation_effects(self.world, m)
        return {"character": character(self.content, m, ct), "abilities": abilities,
                "body": {k: round(v, 3) for k, v in sorted(body.items())}}

    # --- levelling --------------------------------------------------------------------------------

    def level_up(self) -> dict:
        """Gain one level: experience to the next level, the level's growth, and any skills it unlocks."""
        m = self._m()
        if m.level >= MAX_LEVEL:
            raise ValueError("the monster is already at the highest level")
        before = dict(m.stats)
        old_level, old_skills = m.level, set(m.skills)
        self._top_up()
        m.xp = max(m.xp, xp_to_reach(m.level + 1, self.content.config["character"]))
        advance(m, self.content, self.world)
        learn(self.world, m, self.content)
        update_passives(self.world, self.content, 0)
        self.log.append(f"level {m.level}")
        return {"level_from": old_level, "level_to": m.level,
                "stats": {s: round(m.stats.get(s, 0.0) - before.get(s, 0.0), 2) for s in STATS},
                "new_skills": sorted(set(m.skills) - old_skills)}

    # --- evolutions ---------------------------------------------------------------------------------

    def evolve(self, to: str) -> dict:
        """Evolve to a choice the monster is ready for. Then it chooses the body parts it grows."""
        if self.pending_parts:
            raise ValueError("choose the body parts from this evolution first")
        choice = next((c for c in self._next_choices() if c["to"] == to), None)
        if choice is None:
            raise ValueError("that is not an evolution this monster can take")
        if not choice["ready"]:
            raise ValueError("not ready: " + ", ".join(choice["missing"]))
        m = self._m()
        self._top_up()
        if choice["branch"]:
            line_id, sid = to.split("/", 1)
            entry = self.content.monsters[line_id]["stages"][stage_index(self.content.monsters[line_id], sid)]
            branch(self.content, m, line_id, entry, self.world.cycle)
        else:
            evolve(self.content, m, next_stage(self.content, m), self.world.cycle)
        refresh_name(self.content, m)
        self.pending_parts = self.content.config["monsters"].get("mutations_per_evolution", 1)
        self.general_taken = False
        self.log.append(f"evolved into {choice['label']}")
        return self.state()

    def pick_part(self, part_id: str) -> dict:
        """Choose one body part for the evolution just made. Each evolution grows a set number of parts."""
        if not self.pending_parts:
            raise ValueError("there is no evolution waiting for a body part")
        m = self._m()
        if part_id not in {c["id"] for c in self._part_choices()}:
            raise ValueError("that body part is not open to this monster")
        self.world.settings["mutation_chooser"] = lambda w, p, options: part_id if part_id in options else None
        try:
            picked = _grow_one_mutation(self.world, self.content, m, self.world.cycle, index=len(m.mutations) + self.pending_parts, allow_general=not self.general_taken)
        finally:
            self.world.settings.pop("mutation_chooser", None)
        if picked is None:
            raise ValueError("that body part could not be grown")
        self.pending_parts -= 1
        self.general_taken = self.general_taken or self.content.mutations[picked].get("pool") == "general"
        self.log.append(f"grew {self.content.mutations[picked].get('label', picked)}")
        return self.state()

    def prestige(self) -> dict:
        """Return a monster at its top stage to its base form as its next rebirth (elite, scion, paragon, ...)."""
        m = self._m()
        if self.pending_parts:
            raise ValueError("choose the body parts from this evolution first")
        if not can_rebirth(self.content, m):
            raise ValueError("only a monster at the top stage of a line that allows it can prestige")
        self._top_up()
        rebirth(self.content, m, self.world.cycle)
        refresh_name(self.content, m)
        from .monsters import rebirth_label
        self.log.append(f"prestiged to {rebirth_label(self.content, m.rebirths)}")
        return self.state()

    # --- fights ---------------------------------------------------------------------------------------

    def fight(self, allies: int = 0, seed: str | None = None):
        """The monster fights with up to three humans at its level, against brood foes matched to them."""
        if not 0 <= allies <= MAX_ALLIES:
            raise ValueError(f"allies must be between 0 and {MAX_ALLIES}")
        import random
        m = self._m()
        rng = random.Random(f"{self.seed}:{seed or m.level}:fight")
        party = [m] + make_allies(self.content, self.world, allies, m.level, rng)
        m.hp = -1.0
        return build_match(self.content, self.world, party, m.id, f"{self.seed}:fight", rng)
