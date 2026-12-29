"""The ledger of coin: every movement of money goes through here, and is recorded.

Coin lives in three kinds of account:
  - a person's own purse (("person", id));
  - a faction's treasury (("treasury", faction id)); a faction's leader spends from it;
  - a settlement's purse (("purse", settlement id)), where rent, tax and market revenue collect.

There are no flat grants. Coin enters the world only at the start (endowments) and leaves it only by burning
(spending on the realm's costs). Everything else is a transfer from one account to another, and the total in
the world is always: endowments minus burns. The test suite checks that this holds.

Market rules:
  - earnings are paid by the people of the region, and a market tax goes to the region's owner;
  - levies (taxes and tithes) are taken from the people of a region, to a settlement purse or to the taker;
  - prices of goods rise where they are scarce and fall where they are plentiful.
"""
from __future__ import annotations

from .model import NPC


def coins(amount: float) -> str:
    """A sum of coin as the player is shown it: a whole number ("73"), and "<1" for a sliver. The engine keeps the exact value; this is only for words."""
    whole = round(amount)
    return "<1" if amount > 0 and whole < 1 else str(whole)


# --- accounts --------------------------------------------------------------------

def person_account(world, person):
    """A faction's leader spends from the treasury; everyone else from their own purse."""
    if isinstance(person, NPC) and person.role == "leader" and person.faction in world.factions:
        return ("treasury", person.faction)
    return ("person", person.id)


def _balance(world, account) -> float:
    kind, key = account
    if kind == "person":
        person = world.person(key) or world.players.get(key)
        return person.wealth if person is not None else 0.0
    if kind == "treasury":
        return world.factions[key].treasury
    if kind == "guild":
        return world.guilds[key].purse
    if kind == "larder":
        return world.larder.get(key, 0.0)
    return world.settlements[key].purse


def _set(world, account, value: float) -> None:
    kind, key = account
    if kind == "person":
        person = world.person(key) or world.players.get(key)
        person.wealth = value
    elif kind == "treasury":
        world.factions[key].treasury = value
    elif kind == "guild":
        world.guilds[key].purse = value
    elif kind == "larder":
        if value > 1e-12:
            world.larder[key] = value
        else:
            world.larder.pop(key, None)
    else:
        world.settlements[key].purse = value


def total_coin(world) -> float:
    """All the coin in the world: in people's purses, faction treasuries and settlement purses."""
    people = sum(p.wealth for p in list(world.npcs.values()) + list(world.dead.values())
                 + list(world.scattered.values()) + list(world.players.values()))
    return (people + sum(f.treasury for f in world.factions.values())
            + sum(s.purse for s in world.settlements.values()) + sum(g.purse for g in world.guilds.values())
            + sum(world.larder.values())
            + sum(q.reward_held + q.deposit_held for q in getattr(world, "adv_quests", {}).values()))   # coin a quest holds in escrow (quests.py)


def treasury_of(world, region_id: str):
    """The account of the faction that owns a region, or None if it has no owner."""
    owner = world.regions[region_id].owner
    return ("treasury", owner) if owner in world.factions else None


def purse_of(world, region_id: str):
    """The settlement that collects in a region (its city first), or None if it has none."""
    spots = sorted((s for s in world.settlements.values() if s.region == region_id),
                   key=lambda s: (s.kind != "city", s.id))
    return ("purse", spots[0].id) if spots else None


# --- movements --------------------------------------------------------------------

def transfer(world, src, dst, amount: float, reason: str) -> float:
    """Move up to `amount` from one account to another. Returns what actually moved."""
    if amount <= 0 or src == dst:
        return 0.0
    moved = min(amount, max(0.0, _balance(world, src)))
    if moved <= 0:
        return 0.0
    _set(world, src, _balance(world, src) - moved)
    _set(world, dst, _balance(world, dst) + moved)
    world.record("coin", f"{dst[0]}:{dst[1]}", reason, moved)
    return moved


def burn(world, src, amount: float, reason: str) -> float:
    """Spend coin on the realm's costs: it leaves the economy. Returns what was burned."""
    if amount <= 0:
        return 0.0
    burned = min(amount, max(0.0, _balance(world, src)))
    if burned <= 0:
        return 0.0
    _set(world, src, _balance(world, src) - burned)
    world.coin_burned += burned
    world.record("coin", "burned", reason, burned)
    return burned


def circulates(world) -> bool:
    """Whether coin spent on the realm's costs stays in the world (config economy.circulate): paid to someone, never burned."""
    return bool(world.content.config["economy"].get("circulate", False))


def spend(world, src, amount: float, reason: str, region_id: str | None = None, dst=None) -> float:
    """Spend coin on the realm's costs: it goes to `dst` if one is given, else to the settlement purse that collects in `region_id` (or its realm's treasury
    if it has no settlement): the men called and the goods bought are paid for, and the coin goes round again through the governor's remit, wages and the
    stipend. Only where nobody is there to be paid (land with no owner and no settlement), or when config economy.circulate is off, is it burned. Returns what was spent."""
    if amount <= 0:
        return 0.0
    if not circulates(world):
        return burn(world, src, amount, reason)
    if dst is None and region_id in world.regions:
        dst = purse_of(world, region_id) or treasury_of(world, region_id)
    if dst is None or dst == src:
        return burn(world, src, amount, reason) if dst is None else 0.0
    return transfer(world, src, dst, amount, reason)


def mint(world, dst, amount: float, reason: str) -> float:
    """Create coin. Only used where it is paid for in something else: a dungeon's loot, paid for with divine power
    (dungeon_ops.py). Counted in world.coin_minted, so the coin ledger still balances."""
    if amount <= 0:
        return 0.0
    _set(world, dst, _balance(world, dst) + amount)
    world.coin_minted += amount
    world.record("coin", f"{dst[0]}:{dst[1]}", reason, amount)
    return amount


def humans_with_coin(world, region_id: str, exclude: str | None = None) -> list:
    """People of the region with coin to spend, not counting `exclude` (the one being paid: no one pays themselves)."""
    from .rules import is_human
    from .schedule import shielded
    return [p for p in world.people_in(region_id)
            if is_human(world, p) and p.wealth > 0 and p.id != exclude
            and not shielded(p)]  # the player shield: a player's coin is not the town's custom, so CPU trade never spends it (14.2)


def customers_coin(world, region_id: str, exclude: str | None = None) -> float:
    return sum(p.wealth for p in humans_with_coin(world, region_id, exclude))


def pay_from_locals(world, region_id: str, amount: float, dst, reason: str, tax_rate: float = 0.0,
                    exclude: str | None = None) -> float:
    """People of the region pay up to `amount` to `dst`, pro rata to what they hold. A market tax goes to the owner.

    Returns what the seller received after the tax.
    """
    payers = humans_with_coin(world, region_id, exclude)
    total = sum(p.wealth for p in payers)
    if total <= 0 or amount <= 0:
        return 0.0
    take = min(amount, total)
    tax = take * tax_rate
    for p in payers:
        share = take * p.wealth / total
        transfer(world, ("person", p.id), dst, share - share * tax_rate, reason)
        owner = treasury_of(world, region_id)
        if owner is not None and tax_rate > 0:
            transfer(world, ("person", p.id), owner, share * tax_rate, f"{reason} (market tax)")
    return take * (1 - tax_rate)


def queue_levy(world, region_id: str, per_person: float, dst, reason: str) -> None:
    """An action sets up a levy. It is collected on the slow tick, not when the action fires (docs/TIMESCALE_PLAN.md)."""
    world.levies_due.append({"region": region_id, "per_person": per_person, "dst": dst, "reason": reason})


def collect_levies(world) -> float:
    """Collect every levy the actions set up since the last slow tick, in the order they were set up.

    There are thousands of them (every committed tax-collector sets one up each time they act), and each one asks the same question of the same few
    regions: who lives here and could pay? Outside a decision phase `world.people_in` finds that by scanning and sorting everyone in the world, and
    `humans_with_coin` tests `is_human` on all of them again, so a day's levies cost about 0.45 s, nearly half of the slow tick. Nobody comes or goes
    while they are collected, so each region's people are listed once (`eligible`), and each levy only looks at which of them still hold coin."""
    from .model import Event
    from .rules import is_human
    from .schedule import shielded
    eligible: dict = {}
    collected = 0.0
    for due in world.levies_due:
        region = due["region"]
        if region not in eligible:
            eligible[region] = [p for p in world.people_in(region) if is_human(world, p) and not shielded(p)]
        got = levy(world, region, due["per_person"], due["dst"], due["reason"], eligible[region])
        collected += got
        payee = world.npcs.get(due["dst"][1]) if due["dst"][0] == "person" else None
        if payee is not None and payee.controlled_by:  # a player is told when what they set up lands
            what = due["reason"].split(": ", 1)[-1]
            world.events.append(Event(cycle=world.cycle, kind="levy", actor=payee.id, action="levy",
                                      text=f"Levy collected: +{coins(got)} coin ({what})."))
    world.levies_due = []
    return collected


def levy(world, region_id: str, per_person: float, dst, reason: str, people: list | None = None) -> float:
    """Each person of the region pays up to `per_person`, to `dst`. Returns the total collected. `people` is the region's human, unshielded people
    when the caller has already listed them (collect_levies); those with coin are picked out of it before anyone pays, as humans_with_coin does."""
    from .schedule import shielded
    collected = 0.0
    payers = [p for p in people if p.wealth > 0] if people is not None else humans_with_coin(world, region_id)
    for p in payers:
        if shielded(p):  # the player shield: a player's own character pays no levies
            continue
        collected += transfer(world, ("person", p.id), dst, per_person, reason)
    return collected


# --- prices ---------------------------------------------------------------------

def price(world, region_id: str, item: str) -> float:
    """What one unit of an item costs here: dear where scarce, cheap where plentiful."""
    cfg = world.content.config["market"]
    base = cfg["base_prices"].get(item, 1.0)
    stock = world.regions[region_id].stock.get(item, 0.0)
    factor = (cfg["reference_stock"] / (stock + 1.0)) ** cfg["elasticity"]
    return base * max(cfg["min_factor"], min(cfg["max_factor"], factor))


def record_gear_sale(world, region_id: str, category: str) -> None:
    """A piece of gear was sold in this region: its category's stock goes up by one, so the next one sells for less."""
    region = world.regions[region_id]
    region.stock[f"gear:{category}"] = region.stock.get(f"gear:{category}", 0.0) + 1.0


def gear_price(world, region_id: str, category: str, coin_value: float) -> float:
    """What a piece of gear sells for here: its value in coin, moved by the region's stock of its category (the same
    elasticity and limits as price())."""
    cfg = world.content.config["market"]
    stock = world.regions[region_id].stock.get(f"gear:{category}", 0.0)
    factor = (cfg["reference_stock"] / (stock + 1.0)) ** cfg["elasticity"]
    return coin_value * max(cfg["min_factor"], min(cfg["max_factor"], factor))


def trip_profit(world, person, dest: str) -> float:
    """What carrying their goods to another region would earn a trader, after the market tax and the toll."""
    cfg = world.content.config["market"]
    gain = 0.0
    for item, units in person.inventory.items():
        if units <= 0 or item not in cfg["base_prices"]:
            continue
        gain += units * (price(world, dest, item) - price(world, person.region, item)) * (1 - cfg["tax"])
    return gain - cfg["toll"]
