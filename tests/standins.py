"""Stand-ins for named people the two-faction world no longer has.

A test that needs a particular kind of person gets the first plain villager in the world and gives them the
class, faction and region it needs. The helper keeps the world's books straight: the person is re-keyed under
the stand-in's id, and their skills and class are set up the way the game sets them up.
"""
from worldgod.character import initialise


def stand_in(world, content, pid: str, cls: str, faction: str | None = "crown", region: str = "capital",
             level: int = 20, stat: float | None = None):
    """Turn a plain villager into the named stand-in: a class, a faction, a region, a level, and optional stats."""
    person = next(n for n in world.npcs.values() if n.cls == "villager" and n.faction is None and "retired" not in n.tags)
    del world.npcs[person.id]
    person.id, person.name, person.cls = pid, pid.capitalize(), cls
    person.faction, person.region = faction, region
    initialise(person, content.classes[cls], world, content, level)
    if stat is not None:
        for key in person.stats:
            person.stats[key] = stat
    world.npcs[pid] = person
    return person
