"""The Depths (docs/LABYRINTHS.md, step L3): the four floors a player's monster begins in, their daily refill, the rest areas, the wardens, the way out, the solo entry, the bio-mass
the foes give, and the fact that the world never sees any of it."""
import copy
import threading
import time
from pathlib import Path

import pytest

from worldgod import depths, journal, locations, schedule, session, sleeping
from worldgod.content import load_content, validate_content
from worldgod.healing import wounds

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "worldgod" / "player"
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"
RANKS = ["F", "E", "D", "C", "B", "A"]


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def played():
    """A started session with a player who is a blue slime, waking in the F rest area."""
    session.start(CONTENT_DIR, "depths-tests", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
    yield world, content, world.npcs[session._state["characters"][PLAYER]]
    session._state["characters"].clear()


# --- a scripted seat: answers the rooms and the turns while a skip runs on a worker thread ------------------------------------------------

def _answer(view, retreat_at_room=None, rooms_seen=None):
    if view.get("kind") == "room":
        opts = view["prompt"]["options"]
        if rooms_seen is not None:
            rooms_seen.append(1)
            if retreat_at_room is not None and len(rooms_seen) >= retreat_at_room and "retreat" in opts:
                return {"kind": "room", "choice": "retreat"}
        pick = next((o for o in opts if o != "retreat"), opts[0])
        return {"kind": "room", "choice": pick}
    for a in view.get("abilities", []):
        if a.get("usable") and a.get("targets"):
            return {"kind": "ability", "ability": a["id"], "target": a["targets"][0]}
    targets = view.get("targets") or []
    return {"kind": "blow", "target": targets[0]["key"]} if targets else {"kind": "brace"}


def play(call, retreat_at_room=None, limit=240):
    """Run `call` (a session.skip) while answering the seat; returns its result. Retreats at the nth room prompt when asked."""
    out, seen = {}, []

    def work():
        try:
            out["r"] = call()
        except Exception as e:   # pragma: no cover - re-raised below
            out["e"] = e
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    end, done = time.time() + limit, None
    while worker.is_alive() and time.time() < end:
        worker.join(0.01)
        seat = session._seat_of(PLAYER)
        view = seat.view if seat else None
        if view is not None and seat.waiting_for is not None and view is not done:
            try:
                session.combat_act(PLAYER, _answer(view, retreat_at_room, seen))
            except ValueError:
                pass
            done = view
    assert not worker.is_alive(), "the run did not finish"
    if "e" in out:
        raise out["e"]
    return out["r"]


def go(what, **kw):
    session.queue_depths(PLAYER, what)
    return play(lambda: session.skip(PLAYER), **kw)


def strong(person, level=14):
    """A monster far above the F floor, so a run through it is not left to the dice."""
    person.level = level
    return person


def easy(content, floors=("F",), wardens=RANKS):
    """Foes that cannot win: the named floors' pace is nearly nothing, and the named wardens are the first stage of the ant line at level 1 (the rules are what is tested here, not the balance,
    which docs/LABYRINTHS.md measures with a scripted run)."""
    stage = content.monsters["ant_larva"]["stages"][0]["id"]
    for rank in floors:
        content.config["depths"]["floors"][rank]["pace"] = 0.05
    for rank in wardens:
        content.config["depths"]["floors"][rank].update(warden=f"ant_larva/{stage}", warden_level=1)
    depths._FLOORS.clear()


# --- the config and the content ---------------------------------------------------------------------------------------------------------------

def test_the_four_floors_are_configured_and_the_content_is_valid(content):
    assert validate_content(content) == []
    assert depths.ranks(content) == RANKS
    assert set(content.config["depths"]["biomass_per_kill"]) == set(RANKS)
    for rank in RANKS:
        assert depths.themes_of(content, rank), f"no labyrinth theme for rank {rank}"


def test_every_floor_theme_is_drawn_from_lines_with_stages_of_its_rank(content):
    for rank in RANKS:
        for tid in depths.themes_of(content, rank):
            theme = content.dungeons["labyrinth_themes"][tid]
            assert theme["rank"] == rank
            lines = {m["line"] for m in theme.get("monsters", []) if isinstance(m, dict) and "line" in m} or set()
            for line in lines:
                assert any(st.get("rating") == rank for st in content.monsters[line]["stages"]), f"{tid} uses {line}, which has no {rank} stage"


def test_a_bad_depths_config_is_refused(content):
    bad = copy.deepcopy(content)
    bad.config["depths"]["floors"]["F"]["strength"] = 0
    assert any("strength" in e for e in validate_content(bad))
    bad = copy.deepcopy(content)
    bad.config["depths"]["floors"]["E"]["warden"] = "nothing/at_all"
    assert any("warden" in e for e in validate_content(bad))
    bad = copy.deepcopy(content)
    del bad.config["depths"]["biomass_per_kill"]["D"]
    assert any("biomass" in e for e in validate_content(bad))


def test_biomass_is_taken_per_foe_by_rank_as_the_flag_resolved(content):
    assert content.config["depths"]["biomass_per_kill"] == {"F": 0.5, "E": 1.0, "D": 2.0, "C": 3.0, "B": 4.5, "A": 6.0}


# --- the floors -------------------------------------------------------------------------------------------------------------------------------

def test_a_floor_is_made_from_the_seed_the_day_and_the_rank_and_has_no_coin_or_chests(played):
    world, content, _p = played
    for rank in RANKS:
        a = depths.floor_dungeon(world, content, rank, 3)
        depths._FLOORS.clear()
        b = depths.floor_dungeon(world, content, rank, 3)
        assert [(r.kind, r.label, r.hp) for r in a.rooms] == [(r.kind, r.label, r.hp) for r in b.rooms]   # the same again, from the same three things
        assert a.treasury == 0.0
        for room in a.rooms:
            assert room.coin == 0.0 and not room.hoard
            for add in getattr(room, "adds", ()):
                assert add.coin == 0.0
        assert not any(r.kind == "treasure" and "empty" not in r.label for r in a.rooms)


def test_the_floor_changes_with_the_day_and_its_foes_are_at_the_configured_level(played):
    world, content, _p = played
    layouts = set()
    for day in range(8):
        floor = depths.floor_dungeon(world, content, "E", day)
        layouts.add((floor.theme, tuple((r.kind, r.label) for r in floor.rooms)))
        fights = [r for r in floor.rooms if r.kind in ("encounter", "boss")]
        assert fights and all(r.level == content.config["depths"]["floors"]["E"]["foe_level"] for r in fights)
    assert len(layouts) > 1, "a week of E floors was all the same"


def test_the_floor_pace_scales_the_foes_hit_points_and_blows(played):
    world, content, _p = played
    full = load_content(CONTENT_DIR)
    full.config["depths"]["floors"]["F"]["pace"] = 1.0
    depths._FLOORS.clear()
    a = depths.floor_dungeon(world, full, "F", 0)
    depths._FLOORS.clear()
    b = depths.floor_dungeon(world, content, "F", 0)
    fa = next(r for r in a.rooms if r.kind in ("encounter", "boss"))
    fb = next(r for r in b.rooms if r.kind in ("encounter", "boss"))
    assert fb.hp == pytest.approx(fa.hp * content.config["depths"]["floors"]["F"]["pace"], rel=0.01)


# --- the wardens ------------------------------------------------------------------------------------------------------------------------------

def test_each_warden_is_the_strongest_stage_of_its_rank_at_the_top_level_of_the_rank(content):
    ladder = content.config["monsters"]["player"]["rank_levels"]
    for here, below in zip(RANKS, RANKS[1:]):
        assert depths.warden_of(content, here)["level"] == ladder[below] - 1   # one below the next rank's rung
    seen = set()
    for rank in RANKS:
        w = depths.warden_of(content, rank)
        stage = next(s for s in content.monsters[w["line"]]["stages"] if s["id"] == w["stage"])
        assert stage["rating"] == rank
        best = max(depths._power(content, lid, i, w["level"]) for lid, line in content.monsters.items() for i, st in enumerate(line["stages"]) if st.get("rating") == rank)
        assert depths._power(content, w["line"], [s["id"] for s in content.monsters[w["line"]]["stages"]].index(w["stage"]), w["level"]) == best
        seen.add((w["line"], w["stage"]))
    assert len(seen) == len(RANKS)


def test_a_warden_may_be_named_in_the_config(content):
    named = copy.deepcopy(content)
    first = depths.warden_of(content, "F")
    other = next((lid, st["id"]) for lid, line in sorted(content.monsters.items()) for st in line["stages"] if st.get("rating") == "F" and (lid, st["id"]) != (first["line"], first["stage"]))
    named.config["depths"]["floors"]["F"]["warden"] = f"{other[0]}/{other[1]}"
    assert validate_content(named) == []
    w = depths.warden_of(named, "F")
    assert (w["line"], w["stage"]) == other


def test_the_warden_hall_is_one_sealed_room_with_no_retreat(played):
    world, content, _p = played
    hall = depths.warden_dungeon(world, content, "F")
    assert len(hall.rooms) == 1 and hall.rooms[0].locked and hall.rooms[0].coin == 0.0 and not hall.rooms[0].hoard
    assert hall.rooms[0].kind == "boss"


# --- a monster that begins below --------------------------------------------------------------------------------------------------------------

def test_a_new_monster_wakes_in_the_f_rest_area_with_a_record_and_the_view(played):
    world, content, p = played
    assert depths.is_below(p) and p.depths["floor"] == 0 and not p.depths["emerged"]
    v = session.player_view(PLAYER)["depths"]
    assert v["rank"] == "F" and v["name"] == "The F floor" and v["rest"]["name"] == "The F rest area"
    assert v["wake"]   # the waking words, until the first descent
    assert [f["rank"] for f in v["floors"]] == RANKS and v["floors"][0]["state"] == "here"
    assert v["warden"]["stage_label"] and v["warden"]["level"] == 4 and v["warden"]["leads_to"] == "The E floor"
    assert v["actions"]["floor"]["eligible"] and v["actions"]["warden"]["eligible"] and v["actions"]["rest"]["eligible"]
    assert v["evolve"]["available"] is False   # L4 builds the Evolve action


def test_the_world_does_not_see_a_monster_below(played):
    world, content, p = played
    assert p.id not in {pid for ids in locations.place_index(world).values() for pid in ids}
    assert not any(d.id.startswith("depths") for d in world.dungeons.values())
    opts = session.dungeon_options(PLAYER)
    assert opts["dungeons"] == [] and opts["companions"] == [] and opts["party"] is None
    goals = journal.goals(world, content, p)
    assert goals and all(g["step"]["kind"] == "depths" for g in goals[:2])


def test_a_monster_below_meets_no_one_though_it_stands_in_the_capital_in_the_data(played, monkeypatch):
    world, content, p = played
    assert p.place   # the data still has it in the capital
    other = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and "wild" not in n.tags and not n.hidden and n.id != p.id)
    locations.put(world, other, p.site, p.place)   # someone stands in the same place
    locations.note_met(world)
    assert not p.met
    monkeypatch.setattr(locations, "_below", lambda person: False)   # the control: were it not below, it would meet the square's people
    locations.note_met(world)
    assert p.met


def test_the_main_menu_of_a_monster_below_has_no_guild_inn_or_shops(played):
    world, content, p = played
    rows = sleeping.menu_rows(world, content, p, world.cycle)
    texts = " ".join(str(r).lower() for r in rows)
    assert "inn" not in texts and "guild" not in texts
    assert sleeping.can_sleep(world, content, p, "depths", world.cycle) == ""
    assert sleeping.can_sleep(world, content, p, "inn", world.cycle) != ""
    assert len(rows) == 1


def test_a_world_with_no_monster_player_makes_no_depths(content):
    session.start(CONTENT_DIR, "no-monster", "none")
    world, _c = session.current()
    assert not any(getattr(n, "depths", None) for n in world.npcs.values())
    assert not any(e.kind == "depths" for e in world.events)


# --- the daily refill, leaving mid-run, and coming back -----------------------------------------------------------------------------------------

def test_cleared_rooms_stay_cleared_until_the_day_turns_then_the_floor_refills(played):
    world, content, p = played
    p.depths["cleared"], p.depths["floor_cleared"] = [1, 2], True
    depths.refill(world, content, p)
    assert p.depths["cleared"] == [1, 2] and p.depths["floor_cleared"]   # the same day: nothing changes
    world.cycle += schedule.day_beats(content) // 2
    depths.refill(world, content, p)
    day = depths.today(world, content)
    if day == p.depths["day"]:
        assert p.depths["cleared"] == [1, 2]   # still the same day, half a day on
    world.cycle += schedule.day_beats(content)
    depths.refill(world, content, p)
    assert p.depths["day"] == depths.today(world, content) and p.depths["cleared"] == [] and not p.depths["floor_cleared"]


def test_a_cleared_floor_refuses_another_run_today_and_opens_tomorrow(played):
    world, content, p = played
    floor = depths.floor_dungeon(world, content, "F", p.depths["day"])
    every = [i for i, r in enumerate(floor.rooms) if r.kind not in ("start", "camp", "treasure")]
    p.depths["cleared"], p.depths["floor_cleared"] = every, True
    assert "cleared for today" in depths.can_enter(world, content, p, "floor")
    with pytest.raises(ValueError, match="cleared for today"):
        session.queue_depths(PLAYER, "floor")
    assert depths.can_enter(world, content, p, "warden") == ""   # the warden does not wait on the floor
    world.cycle = (depths.today(world, content) + 1) * schedule.day_beats(content)
    assert depths.can_enter(world, content, p, "floor") == ""


def test_a_run_is_solo_gives_bio_mass_by_rating_and_keeps_the_cleared_rooms(played, monkeypatch):
    world, content, p = played
    easy(content)
    strong(p)
    from worldgod import party as party_module
    for name in ("form_party", "propose"):
        if hasattr(party_module, name):
            monkeypatch.setattr(party_module, name, lambda *a, **k: (_ for _ in ()).throw(AssertionError("a monster goes down alone")))
    start = p.biomass
    seen = {}
    real = depths.enter

    def spy(world_, content_, person, what, n, payload=None):
        out = real(world_, content_, person, what, n, payload)
        seen["members"] = [list(pt.members) for pt in world_.parties.values() if person.id in pt.members]
        return out
    monkeypatch.setattr(depths, "enter", spy)
    r = go("floor")
    assert seen["members"] == [[p.id]]   # one member: the monster itself
    rec = world.expeditions[-1]
    assert rec["labyrinth"] and rec["outcome"] == "cleared"
    kills = rec["kills"]
    assert kills and set(kills) <= {"F"}
    assert p.biomass == pytest.approx(start + 0.5 * len(kills))
    assert rec["biomass"] == pytest.approx(0.5 * len(kills))
    assert any("bio-mass" in line for line in r["run_summary"]["lines"]) and r["run_summary"]["biomass"] == pytest.approx(0.5 * len(kills))
    assert p.depths["floor_cleared"] and p.depths["cleared"]
    assert not world.parties, "the run's party is gone when it ends"
    assert not any(d.id.startswith("depths") for d in world.dungeons.values())
    assert "cleared for today" in depths.can_enter(world, content, p, "floor")


def test_leaving_the_floor_midway_keeps_the_rooms_cleared_and_coming_back_resumes_the_same_floor(played):
    world, content, p = played
    easy(content)
    strong(p)
    day = p.depths["day"]
    floor = depths.floor_dungeon(world, content, "F", day)
    go("floor", retreat_at_room=3)
    assert p.depths["cleared"], "it cleared a room before it left"
    assert not p.depths["floor_cleared"]
    left_after_first = depths._rooms_left(floor, p.depths["cleared"])
    assert left_after_first > 0
    first = list(p.depths["cleared"])
    rec = world.expeditions[-1]
    assert rec["outcome"] == "retreated"
    assert depths.floor_dungeon(world, content, "F", day) is floor   # the same floor, not a new one
    go("floor")
    assert set(first) <= set(p.depths["cleared"])   # what was cleared stays cleared
    assert world.expeditions[-1]["outcome"] == "cleared" and p.depths["floor_cleared"]   # the second run only had what was left to do
    assert len(world.expeditions[-1]["rooms"]) <= len(floor.rooms)


def test_a_monster_below_may_rest_in_the_rest_area_even_when_already_rested(played):
    world, content, p = played
    from worldgod import sleeping
    from worldgod.healing import wounds
    hp, most = wounds(world, p)
    assert hp >= most - 1e-6   # a new monster starts whole
    assert sleeping.open_rest_refusal(world, content, p) == ""


def test_a_character_above_ground_is_still_refused_a_rest_when_already_rested(played, monkeypatch):
    world, content, p = played
    from worldgod import sleeping
    monkeypatch.setattr(sleeping, "depths_below", lambda person: False)
    assert sleeping.open_rest_refusal(world, content, p) == "you are already rested"


def test_the_rest_area_sleeps_for_free_and_the_next_day_refills_the_floor(played):
    world, content, p = played
    p.depths["cleared"] = [1]
    day = p.depths["day"]
    session.skip(PLAYER, choose={"sleep": "depths"})
    for _ in range(8):
        if p.asleep_until < 0:
            break
        session.skip(PLAYER)
    assert p.asleep_until < 0
    hp, most = wounds(world, p)
    assert hp == most
    depths.refill(world, content, p)
    if depths.today(world, content) != day:
        assert p.depths["cleared"] == []


# --- the warden: the gate, unlimited tries, the way down and the way out ----------------------------------------------------------------------

def test_a_lost_warden_fight_is_a_fall_and_changes_nothing_else_and_it_may_be_tried_again(played):
    world, content, p = played
    p.depths["floor"] = 1   # the E warden, a level 11 monster, against a level 1 one: a certain loss
    depths.refill(world, content, p)
    r = go("warden")
    assert world.expeditions[-1]["outcome"] != "cleared"
    assert p.depths["floor"] == 1 and p.depths["wardens"] == []
    assert p.fall or p.id not in world.npcs   # the fight is lost the way any fight is: the wheel
    if p.id in world.npcs:
        session.answer_fall(PLAYER, "continue")
    if p.id in world.npcs:   # it lived: it may try again, as often as it likes
        assert depths.can_enter(world, content, p, "warden") in ("", "you are busy", "you are asleep")
        assert p.depths["wardens"] == [] and p.depths["floor"] == 1


def test_beating_a_warden_opens_the_next_floors_rest_area(played):
    world, content, p = played
    easy(content)
    strong(p, 16)
    go("warden")
    assert p.depths["wardens"] == ["F"] and p.depths["floor"] == 1 and not p.depths["emerged"]
    v = session.player_view(PLAYER)["depths"]
    assert v["rank"] == "E" and v["rest"]["name"] == "The E rest area"
    assert [f["state"] for f in v["floors"]] == ["reached", "here"] + ["locked"] * 4 and [f["beaten"] for f in v["floors"]] == [True] + [False] * 5
    assert p.depths["cleared"] == [] and not p.depths["floor_cleared"]


def test_beating_the_c_warden_goes_on_up_to_the_b_floor(played):
    world, content, p = played
    easy(content)
    p.depths.update(floor=3, wardens=["F", "E", "D"])
    strong(p, 40)
    go("warden")
    assert p.depths["wardens"] == ["F", "E", "D", "C"] and p.depths["floor"] == 4 and not p.depths["emerged"] and depths.is_below(p)
    v = session.player_view(PLAYER)["depths"]
    assert v["rank"] == "B" and v["rest"]["name"] == "The B rest area" and v["warden"]["leads_to"] == "The A floor"


def test_beating_the_a_warden_comes_out_to_the_surface_and_saves_once(played, monkeypatch):
    world, content, p = played
    easy(content)
    p.depths.update(floor=5, wardens=["F", "E", "D", "C", "B"])
    strong(p, 60)
    saves = []
    real = session._autosave
    monkeypatch.setattr(session, "_autosave", lambda pid, why: (saves.append(why), real(pid, why))[1])
    go("warden")
    assert p.depths["emerged"] and p.depths["wardens"] == RANKS
    assert not depths.is_below(p)
    assert saves.count("when you came out of the Depths") == 1
    v = session.player_view(PLAYER)["depths"]
    assert v["emerged"] and not v["told"] and v["text"] and v["floors"] == [{"rank": r, "state": "beaten"} for r in RANKS]
    session.depths_told(PLAYER)
    assert session.player_view(PLAYER)["depths"]["told"]
    assert saves.count("when you came out of the Depths") == 1   # saved once, not at every beat


def test_the_depths_run_is_never_a_dungeon_of_the_world_and_gives_no_world_event(played):
    world, content, p = played
    easy(content)
    strong(p)
    before = [e.kind for e in world.events]
    go("floor")
    new = [e for e in world.events[len(before):]]
    assert not any(e.kind in ("dungeon_cleared", "dungeon", "promotion") for e in new)
    assert all(not d.id.startswith("depths") for d in world.dungeons.values())


# --- what the player reads ----------------------------------------------------------------------------------------------------------------------

def test_the_species_page_and_the_tree_speak_in_time_units_not_cycles(played):
    world, content, p = played
    from worldgod import monster_player
    sp = monster_player.species_view(world, content, p)
    assert sp["time_here"]
    for choice in sp["choices"]:
        for need in choice["missing"]:
            assert "cycle" not in need.lower(), need
    for js in ("screen_species.js", "screen_class_tree.js"):
        text = (PAGE / js).read_text(encoding="utf-8")
        assert "cycles at this stage" not in text.lower() and "Show 1 epic" not in text


def test_the_player_page_has_the_depths_view_script_and_routes():
    html = (PAGE / "index.html").read_text(encoding="utf-8")
    assert 'id="view-depths"' in html and "screen_depths.js" in html
    studio = (ROOT / "src" / "worldgod" / "studio.py").read_text(encoding="utf-8")
    assert "/api/player/depths" in studio and "/api/player/depths/told" in studio
    js = (PAGE / "screen_depths.js").read_text(encoding="utf-8")
    assert "WG.drawDepths" in js and "depthsEmerge" in js


def test_the_waking_words_show_until_the_first_descent_then_go(played):
    world, content, p = played
    easy(content)
    strong(p)
    assert session.player_view(PLAYER)["depths"]["wake"]
    go("floor")
    assert session.player_view(PLAYER)["depths"]["wake"] == ""
