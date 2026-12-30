"""Blessed weapons (gear.yaml `relics`, gear.py): one-of-a-kind pieces a goddess made, for the Holy Champion System quest. A relic is a piece of its type in every
rule (training, value, a skill's "Needs ..."); its effect, trait and damage types are its own. Made of a goddess's material (config `relic: true`), which no smith, chest,
prize or starting kit uses. For now an admin puts one in a character's pack (session.admin_give_relic)."""
import copy

import pytest

from test_g14_t37_quests import CONTENT_DIR, _plain_world
from worldgod import chests, equipment, gear, halls
from worldgod.combat import _weapon_bonus, combatant_of_person, gear_effect
from worldgod.content import load_content


def _wield(world, hero, item):
    """Put the piece in the hero's hand, the one held before into the pack."""
    for g in gear.worn_items(world, hero.id):
        if g.slot == item.slot:
            g.stowed = True
    item.stowed = False


# --- the content ---------------------------------------------------------------------------------------------------------------------------------------------

def test_the_shipped_relics_are_valid_and_made_of_angelic():
    content = load_content(CONTENT_DIR)
    assert gear.relic_problems(content) == []
    assert set(gear.relics(content)) == {"lumenveil", "riftbrand"}
    assert all(r["material"] == "angelic" for r in gear.relics(content).values())


def test_the_check_names_what_is_wrong_with_a_relic():
    content = load_content(CONTENT_DIR)
    content.gear["relics"]["bad"] = {"name": "Bad", "type": "robe", "material": "iron", "goddess": "nobody", "ability_types": ["holy"], "effect": {}}
    lines = " ".join(gear.relic_problems(content))
    for words in ("not a type of weapon", "not a material marked relic", "not a goddess", "not damage types", "needs an effect, a trait and an edict"):
        assert words in lines


# --- one of each, in the pack -----------------------------------------------------------------------------------------------------------------------------

def test_a_relic_is_a_grade_a_piece_of_its_type_called_by_its_name_and_there_is_only_one():
    world, content, hero = _plain_world()
    events = gear.give_relic(world, content, hero.id, "riftbrand")
    item = next(g for g in world.gear.values() if g.relic == "riftbrand")
    assert (item.category, item.material, item.quality, item.owner, item.stowed) == ("longsword", "angelic", "A", hero.id, True)
    assert gear.label(item) == "Riftbrand" and "Riftbrand" in events[0].text
    with pytest.raises(ValueError, match="already in the world"):
        gear.give_relic(world, content, hero.id, "riftbrand")
    with pytest.raises(ValueError, match="no relic"):
        gear.give_relic(world, content, hero.id, "excalibur")


# --- what it does: its own effect and damage types, its type's training ------------------------------------------------------------------------------------

def test_riftbrand_gives_its_own_effect_not_the_longswords():
    world, content, hero = _plain_world()
    gear.give_relic(world, content, hero.id, "riftbrand")
    item = next(g for g in world.gear.values() if g.relic == "riftbrand")
    _wield(world, hero, item)
    assert gear_effect(world, hero, "crit_chance") == pytest.approx(0.08)
    assert gear_effect(world, hero, "crit_damage") == pytest.approx(0.2)
    assert gear_effect(world, hero, "fear_on_hit") == pytest.approx(0.1)
    assert gear.trait_totals(world, hero).get("hit", 0.0) == 0.0   # not the plain longsword's +3% to hit
    bonus = _weapon_bonus(world, hero)
    assert bonus["slashing"] == bonus["void"] > 0 and "radiant" not in bonus
    combatant_of_person(world, hero, "a")   # it builds a fighter


def test_lumenveil_dodges_wards_and_strikes_back():
    world, content, hero = _plain_world()
    gear.give_relic(world, content, hero.id, "lumenveil")
    item = next(g for g in world.gear.values() if g.relic == "lumenveil")
    _wield(world, hero, item)
    assert gear_effect(world, hero, "dodge") >= 0.08 and gear_effect(world, hero, "ward") >= 0.05
    fighter = combatant_of_person(world, hero, "a")
    assert fighter.counters.get("dodge") == pytest.approx(0.5)
    item.stowed = True
    bare = combatant_of_person(world, hero, "a")
    from worldgod.gear import effective_stat
    cfg = content.config["combat"]
    base = cfg["ward_base"] + cfg["ward_per_wis"] * effective_stat(world, hero, "WIS")
    assert base > 1 and fighter.ward - bare.ward == pytest.approx(base * 0.05)   # gear ward is a share of the ward, as "+5% ward" says, not 0.05 points
    item.stowed = False
    assert set(_weapon_bonus(world, hero)) == {"slashing", "radiant"}


def test_a_relic_is_worth_more_than_mythril_of_its_type_and_trained_as_its_type():
    world, content, hero = _plain_world(cls="fighter")
    gear.give_relic(world, content, hero.id, "riftbrand")
    relic = next(g for g in world.gear.values() if g.relic == "riftbrand")
    mythril = gear.make_item(world, hero.region, "longsword", "mythril", "A")
    assert gear.value(world, relic) == pytest.approx(15.0) and gear.value(world, mythril) == pytest.approx(13.5)
    assert gear.proficiency(content, hero, relic) == gear.proficiency(content, hero, mythril)
    assert gear.weapon_matches(content, ["medium_martial"], relic.category)


def test_the_equipment_card_shows_the_relics_trait_goddess_and_edict():
    world, content, hero = _plain_world()
    gear.give_relic(world, content, hero.id, "lumenveil")
    item = next(g for g in world.gear.values() if g.relic == "lumenveil")
    card = equipment.piece(world, content, hero, item)
    assert card["name"] == "Lumenveil" and card["trait"].startswith("+8% dodge")
    assert card["relic"]["goddess"] == world.goddesses["order"].name and card["relic"]["edict"].startswith("Raise this veil")
    plain = gear.make_item(world, hero.region, "war_fan", "iron", "C")
    assert "relic" not in equipment.piece(world, content, hero, plain)


# --- a goddess's material is hers alone -------------------------------------------------------------------------------------------------------------------

def test_no_chest_prize_or_kit_is_made_of_angelic():
    content = load_content(CONTENT_DIR)
    assert not any(m == "angelic" for rank in "FEDCBA" for cats in chests.gear_pool(content, rank).values() for ms in cats.values() for m in ms)
    import random
    assert not any((chests.epic_piece(content, kind, "A", random.Random(i), 1e9) or {"item": {"material": ""}})["item"]["material"] == "angelic" for kind in chests.GEAR_TYPES for i in range(40))
    assert not any(m == "angelic" for _c, m in halls.prize_pool(content, "A"))


# --- a world saved before relics takes them on load -------------------------------------------------------------------------------------------------------

def test_a_world_from_before_relics_adopts_them():
    world, content, hero = _plain_world()
    world.content = copy.deepcopy(world.content)
    world.content.gear.pop("relics", None)
    world.content.config["gear"]["materials"].pop("angelic", None)
    gear.adopt_relics(world, content)
    gear.adopt_relics(world, content)   # idempotent
    assert set(gear.relics(world.content)) == {"lumenveil", "riftbrand"} and gear.relic_material(world.content.config, "angelic")
    gear.give_relic(world, world.content, hero.id, "lumenveil")
