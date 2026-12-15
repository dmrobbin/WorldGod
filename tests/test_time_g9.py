"""G9, time feel (docs/TIME_G9.md): one table of durations, a free rest in the open, the waits the page offers, the stops of a skip that need the player
(each one made to happen for real). The dungeon as its own instance is in test_instance_g9.py."""
import copy
from pathlib import Path

import pytest

from test_dungeon_loop import _adventurer_here, _answering, _skip_through, _travel, started  # noqa: F401  (the fixture is used by name)
from test_instant import _piece, _start
from worldgod import costs, instance, locations, offers, party, playerview, rest, retention, session, sleeping
from worldgod.content import load_content
from worldgod.healing import wounds
from worldgod.model import Event

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


# --- the table of durations --------------------------------------------------------------------------------------------------

def test_the_durations_table_holds_the_values_the_game_always_had(content):
    want = {"hunt_wild": 20, "learn_class": 120, "pray": 20, "rest_at_guild": 12, "rest_at_inn": 10, "treat_wounds": 6, "work": 40, "rest_open": 10}
    for action, beats in want.items():
        assert costs.time_of(content, content.actions[action], action)["beats"] == beats, action
    assert costs.beats_of(content, "steal") == costs.beats_of(content, "no_such_action") == 1 == content.config["time"]["durations"]["default"]
    assert costs.time_of(content, content.actions["steal"], "steal")["label"] == "6 min"
    assert costs.time_of(content, content.actions["work"], "work")["label"] == "4 h"


def test_taking_up_arms_is_a_counter_transaction_and_costs_no_time(content):
    assert costs.time_of(content, content.actions["arm_up"], "arm_up") == {"kind": "instant", "beats": 0, "label": costs.INSTANT_LABEL}


def test_the_table_is_checked(content):
    assert costs.time_problems(content) == []
    bad = copy.deepcopy(content)
    bad.config["time"]["durations"].update({"no_such_action": 3, "work": 0, "arm_up": 5})
    problems = " | ".join(costs.time_problems(bad))
    assert "no_such_action: is not an action" in problems and "durations.work: must be a whole number" in problems and "durations.arm_up: that action is instant" in problems
    del bad.config["time"]["durations"]["default"]
    assert "needs a `default`" in " | ".join(costs.time_problems(bad))


# --- rest in the open --------------------------------------------------------------------------------------------------------

def _hurt(hero, world, share):
    most = wounds(world, hero)[1]
    hero.hp = most * share
    return most


def test_rest_in_the_open_is_free_and_gives_back_half_an_inns_hour(started):
    world, content, hero, dungeon = started
    most = _hurt(hero, world, 0.4)
    coin = hero.wealth
    entry = next(e for e in session.player_view(PLAYER)["menu"] if e["action"] == "rest_open")
    assert entry["eligible"] and entry["time"]["beats"] == 10 and entry["cost"]["coin"] == 0
    done = session.skip(PLAYER, choose={"action": "rest_open", "target": None})
    assert done["stopped_because"] == "done" and done["beats"] in (10, 11)   # the hour, and the beat the choice is taken up in (as for a shift)
    inn = content.config["location"]["rest_hour"]["heal"]
    assert wounds(world, hero)[0] == pytest.approx(most * (0.4 + inn * 0.5))   # half of the inn's quarter
    assert hero.wealth == coin
    assert any("rest in the open" in e.text for e in world.events if e.actor == hero.id)


def test_rest_in_the_open_is_refused_when_there_is_nothing_to_recover_and_to_the_busy(started):
    world, content, hero, dungeon = started
    hero.hp = -1.0   # never hurt
    hero.mp = 10 ** 6
    entry = next(e for e in session.player_view(PLAYER)["menu"] if e["action"] == "rest_open")
    assert not entry["eligible"] and entry["reason"] == "you are already rested"
    with pytest.raises(ValueError):
        session.skip(PLAYER, choose={"action": "rest_open", "target": None})
    _hurt(hero, world, 0.5)
    hero.shift = {"kind": "work", "label": "x", "employer": "", "place": hero.place, "wage": 0.0, "until": world.cycle + 5, "fund": ""}
    assert sleeping.open_rest_refusal(world, content, hero) == "you are busy"
    hero.shift = None


def test_a_cpu_person_never_rests_in_the_open(started):
    world, content, hero, dungeon = started
    other = next(n for n in world.npcs.values() if not n.controlled_by and "wild" not in n.tags)
    assert "rest_open" not in __import__("worldgod.agents", fromlist=["x"]).available_actions(other, world, content)
    assert sleeping.open_rest_refusal(world, content, other) == "only a player's character rests by choice"


def test_rest_until_says_how_long_each_aim_takes_and_what_it_costs(started):
    world, content, hero, dungeon = started
    _hurt(hero, world, 0.5)
    hero.mp = 0.0
    view = session.rest_view(PLAYER, {})
    options = {o["id"]: o for o in view["options"]}
    openrow = options["rest_open"]
    rows = {u["id"]: u for u in openrow["until"]}
    assert set(rows) == {"healed", "rested", "morning"}
    assert rows["healed"]["hours"] == 4 and rows["healed"]["beats"] == 40 and rows["healed"]["fee"] == 0   # half the hit points at an eighth an hour
    assert rows["rested"]["hours"] == 8 and rows["rested"]["time"]["label"] == "8 h"                          # mana is the slower: all of it at an eighth an hour
    assert "until" not in options.get("rest_at_guild", {})   # a full rest at the guild is one rest: nothing to repeat
    inn = options.get("rest_at_inn")
    if inn and inn["eligible"]:
        assert {u["id"]: u["hours"] for u in inn["until"]}["healed"] == 2 and inn["until"][0]["fee"] == pytest.approx(inn["until"][0]["hours"] * content.config["location"]["rest_hour"]["fee"])


def test_rest_until_leaves_out_an_aim_that_has_nothing_to_do(started):
    world, content, hero, dungeon = started
    hero.hp = -1.0
    hero.mp = 0.0   # only mana is short
    rows = {u["id"] for u in rest.until_rows(world, content, hero, "rest_open")}
    assert rows == {"rested", "morning"}
    _hurt(hero, world, 0.5)
    from worldgod.mana import pool
    hero.mp = pool(world, hero)
    assert {u["id"] for u in rest.until_rows(world, content, hero, "rest_open")} == {"healed", "morning"}   # "rested" would be the same as "healed"


# --- the waits ---------------------------------------------------------------------------------------------------------------

def test_the_waits_are_the_fixed_lengths_the_times_of_day_and_what_the_place_gives(started):
    world, content, hero, dungeon = started
    world.cycle = 100   # 10:00
    waits = playerview.location(world, content, hero, world.cycle)["actions"]["wait"]["until"]
    by = {w["id"]: w for w in waits if w.get("id")}
    assert by["hour"]["beats"] == 10 and by["hour"]["label"] == "1 hour" and by["hour"]["group"] == "length" and by["hour"]["hour"] is None
    assert by["three_hours"]["beats"] == 30 and by["three_hours"]["time"]["label"] == "3 h"
    assert by["morning"]["group"] == "clock" and by["morning"]["hour"] == sleeping.wake_hour(content)
    assert by["noon"]["beats"] == 20 and by["noon"]["group"] == "clock" and by["evening"]["beats"] == 80
    assert [w["beats"] for w in waits] == sorted(w["beats"] for w in waits)


def test_a_time_of_day_too_far_off_is_not_offered(started):
    world, content, hero, dungeon = started
    world.cycle = 130   # 13:00: noon is a day away
    ids = {w.get("id") for w in playerview.location(world, content, hero, world.cycle)["actions"]["wait"]["until"]}
    assert "noon" not in ids and {"hour", "three_hours", "evening"} <= ids


def test_the_state_tells_the_page_how_long_a_day_is(started):
    world, content, hero, dungeon = started
    clock = session.player_view(PLAYER)["clock"]
    assert clock == {"beats_per_day": 240, "minutes_per_beat": 6.0, "custom_max_beats": 480}


# --- the stops that need the player: each made to happen ---------------------------------------------------------------------

def _at(monkeypatch, beat, make):
    """On the given beat, `make(world)` happens as part of it (as the world's own doing would)."""
    real = session.run_cycle

    def wrapped(w, content, intents=(), progress=None):
        events = real(w, content, intents, progress=progress)
        if w.cycle == beat:
            make(w)
        return events

    monkeypatch.setattr(session, "run_cycle", wrapped)


def _calm(world, hero):
    """Nothing else about the hero to stop a wait: they know everyone and are in no danger."""
    hero.met = sorted(o.id for o in world.npcs.values() if o.id != hero.id)


def test_a_class_offer_stops_a_wait(started, monkeypatch):
    world, content, hero, dungeon = started
    _calm(world, hero)
    giver = next(n for n in world.npcs.values() if not n.controlled_by)
    cls = next(c for c in content.classes if c != hero.cls and not content.classes[c].get("special"))
    _at(monkeypatch, world.cycle + 4, lambda w: offers.offer_class(w, content, hero, cls, giver.id, w.cycle))
    done = session.skip(PLAYER, until={"beats": 60})
    assert done["stopped_because"] == "offer" and done["beats"] == 4 and giver.name in done["detail"]


def test_an_elder_found_in_a_hunt_stops_a_wait(started, monkeypatch):
    world, content, hero, dungeon = started
    _calm(world, hero)
    wild = next(iter(content.wild))
    rep = {"name": content.wild[wild]["label"], "kind": wild, "surprise": True, "level": hero.level}
    _at(monkeypatch, world.cycle + 3, lambda w: offers.offer_hunt(w, content, hero, rep, w.cycle - 3, w.cycle))
    done = session.skip(PLAYER, until={"beats": 60})
    assert done["stopped_because"] == "offer" and done["beats"] == 3 and "elder" in done["detail"]


def test_going_hungry_stops_a_wait(started):
    world, content, hero, dungeon = started
    _calm(world, hero)
    hero.wealth = 0.0
    world.coin_minted = 0.0 + sum(1 for _ in ())   # (the books are not the point here: the ledger check is not run)
    weekly = content.config["time"]["clocks"]["weekly_every"]
    world.cycle = weekly - 6   # the food is bought on the weekly tick
    done = session.skip(PLAYER, until={"beats": 40})
    assert hero.id in world.unfed
    assert done["stopped_because"] == "hungry" and "going hungry" in done["detail"]
    again = session.skip(PLAYER, until={"beats": 10})   # already hungry: it is not news every beat
    assert again["stopped_because"] == "elapsed"


def test_a_levy_you_set_up_stops_a_wait_when_it_comes_in(started):
    world, content, hero, dungeon = started
    _calm(world, hero)
    from worldgod import money
    slow = content.config["time"]["clocks"]["slow_every"]
    world.cycle = slow - 6
    money.queue_levy(world, hero.region, 1.0, ("person", hero.id), "levy: test")
    assert playerview.pending_levy(world, content, hero)["count"] == 1
    done = session.skip(PLAYER, until={"beats": 40})
    assert done["stopped_because"] == "levy" and done["beats"] <= 6 and playerview.pending_levy(world, content, hero) is None


def test_a_companion_joining_leaving_or_catching_up_stops_a_wait(started, monkeypatch):
    world, content, hero, dungeon = started
    _calm(world, hero)
    mate = _adventurer_here(world, content, hero)
    locations.put(world, hero, mate.site, mate.place)
    _at(monkeypatch, world.cycle + 3, lambda w: party.apply(w, content, hero.id, [mate.id]))
    done = session.skip(PLAYER, until={"beats": 60})
    assert done["stopped_because"] == "party" and mate.name in done["detail"] and "joined" in done["detail"]
    monkeypatch.undo()
    _at(monkeypatch, world.cycle + 3, lambda w: party.apply(w, content, hero.id, []))
    done = session.skip(PLAYER, until={"beats": 60})
    assert done["stopped_because"] == "party" and "left" in done["detail"]


def test_a_companion_who_was_on_the_way_catches_up_and_that_stops_a_wait(started):
    world, content, hero, dungeon = started
    _calm(world, hero)
    mate = _adventurer_here(world, content, hero, same_site=False)
    far = next(p for p in world.places.values() if p.site != hero.site and p.site in world.sites and world.sites[p.site].kind == "settlement"
               and world.zones[world.sites[p.site].zone].region == hero.region)
    locations.put(world, mate, far.site, far.id)
    session.set_party(PLAYER, [mate.id])
    row = next(f for f in session.dungeon_options(PLAYER)["followers"] if f["id"] == mate.id)
    assert row["coming"] and row["arrives_in"] > 0
    done = session.skip(PLAYER, until={"beats": row["arrives_in"] + 60})
    assert done["stopped_because"] in ("party", "goal"), done   # (the goal may move on at the same beat: either way the player is told)
    assert done["beats"] <= row["arrives_in"] + 12 and next(f for f in session.dungeon_options(PLAYER)["followers"] if f["id"] == mate.id)["here"]


def test_an_order_that_is_ready_changes_the_goal_and_stops_a_wait():
    world, content, hero, smith = _start(coin=300.0)
    piece = _piece(world, hero)
    entry = next(e for e in session.player_view("p1")["menu"] if e["action"] == "commission_enhance" and e["eligible"])
    session.interact("p1", "commission_enhance", entry["target"], {"piece": piece.id})
    hero.met = sorted(o.id for o in world.npcs.values() if o.id != hero.id)
    done = session.skip("p1", until={"beats": 400})
    assert done["stopped_because"] == "goal" and "Collect" in done["detail"], done
    assert piece.ready


def test_a_sleeper_keeps_the_night_through_all_of_these(started, monkeypatch):
    world, content, hero, dungeon = started
    _calm(world, hero)
    world.cycle = 210   # 21:00
    giver = next(n for n in world.npcs.values() if not n.controlled_by)
    cls = next(c for c in content.classes if c != hero.cls and not content.classes[c].get("special"))
    hero.wealth = 20.0
    inn = next(p for p in world.sites[hero.site].places if world.places[p].kind == "inn") if any(world.places[p].kind == "inn" for p in world.sites[hero.site].places) else None
    if inn is None:
        pytest.skip("no inn in the hero's town")
    locations.put(world, hero, hero.site, inn)
    _at(monkeypatch, world.cycle + 8, lambda w: offers.offer_class(w, content, hero, cls, giver.id, w.cycle))
    done = session.skip(PLAYER, choose={"sleep": "inn"})
    assert done["stopped_because"] == "done" and hero.asleep_until < 0, done   # slept to the morning; the offer waits in the state
    assert any(o["id"] == f"class:{cls}" for o in session.player_view(PLAYER)["offers"])


def test_a_place_opening_is_not_a_stop(started):
    world, content, hero, dungeon = started
    _calm(world, hero)
    world.cycle = 60   # 06:00
    done = session.skip(PLAYER, until={"hour": 9})
    assert done["stopped_because"] == "elapsed", done


# --- the news window, in a fast-forward --------------------------------------------------------------------------------------

def test_a_fast_forward_keeps_the_events_the_news_reads(started):
    world, content, hero, dungeon = started
    world.events.append(Event(cycle=world.cycle, kind="wild", text="A feral slime appears near the marsh.", actor=None))
    marker = world.cycle
    session.fast_forward(2, "day")   # 480 beats: the default trim (240) would have dropped the rumour
    assert any(e.cycle == marker and e.text.startswith("A feral slime") for e in world.events)
    window = content.config["knowledge"]["news"]["window_days"]
    assert session.news_policy(content)["events_beats"] == window * content.config["time"]["clocks"]["slow_every"] + 1
    retention.trim(world, session.news_policy(content))


# --- the "Loading" stall: a read made while a beat runs ----------------------------------------------------------------------

def test_a_page_read_waits_for_the_beat_in_hand_and_sees_the_world_whole(started):
    import threading
    import time
    in_beat, let_go, got = threading.Event(), threading.Event(), []

    def beat():  # a request that is changing the world holds it
        with session._held():
            in_beat.set()
            let_go.wait(10)

    def read():
        with session.reading():
            got.append(time.monotonic())

    beater = threading.Thread(target=beat)
    beater.start()
    assert in_beat.wait(5)
    reader = threading.Thread(target=read)
    reader.start()
    reader.join(0.3)
    assert reader.is_alive() and not got       # the read is waiting for the beat, not looking at it
    freed = time.monotonic()
    let_go.set()
    reader.join(5)
    beater.join(5)
    assert got and got[0] >= freed             # and gets in the moment the beat is done


def test_reads_are_answered_while_a_fight_waits_for_the_player_but_another_change_to_the_world_still_waits(started):
    import threading
    import time
    from worldgod.seat import Seat
    seat = Seat(patience=5.0)
    waiting, outcome = threading.Event(), {}

    def beat():  # a beat in a fight that waits on the player's turn
        with session._held():
            waiting.set()
            outcome["answer"] = seat.ask({"id": "room-0", "options": ["fight", "retreat"]})

    beater = threading.Thread(target=beat)
    beater.start()
    assert waiting.wait(5)
    time.sleep(0.2)
    with session.reading():                    # parked: the read is not kept waiting for the player
        pass
    def change():
        with session._held():
            outcome["other"] = "in"

    other = threading.Thread(target=change, daemon=True)
    other.start()
    other.join(0.3)
    assert other.is_alive()                    # a change to the world is still held back until the beat is over
    seat.act({"kind": "room", "choice": "fight"})
    beater.join(5)
    assert outcome["answer"]["choice"] == "fight" and not beater.is_alive()
    other.join(5)
    assert outcome.get("other") == "in"


@pytest.mark.parametrize("readers", [1, 3])
def test_the_play_page_state_answers_every_time_while_a_long_skip_runs(started, readers):
    """The page asks for its state while the world runs a stretch of beats (the loop in screen_location). Every ask must come back whole, with one
    reader and with three at once."""
    import json
    import threading
    import urllib.request
    from worldgod import studio
    world, content, hero, dungeon = started
    server = studio.StudioServer(("127.0.0.1", 0), studio.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    failures, answers, running = [], [], [True]

    def ask():
        while running[0]:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/player/state?player={PLAYER}", timeout=30) as reply:
                    answers.append(json.loads(reply.read())["cycle"])
            except Exception as error:  # a dropped connection, a reset, a 500
                failures.append(repr(error))

    threads = [threading.Thread(target=ask, daemon=True) for _ in range(readers)]
    for reader in threads:
        reader.start()
    try:
        for _ in range(3):
            session.skip(PLAYER, until={"beats": 120})
    finally:
        running[0] = False
        for reader in threads:
            reader.join(10)
        server.shutdown()
        server.server_close()
    assert len(answers) > 5 * readers and failures == [], failures[:3]
