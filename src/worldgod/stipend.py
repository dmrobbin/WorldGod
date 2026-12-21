"""The realm's food stipend, paid through the settlement leaders (docs/MONSTERS_G12.md, section 12).

Food is bought with coin, and the coin of people with no wage runs out: at the first weekly tick the land holds the whole week's food and some 125 to 160
people go unfed because they have no coin. So each week, after the larders are paid back and before the food is bought:

  1. each person who cannot pay for the week's food from their own coin is found: the shortfall is the week's food (`food_price` x `food_per_person` x days)
     less the coin they hold;
  2. the realm that holds their land sends their settlement, to its leader's keeping (the settlement's purse, which the governor spends and remits), an
     allotment for the shortfalls of its residents: from the realm's treasury above `treasury_floor`, at most `max_share` of that surplus a week, so the
     realm is never emptied (a short budget cuts every shortfall by the same share);
  3. the leader pays each of them their stipend out of the purse. Every step is a `transfer` in the ledger, so no coin is made: "The Crown's food
     allotment to X" and "The Crown's food stipend". The food they then buy is paid to the realm's treasury, so the coin comes back round.

A person with no settlement in their region is paid by the realm directly. Land that no human realm holds pays nothing. A leader of a realm eats from its
treasury and a retiree is fed by the guild, so neither is paid; a player's character is shielded from famine and is not paid unless config says so.
This replaces the old food subsidy (`economy.subsidy.food`, switched off): one system, not two. Everything is in config `economy.stipend`.
"""
from __future__ import annotations

from .model import Event
from .money import _balance, person_account, purse_of, transfer
from .retirees import is_retired
from .rules import is_human
from .schedule import shielded


def cfg(content) -> dict:
    return content.config["economy"].get("stipend") or {}


def enabled(content) -> bool:
    return bool(cfg(content).get("enabled"))


def week_cost(content, days: float) -> float:
    """What a person's food costs for `days` days."""
    return content.config["economy"]["food_price"] * content.config["map"]["food_per_person"] * days


def _settlement_of(world, person):
    """The settlement a person lives in (the one their home names), if it is in the region they are in; else None."""
    sid = (person.home or "").split(":", 1)[-1]
    spot = world.settlements.get(sid)
    return spot if spot is not None and spot.region == person.region else None


def shortfall(world, content, person, cost: float) -> float:
    """How much of the week's food a person cannot pay for from their own coin, or 0 if they are not one the stipend is for."""
    from .treasury import is_held
    c = cfg(content)
    if not is_human(world, person) or is_retired(person) or is_held(person):
        return 0.0
    if person_account(world, person)[0] == "treasury":
        return 0.0  # a leader eats from the realm's treasury
    if shielded(person) and not c.get("players", False):
        return 0.0
    classes = c.get("classes") or []
    if classes and person.cls not in classes:
        return 0.0
    return max(0.0, cost - _balance(world, person_account(world, person)))


def pay_stipends(world, content, n: int, days: float) -> float:
    """The weekly stipend. Returns the coin paid to people."""
    if not enabled(content):
        return 0.0
    c = cfg(content)
    cost = week_cost(content, days)
    needy: dict = {}  # realm id -> settlement id or "" (paid direct) -> [(person, shortfall)]
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        region = world.regions.get(person.region)
        if region is None or region.owner not in world.factions or not world.factions[region.owner].human:
            continue  # no realm holds this land: no one to pay
        owed = shortfall(world, content, person, cost)
        if owed <= 0:
            continue
        spot = _settlement_of(world, person) or None
        if spot is None:
            found = purse_of(world, person.region)
            spot = world.settlements[found[1]] if found else None
        needy.setdefault(region.owner, {}).setdefault(spot.id if spot else "", []).append((person, owed))
    paid_total = 0.0
    for owner_id in sorted(needy):
        faction = world.factions[owner_id]
        wanted = sum(owed for group in needy[owner_id].values() for _, owed in group)
        budget = max(0.0, faction.treasury - c["treasury_floor"]) * c["max_share"]
        scale = min(1.0, budget / wanted) if wanted > 0 else 0.0
        if scale <= 0:
            continue
        label = f"{faction.name}'s food stipend"
        for sid in sorted(needy[owner_id]):
            group = needy[owner_id][sid]
            allot = sum(owed for _, owed in group) * scale
            spot = world.settlements.get(sid)
            if spot is not None:
                allot = transfer(world, ("treasury", owner_id), ("purse", spot.id), allot, f"{faction.name}'s food allotment to {spot.name}")
                source = ("purse", spot.id)
            else:
                source = ("treasury", owner_id)  # no settlement here: the realm pays direct
            given, count = 0.0, 0
            for person, owed in group:
                amount = transfer(world, source, ("person", person.id), owed * scale, label)
                if amount > 0:
                    given += amount
                    count += 1
            paid_total += given
            if count:
                leader = world.npcs.get(spot.governor) if spot is not None and spot.governor else None
                where = spot.name if spot is not None else world.regions[group[0][0].region].name
                who = leader.name if leader is not None else where
                world.events.append(Event(cycle=n, kind="stipend", actor=leader.id if leader is not None else None,
                                          text=f"{who} receives {given:.0f} coin from {faction.name} for {where} and pays {count} people their food stipend."))
    return paid_total
