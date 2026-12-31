"""Legacy from reclassing, class tiers and trainers, and the retired masters who train the advanced classes."""
from pathlib import Path

import pytest

from worldgod import legacy, retirees
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content, validate_content
from worldgod.cycle import run_cycle
from worldgod.money import total_coin
from worldgod.progression import change_class
from worldgod.treasury import living_costs, buy_food

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="legacy-test"):
    return build_world(content, seed)


def a_villager(world):
    return next(p for p in world.npcs.values() if p.cls == "villager" and p.faction is None
                and "retired" not in p.tags)


# --- legacy -------------------------------------------------------------------------

def test_a_reclass_into_a_family_adds_a_legacy_level_to_that_family(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "sentinel", 1)  # martial
    assert person.legacy == {"martial": 1}


def test_two_reclasses_in_one_family_make_legacy_level_two(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "sentinel", 1)
    change_class(world, content, person, "brawler", 2)
    assert person.legacy["martial"] == 2


def test_reclasses_in_two_families_make_two_level_one_legacies(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "sentinel", 1)      # martial
    change_class(world, content, person, "arcanist", 2)   # arcane
    assert person.legacy == {"martial": 1, "arcane": 1}


def test_a_labor_class_adds_legacy_to_the_labor_family(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "healer", 1)  # the labor family
    assert person.legacy == {"labor": 1}


def test_legacy_adds_to_attack_in_combat_for_the_current_family(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "sentinel", 1)
    person.legacy = {"martial": 0}
    plain = combatant_of_person(world, person).attack
    person.legacy = {"martial": 2}
    boosted = combatant_of_person(world, person).attack
    assert boosted == pytest.approx(plain * (1 + 2 * content.config["legacy"]["per_level"]))


def test_legacy_is_for_the_family_a_person_is_in_now(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "sentinel", 1)   # martial
    person.legacy = {"martial": 2, "arcane": 5}
    assert legacy.bonus(world, person) == pytest.approx(2 * content.config["legacy"]["per_level"])
    change_class(world, content, person, "arcanist", 2)  # now arcane: the reclass adds one to its 5
    assert legacy.bonus(world, person) == pytest.approx(6 * content.config["legacy"]["per_level"])


def test_legacy_is_kept_when_changing_class(content):
    world = fresh(content)
    person = a_villager(world)
    change_class(world, content, person, "sentinel", 1)
    change_class(world, content, person, "arcanist", 2)
    assert person.legacy["martial"] == 1


# --- tiers: no class waits on a trainer ---------------------------------------------------

def test_no_class_needs_a_trainer_any_more(content):
    assert not hasattr(retirees, "trainer_for")  # a class is taken up at the guild desk (reclass.py) by anyone who qualifies for it


def test_the_guild_trains_a_listed_class_with_no_trainer_alive(content):
    from worldgod import adventuring
    world = fresh(content)
    for p in world.npcs.values():
        p.tags = [t for t in p.tags if t != "trainer"]
    person = a_villager(world)
    person.wealth = 100.0
    guild = next(iter(world.guilds.values()))
    trained = adventuring.train(world, content, guild, [person], 1)
    assert trained == [person] and person.cls in content.config["guild"]["training"]


# --- the retired masters ----------------------------------------------------------------

def test_there_is_a_protected_retiree_per_family_at_level_fifty(content):
    # The count is no longer exactly one per family in the two-faction world (33 are tagged retired), so this checks
    # the intent: every family has a protected retiree at the retirement level, who trains it.
    world = fresh(content)
    retired = [p for p in world.npcs.values() if "retired" in p.tags]
    families = sorted(content.config["retirees"]["classes"])
    trainers = [p for p in retired if "trainer" in p.tags]
    for p in trainers:
        assert p.protected and p.level == content.config["retirees"]["level"]
    assert set(families) <= {content.classes[p.cls]["family"] for p in trainers}


def test_retirees_pay_no_rent_or_tax(content):
    world = fresh(content)
    master = next(p for p in world.npcs.values() if "retired" in p.tags)
    master.wealth = 9.0
    living_costs(world, content)
    assert master.wealth == pytest.approx(9.0)


def test_retirees_are_fed_and_never_go_hungry(content):
    world = fresh(content)
    for p in world.npcs.values():
        p.wealth = 0.0  # everyone is broke: only the retirees should be fed without coin
    buy_food(world, content, 1.0, limit=1000.0)
    retired = {p.id for p in world.npcs.values() if "retired" in p.tags}
    assert not (world.unfed & retired)


def test_a_full_age_with_retirees_and_legacy_keeps_every_ledger(content):
    world = fresh(content, seed="legacy-age")
    for _ in range(40):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


# --- validation ------------------------------------------------------------------------

def test_an_unknown_tier_is_reported(content):
    content.classes["rogue"]["tier"] = "legendary"
    assert any("tier must be" in e for e in validate_content(content))


def test_an_advanced_class_without_a_class_prerequisite_is_reported(content):
    content.classes["bard"]["tier"] = "advanced"
    content.classes["bard"]["prerequisites"] = {}
    assert any("bard" in e and "level reached" in e for e in validate_content(content))


def test_a_hybrid_class_needs_two_classes(content):
    content.classes["bard"]["tier"] = "hybrid"
    content.classes["bard"]["prerequisites"] = {"classes": {"rogue": 3}}
    assert any("hybrid" in e for e in validate_content(content))


# --- a class that names two families (the Sacred Armsman: martial and faith) -------------------------------------------------------------------------------

def test_a_class_names_its_own_families_apart_from_the_ones_it_inherits():
    from worldgod.content import _families
    classes = {"mage": {"family": "arcane"}, "knight": {"family": "martial"},
               "paladin": {"family": "martial", "prerequisites": {"classes": {"mage": 5}}},      # inherits arcane from the class it requires
               "armsman": {"family": ["martial", "faith"]}}
    _families(classes, {})
    assert classes["paladin"]["own_families"] == ["martial"] and classes["paladin"]["families"] == ["martial", "arcane"] and classes["paladin"]["family"] == "martial"
    assert classes["armsman"]["own_families"] == ["martial", "faith"] and classes["armsman"]["family"] == "martial"
    assert classes["knight"]["own_families"] == ["martial"]


def test_a_reclass_into_a_class_of_two_families_adds_a_level_to_each(content):
    world = fresh(content)
    person = a_villager(world)
    assert content.classes["sacred_armsman"]["own_families"] == ["martial", "faith"]
    change_class(world, content, person, "sacred_armsman", 1)
    assert person.legacy == {"martial": 1, "faith": 1}
    change_class(world, content, person, "sentinel", 2)      # a one-family class adds to that family only
    assert person.legacy == {"martial": 2, "faith": 1}


def test_the_bonus_is_the_sum_over_the_classes_own_families(content):
    world = fresh(content)
    person = a_villager(world)
    per = content.config["legacy"]["per_level"]
    person.cls = "sacred_armsman"
    person.legacy = {"martial": 3, "faith": 2, "arcane": 4}      # (arcane is not one of its families)
    assert legacy.levels(world, person) == 5 and legacy.bonus(world, person) == pytest.approx(5 * per)
    person.cls = "sentinel"                                      # a single-family class counts its one family, as it always did
    assert legacy.levels(world, person) == 3 and legacy.bonus(world, person) == pytest.approx(3 * per)
    person.cls = "villager"
    assert legacy.bonus(world, person) == pytest.approx(person.legacy.get(content.classes["villager"]["family"], 0) * per)


def test_a_family_a_class_only_inherits_does_not_count(content):
    world = fresh(content)
    person = a_villager(world)
    person.cls = "sentinel"
    content.classes["sentinel"]["families"] = ["martial", "arcane"]   # (inherited from a class it requires: not its own)
    person.legacy = {"martial": 2, "arcane": 5}
    assert legacy.levels(world, person) == 2
    change_class(world, content, person, "sentinel", 1)
    assert person.legacy == {"martial": 3, "arcane": 5}


def test_a_class_from_content_made_before_the_field_reads_its_one_family(content):
    world = fresh(content)
    person = a_villager(world)
    person.cls = "sentinel"
    content.classes["sentinel"].pop("own_families")
    person.legacy = {"martial": 2, "faith": 9}
    assert legacy.levels(world, person) == 2
