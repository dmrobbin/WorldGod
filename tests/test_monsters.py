from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.factions import choose_order
from worldgod.report import render_report, turning_points

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="monsters"):
    return build_world(content, seed)


def brood_in_crown_land(world):
    """A brood creature inside Crown territory: the enemy the Crown hunts."""
    creature = world.npcs["vael"]
    creature.region = "ashford"
    return creature


def test_human_kingdoms_hunt_when_the_enemy_is_in_their_territory(content):
    world = fresh(content)
    brood_in_crown_land(world)
    assert choose_order(world, world.factions["crown"], content) == "hunt"


def test_a_holy_hunt_wounds_the_brood_creature_in_crown_land(content):
    import random
    from worldgod.rules import apply_effects
    world = fresh(content, "hunt-effect")
    creature = brood_in_crown_land(world)
    before = creature.power
    apply_effects(content.actions["holy_hunt"], world.npcs["aldren"], creature.id, world, random.Random(0))
    assert creature.power < before

def test_the_crown_has_a_defence_against_the_brood(content):
    hunts = {"crown": "holy_hunt"}
    for fid, action in hunts.items():
        assert action in content.world["factions"][fid]["actions"]
        assert "hunt" in content.actions[action]["tags"]


def test_no_one_grows_beyond_the_power_cap(content):
    world = fresh(content, "cap")
    for _ in range(60):
        run_cycle(world, content, [])
    cap = content.config["balance"]["power_cap"]
    for npc in world.npcs.values():
        blessings = sum(c.boost for c in world.champions if c.npc_id == npc.id)
        assert npc.power <= npc.base_power * cap + blessings + 1e-6, npc.name  # blessings lift the cap


def test_turning_points_finds_peaks_and_troughs():
    points = [(0, 1), (1, 3), (2, 5), (3, 2), (4, 1), (5, 4)]
    assert turning_points(points) == [2, 4]


def test_report_numbers_turning_points_and_names_their_cause(content):
    world = fresh(content, "report-turns")
    for _ in range(12):
        run_cycle(world, content, [])
    html = render_report(world, content)
    assert "Turning points" in html
    assert 'class="marknum"' in html
    assert "Largest cause:" in html


def test_every_change_to_the_realm_is_recorded_with_a_cause(content):
    world = fresh(content, "ledger")
    for _ in range(5):
        run_cycle(world, content, [])
    sources = {e.source for e in world.ledger if e.metric == "score"}
    assert "drift toward equilibrium" in sources
    assert any(s.startswith("The Crown") for s in sources)
