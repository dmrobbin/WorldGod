"""Potions and retreat for controlled fighters (docs/PLAYABLE_PLAN.md, T14): a controlled fighter drinks a potion, or retreats,
only when their seat chooses it. The fight never drinks or flees for them on its own."""
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight, seated_controllers
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fighter(key, side, hp=20.0, attack=5.0, speed=5.0, potions=0):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed,
                     potions=potions)


class Scripted:
    """A seat that makes the same choice on each of its turns."""
    def __init__(self, choice):
        self.choice = choice
        self.asked = 0

    def choose(self, actor, combat, enemies):
        self.asked += 1
        return self.choice(actor, combat, enemies)


def seat_for(world, player_id, seat):
    world.settings["seats"] = {player_id: seat}


def controlled(content, seed):
    world = build_world(content, seed)
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = "player-1"
    return world, person


def test_a_controlled_fighter_does_not_drink_on_their_own(content):
    world, person = controlled(content, "no-auto-drink")
    seat = Scripted(lambda actor, combat, enemies: ("blow", enemies[0]))
    seat_for(world, "player-1", seat)
    hero = fighter(person.id, "party", hp=40, attack=3, speed=20, potions=2)
    ally = fighter("ann", "party", hp=4, attack=1, speed=1)  # badly hurt, and the hero could have healed her
    foes = [fighter("bog", "foes", hp=60, attack=1, speed=1)]
    result = fight(content, random.Random(1), [hero, ally], foes, controllers=seated_controllers(world, [hero, ally], foes))
    assert result.potions_used.get(person.id, 0) == 0
    assert seat.asked >= 1


def test_a_potion_the_seat_chooses_heals_the_named_ally(content):
    world, person = controlled(content, "chosen-potion")
    chosen = {"done": False}

    def first_turn_potion(actor, combat, enemies):
        if not chosen["done"]:
            chosen["done"] = True
            return ("potion", combat["ann"])
        return ("blow", enemies[0])

    seat_for(world, "player-1", Scripted(first_turn_potion))
    hero = fighter(person.id, "party", hp=40, attack=3, speed=20, potions=2)
    ally = fighter("ann", "party", hp=6, attack=1, speed=1)
    foes = [fighter("bog", "foes", hp=60, attack=1, speed=1)]
    result = fight(content, random.Random(2), [hero, ally], foes, controllers=seated_controllers(world, [hero, ally], foes))
    assert result.potions_used.get(person.id, 0) == 1
    assert "gives Ann a healing potion" in " ".join(result.log)


def test_a_retreat_the_seat_chooses_ends_the_fight_where_the_room_allows_it(content):
    world, person = controlled(content, "retreat-allowed")
    seat_for(world, "player-1", Scripted(lambda actor, combat, enemies: ("retreat",)))
    hero = fighter(person.id, "party", hp=40, attack=1, speed=20)
    foes = [fighter("bog", "foes", hp=60, attack=1, speed=1)]
    result = fight(content, random.Random(3), [hero], foes, can_flee=True,
                   controllers=seated_controllers(world, [hero], foes))
    assert result.winner == "fled"


def test_a_retreat_the_seat_chooses_does_not_end_a_fight_that_cannot_be_left(content):
    world, person = controlled(content, "retreat-sealed")
    turns = {"n": 0}

    def retreat_then_blow(actor, combat, enemies):
        turns["n"] += 1
        return ("retreat",) if turns["n"] == 1 else ("blow", enemies[0])

    seat_for(world, "player-1", Scripted(retreat_then_blow))  # the first retreat is refused, then the hero fights
    hero = fighter(person.id, "party", hp=40, attack=30, speed=20)
    foes = [fighter("bog", "foes", hp=5, attack=1, speed=1)]
    result = fight(content, random.Random(4), [hero], foes, can_flee=False,
                   controllers=seated_controllers(world, [hero], foes))
    assert result.winner != "fled"
    assert "bog" in result.fallen  # the fight went on until the foe fell
