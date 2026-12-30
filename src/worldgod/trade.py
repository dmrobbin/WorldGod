"""The Trade window's engine (G14 T31): one place to buy and sell at a counter, instead of one action for every purchase and every sale.

A vendor is a counter where a player's character trades: the market board, the smithy, the workshop, the guild hall and a healer at the infirmary. Each has one `trade_*` action
(config `trade.vendors` names it, with the per-item actions its lines run). The per-item actions (`buy_gear`, `sell_at_market`, `buy_camp_kit`, ...) stay: they are how a CPU trades,
and they are what a line of a basket does here, through the very same functions, so a price, the market's tax, the Haggler skill and the purse of whoever pays are exactly what they were.
The menu marks them `unlisted` (agents.player_menu) and the page's lists show the one Trade row.

A basket is {"sell": [{"item", "qty"}], "buy": [{"key", "qty"}]}. The keys of what a vendor sells are the view's own: "piece:<gear id>", "basic:<type>", "kit", "lore:<item>", "essence", "potion".
Everything is done at once and nothing is done on its own: what is sold is settled first (so it can pay for what is bought), then what is bought, in the order given. `refusal` says
why a basket cannot be done, checking it whole on a copy of the world; `apply` does it. Time: every line is an instant transaction, so a basket takes none; `basket_beats` is the dearest
single line's time, which is the most a basket may cost.
Nothing here draws a random number.
"""
from __future__ import annotations

import copy

from . import counter, economy, equipment, gear, lore, potions, quests, shop, spellbooks, travel
from .money import coins
from .rules import coin_of

DEFAULTS = {"max_line": 20, "notes": {}, "gear_words": {"weapon": "weapons", "armor": "armour", "focus": "foci", "trinket": "rings and charms"}}


class Refused(Exception):
    """A line of a basket cannot be done: the words say which and why."""


def cfg(content) -> dict:
    return {**DEFAULTS, **((content.config.get("trade") or {}))}


def vendor_specs(content) -> dict:
    return dict((cfg(content).get("vendors")) or {})


def line_actions(content) -> set:
    """The per-item actions a vendor's lines run: the menu marks them unlisted, because the Trade row does them."""
    out = set()
    for spec in vendor_specs(content).values():
        out.update(spec.get("buy") or [])
        if spec.get("sell"):
            out.add(spec["sell"])
    return out


def vendor_of_line(content) -> dict:
    """{per-item action: the `trade_*` action whose window does it}: a goal's button for "Buy a healing potion" opens that window."""
    out = {}
    for vendor, spec in vendor_specs(content).items():
        for a in [*(spec.get("buy") or []), *([spec["sell"]] if spec.get("sell") else [])]:
            out.setdefault(a, vendor)
    return out


def _sell_kinds(spec: dict) -> list:
    """The kinds of gear (weapon, armor, focus, trinket) this counter buys of a player, or none."""
    return list(spec.get("sell_gear") or [])


def _kind_words(content, kinds) -> str:
    """"weapons and armour": what the counter buys, as the refusal names it."""
    words = [cfg(content)["gear_words"].get(k, k) for k in kinds]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _gear_counter(content, spec: dict) -> str:
    """The shelf a piece sold here goes on: the counter whose stock this vendor's buy action sells ("smithy", "market")."""
    counters = _counters(content, spec)
    return counters[0] if counters else ""


def _fx(content, action_id: str) -> dict:
    return content.actions[action_id].get("effects") or {}


def _c(amount: float) -> str:
    return shop._c(amount)


def _plain(item: str) -> str:
    return item.replace("_", " ").capitalize()


# --- who may trade, and where ---------------------------------------------------------------------------------------------------------------------

def _counters(content, spec: dict) -> list:
    """The gear counters this vendor's buy actions sell at: ["smithy"], ["market"], ..."""
    return [_fx(content, a)["buy_gear"] for a in spec.get("buy") or [] if _fx(content, a).get("buy_gear")]


def _sells_to(content, spec: dict) -> str:
    """Who pays for what a player sells here ("market" or "guild"), or ''."""
    return _fx(content, spec["sell"]).get("sell_goods", "") if spec.get("sell") else ""


def _healer(world, content, action_id: str, target_id):
    return world.npcs.get(target_id) if content.actions[action_id].get("target") == "healer_in_region" else None


def gate(world, content, person, action_id: str, target_id=None) -> str:
    """Why this counter cannot be traded at now ('' if it can): the same reasons the per-item actions give before anything is chosen."""
    spec = vendor_specs(content).get(action_id)
    if spec is None:
        return "there is nothing to trade here"
    if not getattr(person, "controlled_by", ""):
        return "only a player's character trades here"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    if person.place and not travel.is_open(world, content, person.place):
        return "it is shut"
    for where in _counters(content, spec):
        if where != "market" and shop.keeper(world, content, where, person.region, person.place) is None:
            return "no one is here to serve you"
    if (_sells_to(content, spec) == "guild" or any(_fx(content, a).get("buy_camp_kit") for a in spec.get("buy") or [])) and counter.guild_of(world, person.region) is None:
        return "there is no guild here"
    if content.actions[action_id].get("target") == "healer_in_region":
        healer = _healer(world, content, action_id, target_id)
        if healer is None or not potions.can_sell(content, healer):
            return "not a healer who sells potions"
    return ""


# --- what a vendor sells ----------------------------------------------------------------------------------------------------------------------------

def _no_coin_reason(reason: str) -> str:
    """The window works out what a purse can afford as the basket grows, so a line carries only the reasons that are not about coin."""
    return "" if reason in ("cannot afford it", "cannot afford the essence") else reason


def _line(key, action, name, kind, price, maximum, **extra) -> dict:
    out = {"key": key, "action": action, "name": name, "kind": kind, "price": round(float(price), 2), "tax": 0.0, "max": int(maximum), "reason": "", "grade": "", "note": ""}
    out.update(extra)
    return out


def _cap(content, n: float) -> int:
    return int(max(0, min(cfg(content)["max_line"], n)))


def _gear_lines(world, content, person, action_id: str, where: str) -> list:
    view = shop.view(world, content, person, where, "buy")
    out = []
    for row in view["stock"]:
        reason = _no_coin_reason(row["reason"])
        out.append(_line(f"piece:{row['id']}", action_id, row["name"], row.get("family_label") or ((row.get("weight_label") or "") + " armour").strip(), row["price"],
                         0 if reason else 1, tax=row["tax"], reason=reason, grade=row["grade"], material=row["material"], bonus=row["bonus"], trait=row["trait"], note=row["note"],
                         hands=row["hands"], gear=True))
    for row in view["basic"]:
        reason = _no_coin_reason(row["reason"])
        made = min((int((economy.pooled(world, m) + 1e-9) // q) for m, q in row["inputs"].items() if q > 0), default=1)   # what the makers draw on is the whole realm's stock (T32)
        out.append(_line(f"basic:{row['basic']}", action_id, row["name"], row.get("family_label") or ((row.get("weight_label") or "") + " armour").strip(), row["price"],
                         0 if reason else _cap(content, made), reason=reason, grade=row["grade"], material=row["material"], bonus=row["bonus"], trait=row["trait"], note=row["note"],
                         hands=row["hands"], gear=True, made=True, inputs=row["inputs"]))
    return out


def _supply_lines(world, content, person, action_id: str, notes: dict) -> list:
    """The one-of-a-kind and the by-the-dozen goods: a camp kit, a map, a guide, brood essence, a potion."""
    fx = _fx(content, action_id)
    if fx.get("buy_camp_kit"):
        item = content.config["combat"]["camp_item"]
        reason = _no_coin_reason(counter.camp_kit_refusal(world, content, person))
        return [_line("kit", action_id, _plain(item), "Supplies", counter.camp_kit_price(content), 0 if reason else cfg(content)["max_line"], reason=reason, note=notes.get(item, ""))]
    if fx.get("buy_lore"):
        item = fx["buy_lore"]
        reason = _no_coin_reason(lore.buy_refusal(world, content, person, item))
        return [_line(f"lore:{item}", action_id, lore.item_label(content, item) or _plain(item), "Lore", lore.price(content, item), 0 if reason else 1, reason=reason, note=notes.get(item, ""))]
    if fx.get("buy_essence"):
        region = world.regions.get(person.region)
        grades = [g for g in "FEDCBA" if region is not None and region.stock.get(f"brood_essence_{g}", 0.0) >= 1.0]
        if not grades:
            return []
        grade = grades[-1]
        have = int(region.stock.get(f"brood_essence_{grade}", 0.0) + 1e-9)
        return [_line("essence", action_id, f"Brood essence", "Essence", gear.essence_price(content, grade), _cap(content, have), grade=grade, note=notes.get("essence", ""))]
    if fx.get("buy_potion"):
        item = content.config["combat"]["potion_item"]
        return [_line("potion", action_id, _plain(item), "Supplies", potions.price(content), cfg(content)["max_line"], note=notes.get(item, ""))]
    return []


def _sell_lines(world, content, person, spec: dict) -> list:
    where = _sells_to(content, spec)
    out = []
    for item in counter.sellable(world, content, person):
        have = float((person.inventory or {}).get(item, 0.0))
        units, coin = counter.quote(world, content, person, item, where)
        whole = spellbooks.parse(content, item) is not None
        reason = ""
        if units <= 0:
            reason = counter.sell_refusal(world, content, person, item, where) or "the buyer cannot pay for it just now"
        out.append({"key": item, "item": item, "name": counter.label(item, content), "kind": ("Spell scroll" if item.startswith("scroll") else "Spell book") if whole else "Material",
                    "have": round(have, 2), "unit": counter._unit(world, content, person, item, where), "max": round(units, 2), "whole": whole, "reason": reason,
                    "partial": units + 1e-9 < have})
    return out


def _gear_sell_lines(world, content, person, spec: dict) -> list:
    """Each piece the character wears or carries, with the price this counter pays, or the reason it will not buy it (a smithy takes no ring)."""
    kinds = _sell_kinds(spec)
    out = []
    for item in counter.gear_to_sell(world, content, person):
        row = equipment.piece(world, content, person, item)
        reason = counter.gear_sale_refusal(world, content, person, item.id, kinds, spec["label"], _kind_words(content, kinds))
        out.append({"key": f"piece:{item.id}", "item": f"piece:{item.id}", "name": row["name"], "kind": row["family_label"] or (row["weight_label"] + " armour").strip(), "gear": True,
                    "worn": bool(row["worn"]), "slot": item.slot, "have": 1.0, "unit": counter.gear_unit(world, content, person, item), "max": 0 if reason else 1, "whole": True,
                    "reason": reason, "partial": False, "grade": row["grade"], "material": row["material"], "bonus": row["bonus"], "trait": row["trait"], "hands": row["hands"],
                    "quest_warning": quests.sale_warning(world, content, person, item)})   # a System quest that fails if this piece is sold says so (the page asks before it sells)
    return out


def view(world, content, person, action_id: str, target_id=None) -> dict:
    """The Trade window's whole content: {"vendor", "where", "coin", "refusal", "buy": [lines], "sell": [lines], "sell_note", "time"}. Reads only."""
    spec = vendor_specs(content).get(action_id)
    if spec is None:
        raise ValueError("there is nothing to trade here")
    notes = cfg(content).get("notes") or {}
    healer = _healer(world, content, action_id, target_id)
    out = {"action": action_id, "target": target_id, "vendor": spec["label"], "title": f"Trade with {healer.name}" if healer is not None else f"Trade at {spec['label']}",
           "coin": round(coin_of(world, person), 2), "refusal": gate(world, content, person, action_id, target_id), "buy": [], "sell": [], "buy_note": "", "sell_note": "",
           "time": {"kind": "instant", "beats": basket_beats(content, spec), "label": ""}, "max_line": cfg(content)["max_line"]}
    if healer is not None:
        out["keeper"] = {"id": healer.id, "name": healer.name}
    if out["refusal"]:
        return out
    for a in spec.get("buy") or []:
        fx = _fx(content, a)
        if fx.get("buy_gear"):
            if shop.enabled(content):
                out["buy"] += _gear_lines(world, content, person, a, fx["buy_gear"])
                keeper_ = shop.keeper(world, content, fx["buy_gear"], person.region, person.place) if fx["buy_gear"] != "market" else None
                if keeper_ is not None:
                    out["keeper"] = {"id": keeper_.id, "name": keeper_.name, "level": keeper_.level, "best_grade": gear.quality_cap(content, keeper_.level)}
                if fx["buy_gear"] == "market":
                    out["buy_note"] = f"The market adds {round(shop.cfg(content)['market']['markup'] * 100)} percent to the maker's price. The extra is a tax and goes to the realm."
        else:
            out["buy"] += _supply_lines(world, content, person, a, notes)
    where = _sells_to(content, spec)
    kinds = _sell_kinds(spec)
    board = counter.board(content)["tax"]
    if where:
        out["sell"] = _sell_lines(world, content, person, spec)
        share = content.config["guild"]["sell_share"]
        out["sell_note"] = (f"The market buys materials, spell books and scrolls at the region's price, less {round(board * 100)} percent tax."
                            if where == "market" else
                            f"The guild buys materials, spell books and scrolls at {round(share * 100)} percent of the region's price, from its own purse.")
    if kinds:
        out["sell"] += _gear_sell_lines(world, content, person, spec)
        everything = set(kinds) >= set(cfg(content)["gear_words"])
        sentence = "It also buys" if out["sell_note"] else f"{spec['label'].capitalize()} buys"
        out["sell_note"] = ((out["sell_note"] + " " if out["sell_note"] else "") +
                            f"{sentence} {'any gear' if everything else _kind_words(content, kinds)}, worn or in your pack, at {round((1 - board) * 100)} percent of "
                            f"{'its' if everything else 'their'} worth and puts {'it' if everything else 'them'} on its shelf. A worn piece comes off first.")
    if out["sell_note"]:
        out["sell_note"] += " Nothing else you carry is bought here."
    return out


def detail(world, content, person, action_id: str, target_id, key: str) -> dict:
    """What the page shows beside a line of the window: for a piece of gear what it is and what it would change on you, for the rest what it is for. Reads only."""
    spec = vendor_specs(content).get(action_id)
    if spec is None:
        raise ValueError("there is nothing to trade here")
    kind, _, ident = key.partition(":")
    mine = world.gear.get(ident) if kind == "piece" else None
    if mine is not None and mine.owner == person.id and _sell_kinds(spec):   # a piece of the character's own, on the Sell tab: what parting with it costs them
        return {"key": key, "sale": {**equipment.loss_if_sold(world, content, person, mine), "pays": counter.gear_unit(world, content, person, mine)}}
    if kind in ("piece", "basic"):
        where = next((_fx(content, a)["buy_gear"] for a in spec.get("buy") or [] if _fx(content, a).get("buy_gear")), None)
        if where is None:
            raise ValueError("that is not sold here")
        if kind == "piece":
            item = world.gear.get(ident)
            if item is None or item.listed != where:
                raise ValueError("it is not for sale here any more")
        else:
            offer = next((o for o in shop.basic_offers(world, content, where, person.region, shop.keeper(world, content, where, person.region, person.place)) if o["type"] == ident), None)
            if offer is None:
                raise ValueError("that is not sold here")
            item = shop._item_of(world, offer["type"], offer["material"], shop.cfg(content)["basic_grade"])
            item.name = ""
            item.id = "preview-" + ident
        return {"key": key, "compare": equipment.compare_for_sale(world, content, person, item)}
    line = next((l for l in view(world, content, person, action_id, target_id)["buy"] if l["key"] == key), None)
    if line is None:
        raise ValueError("that is not sold here")
    return {"key": key, "note": line["note"]}


# --- the basket -------------------------------------------------------------------------------------------------------------------------------------

def _number(x, whole: bool) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise Refused("a quantity must be a number")
    if x <= 0:
        raise Refused("a quantity must be above nothing")
    if whole and abs(x - round(x)) > 1e-9:
        raise Refused("that is only sold whole")
    return float(round(x)) if whole else float(x)


def _ops(world, content, person, spec: dict, basket) -> list:
    """The basket as the things to do, sales first: [{"kind": "sell"|"buy", "key", "qty", ...}]. Refused if it is malformed or names something this vendor does not deal in."""
    if not isinstance(basket, dict):
        raise Refused("nothing is in the basket")
    sells, buys, ops = basket.get("sell") or [], basket.get("buy") or [], []
    if not isinstance(sells, list) or not isinstance(buys, list):
        raise Refused("the basket is not understood")
    where, taken = _sells_to(content, spec), set()
    for row in sells:
        item = row.get("item") if isinstance(row, dict) else None
        if isinstance(item, str) and item.startswith("piece:"):
            ops.append(_gear_op(world, content, person, spec, item, row, taken))
            continue
        if not where or item not in counter.sellable(world, content, person):
            raise Refused(f"{_plain(str(item))} is not something you can sell here")
        if item in taken:
            raise Refused(f"{counter.label(item, content)} is in the basket twice")
        taken.add(item)
        qty = _number(row.get("qty"), spellbooks.parse(content, item) is not None)
        ops.append({"kind": "sell", "key": item, "item": item, "qty": qty, "where": where, "name": counter.label(item, content),
                    "words": counter.label(item, content) if spellbooks.parse(content, item) is not None else item.replace("_", " ")})
    bought = set()
    for row in buys:
        key = row.get("key") if isinstance(row, dict) else None
        op = _buy_op(world, content, spec, key)
        if op is None:
            raise Refused(f"{key} is not sold here")
        if key in bought:
            raise Refused(f"{op['name']} is in the basket twice")
        bought.add(key)
        op["qty"] = _number(row.get("qty"), True)
        if op["qty"] > cfg(content)["max_line"]:
            raise Refused(f"{op['name']}: no more than {cfg(content)['max_line']} at a time")
        ops.append(op)
    if not ops:
        raise Refused("nothing is in the basket")
    return ops


def _gear_op(world, content, person, spec: dict, key: str, row: dict, taken: set) -> dict:
    """A piece of the character's own, sold to this counter: one, whole. Whether the counter will take it is the dry run's to say."""
    item = world.gear.get(key.partition(":")[2])
    if not _sell_kinds(spec) or item is None or item.owner != person.id:
        raise Refused("that is not a piece you can sell here")
    name = gear.label(item)
    if key in taken:
        raise Refused(f"{name} is in the basket twice")
    taken.add(key)
    if _number(row.get("qty"), True) != 1:
        raise Refused(f"{name}: a piece is sold one at a time")
    return {"kind": "sell", "gear": True, "key": key, "item": key, "qty": 1.0, "counter": _gear_counter(content, spec), "who": spec["label"], "kinds": _sell_kinds(spec),
            "name": name, "words": name}


def _buy_op(world, content, spec: dict, key):
    kind, _, ident = str(key).partition(":")
    for a in spec.get("buy") or []:
        fx = _fx(content, a)
        if kind in ("piece", "basic") and fx.get("buy_gear"):
            return {"kind": "buy", "key": key, "action": a, "counter": fx["buy_gear"], "choices": {kind: ident}, "name": _gear_name(world, content, kind, ident)}
        if key == "kit" and fx.get("buy_camp_kit"):
            return {"kind": "buy", "key": key, "action": a, "name": _plain(content.config["combat"]["camp_item"])}
        if kind == "lore" and fx.get("buy_lore") == ident:
            return {"kind": "buy", "key": key, "action": a, "item": ident, "name": lore.item_label(content, ident) or _plain(ident)}
        if key == "essence" and fx.get("buy_essence"):
            return {"kind": "buy", "key": key, "action": a, "name": "Brood essence"}
        if key == "potion" and fx.get("buy_potion"):
            return {"kind": "buy", "key": key, "action": a, "name": _plain(content.config["combat"]["potion_item"])}
    return None


def _gear_name(world, content, kind: str, ident: str) -> str:
    if kind == "piece":
        item = world.gear.get(ident)
        return gear.label(item) if item is not None else "That piece"
    return shop.type_label(content, ident) if ident in content.config["gear"]["categories"] else _plain(ident)


def basket_beats(content, spec: dict, ops=None) -> int:
    """The time a basket takes, in beats: the dearest single line's. Every line of a vendor today is an instant transaction, so none."""
    from . import costs
    ids = [a for a in (spec.get("buy") or []) if ops is None or any(o.get("action") == a for o in ops)] + ([spec["sell"]] if spec.get("sell") and (ops is None or any(o["kind"] == "sell" for o in ops)) else [])
    return max([0] + [0 if content.actions[a].get("time", {}).get("kind") == "instant" else costs.time_of(content, content.actions[a])["beats"] for a in ids])


def _paid(world, person) -> float:
    return coin_of(world, person)


def _step(world, content, person, spec: dict, op: dict, target_id, mutate: bool) -> float:
    """One unit of a line, or with `mutate` False only the check that it can be done. Returns the coin it moved (paid positive, a sale's proceeds negative)."""
    before = _paid(world, person)
    name = op["name"]
    fx = _fx(content, op["action"]) if op["kind"] == "buy" else {}
    if op.get("gear"):
        piece_id = op["item"].partition(":")[2]
        reason = counter.gear_sale_refusal(world, content, person, piece_id, op["kinds"], op["who"], _kind_words(content, op["kinds"]))
        if reason:
            raise Refused(f"{name}: {reason}")
        if mutate:
            counter.sell_gear(world, content, person, piece_id, op["counter"])
        return before - _paid(world, person)
    if op["kind"] == "sell":
        reason = counter.sell_refusal(world, content, person, op["item"], op["where"])
        units = counter.quote(world, content, person, op["item"], op["where"])[0]
        if not reason and op["qty"] > units + 1e-9:
            reason = f"{'the market' if op['where'] == 'market' else 'the guild'} would take only {counter.amount(units)} of it"
        if reason:
            raise Refused(f"{name}: {reason}")
        if mutate:
            counter.sell(world, content, person, op["item"], op["where"], units=op["qty"])
        return before - _paid(world, person)
    if fx.get("buy_gear"):
        reason = shop.buy_refusal(world, content, person, op["counter"], op["choices"])
        if not reason and not mutate:
            return 0.0
        if reason:
            raise Refused(f"{name}: {reason}")
        shop.buy(world, content, person, op["counter"], op["choices"])
    elif fx.get("buy_camp_kit"):
        reason = counter.camp_kit_refusal(world, content, person)
        if reason:
            raise Refused(f"{name}: {reason}")
        if mutate:
            counter.buy_camp_kit(world, content, person)
    elif fx.get("buy_lore"):
        reason = lore.buy_refusal(world, content, person, op["item"])
        if reason:
            raise Refused(f"{name}: {reason}")
        if mutate:
            lore.buy(world, content, person, op["item"])
    elif fx.get("buy_essence"):
        reason = gear.essence_refusal(world, person)
        if reason:
            raise Refused(f"{name}: {reason}")
        if mutate:
            gear.buy_essence(world, person, person.name)
    elif fx.get("buy_potion"):
        healer = world.npcs.get(target_id)
        reason = potions.refusal(world, content, person, healer)
        if reason:
            raise Refused(f"{name}: {reason}")
        if mutate:
            potions.buy(world, content, person, healer)
    return before - _paid(world, person)


def _run(world, content, person, spec: dict, ops: list, target_id, mutate: bool = True) -> list:
    """Do every unit of every line in order, or (mutate False) check them one by one without doing any. Returns [(op, coin moved)]; raises Refused at the first that cannot be."""
    done = []
    for op in ops:
        moved = 0.0
        for _ in range(int(op["qty"]) if op["kind"] == "buy" else 1):
            moved += _step(world, content, person, spec, op, target_id, mutate)
        done.append((op, moved))
    return done


def _words(done: list) -> str:
    """The log's words for a done basket: "bought Iron longsword for 5 coin and 3 Camp kit for 18 coin; sold 7 iron for 12.3 coin"."""
    bought, sold = [], []
    for op, moved in done:
        if op["kind"] == "sell":
            sold.append(f"{op['words'] if op.get('gear') else counter.amount(op['qty']) + ' ' + op['words']} for {_c(-moved)} coin")
        else:
            bought.append(f"{op['name'] if op['qty'] == 1 else str(int(op['qty'])) + ' ' + op['name']} for {_c(moved)} coin")
    parts = []
    if bought:
        parts.append("bought " + " and ".join(bought))
    if sold:
        parts.append("sold " + " and ".join(sold))
    return "; ".join(parts)


def totals(world, content, person, action_id: str, target_id, basket) -> dict:
    """What a basket would cost and fetch at this window's prices: {"buy", "sell", "coin", "after"}. For the words of a refusal; the engine itself charges line by line."""
    spec = vendor_specs(content)[action_id]
    shown = view(world, content, person, action_id, target_id)
    prices = {line["key"]: line["price"] for line in shown["buy"]}
    units = {line["key"]: line["unit"] for line in shown["sell"]}
    ops = _ops(world, content, person, spec, basket)
    buy = sum(prices.get(op["key"], 0.0) * op["qty"] for op in ops if op["kind"] == "buy")
    sell = sum(units.get(op["key"], 0.0) * op["qty"] for op in ops if op["kind"] == "sell")
    coin = coin_of(world, person)
    return {"buy": round(buy, 2), "sell": round(sell, 2), "coin": round(coin, 2), "after": round(coin + sell - buy, 2)}


# The world's histories (what happened, the ledger and its index, decisions, snapshots, the xp log) are the bulk of a long game and no line of a basket reads one: a line only writes to
# them. The trial world gets empty ones, so trying a basket costs what the people and the gear cost to copy, not the whole history.
HISTORIES = ("events", "ledger", "ledger_index", "decisions", "snapshots", "xp_log")


def _trial_world(world, content):
    """A copy of the world to try a basket on: the rules and settings shared (a line does not change them), the histories empty, everything else copied."""
    memo = {id(content): content, id(world.settings): world.settings, id(content.config): content.config}
    for name in HISTORIES:
        log = getattr(world, name, None)
        if log is not None:
            memo[id(log)] = type(log)()
    return copy.deepcopy(world, memo)


def refusal(world, content, person, action_id: str, target_id, basket, deep: bool = True) -> str:
    """Why this basket cannot be done now ('' if it can): the counter's own state, then the basket's shape, then coin, then each line, the whole basket tried on a copy of the world
    so that a refusal leaves everything as it was. With `deep` False only the counter and the shape are checked (the rules' cheap check)."""
    reason = gate(world, content, person, action_id, target_id)
    if reason:
        return reason
    spec = vendor_specs(content)[action_id]
    try:
        ops = _ops(world, content, person, spec, basket)
    except Refused as why:
        return str(why)
    if not deep:
        return ""
    try:
        short = totals(world, content, person, action_id, target_id, basket)
        if short["after"] < -1e-6:
            return f"you are short by {_c(-short['after'])} coin"
        if sum(int(op["qty"]) if op["kind"] == "buy" else 1 for op in ops) == 1:
            _run(world, content, person, spec, ops, target_id, mutate=False)
        else:
            trial = _trial_world(world, content)
            _run(trial, content, trial.npcs[person.id], spec, ops, target_id)
    except Refused as why:
        return str(why)
    return ""


def apply(world, content, person, action_id: str, target_id, basket) -> str:
    """Do the basket the way the per-item actions would, one line after another. Returns the words the log adds (": bought ..."). The caller has asked `refusal` first."""
    spec = vendor_specs(content)[action_id]
    try:
        done = _run(world, content, person, spec, _ops(world, content, person, spec, basket), target_id)
    except Refused as why:
        return f": {why}"   # (cannot happen after `refusal`: the same state gave the same answer)
    return ": " + _words(done)


def problems(content) -> list:
    """Content checks for config `trade`: every vendor names real actions, and every line a vendor runs is an instant transaction (the Trade action is one, and a basket takes no time)."""
    out = []
    for action_id, spec in vendor_specs(content).items():
        if action_id not in content.actions:
            out.append(f"config trade.vendors: {action_id!r} is not an action")
            continue
        if _fx(content, action_id).get("trade") != action_id:
            out.append(f"action {action_id}: needs the effect `trade: {action_id}`")
        for kind in _sell_kinds(spec):
            if kind not in cfg(content)["gear_words"]:
                out.append(f"config trade.vendors.{action_id}: sell_gear {kind!r} is not a kind of gear")
        if _sell_kinds(spec) and not _counters(content, spec):
            out.append(f"config trade.vendors.{action_id}: sell_gear needs a buy action of a gear counter, whose shelf the piece goes on")
        for a in [*(spec.get("buy") or []), *([spec["sell"]] if spec.get("sell") else [])]:
            if a not in content.actions:
                out.append(f"config trade.vendors.{action_id}: {a!r} is not an action")
            elif content.actions[a].get("time", {}).get("kind") != "instant":
                out.append(f"config trade.vendors.{action_id}: {a!r} takes time, and a basket is an instant transaction")
    return out
