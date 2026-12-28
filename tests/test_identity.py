"""Class identity passives: one per combat class, from level 1, unique, and felt in the fight."""
from pathlib import Path

import pytest

from worldgod.combat import combatant_of_person
from worldgod.content import load_content
from worldgod.creation import build
from worldgod.enchant_keys import known_key
from worldgod.skills import update_passives

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")
# G14 T12: a class rebuilt on the approved class trees (docs/CLASS_TREES.md) has a starred core (`role: core`) in place of the old identity passive, so the old rule
# below holds for the classes not yet rebuilt; the rebuilt ones are checked to hold no identity skill (the Arcanist's Spark Mind went with T12).
REBUILT = {"arcanist", "fire_mage", "ice_mage", "lightning_mage", "pyromancer", "cryosorcerer", "stormcaster", "elementalist", "spellblade", "runeblade", "archmage", "warlock", "voidweaver", "warder", "runesmith", "rune_master", "ward_knight", "ward_sovereign", "enchanter", "illusionist", "phantasmist", "spellbinder", "dominator", "fighter", "blade_dancer", "blademaster", "warbreaker", "sword_saint", "warlord_of_blades", "dreadnought", "rogue", "shadowstalker", "fencing_master", "ranger", "shadow_lord", "blade_virtuoso", "deadeye", "archer", "sharpshooter", "warbow", "marksman", "arrowstorm", "brawler", "juggernaut", "titan", "martial_artist", "grandmaster", "pikeman", "halberdier", "dragoon", "reaver", "marauder", "ravager", "sentinel", "shieldwall", "bastion", "vanguard", "lord_of_the_line", "phalanx_spear", "phalanx_marshal", "order_cleric", "high_priest", "saint", "chaos_cleric", "inquisitor", "grand_inquisitor"}   # (a later task adds the classes it rebuilds)
COMBAT = sorted(c for c, v in CONTENT.classes.items() if v.get("caste") == "combat" and not v.get("special") and c not in REBUILT)


def identity_of(cls):
    return CONTENT.skills[f"{cls}_identity"]


def test_a_class_rebuilt_on_the_class_trees_has_a_core_and_no_identity_skill():
    for cls in REBUILT:
        assert f"{cls}_identity" not in CONTENT.skills, cls
        assert any(s.get("class") == cls and s.get("role") == "core" for s in CONTENT.skills.values()), cls


def test_every_combat_class_has_one_identity_from_level_one():
    for cls in COMBAT:
        skill = identity_of(cls)
        assert skill["class"] == cls and skill["level"] == 1 and skill["kind"] == "passive", cls
        assert len(skill["effect"]) == 1, cls


def test_no_two_classes_share_an_identity_effect():
    seen = {}
    for cls in COMBAT:
        (key, value), = identity_of(cls)["effect"].items()
        assert key not in seen, f"{cls} and {seen.get(key)} both use {key}"
        seen[key] = cls


PASSIVE_ONLY_KEYS = {"strength"}  # a skill passive that raises strength in every fight (the enchantments never offer it)


def test_every_identity_effect_is_a_known_key():
    for cls in COMBAT:
        (key, _), = identity_of(cls)["effect"].items()
        assert known_key(key) or key in PASSIVE_ONLY_KEYS, (cls, key)


def _read(c, key):
    """The number a fighter has for an effect key, as combat stores it."""
    if key.startswith("stat_"):
        return c.stats.get(key[5:], 0.0)
    if key == "lifesteal":
        return c.lifesteal
    if key == "strength":
        return c.might  # strength is the might every ability and blow is multiplied by
    if key.endswith("_bonus"):
        return c.boost.get(key[: -len("_bonus")], 0.0)
    if key.endswith("_resist"):
        return c.resist.get(key[: -len("_resist")], 0.0)
    for suffix, table in (("_on_hit", c.on_hit), ("_on_struck", c.on_struck), ("_when_struck", c.when_struck)):
        if key.endswith(suffix):
            return table.get(key[: -len(suffix)], 0.0)
    return getattr(c, key, 0.0)


@pytest.mark.parametrize("cls", COMBAT)
def test_the_identity_is_felt_in_the_fight(cls):
    (key, value), = identity_of(cls)["effect"].items()
    world, person, _ = build(CONTENT, {"name": "T", "classes": [cls], "level": 1})
    with_it = _read(combatant_of_person(world, person), key)
    person.skills = [s for s in person.skills if s != f"{cls}_identity"]
    person.active_skills = [s for s in person.active_skills if s != f"{cls}_identity"]
    update_passives(world, CONTENT, 0)
    without = _read(combatant_of_person(world, person), key)
    assert with_it - without == pytest.approx(value, abs=1e-6), (cls, key)
