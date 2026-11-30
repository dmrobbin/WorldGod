from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.factions import faction_in_need
from worldgod.goddess import _bless, bond, buff_ok, cooperation
from worldgod.goddess import _run_trials, buff_holder
from worldgod.model import Decision, Candidate
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def crown_in_ashford(world):
    """A Crown person holding Ashford: the order faction that raises shrines there."""
    return next(n for n in world.npcs.values() if n.faction == "crown" and n.region == "ashford")


def fresh(content):
    world = build_world(content, "trials-test")
    for g in world.goddesses.values():
        g.power = 0
    return world


def record(world, npc_id, tags, cycle=1):
    """Give a person one recorded choice with the given tags."""
    world.decisions.append(Decision(
        cycle=cycle, npc_id=npc_id, threshold=0.2,
        candidates=[], chosen=Candidate("x", None, eligible=True, score=1.0),
        chosen_tags=list(tags),
    ))


def test_cooperation_reads_recent_choices_for_and_against_a_side(content):
    world = fresh(content)
    record(world, "edda", ["order"])
    record(world, "edda", ["order"])
    assert cooperation(world, world.npcs["edda"], "order") == pytest.approx(1.0)
    record(world, "edda", ["chaos"])
    record(world, "edda", ["chaos"])
    record(world, "edda", ["chaos"])
    assert cooperation(world, world.npcs["edda"], "order") < 0


def test_a_blessing_prefers_the_most_cooperative_member(content):
    from worldgod.goddess import _champion_from
    world = fresh(content)
    crown = world.factions["crown"]
    record(world, "edda", ["chaos"])
    record(world, "osric", ["order"])
    picked = _champion_from(world, crown, set(), "order")
    assert picked is not None and picked.id == "osric"


def test_an_uncooperative_champion_is_put_through_a_trial(content):
    world = fresh(content)
    world.goddesses["order"].power = 100
    world.npcs["edda"].power = 50
    _bless(world, world.goddesses["order"], world.npcs["edda"], "order", "minor", content.config["goddesses"], 1)
    for _ in range(5):
        record(world, "edda", ["chaos"])
    _run_trials(world, content, world.goddesses["order"], 2)
    champ = next(c for c in world.champions if c.npc_id == "edda")
    assert champ.ordeal_end == 2 + content.config["goddesses"]["ordeal_duration"]


def test_surviving_a_trial_moves_the_champion_toward_her_cause(content):
    world = fresh(content)
    world.goddesses["order"].power = 100
    world.npcs["edda"].power = 500
    _bless(world, world.goddesses["order"], world.npcs["edda"], "order", "minor", content.config["goddesses"], 1)
    for _ in range(5):
        record(world, "edda", ["chaos"])
    world.champions[-1].ordeal_end = 5
    before = world.npcs["edda"].order_affinity
    _run_trials(world, content, world.goddesses["order"], 5)
    assert world.npcs["edda"].order_affinity == pytest.approx(before + content.config["goddesses"]["convert_step"])
    assert world.champions[-1].ordeal_end == -1


def test_a_faction_serves_only_one_goddess_at_a_time(content):
    world = fresh(content)
    crown = world.factions["crown"]
    assert buff_ok(world, crown, "order")
    world.goddesses["chaos"].favoured = ["crown"]   # chaos already buffs the Crown
    assert not buff_ok(world, crown, "order")
    assert buff_holder(world, "crown") == "chaos"


def test_a_goddess_gives_more_to_a_faction_with_more_of_her_temples(content):
    world = fresh(content)
    base = bond(world, "order", "crown")
    world.temples["extra"] = type(world.temples["capital_shrine"])(id="extra", region="capital", goddess="order")
    assert bond(world, "order", "crown") > base


def test_a_temple_is_raised_only_when_the_faction_is_in_need(content):
    world = fresh(content)
    crown_in_ashford(world).wealth = 10
    action = content.actions["raise_temple"]
    world.pressure.score = world.factions["crown"].desired_score   # the Crown is content
    world.temples.clear()
    if not faction_in_need(world, world.factions["crown"]):
        assert requirements_met(action, crown_in_ashford(world), world) == "no need for it yet"
    world.pressure.score = -100                                   # the Crown is out of tolerance
    assert requirements_met(action, crown_in_ashford(world), world) is None


def test_a_destroyed_shrine_can_be_rebuilt_when_the_need_is_there(content):
    world = fresh(content)
    crown_in_ashford(world).wealth = 10
    world.temples.clear()
    world.pressure.score = -100
    apply_effects(content.actions["raise_temple"], crown_in_ashford(world), None, world,
                  __import__("random").Random(0))
    assert any(t.region == "ashford" for t in world.temples.values())
