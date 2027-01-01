"""Loads the YAML content, checks it for broken references, and builds a fresh world."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .model import Faction, God, Goddess, NPC, Player, Region, Temple, World
from .rules import SIMPLE_EFFECTS
from .roster import DEFAULT_CLASS

DRIVES = {"order", "wealth", "power", "knowledge", "territory", "security"}
TARGET_KINDS = {"npc_in_region", "adjacent_enemy_region", "human_in_region", "hostile_in_region", "rival_temple",
                "commoner_in_region", "class_to_take", "adjacent_region", "noble_in_region", "gear_in_region", "smith_in_region", "gear_in_custody", "own_gear", "enchanter_in_region", "healer_in_region", "ready_gear", "stowed_gear", "worn_gear", "employer_here", "talker_here", "readable_in_pack", "sellable_in_pack", "companion_here", "follower_here", "hunt_band"}
TAGS = {"order", "chaos", "raid", "recruit", "defense", "rule", "wealth", "economy", "knowledge", "hide", "crime",
        "hunt", "preserve", "faith"}
REQUIREMENT_KEYS = {"wealth_min", "stock", "faction_power_min", "target_wealth_min",
                    "knowledge_min", "region_stability_min", "faction_need", "region", "equipped", "food_min",
                    "room", "smith_level_min", "ground_gear", "ground_gear_below", "gear_to_take_up",
                    "skill", "mp", "terrain", "realm_below", "realm_above", "settlement_purse", "payroll_cover"}
SETTLEMENT_KINDS = ("city", "town", "village")


@dataclass
class Content:
    config: dict
    actions: dict
    archetypes: dict
    world: dict
    classes: dict
    skills: dict
    dungeons: dict
    abilities: dict
    monsters: dict = field(default_factory=dict)  # monster lines, by id (see monsters.py)
    mutations: dict = field(default_factory=dict)  # body-part mutations, by id (see monsters.grow_mutation)
    wild: dict = field(default_factory=dict)       # wild monsters that roam outside settlements, by id (see wild.py)
    spells: dict = field(default_factory=dict)     # spells for the arcane lines, by id (spell book and spell focus pick them)
    places: dict | None = None                     # places.yaml: place kinds, homes, features and names (docs/LOCATION_MODEL.md); None if the file is absent
    gear: dict | None = None                       # gear.yaml: the item families, the armour weights and the legacy map (docs/EQUIPMENT_G11.md); None if the file is absent
    quests: dict | None = None                     # quests.yaml: the jobs the guild board posts for players (quests.py); None if the file is absent
    system_quests: dict | None = None              # quests.yaml `system:`: the quests the System gives straight to a player's character (quests.py, T38); None or empty when there are none
    help: dict | None = None                       # help.yaml: the Help window's glossary, keys and guides, and a line for each group of actions (help.py); None if absent


def _known_effect(key: str) -> bool:
    return key in SIMPLE_EFFECTS or key in ("build_temple", "temple_damage", "recruit_commoner",
                                             "region_consume", "region_produce", "gather", "hatch", "lay_low",
                                             "forge", "brew", "equip", "sell_gear", "spend_mp", "change_class", "improve",
                                             "earn", "levy", "loot", "trade_buy", "trade_sell", "travel", "ability_hit", "treasury_pay", "proclaim_heir", "enhance", "enchant", "trade", "recruit", "buy_essence", "buy_gear", "commission_gear", "finish_commission", "hand_over_gear", "quest", "system_quest", "collect_gear", "masterwork", "work", "hear_rumours", "buy_potion", "ask_about", "buy_lore", "read_lore", "equip_piece", "stow_piece", "lesson", "treat_wounds", "drink_potion", "rest", "rest_open", "sell_goods", "pray", "sacred_rite", "ask_along", "part_ways", "make_window", "sign_on", "guild_rest", "buy_camp_kit", "hunt") \
        or key.startswith(("target_stock_", "stock_"))


def validate_content(c: Content) -> list[str]:
    """Return a list of human-readable problems. Empty means the content is consistent."""
    errors: list[str] = []
    from .monsters import mutation_problems
    errors.extend(mutation_problems(c))
    from .wild import wild_problems
    errors.extend(wild_problems(c))
    from .spells import spell_problems
    errors.extend(spell_problems(c))
    from .shop import problems as shop_problems
    errors.extend(shop_problems(c))
    from .trade import problems as trade_problems
    errors.extend(trade_problems(c))
    from .recruit import problems as recruit_problems
    errors.extend(recruit_problems(c))
    from .quests import problems as quest_problems
    errors.extend(quest_problems(c))
    from .enchant_keys import enchant_problems
    errors.extend(enchant_problems(c))
    from .places import places_problems
    errors.extend(places_problems(c))
    from .gear import vocabulary_problems
    errors.extend(vocabulary_problems(c))  # gear.yaml: families, weights and the legacy map (docs/EQUIPMENT_G11.md)
    from .gear import material_problems
    errors.extend(material_problems(c))    # the materials: tiers, what each makes, and a price for every drop (docs/EQUIPMENT_FULL_LIST.md)
    from .gear import relic_problems
    errors.extend(relic_problems(c))       # the blessed weapons (gear.yaml relics)
    from .leadership import content_problems as leadership_problems
    errors.extend(leadership_problems(c))  # config party sizes, the scaling block, and every `leadership` effect (docs/LEADERSHIP.md)
    from .journal import first_step_problems
    errors.extend(first_step_problems(c))   # a non-fighter's first goal (journal.py, T50)
    from .gods import supply_problems
    errors.extend(supply_problems(c))      # the dungeon god's rank weights and the 15-day guarantee (docs/DESIGN_DUNGEONS.md, "Dungeon supply")
    from .help import help_problems
    errors.extend(help_problems(c))  # the Help window's words (help.yaml)
    from .costs import time_problems
    errors.extend(time_problems(c))  # each action's `time:` and `cost:` (docs/TOWN_AND_TIME.md, T1b)
    from .schedule import calendar_problems
    errors.extend(calendar_problems(c.config))  # the in-game calendar (validation rule 20)
    w = c.world
    factions, regions, npcs, players = w["factions"], w["regions"], w["npcs"], w["players"]

    for aid, a in c.actions.items():
        verb = a.get("verb")
        if not isinstance(verb, str) or not verb.strip():  # the button's words: an imperative ("Take odd jobs for {target}"), not the log's past tense
            errors.append(f"action {aid}: needs a verb, the imperative label a player sees on its button")
        elif verb == a.get("label"):
            errors.append(f"action {aid}: its verb is the same as its past-tense label")
        target = a.get("target")
        effects = a.get("effects", {})
        if a.get("group", "other") not in MENU_GROUPS:
            errors.append(f"action {aid}: group {a['group']!r} is not one of {', '.join(MENU_GROUPS)}")
        if effects.get("wealth", 0) > 0:
            errors.append(f"action {aid}: grants coin outright; use earn or levy so the coin comes from people")
        if target is not None and target not in TARGET_KINDS:
            errors.append(f"action {aid}: unknown target {target!r}")
        for d in a.get("gains", {}):
            if d not in DRIVES:
                errors.append(f"action {aid}: unknown drive {d!r}")
        for k in effects:
            if not _known_effect(k):
                errors.append(f"action {aid}: unknown effect {k!r}")
        if any(k.startswith("target_") for k in effects) and target is None:
            errors.append(f"action {aid}: has target effects but no target")
        if effects.get("contest") and target != "adjacent_enemy_region":
            errors.append(f"action {aid}: contest needs target adjacent_enemy_region")
        if "forge" in effects:
            forge_spec = effects["forge"]
            materials = c.config.get("gear", {}).get("materials", {})
            categories = c.config.get("gear", {}).get("categories", {})
            if forge_spec.get("category") not in categories and forge_spec.get("category") not in ((c.gear or {}).get("families") or {}):
                errors.append(f"action {aid}: forge category {forge_spec.get('category')!r} is unknown")
            if forge_spec.get("material") not in materials:
                errors.append(f"action {aid}: forge material {forge_spec.get('material')!r} is unknown")

    for name, spec in c.archetypes.items():
        for d in spec.get("drives", {}):
            if d not in DRIVES:
                errors.append(f"archetype {name}: unknown drive {d!r}")
        for aid in spec.get("actions", []):
            if aid not in c.actions:
                errors.append(f"archetype {name}: unknown action {aid!r}")

    for aid, a in c.actions.items():
        for tag in a.get("tags", []):
            if tag not in TAGS:
                errors.append(f"action {aid}: unknown tag {tag!r}")

    for rid, r in regions.items():
        if r["owner"] not in factions:
            errors.append(f"region {rid}: unknown owner {r['owner']!r}")
        if r.get("capacity", 0) < 0:
            errors.append(f"region {rid}: capacity cannot be negative")
        for n in r["neighbors"]:
            if n not in regions:
                errors.append(f"region {rid}: unknown neighbor {n!r}")
            elif rid not in regions[n]["neighbors"]:
                errors.append(f"region {rid}: neighbor {n} does not link back")

    for nid, n in npcs.items():
        faction = n.get("faction")
        if faction is not None and faction not in factions:
            errors.append(f"npc {nid}: unknown faction {faction!r}")
        if n["region"] not in regions:
            errors.append(f"npc {nid}: unknown region {n['region']!r}")
        if n["archetype"] not in c.archetypes:
            errors.append(f"npc {nid}: unknown archetype {n['archetype']!r}")

    for fid, f in factions.items():
        for aid in f.get("actions", []):
            if aid not in c.actions:
                errors.append(f"faction {fid}: unknown action {aid!r}")
        leader = npcs.get(f["leader"])
        if leader is None:
            errors.append(f"faction {fid}: leader {f['leader']!r} does not exist")
        elif leader.get("faction") != fid or leader.get("role") != "leader":
            errors.append(f"faction {fid}: leader {f['leader']!r} must be a leader of this faction")

    for rid, r in regions.items():
        for spot in r.get("settlements", []):
            governor = npcs.get(spot.get("governor", ""))
            if governor is None:
                errors.append(f"settlement {spot.get('name')!r} in {rid} needs a governor who exists")
            elif governor.get("faction") != r["owner"]:
                errors.append(f"settlement {spot.get('name')!r} in {rid}: its governor must belong to {r['owner']}")
            if spot.get("kind") not in SETTLEMENT_KINDS:
                errors.append(f"settlement {spot.get('name')!r} in {rid}: kind must be city, town or village")
            if len(spot.get("at", [])) != 2:
                errors.append(f"settlement {spot.get('name')!r} in {rid}: at needs [x, y]")

    materials = c.config.get("gear", {}).get("materials", {})
    categories = c.config.get("gear", {}).get("categories", {})
    for aid, a in c.actions.items():
        if "forge" in a.get("effects", {}) and a["effects"]["forge"].get("category") not in categories \
                and a["effects"]["forge"].get("category") not in ((c.gear or {}).get("families") or {}):
            errors.append(f"action {aid}: forge category {a['effects']['forge'].get('category')!r} is unknown")
    for nid, n in npcs.items():
        for g in n.get("gear", []):
            if g.get("category") not in categories:
                errors.append(f"npc {nid}: gear category {g.get('category')!r} is unknown")
            if g.get("material") not in materials:
                errors.append(f"npc {nid}: gear material {g.get('material')!r} is unknown")
            if g.get("quality") not in ("F", "E", "D", "C", "B", "A"):
                errors.append(f"npc {nid}: gear quality needs a grade from F to A")

    for nid, n in npcs.items():
        affinity = n.get("order_affinity", 50)
        if not 0 <= affinity <= 100:
            errors.append(f"npc {nid}: order_affinity must be between 0 and 100")

    for aid, a in c.actions.items():
        for key in a.get("requires", {}):
            if key not in REQUIREMENT_KEYS:
                errors.append(f"action {aid}: unknown requirement {key!r}")

    stack_names = {sk["stack"].get("name") for sk in c.skills.values() if isinstance(sk.get("stack"), dict)}   # the stacks some passive makes (G14 E3)
    for sid, sk in c.skills.items():
        if "class" not in sk and "family" not in sk and "monster" not in sk:  # a monster skill belongs to a line
            errors.append(f"skill {sid}: needs a class, a family or a monster line")
        if "class" in sk and sk["class"] not in c.classes:
            errors.append(f"skill {sid}: unknown class {sk.get('class')!r}")
        for prereq in sk.get("requires_skills", []):
            if prereq not in c.skills:
                errors.append(f"skill {sid}: needs unknown skill {prereq!r}")
        if sk.get("kind") not in ("passive", "active"):
            errors.append(f"skill {sid}: kind must be passive or active")
        if sk.get("kind") == "active" and sk.get("action") not in c.actions:
            errors.append(f"skill {sid}: active skill needs an existing action")
        if "requires" in sk:  # a skill is learned by class and level only (Daryl, 2026-12-05); another skill first is requires_skills
            errors.append(f"skill {sid}: no stat may be required (class and level decide, and requires_skills for another skill first)")
        if sk.get("gear", "any") not in ("any", "shield", "heavy_armour", "focus", "light_weapon", "blade", "medium_weapon", "two_handed", "martial_weapon", "polearm", "relic"):
            errors.append(f"skill {sid}: unknown gear condition {sk.get('gear')!r}")
        if "self_has" in sk or "aimed_at_me" in sk:   # (G14 T18) a scoped passive that counts only while the holder holds a status (Twilight: hidden), or against a foe whose last blow was aimed at the holder (Measure)
            from .combat import STANCES, STATUSES, TURN_STATUSES
            if sk.get("kind") != "passive" or not isinstance(sk.get("self_has", []), list) or any(v not in set(STATUSES) | set(TURN_STATUSES) | set(STANCES) for v in sk.get("self_has", [])) or not isinstance(sk.get("aimed_at_me", True), bool):
                errors.append(f"skill {sid}: self_has is a list of statuses and aimed_at_me is true or false, on a passive")
        if "weapon" in sk or "area" in sk or "ally_front" in sk or "self_hp_below" in sk:   # (G14 T19) a scoped passive that counts only with a weapon in hand (or none: `unarmed`), for area skills, while an ally stands in the front row, or while the holder is below a share of its hit points
            if (sk.get("kind") != "passive" or not isinstance(sk.get("weapon", []), list) or any(not isinstance(v, str) for v in sk.get("weapon", [])) or not isinstance(sk.get("area", True), bool)
                    or not isinstance(sk.get("ally_front", True), bool)
                    or ("self_hp_below" in sk and (isinstance(sk["self_hp_below"], bool) or not isinstance(sk["self_hp_below"], (int, float)) or not 0 < sk["self_hp_below"] < 1))):
                errors.append(f"skill {sid}: weapon is a list of weapon tags, area and ally_front are true or false, self_hp_below is a share of hit points above 0 and below 1, on a passive")
        if "ally_beside" in sk or "foe_acted" in sk or "vs_row" in sk or "first_skill" in sk:   # (G14 T20) a scoped passive that counts only while an ally stands in the holder's row, against a foe that has acted this round, against a foe in one row, or for the first skill of a fight
            if (sk.get("kind") != "passive" or not isinstance(sk.get("ally_beside", True), bool) or not isinstance(sk.get("foe_acted", True), bool) or not isinstance(sk.get("first_skill", True), bool)
                    or sk.get("vs_row", "front") not in ("front", "back")):
                errors.append(f"skill {sid}: ally_beside, foe_acted and first_skill are true or false and vs_row is front or back, on a passive")
        if "foe_hp_below" in sk or "with_stack" in sk:   # (G14 T21) a scoped passive that counts only against a foe below a share of its hit points (Sentence), or while the holder holds a stack (Zeal)
            if (sk.get("kind") != "passive" or ("foe_hp_below" in sk and (isinstance(sk["foe_hp_below"], bool) or not isinstance(sk["foe_hp_below"], (int, float)) or not 0 < sk["foe_hp_below"] <= 1))
                    or ("with_stack" in sk and sk["with_stack"] not in stack_names)):
                errors.append(f"skill {sid}: foe_hp_below is a share above 0 and at most 1, and with_stack names a stack some passive makes, on a passive")
        if "applies_to" in sk or "delivery" in sk or "per_stack" in sk or "types" in sk or "foe_has" in sk or "self_has" in sk or "aimed_at_me" in sk or "weapon" in sk or "area" in sk or "ally_front" in sk or "self_hp_below" in sk or "ally_beside" in sk or "foe_acted" in sk or "vs_row" in sk or "first_skill" in sk or "foe_hp_below" in sk or "with_stack" in sk:   # a scoped passive (G14 E1): counts only for a blow of that kind; per_stack: once for each stack held (E3); types and foe_has (T12): one damage type, a foe that holds a status
            from .combat import DAMAGE_TYPES, DELIVERIES, ELEMENT_STATUSES, SCOPABLE, SOURCES, STATUSES
            if sk.get("kind") != "passive":
                errors.append(f"skill {sid}: applies_to, delivery, types, foe_has and per_stack belong to a passive")
            for field_name, allowed in (("applies_to", SOURCES), ("delivery", DELIVERIES), ("types", DAMAGE_TYPES), ("foe_has", STATUSES + ELEMENT_STATUSES)):
                values = sk.get(field_name, [])
                if not isinstance(values, list) or any(v not in allowed for v in values):
                    errors.append(f"skill {sid}: {field_name} must be a list from {', '.join(allowed)}")
            loose = [k for k in sk.get("effect", {}) if k not in SCOPABLE and k not in ("speed", "feast_double")]   # (speed: Heavy Hands' price, and feast_double: Death Wish's, flat keys that ride beside the scoped attack)
            if loose:
                errors.append(f"skill {sid}: a scoped passive may only scope {', '.join(SCOPABLE)}, not {', '.join(loose)}")
            if "per_stack" in sk and sk["per_stack"] not in stack_names:
                errors.append(f"skill {sid}: per_stack names a stack that no passive makes: {sk['per_stack']!r}")
        if "stack_bonus" in sk:   # a bonus for each stack the passive's own rule builds, with a scope of its own (G14 T17: Untouchable)
            bonus = sk["stack_bonus"]
            from .combat import SCOPABLE, SOURCES
            if (sk.get("kind") != "passive" or "stack" not in sk or not isinstance(bonus, dict) or not isinstance(bonus.get("effect"), dict) or not bonus["effect"]
                    or any(k not in SCOPABLE for k in bonus["effect"]) or any(v not in SOURCES for v in (bonus.get("applies_to") or []))):
                errors.append(f"skill {sid}: stack_bonus is {{effect: {{scopable key: amount}}, applies_to: [sources]}} on a passive that makes a stack")
        if "stack" in sk:   # a stack this passive lets its holder build (G14 E3)
            rule = sk["stack"]
            if sk.get("kind") != "passive":
                errors.append(f"skill {sid}: a stack belongs to a passive")
            if not isinstance(rule, dict) or not isinstance(rule.get("name"), str) or not isinstance(rule.get("max"), int) or rule["max"] < 1:
                errors.append(f"skill {sid}: stack needs a name and a max of 1 or more")
            elif any(not isinstance(rule.get(e, 0), int) or rule.get(e, 0) < 0 for e in ("hit", "kill", "heal", "skill", "dodge")):
                errors.append(f"skill {sid}: a stack's hit, kill, heal, skill and dodge are whole numbers, 0 or more")
            elif (not isinstance(rule.get("fade", False), bool) or not isinstance(rule.get("hold", 0), int) or isinstance(rule.get("hold", 0), bool) or rule.get("hold", 0) < 0
                  or not isinstance(rule.get("fade_step", 1), int) or isinstance(rule.get("fade_step", 1), bool) or rule.get("fade_step", 1) < 1):
                errors.append(f"skill {sid}: a stack's fade is true or false and its hold is a whole number of turns, 0 or more")
            elif rule.get("clear", "blow") not in ("blow", "skill"):
                errors.append(f"skill {sid}: a stack's clear is blow or skill")
            else:   # a stack built only by a blow of one source or damage type (Storm Surge)
                from .combat import DAMAGE_TYPES, SOURCES
                for field_name, allowed in (("applies_to", SOURCES), ("types", DAMAGE_TYPES)):
                    values = rule.get(field_name, [])
                    if not isinstance(values, list) or any(v not in allowed for v in values):
                        errors.append(f"skill {sid}: a stack's {field_name} must be a list from {', '.join(allowed)}")

    for name, cls in c.classes.items():
        for stat in ("STR", "DEX", "CON", "INT", "WIS", "CHA"):
            if cls.get("grades", {}).get(stat) not in ("F", "E", "D", "C", "B", "A"):
                errors.append(f"class {name}: {stat} needs a grade from F to A")
    for nid, n in npcs.items():
        if n.get("class", "villager") not in c.classes:
            errors.append(f"npc {nid}: unknown class {n.get('class')!r}")
        if not 1 <= n.get("level", 1) <= 100:
            errors.append(f"npc {nid}: level must be between 1 and 100")
        if n.get("faith", "") not in ("", "order", "chaos", "discord"):
            errors.append(f"npc {nid}: faith must be order, chaos, discord or empty")

    for pid, p in players.items():
        if p.get("class", DEFAULT_CLASS) not in c.classes:
            errors.append(f"player {pid}: unknown class {p.get('class')!r}")
        if p["region"] not in regions:
            errors.append(f"player {pid}: unknown region {p['region']!r}")

    for role, fid in c.config.get("factions", {}).get("roles", {}).items():  # the realm and monsters must be real factions
        if fid not in factions:
            errors.append(f"factions.roles.{role} names {fid!r}, which is not a faction in world.yaml")
    for entry in w.get("initial_relations", []):
        a, b = entry[0], entry[1]
        if a not in factions or b not in factions:
            errors.append(f"initial relation {a}/{b}: unknown faction")

    for gid, g in w.get("goddesses", {}).items():
        if g.get("alignment") not in ("order", "chaos", "discord"):
            errors.append(f"goddess {gid}: alignment must be 'order', 'chaos' or 'discord'")

    dungeons = c.dungeons
    for tid, theme in dungeons.get("themes", {}).items():
        for mid in theme.get("room_monsters", []):
            if mid not in dungeons.get("monsters", {}):
                errors.append(f"dungeon theme {tid}: unknown monster {mid}")
        if "boss" not in theme:
            errors.append(f"dungeon theme {tid}: needs a boss")
        elif theme["boss"].get("line"):   # a boss built from a line's stage (T54: the cockatrice roost's Chimera): it has its stage's parts and draws none
            try:
                from .dungeon import line_entry
                line_entry(c, theme["boss"])
            except (KeyError, ValueError) as err:
                errors.append(f"dungeon theme {tid}: the boss {theme['boss']!r} is not a line monster ({err})")
        else:  # a boss grows mutations (config dungeons.boss_mutations): its families must hold enough different body slots to draw them from
            want = (c.config.get("dungeons", {}).get("boss_mutations") or {})
            fams = theme["boss"].get("mutation_families") or []
            if want and not fams:
                errors.append(f"dungeon theme {tid}: the boss needs mutation_families (config dungeons.boss_mutations is set)")
            for fam in fams:
                if not any(m.get("family") == fam for m in (c.mutations or {}).values()):
                    errors.append(f"dungeon theme {tid}: mutation family {fam} has no mutations")
            if want and fams:
                slots = {m["slot"] for m in (c.mutations or {}).values() if m.get("family") in fams and m.get("tier", 1) in want.get("tiers", [1]) and not m.get("exclusive")}
                if len(slots) < max(want.get("count", [0, 0])):
                    errors.append(f"dungeon theme {tid}: its boss's mutation families give only {len(slots)} body slots, fewer than the {max(want['count'])} a boss may grow")
    for tid, theme in (dungeons.get("labyrinth_themes") or {}).items():   # a labyrinth's floor: line monsters, a rank, a boss that is a line stage too
        if theme.get("rank") not in c.config.get("ranks", {}).get("letters", []):
            errors.append(f"labyrinth theme {tid}: needs a rank")
        entries = [*theme.get("room_monsters", []), *(theme.get("boss_adds") or []), theme.get("boss", {})]
        if not theme.get("room_monsters") or not isinstance(theme.get("boss"), dict) or not theme["boss"].get("line"):
            errors.append(f"labyrinth theme {tid}: needs room_monsters and a boss naming a line and a stage")
        for entry in entries:
            if not entry:
                continue
            try:
                from .dungeon import line_entry
                line_entry(c, entry)
            except (KeyError, ValueError) as err:
                errors.append(f"labyrinth theme {tid}: {entry!r} is not a line monster ({err})")
    depths = c.config.get("depths") or {}   # the Depths (depths.py): four floors, each with a theme of its rank, a foe level, a strength and a warden
    for rank, floor in (depths.get("floors") or {}).items():
        if rank not in c.config.get("ranks", {}).get("letters", []):
            errors.append(f"config depths.floors: {rank} is not a rank")
            continue
        if not any(t.get("rank") == rank for t in (dungeons.get("labyrinth_themes") or {}).values()):
            errors.append(f"config depths.floors.{rank}: no labyrinth theme has rank {rank}")
        for key in ("strength", "foe_level", "warden_level"):
            if not isinstance(floor.get(key), (int, float)) or floor[key] <= 0:
                errors.append(f"config depths.floors.{rank}: {key} must be a number above 0")
        named = floor.get("warden") or ""
        if named:
            line_id, _, stage_id = str(named).partition("/")
            if not any(st["id"] == stage_id for st in (c.monsters.get(line_id) or {}).get("stages", [])):
                errors.append(f"config depths.floors.{rank}: the warden {named!r} is not a stage of a line (line/stage)")
        if rank not in (depths.get("biomass_per_kill") or {}):
            errors.append(f"config depths.biomass_per_kill: no amount for rank {rank}")
        hunt_pace = ((depths.get("hunt") or {}).get("pace") or {}).get(rank)
        if hunt_pace is not None and (not isinstance(hunt_pace, (int, float)) or hunt_pace <= 0):
            errors.append(f"config depths.hunt.pace.{rank}: must be a number above 0")
        stages = {(e.partition("/")[0], e.partition("/")[2].partition("@")[0]) for tid, t in (dungeons.get("labyrinth_themes") or {}).items() if t.get("rank") == rank
                  for e in (t.get("room_monsters") or []) if isinstance(e, str) and "/" in e}
        if not any(st.get("rating") == rank and any(w.get("line") == line for w in c.wild.values()) for line, sid in stages
                   for st in (c.monsters.get(line) or {}).get("stages", []) if st["id"] == sid):
            errors.append(f"config depths.floors.{rank}: a hunt there would find nothing (no room monster of rank {rank} is in the wild table)")
    if depths and (not isinstance(depths.get("walk_minutes", 30), (int, float)) or depths.get("walk_minutes", 30) <= 0):
        errors.append("config depths.walk_minutes: must be a number above 0")
    punch = (c.config.get("xp") or {}).get("punch_up") or {}
    if punch and (not isinstance(punch.get("per_level"), (int, float)) or punch["per_level"] < 0 or not isinstance(punch.get("max"), (int, float)) or punch["max"] < 1):
        errors.append("config xp.punch_up: per_level must be a number, 0 or more, and max a number, 1 or more")
    dcfg = c.config.get("dungeons", {})
    if dcfg.get("min_fights", 1) < 1 or dcfg.get("max_camps", 0) < 0 or dcfg.get("min_fights", 1) > dcfg.get("max_rooms", 99):
        errors.append("config dungeons: min_fights must be 1 or more (and no more than max_rooms) and max_camps 0 or more")
    dt = dcfg.get("time") or {}
    if dt and not all(isinstance(dt.get(k), int) and dt[k] >= 1 for k in ("beats_per_room", "min_beats")):
        errors.append("config dungeons.time: beats_per_room and min_beats must be whole numbers, 1 or more")
    bm = dcfg.get("boss_mutations") or {}
    if bm and (len(bm.get("count", [])) != 2 or not 0 <= bm["count"][0] <= bm["count"][1] or not bm.get("tiers")):
        errors.append("config dungeons.boss_mutations: count must be [fewest, most] (0 or more) and tiers must list the tiers allowed")
    for mid, m in dungeons.get("monsters", {}).items():
        for key in ("hp", "attack", "armour", "speed"):
            if m.get(key, -1) < 0:
                errors.append(f"monster {mid}: {key} must be zero or more")

    for cid, cls in c.classes.items():
        tier = cls.get("tier", "basic")
        if tier not in ("basic", "advanced", "epic", "hybrid"):
            errors.append(f"class {cid}: tier must be basic, advanced, epic or hybrid")
        from .progression import class_needs
        needs, mode = class_needs(cls)
        pre = cls.get("prerequisites") or {}
        ways = [name for name, value in (("prerequisites.classes", pre.get("classes")), ("prerequisites_any", cls.get("prerequisites_any")), ("prerequisites_all", cls.get("prerequisites_all"))) if value]
        if len(ways) > 1:   # three shapes (G14 E14): one class, all of several, or any one of several; a class uses one
            errors.append(f"class {cid}: asks for classes in more than one way ({', '.join(ways)}); use one")
        for key in ("prerequisites_any", "prerequisites_all"):
            if key in cls and (not isinstance(cls[key], dict) or len(cls[key]) < 2):
                errors.append(f"class {cid}: {key} names two or more classes with a level each (one class is a plain prerequisite)")
        if tier != "basic" and not cls.get("special") and not needs:  # special classes need only the proclamation
            errors.append(f"class {cid}: a {tier} class needs a level reached in another class as a prerequisite")
        if "level" in pre:  # a class is gated by a level in the class below it, never by a separate character level (Daryl, 2026-12-11)
            errors.append(f"class {cid}: prerequisites.level is not used; ask for a level in the class below it (prerequisites.classes)")
        if tier in ("advanced", "epic") and not cls.get("special"):  # an advanced class builds on one basic class, an epic class on one advanced class
            below = "basic" if tier == "advanced" else "advanced"
            several = "prerequisites_any" in cls or "prerequisites_all" in cls   # one of or all of several classes of the tier below (the Archmage, the Elementalist)
            if not several and len(needs) != 1:
                errors.append(f"class {cid}: an {tier} class needs a level in exactly one {below} class, not {len(needs)}")
            for required, level in needs.items():
                other = c.classes.get(required)
                if other is not None and other.get("tier", "basic") != below:
                    errors.append(f"class {cid}: an {tier} class builds on a {below} class; {required} is {other.get('tier', 'basic')}")
                if not isinstance(level, int) or level < 1:
                    errors.append(f"class {cid}: the level needed in {required} must be a whole number, 1 or more")
        if "stats" in (cls.get("prerequisites") or {}):  # advanced and epic classes need a level reached in another class, never a stat (Daryl, 2026-12-05)
            errors.append(f"class {cid}: no stat may be required, only levels")
        if tier == "hybrid" and len(needs) < 2:
            errors.append(f"class {cid}: a hybrid class needs levels in at least two other classes")
        if "caste" in cls and cls["caste"] not in ("laborer", "noble", "combat"):
            errors.append(f"class {cid}: caste must be 'laborer', 'noble' or 'combat'")

    for sid, s in c.skills.items():
        if s.get("upgrade_of") and s["upgrade_of"] not in c.skills:
            errors.append(f"skill {sid}: upgrades {s['upgrade_of']}, which does not exist")
        if s.get("choice") and s.get("level", 0) < 20:
            errors.append(f"skill {sid}: a choice is offered from level 20, not {s.get('level')}")
    slots: dict = {}
    for sid, s in c.skills.items():
        if s.get("choice"):
            slots.setdefault(s["choice"], []).append(sid)
    for slot, options in slots.items():
        if len(options) < 2:
            errors.append(f"choice {slot}: needs at least two options")
    from .combat import PHYSICAL
    types = set(PHYSICAL) | {"fire", "ice", "lightning", "poison", "arcane", "void", "force", "radiant",
                             "necrotic", "psychic"}
    for aid, ab in c.abilities.items():
        if ab.get("kind") not in ("damage", "heal", "buff", "debuff", "cleanse", "summon"):
            errors.append(f"ability {aid}: kind must be damage, heal, buff, debuff, cleanse or summon")
        if ab.get("kind") == "summon":
            call = ab.get("summon") or {}
            if "line" in call:   # a summoner's own line: a stage of a monster line (G12 T6: a queen calls the stages of her line)
                stages = {s.get("id") for s in ((c.monsters or {}).get(call["line"]) or {}).get("stages", [])}
                if call.get("stage") not in stages:
                    errors.append(f"ability {aid}: a summon names a line stage that does not exist: {call.get('line')}/{call.get('stage')}")
            elif call.get("kind") not in (c.wild or {}):
                errors.append(f"ability {aid}: a summon names a wild kind that does not exist: {call.get('kind')}")
        if ab.get("kind") == "damage" and ab.get("type") not in types:
            errors.append(f"ability {aid}: unknown damage type {ab.get('type')}")
        if "power" in ab:   # a share of the user's basic blow (G14 E15): no stat and no scale
            if ab.get("kind") != "damage" or isinstance(ab["power"], bool) or not isinstance(ab["power"], (int, float)) or ab["power"] <= 0:
                errors.append(f"ability {aid}: power is a share of a basic blow above 0, on a damage ability")
            if "scale" in ab:
                errors.append(f"ability {aid}: an ability has a power (a share of a basic blow) or a stat and a scale, not both")
        elif ab.get("stat") not in ("STR", "DEX", "CON", "INT", "WIS", "CHA"):
            errors.append(f"ability {aid}: unknown stat {ab.get('stat')}")
        if ab.get("target") not in ("one_enemy", "all_enemies", "one_ally", "all_allies", "self"):
            errors.append(f"ability {aid}: unknown target {ab.get('target')}")
        if ab.get("delivery") not in (None, "melee", "ranged"):
            errors.append(f"ability {aid}: delivery must be melee or ranged, not {ab.get('delivery')}")
        from .combat import DELIVERIES, SOURCES, STAT_OF, TURN_STATUSES
        from .spells import split_effects
        if "stack_gain" in ab:   # stacks a skill builds when it lands, or when a heal is cast (G14 E3)
            gain = ab["stack_gain"]
            if not isinstance(gain, dict) or any(n not in stack_names or not isinstance(v, int) or v < 1 for n, v in gain.items()):
                errors.append(f"ability {aid}: stack_gain is {{stack name: whole number from 1}}, and each name must be a stack some passive makes")
        if "stack_spend" in ab:   # a finisher: spends stacks for more power
            spend = ab["stack_spend"]
            if ab.get("kind") not in ("damage", "heal"):
                errors.append(f"ability {aid}: only a damage or heal ability can spend stacks")
            if (not isinstance(spend, dict) or spend.get("stack") not in stack_names or not isinstance(spend.get("per_stack"), (int, float)) or spend["per_stack"] <= 0
                    or not (spend.get("count", "all") == "all" or (isinstance(spend.get("count"), int) and spend["count"] >= 1))):
                errors.append(f"ability {aid}: stack_spend needs a stack some passive makes, a per_stack above 0 and a count of all or 1 or more")
        if "lifesteal" in ab:   # a share of the damage it lands that the user takes back (G14 E11); the engine has always read it, nothing checked it
            share = ab["lifesteal"]
            if ab.get("kind") != "damage" or isinstance(share, bool) or not isinstance(share, (int, float)) or not 0 < share <= 1:
                errors.append(f"ability {aid}: lifesteal is a share above 0 and at most 1, on a damage ability")
        if "revive" in ab:   # raises a fallen ally mid-fight (G14 E10)
            raise_spec = ab["revive"]
            if (not isinstance(raise_spec, dict) or isinstance(raise_spec.get("share"), bool) or not isinstance(raise_spec.get("share"), (int, float))
                    or not 0 < raise_spec["share"] <= 1 or ("once" in raise_spec and not isinstance(raise_spec["once"], bool))):
                errors.append(f"ability {aid}: revive needs a share of hit points above 0 and at most 1 (and once true or false)")
            if ab.get("kind") != "heal" or ab.get("target") not in ("one_ally", "all_allies"):
                errors.append(f"ability {aid}: a revive is a heal aimed at one ally or all allies")
        if "jump" in ab:   # a leap (G14 E5): out of reach for `turns` of its own turns, then the ability's blow lands
            jump = ab["jump"]
            if not isinstance(jump, dict) or jump.get("turns") not in (1, 2) or isinstance(jump.get("turns"), bool):
                errors.append(f"ability {aid}: jump needs turns of 1 or 2")
            else:
                if ab.get("kind") != "damage" or ab.get("target") not in ("one_enemy", "all_enemies"):
                    errors.append(f"ability {aid}: a jump is a damage ability aimed at one enemy or all enemies")
                if "no_counter" in jump and not isinstance(jump["no_counter"], bool):
                    errors.append(f"ability {aid}: jump no_counter is true or false")
                if "rest" in jump and not (isinstance(jump["rest"], (int, float)) and not isinstance(jump["rest"], bool) and 0 < jump["rest"] <= 1 and ab.get("target") == "one_enemy"):
                    errors.append(f"ability {aid}: jump rest is a share above 0 and at most 1 of the landing, for an ability aimed at one enemy")
                if "set" in ab:
                    errors.append(f"ability {aid}: an ability is a jump or a set, not both")
        if "set" in ab:   # a stance (G14 E6): nothing is struck now; the holder strikes the foe about to act with this ability's blow
            stance = ab["set"]
            if not isinstance(stance, dict) or not isinstance(stance.get("turns"), int) or isinstance(stance.get("turns"), bool) or stance["turns"] < 1:
                errors.append(f"ability {aid}: set needs turns of 1 or more")
            else:
                if ab.get("kind") != "damage" or ab.get("target") != "self":
                    errors.append(f"ability {aid}: a set is a damage ability whose target is self (the stance), its blow is struck later")
                if "every" in stance and not isinstance(stance["every"], bool):
                    errors.append(f"ability {aid}: set every is true or false")
                if "stack_spend" in ab:
                    errors.append(f"ability {aid}: a set cannot spend stacks")
        if "elements" in ab:   # a damage ability of several elements (G14 T12): `types` from the damage types, a `share` of the power for each, `pick: one` to strike with one at random
            el = ab["elements"]
            from .combat import ELEMENTS
            if (not isinstance(el, dict) or not isinstance(el.get("types"), list) or len(el["types"]) < 2 or any(t not in ELEMENTS for t in el["types"])
                    or (("share" in el) and (isinstance(el["share"], bool) or not isinstance(el["share"], (int, float)) or not 0 < el["share"] <= 1))
                    or el.get("pick", "all") not in ("all", "one")):
                errors.append(f"ability {aid}: elements needs two or more of fire, ice and lightning as types, a share above 0 and at most 1, and pick all or one")
            if ab.get("kind") != "damage" or ab.get("target") not in ("one_enemy", "all_enemies"):
                errors.append(f"ability {aid}: elements belongs to a damage ability aimed at one enemy or all enemies")
        if "consume" in ab:   # a blow that uses up a status on its target (Combust: a burn; Shatter Point: a freeze)
            use_up = ab["consume"]
            if (not isinstance(use_up, dict) or not isinstance(use_up.get("status"), str) or ab.get("kind") != "damage"
                    or any(isinstance(use_up.get(k, 0), bool) or not isinstance(use_up.get(k, 0), (int, float)) or use_up.get(k, 0) < 0 for k in ("damage", "bonus"))
                    or not (use_up.get("damage") or use_up.get("bonus"))):
                errors.append(f"ability {aid}: consume names a status and a damage share or a bonus above 0, on a damage ability")
        if "chain" in ab and (isinstance(ab["chain"], bool) or not isinstance(ab["chain"], (int, float)) or not 0 < ab["chain"] <= 1 or ab.get("kind") != "damage" or ab.get("target") != "one_enemy"):
            errors.append(f"ability {aid}: chain is a share above 0 and at most 1 of the blow every other foe takes, on a damage ability aimed at one enemy")
        if "sure" in ab and not isinstance(ab["sure"], bool):
            errors.append(f"ability {aid}: sure is true or false")
        if "resistless" in ab and (not isinstance(ab["resistless"], bool) or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: resistless is true or false, on a damage ability")
        if "hits" in ab and (not isinstance(ab["hits"], int) or isinstance(ab["hits"], bool) or ab["hits"] < 2 or ab.get("kind") != "damage" or ab.get("elements") or ab.get("jump") or ab.get("set")):
            errors.append(f"ability {aid}: hits is a whole number of 2 or more, on a plain damage ability")
        if "targets" in ab and (not isinstance(ab["targets"], int) or isinstance(ab["targets"], bool) or ab["targets"] < 1 or ab.get("target") != "all_enemies"):
            errors.append(f"ability {aid}: targets is a whole number from 1, on an ability that reaches all enemies (it hits that many of them, drawn at random)")
        if "hit" in ab and (isinstance(ab["hit"], bool) or not isinstance(ab["hit"], (int, float)) or not -1 <= ab["hit"] <= 1 or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: hit is a share between -1 and 1 added to the chance to hit, on a damage ability")
        if "hp_cost" in ab and (isinstance(ab["hp_cost"], bool) or not isinstance(ab["hp_cost"], (int, float)) or not 0 < ab["hp_cost"] < 1):
            errors.append(f"ability {aid}: hp_cost is a share of the caster's best hit points, above 0 and below 1 (a pact)")
        if "per_debuff" in ab and (isinstance(ab["per_debuff"], bool) or not isinstance(ab["per_debuff"], (int, float)) or ab["per_debuff"] <= 0 or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: per_debuff is a share above 0 more damage for each debuff on the target, on a damage ability")
        if "per_enchant" in ab and (isinstance(ab["per_enchant"], bool) or not isinstance(ab["per_enchant"], (int, float)) or ab["per_enchant"] <= 0 or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: per_enchant is a share above 0 more damage for each enchantment on the target's gear, on a damage ability")
        if "siphon" in ab and (isinstance(ab["siphon"], bool) or not isinstance(ab["siphon"], (int, float)) or not 0 < ab["siphon"] <= 1 or ab.get("kind") != "damage" or ab.get("target") != "one_enemy"):
            errors.append(f"ability {aid}: siphon is a share above 0 and at most 1 of the damage dealt that goes to an ally, on a damage ability aimed at one enemy")
        if "strip" in ab:   # statuses torn off every foe the blow hits
            from .combat import STATUSES, STAT_STATUSES, TURN_STATUSES
            known = set(STATUSES) | set(STAT_STATUSES) | set(TURN_STATUSES)
            if not isinstance(ab["strip"], list) or not ab["strip"] or any(s not in known for s in ab["strip"]) or ab.get("kind") != "damage":
                errors.append(f"ability {aid}: strip is a list of the statuses a damage ability tears off the foes it hits")
        if "execute" in ab:   # a foe below a share of its hit points takes more (Executioner's Cut)
            ex = ab["execute"]
            if (not isinstance(ex, dict) or any(isinstance(ex.get(k), bool) or not isinstance(ex.get(k), (int, float)) or ex.get(k) <= 0 for k in ("below", "bonus"))
                    or ex["below"] > 1 or ab.get("kind") != "damage"):
                errors.append(f"ability {aid}: execute needs below (a share above 0 and at most 1) and bonus above 0, on a damage ability")
        if "storm" in ab:   # strikes that come back: one at random on the caster's next turns
            storm = ab["storm"]
            if (not isinstance(storm, dict) or not isinstance(storm.get("turns"), int) or isinstance(storm.get("turns"), bool) or storm["turns"] < 2
                    or ab.get("kind") != "damage" or ab.get("target") != "all_enemies" or ("random" in storm and not isinstance(storm["random"], bool))
                    or ("all" in storm and not isinstance(storm["all"], bool))
                    or ("share" in storm and (isinstance(storm["share"], bool) or not isinstance(storm["share"], (int, float)) or storm["share"] <= 0))):
                errors.append(f"ability {aid}: storm needs turns of 2 or more and a share above 0, on a damage ability aimed at all enemies")
        if "only_below" in ab and (isinstance(ab["only_below"], bool) or not isinstance(ab["only_below"], (int, float)) or not 0 < ab["only_below"] <= 1
                                   or ab.get("target") not in ("one_enemy", "all_enemies")):
            errors.append(f"ability {aid}: only_below is a share of hit points above 0 and at most 1, on an ability aimed at enemies (Absolute Command)")
        if "once" in ab and (not isinstance(ab["once"], bool) or ab.get("kind") != "heal"):   # Second Wind: a heal that works once a fight
            errors.append(f"ability {aid}: once is true or false, on a heal ability")
        if "heal_share" in ab and (isinstance(ab["heal_share"], bool) or not isinstance(ab["heal_share"], (int, float)) or not 0 < ab["heal_share"] <= 1 or ab.get("kind") != "heal" or ab.get("target") != "self"):
            errors.append(f"ability {aid}: heal_share is a share of the caster's best hit points above 0 and at most 1, on a heal aimed at self")
        if "beside" in ab and (isinstance(ab["beside"], bool) or not isinstance(ab["beside"], int) or ab["beside"] < 1 or ab.get("kind") != "damage" or ab.get("target") != "one_enemy"):
            errors.append(f"ability {aid}: beside is the number of other foes (1 or more) that take the blow too, on a damage ability aimed at one enemy")
        if "ally_row" in ab and (ab["ally_row"] not in ("front", "back") or ab.get("target") != "all_allies"):   # (G14 T26) only the allies in one row take it (Locked Shields, Unbreakable Phalanx)
            errors.append(f"ability {aid}: ally_row is front or back, on an ability aimed at all allies")
        if "scatter" in ab and (not isinstance(ab["scatter"], bool) or ab.get("kind") != "damage" or ab.get("target") != "all_enemies" or not isinstance(ab.get("hits"), int)
                                or ab.get("elements") or ab.get("jump") or ab.get("set")):
            errors.append(f"ability {aid}: scatter is true or false, on a damage ability aimed at all enemies that strikes several times (hits): each blow finds a foe at random")
        if "relay" in ab and (isinstance(ab["relay"], bool) or not isinstance(ab["relay"], (int, float)) or ab["relay"] <= 0 or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: relay is the share more damage the next ally to act deals, above 0, on a damage ability")
        for eff in ab.get("ally_effects") or ():   # statuses every ally gets besides what the ability does (Warlord's Storm)
            if not isinstance(eff, dict) or not isinstance(eff.get("status"), str) or int(eff.get("turns", 0) or 0) < 1 or ab.get("kind") != "damage":
                errors.append(f"ability {aid}: an ally effect needs a status and turns of 1 or more, on a damage ability")
        for flag in ("opener", "crit_sure", "from_hiding", "unstoppable"):   # (G14 T18) opener: only on the first turn or from hiding; crit_sure: its blows are critical; from_hiding: it counts as struck from hiding; unstoppable: no block or counter answers it
            if flag in ab and (not isinstance(ab[flag], bool) or ab.get("kind") != "damage"):
                errors.append(f"ability {aid}: {flag} is true or false, on a damage ability")
        if "pierce" in ab and (isinstance(ab["pierce"], bool) or not isinstance(ab["pierce"], (int, float)) or not 0 < ab["pierce"] <= 1 or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: pierce is the share of the target's armour the blow ignores, above 0 and at most 1, on a damage ability")
        if "slay" in ab and (isinstance(ab["slay"], bool) or not isinstance(ab["slay"], (int, float)) or not 0 < ab["slay"] < 1 or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: slay is a share of hit points above 0 and below 1 under which the foe is killed outright, on a damage ability")
        if "duel" in ab and (not isinstance(ab["duel"], dict) or not isinstance(ab["duel"].get("turns"), int) or ab["duel"]["turns"] < 1 or ab.get("kind") != "debuff" or ab.get("target") != "one_enemy"):
            errors.append(f"ability {aid}: duel needs turns of 1 or more, on a debuff aimed at one enemy")
        for eff in (ab.get("effects") if isinstance(ab.get("effects"), list) else ()):
            if isinstance(eff, dict) and "if_hidden" in eff and (not isinstance(eff["if_hidden"], bool) or ab.get("kind") != "damage"):
                errors.append(f"ability {aid}: if_hidden is true or false, on an effect of a damage ability")
            if isinstance(eff, dict) and "if_crit" in eff and (not isinstance(eff["if_crit"], bool) or ab.get("kind") != "damage"):
                errors.append(f"ability {aid}: if_crit is true or false, on an effect of a damage ability")
            if isinstance(eff, dict) and "if_spent" in eff and (isinstance(eff["if_spent"], bool) or not isinstance(eff["if_spent"], int) or eff["if_spent"] < 1 or ab.get("kind") != "damage" or "stack_spend" not in ab):
                errors.append(f"ability {aid}: if_spent is a whole number of stacks from 1, on an effect of a finisher")
        if "stack_power" in ab and (not isinstance(ab["stack_power"], dict) or not isinstance(ab["stack_power"].get("stack"), str) or not isinstance(ab["stack_power"].get("per_stack"), (int, float)) or ab["stack_power"]["per_stack"] <= 0
                                    or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: stack_power names a stack and a per_stack above 0, on a damage ability (it hits harder for each stack held and spends none)")
        if "heal_jump" in ab and (isinstance(ab["heal_jump"], bool) or not isinstance(ab["heal_jump"], int) or ab["heal_jump"] < 1 or ab.get("kind") != "heal" or ab.get("target") != "one_ally"):
            errors.append(f"ability {aid}: heal_jump is a whole number of allies from 1, on a heal aimed at one ally (it jumps on to the most hurt of the others)")
        if "heal_full" in ab and (not isinstance(ab["heal_full"], bool) or ab.get("kind") != "heal" or ab.get("target") != "all_allies"):
            errors.append(f"ability {aid}: heal_full is true or false, on a heal aimed at all allies (every one is made whole)")
        if "stack_cast" in ab and (not isinstance(ab["stack_cast"], bool) or "stack_gain" not in ab or ab.get("kind") != "damage"):
            errors.append(f"ability {aid}: stack_cast is true or false, on a damage ability that has a stack_gain (the stacks are built once for the whole cast)")
        if "restore_mp" in ab and (isinstance(ab["restore_mp"], bool) or not isinstance(ab["restore_mp"], (int, float)) or not 0 < ab["restore_mp"] <= 1 or ab.get("target") != "self"):
            errors.append(f"ability {aid}: restore_mp is a share of the best mana above 0 and at most 1, on an ability aimed at self")
        for eff in ab.get("self_effects") or ():   # statuses the user gets besides what the ability does
            if not isinstance(eff, dict) or not isinstance(eff.get("status"), str) or int(eff.get("turns", 0) or 0) < 1:
                errors.append(f"ability {aid}: a self effect needs a status and turns of 1 or more")
        for eff in split_effects(ab.get("effects"))[1]:   # a stat-buff status (G14 E2) needs an amount above nothing, and may be scoped
            if isinstance(eff, dict) and eff.get("status") == "infuse" and eff.get("type", "fire") not in ("fire", "ice", "lightning", "weakest", "last"):
                errors.append(f"ability {aid}: infuse takes fire, ice, lightning, weakest or last as its type")
            if isinstance(eff, dict) and eff.get("max_hp_share") is not None and (isinstance(eff["max_hp_share"], bool) or not isinstance(eff["max_hp_share"], (int, float)) or eff["max_hp_share"] <= 0):
                errors.append(f"ability {aid}: max_hp_share is a share of the target's best hit points above 0")
            if isinstance(eff, dict) and eff.get("caster_hp_share") is not None and (isinstance(eff["caster_hp_share"], bool) or not isinstance(eff["caster_hp_share"], (int, float)) or eff["caster_hp_share"] <= 0
                                                                                      or eff.get("status") != "shield"):
                errors.append(f"ability {aid}: caster_hp_share is a share of the caster's best hit points above 0, on a shield")
            if isinstance(eff, dict) and "by" in eff and (eff["by"] != "caster" or eff.get("status") != "burden"):
                errors.append(f"ability {aid}: `by: caster` belongs to a burden (Shared Burden)")
            if isinstance(eff, dict) and eff.get("status") == "immune":   # an immunity names the statuses that do not land (Song of Courage, Oathbound, Iron Will)
                from .combat import STATUSES, STAT_STATUSES, TURN_STATUSES
                known = set(STATUSES) | set(STAT_STATUSES) | set(TURN_STATUSES) | {"freeze", "shock"}
                if not isinstance(eff.get("to"), list) or not eff["to"] or any(s not in known for s in eff["to"]):
                    errors.append(f"ability {aid}: an immunity needs `to`, a list of the statuses it keeps off")
            elif isinstance(eff, dict) and "to" in eff:
                errors.append(f"ability {aid}: `to` belongs to an immunity")
            if isinstance(eff, dict) and "once" in eff and (not isinstance(eff["once"], bool) or eff.get("status") != "evasive"):
                errors.append(f"ability {aid}: `once` (true or false) belongs to evasive (Mass Invisibility)")
            if isinstance(eff, dict) and "copies" in eff and (not isinstance(eff["copies"], bool) or eff.get("status") != "decoy"):
                errors.append(f"ability {aid}: `copies` (true or false) belongs to a decoy (Mirror Image)")
            if isinstance(eff, dict) and "chance" in eff and eff.get("status") != "guard" and (isinstance(eff["chance"], bool) or not isinstance(eff["chance"], (int, float)) or not 0 < eff["chance"] <= 1 or ab.get("kind") != "damage"):
                errors.append(f"ability {aid}: an effect's chance is above 0 and at most 1, on a damage ability (Earthsplitter's stagger)")
            if isinstance(eff, dict) and "uses" in eff and (isinstance(eff["uses"], bool) or not isinstance(eff["uses"], int) or eff["uses"] < 1):
                errors.append(f"ability {aid}: uses is a whole number from 1")
            if isinstance(eff, dict) and eff.get("status") == "guard":   # a guard may cover one ally (`of: target`, on an ability aimed at one ally) and may step in only part of the time (`chance`)
                if "chance" in eff and not (isinstance(eff["chance"], (int, float)) and 0 < eff["chance"] <= 1):
                    errors.append(f"ability {aid}: a guard's chance is above 0 and at most 1")
                if eff.get("of", "target") != "target" or ("of" in eff and ab.get("target") != "one_ally"):
                    errors.append(f"ability {aid}: a guard `of: target` belongs to an ability aimed at one ally")
            if isinstance(eff, dict) and eff.get("status") in TURN_STATUSES and int(eff.get("turns", 0)) < 1:
                errors.append(f"ability {aid}: {eff['status']} needs turns of 1 or more")
            if isinstance(eff, dict) and eff.get("status") == "rise" and not (isinstance(eff.get("amount"), (int, float)) and 0 < eff["amount"] <= 1):
                errors.append(f"ability {aid}: rise needs an amount above 0 and at most 1 (the share of its hit points it rises with)")
            if isinstance(eff, dict) and eff.get("status") in STAT_OF:
                if not isinstance(eff.get("amount"), (int, float)) or eff["amount"] <= 0 or int(eff.get("turns", 0)) < 1:
                    errors.append(f"ability {aid}: {eff['status']} needs an amount above 0 and turns of 1 or more")
                from .combat import DAMAGE_TYPES
                for field_name, allowed in (("applies_to", SOURCES), ("delivery", DELIVERIES), ("types", DAMAGE_TYPES)):
                    values = eff.get(field_name, [])
                    if not isinstance(values, list) or any(v not in allowed for v in values):
                        errors.append(f"ability {aid}: {eff['status']} {field_name} must be a list from {', '.join(allowed)}")
                if "grow" in eff and (isinstance(eff["grow"], bool) or not isinstance(eff["grow"], (int, float)) or eff["grow"] <= 0
                                      or isinstance(eff.get("cap"), bool) or not isinstance(eff.get("cap"), (int, float)) or eff["cap"] < eff["amount"]):
                    errors.append(f"ability {aid}: grow is the amount a buff rises each turn, above 0, and needs a cap that is at least its amount")
    for gid, info in ((c.config.get("gear") or {}).get("categories") or {}).items():
        if info.get("delivery") not in (None, "melee", "ranged"):
            errors.append(f"gear category {gid}: delivery must be melee or ranged, not {info.get('delivery')}")
    for sid, sk in c.skills.items():
        if sk.get("ability") and sk["ability"] not in c.abilities:
            errors.append(f"skill {sid}: names an ability that does not exist: {sk['ability']}")
    for gid, g in w.get("gods", {}).items():
        if g.get("power", -1) < 0 or g.get("income", -1) < 0:
            errors.append(f"god {gid}: power and income must be zero or more")
        if not g.get("domain"):
            errors.append(f"god {gid}: needs a domain")

    from .progression import class_needs
    for cid, cls in c.classes.items():
        for required in class_needs(cls)[0]:
            if required not in c.classes:
                errors.append(f"class {cid}: prerequisite class does not exist: {required}")
    # class references in config and in the world's people must name classes that exist
    cfg, w = c.config, c.world or {}
    refs = []
    refs += [("economy.subsidy.classes", x) for x in cfg.get("economy", {}).get("subsidy", {}).get("classes", [])]
    refs += [("guild.training", x) for x in cfg.get("guild", {}).get("training", [])]
    refs += [("adventurers.classes", x) for x in (cfg.get("adventurers", {}).get("classes") or {})]
    refs += [("economy.wages", x) for x in (cfg.get("economy", {}).get("wages") or {})]
    refs += [("adventurers.noble_class", cfg.get("adventurers", {}).get("noble_class"))]
    refs += [("retirees.classes", x) for x in (cfg.get("retirees", {}).get("classes") or {}).values()]
    refs += [(f"world.npcs.{pid}", npc.get("class")) for pid, npc in (w.get("npcs") or {}).items()]
    refs += [(f"world.players.{pid}", pl.get("class", pl.get("cls"))) for pid, pl in (w.get("players") or {}).items()]
    for where, cls in refs:
        if cls is not None and cls not in c.classes:
            errors.append(f"{where} names a class that does not exist: {cls}")
    # the monsters.yaml and class checks follow
    from .monsters import problems as monster_problems
    errors.extend(monster_problems(c.monsters, c))
    return errors


FILES = ("config.yaml", "actions.yaml", "archetypes.yaml", "world.yaml", "classes.yaml", "skills.yaml",
         "recipes.yaml", "dungeons.yaml", "abilities.yaml", "monsters.yaml", "mutations.yaml", "wild.yaml", "spells.yaml")
OPTIONAL_FILES = ("places.yaml", "help.yaml", "gear.yaml", "quests.yaml")  # read when the folder has them: without one, the model that file drives is dormant


def _maker_place(config: dict, maker) -> dict:
    """Where a player does a maker's work: the kind of place that maker works at (config menu.maker_places), as `player_venue`. The CPU's `venue`
    is left alone, so where the simulation's people stand is unchanged."""
    place = ((config.get("menu") or {}).get("maker_places") or {}).get(maker)
    return {"player_venue": place} if place else {}


MENU_GROUPS = ("service", "work", "craft", "pack", "realm", "crime", "scholar", "fight", "npc", "other")


def _recipe_actions(recipes: dict, config: dict, gear: dict | None = None) -> dict:
    """Turn each recipe into the action that makes it: what the region must hold, and what it yields."""
    caps = config.get("gear", {}).get("ground_cap", {})
    actions = {}
    for rid, rec in recipes.items():
        category = config.get("gear", {}).get("categories", {}).get(rec.get("category")) or ((gear or {}).get("families") or {}).get(rec.get("category"), {})  # a recipe may make a family
        kind = category.get("kind", "weapon")
        requires = {"region": dict(rec.get("inputs", {}))}
        if "smith_level" in rec:
            requires["smith_level_min"] = rec["smith_level"]
        if "brews" in rec:  # a consumable (a potion, camp kit): made into the maker's own things, not gear
            actions[rid] = {
                "maker": rec.get("maker"),
                **({"help": rec["help"]} if "help" in rec else {}),
                "group": "craft", **_maker_place(config, rec.get("maker")),
                "label": rec.get("label", rid),
                "verb": rec.get("verb", ""),
                "tags": list(rec.get("tags", ["economy"])),
                "gains": {"wealth": rec.get("wealth", 1.2)},
                "risk": rec.get("risk", 0.1),
                "requires": requires,
                "effects": {
                    "region_consume": dict(rec.get("inputs", {})),
                    "brew": {"item": rec["brews"], "qty": rec.get("qty", 1)},
                    "earn": rec.get("price", 3),
                },
            }
            continue
        if kind in caps:
            requires["ground_gear_below"] = {kind: caps[kind]}  # no making into a glut
        actions[rid] = {
            "maker": rec.get("maker"),
            **({"help": rec["help"]} if "help" in rec else {}),
            "group": "craft", **_maker_place(config, rec.get("maker")),
            "label": rec.get("label", rid),
            "verb": rec.get("verb", ""),
            "tags": list(rec.get("tags", ["economy"])),
            "gains": {"wealth": rec.get("wealth", 1.2)},
            "risk": rec.get("risk", 0.1),
            "requires": requires,
            "effects": {
                "region_consume": dict(rec.get("inputs", {})),
                "forge": {"category": rec.get("category"), "material": rec.get("material"),
                          "names": list(rec.get("names", []))},
                "earn": rec.get("price", 3),  # the customers who buy what the maker makes pays for it
            },
        }
    return actions


def _flatten_skills(grouped: dict) -> dict:
    """skills.yaml groups skills under the class that can learn them. Flatten to one entry per skill."""
    return {sid: spec for group in (grouped or {}).values() for sid, spec in (group or {}).items()}


class _UniqueKeyLoader(yaml.SafeLoader):
    """A YAML loader that refuses a repeated key in one mapping. Plain YAML keeps the last copy and drops the rest
    without warning, so a duplicate skill or action would silently disappear."""


def _no_duplicate_keys(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise ValueError(f"duplicate key {key!r} at line {key_node.start_mark.line + 1}")
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicate_keys)


def _families(classes: dict, skills: dict) -> None:
    """Every class gets 'families': the families it names, plus the family of each class it requires (a required class
    passes its family down). 'family' is kept as the main one, for the code that reads one family. 'own_families' is the list the class names itself, before the inherited
    ones: the families a reclass into it adds legacy to, and whose legacy it counts (legacy.py)."""
    for cid, cls in classes.items():
        named = cls.get("family")
        names = [named] if isinstance(named, str) else list(named or [])
        cls["own_families"] = list(names)
        from .progression import class_needs
        for required in class_needs(cls)[0]:
            fam = classes.get(required, {}).get("family")
            if isinstance(fam, list):
                fam = fam[0] if fam else None
            if fam and fam not in names:
                names.append(fam)
        cls["families"] = names
        cls["family"] = names[0] if names else None


def parse_content(texts: dict[str, str]) -> Content:
    """Build validated content from the raw text of each file. Raises ValueError if it is inconsistent."""
    def read(name: str) -> dict:
        return yaml.load(texts[name], Loader=_UniqueKeyLoader)

    config = read("config.yaml")
    gear_vocabulary = read("gear.yaml") if texts.get("gear.yaml") else None
    from .gear import merge_types
    merge_types(config, gear_vocabulary)   # the types of gear.yaml join the categories of config.yaml
    from .gear import apply_drop_prices
    apply_drop_prices(config)              # what a hunt leaves is priced by its tier (config market.drop_price)
    actions = read("actions.yaml")
    archetypes = read("archetypes.yaml")
    for rid, action in _recipe_actions(read("recipes.yaml") or {}, config, gear_vocabulary).items():
        actions[rid] = action  # every recipe is an action its maker can take
        maker = archetypes.get(action["maker"], {})
        if rid not in maker.setdefault("actions", []):  # a recipe may already be listed on its archetype
            maker["actions"].append(rid)
    for entry in actions.values():
        entry.pop("maker", None)  # the maker is only bookkeeping for the archetype list
        if not entry.get("verb") and str(entry.get("label", "")).startswith("used "):
            entry["verb"] = "Use " + entry["label"][len("used "):]  # an ability's log label, "used X on {target}", is the button "Use X on {target}"

    monster_lines = (read("monsters.yaml") or {}).get("lines", {}) or {}
    skills = _flatten_skills(read("skills.yaml"))
    from .monsters import merge_into_skills
    merge_into_skills(monster_lines, skills)
    content = Content(
        config=config,
        actions=actions,
        archetypes=archetypes,
        world=read("world.yaml"),
        classes=read("classes.yaml"),
        skills=skills,
        dungeons=read("dungeons.yaml"),
        abilities=(read("abilities.yaml") or {}).get("abilities", {}),
        monsters=monster_lines,
        mutations=(read("mutations.yaml") or {}).get("mutations", {}) or {},
        wild=(read("wild.yaml") or {}).get("wild", {}) or {},
        spells=(read("spells.yaml") or {}).get("spells", {}) or {},
        places=read("places.yaml") if texts.get("places.yaml") else None,
        help=read("help.yaml") if texts.get("help.yaml") else None,
        quests=(read("quests.yaml") or {}).get("quests") if texts.get("quests.yaml") else None,
        system_quests=((read("quests.yaml") or {}).get("system") or None) if texts.get("quests.yaml") else None,
        gear=gear_vocabulary,
    )
    _families(content.classes, content.skills)
    for sid, spell in content.spells.items():  # a spell is cast like an ability: merged into the abilities
        if sid in content.abilities:
            raise ValueError(f"spell {sid} has the same id as an ability")
        content.abilities[sid] = {**spell, "id": sid, "spell": True}
    errors = validate_content(content)
    if errors:
        raise ValueError("Content has problems:\n  " + "\n  ".join(errors))
    return content


def load_content(directory: Path) -> Content:
    texts = {name: (directory / name).read_text(encoding="utf-8") for name in FILES}
    texts.update({name: (directory / name).read_text(encoding="utf-8") for name in OPTIONAL_FILES if (directory / name).exists()})
    return parse_content(texts)


def build_world(content: Content, seed: str) -> World:
    w = content.world
    factions = {
        fid: Faction(
            id=fid, name=f["name"], desired_score=f["desired_score"], tolerance=f["tolerance"],
            can_ally=f["can_ally"], leader_id=f["leader"], actions=list(f.get("actions", [])),
            human=f.get("human", True), reluctant=f.get("reluctant", False),
            dormant_cycles=f.get("dormant_cycles", 0),
        )
        for fid, f in w["factions"].items()
    }
    regions = {
        rid: Region(
            id=rid, name=r["name"], owner=r["owner"], stability=r["stability"],
            defense=r["defense"], neighbors=list(r["neighbors"]),
        )
        for rid, r in w["regions"].items()
    }
    npcs = {
        nid: NPC(
            id=nid, name=n["name"], faction=n.get("faction"), region=n["region"],
            archetype=n["archetype"], protected=n.get("protected", True),
            role=n.get("role", "member"), heir=n.get("heir", ""), hidden=n.get("hidden", False),
            power=n.get("power", 1.0),
            order_affinity=n.get("order_affinity", 50.0),
            base_power=n.get("power", 1.0), base_wealth=n.get("wealth", 0),
            wealth=n.get("wealth", 0), knowledge=n.get("knowledge", 0),
            tags=list(n.get("tags", [])), inventory=dict(n.get("inventory", {})),
            cls=n.get("class", "villager"), faith=n.get("faith", ""),
        )
        for nid, n in w["npcs"].items()
    }
    players = {
        pid: Player(
            id=pid, name=p["name"], region=p["region"], power=p.get("power", 1.0),
            wealth=p.get("wealth", 0), knowledge=p.get("knowledge", 0),
            inventory=dict(p.get("inventory", {})),
            cls=p.get("class", DEFAULT_CLASS), faith=p.get("faith", ""),
        )
        for pid, p in w["players"].items()
    }
    goddesses = {
        gid: Goddess(id=gid, name=g["name"], alignment=g["alignment"], power=g["power"])
        for gid, g in w.get("goddesses", {}).items()
    }
    gods = {
        gid: God(id=gid, name=g["name"], domain=g["domain"], power=g["power"], income=g["income"])
        for gid, g in w.get("gods", {}).items()
    }
    temples = {
        tid: Temple(id=tid, region=tp["region"], goddess=tp["goddess"])
        for tp in w.get("temples", []) for tid in [tp["id"]]
    }
    for f in factions.values():
        f.treasury = w["factions"][f.id].get("treasury", content.config["economy"]["treasury_start"])  # a faction may start richer
    for person in npcs.values():  # every human starts with enough coin to live on for a while
        faction = factions.get(person.faction)
        if faction is None or faction.human:
            person.wealth = max(person.wealth, content.config["economy"]["starting_coin"])
    world = World(seed=seed, factions=factions, regions=regions, npcs=npcs, players=players,
                  goddesses=goddesses, temples=temples, settings=content.config, content=content,
                  gods=gods)
    world.power_minted = sum(god.power for god in gods.values())  # the starting power is all minted here
    from . import names
    if names.person_config(content):  # townsfolk the world file stamped out ("Blacksmith 21 of Capital") get real names; authored ones stay
        stand_ins = sorted(n for n, p in npcs.items() if names.PLACEHOLDER.match(p.name))
        taken = names.taken_person_names(world) - {npcs[n].name.lower() for n in stand_ins}
        for nid in stand_ins:
            npcs[nid].name = names.name_person(world, content, nid, taken)
    from .population import new_commoner
    from .economy import generate as generate_map
    generate_map(world, content)
    from .shop import start_materials
    start_materials(world, content)  # the makers' starting material, a stopgap until the labour classes (docs/EQUIPMENT_G11.md, 10.4)
    from . import features
    world.features = features.build_features(world, content)  # named land from the terrain, before any settlement is named
    claimed = features.assign_features(world, content.places["features"]["reach"], [sorted(
        f"z{spot['at'][0]}-{spot['at'][1]}" for r in w["regions"].values() for spot in r.get("settlements", []))]) if world.features else {}
    from .model import Settlement
    settle_cfg = content.config["settlements"]
    for rid, r in w["regions"].items():
        world.regions[rid].capacity = r.get("capacity", 0)
        for n, spot in enumerate(r.get("settlements", [])):  # towns and villages stand on zones the region holds
            zone_id = f"z{spot['at'][0]}-{spot['at'][1]}"
            if world.zones[zone_id].region != rid:
                raise ValueError(f"settlement {spot['name']} is not on land held by region {rid}")
            name = spot["name"]
            if name == "auto":  # named from the feature beside it (Axis, Axis Town, Axisford); an authored name stays as written
                name = features.auto_settlement_name(world, content, rid, n, zone_id, features.taken_names(world, content, built=True),
                                                    claimed.get(zone_id, ""))
            sid = f"{rid}-{name.lower().replace(' ', '-')}"
            stats = settle_cfg[spot["kind"]]
            world.settlements[sid] = Settlement(id=sid, name=name, region=rid, kind=spot["kind"],
                                                zone=zone_id, capacity=stats["capacity"], defence=stats["defence"],
                                                purse=content.config["economy"]["purse_start"],
                                                governor=spot.get("governor", ""))
            world.zones[zone_id].settlement = spot["kind"]
            world.regions[rid].capacity += stats["capacity"]
        for k in range(r.get("commoners", 0)):
            new_commoner(world, content, rid, 0, k, level=content.config["population"]["commoner_level"])
    from .model import Guild
    for rid, r in w["regions"].items():  # every city keeps an adventurers' guild
        if any(s.region == rid and s.kind == "city" for s in world.settlements.values()):
            gid = f"guild-{rid}"
            world.guilds[gid] = Guild(id=gid, name=f"Adventurers' Guild of {r['name']}", region=rid,
                                      purse=content.config["guild"]["start_purse"])
    from .character import initialise
    for nid, n in w["npcs"].items():
        initialise(world.npcs[nid], content.classes[n.get("class", "villager")], world, content, n.get("level", 1))
    from .gear import make_item
    for nid, n in w["npcs"].items():
        for g in n.get("gear", []):  # starting gear is carried, not lying about
            make_item(world, n["region"], g["category"], g["material"], g["quality"], owner=nid)
    for pid, p in w["players"].items():
        initialise(world.players[pid], content.classes[p.get("class", DEFAULT_CLASS)], world, content,
                   p.get("level", 1))
    from .relations import pair_key
    for entry in w.get("initial_relations", []):
        a, b, value = entry[0], entry[1], entry[2]
        key = pair_key(a, b)
        world.relations[key] = float(value)
        if len(entry) > 3 and entry[3] == "fixed":
            world.fixed_relations.add(key)
    from .money import total_coin
    world.coin_minted = total_coin(world)  # the endowment: the only coin the world ever has or creates
    from .recruitment import seed as seed_adventurers
    seed_adventurers(world, content)  # the realm starts with enough adventurers to meet its ratio
    from .retirees import seed as seed_retirees
    seed_retirees(world, content)  # one retired master per class family, housed by the first guild
    from .retirees import seed_services
    seed_services(world, content)  # masters at every town's trainers' hall and an enchanter at each workshop (docs/SERVICES_G4.md)
    from .dungeon_ops import create_lair
    create_lair(world, content)  # the brood queen's lair is part of the world from the start
    from .placebuild import build_places
    build_places(world, content)  # sites, places, and who lives and works where (docs/LOCATION_MODEL.md, 4.3)
    from .work import open_day
    open_day(world, content)  # day 0's odd-jobs wage fund (later days are fixed on the slow tick)
    return world
