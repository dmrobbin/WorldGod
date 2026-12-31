"""Gear: what people wear and carry, bound by their class.

Every item has a category (its kind of gear, such as martial_weapon or heavy_armour), a slot where it is
worn, a material, and a quality grade (F to A). A category decides the slot and whether the item counts as
a weapon, armour, a focus for magic, or a trinket.

Classes are bound to gear the way they are in DnD: each class has proficiencies, which it uses at full
effect, and forbidden categories, which it cannot wear at all. Anything else it can wear, but unskilled, so
it counts for less.

An item is worn by one person or lies on the ground of a region. When its wearer falls, it lies where they
fell until someone takes it up or a smith buys it. Gear does not wear out.
"""
from __future__ import annotations

import copy
import random

from .model import GEAR_EPOCH, Gear

KINDS = ("weapon", "armor")          # the broad groups the smiths and the ground stock count
DEFAULT_CATEGORY = {"weapon": "martial_weapon", "armor": "heavy_armour"}
GRADES = "FEDCBA"
DEFAULT_WEAR = ["right_hand", "torso"]


def resolve_category(name: str) -> str:
    """A bare 'weapon' or 'armor' means the default category of that kind."""
    return DEFAULT_CATEGORY.get(name, name)


def category_info(content, category: str) -> dict:
    return content.config["gear"]["categories"][category]


def family_of(content, category: str) -> str:
    """The family a category belongs to (gear.yaml `families`), or '' for content from before families existed."""
    return content.config["gear"]["categories"].get(category, {}).get("family", "")


def weight_of(content, category: str) -> str:
    """The armour weight of a category (clothing, light, medium or heavy): its own `weight`, else its family's. '' for anything that is not armour."""
    info = content.config["gear"]["categories"].get(category, {})
    if info.get("weight"):
        return info["weight"]
    families = (getattr(content, "gear", None) or {}).get("families", {})
    return families.get(info.get("family", ""), {}).get("weight", "")


def hands_of(content, category: str) -> int:
    """How many hands an item of this category takes: 1 (default) or 2."""
    return int(content.config["gear"]["categories"].get(category, {}).get("hands", 1))


# The fight traits a type of gear can carry in its `effect` (docs/EQUIPMENT_G11.md, 3.1 and T8), beside the older keys combat.gear_effect reads:
#   hit            added to the chance to hit (0.05 is 5 points)
#   speed          added to speed
#   armour_pierce  the share of the target's armour a physical blow ignores
#   first_strike   acts before everyone in round 1
#   double_strike  the share of a basic blow the second of two strikes does (a basic blow strikes twice)
#   cleave         the share of a landed basic blow that a second foe takes
#   ignore_guard   blows ignore a guard's cover and a taunt (they may pick any foe)
#   ignore_block   blows ignore a shield's block
#   disarm_on_hit  chance a landed blow weakens the target for a turn
#   offhand_share  (an off-hand weapon) the share of its value added to the basic blow
TRAIT_KEYS = ("hit", "speed", "armour_pierce", "first_strike", "double_strike", "cleave", "ignore_guard", "ignore_block", "disarm_on_hit", "offhand_share")


def lore_factor(world, person, item) -> float:
    """What a weapon's own trait is worth to its holder: 1 and a share more for a passive `weapon_lore` (the Blademaster's Weapon Lore: the trait 50% stronger). Only the piece in the right
    hand, and only the trait of its type, not what an enchantment adds. Exactly 1.0 for everyone who holds none."""
    if item.slot != "right_hand" or item.kind != "weapon":
        return 1.0
    from .skills import passive_total
    share = passive_total(world, person, "weapon_lore")
    return 1.0 + share if share else 1.0


# --- relics: the blessed weapons (gear.yaml `relics`) ---------------------------------------------------------------------------------------
# A relic is a piece of its type in every rule; only its effect, its trait and the damage types it adds its value to are its own. These four read a piece's
# own numbers whichever it is, so every reader of a type's effect asks them rather than the category.

def relics(content) -> dict:
    """The blessed weapons of the content (gear.yaml `relics`), by id; empty for content with none."""
    return (getattr(content, "gear", None) or {}).get("relics") or {}


def relic_spec(content, item) -> dict:
    """The relic entry a piece is, or {} for ordinary gear (and for a piece from a save made before relics, which reads the class default)."""
    rid = getattr(item, "relic", "")
    return relics(content).get(rid, {}) if rid else {}


def type_effect(content, item) -> dict:
    """What the piece itself does while worn: a relic's own effect, else its type's (gear.yaml `effect`). Not its enchantment."""
    spec = relic_spec(content, item)
    if spec:
        return spec.get("effect") or {}
    return content.config["gear"]["categories"][item.category].get("effect") or {}


def type_trait(content, item) -> str:
    """The line a player reads for what the piece does: a relic's own trait, else its type's."""
    spec = relic_spec(content, item)
    if spec:
        return spec.get("trait", "")
    return content.config["gear"]["categories"].get(item.category, {}).get("trait", "")


def type_ability_types(content, item) -> list:
    """The damage types the piece adds its value to: a relic's own, else its type's (config gear.ability_types)."""
    spec = relic_spec(content, item)
    if spec and spec.get("ability_types"):
        return list(spec["ability_types"])
    return list(content.config["gear"]["ability_types"].get(item.category, []))


def relic_material(config: dict, material: str) -> bool:
    """Whether a material is a goddess's own (config `relic: true`): only relics are made of it, so no smith, chest, prize or starting kit uses it."""
    return bool(config["gear"]["materials"].get(material, {}).get("relic"))


def relic_problems(content) -> list[str]:
    """What is wrong with gear.yaml `relics`, as readable lines: each names a weapon type, a relic material, a goddess, damage types and the lines a player reads."""
    from .combat import DAMAGE_TYPES, gear_effect_keys
    cats = content.config["gear"]["categories"]
    goddesses = (getattr(content, "world", None) or {}).get("goddesses") or {}
    errors = []
    read = gear_effect_keys()
    for rid, r in relics(content).items():
        where = f"gear.yaml relic {rid}"
        if not r.get("name"):
            errors.append(f"{where}: needs a name")
        t = r.get("type")
        if t not in cats or cats[t].get("kind") != "weapon":
            errors.append(f"{where}: type {t!r} is not a type of weapon")
        if not relic_material(content.config, r.get("material", "")):
            errors.append(f"{where}: material {r.get('material')!r} is not a material marked relic in config.yaml")
        elif t in cats and not can_make(content, r["material"], t):
            errors.append(f"{where}: {r['material']} does not make a {t}")
        if goddesses and r.get("goddess") not in goddesses:
            errors.append(f"{where}: goddess {r.get('goddess')!r} is not a goddess of the world")
        bad = [d for d in r.get("ability_types") or [] if d not in DAMAGE_TYPES]
        if bad:
            errors.append(f"{where}: ability_types names {bad}, which are not damage types")
        if not isinstance(r.get("effect"), dict) or not r.get("trait") or not r.get("edict"):
            errors.append(f"{where}: needs an effect, a trait and an edict")
        bad = sorted(k for k in (r.get("effect") or {}) if k not in read) if isinstance(r.get("effect"), dict) else []
        if bad:
            errors.append(f"{where}: effect names {bad}, which no fight reads")
    return errors


def make_relic(world, relic_id: str, region_id: str, owner: str | None = None) -> Gear:
    """Bring a relic into the world: a grade A piece of its type and material, called by its name. There is only ever one of each; ValueError if it is unknown or
    already in the world (a relic that is lost to a fall lies on the ground and is still in the world)."""
    spec = relics(world.content).get(relic_id)
    if spec is None:
        raise ValueError(f"no relic called {relic_id!r}")
    held = next((g for g in world.gear.values() if getattr(g, "relic", "") == relic_id), None)
    if held is not None:
        raise ValueError(f"{spec['name']} is already in the world ({'held by ' + held.owner if held.owner else 'lying in ' + held.region})")
    item = make_item(world, region_id, spec["type"], spec["material"], "A", owner=owner, name=spec["name"])
    item.relic = relic_id
    return item


def give_relic(world, content, person_id: str, relic_id: str) -> list:
    """An admin's instant (cycle.apply_instant, kind "relic"): the relic appears in the person's pack, where they stand. Returns the events it made; ValueError if it
    cannot (no such person, no such relic, or it is already in the world)."""
    from .model import Event
    person = world.npcs.get(person_id)
    if person is None:
        raise ValueError(f"no one called {person_id!r}")
    item = make_relic(world, relic_id, person.region, owner=person.id)
    item.stowed = True   # in the pack: the player chooses to take it up
    event = Event(cycle=world.cycle, kind="relic", text=f"{person.name} finds {item.name} in their pack.", actor=person.id)
    world.events.append(event)
    return [event]


def adopt_relics(world, content) -> None:
    """A world carries its own content: give it the relics and the relic materials of the current content (a world saved before them has none). Idempotent; what
    the carried content already has is not touched."""
    if content is None or getattr(world.content, "gear", None) is None:
        return
    mine = world.content.config["gear"]["materials"]
    for mid, m in content.config["gear"]["materials"].items():
        if m.get("relic") and mid not in mine:
            mine[mid] = copy.deepcopy(m)
    have = world.content.gear.setdefault("relics", {})
    for rid, r in relics(content).items():
        if rid not in have:
            have[rid] = copy.deepcopy(r)


def trait_totals(world, person) -> dict:
    """The traits (TRAIT_KEYS) of everything the person wears, summed: from each piece's type (a relic's own) and its enchantment. Empty for gear with none."""
    total: dict = {}
    for item in worn_items(world, person.id):
        sources = [type_effect(world.content, item)]
        if item.enchantment:
            sources.append(enchant_effects(world, item))
        lore = lore_factor(world, person, item)
        for n, source in enumerate(sources):
            for key in TRAIT_KEYS:
                if key in source:
                    total[key] = total.get(key, 0.0) + (source[key] * lore if n == 0 and lore != 1.0 else source[key])
    return total


TYPE_FIELDS = ("family", "slot", "kind", "hands", "scale", "delivery", "effect", "names", "trait", "weight", "bonus_stat", "bonus_scale", "label", "slots")
MAGIC_TYPES = ["fire", "ice", "lightning", "arcane", "void", "force", "radiant", "necrotic", "psychic"]   # what a focus adds its value to
PHYSICAL_TYPES = ["slashing", "piercing", "bludgeoning"]


def merge_types(config: dict, gear: dict | None) -> None:
    """Add the types of gear.yaml to the gear config's categories (and weapon stats, damage types and ability types), so the engine sees one list. The nineteen
    original categories stay in config.yaml; `gear["core"]` remembers which they are. A type may not reuse a category's id."""
    if not gear:
        return
    cfg = config["gear"]
    cats = cfg["categories"]
    gear["core"] = list(cats)
    for tid, t in (gear.get("types") or {}).items():
        if tid in cats:
            raise ValueError(f"gear type {tid} has the same id as a gear category in config.yaml")
        cats[tid] = {k: (list(t[k]) if isinstance(t[k], list) else dict(t[k]) if isinstance(t[k], dict) else t[k]) for k in TYPE_FIELDS if k in t}
        if t.get("stat"):
            cfg["weapon_stats"][tid] = list(t["stat"])
        if t.get("damage"):
            cfg["weapon_damage"][tid] = t["damage"]
        spec = t.get("ability_types")
        if spec == "magic+bludgeoning":
            cfg["ability_types"][tid] = MAGIC_TYPES + ["bludgeoning"]
        elif spec:
            cfg["ability_types"][tid] = list(spec)
        elif t.get("kind") == "focus":
            cfg["ability_types"][tid] = list(MAGIC_TYPES)
        elif t.get("damage"):
            cfg["ability_types"][tid] = [t["damage"]]


def fit_slots(content, category: str) -> list[str]:
    """The slots a piece of this category may be worn in: its `slots` (a ring or a bracelet fits either ring slot), else its one slot."""
    info = content.config["gear"]["categories"].get(category, {})
    return list(info.get("slots") or [info.get("slot")])


def fit_slot(world, person, item: Gear) -> str:
    """The slot this piece goes in when the person puts it on. A piece with one slot goes in it. A piece that fits several goes in the first that is free
    (its own slot first), and when none is free it takes the place of the lesser of the pieces worn there."""
    slots = fit_slots(world.content, item.category)
    if len(slots) < 2:
        return item.slot
    order = [item.slot] + [s for s in slots if s != item.slot] if item.slot in slots else slots
    taken = {s: worn(world, person.id, s) for s in order}
    for s in order:
        if taken[s] is None or taken[s].id == item.id:
            return s
    return min(order, key=lambda s: (value(world, taken[s]), order.index(s)))


def slot_refusal(world, person, item, slot: str) -> str:
    """Why a piece cannot be worn in the slot the player named, or ''. Only a piece that fits several slots (a ring or a bracelet: either ring slot) may be put
    where the player says; any other slot, or a piece with just one, is refused."""
    if item is None:
        return "that piece is not here"
    fits = fit_slots(world.content, item.category)
    if slot in fits:
        return ""
    name = label(item)
    where = slot.replace("_", " ")
    if len(fits) < 2:
        return f"{name} is worn in the {fits[0].replace('_', ' ')} slot only, not the {where}"
    return f"{name} can be worn in {' or '.join(s.replace('_', ' ') for s in fits)}, not the {where}"


def adopt_names(world, content) -> None:
    """Bring a carried world's gear types up to the current names and traits (docs/EQUIPMENT_FULL_LIST.md, E7). A save keeps the ids it has, so every piece still
    loads; the types it carries gain the label, trait, effect and slots the current content gives them, the new types are added, and a piece takes the
    type's name. Idempotent: a world that already has them is not touched."""
    cur = (getattr(content, "gear", None) or {}) if content is not None else {}
    mine = world.content.config["gear"]["categories"]
    theirs = ((content.config.get("gear") or {}).get("categories") or {}) if content is not None else {}   # content without a gear section has nothing to adopt
    changed = set()
    for cid, info in theirs.items():
        if not info.get("label") or cid not in mine or mine[cid].get("label") == info["label"]:
            continue
        for key in ("label", "names", "trait", "effect", "slots", "bonus_stat"):
            if key in info:
                mine[cid][key] = list(info[key]) if isinstance(info[key], list) else dict(info[key]) if isinstance(info[key], dict) else info[key]
            else:
                mine[cid].pop(key, None)
        changed.add(cid)
    for cid, info in theirs.items():   # the types the content has added since
        if info.get("label") and cid not in mine:
            mine[cid] = copy.deepcopy(info)
    if cur.get("variants") and getattr(world.content, "gear", None) is not None:
        world.content.gear["variants"] = copy.deepcopy(cur["variants"])
    for item in world.gear.values():
        if item.category in changed:
            item.name = mine[item.category]["label"]


VALUE_KINDS = ("weapon", "armor", "focus", "trinket")
TIERS = "FEDCBA"


def apply_drop_prices(config: dict) -> None:
    """Price every drop (a material with `drop: true`): its best base value x its tier's step x the market's drop factor (config market.drop_price). The
    price is written into market.base_prices, so the market, the guild and the board see it as any other material's."""
    spec = (config.get("market") or {}).get("drop_price")
    if not spec:
        return
    prices = config["market"]["base_prices"]
    for mid, m in config["gear"]["materials"].items():
        if m.get("drop"):
            best = max([m.get(k, 0) for k in VALUE_KINDS] or [0])
            prices[mid] = round(best * spec["tier_step"].get(m.get("tier"), 0) * spec["factor"], 2)


def can_make(content, material: str, category: str) -> bool:
    """Whether a material may be worked into this type: its `makes` names the type, its family, a recipe group (a type's variants) or its slot."""
    m = content.config["gear"]["materials"].get(material, {})
    info = content.config["gear"]["categories"].get(category, {})
    groups = (getattr(content, "gear", None) or {}).get("variants") or {}
    return any(e == category or e == info.get("family") or e == info.get("slot") or category in groups.get(e, ()) for e in m.get("makes") or ())


def material_problems(content) -> list[str]:
    """What is wrong with the materials of gear.materials, as readable lines: every one has a tier and numbers, every `makes` names something real, and every
    drop makes something and has a price."""
    cfg = content.config["gear"]
    cats = cfg["categories"]
    families = (getattr(content, "gear", None) or {}).get("families") or {}
    groups = (getattr(content, "gear", None) or {}).get("variants") or {}
    slots = set(cfg["slots"])
    prices = content.config["market"]["base_prices"]
    errors = []
    for mid, m in cfg["materials"].items():
        if m.get("tier") not in tuple(TIERS):
            errors.append(f"gear material {mid}: needs a tier, one of {', '.join(TIERS)}")
        values = {k: m[k] for k in VALUE_KINDS if k in m}
        if not values or any(not isinstance(v, (int, float)) or v <= 0 for v in values.values()):
            errors.append(f"gear material {mid}: needs a base value above zero for each kind it makes")
        for e in m.get("makes") or []:
            if e not in cats and e not in families and e not in groups and e not in slots:
                errors.append(f"gear material {mid}: makes {e!r}, which is not a type, a family, a recipe group or a slot")
        if m.get("drop"):
            if not any(can_make(content, mid, c) and cats[c]["kind"] in values for c in cats):
                errors.append(f"gear material {mid}: a drop must make something (its kinds and its `makes` meet no type)")
            if not prices.get(mid, 0) > 0:
                errors.append(f"gear material {mid}: a drop needs a price above zero (market.drop_price)")
    from .shop import types_of
    used = set()
    for aid, action in content.actions.items():   # a recipe that works a drop may make only what the drop makes, in a kind it has a value for
        forge = action.get("effects", {}).get("forge")
        m = cfg["materials"].get((forge or {}).get("material"))
        if not forge or not m or not m.get("drop"):
            continue
        used.add(forge["material"])
        for t in types_of(content, forge["category"]):
            if t not in cats or not can_make(content, forge["material"], t) or cats[t]["kind"] not in m:
                errors.append(f"recipe {aid}: makes {t!r} of {forge['material']}, which that material does not make")
    for mid, m in cfg["materials"].items():
        if m.get("drop") and mid not in used:
            errors.append(f"gear material {mid}: a drop that no recipe works")
    return errors


def types_of_family(content, family: str) -> list[str]:
    """The ids of every category (type) in a family, in a fixed order: the recipe that makes a family picks one of these."""
    return sorted(cid for cid, info in content.config["gear"]["categories"].items() if info.get("family") == family)


def worn_two_hander(world, person_id: str) -> Gear | None:
    """The worn right-hand piece that takes both hands, if there is one."""
    item = worn(world, person_id, "right_hand")
    return item if item is not None and hands_of(world.content, item.category) >= 2 else None


def hands_blocked(world, person, item: Gear) -> str:
    """Why this piece cannot be put on for the hands it needs, or '': a left-hand piece while a two-hander is worn ("Your hands are full with the
    greatsword"). Putting a two-hander on is allowed: it puts the left-hand piece away (equip_piece)."""
    if item.slot == "left_hand":
        two = worn_two_hander(world, person.id)
        if two is not None and two.id != item.id:
            return f"Your hands are full with the {label(two)}. Take it off first."
    return ""


def weight_penalty(world, person) -> tuple[float, float]:
    """(dodge, speed) the armour weights cost the person: each worn piece pays its weight's figure times its slot's share, so a full set pays the whole
    figure and one heavy helm a little. Proficiency does not matter: nobody wears plate to dance. Zero until T8 sets the numbers."""
    gear_cfg = getattr(world.content, "gear", None)
    if not gear_cfg:
        return 0.0, 0.0
    weights, shares = gear_cfg.get("weights") or {}, gear_cfg.get("slot_shares") or {}
    if not any(w.get("dodge") or w.get("speed") for w in weights.values()):
        return 0.0, 0.0
    dodge = speed = 0.0
    for item in worn_items(world, person.id):
        share = shares.get(item.slot)
        weight = weights.get(weight_of(world.content, item.category)) if share else None
        if weight is not None:
            dodge += share * weight.get("dodge", 0.0)
            speed += share * weight.get("speed", 0.0)
    return dodge, speed


def covers(content, ids, category: str) -> bool:
    """Whether a list of ids (a class's `proficient` or `forbidden`) names the category: either exactly, or by the family it belongs to."""
    return category in ids or family_of(content, category) in ids


# --- what a skill asks of the weapon in hand (`requires_weapon`, docs/EQUIPMENT_G11.md 3.6) --------------------------------------

WEAPON_WORDS = ("unarmed", "melee", "ranged")   # the ids a tag may use besides a family or a type


def delivery_of(content, category: str) -> str:
    """How a blow of this kind of gear reaches its target (config `delivery`, else a focus is ranged and anything else melee)."""
    info = content.config["gear"]["categories"].get(category, {})
    return info.get("delivery") or ("ranged" if info.get("kind") == "focus" else "melee")


def weapon_matches(content, ids, category: str | None) -> bool:
    """Whether a main hand holding `category` (None: nothing) is one a tag's ids name. An id is a family or an exact type, or `unarmed` (nothing in
    the hand), `melee` or `ranged` (the weapon's delivery; a bare hand is melee)."""
    for wid in ids:
        if wid == "unarmed":
            if category is None:
                return True
        elif wid == "melee":
            if category is None or delivery_of(content, category) == "melee":
                return True
        elif wid == "ranged":
            if category is not None and delivery_of(content, category) == "ranged":
                return True
        elif category is not None and (wid == category or wid == family_of(content, category)):
            return True
    return False


def weapon_met(world, person, ids) -> bool:
    """Whether the main-hand weapon person holds meets a skill's `requires_weapon`. No ids: nothing is asked."""
    if not ids:
        return True
    item = worn(world, person.id, "right_hand")
    return weapon_matches(world.content, ids, item.category if item is not None else None)


def needs_words(content, wid: str) -> str:
    """One id of a tag as the words after "Needs": 'a polearm', 'a ranged weapon', 'empty hands'."""
    if wid == "unarmed":
        return "empty hands"
    if wid in ("melee", "ranged"):
        return f"a {wid} weapon"
    cat = content.config["gear"]["categories"].get(wid, {})
    fam = ((getattr(content, "gear", None) or {}).get("families") or {}).get(wid, {})
    return cat.get("needs") or fam.get("needs") or "a " + wid.replace("_", " ")


def needs_line(content, ids) -> str:
    """The line a skill's description carries for a weapon tag: "Needs a polearm." or "Needs a sword or an axe." ('' for no tag)."""
    ids = list(ids)
    martial = ["light_martial", "medium_martial", "heavy_martial"]
    words = []
    for wid in ids:   # the three martial families together are "a martial weapon"
        if wid in martial and all(m in ids for m in martial):
            if wid == martial[0]:
                words.append("a martial weapon")
        else:
            words.append(needs_words(content, wid))
    return "Needs " + " or ".join(words) + "." if words else ""


def vocabulary_problems(content) -> list[str]:
    """What is wrong with gear.yaml and the categories and classes that use it, as readable lines. Empty means it is consistent (and for content with no
    gear.yaml, nothing is asked)."""
    gear = getattr(content, "gear", None)
    if gear is None:
        return []
    errors = []
    cats = content.config["gear"]["categories"]
    families, weights = gear.get("families") or {}, gear.get("weights") or {}
    for fid, fam in families.items():
        if fam.get("kind") not in ("weapon", "focus", "armor", "trinket"):
            errors.append(f"gear.yaml: family {fid} needs a kind (weapon, focus, armor or trinket)")
        if fam.get("weight") and fam["weight"] not in weights:
            errors.append(f"gear.yaml: family {fid} names the weight {fam['weight']!r}, which is not one of the weights")
    shares = gear.get("slot_shares") or {}
    if any(slot not in content.config["gear"]["slots"] or not isinstance(n, (int, float)) for slot, n in shares.items()):
        errors.append("gear.yaml: slot_shares must be numbers for slots of the gear config")
    for wid, w in weights.items():
        for key in ("armour_scale", "dodge", "speed"):
            if not isinstance(w.get(key), (int, float)):
                errors.append(f"gear.yaml: weight {wid} needs a number for {key}")
    for cid, info in cats.items():
        if info.get("family") not in families:
            errors.append(f"gear category {cid}: family {info.get('family')!r} is not in gear.yaml families")
            continue
        if families[info["family"]]["kind"] != info.get("kind"):
            errors.append(f"gear category {cid}: it is a {info.get('kind')} but its family {info['family']} is for {families[info['family']]['kind']}")
        if info.get("hands", 1) not in (1, 2):
            errors.append(f"gear category {cid}: hands must be 1 or 2")
        if info.get("hands", 1) == 2 and info.get("slot") != "right_hand":
            errors.append(f"gear category {cid}: a two-handed piece goes in the right hand")
        if info.get("weight") and info["weight"] not in weights:
            errors.append(f"gear category {cid}: unknown weight {info['weight']!r}")
        if info.get("kind") == "armor" and not weight_of(content, cid) and info.get("slot") in (gear.get("slot_shares") or {}):
            errors.append(f"gear category {cid}: a worn armour piece needs an armour weight (its family's or its own)")
    legacy = gear.get("legacy") or {}
    core = set(gear.get("core") or cats)   # the original categories (config.yaml); the types of gear.yaml are new and need no mapping
    if set(legacy) != core:
        errors.append(f"gear.yaml: legacy must map exactly the categories (missing {sorted(core - set(legacy))}, extra {sorted(set(legacy) - core)})")
    for old, new in legacy.items():
        if new not in cats:
            errors.append(f"gear.yaml: legacy {old} maps to {new!r}, which is not a category")
    known = set(cats) | set(families)
    allowed_ids = known | set(WEAPON_WORDS)
    for cid, cls in content.classes.items():
        if "weapons" in cls:
            for wid in cls["weapons"]:
                if wid not in known:
                    errors.append(f"class {cid}: weapons names {wid!r}, which is neither a gear category nor a family")
            if cls.get("armour", "clothing") not in ARMOUR_RANK:
                errors.append(f"class {cid}: armour must be one of {', '.join(ARMOUR_RANK)}")
            for w in cls.get("shields") or []:
                if w not in weights:
                    errors.append(f"class {cid}: shields names the weight {w!r}, which is not one of the weights")
        for wid in cls.get("weapon_default", []) or []:
            if wid not in allowed_ids:
                errors.append(f"class {cid}: weapon_default names {wid!r}, which is neither a weapon type, a family, nor one of {', '.join(WEAPON_WORDS)}")
    for sid, sk in content.skills.items():
        tag = sk.get("requires_weapon")
        if tag is None:
            continue
        if not isinstance(tag, list):
            errors.append(f"skill {sid}: requires_weapon must be a list of ids")
            continue
        for wid in tag:
            if wid not in allowed_ids:
                errors.append(f"skill {sid}: requires_weapon names {wid!r}, which is neither a weapon type, a family, nor one of {', '.join(WEAPON_WORDS)}")
    from .skills import required_weapons
    mains = [c for c, info in cats.items() if info.get("slot") == "right_hand" and info.get("kind") in ("weapon", "focus")]
    for sid, sk in content.skills.items():   # a tagged skill must be usable by some weapon its class is proficient in (or by bare hands)
        ids = required_weapons(content, sid)
        cls = content.classes.get(sk.get("class"))
        if not ids or cls is None or not isinstance(sk.get("requires_weapon", []), list):
            continue
        held = [None] + [c for c in mains if trained(content, cls, c)]
        if not any(weapon_matches(content, ids, c) for c in held):
            errors.append(f"skill {sid}: needs {needs_line(content, ids)[6:-1]}, which no weapon the class {sk['class']} is proficient in can be")
    for cid, cls in content.classes.items():
        for key in ("proficient", "forbidden"):
            for name in cls.get(key, []) or []:
                if name not in known:
                    errors.append(f"class {cid}: {key} names {name!r}, which is neither a gear category nor a family")
    return errors


def value(world, item: Gear) -> float:
    """Base value of the material for this kind, scaled by the category, the workmanship grade and its enhancement."""
    cfg = world.content.config["gear"]
    base = cfg["materials"].get(item.material, {}).get(item.kind, 0.0)
    enhanced = (1 + cfg["enhancement"]["step"]) ** item.enhancement  # each enhancement multiplies, so +9 is a master's piece
    return base * cfg["categories"][item.category]["scale"] * (1 + cfg["quality_modifier"][item.quality]) * enhanced


def tier_step(config: dict, material: str) -> float:
    """What a material's tier multiplies a piece's coin worth by: the step of its tier (config market.drop_price) for a drop, 1 for every other material."""
    m = config["gear"]["materials"].get(material, {})
    if not m.get("drop"):
        return 1.0
    return float(((config.get("market") or {}).get("drop_price") or {}).get("tier_step", {}).get(m.get("tier"), 1.0))


def worth(world, item: Gear) -> float:
    """What a piece is worth in coin: its value, stepped up by the tier of its material when that is a monster drop (a wyrm-scale cuirass is dear, a hide jerkin
    cheap), but never less than the drop it takes at market price times market.drop_price.work_margin (a helmet from three wyrm scales is not worth less than
    three scales). Shops, orders and sales price by this. Combat reads `value`, which is not stepped: the materials' base values are already set against each other
    for power (docs/EQUIPMENT_FULL_LIST.md), and a tier step on power would put a wyrm-scale cuirass twelve times above mythril."""
    stepped = value(world, item) * tier_step(world.content.config, item.material) * (1 + item.worked)   # (a piece worked by a Master's Mark is worth more)
    return max(stepped, material_cost(world.content, item) * float(((world.content.config.get("market") or {}).get("drop_price") or {}).get("work_margin", 1.0)))


def material_cost(content, item: Gear) -> float:
    """What the drop a piece is made of costs at the market: the smallest amount any recipe takes to make this type of it, times the drop's base price. Zero for
    a piece not made of a drop (its material is not bought as a drop) or one no recipe makes."""
    if not content.config["gear"]["materials"].get(item.material, {}).get("drop"):
        return 0.0
    from . import shop
    taken = [float(q) for r in shop.recipes(content).values() if r["material"] == item.material and item.category in shop.types_of(content, r["category"])
             for m, q in r["inputs"].items() if m == item.material]
    return min(taken) * content.config["market"]["base_prices"].get(item.material, 0.0) if taken else 0.0


def label(item: Gear) -> str:
    """The item's name: its enchantment, its material and kind, and its enhancement, as in 'Venomous Iron martial weapon +2'."""
    if item.name:  # a recipe's name for it: "Dagger", not "Iron light weapon"
        name = item.name[:1].upper() + item.name[1:]
    else:
        name = f"{item.material.replace('_', ' ').capitalize()} {item.category.replace('_', ' ')}"
    if item.enchant_name:
        name = f"{item.enchant_name} {name}"
    return f"{name} +{item.enhancement}" if item.enhancement else name


def enchant_kind(item: Gear) -> str:
    """Which enchantment kinds a piece of gear can take: weapons, armour, or other gear (focus and trinkets)."""
    return {"weapon": "weapon", "armor": "armor"}.get(item.kind, "other")


# the numbers an enchantment's effect means in play, in plain words (the durations are fixed in combat.py)
ENCHANT_TEXT = {
    "poison_on_hit": "{v:.0%} chance each attack that lands poisons the target: the poison lasts 3 turns, 1 damage a turn",
    "poison_retaliation": "{v:.0%} chance an attack that strikes the wearer poisons the attacker: the poison lasts 3 turns, 1 damage a turn",
    "poison_resist": "shrugs off {v:.0%} of poison damage taken",
    "attack": "adds {v:.0%} to attack for every basic attack and ability",
    "armour": "adds {v:.0%} to armour, so physical attacks land for less",
}


def _key_text(key: str, v: float) -> str:
    """One enchantment effect in plain words, from its key. The key names what it does (see combat.py)."""
    from .combat import DAMAGE_TYPES, STATUSES
    if key in ENCHANT_TEXT:
        return ENCHANT_TEXT[key].format(v=v)
    if key == "lifesteal":
        return f"heals {v:.0%} of the damage it deals"
    if key == "ward":
        return f"adds {v:.0%} to the ward against magic"
    if key.startswith("stat_"):
        return f"adds {v:.1f} to {key[5:]}"
    for t in DAMAGE_TYPES:
        if key == f"{t}_bonus":
            return f"adds {v:.0%} to the power of {t} abilities"
        if key == f"{t}_resist":
            return f"shrugs off {v:.0%} of {t} damage taken"
    for s in STATUSES:
        if key == f"{s}_resist":
            return f"{v:.0%} chance to shrug off {s} when it lands"
        if key == f"{s}_on_hit":
            return f"{v:.0%} chance each attack that lands gives the target {s} for 2 turns"
        if key == f"{s}_on_struck":
            return f"{v:.0%} chance an attack that strikes the wearer gives the attacker {s} for 2 turns"
        if key == f"{s}_when_struck":
            return f"{v:.0%} chance an attack that strikes the wearer gives the wearer {s} for 2 turns"
    return f"{key} {v:.0%}"


def enchant_lines(gear_cfg: dict, option: str, tier: str) -> list[str]:
    """What an enchantment does at a given essence grade, as numbers: each effect scaled by the grade's strength."""
    cfg = gear_cfg["enchantment"]
    scale = cfg["tier_strength"].get(tier, 1.0)
    lines = [_key_text(key, amount * scale) for key, amount in cfg["options"][option]["effect"].items()]
    if tier in cfg["tier_strength"]:
        lines.append(f"made from {tier} essence, so its strength is {scale:g} times the base")
    return lines


def enchant_effects(world, item: Gear) -> dict:
    """The fight effect a piece of enchanted gear adds, scaled by the grade of the essence it was made from."""
    if not item.enchantment:
        return {}
    cfg = world.content.config["gear"]["enchantment"]
    scale = cfg["tier_strength"].get(item.enchant_tier, 1.0)
    if item.enchant_boost:   # Deep Enchant: made stronger by its maker
        scale *= 1 + item.enchant_boost
    wearer = world.npcs.get(item.owner) if item.owner and not item.stowed else None
    if wearer is not None and wearer.skills:   # Empowered Enchantments and Living Enchant: stronger on the gear its wearer has on
        from .skills import passive_total
        more = passive_total(world, wearer, "enchant_wearer") + passive_total(world, wearer, "living_enchant") * wearer.level
        if more:
            scale *= 1 + more
    return {key: amount * scale for key, amount in cfg["options"][item.enchantment]["effect"].items()}


def commission_enchant_item(world, client) -> Gear | None:
    """The piece an enchanter would imbue: the client's own, with no enchantment yet, of the highest value."""
    owned = [g for g in by_owner(world).get(client.id, ()) if not g.enchantment and g.custody is None
             and enchant_options_for(world.content, g)]
    return _pick_piece(world, client, "enchant", owned)


def commission_picker(world, content, person, job: str) -> dict:
    """What a commission lets the player choose, for the page (job "enchant" or "enhance"): the pieces they could hand over, each with its own
    options and price, and for an enchantment the grades of essence they carry. The choices go back as `choices` {"piece", "option", "essence"}
    (session.interact), and the first piece, the best essence and a random option are what no choice means. Reads only."""
    cfg = content.config["gear"]["enchantment"]
    out = {"job": job, "pieces": [], "essences": []}
    if job == "enchant":
        owned = [g for g in by_owner(world).get(person.id, ()) if not g.enchantment and g.custody is None and enchant_options_for(content, g)]
        for g in sorted(owned, key=lambda g: (-value(world, g), g.id)):
            options = [{"id": o, "label": cfg["options"][o]["label"], "rarity": cfg["options"][o]["rarity"], "cost": enchant_cost(content, o),
                        "success": enchant_success(content, o), "description": cfg["options"][o].get("description", "")} for o in enchant_options_for(content, g)]
            out["pieces"].append({"id": g.id, "label": label(g), "options": options})
        for grade in "FEDCBA":
            count = int(person.inventory.get(f"brood_essence_{grade}", 0.0))
            if count >= 1:
                out["essences"].append({"grade": grade, "count": count, "strength": cfg["tier_strength"][grade]})
    else:
        cap = enhance_cap(content)
        for g in sorted((g for g in by_owner(world).get(person.id, ()) if g.enhancement < cap and g.custody is None), key=lambda g: (-value(world, g), g.id)):
            out["pieces"].append({"id": g.id, "label": label(g), "enhancement": g.enhancement, "cost": enhance_cost(content, g.enhancement, world, None)})
    return out


def can_enhance(content, person) -> bool:
    """A person of a crafter class (config gear.enhancement.crafters) can work gold into gear. The gate is the class,
    not a skill: the crafter's skills change the odds and the cost (see enhance_chance and enhance_cost)."""
    return person.cls in content.config["gear"]["enhancement"]["crafters"]


def _pick_piece(world, client, kind: str, owned: list[Gear]) -> Gear | None:
    """The piece to work on. A player's intent names it in its choices (world.choices["piece"]), and it must be one of the
    client's pieces, or nothing is worked on. A computer, with no choice given, takes the highest-value piece."""
    if not owned:
        return None
    if "piece" in world.choices:
        return next((g for g in owned if g.id == world.choices["piece"]), None)
    return max(owned, key=lambda g: (value(world, g), g.id))


def commission_item(world, client) -> Gear | None:
    """The piece of gear a client would have enhanced: their own, under the cap, with the highest value unless the
    client chooses (see _pick_piece)."""
    cap = enhance_cap(world.content)
    owned = [g for g in by_owner(world).get(client.id, ()) if g.enhancement < cap and g.custody is None]
    return _pick_piece(world, client, "enhance", owned)


def can_enchant(content, person) -> bool:
    """A person of an enchanter class (config gear.enchantment.enchanters) can imbue brood buffs."""
    return person.cls in content.config["gear"]["enchantment"]["enchanters"]


def enchant_cost(content, option: str) -> float:
    return content.config["gear"]["enchantment"]["cost"][content.config["gear"]["enchantment"]["options"][option]["rarity"]]


def enchant_success(content, option: str) -> float:
    return content.config["gear"]["enchantment"]["success"][content.config["gear"]["enchantment"]["options"][option]["rarity"]]


def enchant_options_for(content, item: Gear) -> list[str]:
    """The options that can go on this piece, in a fixed order."""
    options = content.config["gear"]["enchantment"]["options"]
    kind = enchant_kind(item)
    return sorted(o for o, spec in options.items() if kind in spec["kinds"])


def carried_essence(world, person) -> str | None:
    """The highest grade of brood essence a person carries, or None if they carry none."""
    grades = [g for g in "FEDCBA" if person.inventory.get(f"brood_essence_{g}", 0.0) >= 1.0]
    return grades[-1] if grades else None


def enchant_essence_region(world, region_id: str) -> str:
    """The highest grade of brood essence in a region's market stock. Callers check it exists first."""
    grades = [g for g in "FEDCBA" if world.regions[region_id].stock.get(f"brood_essence_{g}", 0.0) >= 1.0]
    return grades[-1]


def essence_price(content, grade: str) -> float:
    return content.config["gear"]["enchantment"]["essence_price"][grade]


def essence_refusal(world, actor) -> str:
    """Why the market will not sell this person a brood essence now ('' if it will): it holds none, or the best grade it holds costs more than they carry."""
    stock_grades = [g for g in "FEDCBA" if world.regions[actor.region].stock.get(f"brood_essence_{g}", 0.0) >= 1.0]
    if not stock_grades:
        return "the market has no brood essence"
    from .rules import coin_of
    if coin_of(world, actor) < essence_price(world.content, enchant_essence_region(world, actor.region)):
        return "cannot afford the essence"
    return ""


def buy_essence(world, actor, who: str) -> str:
    """The market sells one brood essence of the best grade it holds: the buyer pays the realm (or the coin is burned where there is none), and carries it away. Returns the grade."""
    from .money import burn, person_account, transfer, treasury_of
    grade = enchant_essence_region(world, actor.region)
    world.regions[actor.region].stock[f"brood_essence_{grade}"] -= 1.0
    price = essence_price(world.content, grade)
    dst = treasury_of(world, actor.region)
    if dst is not None:
        transfer(world, person_account(world, actor), dst, price, f"{who} buys brood essence")
    else:
        burn(world, person_account(world, actor), price, f"{who} buys brood essence")
    actor.inventory[f"brood_essence_{grade}"] = actor.inventory.get(f"brood_essence_{grade}", 0.0) + 1.0
    return grade


def enhance_cap(content) -> int:
    """The highest enhancement a piece of gear can reach."""
    return content.config["gear"]["enhancement"]["max"]


def enhance_cost(content, enhancement: int, world=None, smith=None) -> float:
    """Coin one attempt costs, from the enhancement the item has now. A smith's enhance_cost passive takes that share
    off (the curve in config stays as it is)."""
    base = content.config["gear"]["enhancement"]["cost"][enhancement]
    if world is None or smith is None:
        return base
    from .skills import passive_total
    return max(0.0, base * (1 - passive_total(world, smith, "enhance_cost")))


def enhance_chance(content, enhancement: int, world=None, smith=None) -> float:
    """Chance one attempt succeeds, from the enhancement the item has now. A smith's enhance_chance passive adds to it,
    capped at 1.0."""
    base = content.config["gear"]["enhancement"]["chance"][enhancement]
    if world is None or smith is None:
        return base
    from .skills import passive_total
    chance = min(1.0, base + passive_total(world, smith, "enhance_chance"))
    fewer = passive_total(world, smith, "enhance_fail_less")   # Steady Chisel: the attempt fails that share less often
    return 1 - (1 - chance) * (1 - fewer) if fewer else chance


def quality_cap(content, level: int) -> str:
    """The best grade a smith of this level can make."""
    levels = content.config["gear"]["quality_level"]
    return max((g for g in GRADES if level >= levels[g]), key=GRADES.index, default="F")


def roll_quality(content, cap: str, rng) -> str:
    """Most items come out at the smith's cap; some come out a grade or two worse."""
    spread = content.config["gear"]["quality_spread"]
    below = rng.choices(range(len(spread)), weights=spread)[0]
    return GRADES[max(0, GRADES.index(cap) - below)]


def make_item(world, region_id: str, category: str, material: str, quality: str, owner: str | None = None,
              name: str = "") -> Gear:
    category = resolve_category(category)
    info = category_info(world.content, category)
    name = name or info.get("label", "")   # a type with a name of its own (a sabaton, a signet ring) is called by it
    world.next_gear += 1
    item = Gear(id=f"gear-{world.next_gear}", kind=info["kind"], category=category, slot=info["slot"],
                material=material, quality=quality, region=region_id, owner=owner, made_cycle=world.cycle, name=name)
    world.gear[item.id] = item
    return item


def forge(world, smith, category: str, material: str, rng, names: list | None = None, to=None) -> Gear:
    """Make an item in the smith's region, lying on the ground until someone takes it up. A recipe with names gives the
    item one of them, chosen from the item's id so the same item always gets the same name."""
    from .skills import passive_total
    cap = quality_cap(world.content, smith.level)
    quality = roll_quality(world.content, cap, rng)
    craft = passive_total(world, smith, "craft")  # a smith's skill can raise the grade by one
    if craft and rng.random() < craft and quality != cap:
        quality = GRADES[min(GRADES.index(quality) + 1, GRADES.index(cap))]
    category = resolve_category(category)
    families = (getattr(world.content, "gear", None) or {}).get("families") or {}
    if category in families and category not in world.content.config["gear"]["categories"]:   # a recipe for a family makes one of its types (drawn from the item's id, not the shared stream)
        category = random.Random(f"{world.seed}:type:{world.next_gear + 1}").choice(types_of_family(world.content, category))
    variants = ((getattr(world.content, "gear", None) or {}).get("variants") or {}).get(category)
    if variants:   # a recipe for a type may make one of its variants (a recipe for rings: a signet ring, a band of iron, a sapphire ring)
        category = random.Random(f"{world.seed}:variant:{world.next_gear + 1}").choice(list(variants))
    info = world.content.config["gear"]["categories"][category]
    own = info.get("names") or ([info["label"]] if info.get("label") else None)
    names = own or names   # a type with names of its own (a buckler, a cap) uses them; a recipe's names serve the plain categories
    name = ""
    if names:
        name = random.Random(f"{world.seed}:name:{world.next_gear + 1}").choice(list(names))
    item = make_item(world, smith.region, category, material, quality, name=name)
    from .shop import listing  # the maker's name stays with the piece and it is offered at the maker's counter or the market (shop.py)
    item.maker = smith.id
    if to is not None:   # a player's own piece: in their stash, theirs, with their name on it (making.py); it is not offered at a counter
        item.owner = to.id
        item.stowed = True
        return item
    item.listed = listing(world, item, smith)
    return item


# --- classes ----------------------------------------------------------------------

def class_of(content, person) -> dict:
    return content.classes.get(getattr(person, "cls", ""), {})


def wear_slots(content, person) -> list[str]:
    """The slots a person must fill to be fully equipped for their class."""
    return list(class_of(content, person).get("wear", DEFAULT_WEAR))


ARMOUR_RANK = {"clothing": 0, "light": 1, "medium": 2, "heavy": 3}   # each weight a class may wear includes the lighter ones


def forbidden(content, person, category: str) -> bool:
    """Whether the class may not use this kind of gear at all. A class with the new proficiency fields (`weapons`, `armour`, `shields`) has nothing forbidden:
    what it is not trained in counts for less, and everything may be worn."""
    cls = class_of(content, person)
    if "weapons" in cls:
        return False
    return covers(content, cls.get("forbidden", []), category)


def trained(content, cls: dict, category: str) -> bool:
    """Whether a class is trained in a kind of gear (it counts in full): its weapons and foci by family or type, its armour up to its heaviest weight, its
    shields by weight, and every accessory. For a class with the old `proficient` list, that list."""
    if "weapons" not in cls:
        return covers(content, cls.get("proficient", []), category)
    info = content.config["gear"]["categories"].get(category, {})
    if info.get("kind") == "trinket":
        return True
    if info.get("kind") in ("weapon", "focus"):
        return covers(content, cls["weapons"], category)
    weight = weight_of(content, category)
    if info.get("slot") == "left_hand":   # a shield
        return weight in (cls.get("shields") or [])
    return ARMOUR_RANK.get(weight, 0) <= ARMOUR_RANK.get(cls.get("armour", "clothing"), 0)


def trained_lines(content, cls: dict) -> list[str]:
    """What a class is trained in, as words for a screen: its weapons and foci as listed (a family or a type), its armour, its shields. For a class on the
    old lists, its `proficient` list."""
    if "weapons" not in cls:
        return [p.replace("_", " ") for p in cls.get("proficient", [])]
    families = (getattr(content, "gear", None) or {}).get("families") or {}
    lines = [(families[w].get("label") or w).lower() if w in families else w.replace("_", " ") for w in cls["weapons"]]
    armour = cls.get("armour", "clothing")
    lines.append("clothing" if armour == "clothing" else f"{armour} armour")
    lines += [f"{w} shield" for w in cls.get("shields") or []]
    return lines


def proficiency(content, person, item: Gear) -> float:
    """How much of an item's value the person gets from it: all of it if proficient, less if unskilled, none if forbidden."""
    if forbidden(content, person, item.category):
        return 0.0
    if trained(content, class_of(content, person), item.category):
        return 1.0
    cfg = content.config["gear"]
    if item.kind == "armor":
        return cfg["unskilled_armour"]
    if item.kind in ("weapon", "focus"):
        return cfg["unskilled_weapon"]
    return 1.0


# --- who wears what ---------------------------------------------------------------

def accessory_bonus(world, person, stat: str) -> float:
    """What the person's accessories add to one stat. A ring or bracelet gives a small, steady bonus."""
    categories = world.content.config["gear"]["categories"]
    total = 0.0
    for item in worn_items(world, person.id):
        info = categories[item.category]
        if info.get("bonus_stat") == stat:
            total += value(world, item) * info["bonus_scale"] * proficiency(world.content, person, item)
    return total


def mutation_effects(world, person) -> dict:
    """The combined effect of every body-part mutation a monster has grown. Mutations are permanent, so these always apply."""
    total: dict = {}
    for mid in getattr(person, "mutations", {}).values():
        spec = world.content.mutations.get(mid, {})
        if spec.get("trigger", "passive") == "passive":
            for key, amount in spec.get("effect", {}).items():
                total[key] = total.get(key, 0.0) + amount
    return total


def blessing_stat_bonus(world, person) -> float:
    """What a blessing adds to each stat: stat_per_level for the blessing's tier, times the person's level. It lasts
    exactly as long as the blessing does, because it is read from the champion list."""
    tiers = world.content.config["goddesses"]["tiers"]
    return sum(tiers[c.tier].get("stat_per_level", 0.0) * person.level
               for c in world.champions if c.npc_id == person.id)


def effective_stat(world, person, stat: str) -> float:
    """A stat as the person's skills and mana see it: their own stat, what their accessories add, what their
    body-part mutations add, and what a blessing adds."""
    if world is None:
        return person.stats.get(stat, 0.0)
    bonus = accessory_bonus(world, person, stat) + mutation_effects(world, person).get(f"stat_{stat}", 0.0)
    bonus += sum(enchant_effects(world, g).get(f"stat_{stat}", 0.0) for g in worn_items(world, person.id))  # enchanted gear
    from .skills import passive_total
    bonus += passive_total(world, person, f"stat_{stat}")  # identity passives that add a flat amount
    bonus += blessing_stat_bonus(world, person)
    return person.stats.get(stat, 0.0) + bonus


def by_owner(world) -> dict:
    """Every piece of gear by who owns it: owner id -> their gear, in the order of `world.gear` (so it reads exactly as a scan of every piece would). Derived and
    never saved. It is read again when the gear table is another one, has another size, or any piece has changed hands (model.GEAR_EPOCH), so a piece
    given or taken anywhere, tests included, is seen; stowing and putting on change no owner and need no rebuilding."""
    state = (id(world.gear), len(world.gear), GEAR_EPOCH[0])
    held = world.gear_index
    if held is None or held[0] != state:
        owners: dict = {}
        for item in world.gear.values():
            if item.owner is not None:
                owners.setdefault(item.owner, []).append(item)
        held = world.gear_index = (state, owners)
    return held[1]


def worn(world, person_id: str, slot: str) -> Gear | None:
    for item in by_owner(world).get(person_id, ()):
        if item.slot == slot and not item.stowed:
            return item
    return None


def worn_items(world, person_id: str) -> list[Gear]:
    return list(world.memo(("worn", person_id), lambda: tuple(
        g for g in by_owner(world).get(person_id, ()) if not g.stowed)))


def stash_items(world, person_id: str) -> list[Gear]:
    """Gear the person owns but is not wearing."""
    return [g for g in by_owner(world).get(person_id, ()) if g.stowed]


def stow_all(world, person) -> list[Gear]:
    """Take off everything the person is wearing and put it in their stash."""
    stowed = worn_items(world, person.id)
    for item in stowed:
        item.stowed = True
    return stowed


def fully_equipped(world, person) -> bool:
    """True if the person is wearing everything their class needs."""
    return all(worn(world, person.id, slot) for slot in wear_slots(world.content, person))


def on_ground(world, region_id: str, kind: str) -> list[Gear]:
    return [g for g in world.gear.values() if g.owner is None and g.region == region_id and g.kind == kind]


def unclaimed(world, kind: str) -> list[Gear]:
    """Every piece of this kind in the realm that no one is wearing."""
    return [g for g in world.gear.values() if g.owner is None and g.kind == kind]


def _takeable(world, person, slot: str) -> list[Gear]:
    """Items this person may put on: what lies in their region, and what is in their own stash."""
    content = world.content
    return [g for g in world.gear.values()
            if g.slot == slot and not forbidden(content, person, g.category)
            and ((g.owner is None and g.region == person.region) or (g.owner == person.id and g.stowed))
            and not _hands_clash(world, person, g)]


def _hands_clash(world, person, item: Gear) -> bool:
    """A computer's own taking up of gear keeps the hands rule: no left-hand piece beside a two-hander, no two-hander beside a left-hand piece."""
    if item.slot == "left_hand":
        return worn_two_hander(world, person.id) is not None
    return item.slot == "right_hand" and hands_of(world.content, item.category) >= 2 and worn(world, person.id, "left_hand") is not None


def claimable(world, person) -> bool:
    """True if there is something lying about the person may take up for an empty slot."""
    content = world.content
    for slot in world.content.config["gear"]["slots"]:
        if worn(world, person.id, slot):
            continue
        wanted = slot in wear_slots(content, person)
        options = _takeable(world, person, slot)
        if wanted and options:
            return True
        if any(proficiency(content, person, g) == 1.0 for g in options):
            return True
    return False


def equip(world, person) -> list[Gear]:
    """Take up what suits the person: anything for a slot they must fill, and proficient items for the rest."""
    content = world.content
    taken = []
    for slot in content.config["gear"]["slots"]:
        if worn(world, person.id, slot):
            continue
        wanted = slot in wear_slots(content, person)
        options = [g for g in _takeable(world, person, slot)
                   if wanted or proficiency(content, person, g) == 1.0]
        if not options:
            continue
        best = max(options, key=lambda g: (value(world, g) * proficiency(content, person, g), g.id))
        best.owner = person.id
        best.stowed = False
        taken.append(best)
    return taken


def drop_all(world, person) -> list[Gear]:
    """A fallen person's gear, worn or stashed, lies where they fell."""
    dropped = list(by_owner(world).get(person.id, ()))
    for item in [g for g in dropped if g.job == "make" and not g.ready]:  # an order not yet made is only a promise: with no owner it lapses
        dropped.remove(item)
        del world.gear[item.id]
    for item in dropped:
        item.owner = None
        item.region = person.region
    return dropped


def sell(world, region_id: str, kind: str) -> float:
    """Sell the least valuable piece lying in the region. Returns the coin it brings, or 0 if none."""
    options = on_ground(world, region_id, kind)
    if not options:
        return 0.0
    worst = min(options, key=lambda g: (value(world, g), g.id))
    price = worth(world, worst)
    del world.gear[worst.id]
    return price


def count(world, kind: str) -> int:
    return sum(1 for g in world.gear.values() if g.kind == kind)


def describe(world, item: Gear) -> str:
    return f"{item.quality}-grade {item.material} {item.category} (worth {worth(world, item):.1f})"
