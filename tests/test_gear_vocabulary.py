"""The gear vocabulary (docs/EQUIPMENT_G11.md, 3.1, T5): families, weights and hands on the old categories, family ids in a class's proficiencies, and the
checks that keep gear.yaml, the categories and the classes in step. No number moves: the families only name what the categories already were."""
import copy
from pathlib import Path

import pytest

from worldgod import creation, gear
from worldgod.character import initialise
from worldgod.content import build_world, load_content, parse_content
from worldgod.model import NPC
from worldgod.studio import read_texts

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def test_every_category_has_a_family_that_is_for_its_kind(content):
    families = content.gear["families"]
    for cid, info in content.config["gear"]["categories"].items():
        assert gear.family_of(content, cid) in families, cid
        assert families[info["family"]]["kind"] == info["kind"], cid


def test_armour_has_a_weight_and_the_old_categories_land_where_the_proposal_puts_them(content):
    assert [gear.weight_of(content, c) for c in ("robe", "light_armour", "heavy_armour")] == ["clothing", "light", "heavy"]
    assert gear.weight_of(content, "martial_weapon") == ""
    assert gear.family_of(content, "martial_weapon") == "medium_martial" and gear.family_of(content, "light_weapon") == "light_martial"
    assert gear.hands_of(content, "staff") == 1 and gear.hands_of(content, "martial_weapon") == 1 and gear.hands_of(content, "ring") == 1


def test_a_family_in_a_class_list_covers_every_category_in_it(content):
    assert gear.covers(content, ["medium_martial"], "martial_weapon")
    assert gear.covers(content, ["martial_weapon"], "martial_weapon")
    assert not gear.covers(content, ["medium_martial"], "light_weapon")
    assert gear.covers(content, ["heavy"], "helmet") and gear.covers(content, ["heavy"], "heavy_armour")
    assert not gear.covers(content, ["light"], "heavy_armour")


def _person(content, world, cls):
    person = NPC(id="p", name="p", faction=None, region="capital", archetype="villager", protected=False, cls=cls, order_affinity=50.0)
    initialise(person, content.classes[cls], world, content, start_level=5)
    world.npcs["p"] = person
    return person


def test_proficiency_by_family_equals_proficiency_by_category(content):
    by_category = copy.deepcopy(content)
    by_family = copy.deepcopy(content)
    swap = {"martial_weapon": "medium_martial", "light_weapon": "light_martial", "heavy_armour": "heavy", "light_armour": "light", "robe": "clothing"}
    spec = by_family.classes["swordsman"]
    spec["proficient"] = [swap.get(c, c) for c in spec["proficient"]]
    spec["forbidden"] = [swap.get(c, c) for c in spec.get("forbidden", [])]
    assert spec["proficient"] != by_category.classes["swordsman"]["proficient"]
    values = {}
    for name, c in (("category", by_category), ("family", by_family)):
        world = build_world(c, "vocab")
        person = _person(c, world, "swordsman")
        seen = []
        for category in c.config["gear"]["categories"]:
            slot = c.config["gear"]["categories"][category]["slot"]
            kind = c.config["gear"]["categories"][category]["kind"]
            item = gear.make_item(world, "capital", category, "gems" if kind in ("focus", "trinket") else "iron", "E", owner="p")
            seen.append((category, gear.proficiency(c, person, item), gear.forbidden(c, person, category)))
        values[name] = seen
    # the heavy family also covers helmet, gauntlets and greaves (the old lists name those one by one), so compare only what the swap names exactly
    named = {"martial_weapon", "light_weapon", "heavy_armour", "light_armour", "robe", "staff", "orb", "shield"}
    assert [r for r in values["category"] if r[0] in named] == [r for r in values["family"] if r[0] in named]


def test_the_starting_kit_follows_families(content):
    c = copy.deepcopy(content)
    c.classes["conjurer"]["proficient"] = ["staff", "clothing"]
    c.classes["conjurer"]["forbidden"] = ["light"]
    kit = [e["category"] for e in creation.starting_kit(c, "conjurer")]
    assert kit == ["staff", "robe"]       # light armour is forbidden by its family: a robe


@pytest.mark.parametrize("edit, message", [
    (lambda t: t.replace("martial_weapon: {family: medium_martial", "martial_weapon: {family: nowhere", 1), "family 'nowhere' is not in gear.yaml families"),
    (lambda t: t.replace("martial_weapon: {family: medium_martial", "martial_weapon: {family: light", 1), "but its family light is for armor"),
    (lambda t: t.replace("family: staff, hands: 1", "family: staff, hands: 3", 1), "hands must be 1 or 2"),
])
def test_a_category_that_does_not_fit_its_family_is_a_content_error(edit, message):
    texts = read_texts(CONTENT_DIR)
    texts["config.yaml"] = edit(texts["config.yaml"])
    with pytest.raises(ValueError, match=message):
        parse_content(texts)


def test_a_class_naming_gear_that_does_not_exist_is_a_content_error():
    texts = read_texts(CONTENT_DIR)
    texts["classes.yaml"] = texts["classes.yaml"].replace("proficient: [", "proficient: [warhammer_of_doom, ", 1)
    with pytest.raises(ValueError, match="neither a gear category nor a family"):
        parse_content(texts)


def test_the_legacy_map_must_cover_the_categories_exactly():
    texts = read_texts(CONTENT_DIR)
    texts["gear.yaml"] = texts["gear.yaml"].replace("  pendant: pendant\n", "")
    with pytest.raises(ValueError, match="legacy must map exactly the categories"):
        parse_content(texts)


def test_content_without_gear_yaml_still_loads():
    texts = read_texts(CONTENT_DIR)
    del texts["gear.yaml"]
    parse_content(texts)
