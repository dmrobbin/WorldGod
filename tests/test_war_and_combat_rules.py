"""The rules from the combat design: wars are brackets of hit-point duels with healing between rounds; a light weapon
scales with the higher of strength or dexterity; a shield counts as armour."""
import random
from pathlib import Path

import pytest

from worldgod import battle as B
from worldgod.combat import combatant_of_person, weapon_stat_value
from worldgod.content import build_world, load_content
from worldgod.gear import make_item
from worldgod.model import NPC
from worldgod.report import render_report

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="war-test"):
    return build_world(content, seed)


def strong(name, faction, region, hp=-1.0):
    p = NPC(id=name.lower(), name=name, faction=faction, region=region, archetype="brawler", protected=False,
            power=10.0, cls="brawler")
    p.stats = {"STR": 12.0, "DEX": 12.0, "CON": 12.0, "INT": 10.0, "WIS": 10.0, "CHA": 10.0}
    p.hp = hp
    return p


def clear(world, region_id):
    for n in list(world.npcs.values()):
        if n.region == region_id:
            n.region = "capital" if region_id != "capital" else "marrow"


# --- the bracket -----------------------------------------------------------------------------

def test_a_war_is_recorded_as_a_bracket_of_rounds(content):
    world = fresh(content)
    clear(world, "ashford")
    attacker = strong("Attacker", "brood", "ashford")
    defender = strong("Defender", "crown", "ashford")
    world.npcs[attacker.id] = attacker
    world.npcs[defender.id] = defender
    world.regions["ashford"].owner = "crown"
    B.battle(world, attacker, world.regions["ashford"], random.Random(1))
    record = world.battles[-1]
    assert record["rounds"] and record["rounds"][0]["attackers"] == ["Attacker"]
    assert record["winner"] in ("attackers", "defenders")


def test_hit_points_carry_over_between_rounds(content):
    world = fresh(content)
    clear(world, "ashford")
    attackers = [strong(f"A{i}", "brood", "ashford") for i in range(3)]
    defenders = [strong(f"D{i}", "crown", "ashford") for i in range(3)]
    for p in attackers + defenders:
        world.npcs[p.id] = p
    world.regions["ashford"].owner = "crown"
    B.battle(world, attackers[0], world.regions["ashford"], random.Random(4))
    hurt = [p for p in attackers + defenders if p.hp > 0 and p.hp != -1.0]
    assert hurt, "someone who fought should be carrying their wounds"


def test_a_war_with_no_defenders_is_won_at_once(content):
    world = fresh(content)
    clear(world, "ashford")
    attacker = strong("Lone", "brood", "ashford")
    world.npcs[attacker.id] = attacker
    world.regions["ashford"].owner = None
    assert B.battle(world, attacker, world.regions["ashford"], random.Random(0)) is True


def test_a_healer_mends_the_hurt_between_rounds(content):
    world = fresh(content)
    healer = strong("Healer", "crown", "capital")
    healer.cls = "shrine_keeper"  # a faith healer: battle healing is a combat-side job, not a labor one
    healer.skills = [next(s for s, v in content.skills.items() if v.get("class") == healer.cls
                          and v.get("ability") and content.abilities[v["ability"]]["kind"] == "heal")]
    healer.mp = 50.0
    ally = strong("Ally", "crown", "capital", hp=2.0)
    world.npcs[healer.id] = healer
    world.npcs[ally.id] = ally
    before = ally.hp
    done = B._heal_side(world, [healer, ally], content.config["battle"])
    assert ally.hp > before
    assert any("mends" in d for d in done)


def test_a_fighter_with_potions_drinks_one_between_rounds(content):
    world = fresh(content)
    person = strong("Hurt", "crown", "capital", hp=1.0)
    person.inventory[content.config["combat"]["potion_item"]] = 2
    B._heal_side(world, [person], content.config["battle"])
    assert person.inventory[content.config["combat"]["potion_item"]] == 1
    assert person.hp > 1.0


def test_a_war_shows_its_bracket_in_the_report(content):
    world = fresh(content)
    clear(world, "ashford")
    attacker = strong("Attacker", "brood", "ashford")
    defender = strong("Defender", "crown", "ashford")
    world.npcs[attacker.id] = attacker
    world.npcs[defender.id] = defender
    world.regions["ashford"].owner = "crown"
    B.battle(world, attacker, world.regions["ashford"], random.Random(2))
    html = render_report(world, content)
    assert 'id="battles"' in html and "Round 1" in html


# --- the rules of a fight --------------------------------------------------------------------

def test_a_versatile_light_weapon_uses_the_higher_of_strength_and_dexterity(content):
    world = fresh(content)
    thief = next(n for n in world.npcs.values() if n.cls == "villager")
    thief.stats = {"STR": 6.0, "DEX": 16.0, "CON": 10.0, "INT": 10.0, "WIS": 10.0, "CHA": 10.0}
    make_item(world, "capital", "light_weapon", "iron", "C", owner=thief.id)
    from worldgod.gear import equip
    value, kind = weapon_stat_value(world, thief)
    assert value == pytest.approx(16.0)  # dexterity, which is higher
    assert kind == content.config["gear"]["weapon_damage"]["light_weapon"]


def test_a_martial_weapon_uses_strength_only(content):
    world = fresh(content)
    fighter = next(n for n in world.npcs.values() if n.cls == "villager")
    fighter.stats = {"STR": 6.0, "DEX": 16.0, "CON": 10.0, "INT": 10.0, "WIS": 10.0, "CHA": 10.0}
    make_item(world, "capital", "martial_weapon", "iron", "C", owner=fighter.id)
    from worldgod.gear import equip
    value, _ = weapon_stat_value(world, fighter)
    assert value == pytest.approx(6.0)


def test_a_shield_counts_toward_armour(content):
    world = fresh(content)
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    bare = combatant_of_person(world, person).armour
    make_item(world, "capital", "shield", "iron", "C", owner=person.id)
    from worldgod.gear import equip
    equip(world, person)
    with_shield = combatant_of_person(world, person).armour
    assert with_shield > bare
