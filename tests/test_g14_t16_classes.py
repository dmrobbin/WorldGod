"""G14 T16 (docs/CLASS_TREES_G14.md, CLASS_TREES.md session 5): the Enchanter, the Illusionist, the new Phantasmist, the Spellbinder and the new Dominator.

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; every spell exists on its line, names are unique;
the classes open where the design says; each card renders; and what the passives and spells say they do, they do."""
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import combatant_of_person, CONTROL
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.progression import class_needs, prerequisites_met
from worldgod.spells import level_needed, spell_problems
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "enchanter": {"Enchanter Spell Book": (1, True), "Silver Voice": (2, True), "Lingering Song": (5, True), "Haggler": (9, True), "Spell Focus": (12, True), "Encore": (15, False)},
    "illusionist": {"Illusionist Spell Book": (1, True), "Veil of Images": (1, True), "Unnoticed": (10, True), "Phantasm": (18, True), "Misdirection": (25, False)},
    "phantasmist": {"Phantasmist Spell Book": (1, True), "Master of Illusion": (1, True), "Nightmare": (10, True), "Shifting Shadows": (20, True), "Hall of Mirrors": (35, False),
                    "Waking Dream": (100, False)},
    "spellbinder": {"Spellbinder Spell Book": (1, True), "Tightened Bonds": (1, True), "Iron Tongue": (10, True), "Rending Chains": (18, True), "Master Binding": (25, False)},
    "dominator": {"Dominator Spell Book": (1, True), "Domination": (1, True), "Will Breaker": (10, True), "Commanding Presence": (20, True), "Shackled Mind": (35, False),
                  "Absolute Command": (100, False)},
}
SPELLS = {
    "enchanter": {"Enchanter's Hymn", "Honeyed Word", "Sweet Offer", "Cleansing Hymn", "Discord", "Battle Hymn", "Song of Courage", "Quickstep Melody"},
    "illusionist": {"Phantasm Strike", "Mirror Image", "Veil of Fear", "False Path", "Doppelganger", "Vanish", "Blur"},
    "phantasmist": {"Terror", "Mass Invisibility"},
    "spellbinder": {"Binding Word", "Silver Chains", "Barbed Chain", "Hold Fast", "Binding Pact", "Oathbound"},
    "dominator": {"Mind Lock", "Puppet Strings", "Iron Will"},
}
ACTIVES = {"waking_dream": 40, "absolute_command": 40}


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level})
    return world, person


def test_the_content_is_valid_and_the_spell_catalogue_is_consistent():
    assert validate_content(CONTENT) == [] and spell_problems(CONTENT) == []


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_has_the_skills_of_the_design_at_their_levels_and_its_starred_core(cls):
    have = {label: (level, core) for label, (level, core, _) in skills_of(cls).items()}
    assert have == DESIGN[cls]
    assert sum(1 for core in DESIGN[cls].values() if core[1]) >= 3
    assert f"{cls}_identity" not in CONTENT.skills                                          # the design's skills replace the stand-in


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_every_active_skill_has_its_action_and_every_spell_its_list(cls):
    for label, (level, core, sid) in skills_of(cls).items():
        spec = CONTENT.skills[sid]
        if spec["kind"] == "active":
            assert sid in ACTIVES and spec["action"] in CONTENT.actions and spec["ability"] in CONTENT.abilities
            assert CONTENT.actions[spec["action"]]["requires"]["skill"] == sid and CONTENT.actions[spec["action"]]["effects"]["ability_hit"] == spec["ability"]
            assert CONTENT.abilities[spec["ability"]]["mp"] == spec["mp"] == CONTENT.actions[spec["action"]]["requires"]["mp"] == ACTIVES[sid]
        if spec.get("spell_picks"):
            assert spec["spell_picks"] == 2
    held = {v["label"] for v in CONTENT.spells.values() if v["line"] == cls}
    assert held == SPELLS[cls]
    for sid, v in CONTENT.spells.items():
        if v["line"] == cls:
            assert v["tier"] == CONTENT.classes[cls]["tier"]
            assert level_needed(CONTENT, sid) == 1


def test_the_names_are_unique():
    assert not label_collisions(CONTENT)


def test_the_classes_open_where_the_design_says():
    for cls, need in (("illusionist", {"enchanter": 10}), ("spellbinder", {"enchanter": 10}), ("phantasmist", {"illusionist": 25}), ("dominator", {"spellbinder": 25})):
        assert class_needs(CONTENT.classes[cls]) == (need, "all")
    assert CONTENT.classes["enchanter"]["tier"] == "basic" and CONTENT.classes["illusionist"]["tier"] == CONTENT.classes["spellbinder"]["tier"] == "advanced"
    assert CONTENT.classes["phantasmist"]["tier"] == CONTENT.classes["dominator"]["tier"] == "epic"
    assert all(CONTENT.classes[c]["side"] == "chaos" and CONTENT.classes[c]["family"] == "arcane" for c in DESIGN)
    assert CONTENT.classes["spellbinder"]["spell_lines"] == ["enchanter", "spellbinder"] and CONTENT.classes["dominator"]["spell_lines"] == ["enchanter", "spellbinder", "dominator"]
    assert CONTENT.classes["phantasmist"]["spell_lines"] == ["enchanter", "illusionist", "phantasmist"]
    world, person = make("enchanter", 10)
    assert prerequisites_met(world, person, "illusionist") is None and prerequisites_met(world, person, "spellbinder") is None
    assert prerequisites_met(world, person, "phantasmist") is not None and prerequisites_met(world, person, "dominator") is not None
    world, person = make("enchanter", 9)
    assert prerequisites_met(world, person, "illusionist") is not None and prerequisites_met(world, person, "spellbinder") is not None
    assert prerequisites_met(*make("illusionist", 25), "phantasmist") is None and prerequisites_met(*make("illusionist", 24), "phantasmist") is not None
    assert prerequisites_met(*make("spellbinder", 25), "dominator") is None and prerequisites_met(*make("spellbinder", 24), "dominator") is not None
    for cls in DESIGN:
        assert progression.class_root(CONTENT, cls) == "enchanter"


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person = make("enchanter", 12)
    card = progression.preview(world, CONTENT, person, cls)
    assert card["cls"] == cls and card["tree"]["root"]["id"]
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


# --- what the passives do ---------------------------------------------------------------------------------------------------------------------------

def test_an_enchanters_passives_are_read_at_their_levels():
    from worldgod.skills import passive_total
    world, person = make("enchanter", 15)
    c = combatant_of_person(world, person)
    assert c.buff_turns == 1 and c.encore == pytest.approx(0.15)
    assert passive_total(world, person, "persuade") == pytest.approx(0.05) and passive_total(world, person, "recruit") == pytest.approx(0.05)
    assert passive_total(world, person, "haggle_buy") == pytest.approx(0.05) and passive_total(world, person, "haggle_sell") == pytest.approx(0.05)
    early = combatant_of_person(*make("enchanter", 4))
    assert early.buff_turns == 0 and early.encore == 0


def test_an_illusionists_and_a_phantasmists_passives_are_read():
    from worldgod.skills import passive_total
    world, person = make("illusionist", 25)
    c = combatant_of_person(world, person)
    assert c.unnoticed and c.confuse_on_miss and c.longer == {"blind": 1, "fear": 1}
    assert passive_total(world, person, "dodge") == pytest.approx(0.08)
    assert combatant_of_person(*make("illusionist", 17)).longer == {}
    world, person = make("phantasmist", 35)
    c = combatant_of_person(world, person)
    assert c.exposes == [(("fear",), 0.15)] and c.miss_blind == pytest.approx(0.20) and c.mirror_copies == 1
    assert passive_total(world, person, "dodge") == pytest.approx(0.15)
    assert combatant_of_person(*make("phantasmist", 9)).exposes == []


def test_a_spellbinders_and_a_dominators_passives_are_read():
    from worldgod.skills import passive_total
    world, person = make("spellbinder", 25)
    c = combatant_of_person(world, person)
    assert c.longer == {"silence": 1, "root": 1} and c.exposes == [(("root",), 0.10)] and c.control_land == pytest.approx(0.15)
    assert passive_total(world, person, "persuade") == pytest.approx(0.08) and passive_total(world, person, "recruit") == pytest.approx(0.08)
    world, person = make("dominator", 35)
    c = combatant_of_person(world, person)
    assert c.longer == {"charm": 1} and c.exposes == [(CONTROL, 0.15)] and c.charm_hold == pytest.approx(0.5)
    assert passive_total(world, person, "persuade") == pytest.approx(0.10) and passive_total(world, person, "recruit_terms") == pytest.approx(0.10)


# --- what the spells do -----------------------------------------------------------------------------------------------------------------------------

def test_the_spells_do_what_they_say():
    a = CONTENT.abilities
    assert a["sweet_offer"]["effects"] == [{"status": "charm", "turns": 2, "amount": 1}] and a["sweet_offer"]["kind"] == "debuff"
    assert a["discord"]["effects"] == [{"status": "discord", "turns": 1}] and a["puppet_strings"]["effects"] == [{"status": "puppet", "turns": 1}]
    assert {"status": "immune", "turns": 3, "to": ["fear"]} in a["song_of_courage"]["effects"] and {"status": "ward_up", "turns": 3, "amount": 0.1} in a["song_of_courage"]["effects"]
    assert a["oathbound"]["target"] == "one_ally" and a["oathbound"]["effects"][0]["to"] == ["charm", "fear", "stagger"]
    assert a["iron_will"]["target"] == "all_allies" and set(a["iron_will"]["effects"][0]["to"]) <= set(CONTROL) and "fear" in a["iron_will"]["effects"][0]["to"]
    assert a["mirror_image"]["effects"][0] == {"status": "decoy", "turns": 3, "uses": 1, "copies": True} and a["doppelganger"]["target"] == "one_ally"
    assert a["vanish"]["effects"] == [{"status": "hidden", "turns": 2}] and a["vanish"]["target"] == "self"
    assert a["mass_invisibility"]["effects"] == [{"status": "evasive", "turns": 3, "once": True}] and a["mass_invisibility"]["target"] == "all_allies"
    assert a["battle_hymn"]["effects"] == [{"status": "attack_up", "turns": 3, "amount": 0.1}]
    assert a["quickstep_melody"]["effects"][0]["status"] == "dodge_up" and a["blur"]["effects"][0]["status"] == "dodge_up" and a["blur"]["effects"][0]["turns"] == 2
    assert a["waking_dream"]["target"] == "all_enemies" and {e["status"] for e in a["waking_dream"]["effects"]} == {"fear", "blind"}
    assert a["absolute_command"]["only_below"] == 0.5 and a["absolute_command"]["effects"][0]["status"] == "charm"
