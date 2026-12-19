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


def value(world, item: Gear) -> float:
    """Base value of the material for this kind, scaled by the category, the workmanship grade and its enhancement."""
    cfg = world.content.config["gear"]
    base = cfg["materials"].get(item.material, {}).get(item.kind, 0.0)
    enhanced = (1 + cfg["enhancement"]["step"]) ** item.enhancement  # each enhancement multiplies, so +9 is a master's piece
    return base * cfg["categories"][item.category]["scale"] * (1 + cfg["quality_modifier"][item.quality]) * enhanced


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
    "poison_on_hit": "{v:.0%} chance each blow that lands poisons the target: the poison lasts 3 turns, 1 damage a turn",
    "poison_retaliation": "{v:.0%} chance a blow that strikes the wearer poisons the attacker: the poison lasts 3 turns, 1 damage a turn",
    "poison_resist": "shrugs off {v:.0%} of poison damage taken",
    "attack": "adds {v:.0%} to attack for every blow and ability",
    "armour": "adds {v:.0%} to armour, so physical blows land for less",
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
        if key == f"{s}_on_hit":
            return f"{v:.0%} chance each blow that lands gives the target {s} for 2 turns"
        if key == f"{s}_on_struck":
            return f"{v:.0%} chance a blow that strikes the wearer gives the attacker {s} for 2 turns"
        if key == f"{s}_when_struck":
            return f"{v:.0%} chance a blow that strikes the wearer gives the wearer {s} for 2 turns"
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
    return min(1.0, base + passive_total(world, smith, "enhance_chance"))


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
    world.next_gear += 1
    item = Gear(id=f"gear-{world.next_gear}", kind=info["kind"], category=category, slot=info["slot"],
                material=material, quality=quality, region=region_id, owner=owner, made_cycle=world.cycle, name=name)
    world.gear[item.id] = item
    return item


def forge(world, smith, category: str, material: str, rng, names: list | None = None) -> Gear:
    """Make an item in the smith's region, lying on the ground until someone takes it up. A recipe with names gives the
    item one of them, chosen from the item's id so the same item always gets the same name."""
    from .skills import passive_total
    cap = quality_cap(world.content, smith.level)
    quality = roll_quality(world.content, cap, rng)
    craft = passive_total(world, smith, "craft")  # a smith's skill can raise the grade by one
    if craft and rng.random() < craft and quality != cap:
        quality = GRADES[min(GRADES.index(quality) + 1, GRADES.index(cap))]
    name = ""
    if names:
        name = random.Random(f"{world.seed}:name:{world.next_gear + 1}").choice(list(names))
    return make_item(world, smith.region, resolve_category(category), material, quality, name=name)


# --- classes ----------------------------------------------------------------------

def class_of(content, person) -> dict:
    return content.classes.get(getattr(person, "cls", ""), {})


def wear_slots(content, person) -> list[str]:
    """The slots a person must fill to be fully equipped for their class."""
    return list(class_of(content, person).get("wear", DEFAULT_WEAR))


def forbidden(content, person, category: str) -> bool:
    return category in class_of(content, person).get("forbidden", [])


def proficiency(content, person, item: Gear) -> float:
    """How much of an item's value the person gets from it: all of it if proficient, less if unskilled, none if forbidden."""
    if forbidden(content, person, item.category):
        return 0.0
    if item.category in class_of(content, person).get("proficient", []):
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
            and ((g.owner is None and g.region == person.region) or (g.owner == person.id and g.stowed))]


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
    price = value(world, worst)
    del world.gear[worst.id]
    return price


def count(world, kind: str) -> int:
    return sum(1 for g in world.gear.values() if g.kind == kind)


def describe(world, item: Gear) -> str:
    return f"{item.quality}-grade {item.material} {item.category} (worth {value(world, item):.1f})"
