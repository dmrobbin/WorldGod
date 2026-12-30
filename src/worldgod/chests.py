"""Treasure chests in dungeons (docs/CHEST_DESIGN.md).

A chest is attached to a room of a dungeon. When a party first enters a dungeon the chests are due: the god pays
power for the coin they hold, the chests are rolled from the extra gold the dungeon can afford, and each chest is
placed in a room. A chest in a monster room is opened once the monster falls. What a party opens is settled when its
run ends: a cleared run and a retreat keep it, and a wiped run puts the chests back in the rooms they came from.

Words used here, as Daryl decided them:
  extra gold   the dungeon's treasury at the 4x rate (1 / power_per_coin) minus what treasure_of pays at the old rate.
  item value   gear.value, in coin.
  epic chest   at most one to a dungeon (config epic_chance, by rank, rolled once per dungeon): the top of its kind (a type drawn evenly, then a category, made of the best material, grade A, the
               greatest enhancement that fits), or gold of the same value 10% of the time.
  debt         a god whose power pool is below zero cannot make new dungeons until it is back above zero.
"""
from __future__ import annotations

import random

from . import power
from .dungeon import treasure_of
from .gear import can_make, value as gear_value
from .model import Gear


class _Prices:
    """Just enough of a world for gear.value: it reads the content's config and nothing else."""

    def __init__(self, content):
        self.content = content


def rate(content) -> float:
    """Coin per power point on treasure: the 4x rate, the inverse of dungeons.power_per_coin."""
    per_coin = content.config["dungeons"]["power_per_coin"]
    return 1.0 / per_coin if per_coin > 0 else 1.0


def extra_gold(content, spend: float) -> float:
    """The gold a dungeon can afford for its chests: its treasury at the 4x rate, less what the old rate paid."""
    cfg = content.config["dungeons"]
    old = treasure_of(cfg, spend)
    return max(0.0, old * rate(content) - old)


def epic_chance(content, rank: str) -> float:
    return float(content.config["dungeons"]["chests"]["epic_chance"].get(rank, 0.0))


GRADES = "FEDCBA"
GEAR_TYPES = ("weapon", "armour", "focus", "trinket")
KIND_TYPE = {"weapon": "weapon", "armor": "armour", "focus": "focus", "trinket": "trinket"}   # gear.yaml kind -> the chest type that holds it


def _chest_cfg(content) -> dict:
    return content.config["dungeons"]["chests"]


def _piece_value(content, category: str, material: str, grade: str, enhancement: int) -> float:
    spec = content.config["gear"]["categories"][category]
    item = Gear(id="ladder", kind=spec["kind"], category=category, slot=spec["slot"], material=material, quality=grade, region="", owner=None, made_cycle=0, enhancement=enhancement)
    return round(gear_value(_Prices(content), item), 4)


def gear_pool(content, rank: str) -> dict:
    """What a gear chest of this dungeon rank can hold: {chest type: {category: [materials that make it]}}, from the pieces the rank's tier and the tier below it can make (halls.prize_pool:
    a material of the tier worked into a type that fits a slot; F has none below). Types with nothing in them are left out. Built once per content and rank."""
    cache = content.__dict__.setdefault("_chest_pools", {})
    if rank in cache:
        return cache[rank]
    from . import halls
    cfg = content.config["gear"]
    drops = bool(_chest_cfg(content).get("allow_drops", True))
    tiers = [rank] + ([GRADES[GRADES.index(rank) - 1]] if rank in GRADES and GRADES.index(rank) > 0 else [])   # the rank's tier and the tier below it (F has none below)
    out: dict = {}
    for tier in tiers:
        for category, material in halls.prize_pool(content, tier):
            if not drops and cfg["materials"][material].get("drop"):
                continue
            kind = KIND_TYPE.get(cfg["categories"][category]["kind"])
            if kind and material not in out.get(kind, {}).get(category, []):
                out.setdefault(kind, {}).setdefault(category, []).append(material)
    cache[rank] = out
    return out


def enhancement_cap(content, rank: str) -> int:
    return min(int(_chest_cfg(content)["enhancement_cap"].get(rank, 0)), int(content.config["gear"]["enhancement"]["max"]))


def _draw_gear(content, rank: str, kind: str, rng: random.Random, remaining: float) -> dict | None:
    """One piece of this type: a category drawn evenly from those the rank can make, a material evenly from those that make it, an enhancement evenly from 0 to the rank's cap.
    A piece that does not fit what is left has its enhancement lowered, then is drawn again; None if nothing of the type fits."""
    pool = gear_pool(content, rank).get(kind) or {}
    categories = sorted(pool)
    if not categories:
        return None
    cap = enhancement_cap(content, rank)
    for _ in range(12):
        category = categories[rng.randrange(len(categories))]
        materials = pool[category]
        material = materials[rng.randrange(len(materials))]
        enhancement = rng.randint(0, cap)
        value = _piece_value(content, category, material, rank, enhancement)
        while value > remaining + 1e-9 and enhancement > 0:
            enhancement -= 1
            value = _piece_value(content, category, material, rank, enhancement)
        if value <= remaining + 1e-9:
            return {"kind": "item", "value": value, "epic": False, "item": {"value": value, "category": category, "material": material, "grade": rank, "enhancement": enhancement}}
    return None


def epic_piece(content, kind: str, rank: str, rng: random.Random, remaining: float) -> dict | None:
    """The epic piece of a type (docs/CHEST_DESIGN.md decision 6): a category drawn evenly from every category of the type that a slot holds and a material can make, made of the best
    material that makes it (not a drop, not a relic, the highest tier, then the highest base value), grade A, enhancement the most the gear allows. If that does not fit what is left it
    is tried one enhancement lower, down to the rank's cap + 1 (which a plain chest could hold); None if no step fits."""
    cfg = content.config["gear"]
    best = {}
    for category, spec in sorted(cfg["categories"].items()):
        if KIND_TYPE.get(spec["kind"]) != kind or spec["slot"] not in cfg["slots"]:
            continue
        made = [(GRADES.index(str(m.get("tier", "F"))), m.get(spec["kind"], 0), name) for name, m in cfg["materials"].items()
                if m.get(spec["kind"], 0) > 0 and not m.get("drop") and not m.get("relic") and can_make(content, name, category)]
        if made:
            best[category] = max(made)[2]
    if not best:
        return None
    categories = sorted(best)
    category = categories[rng.randrange(len(categories))]
    material = best[category]
    for enhancement in range(int(cfg["enhancement"]["max"]), enhancement_cap(content, rank), -1):
        value = _piece_value(content, category, material, "A", enhancement)
        if value <= remaining + 1e-9:
            return {"kind": "item", "value": value, "epic": True, "item": {"value": value, "category": category, "material": material, "grade": "A", "enhancement": enhancement}}
    return None


def supply_options(content, rank: str) -> list[dict]:
    """What a supplies chest can hold: the healing potion (up to config potions max), a camp kit and a brood essence of the rank's grade, each with the item it adds to a pack, its unit
    price in coin (what the market asks) and its most per chest."""
    from . import counter, gear, potions
    combat = content.config["combat"]
    return [{"item": combat["potion_item"], "label": "Healing potion", "unit": potions.price(content), "max": int(_chest_cfg(content).get("potion_max", 3)), "grade": ""},
            {"item": combat["camp_item"], "label": "Camp kit", "unit": counter.camp_kit_price(content), "max": 1, "grade": ""},
            {"item": f"brood_essence_{rank}", "label": f"Brood essence ({rank})", "unit": gear.essence_price(content, rank), "max": 1, "grade": rank}]


def supply_label(supply: dict) -> str:
    """"3 Healing potions", "Camp kit", "Brood essence (F)": a count of more than one puts the number first and the plural on the name."""
    n = int(supply["count"])
    return supply["label"] if n <= 1 else f"{n} {supply['label']}s"


def supply_blurb(content, supply: dict) -> str:
    """What the pack's item does, in a line for the claim window."""
    combat = content.config["combat"]
    if supply["item"] == combat["potion_item"]:
        return f"Restores {combat['potion_heal']} hit points when drunk, in a fight or out of one."
    if supply["item"] == combat["camp_item"]:
        return "Lets a party rest and heal in a safe room of a dungeon."
    return "Spent to enchant a piece of gear at a crafter."


def _draw_supply(content, rank: str, rng: random.Random, remaining: float) -> dict | None:
    """One supplies chest: an item drawn evenly from those that fit what is left, then a count drawn evenly from those that fit (value = count x unit price). None if none fits."""
    fits = [o for o in supply_options(content, rank) if o["unit"] > 0 and o["unit"] <= remaining + 1e-9]
    if not fits:
        return None
    option = fits[rng.randrange(len(fits))]
    count = rng.randint(1, max(1, min(option["max"], int(remaining // option["unit"] + 1e-9))))
    return {"kind": "supplies", "value": round(count * option["unit"], 4), "epic": False,
            "supply": {"item": option["item"], "label": option["label"], "count": count, "grade": option["grade"]}}


def _draw_gold(content, rng: random.Random, remaining: float, slots_left: int) -> dict | None:
    lo, hi = (float(x) for x in _chest_cfg(content).get("gold_share", [0.5, 1.5]))
    if remaining < 1.0 - 1e-9:
        return None
    value = min(remaining, max(1.0, rng.uniform(lo, hi) * remaining / max(1, slots_left)))
    return {"kind": "gold", "value": round(value, 4), "epic": False}


def roll(content, dungeon, rng: random.Random) -> list[dict]:
    """Roll the chests for a dungeon from its chest budget (docs/CHEST_DESIGN.md decisions 4 and 5): one chest per room that can hold one (not the start room) while the budget
    lasts. A dungeon's epic chest (config epic_chance, by rank, rolled once for the dungeon: epic_piece) is the top of a type drawn evenly, or gold of its value. Any other chest draws its type evenly (config dungeons.chests.types) from
    the types that can still fill it: a weapon, armour, focus or trinket the rank can make (category, then material, drawn evenly, the grade the rank's letter, the enhancement drawn
    from 0 to the rank's cap), gold (a random share of what is left for the rooms still to fill), or supplies (potions, a camp kit, a brood essence). The last room is gold if none was.
    What is left once the rooms are filled goes to a gold chest, so a dungeon pays out its budget. Returns the chests, not yet placed."""
    budget = remaining = dungeon.chest_budget
    ccfg = _chest_cfg(content)
    weights = {t: float(w) for t, w in (ccfg.get("types") or {}).items() if float(w) > 0}
    slots = len([r for r in dungeon.rooms if r.kind != "start"])  # at most one chest per room, so every chest has a room (the start room holds none)
    chests: list[dict] = []
    if slots > 1 and rng.random() < epic_chance(content, dungeon.rank):   # the dungeon's one epic chest, if it has one (rolled once, not for each chest)
        kinds = list(GEAR_TYPES)
        epic = epic_piece(content, kinds[rng.randrange(len(kinds))], dungeon.rank, rng, remaining)
        if epic is not None:
            if rng.random() < ccfg["epic_gold_chance"]:
                epic = {"kind": "gold", "value": epic["value"], "epic": True}
            chests.append(epic)
            remaining -= epic["value"]
    while remaining > 1e-9 and len(chests) < slots:
        needs_gold = slots - len(chests) == 1 and "gold" in weights and not any(c["kind"] == "gold" and not c["epic"] for c in chests)   # the last room is kept for the gold that carries what is left
        left = slots - len(chests)
        chest = None
        if needs_gold:
            chest = _draw_gold(content, rng, remaining, left)   # the last room holds gold if no other does, so what is left has a chest to go to
        if chest is None:
            types = dict(weights)
            while types and chest is None:
                total = sum(types.values())
                pick, acc, kind = rng.random() * total, 0.0, None
                for kind, w in types.items():
                    acc += w
                    if pick < acc:
                        break
                chest = (_draw_gold(content, rng, remaining, left) if kind == "gold" else _draw_supply(content, dungeon.rank, rng, remaining) if kind == "supplies"
                         else _draw_gear(content, dungeon.rank, kind, rng, remaining))
                if chest is None:
                    del types[kind]   # this type cannot fill the room: draw again from the rest
        if chest is None:
            break
        chests.append(chest)
        remaining -= chest["value"]
    if remaining > 1e-9:   # what is left goes into a gold chest: one already rolled, else one more if a room is free
        golds = [c for c in chests if c["kind"] == "gold" and not c["epic"]] or [c for c in chests if c["kind"] == "gold"]
        if golds:
            golds[-1]["value"] = round(golds[-1]["value"] + remaining, 4)
        elif len(chests) < slots and remaining >= 1.0 - 1e-9:
            chests.append({"kind": "gold", "value": round(remaining, 4), "epic": False})
    return chests


def place(dungeon, chests: list[dict], rng: random.Random) -> None:
    """Put each chest in a random room of the dungeon (a room may hold more than one; the start room holds none)."""
    homes = [r for r in dungeon.rooms if r.kind != "start"]
    for chest in chests:
        room = homes[rng.randrange(len(homes))]
        room.chests.append(chest)


def spell_chests(world, content, dungeon) -> list:
    """The spell book or scroll chests of a dungeon (config dungeons.chests.spells): one among its rooms by `chance`, one more in the boss's room by
    `boss_chance`. A chest holds one book or scroll of a spell of the tier its rank gives. They cost the dungeon nothing (value 0) and are rolled from
    a stream of their own, so the gold and gear chests are as they were. Returns [(room index, chest)]."""
    from . import spellbooks
    cfg = (content.config["dungeons"]["chests"].get("spells") or {})
    tier = (cfg.get("tier_by_rank") or {}).get(dungeon.rank)
    pool = sorted(s for s, spec in content.spells.items() if spec["tier"] == tier)
    if not cfg or not pool:
        return []
    rng = random.Random(f"{world.seed}:spellchests:{dungeon.id}")
    homes = [i for i, r in enumerate(dungeon.rooms) if r.kind != "start"]
    boss = [i for i, r in enumerate(dungeon.rooms) if r.kind == "boss"]
    wanted = []
    if homes and rng.random() < float(cfg.get("chance", 0.0)):
        wanted.append(homes[rng.randrange(len(homes))])
    if boss and rng.random() < float(cfg.get("boss_chance", 0.0)):
        wanted.append(boss[0])
    out = []
    for index in wanted:
        spell = pool[rng.randrange(len(pool))]
        kind = "scroll" if rng.random() < float(cfg.get("scroll_share", 0.0)) else "book"
        out.append((index, {"kind": "spell", "value": 0.0, "epic": False, "item_id": spellbooks.scroll_id(spell) if kind == "scroll" else spellbooks.book_id(spell)}))
    return out


def come_due(world, content, dungeon, cycle: int) -> dict:
    """The first party into a dungeon makes its chests due. The god pays power for the coin they hold; if it cannot, it
    goes into debt for the rest. Returns what was rolled and paid."""
    if dungeon.chests_rolled or dungeon.permanent:
        return {"chests": 0, "coin": 0.0, "paid": 0.0, "debt": 0.0}
    dungeon.chests_rolled = True
    rng = random.Random(f"{world.seed}:chests:{dungeon.id}")
    chests = roll(content, dungeon, rng)
    place(dungeon, chests, rng)
    for index, chest in spell_chests(world, content, dungeon):
        dungeon.rooms[index].chests.append(chest)
    coin = sum(c["value"] for c in chests)
    cost = coin * content.config["dungeons"]["power_per_coin"]
    god = world.gods[dungeon.god]
    paid = power.commit(world, dungeon.god, dungeon.id, cost, f"{dungeon.id} fills its chests")
    debt = cost - paid
    if debt > 1e-9:
        god.power -= debt  # the god goes below zero: it is in debt until its power is back above zero
    dungeon.treasury += coin
    return {"chests": len(chests), "coin": coin, "paid": paid, "debt": debt}


def in_debt(world, god_id: str) -> bool:
    return world.gods[god_id].power < -1e-9
