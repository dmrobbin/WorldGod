"""Death and succession.

A person dies when their power falls to the death threshold. Their goddess blessings end and part
of the spent power returns. If they led a faction, their named heir takes over; if the heir is gone,
the strongest remaining member does. A faction with no one left to lead it falls, and its regions
pass to the strongest neighbour.

Dead people move to world.dead, so the record stays but they no longer act or count toward power.
"""
from __future__ import annotations

from .model import Event


def _say(world, n: int, kind: str, text: str, actor: str | None = None) -> None:
    world.events.append(Event(cycle=n, kind=kind, text=text, actor=actor))


def doomed(content, npc) -> bool:
    """A person whose power is below the death threshold has fallen (a level-1 person with average stats stands exactly on it, and lives; a death sets power to 0), though they stay in world.npcs until the next resolve_deaths (once a day, on the slow
    tick). Until then they cannot decide or act (cycle._choose_all, commitments) and earn no experience (cycle._grant_xp, queue_xp): the dead do not level.
    A held or stand-in character cannot die."""
    from .playerchar import untouchable
    return npc.power < content.config["succession"]["death_power"] and not untouchable(npc)


def resolve_deaths(world, content, n: int) -> None:
    for npc in sorted(list(world.npcs.values()), key=lambda p: p.id):
        if doomed(content, npc):  # a held or stand-in character cannot die
            _die(world, content, npc, n)


def _die(world, content, npc, n: int) -> None:
    from .playerchar import released_on_death
    released_on_death(world, npc)  # a controlled character's death is an automatic abandon (docs/PLAYABLE_PLAN.md)
    if getattr(npc, "depths", None) and npc.depths.get("pack"):   # a monster's pack scatters when it dies (monster_pack.py)
        from .monster_pack import scatter
        scatter(world, content, npc)
    del world.npcs[npc.id]
    world.dead[npc.id] = npc
    from .locations import invalidate
    invalidate(world)   # the place and site indexes name the living: the next reader (note_met) must not meet the dead
    world.death_cycle[npc.id] = n
    from .gear import drop_all
    from .shop import lapse_unfinished
    lapse_unfinished(world, npc.id)  # the orders a dead smith had not yet made lapse: they were only promises
    for item in world.gear.values():  # gear a dead smith was holding goes back to its owner
        if item.custody == npc.id:
            item.custody = None
            item.ready = False
    drop_all(world, npc)  # their weapons and armour lie where they fell, for anyone to take up
    from .rules import is_human
    region = world.regions.get(npc.region)
    if is_human(world, npc) and region is not None:  # the defeated are meat for the brood
        region.stock["meat"] = region.stock.get("meat", 0.0) + content.config["brood"]["meat_per_death"]
    if npc.faction == content.config["factions"]["roles"]["monsters"] and region is not None:  # the brood's chitin and bone are worked into gear
        from .brood import parts_from_death
        parts = parts_from_death(content, npc)
        region.stock["brood_parts"] = region.stock.get("brood_parts", 0.0) + parts
        from .brood import essence_drop
        grade = essence_drop(world, content, npc, n)  # brood essence, for enchantments; a graded chance
        if grade:
            region.stock[f"brood_essence_{grade}"] = region.stock.get(f"brood_essence_{grade}", 0.0) + 1.0
    who = "A hidden presence" if npc.hidden else npc.name
    place = f" in {region.name}" if region is not None else ""
    cause = f", {npc.cause_of_harm}" if npc.cause_of_harm else ""
    _say(world, n, "death", f"{who} has fallen{place}{cause}.", actor=npc.id)

    refund = content.config["goddesses"]["death_refund"]
    for champ in [c for c in world.champions if c.npc_id == npc.id]:
        goddess = world.goddesses[champ.goddess_id]
        returned = champ.cost * refund
        goddess.power += returned
        world.champions.remove(champ)
        _say(world, n, "goddess",
             f"{goddess.name} recovers {returned:.0f} power as {who}'s blessing ends.", actor=npc.id)

    if npc.faction and npc.faction in world.factions:
        faction = world.factions[npc.faction]
        if faction.leader_id == npc.id and not faction.extinct:
            _succeed(world, faction, npc, n)
    _royal(world, content, npc, n)
    _settlement_governors(world, npc, n)


def _settlement_governors(world, fallen, n: int) -> None:
    """A settlement always has a governor. When its governor falls, the next noble of the settlement's realm
    takes over; with none, the next character of the realm. With no one left to take it, the settlement is destroyed."""
    from .rules import is_human
    for spot in [s for s in world.settlements.values() if s.governor == fallen.id]:
        owner = world.regions[spot.region].owner
        candidates = [p for p in world.npcs.values()
                      if p.faction == owner and is_human(world, p) and "retired" not in p.tags and p.id != fallen.id]
        pick = _closest(world, spot.region, candidates)
        if pick is None:
            del world.settlements[spot.id]
            if world.zones.get(spot.zone) is not None:
                world.zones[spot.zone].settlement = ""
            from .sitelife import close_settlement_site
            close_settlement_site(world, spot)  # its site and places go, and its people are put in open country
            _say(world, n, "death", f"{spot.name} has no one left to govern it, and is destroyed.")
            continue
        spot.governor = pick.id
        _say(world, n, "death", f"{pick.name} takes over the governing of {spot.name}.", actor=pick.id)


def _closest(world, region_id: str, candidates: list):
    """Nobles of the settlement's region first, then other characters there; then the same two classes in the
    neighbouring regions. Within each step, the highest level, then id."""
    def is_noble(p) -> bool:
        return world.content.classes.get(p.cls, {}).get("caste") == "noble"
    neighbours = set(world.regions[region_id].neighbors)
    steps = [
        lambda p: p.region == region_id and is_noble(p),
        lambda p: p.region == region_id,
        lambda p: p.region in neighbours and is_noble(p),
        lambda p: p.region in neighbours,
    ]
    for step in steps:
        pool = [p for p in candidates if step(p)]
        if pool:
            return max(pool, key=lambda p: (p.level, p.id))
    return None


def _royal(world, content, fallen, n: int) -> None:
    """If the fallen was a monarch, the closest living prince or princess takes the throne as king or queen to match the
    fallen. With no such heir, the strongest noble of the realm is raised to the throne."""
    from .progression import proclaimable, royal_heir_class
    from .roster import ROYAL_HEIRS
    if fallen.cls not in set(ROYAL_HEIRS.values()):
        return
    realm = fallen.faction
    heirs = [p for p in world.npcs.values() if p.faction == realm and p.cls in ROYAL_HEIRS]
    if heirs:
        heir = min(heirs, key=lambda p: (-p.level, p.id))
        _crown(world, content, heir, fallen.cls, n)  # a prince or a princess can take either throne
        return
    nobles = [p for p in world.npcs.values() if p.faction == realm and proclaimable(world, p) and not p.controlled_by]  # a player is never crowned unasked
    if nobles:
        pick = max(nobles, key=lambda p: (p.level, p.id))
        _crown(world, content, pick, fallen.cls, n)
        return
    name = world.factions[realm].name if realm in world.factions else "the realm"
    _say(world, n, "death", f"The throne of {name} stands empty.")


def ensure_heirs(world, content, n: int) -> None:
    """Every realm with a living king or queen keeps at least one prince or princess. If none is living, the monarch
    proclaims the strongest noble of the realm: a king names a prince, a queen names a princess."""
    from .progression import change_class, proclaimable, royal_heir_class
    from .roster import ROYAL_HEIRS
    for monarch in sorted((p for p in world.npcs.values() if royal_heir_class(p.cls) is not None), key=lambda p: p.id):
        heir_cls = royal_heir_class(monarch.cls)
        if any(p.faction == monarch.faction and p.cls in ROYAL_HEIRS for p in world.npcs.values()):
            continue
        nobles = [p for p in world.npcs.values() if p.faction == monarch.faction and proclaimable(world, p) and not p.controlled_by]
        if not nobles:
            continue
        pick = max(nobles, key=lambda p: (p.level, p.id))
        change_class(world, content, pick, heir_cls, n)
        _say(world, n, "death", f"{monarch.name} proclaims {pick.name} heir to the throne.", actor=pick.id)


def _crown(world, content, heir, monarch: str, n: int) -> None:
    from .progression import change_class
    change_class(world, content, heir, monarch, n)
    _say(world, n, "death", f"{heir.name} takes the throne as {monarch.replace('_', ' ')}.", actor=heir.id)


def _succeed(world, faction, fallen, n: int) -> None:
    heir = world.npcs.get(fallen.heir) if fallen.heir else None
    if heir is None or heir.faction != faction.id:
        members = world.members(faction.id)
        heir = max(members, key=lambda m: (m.power, m.id)) if members else None

    region = world.regions.get(fallen.region)
    if region is not None:  # a leader's death unsettles the region they held
        region.stability = max(0.0, region.stability - 10)

    if heir is None:
        _fall(world, faction, n)
        return
    faction.leader_id = heir.id
    heir.role = "leader"
    _say(world, n, "death", f"{heir.name} takes up the leadership of {faction.name}.", actor=heir.id)


def _fall(world, faction, n: int) -> None:
    faction.extinct = True
    _say(world, n, "death", f"{faction.name} has no one left to lead it, and falls.")
    for region in world.regions.values():
        if region.owner != faction.id:
            continue
        neighbours = [
            world.regions[nid].owner for nid in region.neighbors
            if world.regions[nid].owner != faction.id and not world.factions[world.regions[nid].owner].extinct
        ]
        if neighbours:
            heir = max(set(neighbours), key=lambda fid: (world.faction_power(fid), fid))
            region.owner = heir
            _say(world, n, "death", f"{region.name} passes to {world.factions[heir].name}.")
