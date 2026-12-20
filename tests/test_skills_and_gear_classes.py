from pathlib import Path
import random

import pytest

from worldgod.battle import strength
from worldgod.content import build_world, load_content
from worldgod.gear import equip, forge, make_item, proficiency, worn
from worldgod.mana import max_mana, pool, regenerate, reserved
from worldgod.relations import pair_key
from worldgod.rules import apply_effects, requirements_met
from worldgod.skills import learn, learnable, update_passives

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def add_test_person(world, content, pid, cls):
    """Stand-in for a named person the two-faction world no longer has: the first plain villager, given the class."""
    from worldgod.character import initialise
    person = next(n for n in world.npcs.values() if n.cls == "villager" and n.faction is None and "retired" not in n.tags)
    del world.npcs[person.id]
    person.id, person.name, person.cls = pid, pid.capitalize(), cls
    initialise(person, content.classes[cls], world, content, 20)
    for stat in person.stats:  # as strong to the skills' stat minimums, as the other stand-ins are
        person.stats[stat] = 30.0
    world.npcs[pid] = person
    return person


def fresh(content, seed="skills-test"):
    world = build_world(content, seed)
    oriel = add_test_person(world, content, "oriel", "conjurer")  # a mage, with a staff in hand
    oriel.faction = "crown"  # a Crown mage, so brood creatures are its enemies
    oriel.stats["INT"] = 60.0  # a caster's pool is far larger than a martial class's
    make_item(world, "capital", "staff", "gems", "D", owner="oriel")
    add_test_person(world, content, "sable", "duelist")  # a duelist
    add_test_person(world, content, "kell", "villager")  # an ordinary enemy to aim at
    return world


def drop_worn(world, person_id):
    for item in world.gear.values():
        if item.owner == person_id:
            item.owner = None


# --- skills unlock by class and level --------------------------------------------

def test_a_skill_needs_its_class_and_its_level_and_no_stat(content):
    world = fresh(content)
    edda = world.npcs["edda"]  # a sentinel
    spec = content.skills["shield_wall_drill"]
    assert "requires" not in spec  # no skill asks for a stat (Daryl, 2026-12-05)
    edda.stats.update({stat: 1.0 for stat in edda.stats})  # the weakest person there is
    edda.level = spec["level"] - 1
    assert not learnable(content, edda, "shield_wall_drill")
    edda.level = spec["level"]
    assert learnable(content, edda, "shield_wall_drill")


def test_no_skill_and_no_class_in_the_content_asks_for_a_stat(content):
    assert not [sid for sid, spec in content.skills.items() if "requires" in spec]
    assert not [cid for cid, spec in content.classes.items() if "stats" in (spec.get("prerequisites") or {})]


def test_a_skill_is_never_offered_to_another_class(content):
    world = fresh(content)
    sable = world.npcs["sable"]
    sable.stats.update({"STR": 99, "CON": 99})
    sable.level = 20
    assert "shield_wall_drill" not in learn(world, sable, content)


def test_levelling_up_teaches_a_skill_once(content):
    world = fresh(content)
    sable = world.npcs["sable"]
    sable.skills = []        # as if she had not yet learned anything in her class
    sable.level = 10
    sable.stats["DEX"] = 20
    first = learn(world, sable, content)
    assert "duellists_poise" in first
    assert learn(world, sable, content) == []


# --- mana ------------------------------------------------------------------------

def test_a_caster_has_a_much_larger_pool_than_a_martial_class(content):
    world = fresh(content)
    oriel, edda = world.npcs["oriel"], world.npcs["edda"]
    assert max_mana(content, oriel) > 3 * max_mana(content, edda)


def test_mana_regenerates_up_to_the_pool(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    edda.mp = 0
    regenerate(world, content)
    assert edda.mp == pytest.approx(min(content.config["mana"]["regen"], pool(world, edda)))
    for _ in range(50):
        regenerate(world, content)
    assert edda.mp == pytest.approx(pool(world, edda))


def test_a_reserved_passive_takes_its_mana_off_the_pool_until_switched_off(content):
    # Arcane Weave is a passive that needs a focus (a staff) in hand, and reserves its mana while it is on.
    world = fresh(content)
    oriel = world.npcs["oriel"]  # wears a staff
    oriel.skills.append("arcane_weave")
    before = pool(world, oriel)
    update_passives(world, content, 1)
    assert "arcane_weave" in oriel.active_skills
    switched_on = pool(world, oriel)
    assert switched_on <= before - content.skills["arcane_weave"]["mp"] + 1e-6  # at least its mana is reserved
    drop_worn(world, "oriel")  # without a focus it switches off, and its mana is freed
    update_passives(world, content, 2)
    assert "arcane_weave" not in oriel.active_skills
    assert pool(world, oriel) > switched_on


def test_a_free_passive_reserves_nothing(content):
    world = fresh(content)
    sable = world.npcs["sable"]  # a duellist
    sable.skills.append("duellists_poise")  # a passive with no mana cost
    update_passives(world, content, 1)
    assert "duellists_poise" in sable.active_skills
    assert reserved(world, sable) == 0


def test_a_passive_that_cannot_be_afforded_stays_off(content):
    content.config["mana"]["base"] = 0       # a pool too small to reserve the weave's 2 mana
    world = fresh(content)
    oriel = world.npcs["oriel"]
    oriel.skills.append("arcane_weave")
    oriel.stats["INT"] = 1
    update_passives(world, content, 1)
    assert "arcane_weave" not in oriel.active_skills


def test_using_an_active_skill_spends_its_mana(content):
    world = fresh(content)
    oriel = world.npcs["oriel"]
    oriel.skills.append("discord_chord")  # the bolt is the conjurer's; Oriel is given it here to test the action
    oriel.mp = 10
    target = world.npcs["kell"]
    target.faction = "brood"  # an enemy of the crown
    target.region = world.npcs["oriel"].region    # in the mage's own region...
    world.relations[pair_key("crown", "brood")] = -50  # ...and an enemy
    from worldgod import locations  # ...and, since a CPU deals with an enemy only in its own settlement (G10), standing with it in the square
    site = next(s for s in sorted(world.sites.values(), key=lambda s: s.id) if s.kind == "settlement" and world.zones[s.zone].region == oriel.region)
    for person in (oriel, target):
        locations.put_here(world, person, site.id, locations.first_place(world, site, "square"))
    assert requirements_met(content.actions["discord_chord"], oriel, world, target.id) is None
    apply_effects(content.actions["discord_chord"], oriel, target.id, world, random.Random(0))
    assert oriel.mp == pytest.approx(10 - content.actions["discord_chord"]["effects"]["spend_mp"])


def test_an_active_skill_needs_the_mana_and_the_skill(content):
    world = fresh(content)
    oriel = world.npcs["oriel"]
    oriel.skills.append("discord_chord")  # the bolt is the conjurer's; Oriel is given it here to test the action
    oriel.mp = 0
    assert requirements_met(content.actions["discord_chord"], oriel, world, "kell") == "not enough mana"
    world.npcs["edda"].mp = 99
    assert requirements_met(content.actions["discord_chord"], world.npcs["edda"], world, "kell") == \
        "does not know that skill"


# --- slots and proficiency -----------------------------------------------------

def test_a_guard_wears_weapon_and_armour_in_their_slots(content):
    world = fresh(content)
    assert worn(world, "edda", "right_hand").category == "martial_weapon"
    assert worn(world, "edda", "torso").category == "heavy_armour"
    assert worn(world, "edda", "left_hand").category == "shield"


def test_a_mage_cannot_wear_heavy_armour(content):
    world = fresh(content)
    drop_worn(world, "oriel")
    make_item(world, "marrow", "heavy_armour", "iron", "A")
    equip(world, world.npcs["oriel"])
    torso = worn(world, "oriel", "torso")
    assert torso is None or torso.category != "heavy_armour", "a mage's class forbids heavy armour"


def test_an_unskilled_wearer_gets_less_from_gear(content):
    world = fresh(content)
    robe = make_item(world, "marrow", "robe", "wool", "D", owner="edda")  # a guard is trained in heavy armour, and so in the lighter weights too
    armoured = make_item(world, "marrow", "heavy_armour", "iron", "D", owner="edda")
    assert proficiency(content, world.npcs["edda"], robe) == 1.0
    assert proficiency(content, world.npcs["edda"], armoured) == 1.0
    assert proficiency(content, world.npcs["oriel"], make_item(world, "marrow", "heavy_armour", "iron", "D", owner="oriel")) == content.config["gear"]["unskilled_armour"]  # a mage in plate: unskilled


def test_a_mage_is_proficient_with_a_staff_and_gets_full_value(content):
    world = fresh(content)
    staff = make_item(world, "marrow", "staff", "gems", "D")
    assert proficiency(content, world.npcs["oriel"], staff) == 1.0


def test_a_person_takes_up_the_slots_their_class_needs(content):
    world = fresh(content)
    osric = world.npcs["osric"]
    drop_worn(world, "osric")
    make_item(world, "capital", "martial_weapon", "iron", "A")
    make_item(world, "capital", "heavy_armour", "iron", "A")
    taken = equip(world, osric)
    assert {g.slot for g in taken} >= {"right_hand", "torso"}


# --- crafting for casters -------------------------------------------------------

def test_an_artificer_makes_a_staff_that_goes_in_the_right_hand(content):
    world = fresh(content)
    ilse = world.npcs["ilse"]
    world.regions["ashford"].stock.update({"gems": 4.0, "lumber": 4.0})
    assert requirements_met(content.actions["craft_staff"], ilse, world) is None
    apply_effects(content.actions["craft_staff"], ilse, None, world, random.Random(1))
    staff = [g for g in world.gear.values() if g.category == "staff"][-1]
    assert staff.slot == "right_hand" and staff.kind == "focus" and staff.owner is None


def test_a_staff_needs_a_skilled_enough_maker(content):
    world = fresh(content)
    ilse = world.npcs["ilse"]
    ilse.level = 2
    world.regions["ashford"].stock.update({"gems": 4.0, "lumber": 4.0})
    assert requirements_met(content.actions["craft_staff"], ilse, world) == \
        "not skilled enough to work this metal"


def test_an_orb_needs_mythril(content):
    world = fresh(content)
    ilse = world.npcs["ilse"]
    ilse.level = 20  # orbs need a level 14 smith
    for region in world.regions.values():  # materials are pooled realm-wide, so clear mythril everywhere
        region.stock["mythril"] = 0.0
    world.regions["ashford"].stock.update({"gems": 4.0, "lumber": 4.0})
    assert requirements_met(content.actions["craft_orb"], ilse, world) == "the realm has no mythril to spare"


# --- skills in battle -------------------------------------------------------------

def test_a_switched_on_passive_adds_to_strength(content):
    world = fresh(content)
    oriel = world.npcs["oriel"]
    oriel.skills.append("focused_mind")  # a free arcane passive: strength 0.05
    before = strength(world, oriel)
    update_passives(world, content, 1)
    assert "focused_mind" in oriel.active_skills
    assert strength(world, oriel) > before


def test_a_line_holder_adds_for_each_other_defender_who_has_it(content):
    world = fresh(content)
    side = []
    for pid in ("edda", "osric"):
        person = world.npcs[pid]
        person.skills.append("line_holder")
        person.active_skills.append("line_holder")
        side.append(person)
    edda, osric = side
    per_ally = content.skills["line_holder"]["effect"]["per_ally"]
    alone = strength(world, edda, "defence", [edda])
    together = strength(world, edda, "defence", side)
    # with one other shield-wall defender beside her, her strength rises by per_ally times her power
    assert together - alone == pytest.approx(per_ally * edda.power)


def test_a_full_age_with_skills_and_classes_stays_consistent(content):
    from worldgod.cycle import run_cycle
    world = fresh(content, "skills-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert all(p.mp <= max_mana(content, p, world) + 1e-6 for p in world.npcs.values())  # the real pool, gear included
