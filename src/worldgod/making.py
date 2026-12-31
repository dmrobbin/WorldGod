"""A player's making (T47, docs/LABOUR_PIPELINE.md): a recipe a player's class can work draws on their own pack first, buys what is missing from the region at its market price, and the piece it makes
goes to their own stash with their name on it. A computer maker is unchanged (a recipe draws on the region's stock, and the piece lies on the ground until someone takes it up).

The rule (`rules.requirements_met` and `rules.apply_effects` call this when a controlled person works a recipe): the inputs are taken from the pack as far as it goes; the shortfall is bought from the
realm's stock at `money.price` (the region's price) and paid to the region's purse, so a worker who has gathered the materials pays only for what they lack; and there is no partial make: if the stock has
not got the shortfall, or the purse cannot pay for it, the recipe is refused and says which. The piece is not paid for by customers (a computer maker is), because a player's reward is the piece.

The Make window (`view`, `detail`) reads the same numbers before anything is done: the recipes the character's class works, what each needs and what is on hand, the coin it would cost, the time, the odds of each
grade, a smith's masterwork chance, and the pieces it can make with the numbers each would give at the best and the worst grade. Nothing here draws a random number or changes the world.
"""
from __future__ import annotations

from . import costs, gear, shop
from .gear import GRADES
from .rules import coin_of


def is_make(action: dict, actor) -> bool:
    """A controlled person working a recipe that makes a piece or a consumable."""
    effects = action.get("effects") or {}
    return bool(getattr(actor, "controlled_by", "")) and ("forge" in effects or "brew" in effects)


def plan(world, content, person, inputs: dict) -> dict:
    """What a recipe's inputs would come to for this person: {"rows": [{item, label, need, have, use, buy, unit, cost}], "cost", "short": [items the realm cannot supply]}."""
    from .economy import pooled
    from .money import price
    rows, short = [], []
    total = 0.0
    for item, need in inputs.items():
        have = float((person.inventory or {}).get(item, 0.0))
        use = min(need, have)
        buy = max(0.0, need - use)
        unit = price(world, person.region, item) if person.region in world.regions else 0.0
        cost = round(buy * unit, 2)
        if buy > 1e-9 and pooled(world, item) + 1e-9 < buy:
            short.append(item)
        total += cost
        rows.append({"item": item, "label": item.replace("_", " "), "need": need, "have": round(have, 2), "use": round(use, 2), "buy": round(buy, 2), "unit": round(unit, 2), "cost": cost})
    return {"rows": rows, "cost": round(total, 2), "short": short}


def refusal(world, content, person, action: dict) -> str:
    """Why the inputs cannot be had now ('' if they can): the realm has none of what is missing, or the purse cannot pay for it. Nothing partial."""
    inputs = (action.get("effects") or {}).get("region_consume") or {}
    got = plan(world, content, person, inputs)
    if got["short"]:
        return f"the realm has no {', '.join(i.replace('_', ' ') for i in got['short'])} to sell you"
    if got["cost"] > coin_of(world, person) + 1e-9:
        missing = ", ".join(f"{r['buy']:g} {r['label']}" for r in got["rows"] if r["buy"] > 1e-9)
        return f"you lack {missing} and the {_c(got['cost'])} coin it would cost to buy it here"
    return ""


def take(world, content, person, action: dict, label: str) -> dict:
    """Use the pack's materials and buy the rest, paying the region. Returns the plan that was carried out."""
    from .economy import take_pooled
    from .money import person_account, spend
    inputs = (action.get("effects") or {}).get("region_consume") or {}
    got = plan(world, content, person, inputs)
    for row in got["rows"]:
        if row["use"] > 0:
            person.inventory[row["item"]] = max(0.0, person.inventory.get(row["item"], 0.0) - row["use"])
            if person.inventory[row["item"]] <= 1e-9:
                del person.inventory[row["item"]]
        if row["buy"] > 0:
            take_pooled(world, row["item"], row["buy"], prefer=person.region)
    if got["cost"] > 0:
        spend(world, person_account(world, person), got["cost"], label, person.region)
    return got


def _c(amount: float) -> str:
    return f"{amount:.2f}".rstrip("0").rstrip(".") or "0"


# --- the window ------------------------------------------------------------------------------------------------------------------------------------

def recipes_of(world, content, person) -> list:
    """The recipes this character's class can work: [(action id, action)], by the kind of thing they make and then their name."""
    from .agents import available_actions
    rows = []
    for aid in available_actions(person, world, content):
        action = content.actions.get(aid) or {}
        effects = action.get("effects") or {}
        if "forge" in effects or "brew" in effects:
            rows.append((aid, action))
    return rows


def _kind(content, action: dict) -> str:
    effects = action.get("effects") or {}
    if "brew" in effects:
        return "Supplies"
    category = (effects.get("forge") or {}).get("category", "")
    info = content.config["gear"]["categories"].get(gear.resolve_category(category)) or ((getattr(content, "gear", None) or {}).get("families") or {}).get(category) or {}
    return {"weapon": "Weapons", "armor": "Armour", "focus": "Foci", "trinket": "Trinkets"}.get(info.get("kind", ""), "Gear")


def _cap(content, person) -> str:
    return gear.quality_cap(content, person.level)


def _odds(content, cap: str, masterwork: float) -> list:
    """[{grade, share}] of what a piece comes out as: most at the maker's own best grade, some a grade or two worse (gear.roll_quality), and a masterwork chance of one better, up to the cap."""
    spread = content.config["gear"]["quality_spread"]
    total = float(sum(spread))
    base: dict = {}
    for below, weight in enumerate(spread):
        g = GRADES[max(0, GRADES.index(cap) - below)]
        base[g] = base.get(g, 0.0) + weight / total
    out: dict = {}
    for g, share in base.items():
        if masterwork > 0 and g != cap:
            up = GRADES[min(GRADES.index(cap), GRADES.index(g) + 1)]
            out[up] = out.get(up, 0.0) + share * masterwork
            out[g] = out.get(g, 0.0) + share * (1.0 - masterwork)
        else:
            out[g] = out.get(g, 0.0) + share
    return [{"grade": g, "share": round(out[g], 4)} for g in sorted(out, key=GRADES.index, reverse=True)]


def _row(world, content, person, aid: str, action: dict) -> dict:
    from .rules import requirements_met
    effects = action.get("effects") or {}
    got = plan(world, content, person, effects.get("region_consume") or {})
    reason = requirements_met(action, person, world, None) or ""
    level = int((action.get("requires") or {}).get("smith_level_min", 0))
    brews = effects.get("brew")
    forged = effects.get("forge")
    material = (forged or {}).get("material", "")
    return {"id": aid, "label": action.get("verb") or action.get("label") or aid, "kind": _kind(content, action), "material": material, "level": level,
            "makes": (brews["item"].replace("_", " ") + (f" x{brews['qty']:g}" if brews.get("qty", 1) != 1 else "")) if brews else "",
            "inputs": got["rows"], "cost": got["cost"], "can": not reason, "reason": reason, "time": costs.time_of(content, action, aid)}


def view(world, content, person) -> dict:
    """The window: the recipes this class works, each with its inputs, what is on hand and what the rest would cost, and why it cannot be made now. Reads only."""
    rows = [_row(world, content, person, aid, action) for aid, action in recipes_of(world, content, person)]
    rows.sort(key=lambda r: (["Weapons", "Armour", "Foci", "Trinkets", "Gear", "Supplies"].index(r["kind"]) if r["kind"] in ("Weapons", "Armour", "Foci", "Trinkets", "Gear", "Supplies") else 9, r["level"], r["label"]))
    place = world.places.get(person.place)
    return {"coin": round(coin_of(world, person), 2), "recipes": rows, "place": place.name if place is not None else "",
            "refusal": "" if rows else "your class knows no craft: a blacksmith, a tailor, an artificer, a healer or an innkeeper makes things here",
            "pack": {k: round(v, 2) for k, v in sorted((person.inventory or {}).items()) if v > 1e-9 and k in content.config["market"]["base_prices"]}}


def _probe(world, content, person, category: str, material: str, grade: str):
    from .model import Gear
    info = content.config["gear"]["categories"][category]
    return Gear(id="probe", kind=info["kind"], category=category, slot=info["slot"], material=material, quality=grade, region=person.region, owner=person.id, made_cycle=world.cycle)


def detail(world, content, person, action_id: str) -> dict:
    """One recipe, in full: the inputs, the odds of each grade and the pieces it could make with their numbers at the worst and the best grade. Reads only."""
    action = content.actions.get(action_id)
    mine = dict(recipes_of(world, content, person))
    if action is None or action_id not in mine:
        raise ValueError("that is not something your class makes")
    from .equipment import piece
    from .skills import passive_total
    out = _row(world, content, person, action_id, action)
    forged = (action.get("effects") or {}).get("forge")
    cap = _cap(content, person)
    masterwork = min(1.0, max(0.0, passive_total(world, person, "craft")))
    out.update({"cap": cap, "masterwork": round(masterwork, 4), "odds": [], "pieces": [], "short": round(max(0.0, out["cost"] - coin_of(world, person)), 2),
                "mark": person.name, "to": "your stash"})
    if not forged:
        out["to"] = "your pack"
        return out
    out["odds"] = _odds(content, cap, masterwork)
    worst = out["odds"][-1]["grade"]
    names = list(forged.get("names") or [])
    for cat in shop.types_of(content, forged["category"]):
        best_item = _probe(world, content, person, cat, forged["material"], cap)
        worst_item = _probe(world, content, person, cat, forged["material"], worst)
        a, b = piece(world, content, person, best_item), piece(world, content, person, worst_item)
        out["pieces"].append({"type": cat, "label": shop.type_label(content, cat, names), "hands": a["hands"], "kind": a["family_label"] or (a["weight_label"] + " armour").strip(),
                              "best": a["bonus"], "worst": b["bonus"], "note": a["note"]})
    out["pieces"].sort(key=lambda p: p["label"])
    return out


def card(world, person, result: dict) -> str:
    """The sentence a player's making adds to its card: what came from the pack, what was bought and for how much, and the piece, with its grade and its mark."""
    got = result["made_from"]
    used = [f"{r['use']:g} {r['label']}" for r in got["rows"] if r["use"] > 0]
    bought = [f"{r['buy']:g} {r['label']}" for r in got["rows"] if r["buy"] > 0]
    out = ""
    if used:
        out += f", using {', '.join(used)} from the pack"
    if bought:
        out += f"{' and' if used else ', using'} {', '.join(bought)} bought here for {_c(got['cost'])} coin"
    made = world.gear.get(result.get("forged") or "")
    if made is not None:
        out += f". {gear.label(made)} (grade {made.quality}) is in your stash, made by {person.name}"
    elif result.get("brewed"):
        item, qty = result["brewed"]
        out += f". {qty:g} {item.replace('_', ' ')} {'is' if qty == 1 else 'are'} in your pack"
    return out


def is_recipe(action: dict) -> bool:
    """An action that makes a piece or a brew: done from the Make window, so the page's lists do not show it on its own."""
    effects = action.get("effects") or {}
    return "forge" in effects or "brew" in effects


def window_refusal(world, content, person) -> str:
    """Why the Make window cannot be opened here ('' if it can): the character's class works no craft, or none of theirs is done at this kind of place."""
    if not getattr(person, "controlled_by", ""):
        return "only a player's character works the bench"
    mine = recipes_of(world, content, person)
    if not mine:
        return "your class knows no craft: a blacksmith, a tailor, an artificer, a healer or an innkeeper makes things here"
    kinds = {a.get("player_venue") for _, a in mine if a.get("player_venue")}
    here = world.places[person.place].kind if person.place in world.places else ""
    if kinds and here not in kinds:
        names = " or ".join(sorted(world.content.places["kinds"][k]["label"].lower() for k in kinds if k in world.content.places["kinds"]))
        return f"your craft is worked at the {names}"
    return ""
