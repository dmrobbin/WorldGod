"""Skills must do what their names and descriptions say, and every effect key must be one the engine reads."""
from pathlib import Path

import pytest

from worldgod.enchant_keys import known_key

from worldgod.charisma import persuade_chance
from worldgod.combat import DAMAGE_TYPES, ELEMENT_KEYS, SCOPABLE
from worldgod.charisma import recruit_chance
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
KNOWN_EFFECTS = {"strength", "attack", "defence", "per_ally", "rally", "craft", "recruit", "persuade", "ward",
                 "dodge", "crit_chance", "crit_damage", "yield", "provision",
                 "brew_yield", "tax_yield", "muster_strength", "enchant_success", "enhance_chance", "enhance_cost",
                 "enhance_fail_less", "essence_thrift", "enchant_strength", "worked_value", "enhance_double", "enchant_wearer", "living_enchant", "enhance_refund",
                 "haggle_buy", "haggle_sell", "recruit_terms", "weapon_lore", "speed", "skill_dodge", "kill_hide", "start_hidden", "focus_last", "chain_free", "read_blade", "patient_hunter", "ranged_pierce", "counter_floor", "counter_dodge", "counter_hit", "reach", "block_ally"} | set(DAMAGE_TYPES) | set(SCOPABLE) | set(ELEMENT_KEYS)   # (the scopable keys of G14 T6, the element keys of T12 and the crafting keys of T15, read by gear.py and rules.py; the price keys of T16, read by shop.py, counter.py and rules.py)


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_every_effect_key_is_known_to_the_engine(content):
    for sid, s in content.skills.items():
        assert all(k in KNOWN_EFFECTS or known_key(k) for k in s.get("effect", {})), sid  # known_key: the identity and enchantment keys


def test_pleasant_company_helps_recruiting_not_defence(content):
    effect = content.skills["pleasant_company"]["effect"]
    assert "recruit" in effect and "defence" not in effect


def test_quick_wit_helps_persuasion(content):
    assert content.skills["quick_wit"]["effect"] == {"persuade": 0.05}


def test_evasion_is_dodge(content):
    effect = content.skills["evasion"]["effect"]
    assert list(effect) == ["dodge"] and effect["dodge"] > 0  # evasion is dodge by design


def test_pleasant_company_raises_the_recruit_chance(content):
    world = build_world(content, "skill-fit")
    person = next(p for p in world.npcs.values() if p.cls == "villager")
    person.active_skills = []
    plain = recruit_chance(world, person)
    person.active_skills = ["pleasant_company"]
    assert recruit_chance(world, person) == pytest.approx(plain + 0.04)


def test_quick_wit_raises_the_persuade_chance(content):
    world = build_world(content, "skill-fit")
    person = next(p for p in world.npcs.values() if p.cls == "villager")
    person.active_skills = []
    plain = persuade_chance(world, person, 0.5)
    person.active_skills = ["quick_wit"]
    assert persuade_chance(world, person, 0.5) == pytest.approx(plain + 0.05)
