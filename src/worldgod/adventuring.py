"""Adventurers and their guilds: enlisting, resting, going out by rank, selling loot, and training.

Each city has a guild. Each cycle, in order:
  - the realm's treasury funds its guilds (a social service, as subsidies are);
  - the guild enlists a few independent villagers of enough level, who get a signing purse and become rookies (rank F);
  - adventurers who are hurt pay the guild for a full rest;
  - the fittest adventurers of one rank form a party, and go into an open dungeon of exactly that rank. A party never
    enters a dungeon of a lower rank, which leaves those for rookies. The highest rank with a fit party and a dungeon
    goes first;
  - the guild buys the loot the party carries out, at market price, as far as its purse allows, and the party is paid;
  - survivors with enough coin, from their share of the loot, may train into a combat class (the guild is the trainer).

Coin only moves here: adventurers pay the guild and the guild pays adventurers, and the realm funds the guild from
its treasury. Nothing is minted: the only coin that enters the world is paid out of a dungeon's power (dungeon_ops).
"""
from __future__ import annotations

import random

from . import expedition, instance, ranks
from .combat import combatant_of_person
from .model import Event
from .money import _balance, price, transfer
from .progression import change_class, prerequisites_met
from .rules import is_human


def _cfg(content) -> dict:
    return content.config["guild"]


def fund_guilds(world, content) -> None:
    """Each realm gives its guilds coin from its treasury, above a floor."""
    cfg = _cfg(content)
    for guild in sorted(world.guilds.values(), key=lambda g: g.id):
        owner = world.regions[guild.region].owner
        if owner not in world.factions or world.factions[owner].extinct:
            continue
        spare = world.factions[owner].treasury - cfg["treasury_floor"]
        if spare <= 0:
            continue
        transfer(world, ("treasury", owner), ("guild", guild.id), min(cfg["funding"], spare), "guild funding")


def roster(world, guild) -> list:
    """Living adventurers of the guild's city who belong to no faction: its rookies, and those who have trained."""
    return sorted((p for p in world.npcs.values()
                   if p.region == guild.region and p.faction is None and "adventurer" in p.tags and not p.away),  # (one who is inside a dungeon is not on the roster until they come out)
                  key=lambda p: p.id)


def enlist(world, content, guild, n: int) -> list:
    """The guild asks villagers of enough level to join. It gives each recruit a signing purse, to start on the road
    with, and the recruit becomes an adventurer of rank F. Villagers rarely have coin of their own. Returns those who joined."""
    cfg = _cfg(content)
    purse = cfg["signing_purse"]
    joined = []
    candidates = sorted((p for p in world.npcs.values()
                         if p.region == guild.region and p.cls == "villager" and p.faction is None
                         and p.level >= cfg["enlist_min_level"] and not p.controlled_by),  # a player decides their own character
                        key=lambda p: (-p.level, p.id))
    for person in candidates:
        if len(joined) >= cfg["enlist_per_cycle"]:
            break
        if _balance(world, ("guild", guild.id)) < purse:
            break  # the guild cannot afford to sign anyone
        transfer(world, ("guild", guild.id), ("person", person.id), purse, "signing purse")
        from .recruitment import start_class
        import random as _random
        change_class(world, content, person, start_class(content, _random.Random(f"{world.seed}:enlist:{n}:{person.id}")), n)
        person.rank = ranks.letters(content)[0]
        person.clears = 0
        if "adventurer" not in person.tags:
            person.tags.append("adventurer")
        joined.append(person)
        world.events.append(Event(cycle=n, kind="guild", actor=person.id,
                                  text=f"{person.name} joins the {guild.name} as a rank F adventurer."))
    return joined


def _inn_for(world, content, guild, person):
    """The inn, and the keeper who is paid, where a CPU adventurer takes a room (G10, decision D9): the inn of the settlement they belong to,
    else the inn of the guild's own; None if config guild.rest_at is not "inn" or neither has a keeper (a region with no inn keeps the old path)."""
    if _cfg(content).get("rest_at", "guild") != "inn":  # (a save made before G10 carries its own config: it rests at the guild, as it did)
        return None
    from .locations import active, first_place, site_of
    from .sleeping import keeper_of
    if not active(world, content):
        return None
    guild_place = world.places.get(getattr(guild, "place", ""))
    for site_id in (site_of(person), guild_place.site if guild_place else ""):
        site = world.sites.get(site_id)
        inn = first_place(world, site, "inn") if site else ""
        keeper = keeper_of(world, inn) if inn else None
        if keeper is not None and keeper.id != person.id:
            return site_id, inn, keeper
    return None


def rest_at_guild(world, content, guild, n: int) -> None:
    """Hurt adventurers pay for a full rest: the keeper of an inn where they are (G10), or the guild when there is no inn to go to. Those who
    cannot pay go without."""
    cfg = _cfg(content)
    for person in roster(world, guild):
        combatant = combatant_of_person(world, person)
        if combatant.hp >= combatant.max_hp:
            continue
        if _balance(world, ("person", person.id)) < cfg["inn_cost"]:
            continue
        inn = _inn_for(world, content, guild, person)
        if inn is not None:
            site_id, place, keeper = inn
            transfer(world, ("person", person.id), ("person", keeper.id), cfg["inn_cost"], "a room at the inn")
            from .locations import put_here
            put_here(world, person, site_id, place)  # they went to the inn for it
        else:
            transfer(world, ("person", person.id), ("guild", guild.id), cfg["inn_cost"], "a room at the guild")
        person.hp = -1.0  # hit points back to full
        from .mana import rest as mana_rest
        mana_rest(world, person)


def _fit(world, guild, content, people) -> list:
    cfg = _cfg(content)
    fit = []
    for person in people:
        combatant = combatant_of_person(world, person)
        if combatant.hp >= cfg["rested_share"] * combatant.max_hp:
            fit.append(person)
    return sorted(fit, key=lambda p: (-p.level, p.id))


def _choose_party(world, content, guild) -> tuple[list, object] | None:
    """A party of fit adventurers of one rank, and the open dungeon of exactly that rank it goes into.

    The highest rank with enough fit people and a dungeon of that rank goes first. None if no one can go."""
    cfg = _cfg(content)
    people = roster(world, guild)
    fit = _fit(world, guild, content, people)
    from . import party, reservations
    following = party.followers(world)  # whoever a player has taken along stays with them
    if following:
        fit = [p for p in fit if p.id not in following]
    claimed = reservations.held(world)  # a player on the way to a dungeon holds it for a while (reservations.py)
    open_here = [d for d in world.dungeons.values() if d.status == "open" and not d.occupied_by and guild.region in d.known and d.id not in claimed]
    for rank in reversed(ranks.letters(content)):
        group = [p for p in fit if p.rank == rank]
        dungeons = sorted((d for d in open_here if d.rank == rank), key=lambda d: d.id)
        if len(group) < cfg["min_party"] or not dungeons:
            continue
        return group[:_group_size(world, content, group)], dungeons[0]
    return None


def _group_size(world, content, group: list) -> int:
    """How many of a group of fit adventurers the guild sends: `party.cpu_group_size`, or (`party.cpu_follows_limit`) the limit their strongest member's leadership gives."""
    cfg = content.config["party"]
    if not cfg.get("cpu_follows_limit"):
        return int(cfg["cpu_group_size"])
    from .leadership import leadership
    return min(cfg["base_size"] + max((leadership(world, content, p) for p in group), default=0), cfg["max_size"])


def sell_loot(world, content, guild, members: list, n: int) -> float:
    """The guild buys the materials a party carries, at market price, as far as its purse allows. Returns the coin paid."""
    cfg = _cfg(content)
    region = world.regions[guild.region]
    paid_total = 0.0
    for item in sorted(guild.stock):
        qty = guild.stock[item]
        if qty <= 0:
            continue
        unit = price(world, guild.region, item) * cfg["sell_share"]
        if unit <= 0:
            continue
        affordable = min(qty, _balance(world, ("guild", guild.id)) / unit)
        if affordable <= 1e-9:
            continue
        cost = affordable * unit
        share = cost / len(members)
        for person in members:
            transfer(world, ("guild", guild.id), ("person", person.id), share, f"loot sold: {item}")
        guild.stock[item] = qty - affordable
        region.stock[item] = region.stock.get(item, 0.0) + affordable  # the materials go on the market
        paid_total += cost
    return paid_total


def train(world, content, guild, members: list, n: int) -> list:
    """Survivors with enough coin, and the level and stats for a class in the guild's list, train into it. The coin
    goes to the guild, as the trainer's fee. Returns those who trained. A class change lowers the level, as always."""
    trained = []
    listed = content.config["guild"]["training"]
    for person in members:
        if not person.power > 0 or person.cls in listed or person.controlled_by:
            continue  # a player's class changes only by their own choice (the "learn a class" service), never by the guild's rules; already trained: a trained fighter does not pay again, nor lose their level again
        from .reclass import class_line
        line = class_line(world, content, person)  # a companion in a player's party trains only within its own class line
        for cls in listed:
            if line is not None and cls not in line:
                continue
            if prerequisites_met(world, person, cls) is not None:
                continue
            cost = _cfg(content)["training_fee"]
            if _balance(world, ("person", person.id)) < cost:
                continue
            transfer(world, ("person", person.id), ("guild", guild.id), cost, f"training as {cls}")
            change_class(world, content, person, cls, n)
            trained.append(person)
            world.events.append(Event(cycle=n, kind="guild", actor=person.id,
                                      text=f"{person.name} trains as a {cls} at the {guild.name}."))
            break
    return trained


def adventure(world, content, n: int) -> list:
    """Each guild, in turn: enlists, rests, and sends one party out by rank. The party is away for the run's time (instance.py); `finish_run` settles
    the run when they come out."""
    sent = []
    for guild in sorted(world.guilds.values(), key=lambda g: g.id):
        enlist(world, content, guild, n)
        rest_at_guild(world, content, guild, n)
        choice = _choose_party(world, content, guild)
        if choice is None:
            continue
        members, dungeon = choice
        party = expedition.form_party(world, content, [m.id for m in members],
                                      party_id=f"{guild.id}-party-{n}")
        sent.append(instance.send(world, content, party, members, dungeon, n, "guild", {"guild": guild.id, "n": n}))
    return sent


def finish_run(world, content, rec: dict) -> dict:
    """A guild's party comes out of its dungeon (instance.come_back): the run is played out and settled at this beat, the loot goes to the guild,
    the guild buys it and trains the survivors."""
    n = world.cycle
    guild = world.guilds[rec["payload"]["guild"]]
    party = world.parties[rec["party"]]
    dungeon = world.dungeons.get(rec["dungeon"])
    members = [world.npcs[m] for m in rec["members"] if m in world.npcs]
    rng = random.Random(f"{world.seed}:adventure:{guild.id}:{rec['payload']['n']}")
    try:
        record = expedition.run(world, content, dungeon, party, rng, cycle=n) if dungeon is not None \
            else {"outcome": "closed", "log": ["the dungeon is gone"], "dungeon": rec["dungeon"], "theme": ""}
    finally:
        instance.leave(world, party.id)
    survivors = [m for m in members if m.power > 0]  # those who died in the dungeon are not paid
    for item, qty in party.stash.items():
        guild.stock[item] = guild.stock.get(item, 0.0) + qty
    party.stash.clear()
    if survivors:
        record["sold"] = sell_loot(world, content, guild, survivors, n)
        record["trained"] = [p.name for p in train(world, content, guild, survivors, n)]
    return record
