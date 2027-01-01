"""Walking back to a floor already reached, and hunting one foe from a rest area (docs/LABYRINTHS.md, L5b): the floor bar, the walk and its time, the furthest floor against the one the
monster is on, a floor's cleared rooms kept for the day, an old record, the hunt (one foe of the floor's rank and level, experience with the over-level reduction, bio-mass, a loss is a fall),
and both actions as logged intents that replay."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_depths as td   # noqa: E402  (the scripted seat and the easy floors)

from worldgod import depths, journal, saves, schedule, session, wild   # noqa: E402
from worldgod.content import load_content   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"


def _start(seed="walk-hunt-tests"):
    session.start(CONTENT_DIR, seed, "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
    return world, content, world.npcs[session._state["characters"][PLAYER]]


@pytest.fixture
def played():
    yield _start()
    session._state["characters"].clear()


def view():
    return session.player_view(PLAYER)["depths"]


def walk(to, limit=30):
    session.queue_depths(PLAYER, "travel", to)
    session.skip(PLAYER, until={"beats": 1})
    for _ in range(limit):
        p = session.current()[0].npcs[session._state["characters"][PLAYER]]
        if not p.shift:
            return
        session.skip(PLAYER, until={"beats": 40})
    raise AssertionError("the walk never ended")


def hunt(**kw):
    session.queue_depths(PLAYER, "hunt")
    return td.play(lambda: session.skip(PLAYER), **kw)


def on_e(world, content, p):
    """A monster that has beaten the F warden and stands in the E rest area."""
    td.easy(content)
    td.strong(p, 16)
    td.go("warden")
    assert p.depths["floor"] == 1 and p.depths["deepest"] == 1
    return p


# --- the floor bar and walking back -----------------------------------------------------------------------------------------------------------

def test_the_floor_bar_shows_reached_floors_as_walkable_and_the_rest_as_locked(played):
    world, content, p = played
    v = view()
    assert [f["state"] for f in v["floors"]] == ["here"] + ["locked"] * 5 and v["deepest"] == 1
    on_e(world, content, p)
    v = view()
    assert [f["state"] for f in v["floors"]] == ["reached", "here"] + ["locked"] * 4 and v["deepest"] == 2
    f = v["floors"][0]
    assert f["eligible"] and f["beaten"] and f["walk"] == "30 min" and f["label"] == "Walk to the F rest area (30 min)"
    assert not v["floors"][2]["eligible"] and v["floors"][2]["reason"] == "you have not reached the D floor"


def test_walking_to_a_reached_floor_takes_the_configured_time_and_lands_in_its_rest_area(played):
    world, content, p = played
    on_e(world, content, p)
    start = world.cycle
    assert depths.walk_beats(content) == 5   # 30 minutes at 6 minutes a beat
    session.queue_depths(PLAYER, "travel", "F")
    session.skip(PLAYER, until={"beats": 1})
    assert p.shift["kind"] == "depths_walk" and p.depths["floor"] == 1   # still on E until it arrives
    assert not view()["actions"]["floor"]["eligible"]   # busy
    for _ in range(5):
        session.skip(PLAYER, until={"beats": 40})
        if not p.shift:
            break
    assert not p.shift and world.cycle == start + 1 + 5   # the intent is applied on the next beat, then the walk
    assert p.depths["floor"] == 0 and p.depths["deepest"] == 1
    v = view()
    assert v["rank"] == "F" and v["rest"]["name"] == "The F rest area" and v["floors"][0]["state"] == "here" and v["floors"][1]["state"] == "reached"


def test_two_floors_take_twice_as_long(played):
    world, content, p = played
    p.depths.update(floor=3, deepest=3, wardens=["F", "E", "D"])
    assert depths.travel_beats(content, p, "F") == 15 and depths.travel_beats(content, p, "D") == 5
    assert [f["walk"] for f in view()["floors"][:3]] == ["1 h 30 min", "1 h", "30 min"]


def test_a_locked_floor_and_the_floor_you_are_on_are_refused(played):
    world, content, p = played
    on_e(world, content, p)
    with pytest.raises(ValueError, match="not reached the D floor"):
        session.queue_depths(PLAYER, "travel", "D")
    with pytest.raises(ValueError, match="on the E floor"):
        session.queue_depths(PLAYER, "travel", "E")
    with pytest.raises(ValueError):
        session.queue_depths(PLAYER, "travel", "Z")
    p.asleep_until = world.cycle + 50
    with pytest.raises(ValueError, match="asleep"):
        session.queue_depths(PLAYER, "travel", "F")


def test_each_floor_keeps_what_was_cleared_on_it_today_and_is_fresh_on_a_new_day(played):
    world, content, p = played
    on_e(world, content, p)
    p.depths["cleared"], p.depths["floor_cleared"] = [1, 2], True    # E, today
    walk("F")
    assert p.depths["cleared"] == [] and not p.depths["floor_cleared"]   # F has nothing cleared today
    p.depths["cleared"] = [1]
    walk("E")
    assert p.depths["cleared"] == [1, 2] and p.depths["floor_cleared"]    # E as it was left
    v = view()
    assert v["today"]["cleared"] >= 1
    # a new day refills every floor
    world.cycle = (depths.today(world, content) + 1) * schedule.day_beats(content)
    depths.refill(world, content, p)
    walk("F")
    assert p.depths["cleared"] == [] and p.depths["stash"]["E"]["cleared"] == []   # what was cleared on E is yesterday's: the new day's E is fresh
    walk("E")
    assert p.depths["cleared"] == [] and not p.depths["floor_cleared"]


def test_the_furthest_floor_is_kept_while_the_current_floor_follows_the_monster_and_the_goal_follows_it(played):
    world, content, p = played
    on_e(world, content, p)
    walk("F")
    assert p.depths["floor"] == 0 and p.depths["deepest"] == 1
    v = view()
    assert v["rank"] == "F" and v["actions"]["warden"]["reason"].startswith("you have beaten this warden") and v["warden"]["beaten"]
    p.hp = -1.0   # healed: a hurt monster is told to rest first
    ids = [g["id"] for g in depths.goals(world, content, p)]
    assert "warden" not in ids and "descend" in ids and "hunt" in ids
    descend = next(g for g in depths.goals(world, content, p) if g["id"] == "descend")
    assert descend["step"] == {"kind": "depths", "what": "travel:E", "label": "Walk to the E rest area"}
    assert "Grow strong and ascend." in next(g for g in depths.goals(world, content, p) if g["id"] == "floor")["text"]
    with pytest.raises(ValueError, match="beaten this warden"):
        session.queue_depths(PLAYER, "warden")
    # back on E with the warden unbeaten: the goal is that warden again
    walk("E")
    assert "warden" in [g["id"] for g in depths.goals(world, content, p)]


def test_a_record_from_before_walking_back_loads_on_its_deepest_floor(played, tmp_path, monkeypatch):
    world, content, p = played
    p.depths.update(floor=2, wardens=["F", "E"])
    p.depths.pop("deepest", None)
    p.depths.pop("stash", None)
    assert depths.deepest_of(p.depths) == 2
    v = view()
    assert v["rank"] == "D" and [f["state"] for f in v["floors"]] == ["reached", "reached", "here"] + ["locked"] * 3 and v["floors"][0]["eligible"]
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    saves.save(world, "eleven")
    loaded = saves.load("eleven", load_content(CONTENT_DIR)).world
    q = loaded.npcs[p.id]
    assert saves.FORMAT_VERSION >= 12 and "deepest" not in q.depths and depths.deepest_of(q.depths) == 2
    walk("F")
    assert p.depths["floor"] == 0 and depths.deepest_of(p.depths) == 2


# --- the hunt ------------------------------------------------------------------------------------------------------------------------------------

def test_a_hunt_finds_one_foe_of_the_floors_rank_and_foe_level_at_its_own_pace(played):
    world, content, p = played
    for rank, level, pace in (("F", 1, 0.4), ("E", 5, 0.8), ("D", 12, 0.8), ("C", 22, 0.8), ("B", 35, 0.8), ("A", 50, 0.8)):
        p.depths["floor"] = "FEDCBA".index(rank)
        assert depths.hunt_preview(world, content, p)["foes"] == 1
        seen = set()
        for beat in range(40):
            world.cycle = beat
            rep = depths.hunt_rep(world, content, p)
            assert rep["rating"] == rank and rep["level"] == level and rep["pace"] == pace and rep["adds"] == [] and not rep["surprise"]
            assert (rep["line"], rep["stage"]) in depths.hunt_pool(content, rank)
            seen.add(rep["stage"])
        assert len(seen) > 1   # the floor's themes give a choice of foes
    f = depths.hunt_preview(world, content, p)
    assert f["rank"] == "A" and f["level"] == 50 and f["search"] == "2 h" and "break off" in f["flee"]


def test_the_hunt_card_says_what_a_hunt_is_before_it_is_chosen(played):
    world, content, p = played
    h = view()["hunt"]
    assert h["eligible"] and h["rank"] == "F" and h["level"] == 1 and h["foes"] == 1 and h["search"] == "2 h" and h["biomass"] == 0.5 and h["text"]
    js = (ROOT / "src" / "worldgod" / "player" / "screen_depths.js").read_text(encoding="utf-8")
    for token in ("drawHunt", "data-dp-go=\"explore\"", "data-dp-travel", "data-dp-hunt-read", "dp-act", "locked"):
        assert token in js, token


def test_a_won_hunt_pays_experience_and_bio_mass_and_leaves_one_result_to_read(played):
    world, content, p = played
    td.easy(content)
    td.strong(p, 3)
    xp0, bio0 = p.xp, p.biomass
    record = dict(world.wild_record) if hasattr(world, "wild_record") else None
    inv0 = dict(p.inventory)
    hunt()
    r = p.depths["hunt_result"]
    assert r["outcome"] == "won" and r["rank"] == "F" and r["level"] == 1 and not r["told"]
    assert r["biomass"] == 0.5 and p.biomass == bio0 + 0.5
    assert r["xp"] > 0 and p.xp > xp0
    assert p.inventory == inv0   # nothing is carried out of the Depths
    if record is not None:
        assert world.wild_record == record   # the region's wild record did not move
    assert view()["hunt_result"]["foe"] == r["foe"]
    session.depths_told(PLAYER, "hunt")
    assert view()["hunt_result"] is None and view()["hunt"]["eligible"]


def test_the_over_level_reduction_applies_to_a_hunt(played):
    world, content, p = played
    td.easy(content)
    rep = depths.hunt_rep(world, content, p)
    p.level = 1
    low = wild.fight_xp(content, p, [rep], 1.0)
    p.level = 12
    high = wild.fight_xp(content, p, [rep], 1.0)
    assert 0 < high < low * 0.5   # a level 12 gets far less from a level 1 foe (kill_xp's gap rule)
    td.strong(p, 12)
    xp0 = p.xp
    hunt()
    r = p.depths["hunt_result"]
    assert r["outcome"] == "won" and r["xp"] == pytest.approx(high, abs=0.01)


def test_a_lost_hunt_is_a_fall_like_any_fight(played):
    world, content, p = played
    content.config["depths"]["hunt"]["pace"]["F"] = 60.0   # a foe a level 1 body cannot beat
    hunt()
    assert p.depths["hunt_result"]["outcome"] == "fell"
    assert p.fall and p.fall["kind"] == "dungeon" and "hunt" in p.fall["cause"]
    assert p.depths["hunt_result"]["biomass"] == 0.0


def test_a_hunt_is_refused_when_busy_too_hurt_or_asleep_and_costs_only_time(played):
    world, content, p = played
    p.hp = 2.0
    with pytest.raises(ValueError, match="too hurt"):
        session.queue_depths(PLAYER, "hunt")
    p.hp = -1.0
    p.asleep_until = world.cycle + 30
    with pytest.raises(ValueError, match="asleep"):
        session.queue_depths(PLAYER, "hunt")
    p.asleep_until = -1
    assert depths.hunt_refusal(world, content, p) == ""
    assert depths.can_enter(world, content, p, "hunt") == ""   # unlimited, no cost: nothing in the state counts them


def test_both_actions_are_logged_intents_and_replay_the_same(played):
    world, content, p = played
    td.easy(content)
    td.strong(p, 3)
    session.queue_depths(PLAYER, "hunt")
    intent = session._state["enters"][PLAYER]
    assert intent.kind == "enter" and intent.payload == {"depths": "hunt"}
    session._state["enters"].pop(PLAYER)
    first = hunt()
    a = (world.cycle, p.depths["hunt_result"]["foe"], p.depths["hunt_result"]["xp"], round(p.biomass, 4), round(p.hp if p.hp >= 0 else 99, 3))
    p.depths.update(floor=1, deepest=1, wardens=["F"])
    session.queue_depths(PLAYER, "travel", "F")
    assert session._state["enters"][PLAYER].payload == {"depths": "travel", "to": "F"}
    session._state["characters"].clear()
    world, content, p = _start()
    td.easy(content)
    td.strong(p, 3)
    hunt()
    b = (world.cycle, p.depths["hunt_result"]["foe"], p.depths["hunt_result"]["xp"], round(p.biomass, 4), round(p.hp if p.hp >= 0 else 99, 3))
    assert a == b
