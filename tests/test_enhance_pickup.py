"""The G3 slice: commission an enhancement at the smithy, come back, collect it (docs/LOCATION_MODEL.md, T13)."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import agents, creation, locations, succession
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from worldgod.invariants import check_invariants
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
GEAR = [{"category": "martial_weapon", "material": "iron", "grade": "E"}]


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def _client(world, content, smith, wealth=2000.0, pid="p1-character-x"):
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 5, "gear": GEAR}, pid, "ashford", player_id="p1")
    world.coin_minted += wealth - hero.wealth
    hero.wealth = wealth
    locations.put(world, hero, smith.home, smith.workplace)
    return hero


def _at(world, content, hour):
    world.cycle = hour * 10
    locations.settle(world, content)


def _commission(world, content, hero, smith):
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="action", action_id="commission_enhance", target_id=smith.id,
                                      source="player", player_id="p1")])
    return next(g for g in world.gear.values() if g.custody == smith.id)


def _finish(world, content, smith, item):
    smith.wealth = 500.0
    world.coin_minted += 500.0
    run_cycle(world, content, [Intent(actor_id=smith.id, kind="action", action_id="enhance", target_id=item.id, source="npc")])


def test_the_whole_errand_walk_in_commission_come_back_and_collect(world, content):
    smith = world.npcs["brannoc"]
    _at(world, content, 9)
    hero = _client(world, content, smith)
    assert smith.place == smith.workplace == hero.place
    menu = {(e["action"], e["target"]): e for e in agents.player_menu(world, content, hero)}
    assert menu[("commission_enhance", "brannoc")]["eligible"]
    item = _commission(world, content, hero, smith)
    assert item.owner == hero.id and not item.ready
    _finish(world, content, smith, item)
    assert item.ready and item.custody == smith.id and item.owner == hero.id  # the work is done, and it waits at the smithy
    assert agents._candidate_targets(content.actions["enhance"], smith, world) == []  # the smith does not work on it again

    square = locations.first_place(world, world.sites[smith.home], "square")
    locations.put(world, hero, smith.home, square)  # the player goes away
    assert "kept at the crafter's workplace" in requirements_met(content.actions["collect_gear"], hero, world, item.id)
    assert ("collect_gear", item.id) in {(e["action"], e["target"]) for e in agents.player_menu(world, content, hero)}
    world.cycle = 200  # evening: the smithy is shut
    locations.put(world, hero, smith.home, smith.workplace)
    assert requirements_met(content.actions["collect_gear"], hero, world, item.id) == "the place is shut"
    world.cycle = 99
    assert requirements_met(content.actions["collect_gear"], hero, world, item.id) is None
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="action", action_id="collect_gear", target_id=item.id, source="player", player_id="p1")])
    assert item.custody is None and not item.ready and item.owner == hero.id
    assert any("collected" in e.text for e in world.events)


def test_a_piece_that_is_not_yours_or_not_ready_cannot_be_collected(world, content):
    smith = world.npcs["brannoc"]
    _at(world, content, 9)
    hero = _client(world, content, smith)
    item = _commission(world, content, hero, smith)
    assert "nothing of yours waiting" in requirements_met(content.actions["collect_gear"], hero, world, item.id)  # not done yet
    other = _client(world, content, smith, pid="p2-character-x")
    _finish(world, content, smith, item)
    assert "nothing of yours waiting" in requirements_met(content.actions["collect_gear"], other, world, item.id)


def test_a_cpu_clients_piece_goes_straight_back_as_it_always_did(world, content):
    smith = world.npcs["brannoc"]
    client = next(n for n in world.npcs.values() if n.cls == "swordsman" and not n.controlled_by)
    from worldgod.gear import make_item
    piece = make_item(world, client.region, "martial_weapon", "iron", "E", owner=client.id)
    piece.custody = smith.id
    smith.wealth = client.wealth = 5000.0
    world.coin_minted += 9000.0
    apply_effects(content.actions["enhance"], smith, piece.id, world, random.Random(3))
    assert piece.custody is None and not piece.ready


def test_a_smith_who_dies_frees_the_waiting_pieces(world, content):
    smith = world.npcs["brannoc"]
    _at(world, content, 9)
    hero = _client(world, content, smith)
    item = _commission(world, content, hero, smith)
    _finish(world, content, smith, item)
    assert item.ready
    smith.power = 0.0
    smith.protected = False
    succession.resolve_deaths(world, content, world.cycle + 1)
    assert item.custody is None and not item.ready and check_invariants(world) == []


def test_an_enchantment_also_waits_for_its_player(world, content):
    from worldgod.gear import make_item
    smith = world.npcs["brannoc"]
    _at(world, content, 9)
    hero = _client(world, content, smith)
    piece = next(g for g in world.gear.values() if g.owner == hero.id)
    enchanter = next(n for n in world.npcs.values() if not n.controlled_by)
    enchanter.cls = "enchanter"
    piece.custody = enchanter.id
    hero.inventory["brood_essence_F"] = 1.0
    world.coin_minted += 5000.0
    hero.wealth = 5000.0
    enchanter.wealth = 500.0
    apply_effects(content.actions["enchant"], enchanter, piece.id, world, random.Random(1))
    assert piece.ready and piece.custody == enchanter.id
