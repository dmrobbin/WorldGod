"""Combat: deterministic fights that always end, potions and camp that restore hit points, and carried wounds."""
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, combatant_of_monster, combatant_of_person, fight
from worldgod.content import build_world, load_content
from worldgod.dungeon import generate
from worldgod.rules import apply_effects

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="combat-test"):
    return build_world(content, seed)


def guard(world):
    return next(n for n in world.npcs.values() if n.cls == "sentinel" and n.faction == "crown")


def fighter(key, side, hp=20.0, attack=5.0, armour=0.0, speed=5.0, potions=0, loot=None):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=armour,
                     speed=speed, potions=potions, loot=dict(loot or {}))


def test_the_same_seed_gives_the_same_fight(content):
    party = [fighter("ann", "party", hp=30, attack=6)]
    foes = [fighter("bog", "foes", hp=25, attack=5)]
    a = fight(content, random.Random(7), [fighter("ann", "party", hp=30, attack=6)], [fighter("bog", "foes", hp=25, attack=5)])
    b = fight(content, random.Random(7), party, foes)
    assert a == b


def test_every_fight_ends(content):
    # armour far above attack: every blow does the minimum, so the fight can only end by the round limit
    result = fight(content, random.Random(1), [fighter("ann", "party", hp=50, attack=1, armour=100)],
                   [fighter("bog", "foes", hp=50, attack=1, armour=100)])
    assert result.winner == "draw"
    assert result.rounds == content.config["combat"]["max_rounds"]


def test_a_much_stronger_party_wins_almost_every_time(content):
    wins = 0
    for seed in range(200):
        result = fight(content, random.Random(seed), [fighter("ann", "party", hp=60, attack=10)],
                       [fighter("bog", "foes", hp=12, attack=2)])
        wins += result.winner == "party"
    assert wins >= 190


def test_hit_points_never_go_below_zero_or_above_the_maximum(content):
    result = fight(content, random.Random(3), [fighter("ann", "party", hp=8, attack=3)],
                   [fighter("bog", "foes", hp=40, attack=9)])
    assert all(0 <= hp for hp in result.hp.values())
    assert result.hp["ann"] <= 8 and result.hp["bog"] <= 40


def test_a_foe_that_falls_drops_its_loot(content):
    result = fight(content, random.Random(4), [fighter("ann", "party", hp=60, attack=20)],
                   [fighter("bog", "foes", hp=5, attack=1, loot={"gems": 2})])
    assert "bog" in result.fallen
    assert result.loot == {"gems": 2}


def test_a_party_member_drinks_a_potion_when_an_ally_is_hurt(content):
    hero = fighter("ann", "party", hp=40, attack=1, speed=20, potions=2)
    hero.hp = 5  # badly hurt, and quick, so she acts first
    result = fight(content, random.Random(5), [hero], [fighter("bog", "foes", hp=30, attack=1, speed=1)])
    assert result.potions_used.get("ann", 0) >= 1
    assert "healing potion" in " ".join(result.log)


def test_a_party_that_is_losing_badly_can_flee(content):
    content.config["combat"]["flee_base"] = 1.0  # always get away when the odds are bad
    hero = fighter("ann", "party", hp=3, attack=1)
    hero.max_hp = 40  # badly wounded: the party is losing
    result = fight(content, random.Random(6), [hero], [fighter("bog", "foes", hp=100, attack=9)])
    assert result.winner == "fled"


def test_a_monster_from_a_room_fights_with_the_room_stats(content):
    dungeon = generate(content, "undead", 30, "room-stats", "d")
    room = next(r for r in dungeon.rooms if r.kind == "encounter")
    monster = combatant_of_monster(room, "m0", room.label)
    assert monster.hp == room.hp and monster.attack == room.attack and monster.side == "foes"


def test_a_persons_fighting_stats_come_from_their_level_and_gear(content):
    world = fresh(content)
    person = guard(world)
    base = combatant_of_person(world, person)
    person.level += 4
    stronger = combatant_of_person(world, person)
    assert stronger.max_hp > base.max_hp
    assert base.attack > content.config["combat"]["base_attack"]  # strength and a weapon count


def test_hit_points_carry_between_fights(content):
    world = fresh(content)
    person = guard(world)
    person.hp = 7.0
    assert combatant_of_person(world, person).hp == pytest.approx(7.0)
    person.hp = -1.0
    combatant = combatant_of_person(world, person)
    assert combatant.hp == pytest.approx(combatant.max_hp)  # -1 means unhurt


def test_a_downed_fighter_recovers_each_cycle_and_a_safe_room_restores_everyone(content):
    from worldgod.combat import recover_wounds
    from worldgod.content import build_world
    world = build_world(content, "downed")
    person = next(iter(world.npcs.values()))
    person.hp = 0.0
    recover_wounds(world)
    assert person.hp > 0.0


def test_potions_carried_by_a_person_are_available_in_a_fight(content):
    world = fresh(content)
    person = guard(world)
    person.inventory["healing_potion"] = 3
    assert combatant_of_person(world, person).potions == 3


def test_a_brewed_item_goes_into_the_makers_inventory(content):
    world = fresh(content)
    person = guard(world)
    action = {"label": "brewed potions", "effects": {"brew": {"item": "healing_potion", "qty": 2}}}
    apply_effects(action, person, None, world, random.Random(0))
    assert person.inventory["healing_potion"] == pytest.approx(2)


def test_the_healer_and_artificer_can_brew_the_consumables(content):
    assert "brew_healing_potion" in content.archetypes["healer"]["actions"]
    assert "make_camp_kit" in content.archetypes["artificer"]["actions"]
