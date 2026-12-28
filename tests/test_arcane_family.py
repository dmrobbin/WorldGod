"""The arcane family: its shared skills, upgrades that replace their base, choices that give one option, the epic
archmage that needs Battle Channel, and adventurers who start in the family (sometimes as a noble, with a purse)."""
import random
from pathlib import Path

import pytest

from worldgod import recruitment
from worldgod.character import initialise
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content, validate_content
from worldgod.cycle import run_cycle
from worldgod.money import total_coin
from worldgod.progression import change_class, prerequisites_met
from worldgod.skills import learn, replaced, skill_actions

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
ARCANE_CLASSES = ("arcanist", "arcanist", "spellbinder", "warlock", "spellblade", "archmage")


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="arcane-test"):
    return build_world(content, seed)


def strong(world, content, cls, level=40):
    """A person of the class at the level, with every stat high enough for its skills."""
    p = next(n for n in world.npcs.values() if n.cls == "villager" and n.faction is None
             and "retired" not in n.tags)
    p.cls = cls
    initialise(p, content.classes[cls], world, content, level)
    for stat in p.stats:
        p.stats[stat] = 30.0
    p.skills = []
    learn(world, p, content)
    return p


# --- the shared family and the split ---------------------------------------------------------

@pytest.mark.parametrize("cls", ARCANE_CLASSES)
def test_an_arcane_class_learns_about_two_thirds_from_the_family(content, cls):
    world = fresh(content)
    p = strong(world, content, cls, level=70 if cls == "archmage" else 40)  # archmage's last own skill is at 68
    shared = [s for s in p.skills if content.skills[s].get("family") == "arcane" and not content.skills[s].get("class")]
    own = [s for s in p.skills if content.skills[s].get("class") == cls]
    assert len(own) >= 5
    assert abs(len(shared) / (len(shared) + len(own)) - 2 / 3) <= 0.1


def test_the_family_skills_are_the_same_for_every_arcane_class(content):
    world = fresh(content)
    shared_sets = []
    for cls in ("arcanist", "arcanist", "spellbinder"):
        p = strong(world, content, cls, level=70 if cls == "archmage" else 40)  # archmage's last skill is at 68
        shared_sets.append({s for s in p.skills if content.skills[s].get("family") == "arcane"
                            and not content.skills[s].get("class")})
    assert shared_sets[0] == shared_sets[1] == shared_sets[2]


def test_the_curve_has_core_skills_at_one_and_eleven(content):
    core = sorted(content.skills[s]["level"] for s, v in content.skills.items()
                  if v.get("family") == "arcane" and v.get("role") == "core" and not v.get("class"))
    assert core[0] == 1 and 11 in core



def upgrade_pair(content, kind):
    """An upgrade and the base it replaces, of the given kind (passive or active), found in the content itself.
    Returns the class that can learn it: its own class, or a class of its family."""
    for sid, s in content.skills.items():
        if s.get("upgrade_of") and s.get("kind") == kind and content.skills[s["upgrade_of"]].get("kind") == kind:
            cls = s.get("class") or next((c for c, v in content.classes.items() if s.get("family") in (v.get("families") or [])), None)
            if cls:
                return sid, s["upgrade_of"], cls
    raise AssertionError(f"no {kind} upgrade in the content")


def choice_slot(content):
    """A real choice in the content: two passives, and a choice of one of them closes the other (G14 T13: the Spellblade's went with its rebuild; the Troubadour's is the one that is left)."""
    slots = {}
    for s, v in content.skills.items():
        if v.get("choice"):
            slots.setdefault(v["choice"], []).append((s, v["class"]))
    slot = sorted(slots)[0]
    options = slots[slot]
    assert len(options) == 2
    return slot, options


# --- upgrades replace their base --------------------------------------------------------------


def test_an_upgrade_replaces_its_base_passive(content):
    up, base, cls = upgrade_pair(content, "passive")
    world = fresh(content)
    p = strong(world, content, cls)
    p.skills = [base, up]
    assert base in replaced(content, p)  # so only the upgrade's effect counts


def test_an_upgraded_active_gives_only_its_upgrades_action(content):
    """The rebuilt trees (G14) have no active upgrade left, so the test builds a stub one: a second active of the same class, marked as the upgrade of the first."""
    import copy
    content = copy.deepcopy(content)
    cls = "fighter"
    base, other = [sid for sid, s in content.skills.items() if s.get("class") == cls and s.get("kind") == "active" and s.get("action")][:2]
    content.skills[other]["upgrade_of"] = base
    world = fresh(content)
    p = strong(world, content, cls)
    p.skills = [base, other]
    actions = skill_actions(p, content)
    assert content.skills[other]["action"] in actions and content.skills[base]["action"] not in actions


def test_an_upgrade_cannot_be_learned_without_its_base(content):
    from worldgod.skills import learnable
    up, base, cls = upgrade_pair(content, "passive")
    world = fresh(content)
    p = strong(world, content, cls)
    p.skills = []
    assert not learnable(content, p, up, world)  # its base is not known yet


# --- choices: one option of several ----------------------------------------------------------

def test_a_choice_slot_gives_exactly_one_option(content):
    slot, options = choice_slot(content)
    world = fresh(content)
    p = strong(world, content, options[0][1], level=40)
    learn(world, p, content)
    picked = [s for s in p.skills if content.skills[s].get("choice") == slot]
    assert len(picked) == 1



def test_the_archmage_is_an_epic_noble(content):
    assert content.classes["archmage"]["tier"] == "epic"
    assert content.classes["archmage"]["caste"] == "combat"


def test_an_archmage_needs_to_have_reached_its_level_as_any_element_mage(content):
    need = content.classes["archmage"]["prerequisites_any"]   # (G14 T13: any one of the three element mages at 25)
    assert set(need) == {"fire_mage", "ice_mage", "lightning_mage"} and set(need.values()) == {25}
    world = fresh(content)
    p = strong(world, content, "arcanist", level=40)  # now an arcanist, so the mage level must come from history
    for mage in need:
        p.class_history = {mage: 24}
        assert prerequisites_met(world, p, "archmage") is not None  # one level short
        p.class_history = {mage: 25}
        assert prerequisites_met(world, p, "archmage") is None
    p.class_history = {"fire_mage": 20, "ice_mage": 20, "lightning_mage": 20}
    assert prerequisites_met(world, p, "archmage") is not None  # the levels of the three do not add up


def test_a_skill_is_kept_when_a_person_changes_class(content):
    world = fresh(content)
    p = strong(world, content, "spellblade", level=30)
    assert "spellblade_spell_book" in p.skills
    change_class(world, content, p, "arcanist", 1)
    assert "spellblade_spell_book" in p.skills  # G13: every skill is kept (a core one keeps working, a specialty is greyed out)


def test_the_archmage_has_a_core_passive_and_an_epic_skill(content):
    core = [s for s, v in content.skills.items() if v.get("class") == "archmage" and v.get("role") == "core" and v.get("kind") == "passive" and v.get("level") == 1]
    epic = [s for s, v in content.skills.items() if v.get("class") == "archmage" and v.get("level") == 100 and v.get("kind") == "active"]   # (T13: Unmaking)
    assert core and epic


# --- the firebolt gate and the warlock ----------------------------------------------------------

def test_a_warlock_needs_to_have_reached_its_level_as_a_conjurer(content):
    need = content.classes["warlock"]["prerequisites"]["classes"]["arcanist"]
    world = fresh(content)
    p = strong(world, content, "arcanist", level=20)
    p.cls = "warlock"
    p.class_history = {"arcanist": need - 1}
    assert prerequisites_met(world, p, "warlock") is not None  # one level short as an arcanist
    p.class_history = {"arcanist": need}
    assert prerequisites_met(world, p, "warlock") is None


# --- adventurers start in the family, and some are nobles ----------------------------------

def test_new_adventurers_start_as_martial_arcane_or_faith_classes(content):
    world = fresh(content)
    for k in range(40):
        person = recruitment.new_adventurer(world, content, 1, k)
        if "noble" not in person.tags:
            assert content.classes[person.cls]["family"] in ("martial", "arcane", "faith")


def test_a_noble_adventurer_is_paid_from_the_realms_treasury_and_coin_is_not_made(content):
    content.config["adventurers"]["noble_chance"] = 1.0  # every new adventurer is a noble
    world = fresh(content)
    owner = world.factions[world.regions["capital"].owner]
    owner.treasury = 500.0
    minted = world.coin_minted
    total = total_coin(world)
    person = recruitment.new_adventurer(world, content, 2, 0)
    assert "noble" in person.tags and person.cls == content.config["adventurers"]["noble_class"]
    assert owner.treasury == pytest.approx(500.0 - content.config["adventurers"]["noble_purse"])
    assert world.coin_minted == pytest.approx(minted)
    assert total_coin(world) == pytest.approx(total)


def test_a_full_age_with_the_arcane_family_keeps_every_ledger(content):
    world = fresh(content, seed="arcane-age")
    for _ in range(40):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


# --- the content is valid, and the choice and upgrade rules are enforced -----------------------

def test_the_arcane_content_is_valid(content):
    assert validate_content(content) == []


def test_an_upgrade_of_a_missing_skill_is_reported(content):
    content.skills["spell_precision"]["upgrade_of"] = "no_such_skill"
    assert any("no_such_skill" in e for e in validate_content(content))


def test_a_choice_before_level_twenty_is_reported(content):
    slot, options = choice_slot(content)
    option = options[0][0]
    content.skills[option]["level"] = 12
    assert any(option in e and "level 20" in e for e in validate_content(content))


# --- elemental mages: a passive boosts its own element, and an upgrade replaces its base spell ----------

def test_an_element_passive_boosts_only_its_element(content):
    from worldgod.combat import DAMAGE_TYPES, combatant_of_person
    el, sid = next((k, s) for s, v in content.skills.items() if v.get("kind") == "passive" and v.get("class")
                   for k in (v.get("effect") or {}) if k in DAMAGE_TYPES or k.removesuffix("_bonus") in DAMAGE_TYPES)   # (G14 T14: the rebuilt trees write `void_bonus`)
    el = el.removesuffix("_bonus") if el not in DAMAGE_TYPES else el
    world = fresh(content)
    p = strong(world, content, content.skills[sid]["class"])
    p.skills = [sid]
    p.active_skills = [sid]  # a passive counts only while switched on
    boost = combatant_of_person(world, p).boost
    effect = content.skills[sid]["effect"]
    assert boost[el] == pytest.approx(effect.get(el, effect.get(el + "_bonus")))
    other = next(t for t in DAMAGE_TYPES if t != el)
    assert boost[other] == 0.0


def test_an_upgraded_skill_replaces_the_base_skill(content):
    world = fresh(content)
    p = strong(world, content, "arcanist", level=10)
    p.skills = ["attunement", "attunement_ii"]
    assert "attunement" in replaced(content, p)  # the base no longer applies once its upgrade is learned

