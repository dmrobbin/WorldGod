"""Dungeon generation: deterministic layouts, strength and treasure that follow the god's spend, and no lost coin."""
from pathlib import Path

import pytest

from worldgod.content import load_content, validate_content
from worldgod.dungeon import generate, strength_of, treasure_of
from worldgod.sandbox import run as sandbox_run

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_the_reference_spend_makes_a_standard_dungeon(content):
    cfg = content.config["dungeons"]
    assert strength_of(cfg, cfg["reference_spend"]) == pytest.approx(1.0)
    assert treasure_of(cfg, cfg["reference_spend"]) == pytest.approx(cfg["reference_treasure"])


def test_more_power_makes_a_stronger_dungeon_with_diminishing_returns(content):
    cfg = content.config["dungeons"]
    low, mid, high = (strength_of(cfg, s) for s in (15, 30, 60))
    assert low < mid < high
    assert high / mid < 2 and mid / low < 2  # doubling the spend gives less than double the strength
    assert treasure_of(cfg, 60) == pytest.approx(2 * treasure_of(cfg, 30))  # reward is linear by default


def test_the_same_seed_and_spend_give_the_same_dungeon(content):
    a = generate(content, "undead", 30, "seed-a", "d1")
    b = generate(content, "undead", 30, "seed-a", "d1")
    assert a == b


def test_a_different_seed_gives_a_different_layout(content):
    layouts = {tuple(r.kind for r in generate(content, "undead", 60, f"seed-{i}", "d1").rooms) for i in range(20)}
    assert len(layouts) > 1


def test_the_last_room_is_the_boss_and_the_others_are_not(content):
    dungeon = generate(content, "insects", 30, "seed-b", "d1")
    assert dungeon.rooms[-1].kind == "boss"
    assert all(r.kind != "boss" for r in dungeon.rooms[:-1])
    assert dungeon.rooms[-1].label == content.dungeons["themes"]["insects"]["boss"]["label"]


def test_room_count_stays_within_the_configured_bounds(content):
    cfg = content.config["dungeons"]
    for spend in (1, 30, 500):
        for i in range(10):
            count = len(generate(content, "undead", spend, f"s{i}", "d").rooms)
            assert 2 <= count <= cfg["max_rooms"] + content.config["castle"]["guard_rooms"] + 1  # a castle adds its rooms


def test_monsters_come_only_from_their_themes_pool(content):
    theme = content.dungeons["themes"]["undead"]
    allowed = {content.dungeons["monsters"][m]["label"] for m in theme["room_monsters"]}
    for i in range(10):
        for room in generate(content, "undead", 30, f"pool-{i}", "d").rooms:
            if room.kind == "encounter":
                assert room.label in allowed


def test_the_treasury_is_paid_out_in_full(content):
    for seed in ("t1", "t2", "t3"):
        dungeon = generate(content, "undead", 45, seed, "d")
        assert sum(r.coin for r in dungeon.rooms) == pytest.approx(dungeon.treasury)


def test_the_treasury_is_paid_out_when_there_are_no_treasure_rooms(content):
    content.config["dungeons"]["room_weights"] = {"encounter": 1.0, "treasure": 0.0, "trap": 0.0, "camp": 0.0}
    dungeon = generate(content, "undead", 30, "no-treasure", "d")
    assert not [r for r in dungeon.rooms if r.kind == "treasure"]
    assert sum(r.coin for r in dungeon.rooms) == pytest.approx(dungeon.treasury)


def test_the_boss_is_tougher_than_the_monsters_at_the_entrance(content):
    dungeon = next(dg for dg in (generate(content, "undead", 60, f"boss-{i}", "d") for i in range(20))
                   if any(r.kind == "encounter" for r in dg.rooms))
    boss = dungeon.rooms[-1]
    first_monster = next(r for r in dungeon.rooms if r.kind == "encounter")
    assert boss.hp > first_monster.hp
    assert boss.attack > first_monster.attack


def test_the_sandbox_describes_each_dungeon(content):
    text = sandbox_run(content, "undead", 30, "sandbox", count=2)
    assert text.count("undead dungeon") == 2
    assert "BOSS Skeleton Knight" in text


def test_an_unknown_theme_is_refused_by_the_sandbox(content):
    with pytest.raises(SystemExit):
        sandbox_run(content, "nonsense", 30, "x", count=1)


def test_the_shipped_dungeon_content_is_valid(content):
    assert validate_content(content) == []


def test_a_theme_with_an_unknown_monster_is_reported(content):
    content.dungeons["themes"]["undead"]["room_monsters"].append("dragon")
    assert any("unknown monster dragon" in e for e in validate_content(content))
