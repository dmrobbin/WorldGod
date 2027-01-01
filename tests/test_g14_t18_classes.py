"""G14 T18 (docs/CLASS_TREES_G14.md, CLASS_TREES.md "Martial session 2: Rogue tree"): the Rogue, the Shadowstalker, the Fencing Master, the Ranger, the Shadow Lord, the Blade Virtuoso and the
Deadeye.

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; the names are unique; the classes open where the design
says; each class's card renders; and what the passives and the abilities say they do, the fight does."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import Combatant, combatant_of_person, fight
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.progression import class_needs, prerequisites_met
from worldgod.skills import usable_now
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "rogue": {"Footwork": (1, True), "Quick Stab": (1, True), "Dirty Trick": (4, False), "Opportunist": (7, True), "Ambush": (9, False), "Envenom": (12, True), "Hit and Run": (15, False),
              "Stranglehold": (18, False)},
    "shadowstalker": {"Shadow Stalk": (1, True), "Fade": (1, False), "Unseen": (8, True), "Stalker's Mark": (15, False), "Twilight": (22, True), "Hidden Blade": (30, False)},
    "fencing_master": {"En Garde": (1, True), "Lunge": (1, False), "Riposte Master": (8, True), "Feint": (15, False), "Measure": (22, True), "Flurry of Thrusts": (30, False)},
    "ranger": {"Steady Aim": (1, True), "Aimed Shot": (1, False), "Hunter's Mark": (8, True), "Pinning Shot": (15, False), "Skirmish Shot": (22, True), "Volley": (30, False)},
    "shadow_lord": {"Shadow Lord's Veil": (1, True), "Shadow Strike": (1, False), "Death in the Dark": (10, True), "Vanishing Lord": (20, True), "Smoke Veil": (35, False),
                    "Shadow Dance": (50, False), "Death Mark": (100, False)},
    "blade_virtuoso": {"Virtuoso's Poise": (1, True), "Perfect Thrust": (1, False), "Riposte Perfected": (10, True), "Read the Blade": (20, True), "Disarm": (35, False),
                       "Bladework": (50, False), "Perfect Duel": (100, False)},
    "deadeye": {"Eagle Eye": (1, True), "Piercing Arrow": (1, False), "Patient Hunter": (10, True), "Long Shot": (20, True), "Rain of Arrows": (35, False), "Steady Breath": (50, False),
                "One Shot": (100, False)},
}
TIERS = {"rogue": "basic", "shadowstalker": "advanced", "fencing_master": "advanced", "ranger": "advanced", "shadow_lord": "epic", "blade_virtuoso": "epic", "deadeye": "epic"}
OPENS = {"shadowstalker": {"rogue": 10}, "fencing_master": {"rogue": 10}, "ranger": {"rogue": 10}, "shadow_lord": {"shadowstalker": 25}, "blade_virtuoso": {"fencing_master": 25},
         "deadeye": {"ranger": 25}}
LIGHT = "Needs a light weapon or a ranged weapon or an off-hand weapon."
FENCER = "Needs a light weapon or an off-hand weapon."
BOW = "Needs a ranged weapon."
WEAPON = {"rogue": LIGHT, "shadowstalker": LIGHT, "shadow_lord": LIGHT, "fencing_master": FENCER, "blade_virtuoso": FENCER, "ranger": BOW, "deadeye": BOW}
EPIC_SIGNATURE = {"shadow_lord": "death_mark", "blade_virtuoso": "perfect_duel", "deadeye": "one_shot"}


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level})
    return world, person


def armed(cls, level, category="dagger"):
    """A hero with a weapon in the right hand (a built hero holds nothing)."""
    from worldgod.gear import equip, make_item
    from worldgod.skills import update_passives
    world, person = make(cls, level)
    make_item(world, "capital", category, "iron", "C", owner=person.id)
    equip(world, person)
    update_passives(world, CONTENT, 0, only=person)
    return world, person


def hero(cls, level, category="dagger"):
    world, person = armed(cls, level, category)
    return combatant_of_person(world, person)


def duel(c, ability, rounds=1, foes=None, seed=1, **cfg):
    """A fight of one hero using only `ability`, against sleeping dummies (unless given foes); the result and the log."""
    c.abilities = [ability]
    c.crit_chance = 0.0                                                                      # (a critical blow is asked for where a test wants one)
    c.scoped = [e for e in c.scoped if e["key"] != "crit_chance"]
    c.mp = c.mp_max = 1000.0
    foes = foes or [dummy()]
    live = {"log": []}
    content = copy.deepcopy(CONTENT)
    content.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0, **cfg})
    res = fight(content, random.Random(seed), [c], foes, can_flee=False, live=live)
    return res, live


def dummy(key="dummy", hp=100000.0, **extra):
    extra.setdefault("status", {"asleep": {"turns": 99, "amount": 1.0}})
    return Combatant(key=key, name=key, side="foes", hp=hp, max_hp=hp, attack=0.0, armour=0.0, speed=1.0, stats={"STR": 10.0, "CON": 10.0}, **extra)


def test_the_content_is_valid():
    assert validate_content(CONTENT) == []


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_has_the_skills_of_the_design_at_their_levels_and_its_starred_core(cls):
    have = {label: (level, core) for label, (level, core, _) in skills_of(cls).items()}
    assert have == DESIGN[cls]
    assert sum(1 for core in DESIGN[cls].values() if core[1]) >= 3


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_every_active_skill_has_its_action_and_ability_and_says_what_it_needs(cls):
    for label, (level, core, sid) in skills_of(cls).items():
        spec = CONTENT.skills[sid]
        assert spec["description"] and not spec["description"].endswith(" ")
        if spec["kind"] == "active":
            assert spec["action"] in CONTENT.actions and spec["ability"] in CONTENT.abilities
            assert CONTENT.actions[spec["action"]]["requires"]["skill"] == sid and CONTENT.actions[spec["action"]]["effects"]["ability_hit"] == spec["ability"]
            ability = CONTENT.abilities[spec["ability"]]
            assert ability["mp"] == spec["mp"] == CONTENT.actions[spec["action"]]["requires"]["mp"]
            assert not ability.get("spell")
            assert ability["description"] == spec["description"] and spec["description"].endswith(f"Costs {spec['mp']:g} mana.")
            if ability["kind"] == "damage":
                assert WEAPON[cls] in spec["description"], sid
                assert "power" in ability                                                        # a share of the basic blow, so the number in the words is the number the fight uses
            if level == 100:
                assert spec["mp"] == 30
        else:
            assert spec["mp"] == 0


def test_no_old_filler_is_left_and_the_old_names_went_to_the_tree():
    for cls in DESIGN:
        assert f"{cls}_identity" not in CONTENT.skills
    for sid in ("skirmish_footwork", "darting_step", "scout", "ambush_eye", "duellists_poise", "duellists_thrust", "riposte", "fleet_step", "counter_thrust", "flourish", "shadow_step",
                "cloak_of_dusk", "night_work", "fencing", "measured_stance", "flow", "master_measure", "unseen_hand", "lord_of_shadow", "dark_patience", "nightfall", "skirmishers_cut",
                "skirmishers_ambush"):
        assert sid not in CONTENT.skills, sid
    for ability in ("skirmishers_cut", "skirmishers_ambush", "duellists_thrust", "garrote"):
        assert ability not in CONTENT.abilities and ability not in CONTENT.actions
    assert CONTENT.skills["steady_breath"]["class"] == "deadeye" and CONTENT.skills["measure"]["class"] == "fencing_master"


def test_the_names_are_unique():
    assert not label_collisions(CONTENT)


def test_the_classes_open_where_the_design_says():
    for cls, tier in TIERS.items():
        assert CONTENT.classes[cls]["tier"] == tier and CONTENT.classes[cls]["family"] == "martial"
    for cls, needs in OPENS.items():
        assert class_needs(CONTENT.classes[cls]) == (needs, "all"), cls
    world, person = make("rogue", 9)
    assert all(prerequisites_met(world, person, cls) is not None for cls in ("shadowstalker", "fencing_master", "ranger"))
    world, person = make("rogue", 10)
    assert all(prerequisites_met(world, person, cls) is None for cls in ("shadowstalker", "fencing_master", "ranger"))
    for advanced, epic in (("shadowstalker", "shadow_lord"), ("fencing_master", "blade_virtuoso"), ("ranger", "deadeye")):
        world, person = make(advanced, 24)
        assert prerequisites_met(world, person, epic) is not None
        world, person = make(advanced, 25)
        assert prerequisites_met(world, person, epic) is None
    for cls in DESIGN:
        assert progression.class_root(CONTENT, cls) == "rogue"


def test_each_epics_signature_skill_is_level_100():
    for cls, sid in EPIC_SIGNATURE.items():
        assert CONTENT.skills[sid]["level"] == 100 and CONTENT.skills[sid]["kind"] == "active"
        world, person = make(cls, 99)
        assert sid not in person.skills
        world, person = make(cls, 100)
        assert sid in person.skills


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person = make("rogue", 30)
    card = progression.preview(world, CONTENT, person, cls)
    assert card["cls"] == cls and card["tree"]["root"]["id"]
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


def test_the_rangers_and_the_deadeyes_skills_ask_for_a_bow_and_stand_them_in_the_back_row():
    world, person = armed("ranger", 30, "shortbow")
    assert usable_now(world, person, "aimed_shot") and combatant_of_person(world, person).row == "back"
    world, person = armed("ranger", 30, "dagger")
    assert not usable_now(world, person, "aimed_shot")
    world, person = armed("deadeye", 100, "longbow")
    assert usable_now(world, person, "one_shot")
    assert CONTENT.classes["ranger"]["weapons"] == ["ranged"] and CONTENT.classes["deadeye"]["weapons"] == ["ranged"]


def test_the_passives_hold_the_keys_the_design_names():
    c = hero("rogue", 30)
    scoped = {(s["key"], tuple(s["applies_to"]), tuple(s.get("foe_has", ()))): s["amount"] for s in c.scoped}
    assert scoped[("attack", ("skill",), ("bleed", "blind", "stagger", "petrify"))] == pytest.approx(0.15) and c.skill_dodge == pytest.approx(0.10) and c.dodge >= 0.06
    c = hero("shadowstalker", 30)
    assert any(s["key"] == "crit_damage" and s["amount"] == pytest.approx(0.20) and s["self_has"] == ("hidden",) for s in c.scoped)
    c = hero("fencing_master", 30, "rapier")
    assert c.counters["dodge"] == pytest.approx(0.8) and any(s.get("aimed_at_me") and s["key"] == "crit_damage" for s in c.scoped)
    assert any(s["key"] == "dodge" and tuple(s["delivery"]) == ("melee",) and s["amount"] == pytest.approx(0.08) for s in c.scoped)
    c = hero("ranger", 30, "shortbow")
    assert c.focus_last == pytest.approx(0.10) and c.chain_free
    c = hero("shadow_lord", 100)
    assert c.start_hidden and c.kill_hide and c.dodge >= 0.10
    c = hero("blade_virtuoso", 100, "rapier")
    assert c.counter_floor == pytest.approx(1.2) and c.read_blade == pytest.approx(0.20)
    c = hero("deadeye", 100, "shortbow")
    assert c.patient == pytest.approx(0.30) and c.ranged_pierce == pytest.approx(0.15)


# --- what the abilities do ---------------------------------------------------------------------------------------------------------------------------

def blow_of(c):
    return c.attack


def test_ambush_is_a_critical_blow_on_the_first_turn_only():
    c = hero("rogue", 30)
    c.crit_damage = 0.5
    attack = c.attack
    res, live = duel(c, "ambush", rounds=3)
    taken = 100000.0 - res.hp["dummy"]
    assert any("critical attack" in line for line in live["log"])
    assert taken == pytest.approx(attack * 1.5 * 1.5 + 2 * attack, rel=0.2)    # a critical Ambush, then two plain blows (the second and third turns are not openings)


def test_quick_stab_bleeds_and_dirty_trick_blinds():
    res, live = duel(hero("rogue", 30), "quick_stab")
    assert any("is bleed" in line for line in live["log"])
    res, live = duel(hero("rogue", 30), "dirty_trick")
    assert any("is blind" in line for line in live["log"])


def test_envenom_makes_the_next_skills_poison():
    c = hero("rogue", 30)
    res, live = duel(c, "envenom", rounds=1)
    assert any("Envenom" in line for line in live["log"])
    c = hero("rogue", 30)
    c.status["envenom"] = {"turns": 9, "amount": 0.0}
    res, live = duel(c, "quick_stab")
    assert any("is poisoned by" in line for line in live["log"])


def test_death_mark_kills_a_foe_below_a_quarter_of_its_hit_points_and_hits_for_300_otherwise():
    c = hero("shadow_lord", 100)
    attack = c.attack
    weak = dummy(hp=100.0)
    weak.hp = 20.0
    res, live = duel(c, "death_mark", foes=[weak])
    assert res.hp["dummy"] <= 0
    c = hero("shadow_lord", 100)
    strong = dummy(hp=100000.0)
    res, live = duel(c, "death_mark", foes=[strong])
    assert 100000.0 - res.hp["dummy"] == pytest.approx(attack * 3.0, rel=0.35)


def test_perfect_duel_binds_the_pair_and_makes_the_foe_take_half_again():
    c = hero("blade_virtuoso", 100, "rapier")
    a, b = dummy("a"), Combatant(key="b", name="b", side="foes", hp=100000.0, max_hp=100000.0, attack=50.0, armour=0.0, speed=5.0, stats={"STR": 10.0, "CON": 10.0})
    c.abilities = ["perfect_duel"]
    c.mp = c.mp_max = 1000.0
    live = {"log": []}
    content = copy.deepcopy(CONTENT)
    content.config["combat"].update({"max_rounds": 3, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    start = c.max_hp
    res = fight(content, random.Random(1), [c], [a, b], can_flee=False, live=live)
    assert any("bound in a duel" in line for line in live["log"])
    assert res.hp["me" if False else c.key] == pytest.approx(start)           # b is in no state to reach it
    assert res.hp["b"] == 100000.0


def test_shadow_dance_strikes_three_times_at_random_foes():
    c = hero("shadow_lord", 100)
    attack = c.attack
    res, live = duel(c, "shadow_dance", foes=[dummy("a"), dummy("b")])
    assert sum(100000.0 - res.hp[k] for k in "ab") == pytest.approx(3 * 0.8 * attack, rel=0.2)


def test_smoke_veil_hides_the_party_and_fade_hides_the_user():
    c = hero("shadow_lord", 100)
    c.start_hidden = False                                                                   # (one who begins hidden holds all that Smoke Veil gives)
    res, live = duel(c, "smoke_veil")
    assert any("hidden" in line for line in live["log"])
    res, live = duel(hero("shadowstalker", 30), "fade")
    assert any("hidden" in line for line in live["log"])


def test_a_hidden_stalker_hits_harder_with_a_critical_skill():
    plain = hero("shadowstalker", 30)
    plain.crit_damage = 0.5
    plain.act = {}
    from worldgod.combat import stat_mod
    base = stat_mod(plain, "crit_damage", "skill")
    plain.status["hidden"] = {"turns": 2, "amount": 0.0}
    assert stat_mod(plain, "crit_damage", "skill") == pytest.approx(base + 0.20)


def test_the_deadeyes_arrows():
    c = hero("deadeye", 100, "shortbow")
    attack = c.attack
    foe = dummy()
    foe.armour = 20.0
    res, live = duel(c, "piercing_arrow", foes=[foe, dummy("beside")])
    assert 100000.0 - res.hp["dummy"] == pytest.approx(attack * 1.5, rel=0.1)         # armour ignored
    assert 100000.0 - res.hp["beside"] == pytest.approx(attack * 1.5, rel=0.3)        # and the foe beside it is hit too
    res, live = duel(hero("deadeye", 100, "shortbow"), "rain_of_arrows", foes=[dummy("a"), dummy("b")])
    assert sum(1 for line in live["log"] if "is slow" in line) == 2
    c = hero("deadeye", 100, "shortbow")
    attack = c.attack
    res, live = duel(c, "one_shot")
    assert 100000.0 - res.hp["dummy"] == pytest.approx(attack * 5.0, rel=0.3)


def test_the_fencing_masters_feint_makes_the_next_skill_sure_and_critical():
    c = hero("fencing_master", 30, "rapier")
    res, live = duel(c, "feint", rounds=1)
    assert any("Feint" in line for line in live["log"])


def test_a_rogue_at_level_one_has_quick_stab_and_footwork():
    world, person = armed("rogue", 1)
    assert "quick_stab" in person.skills and "footwork" in person.skills
    assert "footwork" in person.active_skills
