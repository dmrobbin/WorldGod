"""Town choice hooks (docs/PLAYABLE_PLAN.md, T10): a player's piece, enchantment option and essence grade travel with the
intent that uses them. The engine never asks mid-cycle; a choice it cannot use is refused with a logged reason."""
import random
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from worldgod.gear import enchant_options_for, make_item
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


class Always(random.Random):
    def random(self):
        return 0.0  # every attempt succeeds


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}  # these tests are about the commission's own rules, with people placed by region; where a CPU must stand is tests/test_cpu_scope_kinds.py
    return c


def parties(content, seed):
    world = build_world(content, seed)
    smith = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    smith.region = "capital"
    client = next(n for n in world.npcs.values() if n.faction is None and n.cls == "villager" and n.id != smith.id)
    client.region = "capital"
    client.wealth = 1_000_000.0
    return world, smith, client


def test_the_piece_a_player_names_is_the_one_commissioned(content):
    world, smith, client = parties(content, "piece-intent")
    best = make_item(world, "capital", "martial_weapon", "iron", "A", owner=client.id)
    plain = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    intent = Intent(actor_id=client.id, kind="action", action_id="commission_enhance", target_id=smith.id,
                    source="player", player_id="player-1", timestamp=0.3, payload={"choices": {"piece": plain.id}})
    run_cycle(world, content, [intent])
    assert plain.custody == smith.id  # the client's choice, not the most valuable piece
    assert best.custody is None
    assert world.choices == {}  # the choices belong to that one intent


def test_a_piece_that_is_not_the_clients_is_refused_and_logged(content):
    world, smith, client = parties(content, "piece-refused")
    piece = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    intent = Intent(actor_id=client.id, kind="action", action_id="commission_enhance", target_id=smith.id,
                    source="player", player_id="player-1", timestamp=0.3, payload={"choices": {"piece": "no-such-piece"}})
    run_cycle(world, content, [intent])
    assert piece.custody is None
    assert any(e.kind == "failed" and e.actor == client.id for e in world.events)


def test_an_enchantment_that_does_not_suit_the_piece_is_refused(content):
    world, enchanter, client = parties(content, "option-refused")
    enchanter.cls = "enchanter"
    enchanter.wealth = 1_000_000.0  # the enchant action needs a minimum purse before its own checks
    client.inventory["brood_essence_A"] = 2.0
    item = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    item.custody = enchanter.id
    valid = enchant_options_for(content, item)
    unsuited = next(o for o in content.config["gear"]["enchantment"]["options"] if o not in valid)
    world.choices = {"option": unsuited}
    assert requirements_met(content.actions["enchant"], enchanter, world, item.id) == \
        "that enchantment does not suit this piece"
    world.choices = {"option": valid[0]}
    assert requirements_met(content.actions["enchant"], enchanter, world, item.id) is None
    world.choices = {}


def test_a_player_chooses_the_essence_grade_they_carry(content):
    world, enchanter, client = parties(content, "essence")
    enchanter.cls = "enchanter"
    enchanter.wealth = 1_000_000.0  # the enchant action needs a minimum purse before its own checks
    client.inventory["brood_essence_A"] = 1.0
    client.inventory["brood_essence_B"] = 1.0
    item = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    item.custody = enchanter.id
    world.choices = {"essence": "B"}
    apply_effects(content.actions["enchant"], enchanter, item.id, world, Always(0))
    world.choices = {}
    assert client.inventory["brood_essence_B"] == pytest.approx(0.0)  # the grade chosen is the one spent
    assert client.inventory["brood_essence_A"] == pytest.approx(1.0)


def test_an_essence_grade_the_player_does_not_carry_is_refused(content):
    world, enchanter, client = parties(content, "essence-refused")
    enchanter.cls = "enchanter"
    enchanter.wealth = 1_000_000.0  # the enchant action needs a minimum purse before its own checks
    client.inventory["brood_essence_A"] = 1.0
    item = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    item.custody = enchanter.id
    world.choices = {"essence": "C"}
    assert requirements_met(content.actions["enchant"], enchanter, world, item.id) == \
        "they do not carry that grade of essence"
    world.choices = {}
