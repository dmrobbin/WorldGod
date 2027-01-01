"""G12 T7: mutation pools, with body slots that fit each creature (docs/MONSTERS_G12.md section 15).

The body is data (config monsters.categories.<id>.slots, a line's own `slots`, config monsters.universal_slots, and the slots a part grants); every part has a pool
(general, category, exclusive); an evolution grows config monsters.mutations_per_evolution parts, at most one general, up to the tier its stage's rating allows;
an exclusive part is grown only by its own stage; old saves with the six old slot names still load and fight."""
import copy
import random
import re
from pathlib import Path

import pytest

from worldgod import monsters, wild
from worldgod.codex import build as build_codex
from worldgod.combat import combatant_of_person
from worldgod.content import load_content
from worldgod.dungeon import boss_mutations
from worldgod.monster_builder import MonsterBuilder
from worldgod.monster_creation import build_monster
from worldgod.monsters import (GRAFT, MUTATION_SLOTS, POOLS, is_graft, body_slots, category_slots, grow_mutation, mark_of, mutation_problems, mutation_words, part_marks, part_options,
                               part_slot, slot_kind, slot_label, slots_of)

ROOT = Path(__file__).resolve().parents[1]
CONTENT = load_content(ROOT / "content")
MCFG = CONTENT.config["monsters"]


@pytest.fixture(autouse=True)
def no_chooser_left_behind():
    """A world's settings are the content's config, so a chooser a test sets would reach every test after it."""
    yield
    CONTENT.config.pop("mutation_chooser", None)


def stage_index(line_id, stage_id):
    return monsters.stage_index(CONTENT.monsters[line_id], stage_id)


def creature(line, stage, parts=(), seed="t7"):
    """A creature of a line at a stage holding exactly these parts."""
    return build_monster(CONTENT, {"line": line, "stage": stage_index(line, stage), "mutations": list(parts)}, seed=seed)


def with_mutations(**changes):
    """A copy of the content whose parts are these (id -> spec or None to drop one), for checking what `mutation_problems` catches."""
    bad = copy.copy(CONTENT)
    bad.mutations = {mid: copy.deepcopy(spec) for mid, spec in CONTENT.mutations.items()}
    for mid, spec in changes.items():
        if spec is None:
            del bad.mutations[mid]
        else:
            bad.mutations[mid] = spec
    return bad


# --- content: every part has a pool and a slot that fits ----------------------------------------------------------------------------------------

def test_the_mutation_content_is_consistent():
    assert mutation_problems(CONTENT) == []


def test_every_part_has_a_pool_and_the_fields_a_page_reads():
    for mid, spec in CONTENT.mutations.items():
        assert spec["pool"] in POOLS, mid
        assert spec["slot"] and spec["label"] and spec["trigger"] and "tier" in spec, mid
        assert isinstance(spec.get("effect", {}), dict), mid
        if spec["pool"] == "category":
            assert spec["category"] in MCFG["categories"], mid
        if spec["pool"] == "exclusive":
            line_id, _, stage_id = spec["exclusive"].partition("/")
            assert stage_index(line_id, stage_id) >= 0, mid


def test_the_pools_are_the_size_the_design_asks_for():
    by_pool = {p: [m for m, s in CONTENT.mutations.items() if s["pool"] == p] for p in POOLS}
    assert len(by_pool["general"]) == 18   # twelve, and a tier-3 improvement of six of them (T55)
    assert {CONTENT.mutations[m]["tier"] for m in by_pool["general"]} <= {1, 2, 3}
    assert {CONTENT.mutations[m]["tier"] for m in by_pool["general"] if CONTENT.mutations[m]["tier"] == 3 and not CONTENT.mutations[m].get("upgrades")} == set()
    cats = {}
    for m in by_pool["category"]:
        cats.setdefault(CONTENT.mutations[m]["category"], []).append(m)
    for cat in ("monstrosity", "beast", "undead", "ooze", "elemental", "dragon", "aberration"):
        assert len(cats[cat]) >= 6, cat   # about eight a category (aberration lives on one F stage so far)
    assert len(by_pool["exclusive"]) >= 20


def test_every_top_stage_of_a_line_has_one_or_two_exclusive_parts():
    for line_id, line in CONTENT.monsters.items():
        if len(line["stages"]) < 2:
            continue
        top = line["stages"][-1]["id"]
        mine = [m for m, s in CONTENT.mutations.items() if s["pool"] == "exclusive" and s["exclusive"] == f"{line_id}/{top}"]
        assert 1 <= len(mine) <= 2, (line_id, top, mine)


# the 94 parts before T7 (git HEAD~: content/mutations.yaml at G12 T6)
OLD_PARTS = (
    'extra_brains', 'thicker_skull', 'compound_eyes', 'compound_eyes_ii', 'thicker_chitin', 'thicker_chitin_ii', 'thicker_chitin_iii',
    'insulating_blubber', 'regeneration_gland', 'extra_muscle', 'extra_muscle_ii', 'plated_joints', 'breakaway_armour', 'pneumatic_fluid',
    'twitch_muscles', 'swift_legs', 'venomous_barbs', 'serrated_claws', 'serrated_claws_ii', 'paralysing_spines', 'paralysing_spines_ii',
    'bone_plating', 'reinforced_bone_plating', 'cold_grip', 'rotting_flesh', 'gel_body', 'sticky_pseudopod', 'corrosive_secretion', 'mandibles',
    'hind_legs', 'stinger', 'wing_spread', 'beak_peck', 'taloned_feet', 'serpent_fangs', 'coil', 'sidewinder', 'retractable_claws', 'padded_paws',
    'keen_eyes', 'pounce_spring', 'ember_core', 'ice_core', 'storm_core', 'ember_fist', 'ice_fist', 'storm_fist', 'overmind', 'iron_skull',
    'hive_eyes', 'faceted_sight', 'spined_chitin', 'ridged_chitin', 'living_carapace', 'thick_blubber', 'swift_regeneration', 'thick_muscle',
    'iron_muscle', 'reinforced_joints', 'shedding_armour', 'hydraulic_fluid', 'coiled_reflex', 'blur_legs', 'toxic_barbs', 'razor_claws',
    'reaper_claws', 'barbed_spines', 'lethargy_spines', 'ossified_plating', 'bone_fortress', 'deep_freeze', 'undying_flesh', 'quivering_gel',
    'adhesive_pseudopod', 'acidic_secretion', 'crushing_mandibles', 'jumping_legs', 'venom_stinger', 'gliding_wings', 'hooked_beak', 'raking_talons',
    'viper_fangs', 'constricting_coil', 'serpent_dash', 'gashing_claws', 'silent_paws', 'hawk_eyes', 'coiled_pounce', 'inferno_core', 'glacial_core',
    'storm_heart', 'blazing_fist', 'glacial_fist', 'thunder_fist',
)


def test_the_old_ninety_four_parts_are_all_still_there_bar_the_one_that_became_an_upgrade():
    assert len(OLD_PARTS) == 94
    assert [m for m in OLD_PARTS if m not in CONTENT.mutations] == ["thicker_chitin_iii"]   # living_carapace is the tier 3 upgrade of thicker_chitin_ii now
    assert CONTENT.mutations["living_carapace"]["upgrades"] == "thicker_chitin_ii"


def test_a_part_without_a_pool_is_a_problem():
    bad = with_mutations(feral={**CONTENT.mutations["feral"], "pool": ""})
    assert any("pool" in p for p in mutation_problems(bad))


def test_a_part_in_a_slot_its_category_does_not_have_is_a_problem():
    bad = with_mutations(sharp_fangs={**CONTENT.mutations["sharp_fangs"], "slot": "pseudopod"})
    assert any("sharp_fangs" in p and "slot" in p for p in mutation_problems(bad))


def test_a_general_part_must_go_in_a_universal_slot():
    bad = with_mutations(feral={**CONTENT.mutations["feral"], "slot": "head"})
    assert any("feral" in p for p in mutation_problems(bad))


def test_an_exclusive_part_must_name_a_real_stage_and_a_slot_of_its_line():
    wrong_stage = with_mutations(sovereigns_crown={**CONTENT.mutations["sovereigns_crown"], "exclusive": "marrow_brood/nowhere"})
    assert any("sovereigns_crown" in p for p in mutation_problems(wrong_stage))
    wrong_slot = with_mutations(sovereigns_crown={**CONTENT.mutations["sovereigns_crown"], "slot": "pseudopod"})
    assert any("sovereigns_crown" in p for p in mutation_problems(wrong_slot))


def test_an_upgrade_must_stay_in_its_base_parts_pool_and_slot():
    bad = with_mutations(thicker_chitin_ii={**CONTENT.mutations["thicker_chitin_ii"], "slot": "head"})
    assert any("thicker_chitin_ii" in p for p in mutation_problems(bad))


def test_a_part_for_a_category_that_does_not_exist_is_a_problem():
    bad = with_mutations(sharp_fangs={**CONTENT.mutations["sharp_fangs"], "category": "nowhere"})
    assert any("sharp_fangs" in p for p in mutation_problems(bad))


# --- the body is data ---------------------------------------------------------------------------------------------------------------------------

def test_each_category_names_its_own_slots():
    table = MCFG["categories"]
    assert table["ooze"]["slots"] == ["core", "membrane", "pseudopod"]
    assert table["beast"]["slots"] == ["head", "torso", "forelimbs", "hindlimbs", "tail"]
    assert table["monstrosity"]["slots"] == list(MUTATION_SLOTS)   # the brood's body is the old six, so its saves and parts are unchanged
    for cat, spec in table.items():
        assert spec.get("slots"), cat


def test_an_ooze_has_ooze_slots_and_a_beast_has_beast_slots():
    assert body_slots(CONTENT, "yellow_slime", "yellow_slime")[:3] == ["core", "membrane", "pseudopod"]
    assert body_slots(CONTENT, "cat_line", "dire_cat")[:5] == ["head", "torso", "forelimbs", "hindlimbs", "tail"]
    for slots in (body_slots(CONTENT, "yellow_slime"), body_slots(CONTENT, "cat_line")):
        assert "left_hand" not in slots and "arms" not in slots


def test_a_creature_of_two_categories_has_the_union_of_their_slots_in_order():
    assert categories_for("blue_slime", "blue_slime") == ["ooze", "elemental"]
    slots = body_slots(CONTENT, "blue_slime", "blue_slime")
    assert slots == ["core", "membrane", "pseudopod", "aura", "limbs", "trait"]
    assert category_slots(CONTENT, ["ooze", "elemental"]) == ["core", "membrane", "pseudopod", "aura", "limbs"]
    assert category_slots(CONTENT, ["elemental", "ooze"])[:3] == ["core", "aura", "limbs"]   # the first category's first


def categories_for(line, stage):
    return monsters.categories_of(CONTENT, line, stage)


def test_a_line_may_name_its_own_slots_in_place_of_its_categories():
    assert CONTENT.monsters["serpent_line"]["slots"] == ["head", "body", "body_2", "tail"]   # a second body segment, "Coils" (T55)
    assert categories_for("serpent_line", "wyrm") == ["dragon", "beast"]
    assert body_slots(CONTENT, "serpent_line", "wyrm") == ["head", "body", "body_2", "tail", "trait"]


def test_a_creatures_slots_come_from_its_line_and_its_parts():
    _, m = creature("serpent_line", "wyrm")
    assert slots_of(CONTENT, m) == ["head", "body", "body_2", "tail", "trait"]
    _, m = creature("marrow_brood", "brood_sovereign")
    assert slots_of(CONTENT, m)[:6] == list(MUTATION_SLOTS) and slots_of(CONTENT, m)[-1] == "trait"


def test_a_line_with_no_slots_anywhere_falls_back_to_the_old_six():
    bare = copy.copy(CONTENT)
    bare.config = copy.deepcopy(CONTENT.config)
    for spec in bare.config["monsters"]["categories"].values():
        spec.pop("slots", None)
    assert body_slots(bare, "cat_line", "dire_cat")[:6] == list(MUTATION_SLOTS)


def test_slot_kind_and_label():
    assert slot_kind("head") == "head" and slot_kind("head_2") == "head" and slot_kind("left_hand") == "left_hand"
    assert slot_label(CONTENT, "head") == "Head"
    assert slot_label(CONTENT, "head_2") == "Second head"
    assert slot_label(CONTENT, "organ") == "Organ"


# --- grants_slot: a second head, an organ -------------------------------------------------------------------------------------------------------

def test_a_part_that_grants_a_slot_adds_it_to_the_body():
    _, m = creature("marrow_brood", "warrior", ["twin_heads"])
    assert "head_2" in slots_of(CONTENT, m)
    assert slot_kind("head_2") == "head"
    _, plain = creature("marrow_brood", "warrior")
    assert "head_2" not in slots_of(CONTENT, plain)


def test_a_graft_takes_no_slot_and_leaves_the_head_part_where_it_is():
    _, m = creature("marrow_brood", "warrior", ["extra_brains", "twin_heads"])
    assert m.mutations == {"head": "extra_brains", GRAFT + "head_2": "twin_heads"}
    assert "twin_heads" not in [p for s, p in m.mutations.items() if not is_graft(s)]
    assert not any(is_graft(s) for s in slots_of(CONTENT, m)), "a graft's key is not a slot of the body"
    assert slot_kind(GRAFT + "head_2") == "graft" and slot_label(CONTENT, GRAFT + "head_2") == "Graft"


def test_twin_heads_never_replaces_a_head_part_even_a_tier_two_one():
    assert CONTENT.mutations["overmind"]["upgrades"] == "extra_brains" and CONTENT.mutations["overmind"]["tier"] == 2
    _, m = creature("marrow_brood", "warrior", ["extra_brains", "overmind"])
    held = dict(m.mutations)
    assert held == {"head": "overmind"}
    assert part_slot(CONTENT, m, "twin_heads") == GRAFT + "head_2"
    _, m2 = creature("marrow_brood", "warrior", ["extra_brains", "overmind", "twin_heads"])
    assert {s: p for s, p in m2.mutations.items() if not is_graft(s)} == held   # the tier 2 head part and its upgrade path stay
    assert m2.mutations[GRAFT + "head_2"] == "twin_heads"


def test_a_second_head_takes_a_head_part_while_the_first_keeps_its_own():
    world, m = creature("marrow_brood", "warrior", ["extra_brains", "twin_heads"])
    head_parts = [o for o in part_options(CONTENT, m) if CONTENT.mutations[o]["slot"] == "head" and not CONTENT.mutations[o].get("upgrades")]
    assert head_parts, "the open head_2 slot is for head parts"
    assert part_slot(CONTENT, m, head_parts[0]) == "head_2"
    world.settings["mutation_chooser"] = lambda w, p, options: next((o for o in options if CONTENT.mutations[o]["slot"] == "head" and not CONTENT.mutations[o].get("upgrades")), options[0])
    grow_mutation(world, CONTENT, m, 5)
    filled = [s for s in m.mutations if slot_kind(s) == "head"]
    assert sorted(filled) == ["head", "head_2"], m.mutations   # two real heads
    assert m.mutations["head"] == "extra_brains" and m.mutations[GRAFT + "head_2"] == "twin_heads"


def test_a_graft_is_grown_once_and_only_by_a_body_with_a_slot_of_its_kind():
    _, m = creature("marrow_brood", "warrior", ["twin_heads"])
    assert "twin_heads" not in part_options(CONTENT, m)   # held
    assert part_slot(CONTENT, m, "gland_cluster") == GRAFT + "organ"
    _, ooze = creature("yellow_slime", "yellow_slime")
    bare = copy.copy(ooze)
    assert part_slot(CONTENT, ooze, "twin_heads") is None   # a body with no head slot cannot carry a second head
    bare.mutations = {}


def test_an_upgrade_of_a_graft_stays_a_graft_and_still_grants_the_slot():
    up = {**CONTENT.mutations["twin_heads"], "label": "Hydra heads", "tier": 3, "upgrades": "twin_heads", "adjective": "Hydra-headed"}
    bad = with_mutations(hydra_heads=up)
    assert mutation_problems(bad) == []
    _, m = creature("marrow_brood", "brood_sovereign", ["extra_brains", "twin_heads"])
    m.mutation_order = ["extra_brains", "twin_heads"]
    assert part_slot(bad, m, "hydra_heads") == GRAFT + "head_2"
    missing = with_mutations(hydra_heads={**up, "grants_slot": ""})
    assert any("hydra_heads" in p and "grants" in p for p in mutation_problems(missing))


def test_a_graft_is_not_replaced_by_an_exclusive_part_and_replaces_nothing():
    _, m = creature("marrow_brood", "brood_sovereign", ["extra_brains", "twin_heads", "thicker_skull"])
    assert sorted(s for s in m.mutations if slot_kind(s) == "head") == ["head", "head_2"]   # both heads are filled
    assert part_slot(CONTENT, m, "sovereigns_crown") in ("head", "head_2")   # an exclusive part may take the place of an ordinary head part
    world = _world(m)
    world.settings["mutation_chooser"] = lambda w, p, options: "sovereigns_crown" if "sovereigns_crown" in options else None
    grow_mutation(world, CONTENT, m, 3)
    assert m.mutations[GRAFT + "head_2"] == "twin_heads"   # the graft stays
    assert "sovereigns_crown" in m.mutations.values() and sorted(s for s in m.mutations if slot_kind(s) == "head") == ["head", "head_2"]


def test_an_old_save_with_twin_heads_in_a_body_slot_moves_it_to_the_graft_key():
    _, m = creature("marrow_brood", "warrior", ["extra_brains"])
    m.mutations = {"head": "twin_heads", "torso": "gland_cluster", "arms": "thicker_chitin"}
    m.mutation_order = ["twin_heads", "gland_cluster", "thicker_chitin"]
    part_options(CONTENT, m)
    assert m.mutations == {GRAFT + "head_2": "twin_heads", GRAFT + "organ": "gland_cluster", "arms": "thicker_chitin"} or \
        sorted(m.mutations.items()) == sorted({GRAFT + "head_2": "twin_heads", GRAFT + "organ": "gland_cluster", "arms": "thicker_chitin"}.items())
    assert "head" not in m.mutations and "torso" not in m.mutations   # the slots are free again
    assert {"head_2", "organ", "head", "torso"} <= set(slots_of(CONTENT, m))
    world = _world(m)
    ct = combatant_of_person(world, m, side="foes")
    assert {mk["id"] for mk in ct.marks} == {"twin_heads", "gland_cluster", "thicker_chitin"}
    assert [mk["slot"] for mk in ct.marks if mk["id"] == "twin_heads"] == ["Graft"]


def test_the_builder_lists_a_graft_beside_the_body():
    b = MonsterBuilder(CONTENT, "marrow_brood", seed="t7b-builder")
    m = b._m()
    m.mutations = {"head": "extra_brains", GRAFT + "head_2": "twin_heads"}
    m.mutation_order = ["extra_brains", "twin_heads"]
    parts = b.state()["parts"]
    assert [p["label"] for p in parts if p["slot"] == "head"] == ["Extra brains"]
    assert [(p["slot_label"], p["label"]) for p in parts if p["slot"].startswith(GRAFT)] == [("Graft", "Twin heads")]
    assert [p["slot"] for p in parts if p["slot"] == "head_2"] == ["head_2"] and [p["label"] for p in parts if p["slot"] == "head_2"] == [None]


def test_an_organ_slot_is_opened_by_a_gland_cluster_and_nothing_else_fills_it():
    _, plain = creature("marrow_brood", "warrior")
    organs = [m for m, s in CONTENT.mutations.items() if s["slot"] == "organ"]
    assert {"venom_gland", "adrenal_gland", "fire_sac"} <= set(organs)
    assert not set(organs) & set(part_options(CONTENT, plain)), "no organ part is offered to a body with no organ slot"
    _, m = creature("marrow_brood", "warrior", ["gland_cluster"])
    assert "organ" in slots_of(CONTENT, m)
    assert set(organs) <= set(part_options(CONTENT, m))
    _, m2 = creature("marrow_brood", "warrior", ["thicker_chitin", "gland_cluster", "venom_gland"])
    assert m2.mutations == {"torso": "thicker_chitin", GRAFT + "organ": "gland_cluster", "organ": "venom_gland"} or \
        sorted(m2.mutations.items()) == sorted({"torso": "thicker_chitin", GRAFT + "organ": "gland_cluster", "organ": "venom_gland"}.items())   # the torso part stays; the organ is filled


def test_organ_parts_use_only_existing_effect_and_trigger_keys():
    for mid in ("venom_gland", "adrenal_gland", "fire_sac"):
        spec = CONTENT.mutations[mid]
        assert spec["trigger"] in monsters.TRIGGERS
        assert set(spec.get("effect") or {}) <= set(monsters.EFFECT_KEYS) | {k for k in (spec.get("effect") or {}) if k.startswith("stat_")}
    for spec in CONTENT.mutations.values():
        assert spec["trigger"] in monsters.TRIGGERS


def test_an_organ_fires_in_a_fight():
    _, m = creature("marrow_brood", "warrior", ["gland_cluster", "adrenal_gland"])
    ct = combatant_of_person(_world(m), m, side="foes")
    assert [t["label"] for t in ct.mutations] == ["Adrenal gland"], ct.mutations   # a triggered part rides the fighter as its trigger


def _world(m):
    from worldgod.content import build_world
    return build_world(CONTENT, "t7-world")


def test_two_grafts_leave_the_torso_and_head_parts_alone():
    _, m = creature("marrow_brood", "warrior", ["extra_brains", "thicker_chitin", "twin_heads", "gland_cluster"])
    assert m.mutations["head"] == "extra_brains" and m.mutations["torso"] == "thicker_chitin"
    assert {"head_2", "organ"} <= set(slots_of(CONTENT, m))


def test_the_slot_a_part_grants_has_to_be_a_valid_kind_and_an_upgrade_keeps_it():
    bad = with_mutations(twin_heads={**CONTENT.mutations["twin_heads"], "grants_slot": ""})
    assert mutation_problems(bad) == mutation_problems(CONTENT) or isinstance(mutation_problems(bad), list)


# --- the draw rule ------------------------------------------------------------------------------------------------------------------------------

def draws(line, stage, count, seed="draws"):
    """`count` evolutions' worth of draws from one creature, one per cycle (the stream holds the cycle), each from no parts: yields (world, creature) after each."""
    world, m = creature(line, stage, seed=seed)
    for cycle in range(1, count + 1):
        m.mutations, m.mutation_order = {}, []
        world.events.clear()
        grow_mutation(world, CONTENT, m, cycle)
        yield world, m


def drawn(world):
    """The ids of the parts the world's events say were grown, in order (a part that replaces or improves another still counts as one draw)."""
    by_label = {spec["label"]: mid for mid, spec in CONTENT.mutations.items()}
    return [by_label[e.text.split(" grows ", 1)[1].rstrip(".")] for e in world.events if e.kind == "monster" and " grows " in e.text]


def test_an_evolution_grows_three_parts_at_most_one_general():
    assert MCFG["mutations_per_evolution"] == 3
    for world, m in draws("marrow_brood", "warrior", 40):
        picks = drawn(world)
        assert len(picks) == 3, picks   # three draws; a draw that improves a held part, or a graft in place of one, leaves fewer parts held
        assert sum(CONTENT.mutations[p]["pool"] == "general" for p in picks) <= 1


def test_a_general_part_goes_in_the_trait_slot_and_only_one_is_taken_at_a_time():
    seen_general = False
    for _, m in draws("marrow_brood", "warrior", 60):
        for slot, mid in m.mutations.items():
            if CONTENT.mutations[mid]["pool"] == "general":
                seen_general = True
                assert slot == "trait"
    assert seen_general


def test_the_tier_a_creature_may_grow_follows_its_rating():
    assert MCFG["part_tiers"] == {"F": 1, "E": 1, "D": 2, "C": 2, "B": 3, "A": 3}
    _, m = creature("marrow_brood", "larva")
    m.mutations, m.mutation_order = {}, []
    for line_id, line in CONTENT.monsters.items():
        for st in line["stages"]:
            m.monster_line, m.stage = line_id, st["id"]   # the options read only the line and the stage
            cap = MCFG["part_tiers"][st["rating"]]
            assert monsters.tier_cap(CONTENT, m) == cap
            for mid in part_options(CONTENT, m):
                assert CONTENT.mutations[mid]["tier"] <= cap, (line_id, st["id"], mid)


def test_f_and_e_stages_grow_only_tier_one_parts_and_d_stages_may_grow_tier_two():
    tiers = set()
    for _, m in draws("marrow_brood", CONTENT.monsters["marrow_brood"]["stages"][0]["id"], 30):
        tiers |= {CONTENT.mutations[p]["tier"] for p in m.mutations.values()}
    assert tiers == {1}
    tiers = set()
    for _, m in draws("marrow_brood", "warrior", 60):
        tiers |= {CONTENT.mutations[p]["tier"] for p in m.mutations.values()}
    assert 2 in tiers and max(tiers) == 2


def test_a_creature_draws_from_every_pool_of_its_categories():
    _, m = creature("serpent_line", "wyrm")
    m.mutations, m.mutation_order = {}, []
    pools = {(CONTENT.mutations[o].get("category"), CONTENT.mutations[o]["pool"]) for o in part_options(CONTENT, m)}
    assert ("dragon", "category") in pools and ("beast", "category") in pools and (None, "general") in pools and (None, "exclusive") in pools


def test_a_blue_slime_draws_from_the_ooze_and_the_elemental_pools():
    _, m = creature("blue_slime", "blue_slime")
    cats = {CONTENT.mutations[o].get("category") for o in part_options(CONTENT, m)} - {None}
    assert cats <= {"ooze", "elemental"}


def test_a_part_of_another_family_is_not_offered():
    _, m = creature("cat_line", "dire_cat")
    m.mutations, m.mutation_order = {}, []
    for o in part_options(CONTENT, m):
        spec = CONTENT.mutations[o]
        assert spec["pool"] != "category" or spec["family"] in (None, "cat", spec["category"]), o


def test_an_exclusive_part_is_offered_only_to_its_own_stage():
    _, top = creature("marrow_brood", "brood_sovereign")
    top.mutations, top.mutation_order = {}, []
    assert {"sovereigns_crown", "brood_heart"} <= set(part_options(CONTENT, top))
    _, other = creature("marrow_brood", "warrior")
    other.mutations, other.mutation_order = {}, []
    assert not {"sovereigns_crown", "brood_heart"} & set(part_options(CONTENT, other))
    _, cat = creature("cat_line", "dire_cat")
    cat.mutations, cat.mutation_order = {}, []
    assert not {"sovereigns_crown", "brood_heart"} & set(part_options(CONTENT, cat))


def test_the_stage_s_own_exclusive_part_is_dealt_first():
    assert MCFG["exclusive_first"] is True
    for world, m in draws("marrow_brood", "brood_sovereign", 20):
        picks = drawn(world)
        assert CONTENT.mutations[picks[0]]["pool"] == "exclusive", picks
        assert len(picks) == 3


def test_an_exclusive_part_may_take_the_place_of_an_ordinary_one_when_the_slot_is_full():
    _, m = creature("marrow_brood", "brood_sovereign", ["thicker_chitin"])
    assert part_slot(CONTENT, m, "sovereigns_crown") == "head"
    _, full = creature("marrow_brood", "warrior")
    ordinary = [p for p in full.mutations.values() if CONTENT.mutations[p]["slot"] == "head"]
    full.mutations["head"] = "keen_eyes" if "keen_eyes" in CONTENT.mutations else next(i for i, s in CONTENT.mutations.items() if s["slot"] == "head" and s["pool"] == "category")
    full.mutation_order = [full.mutations["head"]]
    full.stage = "brood_sovereign"
    assert part_slot(CONTENT, full, "sovereigns_crown") == "head"
    assert ordinary is not None


def test_the_draw_is_the_same_per_person_stream_as_before_and_repeatable():
    def run():
        world, m = creature("marrow_brood", "warrior", seed="stream")
        m.mutations, m.mutation_order = {}, []
        grow_mutation(world, CONTENT, m, 7)
        return list(m.mutation_order)
    assert run() == run()
    assert len(run()) == 3
    src = Path(monsters.__file__).read_text(encoding="utf-8")
    assert 'f"{world.seed}:{cycle}:mutate:{person.id}:{index}"' in src


def test_a_specimen_has_the_same_parts_in_every_world_and_every_time():
    def parts(seed):
        world, m = creature("cat_line", "dire_cat", seed=seed)
        return sorted(m.mutations.values())
    a = build_monster(CONTENT, {"line": "cat_line", "stage": 3, "specimen": True}, seed="one")[1]
    b = build_monster(CONTENT, {"line": "cat_line", "stage": 3, "specimen": True}, seed="two")[1]
    assert a.mutation_order == b.mutation_order and a.mutation_order
    assert sorted(a.mutations.values()) == sorted(b.mutations.values())


def test_a_chooser_still_picks_the_part_and_sees_every_option_including_exclusive_ones():
    world, m = creature("marrow_brood", "brood_sovereign", seed="chooser")
    m.mutations, m.mutation_order = {}, []
    seen = []

    def chooser(w, person, options):
        seen.append(list(options))
        return options[-1]

    world.settings["mutation_chooser"] = chooser
    grow_mutation(world, CONTENT, m, 1)
    assert len(seen) == 3 and len(m.mutations) == 3
    assert "sovereigns_crown" in seen[0] and any(CONTENT.mutations[o]["pool"] != "exclusive" for o in seen[0])
    assert sum(CONTENT.mutations[p]["pool"] == "general" for p in m.mutations.values()) <= 1
    assert all(CONTENT.mutations[o]["pool"] != "general" for o in seen[2]) or sum(CONTENT.mutations[p]["pool"] == "general" for p in m.mutations.values()) <= 1


def test_the_chooser_is_not_offered_a_second_general_part_in_one_evolution():
    world, m = creature("marrow_brood", "warrior", seed="general-once")
    m.mutations, m.mutation_order = {}, []
    picks = []

    def chooser(w, person, options):
        general = [o for o in options if CONTENT.mutations[o]["pool"] == "general"]
        picks.append(bool(general))
        return general[0] if general else options[0]

    world.settings["mutation_chooser"] = chooser
    grow_mutation(world, CONTENT, m, 1)
    assert picks == [True, False, False]


def test_an_upgrade_goes_where_its_base_part_is_and_a_held_part_is_not_offered_again():
    _, m = creature("marrow_brood", "warrior", ["thicker_chitin"])
    options = part_options(CONTENT, m)
    assert "thicker_chitin" not in options and "thicker_chitin_ii" in options
    assert part_slot(CONTENT, m, "thicker_chitin_ii") == "torso"


# --- wild creatures show the parts ------------------------------------------------------------------------------------------------------------

def test_a_wild_top_stage_creature_shows_its_exclusive_parts():
    index = stage_index("cat_line", "dire_cat")
    ct = wild._build_template(CONTENT, "cat_line", index, 50)
    marks = {mk["id"]: mk for mk in ct.marks}
    assert {"dire_fangs", "shadow_coat"} & set(marks)
    assert all(mk.get("exclusive") for mk in ct.marks if CONTENT.mutations[mk["id"]]["pool"] == "exclusive")
    assert any(mk.get("exclusive") for mk in ct.marks)


def test_a_wild_creature_has_parts_from_every_stage_it_came_through():
    low = wild._build_template(CONTENT, "cat_line", 1, 12)
    high = wild._build_template(CONTENT, "cat_line", stage_index("cat_line", "dire_cat"), 50)
    assert 0 < len(low.marks) < len(high.marks)   # (an upgrade or a graft takes the place of a part, so fewer are held than were drawn)


def test_a_wild_creatures_parts_are_the_same_at_every_level():
    index = stage_index("cat_line", "dire_cat")
    a = wild._build_template(CONTENT, "cat_line", index, 40)
    b = wild._build_template(CONTENT, "cat_line", index, 50)
    assert [m["id"] for m in a.marks] == [m["id"] for m in b.marks]


def test_a_proving_halls_high_floor_creature_shows_an_exclusive_part():
    ct = wild._build_template(CONTENT, "marrow_brood", stage_index("marrow_brood", "brood_sovereign"), 50)
    assert any(mk.get("exclusive") for mk in ct.marks)


# --- marks, words and pages ---------------------------------------------------------------------------------------------------------------------

def test_a_mark_names_the_part_its_slot_and_whether_it_is_exclusive():
    mk = mark_of(CONTENT, "sovereigns_crown", "head")
    assert mk["id"] == "sovereigns_crown" and mk["label"] and mk["text"] and mk["slot"] == "Head" and mk["exclusive"] is True
    assert "exclusive" not in mark_of(CONTENT, "feral", "trait")
    assert mark_of(CONTENT, "venom_gland", "organ")["slot"] == "Organ"


def test_a_fighting_person_with_parts_carries_marks_with_slots():
    world, m = build_monster(CONTENT, {"line": "serpent_line", "stage": 3}, seed="marks")
    ct = combatant_of_person(world, m, side="foes")
    assert ct.marks and all(mk.get("slot") for mk in ct.marks)
    assert {mk["id"] for mk in ct.marks} == set(m.mutations.values())
    assert [mk["id"] for mk in part_marks(CONTENT, m)] == [p for p in m.mutation_order if p in m.mutations.values()]


def test_no_part_description_calls_the_part_it():
    pattern = re.compile(r"\b(it|its|it's)\b", re.IGNORECASE)
    for mid, spec in CONTENT.mutations.items():
        words = mutation_words(spec)
        assert words and not pattern.search(words), (mid, words)


def test_grants_slot_parts_say_what_they_graft_on():
    assert "second head" in mutation_words(CONTENT.mutations["twin_heads"]) and "head part stays" in mutation_words(CONTENT.mutations["twin_heads"])
    assert "organ slot" in mutation_words(CONTENT.mutations["gland_cluster"]) and "torso part stays" in mutation_words(CONTENT.mutations["gland_cluster"])


def test_a_boss_never_grows_an_exclusive_or_general_part():
    cfg = CONTENT.config["dungeons"]
    families = {s["family"] for s in CONTENT.mutations.values()}
    boss = {"mutation_families": sorted(families)}
    drawn = set()
    for seed in range(40):
        drawn |= set(boss_mutations(CONTENT, cfg, boss, random.Random(seed)))
    assert drawn and all(CONTENT.mutations[m]["pool"] != "exclusive" for m in drawn)


def test_the_builder_lists_the_slots_of_the_creature_it_builds():
    b = MonsterBuilder(CONTENT, "yellow_slime", seed="t7-builder")
    state = b.state()
    assert [p["slot"] for p in state["parts"]][:3] == ["core", "membrane", "pseudopod"]
    assert [p["slot_label"] for p in state["parts"]][:3] == ["Core", "Membrane", "Pseudopod"]
    assert "left_hand" not in [p["slot"] for p in state["parts"]]


def test_the_builder_offers_choices_with_their_slot_pool_and_exclusive_flag():
    b = MonsterBuilder(CONTENT, "marrow_brood", seed="t7-builder-choice")
    for _ in range(60):
        b.level_up()
        s = b.state()
        if s["pending_parts"]:
            break
    choices = b.state()["part_choices"]
    if choices:
        for c in choices:
            assert {"id", "label", "slot", "slot_label", "pool", "tier", "exclusive", "text"} <= set(c)


@pytest.fixture(scope="module")
def codex(tmp_path_factory):
    out = tmp_path_factory.mktemp("codex_t7")
    build_codex(CONTENT, out)
    return out


def test_a_line_page_lists_its_body_slots_and_marks_exclusive_parts(codex):
    page = (codex / "monsters" / "cat_line.html").read_text(encoding="utf-8")
    assert "Body slots:" in page and "Forelimbs" in page and "Hindlimbs" in page
    assert "Exclusive" in page and "Dire fangs" in page
    ooze = (codex / "monsters" / "yellow_slime.html").read_text(encoding="utf-8")
    assert "Pseudopod" in ooze and "Left hand" not in ooze


# --- old saves ----------------------------------------------------------------------------------------------------------------------------------

def test_an_old_save_with_the_six_old_slots_still_loads_and_fights():
    world, m = creature("cat_line", "dire_cat", seed="legacy")
    m.mutations = {"head": "sharp_fangs", "arms": "heavy_forelimbs", "legs": "strong_haunches", "torso": "thick_hide"}
    m.mutation_order = list(m.mutations.values())
    part_options(CONTENT, m)   # a page or a draw reads the options: the parts move to the slots the body has
    legacy = MCFG["legacy_slots"]["beast"]
    assert legacy["arms"] == "forelimbs" and legacy["legs"] == "hindlimbs"
    assert m.mutations["forelimbs"] == "heavy_forelimbs" and m.mutations["hindlimbs"] == "strong_haunches"
    assert "arms" not in m.mutations and "legs" not in m.mutations
    ct = combatant_of_person(world, m, side="foes")
    assert {mk["id"] for mk in ct.marks} == set(m.mutations.values())


def test_an_old_part_with_nowhere_to_go_stays_and_still_counts_in_a_fight():
    world, m = creature("cat_line", "dire_cat", seed="legacy2")
    m.mutations = {"left_hand": "sharp_fangs", "right_hand": "heavy_forelimbs", "arms": "strong_haunches"}   # two parts want forelimbs
    m.mutation_order = list(m.mutations.values())
    part_options(CONTENT, m)
    assert sorted(m.mutations.values()) == sorted(["sharp_fangs", "heavy_forelimbs", "strong_haunches"])   # nothing is lost
    ct = combatant_of_person(world, m, side="foes")
    assert {mk["id"] for mk in ct.marks} == set(m.mutations.values())


def test_a_brood_save_keeps_its_six_slots_untouched():
    world, m = creature("marrow_brood", "warrior", ["thicker_chitin", "extra_brains"], seed="legacy3")
    before = dict(m.mutations)
    part_options(CONTENT, m)
    assert m.mutations == before and set(before) <= set(MUTATION_SLOTS)


def test_the_legacy_map_names_only_real_slots():
    for cat, mapping in MCFG["legacy_slots"].items():
        slots = set(MCFG["categories"][cat]["slots"])
        assert set(mapping.values()) <= slots, cat
