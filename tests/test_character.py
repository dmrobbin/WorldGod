from pathlib import Path

import pytest

from worldgod.character import STATS, advance, experience_for, grow, xp_cost, xp_to_reach
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from beats import one_stage_per_beat

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="character-test"):
    return build_world(content, seed)


def test_every_stat_starts_at_ten_for_a_new_person(content):
    from worldgod.character import initialise
    from worldgod.model import NPC
    world = fresh(content)
    person = NPC(id="x", name="X", faction=None, region="capital", archetype="king", protected=False)
    initialise(person, content.classes["villager"], world, content, start_level=1)
    assert person.stats == {s: 10.0 for s in STATS}
    assert person.level == 1


def test_experience_cost_grows_each_level(content):
    cfg = content.config["character"]
    costs = [xp_cost(level, cfg) for level in range(1, 30)]
    assert all(b > a for a, b in zip(costs, costs[1:]))
    assert xp_to_reach(1, cfg) == 0


def test_levels_past_the_knee_are_harder_but_not_impossible(content):
    cfg = content.config["character"]
    assert xp_cost(60, cfg) > xp_cost(30, cfg)
    assert xp_to_reach(100, cfg) < 1e12


def test_kings_start_at_level_thirty_with_the_stats_of_thirty_levels(content):
    world = fresh(content)
    king = world.npcs["aldren"]
    assert king.level == 30
    assert king.xp == pytest.approx(xp_to_reach(30, content.config["character"]))
    assert king.stats["CHA"] > king.stats["STR"], "a king's class favours charisma"


def test_stats_never_decrease_when_levelling(content):
    from standins import stand_in
    world = fresh(content)
    sable = stand_in(world, content, "sable", "duelist", "crown", "capital", level=10)
    before = dict(sable.stats)
    sable.xp = xp_to_reach(40, content.config["character"])
    advance(sable, content, world)
    for stat in STATS:
        assert sable.stats[stat] >= before[stat]


def test_growth_follows_the_class_grade(content):
    from worldgod.model import NPC
    cfg = content.config["character"]
    fast = NPC(id="a", name="A", faction=None, region="capital", archetype="king", protected=False)
    slow = NPC(id="b", name="B", faction=None, region="capital", archetype="king", protected=False)
    fast.stats = {s: 10.0 for s in STATS}
    slow.stats = {s: 10.0 for s in STATS}
    import random
    for _ in range(50):
        grow(fast, content.classes["duelist"], random.Random(0), cfg)
        grow(slow, content.classes["duelist"], random.Random(0), cfg)
    assert fast.stats["DEX"] > fast.stats["STR"], "thieves are A grade in DEX and E in STR"


def test_growth_randomness_stays_in_bounds(content):
    from worldgod.model import NPC
    import random
    cfg = content.config["character"]
    person = NPC(id="c", name="C", faction=None, region="capital", archetype="king", protected=False)
    person.stats = {s: 10.0 for s in STATS}
    before = person.stats["CON"]
    cls = content.classes["sentinel"]
    grow(person, cls, random.Random(7), cfg)
    rate = cfg["grade_rate"][cls["grades"]["CON"]]  # sentinel's own CON grade, read from the content
    gained = person.stats["CON"] - before
    assert rate * 0.8 - 1e-9 <= gained <= rate * 1.2 + 1e-9


def test_stats_have_a_ceiling(content):
    from worldgod.model import NPC
    import random
    cfg = content.config["character"]
    person = NPC(id="d", name="D", faction=None, region="capital", archetype="king", protected=False)
    person.stats = {s: 998.9 for s in STATS}
    grow(person, content.classes["blademaster"], random.Random(1), cfg)
    assert max(person.stats.values()) <= cfg["stat_ceiling"]


def test_power_grows_with_level(content):
    world = fresh(content)
    person = world.npcs["edda"]
    low = person.base_power
    person.xp = xp_to_reach(60, content.config["character"])
    advance(person, content, world)
    assert person.base_power > low


def test_a_faction_gains_power_from_its_members_levels(content):
    world = fresh(content)
    before = world.faction_power("crown")
    world.npcs["edda"].xp = xp_to_reach(50, content.config["character"])
    advance(world.npcs["edda"], content, world)
    assert world.faction_power("crown") > before


def test_jobs_earn_more_than_work_outside_the_class(content):
    world = fresh(content)
    blacksmith = world.npcs["brannoc"]
    jobs = content.classes[blacksmith.cls]["jobs"]
    routine = experience_for(world, content, blacksmith, {"tags": [jobs[0]]})
    outside = next(tag for tag in ("knowledge", "hunt", "crime") if tag not in jobs)
    assert routine > experience_for(world, content, blacksmith, {"tags": [outside]})


def test_dangerous_work_survived_earns_more_than_routine_work(content):
    world = fresh(content)
    villager = world.npcs["brannoc"]
    routine = experience_for(world, content, villager, {"tags": ["knowledge"], "threat": "low"})
    dangerous = experience_for(world, content, villager, {"tags": ["raid"], "threat": "high"})
    assert dangerous > routine


def test_a_favoured_act_earns_more_for_a_faithful_person(content):
    world = fresh(content)
    person = world.npcs["edda"]               # faith: order
    order_act = {"tags": ["order"], "threat": "low"}
    chaos_act = {"tags": ["chaos"], "threat": "low"}
    assert experience_for(world, content, person, order_act) > experience_for(world, content, person, chaos_act)


def test_a_blessing_increases_the_faithful_reward(content):
    from worldgod.goddess import _bless
    world = fresh(content)
    person = world.npcs["edda"]
    act = {"tags": ["order"], "threat": "low"}
    before = experience_for(world, content, person, act)
    world.goddesses["order"].power = 500
    _bless(world, world.goddesses["order"], person, "order", "minor", content.config["goddesses"], 1)
    assert experience_for(world, content, person, act) > before


def test_only_survivors_earn_their_experience(content):
    one_stage_per_beat(content)  # deaths and experience run on the action tick; this test needs them on the next beat
    from standins import stand_in
    world = fresh(content)
    person = stand_in(world, content, "sable", "duelist", "crown", "capital", level=10)
    xp_before = person.xp
    person.power = 0           # she falls at the end of this cycle
    world.pending_xp.append((person.id, 50.0, "", 1.0))
    run_cycle(world, content, [])
    assert person.id in world.dead
    assert world.dead[person.id].xp == pytest.approx(xp_before), "the fallen gain no experience"


def test_a_full_age_gives_levels_and_no_invariant_breaks(content):
    world = fresh(content, "levels-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert all(p.level >= 1 for p in world.npcs.values())
