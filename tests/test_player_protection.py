"""For now no one robs a player's character, and a player pays no rent or tax (Daryl): both are switches that can be put back."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import agents, creation, locations, money, treasury
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def _hero(world, content, wealth=50.0):
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 5,
                                                  "gear": creation.starting_kit(content, "swordsman")}, "p1-character-x", "capital", player_id="p1")
    world.coin_minted += wealth - hero.wealth
    hero.wealth = wealth
    hero.inventory["supplies"] = 5.0
    return hero


def _thief(world):
    return next(n for n in sorted(world.npcs.values(), key=lambda n: n.id)
                if not n.controlled_by and n.region == "capital" and n.faction == "crown" and n.cls == "swordsman")


def test_a_thief_is_never_offered_a_player_to_rob(world, content):
    hero, thief = _hero(world, content), _thief(world)
    victim = next(n for n in world.npcs.values() if n.region == "capital" and not n.controlled_by and not n.protected and n.wealth > 0 and n.id != thief.id)
    targets = agents._candidate_targets(content.actions["steal"], thief, world)
    assert victim.id in targets and hero.id not in targets  # ordinary people are still fair game for the CPU


def test_a_robbery_of_a_player_is_refused_and_moves_nothing_even_if_forced(world, content):
    hero, thief = _hero(world, content), _thief(world)
    steal = content.actions["steal"]
    assert requirements_met(steal, thief, world, hero.id) == "they are beyond a thief's reach"
    before, stock, total = hero.wealth, hero.inventory["supplies"], money.total_coin(world)
    apply_effects(steal, thief, hero.id, world, random.Random(1))  # past the check, the effects still take nothing
    assert hero.wealth == before and hero.inventory["supplies"] == stock and money.total_coin(world) == pytest.approx(total)
    run_cycle(world, content, [Intent(actor_id=thief.id, kind="action", action_id="steal", target_id=hero.id, source="npc")])
    assert hero.wealth == before and hero.inventory["supplies"] == stock


def test_a_player_can_still_rob_an_npc(world, content):
    hero, thief = _hero(world, content), _thief(world)
    locations.put(world, hero, thief.home, thief.place) if thief.home else None
    thief.wealth = 10.0
    world.coin_minted += 0.0
    apply_effects(content.actions["steal"], hero, thief.id, world, random.Random(1))
    assert hero.wealth > 50.0 and thief.wealth < 10.0  # the shield protects the player, it does not stop the player


def _slow_tick(world, content):
    treasury.living_costs(world, content)


def test_a_player_pays_no_rent_or_tax_but_everyone_else_does(world, content):
    hero = _hero(world, content, wealth=80.0)
    other = _thief(world)
    other.wealth = 80.0
    world.coin_minted += 80.0 - 10.0
    _slow_tick(world, content)
    assert hero.wealth == pytest.approx(80.0)
    assert other.wealth < 80.0 - content.config["economy"]["rent"] + 1e-9  # rent and 5% tax


def test_the_switch_puts_rent_and_tax_back(content):
    on = copy.deepcopy(content)
    on.config["location"]["player_upkeep"] = {"rent": True, "tax": True}
    world = build_world(on, "demo")
    hero = _hero(world, on, wealth=80.0)
    _slow_tick(world, on)
    cfg = on.config["economy"]
    assert hero.wealth == pytest.approx(80.0 - cfg["rent"] - (80.0 - cfg["rent"]) * cfg["tax_rate"])
    rent_only = copy.deepcopy(content)
    rent_only.config["location"]["player_upkeep"] = {"rent": True, "tax": False}
    world = build_world(rent_only, "demo")
    hero = _hero(world, rent_only, wealth=80.0)
    _slow_tick(world, rent_only)
    assert hero.wealth == pytest.approx(80.0 - cfg["rent"])


def test_food_is_still_bought(world, content):
    from worldgod.treasury import buy_food
    hero = _hero(world, content, wealth=10.0)
    buy_food(world, content, content.config["map"]["food_per_person"], 1e9)
    assert hero.wealth == pytest.approx(10.0 - content.config["map"]["food_per_person"] * content.config["economy"]["food_price"])
