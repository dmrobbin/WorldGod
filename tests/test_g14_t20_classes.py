"""G14 T20 (docs/CLASS_TREES_G14.md, CLASS_TREES.md "Martial session 4"): the Pikeman, the Halberdier, the Dragoon; the Reaver, the Marauder, the Ravager; the Sentinel, the Shieldwall, the Bastion,
the Vanguard and the Lord of the Line.

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; the names are unique; the classes open where the design says;
each class's card renders; the polearm and shield skills ask for their gear; and what the passives and the abilities say they do, the fight does. (The engine pieces are in test_g14_t20_engine.py.)"""
import copy
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import Combatant, combatant_of_person, fight, stat_mod
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.progression import class_needs
from worldgod.skills import usable_now
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "pikeman": {"Long Arm": (1, True), "Pike Thrust": (1, True), "Set for Charge": (4, False), "Hold the Line": (6, True), "Pike Stab": (9, False), "Keep Them Back": (12, True), "Sweep": (15, False),
                "Shield of Spears": (18, False)},
    "halberdier": {"Halberd Mastery": (1, True), "Halberd Cleave": (1, False), "Hook and Pull": (8, True), "Halberd Thrust": (15, False), "Bulwark of Steel": (22, True),
                   "Whirling Polearm": (30, False)},
    "dragoon": {"Sky Lancer": (1, True), "Jump": (1, False), "Dragon's Reach": (10, True), "Aerial Mastery": (20, True), "Lance Charge": (35, False), "Dragon Dive": (50, False),
                "Dragonfall": (100, False)},
    "reaver": {"Blood Hunger": (1, True), "Reaver's Cut": (1, True), "Reaver's Sweep": (4, False), "Savage": (6, True), "Rend": (9, False), "Feast": (12, True), "Taunting Roar": (15, False),
               "War Paint": (18, False)},
    "marauder": {"Frenzy": (1, True), "Marauder's Blow": (1, False), "Blood Spray": (8, True), "Savage Arc": (15, False), "Thirst": (22, True), "Reckless Swing": (30, False)},
    "ravager": {"Endless Hunger": (1, True), "Ravaging Strike": (1, False), "Killing Spree": (10, True), "Death Wish": (20, True), "Carnage": (35, False), "Blood Rage": (50, False),
                "Red Harvest": (100, False)},
    "sentinel": {"Shield Training": (1, True), "Sentinel's Bash": (1, True), "Shield Rush": (4, False), "Stalwart": (6, True), "Guard Ally": (9, False), "Iron Wall": (12, True), "Provoke": (15, False),
                 "Steady": (18, False)},
    "shieldwall": {"Phalanx": (1, True), "Shieldwall Bash": (1, False), "Cover": (8, True), "Bulwark Charge": (15, False), "Unbowed": (22, True), "Close Ranks": (30, False)},
    "bastion": {"Living Fortress": (1, True), "Bastion Crush": (1, False), "Aegis": (10, True), "Last Stand": (20, True), "Rampart": (35, False), "Defiance": (50, False),
                "Unbreakable Wall": (100, False)},
    "vanguard": {"Shield Fighter": (1, True), "Shield Charge": (1, False), "Momentum Guard": (8, True), "Shield Slam": (15, False), "Spearhead": (22, True), "Breakthrough": (30, False)},
    "lord_of_the_line": {"Line Breaker": (1, True), "Ram": (1, False), "Rally Point": (10, True), "Iron Advance": (20, True), "Shield Storm": (35, False), "Vanguard's Oath": (50, False),
                         "Unstoppable Advance": (100, False)},
}
TIERS = {"pikeman": "basic", "halberdier": "advanced", "dragoon": "epic", "reaver": "basic", "marauder": "advanced", "ravager": "epic", "sentinel": "basic", "shieldwall": "advanced", "bastion": "epic",
         "vanguard": "advanced", "lord_of_the_line": "epic"}
OPENS = {"halberdier": {"pikeman": 10}, "dragoon": {"halberdier": 25}, "marauder": {"reaver": 10}, "ravager": {"marauder": 25}, "shieldwall": {"sentinel": 10}, "bastion": {"shieldwall": 25},
         "vanguard": {"sentinel": 10}, "lord_of_the_line": {"vanguard": 25}}
PATH = {"pikeman": ["pikeman"], "halberdier": ["pikeman", "halberdier"], "dragoon": ["pikeman", "halberdier", "dragoon"], "reaver": ["reaver"], "marauder": ["reaver", "marauder"],
        "ravager": ["reaver", "marauder", "ravager"], "sentinel": ["sentinel"], "shieldwall": ["sentinel", "shieldwall"], "bastion": ["sentinel", "shieldwall", "bastion"],
        "vanguard": ["sentinel", "vanguard"], "lord_of_the_line": ["sentinel", "vanguard", "lord_of_the_line"]}
MEDIUM = "Needs a medium weapon or a polearm."
POLEARM = "Needs a polearm or a spear."
MARTIAL = "Needs a martial weapon or a ranged weapon."
SHIELD = "Needs a shield."
WEAPON = {"pikeman": MEDIUM, "halberdier": MEDIUM, "dragoon": POLEARM, "reaver": MARTIAL, "marauder": MARTIAL, "ravager": MARTIAL, "sentinel": SHIELD, "shieldwall": SHIELD, "bastion": SHIELD,
          "vanguard": SHIELD, "lord_of_the_line": SHIELD}
EPIC_SIGNATURE = {"dragoon": "dragonfall", "ravager": "red_harvest", "bastion": "unbreakable_wall", "lord_of_the_line": "unstoppable_advance"}
SHIELD_LINE = ("sentinel", "shieldwall", "bastion", "vanguard", "lord_of_the_line")
POLE_LINE = ("pikeman", "halberdier", "dragoon")
OLD_IDS = ("pikeman_identity", "halberdier_identity", "reaver_identity", "marauder_identity", "sentinel_identity", "shieldwall_identity")
OLD_ABILITIES = ("scorched_camp", "shield_bash")


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": PATH[cls], "level": level})
    return world, person


def armed(cls, level, category=None, shield=None):
    """A hero with a weapon in the right hand and, for the shield line, a shield (a built hero holds nothing). A polearm for the pole line, a mace for the shield line, an axe for the reavers."""
    from worldgod.gear import equip, make_item
    from worldgod.skills import update_passives
    world, person = make(cls, level)
    category = category or ("spear" if cls in POLE_LINE else "mace" if cls in SHIELD_LINE else "hand_axe")
    if category != "none":
        make_item(world, "capital", category, "iron", "C", owner=person.id)
    if shield is None:
        shield = cls in SHIELD_LINE
    if shield:
        make_item(world, "capital", "medium_shield", "iron", "C", owner=person.id)
    equip(world, person)
    update_passives(world, CONTENT, 0, only=person)
    return world, person


def hero(cls, level, category=None, shield=None):
    world, person = armed(cls, level, category, shield)
    return combatant_of_person(world, person)


def foe(key="dummy", hp=100000.0, stunned=True, **extra):
    """A foe that does nothing; asleep for the whole fight unless it is asked not to be."""
    if stunned:
        extra.setdefault("status", {"asleep": {"turns": 99, "amount": 1.0}})
    return Combatant(key=key, name=key, side="foes", hp=hp, max_hp=hp, attack=0.0, armour=0.0, speed=1.0, stats={"STR": 10.0, "CON": 10.0}, **extra)


def play(c, steps, foes=None, rounds=None, seed=1):
    """A fight of one hero doing the steps in order, ("ability", id) or ("blow",), against sleeping dummies (unless given foes); the result and the log. Nothing misses and nothing is a
    critical blow unless the hero already has crit_chance 1.0."""
    keep = c.crit_chance == 1.0
    c.crit_chance = 1.0 if keep else 0.0
    if not keep:
        c.scoped = [e for e in c.scoped if e["key"] != "crit_chance"]
    c.mp = c.mp_max = 1000.0
    c.abilities = sorted({s[1] for s in steps if s[0] == "ability"})
    foes = foes or [foe()]
    plan = list(steps)

    def pick(actor, allies, enemies):
        step = plan.pop(0) if plan else ("blow",)
        target = sorted((e for e in enemies if e.hp > 0), key=lambda e: e.key)[0]
        return (*step, target) if step[0] == "blow" else (step[0], step[1], target)
    live = {"log": []}
    content = copy.deepcopy(CONTENT)
    content.config["combat"].update({"max_rounds": rounds or len(steps), "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    res = fight(content, random.Random(seed), [c], foes, can_flee=False, live=live, controllers={c.key: pick})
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
            if level == 100:
                assert spec["mp"] == 30
        else:
            assert spec["mp"] == 0


def test_no_old_filler_is_left_and_the_orphans_are_gone():
    for sid in OLD_IDS:
        assert sid not in CONTENT.skills
    for ability in OLD_ABILITIES:
        assert ability not in CONTENT.abilities and ability not in CONTENT.actions
    assert CONTENT.skills["hold_the_line"]["class"] == "pikeman" and CONTENT.skills["iron_wall"]["class"] == "sentinel" and CONTENT.skills["line_breaker"]["class"] == "lord_of_the_line"


def test_the_names_are_unique():
    assert not label_collisions(CONTENT)


def test_the_classes_open_where_the_design_says():
    for cls, tier in TIERS.items():
        assert CONTENT.classes[cls]["tier"] == tier and CONTENT.classes[cls]["family"] == "martial"
    for cls, needs in OPENS.items():
        assert class_needs(CONTENT.classes[cls]) == (needs, "all"), cls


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


# --- the gear the skills ask for -------------------------------------------------------------------------------------------------------------------

def test_long_arm_and_sky_lancer_count_only_with_a_polearm_or_a_spear():
    for category, ok in (("spear", True), ("halberd", True), ("mace", False), ("hand_axe", False)):
        assert bool(hero("pikeman", 30, category).reach) == ok, category
        lancer = [e for e in hero("dragoon", 30, category).scoped if e["key"] == "attack" and e["amount"] == pytest.approx(0.12)]
        assert bool(lancer) == ok, category
    world, person = armed("dragoon", 30, "mace")
    assert not usable_now(world, person, "jump")
    world, person = armed("dragoon", 30, "spear")
    assert usable_now(world, person, "jump")


def test_the_pikemans_thrusts_work_with_a_medium_weapon_or_a_polearm():
    for category in ("spear", "halberd", "mace"):
        world, person = armed("pikeman", 30, category)
        assert usable_now(world, person, "pike_thrust"), category


def test_the_shield_line_skills_grey_out_without_a_shield():
    for cls, sid in (("sentinel", "sentinels_bash"), ("shieldwall", "shieldwall_bash"), ("vanguard", "shield_charge"), ("lord_of_the_line", "ram"), ("bastion", "bastion_crush")):
        world, person = armed(cls, 100, shield=True)
        assert usable_now(world, person, sid), cls
        world, person = armed(cls, 100, shield=False)
        assert not usable_now(world, person, sid), cls


def test_shield_training_gives_block_only_with_a_shield_and_living_fortress_always():
    assert hero("sentinel", 30, shield=True).block >= 0.2
    assert hero("sentinel", 30, shield=False).block == pytest.approx(0.0)
    bare = hero("bastion", 30, shield=False)
    assert bare.block == pytest.approx(0.1)
    assert hero("bastion", 30, shield=True).block > bare.block


def test_unbowed_cannot_be_frightened_or_delayed():
    c = hero("shieldwall", 30)
    assert c.status_resist.get("fear") == 1.0 and c.status_resist.get("act_later") == 1.0


def test_the_pikemans_passives_are_built_into_the_hero():
    c = hero("halberdier", 30)
    assert c.ak.get("keep_back") == pytest.approx(10) and c.ak.get("strip_guard")
    assert c.ak.get("set_power") == pytest.approx(0.5) and c.ak.get("set_stagger") == pytest.approx(0.25)
    assert any(e["key"] == "armour" and e.get("ally_beside") for e in c.scoped)
    d = hero("dragoon", 30)
    assert d.ak.get("aerial") == pytest.approx(0.2)
    assert any(e["key"] == "hit" and e.get("vs_row") == "back" for e in d.scoped)


def test_the_reavers_passives_are_built_into_the_hero():
    r = hero("reaver", 30)
    assert "bloodlust" in r.stack_rules and r.stack_rules["bloodlust"]["fade_step"] == 1
    assert r.stack_rules["bloodlust"]["max"] == 10
    assert hero("ravager", 30).stack_rules["bloodlust"]["max"] == 20
    m = hero("marauder", 30)
    assert m.ak.get("frenzy") == 5 and m.ak.get("blood_spray") == pytest.approx(0.5)
    v = hero("ravager", 30)
    assert v.ak.get("kill_refund") and v.ak.get("feast_double") == pytest.approx(0.3)


def test_the_shield_lines_passives_are_built_into_the_hero():
    assert hero("shieldwall", 30).ak.get("cover_chance") == pytest.approx(0.25)
    assert hero("shieldwall", 30).ak.get("beside_armour") == pytest.approx(0.1)
    b = hero("bastion", 30)
    assert b.ally_block == pytest.approx(1.0) and b.ak.get("block_low") == pytest.approx(0.25)
    assert hero("sentinel", 30).ak.get("block_heal") == pytest.approx(0.05)
    assert hero("vanguard", 30).ak.get("skill_block") == pytest.approx(0.15)
    lord = hero("lord_of_the_line", 30)
    assert lord.ak.get("rally_stagger") == pytest.approx(0.05) and lord.ak.get("block_to_hit")


# --- what the abilities do ---------------------------------------------------------------------------------------------------------------------------

def test_the_pikemans_abilities_do_what_they_say():
    res, live = play(hero("pikeman", 30), [("ability", "pike_stab")])
    assert took(res) > 0
    c = hero("pikeman", 30)
    target = foe()
    play(c, [("ability", "pike_stab")], foes=[target])
    assert "bleed" in target.status
    res, live = play(hero("pikeman", 30), [("ability", "sweep")], foes=[foe("a"), foe("b")])
    assert took(res, "a") > 0 and took(res, "b") > 0


def test_shield_of_spears_gives_the_status():
    c = hero("pikeman", 30)
    play(c, [("ability", "shield_of_spears")])
    assert c.status["spears"]["amount"] == pytest.approx(0.3)


def test_halberd_and_dragoon_abilities_hit_where_they_say():
    res, live = play(hero("halberdier", 30), [("ability", "whirling_polearm")], foes=[foe("a"), foe("b"), foe("c")])
    assert took(res, "a") > 0 and took(res, "c") > 0
    res, live = play(hero("halberdier", 30), [("ability", "halberd_cleave")], foes=[foe("a"), foe("b"), foe("c")])
    assert took(res, "a") > 0 and took(res, "b") > 0 and took(res, "c") == 0
    res, live = play(hero("dragoon", 100), [("ability", "dragon_dive")], foes=[foe("a"), foe("b")], rounds=2)
    assert took(res, "a") > 0 and took(res, "a") == pytest.approx(took(res, "b"))


def test_dragonfall_hits_its_mark_hardest_after_two_turns():
    res, live = play(hero("dragoon", 100), [("ability", "dragonfall")], foes=[foe("a"), foe("b")], rounds=4)
    assert took(res, "a") > took(res, "b") > 0


def test_the_reavers_cuts_bleed_and_rend_bleeds_harder():
    light, heavy = foe(), foe()
    play(hero("reaver", 30), [("ability", "reavers_cut")], foes=[light])
    play(hero("reaver", 30), [("ability", "rend")], foes=[heavy])
    assert light.status["bleed"]["amount"] == pytest.approx(3.0) and heavy.status["bleed"]["amount"] == pytest.approx(6.0)


def test_taunting_roar_and_war_paint_give_their_statuses():
    res, live = play(hero("reaver", 30), [("ability", "taunting_roar")])
    assert said(live, "Test taunt for 2 turns")
    c = hero("reaver", 30)
    play(c, [("ability", "war_paint")])
    assert c.status["attack_up"]["amount"] == pytest.approx(0.15) and c.status["armour_down"]["amount"] == pytest.approx(0.10)


def test_the_marauders_blows_and_the_ravagers_hit_hard():
    res, live = play(hero("marauder", 30), [("ability", "savage_arc")], foes=[foe("a"), foe("b")])
    assert took(res, "a") > 0 and took(res, "b") > 0
    c = hero("marauder", 30)
    play(c, [("ability", "reckless_swing")])
    assert c.status["vulnerable"]["amount"] == pytest.approx(0.2)
    res, live = play(hero("ravager", 100), [("ability", "red_harvest")], foes=[foe("a"), foe("b")])
    assert took(res, "a") > 0 and took(res, "b") > 0


def test_ravaging_strike_hits_harder_with_bloodlust_and_carnage_builds_it():
    c = hero("ravager", 30)
    res, live = play(c, [("ability", "ravaging_strike")])
    plain = took(res)
    c = hero("ravager", 30)
    c.stacks["bloodlust"] = 10
    res, live = play(c, [("ability", "ravaging_strike")])
    assert took(res) > plain
    assert CONTENT.abilities["carnage"]["stack_gain"] == {"bloodlust": 1}
    both = [foe("a"), foe("b")]
    res, live = play(hero("ravager", 35), [("ability", "carnage"), ("ability", "ravaging_strike")], foes=both)
    after = took(res, "a")
    res, live = play(hero("ravager", 35), [("ability", "carnage")], foes=[foe("a"), foe("b")])
    carnage_alone = took(res, "a")
    res, live = play(hero("ravager", 35), [("ability", "ravaging_strike")], foes=[foe("a"), foe("b")])
    assert after - carnage_alone > took(res, "a")                  # the strike after the carnage hits harder than a strike on its own


def test_blood_rage_keeps_the_hero_standing():
    c = hero("ravager", 50)
    play(c, [("ability", "blood_rage")])
    assert "last_stand" in c.status


def test_the_sentinels_taunts_and_bash():
    res, live = play(hero("sentinel", 30), [("ability", "shield_rush")])
    assert said(live, "Test gains taunt for 2 turns")
    res, live = play(hero("sentinel", 30), [("ability", "provoke")])
    assert said(live, "Test taunt for 1 turns")
    c = hero("sentinel", 30)
    play(c, [("ability", "steady")])
    assert c.status["block_up"]["amount"] == pytest.approx(0.25)
    c = hero("sentinel", 30)
    c.crit_chance = 1.0
    res, live = play(c, [("ability", "sentinels_bash")], foes=[foe(status={})])
    assert said(live, "dummy is staggered for 1 turn")
    res, live = play(hero("sentinel", 30), [("ability", "sentinels_bash")], foes=[foe(status={})])
    assert not said(live, "dummy is staggered for")                       # a blow that is no critical one stuns no one


def test_the_shield_lines_bashes_stagger_slow_and_strike_first():
    for cls, aid, key in (("bastion", "bastion_crush", "staggered"), ("shieldwall", "shieldwall_bash", "slow"), ("vanguard", "shield_slam", "staggered")):
        res, live = play(hero(cls, 30), [("ability", aid)], foes=[foe(status={})])
        assert said(live, f"dummy is {key} for"), aid
    res, live = play(hero("vanguard", 30), [("ability", "shield_charge")])
    assert said(live, "Test gains act_first")


def test_close_ranks_rampart_and_defiance_give_their_statuses():
    c = hero("shieldwall", 30)
    play(c, [("ability", "close_ranks")])
    assert c.status["armour_up"]["amount"] == pytest.approx(0.2)
    c = hero("bastion", 50)
    play(c, [("ability", "rampart")])
    assert c.status["resist_up"]["amount"] == pytest.approx(0.2)
    c = hero("bastion", 50)
    play(c, [("ability", "defiance")])
    assert c.status["resist_up"]["amount"] == pytest.approx(0.4) and "taunt" in c.status


def test_unbreakable_wall_guards_the_party_and_doubles_the_block():
    c = hero("bastion", 100)
    play(c, [("ability", "unbreakable_wall")])
    assert "block_double" in c.status


def test_the_lords_skills_do_what_they_say():
    res, live = play(hero("lord_of_the_line", 35), [("ability", "shield_storm")], foes=[foe("a"), foe("b")])
    assert took(res, "a") > 0 and took(res, "a") == pytest.approx(took(res, "b"))
    c = hero("lord_of_the_line", 50)
    play(c, [("ability", "vanguards_oath")])
    assert c.status["attack_up"]["amount"] == pytest.approx(0.15) and c.status["armour_up"]["amount"] == pytest.approx(0.15)
    a, b = foe("a", status={}), foe("b", status={})
    res, live = play(hero("lord_of_the_line", 100), [("ability", "unstoppable_advance")], foes=[a, b])
    assert said(live, "stagger") and took(res, "a") + took(res, "b") > 0


def test_the_numbers_in_the_descriptions_are_the_numbers_the_abilities_use():
    for aid, power in (("pike_thrust", 1.4), ("pike_stab", 1.0), ("sweep", 0.7), ("halberd_thrust", 1.7), ("jump", 2.5), ("dragonfall", 5.0), ("reavers_cut", 1.3), ("rend", 0.9),
                       ("marauders_blow", 1.6), ("reckless_swing", 2.2), ("ravaging_strike", 2.0), ("red_harvest", 1.5), ("sentinels_bash", 1.0), ("shield_rush", 0.9), ("bastion_crush", 1.5),
                       ("shield_charge", 1.4), ("ram", 1.8), ("shield_storm", 1.0), ("unstoppable_advance", 1.5)):
        assert CONTENT.abilities[aid]["power"] == power, aid
        assert f"{power * 100:.0f}%" in CONTENT.abilities[aid]["description"], aid
