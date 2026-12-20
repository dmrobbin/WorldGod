"""What a seated player may answer in a fight or a dungeon room, and how session.combat_act checks it. Each answer is checked
against the choices the page was offered, and a turn takes one answer. The seat also reports the round the fight is in,
for the page's timeline."""
import random
import threading
import time
from pathlib import Path

import pytest

from worldgod import creation, session
from worldgod.combat import Combatant, fight, seated_controllers
from worldgod.content import build_world, load_content
from worldgod.seat import Seat

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def started():
    session.start(CONTENT_DIR, "seated-answers", "none")


def _seat():
    """A seat for player p1 in the running world, with nothing waiting on it yet."""
    seat = Seat()
    session.current()[0].settings.setdefault("seats", {})["p1"] = seat
    return seat


def _turn(seat, options=None, abilities=None):
    seat.waiting_for = "tess"
    seat.view = {"kind": "turn", "actor": "tess", "actor_name": "Tess", "round": 2,
                 "targets": [{"key": "orc", "name": "Orc"}], "order": [], "fighters": [],
                 "options": options or {"retreat": True, "potion": True, "potion_targets": ["tess", "ann"]},
                 "abilities": abilities or []}


def _room(seat):
    seat.waiting_for = "room-2"
    seat.view = {"kind": "room", "prompt": {"id": "room-2", "kind": "room", "room": 2, "room_kind": "encounter",
                                             "label": "Goblin den", "question": "fight or retreat",
                                             "options": ["fight", "retreat"]}}


def test_a_room_question_takes_only_one_of_its_answers(started):
    seat = _seat()
    _room(seat)
    assert session.combat_view("p1")["kind"] == "room"
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "blow", "target": "orc"})  # the room is asking a question, not a turn
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "room", "choice": "burn"})  # not an answer the room offers
    session.combat_act("p1", {"kind": "room", "choice": "retreat"})
    assert seat.actions.get_nowait() == {"kind": "room", "choice": "retreat"}


def test_retreat_and_potions_are_refused_unless_the_seat_offers_them(started):
    seat = _seat()
    _turn(seat, {"retreat": False, "potion": False, "potion_targets": ["tess"]})
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "retreat"})
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "potion", "target": "tess"})
    assert seat.actions.empty()
    _turn(seat, {"retreat": True, "potion": True, "potion_targets": ["tess", "ann"]})
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "potion", "target": "orc"})  # a foe is not given a potion
    session.combat_act("p1", {"kind": "potion", "target": "ann"})
    assert seat.actions.get_nowait() == {"kind": "potion", "target": "ann"}


def test_an_ability_the_turn_does_not_list_is_refused_and_a_turn_takes_one_answer(started):
    seat = _seat()
    _turn(seat)
    assert session.combat_view("p1")["kind"] == "turn"
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "ability", "ability": "anything", "target": "orc"})
    session.combat_act("p1", {"kind": "brace"})
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "brace"})  # answered already: a second click does not answer the next turn
    assert seat.actions.get_nowait() == {"kind": "brace"}
    assert seat.actions.empty()
    assert session.combat_view("p1") == {"waiting": False, "instance": None}   # "instance": the page header reads it while the party is inside a dungeon


def test_an_ability_is_taken_only_when_the_turn_lists_it_as_usable_and_in_reach(started):
    seat = _seat()
    _turn(seat, abilities=[
        {"id": "mend", "label": "Mend", "mp": 4, "usable": True, "targets": ["tess", "ann"]},
        {"id": "firebolt", "label": "Firebolt", "mp": 6, "usable": False, "targets": ["orc"]},
    ])
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "ability", "ability": "guard", "target": "tess"})  # not on the turn's list
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "ability", "ability": "firebolt", "target": "orc"})  # listed, not affordable
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "ability", "ability": "mend", "target": "orc"})  # a foe is not in its reach
    assert seat.actions.empty()
    session.combat_act("p1", {"kind": "ability", "ability": "mend", "target": "ann"})
    assert seat.actions.get_nowait() == {"kind": "ability", "ability": "mend", "target": "ann"}


def test_a_scroll_is_taken_only_when_the_turn_lists_it_and_the_target_is_in_reach(started):
    seat = _seat()
    _turn(seat)
    seat.view["scrolls"] = [{"id": "spark_dart", "label": "Spark Dart", "mp": 0, "usable": True, "targets": ["orc"], "qty": 1, "scroll": True}]
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "scroll", "scroll": "ember", "target": "orc"})  # not a scroll the turn lists
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "scroll", "scroll": "spark_dart", "target": "tess"})  # an ally is not in its reach
    assert seat.actions.empty()
    session.combat_act("p1", {"kind": "scroll", "scroll": "spark_dart", "target": "orc"})
    assert seat.actions.get_nowait() == {"kind": "scroll", "scroll": "spark_dart", "target": "orc"}


def _fighter(key, side, hp=20.0, attack=5.0, speed=5.0, potions=0):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed,
                     potions=potions)


def test_a_seated_turn_reports_the_round_the_fight_is_in():
    content = load_content(CONTENT_DIR)
    world = build_world(content, "round-report")
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = "player-1"
    seat = Seat()
    world.settings["seats"] = {"player-1": seat}
    hero = _fighter(person.id, "party", hp=40, attack=3, speed=20)
    foes = [_fighter("bog", "foes", hp=60, attack=1, speed=1)]
    live = {"log": [], "round": 0}
    controllers = seated_controllers(world, [hero], foes, can_flee=False, live=live)
    done = {}
    worker = threading.Thread(target=lambda: done.update(result=fight(
        content, random.Random(7), [hero], foes, can_flee=False, controllers=controllers, live=live)))
    worker.start()
    rounds, answered = [], None
    deadline = time.time() + 60
    while worker.is_alive() and time.time() < deadline:  # brace on each of the hero's turns, once per turn
        view = seat.view
        if view is not None and view is not answered:
            answered = view
            rounds.append(view["round"])
            seat.act({"kind": "brace"})
        time.sleep(0.002)
    worker.join(timeout=60)
    assert not worker.is_alive()
    assert rounds[0] == 1  # the hero is quicker than the foe, so the hero's first turn is in the first round
    assert len(rounds) > 1  # and the seat is asked again in a later round


def test_watching_a_fight_live_does_not_change_how_it_plays_out():
    """The live dict only reports the fight's round and order. The same fight, with and without it, must come out the
    same: the same winner, rounds, log and hit points."""
    content = load_content(CONTENT_DIR)

    def run(live):
        party = [_fighter("ann", "party", hp=40, attack=6, speed=20), _fighter("cal", "party", hp=30, attack=4, speed=3)]
        foes = [_fighter("bog", "foes", hp=60, attack=3, speed=10)]
        return fight(content, random.Random(11), party, foes, live=live)

    plain, watched = run(None), run({"log": [], "round": 0})
    assert (watched.winner, watched.rounds, watched.log, watched.hp) == (plain.winner, plain.rounds, plain.log, plain.hp)


def _first_class(content):
    return creation.options(content)["classes"][0]["id"]


def test_a_seated_fighter_uses_the_ability_the_page_chose(started):
    """The whole path for an ability: the seat's view lists it, the page's answer goes through combat_act, and the fight
    carries it out on the foe that was chosen."""
    content = load_content(CONTENT_DIR)
    session.create_character("p1", {"name": "Tess", "classes": [_first_class(content)]})
    world = session.current()[0]
    person_id = session._state["characters"]["p1"]
    seat = world.settings["seats"]["p1"]
    ability_id = next(aid for aid, spec in sorted(content.abilities.items())
                      if spec["target"] == "one_enemy" and spec["mp"] <= 30)
    hero = _fighter(person_id, "party", hp=40, attack=3, speed=20)
    hero.mp, hero.abilities = 50.0, [ability_id]
    foe = _fighter("bog", "foes", hp=60, attack=1, speed=1)
    controllers = seated_controllers(world, [hero], [foe], can_flee=False)
    done = {}
    worker = threading.Thread(target=lambda: done.update(result=fight(
        content, random.Random(9), [hero], [foe], can_flee=False, controllers=controllers)))
    worker.start()
    answered, first = None, True
    deadline = time.time() + 60
    while worker.is_alive() and time.time() < deadline:  # the page's part: the first turn is the ability, the rest brace
        current = seat.view
        if current is not None and current is not answered:
            answered = current
            if first:
                assert [a["id"] for a in current["abilities"]] == [ability_id]
                session.combat_act("p1", {"kind": "ability", "ability": ability_id, "target": "bog"})
                first = False
            else:
                session.combat_act("p1", {"kind": "brace"})
        time.sleep(0.002)
    worker.join(timeout=60)
    result = done["result"]
    assert result.abilities_used.get(person_id, 0) == 1  # the chosen ability was used once, on the first turn
    assert result.hp["bog"] < 60.0  # and it hurt the foe it was aimed at
