"""The report is split into tabs. Every section must be in exactly one tab, and the tabs must render."""
import re
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.report import TABS, render_report

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_every_section_belongs_to_exactly_one_tab(content):
    world = build_world(content, "tabs-test")
    render_report(world, content)  # the render itself asserts the tab grouping
    ids = [sid for _, _, sections in TABS for sid in sections]
    assert len(ids) == len(set(ids))


def test_the_report_has_one_button_and_one_panel_per_tab(content):
    world = build_world(content, "tabs-test")
    html = render_report(world, content)
    for tid, _, _ in TABS:
        assert f'id="btn-{tid}"' in html and f'id="tab-{tid}"' in html


def test_the_gods_and_dungeons_tab_shows_the_god_and_its_power(content):
    world = build_world(content, "tabs-test")
    run_cycle(world, content, [])
    html = render_report(world, content)
    assert 'id="gods"' in html and "Oruun" in html
    assert "lair" in html.lower()  # the brood queen's lair is part of every world
    assert "Power in the world" in html


def test_a_made_dungeon_appears_in_the_dungeons_section(content):
    from worldgod.dungeon import generate
    world = build_world(content, "tabs-test")
    world.dungeons["d1"] = generate(content, "undead", 30, "tabs-test", "d1", god="dungeon_god", created=1)
    html = render_report(world, content)
    assert "sunken crypt" in html
    assert re.search(r"<td>d1</td>", html)


def test_a_party_run_appears_in_the_parties_tab(content):
    from worldgod import dungeon_ops, expedition
    from worldgod.character import initialise
    import random
    world = build_world(content, "tabs-party")
    by_region = {}
    for n in sorted(world.npcs.values(), key=lambda p: p.id):
        if content.classes[n.cls].get("caste") == "combat" and world.regions[n.region].owner in world.factions:
            by_region.setdefault(n.region, []).append(n)
    if not by_region:
        pytest.skip("no combat people in this age")
    members = max(by_region.values(), key=len)[:2]
    for m in members:
        initialise(m, content.classes[m.cls], world, content, 4)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "tabs-party", created=0)
    party = expedition.form_party(world, content, [m.id for m in members])
    expedition.run(world, content, dungeon, party, random.Random(1), cycle=1)
    html = render_report(world, content)
    assert 'id="expeditions"' in html and party.id in html
