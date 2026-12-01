"""Recipes that name what they make: a smith's item takes one of the recipe's names, the same every time for that item."""
import random
from pathlib import Path

from worldgod.content import build_world, load_content
from worldgod.gear import forge, label
from worldgod.model import NPC

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def smith_world(seed="names"):
    world = build_world(CONTENT, seed)
    smith = NPC(id="smith-test", name="Smith", faction="crown", region="capital", archetype="blacksmith",
                protected=False, cls="blacksmith", level=10)
    world.npcs[smith.id] = smith
    return world, smith


def test_a_named_recipe_gives_the_item_one_of_its_names():
    world, smith = smith_world()
    names = ["dagger", "rapier"]
    item = forge(world, smith, "light_weapon", "iron", random.Random(1), names)
    assert item.name in names
    assert label(item).lower().startswith(item.name)


def test_the_same_item_gets_the_same_name_every_time():
    world_a, smith_a = smith_world("same")
    world_b, smith_b = smith_world("same")
    a = forge(world_a, smith_a, "light_weapon", "iron", random.Random(1), ["dagger", "rapier", "stiletto"])
    b = forge(world_b, smith_b, "light_weapon", "iron", random.Random(9), ["dagger", "rapier", "stiletto"])
    assert a.name == b.name


def test_an_unnamed_recipe_keeps_the_category_label():
    world, smith = smith_world()
    item = forge(world, smith, "light_weapon", "iron", random.Random(1))
    assert item.name == ""
    assert label(item).startswith("Iron light weapon")


def test_every_named_recipe_carries_its_names_into_its_action():
    import yaml
    recipes = yaml.safe_load((Path(__file__).resolve().parents[1] / "content" / "recipes.yaml").read_text(encoding="utf-8"))
    named = {rid: rec["names"] for rid, rec in recipes.items() if isinstance(rec, dict) and rec.get("names")}
    assert named, "the recipes should name some of what they make"
    for rid, names in named.items():
        if "forge" in CONTENT.actions.get(rid, {}).get("effects", {}):
            assert CONTENT.actions[rid]["effects"]["forge"]["names"] == names
