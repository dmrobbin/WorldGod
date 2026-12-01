"""Blessings (docs/BLESSING_DESIGN.md): a blessed person gets stat_per_level × their level on each stat while the blessing
lasts, and their power drifts back to base plus the blessing's boost instead of to base alone."""
from pathlib import Path

import pytest

from worldgod import balance
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.gear import effective_stat
from worldgod.model import NPC, Champion

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def hero(world, content, level=20):
    p = NPC(id="blessed-hero", name="Hero", faction="crown", region="capital", archetype="guard",
            protected=False, cls="swordsman")
    initialise(p, content.classes["swordsman"], world, content, level)
    world.npcs[p.id] = p
    return p


def bless(world, person, tier, goddess="order-goddess"):
    champ = Champion(npc_id=person.id, goddess_id=goddess, cycle=world.cycle, expires_cycle=-1,
                     boost=content_boost(world, tier), tier=tier)
    world.champions.append(champ)
    return champ


def content_boost(world, tier):
    return world.content.config["goddesses"]["tiers"][tier]["boost"]


@pytest.mark.parametrize("tier, per_level", [("minor", 0.1), ("herald", 0.2), ("avatar", 0.4)])
def test_blessing_adds_stat_per_level_times_level_to_every_stat(content, tier, per_level):
    world = build_world(content, "blessing-test")
    p = hero(world, content, level=20)
    before = {s: effective_stat(world, p, s) for s in STATS}
    bless(world, p, tier)
    for s in STATS:
        assert effective_stat(world, p, s) == pytest.approx(before[s] + per_level * p.level)


def test_stat_bonus_grows_with_the_champions_level(content):
    world = build_world(content, "blessing-level")
    p = hero(world, content, level=10)
    bless(world, p, "herald")
    low = effective_stat(world, p, "STR")
    p.level = 40
    assert effective_stat(world, p, "STR") - low == pytest.approx(0.2 * 30)


def test_stat_bonus_stops_when_the_blessing_is_removed(content):
    world = build_world(content, "blessing-removed")
    p = hero(world, content, level=20)
    before = effective_stat(world, p, "DEX")
    champ = bless(world, p, "avatar")
    assert effective_stat(world, p, "DEX") > before
    world.champions.remove(champ)
    assert effective_stat(world, p, "DEX") == pytest.approx(before)


def test_power_drifts_to_base_plus_boost_not_base(content):
    world = build_world(content, "blessing-drift")
    p = hero(world, content, level=20)
    p.base_power = 10.0
    p.power = 10.0
    bless(world, p, "herald")
    for _ in range(400):
        balance.update_balance(world, content)
    assert p.power == pytest.approx(10.0 + content_boost(world, "herald"), rel=1e-3)


def test_power_above_base_decays_without_a_cap(content):
    world = build_world(content, "blessing-no-cap")
    p = hero(world, content, level=20)
    p.base_power = 1.0
    p.power = 80.0
    balance.update_balance(world, content)
    decay = content.config["balance"]["faction_decay"]
    assert p.power == pytest.approx(80.0 + (1.0 - 80.0) * decay)  # eased toward base, not snapped to a cap
    assert "power_cap" not in content.config["balance"]
