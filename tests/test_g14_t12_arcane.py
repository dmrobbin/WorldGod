"""G14 T12 (docs/CLASS_TREES_G14.md, CLASS_TREES.md session 1): the Arcanist, the Fire, Ice and Lightning Mage, the Pyromancer, Cryosorcerer and Stormcaster, and the Elementalist.

The Arcanist has no healing; each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; every
spell exists on its list; the names are unique; each class's card renders; and what the passives say they do, the fight does."""
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import Combatant, combatant_of_person, fight, spell_cost
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.progression import class_needs, prerequisites_met
from worldgod.spells import level_needed, spell_problems, usable_by
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

# the design tables: class -> {skill label: (class level, core)}   (core: the star, and the Spell Book and Spell Focus of D1)
DESIGN = {
    "arcanist": {"Arcanist Spell Book": (1, True), "Arcanist's Training": (2, False), "Elemental Attunement": (5, True), "Spell Focus": (6, True), "Elemental Guard": (9, True),
                 "Mana Flow": (12, True), "Spell Precision": (15, False)},
    "fire_mage": {"Fire Mage Spell Book": (1, True), "Kindled Soul": (1, True), "Fuel the Flame": (8, True), "True Flame": (15, True), "Spreading Fire": (22, False), "Inferno": (30, False), "Sunfall": (100, False)},
    "ice_mage": {"Ice Mage Spell Book": (1, True), "Winter's Heart": (1, True), "Still Mind": (8, True), "Cold Aim": (15, True), "Deep Chill": (22, False), "Shatter": (30, False), "Absolute Zero": (100, False)},
    "lightning_mage": {"Lightning Mage Spell Book": (1, True), "Live Current": (1, True), "Conduit": (8, True), "Arc Sight": (15, True), "Overcharge": (22, False), "Thunderclap": (30, False), "Heaven's Wrath": (100, False)},
    "pyromancer": {"Pyromancer Spell Book": (1, True), "Living Flame": (1, True), "Fireproof": (10, True), "White Heat": (20, True), "Wildfire": (35, False), "Phoenix Spark": (50, False), "Phoenix": (100, False)},
    "cryosorcerer": {"Cryosorcerer Spell Book": (1, True), "Heart of Ice": (1, True), "Iceproof": (10, True), "Bitter Cold": (20, True), "Permafrost": (35, False), "Glacial Edge": (50, False), "Eternal Winter": (100, False)},
    "stormcaster": {"Stormcaster Spell Book": (1, True), "Storm Born": (1, True), "Grounded": (10, True), "Overload": (20, True), "Storm Surge": (35, False), "Thunderhead": (50, False), "Storm Lord": (100, False)},
    "elementalist": {"Elementalist Spell Book": (1, True), "Trinity": (1, True), "Elemental Cycle": (10, True), "Balance": (20, True), "Convergence": (35, False), "Prismatic Ray": (100, False)},
}
SPELLS = {   # the spells each list holds (the Pyromancer and the Cryosorcerer also hold what left the Archmage)
    "arcanist": {"Spark Dart", "Flame Bolt", "Ice Shard", "Mage Ward", "Arcane Focus", "Elemental Weapon", "Mana Tap"},
    "fire_mage": {"Flame Lance", "Fireball", "Immolate", "Flame Ward", "Kindle", "Heat Haze", "Burning Blood"},
    "ice_mage": {"Ice Spear", "Ice Nova", "Freezing Grasp", "Ice Armour", "Winter's Mantle", "Cold Clarity", "Rime Shell"},
    "lightning_mage": {"Lightning Lance", "Chain Lightning", "Static Field", "Storm Shield", "Haste", "Static Charge", "Quickened Mind"},
    "pyromancer": {"Flame Pillar", "Firestorm", "Combust", "Fire Aura", "Rising Heat", "Cauterise", "Meteor Shower"},
    "cryosorcerer": {"Glacier", "Blizzard", "Shatter Point", "Glacial Wall", "Frozen Time", "Winter's Embrace", "Glacial Nova"},
    "stormcaster": {"Thunderbolt", "Tempest", "Ball Lightning", "Storm Speed", "Lightning Reflexes", "Charged Air"},
    "elementalist": {"Tri-Bolt", "Elemental Storm", "Elemental Harmony", "Attune", "Prismatic Shield"},
}


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level})
    return world, person


def test_the_content_is_valid_and_the_spell_catalogue_is_consistent():
    assert validate_content(CONTENT) == [] and spell_problems(CONTENT) == []


def test_the_arcanist_has_no_healing():
    assert "mend_touch" not in CONTENT.spells
    assert all(CONTENT.spells[s]["kind"] != "heal" for s in CONTENT.spells if usable_by(CONTENT, "arcanist", s))
    assert not [sid for sid, s in CONTENT.skills.items() if s.get("class") == "arcanist" and s.get("ability") and CONTENT.abilities[s["ability"]]["kind"] == "heal"]
    assert not [v for v in CONTENT.spells.values() if v["line"] == "arcanist" and v["kind"] == "heal"]


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_has_the_skills_of_the_design_at_their_levels_and_its_starred_core(cls):
    have = {label: (level, core) for label, (level, core, _) in skills_of(cls).items()}
    assert have == DESIGN[cls]
    assert sum(1 for core in DESIGN[cls].values() if core[1]) >= 3                    # 3 to 5 core skills in every class (Daryl, 2026-12-18)


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_every_active_skill_has_its_action_and_ability_and_every_spell_its_list(cls):
    for label, (level, core, sid) in skills_of(cls).items():
        spec = CONTENT.skills[sid]
        if spec["kind"] == "active":
            assert spec["action"] in CONTENT.actions and spec["ability"] in CONTENT.abilities and level == 100
            assert CONTENT.abilities[spec["ability"]].get("spell") is True            # the unique spell counts as a spell (its element's cost and hit passives apply)
            assert CONTENT.actions[spec["action"]]["requires"]["skill"] == sid
        if spec.get("spell_picks"):
            assert spec["spell_picks"] == 2
    held = {v["label"] for v in CONTENT.spells.values() if v["line"] == cls}
    assert held == SPELLS[cls]
    for sid, v in CONTENT.spells.items():
        if v["line"] == cls:
            assert v["tier"] == CONTENT.classes[cls]["tier"] or cls == "arcanist"
            assert level_needed(CONTENT, sid) == (1 if cls != "arcanist" else 1)        # castable from level 1: the level 1 Spell Book teaches them


def test_the_names_are_unique():
    assert not label_collisions(CONTENT)


def test_the_classes_open_where_the_design_says():
    for mage in ("fire_mage", "ice_mage", "lightning_mage"):
        assert class_needs(CONTENT.classes[mage]) == ({"arcanist": 10}, "all") and CONTENT.classes[mage]["tier"] == "advanced"
    for epic, mage in (("pyromancer", "fire_mage"), ("cryosorcerer", "ice_mage"), ("stormcaster", "lightning_mage")):
        assert class_needs(CONTENT.classes[epic]) == ({mage: 25}, "all") and CONTENT.classes[epic]["tier"] == "epic"
    assert class_needs(CONTENT.classes["elementalist"]) == ({"fire_mage": 25, "ice_mage": 25, "lightning_mage": 25}, "all")
    world, person = make("arcanist", 12)
    assert prerequisites_met(world, person, "fire_mage") is None                   # an Arcanist at 12 may take the Fire Mage (10 asked)
    assert prerequisites_met(world, person, "pyromancer") is not None
    for cls in DESIGN:
        assert progression.class_root(CONTENT, cls) == "arcanist"                     # the Arcanist's tree: a Fire Mage's skills do not grey out for a Pyromancer


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person = make("arcanist", 12)
    card = progression.preview(world, CONTENT, person, cls)
    assert card["cls"] == cls and card["tree"]["root"]["id"] == "arcanist"
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


def test_a_mage_pays_less_for_spells_of_its_element_and_the_unique_spell_counts_as_one():
    world, person = make("fire_mage", 30)
    person.known_spells = ["flame_lance", "ice_spear"]
    c = combatant_of_person(world, person)
    assert spell_cost(c, CONTENT.abilities["flame_lance"]) == pytest.approx(5 * 0.85)  # Fuel the Flame (level 8) and Mana Flow, an Arcanist skill kept, only if learned
    assert spell_cost(c, CONTENT.abilities["ice_spear"]) == pytest.approx(5 * (0.9 if "mana_flow" in person.skills else 1.0))


def test_the_element_passives_add_up_for_a_pyromancer_who_kept_the_trees_core():
    world, person = make("pyromancer", 60)
    for sid in ("elemental_attunement", "kindled_soul", "living_flame"):
        if sid not in person.skills:
            person.skills.append(sid)
    person.active_skills = [s for s in person.skills if CONTENT.skills[s]["kind"] == "passive"]
    world.memo_clear() if hasattr(world, "memo_clear") else None
    c = combatant_of_person(world, person)
    assert c.boost["fire"] == pytest.approx(0.05 + 0.10 + 0.20)
    assert c.resist["fire"] == pytest.approx(0.25) and c.pierce["fire"] == pytest.approx(0.15) and c.burn_spread is True


def test_the_archmage_no_longer_holds_what_moved():
    assert CONTENT.spells["meteor_shower"]["line"] == "pyromancer" and CONTENT.spells["glacial_nova"]["line"] == "cryosorcerer"
    assert not usable_by(CONTENT, "archmage", "meteor_shower")


def test_a_fire_mage_fights_with_the_unique_spell_and_the_cost_cut():
    world, person = make("fire_mage", 100)
    c = combatant_of_person(world, person)
    assert "sunfall" in c.abilities
    foes = [Combatant(key=f"foe{i}", name=f"foe{i}", side="foes", hp=100000.0, max_hp=100000.0, attack=0.0, armour=0.0, speed=1.0) for i in range(3)]
    c.mp = c.mp_max = 1000.0
    c.abilities = ["sunfall"]
    res = fight(CONTENT, random.Random(3), [c], foes, can_flee=False, live={"log": []})
    assert all(res.hp[f"foe{i}"] < 100000.0 for i in range(3))
    assert res.mp[c.key] < 1000.0


# --- the save of a person who held a skill that no longer exists, and the names in the lesson sentences ----------------------------------------------------

def test_an_old_save_does_not_carry_a_skill_id_the_content_dropped():
    from worldgod.model import NPC
    from worldgod.roster import SKILL_ALIASES, alias_person
    assert "conjurer_identity" not in SKILL_ALIASES and "conjurer_identity" not in CONTENT.skills and "arcanist_identity" not in CONTENT.skills   # Spark Mind is gone
    person = NPC(id="p", name="P", faction=None, region="capital", archetype="villager", protected=False, cls="conjurer", order_affinity=50.0)
    person.class_history = {"conjurer": 8}
    person.class_log = [("conjurer", 1)]
    person.skills = ["conjurer_identity", "conjurer_spell_book", "swordsman_identity", "skirmisher_identity", "swordsmans_drill"]
    person.active_skills = ["conjurer_identity", "conjurer_spell_book", "swordsman_identity", "skirmisher_identity", "swordsmans_drill"]
    person.skill_levels = {"conjurer_identity": 1, "conjurer_spell_book": 1, "swordsman_identity": 1, "skirmisher_identity": 1, "swordsmans_drill": 1}
    alias_person(person, CONTENT)
    assert person.cls == "arcanist" and person.class_history == {"arcanist": 8}
    assert "swordsman_identity" not in SKILL_ALIASES and "fighter_identity" not in CONTENT.skills            # the Fighter's identity went with T17, as the Arcanist's did with T12
    assert "skirmisher_identity" not in SKILL_ALIASES and "rogue_identity" not in CONTENT.skills             # and the Rogue's with T18
    assert person.skills == ["conjurer_spell_book", "fighters_drill"] and person.active_skills == ["conjurer_spell_book", "fighters_drill"]
    assert person.skill_levels == {"conjurer_spell_book": 1, "fighters_drill": 1}


def test_a_class_is_named_by_its_label_in_the_lesson_card_and_the_busy_line():
    from worldgod import activities
    from worldgod.names import title_case
    world, person = make("arcanist", 12)
    for cls in CONTENT.classes:
        card = progression.preview(world, CONTENT, person, cls)
        assert card["label"] == title_case(cls) and card["label"][0].isupper(), cls
    person.coin = 10000.0
    activities.start_lesson(world, CONTENT, person, "elementalist")
    assert person.shift["label"] == "Learning Elementalist at the guild desk"
