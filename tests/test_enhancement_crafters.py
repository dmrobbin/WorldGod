"""Enhancement by a crafter (docs/ENHANCEMENT_DESIGN.md): the gate is the crafter's class, the crafter's passives change
the odds and the cost, and a player picks the piece through a chooser the way a monster picks its mutation."""
import random
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.gear import can_enhance, commission_item, enchant_options_for, enhance_chance, enhance_cost, make_item
from worldgod.rules import apply_effects

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


class Always(random.Random):
    def random(self):
        return 0.0  # every attempt succeeds


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def smith_and_client(content, seed, smith_cls="blacksmith"):
    world = build_world(content, seed)
    smith = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    smith.cls = smith_cls
    smith.region = "capital"
    client = next(n for n in world.npcs.values() if n.faction is None and n.cls == "villager" and n.id != smith.id)
    client.region = "capital"
    client.wealth = 1_000_000.0
    return world, smith, client


def test_only_a_crafter_class_can_enhance(content):
    world, smith, _ = smith_and_client(content, "crafter-gate")
    smith.skills.append("enhance_blacksmith")  # the skill alone does not make a crafter
    smith.cls = "villager"
    assert not can_enhance(content, smith)
    smith.cls = "blacksmith"
    assert can_enhance(content, smith)
    smith.cls = "forgemaster"
    assert can_enhance(content, smith)
    smith.cls = "runesmith"  # runesmiths carve wards into steel, and keep their enhancing skills
    assert can_enhance(content, smith)


def test_anvil_sense_takes_five_per_cent_off_each_attempt(content):
    world, smith, _ = smith_and_client(content, "anvil-sense")  # passives are memoised per world, so set them before any read
    base = content.config["gear"]["enhancement"]["cost"][0]
    smith.skills = ["anvil_sense"]
    smith.active_skills = ["anvil_sense"]
    assert enhance_cost(content, 0, world, smith) == pytest.approx(base * 0.95)


def test_master_anvil_raises_the_odds_and_the_chance_is_capped_at_one(content):
    base = content.config["gear"]["enhancement"]["chance"][0]
    world, smith, _ = smith_and_client(content, "master-anvil", smith_cls="forgemaster")
    smith.skills = ["master_anvil"]
    smith.active_skills = ["master_anvil"]
    assert enhance_chance(content, 0, world, smith) == pytest.approx(base + 0.04)

    world, smith, _ = smith_and_client(content, "master-anvil-capped", smith_cls="forgemaster")
    smith.skills = ["master_anvil", "enhance_craft"]
    smith.active_skills = ["master_anvil", "enhance_craft"]
    assert enhance_chance(content, 0, world, smith) == pytest.approx(min(1.0, base + 0.04 + 0.06))
    assert enhance_chance(content, 0, world, smith) <= 1.0


def test_a_passive_that_is_switched_off_does_not_count(content):
    world, smith, _ = smith_and_client(content, "passive-off")
    base = content.config["gear"]["enhancement"]["chance"][0]
    smith.skills = ["enhance_craft"]
    smith.active_skills = []  # known but not switched on
    assert enhance_chance(content, 0, world, smith) == pytest.approx(base)


def test_a_player_picks_the_enchant_option_through_the_chooser(content):
    world = build_world(content, "option-chooser")
    enchanter = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    enchanter.cls = "enchanter"
    enchanter.region = "capital"
    client = next(n for n in world.npcs.values() if n.faction is None and n.cls == "villager" and n.id != enchanter.id)
    client.region = "capital"
    client.wealth = 1_000_000.0
    client.inventory["brood_essence_A"] = 2.0
    item = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    apply_effects(content.actions["commission_enchant"], client, enchanter.id, world, Always(0))
    options = enchant_options_for(content, item)
    pick = options[-1]  # not the one a computer would draw first
    world.choices = {"option": pick}  # the intent carries the choice (T10)
    apply_effects(content.actions["enchant"], enchanter, item.id, world, Always(0))
    world.choices = {}
    assert item.enchantment == pick


def test_a_player_picks_the_piece_through_the_chooser(content):
    world, smith, client = smith_and_client(content, "piece-chooser")
    best = make_item(world, "capital", "martial_weapon", "iron", "A", owner=client.id)
    plain = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    assert commission_item(world, client) is best  # a computer takes the highest value

    world.choices = {"piece": plain.id}  # the intent names the piece (T10)
    assert commission_item(world, client) is plain

    world.choices = {"piece": "no-such-piece"}  # not one of the client's pieces
    assert commission_item(world, client) is None
    world.choices = {}
