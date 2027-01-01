"""G14 T21 (docs/CLASS_TREES_G14.md, CLASS_TREES.md "Cleric trees"): the Order Cleric, the High Priest, the Saint; the Chaos Cleric, the Inquisitor, the Grand Inquisitor.

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; the names are unique (Smite and Devotion are the two
declared pairs); the classes open where the design says; each class's card renders; and what the passives and the abilities say they do, the fight does."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import codex, progression, roster
from worldgod.combat import Combatant, combatant_of_person, fight, stat_mod
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.progression import class_needs
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "order_cleric": {"Order Cleric Spell Book": (1, True), "Devotion": (1, True), "Healing Light": (1, True), "Purify": (4, False), "Faithful Shield": (6, True), "Blessing": (9, False), "Mending Prayer": (12, True), "Smite": (1, False),
                     "Sanctuary of Light": (18, False)},
    "high_priest": {"Radiance": (1, True), "Greater Heal": (1, False), "Blessed Ground": (8, True), "Holy Ward": (15, False), "Shepherd": (22, True), "Prayer of Mending": (30, False)},
    "saint": {"Blessed Hands": (1, True), "Divine Light": (1, False), "Miracle Worker": (10, True), "Halo": (20, True), "Resurrection": (35, False), "Divine Intervention": (50, False),
              "Ascension": (100, False)},
    "chaos_cleric": {"Chaos Cleric Spell Book": (1, True), "Devotion": (1, True), "Smite": (1, True), "Brand": (4, False), "Zeal": (6, True), "Battle Prayer": (9, False), "Holy Wrath": (12, True), "Penance": (15, False),
                     "Mend Wounds": (18, False)},
    "inquisitor": {"Judgement": (1, True), "Condemn": (1, False), "Interrogate": (8, True), "Purging Flame": (15, False), "Fervour": (22, True), "Verdict": (30, False)},
    "grand_inquisitor": {"Sentence": (1, True), "Execute": (1, False), "Inquisition": (10, True), "Unrepentant": (20, True), "Pyre": (35, False), "Zealot's Fury": (50, False),
                         "Final Judgement": (100, False)},
}
TIERS = {"order_cleric": "basic", "high_priest": "advanced", "saint": "epic", "chaos_cleric": "basic", "inquisitor": "advanced", "grand_inquisitor": "epic"}
SIDES = {"order_cleric": "order", "high_priest": "order", "saint": "order", "chaos_cleric": "chaos", "inquisitor": "chaos", "grand_inquisitor": "chaos"}
OPENS = {"high_priest": {"order_cleric": 10}, "saint": {"high_priest": 25}, "inquisitor": {"chaos_cleric": 10}, "grand_inquisitor": {"inquisitor": 25}}
PATH = {"order_cleric": ["order_cleric"], "high_priest": ["order_cleric", "high_priest"], "saint": ["order_cleric", "high_priest", "saint"], "chaos_cleric": ["chaos_cleric"],
        "inquisitor": ["chaos_cleric", "inquisitor"], "grand_inquisitor": ["chaos_cleric", "inquisitor", "grand_inquisitor"]}
EPIC_SIGNATURE = {"saint": "ascension", "grand_inquisitor": "final_judgement"}
OLD_IDS = ("divine_office", "hallowed", "benediction_rite", "consecrated_hands", "liturgy", "holy_sanctum", "blessed_mend", "high_office", "inquisitors_zeal", "interrogation", "zeal_watch", "dread_question",
           "hunt_heresy", "purge_word", "inquisitors_law", "inquisitors_inquiry", "sainthood", "saints_mend", "miracle_of_hands", "holy_patience", "saints_blessing", "eternal_light", "grand_zeal", "purge",
           "judgment", "inquisitors_fury", "unyielding_law", "hunt_eternal", "final_judgment", "grand_zeal_ii")
LIST = ["weaken", "vulnerable", "slow", "blind", "root", "fear", "silence", "charm", "mark", "poison", "bleed", "burn"]


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": PATH[cls], "level": level})
    return world, person


def hero(cls, level):
    world, person = make(cls, level)
    return combatant_of_person(world, person)


def ally(key, hp=100.0, max_hp=1000.0, **extra):
    c = Combatant(key=key, name=key, side="party", hp=max_hp, max_hp=max_hp, attack=0.0, armour=0.0, speed=1.0, stats={"STR": 10.0, "CON": 10.0, "WIS": 10.0}, **extra)
    c.hp = hp
    return c


def foe(key="dummy", hp=100000.0, stunned=True, attack=0.0, speed=1.0, **extra):
    if stunned:
        extra.setdefault("status", {"asleep": {"turns": 99, "amount": 1.0}})
    return Combatant(key=key, name=key, side="foes", hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, stats={"STR": 10.0, "CON": 10.0}, **extra)


def play(c, steps, allies=(), foes=None, rounds=None, seed=1):
    """A fight of the hero (and the allies) doing the steps in order, (ability id, the key of who it is aimed at; none is the first foe) or ("blow",); the result and the log. Nothing misses and
    nothing is a critical blow."""
    c.crit_chance = 0.0
    c.scoped = [e for e in c.scoped if e["key"] != "crit_chance"]
    c.mp = c.mp_max = 1000.0
    c.abilities = sorted({s[0] for s in steps if s[0] != "blow"})
    foes = foes or [foe()]
    plan = list(steps)

    def pick(actor, mates, enemies):
        step = plan.pop(0) if plan else ("blow",)
        everyone = {x.key: x for x in list(mates) + list(enemies)}
        first = sorted((e for e in enemies if e.hp > 0), key=lambda e: e.key)[0]
        if step[0] == "blow":
            return ("blow", first)
        return ("ability", step[0], everyone[step[1]] if len(step) > 1 else first)
    live = {"log": []}
    content = copy.deepcopy(CONTENT)
    content.config["combat"].update({"max_rounds": rounds or len(steps), "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    res = fight(content, random.Random(seed), [c, *allies], foes, can_flee=False, live=live, controllers={c.key: pick})
    return res, live


def took(res, key="dummy", start=100000.0):
    return start - res.hp[key]


def said(live, text):
    return any(text in line for line in live["log"])


def test_the_content_is_valid():
    assert validate_content(CONTENT) == []


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_has_the_skills_of_the_design_at_their_levels_and_its_starred_core(cls):
    have = {label: (level, core) for label, (level, core, _) in skills_of(cls).items()}
    assert have == DESIGN[cls]
    assert sum(1 for core in DESIGN[cls].values() if core[1]) >= 3


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_every_active_skill_has_its_action_and_ability_and_asks_for_no_gear(cls):
    for label, (level, core, sid) in skills_of(cls).items():
        spec = CONTENT.skills[sid]
        assert spec["description"] and not spec["description"].endswith(" ")
        assert "Needs" not in spec["description"] and spec.get("gear", "any") == "any"
        if spec["kind"] == "active":
            assert spec["action"] in CONTENT.actions and spec["ability"] in CONTENT.abilities
            assert CONTENT.actions[spec["action"]]["requires"]["skill"] == sid and CONTENT.actions[spec["action"]]["effects"]["ability_hit"] == spec["ability"]
            ability = CONTENT.abilities[spec["ability"]]
            assert ability["mp"] == spec["mp"] == CONTENT.actions[spec["action"]]["requires"]["mp"]
            assert not ability.get("spell")
            assert ability["description"] == spec["description"] and spec["description"].endswith(f"Costs {spec['mp']:g} mana.")
            if level == 100:
                assert spec["mp"] == 30
        else:
            assert spec["mp"] == 0


def test_the_old_noble_faith_skills_of_the_four_classes_are_gone():
    for sid in OLD_IDS:
        assert sid not in CONTENT.skills
    for cls in ("high_priest", "inquisitor", "saint", "grand_inquisitor"):
        assert {s["class"] for s in CONTENT.skills.values() if s.get("class") == cls} == {cls}
        assert all(sid.split("_")[0] not in ("noble",) for sid in skills_of(cls))


def test_the_names_are_unique_apart_from_the_two_declared_pairs():
    assert not label_collisions(CONTENT)
    pairs = {entry["label"]: entry["max"] for entry in CONTENT.config["skills"]["shared_labels"]}
    assert pairs["Smite"] == 2 and pairs["Devotion"] == 2
    for label in ("Smite", "Devotion"):
        assert sum(1 for s in CONTENT.skills.values() if s.get("label") == label) == 2


def test_the_classes_open_where_the_design_says():
    for cls, tier in TIERS.items():
        spec = CONTENT.classes[cls]
        assert spec["tier"] == tier and spec["caste"] == "combat" and spec["family"] == "faith" and spec["side"] == SIDES[cls] and spec["mana_stat"] == "WIS"
    for cls, needs in OPENS.items():
        assert class_needs(CONTENT.classes[cls]) == (needs, "all"), cls


def test_the_roster_counts_the_clerics_and_the_old_noble_faith_ladder_is_the_evangelist_alone():
    assert roster.problems(CONTENT) == []
    noble = [c for c, v in CONTENT.classes.items() if v.get("caste") == "noble" and v.get("family") == "faith"]
    assert "evangelist" in noble and not {"high_priest", "inquisitor", "saint", "grand_inquisitor"} & set(noble)


def test_each_epics_signature_skill_is_level_100():
    for cls, sid in EPIC_SIGNATURE.items():
        assert CONTENT.skills[sid]["level"] == 100 and CONTENT.skills[sid]["kind"] == "active"
        world, person = make(cls, 99)
        assert sid not in person.skills
        world, person = make(cls, 100)
        assert sid in person.skills


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person = make(PATH[cls][0], 30)
    card = progression.preview(world, CONTENT, person, cls)
    assert card
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


# --- the passives, read in a built hero ------------------------------------------------------------------------------------------------------------

def test_the_order_lines_passives_are_built_into_the_hero():
    c = hero("order_cleric", 30)
    assert c.stack_rules["devotion"] == {"max": 5, "hit": 0, "kill": 0, "heal": 1} and c.ak["heal_ward"] == pytest.approx(0.2)
    c = hero("high_priest", 30)
    assert c.ak["heal_power"] == pytest.approx(0.15) and c.ak["ally_regen"] == pytest.approx(0.03) and c.ak["shepherd"] == pytest.approx(0.3)
    c = hero("saint", 30)
    assert c.stack_rules["devotion"]["max"] == 8 and c.ak["heal_power"] == pytest.approx(0.40) and c.ak["halo"] == pytest.approx(0.10)


def test_the_chaos_lines_passives_are_built_into_the_hero():
    c = hero("chaos_cleric", 30)
    assert c.stack_rules["devotion"] == {"max": 5, "hit": 0, "kill": 0, "heal": 0}
    assert any(e["key"] == "attack" and e["amount"] == pytest.approx(0.1) and e.get("with_stack") == "devotion" and e["applies_to"] == ("skill",) for e in c.scoped)
    c = hero("inquisitor", 30)
    assert c.stack_rules["devotion"]["kill"] == 2 and c.ak["debuff_longer"] == pytest.approx(1.0)
    assert any(e["key"] == "attack" and e["amount"] == pytest.approx(0.15) and "burn" in e["foe_has"] and "stagger" in e["foe_has"] for e in c.scoped)
    c = hero("grand_inquisitor", 30)
    assert c.stack_rules["devotion"]["max"] == 8 and c.ak["burn_spread"]
    assert any(e["key"] == "attack" and e["amount"] == pytest.approx(0.25) and e.get("foe_hp_below") == 0.5 for e in c.scoped)


def test_zeal_and_judgement_and_sentence_count_only_where_they_say():
    c = hero("grand_inquisitor", 30)
    healthy, bleeding, weak = foe(status={}), foe(status={"bleed": {"turns": 3, "amount": 1.0}}), foe(status={})
    weak.hp = 1000.0
    base = stat_mod(c, "attack", "skill", "ranged", "radiant", healthy)
    assert stat_mod(c, "attack", "skill", "ranged", "radiant", bleeding) == pytest.approx(base + 0.15)
    assert stat_mod(c, "attack", "skill", "ranged", "radiant", weak) == pytest.approx(base + 0.25)
    assert stat_mod(c, "attack", "skill", "ranged", "radiant", healthy) == pytest.approx(0.0)
    c.stacks["devotion"] = 1
    assert stat_mod(c, "attack", "skill", "ranged", "radiant", healthy) == pytest.approx(0.10)
    assert stat_mod(c, "attack", "blow", "melee", "slashing", healthy) == pytest.approx(0.0)


# --- what the abilities do ---------------------------------------------------------------------------------------------------------------------------

def test_healing_light_heals_one_ally_and_builds_devotion():
    c = hero("order_cleric", 30)
    wis = c.stats["WIS"]
    a = ally("a", 100.0)
    res, live = play(c, [("healing_light", "a")], allies=[a])
    assert res.hp["a"] == pytest.approx(100.0 + 2.0 * wis * c.might)
    assert said(live, "mends a")


def test_mending_prayer_spends_devotion_for_a_bigger_heal():
    c = hero("order_cleric", 30)
    plain, _ = play(hero("order_cleric", 30), [("mending_prayer",)], allies=[ally("a", 100.0)])
    res, live = play(c, [("healing_light", "a"), ("healing_light", "a"), ("mending_prayer",)], allies=[ally("a", 100.0)])
    assert said(live, "spends its devotion stacks for 20% more")
    wis = c.stats["WIS"] * c.might
    assert res.hp["a"] == pytest.approx(100.0 + 2 * 2.0 * wis + 1.0 * wis * 1.2)
    assert plain.hp["a"] == pytest.approx(100.0 + wis)


def test_purify_removes_the_debuffs_from_one_ally():
    sick = ally("a", 500.0, status={"slow": {"turns": 3, "amount": 0.3}, "poison": {"turns": 3, "amount": 1.0}, "weaken": {"turns": 3, "amount": 0.2}})
    res, live = play(hero("order_cleric", 30), [("purify", "a")], allies=[sick])
    assert not ({"slow", "poison", "weaken"} & set(sick.status))
    assert sorted(CONTENT.abilities["purify"]["effects"]["cleanse"]) == sorted(LIST)


def test_faithful_shield_wards_the_ally_a_heal_reached():
    a = ally("a", 100.0)
    play(hero("order_cleric", 30), [("healing_light", "a")], allies=[a])
    assert a.status["shield"]["amount"] > 0


def test_blessing_and_holy_ward_buff_every_ally():
    a, b = ally("a"), ally("b")
    play(hero("order_cleric", 30), [("blessing",)], allies=[a, b])
    assert a.status["armour_up"]["amount"] == pytest.approx(0.10) and b.status["armour_up"]["amount"] == pytest.approx(0.10)
    a = ally("a")
    play(hero("high_priest", 30), [("holy_ward",)], allies=[a])
    assert a.status["ward_up"]["amount"] == pytest.approx(0.15)


def test_sanctuary_of_light_and_divine_intervention_protect_one_ally():
    res, live = play(hero("order_cleric", 30), [("sanctuary_of_light", "a")], allies=[ally("a")])
    assert said(live, "leaves a last_stand for 1 turns")
    res, live = play(hero("saint", 100), [("divine_intervention", "a")], allies=[ally("a")])
    assert said(live, "leaves a invulnerable for 1 turns")


def test_the_order_smite_hits_one_enemy_for_radiant_damage():
    res, live = play(hero("order_cleric", 30), [("order_smite",)])
    assert took(res) > 0 and said(live, "(radiant)")


def test_greater_heal_heals_more_than_healing_light():
    c = hero("high_priest", 30)
    one, _ = play(hero("high_priest", 30), [("greater_heal", "a")], allies=[ally("a", 100.0)])
    two, _ = play(hero("high_priest", 30), [("healing_light", "a")], allies=[ally("a", 100.0)])
    assert one.hp["a"] > two.hp["a"] > 100.0


def test_radiance_and_blessed_hands_make_the_heals_stronger():
    base = CONTENT.abilities["healing_light"]
    for cls, share in (("order_cleric", 0.0), ("high_priest", 0.15), ("saint", 0.40)):
        c = hero(cls, 100)
        res, _ = play(c, [("healing_light", "a")], allies=[ally("a", 500000.0, 1000000.0)])
        regen = 0.03 * 1000000.0 if cls != "order_cleric" else 0.0   # (Blessed Ground, from the High Priest on)
        assert res.hp["a"] == pytest.approx(500000.0 + regen + base["scale"] * c.stats["WIS"] * c.might * (1 + share))


def test_blessed_ground_mends_the_allies_at_the_start_of_their_turns():
    a = ally("a", 500.0)
    res, live = play(hero("high_priest", 30), [("blessing",)], allies=[a])
    assert res.hp["a"] == pytest.approx(530.0)


def test_shepherd_helps_an_ally_nearly_down_most():
    low, _ = play(hero("high_priest", 30), [("healing_light", "a")], allies=[ally("a", 200.0)])
    high, _ = play(hero("high_priest", 30), [("healing_light", "a")], allies=[ally("a", 500.0)])
    assert (low.hp["a"] - 200.0 - 30.0) == pytest.approx((high.hp["a"] - 500.0 - 30.0) * 1.3)   # (30 is Blessed Ground)


def test_prayer_of_mending_jumps_to_the_two_allies_in_most_need():
    allies = [ally("a1", 100.0), ally("a2", 200.0), ally("a3", 300.0), ally("a4", 400.0)]
    res, _ = play(hero("high_priest", 30), [("prayer_of_mending", "a4")], allies=allies)
    assert res.hp["a4"] > 400.0 and res.hp["a1"] > 100.0 and res.hp["a2"] > 200.0 and res.hp["a3"] == pytest.approx(330.0)   # (only Blessed Ground reached it)


def test_divine_light_heals_every_ally():
    res, _ = play(hero("saint", 100), [("divine_light",)], allies=[ally("a", 100.0), ally("b", 200.0)])
    assert res.hp["a"] > 100.0 and res.hp["b"] > 200.0


def test_halo_makes_the_party_take_less():
    def taken(halo):
        c = hero("saint", 100)
        if not halo:
            c.ak = {k: v for k, v in c.ak.items() if k != "halo"}
        a = ally("a", 1000.0)
        res, _ = play(c, [("blow",)], allies=[a], foes=[foe(stunned=False, attack=100.0, speed=20.0)], rounds=1)
        return (c.max_hp - res.hp["you"]) + (1000.0 - res.hp["a"])
    plain, haloed = taken(False), taken(True)
    assert plain > 0 and haloed == pytest.approx(plain * 0.9)


def test_resurrection_raises_a_fallen_ally_once_a_fight():
    a = ally("a", 1.0)
    res, live = play(hero("saint", 100), [("blow",), ("resurrection", "a"), ("resurrection", "a")], allies=[a], foes=[foe(stunned=False, attack=50.0, speed=20.0)], rounds=3)
    assert said(live, "a falls") and said(live, "raises a") and "a" not in res.fallen
    assert said(live, "no more of Resurrection")


def test_ascension_heals_every_ally_fully_and_clears_the_debuffs():
    sick = ally("a", 10.0, status={"slow": {"turns": 3, "amount": 0.3}, "burn": {"turns": 3, "amount": 1.0}})
    res, _ = play(hero("saint", 100), [("ascension",)], allies=[sick, ally("b", 400.0)])
    assert res.hp["a"] == pytest.approx(1000.0) and res.hp["b"] == pytest.approx(1000.0)
    assert not ({"slow", "burn"} & set(sick.status))
    spec = CONTENT.abilities["ascension"]
    assert spec["heal_full"] and spec["revive"] == {"share": 0.5} and spec["mp"] == 30


def test_the_chaos_smite_builds_devotion_and_holy_wrath_spends_it():
    wrath, _ = play(hero("chaos_cleric", 30), [("holy_wrath",)], foes=[foe("a"), foe("b")])
    res, live = play(hero("chaos_cleric", 30), [("chaos_smite",), ("chaos_smite",), ("holy_wrath",)], foes=[foe("a"), foe("b")])
    assert said(live, "spends its devotion stacks for 30% more")
    smites, _ = play(hero("chaos_cleric", 30), [("chaos_smite",), ("chaos_smite",)], foes=[foe("a"), foe("b")])
    assert took(res, "b") - took(smites, "b") == pytest.approx(took(wrath, "b") * 1.3 * (1.0 + 0.0) / (1 + 0.0), rel=0.2)
    assert took(wrath, "a") == pytest.approx(took(wrath, "b"))


def test_brand_burns_penance_marks_and_mend_wounds_heals_the_caster():
    target = foe(status={})
    play(hero("chaos_cleric", 30), [("brand",)], foes=[target])
    assert target.status["burn"]["amount"] == pytest.approx(3.0)
    target = foe(status={})
    play(hero("chaos_cleric", 30), [("penance",)], foes=[target])
    assert target.status["penance"]["amount"] == pytest.approx(0.1)
    c = hero("chaos_cleric", 30)
    c.hp = c.max_hp * 0.5
    start = c.hp
    res, _ = play(c, [("mend_wounds", "you")])
    assert res.hp["you"] > start


def test_battle_prayer_buffs_the_party_attack():
    a = ally("a")
    play(hero("chaos_cleric", 30), [("battle_prayer",)], allies=[a])
    assert a.status["attack_up"]["amount"] == pytest.approx(0.10)


def test_condemn_silences_and_purging_flame_and_pyre_burn_every_foe():
    res, live = play(hero("inquisitor", 30), [("condemn",)], foes=[foe(status={})])
    assert said(live, "dummy is silence for 2 turns")   # (1, and 1 more from Interrogate)
    a, b = foe("a", status={}), foe("b", status={})
    play(hero("inquisitor", 30), [("purging_flame",)], foes=[a, b])
    assert a.status["burn"]["amount"] == pytest.approx(4.0) and b.status["burn"]["amount"] == pytest.approx(4.0)
    a, b = foe("a", status={}), foe("b", status={})
    play(hero("grand_inquisitor", 100), [("pyre",)], foes=[a, b])
    assert a.status["burn"]["amount"] == pytest.approx(6.0) and b.status["burn"]["amount"] == pytest.approx(6.0)


def test_verdict_spends_devotion_for_more():
    plain, _ = play(hero("inquisitor", 30), [("verdict",)])
    c = hero("inquisitor", 30)
    c.stacks["devotion"] = 3
    res, live = play(c, [("verdict",)])
    assert said(live, "spends its devotion stacks for 60% more") and took(res) > took(plain)


def test_execute_hits_twice_as_hard_below_a_quarter_of_the_hit_points():
    healthy, weak = foe(), foe(hp=100000.0)
    weak.hp = 20000.0
    one, _ = play(hero("grand_inquisitor", 30), [("execute",)], foes=[healthy])
    two, _ = play(hero("grand_inquisitor", 30), [("execute",)], foes=[weak])
    assert (20000.0 - two.hp["dummy"]) > took(one) * 1.5


def test_zealots_fury_makes_the_skills_free_and_final_judgement_fells_the_weak():
    c = hero("grand_inquisitor", 100)
    play(c, [("zealots_fury",)])
    assert "skills_free" in c.status
    weak, strong = foe("a", hp=1000.0), foe("b", hp=100000.0)
    weak.hp = 200.0
    strong.hp = 100000.0
    res, live = play(hero("grand_inquisitor", 100), [("final_judgement",)], foes=[weak, strong])
    assert res.hp["a"] <= 0 and res.hp["b"] > 0 and took(res, "b") > 0


def test_the_numbers_in_the_descriptions_are_the_numbers_the_abilities_use():
    for aid, scale in (("healing_light", 2.0), ("mending_prayer", 1.0), ("order_smite", 1.3), ("greater_heal", 3.0), ("prayer_of_mending", 2.0), ("divine_light", 1.5), ("chaos_smite", 1.3),
                       ("brand", 0.6), ("holy_wrath", 0.8), ("penance", 0.8), ("mend_wounds", 1.2), ("condemn", 2.2), ("purging_flame", 0.7), ("verdict", 2.5), ("execute", 2.0), ("pyre", 1.2),
                       ("final_judgement", 3.0)):
        assert CONTENT.abilities[aid]["scale"] == scale, aid
        assert f"{scale:g}x Wisdom" in CONTENT.abilities[aid]["description"], aid
