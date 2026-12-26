"""Evolving, for a player's monster (docs/LABYRINTHS.md, step L4): the path, each part from the full list, going back, the summary, the day that passes, the wake-up report, a branch into
another line, the engine's own steps doing the work (the mutation chooser), bio-mass spent as the engine spends it, and a save from before still loading."""
import copy
import re
from pathlib import Path

import pytest

from worldgod import depths, journal, monster_player as mp, monsters, saves, schedule, session
from worldgod.content import build_world, load_content
from worldgod.model import Event

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "worldgod" / "player"
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"
OLD = -10 ** 6   # a stage entered long ago: its age requirement is met


def _start(line="blue_slime", level=5, biomass=9.0, seed="evolve-tests"):
    session.start(CONTENT_DIR, seed, "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Bloop", "monster": line}, starting_only=True)
    person = world.npcs[session._state["characters"][PLAYER]]
    person.level, person.biomass, person.stage_cycle = level, biomass, OLD
    return world, content, person


@pytest.fixture
def ready():
    """A blue slime at level 5: three paths are open."""
    yield _start()
    session._state["characters"].clear()


def sleep_through(person, until=60):
    for _ in range(until):
        session.skip(PLAYER, until={"beats": 40})
        if person.asleep_until < 0:
            return
    raise AssertionError("never woke")


def first_picks(world, content, person, to, n=3):
    picks = []
    for _ in range(n):
        plan = mp.evolution_plan(world, content, person, to, picks)
        if plan["done"]:
            break
        picks.append(plan["options"][0]["id"])
    return picks


# --- when the Evolve button is live -----------------------------------------------------------------------------------------------------------

def test_the_button_is_live_when_a_path_is_met_and_says_why_not_otherwise(ready):
    world, content, p = ready
    e = session.player_view(PLAYER)["depths"]["evolve"]
    assert e["ready"] and e["available"] and e["count"] == 3
    assert [c["to"] for c in e["choices"]] == ["red_slime/red_slime", "green_slime/green_slime", "yellow_slime/yellow_slime"]
    assert all(c["grants"] and "body" in c for c in e["choices"])
    goals = journal.goals(world, content, p)
    assert goals[0]["id"] == "evolve" and goals[0]["step"] == {"kind": "depths", "what": "evolve", "label": "Evolve"}
    p.level = 4
    e = session.player_view(PLAYER)["depths"]["evolve"]
    assert not e["ready"] and not e["available"] and e["text"].startswith("To evolve")


def test_a_path_that_is_not_ready_is_refused(ready):
    world, content, p = ready
    p.level = 4
    with pytest.raises(ValueError, match="not ready"):
        mp.evolution_plan(world, content, p, "red_slime/red_slime", [])
    with pytest.raises(ValueError, match="not a path"):
        mp.evolution_plan(world, content, p, "marrow_brood/drone", [])
    with pytest.raises(ValueError):
        session.queue_sleep(PLAYER, "depths", {"to": "red_slime/red_slime", "picks": []})


# --- the picks: the full list, the rules, going back ------------------------------------------------------------------------------------

def test_each_pick_shows_the_full_list_the_creature_may_grow_with_slot_tier_effect_and_marks(ready):
    world, content, p = ready
    plan = mp.evolution_plan(world, content, p, "red_slime/red_slime", [])
    assert plan["step"] == 1 and plan["of"] == 3 and not plan["done"] and plan["picks"] == []
    ids = [o["id"] for o in plan["options"]]
    assert set(ids) == set(monsters.part_options(content, _after_step(world, content, p, "red_slime/red_slime")))   # everything the engine would let it grow, and nothing else
    cap = monsters.tier_cap(content, _after_step(world, content, p, "red_slime/red_slime"))
    for o in plan["options"]:
        assert set(o) >= {"id", "label", "text", "tier", "slot", "slot_kind", "exclusive", "graft", "general", "upgrade", "replaces"}
        assert o["text"] and o["tier"] <= cap and o["slot"]
    assert any(o["general"] for o in plan["options"]) and any(not o["general"] for o in plan["options"])
    assert {o["slot_kind"] for o in plan["options"]} >= {"core", "membrane", "pseudopod", "aura", "limbs", "trait"}


def _after_step(world, content, person, to):
    sim = copy.deepcopy(person)
    mp._step_into(content, sim, mp._ready_choice(world, content, person, to), world.cycle)
    return sim


def test_at_most_one_general_part_and_a_filled_slot_is_not_offered_again(ready):
    world, content, p = ready
    to = "red_slime/red_slime"
    plan = mp.evolution_plan(world, content, p, to, [])
    general = next(o for o in plan["options"] if o["general"])
    after = mp.evolution_plan(world, content, p, to, [general["id"]])
    assert after["step"] == 2 and not any(o["general"] for o in after["options"])   # one general part an evolution
    assert general["id"] not in [o["id"] for o in after["options"]]
    core = next(o for o in plan["options"] if o["slot_kind"] == "core")
    after = mp.evolution_plan(world, content, p, to, [core["id"]])
    assert not any(o["slot_kind"] == "core" for o in after["options"] if not o["upgrade"])   # the core is filled


def test_a_pick_that_is_not_in_the_list_or_too_many_picks_are_refused(ready):
    world, content, p = ready
    to = "red_slime/red_slime"
    with pytest.raises(ValueError, match="pick 1"):
        mp.evolution_plan(world, content, p, to, ["not_a_part"])
    good = first_picks(world, content, p, to)
    assert len(good) == 3
    with pytest.raises(ValueError, match="extra part 1 is not a part you can grow"):   # a fourth pick is an extra part (B1): it must be from the list at that turn too
        mp.evolution_plan(world, content, p, to, good + [mp.evolution_plan(world, content, p, to, good[:2])["options"][0]["id"]])
    assert "choose every part" in mp.evolution_refusal(world, content, p, to, good[:2])
    assert mp.evolution_refusal(world, content, p, to, good) == ""


def test_going_back_changes_nothing_and_a_different_pick_gives_a_different_body(ready):
    world, content, p = ready
    to = "red_slime/red_slime"
    snap = (p.monster_line, p.stage, dict(p.stats), dict(p.mutations), list(p.mutation_order), p.biomass, list(p.skills), len(world.events), p.evolutions)
    opts = mp.evolution_plan(world, content, p, to, [])["options"]
    a, b = opts[0]["id"], next(o["id"] for o in opts if o["slot_kind"] != opts[0]["slot_kind"] and not o["general"])
    one = mp.evolution_plan(world, content, p, to, [a])
    two = mp.evolution_plan(world, content, p, to, [b])
    assert [x["id"] for x in one["picks"]] == [a] and [x["id"] for x in two["picks"]] == [b]
    assert (p.monster_line, p.stage, dict(p.stats), dict(p.mutations), list(p.mutation_order), p.biomass, list(p.skills), len(world.events), p.evolutions) == snap   # only a copy was tried


def test_a_later_pick_sees_the_slot_an_earlier_graft_opened(ready):
    world, content, p = _start("marrow_brood", level=12, biomass=3.0)
    p.stage, p.stats["STR"] = "drone", 9.0
    p.skills.append("drone_harden")
    head = next(m for m, s in content.mutations.items() if s.get("pool") == "category" and s.get("category") == "monstrosity" and s["slot"] == "head" and s.get("tier") == 1
                and not s.get("grants_slot") and not s.get("upgrades"))
    p.mutations["head"], p.mutation_order = head, [head]
    to = "marrow_brood/warrior"
    plan = mp.evolution_plan(world, content, p, to, [])
    twin = next(o for o in plan["options"] if o["id"] == "twin_heads")
    assert twin["graft"] and twin["slot"].startswith("Graft")
    assert not any(o["slot_kind"] == "head" and not o["graft"] for o in plan["options"] if not o["upgrade"])   # the head is taken
    after = mp.evolution_plan(world, content, p, to, ["twin_heads"])
    heads = [o for o in after["options"] if o["slot_kind"] == "head" and not o["upgrade"]]
    assert heads, "the grafted head has a slot of its own for a head part"
    assert "Second head" in after["changes"]["slots_opened"]
    session._state["characters"].clear()


def test_an_exclusive_part_of_the_new_stage_is_in_the_list_and_marked(ready):
    world, content, p = _start("marrow_brood", level=60, biomass=80.0)
    p.stage, p.stats["STR"], p.stats["CON"] = "queens_guard", 40.0, 40.0
    p.skills.append("swarm_sweep")
    plan = mp.evolution_plan(world, content, p, "marrow_brood/brood_sovereign", [])
    ex = {o["id"] for o in plan["options"] if o["exclusive"]}
    assert {"sovereigns_crown", "brood_heart"} <= ex
    assert all(o["tier"] <= 3 for o in plan["options"])
    session._state["characters"].clear()


# --- confirming: a day passes, the engine does the work, the wake-up report ---------------------------------------------------------------

def test_confirming_makes_a_day_pass_and_the_floors_refill(ready):
    world, content, p = ready
    to = "red_slime/red_slime"
    picks = first_picks(world, content, p, to)
    day = depths.today(world, content)
    p.depths["cleared"] = [1]
    start = world.cycle
    session.queue_sleep(PLAYER, "depths", {"to": to, "picks": picks})
    session.skip(PLAYER, until={"beats": 1})
    assert p.asleep_until - start == 1 + schedule.day_beats(content)   # a whole day from the beat the bed was made
    assert p.monster_line == "red_slime" and set(picks) <= set(p.mutations.values())   # made all at once, when the bed was made
    assert (p.depths["evolving_until"]) == p.asleep_until
    session.queue_sleep(PLAYER, "wake")   # the day is not over: the beat refuses it
    session.skip(PLAYER, until={"beats": 2})
    assert p.asleep_until >= 0
    from worldgod import sleeping
    assert "changing" in sleeping.wake_early(world, content, p, world.cycle) and p.asleep_until >= 0
    sleep_through(p)
    assert world.cycle - start >= 240 - 2
    depths.refill(world, content, p)
    assert depths.today(world, content) != day and p.depths["cleared"] == []   # the floors refilled as the day turned
    hp = session.player_view(PLAYER)["numbers"]["hp"]
    assert hp["now"] == pytest.approx(hp["max"])


def test_the_wake_up_report_has_the_change_in_the_goddess_voice_and_is_read_once(ready):
    world, content, p = ready
    to = "red_slime/red_slime"
    picks = first_picks(world, content, p, to)
    before_skills = set(p.skills)
    session.queue_sleep(PLAYER, "depths", {"to": to, "picks": picks})
    session.skip(PLAYER, until={"beats": 3})
    assert session.player_view(PLAYER)["depths"]["evolve"]["report"] is None   # not while asleep
    sleep_through(p)
    r = session.player_view(PLAYER)["depths"]["evolve"]["report"]
    assert r["from"]["stage_label"] == "Blue Slime" and r["to"]["stage_label"] == "Red Slime" and r["to"]["rating"] == "E" and r["line_changed"]
    assert [x["id"] for x in r["parts"]] == picks
    assert {k["id"] for k in r["skills_gained"]} == set(p.skills) - before_skills and r["skills_gained"] and r["skills_lost"] == []
    assert len(r["stats"]) == 6 and r["hp"]["after"] >= r["hp"]["before"] and r["mp"]["after"] >= r["mp"]["before"]
    assert r["text"] and not re.search(r"\bit\b", r["text"].lower()), "the goddess voice never says it"
    assert "evolve" in content.config["depths"]["text"] and not re.search(r"\bit\b", content.config["depths"]["text"]["evolve"].lower())
    session.evolve_told(PLAYER)
    assert session.player_view(PLAYER)["depths"]["evolve"]["report"] is None


def test_the_engines_own_steps_do_the_work_through_the_mutation_chooser(ready, monkeypatch):
    world, content, p = ready
    to = "red_slime/red_slime"
    picks = first_picks(world, content, p, to)
    seen = []
    real = monsters.grow_mutation

    def spy(w, c, person, cycle, specimen=False):
        seen.append(callable(w.settings.get("mutation_chooser")))
        return real(w, c, person, cycle, specimen)
    monkeypatch.setattr(monsters, "grow_mutation", spy)
    before = len(world.events)
    mp.evolve_now(world, content, p, to, picks, world.cycle)
    assert seen == [True] and "mutation_chooser" not in world.settings
    grown = [e.text for e in world.events[before:] if "grows" in e.text]
    assert len(grown) == 3
    assert [content.mutations[m]["label"] in t for m, t in zip(picks, grown)] == [True] * 3   # the engine grew exactly the picks, in order
    assert p.evolutions == 0 and p.stage == "red_slime"   # a branch: the engine's own branch step (no growth, no count)


def test_the_chooser_is_removed_even_if_the_engine_fails(ready, monkeypatch):
    world, content, p = ready
    to = "red_slime/red_slime"
    picks = first_picks(world, content, p, to)
    monkeypatch.setattr(monsters, "_grow_one_mutation", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        mp.evolve_now(world, content, p, to, picks, world.cycle)
    assert "mutation_chooser" not in world.settings


def test_the_evolve_is_an_intent_in_the_log_with_its_picks_so_a_replay_makes_the_same_body(ready):
    world, content, p = ready
    to = "yellow_slime/yellow_slime"
    picks = first_picks(world, content, p, to)
    session.queue_sleep(PLAYER, "depths", {"to": to, "picks": picks})
    intent = session._state["moves"][PLAYER]
    assert intent.kind == "sleep" and intent.payload == {"at": "depths", "evolve": {"to": to, "picks": picks}}


# --- the same line, and bio-mass ---------------------------------------------------------------------------------------------------------------

def test_the_next_stage_of_its_own_line_spends_bio_mass_as_the_engine_does(ready):
    world, content, p = _start("cat_line", level=12, biomass=8.0)
    to = "cat_line/stalking_cat"
    cost = next(s for s in content.monsters["cat_line"]["stages"] if s["id"] == "stalking_cat")["cost"]
    growth = next(s for s in content.monsters["cat_line"]["stages"] if s["id"] == "stalking_cat")["growth"]
    stats = dict(p.stats)
    picks = first_picks(world, content, p, to)
    session.queue_sleep(PLAYER, "depths", {"to": to, "picks": picks})
    session.skip(PLAYER, until={"beats": 2})
    assert p.stage == "stalking_cat" and p.monster_line == "cat_line"
    assert p.biomass == pytest.approx(8.0 - cost) and p.evolutions == 1
    for stat, amount in growth.items():
        assert p.stats[stat] == pytest.approx(stats[stat] + amount)
    r = p.depths["report"]
    assert r["biomass_spent"] == cost and not r["line_changed"] and any(x["delta"] for x in r["stats"])
    session._state["characters"].clear()


def test_without_the_bio_mass_a_path_is_not_ready(ready):
    world, content, p = _start("cat_line", level=12, biomass=7.0)
    with pytest.raises(ValueError, match="bio-mass"):
        mp.evolution_plan(world, content, p, "cat_line/stalking_cat", [])
    session._state["characters"].clear()


# --- a branch into another line: the body follows --------------------------------------------------------------------------------------------

def test_a_cross_line_branch_changes_the_line_the_window_and_the_tree_and_the_body(ready):
    world, content, p = _start("blue_slime")
    aura = next(m for m, s in content.mutations.items() if s.get("slot") == "aura" and s.get("tier") == 1 and s.get("pool") == "category")
    p.mutations["aura"], p.mutation_order = aura, [aura]
    to = "green_slime/green_slime"   # a body with no aura and no limbs
    choice = next(c for c in session.player_view(PLAYER)["depths"]["evolve"]["choices"] if c["to"] == to)
    assert "Aura" in choice["body"]["closed"] and choice["body"]["stray"] and choice["body"]["stray"][0]["slot"] == "Aura"   # the path screen says so before the pick
    picks = first_picks(world, content, p, to)
    session.queue_sleep(PLAYER, "depths", {"to": to, "picks": picks})
    session.skip(PLAYER, until={"beats": 2})
    sleep_through(p)
    assert p.monster_line == "green_slime" and p.stage == "green_slime"
    sp = mp.species_view(world, content, p)
    assert sp["line"] == "green_slime" and sp["stage_label"] == "Green Slime" and sp["rating"] == "E"
    assert sp["tree"]["root"]["id"].startswith("green_slime/") and sp["tree"]["target"].startswith("green_slime/")
    mv = mp.mutations_view(world, content, p)
    assert [s["slot"] for s in mv["slots"]] == monsters.slots_of(content, p) and "aura" not in [s["slot"] for s in mv["slots"]]
    assert [x["part"] for x in mv["strays"]] == [content.mutations[aura]["label"]] and mv["grown"] == len(p.mutations)
    r = p.depths["report"]
    assert r["line_changed"] and "Aura" in r["slots_closed"] and r["parts_stray"][0]["part"] == content.mutations[aura]["label"]
    assert session.player_view(PLAYER)["character"]["species"]["line"] == "green_slime"
    session._state["characters"].clear()


def test_an_old_part_in_a_retired_slot_moves_to_the_slot_the_body_names_for_it(ready):
    world, content, p = _start("blue_slime")
    membrane = next(m for m, s in content.mutations.items() if s.get("slot") == "membrane" and s.get("tier") == 1 and s.get("pool") == "category")
    p.mutations["left_hand"], p.mutation_order = membrane, [membrane]   # as a save from before the body was data kept it
    plan = mp.evolution_plan(world, content, p, "red_slime/red_slime", [])
    assert plan["changes"]["parts_moved"] == [{"part": content.mutations[membrane]["label"], "from": "Left claw", "to": "Membrane"}]
    session._state["characters"].clear()


# --- refusals -------------------------------------------------------------------------------------------------------------------------------------

def test_a_monster_that_is_asleep_busy_or_not_below_cannot_evolve(ready):
    world, content, p = ready
    to = "red_slime/red_slime"
    picks = first_picks(world, content, p, to)
    p.depths["emerged"] = True
    assert "Depths" in mp.evolution_refusal(world, content, p, to, picks)
    p.depths["emerged"] = False
    p.asleep_until = world.cycle + 50
    assert "asleep" in mp.evolution_refusal(world, content, p, to, picks)
    p.asleep_until = -1
    with pytest.raises(ValueError, match="Depths"):
        session.queue_sleep(PLAYER, "inn", {"to": to, "picks": picks})
    with pytest.raises(ValueError):
        session.evolve_plan(PLAYER, "nowhere/nothing", [])


# --- old saves ------------------------------------------------------------------------------------------------------------------------------------

def test_the_save_format_is_12_and_a_format_10_world_gets_the_depths_it_lacks(tmp_path, monkeypatch):
    assert saves.FORMAT_VERSION == 12 and 10 in saves.MIGRATIONS and 11 in saves.MIGRATIONS
    current = load_content(CONTENT_DIR)
    world = build_world(load_content(CONTENT_DIR), "format-ten")
    npc = next(iter(world.npcs.values()))
    for n in list(world.npcs.values()):
        n.__dict__.pop("depths", None)
    world.content.config.pop("depths")
    world.content.dungeons.pop("labyrinth_themes")
    world.content.config["monsters"].pop("player")
    saves.migrate(world, 10, current)
    assert npc.depths == {} and world.content.config["depths"]["floors"]["E"]["warden_level"] == 11
    assert world.content.dungeons["labyrinth_themes"] and world.content.config["monsters"]["player"]["rank_levels"]["E"] == 5
    # a world that has the depths already keeps its own numbers and gains only what it lacks
    world.content.config["depths"]["floors"]["F"]["pace"] = 0.9
    world.content.config["depths"]["text"].pop("evolved")
    saves.migrate(world, 10, current)
    assert world.content.config["depths"]["floors"]["F"]["pace"] == 0.9 and world.content.config["depths"]["text"]["evolved"]


def test_a_save_written_as_format_10_loads_and_an_evolving_monster_survives_a_save(ready, tmp_path, monkeypatch):
    world, content, p = ready
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    monkeypatch.setattr(saves, "FORMAT_VERSION", 10)
    saves.save(world, "ten")
    monkeypatch.setattr(saves, "FORMAT_VERSION", 11)
    loaded = saves.load("ten", load_content(CONTENT_DIR))
    assert loaded.migrated_from == 10 and loaded.world.npcs[p.id].depths["floor"] == 0
    # an evolve under way, saved and loaded: the report and the day it holds
    to = "red_slime/red_slime"
    session.queue_sleep(PLAYER, "depths", {"to": to, "picks": first_picks(world, content, p, to)})
    session.skip(PLAYER, until={"beats": 3})
    saves.save(world, "evolving")
    again = saves.load("evolving", load_content(CONTENT_DIR)).world
    q = again.npcs[p.id]
    assert q.monster_line == "red_slime" and q.asleep_until == p.asleep_until and q.depths["report"]["to"]["stage_label"] == "Red Slime" and q.depths["evolving_until"] == p.depths["evolving_until"]


def test_a_monster_saved_before_the_report_existed_still_draws_its_screens(ready):
    world, content, p = ready
    p.depths.pop("report", None)
    p.depths.pop("report_told", None)
    p.depths.pop("evolving_until", None)
    v = session.player_view(PLAYER)["depths"]
    assert v["evolve"]["report"] is None and not v["evolve"]["evolving"]


# --- the words and the page -----------------------------------------------------------------------------------------------------------------------

def test_a_part_reads_the_same_to_the_one_who_grows_it_and_the_one_who_fights_it():
    content = load_content(CONTENT_DIR)
    for mid, spec in content.mutations.items():
        assert monsters.mutation_words(spec, own=True) == monsters.mutation_words(spec), mid
    assert "poison the target" in monsters.mutation_words(content.mutations["corrosive_secretion"])
    assert "slow the attacker" in monsters.mutation_words(content.mutations["grave_chill"])


def test_the_page_has_the_pick_screens_and_the_routes():
    html = (PAGE / "index.html").read_text(encoding="utf-8")
    assert 'id="depthsFlow"' in html
    js = (PAGE / "screen_depths.js").read_text(encoding="utf-8")
    for token in ("data-dp-path", "data-dp-pick", "data-dp-undo", "data-dp-confirm", "data-dp-woke", "/api/player/evolve/plan", "/api/player/evolve/told", "WG.startEvolve"):
        assert token in js, token
    assert "Evolving opens in the next build" not in js
    studio = (ROOT / "src" / "worldgod" / "studio.py").read_text(encoding="utf-8")
    assert "/api/player/evolve/plan" in studio and "/api/player/evolve/told" in studio and 'body.get("evolve")' in studio
    assert "toLowerCase" not in "".join(l for l in (PAGE / "screen_depths.js").read_text(encoding="utf-8").splitlines() if "leads_to" in l)   # "the E floor", not "the e floor"


def test_the_element_is_ice_in_every_part_and_word_of_the_content():
    """T7 added the aura "Frost mist" after the rename of frost to ice (EQUIPMENT_G11 3.10): no content file names the element frost again."""
    word = re.compile(r"(?<![A-Za-z])frost(?![a-z])", re.IGNORECASE)
    found = [f"{f.name}:{n}" for f in sorted(CONTENT_DIR.glob("*.yaml")) for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if word.search(line)]
    assert not found, found


def test_a_world_saved_with_frost_mist_loads_as_ice_mist():
    """The format 11 step rewrites the part where an old world carries it (in its content and on its people)."""
    session.start(CONTENT_DIR, "frost-mist", "none")
    world, content = session.current()
    mine = world.content
    spec = mine.mutations.pop("ice_mist")
    mine.mutations["frost_mist"] = dict(spec, label="Frost mist")
    holder = next(iter(world.npcs.values()))
    holder.mutations = list(getattr(holder, "mutations", []) or []) + ["frost_mist"]
    saves._adopt_depths(world, content)
    assert "frost_mist" not in mine.mutations and mine.mutations["ice_mist"]["label"] == "Ice mist"
    assert "ice_mist" in holder.mutations and "frost_mist" not in holder.mutations


# --- the review's Stats row counts the parts, not only the stage ---------------------------------------------------------------------------------

def test_the_review_stats_include_what_the_picked_parts_add(ready):
    """A +2 CON part picked on the path shows in the stat row: the stage's own change and the parts' change are separate, and "total" is both."""
    world, content, p = ready
    to = "red_slime/red_slime"
    plan = mp.evolution_plan(world, content, p, to, ["dense_nucleus"])
    row = {r["stat"]: r for r in plan["changes"]["stats"]}["CON"]
    assert content.mutations["dense_nucleus"]["effect"] == {"stat_CON": 2}
    assert row["from_parts"] == 2.0 and row["total"] == pytest.approx(row["delta"] + 2.0) and row["parts_before"] == 0.0 and row["parts_after"] == 2.0
    assert all(r["from_parts"] == 0.0 for r in plan["changes"]["stats"] if r["stat"] != "CON")   # no other stat moves because of this part
    bare = {r["stat"]: r for r in mp.evolution_plan(world, content, p, to, [])["changes"]["stats"]}["CON"]
    assert bare["from_parts"] == 0.0 and bare["total"] == bare["delta"]   # before the pick is made, the row has only the stage


def test_a_part_the_monster_loses_counts_against_the_stat(ready):
    world, content, p = ready
    p.mutations["core"], p.mutation_order = "dense_nucleus", ["dense_nucleus"]
    after = copy.deepcopy(p)
    after.mutations.clear()
    row = {r["stat"]: r for r in mp._changes(world, content, p, after, [])["stats"]}["CON"]
    assert row["from_parts"] == -2.0 and row["total"] == -2.0 and row["delta"] == 0.0
    assert row["parts_before"] == 2.0 and row["parts_after"] == 0.0   # the stat read before the change includes the part, so "12 -> 10" is what the page shows


def test_the_review_page_shows_the_parts_in_the_stat_row():
    js = (PAGE / "screen_depths.js").read_text(encoding="utf-8")
    body = js[js.index("function statChange"):js.index("function changesHtml")]
    assert "from_parts" in body and " from parts" in body and "stage" in body and "parts_before" in body and "parts_after" in body
    changes = js[js.index("function changesHtml"):js.index("function flowHead")]
    assert "x.total" in changes and "statChange" in changes   # the row lists a stat when parts alone move it
    assert "x.delta !== 0" not in changes
