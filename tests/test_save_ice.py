"""Frost is ice: a world saved while the element was still called frost (format 7) loads as a world that calls it ice, ids and words (saves format 8)."""
import re
from pathlib import Path

import pytest

from worldgod import saves
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def _strings(root):
    """Every string the world holds, keys included."""
    seen, stack = set(), [root]
    while stack:
        x = stack.pop()
        if isinstance(x, str):
            yield x
        elif isinstance(x, (dict, list, set, tuple, frozenset)) or (hasattr(x, "__dict__") and type(x).__module__.startswith("worldgod")):
            if id(x) in seen:
                continue
            seen.add(id(x))
            if isinstance(x, dict):
                stack.extend(x.keys()); stack.extend(x.values())
            elif isinstance(x, (list, set, tuple, frozenset)):
                stack.extend(x)
            else:
                stack.extend(vars(x).values())


@pytest.fixture(scope="module")
def current():
    return load_content(CONTENT_DIR)


def _back_to_frost(text: str) -> str:
    return re.sub(r"(?<![A-Za-z])(ice)(proof)?(?![a-z])",
                  lambda m: ("FROST" if m.group(1).isupper() else "Frost" if m.group(1)[0].isupper() else "frost") + (m.group(2) or ""), text, flags=re.IGNORECASE)


@pytest.fixture(scope="module")
def old_world(current):
    """A world as a format 7 build saved it: the current world with the element's words turned back into frost."""
    world = build_world(load_content(CONTENT_DIR), "frost-save")
    person = next(p for p in world.npcs.values() if getattr(p, "skills", None))
    person.known_spells = ["ice_shard"]
    person.focus = {"ice_shard": 1}
    saves.rewrite_strings(world, _back_to_frost)
    assert "frost_lance" in world.content.abilities and world.npcs[person.id].known_spells == ["frost_shard"]
    return world, person.id


def test_a_format_7_world_comes_out_calling_the_element_ice(old_world, current):
    world, pid = old_world
    saves.migrate(world, 7, current)
    assert not [s for s in _strings(world) if re.search(r"(?i)(?<![A-Za-z])frost(proof)?(?![a-z])", s)]
    assert "ice_lance" in world.content.abilities and "frost_lance" not in world.content.abilities
    assert world.content.abilities["ice_lance"]["type"] == "ice"
    assert world.npcs[pid].known_spells == ["ice_shard"] and world.npcs[pid].focus == {"ice_shard": 1}
    assert set(world.content.abilities) == set(current.abilities) and set(world.content.spells) == set(current.spells)
    assert set(world.content.skills) == set(current.skills)
    assert world.content.config["gear"]["enchantment"]["options"]["rimed"]["effect"] == {"ice_bonus": 0.15}


def test_the_order_of_the_content_is_kept(old_world, current):
    world, _ = old_world
    assert list(world.content.spells) == list(current.spells)
    assert list(world.content.abilities) == list(current.abilities)


def test_a_name_that_only_contains_the_word_is_left_alone():
    assert saves.ice_for_frost("Frostmere, near the frostbite road") == "Frostmere, near the frostbite road"
    assert saves.ice_for_frost("a frost shard and A Frost Lance") == "an ice shard and An Ice Lance"
    assert saves.ice_for_frost("frost_resist") == "ice_resist" and saves.ice_for_frost("Frostproof") == "Iceproof"
