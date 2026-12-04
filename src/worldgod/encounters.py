"""Meeting something on the road (docs/LOCATION_MODEL.md, 7.4).

When a player's trip steps into a zone that holds no settlement, they may meet wild creatures. A creature already roaming that zone
is always met (up to three, by id). Otherwise there is a chance by band (near, mid or far from a settlement, config
location.encounter.chance) of one passing creature, drawn from the wild.yaml kinds of that band. A passing creature is not an
NPC and leaves nothing behind. The fight is combat.fight, with the player's seat as their controller, so the beat waits on the
player's turns exactly as a dungeon room does.

Randomness: one stream per person and beat, random.Random(f"{seed}:road:{person id}:{beat}"), used for the roll, the choice of
kind and then the fight. It never touches the beat's shared stream.
"""
from __future__ import annotations

import random

from . import locations
from .model import Event
from .wild import band_for_steps, combatant_of_wild, steps_from_settlement, wild_in_zone

MAX_FOES = 3


def _cfg(content) -> dict:
    return (content.config.get("location") or {}).get("encounter") or {}


def _say(world, person, text: str) -> None:
    world.events.append(Event(cycle=world.cycle, kind="encounter", text=text, actor=person.id, action="move"))


def _foes(world, content, person, zone_id: str, beat: int, rng) -> list[tuple]:
    """Who is met in this zone: [(key, wild kind id, name, the roaming NPC or None)]. Nothing for a zone with a settlement."""
    if world.zones[zone_id].settlement:
        return []
    roaming = [c for c in sorted(wild_in_zone(world, zone_id), key=lambda c: c.id) if c.wild_kind in content.wild][:MAX_FOES]
    if roaming:
        return [(c.id, c.wild_kind, c.name, c) for c in roaming]
    band = band_for_steps(steps_from_settlement(world, zone_id))
    if rng.random() >= _cfg(content).get("chance", {}).get(band, 0.0):
        return []
    kinds = sorted(k for k, spec in content.wild.items() if spec.get("band") == band)
    if not kinds:
        return []
    kind = rng.choice(kinds)
    return [(f"road-{person.id}-{beat}", kind, content.wild[kind]["label"], None)]


def _nearest_gate(world, person):
    """The gate of the settlement nearest to where a person stands (ties by site id): where the beaten wake."""
    spots = [s for s in world.sites.values() if s.kind == "settlement"]
    here = world.zones[person.zone]
    site = min(spots, key=lambda s: (abs(world.zones[s.zone].x - here.x) + abs(world.zones[s.zone].y - here.y), s.id))
    from .travel import gate_of
    return site, gate_of(world, site)


def meet(world, content, person, zone_id: str, came_from: str, beat: int) -> None:
    """Roll for an encounter on a step of the road, and fight it. The person's hit points, mana and potions, the trip and, if they
    are beaten or flee, where they stand, are all settled here."""
    if not _cfg(content):
        return
    rng = random.Random(f"{world.seed}:road:{person.id}:{beat}")
    foes = _foes(world, content, person, zone_id, beat, rng)
    if not foes:
        return
    from .combat import combatant_of_person, fight, seated_controllers
    party = [combatant_of_person(world, person)]
    fighters = [combatant_of_wild(content, kind, key, name) for key, kind, name, _ in foes]
    live = {"log": [], "round": 0}
    names = ", ".join(f.name.lower() for f in fighters)
    _say(world, person, f"{person.name} meets {names} on the road.")
    result = fight(content, rng, party, fighters, can_flee=True, live=live,
                   controllers=seated_controllers(world, party, fighters, can_flee=True, live=live))
    person.hp = result.hp.get(person.id, person.hp)
    person.mp = result.mp.get(person.id, person.mp)
    used = result.potions_used.get(person.id, 0)
    if used:
        item = content.config["combat"]["potion_item"]
        person.inventory[item] = max(0, person.inventory.get(item, 0) - used)
    kills = [(key, npc) for key, _, _, npc in foes if key in result.fallen]
    for key, npc in kills:
        world.pending_xp.append((person.id, content.config["wild"]["xp"], None, 1.0))
        if npc is not None:
            del world.npcs[npc.id]  # a roaming creature that is beaten is gone, as wild.resolve_wild leaves it
    if result.winner == "party":
        _say(world, person, f"{person.name} drives off {names}.")
    elif result.winner == "fled":
        locations.set_zone(world, person, came_from)
        person.trip = None
        _say(world, person, f"{person.name} flees back the way they came.")
    elif result.winner == "foes":
        site, gate = _nearest_gate(world, person)
        person.hp = 1.0
        person.trip = None
        locations.put(world, person, site.id, gate)
        if _cfg(content).get("road_death", False):
            person.power = 0.0  # the one place a road can kill: switched off for now (Daryl)
        _say(world, person, f"{person.name} is beaten, and wakes at the gate of {site.name}, barely alive.")
    locations.invalidate(world)
