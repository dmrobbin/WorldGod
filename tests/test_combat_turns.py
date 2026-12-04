"""Combat turns for controlled characters (docs/PLAYABLE_PLAN.md, T13): a controlled fighter's turn waits on their seat,
a CPU fighter never does, and the same choices give the same fight."""
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight, seated_controllers
from worldgod.content import build_world, load_content
from worldgod.seat import Seat

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fighter(key, side, hp=20.0, attack=5.0, speed=5.0):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed)


class ScriptedSeat:
    """Stands in for a player's seat: always blows the first enemy, and remembers whose turns it was asked for."""
    def __init__(self):
        self.asked = []

    def choose(self, actor, combat, enemies):
        self.asked.append(actor.key)
        return ("blow", enemies[0])


def controlled_villager(content, seed, player_id="player-1"):
    world = build_world(content, seed)
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = player_id
    return world, person


def test_a_cpu_fight_has_no_seated_controllers(content):
    world = build_world(content, "cpu-fight")
    party = [fighter("ann", "party")]
    assert seated_controllers(world, party, [fighter("bog", "foes")]) == {}


def test_a_controlled_fighters_turns_wait_on_their_seat(content):
    world, person = controlled_villager(content, "seated")
    seat = ScriptedSeat()
    world.settings["seats"] = {"player-1": seat}
    party = [fighter(person.id, "party", hp=60, attack=6, speed=20)]
    foes = [fighter("bog", "foes", hp=60, attack=1, speed=1)]
    fight(content, random.Random(2), party, foes, controllers=seated_controllers(world, party, foes))
    assert seat.asked  # the seat was asked for the controlled fighter's turns
    assert set(seat.asked) == {person.id}  # and for no one else


def test_a_player_without_a_seat_leaves_the_turn_to_the_cpu(content):
    world, person = controlled_villager(content, "unseated")
    world.settings["seats"] = {}
    party = [fighter(person.id, "party")]
    assert seated_controllers(world, party, [fighter("bog", "foes")]) == {}


def test_the_same_choices_give_the_same_fight(content):
    results = []
    for _ in range(2):
        world, person = controlled_villager(content, "same-choices")
        world.settings["seats"] = {"player-1": ScriptedSeat()}
        party = [fighter(person.id, "party", hp=30, attack=5, speed=20)]
        foes = [fighter("bog", "foes", hp=30, attack=4, speed=1)]
        results.append(fight(content, random.Random(9), party, foes,
                             controllers=seated_controllers(world, party, foes)))
    assert results[0] == results[1]


def test_a_real_seat_takes_its_queued_choice_for_the_turn(content):
    world, person = controlled_villager(content, "real-seat")
    seat = Seat()
    seat.act({"kind": "blow", "target": "bog"})  # the choice the page would send for this turn
    world.settings["seats"] = {"player-1": seat}
    party = [fighter(person.id, "party", hp=60, attack=20, speed=20)]
    foes = [fighter("bog", "foes", hp=1, attack=1, speed=1)]
    result = fight(content, random.Random(3), party, foes, controllers=seated_controllers(world, party, foes))
    assert result.winner == "party"
    assert "bog" in result.fallen
