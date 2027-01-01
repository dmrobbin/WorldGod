"""G14 T17 (docs/CLASS_TREES_G14.md, CLASS_TREES.md "Martial session 1: Fighter tree"): the Fighter, the Blade Dancer, the Blademaster, the Warbreaker, the Sword Saint, the Warlord of
Blades and the Dreadnought.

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
from worldgod.skills import usable_now, wearing
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "fighter": {"Fighter's Drill": (1, True), "Sword Strike": (1, True), "Guard Break": (4, False), "Parry": (6, True), "Rallying Cry": (9, False), "Weapon Versatility": (12, True),
                "Cleave": (15, False), "Second Wind": (18, False)},
    "blade_dancer": {"Flowing Steel": (1, True), "Twin Cuts": (1, False), "Light Feet": (8, True), "Dancing Blades": (15, False), "Momentum": (22, True), "Blade Waltz": (30, False)},
    "blademaster": {"Blade Mastery": (1, True), "Blademaster's Strike": (1, False), "Perfect Form": (8, True), "Riposte Stance": (15, False), "Weapon Lore": (22, True), "Blade Storm": (30, False)},
    "warbreaker": {"Heavy Hands": (1, True), "Crushing Blow": (1, False), "Unstoppable": (8, True), "Sunder": (15, False), "Brute Force": (22, True), "Earthsplitter": (30, False)},
    "sword_saint": {"Saint's Grace": (1, True), "Flash Step": (1, False), "Untouchable": (10, True), "Keen Edge": (20, True), "Petal Storm": (35, False), "Blade Harmony": (50, False),
                    "Thousand Cuts": (100, False)},
    "warlord_of_blades": {"Warlord's Presence": (1, True), "Warlord's Cleave": (1, False), "Battle Commander": (10, True), "Veteran's Form": (20, False), "War Cry": (35, True),
                          "Press the Attack": (50, False), "Warlord's Storm": (100, False)},
    "dreadnought": {"Iron Colossus": (1, True), "Ruin": (1, False), "Armour Breaker": (10, True), "Relentless": (20, True), "Shatter Guard": (35, False), "Wrath": (50, False),
                    "World Breaker": (100, False)},
}
TIERS = {"fighter": "basic", "blade_dancer": "advanced", "blademaster": "advanced", "warbreaker": "advanced", "sword_saint": "epic", "warlord_of_blades": "epic", "dreadnought": "epic"}
OPENS = {"blade_dancer": {"fighter": 10}, "blademaster": {"fighter": 10}, "warbreaker": {"fighter": 10}, "sword_saint": {"blade_dancer": 25}, "warlord_of_blades": {"blademaster": 25},
         "dreadnought": {"warbreaker": 25}}
WEAPON = {"fighter": "Needs a martial weapon.", "blade_dancer": "Needs a light weapon.", "blademaster": "Needs a medium weapon.", "warbreaker": "Needs a heavy weapon.",
          "sword_saint": "Needs a light weapon.", "warlord_of_blades": "Needs a medium weapon.", "dreadnought": "Needs a heavy weapon."}
EPIC_SIGNATURE = {"sword_saint": "thousand_cuts", "warlord_of_blades": "warlords_storm", "dreadnought": "world_breaker"}


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level})
    return world, person


def armed(cls, level, category="longsword"):
    """A hero with a weapon in the right hand (a built hero holds nothing)."""
    from worldgod.gear import equip, make_item
    from worldgod.skills import update_passives
    world, person = make(cls, level)
    make_item(world, "capital", category, "iron", "C", owner=person.id)
    equip(world, person)
    update_passives(world, CONTENT, 0, only=person)                                         # the passives follow the gear
    return world, person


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


def test_no_old_filler_is_left_in_the_tree_and_the_four_old_names_went_to_it():
    for cls in DESIGN:
        assert all(f"{cls}_identity" != sid for sid in CONTENT.skills)
    for sid in ("parrying_drill", "cut_and_thrust", "blade_rhythm", "sword_guard", "edge_of_steel", "swift_cut", "blades_edge", "parry_riposte", "steel_discipline", "unbroken_edge", "masters_edge",
                "command_of_the_blade", "blade_lord", "unending_strength", "iron_march", "legend_of_steel", "swordsmans_drill"):
        assert sid not in CONTENT.skills, sid
    for sid, cls in (("light_feet", "blade_dancer"), ("perfect_form", "blademaster"), ("saints_grace", "sword_saint"), ("war_cry", "warlord_of_blades")):
        assert CONTENT.skills[sid]["class"] == cls


def test_the_names_are_unique():
    assert not label_collisions(CONTENT)


def test_the_classes_open_where_the_design_says():
    for cls, tier in TIERS.items():
        assert CONTENT.classes[cls]["tier"] == tier and CONTENT.classes[cls]["family"] == "martial"
    for cls, needs in OPENS.items():
        assert class_needs(CONTENT.classes[cls]) == (needs, "all"), cls
    world, person = make("fighter", 9)
    assert all(prerequisites_met(world, person, cls) is not None for cls in ("blade_dancer", "blademaster", "warbreaker"))
    world, person = make("fighter", 10)
    assert all(prerequisites_met(world, person, cls) is None for cls in ("blade_dancer", "blademaster", "warbreaker"))
    assert all(prerequisites_met(world, person, cls) is not None for cls in ("sword_saint", "warlord_of_blades", "dreadnought"))
    for advanced, epic in (("blade_dancer", "sword_saint"), ("blademaster", "warlord_of_blades"), ("warbreaker", "dreadnought")):
        world, person = make(advanced, 24)
        assert prerequisites_met(world, person, epic) is not None
        world, person = make(advanced, 25)
        assert prerequisites_met(world, person, epic) is None
    for cls in DESIGN:
        assert progression.class_root(CONTENT, cls) == "fighter"


def test_each_epics_signature_skill_is_level_100():
    for cls, sid in EPIC_SIGNATURE.items():
        assert CONTENT.skills[sid]["level"] == 100 and CONTENT.skills[sid]["kind"] == "active"
        world, person = make(cls, 99)
        assert sid not in person.skills
        world, person = make(cls, 100)
        assert sid in person.skills


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person = make("fighter", 30)
    card = progression.preview(world, CONTENT, person, cls)
    assert card["cls"] == cls and card["tree"]["root"]["id"]
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


def test_a_skill_that_asks_for_a_weapon_is_greyed_without_one_and_works_with_it():
    world, person = make("blade_dancer", 30)
    assert not usable_now(world, person, "twin_cuts")                                          # nothing in hand
    for cls, category, skill in (("blade_dancer", "dagger", "twin_cuts"), ("blademaster", "longsword", "blademasters_strike"), ("warbreaker", "greatsword", "crushing_blow")):
        world, person = armed(cls, 30, category)
        assert usable_now(world, person, skill), (cls, skill)
    world, person = armed("blademaster", 30, "dagger")
    assert not usable_now(world, person, "blademasters_strike")                                # a medium weapon is asked for, a dagger is a light one
    world, person = armed("blade_dancer", 30, "longsword")
    assert not usable_now(world, person, "twin_cuts")


def test_the_gear_conditions_of_the_passives():
    world, person = armed("blade_dancer", 30, "dagger")
    assert "flowing_steel" in person.active_skills
    world, person = armed("blade_dancer", 30, "longsword")
    assert "flowing_steel" not in person.active_skills                                         # a light weapon is asked for
    world, person = armed("blademaster", 30, "longsword")
    assert "blade_mastery" in person.active_skills and "weapon_lore" in person.active_skills
    world, person = armed("blademaster", 30, "dagger")
    assert "blade_mastery" not in person.active_skills and "weapon_lore" not in person.active_skills
    world, person = armed("warbreaker", 30, "greatsword")
    assert "heavy_hands" in person.active_skills
    world, person = armed("warbreaker", 30, "longsword")
    assert "heavy_hands" not in person.active_skills
    world, person = armed("fighter", 30, "dagger")
    assert "weapon_versatility" in person.active_skills
    world, person = make("fighter", 30)
    from worldgod.skills import update_passives
    update_passives(world, CONTENT, 0, only=person)
    assert "weapon_versatility" not in person.active_skills                                    # nothing in hand


def test_the_passives_are_scoped_and_hold_the_keys_the_design_names():
    world, person = armed("fighter", 30, "longsword")
    c = combatant_of_person(world, person)
    scopes = {(s["key"], tuple(s["applies_to"]), tuple(s["delivery"])): s["amount"] for s in c.scoped}
    assert scopes[("attack", ("skill",), ())] == pytest.approx(0.05) and scopes[("dodge", (), ("melee",))] == pytest.approx(0.05)
    world, person = armed("sword_saint", 100, "dagger")
    c = combatant_of_person(world, person)
    assert c.echo == pytest.approx(0.4) and c.stack_rules["untouchable"]["dodge"] == 1
    assert c.dodge >= 0.12
    world, person = armed("warlord_of_blades", 100, "longsword")
    c = combatant_of_person(world, person)
    assert c.rally == pytest.approx(0.05) and c.buff_power == pytest.approx(0.25)
    world, person = armed("dreadnought", 100, "greatsword")
    c = combatant_of_person(world, person)
    assert c.skill_pierce == pytest.approx(0.20) and c.refund_miss and c.status_resist["act_later"] == 1.0
    base_world, base = armed("fighter", 100, "greatsword")
    assert c.max_hp > combatant_of_person(base_world, base).max_hp
    world, person = armed("warbreaker", 100, "greatsword")
    assert combatant_of_person(world, person).unstoppable


def test_the_fighter_basic_class_still_starts_with_a_martial_weapon_and_the_epics_with_the_right_weight():
    from worldgod import creation
    for cls, family in (("fighter", {"light_martial", "medium_martial", "heavy_martial"}), ("blade_dancer", {"light_martial"}), ("blademaster", {"medium_martial"}), ("warbreaker", {"heavy_martial"}),
                        ("sword_saint", {"light_martial"}), ("warlord_of_blades", {"medium_martial"}), ("dreadnought", {"heavy_martial"})):
        first = CONTENT.classes[cls]["weapons"][0]
        assert first in family, cls
        assert CONTENT.classes[cls]["weapon_default"][0] == first or cls == "fighter"
        kit = creation.starting_kit(CONTENT, cls)
        assert any(e.get("category") for e in kit)


# --- the abilities in a fight ---------------------------------------------------------------------------------------------------------------------

def foe(key="foe", hp=10000.0, attack=0.0, speed=1.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side="foes", hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def me_with(abilities, attack=20.0, key="me", **extra):
    return Combatant(key=key, name=key, side="party", hp=1000.0, max_hp=1000.0, attack=attack, armour=0.0, speed=9.0, abilities=list(abilities), mp=1000.0, mp_max=1000.0,
                     stats={"STR": 10.0, "INT": 10.0, "DEX": 10.0, "WIS": 10.0, "CON": 10.0}, **extra)


def run(me, foes, rounds=1, seed=1):
    c = copy.deepcopy(CONTENT)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    live = {"log": []}
    res = fight(c, random.Random(seed), [me] if not isinstance(me, list) else me, foes, can_flee=False, live=live)
    return res, live


def idle(key="foe", hp=10000.0, **extra):
    extra.setdefault("status", {"asleep": {"turns": 99, "amount": 1.0}})
    return foe(key, hp=hp, **extra)


@pytest.mark.parametrize("sid,share", [("sword_strike", 1.5), ("guard_break", 1.0), ("blademasters_strike", 1.7), ("crushing_blow", 2.0), ("sunder", 1.3), ("flash_step", 1.5), ("ruin", 2.5),
                                       ("press_the_attack", 1.3), ("shatter_guard", 1.5)])
def test_a_single_target_skill_hits_for_its_share_of_the_basic_blow(sid, share):
    res, live = run(me_with([sid]), [idle()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(20.0 * share)


def test_guard_break_and_sunder_lower_the_armour_of_the_target():
    for sid, amount, turns in (("guard_break", 0.15, 2), ("sunder", 0.25, 3)):
        target = idle()
        run(me_with([sid]), [target])
        record = next(v for k, v in target.status.items() if k.startswith("armour_down"))
        assert record["amount"] == pytest.approx(amount) and record["turns"] >= turns - 1


def test_the_two_big_blows_are_less_likely_to_land():
    for sid in ("crushing_blow", "ruin"):
        assert CONTENT.abilities[sid]["hit"] == pytest.approx(-0.15)


def test_twin_cuts_strike_twice_and_the_scattered_blades_strike_the_number_of_times_they_say():
    res, live = run(me_with(["twin_cuts"]), [idle()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(2 * 14.0)
    for sid, times, share in (("dancing_blades", 3, 0.5), ("petal_storm", 5, 0.4)):
        res, live = run(me_with([sid]), [idle("a"), idle("b"), idle("c")])
        assert sum(10000.0 - res.hp[k] for k in "abc") == pytest.approx(20.0 * share * times), sid
    res, live = run(me_with(["thousand_cuts"]), [idle()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(10 * 10.0)


def test_the_area_skills_hit_every_enemy():
    for sid, share in (("blade_storm", 1.0), ("earthsplitter", 1.2), ("warlords_storm", 1.5)):
        res, live = run(me_with([sid]), [idle("a"), idle("b")])
        for key in "ab":
            assert 10000.0 - res.hp[key] == pytest.approx(20.0 * share), (sid, key)


def test_cleave_and_the_warlords_cleave_hit_the_target_and_the_foe_beside_it():
    for sid, share in (("cleave", 0.8), ("warlords_cleave", 1.8)):
        res, live = run(me_with([sid]), [idle("a"), idle("b"), idle("c")])
        taken = sorted(10000.0 - res.hp[k] for k in "abc")
        assert taken == pytest.approx([0.0, 20.0 * share, 20.0 * share]), sid


def test_world_breaker_hits_one_foe_for_400_percent_and_the_rest_for_100_and_stuns_them_all():
    foes = [idle("a", status={}), idle("b", status={}), idle("c", status={})]
    res, live = run(me_with(["world_breaker"]), foes)
    taken = sorted((10000.0 - res.hp[k] for k in "abc"), reverse=True)
    assert taken[0] == pytest.approx(80.0) and taken[1:] == pytest.approx([20.0, 20.0])
    assert all("stagger" in e.status or any("staggered" in line for line in live["log"]) for e in foes)
    assert sum(1 for line in live["log"] if line.endswith("is staggered for 1 turn.")) == 3


def test_earthsplitter_stuns_about_a_quarter_of_the_time():
    stunned = 0
    for seed in range(40):
        foes = [idle(f"f{i}", status={}) for i in range(3)]
        res, live = run(me_with(["earthsplitter"]), foes, seed=seed)
        stunned += sum(1 for line in live["log"] if line.endswith("is staggered for 1 turn."))
    assert 0.12 <= stunned / 120 <= 0.40


def test_rallying_and_war_cry_give_the_party_skill_attack_and_the_cry_adds_fear_immunity():
    mate = me_with([], key="mate")
    mate.speed = 1.0
    run([me_with(["rallying_cry"]), mate], [idle()])
    record = next(v for k, v in mate.status.items() if k.startswith("attack_up"))
    assert record["amount"] == pytest.approx(0.10)
    mate = me_with([], key="mate")
    mate.speed = 1.0
    leader = me_with(["war_cry"])
    run([leader, mate], [idle()])
    assert next(v for k, v in mate.status.items() if k.startswith("attack_up"))["amount"] == pytest.approx(0.15)
    assert any(k.startswith("immune") for k in mate.status)
    mate = me_with([], key="mate")
    mate.speed = 1.0
    run([me_with(["war_cry"], buff_power=0.25), mate], [idle()])
    assert next(v for k, v in mate.status.items() if k.startswith("attack_up"))["amount"] == pytest.approx(0.1875)     # Battle Commander


def test_second_wind_mends_15_percent_once_a_fight():
    hurt = me_with(["second_wind"])
    hurt.hp = 300.0
    res, live = run(hurt, [idle()], rounds=3)
    assert res.hp["me"] == pytest.approx(450.0, abs=2.0)                                       # 15% of 1000, once


def test_blade_waltz_riposte_stance_flash_step_and_blade_harmony_give_what_they_say():
    me = me_with(["blade_waltz"])
    run(me, [idle()])
    assert me.status["dodge_up"]["amount"] == pytest.approx(0.10) and "act_sooner" in me.status
    me = me_with(["riposte_stance"])
    run(me, [idle()])
    assert me.status["counter"]["amount"] == pytest.approx(1.2)
    me = me_with(["flash_step"])
    run(me, [idle()])
    assert "act_first" in me.status
    me = me_with(["blade_harmony"])
    run(me, [idle()])
    assert me.status["skills_free"]["turns"] >= 2


def test_riposte_stance_counters_the_next_melee_blow_at_120_percent():
    hitter = foe("hitter", hp=10000.0, attack=10.0, speed=1.0)
    hitter.blow_delivery = "melee"
    res, live = run(me_with(["riposte_stance"]), [hitter])
    assert 10000.0 - res.hp["hitter"] == pytest.approx(20.0 * 1.2)


def test_wrath_gives_damage_and_costs_protection():
    me = me_with(["wrath"])
    run(me, [idle()])
    assert me.status["attack_up"]["amount"] == pytest.approx(0.25) and me.status["vulnerable"]["amount"] == pytest.approx(0.10)


def test_shatter_guard_strips_a_foes_blessings_before_the_blow():
    target = idle(status={"asleep": {"turns": 99, "amount": 1.0}, "shield": {"turns": 3, "amount": 500.0}, "attack_up": {"turns": 3, "amount": 0.2}, "bleed": {"turns": 3, "amount": 1.0}})
    res, live = run(me_with(["shatter_guard"]), [target])
    assert "shield" not in target.status and "attack_up" not in target.status and "bleed" in target.status
    assert 10000.0 - res.hp["foe"] >= 29.0                                                     # the shield did not soak it


def test_press_the_attack_and_warlords_storm_help_the_party():
    mate = me_with(["sword_strike"], key="mate")
    mate.speed = 1.0
    res, live = run([me_with(["press_the_attack"]), mate], [idle()])
    assert any("presses the attack" in line for line in live["log"])
    mate = me_with([], key="mate")
    mate.speed = 1.0
    run([me_with(["warlords_storm"]), mate], [idle()])
    assert next(v for k, v in mate.status.items() if k.startswith("attack_up"))["amount"] == pytest.approx(0.10)


def test_saints_grace_with_a_skill_strikes_once_more():
    res, live = run(me_with(["sword_strike"], echo=0.4), [idle()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(20.0 * 1.5 * 1.4)


def test_a_dreadnought_who_misses_with_a_skill_has_the_mana_back():
    unseen = idle(status={"asleep": {"turns": 99, "amount": 1.0}, "evasive": {"turns": 99, "amount": 1.0}})
    res, live = run(me_with(["ruin"], refund_miss=True), [unseen])
    assert res.mp["me"] == pytest.approx(1000.0)


def test_a_built_fighter_tree_hero_fights_with_its_skills():
    for cls, level, category in (("fighter", 30, "longsword"), ("blade_dancer", 30, "dagger"), ("blademaster", 30, "longsword"), ("warbreaker", 30, "greatsword"),
                                 ("sword_saint", 100, "dagger"), ("warlord_of_blades", 100, "longsword"), ("dreadnought", 100, "greatsword")):
        world, person = armed(cls, level, category)
        c = combatant_of_person(world, person)
        active = [sid for sid, s in CONTENT.skills.items() if s.get("class") == cls and s["kind"] == "active" and s["level"] <= level]
        assert active and all(CONTENT.skills[sid]["ability"] in c.abilities for sid in active), cls
        target = idle(hp=100000.0)
        c.key = "me"
        res, live = run(c, [target], rounds=3)
        assert 100000.0 - res.hp["foe"] > 0 and res.hp["me"] > 0, cls
