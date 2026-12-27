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
    assert gear.hands_of(content, "staff") == 2 and gear.hands_of(content, "martial_weapon") == 1 and gear.hands_of(content, "ring") == 1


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


def test_a_class_is_trained_by_family_type_and_weight(content):
    fighter = content.classes["fighter"]
    assert fighter["weapons"] == ["medium_martial", "light_martial", "heavy_martial"] and fighter["armour"] == "heavy"
    for trained in ("martial_weapon", "longsword", "light_weapon", "dagger", "greatsword", "heavy_armour", "light_armour", "robe", "helmet", "head_medium", "ring"):
        assert gear.trained(content, fighter, trained), trained
    for untrained in ("halberd", "shortbow", "staff", "wand", "orb", "shield", "light_shield"):
        assert not gear.trained(content, fighter, untrained), untrained
    arcanist = content.classes["arcanist"]   # a caster: foci, and clothing only
    assert gear.trained(content, arcanist, "wand") and gear.trained(content, arcanist, "robe") and not gear.trained(content, arcanist, "light_armour")
    sentinel = content.classes["sentinel"]
    assert gear.trained(content, sentinel, "light_shield") and gear.trained(content, sentinel, "heavy_shield") and gear.trained(content, sentinel, "shield")


def test_nothing_is_forbidden_to_a_class_with_weapons_and_untrained_gear_counts_for_less(content):
    world = build_world(content, "vocab")
    person = _person(content, world, "arcanist")
    cfg = content.config["gear"]
    for category in cfg["categories"]:
        assert not gear.forbidden(content, person, category), category
    plate = gear.make_item(world, "capital", "heavy_armour", "iron", "E", owner="p")
    sword = gear.make_item(world, "capital", "longsword", "iron", "E", owner="p")
    wand = gear.make_item(world, "capital", "wand", "gems", "E", owner="p")
    assert gear.proficiency(content, person, plate) == cfg["unskilled_armour"]
    assert gear.proficiency(content, person, sword) == cfg["unskilled_weapon"]
    assert gear.proficiency(content, person, wand) == 1.0


def test_a_class_on_the_old_lists_keeps_its_old_rules(content):
    c = copy.deepcopy(content)
    spec = {k: v for k, v in c.classes["fighter"].items() if k not in ("weapons", "armour", "shields", "weapon_default")}
    spec.update(proficient=["medium_martial", "light"], forbidden=["heavy"])   # a class from an old save, by family
    c.classes["fighter"] = spec
    world = build_world(c, "vocab")
    person = _person(c, world, "fighter")
    assert gear.forbidden(c, person, "heavy_armour") and gear.forbidden(c, person, "helmet") and not gear.forbidden(c, person, "light_armour")
    assert gear.trained(c, spec, "martial_weapon") and gear.trained(c, spec, "light_armour") and not gear.trained(c, spec, "light_weapon")
    assert gear.proficiency(c, person, gear.make_item(world, "capital", "heavy_armour", "iron", "E", owner="p")) == 0.0


def test_the_starting_kit_follows_the_first_weapon_and_the_armour_weight(content):
    kits = {cls: [e["category"] for e in creation.starting_kit(content, cls)] for cls in ("fighter", "arcanist", "sentinel", "rogue")}
    assert kits["fighter"] == ["longsword", "light_armour"]
    assert kits["arcanist"] == ["wand", "robe"]
    assert kits["sentinel"] == ["longsword", "light_armour", "light_shield"]
    assert kits["rogue"][0] == "dagger"   # the Rogue lists light_martial first (T5b: the Duelist merged into it and its rapier is in the list, not first)
    c = copy.deepcopy(content)
    c.classes["arcanist"]["weapons"] = ["staff"]
    assert [e["category"] for e in creation.starting_kit(c, "arcanist")][0] == "staff"


@pytest.mark.parametrize("edit, message", [
    (lambda t: t.replace("martial_weapon: {family: medium_martial", "martial_weapon: {family: nowhere", 1), "family 'nowhere' is not in gear.yaml families"),
    (lambda t: t.replace("martial_weapon: {family: medium_martial", "martial_weapon: {family: light", 1), "but its family light is for armor"),
    (lambda t: t.replace("family: staff, hands: 2", "family: staff, hands: 3", 1), "hands must be 1 or 2"),
])
def test_a_category_that_does_not_fit_its_family_is_a_content_error(edit, message):
    texts = read_texts(CONTENT_DIR)
    texts["config.yaml"] = edit(texts["config.yaml"])
    with pytest.raises(ValueError, match=message):
        parse_content(texts)


def test_a_class_naming_gear_that_does_not_exist_is_a_content_error():
    texts = read_texts(CONTENT_DIR)
    texts["classes.yaml"] = texts["classes.yaml"].replace("weapons: [", "weapons: [warhammer_of_doom, ", 1)
    with pytest.raises(ValueError, match="neither a gear category nor a family"):
        parse_content(texts)


def test_the_legacy_map_must_cover_the_categories_exactly():
    texts = read_texts(CONTENT_DIR)
    texts["gear.yaml"] = texts["gear.yaml"].replace("  pendant: pendant\n", "")
    with pytest.raises(ValueError, match="legacy must map exactly the categories"):
        parse_content(texts)


def test_content_without_gear_yaml_is_an_error_that_names_what_is_missing():
    """The recipes make families and types, which are in gear.yaml: without it they name kinds of gear that do not exist (an old save carries its own
    content and gets gear.yaml from the current content when it is migrated)."""
    texts = read_texts(CONTENT_DIR)
    del texts["gear.yaml"]
    with pytest.raises(ValueError, match="forge category 'medium_martial' is unknown"):
        parse_content(texts)
