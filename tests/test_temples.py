from pathlib import Path

import pytest

from worldgod.character import experience_for
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.goddess import _bless, assess, goddess_by_alignment
from worldgod.raids import spawn_and_expire
from worldgod.report import render_report
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}  # these tests are about the shrines's own rules, with people placed by region; where a CPU must stand is tests/test_cpu_scope_kinds.py
    return c


def fresh(content, seed="temple-test"):
    world = build_world(content, seed)
    for g in world.goddesses.values():
        g.power = 0
    return world


def crown_in_ashford(world):
    """A Crown person holding Ashford: the order faction that raises shrines there."""
    return next(n for n in world.npcs.values() if n.faction == "crown" and n.region == "ashford")


def chaos_champion(world):
    """A brood creature brought into the capital, where the order shrine stands."""
    person = world.npcs["vael"]
    person.region = "capital"
    return person


def test_a_goddess_with_no_temples_gains_only_her_base(content):
    world = fresh(content)
    world.temples.clear()
    assess(world, content, 1)
    order = [r for r in world.goddess_log if r.goddess == "order"][-1]
    assert order.gained == pytest.approx(content.config["goddesses"]["base_gain"])


def test_temples_are_her_power_base(content):
    world = fresh(content)
    world.temples.clear()
    assess(world, content, 1)
    before = [r for r in world.goddess_log if r.goddess == "order"][-1].gained
    from worldgod.model import Temple
    world.temples["extra"] = Temple(id="extra", region="ashford", goddess="order")
    world.goddesses["order"].power = 0
    assess(world, content, 2)
    after = [r for r in world.goddess_log if r.goddess == "order"][-1].gained
    assert after > before


def test_a_faction_raises_a_shrine_where_it_holds_ground(content):
    world = fresh(content)
    crown_in_ashford(world).wealth = 10
    action = content.actions["raise_temple"]
    # The Crown holds Ashford and its desires point to order, so it raises an order shrine there.
    assert requirements_met(action, crown_in_ashford(world), world) is None
    apply_effects(action, crown_in_ashford(world), None, world, __import__("random").Random(0))
    assert any(t.region == "ashford" and t.goddess == "order" for t in world.temples.values())


def test_a_second_shrine_to_the_same_goddess_in_one_region_is_refused(content):
    world = fresh(content)
    crown_in_ashford(world).wealth = 10
    action = content.actions["raise_temple"]
    apply_effects(action, crown_in_ashford(world), None, world, __import__("random").Random(0))
    assert requirements_met(action, crown_in_ashford(world), world) == "a shrine to her already stands here"


def test_a_blessed_champion_can_desecrate_a_rival_shrine(content):
    world = fresh(content)
    sevrin = chaos_champion(world)
    world.goddesses["chaos"].power = 500
    _bless(world, world.goddesses["chaos"], sevrin, "chaos", "minor", content.config["goddesses"], 1)
    action = content.actions["desecrate_temple"]
    assert requirements_met(action, sevrin, world, "capital_shrine") is None  # order's shrine, same region
    before = world.temples["capital_shrine"].condition
    apply_effects(action, sevrin, "capital_shrine", world, __import__("random").Random(0))
    assert world.temples["capital_shrine"].condition == pytest.approx(before - content.config["goddesses"]["temple_damage"])


def test_a_champion_cannot_desecrate_her_own_goddesss_shrine(content):
    world = fresh(content)
    sevrin = chaos_champion(world)
    world.goddesses["chaos"].power = 500
    _bless(world, world.goddesses["chaos"], sevrin, "chaos", "minor", content.config["goddesses"], 1)
    world.temples["own"] = type(world.temples["capital_shrine"])(id="own", region="capital", goddess="chaos")
    assert requirements_met(content.actions["desecrate_temple"], sevrin, world, "own") == "her own shrine"


def test_a_shrine_falls_when_worn_down(content):
    world = fresh(content)
    world.temples["capital_shrine"].condition = 30
    apply_effects(content.actions["desecrate_temple"], chaos_champion(world), "capital_shrine", world,
                  __import__("random").Random(0))
    assert "capital_shrine" not in world.temples


def test_unblessed_people_do_not_get_the_desecration_action(content):
    world = fresh(content)
    from worldgod.goddess import champion_actions
    assert champion_actions(world, chaos_champion(world)) == []


def test_raids_come_into_crown_land_and_scatter_after_their_lifespan(content):
    content.config["raids"]["chance"] = 1.0
    world = fresh(content)
    spawn_and_expire(world, content, 1)
    raiders = [n for n in world.npcs.values() if n.temporary]
    assert raiders and all(world.regions[r.region].owner == "crown" for r in raiders)
    for n in range(2, 2 + content.config["raids"]["lifespan"] + 1):
        content.config["raids"]["chance"] = 0.0
        spawn_and_expire(world, content, n)
    assert not [n for n in world.npcs.values() if n.temporary]
    assert any(n.temporary for n in world.scattered.values())


def test_driving_off_raiders_is_dangerous_work_worth_experience(content):
    world = fresh(content)
    guard = world.npcs["edda"]
    repel = content.actions["repel_raiders"]
    routine = experience_for(world, content, guard, {"tags": ["order"], "threat": "low"})
    assert experience_for(world, content, guard, repel) > 10 * routine


def test_run_with_raids_and_temples_stays_consistent(content):
    world = build_world(content, "temples-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]


def test_report_shows_the_goddess_effect_and_shrines(content):
    world = fresh(content)
    _bless(world, world.goddesses["order"], world.npcs["edda"], "order", "minor", content.config["goddesses"], 1)
    run_cycle(world, content, [])
    html = render_report(world, content)
    assert 'id="goddess-effect"' in html and "Shrines" in html
