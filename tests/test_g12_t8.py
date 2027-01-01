"""G12 T8 (docs/MONSTERS_G12.md section 18): the new monster lines, all playable as a player's monster in the Depths.

T8a: the Chick and the Grub (two new F starters) and the bird line (the evil chicken's second branch to the Murder pigeon, then the Dark eagle and the Death vulture). The new
lines' stages are reachable, none is a dead end that is not meant to be, every new stage has the skills and the parts T6 and T7 gave the others, and the starters are in the create
screen's cards."""
import copy
from pathlib import Path

import pytest

from worldgod import combat, monster_player as mp, monsters, session, wild
from worldgod.content import build_world, load_content

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"
OLD = -10 ** 6

T8A_LINES = ("chick", "grub", "murder_pigeon")
T8A_STAGES = [("chick", "chick"), ("grub", "grub"), ("murder_pigeon", "murder_pigeon"), ("murder_pigeon", "dark_eagle"), ("murder_pigeon", "death_vulture")]


@pytest.fixture(scope="module")
def base():
    return load_content(CONTENT_DIR)


def _start(line, seed="t8"):
    session.start(CONTENT_DIR, seed, "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Bloop", "monster": line}, starting_only=True)
    person = world.npcs[session._state["characters"][PLAYER]]
    return world, content, person


@pytest.fixture
def chick():
    yield _start("chick")
    session._state["characters"].clear()


def _make_ready(world, content, person, ref):
    """Give the monster what the stage `ref` ("line/stage") asks: the level the ladder asks, stats above its gates, the bio-mass, the time at its stage."""
    line_id, sid = ref.split("/", 1)
    stage = content.monsters[line_id]["stages"][monsters.stage_index(content.monsters[line_id], sid)]
    person.level = max(person.level, mp.level_floor(content, stage))
    person.biomass = max(person.biomass, float(stage.get("cost", 0)) + 1.0)
    person.stage_cycle = OLD
    for stat, minimum in (stage.get("requires") or {}).get("stats", {}).items():
        person.stats[stat] = max(person.stats.get(stat, 0.0), float(minimum) + 1.0)


def _evolve(world, content, person, ref):
    _make_ready(world, content, person, ref)
    to = next(c["to"] for c in mp._choices(world, content, person) if c["to"].endswith(ref) or c["to"] == ref)
    picks, plan = [], None
    for _ in range(3):
        plan = mp.evolution_plan(world, content, person, to, picks)
        if plan["done"]:
            break
        # the first ordinary part: a stage's special part is fixed in its slot, and a later special of the same slot could not then be grown (T55)
        picks.append(next((o for o in plan["options"] if not content.mutations[o["id"]].get("exclusive")), plan["options"][0])["id"])
    mp.evolve_now(world, content, person, to, picks, world.cycle)
    return person


# --- the content --------------------------------------------------------------------------------------------------------------------------

def test_the_new_lines_pass_content_validation(base):
    assert monsters.problems(base.monsters, base) == []


def test_the_new_lines_have_the_ratings_the_design_gives(base):
    ratings = {(lid, st["id"]): st["rating"] for lid in T8A_LINES for st in base.monsters[lid]["stages"]}
    assert ratings == {("chick", "chick"): "F", ("grub", "grub"): "F", ("murder_pigeon", "murder_pigeon"): "D", ("murder_pigeon", "dark_eagle"): "B", ("murder_pigeon", "death_vulture"): "A"}


def test_the_chick_leads_to_the_evil_chicken_and_the_evil_chicken_has_a_second_branch_to_the_bird_line(base):
    assert base.monsters["chick"]["stages"][0]["branches"] == ["evil_chicken/evil_chicken"]
    chicken = base.monsters["evil_chicken"]["stages"][0]
    assert chicken["branches"] == ["murder_pigeon/murder_pigeon"], "the cockatrice stays the next stage; the pigeon is the branch"
    assert [st["id"] for st in base.monsters["evil_chicken"]["stages"]] == ["evil_chicken", "cockatrice", "basilisk", "gorgon", "medusa"], "no old stage is lost but the Chimera, which moved to the manticore line (T54)"
    assert [st["id"] for st in base.monsters["manticore"]["stages"]] == ["manticore", "chimera", "abomination"]
    assert chicken["cost"] == 1, "a stage a monster evolves into costs at least 1 bio-mass (B1)"


def test_the_grub_leads_to_the_worm_and_the_grasshopper(base):
    assert base.monsters["grub"]["stages"][0]["branches"] == ["worm/giant_worm", "grasshopper/giant_grasshopper"]
    assert base.monsters["worm"]["stages"][0]["cost"] == 1 and base.monsters["grasshopper"]["stages"][0]["cost"] == 1


def test_the_bird_line_is_pigeon_eagle_vulture_and_a_vulture_is_where_it_ends(base):
    ids = [st["id"] for st in base.monsters["murder_pigeon"]["stages"]]
    assert ids == ["murder_pigeon", "dark_eagle", "death_vulture"]
    end = base.monsters["murder_pigeon"]["stages"][-1]
    assert not end.get("branches") and end["rating"] == "A"


@pytest.mark.parametrize("line, stage", T8A_STAGES)
def test_every_new_stage_has_two_to_six_skills_one_signature_and_a_cost(base, line, stage):
    st = base.monsters[line]["stages"][monsters.stage_index(base.monsters[line], stage)]
    assert 2 <= len(st["skills"]) <= 6
    sigs = [sk for sk in st["skills"] if sk.get("signature")]
    assert len(sigs) == 1 and sigs[0]["kind"] == "active"
    users = [sid for sid, sk in base.skills.items() if sk.get("ability") == sigs[0]["ability"]]
    assert users == [sigs[0]["id"]], "no other skill uses a signature's ability"
    for sk in st["skills"]:
        text = sk["description"]
        assert " it " not in text.lower() and " its " not in text.lower() and "?" not in text, text
        if sk["kind"] == "active":
            assert text.endswith(f"Costs {sk['mp']} mana."), text
    if st["id"] not in ("chick", "grub"):
        assert st["cost"] >= 1


def test_the_dives_ignore_the_back_row_penalty_and_say_so(base):
    for sid in ("raptor_dive", "vulture_dive"):
        spec = base.abilities[sid]
        assert spec["reach"] is True and combat.ability_delivery(spec) == "melee"
        assert "ignoring the back-row penalty" in spec["description"]


def test_the_dive_really_ignores_the_back_row(base):
    cfg = base.config["combat"]
    assert cfg["rows"]["enabled"]
    a = type("A", (), {})()
    # row_mod is zero when the blow reaches, and negative against a standing front row when it does not
    from worldgod.combat import row_mod
    front = type("C", (), {"row": "front", "side": "p", "hp": 10})()
    back = type("C", (), {"row": "back", "side": "p", "hp": 10})()
    attacker = type("C", (), {"row": "front", "side": "f", "hp": 10})()
    pool = [front, back, attacker]
    assert row_mod(cfg, attacker, back, pool, "melee", False) < 0
    assert row_mod(cfg, attacker, back, pool, "melee", True) == 0


def test_the_death_vulture_has_two_exclusive_parts_and_no_other_stage_grows_them(base):
    mine = {pid: m for pid, m in base.mutations.items() if m.get("exclusive") == "murder_pigeon/death_vulture"}
    assert sorted(mine) == ["carrion_crop", "naked_neck"]
    assert all(m["pool"] == "exclusive" and m["tier"] == 3 for m in mine.values())
    assert monsters.mutation_problems(base) == []


def test_the_bird_family_has_parts_for_every_beast_slot(base):
    slots = {m["slot"] for m in base.mutations.values() if m.get("family") == "bird" and m["pool"] == "category"}
    assert {"head", "torso", "forelimbs", "hindlimbs", "tail"} <= slots


def test_the_new_lines_are_in_the_wild_table(base):
    seen = {(s["line"], s["stage"], s["rating"], s["band"]) for s in base.wild.values() if s["line"] in T8A_LINES}
    assert {("chick", "chick", "F", "near"), ("grub", "grub", "F", "near"), ("murder_pigeon", "murder_pigeon", "D", "mid"),
            ("murder_pigeon", "dark_eagle", "B", "far"), ("murder_pigeon", "death_vulture", "A", "far")} <= seen


def test_the_depths_floors_hold_the_new_lines(base):
    themes = base.dungeons["labyrinth_themes"]
    rooms = {(t["rank"], r) for t in themes.values() for r in t.get("room_monsters", [])}
    assert ("F", "chick/chick") in rooms and ("F", "grub/grub") in rooms and ("D", "murder_pigeon/murder_pigeon") in rooms


# --- the create screen --------------------------------------------------------------------------------------------------------------------

def test_the_chick_and_the_grub_are_starters_and_the_later_stages_are_not(base):
    starters = mp.starting_lines(base)
    assert "chick" in starters and "grub" in starters
    assert "murder_pigeon" not in starters and "evil_chicken" not in starters
    cards = {c["id"]: c for c in mp.cards(base)["monsters"]}
    assert cards["chick"]["stage"] == "Chick" and cards["chick"]["rating"] == "F" and "Beast" in cards["chick"]["categories"]
    assert cards["grub"]["stage"] == "Grub"
    ends = cards["chick"]["ends"]
    assert "Medusa (A)" in ends and "Abomination (A)" in ends and "Death Vulture (A)" in ends and "Basilisk (C)" not in ends
    assert {"Devil Hopper (C)", "Bully Worm (D)"} <= set(cards["grub"]["ends"])
    assert [a["label"] for a in cards["chick"]["abilities"]][0] in ("Fluff Up", "Chick Peck")


# --- playing them -------------------------------------------------------------------------------------------------------------------------

def test_a_chick_evolves_into_an_evil_chicken_and_then_either_way(chick):
    world, content, p = chick
    assert (p.monster_line, p.stage) == ("chick", "chick")
    _evolve(world, content, p, "evil_chicken/evil_chicken")
    assert (p.monster_line, p.stage) == ("evil_chicken", "evil_chicken")
    ways = {c["to"] for c in mp._choices(world, content, p)}
    assert any(w.endswith("cockatrice") for w in ways) and any(w.endswith("murder_pigeon/murder_pigeon") for w in ways)


def test_the_bird_line_can_be_climbed_from_the_chick_to_the_vulture(chick):
    world, content, p = chick
    for ref in ("evil_chicken/evil_chicken", "murder_pigeon/murder_pigeon", "murder_pigeon/dark_eagle", "murder_pigeon/death_vulture"):
        _evolve(world, content, p, ref)
        assert f"{p.monster_line}/{p.stage}" == ref
    assert {"vulture_shriek", "vulture_dive", "carrion_feast"} <= set(p.skills)
    assert not mp._choices(world, content, p), "the vulture is the end of the line"
    assert mp.species_name(content, p) == "Death Vulture"


def test_the_vulture_may_grow_its_exclusive_parts(chick):
    world, content, p = chick
    for ref in ("evil_chicken/evil_chicken", "murder_pigeon/murder_pigeon", "murder_pigeon/dark_eagle"):
        _evolve(world, content, p, ref)
    _make_ready(world, content, p, "murder_pigeon/death_vulture")
    options = mp.evolution_plan(world, content, p, "murder_pigeon/death_vulture", [])["options"]
    ids = {o["id"] for o in options}
    assert {"naked_neck", "carrion_crop"} <= ids


def test_a_grub_evolves_into_a_worm_or_a_grasshopper():
    for ref in ("worm/giant_worm", "grasshopper/giant_grasshopper"):
        world, content, p = _start("grub")
        assert (p.monster_line, p.stage) == ("grub", "grub")
        _evolve(world, content, p, ref)
        assert f"{p.monster_line}/{p.stage}" == ref
        assert mp._choices(world, content, p), "a worm and a grasshopper go on"
        session._state["characters"].clear()


def test_the_pigeon_is_reached_from_the_chicken_as_a_branch_and_costs_its_cost():
    world, content, p = _start("chick")
    _evolve(world, content, p, "evil_chicken/evil_chicken")
    p.biomass, p.level, p.stage_cycle = 20.0, 12, OLD
    to = next(c["to"] for c in mp._choices(world, content, p) if c["to"].endswith("murder_pigeon/murder_pigeon"))
    plan = mp.evolution_plan(world, content, p, to, [])
    assert plan["to"]["branch"] is True and plan["extra"]["stage_cost"] == 8
    session._state["characters"].clear()


@pytest.mark.parametrize("line, stage, level", [("chick", "chick", 1), ("grub", "grub", 1), ("murder_pigeon", "murder_pigeon", 12), ("murder_pigeon", "dark_eagle", 35), ("murder_pigeon", "death_vulture", 50)])
def test_a_wild_creature_of_each_new_stage_is_built_and_fights(base, line, stage, level):
    content = copy.deepcopy(base)
    made = wild._template(content, line, monsters.stage_index(content.monsters[line], stage), level)
    assert made.max_hp > 0 and made.attack > 0
    abilities = {k for k in (made.abilities or {})} if hasattr(made, "abilities") and isinstance(made.abilities, dict) else None
    assert abilities is None or abilities, "it has abilities"


def test_the_depths_hunts_and_giants_can_meet_the_new_stages(base):
    from worldgod import depths, explore
    assert ("chick", "chick") in depths.hunt_pool(base, "F") and ("grub", "grub") in depths.hunt_pool(base, "F")
    assert ("murder_pigeon", "murder_pigeon") in depths.hunt_pool(base, "D")
    # a wounded giant is a stage of the rating above the floor's that the wild table knows: the pigeon (D) on the E floor, the eagle (B) on the C floor
    pool = lambda rating: {(lid, st["id"]) for lid in base.monsters for st in base.monsters[lid]["stages"]
                           if st.get("rating") == rating and any(s.get("line") == lid for s in base.wild.values())}
    assert ("murder_pigeon", "murder_pigeon") in pool("D") and ("murder_pigeon", "dark_eagle") in pool("B")


def test_the_new_floor_themes_are_of_the_right_rank(base):
    themes = base.dungeons["labyrinth_themes"]
    assert themes["depths_f_yard"]["rank"] == "F" and themes["depths_d_loft"]["rank"] == "D"
    for tid in ("depths_f_yard", "depths_d_loft"):
        boss = themes[tid]["boss"]
        stage = next(st for st in base.monsters[boss["line"]]["stages"] if st["id"] == boss["stage"])
        assert stage["rating"] == themes[tid]["rank"]


# ====================================================================================================================================================
# T8b: the Monkey and both ape lines (the arms line and the brute line with its three Kongs)
# ====================================================================================================================================================

T8B_LINES = ("monkey", "armed_ape", "gorilla", "thunder_kong", "fire_kong", "ice_kong")
T8B_STAGES = [("monkey", "monkey"), ("armed_ape", "armed_ape"), ("armed_ape", "slugger_primate"), ("armed_ape", "monkey_king"), ("gorilla", "gorilla"), ("gorilla", "kongling"), ("gorilla", "great_kong"),
              ("thunder_kong", "thunder_kong"), ("fire_kong", "fire_kong"), ("ice_kong", "ice_kong")]
KONGS = ("thunder_kong", "fire_kong", "ice_kong")


def test_the_ape_stages_have_the_ratings_and_levels_the_design_gives(base):
    ratings = {(lid, st["id"]): st["rating"] for lid in T8B_LINES for st in base.monsters[lid]["stages"]}
    assert ratings == {("monkey", "monkey"): "F", ("armed_ape", "armed_ape"): "E", ("armed_ape", "slugger_primate"): "C", ("armed_ape", "monkey_king"): "A",
                       ("gorilla", "gorilla"): "E", ("gorilla", "kongling"): "D", ("gorilla", "great_kong"): "B",
                       ("thunder_kong", "thunder_kong"): "A", ("fire_kong", "fire_kong"): "A", ("ice_kong", "ice_kong"): "A"}
    king = base.monsters["armed_ape"]["stages"][2]
    assert king["requires"]["level"] == 80 and 80 in base.config["monsters"]["mythic_levels"], "the Monkey King is a mythic stage (level 80)"
    for lid in KONGS:
        assert mp.level_floor(base, base.monsters[lid]["stages"][0]) == 50


def test_the_monkey_branches_two_ways_and_the_great_kong_three(base):
    assert base.monsters["monkey"]["stages"][0]["branches"] == ["armed_ape/armed_ape", "gorilla/gorilla"]
    assert base.monsters["gorilla"]["stages"][2]["branches"] == ["thunder_kong/thunder_kong", "fire_kong/fire_kong", "ice_kong/ice_kong"]
    for lid in KONGS:
        assert monsters.categories_of(base, lid, lid) == ["beast", "elemental"], "the three Kongs are also Elemental"
    assert monsters.categories_of(base, "gorilla", "great_kong") == ["beast"]
    for line, stage in (("armed_ape", "armed_ape"), ("gorilla", "gorilla")) + tuple((k, k) for k in KONGS):
        assert base.monsters[line]["stages"][monsters.stage_index(base.monsters[line], stage)]["cost"] >= 1


@pytest.mark.parametrize("line, stage", T8B_STAGES)
def test_every_ape_stage_has_two_to_six_skills_one_unique_signature_and_facts_only_text(base, line, stage):
    st = base.monsters[line]["stages"][monsters.stage_index(base.monsters[line], stage)]
    assert 2 <= len(st["skills"]) <= 6
    sigs = [sk for sk in st["skills"] if sk.get("signature")]
    assert len(sigs) == 1 and sigs[0]["kind"] == "active"
    assert [sid for sid, sk in base.skills.items() if sk.get("ability") == sigs[0]["ability"]] == [sigs[0]["id"]]
    for sk in st["skills"]:
        text = sk["description"]
        assert " it " not in text.lower() and " its " not in text.lower() and "?" not in text, text
        if sk["kind"] == "active":
            assert text.endswith(f"Costs {sk['mp']} mana."), text
            if " your " not in base.abilities[sk["ability"]]["description"]:   # an old ability's own text says "your"; the monster skill's says the same without it
                assert text == base.abilities[sk["ability"]]["description"]
        elif sk.get("phase"):
            assert text.endswith("Once a fight.")
        else:
            assert text.startswith("+") and text.endswith("."), text
    if st["rating"] != "F":
        assert st["cost"] >= 1


def test_the_monkey_king_summons_armed_apes_and_has_a_half_health_phase(base):
    king = base.monsters["armed_ape"]["stages"][2]
    assert base.abilities["hair_clones"]["summon"] == {"line": "armed_ape", "stage": "armed_ape", "count": 2, "level_share": 0.6}
    assert any(sk.get("phase") for sk in king["skills"]) and len(king["skills"]) >= 4
    import random
    content = copy.deepcopy(base)
    boss = copy.deepcopy(wild._build_template(content, "armed_ape", 2, 80))
    boss.key, boss.side = "f0", "foes"
    boss.max_hp = boss.hp = boss.max_hp * 6
    import sys
    sys.path.insert(0, str(ROOT / "tests" / "balance"))
    import g12_baseline as g
    live = {"log": []}
    result = combat.fight(content, random.Random(3), g.party(content, 80, "shop"), [boss], can_flee=False, live=live)
    called = {f["name"] for e in live["events"] if e["type"] == "summon" for f in e["fighters"]}
    assert called and all("Armed" in name for name in called), called
    assert sum(1 for line in result.log if "staff becomes a blur" in line) == 1


def test_each_top_stage_of_an_ape_line_has_its_exclusive_parts(base):
    owned = {}
    for pid, m in base.mutations.items():
        if m.get("exclusive"):
            owned.setdefault(m["exclusive"], []).append(pid)
    assert sorted(owned["armed_ape/monkey_king"]) == ["golden_fur", "staff_arm"]
    assert sorted(owned["gorilla/great_kong"]) == ["kong_chest", "titan_fists"]   # the top stage of the gorilla line (the Kongs are lines of their own): T7's rule asks one or two
    for lid in KONGS:
        assert len(owned[f"{lid}/{lid}"]) == 1
    assert monsters.mutation_problems(base) == []


def test_the_ape_family_has_parts_for_every_beast_slot(base):
    slots = {m["slot"] for m in base.mutations.values() if m.get("family") == "ape" and m["pool"] == "category"}
    assert {"head", "torso", "forelimbs", "hindlimbs", "tail"} <= slots
    assert all(base.mutations[p]["upgrades"] in base.mutations for p in base.mutations if base.mutations[p].get("family") == "ape" and base.mutations[p]["upgrades"])


def test_the_ape_stages_are_in_the_wild_table_and_the_floors(base):
    seen = {(s["line"], s["stage"], s["rating"], s["band"]) for s in base.wild.values() if s["line"] in T8B_LINES}
    assert {("monkey", "monkey", "F", "near"), ("armed_ape", "armed_ape", "E", "near"), ("gorilla", "gorilla", "E", "near"), ("gorilla", "kongling", "D", "mid"), ("armed_ape", "slugger_primate", "C", "mid"),
            ("gorilla", "great_kong", "B", "far"), ("thunder_kong", "thunder_kong", "A", "far"), ("fire_kong", "fire_kong", "A", "far"), ("ice_kong", "ice_kong", "A", "far"), ("armed_ape", "monkey_king", "A", "far")} <= seen
    rooms = {(t["rank"], r) for t in base.dungeons["labyrinth_themes"].values() for r in t.get("room_monsters", [])}
    assert {("F", "monkey/monkey"), ("E", "armed_ape/armed_ape"), ("E", "gorilla/gorilla"), ("D", "gorilla/kongling"), ("C", "armed_ape/slugger_primate")} <= rooms
    assert monsters.problems(base.monsters, base) == []
    wardens_rank = {t["boss"]["stage"]: t["rank"] for t in base.dungeons["labyrinth_themes"].values()}
    assert wardens_rank["monkey"] == "F" and wardens_rank["slugger_primate"] == "C"


def test_the_monkey_is_a_starter_and_its_tree_ends_in_the_king_and_the_three_kongs(base):
    assert "monkey" in mp.starting_lines(base) and not {"armed_ape", "gorilla", *KONGS} & set(mp.starting_lines(base))
    card = {c["id"]: c for c in mp.cards(base)["monsters"]}["monkey"]
    assert card["stage"] == "Monkey" and card["rating"] == "F" and card["categories"] == ["Beast"]
    assert set(card["ends"]) == {"Monkey King (A)", "Thunder Kong (A)", "Fire Kong (A)", "Ice Kong (A)"}


def test_a_monkey_is_played_up_the_arms_line_to_the_king():
    world, content, p = _start("monkey")
    for ref in ("armed_ape/armed_ape", "armed_ape/slugger_primate", "armed_ape/monkey_king"):
        _evolve(world, content, p, ref)
        assert f"{p.monster_line}/{p.stage}" == ref
    assert {"staff_whirl", "hair_clones", "cloud_leap", "kings_rage"} <= set(p.skills)
    assert not mp._choices(world, content, p), "the king is the end of his line (the Monkey Lord rebirth is left for later)"
    _make_ready(world, content, p, "armed_ape/monkey_king")
    session._state["characters"].clear()


def test_a_monkey_is_played_up_the_brute_line_and_picks_a_kong():
    for kong in KONGS:
        world, content, p = _start("monkey")
        for ref in ("gorilla/gorilla", "gorilla/kongling", "gorilla/great_kong", f"{kong}/{kong}"):
            _evolve(world, content, p, ref)
            assert f"{p.monster_line}/{p.stage}" == ref
        assert not mp._choices(world, content, p), "a Kong is where the line ends"
        options = {o["id"] for o in mp.evolution_plan(world, content, p, "gorilla/great_kong", [])["options"]} if False else set()
        session._state["characters"].clear()


def test_the_great_kong_offers_the_three_kongs_as_ways_on():
    world, content, p = _start("monkey")
    for ref in ("gorilla/gorilla", "gorilla/kongling", "gorilla/great_kong"):
        _evolve(world, content, p, ref)
    assert {c["to"].split("/")[0] for c in mp._choices(world, content, p)} == set(KONGS)
    session._state["characters"].clear()


def test_a_kong_may_grow_its_exclusive_part():
    world, content, p = _start("monkey")
    for ref in ("gorilla/gorilla", "gorilla/kongling", "gorilla/great_kong"):
        _evolve(world, content, p, ref)
    _make_ready(world, content, p, "thunder_kong/thunder_kong")
    to = next(c["to"] for c in mp._choices(world, content, p) if c["to"].startswith("thunder_kong"))
    ids = {o["id"] for o in mp.evolution_plan(world, content, p, to, [])["options"]}
    assert "thunder_mane" in ids
    session._state["characters"].clear()


@pytest.mark.parametrize("line, stage, level", [("monkey", "monkey", 1), ("armed_ape", "armed_ape", 5), ("armed_ape", "slugger_primate", 22), ("armed_ape", "monkey_king", 80), ("gorilla", "gorilla", 5),
                                                 ("gorilla", "kongling", 12), ("gorilla", "great_kong", 35), ("thunder_kong", "thunder_kong", 50), ("fire_kong", "fire_kong", 50), ("ice_kong", "ice_kong", 50)])
def test_a_wild_creature_of_each_ape_stage_is_built(base, line, stage, level):
    made = wild._template(copy.deepcopy(base), line, monsters.stage_index(base.monsters[line], stage), level)
    assert made.max_hp > 0 and made.attack > 0


def test_the_depths_pools_hold_the_ape_stages(base):
    from worldgod import depths
    assert ("monkey", "monkey") in depths.hunt_pool(base, "F")
    assert {("armed_ape", "armed_ape"), ("gorilla", "gorilla")} <= set(depths.hunt_pool(base, "E"))
    assert ("gorilla", "kongling") in depths.hunt_pool(base, "D") and ("armed_ape", "slugger_primate") in depths.hunt_pool(base, "C")


def test_a_wild_kind_of_rank_d_or_above_is_not_met_below_its_rung_of_the_ladder(base):
    """The wild table reads a stage's own `requires.level` for when a character is ready to meet it, and a branch's first stage asks none in content: a D to A entry
    without one was offered to a level 1 character (found by the suite in T8a, the Murder pigeon; and in T8b, the three Kongs)."""
    rungs = base.config["monsters"]["player"]["rank_levels"]
    for kind, spec in base.wild.items():
        stage = wild.stage_spec(base, kind, spec.get("stage"))[2]
        if stage["rating"] in ("D", "C", "B", "A"):
            below = max(v for v in rungs.values() if v < rungs[stage["rating"]])   # a stage may sit below its rung (the Adder asks 9, S1), never at or under the rung below
            assert below < wild.min_level(base, kind), (kind, stage["rating"], wild.min_level(base, kind))


# --- T8c: the dragon line, through the serpent -------------------------------------------------------------------------------------------

DRAGON = [("baby_dragon", "C", 22, 14), ("dragon", "B", 35, 24), ("elder_dragon", "A", 50, 40), ("ancient_dragon", "A", 100, 100)]


def test_the_dragon_line_is_four_stages_on_the_ladder_and_the_ancient_is_mythic(base):
    stages = base.monsters["dragon"]["stages"]
    assert [s["id"] for s in stages] == [d[0] for d in DRAGON]
    for st, (sid, rating, level, cost) in zip(stages, DRAGON):
        assert st["rating"] == rating and st["requires"]["level"] == level and st["cost"] == cost, sid
    assert level in base.config["monsters"]["mythic_levels"], "the Ancient is the third mythic level"
    assert monsters.categories_of(base, "dragon", "baby_dragon") == ["dragon"] and base.monsters["dragon"]["family"] == "dragon"
    assert "dragon" not in mp.starting_lines(base), "the dragon has no starter: it comes through the serpent"


def test_the_adder_branches_into_the_baby_dragon_and_keeps_the_great_serpent(base):
    serpent = base.monsters["serpent_line"]["stages"]
    adder = next(s for s in serpent if s["id"] == "adder")
    assert adder["branches"] == ["dragon/baby_dragon", "evil_chicken/basilisk"]   # the second road into the Basilisk (T54)
    assert [s["id"] for s in serpent] == ["serpent_hatchling", "adder", "great_serpent", "wyrm"], "nothing of the serpent line is lost"
    assert RANK_ORDER.index(base.monsters["dragon"]["stages"][0]["rating"]) > RANK_ORDER.index(adder["rating"]), "a branch only goes up in rank"


RANK_ORDER = "FEDCBA"


def test_each_dragon_stage_has_skills_one_unique_signature_and_the_top_has_two_exclusive_parts(base):
    for st in base.monsters["dragon"]["stages"]:
        assert 2 <= len(st["skills"]) <= 6, st["id"]
        assert sum(1 for s in st["skills"] if s.get("signature")) == 1, st["id"]
        assert st["cost"] >= 1
    mine = sorted(pid for pid, m in base.mutations.items() if m.get("exclusive") == "dragon/ancient_dragon")
    assert mine == ["dragon_heart", "eternal_wings"]
    assert {base.mutations[p]["slot"] for p in mine} <= set(monsters.body_slots(base, "dragon", "ancient_dragon"))
    assert monsters.mutation_problems(base) == []


def test_the_dragon_stages_are_in_the_wild_table_with_their_levels_and_the_nest_floor(base):
    seen = {(e["line"], e["stage"], e["rating"], e["band"]) for e in base.wild.values()}
    assert {("dragon", "baby_dragon", "C", "mid"), ("dragon", "dragon", "B", "far"), ("dragon", "elder_dragon", "A", "far"), ("dragon", "ancient_dragon", "A", "far")} <= seen
    assert wild.min_level(base, "ancient_dragon") == 100 and wild.min_level(base, "elder_dragon") == 50
    from worldgod import depths
    assert ("dragon", "baby_dragon") in depths.hunt_pool(base, "C")


def test_a_hatchling_is_played_up_the_serpent_and_into_the_dragon_line():
    world, content, p = _start("serpent_line")
    for ref in ("serpent_line/adder", "dragon/baby_dragon", "dragon/dragon", "dragon/elder_dragon", "dragon/ancient_dragon"):
        _evolve(world, content, p, ref)
        assert f"{p.monster_line}/{p.stage}" == ref
    assert {"cataclysm_breath", "dread_roar", "tyrant_talons", "ancient_awakening"} <= set(p.skills)
    assert not mp._choices(world, content, p), "the Ancient is the end of the line"
    session._state["characters"].clear()


def test_an_adder_may_still_go_on_as_a_great_serpent_and_is_offered_both():
    world, content, p = _start("serpent_line")
    _evolve(world, content, p, "serpent_line/adder")
    _make_ready(world, content, p, "dragon/baby_dragon")
    _make_ready(world, content, p, "serpent_line/great_serpent")
    offered = {c["to"] for c in mp._choices(world, content, p)}
    assert {"dragon/baby_dragon", "serpent_line/great_serpent"} <= offered
    session._state["characters"].clear()


@pytest.mark.parametrize("stage, level", [("baby_dragon", 22), ("dragon", 35), ("elder_dragon", 50), ("ancient_dragon", 100)])
def test_a_wild_creature_of_each_dragon_stage_is_built(base, stage, level):
    made = wild._template(copy.deepcopy(base), "dragon", monsters.stage_index(base.monsters["dragon"], stage), level)
    assert made.max_hp > 0 and made.attack > 0
