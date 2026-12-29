"""Buying and commissioning gear (docs/EQUIPMENT_G11.md, section 10): the smithy, the workshop and the market.

A player at a counter can buy what the region's makers have made (the stock), buy a plain piece made on the spot (the basic tier, smithy and
workshop only), or order a piece of a chosen type and material (a commission, smithy and workshop only).

  - **Stock.** A piece a maker finishes lies on the ground in the region as ever and is also *listed* (Gear.listed) at one counter: at the
    region's market with chance `shop.market.share` (a draw from the piece's own id, so no shared random stream is touched), otherwise at
    the maker's own counter. A computer takes up whatever it needs from the ground, listed or not. A piece sells for its value times
    `shop.stock_markup`; at the market the smith's price carries `shop.market.markup` more, and the extra is a tax that goes to the region's
    treasury (the way the market board's does, counter.py). At the smithy and the workshop the coin goes to the counter's keeper (a maker of the
    region, D12); at the market it goes to the maker, or to the treasury if the maker is gone.
  - **The floor (D13, T18).** No counter sells a piece if fewer than `shop.keep_for_cpus` unclaimed pieces of its kind would be left in the
    region, whether they are listed at the smithy, the workshop or the market, so the computers can always equip. A purchase frees room under
    the makers' `ground_gear_below` cap, so the makers make more.
  - **Basic (D14).** `shop.basic` lists a type and the recipe it follows. The piece is made when it is bought, at grade `shop.basic_grade`,
    from the realm's stock by the recipe's inputs (the counter's own region first, then the others: economy.take_pooled, as a computer crafter's recipe takes), if the keeper's level reaches the recipe's. It costs its value times `shop.basic_markup`.
  - **Commission (D14 to D17).** The piece is made at once as the player's, in the keeper's custody and not ready (job "make"); after
    `shop.commission_turnaround` beats `work.crafter_intents` has the keeper finish it: the grade is rolled as the forge rolls it, the recipe's
    inputs leave the realm's stock the same way, the owner pays its value times `shop.commission_markup` to the keeper, and the piece waits to be collected.
    If the purse, or the material in the whole realm, has gone, the order lapses and costs nothing.
Coin only changes hands here: none is made or burned, apart from a market's tax in a region whose treasury cannot be found (it is burned).
Nothing here draws from a shared random stream.
"""
from __future__ import annotations

import random

from . import costs, economy, gear, travel
from .model import Gear
from .money import burn, person_account, purse_of, transfer, treasury_of

DEFAULTS = {
    "stock_markup": 1.25, "basic_markup": 1.0, "commission_markup": 1.5, "commission_turnaround": 30, "queue_max": 3, "keep_for_cpus": 2,
    "basic_grade": "E", "market": {"share": 0.4, "markup": 0.10}, "start_material": {}, "basic": [],
    "counters": {"smithy": ["blacksmith"], "workshop": ["tailor", "artificer"]},
}
COUNTERS = ("smithy", "workshop", "market")


def _c(amount: float) -> str:
    """Coin as the log says it here: to the cent, with nothing after the point that is not there (gear costs a few coin, so a whole number would hide it)."""
    return f"{amount:.2f}".rstrip("0").rstrip(".") or "0"


def cfg(content) -> dict:
    """The shop's numbers: config `shop` over the defaults, so a save from before the shop still has them."""
    given = (content.config.get("shop") or {})
    out = {**DEFAULTS, **given}
    out["market"] = {**DEFAULTS["market"], **(given.get("market") or {})}
    return out


def enabled(content) -> bool:
    return "shop" in content.config


def short_of(world, inputs: dict, supplied: dict | None = None) -> list[str]:
    """The inputs the realm cannot cover, sorted by name: what a counter's makers draw on is the whole realm's stock (economy.pooled), as a computer crafter's recipe does.
    An input the customer's own bag supplies is not counted."""
    supplied = supplied or {}
    return [m for m, q in sorted(inputs.items()) if m not in supplied and economy.pooled(world, m) + 1e-9 < q]


def take_inputs(world, inputs: dict, region_id: str, skip: dict | None = None) -> None:
    """Take a recipe's inputs from the realm's stock, the counter's own region first and then the others in the order take_pooled keeps. `skip` names what the customer supplied."""
    skip = skip or {}
    for material, qty in inputs.items():
        if material not in skip:
            economy.take_pooled(world, material, qty, prefer=region_id)


def _out_of(materials: list[str]) -> str:
    return "the realm is out of " + " and ".join(m.replace("_", " ") for m in materials)


# --- the makers and their recipes ----------------------------------------------------------------------------------------------------------

def recipes(content) -> dict:
    """Every recipe that makes gear, from the actions the recipes became: {id: {maker, category, material, inputs, level, names}}."""
    out = {}
    makers = {aid: name for name, arch in sorted(content.archetypes.items()) for aid in arch.get("actions", [])}   # the loader drops an action's `maker`: the archetype lists it
    for aid, action in content.actions.items():
        forge = (action.get("effects") or {}).get("forge")
        if forge and aid in makers:
            out[aid] = {"maker": makers[aid], "category": forge["category"], "material": forge["material"],
                        "inputs": dict((action.get("effects") or {}).get("region_consume") or {}),
                        "level": int((action.get("requires") or {}).get("smith_level_min", 0)), "names": list(forge.get("names") or [])}
    return out


def counter_of_maker(content, archetype: str) -> str:
    """The counter whose recipes this kind of maker works at (config shop.counters), or empty."""
    for counter, makers in cfg(content)["counters"].items():
        if archetype in makers:
            return counter
    return ""


def listing(world, item: Gear, smith) -> str:
    """Where a piece a maker has just made is offered: the region's market with the configured chance (a draw of its own, from the piece's id),
    else the maker's own counter. Empty when the maker has no counter."""
    content = world.content
    if not enabled(content):
        return ""
    own = counter_of_maker(content, getattr(smith, "archetype", ""))
    if not own:
        return ""
    if random.Random(f"{world.seed}:shelf:{item.id}").random() < cfg(content)["market"]["share"]:
        return "market"
    return own


def types_of(content, category: str) -> list[str]:
    """The types a recipe for this category can make: a family's types, else the category itself (as gear.forge picks)."""
    families = (getattr(content, "gear", None) or {}).get("families") or {}
    if category in families and category not in content.config["gear"]["categories"]:
        return gear.types_of_family(content, category)
    variants = ((getattr(content, "gear", None) or {}).get("variants") or {}).get(category)   # a recipe for a type may make its variants (gear.forge)
    return list(variants) if variants else [gear.resolve_category(category)]


def piece_name(content, type_id: str, recipe_names=()) -> str:
    """What a piece ordered or sold plain by its type is called: the first of the names the type carries, else the recipe's, else the type's id in
    words (a chain shirt, a wand, a longsword). One name per type, so what the list promises is what is made."""
    info = content.config["gear"]["categories"].get(type_id, {})
    names = info.get("names") or ([info["label"]] if info.get("label") else None) or list(recipe_names)   # a type's own name (its label) is what it is called
    return names[0] if names else type_id.replace("_", " ")


def made_name(content, type_id: str, recipe_names=()) -> str:
    """The name a piece made by its type carries on it (Gear.name): the same first name, or none for a type with no names, which the game labels by
    its material and its type ("Iron longsword")."""
    info = content.config["gear"]["categories"].get(type_id, {})
    return piece_name(content, type_id, recipe_names) if (info.get("names") or info.get("label") or recipe_names) else ""


def type_label(content, type_id: str, recipe_names=()) -> str:
    return piece_name(content, type_id, recipe_names).capitalize()


# --- who keeps the counter ------------------------------------------------------------------------------------------------------------------

def keeper(world, content, counter: str, region_id: str, place_id: str = ""):
    """The maker who keeps a smithy or a workshop: a maker of the right kind whose workplace is this place, else any in the region, the lowest id
    first. The market has no keeper. None when no one is there to serve."""
    makers = cfg(content)["counters"].get(counter)
    if not makers:
        return None
    found = sorted((n for n in world.npcs.values() if n.region == region_id and n.archetype in makers and not n.controlled_by
                    and not n.away and not n.hidden), key=lambda n: n.id)
    here = [n for n in found if place_id and n.workplace == place_id]
    return (here or found or [None])[0]


def _open(world, content, person) -> bool:
    return not person.place or travel.is_open(world, content, person.place)


def counter_refusal(world, content, person, counter: str) -> str:
    """Why this counter cannot serve the person now, or empty."""
    if not getattr(person, "controlled_by", ""):
        return "only a player's character shops here"
    if not enabled(content):
        return "there is nothing for sale here"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    if not _open(world, content, person):
        return "it is shut"
    if counter != "market" and keeper(world, content, counter, person.region, person.place) is None:
        return "no one is here to serve you"
    return ""


# --- the stock ------------------------------------------------------------------------------------------------------------------------------

def stock(world, content, counter: str, region_id: str) -> list[Gear]:
    """The unclaimed pieces on the ground in the region that are listed at this counter, cheapest first."""
    found = [g for g in world.gear.values() if g.owner is None and g.custody is None and g.region == region_id and g.listed == counter]
    return sorted(found, key=lambda g: (gear.worth(world, g), g.id))


def smith_price(world, content, item: Gear) -> float:
    return round(gear.worth(world, item) * cfg(content)["stock_markup"], 2)


def tax_of(content, counter: str, base: float) -> float:
    """What the market adds to the smith's price, which is a tax; the smithy and the workshop add nothing."""
    return round(base * cfg(content)["market"]["markup"], 2) if counter == "market" else 0.0


def left_for_cpus(world, item: Gear) -> int:
    """Unclaimed pieces of this kind lying in the region, listed or not: what the computers can still take up."""
    return len(gear.on_ground(world, item.region, item.kind))


def floor_problem(world, content, item: Gear) -> str:
    if left_for_cpus(world, item) - 1 < cfg(content)["keep_for_cpus"]:
        return "the makers keep the last few for their own people"
    return ""


def haggled(world, person, amount: float) -> float:
    """What a buyer with the Haggler skill pays for a price (`haggle_buy`: 5% less); the price as it was for everyone else."""
    from .skills import passive_total
    share = passive_total(world, person, "haggle_buy")
    return round(amount * (1.0 - share), 2) if share else amount


def piece_refusal(world, content, person, counter: str, item_id) -> str:
    """Why this listed piece cannot be bought now, or empty."""
    item = world.gear.get(item_id)
    if item is None or item.owner is not None or item.custody is not None or item.region != person.region or item.listed != counter:
        return "it is not for sale here any more"
    reason = floor_problem(world, content, item)
    if reason:
        return reason
    cost = haggled(world, person, smith_price(world, content, item))
    if _coin(world, person) + 1e-9 < cost + tax_of(content, counter, cost):
        return "cannot afford it"
    return ""


def _coin(world, person) -> float:
    from .rules import coin_of
    return coin_of(world, person)


# --- the basic tier -------------------------------------------------------------------------------------------------------------------------

def _item_of(world, type_id: str, material: str, quality: str) -> Gear:
    """A piece that exists only to be priced or shown: it is not put in the world."""
    info = gear.category_info(world.content, type_id)
    return Gear(id="preview", kind=info["kind"], category=type_id, slot=info["slot"], material=material, quality=quality, region="")


def basic_offers(world, content, counter: str, region_id: str, keeper_) -> list[dict]:
    """The plain tier at a counter: [{type, recipe, material, inputs, level, price, ok, reason}]. Each follows a recipe of this counter's makers."""
    if counter == "market":
        return []
    makers = cfg(content)["counters"].get(counter, [])
    table = recipes(content)
    out = []
    for row in cfg(content)["basic"]:
        rec = table.get(row["recipe"])
        if rec is None or rec["maker"] not in makers or row["type"] not in content.config["gear"]["categories"]:
            continue
        piece = _item_of(world, row["type"], rec["material"], cfg(content)["basic_grade"])
        price = round(gear.worth(world, piece) * cfg(content)["basic_markup"], 2)
        reason = ""
        if keeper_ is None:
            reason = "no one is here to serve you"
        elif keeper_.level < rec["level"]:
            reason = "no one here is skilled enough to make it"
        else:
            short = short_of(world, rec["inputs"])
            if short:
                reason = _out_of(short)
        out.append({"type": row["type"], "recipe": row["recipe"], "material": rec["material"], "inputs": rec["inputs"], "level": rec["level"],
                    "price": price, "ok": not reason, "reason": reason})
    return out


def basic_refusal(world, content, person, counter: str, type_id) -> str:
    offer = next((o for o in basic_offers(world, content, counter, person.region, keeper(world, content, counter, person.region, person.place))
                  if o["type"] == type_id), None)
    if offer is None:
        return "that is not sold here"
    if not offer["ok"]:
        return offer["reason"]
    if _coin(world, person) + 1e-9 < haggled(world, person, offer["price"]):
        return "cannot afford it"
    return ""


# --- buying ---------------------------------------------------------------------------------------------------------------------------------

def buy_refusal(world, content, person, counter: str, choices: dict) -> str:
    """Why a purchase cannot be made: the counter's own state first, and with a choice named, that choice. With none, only whether anything is for sale."""
    reason = counter_refusal(world, content, person, counter)
    if reason:
        return reason
    choices = choices or {}
    if "piece" in choices:
        return piece_refusal(world, content, person, counter, choices["piece"])
    if "basic" in choices:
        return basic_refusal(world, content, person, counter, choices["basic"])
    keeper_ = keeper(world, content, counter, person.region, person.place)
    if stock(world, content, counter, person.region) or any(o["ok"] for o in basic_offers(world, content, counter, person.region, keeper_)):
        return ""
    return "nothing is for sale here just now"


def _treasury(world, region_id: str):
    return treasury_of(world, region_id) or purse_of(world, region_id)


def buy(world, content, person, counter: str, choices: dict) -> str:
    """Make the purchase the choices name (a listed piece, or a basic type). Returns the words the log adds: ", Iron longsword for 5 coin"."""
    choices = choices or {}
    buyer = person_account(world, person)
    if "piece" in choices:
        item = world.gear[choices["piece"]]
        base = haggled(world, person, smith_price(world, content, item))
        tax = tax_of(content, counter, base)
        words = gear.label(item)
        maker = world.npcs.get(item.maker) if item.maker else None
        payee = person_account(world, maker) if counter == "market" and maker is not None and maker.id != person.id else None
        if counter != "market":
            keeper_ = keeper(world, content, counter, person.region, person.place)
            payee = person_account(world, keeper_)
        if payee is None:
            payee = _treasury(world, person.region)
        paid = _pay(world, buyer, payee, base, f"{person.name} buys {words}")
        if tax:
            paid += _pay(world, buyer, _treasury(world, person.region), tax, f"{person.name} pays the market's tax on {words}")
        item.owner = person.id
        item.stowed = True
        item.listed = ""
        item.region = person.region
        return f", {words} for {_c(paid)} coin" + (f" ({_c(tax)} of it the market's tax)" if tax else "")
    offer = next(o for o in basic_offers(world, content, counter, person.region, keeper(world, content, counter, person.region, person.place))
                 if o["type"] == choices["basic"])
    keeper_ = keeper(world, content, counter, person.region, person.place)
    take_inputs(world, offer["inputs"], person.region)
    name = made_name(content, offer["type"], recipes(content)[offer["recipe"]]["names"])
    item = gear.make_item(world, person.region, offer["type"], offer["material"], cfg(content)["basic_grade"], owner=person.id, name=name)
    item.stowed = True
    item.maker = keeper_.id
    paid = _pay(world, buyer, person_account(world, keeper_), haggled(world, person, offer["price"]), f"{person.name} buys {gear.label(item)}")
    return f", {gear.label(item)} for {_c(paid)} coin"


def _pay(world, src, dst, amount: float, reason: str) -> float:
    """Move coin to the payee, or burn it if there is none (a region with no treasury and no settlement purse)."""
    if dst is None:
        return burn(world, src, amount, reason)
    return transfer(world, src, dst, amount, reason)


# --- commissions ----------------------------------------------------------------------------------------------------------------------------

def _num(x: float) -> str:
    r = round(x, 1)
    return f"{r:g}"


def bag_supply(content, person, rec: dict) -> dict:
    """What a customer's own bag supplies of a recipe's inputs: each input the bag holds in full, as {material: quantity}. Empty for no customer."""
    have = (getattr(person, "inventory", None) or {}) if person is not None else {}
    return {m: q for m, q in rec["inputs"].items() if have.get(m, 0.0) + 1e-9 >= q}


def credit_for(content, supplied: dict) -> float:
    """The coin the customer's own material is worth, taken off an order: each unit at the material's base price (market.base_prices)."""
    prices = content.config["market"]["base_prices"]
    return round(sum(prices.get(m, 0.0) * q for m, q in supplied.items()), 2)


def commission_options(world, content, counter: str, region_id: str, keeper_, person=None) -> list[dict]:
    """What a counter takes orders for: [{type, label, family, materials: [{material, recipe, source, from_text, credit, level, inputs, ok, reason, low, high, best}]}],
    by family. With a customer, a recipe whose main material their bag holds in full is also offered `from your bag` (listed first, for the work only:
    the material's worth is taken off); the same recipe is offered `from the region` (source "region": the realm's stock, which the makers draw on). Without one, only that."""
    if counter == "market":
        return []
    makers = cfg(content)["counters"].get(counter, [])
    best = gear.quality_cap(content, keeper_.level) if keeper_ is not None else "F"
    worst = gear.GRADES[max(0, gear.GRADES.index(best) - 2)]
    markup = cfg(content)["commission_markup"]
    by_type: dict[str, dict] = {}
    for rid, rec in sorted(recipes(content).items()):
        if rec["maker"] not in makers:
            continue
        for type_id in types_of(content, rec["category"]):
            if type_id not in content.config["gear"]["categories"]:
                continue
            low = round(gear.worth(world, _item_of(world, type_id, rec["material"], worst)) * markup, 2)
            high = round(gear.worth(world, _item_of(world, type_id, rec["material"], best)) * markup, 2)
            entry = by_type.setdefault(type_id, {"type": type_id, "label": type_label(content, type_id, rec["names"]), "family": gear.family_of(content, type_id),
                                                 "kind": content.config["gear"]["categories"][type_id]["kind"], "materials": []})
            main = rec["material"]
            bag = bag_supply(content, person, rec)
            held = float((getattr(person, "inventory", None) or {}).get(main, 0.0)) if person is not None else 0.0
            in_stock = economy.pooled(world, main)
            for source in (["bag"] if main in bag else []) + ["region"]:
                supplied = bag if source == "bag" else {}
                reason = ""
                if keeper_ is None:
                    reason = "no one is here to serve you"
                elif keeper_.level < rec["level"]:
                    reason = f"needs a smith of level {rec['level']}"
                else:
                    short = short_of(world, rec["inputs"], supplied)
                    if short:
                        reason = _out_of(short)
                        if source == "region" and person is not None and 0 < held < rec["inputs"].get(main, 0) and main in short:
                            reason += f", and you carry {_num(held)} of the {rec['inputs'][main]} it takes"
                credit = credit_for(content, supplied)
                from_text = (f"from your bag (you have {_num(held)})" if source == "bag" else f"from the realm's stock ({_num(in_stock)} held)")
                entry["materials"].append({"material": main, "recipe": rid, "source": source, "from_text": from_text, "credit": credit, "level": rec["level"],
                                           "inputs": rec["inputs"], "supplied": supplied, "ok": not reason, "reason": reason, "low": round(max(0.0, low - credit), 2),
                                           "high": round(max(0.0, high - credit), 2), "best": best})
    order = {kind: n for n, kind in enumerate(("weapon", "armor", "focus", "trinket"))}
    return sorted(by_type.values(), key=lambda e: (order.get(e["kind"], 9), e["family"], e["type"]))


def queued(world, keeper_) -> int:
    """The orders this maker holds that are not yet done."""
    return sum(1 for g in world.gear.values() if g.custody == keeper_.id and not g.ready and g.job == "make")


def commission_refusal(world, content, person, counter: str, choices: dict) -> str:
    reason = counter_refusal(world, content, person, counter)
    if reason:
        return reason
    if counter == "market":
        return "orders are taken at the smithy and the workshop"
    keeper_ = keeper(world, content, counter, person.region, person.place)
    if queued(world, keeper_) >= cfg(content)["queue_max"]:
        return f"{keeper_.name} has as many orders as they can take"
    choices = choices or {}
    if "recipe" not in choices:
        return ""
    entry = next((o for o in commission_options(world, content, counter, person.region, keeper_, person) if o["type"] == choices.get("type")), None)
    source = choices.get("source", "region")   # an order that names no source is made from the realm's stock, as every order was (a computer's included)
    row = next((m for m in (entry or {}).get("materials", []) if m["recipe"] == choices["recipe"] and m["source"] == source), None)
    if row is None:
        return "you do not carry enough of it to supply it yourself" if source == "bag" else "that is not made here"
    if not row["ok"]:
        return row["reason"]
    if _coin(world, person) + 1e-9 < row["high"]:
        return "cannot afford it"
    return ""


def commission(world, content, person, counter: str, choices: dict) -> str:
    """Place the order: the piece is made now as the player's, in the keeper's custody and not ready. Returns the words the log adds."""
    keeper_ = keeper(world, content, counter, person.region, person.place)
    rec = recipes(content)[choices["recipe"]]
    type_id = choices["type"]
    name = made_name(content, type_id, rec["names"])
    item = gear.make_item(world, person.region, type_id, rec["material"], gear.quality_cap(content, keeper_.level), owner=person.id, name=name)
    item.stowed = True
    item.custody = keeper_.id
    item.commissioned = world.cycle
    item.ready = False
    item.job = "make"
    item.wish = {"recipe": choices["recipe"]}
    if choices.get("source") == "bag":   # the customer hands over their own material now: it leaves their bag, and its worth comes off the price when the piece is made
        supplied = bag_supply(content, person, rec)
        for m, q in supplied.items():
            person.inventory[m] = person.inventory.get(m, 0.0) - q
            if person.inventory[m] <= 1e-9:
                del person.inventory[m]
        item.wish.update(bag=supplied, credit=credit_for(content, supplied))
    ready = costs.ready_in(world, content, keeper_, item, world.cycle)
    return f", an order for {gear.label(item)} with {keeper_.name}" + (f", ready in about {costs.duration_label(ready, content)}" if ready else "")


def finish_refusal(world, content, smith, item_id) -> str:
    item = world.gear.get(item_id)
    if item is None or item.custody != smith.id or item.ready or item.job != "make":
        return "that order is not in the maker's hands"
    return ""


def finish(world, content, smith, item_id, rng) -> str:
    """The keeper makes an ordered piece: the grade is rolled as the forge rolls it, the inputs leave the realm's stock, the owner pays the keeper
    and the piece waits to be collected. If the owner or the material has gone the order lapses and costs nothing. Returns the words the log adds."""
    from .rules import _return_gear
    item = world.gear[item_id]
    owner = world.npcs.get(item.owner or "")
    rec = recipes(content).get((item.wish or {}).get("recipe", ""))
    words = gear.label(item)
    bag = (item.wish or {}).get("bag") or {}
    if owner is None or rec is None or short_of(world, rec["inputs"], bag):
        _refund(world, item)
        del world.gear[item.id]
        return f", but the order for {words} lapsed: the material is gone"
    from .skills import passive_total
    cap = gear.quality_cap(content, smith.level)
    quality = gear.roll_quality(content, cap, rng)
    craft = passive_total(world, smith, "craft")
    if craft and rng.random() < craft and quality != cap:
        quality = gear.GRADES[min(gear.GRADES.index(quality) + 1, gear.GRADES.index(cap))]
    item.quality = quality
    price = haggled(world, owner, round(max(0.0, round(gear.worth(world, item) * cfg(content)["commission_markup"], 2) - float((item.wish or {}).get("credit", 0.0))), 2))
    if _coin(world, owner) + 1e-9 < price:
        _refund(world, item)
        del world.gear[item.id]
        return f", but the order for {words} lapsed: {owner.name}'s purse was short"
    take_inputs(world, rec["inputs"], smith.region, bag)   # what the customer handed over was taken at the order
    paid = transfer(world, person_account(world, owner), person_account(world, smith), price, f"{owner.name} pays for {gear.label(item)}")
    item.maker = smith.id
    item.made_cycle = world.cycle
    item.job = ""
    item.wish = None
    _return_gear(world, item)
    return f", and {gear.label(item)} (grade {item.quality}) is ready for {owner.name} at {_c(paid)} coin"


def _refund(world, item: Gear) -> None:
    """A lapsed order gives back the material its customer handed over."""
    bag = (item.wish or {}).get("bag")
    owner = world.npcs.get(item.owner or "") if bag else None
    if owner is not None:
        for m, q in bag.items():
            owner.inventory[m] = owner.inventory.get(m, 0.0) + q


def lapse_unfinished(world, smith_id: str) -> None:
    """A maker has died: the orders they had not made lapse (a piece made of nothing is not handed over). Orders already made and paid are the owner's."""
    for item in [g for g in world.gear.values() if g.custody == smith_id and g.job == "make" and not g.ready]:
        _refund(world, item)
        del world.gear[item.id]


# --- what the page shows --------------------------------------------------------------------------------------------------------------------

def view(world, content, person, counter: str, mode: str) -> dict:
    """The shop card for a counter: what is for sale, with prices and the reason anything cannot be bought, and for an order what can be asked for.
    Reads only."""
    from . import equipment
    out = {"counter": counter, "mode": mode, "coin": round(_coin(world, person), 2), "stock": [], "basic": [], "options": [],
           "refusal": counter_refusal(world, content, person, counter), "turnaround_beats": cfg(content)["commission_turnaround"],
           "markup": cfg(content)["commission_markup"], "tax": cfg(content)["market"]["markup"] if counter == "market" else 0.0}
    keeper_ = keeper(world, content, counter, person.region, person.place) if counter != "market" else None
    if keeper_ is not None:
        out["keeper"] = {"id": keeper_.id, "name": keeper_.name, "level": keeper_.level, "best_grade": gear.quality_cap(content, keeper_.level)}
    if mode == "commission":
        out["options"] = commission_options(world, content, counter, person.region, keeper_, person)
        out["queued"], out["queue_max"] = (queued(world, keeper_) if keeper_ is not None else 0), cfg(content)["queue_max"]
        ready = costs.ready_in(world, content, keeper_, None, world.cycle, cfg(content)["commission_turnaround"]) if keeper_ is not None else None
        out["ready_in"] = costs.duration_label(ready, content) if ready else ""
        return out
    for item in stock(world, content, counter, person.region):
        base = haggled(world, person, smith_price(world, content, item))
        row = equipment.piece(world, content, person, item)
        row.update({"price": base + tax_of(content, counter, base), "tax": tax_of(content, counter, base), "reason": piece_refusal(world, content, person, counter, item.id)})
        out["stock"].append(row)
    out["stock"].sort(key=lambda r: (bool(r["reason"]), r["price"], r["id"]))   # what can be bought first, cheapest first
    for offer in basic_offers(world, content, counter, person.region, keeper_):
        piece = _item_of(world, offer["type"], offer["material"], cfg(content)["basic_grade"])
        piece.name = ""
        row = equipment.piece(world, content, person, piece)
        row.update({"basic": offer["type"], "name": type_label(content, offer["type"], recipes(content)[offer["recipe"]]["names"]), "price": haggled(world, person, offer["price"]), "ok": offer["ok"], "inputs": offer["inputs"],
                    "reason": offer["reason"] or ("cannot afford it" if _coin(world, person) + 1e-9 < haggled(world, person, offer["price"]) else "")})
        out["basic"].append(row)
    return out


# --- the world's start ----------------------------------------------------------------------------------------------------------------------

def start_materials(world, content) -> None:
    """Each maker of a kind in config shop.start_material adds that to the stock of the region they live in, so a region with no iron or no wool
    can still make the plain tier at once. A stopgap: material is gathered properly with the labour classes (G18)."""
    table = cfg(content)["start_material"]
    for npc in sorted(world.npcs.values(), key=lambda n: n.id):
        stock_ = world.regions[npc.region].stock if npc.region in world.regions else None
        for material, qty in (table.get(npc.archetype) or {}).items():
            if stock_ is not None:
                stock_[material] = stock_.get(material, 0.0) + float(qty)


def problems(content) -> list[str]:
    """Content checks for config `shop`: its numbers, the makers of each counter, the starting material, and each plain piece's type and recipe."""
    if not enabled(content):
        return []
    out, c = [], cfg(content)
    for key in ("stock_markup", "basic_markup", "commission_markup"):
        if not isinstance(c[key], (int, float)) or c[key] <= 0:
            out.append(f"config shop.{key}: must be a number above 0")
    for key in ("commission_turnaround", "queue_max", "keep_for_cpus"):
        if isinstance(c[key], bool) or not isinstance(c[key], int) or c[key] < (0 if key == "keep_for_cpus" else 1):
            out.append(f"config shop.{key}: must be a whole number" + ("" if key == "keep_for_cpus" else ", 1 or more"))
    if c["basic_grade"] not in gear.GRADES:
        out.append(f"config shop.basic_grade: {c['basic_grade']!r} is not a grade")
    share, markup = c["market"].get("share", 0), c["market"].get("markup", 0)
    if not (isinstance(share, (int, float)) and 0 <= share <= 1):
        out.append("config shop.market.share: must be between 0 and 1")
    if not (isinstance(markup, (int, float)) and markup >= 0):
        out.append("config shop.market.markup: must be 0 or more")
    for counter, makers in c["counters"].items():
        if counter not in COUNTERS or counter == "market":
            out.append(f"config shop.counters: {counter!r} is not a counter with makers (smithy or workshop)")
        for maker in makers:
            if maker not in content.archetypes:
                out.append(f"config shop.counters.{counter}: {maker!r} is not an archetype")
    materials = content.config["gear"]["materials"]
    for archetype, table in c["start_material"].items():
        if archetype not in content.archetypes:
            out.append(f"config shop.start_material: {archetype!r} is not an archetype")
        for material, qty in (table or {}).items():
            if material not in content.config["market"]["base_prices"] and material not in materials:
                out.append(f"config shop.start_material.{archetype}: {material!r} is not a material")
            if not isinstance(qty, (int, float)) or qty < 0:
                out.append(f"config shop.start_material.{archetype}.{material}: must be 0 or more")
    table = recipes(content)
    seen = set()
    for row in c["basic"]:
        if row.get("type") not in content.config["gear"]["categories"]:
            out.append(f"config shop.basic: {row.get('type')!r} is not a type of gear")
        if row.get("recipe") not in table:
            out.append(f"config shop.basic: {row.get('recipe')!r} is not a recipe")
        elif row.get("type") in content.config["gear"]["categories"] and gear.family_of(content, row["type"]) != gear.family_of(content, types_of(content, table[row["recipe"]]["category"])[0]):
            out.append(f"config shop.basic: recipe {row['recipe']!r} makes another family of gear than {row['type']!r}")
        if row.get("type") in seen:
            out.append(f"config shop.basic: {row.get('type')!r} is listed twice")
        seen.add(row.get("type"))
    return out
