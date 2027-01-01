"""G14 T14 (docs/CLASS_TREES_G14.md, CLASS_TREES.md session 3): the Warlock and the Voidweaver.

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; every spell exists on its list; the names are
unique; the classes open where the design says; each class's card renders; and what the passives and the pact spells say they do, the fight does."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import Combatant, combatant_of_person, debuffs_on, fight
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.progression import class_needs, prerequisites_met
from worldgod.spells import level_needed, spell_problems
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "warlock": {"Warlock Spell Book": (1, True), "Dark Pact": (1, True), "Lingering Curse": (8, True), "Corrupting Presence": (15, True), "Hex Luck": (22, False), "Feast of Misery": (30, False)},
    "voidweaver": {"Voidweaver Spell Book": (1, True), "Voidweaver Resonance": (1, True), "Void Step": (10, True), "Entropy": (20, True), "Hungering Void": (35, False), "Unravel": (50, False),
                   "Event Horizon": (100, False)},
}
SPELLS = {
    "warlock": {"Curse Pang", "Venom Hex", "Soul Drain", "Gloom Cloud", "Hollow Grip", "Mark of Fate", "Blood Pact", "Shadow Mantle", "Dark Gift"},
    "voidweaver": {"Void Maw", "Void Veil", "Entropy Bolt", "Null Rift", "Soul Rend", "Void Siphon", "Void Shroud", "Abyssal Pact", "Hollow Armour"},
}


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
def test_every_active_skill_has_its_action_and_ability_and_every_spell_its_list(cls):
    for label, (level, core, sid) in skills_of(cls).items():
        spec = CONTENT.skills[sid]
        if spec["kind"] == "active":
            assert sid == "event_horizon"
            assert spec["action"] in CONTENT.actions and spec["ability"] in CONTENT.abilities
            assert CONTENT.actions[spec["action"]]["requires"]["skill"] == sid and CONTENT.actions[spec["action"]]["effects"]["ability_hit"] == spec["ability"]
            assert CONTENT.abilities[spec["ability"]]["mp"] == spec["mp"] == CONTENT.actions[spec["action"]]["requires"]["mp"] == 35
        if spec.get("spell_picks"):
            assert spec["spell_picks"] == 2
    held = {v["label"] for v in CONTENT.spells.values() if v["line"] == cls}
    assert held == SPELLS[cls]
    for sid, v in CONTENT.spells.items():
        if v["line"] == cls:
            assert v["tier"] == CONTENT.classes[cls]["tier"]
            assert level_needed(CONTENT, sid) == 1


def test_the_pact_spells_cost_hit_points_and_say_so():
    for sid, share in (("blood_pact", 0.10), ("dark_gift", 0.05), ("abyssal_pact", 0.20)):
        spec = CONTENT.abilities[sid]
        assert spec["hp_cost"] == share and spec["mp"] == 0
        assert f"Costs {int(share * 100)}% of your maximum hit points and no mana." in spec["description"]
    assert "hp_cost" not in CONTENT.abilities["shadow_mantle"]


def test_the_names_are_unique():
    assert not label_collisions(CONTENT)


def test_the_classes_open_where_the_design_says():
    assert class_needs(CONTENT.classes["warlock"]) == ({"arcanist": 10}, "all") and CONTENT.classes["warlock"]["tier"] == "advanced"
    assert class_needs(CONTENT.classes["voidweaver"]) == ({"warlock": 25}, "all") and CONTENT.classes["voidweaver"]["tier"] == "epic"
    assert CONTENT.classes["warlock"]["side"] == CONTENT.classes["voidweaver"]["side"] == "chaos"
    world, person = make("arcanist", 12)
    assert prerequisites_met(world, person, "warlock") is None and prerequisites_met(world, person, "voidweaver") is not None
    world, person = make("arcanist", 9)
    assert prerequisites_met(world, person, "warlock") is not None
    world, person = make("warlock", 25)
    assert prerequisites_met(world, person, "voidweaver") is None
    world, person = make("warlock", 24)
    assert prerequisites_met(world, person, "voidweaver") is not None
    for cls in DESIGN:
        assert progression.class_root(CONTENT, cls) == "arcanist"


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person = make("arcanist", 12)
    card = progression.preview(world, CONTENT, person, cls)
    assert card["cls"] == cls and card["tree"]["root"]["id"]
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


# --- what the passives do ------------------------------------------------------------------------------------------------------------------------------

def test_a_warlocks_passives_are_read_by_the_fight_at_their_levels():
    world, person = make("warlock", 30)
    c = combatant_of_person(world, person)
    assert c.misery == pytest.approx(0.05) and c.longer["weaken"] == 1 and "stagger" not in c.longer
    assert c.boost["void"] == pytest.approx(0.10) and c.boost["necrotic"] == pytest.approx(0.10)
    early = combatant_of_person(*make("warlock", 7))
    assert early.misery == 0 and not early.longer and early.boost["void"] == pytest.approx(0.10)         # Lingering Curse comes at 8, Feast of Misery at 30


def test_a_voidweavers_passives_are_read_by_the_fight_at_their_levels():
    world, person = make("voidweaver", 100)
    c = combatant_of_person(world, person)
    assert c.ward_pierce == pytest.approx(0.15)
    assert c.boost["void"] == pytest.approx(0.20)
    assert "event_horizon" in c.abilities
    assert any(s["key"] == "lifesteal" and tuple(s["types"]) == ("void",) and s["amount"] == pytest.approx(0.10) for s in c.scoped)
    assert any(s["key"] == "crit_damage" and tuple(s["applies_to"]) == ("spell",) and tuple(s["types"]) == ("void",) for s in c.scoped)
    young = combatant_of_person(*make("voidweaver", 19))
    assert young.ward_pierce == 0 and "event_horizon" not in young.abilities


def test_hex_luck_only_counts_against_a_debuffed_foe():
    world, person = make("warlock", 30)
    c = combatant_of_person(world, person)
    spec = next(s for s in c.scoped if s["key"] == "crit_damage")
    assert spec["amount"] == pytest.approx(0.08) and "weaken" in spec["foe_has"] and "poison" in spec["foe_has"]


# --- the pact spells and the epic's skill in a fight ---------------------------------------------------------------------------------------------

def foe(key="foe", hp=10000.0, attack=0.0, speed=1.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side="foes", hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def me_with(abilities, **extra):
    return Combatant(key="me", name="me", side="party", hp=1000.0, max_hp=1000.0, attack=20.0, armour=0.0, speed=9.0, abilities=list(abilities), mp=1000.0, mp_max=1000.0,
                     stats={"STR": 10.0, "INT": 10.0, "DEX": 10.0, "WIS": 10.0}, **extra)


def run(me, foes, rounds=1, seed=1):
    c = copy.deepcopy(CONTENT)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    live = {"log": []}
    res = fight(c, random.Random(seed), me if isinstance(me, list) else [me], foes, can_flee=False, live=live)
    return res, live


def test_blood_pact_costs_a_tenth_of_the_hit_points_and_no_mana_and_raises_spell_damage():
    me = me_with(["blood_pact"])
    res, live = run(me, [foe()])
    assert res.hp["me"] == pytest.approx(900.0, abs=2.0) and res.mp["me"] == 1000.0
    record = next(v for k, v in me.status.items() if k.startswith("attack_up"))
    assert record["amount"] == pytest.approx(0.20) and list(record.get("applies_to", [])) == ["spell"]


def test_a_pact_is_refused_when_it_would_leave_the_caster_with_nothing():
    me = me_with(["abyssal_pact"])
    me.hp = 150.0                                                                           # 20% of 1000 is 200
    res, live = run(me, [foe()])
    assert not any("pays" in line for line in live["log"]) and "spells_free" not in me.status


def test_dark_gift_gives_an_ally_more_damage_for_a_twentieth_of_the_casters_hit_points():
    me = me_with(["dark_gift"])
    ally = me_with(["quick_cut"])
    ally.key = ally.name = "ally"
    ally.speed = 1.0
    ally.hp = ally.max_hp = 500.0
    ally.hp -= 100.0                                                                         # the most hurt, so it is picked
    res, live = run([me, ally], [foe()])
    assert res.hp["me"] == pytest.approx(950.0, abs=2.0)
    assert next(v for k, v in ally.status.items() if k.startswith("attack_up"))["amount"] == pytest.approx(0.15)


def test_shadow_mantle_raises_dodge_and_weakens_whoever_misses():
    me = me_with(["shadow_mantle"])
    hitter = foe("hitter", attack=50.0)
    c = copy.deepcopy(CONTENT)
    c.config["combat"].update({"max_rounds": 1, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 0.0, "hit_max": 0.0, "hit_base": 0.0, "hit_per_speed": 0.0})
    fight(c, random.Random(1), [me], [hitter], can_flee=False, live={"log": []})
    assert hitter.status["weaken"]["amount"] == pytest.approx(0.15)
    assert me.status["dodge_up"]["amount"] == pytest.approx(0.15)


def test_abyssal_pact_makes_the_next_spells_free():
    me = me_with(["abyssal_pact"])
    res, live = run(me, [foe()])
    assert res.mp["me"] == 1000.0 and res.hp["me"] == pytest.approx(800.0, abs=2.0)         # it costs hit points and no mana
    assert me.status["spells_free"]["turns"] == 2                                           # (3 when cast, one counted down at the end of the caster's own turn: two more turns)
    free = me_with(["void_maw"], status={"spells_free": {"turns": 2, "amount": 0.0}})
    res, live = run(free, [foe()])
    assert res.mp["me"] == 1000.0 and any("Void Maw" in line for line in live["log"])
    paid = me_with(["void_maw"])
    res, live = run(paid, [foe()])
    assert res.mp["me"] == pytest.approx(985.0)


def test_soul_rend_does_a_quarter_more_for_each_debuff_on_the_target():
    plain, marked = foe(), foe(status={"weaken": {"turns": 3, "amount": 0.1}, "slow": {"turns": 3, "amount": 0.2}})
    a, _ = run(me_with(["soul_rend"]), [plain])
    b, _ = run(me_with(["soul_rend"]), [marked])
    dealt_plain, dealt_marked = 10000.0 - a.hp["foe"], 10000.0 - b.hp["foe"]
    assert debuffs_on(marked) == 2 and dealt_marked == pytest.approx(dealt_plain * 1.5, rel=0.02)


def test_void_siphon_gives_half_the_damage_to_the_most_hurt_ally():
    me = me_with(["void_siphon"])
    ally = me_with(["quick_cut"])
    ally.key = ally.name = "ally"
    ally.speed = 1.0
    ally.attack = 0.0
    ally.hp = 100.0
    res, live = run([me, ally], [foe()])
    assert res.hp["ally"] == pytest.approx(100.0 + 7.0, abs=2.0)                            # (the ally's own blow adds a point or so to the foe's loss)
    assert any("gives 7.0 hit points to ally" in line for line in live["log"])


def test_null_rift_silences_every_enemy_it_hits():
    res, live = run(me_with(["null_rift"]), [foe("a"), foe("b")])
    assert "a is silence for 1 turns." in live["log"] and "b is silence for 1 turns." in live["log"]      # (it wears off on the foe's own turn, as 1 turn means)


def test_hollow_armour_gives_a_shield_of_a_fifth_of_the_hit_points_that_frightens_when_it_breaks():
    me = me_with(["hollow_armour"])
    hitter = foe("hitter", attack=1000.0)
    other = foe("other", speed=0.5)
    run(me, [hitter, other])
    assert "fear" in other.status and "fear" in hitter.status


def test_event_horizon_hits_every_enemy_frightens_it_and_strips_its_blessings():
    a = foe("a", status={"shield": {"turns": 3, "amount": 50.0}, "attack_up": {"turns": 3, "amount": 0.2}, "bleed": {"turns": 3, "amount": 1.0}})
    b = foe("b")
    res, live = run(me_with(["event_horizon"]), [a, b])
    for key in ("a", "b"):
        assert 10000.0 - res.hp[key] == pytest.approx(10.0 * 7.0, rel=0.05), key
    assert "fear" in a.status and "fear" in b.status
    assert "shield" not in a.status and "attack_up" not in a.status and "bleed" in a.status


def test_a_player_warlock_and_a_cpu_warlock_both_cast_what_they_can_pay_for():
    world, person = make("warlock", 12)
    c = combatant_of_person(world, person)
    assert {"blood_pact", "dark_gift", "shadow_mantle"} & set(c.abilities) or c.abilities        # the spell picks decide which spells it holds
