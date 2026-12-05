"""The fight's whole turn order for the page's timeline (every turn, not only seated ones), and the choices each seated turn
allows, so the page can disable the rest."""
import random
import threading
import time
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight, seated_controllers
from worldgod.content import build_world, load_content
from worldgod.seat import Seat

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fighter(key, side, hp=20.0, attack=5.0, speed=5.0, potions=0):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed,
                     potions=potions)


def test_the_live_fight_carries_the_whole_turn_order_for_every_turn(content):
    live = {"log": []}
    party = [fighter("ann", "party", hp=40, attack=6, speed=20)]
    foes = [fighter("bog", "foes", hp=30, attack=2, speed=10)]
    result = fight(content, random.Random(5), party, foes, live=live)
    assert result.winner in ("party", "foes", "draw", "fled")
    assert {"acting", "order", "after_acting", "next_round"} <= set(live)
    assert [o["key"] for o in live["order"]] == ["ann", "bog"]  # speed order, both sides, while they stand
    assert live["next_round"] == [o["key"] for o in live["order"]]


def test_the_timeline_follows_who_acts_next_in_the_round(content):
    seen = []

    class Watcher(dict):
        pass

    live = Watcher(log=[])
    party = [fighter("ann", "party", hp=40, attack=6, speed=20), fighter("cal", "party", hp=40, attack=6, speed=3)]
    foes = [fighter("bog", "foes", hp=60, attack=1, speed=10)]
    original_setitem = Watcher.__setitem__

    def record_acting(self, key, value):
        original_setitem(self, key, value)
        if key == "acting":
            seen.append(value)

    Watcher.__setitem__ = record_acting
    try:
        fight(content, random.Random(6), party, foes, live=live)
    finally:
        Watcher.__setitem__ = original_setitem
    assert seen[:3] == ["ann", "bog", "cal"]  # speed order within the first round


def test_a_seated_turn_shows_whether_retreat_and_potion_are_allowed(content):
    world = build_world(content, "turn-options")
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = "player-1"
    seat = Seat()
    world.settings["seats"] = {"player-1": seat}
    hero = fighter(person.id, "party", hp=40, attack=3, speed=20, potions=2)
    ally = fighter("ann", "party", hp=4, attack=1, speed=1)
    ally.hp = 2.0  # hurt: a potion is for someone who is
    foes = [fighter("bog", "foes", hp=60, attack=1, speed=1)]
    controllers = seated_controllers(world, [hero, ally], foes, can_flee=False)

    result_box = {}

    def run_fight():
        result_box["result"] = fight(content, random.Random(7), [hero, ally], foes, can_flee=False,
                                     controllers=controllers)

    worker = threading.Thread(target=run_fight)
    worker.start()
    first_view = None
    deadline = time.time() + 60
    while worker.is_alive() and time.time() < deadline:  # answer each of the hero's turns as the page would
        view = seat.view
        if view is not None:
            if first_view is None:
                first_view = dict(view)
            seat.act({"kind": "brace"})
        time.sleep(0.002)
    worker.join(timeout=60)
    assert not worker.is_alive()
    assert first_view is not None, "the seat should have shown the hero's turn"
    assert first_view["options"]["retreat"] is False  # the room does not allow a retreat
    assert first_view["options"]["potion"] is True  # the hero has potions
    assert first_view["options"]["potion_targets"] == ["ann"]  # hurt allies only: the unhurt hero is not offered a potion
    assert result_box["result"] is not None


def test_a_fighter_who_drinks_their_own_potion_is_told_so(content):
    hero = fighter("tess", "party", hp=40, attack=1, speed=20, potions=1)
    hero.hp = 5.0  # hurt, and the only one in the party: the potion can only be for themselves
    foes = [fighter("bog", "foes", hp=200, attack=1, speed=1)]
    result = fight(content, random.Random(3), [hero], foes, can_flee=False)
    assert "Tess drinks a healing potion." in result.log
    assert not [line for line in result.log if "gives Tess a healing potion" in line]
