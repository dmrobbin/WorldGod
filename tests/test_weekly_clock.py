"""The weekly clock (time.clocks.weekly_every: 1680, seven days) and what moved onto it and onto the daily tick.

Weekly: food, eating and famine, rent and tax (seven days' worth at once), faction orders and diplomacy, relations drifting to neutral.
Daily (the slow tick): monster evolution, guild adventures, and taking the fallen out of the world (a person at the death threshold cannot act or
earn experience in between)."""
import copy
from pathlib import Path

import pytest

from worldgod import cycle, economy, treasury
from worldgod.content import build_world, load_content
from worldgod.schedule import Due, due_clocks, week_days

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "weekly")


def _beat(world, content, beat):
    """The clocks that are due on a beat, whatever the world's beat counter says."""
    world.cycle = beat - 1
    return due_clocks_at(world, content, beat)


def due_clocks_at(world, content, beat):
    world.cycle = beat
    try:
        return due_clocks(world, content)
    finally:
        world.cycle = beat - 1


def test_the_weekly_clock_is_seven_days_of_slow_ticks(content):
    clocks = content.config["time"]["clocks"]
    assert clocks["weekly_every"] == 1680 == 7 * clocks["slow_every"]
    assert week_days(content) == 7


def test_each_clock_falls_when_it_should(world, content):
    due = lambda beat: due_clocks_at(world, content, beat)
    assert due(12) == Due(action=True, slow=False, strategic=False, weekly=False)
    assert due(240) == Due(action=True, slow=True, strategic=False, weekly=False)
    assert due(720) == Due(action=True, slow=True, strategic=True, weekly=False)
    assert due(1680) == Due(action=True, slow=True, strategic=False, weekly=True)
    assert due(5040) == Due(action=True, slow=True, strategic=True, weekly=True)
    assert not due(1679).weekly and not due(1681).weekly


def _spy_on(monkeypatch, names):
    calls = []
    for name in names:
        real = getattr(cycle, name)

        def make(name, real):
            def spy(*args, **kwargs):
                calls.append((name, args[2:]))
                return real(*args, **kwargs)
            return spy

        monkeypatch.setattr(cycle, name, make(name, real))
    return calls


WEEKLY = ["produce_and_eat", "living_costs", "decide_orders", "run_diplomacy", "decay_relations"]


def test_the_weekly_systems_run_on_the_weekly_beat_and_no_other(world, content, monkeypatch):
    calls = _spy_on(monkeypatch, WEEKLY)
    for beat in (12, 240, 720):  # an action tick, a day, a strategic tick: none is a week
        world.cycle = beat - 1
        cycle.run_cycle(world, content, [])
    assert calls == []
    world.cycle = 1679
    cycle.run_cycle(world, content, [])
    assert sorted(name for name, _ in calls) == sorted(WEEKLY)
    assert dict(calls)["produce_and_eat"][-1] == 7.0 and dict(calls)["living_costs"][-1] == 7.0  # a week's worth, in one go


def test_orders_and_diplomacy_are_off_the_strategic_beat_but_the_dungeon_god_is_not(world, content, monkeypatch):
    calls = _spy_on(monkeypatch, ["decide_orders", "run_diplomacy", "god_acts", "spread_rumours", "goddess_assess"])
    world.cycle = 719
    cycle.run_cycle(world, content, [])
    assert sorted(name for name, _ in calls) == ["god_acts", "goddess_assess", "spread_rumours"]


def test_guild_adventures_and_deaths_are_daily_not_every_action_tick(world, content, monkeypatch):
    calls = _spy_on(monkeypatch, ["adventure", "resolve_deaths"])
    world.cycle = 11
    cycle.run_cycle(world, content, [])
    assert calls == []                      # beat 12: an action tick
    world.cycle = 239
    cycle.run_cycle(world, content, [])     # beat 240: a day
    assert [name for name, _ in calls].count("adventure") == 1 and [name for name, _ in calls].count("resolve_deaths") == 2


def test_monsters_evolve_on_the_daily_tick(world, content, monkeypatch):
    seen = []
    from worldgod import monsters
    real = monsters.evolve_monsters
    monkeypatch.setattr(monsters, "evolve_monsters", lambda *a, **k: seen.append(a[2]) or real(*a, **k))
    world.cycle = 239
    cycle.run_cycle(world, content, [])
    assert seen == [240]                    # beat 240 is not a strategic tick: it used to wait for beat 720


def test_a_week_of_rent_and_tax_is_seven_days_of_each(world, content):
    person = next(p for p in sorted(world.npcs.values(), key=lambda p: p.id)
                  if p.role != "leader" and p.faction is not None and world.factions[p.faction].human and not p.controlled_by)
    cfg = content.config["economy"]
    person.wealth = 100.0
    before = person.wealth
    treasury.living_costs(world, content, 7.0)
    rent = cfg["rent"] * 7
    tax = (before - rent) * cfg["tax_rate"] * 7
    assert person.wealth == pytest.approx(before - rent - tax)


def test_a_days_rent_and_tax_are_what_they_were(world, content):
    person = next(p for p in sorted(world.npcs.values(), key=lambda p: p.id)
                  if p.role != "leader" and p.faction is not None and world.factions[p.faction].human and not p.controlled_by)
    cfg = content.config["economy"]
    person.wealth = 100.0
    treasury.living_costs(world, content)
    assert person.wealth == pytest.approx((100.0 - cfg["rent"]) * (1 - cfg["tax_rate"]))


def test_a_week_of_eating_is_seven_days_of_food_and_spoilage_compounds(world, content, monkeypatch):
    asked = {}
    real = treasury.buy_food
    monkeypatch.setattr(treasury, "buy_food", lambda w, c, per_person, limit: asked.setdefault("per_person", per_person) and real(w, c, per_person, limit))
    region = next(iter(world.regions.values()))
    region.stock["grain"] = 1000.0
    spoilage = content.config["map"]["spoilage"]
    zone_yield = sum(z.yields.get("grain", 0.0) for z in world.zones.values() if z.region == region.id)
    economy.produce_and_eat(world, content, 1, 7.0)
    assert asked["per_person"] == pytest.approx(content.config["map"]["food_per_person"] * 7)
    # the region's grain after a week: spoiled seven times over (compounded), plus seven days' yield, less what was eaten from the pool
    assert region.stock["grain"] <= 1000.0 * (1 - spoilage) ** 7 + zone_yield * 7 * (1 + content.config["map"]["yield_cap"]) + 1e-6


def test_relations_drift_a_week_at_once(world, content):
    from worldgod.relations import decay_relations
    key = next(iter(world.relations))
    world.relations[key] = 40.0
    world.fixed_relations.discard(key)
    d = content.config["relations"]["decay"]
    decay_relations(world, 1 - (1 - d) ** 7)
    assert world.relations[key] == pytest.approx(40.0 * (1 - d) ** 7)


def test_a_person_at_the_death_threshold_does_not_act_or_earn_but_leaves_the_world_with_the_day(world, content):
    cpu = next(p for p in sorted(world.npcs.values(), key=lambda p: p.id)
               if not p.controlled_by and "wild" not in p.tags and p.faction is not None and p.role != "leader")
    cpu.power = content.config["succession"]["death_power"] - 0.01   # below the threshold: a person exactly on it lives
    cpu.xp = 0.0
    world.pending_xp.append((cpu.id, 50.0, "", 1.0))
    world.cycle = 11
    cycle.run_cycle(world, content, [])             # beat 12: an action tick, not a day
    assert cpu.id in world.npcs and cpu.id not in world.dead
    assert cpu.xp == 0.0, "the fallen do not level"
    assert not [d for d in world.decisions if d.npc_id == cpu.id], "and do not decide"
    assert not [e for e in world.events if e.actor == cpu.id and e.kind in ("action", "crime")], "or act"
    world.cycle = 239
    cycle.run_cycle(world, content, [])             # beat 240: the day
    assert cpu.id in world.dead and cpu.id not in world.npcs


def _a_citizen(world):
    return next(p for p in sorted(world.npcs.values(), key=lambda p: p.id)
                if p.role != "leader" and p.faction is not None and world.factions[p.faction].human and not p.controlled_by)


def test_the_days_food_and_rent_are_set_aside_without_making_or_losing_coin(world, content):
    from worldgod.money import total_coin
    person = _a_citizen(world)
    person.wealth = 10.0
    before = total_coin(world)
    treasury.set_aside(world, content)
    cfg = content.config["economy"]
    daily = cfg["food_price"] * content.config["map"]["food_per_person"] + cfg["rent"]
    assert world.larder[person.id] == pytest.approx(daily) and person.wealth == pytest.approx(10.0 - daily)
    assert total_coin(world) == pytest.approx(before)
    treasury.release_larders(world)
    assert world.larder == {} and person.wealth == pytest.approx(10.0)
    assert total_coin(world) == pytest.approx(before)


def test_someone_with_nothing_sets_nothing_aside_and_a_leader_is_not_asked(world, content):
    poor = _a_citizen(world)
    poor.wealth = 0.0
    leader = next(p for p in world.npcs.values() if p.role == "leader" and p.faction in world.factions)
    treasury.set_aside(world, content)
    assert poor.id not in world.larder and leader.id not in world.larder


def test_a_person_who_set_a_weeks_dues_aside_eats_at_the_weekly_tick_whatever_they_spent_in_between(world, content):
    person = _a_citizen(world)
    for _ in range(6):                      # six days of wages and setting aside
        person.wealth = 5.0                 # the day's wage
        treasury.set_aside(world, content)
        person.wealth = 0.0                 # and the rest is spent before the next day
        world.cycle += 1
    treasury.release_larders(world)
    price = content.config["economy"]["food_price"]
    assert person.wealth == pytest.approx(6 * (price + content.config["economy"]["rent"]))
    economy.produce_and_eat(world, content, 1, 7.0)
    assert person.id not in world.unfed
