"""Royal succession (goal doc section 4): when the king dies, the highest-level living prince takes the throne."""
import copy
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.succession import resolve_deaths

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def world_and_content():
    content = load_content(CONTENT_DIR)
    for cid in ("prince", "princess", "king", "queen"):
        content.classes[cid] = copy.deepcopy(content.classes["halberdier"])
        content.classes[cid].update({"caste": "noble", "family": "succession", "families": ["succession"],
                                     "prerequisites": {}, "special": True})
    world = build_world(content, "royal")
    faction = next(iter(world.factions))
    return world, content, faction


def make(world, faction, pid, cls, level, power=10.0):
    from worldgod.model import NPC
    npc = NPC(id=pid, name=pid.title(), faction=faction, region=next(iter(world.regions)), archetype="noble",
              protected=False, power=power, cls=cls)
    npc.level = level
    npc.stats = {"STR": 10.0, "DEX": 10.0, "CON": 10.0, "INT": 10.0, "WIS": 10.0, "CHA": 10.0}
    world.npcs[pid] = npc
    return npc


def test_the_highest_level_prince_takes_the_throne_when_the_king_dies(world_and_content):
    world, content, faction = world_and_content
    king = make(world, faction, "old_king", "king", 20, power=0.0)
    make(world, faction, "young_prince", "prince", 5)
    make(world, faction, "older_prince", "prince", 9)
    resolve_deaths(world, content, 1)
    assert world.npcs["older_prince"].cls == "king"
    assert world.npcs["young_prince"].cls == "prince"
    assert any("takes the throne" in e.text for e in world.events)


def test_a_princess_takes_the_throne_as_king_when_the_king_dies(world_and_content):
    world, content, faction = world_and_content
    make(world, faction, "old_king", "king", 20, power=0.0)
    make(world, faction, "a_princess", "princess", 6)
    resolve_deaths(world, content, 1)
    assert world.npcs["a_princess"].cls == "king"  # the throne passes to the closest heir, whichever they are


def test_a_prince_takes_the_throne_as_queen_when_the_queen_dies(world_and_content):
    world, content, faction = world_and_content
    make(world, faction, "old_queen", "queen", 20, power=0.0)
    make(world, faction, "a_prince", "prince", 6)
    resolve_deaths(world, content, 1)
    assert world.npcs["a_prince"].cls == "queen"


def test_with_no_heir_and_no_succession_member_the_throne_is_empty(world_and_content):
    world, content, faction = world_and_content
    for p in world.npcs.values():  # the seeded realm has its own Succession members; this case needs none
        if p.faction == faction:
            p.cls = "villager"
    make(world, faction, "old_king", "king", 20, power=0.0)
    resolve_deaths(world, content, 1)
    assert any("stands empty" in e.text for e in world.events)


def test_a_royal_class_cannot_be_trained_into(world_and_content):
    from worldgod.progression import prerequisites_met
    world, content, faction = world_and_content
    person = make(world, faction, "hopeful", "villager", 20)
    assert prerequisites_met(world, person, "prince") is not None  # granted by proclamation, never taught


def test_a_king_with_no_heir_proclaims_the_strongest_noble_prince(world_and_content):
    from worldgod.succession import ensure_heirs
    world, content, faction = world_and_content
    for p in world.npcs.values():  # only the king and one noble of the realm
        if p.faction == faction:
            p.cls = "villager"
    make(world, faction, "lone_king", "king", 20)
    make(world, faction, "weak_noble", "noble", 3)
    make(world, faction, "strong_noble", "noble", 9)
    for pid in ("weak_noble", "strong_noble"):
        world.npcs[pid].cls = "young_noble"  # a noble of the realm, by class
    ensure_heirs(world, content, 1)
    assert world.npcs["strong_noble"].cls == "prince"
    assert world.npcs["weak_noble"].cls == "young_noble"


def test_a_realm_with_a_prince_keeps_its_heir_and_proclaims_no_one_more(world_and_content):
    from worldgod.succession import ensure_heirs
    world, content, faction = world_and_content
    make(world, faction, "a_king", "king", 20)
    make(world, faction, "a_prince", "prince", 5)
    make(world, faction, "a_noble", "noble", 9)
    world.npcs["a_noble"].cls = "young_noble"
    ensure_heirs(world, content, 1)
    assert world.npcs["a_noble"].cls == "young_noble"


def test_proclaiming_a_noble_makes_them_a_prince_at_once(world_and_content):
    import random
    from worldgod.rules import apply_effects
    world, content, faction = world_and_content
    king = make(world, faction, "proud_king", "king", 20)
    noble = make(world, faction, "chosen", "noble", 4)
    noble.cls = "young_noble"
    apply_effects({"label": "proclaim", "effects": {"proclaim_heir": True}}, king, noble.id, world, random.Random(0))
    assert noble.cls == "prince"
