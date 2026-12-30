"""Enchantment: brood essence the client carries imbues a piece of gear with one permanent buff, named on the item. The
owner pays, the essence is used up, a failure loses the coin, and the buff is stronger for a higher grade of essence.
Essence can be bought at the market."""
import random
from pathlib import Path

import pytest

from worldgod.brood import essence_drop
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content
from worldgod.gear import can_enchant, enchant_effects, label, make_item
from worldgod.money import _balance, person_account
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}  # these tests are about the enchantment's own rules, with people placed by region; where a CPU must stand to do it is tests/test_cpu_scope_kinds.py
    return c


class Always(random.Random):
    def random(self):
        return 0.0  # every attempt takes


class Never(random.Random):
    def random(self):
        return 0.999999  # every attempt fails


def setup(content, seed="enchant", grade="A", weapon="martial_weapon", kind_material="iron"):
    """An enchanter in the capital, and a client who owns a piece of gear and carries two units of essence."""
    world = build_world(content, seed)
    enchanter = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    enchanter.region = "capital"
    enchanter.cls = "enchanter"  # the gate is the class, not a skill
    client = next(n for n in world.npcs.values() if n.faction is None and n.cls == "villager" and n.id != enchanter.id)
    client.region = "capital"
    client.wealth = 1_000_000.0
    client.inventory[f"brood_essence_{grade}"] = 2.0
    item = make_item(world, "capital", weapon, kind_material, "D", owner=client.id)
    return world, enchanter, client, item


def hand_over(content, world, client, enchanter):
    apply_effects(content.actions["commission_enchant"], client, enchanter.id, world, Always(0))


def test_only_an_enchanter_can_enchant_even_with_an_enchant_skill(content):
    world = build_world(content, "enchant-skill")
    smith = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    smith.skills.append("enchant_runesmith")
    assert not can_enchant(content, smith)  # a blacksmith with the skill is still not an enchanter
    smith.cls = "enchanter"
    assert can_enchant(content, smith)


def test_a_success_names_the_gear_and_uses_up_the_clients_essence(content):
    world, enchanter, client, item = setup(content)
    hand_over(content, world, client, enchanter)
    before = _balance(world, person_account(world, client))
    apply_effects(content.actions["enchant"], enchanter, item.id, world, Always(0))
    assert item.enchantment
    weapon_options = {oid for oid, o in content.config["gear"]["enchantment"]["options"].items() if "weapon" in o["kinds"]}
    assert item.enchantment in weapon_options  # a weapon gets one of the options for weapons
    assert label(item).startswith(content.config["gear"]["enchantment"]["options"][item.enchantment]["label"])
    assert item.enchant_tier == "A"
    assert client.inventory["brood_essence_A"] == pytest.approx(1.0)
    assert before - _balance(world, person_account(world, client)) > 0  # the owner paid
    assert item.custody is None


def test_gear_can_only_carry_one_enchantment(content):
    world, enchanter, client, item = setup(content)
    hand_over(content, world, client, enchanter)
    apply_effects(content.actions["enchant"], enchanter, item.id, world, Always(0))
    assert requirements_met(content.actions["commission_enchant"], client, world, enchanter.id) == \
        "they have no gear to be enchanted"
    item.custody = enchanter.id
    enchanter.wealth = 1000.0  # the enchant action needs a minimum purse (wealth_min)
    assert requirements_met(content.actions["enchant"], enchanter, world, item.id) == "it already carries an enchantment"


def test_a_failure_loses_the_coin_and_the_essence_but_not_the_gear(content):
    world, enchanter, client, item = setup(content)
    hand_over(content, world, client, enchanter)
    before = _balance(world, person_account(world, client))
    result = apply_effects(content.actions["enchant"], enchanter, item.id, world, Never(0))
    assert not item.enchantment
    assert "enchant_failed" in result
    assert before - _balance(world, person_account(world, client)) > 0
    assert item.custody is None


def test_enchanting_needs_essence_the_client_carries(content):
    world, enchanter, client, item = setup(content, grade="A")
    client.inventory["brood_essence_A"] = 0.0
    assert requirements_met(content.actions["commission_enchant"], client, world, enchanter.id) == \
        "they carry no brood essence to imbue it with"


def test_the_market_sells_essence_to_a_buyer_who_can_pay(content):
    world, enchanter, client, item = setup(content, grade="D")
    client.inventory["brood_essence_D"] = 0.0
    world.regions["capital"].stock["brood_essence_D"] = 1.0
    assert requirements_met(content.actions["buy_essence"], client, world, None) is None
    apply_effects(content.actions["buy_essence"], client, None, world, Always(0))
    assert client.inventory["brood_essence_D"] == pytest.approx(1.0)
    assert world.regions["capital"].stock["brood_essence_D"] == pytest.approx(0.0)


def test_a_market_without_essence_sells_none(content):
    world, enchanter, client, item = setup(content, grade="A")
    world.regions["capital"].stock["brood_essence_A"] = 0.0
    world.regions["capital"].stock["brood_essence_D"] = 0.0
    assert requirements_met(content.actions["buy_essence"], client, world, None) == "the market has no brood essence"


def test_a_higher_grade_of_essence_gives_a_stronger_buff(content):
    world, enchanter, client, item = setup(content, grade="A")
    item.enchantment = "hardened"
    item.enchant_tier = "A"
    strong = enchant_effects(world, item)["attack"]
    item.enchant_tier = "F"
    weak = enchant_effects(world, item)["attack"]
    assert strong > weak


def test_a_fallen_brood_creature_can_leave_graded_essence(content):
    world = build_world(content, "essence-drop")
    creature = next(n for n in world.npcs.values() if n.faction == "brood")
    content.config["brood"]["essence_chance"] = 1.0
    grade = essence_drop(world, content, creature, 1)
    assert grade in "FEDCBA" and len(grade) == 1
    content.config["brood"]["essence_chance"] = 0.0
    assert essence_drop(world, content, creature, 2) is None


def test_a_venomous_weapon_poisons_on_hit_in_combat(content):
    world, enchanter, client, item = setup(content)
    item.enchantment = "venomous"
    item.enchant_tier = "A"
    item.enchant_name = "Venomous"
    item.slot = "right_hand"
    combat = combatant_of_person(world, client)
    assert combat.poison_on_hit > 0


def test_gear_poison_is_rolled_once_by_the_venom_roll_not_also_as_a_generic_on_hit(content):
    """A blowgun's "20% chance to poison" is 20%: its poison_on_hit goes to the fighter's venom roll only, not also to the on_hit statuses (which would roll it again)."""
    world, enchanter, client, item = setup(content)
    for g in list(world.gear.values()):
        if g.owner == client.id and g.slot == "right_hand":
            g.stowed = True
    blowgun = make_item(world, client.region, "blowgun", "iron", "D", owner=client.id)
    blowgun.stowed = False
    combat = combatant_of_person(world, client)
    assert combat.poison_on_hit == pytest.approx(0.2)
    assert "poison" not in combat.on_hit
