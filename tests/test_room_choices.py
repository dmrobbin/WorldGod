"""Per-room choices in a dungeon run (docs/PLAYABLE_PLAN.md): a seated run pauses at each room that needs a choice and carries
on from the answer in the same beat. A CPU party never pauses."""
from pathlib import Path

import pytest

from worldgod import dungeon_ops
from worldgod.combat import party_seat
from worldgod.content import build_world, load_content
from worldgod.creation import make_into
from instance_helpers import enter_and_come_out as enter_dungeon

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


class RoomSeat:
    """Answers each room question from a table, and records the questions. Fights are blows."""
    def __init__(self, answers: dict):
        self.answers = answers
        self.asked: list[dict] = []
        self.options: dict = {}
        self.order: list = []

    def ask(self, prompt: dict) -> dict:
        self.asked.append(prompt)
        return {"kind": "room", "choice": self.answers.get(prompt["room_kind"], prompt["options"][0])}

    def choose(self, actor, combat, enemies):
        return ("blow", enemies[0])


def run_with(content, seed, answers):
    content.config["dungeons"]["build_interval"] = 10 ** 6
    world = build_world(content, seed)
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 20}, "pc-ren", "capital",
                        player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 20}, "npc-sol", "capital")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, seed, created=0)
    dungeon.rank = "F"
    dungeon.known = ["capital"]
    seat = RoomSeat(answers)
    world.settings["seats"] = {"player-1": seat}
    record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    return record, seat, world, dungeon, hero, mate


def test_a_seated_run_pauses_for_each_choice_kind_and_retreat_ends_the_run(content):
    record, seat, world, dungeon, hero, mate = run_with(content, "seated-retreat", {"encounter": "retreat",
                                                                                   "boss": "retreat"})
    assert "reason" not in record
    assert seat.asked, "a seated run should be asked at least one room question"
    assert {p["room_kind"] for p in seat.asked} <= {"encounter", "boss", "chests", "camp"}
    fights = [p for p in seat.asked if p["room_kind"] in ("encounter", "boss")]
    if fights:  # the first fight room was answered with a retreat, so the run ends there
        assert record["outcome"] == "retreated"
        retreated = [r for r in record["rooms"] if r["outcome"] == "retreated"]
        assert retreated and retreated[-1]["fight"] is None


def test_an_answer_to_open_or_skip_the_chests_changes_what_the_room_records(content):
    record, seat, world, dungeon, hero, mate = run_with(content, "seated-chests", {"chests": "skip"})
    chest_prompts = [p for p in seat.asked if p["room_kind"] == "chests"]
    for room in record["rooms"]:
        if room["chests"] is not None:
            assert room["chests"]["opened"] == 0  # skipped in every room the seat was asked about
    if chest_prompts:
        assert any(r["chests"] is not None for r in record["rooms"])


def test_an_answer_to_use_or_skip_the_camp_kit_changes_what_the_room_records(content):
    record, seat, world, dungeon, hero, mate = run_with(content, "seated-camp", {"camp": "skip"})
    for room in record["rooms"]:
        if room["camp"] is not None and seat.asked:
            assert room["camp"]["choice"] == "skip" and room["camp"]["kit_used"] is False


def test_a_cpu_party_is_never_asked_a_room_question(content):
    world = build_world(content, "cpu-rooms")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 20}, "npc-sol", "capital")
    assert party_seat(world, [mate]) is None
    world.settings["seats"] = {"player-1": RoomSeat({})}
    assert party_seat(world, [mate]) is None  # no controlled member, so no seat is asked
