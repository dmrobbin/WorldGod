"""G14 T19 (docs/CLASS_TREES_G14.md, CLASS_TREES.md "Martial session 3: Archer tree" and "Martial session 4: Brawler tree"): the Archer, the Sharpshooter, the Warbow, the Marksman, the Arrowstorm, the
Brawler, the Juggernaut, the Titan, the Martial Artist and the Grandmaster.

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; the names are unique; the classes open where the design says;
each class's card renders; and what the passives and the abilities say they do, the fight does."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import Combatant, combatant_of_person, fight, spell_cost, stat_mod
from worldgod.content import load_content, validate_content
from worldgod.creation import build
from worldgod.progression import class_needs, prerequisites_met
from worldgod.skills import usable_now
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "archer": {"Archer's Eye": (1, True), "Power Shot": (1, True), "Crippling Shot": (4, False), "Keep Distance": (7, True), "Double Shot": (9, False), "Quick Draw": (12, True), "Tether Shot": (15, False),
               "Covering Fire": (18, False)},
    "sharpshooter": {"Dead Aim": (1, True), "Called Shot": (1, False), "Weak Spot": (8, True), "Headshot": (15, False), "Focus": (22, True), "Hawk's Gaze": (30, False)},
    "warbow": {"Heavy Draw": (1, True), "Arrow Hail": (1, False), "Broad Arrows": (8, True), "Fire Arrows": (15, False), "Barrage": (22, True), "Suppressing Fire": (30, False)},
    "marksman": {"Marksman's Calm": (1, True), "Kill Shot": (1, False), "Patient Aim": (10, True), "Armour Seeker": (20, True), "Marked for Death": (35, False), "Bullseye": (50, False),
                 "Perfect Shot": (100, False)},
    "arrowstorm": {"Endless Quiver": (1, True), "Storm of Arrows": (1, False), "Saturation": (10, True), "Wide Spread": (20, True), "Burning Rain": (35, False), "Hail of Steel": (50, False),
                   "Blot Out the Sun": (100, False)},
    "brawler": {"Iron Fists": (1, True), "Jab": (1, True), "Haymaker": (4, False), "Thick Skull": (6, True), "Body Blow": (9, False), "Brawler's Grit": (12, True), "Shove": (15, False),
                "Catch Your Breath": (18, False)},
    "juggernaut": {"Immovable": (1, True), "Juggernaut's Smash": (1, False), "Iron Hide": (8, True), "Ground Shaker": (15, False), "Momentum Body": (22, True), "Bull Rush": (30, False)},
    "titan": {"Titan's Frame": (1, True), "Titan's Crush": (1, False), "Earthshaker": (10, True), "Colossal Strength": (20, True), "Seismic Slam": (35, False), "Stone Body": (50, False),
              "Titan's Fall": (100, False)},
    "martial_artist": {"Flowing Stance": (1, True), "Flurry of Blows": (1, False), "Inner Focus": (8, True), "Pressure Point": (15, False), "Counter Stance": (22, True), "Hundred Fists": (30, False)},
    "grandmaster": {"Perfect Balance": (1, True), "Palm Strike": (1, False), "Way of the Fist": (10, True), "Still Water": (20, True), "Staggering Fist": (35, False), "Ki Surge": (50, False),
                    "Thousand Palms": (100, False)},
}
TIERS = {"archer": "basic", "sharpshooter": "advanced", "warbow": "advanced", "marksman": "epic", "arrowstorm": "epic", "brawler": "basic", "juggernaut": "advanced", "titan": "epic",
         "martial_artist": "advanced", "grandmaster": "epic"}
OPENS = {"sharpshooter": {"archer": 10}, "warbow": {"archer": 10}, "marksman": {"sharpshooter": 25}, "arrowstorm": {"warbow": 25}, "juggernaut": {"brawler": 10}, "titan": {"juggernaut": 25},
         "martial_artist": {"brawler": 10}, "grandmaster": {"martial_artist": 25}}
PATH = {"archer": ["archer"], "sharpshooter": ["archer", "sharpshooter"], "warbow": ["archer", "warbow"], "marksman": ["archer", "sharpshooter", "marksman"], "arrowstorm": ["archer", "warbow", "arrowstorm"],
        "brawler": ["brawler"], "juggernaut": ["brawler", "juggernaut"], "titan": ["brawler", "juggernaut", "titan"], "martial_artist": ["brawler", "martial_artist"],
        "grandmaster": ["brawler", "martial_artist", "grandmaster"]}
BOWS = "Needs a shortbow or a longbow."
LONGBOW = "Needs a longbow."
WEAPON = {"archer": BOWS, "sharpshooter": BOWS, "marksman": BOWS, "warbow": LONGBOW, "arrowstorm": LONGBOW}
EPIC_SIGNATURE = {"marksman": "perfect_shot", "arrowstorm": "blot_out_the_sun", "titan": "titans_fall", "grandmaster": "thousand_palms"}
BOWMEN = ("archer", "sharpshooter", "warbow", "marksman", "arrowstorm")


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": PATH[cls], "level": level})
    return world, person


def armed(cls, level, category=None):
    """A hero with a weapon in the right hand (a built hero holds nothing); a bowman gets his bow."""
    from worldgod.gear import equip, make_item
    from worldgod.skills import update_passives
    world, person = make(cls, level)
    category = category or ("longbow" if cls in ("warbow", "arrowstorm") else "shortbow" if cls in BOWMEN else None)
    if category:
        make_item(world, "capital", category, "iron", "C", owner=person.id)
        equip(world, person)
    update_passives(world, CONTENT, 0, only=person)
    return world, person


def hero(cls, level, category=None):
    world, person = armed(cls, level, category)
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
            if cls in WEAPON and ability["kind"] == "damage":
                assert WEAPON[cls] in spec["description"], sid
            if cls not in WEAPON:
                assert "Needs" not in spec["description"], sid                                  # the Brawler line asks for no weapon: bare hands work
            if level == 100:
                assert spec["mp"] == 30
        else:
            assert spec["mp"] == 0


def test_no_old_filler_is_left_and_the_old_names_went_to_the_tree():
    for cls in ("brawler", "juggernaut", "titan"):
        assert f"{cls}_identity" not in CONTENT.skills
    for ability in ("brawlers_shove", "brawlers_crushing_shove"):
        assert ability not in CONTENT.abilities and ability not in CONTENT.actions
    assert CONTENT.skills["immovable"]["class"] == "juggernaut"
    assert "bastion_identity" not in CONTENT.skills                                         # the Bastion was rebuilt at T20


def test_the_monsters_that_shared_a_name_with_the_tree_keep_their_moves_under_their_own():
    for ability in ("armed_called_shot", "slugger_haymaker", "brute_shove"):
        assert ability in CONTENT.abilities
    assert CONTENT.actions["armed_called_shot"]["effects"]["ability_hit"] == "armed_called_shot"
    assert CONTENT.skills["called_shot"]["class"] == "sharpshooter" and CONTENT.abilities["called_shot"]["power"] == 1.8
    assert CONTENT.abilities["haymaker"]["power"] == 1.0 and CONTENT.abilities["shove"]["power"] == 0.7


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


def test_the_archers_skills_ask_for_a_bow_and_stand_them_in_the_back_row():
    world, person = armed("archer", 30)
    assert usable_now(world, person, "power_shot") and combatant_of_person(world, person).row == "back"
    world, person = armed("archer", 30, "dagger")
    assert not usable_now(world, person, "power_shot")
    world, person = armed("warbow", 30, "shortbow")
    assert not usable_now(world, person, "arrow_hail")                                              # the Warbow draws a longbow only
    world, person = armed("warbow", 30)
    assert usable_now(world, person, "arrow_hail")


def test_the_brawlers_skills_work_with_bare_hands_and_with_a_weapon():
    for category in (None, "knuckles", "mace"):
        world, person = armed("brawler", 30, category)
        assert usable_now(world, person, "jab") and usable_now(world, person, "haymaker"), category
    assert CONTENT.classes["brawler"]["weapon_default"] == []


def test_iron_fists_and_flowing_stance_count_only_with_the_hands_the_design_names():
    def attack_entries(c):
        return [s for s in c.scoped if s["key"] == "attack" and s["amount"] == pytest.approx(0.05)]
    assert attack_entries(hero("brawler", 30))                                                  # bare hands
    assert attack_entries(hero("brawler", 30, "knuckles")) and attack_entries(hero("brawler", 30, "claws"))
    assert not attack_entries(hero("brawler", 30, "mace"))
    flow = lambda c: [s for s in c.scoped if s["key"] == "dodge" and s["amount"] == pytest.approx(0.08)]   # noqa: E731
    assert flow(hero("martial_artist", 30)) and not flow(hero("martial_artist", 30, "knuckles"))


# --- what the abilities do ---------------------------------------------------------------------------------------------------------------------------

def test_archer_abilities_do_what_they_say():
    res, live = play(hero("archer", 30), [("ability", "crippling_shot")])
    assert said(live, "slow")
    res, live = play(hero("archer", 30), [("ability", "tether_shot")])
    assert said(live, "root")
    res, live = play(hero("archer", 30), [("ability", "double_shot")])
    assert took(res) > 0


def test_covering_fire_gives_the_status():
    c = hero("archer", 30)
    play(c, [("ability", "covering_fire")])
    assert c.status["cover"]["amount"] == pytest.approx(0.4)


def test_called_shot_cannot_be_dodged():
    res, live = play(hero("sharpshooter", 30), [("ability", "called_shot")], foes=[foe(dodge=1.0)])
    assert took(res) > 0


def test_hawks_gaze_gives_hit_and_critical_chance():
    c = hero("sharpshooter", 30)
    play(c, [("ability", "hawks_gaze")])
    assert c.status["hit_up"]["amount"] == pytest.approx(0.2) and c.status["crit_up"]["amount"] == pytest.approx(0.1)


def test_the_warbows_arrows_hit_every_enemy():
    res, live = play(hero("warbow", 30), [("ability", "arrow_hail")], foes=[foe("a"), foe("b")])
    assert took(res, "a") > 0 and took(res, "a") == pytest.approx(took(res, "b"))


def test_a_warbows_area_skills_cost_less():
    c = hero("warbow", 30)
    assert CONTENT.abilities["arrow_hail"]["mp"] == 5
    assert spell_cost(c, CONTENT.abilities["arrow_hail"]) == pytest.approx(4.0)


def test_marked_for_death_makes_the_foe_vulnerable_and_bullseye_buffs():
    target = foe()
    play(hero("marksman", 100), [("ability", "marked_for_death")], foes=[target])
    assert target.status["vulnerable"]["amount"] == pytest.approx(0.2)
    c = hero("marksman", 100)
    play(c, [("ability", "bullseye")])
    assert c.status["bullseye"]["turns"] >= 1


def test_arrowstorms_volleys_build_saturation_and_hit_harder():
    one, _ = play(hero("arrowstorm", 100), [("ability", "storm_of_arrows")], foes=[foe("a"), foe("b")])
    three, _ = play(hero("arrowstorm", 100), [("ability", "storm_of_arrows")] * 3, foes=[foe("a"), foe("b")])
    assert took(three, "a") > 3 * took(one, "a")
    assert took(three, "a") == pytest.approx(took(three, "b"))


def test_hail_of_steel_gives_the_status():
    c = hero("arrowstorm", 100)
    play(c, [("ability", "hail_of_steel")], foes=[foe("a"), foe("b")])
    assert c.status["hail"]["amount"] == pytest.approx(0.4)


def test_jab_builds_combo_and_haymaker_spends_it():
    res, live = play(hero("brawler", 30), [("ability", "haymaker")])
    plain = took(res)
    res, live = play(hero("brawler", 30), [("ability", "jab"), ("ability", "jab"), ("ability", "haymaker")])
    assert took(res) > plain


def test_body_blow_and_shove_delay_the_foe_and_soften_its_blows():
    target = foe()
    play(hero("brawler", 30), [("ability", "body_blow")], foes=[target])
    assert "act_later" in target.status
    res, live = play(hero("brawler", 30), [("ability", "shove")])
    assert said(live, "dummy is weaken")


def test_a_juggernaut_with_combo_has_more_armour_and_takes_less():
    c = hero("juggernaut", 30)
    c.stacks["combo"] = 4
    assert stat_mod(c, "armour") == pytest.approx(0.12)
    assert stat_mod(c, "resist") == pytest.approx(0.12 + 0.0) or stat_mod(c, "resist") >= 0.12


def test_ground_shaker_and_seismic_slam_hit_every_enemy():
    res, live = play(hero("juggernaut", 30), [("ability", "ground_shaker")], foes=[foe("a"), foe("b"), foe("c")])
    assert took(res, "a") > 0 and took(res, "c") > 0
    res, live = play(hero("titan", 100), [("ability", "seismic_slam")], foes=[foe("a"), foe("b")])
    assert took(res, "a") == pytest.approx(took(res, "b"))


def test_palm_strike_ignores_armour():
    armoured = foe()
    armoured.armour = 100000.0
    res, live = play(hero("grandmaster", 100), [("ability", "palm_strike")], foes=[armoured])
    assert took(res) > 100.0


def test_ki_surge_and_stone_body_give_their_statuses():
    c = hero("grandmaster", 100)
    play(c, [("ability", "ki_surge")])
    assert "act_twice" in c.status
    c = hero("titan", 100)
    play(c, [("ability", "stone_body")])
    assert c.status["resist_up"]["amount"] == pytest.approx(0.3)


def test_a_brawlers_grit_counts_below_half_hit_points():
    c = hero("brawler", 30)
    full = stat_mod(c, "attack", "skill")
    c.hp = c.max_hp * 0.4
    assert stat_mod(c, "attack", "skill") == pytest.approx(full + 0.10)


def test_the_numbers_in_the_descriptions_are_the_numbers_the_abilities_use():
    for aid, power in (("power_shot", 1.5), ("double_shot", 0.7), ("tether_shot", 0.8), ("called_shot", 1.8), ("kill_shot", 2.0), ("perfect_shot", 6.0), ("storm_of_arrows", 1.0), ("jab", 0.8),
                       ("haymaker", 1.0), ("juggernauts_smash", 1.2), ("titans_crush", 1.5), ("titans_fall", 2.0), ("flurry_of_blows", 0.4), ("hundred_fists", 0.3), ("thousand_palms", 0.4), ("palm_strike", 1.5)):
        assert CONTENT.abilities[aid]["power"] == power, aid
        assert f"{power * 100:.0f}%" in CONTENT.abilities[aid]["description"], aid
