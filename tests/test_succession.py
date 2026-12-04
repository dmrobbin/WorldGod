from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from beats import one_stage_per_beat
from worldgod.report import render_report
from worldgod.succession import resolve_deaths

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content):
    world = build_world(content, "succession-test")
    for g in world.goddesses.values():
        g.power = 0
    return world


def kill(world, npc_id):
    world.npcs[npc_id].power = 0


def test_a_fallen_leader_is_replaced_by_their_named_heir(content):
    world = fresh(content)
    kill(world, "aldren")
    resolve_deaths(world, content, 1)
    assert "aldren" in world.dead and "aldren" not in world.npcs
    assert world.factions["crown"].leader_id == "calen"
    assert world.npcs["calen"].role == "leader"


def test_without_a_living_heir_the_strongest_member_takes_over(content):
    world = fresh(content)
    kill(world, "calen")           # the heir is gone first
    resolve_deaths(world, content, 1)
    kill(world, "aldren")
    resolve_deaths(world, content, 2)
    leader = world.factions["crown"].leader_id
    assert leader in world.npcs and world.npcs[leader].faction == "crown"
    assert world.npcs[leader].power == max(m.power for m in world.members("crown"))


def test_a_leaders_death_unsettles_their_region(content):
    world = fresh(content)
    before = world.regions["capital"].stability
    kill(world, "aldren")
    resolve_deaths(world, content, 1)
    assert world.regions["capital"].stability == pytest.approx(before - 10)


def test_a_faction_with_no_one_left_falls_and_its_land_passes_on(content):
    world = fresh(content)
    # the brood holds Marrow Wood, next to the Crown's Ashford and Thornpass. Remove everyone in the brood.
    for npc in list(world.members("brood")):
        kill(world, npc.id)
    resolve_deaths(world, content, 1)
    assert world.factions["brood"].extinct
    # the land passes to the strongest neighbour, which is the Crown
    assert world.regions["marrow"].owner == "crown"


def test_the_fallen_do_not_count_toward_their_faction(content):
    world = fresh(content)
    before = world.faction_power("crown")
    kill(world, "edda")
    resolve_deaths(world, content, 1)
    assert world.faction_power("crown") < before


def test_a_commission_for_a_fallen_smith_is_lost(content):
    from worldgod.scenarios import blacksmith_commission
    world = fresh(content)
    run_cycle(world, content, [Intent(
        actor_id="pa", kind="deliver", target_id="brannoc", source="player", timestamp=0.2,
        payload={"items": {"ore": 1}, "commission": {"reward": "weapon", "requires": {"ore": 1, "supplies": 1}}},
    )])
    kill(world, "brannoc")
    resolve_deaths(world, content, 2)
    run_cycle(world, content, [Intent(actor_id="pa", kind="collect", commission_id="com-pa-1", source="player")])
    assert world.commissions["com-pa-1"].status == "lost"


def test_a_hidden_leaders_death_is_still_hidden_in_the_news(content):
    from standins import stand_in
    world = fresh(content)
    leader = stand_in(world, content, "sevrin", "conjurer", faction="brood", region="marrow")
    leader.name, leader.hidden = "Lord Sevrin", True
    kill(world, "sevrin")
    resolve_deaths(world, content, 1)
    news = [e.text for e in world.events if e.kind == "death"]
    assert news and all("Lord Sevrin" not in t for t in news)


def test_a_full_age_with_deaths_keeps_the_world_consistent(content):
    world = build_world(content, "deaths-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert all(npc.power > 0 for npc in world.npcs.values())


def test_report_shows_the_fallen(content):
    one_stage_per_beat(content)  # deaths are on the action tick; this test expects the fall on the next cycle, as before
    world = fresh(content)
    kill(world, "aldren")
    run_cycle(world, content, [])
    html = render_report(world, content)
    assert "fallen in cycle" in html
