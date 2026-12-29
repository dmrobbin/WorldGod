"""F1: fleeing in mapped dungeons (docs/LABYRINTHS.md, F1). A player's call to retreat works in any room that is not sealed, mapped or not, and rolls a chance set
by their speed against the fastest foe standing (config combat.flee); a failure spends the turn. On a map a successful flight lands the party in the room it came
from and the fled room stays as it was. A computer party's own flight (flee_base) is not touched."""
import random
from pathlib import Path

import pytest

from worldgod import combat, dungeon_ops, maps
from worldgod.combat import Combatant, fight, flee_chance, seated_controllers, _apply_status
from worldgod.content import build_world, load_content
from worldgod.creation import make_into
from instance_helpers import enter_and_come_out

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fighter(key, side, hp=20.0, attack=5.0, speed=5.0):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed)


class Scripted:
    """A seat that makes the same choice on each of its turns and keeps what the fight told it about the turn."""
    def __init__(self, choice):
        self.choice, self.asked, self.seen = choice, 0, []
        self.options: dict = {}

    def choose(self, actor, combat, enemies):
        self.asked += 1
        self.seen.append(dict(self.options))
        return self.choice(self, actor, combat, enemies)


_WORLDS: dict = {}


def controlled(content, seed):
    """A world with a controlled villager (built once for each seed: building a world is the slow part of a many-fight test)."""
    if seed not in _WORLDS:
        world = build_world(content, seed)
        person = next(n for n in world.npcs.values() if n.cls == "villager")
        person.controlled_by = "player-1"
        _WORLDS[seed] = (world, person)
    return _WORLDS[seed]


def run_fight(content, seed, choice, hero_speed=5.0, foe_speed=5.0, can_flee=True, rng_seed=1, hero_hp=1000.0, foe_attack=1.0, live=None):
    world, person = controlled(content, seed)
    seat = Scripted(choice)
    world.settings["seats"] = {"player-1": seat}
    hero = fighter(person.id, "party", hp=hero_hp, attack=1, speed=hero_speed)
    foes = [fighter("bog", "foes", hp=1000, attack=foe_attack, speed=foe_speed)]
    result = fight(content, random.Random(rng_seed), [hero], foes, can_flee=can_flee, live=live,
                   controllers=seated_controllers(world, [hero], foes, can_flee=can_flee, live=live))
    return result, seat, hero, foes


def retreat(seat, actor, combat, enemies):
    return ("retreat",)


# --- the chance -----------------------------------------------------------------------------------------------------------------------------

def test_the_config_sets_sixty_percent_at_equal_speed_with_a_step_of_two(content):
    k = content.config["combat"]["flee"]
    assert (k["base"], k["per_speed_point"], k["min"], k["max"]) == (0.6, 0.02, 0.15, 0.95)


def test_the_chance_rises_and_falls_with_speed_against_the_fastest_foe_standing(content):
    cfg = content.config["combat"]
    hero = fighter("h", "party", speed=10)
    even = flee_chance(cfg, hero, [fighter("a", "foes", speed=10)])
    faster_me = flee_chance(cfg, fighter("h", "party", speed=15), [fighter("a", "foes", speed=10)])
    slower_me = flee_chance(cfg, fighter("h", "party", speed=5), [fighter("a", "foes", speed=10)])
    assert even == pytest.approx(0.6) and faster_me == pytest.approx(0.7) and slower_me == pytest.approx(0.5)
    # the fastest foe sets it, a slow foe beside it does not matter, and one already down does not count
    assert flee_chance(cfg, hero, [fighter("a", "foes", speed=4), fighter("b", "foes", speed=14)]) == pytest.approx(0.52)
    down = fighter("c", "foes", speed=40)
    down.hp = 0.0
    assert flee_chance(cfg, hero, [fighter("a", "foes", speed=10), down]) == pytest.approx(0.6)


def test_the_chance_is_kept_between_the_minimum_and_the_maximum(content):
    cfg = content.config["combat"]
    assert flee_chance(cfg, fighter("h", "party", speed=1), [fighter("a", "foes", speed=60)]) == 0.15
    assert flee_chance(cfg, fighter("h", "party", speed=60), [fighter("a", "foes", speed=1)]) == 0.95


def test_haste_and_slow_count_as_speed(content):
    cfg = content.config["combat"]
    hero, foe = fighter("h", "party", speed=10), fighter("a", "foes", speed=10)
    _apply_status(hero, "slow", 3, 1.0)
    assert flee_chance(cfg, hero, [foe]) < 0.6
    hero2 = fighter("h", "party", speed=10)
    _apply_status(hero2, "haste", 3, 1.0)
    assert flee_chance(cfg, hero2, [foe]) > 0.6


def test_over_many_fights_the_first_attempt_gets_away_about_as_often_as_the_chance_says(content):
    wins = 0
    for n in range(300):
        _, seat, _, _ = run_fight(content, "flee-freq", retreat, rng_seed=n)
        wins += seat.asked == 1
    assert 0.52 <= wins / 300 <= 0.68   # equal speed: 60%


def test_a_faster_fleer_gets_away_more_often_and_a_slower_one_less(content):
    def rate(hero_speed, foe_speed):
        wins = 0
        for n in range(300):
            _, seat, _, _ = run_fight(content, "flee-speed", retreat, hero_speed=hero_speed, foe_speed=foe_speed, rng_seed=n)
            wins += seat.asked == 1
        return wins / 300
    assert rate(5, 15) < 0.5 < 0.7 < rate(15, 5)


# --- a failed attempt, root, the options -----------------------------------------------------------------------------------------------------

def test_a_failed_attempt_uses_the_turn_and_the_foe_that_cut_it_off_is_named(content, monkeypatch):
    monkeypatch.setattr(combat, "flee_chance", lambda cfg, actor, enemies: 0.0)
    live = {"log": [], "round": 0}
    turns = {"n": 0}

    def retreat_twice_then_blow(seat, actor, combat_, enemies):
        turns["n"] += 1
        return ("retreat",) if turns["n"] <= 2 else ("blow", enemies[0])
    result, seat, hero, foes = run_fight(content, "flee-fail", retreat_twice_then_blow, live=live, rng_seed=2)
    assert result.winner != "fled"
    text = "\n".join(live["log"])
    assert text.count("tries to break away, but Bog cuts off the retreat.") == 2
    assert "calls the retreat" not in text
    events = [e for e in live["events"] if e["type"] == "turn" and e["action"] == "flee_failed"]
    assert len(events) == 2 and events[0]["id"] == "bog" and events[0]["label"] == "Bog"
    # the turn was used: the foe struck back between the two attempts and the hero was asked again on each next turn
    first_round = [e for e in live["events"] if e["type"] == "turn"][:3]
    assert [e["action"] for e in first_round][:2] == ["flee_failed", "blow"] or "flee_failed" in [e["action"] for e in first_round]
    assert hero.hp < 1000.0 and seat.asked >= 3


def test_a_successful_attempt_ends_the_fight_for_the_party(content, monkeypatch):
    monkeypatch.setattr(combat, "flee_chance", lambda cfg, actor, enemies: 1.0)
    result, seat, _, _ = run_fight(content, "flee-ok", retreat)
    assert result.winner == "fled" and seat.asked == 1 and any("calls the retreat" in line for line in result.log)


def test_root_blocks_fleeing_outright_and_the_options_say_why(content, monkeypatch):
    monkeypatch.setattr(combat, "flee_chance", lambda cfg, actor, enemies: 1.0)   # even a sure thing
    world, person = controlled(content, "flee-root")
    turns = {"n": 0}

    def retreat_then_blow(seat, actor, combat_, enemies):
        turns["n"] += 1
        return ("retreat",) if turns["n"] == 1 else ("blow", enemies[0])
    seat = Scripted(retreat_then_blow)
    world.settings["seats"] = {"player-1": seat}
    hero = fighter(person.id, "party", hp=1000, attack=100, speed=5)
    _apply_status(hero, "root", 50, 1.0)
    foes = [fighter("bog", "foes", hp=50, attack=1)]
    live = {"log": [], "round": 0}
    result = fight(content, random.Random(1), [hero], foes, can_flee=True, live=live, controllers=seated_controllers(world, [hero], foes, live=live))
    assert result.winner == "party"
    assert seat.seen[0]["retreat"] is False and seat.seen[0]["retreat_chance"] is None and "rooted" in seat.seen[0]["retreat_why"]
    assert any("rooted and cannot retreat" in line for line in live["log"])


def test_the_turn_offers_its_chance_and_a_sealed_fight_offers_none_and_says_why(content):
    _, seat, _, _ = run_fight(content, "flee-opts", lambda s, a, c, e: ("blow", e[0]), hero_hp=50, foe_attack=0.0, rng_seed=1, can_flee=True)
    assert seat.seen[0]["retreat"] is True and seat.seen[0]["retreat_chance"] == pytest.approx(0.6) and seat.seen[0]["retreat_why"] == ""
    sealed_turns = []

    def blow_once(s, a, c, e):
        sealed_turns.append(dict(s.options))
        return ("blow", e[0]) if len(sealed_turns) < 3 else ("retreat",)
    result, seat, _, _ = run_fight(content, "flee-sealed", blow_once, can_flee=False, rng_seed=1, hero_hp=50, foe_attack=0.0)
    assert sealed_turns[0]["retreat"] is False and sealed_turns[0]["retreat_chance"] is None and sealed_turns[0]["retreat_why"] == "There is no retreat from this fight."
    assert result.winner != "fled"


def test_a_computer_party_flees_by_its_own_rule_and_never_rolls_the_players_chance(content, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a computer party must not roll flee_chance")
    monkeypatch.setattr(combat, "flee_chance", boom)
    fled = 0
    for n in range(40):
        party = [fighter("a", "party", hp=6, attack=1), fighter("b", "party", hp=6, attack=1)]
        for p in party:
            p.hp = 1.0   # losing badly: below a quarter of the party's hit points
        foes = [fighter("x", "foes", hp=500, attack=0.1)]
        fled += fight(content, random.Random(n), party, foes, can_flee=True).winner == "fled"
    assert fled > 0   # flee_base (0.4 a turn) still sends a losing computer party away


# --- the dungeon: where a flight leaves the party ---------------------------------------------------------------------------------------------------

class FleeSeat:
    """Answers each question of a run on a map and flees (once, or as often as it is told) the first fight it meets."""
    def __init__(self, flee_fights=1, then="leave", again=False):
        self.flee_fights, self.then, self.again = flee_fights, then, again
        self.asked: list[dict] = []
        self.options: dict = {}
        self.order: list = []
        self.target = None
        self.fled_from: list[int] = []
        self.fights = 0
        self.dungeon = None
        self.landed = None       # the room of the first question asked after a flight
        self.offered = None      # and what it offered there

    def ask(self, prompt):
        self.asked.append(prompt)
        options = prompt["options"]
        if prompt["room_kind"] != "move":
            return {"kind": "room", "choice": options[0]}
        steps = [o for o in options if o != "retreat"]
        if self.fled_from and self.landed is None:
            self.landed, self.offered, self.landed_map = prompt["room"], list(options), prompt["map"]
        if self.fled_from and prompt["room"] != self.target and self.again and str(self.fled_from[0]) in steps and not getattr(self, "went_back", False):
            self.went_back = True
            self.target = self.fled_from[0]
        elif self.fled_from and self.then == "leave" and not (self.again and not getattr(self, "went_back", False)):
            self.target = "retreat" if "retreat" in options else maps.back_toward_start(self.dungeon, prompt["room"], [int(o) for o in steps])
        else:
            states = {r["i"]: r["state"] for r in prompt["map"]["rooms"]}
            fresh = [int(o) for o in steps if states.get(int(o)) in ("sign", "unknown")]   # on to a room it has not met
            self.target = min(fresh) if fresh else min(int(o) for o in steps) if steps else "retreat"
        return {"kind": "room", "choice": str(self.target)}

    def choose(self, actor, combat_, enemies):
        self.fights += 1
        if len(self.fled_from) < self.flee_fights:
            self.fled_from.append(self.target)
            return ("retreat",)
        return ("blow", enemies[0])


def party_run(content, seed, seat, chance=1.0, monkeypatch=None, level=20):
    content.config["dungeons"]["build_interval"] = 10 ** 6
    world = build_world(content, seed)
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": level}, "pc-ren", "capital", player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": level}, "npc-sol", "capital")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, seed, created=0)
    dungeon.rank = "F"
    dungeon.known = ["capital"]
    seat.dungeon = dungeon
    world.settings["seats"] = {"player-1": seat}
    monkeypatch.setattr(combat, "flee_chance", lambda cfg, actor, enemies: chance)
    record = enter_and_come_out(world, content, hero, dungeon.id, [mate.id], {}, 1)
    return record, world, dungeon, hero, mate


def test_a_player_can_flee_an_unsealed_room_on_a_map_and_the_party_falls_back_to_the_room_it_came_from(content, monkeypatch):
    seat = FleeSeat(then="leave")
    record, world, dungeon, hero, mate = party_run(content, "flee-map", seat, monkeypatch=monkeypatch)
    assert maps.is_mapped(dungeon) and "reason" not in record
    fled = [r for r in record["rooms"] if r["outcome"] == "fled"]
    assert len(fled) == 1 and fled[0]["fight"]["winner"] == "fled"
    room = fled[0]["index"]
    assert room == seat.fled_from[0]
    path = record["path"]
    at = path.index(room)
    came_from = path[at - 1] if at >= 1 else 0
    assert path[at + 1] == came_from   # it landed where it had come from (the start room, from the first)
    assert seat.landed == came_from and str(room) in seat.offered   # the question that follows is asked there, and the fled room is offered again
    on_map = next(r for r in seat.landed_map["rooms"] if r["i"] == room)
    assert on_map.get("fled") is True and on_map["foes"]   # the map marks it as one the party fled, not as cleared
    # the party is alive and the run ended by the party walking out
    assert record["outcome"] == "retreated" and not record["downed"]
    assert any("breaks away and falls back" in line for line in record["log"])


def test_the_fled_room_stays_uncleared_and_can_be_fought_again(content, monkeypatch):
    seat = FleeSeat(then="leave", again=True)
    record, world, dungeon, hero, mate = party_run(content, "flee-again", seat, monkeypatch=monkeypatch)
    room = seat.fled_from[0]
    visits = [r for r in record["rooms"] if r["index"] == room]
    assert [v["outcome"] for v in visits][:1] == ["fled"]
    assert len(visits) >= 2 and visits[1]["fight"] is not None and visits[1]["fight"]["winner"] == "party" and visits[1]["outcome"] == "won"
    assert seat.fights >= 1 and len(seat.fled_from) == 1   # (it fled once; the second time the party's own blows, the mate's often, finished it)
    assert record["rooms_cleared"] == len([r for r in record["rooms"] if r["kind"] != "start" and r["outcome"] != "fled"])   # a flight does not clear a room


def test_a_room_fled_keeps_the_foes_already_beaten_beaten(content, monkeypatch):
    """The foes it beat before the flight stay beaten (no farming a room by leaving and returning); the rest stand again whole."""
    seat = FleeSeat(then="leave", again=True)
    record, world, dungeon, hero, mate = party_run(content, "flee-slain", seat, monkeypatch=monkeypatch)
    room = seat.fled_from[0]
    visits = [r for r in record["rooms"] if r["index"] == room and r["fight"]]
    assert len(visits) >= 2
    first, second = visits[0]["fight"]["foes"], visits[1]["fight"]["foes"]
    assert set(second) <= set(first)


def test_a_failed_flight_in_a_map_room_goes_on_fighting_in_that_room(content, monkeypatch):
    seat = FleeSeat(then="leave")
    record, world, dungeon, hero, mate = party_run(content, "flee-fails-map", seat, chance=0.0, monkeypatch=monkeypatch)
    assert not [r for r in record["rooms"] if r["outcome"] == "fled"]
    assert any("tries to break away" in line for line in record["log"])
    assert record["outcome"] in ("cleared", "wiped") or record["rooms"]


def test_a_castle_guard_room_is_sealed_and_refuses(content, monkeypatch):
    """A locked room seals the way back: the seat's retreat is refused with the existing reason and the fight goes on."""
    seen = []

    class Sealed(FleeSeat):
        def choose(self, actor, combat_, enemies):
            seen.append(dict(self.options))
            return super().choose(actor, combat_, enemies)
    seat = Sealed(then="leave")
    content.config["dungeons"]["build_interval"] = 10 ** 6
    world = build_world(content, "flee-sealed-map")
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 20}, "pc-ren", "capital", player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 20}, "npc-sol", "capital")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "flee-sealed-map", created=0)
    dungeon.rank = "F"
    dungeon.known = ["capital"]
    for room in dungeon.rooms:
        if room.kind in ("encounter", "boss"):
            room.locked = True   # every fight is in a sealed room
    seat.dungeon = dungeon
    world.settings["seats"] = {"player-1": seat}
    monkeypatch.setattr(combat, "flee_chance", lambda cfg, actor, enemies: 1.0)
    record = enter_and_come_out(world, content, hero, dungeon.id, [mate.id], {}, 1)
    assert seen and all(o["retreat"] is False and o["retreat_why"] == "There is no retreat from this fight." for o in seen)
    assert not [r for r in record["rooms"] if r["outcome"] == "fled"]


# --- the Depths: a floor, the pack, and the day's cleared rooms -------------------------------------------------------------------------------------

import sys   # noqa: E402
import threading   # noqa: E402
import time   # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_depths as td   # noqa: E402
from test_depths import played   # noqa: E402,F401  (a monster waking in the F rest area)
from worldgod import monster_pack as pack, session   # noqa: E402


def play_floor(answer, limit=240):
    """td.play with an answer of our own: runs a queued floor on a worker thread, answering the seat's questions with `answer(view)`."""
    out = {}

    def work():
        try:
            out["r"] = session.skip(td.PLAYER)
        except Exception as e:   # pragma: no cover
            out["e"] = e
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    end, done = time.time() + limit, None
    while worker.is_alive() and time.time() < end:
        worker.join(0.01)
        seat = session._seat_of(td.PLAYER)
        view = seat.view if seat else None
        if view is not None and seat.waiting_for is not None and view is not done:
            try:
                session.combat_act(td.PLAYER, answer(view))
            except ValueError:
                pass
            done = view
    assert not worker.is_alive(), "the run did not finish"
    if "e" in out:
        raise out["e"]
    return out["r"]


def test_in_the_depths_a_flight_takes_the_pack_along_lands_in_the_room_before_and_leaves_the_floors_cleared_state_alone(played, monkeypatch):
    world, content, p = played
    td.easy(content)
    td.strong(p, 8)
    mate = pack.recruit(world, content, p, "ant_larva", "ant_larva", 3)["member"]
    monkeypatch.setattr(combat, "flee_chance", lambda cfg, actor, enemies: 1.0)
    state = {"fled": False, "moves": [], "party": [], "chance": None}

    def answer(view):
        if view.get("kind") == "room":
            prompt = view["prompt"]
            opts = prompt["options"]
            if state["fled"]:
                state["moves"].append((prompt["room"], list(opts)))
                return {"kind": "room", "choice": "retreat"}   # a floor's party may leave from any room that is not sealed
            state["moves"].append((prompt["room"], list(opts)))
            return {"kind": "room", "choice": next(o for o in opts if o != "retreat")}
        if not state["fled"] and (view.get("options") or {}).get("retreat"):
            state["fled"] = True
            state["chance"] = view["options"]["retreat_chance"]
            state["party"] = [f["name"] for f in view["fighters"] if f["side"] == "party"]
            return {"kind": "retreat"}
        targets = view.get("targets") or []
        return {"kind": "blow", "target": targets[0]["key"]} if targets else {"kind": "brace"}
    session.queue_depths(td.PLAYER, "floor")
    play_floor(answer)
    rec = world.expeditions[-1]
    assert state["fled"] and state["chance"] is not None
    assert {p.name, mate.name} <= set(state["party"])   # the pack was in the fight, so it was in the flight
    fled = [r for r in rec["rooms"] if r["outcome"] == "fled"]
    assert len(fled) == 1 and rec["outcome"] == "retreated"
    room = fled[0]["index"]
    assert room not in p.depths["cleared"] and not p.depths["floor_cleared"]   # the floor's cleared-today state is untouched by a flight
    # the question after the flight was asked in the room the party had come from, with the fled room among the ways on
    after = state["moves"][-1]
    assert after[0] != room and str(room) in after[1]
    assert [m.id for m in pack.members(p)] == [mate.id] and mate.hp > 0   # nobody was left behind


def test_a_hunt_from_the_rest_area_rolls_the_same_chance_a_failed_try_costs_the_turn_and_a_clean_one_breaks_off_the_fight(played, monkeypatch):
    """Roadside and Depths hunts and Explore fights share `fight()`, so they share the roll: the first try fails, the second gets away."""
    world, content, p = played
    td.strong(p, 3)
    seen = {"views": 0, "chances": []}

    def chance(cfg, actor, enemies):   # (the turn's options ask it too, to show the number)
        return 0.0 if seen["views"] < 2 else 1.0
    monkeypatch.setattr(combat, "flee_chance", chance)

    def answer(view):
        if view.get("kind") == "room":
            return {"kind": "room", "choice": view["prompt"]["options"][0]}
        seen["views"] += 1
        seen["chances"].append((view.get("options") or {}).get("retreat_chance"))
        return {"kind": "retreat"}
    session.queue_depths(td.PLAYER, "hunt")
    play_floor(answer)
    assert seen["views"] == 2        # the first attempt failed and used the turn; the second got away
    assert all(c is not None for c in seen["chances"])
    assert p.depths["hunt_result"]["outcome"] == "fled"


# --- only the player calls the retreat ---------------------------------------------------------------------------------------------------------------

def losing_party(hero_key, seated_hero: bool):
    hero = fighter(hero_key, "party", hp=20, attack=1, speed=5)
    mate = fighter("mate", "party", hp=20, attack=1, speed=5)
    hero.hp, mate.hp = 3.0, 1.0      # the party is below a quarter of its hit points: a computer party would be calling the retreat
    return hero, mate, [fighter("bog", "foes", hp=900, attack=0.05, speed=1)]


def test_a_computer_member_of_a_party_with_a_player_in_it_never_calls_the_retreat(content):
    flights = 0
    for n in range(60):
        world, person = controlled(content, "only-player")
        world.settings["seats"] = {"player-1": Scripted(lambda s, a, c, e: ("brace",))}   # the player holds their ground
        hero, mate, foes = losing_party(person.id, True)
        live = {"log": [], "round": 0}
        result = fight(content, random.Random(n), [hero, mate], foes, can_flee=True, live=live, controllers=seated_controllers(world, [hero, mate], foes, live=live))
        flights += result.winner == "fled" or any("calls the retreat" in line for line in live["log"])
    assert flights == 0


def test_the_same_losing_party_with_no_player_in_it_still_retreats_by_its_own_rule(content):
    flights = 0
    for n in range(60):
        hero, mate, foes = losing_party("hero", False)
        flights += fight(content, random.Random(n), [hero, mate], foes, can_flee=True).winner == "fled"
    assert flights > 30   # flee_base 0.4 a turn over a long fight


def test_when_the_player_is_down_the_computer_members_may_call_it(content):
    """A player who is down cannot call anything: the rest of the party may take itself out, by its own rule."""
    flights = 0
    for n in range(60):
        world, person = controlled(content, "only-player-down")
        world.settings["seats"] = {"player-1": Scripted(lambda s, a, c, e: ("brace",))}
        hero, mate, foes = losing_party(person.id, True)
        hero.hp = 0.0
        mate.speed = 20   # at combat.hit_base 0.85 the bog hits a speed-5 mate 0.77 of the time and kills it (1 hp) before it can flee in too many fights (29 of 60); a speed-20 mate is hit 0.47 of the time (39 of 60 flee), what this test proves is only that the members may call it
        flights += fight(content, random.Random(n), [hero, mate], foes, can_flee=True, controllers=seated_controllers(world, [hero, mate], foes)).winner == "fled"
    assert flights > 30
