"""Character creation: every choice a CPU could make for a character, offered to a player.

options(content) returns the lists a creation screen needs. build(content, spec) makes the character from a spec and
reports how each class change carried the character's stats over. Nothing here plays a fight.

The spec (what the screen posts):
  {
    "name": "Your name",
    "classes": ["fighter", "warder"],   # the class sequence: the first is the starting class, each next one is a class
                                           # change (reclass); the last is the class the character ends in
    "level": 25,                           # the level reached in the final class (climbed by experience after each change)
    "skills": ["skill_id", ...],           # skills to learn beyond the ones the level and stats already earn
    "gear": [                              # one entry per gear slot filled
      {"slot": "right_hand", "category": "martial_weapon", "material": "mythril", "grade": "A",
       "enhancement": 3, "enchantment": {"option": "hardened", "tier": "A"}}   # enchantment optional
    ]
  }

Reclass: each change after the first is a class change with the carry-over share for that change number (see
progression.retained_share). build() returns a report: one entry per change with the share used.
"""
from __future__ import annotations

from .names import title_case
from .character import advance, initialise, xp_to_reach
from .gear import covers, family_of, hands_of, trained, trained_lines, enchant_lines, enchant_options_for, make_item  # noqa: F401
from .model import NPC
from .roster import canonical_class
from .progression import change_class, class_tree, prerequisites_met, retained_share
from .skills import learn, learnable, update_passives, weapon_line

GRADES = ("F", "E", "D", "C", "B", "A")
LEVEL_RANGE = (1, 100)
MAX_RECLASSES = 3


def options(content) -> dict:
    """Every choice the creation screen offers, read from the content."""
    gear = content.config["gear"]
    combat = sorted(c for c, spec in content.classes.items()  # every human caste, so a character can be built in any of them
                    if spec.get("caste") in ("combat", "noble", "laborer") and spec.get("tier", "basic") in ("basic", "advanced")
                    and not spec.get("special"))
    classes = []
    for cid in combat:
        spec = content.classes[cid]
        classes.append(class_info(content, cid))
    gear_by_class = {}
    for cid in combat:
        spec = content.classes[cid]
        slots = {}
        for slot in gear["slots"]:  # every slot can be filled; the class's own slots are marked as worn
            cats = [k for k, v in gear["categories"].items() if v["slot"] == slot]
            slots[slot] = {"worn_by_class": slot in spec.get("wear", ["right_hand", "torso"]),
                           "categories": [{"category": "none", "label": "None", "proficient": True, "forbidden": False}] + [{"category": k, "proficient": trained(content, spec, k),
                                           "forbidden": covers(content, spec.get("forbidden", []), k)} for k in cats]}
        gear_by_class[cid] = slots
    enchant = gear["enchantment"]
    return {
        "name": {"max_length": 40},
        "classes": classes,
        "families": class_families(content, _every_class(content)),
        "castes": class_castes(content, _every_class(content)),
        "class_info": {cid: class_info(content, cid) for cid in _every_class(content)},
        "level": {"min": LEVEL_RANGE[0], "max": LEVEL_RANGE[1]},
        "reclass": {"max": MAX_RECLASSES, "retained": [retained_share(content, n) for n in range(1, MAX_RECLASSES + 1)]},
        "gear": {
            "slots": list(gear["slots"]),
            "by_class": gear_by_class,
            "materials": list(gear["materials"]),
            "names": named_items(content),
            "grades": list(GRADES),
            "enhancement": {"min": 0, "max": gear["enhancement"]["max"]},
            "enchantments": {
                oid: {"label": spec["label"], "kinds": spec["kinds"], "rarity": spec["rarity"],
                      "description": spec.get("description", ""),
                      "lines": {t: enchant_lines(gear, oid, t) for t in gear["enchantment"]["tier_strength"]}}
                for oid, spec in enchant["options"].items()
            },
            "essence_grades": list(GRADES),
        },
        "abilities": {cid: {
            "learnable_at_level": sorted(
                [{"id": sid, "label": sk.get("label", sid), "level": sk.get("level", 1), "kind": sk.get("kind"),
                  "description": sk.get("description", ""), "choice": sk.get("choice")}
                 for sid, sk in content.skills.items() if sk.get("class") == cid],
                key=lambda s: (s["level"], s["id"]))
        } for cid in combat},
    }


def named_items(content) -> dict:
    """The names a recipe gives what it makes, by category and then material: {category: {material: [names]}}.
    A named item is made by its recipe, so a character can be given it by name."""
    out: dict = {}
    for action in content.actions.values():
        forge = action.get("effects", {}).get("forge")
        if forge and forge.get("names"):
            out.setdefault(forge["category"], {}).setdefault(forge["material"], [])
            for n in forge["names"]:
                if n not in out[forge["category"]][forge["material"]]:
                    out[forge["category"]][forge["material"]].append(n)
    return out


def class_info(content, cid: str) -> dict:
    """Everything the class screens show about one class: what it is, what it needs, how fast each stat grows in it,
    and every skill it teaches, with what each skill does."""
    from .codex import _effect_text, _prereq_text
    spec = content.classes[cid]
    rates = content.config["character"]["grade_rate"]
    grades = spec.get("grades", {})
    skills = sorted((sk for sk in content.skills.values() if sk.get("class") == cid),
                    key=lambda sk: (sk.get("level", 1), sk.get("label", "")))
    from .progression import class_needs
    parents = list(class_needs(spec)[0])
    return {
        "id": cid, "label": title_case(cid), "description": spec.get("description", ""),
        "tier": spec.get("tier", "basic"), "family": spec.get("family"), "caste": spec.get("caste"),
        "special": bool(spec.get("special")),
        "archetype": spec.get("archetype"),
        "wear": list(spec.get("wear", [])), "proficient": trained_lines(content, spec),
        "forbidden": list(spec.get("forbidden", [])),
        "parents": parents,
        "prerequisites": _prereq_text(content, spec.get("prerequisites") or {}, spec),
        "grades": {stat: {"grade": grades.get(stat, "F"), "per_level": rates.get(grades.get(stat, "F"), 0.0)}
                   for stat in ("STR", "DEX", "CON", "INT", "WIS", "CHA")},
        "skills": [{"id": sk.get("id") or next(k for k, v in content.skills.items() if v is sk),
                    "label": sk.get("label", ""), "level": sk.get("level", 1), "kind": sk.get("kind"),
                    "description": sk.get("description", ""), "choice": sk.get("choice"),
                    "kept": sk.get("role") == "core",  # a core skill works in every line (G13); the others grey out away from their line
                    "effects": _effect_text(sk["effect"]) if sk.get("effect") else []}
                   for sk in skills],
    }


START_LEVEL = 1   # a player's character begins at this level (session.create_character)
TIERS = ("basic", "advanced", "epic")
SHOW_ROYAL = True  # TESTING ONLY: list the special (royal) classes on the class screen too. Set False to hide them again.
CASTE_ORDER = ("combat", "noble", "laborer")


def _every_class(content) -> list[str]:
    """Every class a person can be at any tier: the human castes, without the special (royal) classes."""
    return sorted(c for c, spec in content.classes.items()
                  if spec.get("caste") in CASTE_ORDER and (SHOW_ROYAL or not spec.get("special")))


def class_castes(content, ids: list[str]) -> list[dict]:
    """The classes grouped by caste, then by family, then into a column per tier (basic, advanced, epic)."""
    out = []
    for caste in CASTE_ORDER:
        families: dict[str, dict] = {}
        for cid in ids:
            spec = content.classes[cid]
            if spec.get("caste") != caste:
                continue
            fam = spec.get("family") or caste
            tiers = families.setdefault(fam, {t: [] for t in TIERS})
            tiers[spec.get("tier", "basic")].append(cid)
        if not families:
            continue
        out.append({"caste": caste, "label": caste.title(),
                    "families": [{"family": fam, "label": title_case(fam),
                                  "tiers": {t: sorted(v, key=lambda c: c) for t, v in tiers.items()},
                                  "count": sum(len(v) for v in tiers.values())}
                                 for fam, tiers in sorted(families.items())]})
    return out


def class_families(content, ids: list[str]) -> list[dict]:
    """The classes grouped by family, each family as cascades: a basic class at the top, the classes that take it as a
    prerequisite beneath it, and so on. Every class appears under each class it can come from."""
    infos = {cid: class_info(content, cid) for cid in ids}

    def node(cid: str, depth: int, path: frozenset) -> dict:
        kids = [c for c in ids if cid in infos[c]["parents"] and c not in path and depth < 6]
        return {"id": cid, "label": infos[cid]["label"], "tier": infos[cid]["tier"],
                "children": [node(k, depth + 1, path | {cid}) for k in sorted(kids)]}

    families: dict[str, list] = {}
    for cid in ids:
        if not infos[cid]["parents"]:  # a class nothing leads to is the top of its own cascade
            fam = infos[cid]["family"] or infos[cid]["caste"] or "other"
            families.setdefault(fam, []).append(node(cid, 0, frozenset()))
    return [{"family": fam, "label": title_case(fam), "classes": sorted(roots, key=lambda n: n["label"])}
            for fam, roots in sorted(families.items())]


def _climb(world, content, person, level: int) -> None:
    """Climb a person by experience to the level, keeping their class."""
    cfg = content.config["character"]
    person.xp = max(person.xp, xp_to_reach(level, cfg))
    advance(person, content, world)


def build(content, spec: dict, seed: str = "creation"):
    """Make the character the spec describes in a new world. Returns (world, person, report). Raises ValueError on a
    bad spec."""
    from .content import build_world
    world = build_world(content, seed)
    person, report = make_into(world, content, spec, person_id="you", region="capital")
    return world, person, report


WEAPON_ORDER = ("martial_weapon", "light_weapon", "staff", "orb")  # the first one a class is proficient in is its starting weapon


def starting_kit(content, cls: str) -> list[dict]:
    """The basic kit a new character starts in, as gear entries for `_equip`: a grade E weapon of a category the class is
    proficient in, and grade E light armour, or a robe where the class may not wear light armour. It is iron where iron makes
    that kind of thing (focus gear is not made of iron, so a caster's staff is cut crystal) and wool for the armour. It
    matches what a new adventurer carries (config adventurers.gear), but follows the class's forbidden and proficient lists."""
    info = content.classes[cls]
    if "weapons" in info:
        return _kit_by_line(content, cls)
    forbidden, proficient = info.get("forbidden", []), info.get("proficient", [])
    materials = content.config["gear"]["materials"]
    categories = content.config["gear"]["categories"]
    kit = []
    allowed = [c for c in WEAPON_ORDER if c in categories and not covers(content, forbidden, c)]
    weapon = next((c for c in allowed if covers(content, proficient, c)), allowed[0] if allowed else None)  # a class with no weapon of its own carries a plain one, unskilled
    if weapon:
        kind = categories[weapon]["kind"]
        material = "iron" if kind in materials["iron"] else next(m for m in sorted(materials) if kind in materials[m] and not materials[m].get("drop") and not materials[m].get("relic"))
        kit.append({"category": weapon, "material": material, "grade": "E"})
    armour = "light_armour" if not covers(content, forbidden, "light_armour") else "robe"
    if armour in categories and not covers(content, forbidden, armour):
        kit.append({"category": armour, "material": "wool", "grade": "E"})
    return kit


def kit_label(content, item: dict) -> str:
    """A starting piece in words: its material and its type, as "Wool robe" or "Iron plate cuirass" (a type with no name of its own is its category's id)."""
    info = content.config["gear"]["categories"].get(item["category"], {})
    return f"{item['material'].title()} {(info.get('label') or item['category'].replace('_', ' ')).lower()}"


def _material_for(content, category: str) -> str:
    """Iron where iron makes that kind of thing (a focus is not made of iron, so a caster's staff is cut crystal)."""
    materials = content.config["gear"]["materials"]
    kind = content.config["gear"]["categories"][category]["kind"]
    return "iron" if kind in materials["iron"] else next(m for m in sorted(materials) if kind in materials[m] and not materials[m].get("drop") and not materials[m].get("relic"))


def kit_type(content, entry: str) -> str:
    """The type a `weapons` entry means in a kit: itself if it is a type, else its family's `kit` type."""
    if entry in content.config["gear"]["categories"]:
        return entry
    return content.gear["families"][entry]["kit"]


def _kit_by_line(content, cls: str) -> list[dict]:
    """The kit of a class with the proficiency fields (docs/EQUIPMENT_G11.md, 3.3): the first weapon of its `weapons` list (a family gives its `kit` type), the
    heaviest armour it is trained in up to light (a recruit does not start in plate), and what the skills it has at the start need that those do not give:
    a shield for a shield skill (the lightest the class is trained in), a focus for a focus skill. Grade E, in iron, gems or wool as the kind asks."""
    from .kitcheck import first_skills
    info = content.classes[cls]
    cats = content.config["gear"]["categories"]
    kit = []
    if info["weapons"]:
        weapon = kit_type(content, info["weapons"][0])
        kit.append({"category": weapon, "material": _material_for(content, weapon), "grade": "E"})
    armour = "light_armour" if info.get("armour", "clothing") != "clothing" else "robe"   # the torso piece of the heaviest weight up to light
    kit.append({"category": armour, "material": "wool", "grade": "E"})
    needs = {gear for _sid, gear, _level in first_skills(content, cls)}
    if "shield" in needs and info.get("shields"):
        order = ["light", "medium", "heavy"]
        weight = min(info["shields"], key=order.index)
        shield = next(t for t in sorted(cats) if cats[t].get("family") == "shield" and (cats[t].get("weight") or content.gear["families"]["shield"].get("weight")) == weight and t != "shield")
        kit.append({"category": shield, "material": "iron", "grade": "E"})
    if "focus" in needs and not any(cats[e["category"]]["kind"] == "focus" for e in kit):
        focus = next((kit_type(content, w) for w in info["weapons"] if cats.get(kit_type(content, w), {}).get("kind") == "focus"), None)
        if focus:
            kit.append({"category": focus, "material": _material_for(content, focus), "grade": "E"})
    return kit


def starting_classes(content) -> list[str]:
    """The classes a new player may begin as (config new_game.start_tier and start_castes): the classes of that tier in each of those castes, by name. A class of a higher tier
    is reached by training."""
    tier = content.config["new_game"]["start_tier"]
    castes = content.config["new_game"].get("start_castes") or ["combat"]
    return sorted(cid for cid, spec in content.classes.items()
                  if spec.get("caste") in castes and spec.get("tier", "basic") == tier and not spec.get("special"))


def starting_cards(content) -> dict:
    """What the create screen shows for each class a player may begin as: {"default", "classes": [card]}. A card is {"id", "label", "description", "tier",
    "family", "caste", "role" (the archetype's name), "wears": [what it wears well], "avoids": [what it cannot wear], "strengths": [its two best stats], "kit": [the
    pieces it starts in], "kit_detail": [{"label", "family", "hands", "trait"}], "abilities": [{"id", "label", "kind", "level", "description"}] (the class's own skills a level 3 character can have: a character has them from the start: no stat is needed), "default": bool}. Read from the content only; nothing is created."""
    from .names import upfirst
    cfg = content.config["new_game"]
    cards = []
    for cid in starting_classes(content):
        info = class_info(content, cid)
        spec = content.classes[cid]
        grades = sorted(info["grades"].items(), key=lambda kv: (-kv[1]["per_level"], kv[0]))
        kit = [kit_label(content, item) for item in starting_kit(content, cid)]
        families = (getattr(content, "gear", None) or {}).get("families", {})
        kit_detail = [{"label": kit_label(content, item),
                       "family": families.get(family_of(content, item["category"]), {}).get("label", ""),
                       "hands": hands_of(content, item["category"]), "trait": cats[item["category"]].get("trait", "")}
                      for item in starting_kit(content, cid) for cats in [content.config["gear"]["categories"]]]
        abilities = []
        for skill in info["skills"]:
            if skill["level"] <= START_LEVEL:
                abilities.append({"id": skill["id"], "label": skill["label"], "kind": skill["kind"], "level": skill["level"],
                                  "description": skill["description"], "needs": weapon_line(content, skill["id"])})
        from .playerview import class_growth
        cards.append({"id": cid, "label": info["label"], "description": info["description"], "tier": info["tier"], "family": info["family"], "caste": info["caste"],
                      "role": upfirst((spec.get("archetype") or "").replace("_", " ")), "wears": list(info["proficient"]),
                      "avoids": [c.replace("_", " ") for c in info["forbidden"]], "strengths": [stat for stat, _ in grades[:2]], "growth": class_growth(content, cid), "kit": kit, "kit_detail": kit_detail,
                      "abilities": abilities, "default": cid == cfg["start_class"], "tree": class_tree(content, cid)})
    gear_cfg = content.config["gear"]
    untrained = (f"Anything else can be used, but a weapon you are not trained in counts for {round(gear_cfg['unskilled_weapon'] * 100)} percent of its worth "
                 f"and armour for {round(gear_cfg['unskilled_armour'] * 100)} percent.")
    from . import monster_player
    return {"default": cfg["start_class"], "classes": cards, "untrained": untrained, "monsters": monster_player.cards(content)}   # a player may also begin as a monster (monster_player.py)


def next_character_id(world, player_id: str) -> str:
    """An id for a player's new character that no person has had or ever will. The number is the count of people the world
    holds, as it always was, but never less than the counter: a count can fall (raiders scatter out of world.npcs), a counter
    cannot. So ids only ever rise, and a new character never meets a dead one's id (docs/LOCATION_MODEL.md, 14.13)."""
    n = max(len(world.dead) + len(world.npcs), world.next_character)
    while any(f"{player_id}-character-{n}" in group for group in (world.npcs, world.dead, world.scattered)):
        n += 1
    world.next_character = n + 1
    return f"{player_id}-character-{n}"


def make_into(world, content, spec: dict, person_id: str, region: str, faction: str = "crown",
              player_id: str = ""):
    """Add the character the spec describes to a world that already exists, in a region, under a person id. A player's
    character carries their player_id and is controlled by them (NPC.controlled_by). Returns (person, report). Raises
    ValueError on a bad spec, a taken id or an unknown region."""
    classes = [canonical_class(c, content) for c in (spec.get("classes") or [])]
    if not classes or any(c not in content.classes for c in classes):
        raise ValueError("the class sequence must name real classes")
    if len(classes) - 1 > MAX_RECLASSES:
        raise ValueError(f"at most {MAX_RECLASSES} class changes are allowed")
    level = int(spec.get("level", LEVEL_RANGE[0]))
    if not LEVEL_RANGE[0] <= level <= LEVEL_RANGE[1]:
        raise ValueError(f"level must be between {LEVEL_RANGE[0]} and {LEVEL_RANGE[1]}")
    if person_id in world.npcs or person_id in world.dead or person_id in world.scattered:
        raise ValueError(f"{person_id} is already in the world")  # the dead and the scattered still hold their ids
    if region not in world.regions:
        raise ValueError(f"there is no region called {region}")
    name = str(spec.get("name") or "Adventurer")[:40]
    person = NPC(id=person_id, name=name, faction=faction, region=region, archetype=content.classes[classes[0]].get(
        "archetype", "guard"), protected=False, cls=classes[0], controlled_by=player_id)
    world.npcs[person.id] = person
    initialise(person, content.classes[classes[0]], world, content, level)
    report = []
    for number, cls in enumerate(classes[1:], start=1):
        share = retained_share(content, number)
        missing = prerequisites_met(world, person, cls)
        change_class(world, content, person, cls, 0)
        _climb(world, content, person, level)
        report.append({"change": number, "to": cls, "retained": share,
                       "prerequisites": "met" if missing is None else missing})
    _climb(world, content, person, level)
    for sid in spec.get("skills", []):
        if sid in learnable(content, person, sid, world) or sid in person.skills:
            if sid not in person.skills:
                person.skills.append(sid)
    learn(world, person, content)
    _equip(world, content, person, spec.get("gear", []))
    update_passives(world, content, 0)
    from .locations import arrive
    arrive(world, content, person)  # a player's character appears in the arrival place at once (docs/LOCATION_MODEL.md, 6.4)
    return person, report


def _equip(world, content, person, entries: list) -> None:
    """Make each piece of gear the spec names, with its grade, enhancement and enchantment, and wear it."""
    gear_cfg = content.config["gear"]
    chosen = [e["category"] for e in entries if e.get("category") in gear_cfg["categories"]]
    two = next((c for c in chosen if int(gear_cfg["categories"][c].get("hands", 1)) >= 2), None)
    left = next((c for c in chosen if gear_cfg["categories"][c]["slot"] == "left_hand"), None)
    if two and left:   # the hands rule (docs/EQUIPMENT_G11.md, 3.2): a two-hander leaves no hand for a shield, an orb or an off-hand weapon
        raise ValueError(f"the {two.replace('_', ' ')} takes both hands: there is no hand free for the {left.replace('_', ' ')}")
    for entry in entries:
        category = entry["category"]
        if category in ("none", "", None):  # nothing in this slot
            continue
        if category not in gear_cfg["categories"]:
            raise ValueError(f"unknown gear category {category}")
        if gear_cfg["categories"][category]["slot"] != entry.get("slot", gear_cfg["categories"][category]["slot"]):
            raise ValueError(f"{category} does not go in {entry.get('slot')}")
        if covers(content, content.classes[person.cls].get("forbidden", []), category):  # every class can use every slot; only forbidden kinds are barred
            raise ValueError(f"a {person.cls.replace('_', ' ')} cannot wear {category.replace('_', ' ')}")
        material = entry.get("material", "iron")
        grade = entry.get("grade", "D")
        if grade not in GRADES:
            raise ValueError(f"unknown grade {grade}")
        item = make_item(world, person.region, category, material, grade, owner=person.id)
        item.enhancement = max(0, min(int(entry.get("enhancement", 0)), gear_cfg["enhancement"]["max"]))
        name = entry.get("name") or ""
        if name:
            allowed = named_items(content).get(category, {}).get(material, [])
            if name not in allowed:
                raise ValueError(f"{name} is not made from {material} {category.replace('_', ' ')}")
            item.name = name
        enchant = entry.get("enchantment")
        if enchant:
            option = enchant["option"]
            if option not in enchant_options_for(content, item):
                raise ValueError(f"{option} cannot go on this gear")
            item.enchantment = option
            item.enchant_tier = enchant.get("tier", "F")
            item.enchant_name = gear_cfg["enchantment"]["options"][option]["label"]
