"""Meeting something on the road, and hunting beyond the gate (docs/LOCATION_MODEL.md, 7.4; docs/WILD_FIGHTS.md).

When a player's trip steps into a zone that holds no settlement, they may meet a wild creature. A creature already roaming that zone means a meeting
for certain; otherwise there is a chance by band (near, mid or far from a settlement, config location.encounter.chance). What they meet is not that
creature but a **representative** drawn from the wild pool of the band (wild.representative): a monster line's stage, built the way a line monster is at the
hunter's own level and in full, and now and then, when the line has grown in that region, an elder or a stage up. Nothing is taken out of the world
for it: the roaming creature stays.

A hunt (activities.py, the `hunt_wild` action) is the same fight, started on purpose from a gate: its representative was drawn when the hunt began and
is fought when the search ends. Either way the fight is combat.fight with the player's seat as their controller, so the beat waits on their turns as
a dungeon room does, and what follows is one thing (`settle`): hit points and potions, the line's record, experience, what the foe leaves, the
bestiary and the log.

Randomness: one stream per person and beat, random.Random(f"{seed}:road:{person id}:{beat}") on the road and random.Random(f"{seed}:hunt:{person
id}:{beat the hunt began}") for a hunt (and ":fight" for its fight), used for the roll, the draw of the representative and the fight. It never
touches the beat's shared stream.
"""
from __future__ import annotations

import random

from . import locations, party_scaling, spellbooks, wild
from .model import Event
from .wild import band_for_steps, steps_from_settlement, wild_in_zone


def _cfg(content) -> dict:
    return (content.config.get("location") or {}).get("encounter") or {}


def _say(world, person, text: str, action: str = "move") -> None:
    world.events.append(Event(cycle=world.cycle, kind="encounter", text=text, actor=person.id, action=action))


def _meeting(world, content, person, zone_id: str, rng) -> str | None:
    """The band of what is met in this zone, or None: nothing in a zone with a settlement, always something where a wild creature roams, and
    otherwise a chance by how far the zone lies from a settlement."""
    if world.zones[zone_id].settlement:
        return None
    band = band_for_steps(steps_from_settlement(world, zone_id))
    if any(c.wild_kind in content.wild for c in wild_in_zone(world, zone_id)):
        return band
    return band if rng.random() < _cfg(content).get("chance", {}).get(band, 0.0) else None


def _nearest_gate(world, person):
    """The gate of the settlement nearest to where a person stands (ties by site id): where the beaten wake."""
    spots = [s for s in world.sites.values() if s.kind == "settlement"]
    here = world.zones[person.zone]
    site = min(spots, key=lambda s: (abs(world.zones[s.zone].x - here.x) + abs(world.zones[s.zone].y - here.y), s.id))
    from .travel import gate_of
    return site, gate_of(world, site)


def settle(world, content, person, rep: dict, rng, intro: str, underground: bool = False, out: dict | None = None, arena: dict | None = None) -> str:
    """Fight a representative with the person, and settle what follows. Returns who won: "party", "foes" or "fled". Their hit points, mana and
    potions are settled; a win earns experience and leaves the foe's materials in the pack; the line's record moves (a loss for it when it falls,
    a gain when it beats the player, nothing for a flight); the bestiary learns the foe. Where the person stands afterwards is the caller's. `underground` is a monster's hunt in the Depths (depths.finish_hunt): the same fight, flight and
    experience, but the wild record of the region does not move and nothing is left in a pack (a monster has none). Underground, the creatures that fight beside the monster are its own pack (monster_pack.py): the
    ones who fall are dead, and what is won is shared among those standing as a party shares it. `out`, when given, is filled with what the caller needs of that: {"earners": ids, "gained": {id: experience}, "bonus": {id: multiplier}, "allies": [keys of the temporary allies still standing], "hp": {key: hit points left}}.
    `arena` is what an Explore result sets up (explore.py), made at the moment of the fight and never kept: {"foes": the fighters (instead of the representative's group), "foe_text": how the opening names them,
    "foe_name": how the win names them, "allies": temporary fighters on the monster's side (computer-played, not persons: what is won is divided among those standing, and their share is lost), "setup": a function
    called with (own, party, foes) before the first blow, "members": the records the experience is paid for, "share": the reward share of each, "learn": whether the bestiary learns the foes, "can_flee"}."""
    from . import combat
    from .combat import combatant_of_person, fight, seated_controllers
    own = combatant_of_person(world, person)
    arena = arena or {}
    if underground:   # the monster's own pack fights beside it, wherever it hunts (monster_pack.py)
        from . import monster_pack as pack
        mates = [m for m in pack.members(person) if m.power > 0]
    else:
        mates = [world.npcs[c] for c in wild.companions_here(world, person)]  # the companions who stand here fight beside them, played by the CPU
    if "foes" not in arena:   # the creature the hunt drew and the others of its group, if any; a party above the reference size meets more (party_scaling.py)
        rep = party_scaling.scaled_rep(content, rep, 1 + len(mates))
        foes = wild.foes_of_rep(content, rep, f"rep-{person.id}-{world.cycle}")
    else:
        foes = arena["foes"]
    party = [own] + [combatant_of_person(world, m) for m in mates] + list(arena.get("allies") or [])
    if arena.get("setup"):
        arena["setup"](own, party, foes)
    can_flee = arena.get("can_flee", True)
    opening = intro.format(name=person.name, foe=arena.get("foe_text") or wild.group_text(rep))
    live = {"log": [], "round": 0, "kind": "wild", "scene": [opening] + ([rep["warning"]] if rep["warning"] else []), "expects_rewards": True}  # the page opens the fight with these lines
    if underground:
        live["where"] = "the Depths"   # the page says where it is, not "on the road"
    _say(world, person, opening)
    if rep["warning"]:
        _say(world, person, rep["warning"])
    result = fight(content, rng, party, foes, can_flee=can_flee, live=live,
                   controllers=seated_controllers(world, party, foes, can_flee=can_flee, live=live))
    person.hp = result.hp.get(person.id, person.hp)
    person.mp = result.mp.get(person.id, person.mp)
    for who in [person, *mates]:
        if who is not person and underground:
            who.hp = result.hp.get(who.id, who.hp)   # a pack member who falls is dead (pack.bury takes it out of the pack)
            if who.hp <= 0 and who.id in result.hp:
                who.power = 0.0
            who.mp = result.mp.get(who.id, who.mp)
        elif who is not person:
            who.hp = max(1.0, result.hp.get(who.id, who.hp)) if who.id in result.hp else who.hp  # a companion who falls is left hurt, not dead (nobody dies on a hunt)
            who.mp = result.mp.get(who.id, who.mp)
        used = result.potions_used.get(who.id, 0)
        if used:
            item = content.config["combat"]["potion_item"]
            who.inventory[item] = max(0, who.inventory.get(item, 0) - used)
        spellbooks.spend(content, who, result.scrolls_used.get(who.id))
    won = result.winner == "party"
    gained: dict = {}  # what the fight paid each of the party, for the page's conclusion (combat.set_rewards)
    from .lore import learn_wild
    for member in (dict((m["name"], m) for m in [rep, *(rep.get("adds") or [])]).values() if arena.get("learn", True) else ()):  # the bestiary learns each kind in the group once, judged against a lone one
        learn_wild(world, content, person, member["name"], own, wild.foe_of(content, member, "look"), slain=won)
    rec = content.config["wild"]["record"]
    if won:
        if not underground:
            wild.note(world, content, person.region, rep["kind"], -rec["loss"], lost=True)
        share = arena["share"] if "share" in arena else wild.reward_share(content, rep)  # a group's members each give a share of a lone creature's experience and drops
        members = arena["members"] if "members" in arena else [rep, *(rep.get("adds") or [])]
        # What the fight pays is one pool, divided evenly among the members who fought and are standing (the leader always counts), as in a
        # dungeon's coin: experience and the materials a creature leaves. A party does not earn more for being bigger, it shares.
        earners = [who for who in [person, *mates] if who is person or result.hp.get(who.id, 1.0) > 0]
        standing_allies = [a.key for a in (arena.get("allies") or []) if result.hp.get(a.key, 0.0) > 0]   # a temporary ally takes a share of the pool, and the share is lost with it
        n = len(earners) + len(standing_allies)
        bonus: dict = {}   # who got the punch-up bonus, and by how much (xp_rules.punch_up_mult): each member is compared by themselves, to their own share
        before = {who.id: who.level for who in earners}
        for who in earners:
            total, plain = wild.fight_xp_parts(content, who, members, share)
            gained[who.id] = total / n
            if total > plain + 1e-9:
                bonus[who.id] = total / plain
            from .cycle import queue_xp
            queue_xp(world, content, who.id, gained[who.id], None, 1.0)  # the player's own share is paid at once; a companion's waits for the action tick
        if out is not None:
            out.update({"earners": [who.id for who in earners], "gained": dict(gained), "bonus": dict(bonus), "allies": standing_allies, "hp": dict(result.hp)})
        found: dict = {}
        for m in members:
            for item, qty in ({} if underground else wild.drops_of(content, m)).items():
                found[item] = found.get(item, 0.0) + qty * share
        for item, qty in found.items():
            for who in earners:
                who.inventory[item] = who.inventory.get(item, 0.0) + qty / n
        grade, mine = rep["rating"], {item: qty / n for item, qty in found.items()}  # `mine` is the leader's own share, for the page's conclusion
        if not underground and grade in ("B", "A") and random.Random(f"{world.seed}:essence:{person.id}:{world.cycle}").random() < content.config["wild"]["hunt"]["essence_chance"]:
            key = f"brood_essence_{grade}"  # one unit cannot be cut: it goes to one of them, by a fixed draw
            lucky = earners[random.Random(f"{world.seed}:essence-to:{person.id}:{world.cycle}").randrange(n)]
            found[key] = 1.0
            lucky.inventory[key] = lucky.inventory.get(key, 0.0) + 1.0
            if lucky is person:
                mine[key] = 1.0
        text = f"{person.name} brings down the {arena.get('foe_name') or wild.group_name(rep)}"
        if found:
            text += ", and finds " + ", ".join(f"{q:g} {i.replace('_', ' ')}" for i, q in found.items())
            if n > 1:
                text += f", shared among {n}"
        _say(world, person, text + ".")
        if world.adv_quests and not underground:   # a quest to kill a monster line (quests.py): each creature of the group that fell counts for the player who brought it down
            from . import quests
            quests.on_kills(world, content, person, [str(m.get("line") or "") for m in members])
            if rep.get("elite"):   # the elite a guild quest asked for (quests.elite_rep)
                quests.on_elite(world, content, person, rep["elite"])
        # The levels the page lists are the ones reached: a player's share is paid at once (the level is already taken), a companion's waits (the level is worked out from what waits).
        # Working them out from the experience again after it was paid listed a level the character had not reached, or none for one they had.
        from . import xp_rules
        from .character import levels_after
        boost = xp_rules.global_multiplier(content)
        levels = {who.id: list(range(before[who.id] + 1, who.level + 1)) + levels_after(who, content, boost * sum(a for pid, a, *_ in world.pending_xp if pid == who.id)) for who in earners}
        combat.set_rewards(live, content, {w.id: w for w in [person, *mates]}, gained, items=mine, bonus=bonus, levels=levels)
    elif result.winner == "foes":
        if not underground:
            wild.note(world, content, person.region, rep["kind"], rec["growth_kill"], won=True)
    if out is not None and not won:
        out.update({"earners": [], "gained": {}, "bonus": {}, "allies": [], "hp": dict(result.hp)})
    if not won:
        combat.set_rewards(live, content, {person.id: person}, {person.id: 0.0}, items={})
    return result.winner


def meet(world, content, person, zone_id: str, came_from: str, beat: int) -> None:
    """Roll for an encounter on a step of the road, and fight it. The person's hit points, mana and potions, the trip and, if they
    are beaten or flee, where they stand, are all settled here. A player's character who is beaten falls (fall.py): where they wake, if they do, is settled by their answer."""
    if not _cfg(content):
        return
    rng = random.Random(f"{world.seed}:road:{person.id}:{beat}")
    band = _meeting(world, content, person, zone_id, rng)
    if band is None:
        return
    rep = wild.representative(world, content, person, band, rng, level=wild.party_level(world, person))
    winner = settle(world, content, person, rep, rng, "{name} meets {foe} on the road.")
    if winner == "party":
        _say(world, person, f"{person.name} drives off the {wild.group_name(rep)}.")
    elif winner == "fled":
        locations.set_zone(world, person, came_from)
        person.trip = None
        _say(world, person, f"{person.name} flees back the way they came.")
    elif winner == "foes":
        from . import fall
        foe = wild.group_name(rep)
        if fall.begin(world, content, person, "road", f"beaten by the {foe} on the road", f"You were beaten by the {foe} on the road."):
            _say(world, person, f"{person.name} is beaten by the {foe}.")  # a player's character waits on the wheel (fall.py): where they wake, if they do, is settled there
        else:
            site, gate = _nearest_gate(world, person)
            person.hp = 1.0
            person.trip = None
            locations.put(world, person, site.id, gate)
            _say(world, person, f"{person.name} is beaten, and wakes at the gate of {site.name}, barely alive.")
    locations.invalidate(world)


def hunt(world, content, person, rep: dict, began: int) -> None:
    """The search is over: fight the representative the hunt drew. They stand at the gate they set out from; if they flee they come back to it (nothing is lost), and if a player's
    character is beaten they fall (fall.py): the player chooses, and if the character lives they wake there at one hit point."""
    rng = random.Random(f"{world.seed}:hunt:{person.id}:{began}:fight")
    winner = settle(world, content, person, rep, rng, "{name} finds {foe}.")
    if winner == "party":
        _say(world, person, f"{person.name} comes back to the gate.", "hunt")
    elif winner == "fled":
        _say(world, person, f"{person.name} breaks off and comes back to the gate.", "hunt")
    elif winner == "foes":
        from . import fall
        foe = wild.group_name(rep)
        if fall.begin(world, content, person, "hunt", f"beaten by the {foe} on a hunt", f"You were beaten by the {foe} on the hunt."):
            _say(world, person, f"{person.name} is beaten by the {foe}.", "hunt")  # the wheel decides what follows (fall.py)
        else:
            person.hp = 1.0
            _say(world, person, f"{person.name} is beaten, and is carried back to the gate, barely alive.", "hunt")
    locations.invalidate(world)
