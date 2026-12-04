"""The seat's turn view lists the actor's own abilities, in their order, with the mp cost, whether the actor can use each now,
and the keys each may take this turn (docs/PLAYABLE_PLAN.md, combat for controlled characters)."""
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


def test_the_turn_view_lists_the_actors_own_abilities_with_usable_and_targets(content):
    harm = next(k for k, s in content.abilities.items() if s["target"] == "one_enemy" and s["mp"] <= 3)
    ally = next(k for k, s in content.abilities.items() if s["target"] == "one_ally")
    world = build_world(content, "seat-abilities")
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = "player-1"
    seat = Seat()
    world.settings["seats"] = {"player-1": seat}
    hero = Combatant(key=person.id, name="Hero", side="party", hp=40, max_hp=40, attack=3, armour=0, speed=20,
                     abilities=[harm, ally], mp=content.abilities[harm]["mp"])
    ann = Combatant(key="ann", name="Ann", side="party", hp=30, max_hp=30, attack=1, armour=0, speed=1)
    bog = Combatant(key="bog", name="Bog", side="foes", hp=60, max_hp=60, attack=1, armour=0, speed=1)
    party, foes = [hero, ann], [bog]
    controllers = seated_controllers(world, party, foes, can_flee=False)

    result_box = {}

    def run_fight():
        result_box["result"] = fight(content, random.Random(8), party, foes, can_flee=False, controllers=controllers)

    worker = threading.Thread(target=run_fight)
    worker.start()
    first = None
    deadline = time.time() + 60
    while worker.is_alive() and time.time() < deadline:  # answer each of the hero's turns with a brace
        view = seat.view
        if view is not None:
            if first is None:
                first = dict(view)
            seat.act({"kind": "brace"})
        time.sleep(0.002)
    worker.join(timeout=60)
    assert first is not None, "the seat should have shown the hero's turn"
    abilities = first["abilities"]
    assert [a["id"] for a in abilities] == [harm, ally]  # the actor's own, in their order, and no one else's
    by_id = {a["id"]: a for a in abilities}
    assert by_id[harm]["usable"] is True  # the hero has the mana for it
    assert by_id[harm]["mp"] == content.abilities[harm]["mp"]
    assert by_id[harm]["targets"] == ["bog"]  # a harmful ability reaches the standing foes
    assert by_id[ally]["usable"] == (hero.mp >= content.abilities[ally]["mp"])  # usable tells the page why not
    assert set(by_id[ally]["targets"]) == {"ann", hero.key}  # a healing ability reaches the standing allies, the hero too
    assert result_box["result"] is not None


def test_area_abilities_are_flagged_so_the_page_skips_the_target_step(content):
    from worldgod.combat import ability_views
    area = next(k for k, s in content.abilities.items() if s["target"] == "all_enemies")
    single = next(k for k, s in content.abilities.items() if s["target"] == "one_enemy")
    actor = Combatant(key="hero", name="Hero", side="party", hp=40, max_hp=40, attack=1, armour=0, speed=1,
                      abilities=[area, single], mp=10_000)
    bog = Combatant(key="bog", name="Bog", side="foes", hp=10, max_hp=10, attack=1, armour=0, speed=1)
    views = {v["id"]: v for v in ability_views(content.abilities, actor, [actor], [bog])}
    assert views[area]["area"] is True
    assert "area" not in views[single]  # the key is left off the single-target ones
    assert views[area]["targets"] == ["bog"]
