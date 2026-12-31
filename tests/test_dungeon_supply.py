"""T48 (docs/DESIGN_DUNGEONS.md, "Dungeon supply"): the dungeon god makes `dungeons.builds_per_tick` dungeons on each strategic tick, each in a zone of its own, and can afford them;
`max_open` caps how many stand open; an older save gets the keys and the god's raised income and power."""
from pathlib import Path

import pytest

from worldgod import saves
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.gods import god_acts

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def _tick(content):
    return content.config["dungeons"]["build_interval"]


def test_the_god_makes_its_builds_per_tick_in_zones_of_their_own(content):
    world = build_world(content, "supply")
    made = god_acts(world, content, _tick(content))
    assert len(made) == content.config["dungeons"]["builds_per_tick"] == 5
    assert len({d.zone for d in made}) == len(made) and len({d.id for d in made}) == len(made)
    assert all(world.zones[d.zone].dungeon == d.id for d in made)


def test_the_first_dungeon_of_a_tick_is_the_one_a_single_build_would_make(content):
    one = load_content(CONTENT_DIR)
    one.config["dungeons"]["builds_per_tick"] = 1
    a = god_acts(build_world(one, "supply"), one, _tick(one))
    b = god_acts(build_world(content, "supply"), content, _tick(content))
    assert len(a) == 1 and (a[0].id, a[0].zone, a[0].theme, a[0].seed, a[0].spend) == (b[0].id, b[0].zone, b[0].theme, b[0].seed, b[0].spend)


def test_max_open_stops_a_tick_short(content):
    content.config["dungeons"]["max_open"] = 3
    world = build_world(content, "supply")
    made = god_acts(world, content, _tick(content))
    assert len(made) == 3
    later = god_acts(world, content, _tick(content) + 720)   # three are still open: only a rank that has fallen due is built past the cap (T48b: the 15-day guarantee comes before `max_open`)
    assert [d.rank for d in later] == ["E"]


def test_max_open_does_not_hold_back_a_tick_by_default(content):
    assert content.config["dungeons"]["max_open"] >= content.config["dungeons"]["builds_per_tick"]


def test_the_god_can_afford_the_first_tick_and_the_next(content):
    """The starting power pays for a tick's builds, and the income of a tick (with what a cleared dungeon gives back) for the next."""
    from worldgod import dungeon_ops
    from worldgod.power import income
    world = build_world(content, "supply-afford")
    first = god_acts(world, content, _tick(content))
    assert len(first) == 5 and world.gods["dungeon_god"].power >= 0
    for d in first:   # a party clears every one: what it did not pay out goes back to the god
        d.status = "cleared"
        dungeon_ops.collapse(world, d, "test")
    income(world, "dungeon_god", "tick")
    second = god_acts(world, content, 2 * _tick(content))
    assert len(second) == 5 and world.gods["dungeon_god"].power >= 0


def test_an_older_save_gets_the_supply_keys_and_the_raised_god(content):
    now = load_content(CONTENT_DIR)   # (the world's content is its own copy, which the step brings up to this one)
    world = build_world(content, "supply-save")
    cfg = world.content.config["dungeons"]
    cfg.pop("builds_per_tick"); cfg["max_open"] = 3
    god = world.gods["dungeon_god"]
    want = now.world["gods"]["dungeon_god"]
    god.income, god.power = 10.0, 40.0
    minted = world.power_minted
    saves._adopt_dungeon_supply(world, now)
    assert cfg["builds_per_tick"] == now.config["dungeons"]["builds_per_tick"] and cfg["max_open"] == now.config["dungeons"]["max_open"]
    assert god.income == want["income"] and god.power == want["power"]
    assert world.power_minted == pytest.approx(minted + want["power"] - 40.0)
    assert saves.FORMAT_VERSION >= 21 and 20 in saves.MIGRATIONS


def test_a_step_never_lowers_a_richer_god(content):
    world = build_world(content, "supply-rich")
    god = world.gods["dungeon_god"]
    god.income, god.power = 500.0, 9000.0
    saves._adopt_dungeon_supply(world, load_content(CONTENT_DIR))
    assert god.income == 500.0 and god.power == 9000.0
