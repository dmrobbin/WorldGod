"""Rules the world must always satisfy. Violations are reported, never silently fixed."""
from __future__ import annotations


def check_invariants(world) -> list[str]:
    problems: list[str] = []

    # Playable world: every region must be a service (shop, quest giver...) or next to one,
    # even when occupied. Occupation changes who holds a region, never removes its services.
    # A world may switch this rule off (invariants.service_reach in config) if it has no services at all.
    if world.content.config.get("invariants", {}).get("service_reach", True):
        service_regions = {n.region for n in world.npcs.values() if "service" in n.tags}
        monsters = world.content.config["factions"]["roles"]["monsters"]
        for region in world.regions.values():
            if region.owner == monsters:  # the brood's land has no services by design: it is not a settled realm
                continue
            if not ({region.id, *region.neighbors} & service_regions):
                problems.append(f"{region.name} cannot reach a service")

    for npc in world.npcs.values():
        if npc.wealth < 0 or any(v < 0 for v in npc.inventory.values()):
            problems.append(f"{npc.name} has negative holdings")

    for faction in world.factions.values():
        if faction.treasury < 0:
            problems.append(f"{faction.name} has a negative treasury")

    # Divine power is conserved, like coin: what is in the world is what was minted, less what was burned.
    from .power import total_power
    if abs(total_power(world) - (world.power_minted - world.power_burned)) > 1e-6:
        problems.append("divine power does not add up: power in the world differs from what was minted")

    # Gear is carried by someone living, or lies on the ground: never held by the dead.
    for item in world.gear.values():
        if item.owner is not None and item.owner not in world.npcs:
            problems.append(f"gear {item.id} is carried by someone who is not living")

    problems.extend(position_problems(world))
    problems.extend(grave_problems(world))
    problems.extend(feature_problems(world))
    problems.extend(place_problems(world))
    problems.extend(trip_problems(world))
    problems.extend(sleep_problems(world))
    return problems


def position_problems(world) -> list[str]:
    """Where people stand (docs/LOCATION_MODEL.md, section 10), for the checks that hold before any place exists.

    Only a person who has a zone is checked, so a world with no location model (everyone's zone is empty, but wild
    creatures') passes. The rules about homes, workplaces and sleep come with the tasks that make those things.
      I1  a zone that is set exists.
      I2  the person's region is the region of their zone.
      I3  a site that is set exists and stands on the person's zone. With no site there is no place. With a site there is a
          place: one of that site's places, or a home id "<site>/home:<owner>" whose owner lives in that site.
    """
    problems: list[str] = []
    for npc in sorted(world.npcs.values(), key=lambda n: n.id):
        zone_id = getattr(npc, "zone", "")
        if not zone_id:
            continue
        zone = world.zones.get(zone_id)
        if zone is None:
            problems.append(f"{npc.name} stands in a zone that does not exist ({zone_id})")
            continue
        if zone.region != npc.region:
            problems.append(f"{npc.name} is in region {npc.region} but stands in {zone_id}, which is in {zone.region}")
        site_id, place_id = getattr(npc, "site", ""), getattr(npc, "place", "")
        if not site_id:
            if place_id:
                problems.append(f"{npc.name} has a place ({place_id}) but no site")
            continue
        site = world.sites.get(site_id)
        if site is None:
            problems.append(f"{npc.name} is in a site that does not exist ({site_id})")
        elif site.zone != zone_id:
            problems.append(f"{npc.name} is in {site_id}, which stands on {site.zone}, not on {zone_id}")
        if not place_id:
            problems.append(f"{npc.name} is in {site_id} but in no place")
        elif "/home:" in place_id:
            owner = world.npcs.get(place_id.rsplit("/home:", 1)[1])
            if owner is None or owner.home != site_id or place_id != f"{site_id}/home:{owner.id}":
                problems.append(f"{npc.name} is in a home ({place_id}) that is not a home of {site_id}")
        elif place_id not in world.places or world.places[place_id].site != site_id:
            problems.append(f"{npc.name} is in a place ({place_id}) that is not in {site_id}")
    return problems


def grave_problems(world) -> list[str]:
    """I12 (docs/LOCATION_MODEL.md, section 10): a dead player character is kept, and no person is both living and dead.
      - every dead person who was controlled has a record in world.graves;
      - every grave's person is in world.dead (or back in world.npcs, once restored);
      - no id is in both world.npcs and world.dead."""
    problems: list[str] = []
    for pid in sorted(set(world.npcs) & set(world.dead)):
        problems.append(f"{pid} is both living and dead")
    for pid, person in sorted(world.dead.items()):
        if getattr(person, "controlled_by", "") and pid not in world.graves:
            problems.append(f"{person.name} was a player's character and has no grave record")
    for pid in sorted(world.graves):
        if pid not in world.dead and pid not in world.npcs:
            problems.append(f"the grave of {pid} has no person: a dead player character must be kept")
    return problems


def feature_problems(world) -> list[str]:
    """I13 (docs/LOCATION_MODEL.md, section 10): the land features are consistent.
      - a feature's zones exist and have the terrain it was made from;
      - a river's course is a chain of zones, each next to the one before, inside the feature's area or its joins;
      - the anchor is a zone of the feature or its course;
      - names are unique, and none is the name of a region or a faction;
      - a site's feature exists, and stands within reach of the site."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    for fid in sorted(world.features):
        f = world.features[fid]
        for zid in f.zones:
            zone = world.zones.get(zid)
            if zone is None:
                problems.append(f"{f.title} ({fid}) covers a zone that does not exist ({zid})")
            elif zone.terrain != f.terrain:
                problems.append(f"{f.title} ({fid}) covers {zid}, which is {zone.terrain}, not {f.terrain}")
        chain = [world.zones.get(z) for z in f.course]
        if any(z is None for z in chain):
            problems.append(f"{f.title} ({fid}) has a course through a zone that does not exist")
        else:
            for a, b in zip(chain, chain[1:]):
                if abs(a.x - b.x) + abs(a.y - b.y) != 1:
                    problems.append(f"the course of {f.title} ({fid}) jumps from {a.id} to {b.id}")
                    break
        if f.anchor not in set(f.zones) | set(f.course):
            problems.append(f"{f.title} ({fid}) has its label on {f.anchor}, which is not part of it")
        key = f.name.lower()
        if key in seen:
            problems.append(f"{fid} and {seen[key]} are both called {f.name}")
        seen[key] = fid
    for rid in sorted(world.regions):
        if world.regions[rid].name.lower() in seen:
            problems.append(f"{seen[world.regions[rid].name.lower()]} has the name of the region {world.regions[rid].name}")
    for fid in sorted(world.factions):
        if world.factions[fid].name.lower() in seen:
            problems.append(f"{seen[world.factions[fid].name.lower()]} has the name of the faction {world.factions[fid].name}")
    places = getattr(world.content, "places", None) or {}
    reach = (places.get("features") or {}).get("reach", 0)
    for sid in sorted(world.sites):
        site = world.sites[sid]
        if not site.feature:
            continue
        f = world.features.get(site.feature)
        zone = world.zones.get(site.zone)
        if f is None or zone is None:
            problems.append(f"{sid} takes its name from {site.feature}, which does not exist")
        elif min((abs(zone.x - world.zones[z].x) + abs(zone.y - world.zones[z].y) for z in set(f.zones) | set(f.course)
                  if z in world.zones), default=reach + 1) > reach:
            problems.append(f"{sid} takes its name from {f.title}, which is out of reach")
    return problems


def place_problems(world) -> list[str]:
    """I5 to I7 and I9 (docs/LOCATION_MODEL.md, section 10), for a world whose sites and places are built. They stay quiet in a
    world with no sites. What waits for the positions pass (T6): that a person's home and workplace lie in their own region,
    and that the workplace still matches their class, because a change of class or region is put right on the next action tick.
      - a site has a gate and a square (a settlement) or its one place (a dungeon, a landmark), and stands on the zone it is
        marked on; every place of a site exists and points back at it; no place is a home;
      - a person's home is a settlement site, with a home kind; their workplace is a place that exists;
      - a guild's hall and a temple's place exist and are of the right kind."""
    if not world.sites:
        return []
    problems: list[str] = []
    homes = ((getattr(world.content, "places", None) or {}).get("homes") or {}).get("kinds") or {}
    for sid in sorted(world.sites):
        site = world.sites[sid]
        zone = world.zones.get(site.zone)
        if zone is None:
            problems.append(f"{sid} stands on a zone that does not exist ({site.zone})")
        elif site.kind == "settlement" and not zone.settlement:
            problems.append(f"{sid} stands on {site.zone}, which is not marked as a settlement")
        elif site.kind == "dungeon" and zone.dungeon != site.ref:
            problems.append(f"{sid} stands on {site.zone}, which is not marked with its dungeon")
        kinds = [world.places[p].kind for p in site.places if p in world.places]
        for need in (("gate", "square") if site.kind == "settlement" else ("mouth",) if site.kind == "dungeon" else ()):
            if need not in kinds:
                problems.append(f"{sid} has no {need}")
        if site.kind == "landmark" and not site.places:
            problems.append(f"{sid} has no place")
        for pid in site.places:
            place = world.places.get(pid)
            if place is None:
                problems.append(f"{sid} lists a place that does not exist ({pid})")
            elif place.site != sid:
                problems.append(f"{pid} is listed by {sid} but belongs to {place.site}")
    for pid in sorted(world.places):
        place = world.places[pid]
        if place.kind in ("home", "homes"):
            problems.append(f"{pid} is a home, and homes are never places")
        if place.site not in world.sites or pid not in world.sites[place.site].places:
            problems.append(f"{pid} is not listed by its site ({place.site})")
    for npc in sorted(world.npcs.values(), key=lambda n: n.id):
        if npc.home:
            site = world.sites.get(npc.home)
            if site is None or site.kind != "settlement":
                problems.append(f"{npc.name} lives in {npc.home}, which is not a settlement site")
            if homes and npc.home_kind not in homes:
                problems.append(f"{npc.name} has a home of kind {npc.home_kind!r}, which is not a kind of home")
        if npc.workplace and npc.workplace not in world.places:
            problems.append(f"{npc.name} works at {npc.workplace}, which is not a place")
    for g in sorted(world.guilds.values(), key=lambda g: g.id):
        if g.place and (g.place not in world.places or world.places[g.place].kind != "guild_hall"):
            problems.append(f"{g.name} has its hall at {g.place}, which is not a guild hall")
    for t in sorted(world.temples.values(), key=lambda t: t.id):
        if t.place and (t.place not in world.places or world.places[t.place].kind not in ("temple", "shrine")):
            problems.append(f"the temple {t.id} stands at {t.place}, which is not a temple place")
    return problems


def trip_problems(world) -> list[str]:
    """I4 (docs/LOCATION_MODEL.md, section 10): a person on a trip is where their next leg expects them to be.
      walk  the person is in the site of the place they walk to;   exit  they are in a site;
      road  they are in open country, next to the zone they step to;   enter  they are in open country on the site's zone."""
    problems: list[str] = []
    for npc in sorted(world.npcs.values(), key=lambda n: n.id):
        trip = npc.trip
        if trip is None:
            continue
        if not trip.legs:
            problems.append(f"{npc.name} is on a trip with nowhere left to go")
            continue
        kind, target = trip.legs[0][0], trip.legs[0][1]
        if kind == "walk":
            site = world.places[target].site if target in world.places else target.rsplit("/home:", 1)[0]
            if npc.site != site:
                problems.append(f"{npc.name} is to walk to {target} but is not in {site}")
        elif kind == "exit":
            if not npc.site:
                problems.append(f"{npc.name} is to leave a site but is in none")
        elif kind == "road":
            here, there = world.zones.get(npc.zone), world.zones.get(target)
            if npc.site or here is None or there is None or abs(here.x - there.x) + abs(here.y - there.y) != 1:
                problems.append(f"{npc.name} is to step to {target} but is not in open country next to it")
        elif kind == "enter":
            site = world.sites.get(target)
            if npc.site or site is None or npc.zone != site.zone:
                problems.append(f"{npc.name} is to enter {target} but is not outside it")
        else:
            problems.append(f"{npc.name} has a leg of an unknown kind ({kind})")
    return problems


def sleep_problems(world) -> list[str]:
    """I11 (docs/LOCATION_MODEL.md, section 10): a sleeper is at a lodging place or at their own home, and is on no trip."""
    problems: list[str] = []
    kinds = ((getattr(world.content, "places", None) or {}).get("kinds")) or {}
    for npc in sorted(world.npcs.values(), key=lambda n: n.id):
        if npc.asleep_until < 0:
            continue
        place = world.places.get(npc.place)
        own_home = bool(npc.home) and npc.place == f"{npc.home}/home:{npc.id}"
        if not own_home and not (place and kinds.get(place.kind, {}).get("lodging")):
            problems.append(f"{npc.name} is asleep somewhere that is not an inn or their own home")
        if npc.trip is not None:
            problems.append(f"{npc.name} is asleep and on a trip")
        if not npc.controlled_by:
            problems.append(f"{npc.name} is asleep, and only a player's character sleeps")
    return problems
