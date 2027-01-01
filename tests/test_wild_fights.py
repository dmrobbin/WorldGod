"""Wild-monster fights (docs/WILD_FIGHTS.md): the line's record, the representative a hunt fights, and the hunt itself from the menu to the pack."""
import copy
import random
import threading
from pathlib import Path

import pytest

from worldgod import agents, costs, creation, locations, saves, session, wild
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.model import NPC
from worldgod.schedule import day_beats

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "wildfights")


def _hero(world, content, level=3, cls="fighter", pid="p1-character-x", player="p1", gear=None):
    spec = {"name": "Tess", "classes": [cls], "level": level}
    if gear:
        spec["gear"] = gear
    person, _ = creation.make_into(world, content, spec, pid, "capital", player_id=player)
    return person


def _roamer(world, kind, region, born=0, n=0):
    c = NPC(id=f"wild-{born}-{region}-{n}", name=kind, faction=None, region=region, archetype="wild", protected=False, tags=["wild"], wild_kind=kind)
    world.npcs[c.id] = c
    return c


# --- W1: the record of how far each line has grown -----------------------------------------------------------------------------------

def test_a_world_with_no_player_keeps_an_empty_record_through_the_hunters_kills(content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["spawn_chance"] = 1.0
    cfg.config["wild"]["kill_chance"] = 1.0
    w = build_world(cfg, "empty-record")
    for n in range(240, 240 * 30, 240):  # thirty days of the slow tick's wild work, as cycle.py runs it
        w.cycle = n
        wild.spawn_wild(w, cfg, n)
        wild.resolve_wild(w, cfg, n)
    assert any(e.kind == "wild" and "brings down" in e.text for e in w.events)  # the hunters did kill
    assert w.wild_record == {}  # and the record was not touched: nothing had grown for them to take from


def test_strength_rises_when_a_representative_beats_a_player_falls_when_a_player_wins_and_wears_off(world, content):
    rec = content.config["wild"]["record"]
    day = day_beats(content)
    wild.note(world, content, "capital", "adder", rec["growth_kill"], won=True)
    wild.note(world, content, "capital", "adder", rec["growth_kill"], won=True)
    assert wild.stored_strength(world, content, "capital", "adder") == pytest.approx(0.5)
    wild.note(world, content, "capital", "adder", -rec["loss"], lost=True)
    assert wild.stored_strength(world, content, "capital", "adder") == pytest.approx(0.4)
    assert world.wild_record["capital"]["adder"]["won"] == 2 and world.wild_record["capital"]["adder"]["lost"] == 1
    world.cycle += int(day * 5)  # five days later it has worn off by five days of decay
    assert wild.stored_strength(world, content, "capital", "adder") == pytest.approx(0.4 - 5 * rec["decay_per_day"])
    for _ in range(40):
        wild.note(world, content, "capital", "adder", rec["growth_kill"], won=True)
    assert wild.stored_strength(world, content, "capital", "adder") <= rec["cap"]


def test_a_fall_with_nothing_to_fall_from_writes_nothing(world, content):
    wild.note(world, content, "capital", "adder", -0.05)
    assert world.wild_record == {}


def test_a_creature_that_lives_long_adds_a_little_strength_up_to_its_cap(world, content):
    rec = content.config["wild"]["record"]
    day = day_beats(content)
    _roamer(world, "adder", "capital", born=0)
    world.cycle = int(day * 10)
    assert wild.strength(world, content, "capital", "adder") == pytest.approx(10 * rec["age_per_day"])
    world.cycle = int(day * 500)
    assert wild.strength(world, content, "capital", "adder") == pytest.approx(rec["age_cap"])
    assert wild.strength(world, content, "capital", "great_serpent") == 0.0  # another line is untouched


def test_the_record_survives_a_save_and_an_old_save_gains_an_empty_one(world, content):
    wild.note(world, content, "capital", "adder", 0.3, won=True)
    assert saves.FORMAT_VERSION >= 11   # (was == 11: format 12 added the Proving Halls state, 2026-12-25; this record came in 11 and later formats keep it)
    old = build_world(content, "old-save")
    del old.wild_record  # a format 3 world had no such field
    saves.migrate(old, 3, content)
    assert old.wild_record == {}


# --- W2: the representative -------------------------------------------------------------------------------------------------------

def test_every_kind_has_drops_that_can_be_sold(content):
    prices = content.config["market"]["base_prices"]
    assert all(spec.get("drops") and all(item in prices for item in spec["drops"]) for spec in content.wild.values())


def test_a_newcomer_meets_only_what_they_are_ready_for_at_their_own_level_and_a_surprise_is_the_only_thing_above(world, content):
    hero = _hero(world, content, level=3)
    kinds = set()
    for beat in range(300):
        rep = wild.representative(world, content, hero, "far", random.Random(f"t:{beat}"))
        kinds.add(rep["kind"])
        assert rep["level"] == hero.level and not rep["surprise"] and rep["pace"] == content.config["wild"]["hunt"]["pace"]
        assert wild.min_level(content, rep["kind"]) <= hero.level  # a far road, met at level 3, gives what they are ready for: a stage whose level is not above theirs
    assert kinds <= {k for k in content.wild if content.wild[k]["band"] in ("near", "mid") and wild.min_level(content, k) <= 3}


def test_the_spawn_table_is_the_stages_it_names_with_no_stats_of_its_own(content):
    assert wild.wild_problems(content) == [] and "great_worm" not in content.wild  # the worm line stops at D: nothing to name for the far band's A
    for kind, spec in content.wild.items():
        stage = wild.stage_spec(content, kind)[2]
        assert (spec["label"], spec["rating"]) == (stage["label"], stage["rating"])
    assert {s["line"] for s in content.wild.values()} >= {"serpent_line", "cat_line", "elemental_line", "stalker_brood", "skeleton", "undead_spirit", "evil_chicken"}
    assert {k for k in content.wild if k.endswith("_slime")} == {"blue_slime", "red_slime", "green_slime", "yellow_slime"}  # one entry for each line a slime can be
    bad = copy.deepcopy(content)
    bad.wild["adder"]["stage"] = "no_such_stage"
    bad.wild["wisp"]["stats"] = {"STR": 5}
    assert len(wild.wild_problems(bad)) == 2


def test_a_format_5_world_takes_the_new_ids_the_great_worm_goes_and_a_kept_hunt_means_the_same(content):
    old = build_world(content, "old-wild")
    for n, kind in enumerate(("feral_slime", "great_worm", "wandering_spirit", "adder")):
        old.npcs[f"w{n}"] = NPC(id=f"w{n}", name=kind, faction=None, region="capital", archetype="wild", protected=False, tags=["wild"], wild_kind=kind)
    old.wild_record = {"capital": {"feral_slime": {"strength": 0.6, "day": 0, "won": 2, "lost": 0}, "great_worm": {"strength": 1.0, "day": 0, "won": 1, "lost": 0},
                                   "red_slime": {"strength": 0.2, "day": 0, "won": 0, "lost": 0}}}
    person = _hero(old, content)
    person.shift = {"kind": "hunt", "rep": {"kind": "wandering_spirit", "name": "Elder wandering spirit", "label": "Wandering spirit", "rating": "F", "level": 6, "scale": 1.0,
                                           "surprise": True, "band": "near", "warning": "", "adds": [{"kind": "wandering_spirit", "name": "Wandering spirit", "label": "Wandering spirit",
                                                                                                         "rating": "F", "level": 6, "scale": 1.0, "surprise": False}]}}
    saves.migrate(old, 5, content)
    assert sorted(n.wild_kind for n in old.npcs.values() if "wild" in n.tags) == ["adder", "red_slime", "spirit"]
    assert old.npcs["w0"].name == "Red slime" and "w1" not in old.npcs
    assert set(old.wild_record["capital"]) == {"red_slime"} and old.wild_record["capital"]["red_slime"]["strength"] == 0.6 and old.wild_record["capital"]["red_slime"]["won"] == 2
    rep = person.shift["rep"]
    assert (rep["kind"], rep["line"], rep["stage"], rep["name"], rep["pace"]) == ("spirit", "undead_spirit", "spirit", "Elder wandering spirit", 1.0) and "scale" not in rep
    assert rep["adds"][0]["kind"] == "spirit" and rep["adds"][0]["name"] == "Spirit"
    (foe,) = wild.foes_of_rep(content, {**rep, "adds": []}, "k")  # and it can still be fought
    assert foe.level == 6 and foe.max_hp > 0


def test_the_bands_on_offer_follow_the_level_of_the_stages(content):
    assert wild.bands_for(content, 1) == ["near"]
    assert wild.bands_for(content, 8) == ["near"] and wild.bands_for(content, 9) == ["near", "mid"]   # the ladder: a D stage from level 12 (G12 T5), the Adder from 9 (S1)
    assert [k for k, s in content.wild.items() if s["band"] == "mid" and wild.min_level(content, k) < 12] == ["adder"]
    far = min(wild.min_level(content, k) for k, s in content.wild.items() if s["band"] == "far")
    assert far == 35 and wild.bands_for(content, far - 1) == ["near", "mid"] and wild.bands_for(content, far) == ["near", "mid", "far"]


def test_every_entry_names_a_real_stage_and_a_creature_is_that_stage_built_as_a_line_monster_is(content):
    for kind, spec in content.wild.items():
        line_id, index, stage = wild.stage_spec(content, kind)
        assert line_id == spec["line"] and stage["id"] == spec["stage"] and "stats" not in spec and "abilities" not in spec
        assert wild.stage_level(content, kind) == max(1, stage.get("requires", {}).get("level", 1))
    adder = wild.combatant_of_wild(content, "adder", "a", "Adder", level=3)
    assert adder.level == 3 and adder.rank == "D" and adder.max_hp > 30 and adder.abilities == ["venom_nip", "adder_venom", "venom_fang"]  # the line's skills, once each (G12 T6: the hatchling's and the adder's signature actives, then the old fang)
    wisp = wild.combatant_of_wild(content, "wisp", "w", "Wisp", level=3)
    assert wisp.abilities == ["wisp_burst", "fire_bolt", "ice_bolt", "lightning_bolt"]  # (G12 T6: and its signature) a stage's spells replace the last stage's, they do not pile up
    assert wild.combatant_of_wild(content, "skeleton_lord", "b", "Skeleton lord", level=11).armour > 0  # armour from growth: the evolutions it went through


def test_a_creature_is_the_same_in_every_build_and_a_copy_never_reaches_the_next_fight(content):
    fresh = copy.deepcopy(content)  # another content: another scratch world, another cache
    a = wild.combatant_of_wild(content, "stalking_cat", "a", "Cat", level=5)
    b = wild.combatant_of_wild(fresh, "stalking_cat", "b", "Cat", level=5)
    assert (a.max_hp, a.attack, a.armour, a.speed, a.ward, a.stats, a.abilities) == (b.max_hp, b.attack, b.armour, b.speed, b.ward, b.stats, b.abilities)
    a.hp = 1.0
    a.stats["STR"] = 99
    a.abilities.append("x")
    again = wild.combatant_of_wild(content, "stalking_cat", "c", "Cat", level=5)
    assert again.hp == again.max_hp == b.max_hp and again.stats == b.stats and again.abilities == b.abilities


def test_pace_scales_a_creatures_hit_points_blow_and_abilities_and_defaults_to_full(content):
    full = wild.combatant_of_wild(content, "adder", "a", "Adder", level=4)
    half = wild.combatant_of_wild(content, "adder", "b", "Adder", level=4, pace=0.5)
    assert content.config["wild"]["hunt"]["pace"] == 1.0
    assert half.max_hp == pytest.approx(full.max_hp / 2) and half.attack == pytest.approx(full.attack / 2) and half.might == pytest.approx(full.might / 2)


def test_the_same_seed_gives_the_same_representative_and_another_stream_can_give_another(world, content):
    hero = _hero(world, content, level=12)   # level 10 meets only the Adder on the mid band since S1 (it asks 9; every other D stage asks 12)
    a = wild.representative(world, content, hero, "mid", random.Random("same"))
    assert a == wild.representative(world, content, hero, "mid", random.Random("same"))
    assert len({wild.representative(world, content, hero, "mid", random.Random(f"s{i}"))["kind"] for i in range(80)}) > 1


def test_a_line_that_has_grown_springs_a_surprise_a_line_that_has_not_never_does(world, content):
    hero = _hero(world, content, level=12)
    wild.note(world, content, "capital", "adder", 0.9, won=True)
    wild.note(world, content, "capital", "stalking_cat", 0.9, won=True)
    wild.note(world, content, "capital", "wisp", 0.9, won=True)
    reps = [wild.representative(world, content, hero, "mid", random.Random(f"g{i}")) for i in range(400)]
    surprises = [r for r in reps if r["surprise"]]
    over = content.config["wild"]["hunt"]["elder_over"]
    assert surprises and all(r["name"].startswith("Elder ") and r["level"] == hero.level + over for r in surprises) and all(r["warning"] for r in surprises)
    assert all(r["level"] == hero.level for r in reps if not r["surprise"])
    calm = build_world(content, "calm")
    h2 = _hero(calm, content, level=12)
    assert not any(wild.representative(calm, content, h2, "mid", random.Random(f"g{i}"))["surprise"] for i in range(400))


def test_a_line_that_has_grown_a_whole_stage_sends_the_next_stage_of_its_line_at_the_hunters_level(world, content):
    hero = _hero(world, content, level=12)
    assert wild.next_stage(content, "stalking_cat") == "sabre_cat" and wild.next_stage(content, "wisp") == "storm_elemental"
    assert wild.next_stage(content, "storm_elemental") == "primal_elemental" and wild.next_stage(content, "sabre_cat") == "dire_cat"
    wild.note(world, content, "capital", "stalking_cat", 1.9, won=True)
    stepped = [wild.representative(world, content, hero, "mid", random.Random(f"u{i}")) for i in range(400)]
    ups = [r for r in stepped if r["kind"] == "stalking_cat" and r["surprise"] and r["stage"] == "sabre_cat"]
    assert ups and all(r["rating"] == "C" and r["level"] == hero.level and r["name"] == "Sabre cat" for r in ups)


A_STAGES = ("wyrm", "dire_cat", "primal_elemental")


def test_the_rank_a_stages_are_far_entries_that_wait_for_the_stages_level(world, content):
    for kind in A_STAGES:
        spec = content.wild[kind]
        assert spec["rating"] == "A" and spec["band"] == "far" and wild.min_level(content, kind) == 50 and wild.next_stage(content, kind) == {"primal_elemental": "elemental_sovereign"}.get(kind)   # a mythic stage follows the primal elemental (T5)
    assert wild.wild_problems(content) == []
    low = _hero(world, content, level=49)
    seen = {wild.representative(world, content, low, "far", random.Random(f"a15:{i}"))["kind"] for i in range(300)}
    assert seen and not seen & set(A_STAGES)  # at 49 the far band is the B stages only
    high = _hero(world, content, level=50, pid="p1-character-y", player="p2")
    seen = {wild.representative(world, content, high, "far", random.Random(f"a50:{i}"))["kind"] for i in range(300)}
    assert set(A_STAGES) <= seen
    for kind in A_STAGES:
        rep = {"kind": kind, "name": "x", "label": "x", "level": 50, "pace": 1.0, "surprise": False, **{k: wild._member(content, kind, content.wild[kind]["stage"], 50, "")[k] for k in ("line", "stage", "rating")}}
        assert wild.kill_xp(content, high, rep) > wild.kill_xp(content, high, {**rep, "rating": "B"})  # the existing formulas: A pays more than B
        assert wild.drops_of(content, rep) == {item: content.config["wild"]["hunt"]["drops_by_rating"]["A"] for item in content.wild[kind]["drops"]}


def test_at_the_top_of_a_line_a_grown_line_sends_an_elder_since_there_is_no_next_stage(world, content):
    hero = _hero(world, content, level=50)
    wild.note(world, content, "capital", "wyrm", 3.0, won=True)  # grown past a whole stage: a promotion if the line had a stage above
    reps = [wild.representative(world, content, hero, "far", random.Random(f"top{i}")) for i in range(600)]
    wyrms = [r for r in reps if r["kind"] == "wyrm" and r["surprise"]]
    over = content.config["wild"]["hunt"]["elder_over"]
    assert wyrms and all(r["stage"] == "wyrm" and r["name"] == "Elder wyrm" and r["level"] == hero.level + over and r["adds"] == [] for r in wyrms)
    # while a B stage whose line goes on to A is sent as that A stage at the hunter's level
    wild.note(world, content, "capital", "great_serpent", 3.0, won=True)
    ups = [r for r in (wild.representative(world, content, hero, "far", random.Random(f"up{i}")) for i in range(600)) if r["kind"] == "great_serpent" and r["surprise"]]
    assert ups and all(r["stage"] == "wyrm" and r["rating"] == "A" and r["level"] == hero.level for r in ups)


def test_experience_follows_the_creatures_level_and_stage_a_surprise_pays_more_and_a_far_stronger_hunter_earns_a_quarter(world, content):
    from worldgod.character import xp_cost
    hero = _hero(world, content, level=3)
    cfg = content.config["wild"]["hunt"]
    rep = {"kind": "adder", "line": "serpent_line", "stage": "adder", "name": "Adder", "label": "Adder", "rating": "D", "level": 3, "pace": 1.0, "surprise": False, "band": "mid", "warning": ""}
    base = xp_cost(3, content.config["character"]) * cfg["xp_level_share"] * cfg["xp_by_rating"]["D"]
    assert wild.kill_xp(content, hero, rep) == pytest.approx(base)
    assert wild.kill_xp(content, hero, {**rep, "surprise": True}) == pytest.approx(base * cfg["surprise_xp"])
    assert wild.kill_xp(content, hero, {**rep, "rating": "B"}) > wild.kill_xp(content, hero, rep) > wild.kill_xp(content, hero, {**rep, "rating": "F"})
    assert wild.kill_xp(content, hero, {**rep, "level": 5}) > wild.kill_xp(content, hero, rep)  # a higher level costs more to climb, so it pays more
    hero.level = 3 + cfg["xp_gap"]["levels"]
    assert wild.kill_xp(content, hero, rep) == pytest.approx(base * cfg["xp_gap"]["share"])
    assert wild.drops_of(content, rep) == {"fang": 5}  # one fang an entry, times the rating's multiplier (D: 5)
    assert wild.drops_of(content, {**rep, "surprise": True}) == {"fang": 10} and wild.drops_of(content, {**rep, "rating": "B"}) == {"fang": 12}


def test_a_full_strength_hunt_pays_at_least_twice_what_the_old_hunts_did(content):
    """Rewards justify the challenge: at levels 1 to 5 a same-level hunt paid 6 xp times 1.0 to 1.7 (the old rule); now a share of a level."""
    from worldgod.character import xp_cost
    cfg = content.config["wild"]["hunt"]
    old = {"F": 6.0, "E": 7.8, "D": 10.2}
    for level in range(1, 6):
        for rating, was in old.items():
            assert xp_cost(level, content.config["character"]) * cfg["xp_level_share"] * cfg["xp_by_rating"][rating] >= 1.5 * was


# --- W3: a hunt, from the menu to the pack ------------------------------------------------------------------------------------------------

PLAYER = "p1"


@pytest.fixture(scope="module")
def gate():
    session.start(CONTENT_DIR, "hunt", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.set_mode("world")
    session.advance(110)
    session.create_character(PLAYER, {"name": "Tess", "classes": ["fighter"], "level": 3})
    session.set_mode("adventure")
    hero = world.npcs[session._state["characters"][PLAYER]]
    yield world, content, hero
    session._state["characters"].clear()
    session.set_mode("world")


def _at_gate(world, hero):
    place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "gate")
    locations.put(world, hero, CAPITAL, place)
    locations.invalidate(world)
    hero.shift = None
    hero.hp = -1.0
    hero.xp = 0.0  # kills pay far more now: without this a level gained in one test stops the next test's skip early
    return place


def _rows(hero_view):
    return [e for e in hero_view["menu"] if e["action"] == "hunt_wild"]


def _answering(call):
    """Run `call` on a worker thread (a fight waits on the player's seat) and answer the seat from here: a blow on the first target."""
    out = {}

    def run():
        try:
            out["result"] = call()
        except Exception as error:
            out["error"] = error

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    seat = session._seat_of(PLAYER)
    answered = None
    while worker.is_alive():
        worker.join(0.02)
        view = seat.view
        if view is not None and seat.waiting_for is not None and view is not answered:
            targets = view.get("targets") or []
            session.combat_act(PLAYER, {"kind": "blow", "target": targets[0]["key"]} if targets else {"kind": "brace"})
            answered = view
    if "error" in out:
        raise out["error"]
    return out["result"]


def test_the_hunt_is_offered_at_the_gate_with_its_words_and_not_elsewhere(gate):
    world, content, hero = gate
    _at_gate(world, hero)
    rows = _rows(session.player_view(PLAYER))
    assert [r["target"] for r in rows] == ["near"]  # a newcomer has only stood near the town: the further ground is not on offer until they have seen it
    mid = next(z.id for z in world.zones.values() if not z.settlement and wild.band_for_steps(wild.steps_from_settlement(world, z.id)) == "mid")
    far = next(z.id for z in world.zones.values() if not z.settlement and wild.band_for_steps(wild.steps_from_settlement(world, z.id)) == "far")
    hero.known_zones = [*hero.known_zones, mid, far]
    assert sorted(r["target"] for r in _rows(session.player_view(PLAYER))) == ["near"]  # a level 3 who has seen the mid ground is not ready for it (D stages from level 12)
    hero.level = 12
    assert sorted(r["target"] for r in _rows(session.player_view(PLAYER))) == ["mid", "near"]  # a level 12 who has seen it may hunt it, but is not ready for the far
    hero.level = 35
    assert sorted(r["target"] for r in _rows(session.player_view(PLAYER))) == ["far", "mid", "near"]
    hero.level = 3
    rows = sorted(_rows(session.player_view(PLAYER)), key=lambda r: ("near", "mid", "far").index(r["target"]))
    near = rows[0]
    assert near["eligible"] and near["verb"] == "Hunt by the roadside" and near["where"] == "gate" and near["time"]["kind"] == "timed"
    assert near["preview"]["title"] == "Hunt by the roadside" and near["preview"]["look"] and near["preview"]["may_meet"] and near["preview"]["may_leave"]
    assert near["cost"]["coin"] == 0 and "no" not in near["preview"]["flee"].lower().split()[:1]
    square = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "square")
    locations.put(world, hero, CAPITAL, square)
    locations.invalidate(world)
    away = _rows(session.player_view(PLAYER))
    assert away and not any(r["eligible"] for r in away) and all(r["missing"] and r["next_step"] for r in away)


def test_a_hurt_character_is_not_sent_out_and_is_told_what_to_do(gate):
    world, content, hero = gate
    _at_gate(world, hero)
    from worldgod.healing import wounds
    _, most = wounds(world, hero)
    hero.hp = most * 0.3
    row = _rows(session.player_view(PLAYER))[0]
    assert not row["eligible"] and "too hurt" in row["reason"]
    step = row["next_step"]  # a way to mend: the walk to this settlement's infirmary (or its inn), not a line to read
    assert step["kind"] == "move" and world.places[step["to"]["id"]].kind in ("infirmary", "inn")
    hero.hp = -1.0


def _weak(content):
    """A spirit at a third of its strength, for the tests of a hunt's flow (what a hunt does after a win), not of its difficulty."""
    rep = wild._member(content, "spirit", "spirit", 1, "")
    return {**rep, "pace": 0.3, "band": "near", "warning": "", "adds": []}


def test_a_hunt_holds_the_character_for_the_search_then_fights_and_pays_in_experience_and_the_pack(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: _weak(content))
    hero.inventory = {}
    xp_before = hero.xp
    answer = _answering(lambda: session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"}))
    assert hero.shift is None and answer["beats"] >= costs.beats_of(content, "hunt_wild")
    texts = [e["text"] for e in answer["events"]]
    assert any("set out to hunt by the roadside" in t for t in texts) and any(" finds a " in t for t in texts)
    assert any("brings down" in t for t in texts) and any("comes back to the gate" in t for t in texts)
    assert hero.xp > xp_before or any(e.kind == "level" for e in world.events)  # experience for the kill (a level is also experience)
    assert any(item in hero.inventory for item in ("bone", "ichor")) and world.places[hero.place].kind == "gate"
    assert "lost" in next(iter(world.wild_record.get("capital", {}).values()))  # the line it came from lost one
    seen = [name for name in hero.bestiary]
    assert seen and all(name for name in seen)  # and the bestiary has it


def test_the_row_after_a_hunt_is_there_again_and_the_character_is_free(gate):
    world, content, hero = gate
    _at_gate(world, hero)
    assert hero.shift is None and any(r["eligible"] for r in _rows(session.player_view(PLAYER)))


def test_beaten_in_a_hunt_waits_on_the_wheel_then_wakes_at_the_gate_at_one_hit_point_and_the_line_grows(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    worm = {"kind": "storm_elemental", "name": "Storm elemental", "label": "Storm elemental", "rating": "A", "level": 22, "pace": 1.0, "surprise": False, "band": "far", "warning": ""}
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: worm)
    hero.hp = -1.0
    before = (world.wild_record.get("capital", {}).get("storm_elemental") or {}).get("strength", 0.0)
    _answering(lambda: session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"}))
    assert hero.fall and hero.fall["kind"] == "hunt" and hero.hp == 0.0 and hero.power > 0  # the player chooses first (fall.py)
    hero.fall["roll"] = 0.99  # the wheel lands on a life
    session.answer_fall(PLAYER, "continue")
    assert hero.hp == 1.0 and world.places[hero.place].kind == "gate" and hero.shift is None and hero.power > 0
    assert world.wild_record["capital"]["storm_elemental"]["won"] >= 1
    assert world.wild_record["capital"]["storm_elemental"]["strength"] > before


def _elder(content):
    return {**wild._member(content, "spirit", "spirit", 2, "Elder spirit", True), "pace": 0.3,  # weak: these tests are about the offer, not the fight
            "band": "near", "warning": content.config["wild"]["hunt"]["warning"], "adds": []}


def test_a_surprise_says_so_when_the_hunt_begins_and_waits_for_press_on_or_turn_back(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    hero.offers = None
    hero.inventory = {}
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: _elder(content))
    answer = session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"})  # the search: no fight yet
    texts = [e["text"] for e in answer["events"]]
    assert any(content.config["wild"]["hunt"]["warning"] in t for t in texts) and any("comes upon what left the tracks" in t for t in texts)
    assert not any(" finds a " in t or "brings down" in t for t in texts) and hero.shift is None
    offer = next(o for o in session.player_view(PLAYER)["offers"] if o["kind"] == "hunt")
    assert offer["label"] == "Elder spirit" and offer["look"] and [c["answer"] for c in offer["choices"]] == [True, False]
    assert "Turn back" in offer["choices"][1]["label"] and "nothing is lost" in offer["text"]
    xp, record = hero.xp, dict(world.wild_record)
    turned = session.answer_offer(PLAYER, "hunt", False)  # turn back: free
    assert any("turns back" in e["text"] for e in turned["events"]) and not turned["offers"] and hero.shift is None
    assert hero.xp == xp and world.wild_record == record and not hero.inventory.get("bone")  # nothing happened to anyone


def test_pressing_on_fights_the_elder_when_time_next_runs_and_an_elder_is_its_own_bestiary_entry(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    hero.offers = None
    hero.inventory = {}
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: _elder(content))
    session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"})
    pressed = session.answer_offer(PLAYER, "hunt", True)
    assert any("presses on" in e["text"] for e in pressed["events"]) and hero.shift["kind"] == "hunt" and not pressed["offers"]
    answer = _answering(lambda: session.skip(PLAYER))  # the page runs time on, as it does for any held activity
    texts = [e["text"] for e in answer["events"]]
    assert any("brings down the elder spirit" in t for t in texts) and hero.inventory.get("bone") == 4  # an elder leaves double
    assert "Elder spirit" in hero.bestiary


def test_an_offer_to_press_on_lapses_when_the_character_walks_away(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    hero.offers = None
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: _elder(content))
    session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"})
    assert any(o["kind"] == "hunt" for o in session.player_view(PLAYER)["offers"])
    square = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "square")
    locations.put(world, hero, CAPITAL, square)
    locations.invalidate(world)
    assert not any(o["kind"] == "hunt" for o in session.player_view(PLAYER)["offers"])
    with pytest.raises(ValueError):
        session.answer_offer(PLAYER, "hunt", True)


def test_the_cpu_is_never_offered_a_hunt(gate):
    world, content, hero = gate
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.archetype == hero.archetype)
    assert "hunt_wild" not in agents.available_actions(cpu, world, content)


# --- W4: rewards ---------------------------------------------------------------------------------------------------------------------------

def _settled(world, content, level=15, **rep):
    from worldgod import encounters
    hero = _hero(world, content, level=level)
    base = {"kind": "spirit", "name": "Spirit", "label": "Spirit", "rating": "F", "level": 1, "pace": 1.0, "surprise": False,
            "band": "near", "warning": ""}
    out = encounters.settle(world, content, hero, {**base, **rep}, random.Random("reward"), "{name} meets a {foe}.")
    return hero, out


def test_a_win_leaves_the_materials_in_the_pack_where_the_counters_will_buy_them_and_experience_goes_through_the_usual_door(world, content, xp_paid):
    from worldgod import counter, playerview
    hero, winner = _settled(world, content)
    assert winner == "party" and hero.inventory["bone"] == 2
    assert "bone" in counter.sellable(world, content, hero)
    assert any(r["id"] == "bone" and r["value"] > 0 for r in playerview.pack(world, content, hero))
    assert any(who == hero.id and amount > 0 for who, amount in xp_paid)


def test_a_strong_representative_may_leave_brood_essence_of_its_grade_and_a_weak_one_never_does(world, content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["hunt"]["essence_chance"] = 1.0
    hero, _ = _settled(world, cfg, kind="great_serpent", name="Great serpent", label="Great serpent", rating="B", level=5, pace=0.1)   # 0.3 until S1: the Hatchling's start stats make a level 1 serpent of any stage stronger (a level 15 CPU hero fled at 0.3 and 0.2). The hero's level is the `level` argument (1 until T55): a level 1 hero's hits sat on the edge of the serpent's armour (2.7 before T55, 3.3 with the serpent's second body segment, which the wild specimen fills with a hide) and it fled; at level 2 and up it wins at 0.1 and 0.2
    assert hero.inventory.get("brood_essence_B") == 1.0 and hero.inventory.get("fang") == 12
    low, _ = _settled(build_world(cfg, "w2"), cfg)
    assert not any(k.startswith("brood_essence") for k in low.inventory)


def test_a_loss_leaves_nothing_in_the_pack_and_the_line_that_won_grows(world, content):
    from worldgod import encounters
    hero = _hero(world, content, level=1)
    worm = {"kind": "storm_elemental", "name": "Elder storm elemental", "label": "Storm elemental", "rating": "A", "level": 22, "pace": 1.0, "surprise": True, "band": "far", "warning": ""}
    winner = encounters.settle(world, content, hero, worm, random.Random("loss"), "{name} meets a {foe}.")
    assert winner in ("foes", "fled")  # the CPU may break off when losing badly; either way no reward
    assert not hero.inventory.get("ember_dust") and not any(who == hero.id for who, _, _, _ in world.pending_xp)
    if winner == "foes":
        assert world.wild_record[hero.region]["storm_elemental"]["won"] == 1


# --- W5: the bestiary ------------------------------------------------------------------------------------------------------------------

def test_a_wild_fight_writes_the_bestiary_and_a_second_and_third_teach_speed_and_what_it_wears(world, content):
    from worldgod import lore
    # G12 T6: the adder poisons now, a level 15 fighter alone could lose. (T17: the hero holds a sword; unarmed, the Fighter's weapon skills are locked and its mana goes on Rallying Cry)
    hero = _hero(world, content, level=25, gear=[{"category": "martial_weapon", "material": "iron", "grade": "E"}])
    for n in range(3):
        hero.hp = -1.0   # (whole again before each fight: what is tested is the record, not whether the poison of three adders in a row wears the hero down)
        _settled_fight = __import__("worldgod.encounters", fromlist=["settle"]).settle
        _settled_fight(world, content, hero, {"kind": "adder", "name": "Adder", "label": "Adder", "rating": "D", "level": 6, "pace": 1.0, "surprise": False,
                                              "band": "mid", "warning": ""}, random.Random(f"b{n}"), "{name} meets a {foe}.")
        entry = hero.bestiary["Adder"]
        assert entry["fought"] == n + 1 and entry["slain"] == n + 1 and entry["look"].startswith("looks")
        assert len(entry["notes"]) == min(n, 1) + (1 if n >= 2 else 0)  # a second fight teaches its speed, a third what it wears
    row = next(r for r in lore.bestiary_view(world, content, hero) if r["name"] == "Adder")
    assert row["fought"] == 3 and row["slain"] == 3 and not row["from_guide"] and len(row["notes"]) == 2


# --- W6: the world grows the lines ------------------------------------------------------------------------------------------------------

def test_two_kinds_meeting_move_only_the_record_the_stronger_tends_to_win_and_no_one_is_removed_or_said(content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["record"]["clash_chance"] = 1.0
    w = build_world(cfg, "clash")
    region = "capital"
    a, b = _roamer(w, "storm_elemental", region, n=0), _roamer(w, "spirit", region, n=1)
    a.power, b.power = 25.0, 4.0
    people, events = set(w.npcs), len(w.events)
    for n in range(240, 240 * 41, 240):
        w.cycle = n
        wild.clash(w, cfg, n)
    assert set(w.npcs) == people and len(w.events) == events  # nothing removed, nothing said
    worm, spirit = (wild.stored_strength(w, cfg, region, k) for k in ("storm_elemental", "spirit"))
    assert worm > spirit and w.wild_record[region]["storm_elemental"]["won"] == 0  # clashes are not a player's win


def test_creatures_of_one_kind_do_not_clash_and_one_creature_alone_cannot(content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["record"]["clash_chance"] = 1.0
    w = build_world(cfg, "clash-alone")
    _roamer(w, "adder", "capital", n=0)
    _roamer(w, "adder", "capital", n=1)
    wild.clash(w, cfg, 240)
    assert w.wild_record == {}


def test_a_kind_a_player_beat_today_spawns_less_in_that_region_for_the_rest_of_the_day(content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["spawn_chance"] = 1.0
    cfg.config["wild"]["record"]["dip_share"] = 1.0
    w = build_world(cfg, "dip")
    w.cycle = 240 * 3
    for region in w.regions:
        for kind in cfg.wild:
            wild.note(w, cfg, region, kind, -0.1, lost=True)  # a player beat each, today
    before = sum("wild" in n.tags for n in w.npcs.values())
    wild.spawn_wild(w, cfg, w.cycle)
    assert sum("wild" in n.tags for n in w.npcs.values()) == before  # none came
    w.cycle += 240  # tomorrow
    wild.spawn_wild(w, cfg, w.cycle)
    assert sum("wild" in n.tags for n in w.npcs.values()) > before


def test_a_line_growing_bold_is_talked_of_only_where_a_player_is_in_the_world(content):
    from worldgod import lore
    w = build_world(content, "news")
    wild.note(w, content, "capital", "sabre_cat", 0.6, won=True)  # crossing 0.5: no one to hear, so no word
    assert not [e for e in w.events if e.kind == "wild" and "grown larger" in e.text]
    hero = _hero(w, content)
    wild.note(w, content, "marrow", "sabre_cat", 0.6, won=True)
    said = [e for e in w.events if e.kind == "wild" and "grown larger" in e.text]
    assert len(said) == 1 and w.regions["marrow"].name in said[0].text
    wild.note(w, content, "marrow", "sabre_cat", 0.1, won=True)  # already past it: not said again
    assert len([e for e in w.events if e.kind == "wild" and "grown larger" in e.text]) == 1
    line = lore._news_line(w, said[0], w.regions["capital"].name)
    assert line and line.startswith("Travellers speak of a sabre cat grown bolder near ") and not any(ch.isdigit() for ch in line)


# --- companions ------------------------------------------------------------------------------------------------------------------------------

def test_a_companion_standing_here_fights_beside_the_character_the_foe_is_met_at_the_partys_top_level_and_both_earn_experience(world, content, xp_paid):
    from worldgod import encounters, party
    # (G14 T18: the Rogue's and the Fighter's skills need a weapon; both hold a sword, as the adder at the party's top level is a hard fight for two unarmed)
    hero = _hero(world, content, level=2, gear=[{"category": "martial_weapon", "material": "iron", "grade": "E"}])
    mate = _hero(world, content, level=9, cls="rogue", pid="mate-x", player="", gear=[{"category": "martial_weapon", "material": "iron", "grade": "E"}])
    mate.controlled_by = ""
    gate_place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "gate")
    for person in (hero, mate):
        locations.put(world, person, CAPITAL, gate_place)
    party.apply(world, content, hero.id, [mate.id])
    assert wild.companions_here(world, hero) == [mate.id] and wild.party_level(world, hero) == 9
    far_off = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "square")
    locations.put(world, mate, CAPITAL, far_off)
    assert wild.companions_here(world, hero) == [] and wild.party_level(world, hero) == 2  # one who is not here does not come, and does not raise the foe
    locations.put(world, mate, CAPITAL, gate_place)
    rep = {"kind": "adder", "name": "Adder", "label": "Adder", "rating": "D", "level": 6, "pace": 1.0, "surprise": False, "band": "mid", "warning": ""}
    assert encounters.settle(world, content, hero, rep, random.Random("mates"), "{name} meets a {foe}.") == "party"
    paid = {who for who, amount in xp_paid if amount > 0}
    assert {hero.id, mate.id} <= paid


def _party_at_the_gate(world, content, hero_level=3, mate_level=3):
    from worldgod import party
    hero = _hero(world, content, level=hero_level)
    mate = _hero(world, content, level=mate_level, cls="rogue", pid="mate-x", player="")
    mate.controlled_by = ""
    gate_place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "gate")
    for person in (hero, mate):
        locations.put(world, person, CAPITAL, gate_place)
        person.inventory = {}
    party.apply(world, content, hero.id, [mate.id])
    return hero, mate


def test_a_party_divides_the_experience_and_the_drops_evenly_among_those_who_fought(world, content, xp_paid):
    from worldgod import encounters
    hero, mate = _party_at_the_gate(world, content)
    rep = {**_weak(content), "rating": "F"}
    pool = wild.kill_xp(content, hero, rep)  # the same level: what one hunter alone would have earned
    bones = wild.drops_of(content, rep)["bone"]
    world.pending_xp.clear()
    assert encounters.settle(world, content, hero, rep, random.Random("split"), "{name} meets {foe}.") == "party"
    paid = dict(xp_paid)
    assert paid[hero.id] == pytest.approx(pool / 2) and paid[mate.id] == pytest.approx(pool / 2)
    assert sum(paid.values()) == pytest.approx(pool)  # a party earns what one hunter would, not twice
    assert hero.inventory["bone"] == pytest.approx(bones / 2) and mate.inventory["bone"] == pytest.approx(bones / 2)
    said = [e.text for e in world.events if e.kind == "encounter"]
    assert any("shared among 2" in t for t in said)


def test_a_lone_hunter_keeps_all_of_it(world, content, xp_paid):
    from worldgod import encounters
    hero = _hero(world, content, level=3)
    hero.inventory = {}
    rep = _weak(content)
    world.pending_xp.clear()
    assert encounters.settle(world, content, hero, rep, random.Random("alone"), "{name} meets {foe}.") == "party"
    assert [amount for who, amount in xp_paid if who == hero.id] == [pytest.approx(wild.kill_xp(content, hero, rep))]
    assert hero.inventory["bone"] == pytest.approx(wild.drops_of(content, rep)["bone"])
    assert not any("shared among" in e.text for e in world.events if e.kind == "encounter")


def test_a_unit_that_cannot_be_cut_goes_to_one_member_only(world, content, monkeypatch):
    from worldgod import encounters
    monkeypatch.setitem(content.config["wild"]["hunt"], "essence_chance", 1.0)
    hero, mate = _party_at_the_gate(world, content)
    spec = content.wild["storm_elemental"]
    rep = {**wild._member(content, "storm_elemental", spec["stage"], 3, spec["label"]), "pace": 0.05, "band": "far", "warning": "", "adds": []}
    assert encounters.settle(world, content, hero, rep, random.Random("essence"), "{name} meets {foe}.") == "party"
    key = f"brood_essence_{rep['rating']}"
    held = [hero.inventory.get(key, 0.0), mate.inventory.get(key, 0.0)]
    assert sorted(held) == [0.0, 1.0]  # one essence, one holder


def test_wild_templates_build_safely_from_many_threads_at_once():
    """A page read and a running beat can build the same wild template together: the shared scratch world must not trip over itself."""
    import threading
    from worldgod import wild
    from worldgod.content import load_content
    content = load_content(ROOT / "content") if "ROOT" in globals() else load_content(__import__("pathlib").Path(__file__).resolve().parents[1] / "content")
    kind = sorted(content.wild)[0]
    errors = []

    def build(level):
        try:
            wild.combatant_of_wild(content, kind, "f", "f", level=level)
        except Exception as exc:  # noqa: BLE001 - the test reports any failure
            errors.append(exc)

    threads = [threading.Thread(target=build, args=(lvl,)) for lvl in [7, 7, 8, 8, 9, 9] * 4]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
