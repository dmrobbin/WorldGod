"""The dungeon god's schedule and placement: where dungeons go, how strong they are, and how word of them spreads."""
from pathlib import Path

import pytest

from worldgod import dungeon_ops
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.gods import god_acts, spread_rumours
from worldgod.money import total_coin
from worldgod.power import total_power

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="god-test"):
    return build_world(content, seed)


def distance(a, b):
    return abs(a.x - b.x) + abs(a.y - b.y)


def test_the_god_only_makes_dungeons_on_its_schedule(content):
    world = fresh(content)
    interval = content.config["dungeons"]["build_interval"]
    for n in range(1, interval):
        assert god_acts(world, content, n) == []
    assert god_acts(world, content, interval) != []


def test_a_dungeon_is_placed_within_reach_of_a_settlement_and_not_on_one(content):
    world = fresh(content)
    made = god_acts(world, content, content.config["dungeons"]["build_interval"])
    assert made
    settled = [world.zones[s.zone] for s in world.settlements.values()]
    for dungeon in made:
        zone = world.zones[dungeon.zone]
        assert not zone.settlement
        assert min(distance(zone, s) for s in settled) <= content.config["dungeons"]["max_reach"]
        assert zone.dungeon == dungeon.id


def test_the_dungeons_rank_comes_from_the_weights_not_from_the_people_who_can_reach_them(content):
    """T48b: everyone in this age is a rookie, yet the god's dungeons are not all rank F (tests/test_dungeon_ranks.py has the spread)."""
    world = fresh(content)
    content.config["dungeons"]["builds_per_tick"] = 40
    content.config["dungeons"]["max_open"] = 40
    content.config["dungeons"]["rank_weights"] = {r: (1 if r in ("F", "C") else 0) for r in content.config["ranks"]["letters"]}
    made = god_acts(world, content, content.config["dungeons"]["build_interval"])
    assert {d.rank for d in made} == {"F", "C"}


def test_a_god_with_no_one_to_clear_its_dungeons_makes_none(content):
    world = fresh(content)
    for person in world.npcs.values():
        person.cls = "villager"  # no one of the combat caste anywhere
    assert god_acts(world, content, content.config["dungeons"]["build_interval"]) == []


def test_the_god_keeps_no_more_dungeons_open_than_it_is_allowed(content):
    world = fresh(content)
    limit = content.config["dungeons"]["max_open"]
    for k in range(1, 4 * content.config["dungeons"]["build_interval"] + 1):
        god_acts(world, content, content.config["dungeons"]["build_interval"] * k)
    open_now = [d for d in world.dungeons.values() if d.status == "open" and d.god == "dungeon_god"]
    assert len(open_now) <= limit


def test_a_collapsed_dungeon_frees_its_ground(content):
    world = fresh(content)
    made = god_acts(world, content, content.config["dungeons"]["build_interval"])
    dungeon = made[0]
    zone_id = dungeon.zone
    dungeon_ops.collapse(world, dungeon, "test")
    dungeon.status = "collapsed"
    assert world.zones[zone_id].dungeon == ""


def test_word_of_a_dungeon_spreads_one_region_at_a_time(content):
    world = fresh(content)
    made = god_acts(world, content, content.config["dungeons"]["build_interval"])
    dungeon = made[0]
    start = set(dungeon.known)
    spread_rumours(world, content)
    after_one = set(dungeon.known)
    assert start < after_one
    spread_rumours(world, content)
    assert set(dungeon.known) >= after_one


def test_a_full_age_with_the_dungeon_god_keeps_every_ledger(content):
    world = fresh(content, seed="god-age")
    # a cycle is a beat now, and the dungeon god builds on the strategic clock (schedule.py): run until it has come round once
    for _ in range(content.config["time"]["clocks"]["strategic_every"] + 1):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)
    assert total_power(world) == pytest.approx(world.power_minted - world.power_burned)
    assert any(e.kind == "dungeon" for e in world.events)
