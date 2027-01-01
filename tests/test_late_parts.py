"""T55 (docs/LATE_PARTS_DRAFT.md): the late parts. Every tier-2 part in a pool a B or A stage draws has a tier-3 improvement, every B and A stage has special parts, the elemental line has a
second core and the serpent line a second body segment, a body of any B or A stage holds more grows than a normal climb makes, and a save from before gets the parts."""
import collections
import copy
from pathlib import Path

import pytest

from worldgod import monster_player as mp, monsters, saves
from worldgod.content import build_world, load_content, validate_content
from worldgod.model import NPC

ROOT = Path(__file__).resolve().parents[1]
HOSTS = ("order_host", "chaos_host")


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


def person(lid, sid):
    p = NPC(id="m", name="m", faction=None, region="r", archetype="brood_spawn", protected=False, cls="brood_spawn")
    p.monster_line, p.stage, p.mutations, p.mutation_order, p.level = lid, sid, {}, [], 60
    return p


def ba_stages(content):
    return [(lid, st["id"]) for lid, line in content.monsters.items() for st in line["stages"] if st["rating"] in "BA"]


def successors(content):
    out = collections.defaultdict(list)
    for mid, spec in content.mutations.items():
        if spec.get("upgrades"):
            out[spec["upgrades"]].append(mid)
    return out


def capacity(content, lid, sid):
    """The most grows a body can hold: base parts first (the one with the longest chain of improvements first), then improvements, none of the stage's own special parts."""
    kids, M = successors(content), content.mutations
    cap = monsters.tier_cap(content, person(lid, sid))
    depth = lambda k: 1 + max([depth(x) for x in kids.get(k, []) if M[x]["tier"] <= cap] or [0])   # noqa: E731
    p, grows = person(lid, sid), 0
    while grows < 100:
        opts = [o for o in monsters.part_options(content, p) if M[o].get("pool") != "exclusive"]
        base_parts = [o for o in opts if not M[o].get("upgrades")]
        pick = max(base_parts, key=lambda o: (depth(o), o)) if base_parts else (sorted(opts)[0] if opts else None)
        slot = monsters.part_slot(content, p, pick) if pick else None
        if slot is None:
            break
        p.mutations[slot] = pick
        p.mutation_order.append(pick)
        grows += 1
    return grows


def arrival(content, lid, sid):
    """The grows a climb has made on reaching the stage: 3 per evolution, on the longest road from a player's starting line."""
    edges = collections.defaultdict(list)
    for l, line in content.monsters.items():
        for i, st in enumerate(line["stages"]):
            if i + 1 < len(line["stages"]):
                edges[(l, st["id"])].append((l, line["stages"][i + 1]["id"]))
            edges[(l, st["id"])] += [tuple(b.split("/")) for b in st.get("branches") or []]
    best = {}

    def walk(node, d, path):
        best[node] = max(best.get(node, 0), d)
        for nxt in edges[node]:
            if nxt not in path:
                walk(nxt, d + 1, path | {nxt})
    for s in mp.starting_lines(content):
        first = (s, content.monsters[s]["stages"][0]["id"])
        walk(first, 0, {first})
    return 3 * best.get((lid, sid), 0)


# --- part 1 ----------------------------------------------------------------------------------------------------------------------------------------------

def test_every_tier_two_part_in_a_pool_a_b_or_a_stage_draws_has_a_tier_three_part(base):
    up = successors(base)
    drawn = set()
    for lid, sid in ba_stages(base):
        p = person(lid, sid)
        drawn |= {mid for mid, spec in base.mutations.items() if spec.get("pool") in ("category", "general") and monsters.part_in_pool(base, p, spec)}
    assert len(drawn) > 100
    lacking = [m for m in drawn if base.mutations[m]["tier"] == 2 and not base.mutations[m].get("grants_slot") and not up.get(m)]
    assert lacking == [], lacking   # a graft grants a slot and has no chain


def test_a_tier_three_part_is_a_step_over_the_tier_two_part_it_improves(base):
    numeric = lambda s: {k: v for k, v in (s.get("effect") or {}).items()}   # noqa: E731
    every = [m for m, s in base.mutations.items() if s["tier"] == 3 and s.get("upgrades") and s["pool"] in ("category", "general")]
    assert len(every) >= 64 + 3 + 6 + 9   # the 64, the 3 aura tier-3 parts, the 6 general ones and the 9 tier-3 parts that were there before
    new = [m for m in every if m in _new_ids(base)]   # the older nine were written by hand, some trade a stat for armour
    assert len(new) == 73
    for mid in new:
        t3, t2 = base.mutations[mid], base.mutations[base.mutations[mid]["upgrades"]]
        assert t2["tier"] == 2 and t3["slot"] == t2["slot"] and t3["family"] == t2["family"] and t3.get("category") == t2.get("category"), mid
        for key, v in numeric(t2).items():
            assert numeric(t3).get(key, 0) >= v, (mid, key)   # nothing a tier-2 part had is lost
        if t2.get("status") and t3.get("status") == t2["status"]:
            for k in ("chance", "turns", "amount"):
                assert t3.get(k, 0) >= t2.get(k, 0), (mid, k)
            assert t3.get("chance", 0) <= 0.5, mid


def test_the_elemental_aura_parts_have_a_chain_of_three(base):
    up = successors(base)
    for base_id in ("heat_shimmer", "ice_mist", "static_field"):
        t2 = up[base_id]
        assert len(t2) == 1 and base.mutations[t2[0]]["slot"] == "aura" and len(up[t2[0]]) == 1, base_id
        assert base.mutations[up[t2[0]][0]]["tier"] == 3


# --- part 2 ----------------------------------------------------------------------------------------------------------------------------------------------

def test_every_b_and_a_stage_has_a_special_part_in_a_slot_it_has(base):
    for lid, sid in ba_stages(base):
        own = [m for m, s in base.mutations.items() if s.get("exclusive") == f"{lid}/{sid}"]
        assert own, f"{lid}/{sid} has no special part"
        assert len(own) <= 3, (lid, sid)
        for m in own:
            assert monsters.slot_kind(base.mutations[m]["slot"]) in {monsters.slot_kind(s) for s in monsters.body_slots(base, lid, sid)}, m


def test_the_thirteen_stages_that_had_none_have_two_each(base):
    for ref in ("marrow_brood/guardian", "marrow_brood/queens_guard", "evil_chicken/gorgon", "murder_pigeon/dark_eagle", "dragon/dragon", "dragon/elder_dragon", "serpent_line/great_serpent",
                "dark_wolf_warrior/wolf_chieftain", "dark_wolf_shadow/night_paw", "elemental_line/storm_elemental", "elemental_line/primal_elemental", "order_host/order_host_b", "chaos_host/chaos_host_b"):
        own = [m for m, s in base.mutations.items() if s.get("exclusive") == ref]
        assert len(own) == 2 and all(base.mutations[m]["tier"] == 3 for m in own), ref


# --- the extra slots -------------------------------------------------------------------------------------------------------------------------------------

def test_the_elemental_line_has_a_second_core_on_every_stage_and_it_draws_core_parts(base):
    for st in base.monsters["elemental_line"]["stages"]:
        assert "core_2" in monsters.body_slots(base, "elemental_line", st["id"]), st["id"]
    assert monsters.slot_label(base, "core_2") == "Second core"
    p = person("elemental_line", "primal_elemental")
    cores = [m for m in monsters.part_options(base, p) if base.mutations[m]["slot"] == "core" and not base.mutations[m].get("upgrades")]
    assert len(cores) >= 2
    assert monsters.part_slot(base, p, cores[0]) == "core"
    p.mutations["core"] = cores[0]
    assert monsters.part_slot(base, p, cores[1]) == "core_2"   # a different core part goes in the second core


def test_the_serpent_line_has_a_second_body_segment_called_coils_and_it_draws_body_parts(base):
    for st in base.monsters["serpent_line"]["stages"]:
        assert "body_2" in monsters.body_slots(base, "serpent_line", st["id"]), st["id"]
    assert monsters.slot_label(base, "body_2") == "Coils" and monsters.slot_label(base, "body") == "Body"
    p = person("serpent_line", "great_serpent")
    bodies = [m for m in monsters.part_options(base, p) if base.mutations[m]["slot"] == "body" and not base.mutations[m].get("upgrades")]
    assert len(bodies) >= 2
    p.mutations["body"] = bodies[0]
    assert monsters.part_slot(base, p, bodies[1]) == "body_2"


def test_no_other_line_gained_a_slot(base):
    with_core2 = [lid for lid, line in base.monsters.items() for st in line["stages"] if "core_2" in monsters.body_slots(base, lid, st["id"])]
    assert set(with_core2) == {"elemental_line"}
    with_body2 = [lid for lid, line in base.monsters.items() for st in line["stages"] if "body_2" in monsters.body_slots(base, lid, st["id"])]
    assert set(with_body2) == {"serpent_line"}


# --- what a body holds -----------------------------------------------------------------------------------------------------------------------------------

def test_every_playable_b_and_a_body_holds_at_least_three_more_grows_than_a_climb_makes(base):
    short = []
    for lid, sid in ba_stages(base):
        if lid.endswith(HOSTS):
            continue
        held, made = capacity(base, lid, sid), arrival(base, lid, sid)
        if held - made < 3:
            short.append((lid, sid, held, made))
    assert short == [], short


def test_the_gorgon_is_no_longer_full_on_arrival(base):
    assert capacity(base, "evil_chicken", "gorgon") >= 18 and arrival(base, "evil_chicken", "gorgon") == 12


# --- the content and the save step -----------------------------------------------------------------------------------------------------------------------

def test_the_content_is_valid_and_the_new_parts_are_in_house_style(base):
    assert validate_content(base) == [] and monsters.mutation_problems(base) == []
    import re
    for mid, spec in base.mutations.items():
        text = monsters.mutation_words(spec)
        assert not re.search(r"\b[Ii]ts?\b|\bblow", text), (mid, text)


def _old_world(base):
    world = build_world(copy.deepcopy(base), "t55")
    mine = world.content
    new = [m for m in mine.mutations if m in _new_ids(base)]
    for m in new:
        del mine.mutations[m]
    mine.monsters["elemental_line"].pop("slots", None)
    mine.monsters["serpent_line"]["slots"] = ["head", "body", "tail"]
    mine.config["monsters"]["slot_labels"].pop("body_2", None)
    return world, new


def _new_ids(base):
    """The ids this task added: every tier-3 category or general part that improves a tier-2 part, the aura tier-2 and tier-3 parts, and the specials of the 13 stages."""
    ids = {m for m, s in base.mutations.items() if s["tier"] == 3 and s.get("upgrades") and s["pool"] in ("category", "general")}
    ids -= {"faceted_sight", "ridged_chitin", "living_carapace", "iron_muscle", "shedding_armour", "blur_legs", "reaper_claws", "lethargy_spines", "bone_fortress"}
    ids |= {"scorching_haze", "freezing_mist", "charged_field"}
    for ref in ("marrow_brood/guardian", "marrow_brood/queens_guard", "evil_chicken/gorgon", "murder_pigeon/dark_eagle", "dragon/dragon", "dragon/elder_dragon", "serpent_line/great_serpent",
                "dark_wolf_warrior/wolf_chieftain", "dark_wolf_shadow/night_paw", "elemental_line/storm_elemental", "elemental_line/primal_elemental", "order_host/order_host_b", "chaos_host/chaos_host_b"):
        ids |= {m for m, s in base.mutations.items() if s.get("exclusive") == ref}
    return ids


def test_the_format_and_the_step_exist():
    assert saves.FORMAT_VERSION >= 25 and any(fn.__name__ == "_adopt_late_parts" for fn in saves.MIGRATIONS[24])


def test_an_old_world_gets_the_parts_and_the_slots_and_keeps_what_its_creatures_hold(base):
    assert len(_new_ids(base)) == 102
    world, removed = _old_world(base)
    held = monster = NPC(id="old", name="Old", faction=None, region="r", archetype="brood_spawn", protected=False, cls="brood_spawn")
    monster.monster_line, monster.stage, monster.mutations, monster.mutation_order = "evil_chicken", "gorgon", {"head": "sharp_fangs", "torso": "thick_hide"}, ["sharp_fangs", "thick_hide"]
    world.npcs["old"] = monster
    assert len(removed) == 102 and "basalt_hide" not in world.content.mutations
    saves.migrate(world, 24, base)
    mine = world.content
    assert all(m in mine.mutations for m in removed) and mine.mutations["basalt_hide"]["upgrades"] == "hardened_hide"
    assert monsters.body_slots(mine, "elemental_line", "primal_elemental")[:2] == ["core", "core_2"]
    assert monsters.body_slots(mine, "serpent_line", "wyrm")[:3] == ["head", "body", "body_2"] and monsters.slot_label(mine, "body_2") == "Coils"
    assert held.mutations == {"head": "sharp_fangs", "torso": "thick_hide"} and held.monster_line == "evil_chicken"
    assert monsters.mutation_problems(mine) == [] and validate_content(mine) == []


def test_a_world_with_no_current_content_is_left_alone(base):
    world, removed = _old_world(base)
    saves.migrate(world, 24, None)
    assert "basalt_hide" not in world.content.mutations and "core_2" not in monsters.body_slots(world.content, "elemental_line", "primal_elemental")
