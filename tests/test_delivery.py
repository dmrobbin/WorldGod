"""Delivery and source (docs/EQUIPMENT_G11.md, 3.4): every blow is melee or ranged, and comes from a blow, a skill or a spell. Nothing reads them yet (rows and counters do, T3 and T4)."""
from pathlib import Path

import pytest

from worldgod import combat, creation, gear
from worldgod.content import build_world, load_content, parse_content
from worldgod.model import NPC
from worldgod.character import initialise

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def test_every_ability_has_a_delivery_and_a_source(content):
    for aid, spec in content.abilities.items():
        assert combat.ability_delivery(spec) in ("melee", "ranged"), aid
        assert combat.ability_source(spec) in ("skill", "spell"), aid
    assert all(combat.ability_source(content.abilities[s]) == "spell" for s in content.spells)
    assert all(combat.ability_delivery(content.abilities[s]) == "ranged" for s in content.spells)   # a spell reaches over the front row
    physical = [a for a in content.abilities.values() if a.get("kind") == "damage" and a.get("type") in combat.PHYSICAL and not a.get("spell") and not a.get("delivery")]   # G12 T6: a monster's spit says its own
    assert physical and all(combat.ability_delivery(a) == "melee" for a in physical)                 # until a skill says otherwise


def test_an_abilitys_own_delivery_wins():
    assert combat.ability_delivery({"kind": "damage", "type": "piercing", "delivery": "ranged"}) == "ranged"
    assert combat.ability_delivery({"kind": "damage", "type": "fire"}) == "ranged"
    assert combat.ability_delivery({"kind": "damage", "type": "fire", "delivery": "melee"}) == "melee"


def _fighter(content, cls, kit):
    world = build_world(content, "delivery")
    person = NPC(id="d", name="d", faction=None, region="capital", archetype="villager", protected=False, cls=cls, order_affinity=50.0)
    initialise(person, content.classes[cls], world, content, start_level=5)
    world.npcs["d"] = person
    for category in kit:
        gear.make_item(world, "capital", category, "iron" if content.config["gear"]["categories"][category]["kind"] in content.config["gear"]["materials"]["iron"] else "gems", "E", owner="d")
    return combat.combatant_of_person(world, person)


def test_a_basic_blow_follows_the_weapon_in_hand(content):
    assert _fighter(content, "swordsman", ["martial_weapon"]).blow_delivery == "melee"
    assert _fighter(content, "duelist", ["light_weapon"]).blow_delivery == "melee"
    assert _fighter(content, "conjurer", ["staff"]).blow_delivery == "ranged"
    assert _fighter(content, "swordsman", []).blow_delivery == "melee"          # a bare hand
    assert _fighter(content, "conjurer", ["orb"]).blow_delivery == "melee"      # an orb is the left hand: the right is empty
    from worldgod.combat import combatant_of_monster
    from worldgod.model import Room
    assert combatant_of_monster(Room(kind="encounter", hp=10, attack=2, armour=0, speed=3), "m", "m").blow_delivery == "melee"


def test_a_focus_is_ranged_even_in_content_that_names_no_delivery():
    assert combat.category_delivery({"kind": "focus"}) == "ranged"
    assert combat.category_delivery({"kind": "weapon"}) == "melee"
    assert combat.category_delivery({"kind": "focus", "delivery": "melee"}) == "melee"


def test_a_delivery_that_is_neither_is_a_content_error():
    import yaml
    from worldgod.studio import read_texts
    texts = read_texts(CONTENT_DIR)
    texts["config.yaml"] = texts["config.yaml"].replace("scale: 1.0, delivery: ranged}", "scale: 1.0, delivery: thrown}", 1)
    with pytest.raises(ValueError, match="delivery must be melee or ranged"):
        parse_content(texts)
