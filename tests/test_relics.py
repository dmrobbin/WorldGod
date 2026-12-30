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
    assert {"lumenveil", "riftbrand"} <= set(gear.relics(content))
    assert all(r["material"] == "angelic" for r in gear.relics(content).values())


# The types a goddess blesses: every weapon type angelic can make, but the off-hand family (a blessed weapon is held in the right hand: no off-hand relics, Daryl 2026-12-30) and the two
# generic original categories (martial_weapon and light_weapon: a plain sword and a plain light weapon, which every real type of their families is more than).
GENERIC = ("martial_weapon", "light_weapon")


def _blessable(content):
    cats = content.config["gear"]["categories"]
    return sorted(c for c, info in cats.items() if info.get("kind") == "weapon" and info.get("slot") == "right_hand" and info.get("family") != "offhand"
                  and c not in GENERIC and gear.can_make(content, "angelic", c))


def test_every_blessable_type_has_exactly_one_relic_and_the_goddesses_have_fourteen_each():
    content = load_content(CONTENT_DIR)
    relics = gear.relics(content)
    types = [r["type"] for r in relics.values()]
    assert sorted(types) == _blessable(content) and len(types) == len(set(types)) == 28, "one relic for each type, none shared"
    assert not any(content.config["gear"]["categories"][t]["family"] == "offhand" or t in GENERIC for t in types)
    sides = {g: [rid for rid, r in relics.items() if r["goddess"] == g] for g in ("order", "chaos")}
    assert set(sum(sides.values(), [])) == set(relics) and len(sides["order"]) == len(sides["chaos"]) == 14
    names = [r["name"] for r in relics.values()]
    assert len(names) == len(set(names)), "every blessed weapon has its own name"
    families = {}
    for r in relics.values():   # either oath has a weapon for every kind of build
        families.setdefault(content.config["gear"]["categories"][r["type"]]["family"], set()).add(r["goddess"])
    assert set(families) == {"light_martial", "medium_martial", "heavy_martial", "polearm", "ranged"} and all(who == {"order", "chaos"} for who in families.values())


def test_every_relic_is_written_in_the_house_style():
    """A trait is a fact line and an edict is her charge to the bearer: neither says "blow" (it is "attack"); each relic adds her element to its type's own damage."""
    import re
    content = load_content(CONTENT_DIR)
    element = {"order": "radiant", "chaos": "void"}
    for rid, r in gear.relics(content).items():
        assert not re.search(r"\bblows?\b", r["trait"] + " " + r["edict"], re.I), rid
        assert not re.search(r"\bits?\b", r["trait"], re.I), rid   # (a trait never says "it" of the weapon)
        assert element[r["goddess"]] in r["ability_types"] and len(r["ability_types"]) == 2, rid
        assert content.config["gear"]["weapon_damage"][r["type"]] in r["ability_types"], rid
        assert 1 <= len(re.findall(r"[.!?](?:\s|$)", r["edict"])) <= 2, f"{rid}: an edict is one or two sentences"


def test_the_check_names_what_is_wrong_with_a_relic():
    content = load_content(CONTENT_DIR)
    content.gear["relics"]["bad"] = {"name": "Bad", "type": "robe", "material": "iron", "goddess": "nobody", "ability_types": ["holy"], "effect": {}}
    lines = " ".join(gear.relic_problems(content))
    for words in ("not a type of weapon", "not a material marked relic", "not a goddess", "not damage types", "needs an effect, a trait and an edict"):
        assert words in lines


def test_the_check_names_an_effect_key_no_fight_reads():
    content = load_content(CONTENT_DIR)
    content.gear["relics"]["lumenveil"]["effect"] = {"dodge": 0.08, "crit_chanse": 0.1, "mana": 5}
    lines = gear.relic_problems(content)
    assert lines == ["gear.yaml relic lumenveil: effect names ['crit_chanse', 'mana'], which no fight reads"]


def test_every_effect_key_of_every_shipped_type_and_relic_is_one_a_fight_reads():
    """The guard that the allowed set (combat.gear_effect_keys) is not missing a reader: the types already work in play, so a key rejected here is one the set lacks."""
    from worldgod.combat import gear_effect_keys
    content = load_content(CONTENT_DIR)
    read = gear_effect_keys()
    for cid, info in content.config["gear"]["categories"].items():
        assert set(info.get("effect") or {}) <= read, f"{cid}: {sorted(set(info.get('effect') or {}) - read)}"
    for rid, r in gear.relics(content).items():
        assert set(r["effect"]) <= read, rid
    assert gear.relic_problems(content) == []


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
    assert card["name"] == "Lumenveil" and card["trait"] == "+8% dodge; +5% ward; strikes back at an attack you dodge, for half a basic attack"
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
    assert set(gear.relics(world.content)) == set(gear.relics(content)) and gear.relic_material(world.content.config, "angelic")
    gear.give_relic(world, world.content, hero.id, "lumenveil")
