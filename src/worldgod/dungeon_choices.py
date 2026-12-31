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
    if dungeon.occupied_by:
        return _refused("another party is inside that dungeon right now")
    if not known_to(person, dungeon):
        return _refused("that dungeon is not known where they are")
    from .locations import scope_for
    mouth = world.sites.get(f"dungeon:{dungeon.id}")
    if mouth is not None and scope_for(world, person, "venue") == "place" and person.site != mouth.id:
        return _refused("they must be at the mouth of the dungeon to go in")

    from .playerchar import untouchable
    if person.away:
        return _refused(f"{person.name} is already inside a dungeon")
    if untouchable(person):
        return _refused(f"{person.name} is logged off or standing in, and cannot go into a dungeon")
    if person.trip is not None or person.shift:  # busy on the road or at work: nothing is left half done by going in
        return _refused(f"{person.name} is busy, on {'a trip' if person.trip is not None else 'a shift'}")
    members = [person]
    for cid in companion_ids:
        other = world.npcs.get(cid)
        if other is None or other.id == person.id:
            return _refused(f"there is no companion called {cid}")
        if other.away:
            return _refused(f"{other.name} is {instance.away_note(world, other)}")
        if untouchable(other):
            return _refused(f"{other.name} is logged off or standing in, and cannot go into a dungeon")
        if other.region != person.region:
            return _refused(f"{other.name} is not in the same region")
        if other in members:
            return _refused(f"{other.name} is named twice")
        members.append(other)

    guild_cfg = content.config["guild"]
    dungeon_cfg = content.config["dungeons"]
    from . import party as party_rules
    if len(members) > party_rules.limit(world, content, person):  # too few only warns (see warnings below); the limit is the leader's own
        return _refused(f"a party takes at most {party_rules.limit(world, content, person)} members led by {person.name}")
    for member in members:
        fighter = combatant_of_person(world, member)
        if fighter.hp / fighter.max_hp < guild_cfg["rested_share"]:
            return _refused(f"{member.name} is not rested enough to go in")

    from . import ranks, refusals
    warnings = refusals.entry_warnings(content, dungeon.rank, ranks.party_rank(content, members), len(members))  # DANGER lines: they go in anyway
    try:
        party = expedition.form_party(world, content, [m.id for m in members], party_id=f"{person.id}-party-{n}")
    except ValueError as error:  # a member who cannot fight (not of the combat caste) is a refusal, not a crash
        return _refused(str(error))
    instance.send(world, content, party, members, dungeon, n, "player", {"person": person.id, "n": n, "choices": dict(choices or {})})
    from . import reservations
    reservations.release(world, person.id)  # they have gone in: the claim is spent (the dungeon is theirs while they are inside)
    return {"outcome": "away", "dungeon": dungeon.id, "party": party.id, "members": [m.id for m in members], "warnings": warnings, "return_at": n + instance.duration(content, dungeon)}


def finish_run(world, content, rec: dict) -> dict:
    """The party's time in the dungeon is up (instance.come_back): play the run out now, settle it, and put them back in the world. A seated
    member answers the rooms' questions and takes their turns in the fights inside this call. Returns the record of the run (the same one
    world.expeditions keeps), with what each member's purse gained, whether the loot was kept, who trained, and "away": how long they were gone."""
    payload = rec["payload"]
    person = world.npcs.get(payload["person"])
    dungeon = world.dungeons.get(rec["dungeon"])
    party = world.parties[rec["party"]]
    members = [world.npcs[m] for m in rec["members"] if m in world.npcs]
    choices = payload.get("choices") or {}
    n = world.cycle  # the run's results land now, at the beat they come out
    purses = {m.id: m.wealth for m in members}
    rng = random.Random(f"{world.seed}:enter:{payload['person']}:{payload['n']}")
    try:
        record = expedition.run(world, content, dungeon, party, rng, cycle=n, policy=dict(choices)) if dungeon is not None \
            else {"outcome": "closed", "log": ["the dungeon is gone"], "dungeon": rec["dungeon"], "theme": ""}
    finally:
        instance.leave(world, party.id)
    record["coin_by"] = {m.id: round(m.wealth - purses[m.id], 2) for m in members}  # what each member's purse gained (for the result summary)
    record["away"] = {"entered": rec["entered"], "returned": n, "beats": n - rec["entered"]}
    if record.get("outcome") in ("refused", "closed"):  # the run's own refusal, with its reason from its log
        record["reason"] = "; ".join(record["log"]) or f"the dungeon is {record['outcome']}"
        return record

    record["kept"] = choices.get("loot", "sell") in ("carry", "keep")  # carried out in the pack, or left with the market (for the result summary)
    if person is None:  # the leader is gone: what they carried goes to the market
        record["kept"] = False
    if record["kept"]:
        for item, qty in party.stash.items():
            person.inventory[item] = person.inventory.get(item, 0.0) + qty
    else:
        region = person.region if person is not None else party.region
        market = world.regions[region].stock
        for item, qty in party.stash.items():
            market[item] = market.get(item, 0.0) + qty
    party.stash.clear()
    guild = next((g for g in world.guilds.values() if g.region == party.region), None)
    survivors = [m for m in members if m.power > 0]  # as in the guild's own runs, only survivors train
    if guild is not None and survivors:
        from . import adventuring
        trained = adventuring.train(world, content, guild, survivors, n)  # the guild's rules: coin, level, stats, trainer
        record["trained"] = [m.name for m in trained]
    record["entered_by"] = payload["person"]
    from .cycle import _grant_xp
    _grant_xp(world, content, n, only={m.id for m in members})  # the run's experience is paid as they come out: a level it earns shows at once (levelup.py)
    return record
