"""Only stop for people who matter (Daryl, 2026-12-18): meeting an ordinary person (a guard or clerk on duty, a commoner) is written
down in the people met but does not stop a skip; meeting someone who matters does (session.who_matters)."""
from pathlib import Path

import pytest

from worldgod import locations, session

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"
PLAYER = "p1"


@pytest.fixture()
def gate():
    session.start(CONTENT_DIR, "met-matters", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.set_mode("world")
    session.advance(20)
    session.create_character(PLAYER, {"name": "Tess", "classes": ["swordsman"], "level": 3})
    session.set_mode("adventure")
    hero = world.npcs[session._state["characters"][PLAYER]]
    yield world, content, hero
    session._state["characters"].clear()
    session.set_mode("world")


def _stand_at_gate(world, person):
    place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "gate")
    locations.put_here(world, person, CAPITAL, place)
    return place


def _clear_the_gate(world, hero):
    """The hero alone at the gate, having met everyone who was there: the next face is the one the test brings."""
    place = _stand_at_gate(world, hero)
    locations.put(world, hero, CAPITAL, place)
    for other in list(world.npcs.values()):
        if other.id != hero.id and other.place == place:
            locations.put_here(world, other, CAPITAL, next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "square"))
    locations.invalidate(world)
    hero.shift = None
    hero.hp = -1.0
    return place


def _person_of(world, content, pred):
    return next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and "wild" not in n.tags and pred(n))


def test_an_ordinary_guard_met_at_the_gate_does_not_stop_a_skip_but_a_noble_does(gate):
    world, content, hero = gate
    guard = _person_of(world, content, lambda n: n.faction == "crown" and n.role != "leader" and (content.classes.get(n.cls) or {}).get("caste") != "noble"
                       and "adventurer" not in n.tags)
    noble = _person_of(world, content, lambda n: n.faction == "crown" and (content.classes.get(n.cls) or {}).get("caste") == "noble" and n.id != guard.id)
    assert session.who_matters(world, content, hero, guard) == ""
    assert session.who_matters(world, content, hero, noble).startswith("a noble")

    place = _clear_the_gate(world, hero)
    hero.met = [m for m in (hero.met or []) if m not in (guard.id, noble.id)]
    locations.put_here(world, guard, CAPITAL, place)
    done = session.skip(PLAYER, until={"beats": 30})
    assert guard.id in hero.met  # written down in the people met...
    assert done["stopped_because"] == "elapsed"  # ...and the clock ran on

    _clear_the_gate(world, hero)
    locations.put_here(world, noble, CAPITAL, place)
    done = session.skip(PLAYER, until={"beats": 30})
    assert noble.id in hero.met
    assert done["stopped_because"] == "met" and noble.name in done["detail"]


def test_who_matters_names_each_kind_and_nothing_else(gate):
    world, content, hero = gate
    people = sorted((n for n in world.npcs.values() if not n.controlled_by and "wild" not in n.tags), key=lambda n: n.id)
    commoner = next(n for n in people if n.faction is None and n.cls == "villager" and "adventurer" not in n.tags)
    assert session.who_matters(world, content, hero, commoner) == ""
    leader = next(n for n in people if n.role == "leader" and n.faction == "crown")
    assert session.who_matters(world, content, hero, leader) == "a ruler"
    brood = next(n for n in people if n.faction == "brood")
    assert session.who_matters(world, content, hero, brood) == "an enemy"
    hero.offers = [{"id": "class:prince", "kind": "class", "cls": "prince", "from": commoner.id, "beat": 1}]
    assert session.who_matters(world, content, hero, commoner) == "has an offer for them"
    hero.offers = []
    hero.rank = "F"
    fighter = next(n for n in people if n.faction is None and n.cls == "villager")
    fighter.tags = [*fighter.tags, "adventurer"]
    fighter.rank = "F"
    assert session.who_matters(world, content, hero, fighter) == "an adventurer of their rank or above"
    hero.rank = "C"
    assert session.who_matters(world, content, hero, fighter) == ""  # a rookie is not above a rank C
