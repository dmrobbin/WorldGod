"""How often a CPU person decides (commitments.py): a staggered beat of their own in the 12-beat window, and a commitment that lasts until its
time is up or an interrupt ends it. A committed person repeats their action without scoring the options again, so what the action earns still
accrues once a window, as it did."""
import copy
from pathlib import Path

import pytest

from worldgod import commitments, cycle
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    commitments.STATS.clear()
    return build_world(content, "commit")


def _cpu(world, n=1):
    people = [p for p in sorted(world.npcs.values(), key=lambda p: p.id) if not p.controlled_by and "wild" not in p.tags]
    return people[0] if n == 1 else people[:n]


def test_everyone_has_a_beat_of_their_own_and_it_is_the_same_every_time(world, content):
    offsets = [commitments.offset(world, content, p) for p in world.npcs.values()]
    assert set(offsets) == set(range(12)), "the 12 beats of the window are all used"
    counts = [offsets.count(o) for o in range(12)]
    assert max(counts) < 2.5 * len(offsets) / 12, "and none carries the lot"
    again = build_world(content, "commit")
    assert [commitments.offset(again, content, again.npcs[p.id]) for p in world.npcs.values()] == offsets
    other = build_world(content, "another")
    assert [commitments.offset(other, content, other.npcs[i]) for i in list(world.npcs)[:50]] != offsets[:50]


def test_with_stagger_off_everyone_acts_on_the_one_beat(content):
    quiet = copy.deepcopy(content)
    quiet.config["npc"]["commit"]["stagger"] = False
    w = build_world(quiet, "commit")
    assert {commitments.offset(w, quiet, p) for p in w.npcs.values()} == {0}


def test_a_person_is_scored_only_on_their_own_beat_and_never_while_committed(world, content, monkeypatch):
    scored = []
    real = cycle.choose_action

    def spy(npc, w, c, rng):
        scored.append((w.cycle, npc.id, bool(npc.commit and w.cycle < npc.commit["until"])))
        return real(npc, w, c, rng)

    monkeypatch.setattr(cycle, "choose_action", spy)
    for _ in range(60):
        cycle.run_cycle(world, content, [])
    assert scored
    for beat, pid, committed in scored:
        assert (beat - commitments.offset(world, content, world.npcs[pid] if pid in world.npcs else world.dead[pid])) % 12 == 0
        assert not committed, "scored while committed"
    beats = {b for b, _, _ in scored}
    assert len(beats) > 6, "decisions are spread over the beats, not all on one in twelve"


def test_a_committed_person_repeats_their_action_once_a_window_without_deciding(world, content, monkeypatch):
    for _ in range(40):
        cycle.run_cycle(world, content, [])
    committed = [p for p in world.npcs.values() if p.commit and p.commit["action"] and p.commit["until"] - world.cycle > 24 and not p.away]
    assert committed, "after a few windows some are committed"
    scored = []
    real = cycle.choose_action
    monkeypatch.setattr(cycle, "choose_action", lambda npc, w, c, rng: scored.append(npc.id) or real(npc, w, c, rng))
    watch = {p.id: p.commit["action"] for p in committed[:20]}
    commitments.STATS.clear()
    start = world.cycle
    for _ in range(12):
        cycle.run_cycle(world, content, [])
    assert not set(scored) & {pid for pid in watch if pid in world.npcs and world.npcs[pid].commit}, "none of them was scored again"
    assert commitments.STATS["repeated"] >= 1


def test_how_long_a_choice_commits_for(content):
    d = lambda a: commitments.duration(content, a)
    assert d("hunt_wild") == content.config["time"]["durations"]["hunt_wild"]      # the action's own beats where it has them
    assert d("learn_class") == content.config["time"]["durations"]["learn_class"]
    assert d("work") == content.config["time"]["durations"]["work"]
    assert d("farm_fields") == content.config["npc"]["commit"]["groups"]["work"]   # else its group's
    assert d("collect_taxes") == content.config["npc"]["commit"]["groups"]["realm"]
    assert d("trade_grain") == 0                                                   # an instant transaction does not commit
    assert d("sword_strike") == 0 and d("spread") == 0                             # a fight, or a contest for a region, is scored each time


def test_a_choice_no_longer_than_the_window_commits_to_nothing(world, content):
    npc = _cpu(world)
    commitments.commit(world, content, npc, "rest_open", None, 100)   # ten beats
    assert npc.commit is None
    commitments.commit(world, content, npc, "farm_fields", None, 100)
    assert npc.commit == {"action": "farm_fields", "target": None, "until": 100 + content.config["npc"]["commit"]["groups"]["work"]}
    commitments.commit(world, content, npc, None, None, 100)           # nothing to do: a short idle
    assert npc.commit == {"action": "", "target": None, "until": 100 + content.config["npc"]["commit"]["idle"]}


def _committed(world, content, npc, beat=0):
    commitments.commit(world, content, npc, "farm_fields", None, beat)
    assert npc.commit
    return npc


def test_an_interrupt_ends_the_commitment_and_is_counted(world, content):
    npc = _committed(world, content, _cpu(world))
    commitments.interrupt(npc, "attacked")
    assert npc.commit is None and commitments.STATS["interrupt:attacked"] == 1
    commitments.interrupt(npc, "attacked")     # nothing to end: not counted twice
    assert commitments.STATS["interrupt:attacked"] == 1


def test_the_daily_check_stops_the_unpaid_and_the_broke(world, content):
    a, b, c = _cpu(world, 3)
    for p in (a, b, c):
        _committed(world, content, p)
        p.wealth = 100.0
    world.refusing = {a.id}
    b.wealth = 0.0
    commitments.daily_check(world, content)
    assert a.commit is None and b.commit is None and c.commit
    assert commitments.STATS["interrupt:unpaid"] == 1 and commitments.STATS["interrupt:broke"] == 1


def test_the_weekly_check_stops_the_hungry(world, content):
    a, b = _cpu(world, 2)
    _committed(world, content, a), _committed(world, content, b)
    world.unfed = {a.id}
    commitments.weekly_check(world, content)
    assert a.commit is None and b.commit


def test_a_new_order_stops_the_members_of_the_faction(world, content):
    from worldgod.factions import decide_orders
    member = next(p for p in sorted(world.npcs.values(), key=lambda p: p.id) if p.faction and not p.controlled_by and "wild" not in p.tags)
    _committed(world, content, member)
    faction = world.factions[member.faction]
    faction.order_name = "an_order_that_is_not_the_next_one"
    decide_orders(world, content, 1)
    assert member.commit is None and commitments.STATS["interrupt:order"] >= 1


def test_a_blow_to_a_person_stops_what_they_were_doing(world, content):
    import random
    from worldgod import rules
    attacker, victim = _cpu(world, 2)
    _committed(world, content, victim)
    action = content.actions["lash"] if "lash" in content.actions else next(a for a in content.actions.values() if "target_power" in (a.get("effects") or {}))
    effects = action.get("effects", {})
    assert "ability_hit" in effects or "target_power" in effects
    if "ability_hit" in effects:
        victim.hp, victim.region, attacker.region = -1.0, attacker.region, attacker.region
    rules.apply_effects(action, attacker, victim.id, world, random.Random(1))
    assert victim.commit is None


def test_going_into_a_dungeon_or_changing_class_stops_it(world, content):
    from worldgod.progression import change_class
    npc = _committed(world, content, next(p for p in sorted(world.npcs.values(), key=lambda p: p.id) if p.cls == "villager"))
    change_class(world, content, npc, "swordsman", 1)
    assert npc.commit is None and commitments.STATS["interrupt:class"] == 1


def test_with_commitments_off_everyone_is_scored_on_the_one_beat(content, monkeypatch):
    plain = copy.deepcopy(content)
    plain.config["npc"]["commit"]["enabled"] = False
    w = build_world(plain, "commit")
    scored = []
    real = cycle.choose_action
    monkeypatch.setattr(cycle, "choose_action", lambda npc, world, c, rng: scored.append(world.cycle) or real(npc, world, c, rng))
    for _ in range(24):
        cycle.run_cycle(w, plain, [])
    assert set(scored) == {12, 24}
