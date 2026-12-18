"""Dungeon maps (docs/PLAYTEST_FIXES.md P8): square rooms on a grid with a start and an end zone, the party choosing the next room, and a way out only
from the start room. The shape rules are held on every map the generator makes."""
import random
from pathlib import Path

import pytest

from worldgod import dungeon_ops, expedition, maps
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.creation import make_into
from worldgod.dungeon import foes_of, generate, has_hoard, has_trap
from worldgod.model import Dungeon, Room
from instance_helpers import enter_and_come_out as enter_dungeon

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def every_map(content):
    for theme in sorted(content.dungeons["themes"]):
        for spend in (1, 6, 15, 30, 80, 200, 600):
            for i in range(6):
                yield generate(content, theme, spend, f"map-{i}", f"d-{i}")


# --- the shape of a map --------------------------------------------------------------------------

def test_every_generated_map_is_one_piece_with_the_boss_alone_at_the_end(content):
    seen_castle = False
    for d in every_map(content):
        n = len(d.rooms)
        cells, links = [tuple(c) for c in d.layout["cells"]], [tuple(e) for e in d.layout["links"]]
        assert len(cells) == n and len(set(cells)) == n, "one square for each room, and no two rooms on the same square"
        assert d.rooms[0].kind == "start" and d.rooms[-1].kind == "boss"
        assert [r.kind for r in d.rooms].count("start") == 1 and [r.kind for r in d.rooms].count("boss") == 1
        for a, b in links:
            assert a < b < n and abs(cells[a][0] - cells[b][0]) + abs(cells[a][1] - cells[b][1]) == 1, "a door joins two squares side by side"
        adj = maps.adjacency(d.layout)
        assert len(adj[n - 1]) == 1, "the boss's room is a dead end: the end zone"
        # every room but the boss can be reached from the start without going through the boss: all of them can be visited first, backtracking if need be
        assert maps.reachable_before_boss(d.layout) == set(range(n - 1))
        assert len(maps.reachable_before_boss(d.layout)) + 1 == n
        locked = [i for i, r in enumerate(d.rooms) if r.locked]
        if locked:  # a castle: its sealed rooms are one chain, entered from one ordinary room, ending in the boss
            seen_castle = True
            assert locked == list(range(locked[0], n)), "the sealed rooms are the last ones, the boss's among them"
            for i in locked:
                ways = set(adj[i])
                assert (i + 1 in ways) == (i < n - 1)
                inward = ways - {i + 1}
                assert len(inward) == 1 and (inward == {i - 1} if i > locked[0] else not d.rooms[inward.pop()].locked), "one way in: from the room before, or from an open room for the first"
    assert seen_castle, "the sample should include a castle"


def test_a_map_is_the_same_for_the_same_seed_and_the_start_room_is_empty(content):
    a = generate(content, "undead", 120, "seed", "d-1")
    b = generate(content, "undead", 120, "seed", "d-1")
    assert a.layout == b.layout and [r.kind for r in a.rooms] == [r.kind for r in b.rooms]
    assert len({str(generate(content, "undead", 120, f"seed{i}", "d-1").layout) for i in range(8)}) > 1
    start = a.rooms[0]
    assert (start.kind, start.coin, start.damage, start.chests, foes_of(start)) == ("start", 0.0, 0.0, [], [])


def test_maps_branch_so_the_party_has_a_choice(content):
    branching = sum(1 for d in every_map(content) if len(d.rooms) >= 7 and any(len(v) >= 3 for v in maps.adjacency(d.layout).values()))
    assert branching > 30


def test_a_room_can_hold_a_mix_and_the_treasure_still_adds_up(content):
    mixes, lone_traps = set(), 0
    for d in every_map(content):
        for r in d.rooms[1:-1]:
            if r.kind == "camp" or r.locked:
                assert not has_trap(r) and not r.hoard
            mixes.add((bool(foes_of(r)), has_trap(r), has_hoard(r)))
        total = sum(r.coin for r in d.rooms)
        assert total == pytest.approx(d.treasury)  # every coin of the treasury is lying somewhere, the boss's share included
        assert all(r.coin > 0 for r in d.rooms[1:] if has_hoard(r) and not r.locked)
    assert {(True, True, False), (True, False, True), (False, True, True), (True, True, True)} <= mixes | {(True, True, True)}
    assert (True, True, False) in mixes and (True, False, True) in mixes


def test_chests_are_never_in_the_start_room(content):
    from worldgod import chests
    d = generate(content, "undead", 30, "c", "d-1")
    chests.place(d, [{"kind": "gold", "value": 1.0, "epic": False} for _ in range(40)], random.Random(1))
    assert d.rooms[0].chests == [] and sum(len(r.chests) for r in d.rooms) == 40


# --- choosing the way ----------------------------------------------------------------------------

def test_the_most_votes_wins_and_a_tie_is_a_seeded_coin_flip():
    assert maps.tally({"a": "2", "b": "2", "c": "5"}, random.Random(1)) == ("2", False)
    picks = set()
    for seed in range(20):
        choice, flipped = maps.tally({"a": "2", "b": "5"}, random.Random(seed))
        assert flipped and choice in ("2", "5")
        picks.add(choice)
    assert picks == {"2", "5"}, "a tie really is a coin: both sides win sometimes"
    assert maps.tally({"a": "2", "b": "5"}, random.Random(7)) == maps.tally({"a": "2", "b": "5"}, random.Random(7))


def test_a_castles_sealed_rooms_shut_behind_the_party(content):
    d = next(d for d in every_map(content) if any(r.locked for r in d.rooms))
    first = next(i for i, r in enumerate(d.rooms) if r.locked)
    door = next(a for a in maps.adjacency(d.layout)[first] if not d.rooms[a].locked)
    assert first in maps.exits(d, door, {0, door}, False)
    ways = maps.exits(d, first, {0, first}, True)
    assert ways == [first + 1], "inside the castle the only way is on, to the next sealed room"


def test_a_computer_voter_tries_new_rooms_first_leaves_the_boss_for_last_and_heads_out_when_badly_hurt(content):
    d = generate(content, "undead", 120, "pref", "d-1")
    n = len(d.rooms)
    adj = maps.adjacency(d.layout)
    first = maps.preference(d, 0, adj[0], {0}, False, 1.0, {}, True)
    assert int(first[0]) != n - 1 or len(adj[0]) == 1
    everything = set(range(n - 1))
    near_boss = adj[n - 1][0]
    assert maps.preference(d, near_boss, adj[near_boss], everything, False, 1.0, {}, False)[0] == str(n - 1)  # nothing left to see: the boss
    assert maps.preference(d, 0, adj[0], {0}, False, 0.1, {}, True) == ["retreat"]  # badly hurt at the start: out
    assert maps.preference(d, near_boss, adj[near_boss], everything - {0}, False, 0.1, {}, False)[0] != str(n - 1) or len(adj[near_boss]) == 1


# --- running a map ---------------------------------------------------------------------------------

def party_world(content, seed, level=20, seat=None, theme="undead", spend=30):
    content.config["dungeons"]["build_interval"] = 10 ** 6
    world = build_world(content, seed)
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": level}, "pc-ren", "capital", player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": level}, "npc-sol", "capital")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", theme, spend, seed, created=0)
    dungeon.rank = "F"
    dungeon.known = ["capital"]
    if seat is not None:
        world.settings["seats"] = {"player-1": seat}
    return world, hero, mate, dungeon


class WalkSeat:
    """Answers "which way" from a function of the prompt and records every question; fights are blows."""
    def __init__(self, dungeon, move=None):
        self.dungeon, self.move, self.asked = dungeon, move, []
        self.options: dict = {}
        self.order: list = []

    def ask(self, prompt: dict) -> dict:
        self.asked.append(prompt)
        if len(self.asked) > 80:
            raise AssertionError("the run keeps asking: " + str([(p["room_kind"], p.get("room")) for p in self.asked[-8:]]))
        if prompt["room_kind"] == "move":
            return {"kind": "room", "choice": self.move(prompt) if self.move else self.explore(prompt)}
        return {"kind": "room", "choice": prompt["options"][0]}

    def explore(self, prompt):
        entered = {r["i"] for r in prompt["map"]["rooms"] if r["state"] in ("here", "entered")}
        options = [int(o) for o in prompt["options"] if o != "retreat"]
        return maps.preference(self.dungeon, prompt["map"]["here"], options, entered, False, 1.0, {}, False)[0]

    def choose(self, actor, combat, enemies):
        return ("blow", enemies[0])


def test_a_computer_party_walks_the_whole_map_and_meets_the_boss_last(content):
    world, hero, mate, dungeon = party_world(content, "cpu-walk")
    dungeon.rooms[0].chests = []
    world.settings.pop("seats", None)
    hero.controlled_by = ""
    record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    assert record["outcome"] == "cleared"
    path = record["path"]
    first_visits = list(dict.fromkeys(path))
    assert set(path) == set(range(len(dungeon.rooms))), "every room was visited"
    assert first_visits[-1] == len(dungeon.rooms) - 1 and path[-1] == len(dungeon.rooms) - 1, "the boss comes last"
    assert [r["index"] for r in record["rooms"]] == first_visits, "a room is recorded once, the first time the party is in it"
    for a, b in zip(path, path[1:]):
        assert b in maps.adjacency(dungeon.layout)[a], "the party only moves through doors"


def test_a_player_chooses_each_room_and_is_never_asked_to_fight_or_flee(content):
    world, hero, mate, dungeon = party_world(content, "player-walk", seat=None)
    seat = WalkSeat(dungeon)
    world.settings["seats"] = {"player-1": seat}
    record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    assert record["outcome"] == "cleared"
    kinds = {p["room_kind"] for p in seat.asked}
    assert "move" in kinds and not kinds & {"encounter", "boss"}, "no fight-or-run question for a monster room"
    for p in seat.asked:
        if p["room_kind"] != "move":
            continue
        assert ("retreat" in p["options"]) == (p["room"] == 0), "retreat is offered at the start room and nowhere else"
        assert p["default"] in p["options"]
        assert p["map"]["here"] == p["room"] and p["map"]["rooms"][p["room"]]["state"] == "here"
    moves = [p for p in seat.asked if p["room_kind"] == "move"]
    assert any(p["suggest"] and p["suggest"][0]["name"] == "Sol" for p in moves), "the computer member's lean is shown as a suggestion"
    # the map holds back what the party has not seen: a room that is not next to one entered is only "?"
    first = moves[0]["map"]["rooms"]
    far = [r for r in first if r["state"] == "unknown"]
    assert far == [] or all("kind" not in r and "signs" not in r for r in far)
    assert record["moves"] and all(m["votes"].keys() == {"Ren"} for m in record["moves"]), "with a player in the party only the player votes"


def test_walking_back_to_the_start_and_retreating_ends_the_run_and_keeps_the_dungeon_open(content):
    world, hero, mate, dungeon = party_world(content, "retreat-walk")
    state = {"n": 0}

    def move(prompt):
        state["n"] += 1
        if prompt["room"] == 0 and state["n"] > 1:
            return "retreat"
        return str(sorted(int(o) for o in prompt["options"] if o != "retreat")[0]) if prompt["room"] == 0 else str(min(int(o) for o in prompt["options"]))
    seat = WalkSeat(dungeon, move)
    world.settings["seats"] = {"player-1": seat}
    record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    assert record["outcome"] == "retreated"
    assert record["path"][-1] == 0 and len(record["path"]) >= 3, "the party went in, and walked back to the start before it left"
    assert dungeon.status == "open"


def test_a_player_who_is_not_there_is_walked_back_to_the_start_and_out(content):
    class Gone(WalkSeat):
        def ask(self, prompt):
            self.asked.append(prompt)
            options = list(prompt["options"])
            return {"kind": "room", "choice": prompt["default"] if prompt["default"] in options else options[0]}
    world, hero, mate, dungeon = party_world(content, "gone-walk")
    seat = Gone(dungeon)
    world.settings["seats"] = {"player-1": seat}
    record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    assert record["outcome"] == "retreated" and record["path"] == [0]  # the default at the start is to leave


def test_a_room_is_met_in_order_trap_then_monsters_then_treasure_and_not_again_on_a_second_visit(content):
    world, hero, mate, dungeon = party_world(content, "order", spend=30)
    world.settings.pop("seats", None)
    hero.controlled_by = ""
    boss = dungeon.rooms[-1]
    mixed = Room(kind="encounter", label="skeleton", hp=6.0, attack=1.0, armour=0.0, speed=5.0, xp=2.0, damage=2.0, hoard=True, coin=3.0)
    dungeon.rooms = [Room(kind="start", label="the entrance"), mixed, boss]
    dungeon.layout = {"cells": [[0, 0], [1, 0], [2, 0]], "links": [[0, 1], [1, 2]]}
    dungeon.treasury = 10.0
    record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    assert record["path"] == [0, 1, 2]
    log = record["log"]
    trap = next(i for i, line in enumerate(log) if line.startswith("A trap springs"))
    coin = next(i for i, line in enumerate(log) if line.startswith("The party finds"))
    fight = [i for i, line in enumerate(log) if "skeleton" in line.lower() or "Skeleton" in line]
    assert fight and trap < min(fight) < coin, "the trap, then the fight, then the treasure (the boss's fight comes after)"
    room = record["rooms"][1]
    assert room["fight"] is not None and room["coin"] > 0 and room["damage"] == 2.0


def test_a_dungeon_with_no_map_still_plays_as_a_line_with_the_old_questions(content):
    world, hero, mate, dungeon = party_world(content, "legacy")
    dungeon.layout = {}
    dungeon.rooms = [r for r in dungeon.rooms if r.kind != "start"]
    seat = WalkSeat(dungeon)
    world.settings["seats"] = {"player-1": seat}
    record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    assert [r["index"] for r in record["rooms"]] == list(range(len(record["rooms"])))
    kinds = {p["room_kind"] for p in seat.asked}
    assert "move" not in kinds and kinds & {"encounter", "boss"}, "a line of rooms keeps its fight-or-retreat question"


def test_a_computer_party_goes_the_same_way_each_time(content):
    """The votes and any coin flip are seeded: the same run goes the same way twice."""
    outcomes = []
    for _ in range(2):
        world, hero, mate, dungeon = party_world(content, "repeat")
        world.settings.pop("seats", None)
        hero.controlled_by = ""
        record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
        outcomes.append((record["outcome"], record["path"], record.get("moves")))
    assert outcomes[0] == outcomes[1]


def test_coin_in_words_is_whole_and_the_page_is_told_a_map_counts_rooms_explored(content):
    from worldgod import instance
    from worldgod.money import coins
    assert [coins(v) for v in (72.9, 0.0, 0.3, 45.8333, 4.4, 1000.0)] == ["73", "0", "<1", "46", "4", "1000"]
    world, hero, mate, dungeon = party_world(content, "header")
    entered = instance.send(world, content, expedition.form_party(world, content, [hero.id, mate.id]), [hero, mate], dungeon, 1, "player")
    assert "map" not in instance.view(world, hero.id)
    instance.note_room(world, entered["party"], 2, len(dungeon.rooms), explored=True)
    assert instance.view(world, hero.id)["map"] is True and instance.view(world, hero.id)["room"] == 2
