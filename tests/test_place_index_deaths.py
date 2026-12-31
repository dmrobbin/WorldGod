"""T49: the place index (locations.place_index) is derived from where people stand and is rebuilt after anyone moves. A person who leaves world.npcs
(a death: succession._die, which fall.py also uses) must drop out of it too, or the next reader meets an id that is not in the world
(KeyError 'hatchling-...' in locations.note_met)."""
from pathlib import Path

from worldgod import locations, session, succession

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


def _world():
    session.AUTOSAVE = False
    session.start(CONTENT_DIR, "starter", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Tess", "classes": ["villager"]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    locations.settle(world, content)
    return world, content, hero


def _bystander(world, hero):
    """Someone else standing where the player stands."""
    other = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.id != hero.id and not n.controlled_by and n.region == hero.region and not n.away)
    locations.put(world, other, hero.site, hero.place)
    assert other.id in locations.people_at(world, hero.place)   # (builds the index, with the bystander in it)
    return other


def test_a_person_who_dies_leaves_the_place_index():
    world, content, hero = _world()
    other = _bystander(world, hero)
    succession._die(world, content, other, world.cycle)
    assert other.id not in world.npcs and other.id in world.dead
    locations.note_met(world)   # (used to raise KeyError: the index still named the dead)
    assert other.id not in locations.people_at(world, hero.place)
    assert other.id not in locations.people_on_site(world, hero.site)


def test_a_hatchling_that_starves_leaves_the_place_index():
    """The case that was met: a brood hatchling dies at a place a player stands in, and the next beat's note_met reads the place index."""
    from worldgod import brood
    world, content, hero = _world()
    hatchling = brood.new_hatchling(world, content.config["factions"]["roles"]["monsters"], hero.region, content)
    locations.put(world, hatchling, hero.site, hero.place)
    assert hatchling.id in locations.people_at(world, hero.place)
    succession._die(world, content, hatchling, world.cycle)
    locations.note_met(world)
    assert hatchling.id not in locations.people_at(world, hero.place)
