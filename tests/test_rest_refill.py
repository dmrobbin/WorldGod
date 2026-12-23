"""Rest until the floors refill (docs/LABYRINTHS.md, L5a): the button in the Depths' rest area, its rule (a floor with something cleared), the time it lands at, the healing the rest rules give over
the span, the floor rebuilt, the logged intent and its replay."""
from pathlib import Path

import pytest

from worldgod import depths, schedule, session, sleeping
from worldgod.healing import wounds
from worldgod.mana import pool

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "worldgod" / "player"
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"


def _start(seed="refill-tests"):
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


def wait_until(cycle, p=None):
    """Run the world on (a skip a chunk at a time) until `cycle`."""
    world, _ = session.current()
    while world.cycle < cycle:
        session.skip(PLAYER, until={"beats": min(40, cycle - world.cycle)})


def rest_through(p, limit=40):
    session.skip(PLAYER, until={"beats": 1})   # the bed is made on the next beat
    assert p.shift, "the rest did not begin"
    for _ in range(limit):
        if not p.shift:
            return
        session.skip(PLAYER, until={"beats": 40})
    raise AssertionError("never finished resting")


def test_a_fresh_floor_has_nothing_to_wait_for_so_the_button_is_off_and_says_why(played):
    world, content, p = played
    a = view()["actions"]["rest_refill"]
    assert not a["eligible"] and a["reason"] == "Today's floor is still fresh"
    assert a["label"].startswith("Rest ") and "until the floors refill (00:00)" in a["label"]
    with pytest.raises(ValueError, match="still fresh"):
        session.queue_sleep(PLAYER, "depths", rest_until="refill")


def test_a_floor_with_a_cleared_room_offers_the_rest_with_how_long_it_takes(played):
    world, content, p = played
    p.depths["cleared"] = [1]
    a = view()["actions"]["rest_refill"]
    left = (world.cycle // schedule.day_beats(content) + 1) * schedule.day_beats(content) - world.cycle
    assert a["eligible"] and a["beats"] == left
    from worldgod import costs
    assert a["label"] == f"Rest {costs.duration_label(left, content)} until the floors refill (00:00)" and a["wait"] == costs.duration_label(left, content)


def test_the_rest_ends_exactly_at_the_refill_and_the_floor_is_new(played):
    world, content, p = played
    day = depths.today(world, content)
    p.depths["cleared"] = [1, 2]
    p.depths["floor_cleared"] = True
    session.queue_sleep(PLAYER, "depths", rest_until="refill")
    rest_through(p)
    assert world.cycle == (day + 1) * schedule.day_beats(content)   # on the dot: 00:00 of the new day
    assert p.asleep_until < 0 and not p.shift   # a rest, not a sleep
    v = view()
    assert p.depths["day"] == day + 1 and p.depths["cleared"] == [] and not p.depths["floor_cleared"]
    assert v["today"]["cleared"] == 0 and v["today"]["left"] == v["today"]["rooms"]
    assert not v["actions"]["rest_refill"]["eligible"] and v["actions"]["floor"]["eligible"]   # the new floor is fresh and can be entered


def test_it_heals_by_the_rest_rules_over_the_span_and_never_past_full(played):
    world, content, p = played
    cfg = sleeping.rest_hour(content)
    # two hours before the refill: half of the hour-share a quarter an hour gives, twice
    from worldgod import costs
    hour = costs.beats_of(content, "rest_open")
    boundary = (depths.today(world, content) + 1) * schedule.day_beats(content)
    wait_until(boundary - 2 * hour)
    p.depths["cleared"] = [1]
    _, most = wounds(world, p)
    p.hp = most * 0.1
    full = pool(world, p)
    p.mp = 0.0
    hp0 = wounds(world, p)[0]
    session.queue_sleep(PLAYER, "depths", rest_until="refill")
    session.skip(PLAYER, until={"beats": 1})
    start = world.cycle   # the bed is made on the next beat: the rest is what is left of the day from there
    hours = (boundary - start) / hour
    assert p.shift["kind"] == "rest" and p.shift["until"] == boundary
    assert p.shift["heal"] == pytest.approx(cfg["heal"] * hours) and p.shift["mana"] == pytest.approx(cfg["mana"] * hours)   # a quarter an hour, as every rest in the rest area
    rest_through(p)
    hp, most = wounds(world, p)
    # the rest's own share comes on top of what hurt people recover each cycle anyway (combat.recover_wounds), so the result is at least the rest's share
    assert hp >= hp0 + cfg["heal"] * hours * most - 1e-6 and hp <= most
    assert p.mp >= full * cfg["mana"] * hours - 1e-6
    # a long wait: a day's rest is more than full, and full is where it stops
    day = depths.today(world, content)
    p.depths["cleared"] = [1]
    p.hp = most * 0.05
    session.queue_sleep(PLAYER, "depths", rest_until="refill")
    rest_through(p)
    hp, most = wounds(world, p)
    assert hp == most and p.mp == pytest.approx(full) and world.cycle == (day + 1) * schedule.day_beats(content)


def test_it_is_refused_while_busy_or_asleep_or_outside_the_depths(played):
    world, content, p = played
    p.depths["cleared"] = [1]
    session.queue_sleep(PLAYER, "depths")
    session.skip(PLAYER, until={"beats": 2})
    assert p.asleep_until >= 0
    assert "asleep" in depths.refill_rest_refusal(world, content, p, world.cycle + 1)
    assert not view()["actions"]["rest_refill"]["eligible"] and view()["actions"]["rest_refill"]["reason"] == "You are asleep"
    with pytest.raises(ValueError):
        session.queue_sleep(PLAYER, "inn", rest_until="refill")
    p.asleep_until = -1
    assert depths.refill_rest_refusal(world, content, p, world.cycle + 1) == ""
    p.depths = {}
    assert depths.refill_rest_refusal(world, content, p, world.cycle + 1) == "you are not in the Depths"


def test_exactly_at_refill_time_the_floor_is_fresh_and_the_button_is_off(played):
    world, content, p = played
    boundary = (depths.today(world, content) + 1) * schedule.day_beats(content)
    wait_until(boundary - 1)
    p.depths["cleared"] = [1]
    assert view()["actions"]["rest_refill"]["eligible"]
    wait_until(boundary)
    a = view()["actions"]["rest_refill"]
    assert world.cycle == boundary and not a["eligible"] and a["reason"] == "Today's floor is still fresh"
    assert p.depths["cleared"] == []


def test_the_rest_is_an_intent_in_the_log_and_a_replay_lands_in_the_same_place(played):
    world, content, p = played
    p.depths["cleared"] = [1]
    session.queue_sleep(PLAYER, "depths", rest_until="refill")
    intent = session._state["moves"][PLAYER]
    assert intent.kind == "sleep" and intent.payload == {"at": "depths", "rest_until": "refill"}
    p.hp = 3.0
    rest_through(p)
    first = (world.cycle, round(p.hp, 6), round(p.mp, 6), list(p.depths["cleared"]), p.depths["day"])
    session._state["characters"].clear()
    world, content, p = _start()
    p.depths["cleared"] = [1]
    p.hp = 3.0
    session.queue_sleep(PLAYER, "depths", rest_until="refill")
    rest_through(p)
    assert (world.cycle, round(p.hp, 6), round(p.mp, 6), list(p.depths["cleared"]), p.depths["day"]) == first


def test_rest_until_refill_cannot_be_mixed_with_evolving_and_the_other_buttons_stay(played):
    world, content, p = played
    p.depths["cleared"] = [1]
    with pytest.raises(ValueError):
        session.queue_sleep(PLAYER, "depths", {"to": "red_slime/red_slime", "picks": []}, rest_until="refill")
    js = (PAGE / "screen_depths.js").read_text(encoding="utf-8")
    for token in ("Rest an hour", "data-dp-rest", "data-dp-sleep", "data-dp-refill", "rest_until: 'refill'"):
        assert token in js, token
    assert "/api/player/sleep" in (ROOT / "src" / "worldgod" / "studio.py").read_text(encoding="utf-8") and 'body.get("rest_until")' in (ROOT / "src" / "worldgod" / "studio.py").read_text(encoding="utf-8")
