"""A controlled character enters a dungeon (docs/PLAYABLE_PLAN.md, T15).

The player names the dungeon, the companions who go with them, and their choices for the run, all up front, on the
intent that enters. The run then uses those choices and never stops to ask:
  - "chests": "open" (the default) or "skip" (a cleared room's chests stay where they are)
  - "camp": "use" (the default) or "skip" (the party keeps its camp kit in a safe room)
  - "loot": "sell" (the default: what the party carries out goes to the region's market) or "carry" ("keep" is the old word for it: into the
    controlled person's own inventory)
A fight in the run waits on the player's turns through their seat (see combat.seated_controllers).
"""
from __future__ import annotations

import random

from . import expedition, instance
from .combat import combatant_of_person


def _refused(reason: str) -> dict:
    return {"outcome": "refused", "reason": reason, "log": []}


def known_to(person, dungeon) -> bool:
    """Whether the person has heard of the dungeon: word has reached the region they are in, or they were told of it themselves (the notice
    board, the talk at the inn: it is in their own list of known sites)."""
    return person.region in dungeon.known or f"dungeon:{dungeon.id}" in (person.known_sites or [])


def enter_dungeon(world, content, person, dungeon_id, companion_ids, choices: dict, n: int) -> dict:
    """Take the controlled person, with their chosen companions, into an open dungeon. Returns the record of the run, or
    a refusal with the reason."""
    dungeon = world.dungeons.get(dungeon_id)
    if dungeon is None:
        return _refused(f"there is no dungeon called {dungeon_id}")
    if dungeon.status != "open":
        return _refused("that dungeon is not open")
    if not known_to(person, dungeon):
        return _refused("that dungeon is not known where they are")
    from .locations import scope_for
    mouth = world.sites.get(f"dungeon:{dungeon.id}")
    if mouth is not None and scope_for(world, person, "venue") == "place" and person.site != mouth.id:
        return _refused("they must be at the mouth of the dungeon to go in")

    from .playerchar import untouchable
    if untouchable(person):
        return _refused(f"{person.name} is logged off or standing in, and cannot go into a dungeon")
    if person.trip is not None or person.shift:  # busy on the road or at work: nothing is left half done by going in
        return _refused(f"{person.name} is busy, on {'a trip' if person.trip is not None else 'a shift'}")
    members = [person]
    for cid in companion_ids:
        other = world.npcs.get(cid)
        if other is None or other.id == person.id:
            return _refused(f"there is no companion called {cid}")
        if untouchable(other):
            return _refused(f"{other.name} is logged off or standing in, and cannot go into a dungeon")
        if other.region != person.region:
            return _refused(f"{other.name} is not in the same region")
        if other in members:
            return _refused(f"{other.name} is named twice")
        members.append(other)

    guild_cfg = content.config["guild"]
    dungeon_cfg = content.config["dungeons"]
    if not guild_cfg["min_party"] <= len(members) <= dungeon_cfg["max_party"]:
        return _refused(f"a party needs {guild_cfg['min_party']} to {dungeon_cfg['max_party']} members")
    for member in members:
        fighter = combatant_of_person(world, member)
        if fighter.hp / fighter.max_hp < guild_cfg["rested_share"]:
            return _refused(f"{member.name} is not rested enough to go in")

    try:
        party = expedition.form_party(world, content, [m.id for m in members], party_id=f"{person.id}-party-{n}")
    except ValueError as error:  # a member who cannot fight (not of the combat caste) is a refusal, not a crash
        return _refused(str(error))
    rng = random.Random(f"{world.seed}:enter:{person.id}:{n}")
    purses = {m.id: m.wealth for m in members}
    instance.enter(world, party.id, members, dungeon.id, n)  # from here until `leave` the party is out of the world's time (instance.py)
    try:
        record = expedition.run(world, content, dungeon, party, rng, cycle=n, policy=dict(choices or {}))
    finally:
        instance.leave(world, party.id)  # they come out at the beat they went in at (it checks that the world did not move for them)
    record["coin_by"] = {m.id: round(m.wealth - purses[m.id], 2) for m in members}  # what each member's purse gained (for the result summary)
    if record.get("outcome") in ("refused", "closed"):  # the run's own refusal, with its reason from its log
        record["reason"] = "; ".join(record["log"]) or f"the dungeon is {record['outcome']}"
        return record

    record["kept"] = (choices or {}).get("loot", "sell") in ("carry", "keep")  # carried out in the pack, or left with the market (for the result summary)
    if record["kept"]:
        for item, qty in party.stash.items():
            person.inventory[item] = person.inventory.get(item, 0.0) + qty
    else:
        market = world.regions[person.region].stock
        for item, qty in party.stash.items():
            market[item] = market.get(item, 0.0) + qty
    party.stash.clear()
    guild = next((g for g in world.guilds.values() if g.region == person.region), None)
    survivors = [m for m in members if m.power > 0]  # as in the guild's own runs, only survivors train
    if guild is not None and survivors:
        from . import adventuring
        trained = adventuring.train(world, content, guild, survivors, n)  # the guild's rules: coin, level, stats, trainer
        record["trained"] = [m.name for m in trained]
    record["entered_by"] = person.id
    from . import reservations
    reservations.release(world, person.id)  # they have been in: the claim is spent
    return record
