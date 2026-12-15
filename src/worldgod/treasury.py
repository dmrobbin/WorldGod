"""The economy of coin each cycle: food is bought, rent and tax are paid, employees are paid, and governors remit.

Money moves in these ways each cycle, in this order (every movement is recorded in the ledger, money.py):
  1. food is bought on the market: people pay the owner of their region for what they eat;
  2. rent (a fixed amount) and tax (a share of what each person holds) are paid into the settlement where they
     live, or to the owner's treasury where there is none. The rich pay more;
  3. employees are paid their wages from their faction's treasury. An employee who is not paid refuses to work
     that cycle; after enough unpaid cycles they defect to a neighbouring faction, or go independent;
  4. each settlement's governor is paid a salary from the purse, then remits the part above a reserve to the
     faction's treasury. Taxes are how a governor earns the king's favour.
"""
from __future__ import annotations

from .model import Event
from .money import _balance, person_account, purse_of, transfer, treasury_of
from .rules import is_human
from .schedule import shielded
from .playerchar import is_held as _is_held  # a held character costs nothing: no food, rent, tax or wages (docs/PLAYABLE_PLAN.md)


def is_held(person) -> bool:
    """Costs nothing and is paid nothing: a held character, and a party inside a dungeon (instance.py), who are out of the world until they come out."""
    return _is_held(person) or bool(getattr(person, "away", ""))
from .retirees import is_retired


def _cfg(content) -> dict:
    return content.config["economy"]


def settlement_in(world, region_id: str):
    """The region's city if it has one, else its first settlement, else None."""
    spots = sorted((s for s in world.settlements.values() if s.region == region_id),
                   key=lambda s: (s.kind != "city", s.id))
    return spots[0] if spots else None


def _player_upkeep(content) -> dict:
    """location.player_upkeep in config: {rent: bool, tax: bool}, whether a player's character pays rent and tax. Missing means both
    are paid, as for everyone. (Food is always bought.)"""
    return content.config.get("location", {}).get("player_upkeep") or {}


def _collector(world, region_id: str):
    """Where coin paid to a region's settlement goes: its purse, or the owner's treasury if it has no settlement."""
    return purse_of(world, region_id) or treasury_of(world, region_id)


def buy_food(world, content, per_person: float, limit: float) -> float:
    """Each person buys up to `per_person` units of food at the market price, but never more than `limit`
    units in all (what the land actually holds). Only the food eaten is paid for. Returns the units eaten.

    People who cannot pay are not fed this cycle. What they pay goes to the owner of their region.
    """
    from .economy import food_stock, take_food
    from .skills import passive_total
    price = _cfg(content)["food_price"]
    plans = []
    plan_units: dict[str, float] = {}
    free_units: dict[str, float] = {}
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        if not is_human(world, person) or is_retired(person) or is_held(person):
            continue  # retirees are fed by their guild; a held character is fed by no one, and costs nothing
        account = person_account(world, person)
        # a provision passive covers a share of the need from the region's own stock, free, while the land has it
        share = min(1.0, passive_total(world, person, "provision"))
        region_stock = food_stock(world.regions[person.region]) if person.region in world.regions else 0.0
        free = min(per_person * share, region_stock)
        if free > 0 and take_food(world, free, prefer=person.region):
            free_units[person.id] = free
        covered = per_person - free_units.get(person.id, 0.0)
        gap = covered * price - _balance(world, account)
        owner = subsidy_owner(world, content, person, "food") if gap > 0 else None
        if owner is not None:  # a specialist short of food is helped to buy it by the realm that holds their land
            subsidy_for(world, owner, person, gap, "food")
        coin = _balance(world, account)
        affordable = min(covered, coin / price) if price > 0 else covered
        plan_units[person.id] = affordable + free_units.get(person.id, 0.0)
        if affordable > 0:
            plans.append((person, account, affordable))
    total = sum(units for _, _, units in plans)
    days = per_person / max(1e-9, content.config["map"]["food_per_person"])  # the weekly tick buys a week's food at once: 7 days (1 on a daily tick)
    if total <= 0 and not free_units or limit <= 0:
        world.unfed = {p.id for p in world.npcs.values() if is_human(world, p) and not is_retired(p) and not p.away}
        world.hungry_days = {pid: days for pid in world.unfed}
        return 0.0
    share = min(1.0, limit / total) if total > 0 else 1.0  # scale everyone back if the land cannot feed them all
    for person, account, units in plans:
        dst = treasury_of(world, person.region)
        if dst is not None:
            transfer(world, account, dst, units * share * price, "food bought at market")
    # the hungry are those who could not get their full share: famine falls on them, not on the fed
    world.unfed = {p.id for p in world.npcs.values() if is_human(world, p) and not is_retired(p) and not p.away
                   and min(per_person, plan_units.get(p.id, 0.0) * share) < per_person - 1e-9}
    # How many of the days this purchase covers each hungry person went without: a person who could buy three days of a week's food ate for three days
    # and starved for four, as they would have day by day (a part-fed day counts as a day without). On a daily tick it is the one day.
    daily = per_person / days
    world.hungry_days = {pid: max(1.0, days - int(min(per_person, plan_units.get(pid, 0.0) * share) / daily + 1e-9)) for pid in world.unfed}
    return total * share + sum(free_units.values())


def set_aside(world, content) -> None:
    """The days of a week that are not its weekly tick: after the wages, where food and rent used to be paid each day, a person puts aside what a day's food
    and rent cost, as far as their purse goes (food first). The week's bill is paid out of it at the weekly tick (release_larders, then buy_food and
    living_costs). Without it, food and rent bought once a week would catch a purse already spent on the week's other costs, and most people (who hold
    next to nothing between wages) could not eat: the daily wage is still the first claim on food, as it was. Coin only moves from a purse into the
    larder account (money.py) and back, so none is made or lost."""
    cfg = _cfg(content)
    daily_food = cfg["food_price"] * content.config["map"]["food_per_person"]
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        if not is_human(world, person) or is_retired(person) or is_held(person):
            continue
        account = person_account(world, person)
        if account[0] == "treasury":
            continue  # a leader eats and lives from the realm's treasury, which is never short at the weekly tick
        pays = _player_upkeep(content) if shielded(person) else {}
        rent = cfg["rent"] if pays.get("rent", True) and _collector(world, person.region) is not None else 0.0
        transfer(world, account, ("larder", person.id), daily_food + rent, "set aside for the week's food and rent")


def release_larders(world) -> None:
    """The weekly tick: everything set aside this week goes back into its owner's purse (the dead's to the estate that holds their purse), so that the week's food,
    rent and tax are paid from it by the same code that paid them each day."""
    for pid in sorted(world.larder):
        person = world.person(pid) or world.players.get(pid)
        if person is None:
            continue
        transfer(world, ("larder", pid), ("person", pid), world.larder[pid], "taken out of the larder")
    for pid in [p for p in world.larder if world.person(p) is None and p not in world.players]:
        dst = treasury_of(world, "capital")  # someone no longer in the world at all: the coin goes to the realm
        if dst is not None:
            transfer(world, ("larder", pid), dst, world.larder[pid], "an unclaimed larder")


def living_costs(world, content, days: float = 1.0) -> None:
    """Rent (a fixed amount) and tax (a share of what each person holds), paid into the settlement where they live. They are paid weekly (cycle.run_cycle),
    `days` days at once: the daily rent times `days` and the daily tax share times `days` (never more than all of it)."""
    from .retirees import is_retired
    cfg = _cfg(content)
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        if not is_human(world, person) or is_retired(person) or is_held(person):
            continue  # retirees are kept by their guild: no rent, tax or food; a held character costs nothing
        account = person_account(world, person)
        if account[0] == "treasury":
            continue  # a leader's account is the realm's treasury: the realm does not tax itself
        dst = _collector(world, person.region)
        if dst is None:
            continue
        pays = _player_upkeep(content) if shielded(person) else {}  # a player's character pays what config location.player_upkeep says
        if pays.get("rent", True):
            transfer(world, account, dst, cfg["rent"] * days, "rent")
        if pays.get("tax", True):
            transfer(world, account, dst, _balance(world, account) * min(1.0, cfg["tax_rate"] * days), "tax")


def _defect(world, npc, n: int) -> None:
    """An unpaid employee takes shelter with a neighbouring faction, or goes independent if none will have them."""
    own = world.factions.get(npc.faction)
    neighbours = {world.regions[nid].owner for nid in world.regions[npc.region].neighbors}
    candidates = [f for f in neighbours if f in world.factions and f != npc.faction
                  and not world.factions[f].extinct]
    old = own.name if own else "their faction"
    if candidates:
        taker = max(candidates, key=lambda f: (world.faction_power(f), f))
        npc.faction = taker
        text = f"{npc.name} is unpaid by {old} and takes shelter with {world.factions[taker].name}."
    else:
        npc.faction = None
        text = f"{npc.name} is unpaid by {old} and goes independent."
    npc.role = "member"
    npc.unpaid_cycles = 0
    world.events.append(Event(cycle=n, kind="defection", text=text, actor=npc.id))


def payroll(world, content, n: int) -> None:
    """Pay each employee their wage from their faction's treasury. Unpaid employees refuse to work."""
    cfg = _cfg(content)
    world.refusing = set()
    for npc in sorted(world.npcs.values(), key=lambda p: p.id):
        wage = cfg["wages"].get(npc.cls)
        if wage is None or npc.faction is None or npc.faction not in world.factions or is_held(npc):
            continue
        employer = world.factions[npc.faction]
        if employer.treasury >= wage:
            transfer(world, ("treasury", npc.faction), ("person", npc.id), wage, "wages")
            npc.unpaid_cycles = 0
            continue
        npc.unpaid_cycles += 1
        world.refusing.add(npc.id)
        if npc.unpaid_cycles >= cfg["defect_after"]:
            _defect(world, npc, n)
            world.refusing.discard(npc.id)


def remit(world, content) -> None:
    """Each governor is paid a salary from the purse, then sends the part above a reserve up to the king's treasury."""
    cfg = _cfg(content)
    for spot in world.settlements.values():
        governor = world.npcs.get(spot.governor)
        if governor is not None:
            transfer(world, ("purse", spot.id), ("person", governor.id), cfg["governor_salary"], "governor's salary")
    for spot in world.settlements.values():
        owner = treasury_of(world, spot.region)
        surplus = spot.purse - cfg["remit_reserve"]
        if owner is None or surplus <= 0:
            continue
        transfer(world, ("purse", spot.id), owner, surplus * cfg["remit_share"], "remitted to the king")


def open_subsidies(world, content, days: float = 1.0) -> None:
    """Each realm sets aside a budget this cycle for subsidising its specialists: a share of its treasury above
    the floor. The budget is spent as specialists work (see `subsidy_for`). On the weekly tick, when food is bought for seven days at once,
    `days` is 7 and the budget is seven days' worth, so the food subsidy keeps its daily share."""
    cfg = _cfg(content)["subsidy"]
    world.subsidy_budget = {}
    for faction in world.factions.values():
        if faction.extinct or not cfg:
            continue
        surplus = faction.treasury - cfg["treasury_floor"]
        world.subsidy_budget[faction.id] = max(0.0, surplus) * cfg["budget_share"] * days


def subsidy_owner(world, content, actor, purpose: str) -> str | None:
    """The realm that would subsidise this actor, if the actor is a subsidised specialist who is short of coin and
    `purpose` is switched on in config: "work" (pay for their services) or "food" (help buying food).
    Returns None otherwise."""
    cfg = _cfg(content).get("subsidy")
    if not cfg or not cfg.get(purpose, False):
        return None
    if actor.cls not in cfg["classes"] or actor.wealth >= cfg["need_below"]:
        return None
    owner = world.regions[actor.region].owner
    if owner not in world.factions or world.subsidy_budget.get(owner, 0.0) <= 0:
        return None
    return owner


def subsidy_for(world, owner: str, actor, shortfall: float, reason: str) -> float:
    """Pay a subsidised specialist (`owner` came from `subsidy_owner`, checked before they were paid) the part of
    their earnings that their customers could not cover, out of the realm's treasury and within this cycle's
    budget. Returns what was paid. Nothing is minted: this is a transfer."""
    if shortfall <= 0:
        return 0.0
    amount = min(shortfall, world.subsidy_budget[owner])
    paid = transfer(world, ("treasury", owner), ("person", actor.id), amount, f"{reason} (realm subsidy)")
    world.subsidy_budget[owner] -= paid
    return paid


def public_spending(world, content) -> None:
    """A realm spends its surplus on its people: a share of the treasury above a reserve is paid out, equally, to
    everyone living in the realm's land. Taxes that only pile up would starve the people who pay them."""
    cfg = _cfg(content)
    for faction in world.factions.values():
        surplus = faction.treasury - cfg["treasury_reserve"]
        if faction.extinct or surplus <= 0:
            continue
        people = [p for p in sorted(world.npcs.values(), key=lambda p: p.id)
                  if is_human(world, p) and not p.away and world.regions[p.region].owner == faction.id]
        if not people:
            continue
        share = surplus * cfg["public_spending"] / len(people)
        for person in people:
            transfer(world, ("treasury", faction.id), ("person", person.id), share, "public spending")
