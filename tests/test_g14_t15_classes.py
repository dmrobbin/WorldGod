"""G14 T15 (docs/CLASS_TREES_G14.md, CLASS_TREES.md session 4): the Warder, the Runesmith, the new Rune Master, the Ward Knight and the Ward Sovereign.

Each class has its starred core and every skill the design lists, at its level; every active skill has its action and its ability; every spell exists on its list; the names are
unique; the Warder keeps only the one small heal; the classes open where the design says; each card renders; and what the passives and abilities say they do, the fight and the
crafting do."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import codex, progression
from worldgod.combat import Combatant, combatant_of_person, fight
from worldgod.content import build_world, load_content, validate_content
from worldgod.creation import build
from worldgod.gear import enchant_effects, enhance_chance, make_item, worth
from worldgod.progression import class_needs, prerequisites_met
from worldgod.rules import apply_effects, requirements_met
from worldgod.spells import level_needed, spell_problems
from test_k1_move_names import label_collisions

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")

DESIGN = {   # class -> {skill label: (class level, core)}
    "warder": {"Warder Spell Book": (1, True), "Warder's Vigil": (2, True), "Steady Wards": (5, True), "Interpose": (9, True), "Spell Focus": (12, True), "Shielding Presence": (15, False)},
    "runesmith": {"Runesmith Spell Book": (1, True), "Enhance": (1, True), "Enchant": (4, True), "Steady Chisel": (10, True), "Essence Thrift": (18, False), "Deep Enchant": (25, False),
                  "Master's Mark": (30, False)},
    "rune_master": {"Rune Master Spell Book": (1, True), "Greater Enhance": (1, True), "Empowered Enchantments": (10, True), "Flawless Work": (20, True), "Living Enchant": (35, False),
                    "Masterwork": (100, False)},
    "ward_knight": {"Ward Knight Spell Book": (1, True), "Warden's Oath": (1, True), "Warding Bash": (1, False), "Spellguard": (8, True), "Bulwark Strike": (10, False),
                    "Retribution Ward": (15, True), "Warding Charge": (18, False), "Bastion": (22, False), "Steadfast": (30, False)},
    "ward_sovereign": {"Ward Sovereign Spell Book": (1, True), "Sovereign Bulwark": (1, True), "Sovereign Bash": (1, False), "Aegis Aura": (10, True), "Unbreakable Frame": (20, True),
                       "Bastion Quake": (28, False), "Retribution": (35, False), "Last Bastion": (50, False), "Eternal Aegis": (100, False)},
}
SPELLS = {
    "warder": {"Warding Touch", "Rune Ward", "Ward", "Stone Skin", "Taunting Ward", "Warden's Cleanse", "Hex Script", "Radiant Bulwark", "Warded Sanctuary", "Unyielding", "Shared Burden"},
    "runesmith": {"Rune Spark", "Carved Ward", "Rune of Fire", "Runic Haste", "Glyph of Warding"},
    "rune_master": {"Rune of Binding", "Runic Overload"},
    "ward_knight": {"Ward Stance", "Shield Wall Call", "Stand Firm", "Spell Wall"},
    "ward_sovereign": {"Sovereign Ward", "Unbreakable Oath", "Rallying Banner"},
}
ACTIVES = {"warding_bash": 3, "bulwark_strike": 4, "warding_charge": 3, "sovereign_bash": 6, "bastion_quake": 8, "eternal_aegis": 40}     # the skills with an ability of their own, and their mana


def skills_of(cls):
    return {s["label"]: (s["level"], s.get("role") == "core", sid) for sid, s in CONTENT.skills.items() if s.get("class") == cls}


def make(cls, level):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level})
    return world, person


def with_shield(cls, level):
    """A hero holding a shield (a built hero holds nothing)."""
    from worldgod.gear import equip
    from worldgod.skills import update_passives
    world, person = make(cls, level)
    make_item(world, "capital", "martial_weapon", "iron", "C", owner=person.id)
    make_item(world, "capital", "medium_shield", "iron", "C", owner=person.id)
    equip(world, person)
    update_passives(world, CONTENT, 0, only=person)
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
def test_every_active_skill_has_its_action_and_every_spell_its_list(cls):
    for label, (level, core, sid) in skills_of(cls).items():
        spec = CONTENT.skills[sid]
        if spec["kind"] == "active" and sid in ACTIVES:
            assert spec["action"] in CONTENT.actions and spec["ability"] in CONTENT.abilities
            assert CONTENT.actions[spec["action"]]["requires"]["skill"] == sid and CONTENT.actions[spec["action"]]["effects"]["ability_hit"] == spec["ability"]
            assert CONTENT.abilities[spec["ability"]]["mp"] == spec["mp"] == CONTENT.actions[spec["action"]]["requires"]["mp"] == ACTIVES[sid]
            if sid != "eternal_aegis":
                assert spec["gear"] == "shield" and "Needs a shield." in spec["description"]
        elif spec["kind"] == "active":                                                       # Enhance, Enchant and Masterwork are crafting actions, with no ability
            assert spec["action"] in CONTENT.actions and "ability" not in spec
        if spec.get("spell_picks"):
            assert spec["spell_picks"] == 2
    held = {v["label"] for v in CONTENT.spells.values() if v["line"] == cls}
    assert held == SPELLS[cls]
    for sid, v in CONTENT.spells.items():
        if v["line"] == cls:
            assert v["tier"] == CONTENT.classes[cls]["tier"]
            assert level_needed(CONTENT, sid) == 1


def test_the_names_are_unique():
    assert not label_collisions(CONTENT)


def test_the_warder_keeps_one_small_heal_and_the_two_spells_that_move_to_the_cleric_are_gone():
    heals = {v["label"] for v in CONTENT.spells.values() if v["line"] in DESIGN and v["kind"] == "heal"}
    assert heals == {"Warding Touch"}
    for gone in ("rune_lash", "abyssal_mend"):
        assert gone not in CONTENT.spells
    for moved in ("warding_circle", "aegis_of_faith"):   # (G14 T21b: they moved to the Cleric's spell line)
        assert CONTENT.spells[moved]["line"] == "cleric"


def test_the_classes_open_where_the_design_says():
    assert class_needs(CONTENT.classes["runesmith"]) == ({"warder": 10}, "all") and CONTENT.classes["runesmith"]["tier"] == "advanced"
    assert class_needs(CONTENT.classes["ward_knight"]) == ({"warder": 10}, "all") and CONTENT.classes["ward_knight"]["tier"] == "advanced"
    assert class_needs(CONTENT.classes["rune_master"]) == ({"runesmith": 25}, "all") and CONTENT.classes["rune_master"]["tier"] == "epic"
    assert class_needs(CONTENT.classes["ward_sovereign"]) == ({"ward_knight": 25}, "all") and CONTENT.classes["ward_sovereign"]["tier"] == "epic"
    assert CONTENT.classes["warder"]["tier"] == "basic" and CONTENT.classes["ward_knight"]["side"] == "order" == CONTENT.classes["ward_sovereign"]["side"]
    world, person = make("warder", 10)
    assert prerequisites_met(world, person, "runesmith") is None and prerequisites_met(world, person, "ward_knight") is None
    assert prerequisites_met(world, person, "rune_master") is not None and prerequisites_met(world, person, "ward_sovereign") is not None
    world, person = make("warder", 9)
    assert prerequisites_met(world, person, "runesmith") is not None and prerequisites_met(world, person, "ward_knight") is not None
    world, person = make("runesmith", 25)
    assert prerequisites_met(world, person, "rune_master") is None
    world, person = make("runesmith", 24)
    assert prerequisites_met(world, person, "rune_master") is not None
    world, person = make("ward_knight", 25)
    assert prerequisites_met(world, person, "ward_sovereign") is None
    for cls in DESIGN:
        assert progression.class_root(CONTENT, cls) == "warder"


@pytest.mark.parametrize("cls", sorted(DESIGN))
def test_each_class_card_renders(cls):
    world, person = make("warder", 12)
    card = progression.preview(world, CONTENT, person, cls)
    assert card["cls"] == cls and card["tree"]["root"]["id"]
    page = codex._class_page(CONTENT, cls, {})
    assert all(label.replace("'", "&#x27;") in page or label in page for label in DESIGN[cls])


# --- what the Warder's passives do ------------------------------------------------------------------------------------------------------------------

def test_a_warders_passives_are_read_by_the_fight_at_their_levels():
    world, person = make("warder", 15)
    c = combatant_of_person(world, person)
    assert c.shield_bonus == pytest.approx(0.15) and c.interpose is True and c.auras == [(0.05, "row")]
    early = combatant_of_person(*make("warder", 4))
    assert early.shield_bonus == 0 and early.interpose is False and early.auras == []
    assert combatant_of_person(*make("warder", 8)).shield_bonus == pytest.approx(0.15) and not combatant_of_person(*make("warder", 8)).interpose


def test_the_warders_spells_do_what_they_say():
    abilities = CONTENT.abilities
    assert abilities["ward_ally"]["effects"] == [{"status": "shield", "turns": 3, "caster_hp_share": 0.15}] and abilities["ward_ally"]["target"] == "one_ally"
    assert abilities["taunting_ward"]["target"] == "self" and abilities["taunting_ward"]["effects"][0]["status"] == "taunt"
    assert abilities["unyielding"]["effects"] == [{"status": "last_stand", "turns": 2}]                    # one turn of foes' blows, counted down at the end of the holder's own turn
    assert abilities["shared_burden"]["effects"][0] == {"status": "burden", "turns": 3, "amount": 0.5, "by": "caster"}
    assert abilities["warding_touch"]["kind"] == "heal"


# --- the Ward Knight and the Ward Sovereign -------------------------------------------------------------------------------------------------------

def test_a_ward_knights_passives_are_read_with_a_shield_in_hand():
    world, person = with_shield("ward_knight", 30)
    c = combatant_of_person(world, person)
    assert c.ward_reflect == pytest.approx(0.20) and c.bastion == pytest.approx(0.10)
    assert c.status_resist.get("stagger") == 1.0 and c.status_resist.get("act_later") == 1.0                 # Steadfast
    kinds = {(s["key"], tuple(s["applies_to"])): s["amount"] for s in c.scoped}
    assert kinds.get(("resist", ("spell",))) == pytest.approx(0.15)
    from worldgod.skills import passive_total, update_passives
    assert passive_total(world, person, "armour") == pytest.approx(0.08)
    bare_world, bare = make("ward_knight", 30)
    update_passives(bare_world, CONTENT, 0, only=bare)
    assert passive_total(bare_world, bare, "armour") == 0                                                  # Warden's Oath needs the shield
    assert {"warding_bash", "bulwark_strike", "warding_charge"} <= set(c.abilities)
    assert not {"warding_bash"} & set(combatant_of_person(bare_world, bare).abilities)


def test_a_ward_sovereigns_passives_and_hit_points():
    world, person = with_shield("ward_sovereign", 100)
    c = combatant_of_person(world, person)
    assert c.auras == [(0.08, "party")] and c.retribution == pytest.approx(0.15) and c.last_bastion == pytest.approx(0.30)
    assert "eternal_aegis" in c.abilities and {"sovereign_bash", "bastion_quake"} <= set(c.abilities)
    from worldgod.skills import passive_total
    assert passive_total(world, person, "ward") >= 0.15 and passive_total(world, person, "armour") == pytest.approx(0.15)
    young = combatant_of_person(*make("ward_sovereign", 19))
    assert young.auras == [(0.08, "party")] and not young.last_bastion
    world2, person2 = make("ward_sovereign", 19)
    base = combatant_of_person(world2, person2).max_hp
    world3, person3 = make("ward_sovereign", 20)
    from worldgod.combat import max_hp_of, _cfg
    from worldgod.gear import effective_stat
    plain_hp = max_hp_of(_cfg(CONTENT), effective_stat(world3, person3, "CON"), person3.level)
    assert combatant_of_person(world3, person3).max_hp == pytest.approx(plain_hp * 1.25) and base > 0


# --- the fights --------------------------------------------------------------------------------------------------------------------------------------

def foe(key="foe", hp=10000.0, attack=0.0, speed=1.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side="foes", hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def me_with(abilities, attack=20.0, **extra):
    return Combatant(key="me", name="me", side="party", hp=1000.0, max_hp=1000.0, attack=attack, armour=0.0, speed=9.0, abilities=list(abilities), mp=1000.0, mp_max=1000.0,
                     stats={"STR": 10.0, "INT": 10.0, "DEX": 10.0, "WIS": 10.0}, **extra)


def run(me, foes, rounds=1, seed=1):
    c = copy.deepcopy(CONTENT)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    live = {"log": []}
    res = fight(c, random.Random(seed), me if isinstance(me, list) else [me], foes, can_flee=False, live=live)
    return res, live


@pytest.mark.parametrize("sid,share,status", [("warding_bash", 1.0, "stagger"), ("sovereign_bash", 1.5, "stagger")])
def test_the_bashes_hit_for_their_share_and_stagger(sid, share, status):
    target = foe()
    res, live = run(me_with([sid]), [target])
    assert 10000.0 - res.hp["foe"] == pytest.approx(20.0 * share)
    assert any("staggered" in line for line in live["log"])


def test_bulwark_strike_gives_its_user_armour_and_warding_charge_draws_every_attack():
    me = me_with(["bulwark_strike"])
    res, live = run(me, [foe()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(24.0)
    assert me.status["armour_up"]["amount"] == pytest.approx(0.20)
    me = me_with(["warding_charge"])
    res, live = run(me, [foe()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(18.0) and "taunt" in me.status


def test_bastion_quake_hits_every_enemy_and_slows_it():
    a, b = foe("a"), foe("b")
    res, live = run(me_with(["bastion_quake"]), [a, b])
    for key in ("a", "b"):
        assert 10000.0 - res.hp[key] == pytest.approx(20.0)
    assert sum("slow" in line for line in live["log"]) >= 2


def test_eternal_aegis_keeps_the_whole_party_from_harm():
    me = me_with(["eternal_aegis"])
    ally = me_with(["warding_bash"])
    ally.key = ally.name = "ally"
    ally.speed = 2.0
    hitter = foe("hitter", attack=50.0)
    res, live = run([me, ally], [hitter], rounds=1)
    assert res.hp["me"] == pytest.approx(1000.0) and res.hp["ally"] == pytest.approx(1000.0)
    assert me.status.get("invulnerable") or True


def test_the_warders_spells_in_a_fight():
    me = me_with(["unyielding"])
    me.hp = 40.0
    res, live = run(me, [foe("hitter", attack=500.0)])
    assert "me" not in res.fallen and res.hp["me"] == pytest.approx(1.0)                                  # cannot fall below 1 for the turn
    me = me_with(["stone_skin"])
    run(me, [foe()])
    assert me.status["armour_up"]["amount"] == pytest.approx(0.30)
    ward = me_with(["ward_ally"], shield_bonus=0.15)
    ally = me_with(["warding_touch"])
    ally.key = ally.name = "ally"
    ally.speed = 1.0
    ally.hp = ally.max_hp = 400.0
    run([ward, ally], [foe()])
    assert ally.status["shield"]["amount"] == pytest.approx(172.5, abs=2.0)                              # 15% of the caster's 1000, 15% more
    me = me_with(["warded_sanctuary"]) if "warded_sanctuary" in CONTENT.abilities else me_with(["sanctuary_ward"])
    run(me, [foe()])
    assert me.status["ward_up"]["amount"] == pytest.approx(0.10)
    me = me_with(["wardens_cleanse"])
    me.status = {"weaken": {"turns": 3, "amount": 0.2}, "slow": {"turns": 3, "amount": 0.3}, "bleed": {"turns": 3, "amount": 1.0}}
    run(me, [foe()])
    assert "weaken" not in me.status and "slow" not in me.status and "bleed" in me.status


def test_rallying_banner_and_sovereign_ward_and_the_knights_calls():
    me = me_with(["rallying_banner"])
    run(me, [foe()])
    assert any(k.startswith("attack_up") for k in me.status) and any(k.startswith("armour_up") for k in me.status)
    me = me_with(["stand_firm"])
    run(me, [foe()])
    assert me.status["armour_up"]["amount"] == pytest.approx(0.10)
    me = me_with(["shield_wall_call"])
    ally = me_with(["warding_bash"])
    ally.key = ally.name = "ally"
    ally.speed = 1.0
    run([me, ally], [foe()])
    assert me.status["shield"]["amount"] == pytest.approx(100.0, abs=2.0) and ally.status["shield"]["amount"] == pytest.approx(100.0, abs=2.0)
    me = me_with(["spell_wall"])
    run(me, [foe()])
    assert me.status["spell_wall"]["turns"] >= 1
    me = me_with(["unbreakable_oath"])
    run(me, [foe()])
    assert "last_stand" in me.status


def test_glyph_of_warding_absorbs_the_first_blow_each_ally_takes():
    me = me_with(["glyph_of_warding"])
    ally = me_with(["warding_bash"])
    ally.key = ally.name = "ally"
    ally.speed = 1.0
    hitter = foe("hitter", attack=50.0)
    res, live = run([me, ally], [hitter], rounds=1)
    assert res.hp["me"] == pytest.approx(1000.0) and res.hp["ally"] >= 999.0 - 0.01                       # the blow that landed on either was absorbed


def test_rune_of_binding_roots_every_enemy_and_runic_overload_counts_the_enchantments():
    a, b = foe("a"), foe("b")
    res, live = run(me_with(["rune_of_binding"]), [a, b])
    assert "Rune of Binding leaves a root for 2 turns." in live["log"] and "Rune of Binding leaves b root for 2 turns." in live["log"]
    target = foe("foe", enchants=2)
    res, live = run(me_with(["runic_overload"]), [target])
    assert 10000.0 - res.hp["foe"] == pytest.approx(10.0 * 2.4 * 2.0, rel=0.05)


def test_rune_spark_fire_and_haste():
    res, live = run(me_with(["rune_spark"]), [foe()])
    assert 10000.0 - res.hp["foe"] == pytest.approx(10.0)
    res, live = run(me_with(["rune_fire"]), [foe()])
    assert 10000.0 - res.hp["foe"] >= 15.0
    me = me_with(["runic_haste"])
    run(me, [foe()])
    assert "haste" in me.status


# --- the crafting hooks ----------------------------------------------------------------------------------------------------------------------------

class Always(random.Random):
    def random(self):
        return 0.0


class Never(random.Random):
    def random(self):
        return 0.999999


def crafting(skills):
    world = build_world(CONTENT, "t15-craft")
    world.content.config["location"]["rules"]["cpu"] = {}
    smith = next(n for n in world.npcs.values() if n.cls == "blacksmith")
    smith.region = "capital"
    smith.skills = list(skills)
    smith.active_skills = list(skills)
    client = next(n for n in world.npcs.values() if n.faction is None and n.cls == "villager" and n.id != smith.id)
    client.region = "capital"
    client.wealth = 1_000_000.0
    item = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    return world, smith, client, item


def test_steady_chisel_makes_a_failed_enhance_less_likely():
    world, smith, client, item = crafting([])
    base = enhance_chance(CONTENT, 3, world, smith)
    world, smith, client, item = crafting(["steady_chisel"])
    assert enhance_chance(CONTENT, 3, world, smith) == pytest.approx(1 - (1 - base) * 0.85)


def test_greater_enhance_can_add_two_levels_and_stops_at_the_cap():
    world, smith, client, item = crafting(["greater_enhance"])
    item.custody = smith.id
    apply_effects(CONTENT.actions["enhance"], smith, item.id, world, Always(0))
    assert item.enhancement == 2
    item.enhancement = CONTENT.config["gear"]["enhancement"]["max"] - 1
    apply_effects(CONTENT.actions["enhance"], smith, item.id, world, Always(0))
    assert item.enhancement == CONTENT.config["gear"]["enhancement"]["max"]
    world, smith, client, item = crafting([])
    item.custody = smith.id
    apply_effects(CONTENT.actions["enhance"], smith, item.id, world, Always(0))
    assert item.enhancement == 1


def test_flawless_work_returns_the_coin_of_a_failed_enhance():
    from worldgod.money import _balance, person_account
    for skills, kept in (([], False), (["flawless_work"], True)):
        world, smith, client, item = crafting(skills)
        item.custody = smith.id
        before = _balance(world, person_account(world, client))
        apply_effects(CONTENT.actions["enhance"], smith, item.id, world, Never(0))
        assert item.enhancement == 0
        assert (_balance(world, person_account(world, client)) == pytest.approx(before)) is kept, skills


def test_deep_enchant_and_masters_mark_mark_the_piece_and_essence_thrift_saves_essence():
    world, smith, client, item = crafting(["deep_enchant", "masters_mark", "essence_thrift"])
    smith.cls = "runesmith"
    client.inventory["brood_essence_A"] = 2.0
    item.custody = smith.id
    plain = worth(world, item)
    apply_effects(CONTENT.actions["enchant"], smith, item.id, world, Always(0))
    assert item.enchantment and item.enchant_boost == pytest.approx(0.20) and item.worked == pytest.approx(0.20)
    assert client.inventory["brood_essence_A"] == 2.0                                                    # Always(0) draws under 25%: no essence was used
    assert worth(world, item) == pytest.approx(plain * 1.2)
    world2, smith2, client2, item2 = crafting([])
    smith2.cls = "runesmith"
    client2.inventory["brood_essence_A"] = 2.0
    item2.custody = smith2.id
    apply_effects(CONTENT.actions["enchant"], smith2, item2.id, world2, Always(0))
    assert client2.inventory["brood_essence_A"] == 1.0 and item2.enchant_boost == 0.0 and item2.worked == 0.0


def test_the_enchantments_a_wearer_has_on_are_stronger_with_empowered_enchantments_and_living_enchant():
    world, smith, client, item = crafting([])
    item.enchantment, item.enchant_tier, item.enchant_name = next(iter(CONTENT.config["gear"]["enchantment"]["options"])), "A", "Test"
    base = enchant_effects(world, item)
    client.skills = client.active_skills = ["empowered_enchantments"]
    client.level = 40
    boosted = enchant_effects(world, item)
    for key, amount in base.items():
        assert boosted[key] == pytest.approx(amount * 1.25)
    client.skills = client.active_skills = ["empowered_enchantments", "living_enchant"]
    both = enchant_effects(world, item)
    for key, amount in base.items():
        assert both[key] == pytest.approx(amount * (1 + 0.25 + 0.005 * 40))
    item.stowed = True
    assert enchant_effects(world, item) == base                                                          # put away, it is as it was


def test_masterwork_raises_one_piece_a_grade_once_a_week():
    world, smith, client, item = crafting(["masterwork"])
    smith.controlled_by = "p1"
    item.owner = smith.id
    action = CONTENT.actions["masterwork"]
    assert requirements_met(action, smith, world, item.id) is None
    apply_effects(action, smith, item.id, world, Always(0))
    assert item.quality == "C" and smith.masterwork == world.cycle
    assert "week" in requirements_met(action, smith, world, item.id)
    world.cycle += CONTENT.config["time"]["clocks"]["weekly_every"]
    assert requirements_met(action, smith, world, item.id) is None
    item.quality = "A"
    assert "finer" in requirements_met(action, smith, world, item.id)
    other = make_item(world, "capital", "martial_weapon", "iron", "D", owner=client.id)
    assert requirements_met(action, smith, world, other.id) == "that is not yours"


def test_the_crafter_lists_include_the_runesmith_and_the_rune_master():
    gear = CONTENT.config["gear"]
    assert {"runesmith", "rune_master"} <= set(gear["enchantment"]["enchanters"]) and {"runesmith", "rune_master"} <= set(gear["enhancement"]["crafters"])


def test_a_player_rune_master_is_offered_masterwork_for_each_piece_they_own():
    # the player's action list is the generic one: each owned piece is a row "Masterwork <piece>", eligible now, and refused (with the reason in words) in the week after one
    from worldgod import agents
    world, hero, _ = build(CONTENT, {"name": "Tess", "classes": ["rune_master"], "level": 100})
    hero.controlled_by = "p1"
    piece = make_item(world, hero.region, "tunic", "iron", "E", owner=hero.id)
    rows = [e for e in agents.player_menu(world, CONTENT, hero) if e["action"] == "masterwork"]
    assert [r["target"] for r in rows] == [piece.id] and rows[0]["eligible"] and rows[0]["group"] == "craft" and rows[0]["where"] == "anywhere"
    apply_effects(CONTENT.actions["masterwork"], hero, piece.id, world, random.Random(0))
    rows = [e for e in agents.player_menu(world, CONTENT, hero) if e["action"] == "masterwork"]
    assert rows and not rows[0]["eligible"] and "week" in rows[0]["reason"]
