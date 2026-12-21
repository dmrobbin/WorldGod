"""The realm's militia draft, driven by need (docs/MONSTERS_G12.md, section 11).

The action `recruit_commoner` takes a commoner villager into the realm's ranks as a pikeman. It used to score the same everywhere, for every member of the
Crown (so each new pikeman drafted too), and nothing but the treasury limited it: two days took the villagers, who farm, from 231 to 5. Now:

  - only an officer drafts: a faction's leader, or a person whose class is in config `militia.drafters` (the king and queen, the princes, the chancellor,
    magistrates, stewards, landed squires and young nobles). Pikemen and the other soldiers never do;
  - a region drafts only while its garrison is under its target: the garrison is the share of the region's people who are members of the realm that holds it
    and of the combat caste; the target is `base_share` plus the region's threat (below), at most `max_share`;
  - the threat is the sum of what the world holds: the brood's creatures in the region (`brood_here` each) and in the regions beside it (`brood_next`), wild
    creatures in its zones (`wild`), open dungeons in its zones (`dungeon`), and people who fell to violence there in the last `death_days` days
    (`violent_death` each). Each is a share of the people added to the target;
  - the appeal of the action is scaled by the gap: a region `full_gap` or more below its target drafts at full appeal, one at its target not at all (`appeal`);
  - `keep_commoners` stays as a backstop: the commoners left in a region never fall under that share of its people (0 is no limit).
"""
from __future__ import annotations


def cfg(world) -> dict:
    return world.settings.get("militia") or {}


def is_officer(world, actor) -> bool:
    """Whether this person may draft: a faction's leader, or a class `militia.drafters` names."""
    return getattr(actor, "role", "") == "leader" or actor.cls in (cfg(world).get("drafters") or [])


def _threat_counts(world) -> dict:
    """Per region: the brood's creatures, wild creatures, open dungeons and recent violent deaths. One pass over the people and the fallen."""
    classes_roles = world.settings["factions"]["roles"]
    monsters = classes_roles["monsters"]
    window = cfg(world).get("threat", {}).get("death_days", 7)
    from .schedule import day_beats
    since = world.cycle - window * day_beats(world.content)
    out = {rid: {"brood": 0, "wild": 0, "dungeons": 0, "deaths": 0} for rid in world.regions}
    for n in world.npcs.values():
        if n.region not in out or n.away:
            continue
        if "wild" in n.tags:
            out[n.region]["wild"] += 1
        elif n.faction == monsters:
            out[n.region]["brood"] += 1
    for d in world.dungeons.values():
        zone = world.zones.get(d.zone)
        if d.status == "open" and zone is not None and zone.region in out:
            out[zone.region]["dungeons"] += 1
    for pid, n in world.dead.items():
        if n.region in out and world.death_cycle.get(pid, -1) >= since and (n.cause_of_harm or "").startswith("struck down"):
            out[n.region]["deaths"] += 1
    return out


def threat(world, region_id: str) -> float:
    """The share of a region's people its threat adds to the garrison target."""
    weights = cfg(world).get("threat") or {}
    counts = world.memo(("militia_threat",), lambda: _threat_counts(world))
    here = counts.get(region_id, {})
    neighbours = world.regions[region_id].neighbors
    return (weights.get("brood_here", 0.0) * here.get("brood", 0)
            + weights.get("brood_next", 0.0) * sum(counts.get(r, {}).get("brood", 0) for r in neighbours)
            + weights.get("wild", 0.0) * here.get("wild", 0)
            + weights.get("dungeon", 0.0) * here.get("dungeons", 0)
            + weights.get("violent_death", 0.0) * here.get("deaths", 0))


def target_share(world, region_id: str) -> float:
    c = cfg(world)
    return min(c.get("max_share", 1.0), c.get("base_share", 0.0) + threat(world, region_id))


def garrison_share(world, region_id: str) -> float:
    """The share of a region's people who are soldiers of the realm that holds it."""
    from .rules import is_human
    region = world.regions[region_id]
    classes = world.content.classes
    people = [p for p in world.people_in(region_id) if is_human(world, p)]
    if not people:
        return 0.0
    soldiers = sum(1 for p in people if region.owner and p.faction == region.owner and classes.get(p.cls, {}).get("caste") == "combat")
    return soldiers / len(people)


def gap(world, region_id: str) -> float:
    """How far under its target a region's garrison is, as a share of its people (negative: over)."""
    return target_share(world, region_id) - garrison_share(world, region_id)


def draft_open(world, actor) -> bool:
    """Whether this person may take another commoner into the ranks now: an officer, in a region whose garrison is under target, whose commoners are
    not down to the floor `keep_commoners` leaves them."""
    c = cfg(world)
    if not c:
        return True
    if not is_officer(world, actor):
        return False
    region_id = actor.region
    if gap(world, region_id) <= 0:
        return False
    keep = c.get("keep_commoners", 0.0)
    if keep > 0:
        people = world.people_in(region_id)
        commoners = sum(1 for p in people if p.faction is None and p.cls == "villager")
        if commoners - 1 < keep * len(people):
            return False
    return True


def appeal(world, actor) -> float:
    """The factor on the action's appeal: 1 when the region's garrison is `full_gap` or more under target, less as the gap closes."""
    c = cfg(world)
    if not c:
        return 1.0
    full = max(1e-9, c.get("full_gap", 0.1))
    return max(0.0, min(1.0, gap(world, actor.region) / full))
