"""A dungeon's life in the world: made by a god, paid out to those who clear it, and collapsed.

The power and the coin of a dungeon:
  - making it reserves the god's power (power.commit). The reserve is what backs the dungeon's treasury.
  - paying out loot burns power from the reserve and mints the same amount of coin for the party. Power and
    coin move together, so no coin is created without power behind it.
  - collapsing returns whatever is left in the reserve to the god. Treasure that was never paid out lapses,
    so it is never minted at all.
"""
from __future__ import annotations

from . import power
from .dungeon import generate
from .money import mint


def reserve_of(world, dungeon) -> float:
    """The power a dungeon still holds."""
    return world.power_reserves.get(dungeon.id, 0.0)


def create(world, content, god_id: str, theme: str, spend: float, seed: str, created: int) -> "Dungeon":
    """A god spends power to make a dungeon. Raises ValueError if the god cannot afford it."""
    god = world.gods[god_id]
    if spend <= 0:
        raise ValueError("a dungeon needs some power spent on it")
    if god.power < -1e-9:
        raise ValueError(f"{god.name} is in debt ({-god.power:.1f} power owed) and cannot make a dungeon until it is clear")
    if god.power + 1e-9 < spend:
        raise ValueError(f"{god.name} has {god.power:.1f} power and cannot spend {spend:.1f}")
    dungeon_id = f"{god_id}-{len([d for d in world.dungeons.values() if d.god == god_id]) + 1}"
    power.commit(world, god_id, dungeon_id, spend, f"{god.name} makes a {theme} dungeon")
    dungeon = generate(content, theme, spend, seed, dungeon_id, god=god_id, created=created)
    dungeon.expires = created + content.config["dungeons"]["expires_after"]
    dungeon.treasure_cap = dungeon.treasury  # the coin it was made to hold: regrowth refills toward this
    from .chests import extra_gold
    dungeon.chest_budget = extra_gold(content, spend)  # its chests are rolled from this when a party first goes in
    world.dungeons[dungeon_id] = dungeon
    return dungeon


def create_lair(world, content):
    """Make the brood queen's lair: a permanent dungeon with no power behind its treasure. It never expires. Once
    cleared it stays cleared (the brood does not rebuild it). Returns the lair, or None if its region has no free ground."""
    cfg = content.config["lair"]
    from .dungeon import spend_for
    zones = sorted((z for z in world.zones.values()
                    if z.region == cfg["region"] and not z.settlement and not z.dungeon), key=lambda z: z.id)
    if not zones:
        return None
    zone = zones[0]
    dungeon = generate(content, cfg["theme"], spend_for(content.config["dungeons"], cfg["strength"]),
                       world.seed, "lair-brood", god="", created=world.cycle)
    dungeon.treasury = 0.0          # no power stands behind its coin, so it holds none to pay out
    dungeon.expires = -1
    dungeon.permanent = True
    dungeon.zone = zone.id
    dungeon.known = [cfg["region"]]
    zone.dungeon = dungeon.id
    world.dungeons[dungeon.id] = dungeon
    return dungeon


def pay_out(world, content, dungeon, amount: float, recipients: list, reason: str, opener=None) -> float:
    """Pay up to `amount` of the dungeon's treasure to the recipients, split evenly. Returns what was paid.

    Limited by what the dungeon still promises and by the power it holds to back it. With an `opener` the split is in whole coins and
    the opener also takes what does not divide (a chest's gold: loot.py).
    """
    per_coin = content.config["dungeons"]["power_per_coin"]
    affordable = reserve_of(world, dungeon) / per_coin if per_coin > 0 else dungeon.treasury
    paid = max(0.0, min(amount, dungeon.treasury, affordable))
    if paid <= 0 or not recipients:
        return 0.0
    power.burn(world, dungeon.id, paid * per_coin, reason)
    dungeon.treasury -= paid
    share = paid / len(recipients)
    if opener is not None and len(recipients) > 1:
        from .loot import split_gold
        share, extra = split_gold(paid, len(recipients))
    else:
        extra = share
    for person in recipients:
        mint(world, ("person", person.id), extra if (opener is not None and person.id == opener.id) else share, reason)
    return paid


def collapse(world, dungeon, reason: str) -> float:
    """The dungeon ends. Its unspent power returns to the god who made it, and any treasure left lapses.
    Returns the power given back."""
    back = reserve_of(world, dungeon)
    if back > 0:
        power.release(world, dungeon.id, dungeon.god, back, reason)
    dungeon.treasury = 0.0
    zone = world.zones.get(dungeon.zone)
    if zone is not None and zone.dungeon == dungeon.id:
        zone.dungeon = ""  # the ground is free for another dungeon
    from .sitelife import close_dungeon_site
    close_dungeon_site(world, dungeon)  # and nobody is left standing at its mouth
    return back


def expire_due(world, cycle: int) -> list:
    """Collapse every open dungeon whose time has run out without it being cleared. Returns those dungeons."""
    from .model import Event
    ended = []
    for dungeon in sorted(world.dungeons.values(), key=lambda d: d.id):
        if dungeon.status == "open" and not dungeon.permanent and cycle >= dungeon.expires and not dungeon.occupied_by:  # (a party inside it holds it open)
            back = collapse(world, dungeon, f"{dungeon.id} runs out of time")
            dungeon.status = "collapsed"
            world.events.append(Event(
                cycle=cycle, kind="dungeon",
                text=f"{dungeon.id} collapses uncleared. {back:.1f} power returns to its god."))
            ended.append(dungeon)
    return ended


def regenerate(world, content, cycle: int) -> float:
    """Scratch experiment. Treasure grows back in an open dungeon that no party has entered for `rest_cycles`.
    The god's power refills the reserve (power.commit), so the power and coin ledgers still hold."""
    cfg = content.config["dungeons"].get("regen")
    if not cfg:
        return 0.0
    from . import power
    per_coin = content.config["dungeons"]["power_per_coin"]
    max_open = content.config["dungeons"]["max_open"]
    open_count = sum(1 for d in world.dungeons.values() if d.status == "open")
    grown = 0.0
    for dungeon in sorted(world.dungeons.values(), key=lambda d: d.id):
        if dungeon.status not in ("open", "cleared") or dungeon.occupied_by:  # a cleared dungeon refills too, so it can be entered again; not while a party is inside
            continue
        cap = dungeon.treasure_cap
        since = dungeon.last_entered if dungeon.last_entered >= 0 else dungeon.created
        if cycle - since < cfg["rest_cycles"]:
            continue
        want = min(cfg["per_cycle"] * cap, cap - dungeon.treasury)
        if want <= 1e-9:
            continue
        moved = power.commit(world, dungeon.god, dungeon.id, want * per_coin,
                             f"{dungeon.id} regrows its treasure")
        added = moved / per_coin
        dungeon.treasury += added
        grown += added
        if dungeon.status == "cleared" and dungeon.treasury >= cap - 1e-9 and open_count < max_open:
            dungeon.status = "open"  # refilled, and there is room under the open cap: open to parties again
            dungeon.expires = cycle + content.config["dungeons"]["expires_after"]
            open_count += 1
    return grown
