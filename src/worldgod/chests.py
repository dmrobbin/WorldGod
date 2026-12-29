"""Treasure chests in dungeons (docs/CHEST_DESIGN.md).

A chest is attached to a room of a dungeon. When a party first enters a dungeon the chests are due: the god pays
power for the coin they hold, the chests are rolled from the extra gold the dungeon can afford, and each chest is
placed in a room. A chest in a monster room is opened once the monster falls. What a party opens is settled when its
run ends: a cleared run and a retreat keep it, and a wiped run puts the chests back in the rooms they came from.

Words used here, as Daryl decided them:
  extra gold   the dungeon's treasury at the 4x rate (1 / power_per_coin) minus what treasure_of pays at the old rate.
  item value   gear.value, in coin.
  epic chest   the top value of its kind (the highest-value item on the ladder), or gold of the same value 10% of the time.
  debt         a god whose power pool is below zero cannot make new dungeons until it is back above zero.
"""
from __future__ import annotations

import random

from . import power
from .dungeon import treasure_of
from .gear import value as gear_value
from .model import Gear


class _Prices:
    """Just enough of a world for gear.value: it reads the content's config and nothing else."""

    def __init__(self, content):
        self.content = content


def item_ladder(content) -> list[dict]:
    """Every item a chest can hold, with its value in coin, from the cheapest to the most valuable. Built once per content."""
    cached = getattr(content, "_chest_ladder", None)
    if cached is not None:
        return cached
    cfg = content.config["gear"]
    prices = _Prices(content)
    ladder = []
    for category, spec in cfg["categories"].items():
        kind = spec["kind"]
        for material, bases in cfg["materials"].items():
            if bases.get(kind, 0) <= 0 or bases.get("drop") or bases.get("relic"):   # what a hunt leaves is worked by smiths, and no chest holds it; a goddess's material is only her relics'
                continue
            for grade in cfg["quality_modifier"]:
                for enhancement in range(cfg["enhancement"]["max"] + 1):
                    item = Gear(id="ladder", kind=kind, category=category, slot=spec["slot"], material=material,
                                quality=grade, region="", owner=None, made_cycle=0, enhancement=enhancement)
                    ladder.append({"value": round(gear_value(prices, item), 4), "category": category,
                                   "material": material, "grade": grade, "enhancement": enhancement})
    ladder.sort(key=lambda e: (e["value"], e["category"], e["material"], e["grade"], e["enhancement"]))
    content._chest_ladder = ladder
    return ladder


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


def roll(content, dungeon, rng: random.Random) -> list[dict]:
    """Roll the chests for a dungeon from its chest budget. Each chest is one item (or gold), chosen as the highest value
    the budget still allows. Epic chests take the top of the ladder. Returns the chests, not yet placed."""
    ladder = item_ladder(content)
    budget = dungeon.chest_budget
    gold_chance = content.config["dungeons"]["chests"]["epic_gold_chance"]
    slots = len([r for r in dungeon.rooms if r.kind != "start"])  # at most one chest per room, so every chest has a room (the start room holds none)
    chests: list[dict] = []
    while budget > 0 and len(chests) < slots:
        affordable = [e for e in ladder if e["value"] <= budget]
        if not affordable:
            break
        top = affordable[-1]
        epic = rng.random() < epic_chance(content, dungeon.rank)
        if epic:
            epic_value = ladder[-1]["value"]
            if epic_value <= budget:
                if rng.random() < gold_chance:
                    chests.append({"kind": "gold", "value": epic_value, "epic": True})
                else:
                    chests.append({"kind": "item", "value": epic_value, "epic": True, "item": dict(ladder[-1])})
                budget -= epic_value
                continue
        chests.append({"kind": "item", "value": top["value"], "epic": False, "item": dict(top)})
        budget -= top["value"]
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
