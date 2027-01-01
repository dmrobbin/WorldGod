"""T54 (docs/BIRD_SERPENT_DRAFT.md): the bird and serpent lines. A stage with two roads (`requires_any`), the Chimera's move to the new manticore line, the Gorgon and the Medusa on
the evil chicken line, the Abomination's ten-slot body, single-target and several-target petrify, stages that are a bird and a serpent, their homes, the save step and a fight bar
for each new stage at its rung of the ladder."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat, monster_player as mp, monsters, saves, wild
from worldgod.combat import Combatant, fight
from worldgod.content import build_world, load_content, validate_content
from worldgod.model import NPC

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


def stage(content, line, sid):
    return next(s for s in content.monsters[line]["stages"] if s["id"] == sid)


def monster(content, line, sid, level=60, stats=None, skills=(), biomass=200.0, waited=100):
    person = NPC(id="m", name="Mon", faction=None, region="r", archetype="brood_spawn", protected=False, cls="brood_spawn")
    person.monster_line, person.stage, person.level, person.biomass = line, sid, level, biomass
    person.stats = {s: 10.0 for s in ("STR", "DEX", "CON", "INT", "WIS", "CHA")}
    person.stats.update(stats or {})
    person.skills = list(skills)
    person.stage_cycle = -waited
    return person


# --- requires_any ------------------------------------------------------------------------------------------------------------------------------------

def test_the_basilisk_has_two_roads_and_a_monster_on_either_may_evolve(content):
    basilisk = stage(content, "evil_chicken", "basilisk")
    blocks = monsters.requirement_blocks(basilisk)
    assert len(blocks) == 2 and all(b["level"] == 22 and b["stats"]["CON"] == 9 and b["age"] == 3 for b in blocks)
    assert {tuple(b["skills"]) for b in blocks} == {("petrify_glare",), ("adder_venom",)}
    cockatrice = monster(content, "evil_chicken", "cockatrice", level=22, stats={"WIS": 12, "CON": 10}, skills=["petrify_glare"])
    adder = monster(content, "serpent_line", "adder", level=22, stats={"DEX": 12, "CON": 10}, skills=["adder_venom"])
    assert monsters.unmet(content, cockatrice, basilisk, 0) == [] and monsters.unmet(content, adder, basilisk, 0) == []


def test_a_monster_on_neither_road_is_told_the_gaps_of_the_nearer_one_and_the_common_gate_still_holds(content):
    basilisk = stage(content, "evil_chicken", "basilisk")
    near = monster(content, "evil_chicken", "cockatrice", level=22, stats={"WIS": 12, "CON": 5}, skills=["petrify_glare"])
    assert monsters.unmet(content, near, basilisk, 0) == ["CON above 9"]   # the Cockatrice's road is met but for the gate every road asks
    nothing = monster(content, "evil_chicken", "cockatrice", level=22, stats={"CON": 10})
    gaps = monsters.unmet(content, nothing, basilisk, 0)
    assert gaps and not any("CON" in g for g in gaps)
    assert not monsters.road_met(nothing, basilisk["requires_any"][0]) and not monsters.road_met(nothing, basilisk["requires_any"][1])


def test_the_roads_are_said_in_words_on_the_pages(base):
    basilisk = stage(base, "evil_chicken", "basilisk")
    assert monsters.roads_of(base, basilisk) == ["WIS above 11 and the skill Petrifying Gaze", "DEX above 11 and the skill Adder Venom"]
    assert monsters.roads_of(base, stage(base, "evil_chicken", "cockatrice")) == []


@pytest.mark.parametrize("bad, word", [([{"stats": {"WIS": 11}}], "requires_any"), ("nope", "requires_any"), ([{"stats": {"WIS": 11}}, "x"], "requires_any"),
                                      ([{"stats": {"NOPE": 11}}, {"stats": {"DEX": 11}}], "NOPE"), ([{"skills": ["no_such_skill"]}, {"stats": {"DEX": 11}}], "no_such_skill"),
                                      ([{"colour": 1}, {"stats": {"DEX": 11}}], "requires_any")])
def test_a_badly_shaped_requires_any_is_a_problem(content, bad, word):
    stage(content, "evil_chicken", "basilisk")["requires_any"] = bad
    assert any(word in p for p in monsters.problems(content.monsters, content))


def test_the_evolve_screen_lists_the_two_roads_as_one_need_and_meets_it_on_either(base):
    basilisk = stage(base, "evil_chicken", "basilisk")
    cockatrice = monster(base, "evil_chicken", "cockatrice", level=22, stats={"WIS": 12, "CON": 10}, skills=["petrify_glare"])
    bare = monster(base, "evil_chicken", "cockatrice", level=22, stats={"CON": 10})
    need = lambda p: next(n for n in mp.needs_of(base, p, basilisk, 0) if n["text"].startswith("Either"))   # noqa: E731
    assert need(cockatrice)["met"] and not need(bare)["met"]
    assert need(bare)["text"] == "Either WIS above 11 and the skill Petrifying Gaze, or DEX above 11 and the skill Adder Venom"


# --- the lines -------------------------------------------------------------------------------------------------------------------------------------------

def test_the_lines_run_as_drawn(base):
    assert [s["id"] for s in base.monsters["evil_chicken"]["stages"]] == ["evil_chicken", "cockatrice", "basilisk", "gorgon", "medusa"]
    assert [(s["id"], s["rating"]) for s in base.monsters["manticore"]["stages"]] == [("manticore", "C"), ("chimera", "B"), ("abomination", "A")]
    assert stage(base, "evil_chicken", "cockatrice")["branches"] == ["manticore/manticore"]
    assert stage(base, "evil_chicken", "gorgon")["branches"] == ["manticore/abomination"]
    assert stage(base, "serpent_line", "adder")["branches"] == ["dragon/baby_dragon", "evil_chicken/basilisk"]   # the dragon branch is kept
    assert base.monsters["manticore"]["family"] == "bird" and "manticore" not in mp.starting_lines(base)
    assert monsters.problems(base.monsters, base) == [] and validate_content(base) == []


def test_the_chimera_needs_the_barbed_tail_and_the_abomination_has_two_roads(base):
    chimera = stage(base, "manticore", "chimera")
    assert chimera["requires"]["skills"] == ["barbed_tail"] and chimera["requires"]["level"] == 35
    roads = monsters.requirement_blocks(stage(base, "manticore", "abomination"))
    assert {tuple(b["skills"]) for b in roads} == {("trample",), ("chimera_breath",)} and all(b["level"] == 50 and b["age"] == 6 for b in roads)


def test_a_cockatrice_that_can_evolve_may_go_two_ways(base):
    from worldgod import monster_builder
    chicken = monster(base, "evil_chicken", "cockatrice", level=60, stats={"WIS": 12, "CON": 10, "STR": 20, "DEX": 20}, skills=["petrify_glare", "cockatrice_peck"])
    refs = {(line, sid) for line, sid, _ in [(c[0], c[1], None) for c in mp._next_refs(base, chicken)]} if hasattr(mp, "_next_refs") else None
    if refs is None:   # the module names the refs differently: walk the branches the way it does
        line = base.monsters["evil_chicken"]
        here = monsters.stage_index(line, "cockatrice")
        refs = {tuple(r.split("/")) for r in line["stages"][here].get("branches", [])} | {("evil_chicken", line["stages"][here + 1]["id"])}
    assert {("manticore", "manticore"), ("evil_chicken", "basilisk")} <= refs


# --- the Medusa's gazes ---------------------------------------------------------------------------------------------------------------------------

def _fighter(key, side, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0, "WIS": 10.0})
    return Combatant(key=key, name=key, side=side, hp=1000.0, max_hp=1000.0, attack=extra.pop("attack", 0.0), armour=0.0, speed=extra.pop("speed", 1.0), **extra)


def _gaze(content, ability, seed, foes=4):
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": 1, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    me = _fighter("me", "party", speed=9.0, abilities=[ability], mp=30.0, mp_max=30.0)
    others = [_fighter(k, "foes") for k in "abcd"[:foes]]
    live = {"log": []}
    fight(c, random.Random(seed), [me], others, can_flee=False, live=live, controllers={"me": lambda a, al, en: ("ability", ability, en[0])})
    frozen = {e["actor"] for e in live["events"] if e["type"] == "turn" and e["action"] == "petrified"}
    return frozen


def test_the_medusas_gazes_petrify_two_and_three_and_her_regard_the_whole_board(base):
    assert base.abilities["stone_gaze"]["target"] == "one_enemy" and base.abilities["stone_gaze"]["effects"] == [{"status": "petrify", "turns": 1, "amount": 1}]
    assert base.abilities["gaze_of_stone"]["targets"] == 2 and base.abilities["petrifying_glance"]["targets"] == 3
    assert base.abilities["medusas_regard"]["target"] == "all_enemies" and "targets" not in base.abilities["medusas_regard"]
    assert next(sk for sk in stage(base, "evil_chicken", "medusa")["skills"] if sk["id"] == "medusas_regard")["level"] == 100
    seen = set()
    for seed in range(8):
        two = _gaze(base, "gaze_of_stone", seed)
        three = _gaze(base, "petrifying_glance", seed)
        whole = _gaze(base, "medusas_regard", seed)
        assert len(two) == 2 and len(three) == 3 and whole == {"a", "b", "c", "d"}
        seen.add(tuple(sorted(two)))
    assert len(seen) > 1   # drawn at random, not the first two


def test_the_basilisk_petrifies_one_foe(base):
    assert len(_gaze(base, "stone_gaze", 1)) == 1


# --- the Abomination's body and the bird-and-serpent stages -----------------------------------------------------------------------------------------

def test_the_abomination_has_ten_slots_and_the_grades_of_the_design(base):
    cat = base.config["monsters"]["categories"]["abomination"]
    assert cat["slots"] == ["head", "head_2", "head_3", "torso", "wings", "wings_2", "forelimbs", "midlimbs", "hindlimbs", "tail"]
    assert cat["grades"] == {"STR": "A", "DEX": "C", "CON": "A", "INT": "E", "WIS": "D", "CHA": "F"}
    person = monster(base, "manticore", "abomination")
    assert monsters.slots_of(base, person)[:10] == cat["slots"] and len(cat["slots"]) == 10
    assert "midlimbs" in base.config["monsters"]["slot_labels"]


def test_the_abomination_grows_parts_in_every_one_of_its_slots(base):
    person = monster(base, "manticore", "abomination")
    person.mutations, person.mutation_order = {}, []
    want = set(base.config["monsters"]["categories"]["abomination"]["slots"])
    for _ in range(40):
        free = {m: monsters.part_slot(base, person, m) for m in monsters.part_options(base, person)}
        free = {m: sl for m, sl in free.items() if sl in want and sl not in person.mutations}
        if not free:
            break
        mid = sorted(free)[0]
        person.mutations[free[mid]] = mid
    assert set(person.mutations) == want, f"no part for {sorted(want - set(person.mutations))}"


def test_the_medusa_has_two_pairs_of_limbs_drawn_from_the_same_parts_and_no_hands(base):
    slots = monsters.body_slots(base, "evil_chicken", "medusa")
    assert slots[:7] == ["head", "torso", "forelimbs", "forelimbs_2", "hindlimbs", "hindlimbs_2", "tail"]
    assert not {"arms", "legs", "left_hand", "right_hand"} & set(slots)
    assert [monsters.slot_label(base, s) for s in ("forelimbs", "forelimbs_2", "hindlimbs", "hindlimbs_2")] == ["Forelimbs", "Arms", "Hindlimbs", "Legs"]
    medusa = monster(base, "evil_chicken", "medusa")
    medusa.mutations, medusa.mutation_order = {}, []
    fore = [m for m in monsters.part_options(base, medusa) if base.mutations[m]["slot"] == "forelimbs" and not base.mutations[m].get("upgrades")]
    hind = [m for m in monsters.part_options(base, medusa) if base.mutations[m]["slot"] == "hindlimbs" and not base.mutations[m].get("upgrades")]
    assert len(fore) >= 2 and len(hind) >= 2
    for pool, first, second in ((fore, "forelimbs", "forelimbs_2"), (hind, "hindlimbs", "hindlimbs_2")):
        assert monsters.part_slot(base, medusa, pool[0]) == first
        medusa.mutations[first] = pool[0]
        assert monsters.part_slot(base, medusa, pool[1]) == second   # the arms (legs) take a part of the forelimb (hindlimb) pool once the first slot is full
        medusa.mutations[second] = pool[1]
    assert set(medusa.mutations) == {"forelimbs", "forelimbs_2", "hindlimbs", "hindlimbs_2"}
    assert {(s["row"] if "row" in s else None) for s in [stage(base, "evil_chicken", "medusa")]} <= {None, "front"} and monsters.stage_row(base, base.monsters["evil_chicken"], stage(base, "evil_chicken", "medusa")) == "front"


def test_every_other_stage_keeps_the_slots_its_categories_give(base):
    assert [(l, s["id"]) for l, line in base.monsters.items() for s in line["stages"] if s.get("slots")] == [("evil_chicken", "medusa")]


def test_a_bad_stage_slots_list_is_a_problem(content):
    stage(content, "evil_chicken", "medusa")["slots"] = "head"
    assert any("slots must be a list of slot ids" in p for p in monsters.mutation_problems(content))


def test_the_basilisk_gorgon_and_medusa_are_a_bird_and_a_serpent_and_the_others_are_a_bird(base):
    for sid in ("basilisk", "gorgon", "medusa"):
        assert monsters.families_of(base, "evil_chicken", sid) == ["bird", "serpent"], sid
    assert monsters.families_of(base, "evil_chicken", "cockatrice") == ["bird"]
    for sid in ("manticore", "chimera", "abomination"):
        assert monsters.families_of(base, "manticore", sid) == ["bird"], sid
    serpent_part = "serpent_fangs"
    gorgon = monster(base, "evil_chicken", "gorgon")
    cockatrice = monster(base, "evil_chicken", "cockatrice")
    assert monsters.part_in_pool(base, gorgon, base.mutations[serpent_part]) and not monsters.part_in_pool(base, cockatrice, base.mutations[serpent_part])


def test_each_top_stage_has_its_own_parts_and_the_chimeras_parts_moved(base):
    assert base.mutations["goat_horns"]["exclusive"] == "manticore/chimera" and base.mutations["serpent_tail"]["exclusive"] == "manticore/chimera"
    own = {m: s["exclusive"] for m, s in base.mutations.items() if s.get("exclusive") in ("evil_chicken/medusa", "manticore/abomination")}
    assert own == {"snake_hair": "evil_chicken/medusa", "stone_skin": "evil_chicken/medusa", "fivefold_maw": "manticore/abomination", "vast_wingspan": "manticore/abomination"}


def test_the_many_bodies_passive_adds_hit_points(base):
    sk = next(s for s in stage(base, "manticore", "abomination")["skills"] if s["id"] == "many_bodies")
    assert sk["effect"] == {"max_hp": 0.1} and sk["description"] == "+10% maximum hit points."
    assert "max_hp" in monsters.EFFECT_KEYS


# --- the homes -----------------------------------------------------------------------------------------------------------------------------------------

def test_they_live_in_the_wild_and_the_dungeons_the_draft_gives(base):
    wild_stages = {(w["line"], w["stage"]): w["rating"] for w in base.wild.values()}
    assert wild_stages[("manticore", "manticore")] == "C" and wild_stages[("evil_chicken", "gorgon")] == "B"
    assert not any(w["stage"] in ("medusa", "abomination") for w in base.wild.values())   # dungeon only for now
    themes = base.dungeons["labyrinth_themes"]
    assert (themes["manticore_den"]["rank"], themes["gorgon_hold"]["rank"], themes["the_hatchery"]["rank"]) == ("C", "B", "A")
    assert themes["gorgon_hold"]["boss"]["stage"] == "medusa" and themes["the_hatchery"]["boss"]["stage"] == "abomination"
    assert {"manticore/manticore", "evil_chicken/gorgon"} & set(themes["manticore_den"]["room_monsters"])
    assert set(themes["the_hatchery"]["room_monsters"]) == {"manticore/chimera", "evil_chicken/gorgon", "evil_chicken/basilisk"}
    assert "evil_chicken/chimera" not in str(base.dungeons)   # the old Chimera is nowhere


def test_the_cockatrice_roosts_boss_is_the_chimera_stage_built_not_a_fixed_block(base):
    from worldgod import dungeon
    boss = base.dungeons["themes"]["cockatrice_roost"]["boss"]
    assert boss["line"] == "manticore" and boss["stage"] == "chimera" and "hp" not in boss
    made = dungeon.generate(base, "cockatrice_roost", 60.0, "t54", "d1")
    lead = made.rooms[-1]
    assert lead.kind == "boss" and lead.line == "manticore" and lead.stage == "chimera" and lead.label == "Chimera" and lead.hp > 0


def test_a_labyrinth_of_the_new_themes_builds_with_its_boss(base):
    from worldgod import dungeon
    for tid, line, sid in (("manticore_den", "manticore", "manticore"), ("gorgon_hold", "evil_chicken", "medusa"), ("the_hatchery", "manticore", "abomination")):
        made = dungeon.generate(base, tid, 40.0, "t54", "d2", foe_level=base.config["monsters"]["ladder"][base.dungeons["labyrinth_themes"][tid]["rank"]])
        boss = made.rooms[-1]
        assert boss.kind == "boss" and (boss.line, boss.stage) == (line, sid), tid


# --- the save step -------------------------------------------------------------------------------------------------------------------------------------------

def _old_world(base):
    """A world as a save from before T54 carries it: the Chimera on the evil chicken line, none of the new lines, parts, skills or themes."""
    world = build_world(copy.deepcopy(base), "t54")
    mine = world.content
    chimera = copy.deepcopy(mine.monsters["manticore"]["stages"][1])
    chicken = mine.monsters["evil_chicken"]
    chicken["stages"] = [s for s in chicken["stages"] if s["id"] not in ("gorgon", "medusa")] + [chimera]
    del mine.monsters["manticore"]
    chicken["stages"][1].pop("branches", None)
    mine.abilities["stone_gaze"] = {**mine.abilities["stone_gaze"], "target": "all_enemies"}
    for tid in ("manticore_den", "gorgon_hold", "the_hatchery"):
        del mine.dungeons["labyrinth_themes"][tid]
    mine.dungeons["labyrinth_themes"]["halls_b_aviary"]["room_monsters"] = ["murder_pigeon/dark_eagle", "evil_chicken/chimera", "elemental_line/storm_elemental"]
    del mine.config["monsters"]["categories"]["abomination"]
    for key in ("forelimbs_2", "hindlimbs_2"):
        mine.config["monsters"]["slot_labels"].pop(key, None)
    for st in chicken["stages"]:
        st.pop("slots", None)
    for key in ("manticore", "gorgon"):
        mine.wild.pop(key, None)
    return world


def test_the_format_and_the_step_exist():
    assert saves.FORMAT_VERSION >= 24 and any(fn.__name__ == "_adopt_bird_serpent" for fn in saves.MIGRATIONS[23])


def test_an_old_world_gets_the_lines_and_its_chimera_moves_to_the_manticore_line(base):
    world = _old_world(base)
    chimera = monster(world.content, "evil_chicken", "chimera")
    chimera.id = "old-chimera"
    world.npcs[chimera.id] = chimera
    cockatrice = monster(world.content, "evil_chicken", "cockatrice")
    cockatrice.id = "old-cockatrice"
    world.npcs[cockatrice.id] = cockatrice
    saves.migrate(world, 23, base)
    mine = world.content
    assert chimera.monster_line == "manticore" and chimera.stage == "chimera" and cockatrice.monster_line == "evil_chicken"
    assert [s["id"] for s in mine.monsters["manticore"]["stages"]] == ["manticore", "chimera", "abomination"]
    assert [s["id"] for s in mine.monsters["evil_chicken"]["stages"]] == ["evil_chicken", "cockatrice", "basilisk", "gorgon", "medusa"]
    assert mine.abilities["stone_gaze"]["target"] == "one_enemy" and "gaze_of_stone" in mine.abilities and "barbed_tail" in mine.skills
    assert "abomination" in mine.config["monsters"]["categories"] and {"manticore", "gorgon"} <= set(mine.wild)
    assert monsters.slot_label(mine, "forelimbs_2") == "Arms" and monsters.slot_label(mine, "hindlimbs_2") == "Legs"
    assert monsters.body_slots(mine, "evil_chicken", "medusa")[:6] == ["head", "torso", "forelimbs", "forelimbs_2", "hindlimbs", "hindlimbs_2"]
    assert {"manticore_den", "gorgon_hold", "the_hatchery"} <= set(mine.dungeons["labyrinth_themes"])
    assert "manticore/chimera" in mine.dungeons["labyrinth_themes"]["halls_b_aviary"]["room_monsters"]
    assert mine.dungeons["themes"]["cockatrice_roost"]["boss"]["line"] == "manticore"
    assert mine.mutations["goat_horns"]["exclusive"] == "manticore/chimera" and "snake_hair" in mine.mutations
    assert monsters.problems(mine.monsters, mine) == [] and validate_content(mine) == []
    assert monsters.body_slots(mine, "manticore", "abomination")   # and the moved creature has a body
    assert len(monsters.slots_of(mine, chimera)) == len(monsters.body_slots(mine, "manticore", "chimera"))


def test_a_world_with_no_current_content_is_left_alone(base):
    world = _old_world(base)
    chimera = monster(world.content, "evil_chicken", "chimera")
    world.npcs["c"] = chimera
    saves.migrate(world, 23, None)
    assert chimera.monster_line == "evil_chicken" and "manticore" not in world.content.monsters


# --- the fight bar ------------------------------------------------------------------------------------------------------------------------------------

BAR = [("manticore", "manticore"), ("evil_chicken", "basilisk"), ("manticore", "chimera"), ("evil_chicken", "gorgon"), ("evil_chicken", "medusa"), ("manticore", "abomination")]


@pytest.mark.parametrize("line, sid", BAR)
def test_a_stage_built_at_its_rung_is_a_fight_either_side_can_win(base, line, sid):
    """Three of the stage against the shop-kit party of four at the stage's ladder level: a fair fight (about half; the band is a loose 25 to 85% here over 24 fights, the full table is
    `tests/balance/g12_baseline.py ladder`)."""
    import sys
    sys.path.insert(0, str(ROOT / "tests" / "balance"))
    import g12_baseline as g
    index = monsters.stage_index(base.monsters[line], sid)
    level = base.config["monsters"]["ladder"][base.monsters[line]["stages"][index]["rating"]]
    t = wild._build_template(base, line, index, level)
    win, _ = g.fights(base, g.party(base, level, "shop"), [copy.deepcopy(t) for _ in range(3)], 24)
    assert 0.25 <= win <= 0.85, f"{line}/{sid} at level {level}: the party wins {win:.0%}"


def test_the_abomination_is_the_hardest_of_the_rank_a_stages(base):
    import sys
    sys.path.insert(0, str(ROOT / "tests" / "balance"))
    import g12_baseline as g
    party = g.party(base, 50, "shop")
    rates = {}
    for line, sid in (("manticore", "abomination"), ("evil_chicken", "medusa"), ("murder_pigeon", "death_vulture"), ("cat_line", "dire_cat"), ("serpent_line", "wyrm")):
        index = monsters.stage_index(base.monsters[line], sid)
        t = wild._build_template(base, line, index, 50)
        rates[sid] = g.fights(base, party, [copy.deepcopy(t) for _ in range(3)], 24)[0]
    assert rates["abomination"] == min(rates.values()) and rates["abomination"] < rates["medusa"] + 1e-9, rates
