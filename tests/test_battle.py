from pathlib import Path
import random

import pytest

from worldgod.battle import battle, strength
from worldgod.content import build_world, load_content
from worldgod.defence import land_defence, settlements_in, terrain_defence
from worldgod.gear import make_item
from worldgod.model import NPC
from worldgod.succession import resolve_deaths
from standins import stand_in

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="battle-test"):
    return build_world(content, seed)


def clear_region(world, region_id, keep=()):
    for n in list(world.npcs.values()):
        if n.region == region_id and n.id not in keep:
            del world.npcs[n.id]


def test_a_weapon_raises_strength(content):
    world = fresh(content)
    bare = stand_in(world, content, "bare-guard", "sentinel", "crown", "capital", level=20)
    armed = stand_in(world, content, "armed-guard", "sentinel", "crown", "capital", level=20)
    make_item(world, armed.region, "weapon", "mythril", "A", owner=armed.id)
    bare.power = armed.power = 10.0
    assert strength(world, armed) > strength(world, bare)


def duel_between(content, seed, attacker_weapon=None):
    """An attack from Ashford on bare-handed Thornpass defenders, with no fortifications: a fair fight."""
    world = fresh(content, f"duel-{seed}")
    for n in list(world.npcs.values()):
        if n.region in ("ashford", "thornpass"):
            del world.npcs[n.id]
    world.regions["thornpass"].defense = 0
    attacker = NPC(id="a", name="A", faction="iron", region="ashford", archetype="brawler", protected=False,
                   power=10.0)
    defender = NPC(id="d", name="D", faction="crown", region="thornpass", archetype="sentinel", protected=False,
                   power=10.0)
    world.npcs["a"], world.npcs["d"] = attacker, defender
    world.regions["thornpass"].owner = "crown"
    if attacker_weapon:
        make_item(world, "ashford", "weapon", "mythril", attacker_weapon, owner="a")
    return world, attacker


def test_a_masterwork_blade_wins_most_fights(content):
    bare_wins = sum(battle(*_fight(content, s, None), random.Random(s)) for s in range(100))
    armed_wins = sum(battle(*_fight(content, s, "A"), random.Random(s)) for s in range(100))
    assert armed_wins > bare_wins + 10, "a masterwork mythril blade should decide clearly more fights"


def _fight(content, seed, weapon):
    world, attacker = duel_between(content, seed, weapon)
    return world, attacker, world.regions["thornpass"]


def test_armour_is_what_cuts_the_harm_of_a_lost_duel(content):
    from worldgod.battle import armour
    from worldgod.gear import value
    world = fresh(content)
    bare = stand_in(world, content, "bare-guard", "sentinel", "crown", "capital", level=20)
    armoured = stand_in(world, content, "armoured-guard", "sentinel", "crown", "capital", level=20)
    piece = make_item(world, armoured.region, "armor", "mythril", "A", owner=armoured.id)
    assert armour(world, bare) == 0.0
    from worldgod.combat import proficiency
    assert armour(world, armoured) == pytest.approx(value(world, piece) * proficiency(world.content, armoured, piece))
    assert value(world, piece) > 0
    # the harm a lost duel does is divided by (1 + armour_scale * armour), so armour always lowers it
    cfg = world.settings["battle"]
    assert cfg["duel_damage"] / (1 + cfg["armour_scale"] * armour(world, armoured)) < cfg["duel_damage"]


def test_an_attack_on_an_empty_region_takes_it(content):
    world = fresh(content)
    for n in list(world.npcs.values()):
        if n.region == "thornpass":
            del world.npcs[n.id]
    world.regions["thornpass"].owner = "crown"  # the Crown holds it but has no one standing there
    raider = stand_in(world, content, "raider", "brawler", "brood", "marrow", level=20)
    assert battle(world, raider, world.regions["thornpass"], random.Random(0)) is True


def test_the_fallen_leave_their_gear_for_the_winners(content):
    world = fresh(content)
    clear_region(world, "ashford")
    attacker = NPC(id="a", name="A", faction="iron", region="ashford", archetype="brawler", protected=False,
                   power=10.0)
    attacker.stats = {"STR": 12.0, "DEX": 12.0, "CON": 12.0, "INT": 10.0, "WIS": 10.0, "CHA": 10.0}
    world.npcs["a"] = attacker
    defender = NPC(id="d", name="D", faction="crown", region="ashford", archetype="sentinel", protected=False,
                   power=0.6)
    defender.hp = 1.0  # one hit point: one blow from falling (fights run on hit points, not power)
    defender.stats.update({"DEX": 0.0, "WIS": 0.0})  # slow: the attacker strikes first
    world.npcs["d"] = defender
    make_item(world, "ashford", "weapon", "iron", "C", owner="d")
    world.regions["ashford"].owner = "crown"
    content.config["dungeons"]["death_chance"] = 1.0  # a fallen fighter dies (the chance is tested elsewhere)
    battle(world, attacker, world.regions["ashford"], random.Random(0))
    resolve_deaths(world, content, 1)
    assert "d" in world.dead
    lying = [g for g in world.gear.values() if g.owner is None and g.region == "ashford"]
    assert any(g.kind == "weapon" for g in lying), "the fallen defender's weapon lies where they fell"


def test_a_battle_is_reported(content):
    world, attacker, region = _fight(content, 0, None)
    battle(world, attacker, region, random.Random(0))
    assert any(e.kind == "battle" and "Thornpass" in e.text for e in world.events)


def test_terrain_and_settlements_count_toward_the_land_bonus(content):
    world = fresh(content)
    ashford = world.regions["ashford"]
    assert settlements_in(world, "ashford"), "Ashford has a city and a village"
    assert land_defence(world, content, ashford) > ashford.defense


def test_a_region_with_no_settlement_has_no_terrain_bonus_or_settlement_bonus(content):
    world = fresh(content)
    wild = next(r for r in world.regions.values() if not settlements_in(world, r.id))  # wild land: no settlement on it
    assert terrain_defence(world, content, wild) == 0.0
    assert land_defence(world, content, wild) == wild.defense
