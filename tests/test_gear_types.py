"""The gear types and what uses them (docs/EQUIPMENT_G11.md, T9 and T10): every type is in a family and is made by someone, a recipe for a family makes one of its
types without touching the shared random stream, a class lists what it is trained in, every class starts with a kit it can use, a computer's new adventurer carries
its class's own kit, and an old save is given the types when it is migrated."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import creation, gear, recruitment
from worldgod.content import build_world, load_content, parse_content
from worldgod.studio import read_texts

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def test_every_type_is_in_a_family_of_its_own_kind_and_none_reuses_a_core_id(content):
    cats = content.config["gear"]["categories"]
    assert len(cats) > 19 and set(content.gear["core"]) <= set(cats)
    for tid, info in cats.items():
        assert info["family"] in content.gear["families"], tid
        assert content.gear["families"][info["family"]]["kind"] == info["kind"], tid
    types = set(content.gear["types"])
    assert not types & set(content.gear["core"])
    assert gear.vocabulary_problems(content) == []


def test_a_type_that_reuses_a_core_id_is_a_content_error():
    texts = read_texts(CONTENT_DIR)
    texts["gear.yaml"] = texts["gear.yaml"].replace("\n  dagger:", "\n  staff:", 1)
    with pytest.raises(ValueError, match="same id as a gear category"):
        parse_content(texts)


def test_every_family_is_made_by_a_recipe_and_every_recipe_names_a_kind_that_exists(content):
    cats, families = content.config["gear"]["categories"], content.gear["families"]
    made = {a["effects"]["forge"]["category"] for a in content.actions.values() if "forge" in a.get("effects", {})}
    assert all(m in cats or m in families for m in made)
    covered = set()
    for m in made:
        covered |= set(gear.types_of_family(content, m)) | {m} | set((content.gear.get("variants") or {}).get(m, []))   # a recipe for a type may make its variants
    assert not [c for c in cats if c not in covered], "every kind of gear can be made"


def test_a_recipe_for_a_family_makes_one_of_its_types_and_leaves_the_shared_stream_alone(content):
    world = build_world(content, "types")
    smith = next(n for n in world.npcs.values() if n.archetype == "blacksmith")
    seen = set()
    for _ in range(30):
        rng = random.Random(5)
        twin = random.Random(5)   # the quality roll takes from the stream, so compare with a twin that makes an item of a plain category
        item = gear.forge(world, smith, "light_martial", "iron", rng)
        gear.forge(world, smith, "light_weapon", "iron", twin)
        assert rng.getstate() == twin.getstate()    # the choice of type took nothing from the stream
        assert gear.family_of(content, item.category) == "light_martial"
        seen.add(item.category)
    assert len(seen) > 1, "the recipe makes more than one type over time"
    again = build_world(content, "types")
    smith2 = next(n for n in again.npcs.values() if n.archetype == "blacksmith")
    assert gear.forge(again, smith2, "ranged", "iron", random.Random(1)).category == gear.forge(build_world(content, "types"), smith2, "ranged", "iron", random.Random(1)).category


def test_a_type_with_names_of_its_own_uses_them_before_the_recipes(content):
    world = build_world(content, "names")
    smith = next(n for n in world.npcs.values() if n.archetype == "blacksmith")
    item = gear.forge(world, smith, "light_shield", "iron", random.Random(2), names=["from the recipe"])
    assert item.name in content.config["gear"]["categories"]["light_shield"]["names"]


def test_every_class_names_something_it_can_wield_and_starts_with_a_kit(content):
    cats = content.config["gear"]["categories"]
    for cid, spec in content.classes.items():
        if "weapons" not in spec:
            continue
        assert spec["weapons"], cid
        kit = creation.starting_kit(content, cid)
        assert kit and kit[0]["category"] in cats, cid
        assert gear.trained(content, spec, kit[0]["category"]), cid
        assert any(gear.family_of(content, e["category"]) in ("light", "medium", "heavy", "clothing") for e in kit), cid


def test_a_class_that_names_a_bad_armour_weight_or_shield_weight_is_a_content_error():
    texts = read_texts(CONTENT_DIR)
    bad = dict(texts)
    bad["classes.yaml"] = texts["classes.yaml"].replace("  armour: heavy", "  armour: adamant", 1)
    with pytest.raises(ValueError, match="armour must be one of"):
        parse_content(bad)


def test_a_new_adventurer_carries_the_kit_of_their_class(content):
    world = build_world(content, "recruits")
    for cls, expected in (("conjurer", "wand"), ("swordsman", "longsword"), ("duelist", "rapier")):
        assert recruitment.adventurer_kit(content, cls)[0][0] == expected
    held = {}
    for person in world.npcs.values():
        if person.id.startswith("adventurer-") and "weapons" in content.classes.get(person.cls, {}):
            first = next(g.category for g in world.gear.values() if g.owner == person.id and g.kind in ("weapon", "focus"))
            held[person.cls] = first
            assert first == recruitment.adventurer_kit(content, person.cls)[0][0], person.cls
    assert held, "the age starts with adventurers"


def test_a_class_without_weapons_keeps_the_plain_adventurer_kit(content):
    c = copy.deepcopy(content)
    c.classes["swordsman"].pop("weapons")
    assert recruitment.adventurer_kit(c, "swordsman") == [("martial_weapon", "iron", "E"), ("light_armour", "wool", "E")]


def test_an_old_save_is_given_the_gear_types_when_it_is_migrated(content, tmp_path, monkeypatch):
    import gzip
    import shutil
    from worldgod import saves
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    with gzip.open(Path(__file__).resolve().parent / "fixtures" / "save_v1.save.gz", "rb") as src, open(tmp_path / "old.save", "wb") as dst:
        shutil.copyfileobj(src, dst)
    world = saves.load("old", content).world
    cats = world.content.config["gear"]["categories"]
    assert "longsword" in cats and "medium_martial" in world.content.gear["families"] and "martial_weapon" in cats
    assert world.settings is world.content.config and "longsword" in world.settings["gear"]["categories"]
    bare = saves.load("old", None).world   # without current content a migration has nothing to take the types from: the world keeps its own kinds of gear
    assert not getattr(bare.content, "gear", None) and "longsword" not in bare.settings["gear"]["categories"]
