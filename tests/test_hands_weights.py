"""Hands and weights (docs/EQUIPMENT_G11.md, 3.1 and 3.2, T7): a two-handed piece fills the left hand, the equipment window says so, a computer keeps the rule,
and the armour weights charge dodge and speed by slot share (all zero today, so nothing moves)."""
import copy
from pathlib import Path

import pytest

from worldgod import combat, creation, equipment, gear, rules
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.model import NPC

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def base():
    return load_content(CONTENT_DIR)


def two_handed(base):
    """A copy of the content in which the staff is two-handed (it is, in the shipped content: the copy is kept so these tests do not hang on that)."""
    c = copy.deepcopy(base)
    c.config["gear"]["categories"]["staff"]["hands"] = 2
    return c


def setup(content, cls="conjurer"):
    world = build_world(content, "hands")
    person = NPC(id="h", name="h", faction=None, region="capital", archetype="villager", protected=False, cls=cls, order_affinity=50.0)
    initialise(person, content.classes[cls], world, content, start_level=5)
    world.npcs["h"] = person
    return world, person


def give(world, category, stowed=True):
    kind = world.content.config["gear"]["categories"][category]["kind"]
    item = gear.make_item(world, "capital", category, "gems" if kind in ("focus", "trinket") else "iron", "E", owner="h")
    item.stowed = stowed
    return item


def test_a_two_hander_blocks_the_left_hand_and_says_why(base):
    c = two_handed(base)
    world, person = setup(c)
    give(world, "staff", stowed=False)
    orb = give(world, "orb")
    reason = gear.hands_blocked(world, person, orb)
    assert reason.startswith("Your hands are full with the") and "staff" in reason.lower()
    assert rules.requirements_met(c.actions["equip_piece"], person, world, orb.id) == reason   # the action refuses with the same words


def test_putting_a_two_hander_on_puts_the_left_hand_piece_away(base):
    c = two_handed(base)
    world, person = setup(c)
    orb = give(world, "orb", stowed=False)
    staff = give(world, "staff")
    assert gear.worn(world, "h", "left_hand") is orb
    import random
    assert rules.requirements_met(c.actions["equip_piece"], person, world, staff.id) is None
    result = rules.apply_effects(c.actions["equip_piece"], person, staff.id, world, random.Random(1))
    assert gear.worn(world, "h", "right_hand") is staff and gear.worn(world, "h", "left_hand") is None and orb.stowed
    assert result.get("put_away_too")


def test_the_equipment_window_blocks_the_left_hand_and_names_what_a_two_hander_takes_off(base):
    c = two_handed(base)
    world, person = setup(c)
    give(world, "staff", stowed=False)
    orb = give(world, "orb")
    view = equipment.view(world, c, person)
    slot = next(s for s in view["slots"] if s["slot"] == "left_hand")
    option = next(o for o in slot["options"] if o["id"] == orb.id)
    assert option["blocked"].startswith("Your hands are full") and option["step"] is None
    # and the other way round: the staff, offered while an orb is worn, says it takes the orb off
    world2, person2 = setup(c)
    give(world2, "orb", stowed=False)
    staff = give(world2, "staff")
    view2 = equipment.view(world2, c, person2)
    right = next(s for s in view2["slots"] if s["slot"] == "right_hand")
    opt = next(o for o in right["options"] if o["id"] == staff.id)
    assert opt["blocked"] == "" and opt["also_takes_off"] and opt["hands"] == 2 and opt["step"] is not None
    assert opt["family"] == "staff"


def test_a_computer_does_not_take_a_left_hand_piece_beside_a_two_hander_or_the_reverse(base):
    c = two_handed(base)
    world, person = setup(c)
    give(world, "staff", stowed=False)
    orb = give(world, "orb")
    assert orb not in gear._takeable(world, person, "left_hand")
    world2, person2 = setup(c)
    give(world2, "orb", stowed=False)
    staff = give(world2, "staff")
    assert staff not in gear._takeable(world2, person2, "right_hand")


def test_the_starting_gear_of_a_character_keeps_the_hands_rule(base):
    c = two_handed(base)
    world, person = setup(c)
    with pytest.raises(ValueError, match="takes both hands"):
        creation._equip(world, c, person, [{"category": "staff", "grade": "E", "material": "gems"}, {"category": "orb", "grade": "E", "material": "gems"}])


def test_only_a_right_hand_piece_may_take_two_hands(base):
    c = copy.deepcopy(base)
    c.config["gear"]["categories"]["orb"]["hands"] = 2
    assert any("a two-handed piece goes in the right hand" in e for e in gear.vocabulary_problems(c))


def test_with_every_weight_penalty_zero_nothing_moves(base):
    zeroed = copy.deepcopy(base)
    for weight in zeroed.gear["weights"].values():
        weight["dodge"] = weight["speed"] = 0.0
    world, person = setup(zeroed, "swordsman")
    give(world, "heavy_armour", stowed=False)
    give(world, "helmet", stowed=False)
    assert gear.weight_penalty(world, person) == (0.0, 0.0)
    plain = combat.combatant_of_person(world, person)
    fresh = copy.deepcopy(zeroed)
    del fresh.gear
    world2, person2 = setup(fresh, "swordsman")
    give(world2, "heavy_armour", stowed=False)
    give(world2, "helmet", stowed=False)
    other = combat.combatant_of_person(world2, person2)
    assert (plain.speed, plain.dodge) == (other.speed, other.dodge)


def test_a_weight_charges_dodge_and_speed_by_slot_share(base):
    c = copy.deepcopy(base)
    c.gear["weights"]["heavy"].update(dodge=-0.10, speed=-2.0)
    world, person = setup(c, "swordsman")
    free = combat.combatant_of_person(world, person)
    give(world, "heavy_armour", stowed=False)          # torso: 0.4 of the weight
    one = combat.combatant_of_person(world, person)
    assert gear.weight_penalty(world, person) == pytest.approx((-0.04, -0.8))
    assert one.speed == pytest.approx(free.speed - 0.8) and one.dodge == pytest.approx(free.dodge - 0.04)
    give(world, "helmet", stowed=False)                # head: 0.15
    assert gear.weight_penalty(world, person) == pytest.approx((-0.055, -1.1))
    give(world, "light_armour")                          # a stowed piece pays nothing
    assert gear.weight_penalty(world, person) == pytest.approx((-0.055, -1.1))


def test_the_penalty_is_paid_whether_or_not_the_wearer_is_proficient(base):
    c = copy.deepcopy(base)
    c.gear["weights"]["heavy"].update(dodge=-0.10, speed=-2.0)
    c.classes["conjurer"]["forbidden"] = []
    c.classes["conjurer"]["proficient"] = ["staff"]
    world, person = setup(c)
    give(world, "heavy_armour", stowed=False)
    assert gear.proficiency(c, person, gear.worn(world, "h", "torso")) < 1
    assert gear.weight_penalty(world, person) == pytest.approx((-0.04, -0.8))
