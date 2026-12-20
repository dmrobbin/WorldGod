"""The pack: what the character carries, grouped, with what can be done with each (docs/MENUS_G7.md, M3).

Read-only: it works out rows and steps from the inventory, the market's prices and the menu's own refusals, and writes nothing. The page used to
show the materials only, with a sell button where one was possible; here a row says what it is worth, what to do with it, and, when it cannot
be done where the character stands, where to go (a step in the shape refusals.py uses). Pieces of gear are not carried here: they are worn or
stowed (equipment.py) or with a crafter (journal.orders).

A row: {"id", "group", "label", "count", "unit", "value", "blurb", "can_use", "use", "step"} (a spell book also has "sell": the market's step) with "unit" and "value" for what a market pays.
"""
from __future__ import annotations

from . import costs, counter, lore, refusals, spellbooks
from .healing import wounds

GROUPS = ("materials", "consumables", "readables", "other")
SORTS = ("value", "name", "count")
PAGE = 60


def _sell_step(world, content, person, item: str) -> dict | None:
    """What to do to sell this: sell here if the character stands at a market or a guild hall that will take it, else say why not or where to go."""
    here = world.places.get(person.place) if person.place else None
    for kind, action, where in (("market", "sell_at_market", "market"), ("guild_hall", "sell_at_guild", "guild")):
        if here is not None and here.kind == kind:
            why = counter.sell_refusal(world, content, person, item, where)
            if why:
                return {"kind": "info", "label": why[:1].upper() + why[1:]}
            units, coin = counter.quote(world, content, person, item, where)
            info = costs.describe(world, content, person, action, item)
            return {"kind": "action", "action": action, "target": item, "time": info["time"], "cost": info["cost"],
                    "label": f"Sell {counter.amount(units)} for {counter.amount(coin)} coin {'at the market' if where == 'market' else 'to the guild'}"}
    return refusals.step_to(world, content, person, {"market", "guild_hall"}, "Sell it at the market or the guild hall")


def rows(world, content, person) -> list:
    """Every row the character carries, unsorted."""
    from .money import price
    inventory = person.inventory or {}
    out = []
    for item in counter.sellable(world, content, person):
        if spellbooks.parse(content, item) is not None:   # books and scrolls are shown with the readables below
            continue
        count = round(float(inventory[item]), 2)
        unit = round(price(world, person.region, item), 2) if person.region in world.regions else 0.0
        out.append({"id": item, "group": "materials", "label": counter.label(item), "count": count, "unit": unit, "value": round(count * unit, 1),
                    "blurb": "A material. Sold at a market or the adventurers' guild.", "can_use": False, "use": None, "step": _sell_step(world, content, person, item)})
    combat = content.config["combat"]
    hp, most = wounds(world, person)
    for item, label, blurb in ((combat["potion_item"], "Healing potion", f"Restores {combat['potion_heal']} hit points. Drunk in a fight from the fight screen, or out of one from here."),
                               (combat["camp_item"], "Camp kit", "Lets a party rest in a safe room of a dungeon. Used in the dungeon, when the room offers it.")):
        count = int(inventory.get(item, 0))
        if count <= 0:
            continue
        row = {"id": item, "group": "consumables", "label": label, "count": count, "unit": 0.0, "value": 0.0, "blurb": blurb, "can_use": False, "use": None, "step": None}
        if item == combat["potion_item"]:
            busy = person.shift or person.trip is not None or person.asleep_until >= world.cycle
            if busy:
                row["use"] = "You are busy."
            elif most > 0 and hp >= most - 1e-6:
                row["use"] = "You are not hurt."
            else:
                info = costs.describe(world, content, person, "drink_potion", None)
                row["can_use"] = True
                row["step"] = {"kind": "action", "action": "drink_potion", "target": None, "time": info["time"], "cost": info["cost"], "label": "Drink a healing potion"}
        else:
            row["use"] = "Used inside a dungeon."
        out.append(row)
    for read in lore.pack_view(world, content, person):
        row = {"id": read["id"], "group": "readables", "label": read["label"], "count": read["count"], "unit": 0.0, "value": 0.0, "blurb": read["blurb"],
               "can_use": read["can_read"], "use": read["reason"] or None, "step": None}
        if spellbooks.parse(content, read["id"]) is not None:   # a book or a scroll: the market board buys it whole, at a share of its price
            row["unit"] = round(spellbooks.sale_price(content, read["id"]), 2)
            row["value"] = round(row["unit"] * read["count"], 1)
        if read["can_read"]:
            info = costs.describe(world, content, person, "read_lore", read["id"])
            row["step"] = {"kind": "action", "action": "read_lore", "target": read["id"], "time": info["time"], "cost": info["cost"], "label": f"Read {read['label'].lower()}"}
            if spellbooks.parse(content, read["id"]) is not None:   # a book can also be sold (a second step beside Read)
                row["sell"] = _sell_step(world, content, person, read["id"])
        elif spellbooks.parse(content, read["id"]) is not None:
            row["step"] = _sell_step(world, content, person, read["id"])
        out.append(row)
    known = {r["id"] for r in out}
    for item, qty in sorted(inventory.items()):
        if item not in known and qty > 1e-9:
            out.append({"id": item, "group": "other", "label": counter.label(item), "count": round(float(qty), 2), "unit": 0.0, "value": 0.0,
                        "blurb": "Nothing to do with this yet.", "can_use": False, "use": None, "step": None})
    return out


def view(world, content, person, group: str = "", q: str = "", sort: str = "value", limit: int = PAGE) -> dict:
    """{"rows", "count" (before the cap), "more", "total_value", "groups": {group: n}, "empty"}. `group` one of GROUPS, `q` a word, `sort` value|name|count."""
    if group and group != "all" and group not in GROUPS:
        raise ValueError(f"group must be one of {', '.join(GROUPS)}")
    if sort not in SORTS:
        raise ValueError(f"sort must be one of {', '.join(SORTS)}")
    everything = rows(world, content, person)
    chosen = [r for r in everything if (not group or group == "all" or r["group"] == group) and (not q.strip() or q.strip().lower() in r["label"].lower())]
    key = {"value": lambda r: (-r["value"], r["label"]), "name": lambda r: (r["label"], r["id"]), "count": lambda r: (-r["count"], r["label"])}[sort]
    chosen.sort(key=key)
    limit = max(1, min(int(limit), PAGE))
    empty = ("Your pack is empty. Loot from dungeons and what you buy is carried here." if not everything
             else "Nothing matches. Clear the search or the group to see everything.")
    return {"rows": chosen[:limit], "count": len(chosen), "more": len(chosen) > limit, "total_value": round(sum(r["value"] for r in everything), 1),
            "groups": {g: sum(1 for r in everything if r["group"] == g) for g in GROUPS}, "empty": empty}
