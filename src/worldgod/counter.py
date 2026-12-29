"""The counters of the market and the adventurers' guild (docs/SERVICES_G4.md, S5): selling what a character carries, signing on, resting at the
guild, buying a camp kit. There is no staff here. A counter is the realm's, so the coin moves between the player and the realm's account.

  - The market board buys any material in the pack at the region's price. The region's treasury pays, less a small tax (config market.board.tax)
    that stays in it; if it cannot pay for all, it buys what it can. What is sold goes to the region's stock, so the price falls as it would
    for anyone's sale. A region with no owner pays from its chief settlement's purse.
  - The guild buys the same at its share of the price (config guild.sell_share) from its own purse.
  - Signing on is free (config guild.sign_on.fee) and is asked of anyone going into a dungeon (config guild.sign_on.required).
  - Rest at the guild is a full rest for the guild's fee. A camp kit is sold at the hall for config guild.camp_kit_price.
Nothing here draws a random number.
"""
from __future__ import annotations

import math

from . import activities, costs, spellbooks
from .money import coins, price, person_account, purse_of, transfer, treasury_of, _balance
from .rules import coin_of

MARKET_BOARD_DEFAULT = {"tax": 0.05}
SIGN_ON_DEFAULT = {"required": True, "fee": 0.0, "gives": []}


def board(content) -> dict:
    return {**MARKET_BOARD_DEFAULT, **((content.config.get("market") or {}).get("board") or {})}


def sign_on_cfg(content) -> dict:
    return {**SIGN_ON_DEFAULT, **((content.config.get("guild") or {}).get("sign_on") or {})}


def guild_of(world, region_id: str):
    return next((g for g in sorted(world.guilds.values(), key=lambda g: g.id) if g.region == region_id), None)


def sellable(world, content, person) -> list:
    """The materials a character carries that the market trades in, and the spell books and scrolls it buys (spellbooks.py): [item ids], by name."""
    base = content.config["market"]["base_prices"]
    return sorted(i for i, q in (person.inventory or {}).items() if q > 1e-9 and (i in base or (q >= 1 and spellbooks.parse(content, i) is not None)))


def label(item: str, content=None) -> str:
    return (content and spellbooks.label(content, item)) or item.replace("_", " ").capitalize()


def _payer(world, region_id: str, where: str):
    """The account that pays for a sale: the region's treasury (or its chief settlement's purse) at the market, the guild's purse at the guild."""
    if where == "guild":
        guild = guild_of(world, region_id)
        return ("guild", guild.id) if guild is not None else None
    return treasury_of(world, region_id) or purse_of(world, region_id)


def _unit(world, content, person, item: str, where: str) -> float:
    """What one unit fetches the seller: the region's price, less the board's tax at the market, at the guild's share at the guild."""
    unit = spellbooks.sale_price(content, item) if spellbooks.parse(content, item) is not None else price(world, person.region, item)
    from .skills import passive_total
    more = 1.0 + passive_total(world, person, "haggle_sell")   # Haggler: what the seller sells fetches more
    if where == "guild":
        return unit * content.config["guild"]["sell_share"] * more
    return unit * (1.0 - board(content)["tax"]) * more


def quote(world, content, person, item: str, where: str) -> tuple[float, float]:
    """(units that would sell, coin they would fetch) now, for all of this item the character carries, as far as the payer's purse goes."""
    have = float((person.inventory or {}).get(item, 0.0))
    payer = _payer(world, person.region, where)
    unit = _unit(world, content, person, item, where)
    if have <= 1e-9 or payer is None or unit <= 0:
        return 0.0, 0.0
    units = min(have, _balance(world, payer) / unit)
    if spellbooks.parse(content, item) is not None:
        units = float(math.floor(units + 1e-9))   # a book or a scroll is sold whole
    return (units, units * unit) if units > 1e-9 else (0.0, 0.0)


def sell_refusal(world, content, person, item: str, where: str) -> str:
    if item not in sellable(world, content, person):
        return "you carry none of that to sell"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    if where == "market" and person.place:
        from .travel import is_open
        if not is_open(world, content, person.place):
            return "the market is shut"
    if _payer(world, person.region, where) is None:
        return "no one here pays for goods"
    if quote(world, content, person, item, where)[0] <= 0:
        return "the guild cannot pay for it just now" if where == "guild" else "the region's treasury cannot pay for it just now"
    return ""


def amount(x: float) -> str:
    """A quantity in words people read: 7, 0.3, 0.27 (never 0.266667)."""
    r = round(x, 1)
    return f"{r:g}" if r >= 0.1 or x <= 1e-9 else f"{round(x, 2):g}"


def sale_words(world, content, person, item: str, where: str) -> tuple[str, str, bool]:
    """How a sale reads on the button: ("all" or "some", "7" or "0.3 of 7", whether the payer can only take part of it)."""
    have = float((person.inventory or {}).get(item, 0.0))
    units = quote(world, content, person, item, where)[0]
    if units >= have - 1e-9:
        return "all", amount(have), False
    return "some", f"{amount(units)} of {amount(have)}", True


def sell(world, content, person, item: str, where: str, units: float | None = None) -> str:
    """Sell all of an item the payer can afford (or, with `units`, that many of it, at the same price for each: the Trade window's quantity). Returns what the log says: ", 7 iron for
    12.3 coin", or when the payer's purse runs out ", 0.3 of 2 gems for 4.0 coin (the guild could pay for no more)"."""
    chosen = units
    units, coin = quote(world, content, person, item, where)
    if chosen is not None:
        units = min(units, float(chosen))
        coin = units * _unit(world, content, person, item, where)
    have = float((person.inventory or {}).get(item, 0.0))
    payer = _payer(world, person.region, where)
    paid = transfer(world, payer, person_account(world, person), coin, f"{person.name} sells {item}")
    person.inventory[item] -= units
    if person.inventory[item] <= 1e-9:
        del person.inventory[item]
    if spellbooks.parse(content, item) is None:   # a book or a scroll goes to no one's stock: the market has no price for it to move
        stock = world.regions[person.region].stock
        stock[item] = stock.get(item, 0.0) + units
    if have - units > 1e-6 and chosen is None:
        who = "the guild" if where == "guild" else "the region's treasury"
        return f", {amount(units)} of {amount(have)} {item.replace('_', ' ')} for {coins(paid)} coin ({who} could pay for no more)"
    return f", {amount(units)} {item.replace('_', ' ')} for {coins(paid)} coin"


def signed_on(person) -> bool:
    return bool(getattr(person, "guild_card", ""))


def sign_on_refusal(world, content, person) -> str:
    if signed_on(person):
        return "you are already signed on"
    if guild_of(world, person.region) is None:
        return "there is no guild here to sign on with"
    fee = sign_on_cfg(content)["fee"]
    if coin_of(world, person) + 1e-9 < fee:
        return "cannot afford it"
    return ""


def sign_on(world, content, person) -> str:
    guild = guild_of(world, person.region)
    fee = sign_on_cfg(content)["fee"]
    if fee > 0:
        transfer(world, person_account(world, person), ("guild", guild.id), fee, f"{person.name} signs on")
    person.guild_card = guild.id
    return f", with {guild.name}"


def sign_on_card(content) -> dict:
    """What signing on gives, for the page's short card."""
    cfg = sign_on_cfg(content)
    return {"title": "Sign on with the adventurers' guild", "fee": cfg["fee"], "gives": list(cfg["gives"])}


def guild_rest_refusal(world, content, person) -> str:
    from .healing import missing_hp
    if not signed_on(person):
        return "sign on at the guild first"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    guild = guild_of(world, person.region)
    if guild is None:
        return "there is no guild here"
    if missing_hp(world, person) <= 1e-9 and person.mp >= _full_mana(world, person) - 1e-9:
        return "you are rested"
    if coin_of(world, person) + 1e-9 < world.content.config["guild"]["inn_cost"]:
        return "cannot afford it"
    return ""


def _full_mana(world, person) -> float:
    from .mana import pool
    return pool(world, person)


def start_guild_rest(world, content, person) -> dict:
    guild = guild_of(world, person.region)
    cost = content.config["guild"]["inn_cost"]
    transfer(world, person_account(world, person), ("guild", guild.id), cost, "a room at the guild")
    out = activities.begin(world, content, person, "rest", costs.beats_of(content, "rest_at_guild"), f"Resting at {guild.name}", "", paid=cost, heal=1.0, mana=1.0)
    return {"rest_until": out["until"]}


def camp_kit_price(content) -> float:
    return float(content.config["guild"].get("camp_kit_price", 6.0))


def camp_kit_refusal(world, content, person) -> str:
    if guild_of(world, person.region) is None:
        return "there is no guild here"
    if coin_of(world, person) + 1e-9 < camp_kit_price(content):
        return "cannot afford it"
    return ""


def buy_camp_kit(world, content, person) -> str:
    guild = guild_of(world, person.region)
    item = content.config["combat"]["camp_item"]
    paid = transfer(world, person_account(world, person), ("guild", guild.id), camp_kit_price(content), f"{person.name} buys a camp kit")
    person.inventory[item] = person.inventory.get(item, 0) + 1
    return f", for {coins(paid)} coin"


# --- gear sold to a counter (G14 T34) -------------------------------------------------------------------------------------------------------------

def gear_unit(world, content, person, item) -> float:
    """What a counter pays for a piece of gear: its worth less the board's tax, as the board pays for a material (and a Haggler sells for more). The counter resells the piece at its
    shop price (shop.smith_price: worth times shop.stock_markup), so the difference is the counter's."""
    from . import gear
    from .skills import passive_total
    return round(gear.worth(world, item) * (1.0 - board(content)["tax"]) * (1.0 + passive_total(world, person, "haggle_sell")), 2)


def gear_to_sell(world, content, person) -> list:
    """The pieces a character could put on a counter: what they wear and what is in the pack, but not a piece with a crafter (an order, a piece waiting to be collected)."""
    from . import gear
    mine = [g for g in gear.by_owner(world).get(person.id, ()) if not (g.custody or g.ready or g.job)]
    return sorted(mine, key=lambda g: (g.stowed, g.slot, g.id))   # what is worn first


def gear_sale_refusal(world, content, person, item_id, kinds, who: str = "the counter", words: str = "") -> str:
    """Why this piece cannot be sold at this counter now ('' if it can). `kinds` is what the counter buys (a gear kind each); `who` and `words` name the counter and those kinds."""
    item = world.gear.get(item_id)
    if item is None or item.owner != person.id or item.custody or item.ready or item.job:
        return "you do not have that piece to sell"
    if item.kind not in kinds:
        return f"{who} buys only {words or ', '.join(kinds)}"
    payer = _payer(world, person.region, "market")
    if payer is None:
        return "no one here pays for goods"
    if _balance(world, payer) + 1e-9 < gear_unit(world, content, person, item):
        return "the region's treasury cannot pay for it just now"
    return ""


def sell_gear(world, content, person, item_id, counter: str) -> str:
    """Sell a piece: it is taken off if worn, the region's treasury (or its chief settlement's purse) pays, and it lies on the counter's shelf for its shop price. No coin is made.
    Returns what the log says: ", Iron longsword for 4.75 coin"."""
    from . import gear
    item = world.gear[item_id]
    coin = gear_unit(world, content, person, item)
    words = gear.label(item)
    paid = transfer(world, _payer(world, person.region, "market"), person_account(world, person), coin, f"{person.name} sells {words}")
    item.stowed = False
    item.owner = None
    item.region = person.region
    item.listed = counter
    item.slot = gear.category_info(content, item.category)["slot"]
    return f", {words} for {coins(paid)} coin"
