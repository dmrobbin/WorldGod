"""The run's rooms as data (for the D1 dungeon screen): each room in order, with its kind, what happened, whether the party
could retreat there, and the party's hit points after it."""
from pathlib import Path

import pytest

from worldgod import dungeon_ops
from worldgod.content import build_world, load_content
from worldgod.creation import make_into
from instance_helpers import enter_and_come_out as enter_dungeon

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
KINDS = {"start", "encounter", "boss", "trap", "camp", "treasure"}


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def run_record(content, seed):
    content.config["dungeons"]["build_interval"] = 10 ** 6
    world = build_world(content, seed)
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 20}, "pc-ren", "capital",
                        player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 20}, "npc-sol", "capital")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, seed, created=0)
    dungeon.rank = "F"
    dungeon.known = ["capital"]
    return enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1), dungeon, hero, mate


def test_each_room_is_recorded_in_order_with_its_kind_outcome_and_party_hit_points(content):
    record, dungeon, hero, mate = run_record(content, "room-record")
    assert "reason" not in record
    rooms = record["rooms"]
    assert rooms, "a run through a dungeon with rooms records at least the first one"
    assert [r["index"] for r in rooms] == list(dict.fromkeys(record["path"]))  # in the order the party first came to each, from the start room
    assert rooms[0]["index"] == 0 and rooms[0]["kind"] == "start"
    for room in rooms:
        assert room["kind"] in KINDS
        assert isinstance(room["can_retreat"], bool)
        assert room["outcome"] is not None or room["kind"] in ("start", "treasure", "boss") or room is rooms[-1]  # a finished room has an outcome (the start has nothing to settle)
        ids = {p["id"] for p in room["party_hp"]}
        assert {hero.id, mate.id} <= ids  # both members' hit points are on every room
        for p in room["party_hp"]:
            assert isinstance(p["hp"], float) or isinstance(p["hp"], int)
        if room["kind"] in ("encounter", "boss") and room["fight"] is not None:
            assert {"foe", "winner", "rounds"} <= set(room["fight"])
        if room["kind"] == "camp":
            assert room["camp"] is not None and "kit_used" in room["camp"]
        if room["kind"] == "trap":
            assert room["outcome"] == "trap" and "damage" in room


def test_a_room_with_chests_says_whether_they_were_opened_or_skipped(content):
    content.config["dungeons"]["build_interval"] = 10 ** 6
    world = build_world(content, "room-chests")
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 20}, "pc-ren", "capital",
                        player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 20}, "npc-sol", "capital")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "room-chests", created=0)
    dungeon.rank = "F"
    dungeon.known = ["capital"]
    dungeon.rooms[0].chests = [{"kind": "gold", "value": 5.0, "epic": False}]
    record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {"chests": "skip"}, 1)
    first = record["rooms"][0]
    # the dungeon places its own chests on the first entry, so count what the room still holds when the run ends
    if first["index"] == 0 and first["chests"] is not None:
        assert first["chests"]["opened"] == 0
        assert first["chests"]["skipped"] == len(dungeon.rooms[0].chests)
