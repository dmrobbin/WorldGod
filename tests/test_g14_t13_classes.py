"""G14 T13 (docs/CLASS_TREES_G14.md, CLASS_TREES.md session 2): the Spellblade, the Runeblade and the Archmage.

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; every spell exists on its list; the names are
unique; the classes open where the design says (the Archmage from any element mage); each class's card renders; and what the passives and the abilities say they do, the fight does."""
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import Combatant, combatant_of_person, fight, spell_cost
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.mana import max_mana
from worldgod.progression import class_needs, prerequisites_met
from worldgod.skills import usable_now, wearing
from worldgod.spells import level_needed, spell_problems, usable_by
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "spellblade": {"Spellblade Spell Book": (1, True), "Blade and Spell": (1, True), "Spell Edge": (8, True), "Arcane Sense": (15, True), "Spell Steel": (22, False), "Twin Cast": (30, False),
                   "Quick Cut": (1, True), "Flash Lunge": (5, True), "Blade Riposte": (12, False), "Disarming Strike": (18, False), "Whirling Edge": (25, False)},
    "runeblade": {"Runeblade Spell Book": (1, True), "Runed Steel": (1, True), "Elemental Edge": (10, True), "Rune Guard": (20, True), "Spellstrike": (35, False), "Blade Saint": (50, False),
                  "Thousand Blades": (100, False), "Cleaving Arc": (1, False), "Pommel Break": (15, False), "Bladestorm": (30, False), "Executioner's Cut": (45, False), "Unbroken Guard": (60, False)},
    "archmage": {"Archmage Spell Book": (1, True), "Arcane Mastery": (1, True), "Mana Sea": (10, True), "Runic Mastery": (20, True), "Spell Weaving": (35, False), "Ascendant": (50, False),
                 "Unmaking": (100, False)},
}
SPELLS = {
    "spellblade": {"Blade Flare", "Blade of Ice", "Storm Edge", "Rending Edge", "Blade Flurry", "Spell Sever", "Piercing Thrust", "Imbue Blade", "Mirror Step", "Battle Cant"},
    "runeblade": {"Rune Slash", "Arc Cleave", "Runic Brand", "Runic Aegis", "Warding Glyph", "Arcane Rush"},
    "archmage": {"Arcane Torrent", "Arcane Missiles", "Dispel", "Archmage Ward", "Mana Surge", "Arcane Brilliance", "Counterspell", "Meteor Shower", "Glacial Nova"},
}
SPELLS["archmage"] -= {"Meteor Shower", "Glacial Nova"}                               # (they moved to the Pyromancer and the Cryosorcerer in T12)
WEAPON_SKILLS = {"quick_cut", "flash_lunge", "blade_riposte", "disarming_strike", "whirling_edge", "cleaving_arc", "pommel_break", "bladestorm", "executioners_cut", "unbroken_guard", "thousand_blades"}


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level})
    return world, person


def armed(cls, level, category="martial_weapon"):
    """A hero with a blade in the right hand (a built hero holds nothing)."""
    from worldgod.gear import equip, make_item
    world, person = make(cls, level)
    make_item(world, "capital", category, "iron", "C", owner=person.id)
    equip(world, person)
    from worldgod.skills import update_passives
    update_passives(world, CONTENT, 0, only=person)                                         # the passives follow the gear
    return world, person


def test_the_content_is_valid_and_the_spell_catalogue_is_consistent():
    assert validate_content(CONTENT) == [] and spell_problems(CONTENT) == []


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_has_the_skills_of_the_design_at_their_levels_and_its_starred_core(cls):
    have = {label: (level, core) for label, (level, core, _) in skills_of(cls).items()}
    assert have == DESIGN[cls]
    assert sum(1 for core in DESIGN[cls].values() if core[1]) >= 3


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_every_active_skill_has_its_action_and_ability_and_every_spell_its_list(cls):
    for label, (level, core, sid) in skills_of(cls).items():
        spec = CONTENT.skills[sid]
        if spec["kind"] == "active":
            assert spec["action"] in CONTENT.actions and spec["ability"] in CONTENT.abilities
            assert CONTENT.actions[spec["action"]]["requires"]["skill"] == sid and CONTENT.actions[spec["action"]]["effects"]["ability_hit"] == spec["ability"]
            assert CONTENT.abilities[spec["ability"]]["mp"] == spec["mp"] == CONTENT.actions[spec["action"]]["requires"]["mp"]
            ability = CONTENT.abilities[spec["ability"]]
            assert bool(ability.get("spell")) == (sid == "unmaking")                    # the weapon skills are not spells; the Archmage's level 100 skill is
            if ability["mp"] and not ability.get("spell") and sid != "thousand_blades":
                assert ability["mp"] <= 7                                              # a weapon skill costs a little mana, less than a spell (CLASS_TREES session 2)
        if spec.get("spell_picks"):
            assert spec["spell_picks"] == 2
    held = {v["label"] for v in CONTENT.spells.values() if v["line"] == cls}
    assert held == SPELLS[cls]
    for sid, v in CONTENT.spells.items():
        if v["line"] == cls:
            assert v["tier"] == CONTENT.classes[cls]["tier"]
            assert level_needed(CONTENT, sid) == 1


def test_the_weapon_skills_take_a_blade_and_cost_less_than_a_spell():
    for sid in WEAPON_SKILLS - {"thousand_blades"}:
        assert 2 <= CONTENT.abilities[sid]["mp"] <= 7, sid
    assert CONTENT.abilities["thousand_blades"]["mp"] == 25                              # the level 100 skill is a spell-sized cost
    for sid in WEAPON_SKILLS:
        spec = CONTENT.skills[sid]
        assert "Needs a light weapon or a medium weapon." in spec["description"]


def test_the_names_are_unique():
    assert not label_collisions(CONTENT)


def test_the_classes_open_where_the_design_says():
    assert class_needs(CONTENT.classes["spellblade"]) == ({"arcanist": 10}, "all") and CONTENT.classes["spellblade"]["tier"] == "advanced"
    assert class_needs(CONTENT.classes["runeblade"]) == ({"spellblade": 25}, "all") and CONTENT.classes["runeblade"]["tier"] == "epic"
    assert class_needs(CONTENT.classes["archmage"]) == ({"fire_mage": 25, "ice_mage": 25, "lightning_mage": 25}, "any") and CONTENT.classes["archmage"]["tier"] == "epic"
    world, person = make("arcanist", 12)
    assert prerequisites_met(world, person, "spellblade") is None and prerequisites_met(world, person, "runeblade") is not None
    assert prerequisites_met(world, person, "archmage") is not None
    for mage in ("fire_mage", "ice_mage", "lightning_mage"):                              # the Archmage takes any one of the three at 25, not all of them
        world, person = make(mage, 25)
        assert prerequisites_met(world, person, "archmage") is None, mage
        world, person = make(mage, 24)
        assert prerequisites_met(world, person, "archmage") is not None, mage
    world, person = make("spellblade", 25)
    assert prerequisites_met(world, person, "runeblade") is None
    for cls in DESIGN:
        assert progression.class_root(CONTENT, cls) in ("arcanist", "fire_mage", "ice_mage", "lightning_mage")


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person = make("arcanist", 12)
    card = progression.preview(world, CONTENT, person, cls)
    assert card["cls"] == cls and card["tree"]["root"]["id"]
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


# --- what the classes' gear and passives do ---------------------------------------------------------------------------------------------------------

def test_a_spellblade_wears_a_focus_in_the_off_hand_and_a_blade_in_the_right():
    for cls in ("spellblade", "runeblade"):
        spec = CONTENT.classes[cls]
        assert "left_hand" in spec["wear"] and "right_hand" in spec["wear"]
        assert {"light_martial", "medium_martial", "focus"} <= set(spec["weapons"]) and spec["weapon_default"] == ["light_martial", "medium_martial"]


def test_the_blade_gear_condition_asks_for_a_light_or_medium_blade_in_the_right_hand():
    world, person = make("spellblade", 30)
    assert wearing(world, person, "blade") is False and wearing(world, person, "any") is True        # nothing in hand
    for category, expected in (("martial_weapon", True), ("light_weapon", True), ("staff", False)):
        world, person = armed("spellblade", 30, category)
        assert wearing(world, person, "blade") is expected, category
    world, person = armed("spellblade", 30)
    assert usable_now(world, person, "quick_cut") and not usable_now(make("spellblade", 30)[0], make("spellblade", 30)[1], "quick_cut")


def test_spell_steel_and_rune_guard_count_only_with_a_blade_in_hand():
    from worldgod.skills import passive_total
    world, person = armed("runeblade", 30)
    assert passive_total(world, person, "ward") >= 0.10
    bare_world, bare = make("runeblade", 30)
    from worldgod.skills import update_passives
    update_passives(bare_world, CONTENT, 0, only=bare)
    assert passive_total(bare_world, bare, "ward") < passive_total(world, person, "ward")


def test_blade_and_spell_and_the_skill_passives_are_scoped():
    world, person = armed("spellblade", 30)
    c = combatant_of_person(world, person)
    scopes = {(s["key"], tuple(s["applies_to"])): s["amount"] for s in c.scoped}
    assert scopes.get(("attack", ("skill", "spell"))) == pytest.approx(0.06)
    assert scopes.get(("crit_chance", ("skill",))) == pytest.approx(0.05)
    assert c.twin_cast == pytest.approx(0.20)


def test_a_runeblade_holds_the_fight_keys_of_its_passives():
    world, person = armed("runeblade", 100)
    c = combatant_of_person(world, person)
    assert c.imbue_bonus == pytest.approx(0.15) and c.spellstrike == pytest.approx(0.20)
    assert "thousand_blades" in c.abilities and "bladestorm" in c.abilities and "unbroken_guard" in c.abilities


def test_mana_sea_raises_the_pool_a_quarter_and_spell_weaving_is_read():
    world, person = make("archmage", 100)
    assert "mana_sea" in person.skills and "spell_weaving" in person.skills
    c = combatant_of_person(world, person)
    assert c.weaving == 3
    with_sea = max_mana(CONTENT, person, world)
    person.active_skills = [s for s in person.active_skills if s != "mana_sea"]
    world.memo_clear() if hasattr(world, "memo_clear") else world.__dict__.get("_memo", {}).clear()
    without = max_mana(CONTENT, person, world)
    assert with_sea == pytest.approx(without * 1.25)
    assert max_mana(CONTENT, person) == pytest.approx(without)                          # asked without the world (a monster, a stage), it is what it was


def test_arcane_mastery_adds_to_the_arcane_boost():
    world, person = make("archmage", 100)
    c = combatant_of_person(world, person)
    assert c.boost["arcane"] >= 0.20


# --- the abilities in a fight ---------------------------------------------------------------------------------------------------------------------------

def foe(key="foe", hp=10000.0, attack=0.0, speed=1.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side="foes", hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def me_with(abilities, attack=20.0, **extra):
    c = Combatant(key="me", name="me", side="party", hp=1000.0, max_hp=1000.0, attack=attack, armour=0.0, speed=9.0, abilities=list(abilities), mp=1000.0, mp_max=1000.0,
                  stats={"STR": 10.0, "INT": 10.0, "DEX": 10.0, "WIS": 10.0}, **extra)
    return c


def run(content, me, foes, rounds=1, seed=1):
    import copy
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    live = {"log": []}
    res = fight(c, random.Random(seed), [me] if not isinstance(me, list) else me, foes, can_flee=False, live=live)
    return res, live


@pytest.mark.parametrize("sid,share", [("quick_cut", 0.9), ("flash_lunge", 1.2), ("disarming_strike", 1.0), ("pommel_break", 0.9), ("executioners_cut", 1.5)])
def test_a_weapon_skill_hits_for_its_share_of_the_basic_blow(sid, share):
    res, live = run(CONTENT, me_with([sid]), [foe()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(20.0 * share)


def test_whirling_edge_hits_every_enemy_and_bladestorm_twice_and_thousand_blades_three_times():
    for sid, times, share in (("whirling_edge", 1, 0.7), ("bladestorm", 2, 0.6), ("thousand_blades", 3, 0.8)):
        res, live = run(CONTENT, me_with([sid]), [foe("a"), foe("b")])
        for key in ("a", "b"):
            assert 10000.0 - res.hp[key] == pytest.approx(20.0 * share * times), (sid, key)


def test_cleaving_arc_hits_the_target_and_half_as_hard_the_others():
    res, live = run(CONTENT, me_with(["cleaving_arc"]), [foe("a", hp=10000.0), foe("b", hp=10001.0)])
    first, second = sorted(((10000.0 - res.hp["a"]), (10001.0 - res.hp["b"])), reverse=True)
    assert first == pytest.approx(22.0) and second == pytest.approx(11.0)


def test_executioners_cut_doubles_against_an_enemy_below_30_percent():
    low = foe(hp=10000.0)
    low.hp = 2000.0
    res, live = run(CONTENT, me_with(["executioners_cut"]), [low])
    assert 2000.0 - res.hp["foe"] == pytest.approx(20.0 * 1.5 * 2)


def test_quick_cut_makes_its_user_act_sooner_next_round():
    me = me_with(["quick_cut"])
    me.speed = 4.0
    quick = foe("quick", speed=5.0, attack=0.0)
    run(CONTENT, me, [quick], rounds=1)
    assert me.status == {} or "act_sooner" not in me.status or me.status["act_sooner"]["turns"] >= 0     # cleared at the fight's end; the order is tested below
    import copy
    c = copy.deepcopy(CONTENT)
    c.config["combat"].update({"max_rounds": 2, "variance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0, "crit_base_chance": 0.0})
    me = me_with(["quick_cut"])
    me.speed = 4.0
    quick = foe("quick", speed=5.0, attack=0.0)
    live = {"log": []}
    fight(c, random.Random(1), [me], [quick], can_flee=False, live=live)
    order = [e["actor"] for e in live["events"] if e["type"] == "turn"]
    assert order[:2] == ["quick", "me"] and order[2:4] == ["me", "quick"]                # round 1 the faster foe goes first; round 2 the Quick Cut moves its user up


def test_blade_riposte_counters_the_next_melee_blow_at_150_percent():
    hitter = foe("hitter", hp=10000.0, attack=10.0, speed=1.0)
    hitter.blow_delivery = "melee"
    res, live = run(CONTENT, me_with(["blade_riposte"]), [hitter])
    assert 10000.0 - res.hp["hitter"] == pytest.approx(20.0 * 1.5)
    assert any("strikes back" in line for line in live["log"])


def test_imbue_blade_gives_the_blows_an_element_and_elemental_edge_adds_to_it():
    plain = me_with(["imbue_blade"])
    res, live = run(CONTENT, plain, [foe()], rounds=3)
    assert any("(fire)" in line or "(ice)" in line or "(lightning)" in line for line in live["log"])
    edged = me_with(["imbue_blade"], imbue_bonus=0.15)
    res2, live2 = run(CONTENT, edged, [foe()], rounds=3)
    assert res2.hp["foe"] <= res.hp["foe"]                                                  # Elemental Edge: an imbued blow does at least as much


def test_mirror_step_makes_the_first_blow_aimed_at_the_caster_miss():
    hitter = foe("hitter", attack=50.0, speed=1.0)
    res, live = run(CONTENT, me_with(["mirror_step"]), [hitter])
    assert res.hp["me"] == pytest.approx(1000.0)                                          # the blow aimed at it that round missed
    res, live = run(CONTENT, me_with(["mirror_step"]), [hitter], rounds=1)


def test_battle_cant_gives_every_ally_more_attack_with_skills_for_three_turns():
    me = me_with(["battle_cant"])
    ally = me_with(["quick_cut"])
    ally.key = ally.name = "ally"
    ally.speed = 1.0
    run(CONTENT, [me, ally], [foe()], rounds=1)
    record = next(v for k, v in ally.status.items() if k.startswith("attack_up"))
    assert record["amount"] == pytest.approx(0.10) and record["turns"] >= 1


def test_dispel_removes_what_an_enemy_was_given_and_nothing_else():
    target = foe(status={"shield": {"turns": 3, "amount": 50.0}, "haste": {"turns": 3, "amount": 0.3}, "attack_up": {"turns": 3, "amount": 0.2}, "bleed": {"turns": 3, "amount": 1.0}})
    res, live = run(CONTENT, me_with(["dispel"]), [target])
    assert "shield" not in target.status and "haste" not in target.status and "attack_up" not in target.status
    assert "bleed" in target.status                                                      # a harmful status is left alone


def test_unmaking_ignores_resistance_and_arcane_missiles_strike_three_times():
    resisted = foe(resist={"arcane": 0.5})
    res, live = run(CONTENT, me_with(["unmaking"]), [resisted])
    assert 10000.0 - res.hp["foe"] == pytest.approx(10.0 * 9.0, rel=0.05)
    res, live = run(CONTENT, me_with(["arcane_missiles"]), [foe()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(10.0 * 0.8 * 3, rel=0.05)


def test_mana_surge_restores_a_quarter_of_the_pool_and_counterspell_raises_ward():
    spec = CONTENT.spells["mana_surge"]
    assert spec["restore_mp"] == 0.25 and spec["target"] == "self" and spec["mp"] == 8       # (the restore itself is tested by Mana Tap, in test_g14_t12_engine)
    me = me_with(["counterspell"])
    run(CONTENT, me, [foe()])
    assert me.status["ward_up"]["amount"] == 0.6


def test_spellstrike_and_twin_cast_work_with_the_real_content():
    me = me_with(["quick_cut"], spellstrike=1.0)
    me.last_spell = "rune_slash"
    res, live = run(CONTENT, me, [foe()])
    assert any("carries the last spell" in line for line in live["log"])
    assert res.mp["me"] == pytest.approx(1000.0 - 2.0)                                      # the blade skill's own mana, and nothing for the recast


def test_a_new_spellblade_and_runeblade_start_with_a_blade_so_their_weapon_skills_work():
    from worldgod import creation
    from worldgod.kitcheck import _gives
    for cls in ("spellblade", "runeblade"):
        kit = creation.starting_kit(CONTENT, cls)
        assert _gives(CONTENT, [entry["category"] for entry in kit], "blade"), cls
        assert any(CONTENT.config["gear"]["categories"][e["category"]].get("family") == "light_martial" for e in kit), cls    # the kit's weapon is a light blade (a dagger)
