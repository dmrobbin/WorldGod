"""Enhancement by commission: a client hands gear to a smith, the smith works gold into it, and it goes back to the
client. The owner pays for every attempt, and a failure loses the coin. Each enhancement multiplies the item's value,
and the cost and the odds get harder with each step, from +0 to +9."""
import random
from pathlib import Path

import pytest

from worldgod.agents import _candidate_targets
from worldgod.content import build_world, load_content
from worldgod.gear import enhance_chance, enhance_cost, label, make_item, value
from worldgod.money import _balance, person_account
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}  # these tests are about the enhancement's own rules, with people placed by region; where a CPU must stand to do it is tests/test_cpu_scope_kinds.py
    return c


class Always(random.Random):
    def random(self):
        return 0.0  # every attempt succeeds


class Never(random.Random):
    def random(self):
        return 0.999999  # every attempt fails


def setup(content, seed="enhance"):
    """A smith in the capital, and a client in the same town with a piece of iron gear and plenty of coin."""
    world = build_world(content, seed)
    smith = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    smith.region = "capital"
    client = next(n for n in world.npcs.values() if n.faction is None and n.cls == "villager" and n.id != smith.id)
    client.region = "capital"
    client.wealth = 1_000_000.0
    item = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    return world, smith, client, item


def commission(content, world, client, smith):
    apply_effects(content.actions["commission_enhance"], client, smith.id, world, Always(0))


def test_each_enhancement_multiplies_the_value(content):
    world, smith, client, item = setup(content)
    base = value(world, item)
    step = content.config["gear"]["enhancement"]["step"]
    item.enhancement = 3
    assert value(world, item) == pytest.approx(base * (1 + step) ** 3)


def test_a_name_shows_the_enhancement(content):
    world, smith, client, item = setup(content)
    assert label(item) == "Iron martial weapon"
    item.enhancement = 2
    assert label(item) == "Iron martial weapon +2"


def test_a_client_can_commission_a_smith_to_enhance_their_gear(content):
    world, smith, client, item = setup(content)
    assert smith.id in _candidate_targets(content.actions["commission_enhance"], client, world)
    assert requirements_met(content.actions["commission_enhance"], client, world, smith.id) is None
    commission(content, world, client, smith)
    assert item.custody == smith.id
    assert item.owner == client.id  # the gear is still the client's; the smith only holds it


def test_the_smith_can_only_work_gear_they_are_holding(content):
    world, smith, client, item = setup(content)
    smith.wealth = 1000.0  # the enhance action needs a minimum purse (wealth_min)
    assert requirements_met(content.actions["enhance"], smith, world, item.id) == \
        "that gear is not in the smith's hands"
    commission(content, world, client, smith)
    assert requirements_met(content.actions["enhance"], smith, world, item.id) is None


def test_a_success_raises_the_enhancement_and_the_gear_goes_back(content):
    world, smith, client, item = setup(content)
    commission(content, world, client, smith)
    before = _balance(world, person_account(world, client))
    apply_effects(content.actions["enhance"], smith, item.id, world, Always(0))
    assert item.enhancement == 1
    assert item.custody is None
    assert before - _balance(world, person_account(world, client)) == pytest.approx(enhance_cost(content, 0))


def test_a_failure_keeps_the_item_gives_it_back_and_loses_the_owners_coin(content):
    world, smith, client, item = setup(content)
    commission(content, world, client, smith)
    before = _balance(world, person_account(world, client))
    result = apply_effects(content.actions["enhance"], smith, item.id, world, Never(0))
    assert item.enhancement == 0
    assert item.custody is None
    assert "enhance_failed" in result
    assert before - _balance(world, person_account(world, client)) == pytest.approx(enhance_cost(content, 0))


def test_a_piece_at_the_cap_cannot_be_commissioned(content):
    world, smith, client, item = setup(content)
    item.enhancement = content.config["gear"]["enhancement"]["max"]
    assert requirements_met(content.actions["commission_enhance"], client, world, smith.id) == \
        "they have no gear to be enhanced"


def test_a_client_without_the_coin_cannot_commission(content):
    world, smith, client, item = setup(content)
    client.wealth = 1.0
    assert requirements_met(content.actions["commission_enhance"], client, world, smith.id) == \
        "cannot afford the attempt"


def test_the_cost_and_the_difficulty_climb_with_each_step(content):
    costs = [enhance_cost(content, k) for k in range(9)]
    chances = [enhance_chance(content, k) for k in range(9)]
    assert costs == sorted(costs) and len(set(costs)) == len(costs)
    assert chances == sorted(chances, reverse=True)


def test_a_smith_who_dies_hands_the_gear_back(content):
    from worldgod.succession import resolve_deaths
    world, smith, client, item = setup(content)
    commission(content, world, client, smith)
    smith.power = 0.0
    resolve_deaths(world, content, 1)
    assert item.custody is None


def test_a_young_blacksmith_learns_to_enhance(content):
    from worldgod.skills import learn
    world = build_world(content, "enhance-learn")
    smith = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    smith.level = 4
    smith.stats["STR"] = 20.0
    smith.skills = []
    assert "enhance_blacksmith" in learn(world, smith, content)
