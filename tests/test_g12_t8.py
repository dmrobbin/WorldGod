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
        picks.append(plan["options"][0]["id"])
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
    assert [st["id"] for st in base.monsters["evil_chicken"]["stages"]] == ["evil_chicken", "cockatrice", "basilisk", "chimera"], "no old stage is lost"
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
    assert "Chimera (B)" in ends and "Death Vulture (A)" in ends and "Basilisk (C)" not in ends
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


def test_a_wild_kind_of_rank_d_or_above_is_not_met_below_its_rung_of_the_ladder(base):
    """The wild table reads a stage's own `requires.level` for when a character is ready to meet it, and a branch's first stage asks none in content: a D to A entry
    without one was offered to a level 1 character (found by the suite in T8a, the Murder pigeon; and in T8b, the three Kongs)."""
    rungs = base.config["monsters"]["player"]["rank_levels"]
    for kind, spec in base.wild.items():
        stage = wild.stage_spec(base, kind, spec.get("stage"))[2]
        if stage["rating"] in ("D", "C", "B", "A"):
            assert wild.min_level(base, kind) >= rungs[stage["rating"]], (kind, stage["rating"], wild.min_level(base, kind))
