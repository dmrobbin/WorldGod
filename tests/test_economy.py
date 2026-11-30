from pathlib import Path
import random

import pytest

from worldgod import session
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.economy import FOOD, pooled, produce_and_eat
from worldgod.report import render_report
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="economy-test"):
    return build_world(content, seed)


def test_every_zone_belongs_to_a_region_and_the_map_is_full(content):
    world = fresh(content)
    assert len(world.zones) == content.config["map"]["width"] * content.config["map"]["height"]
    assert all(z.region in world.regions for z in world.zones.values())
    assert sum(len(r.zones) for r in world.regions.values()) == len(world.zones)


def test_terrain_follows_the_region_character(content):
    world = fresh(content)
    ashford = [world.zones[z].terrain for z in world.regions["ashford"].zones]
    assert "hills" in ashford or "mountains" in ashford, "Ashford should be hilly"
    assert any(t in ("mountains", "hills") for t in [world.zones[z].terrain for z in world.regions["thornpass"].zones])


def test_mountains_yield_iron_and_coal(content):
    assert content.config["terrain"]["mountains"]["iron"] > 0
    assert content.config["terrain"]["mountains"]["coal"] > 0


def test_stock_is_produced_each_cycle(content):
    world = fresh(content)
    before = pooled(world, "lumber")
    produce_and_eat(world, content, 1)
    assert pooled(world, "lumber") > before


def test_hungry_people_weaken(content):
    world = fresh(content)
    for zone in world.zones.values():
        zone.yields = {}                 # the land yields nothing this cycle
    for region in world.regions.values():
        for item in FOOD:
            region.stock[item] = 0.0
    victim = world.npcs["edda"]
    before = victim.power
    produce_and_eat(world, content, 1)
    assert victim.power < before
    assert any(e.kind == "famine" for e in world.events)


def test_a_blacksmith_needs_iron_coal_and_lumber_to_forge(content):
    from worldgod.gear import quality_cap
    world = fresh(content)
    smith = world.npcs["brannoc"]
    action = content.actions["craft_weapon"]
    for region in world.regions.values():
        region.stock.update({"iron": 0.0, "coal": 0.0, "lumber": 0.0})
    assert requirements_met(action, smith, world) == "the realm has no iron to spare"
    world.regions["ashford"].stock.update({"iron": 5, "coal": 5, "lumber": 5})
    assert requirements_met(action, smith, world) is None
    before = len(world.gear)
    apply_effects(action, smith, None, world, random.Random(0))
    assert len(world.gear) == before + 1
    made = list(world.gear.values())[-1]
    assert made.kind == "weapon" and made.material == "iron" and made.owner is None
    assert made.region == smith.region
    # Brannoc is level 10: he can make at best D grade, never higher
    assert "FEDCBA".index(made.quality) <= "FEDCBA".index(quality_cap(content, smith.level))


def test_guards_cannot_patrol_without_equipment(content):
    world = fresh(content)
    for item in world.gear.values():  # strip Captain Edda of what she carries
        if item.owner == "edda":
            item.owner = None
    assert requirements_met(content.actions["patrol"], world.npcs["edda"], world) == \
        "the guard is unequipped: needs everything their class wears"


def test_a_full_age_with_the_economy_stays_consistent(content):
    world = build_world(content, "economy-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert all(v >= 0 for r in world.regions.values() for v in r.stock.values())


def test_the_report_shows_the_map_and_resources(content):
    world = fresh(content)
    run_cycle(world, content, [])
    html = render_report(world, content)
    assert 'id="map"' in html and 'id="resources"' in html and "<svg" in html


def test_a_live_session_advances_and_reports_changes(content):
    session.start(CONTENT_DIR, "session-test", "none")
    result = session.advance(5)
    assert result["from_cycle"] == 1 and result["to_cycle"] == 5
    assert isinstance(result["changes"], list)
    assert len(session.current()[0].snapshots) == 5
