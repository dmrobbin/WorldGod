"""T48b (docs/DESIGN_DUNGEONS.md, "Dungeon supply"): the dungeon god draws each dungeon's rank from `dungeons.rank_weights` (lower ranks more common), builds a rank that has gone
`rank_every_days` days unbuilt ahead of the draw, never drops a rank it cannot pay for to a lower one, and a world keeps the record of when each rank was last built."""
import collections
from pathlib import Path

import pytest

from worldgod import dungeon_ops, ranks, saves
from worldgod.content import build_world, load_content, validate_content
from worldgod.gods import due_ranks, god_acts, rank_spend, window_beats
from worldgod.power import income

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def _tick(content):
    """A strategic tick: the beat the god acts on (`build_interval` is only the divisor the god checks the beat against)."""
    return content.config["time"]["clocks"]["strategic_every"]


def _run(world, content, ticks, *, keep=False):
    """The god's ticks, with every dungeon left to expire (its reserve goes back to the god) and the income of a tick. Returns the dungeons made, with the beat."""
    made = []
    for k in range(1, ticks + 1):
        n = k * _tick(content)
        dungeon_ops.expire_due(world, n)
        made += god_acts(world, content, n)
        income(world, "dungeon_god", "tick")
    return made


def test_the_shipped_weights_and_window_pass_the_content_check(content):
    assert validate_content(content) == []
    weights = content.config["dungeons"]["rank_weights"]
    letters = content.config["ranks"]["letters"]
    assert sorted(weights) == sorted(letters)
    assert [weights[r] for r in letters] == sorted((weights[r] for r in letters), reverse=True)   # lower ranks are more common
    assert content.config["dungeons"]["rank_every_days"] == 15


def test_the_content_check_names_a_rank_with_no_weight_and_a_window_too_short_to_hold_every_rank(content):
    content.config["dungeons"]["rank_weights"].pop("A")
    assert any("rank_weights" in p for p in validate_content(content))
    content.config["dungeons"]["rank_weights"]["A"] = 5
    content.config["dungeons"]["rank_every_days"] = 6    # two strategic ticks of five builds: ten dungeons for six ranks is fine...
    assert validate_content(content) == []
    content.config["dungeons"]["rank_every_days"] = 3    # ...but one tick of five cannot give six ranks a dungeon
    assert any("rank_every_days" in p for p in validate_content(content))


def test_the_ranks_are_drawn_by_weight(content):
    world = build_world(content, "ranks-weights")
    god = world.gods["dungeon_god"]
    god.power = 1e9
    cfg = content.config["dungeons"]
    cfg["max_open"] = 10 ** 6
    cfg["rank_every_days"] = 10 ** 4     # (a window that never falls due: this is the draw alone)
    count = collections.Counter()
    for k in range(1, 61):
        made = god_acts(world, content, k * _tick(content))
        count.update(d.rank for d in made)
        for d in made:
            dungeon_ops.collapse(world, d, "test")
            d.status = "collapsed"
    total = sum(count.values())
    weights = cfg["rank_weights"]
    assert total >= 200
    for rank, weight in weights.items():
        assert abs(count[rank] / total - weight / sum(weights.values())) < 0.07, (rank, count)
    assert count["F"] > count["E"] > count["B"] > 0


def test_a_new_worlds_ranks_fall_due_one_tick_apart_from_the_first_tick(content):
    world = build_world(content, "ranks-due")
    n = _tick(content)
    window = window_beats(content)
    letters = ranks.letters(content)
    seen = set()
    for k in range(0, window // n):      # (no rank is built here: the ones due are those that have not been built yet)
        new = set(due_ranks(world, content, n + k * n)) - seen
        assert new and len(new) <= content.config["dungeons"]["builds_per_tick"]
        seen |= new
    assert seen == set(letters)             # every rank has fallen due by the last tick inside the window
    assert set(world.rank_built) == set(letters)


def test_a_rank_that_is_due_is_built_ahead_of_the_draw(content):
    world = build_world(content, "ranks-forced")
    world.gods["dungeon_god"].power = 1e9
    content.config["dungeons"]["rank_weights"] = {r: (1 if r == "F" else 0) for r in ranks.letters(content)}   # the draw can only say F
    n = 10 * _tick(content)
    world.rank_built["B"] = n - window_beats(content) - 1     # B is overdue; the rest were built just now
    for r in ("F", "E", "D", "C", "A"):
        world.rank_built[r] = n
    made = god_acts(world, content, n)
    assert made[0].rank == "B" and world.rank_built["B"] == n
    assert {d.rank for d in made[1:]} == {"F"}


def test_a_rank_the_god_cannot_pay_for_is_not_made_a_lower_rank_and_the_god_saves_for_it(content):
    world = build_world(content, "ranks-poor")
    god = world.gods["dungeon_god"]
    god.power = 2 * rank_spend(content, "E")      # a tick's share of this buys F and E, not the ranks above
    n = 10 * _tick(content)
    for r in ranks.letters(content):
        world.rank_built[r] = n
    world.rank_built["A"] = n - window_beats(content) - 1    # A is overdue
    assert god_acts(world, content, n) == []       # it saves: nothing cheaper is built in its place...
    assert world.rank_built["A"] < n and due_ranks(world, content, n) == ["A"]    # ...and it stays due
    god.power = 1e9
    again = god_acts(world, content, n + _tick(content))
    assert again[0].rank == "A" and again[0].spend == pytest.approx(rank_spend(content, "A"))


def test_a_dungeons_strength_is_the_middle_of_its_ranks_band(content):
    world = build_world(content, "ranks-mid")
    world.gods["dungeon_god"].power = 1e9
    content.config["dungeons"]["builds_per_tick"] = 12
    content.config["dungeons"]["max_open"] = 100
    made = god_acts(world, content, _tick(content))
    for d in made:
        assert d.strength == pytest.approx(ranks.mid_strength(content, d.rank))
        assert d.spend == pytest.approx(rank_spend(content, d.rank))


def test_the_higher_the_rank_the_farther_out_it_lies(content):
    world = build_world(content, "ranks-place")
    world.gods["dungeon_god"].power = 1e9
    cfg = content.config["dungeons"]
    cfg["builds_per_tick"] = 6
    cfg["max_open"] = 100
    cfg["rank_weights"] = {r: 1 for r in ranks.letters(content)}
    for r in ranks.letters(content):
        world.rank_built[r] = 10 ** 9      # none due: the draw makes them
    settled = [world.zones[s.zone] for s in world.settlements.values()]
    far = collections.defaultdict(list)
    for k in range(1, 9):
        for d in god_acts(world, content, k * _tick(content)):
            z = world.zones[d.zone]
            far[d.rank].append(min(abs(z.x - s.x) + abs(z.y - s.y) for s in settled))
            dungeon_ops.collapse(world, d, "test")
            d.status = "collapsed"
    mean = {r: sum(v) / len(v) for r, v in far.items() if v}
    assert mean["F"] <= mean["C"] <= mean["A"] and mean["F"] < mean["A"]


def test_every_rank_has_a_dungeon_in_every_fifteen_days_at_the_shipped_budget(content):
    """Over half a year of ticks, with every dungeon left to expire: no rank goes longer than `rank_every_days` days between builds, from the start to the end."""
    world = build_world(content, "ranks-guarantee")
    ticks = 60
    made = _run(world, content, ticks)
    window = window_beats(content)
    end = ticks * _tick(content)
    for rank in ranks.letters(content):
        times = [0] + sorted(d.created for d in made if d.rank == rank) + [end]
        longest = max(b - a for a, b in zip(times, times[1:]))
        assert longest <= window, (rank, longest)      # (counted from the start of the world, beat 0)
        assert any(d.rank == rank for d in made)
    assert min(world.gods["dungeon_god"].power, 1e9) > 0


def test_the_guarantee_holds_when_the_draw_never_picks_the_high_ranks(content):
    world = build_world(content, "ranks-guarantee-forced")
    content.config["dungeons"]["rank_weights"] = {r: (1 if r == "F" else 1e-9) for r in ranks.letters(content)}
    made = _run(world, content, 40)
    window = window_beats(content)
    for rank in ranks.letters(content):
        times = sorted(d.created for d in made if d.rank == rank)
        assert times, rank
        assert max(b - a for a, b in zip(times, times[1:])) <= window if len(times) > 1 else True
        assert times[0] <= window


def test_the_shipped_god_can_pay_for_the_top_rank_at_the_start_and_through_the_run(content):
    world = build_world(content, "ranks-budget")
    god = world.gods["dungeon_god"]
    cap = content.config["dungeons"]["max_share"]
    assert god.power * cap >= rank_spend(content, "A")
    low = god.power
    for d in _run(world, content, 40):
        pass
    assert god.power * cap >= rank_spend(content, "A")   # (the income and the reserves given back keep it so)


def test_the_record_of_when_each_rank_was_built_is_saved_and_loaded(content, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world = build_world(content, "ranks-save")
    _run(world, content, 1)
    assert world.rank_built
    saves.save(world, "ranks")
    loaded = saves.load("ranks", content)
    assert loaded.world.rank_built == world.rank_built and loaded.migrated_from == saves.FORMAT_VERSION
    after = god_acts(world, content, 2 * _tick(content))
    again = god_acts(loaded.world, content, 2 * _tick(content))   # the loaded world carries on from the record, as the original does
    assert after and [(d.rank, d.zone) for d in again] == [(d.rank, d.zone) for d in after]
    assert loaded.world.rank_built == world.rank_built


def test_an_older_save_gets_the_weights_and_a_record_read_from_its_dungeons(content):
    now = load_content(CONTENT_DIR)
    world = build_world(content, "ranks-migrate")
    made = _run(world, content, 4)
    cfg = world.content.config["dungeons"]
    cfg.pop("rank_weights"); cfg.pop("rank_every_days")
    del world.__dict__["rank_built"]
    world.gods["dungeon_god"].power = 10.0
    saves._adopt_rank_spread(world, now)
    assert cfg["rank_weights"] == now.config["dungeons"]["rank_weights"] and cfg["rank_every_days"] == 15
    for rank in {d.rank for d in made}:
        assert world.rank_built[rank] == max(d.created for d in made if d.rank == rank)
    assert world.gods["dungeon_god"].power == now.world["gods"]["dungeon_god"]["power"]
    assert saves.FORMAT_VERSION >= 22 and 21 in saves.MIGRATIONS
