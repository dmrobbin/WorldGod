"""A player's character in a live session: created, shown its menu, and given a choice that runs in the next cycle."""
from pathlib import Path

import pytest

from worldgod import creation, inputlog, session
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def started():
    session.start(CONTENT_DIR, "player-session", "none")
    session._state["characters"].clear()
    session._state["queued"].clear()
    yield
    session._state["characters"].clear()
    session._state["queued"].clear()


def _first_class():
    content = load_content(CONTENT_DIR)
    return creation.options(content)["classes"][0]["id"]


def test_a_character_is_created_with_a_menu(started):
    made = session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    view = session.player_view("p1")
    assert view["character"]["id"] == made["id"]
    assert view["menu"], "the character should have actions on its menu"
    assert all("eligible" in entry and "reason" in entry for entry in view["menu"])


def test_a_second_character_for_the_same_player_is_refused(started):
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    with pytest.raises(ValueError):
        session.create_character("p1", {"name": "Again", "classes": [_first_class()]})


def test_an_eligible_choice_is_taken_in_the_next_cycle(started):
    made = session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    entry = next(e for e in session.player_view("p1")["menu"] if e["eligible"])
    session.queue_action("p1", entry["action"], entry["target"])
    cycle = session.state()["cycle"] + 1
    session.advance(1)
    taken = [i for i in inputlog.intents_for(session.current()[0], cycle) if i.player_id == "p1"]
    assert len(taken) == 1
    assert taken[0].actor_id == made["id"] and taken[0].action_id == entry["action"]


def test_a_choice_not_on_the_menu_is_refused(started):
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    with pytest.raises(ValueError):
        session.queue_action("p1", "no_such_action", None)


def test_a_player_with_no_character_has_no_menu(started):
    view = session.player_view("p9")
    assert view["character"] is None
    with pytest.raises(ValueError):
        session.queue_action("p9", "anything", None)


def test_a_pending_pick_is_asked_before_the_cycle_and_answered_once(started):
    made = session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    world = session.current()[0]
    person = world.npcs[made["id"]]
    person.skills, person.active_skills = [], []
    from worldgod import skills as skills_module
    content = load_content(CONTENT_DIR)
    real = [s for s in sorted(content.skills) if skills_module.learnable(content, person, s)][:2]  # two skills the character may really take
    person.pending_picks = [
        {"id": "slot:test", "kind": "skill", "label": "Choose a skill",
         "options": [{"id": sid, "label": sid} for sid in real]}]
    with pytest.raises(session.WaitingForPlayer) as waiting:
        session.advance(1)
    assert waiting.value.prompts[0]["id"] == "slot:test"
    session.answer("p1", "slot:test", real[0])   # learnt at once, between two beats (cycle.apply_instant)
    assert real[0] in person.skills and not person.pending_picks
    session.advance(1)
    assert not session.pending_prompts()


def test_a_combat_choice_is_only_taken_on_the_players_turn_and_for_a_listed_target(started):
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    seat = session.current()[0].settings["seats"]["p1"]
    assert session.combat_view("p1") == {"waiting": False, "instance": None}   # "instance": the page header reads it while the party is inside a dungeon
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "brace"})
    seat.waiting_for = "tess"  # what the fight sets while it waits on this player's turn
    seat.view = {"actor": "tess", "actor_name": "Tess", "targets": [{"key": "orc", "name": "Orc"}]}
    assert session.combat_view("p1")["targets"][0]["key"] == "orc"
    with pytest.raises(ValueError):
        session.combat_act("p1", {"kind": "blow", "target": "nobody"})
    session.combat_act("p1", {"kind": "blow", "target": "orc"})
    assert seat.actions.get_nowait() == {"kind": "blow", "target": "orc"}
    seat.waiting_for, seat.view = None, None


def test_entering_a_dungeon_is_refused_unless_it_is_open_and_the_choices_are_real(started):
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    with pytest.raises(ValueError):
        session.queue_enter("p1", "no-such-dungeon", [], {})
    dungeon = session.dungeon_options("p1")["dungeons"]
    if dungeon:  # a dungeon is known here: a bad choice is still refused
        with pytest.raises(ValueError):
            session.queue_enter("p1", dungeon[0]["id"], [], {"loot": "burn"})
        with pytest.raises(ValueError):
            session.queue_enter("p1", dungeon[0]["id"], ["nobody-here"], {})


def test_the_player_view_carries_the_prompts_waiting_for_them(started):
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    session.ask("p1", "pick-x", "Choose", ["a", "b"])
    assert session.player_view("p1")["prompts"][0]["id"] == "pick-x"


def test_a_dungeon_above_the_characters_rank_is_shown_with_why_and_refused(started):
    session.start(CONTENT_DIR, "rank-test", "blacksmith")  # this scenario has dungeons known within a few cycles
    session._state["characters"].clear()
    for _ in range(3):
        session.advance(1)
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    options = session.dungeon_options("p1")
    too_high = [d for d in options["dungeons"] if not d["can_enter"]]
    if not too_high:
        pytest.skip("no dungeon above the character's rank is known here in this start")
    assert too_high[0]["why_not"].startswith("rank ")
    with pytest.raises(ValueError) as refused:
        session.queue_enter("p1", too_high[0]["id"], [], {})
    assert refused.value.args[0] == too_high[0]["why_not"]


def test_a_claimed_person_is_held_on_log_off_and_becomes_a_stand_in_when_absent(started):
    session.start(CONTENT_DIR, "claim-test", "none")
    people = session.claimable()
    assert people, "some unclaimed people should be free to take up"
    session.claim_npc("p1", people[0]["id"])
    assert session.character_of_player(session.current()[0], "p1") is not None
    from worldgod import locations
    person = session.character_of_player(session.current()[0], "p1")
    locations.put(session.current()[0], person, person.home, locations.home_place_id(person))  # they log off at home
    saved = session.log_off_character("p1")
    assert saved["held"] is True
    session.log_on_character("p1")
    world = session.current()[0]
    world.cycle += session.STAND_IN_AFTER_BEATS  # the player has been away this long
    session._check_stand_ins()
    assert session.character_of_player(world, "p1").stand_in is True


# --- the studio routes for travel and sleep ----------------------------------------------------------------------------

def _serve():
    import json
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer
    from worldgod import studio
    server = ThreadingHTTPServer(("127.0.0.1", 0), studio.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def call(method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(base + path, data=data, method=method, headers={"content-type": "application/json"})
        try:
            with urllib.request.urlopen(request) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)
    return server, call


def test_travel_and_sleep_routes_report_exits_and_take_choices(started):
    session.start(CONTENT_DIR, "travel-routes", "none")
    session._state["characters"].clear()
    session.create_character("p1", {"name": "Tess", "classes": [_first_class()]})
    server, call = _serve()
    try:
        status, view = call("GET", "/api/player/travel?player=p1")
        assert status == 200 and view["available"] is True
        assert view["minutes_per_beat"] == 6
        assert view["exits"]["zones"], "a character in the open should see at least one neighbouring zone"
        assert view["sleep"]["available"] in (True, False)
        assert view["asleep"] is False and view["queued"] is None

        zone = view["exits"]["zones"][0]["id"]
        status, done = call("POST", "/api/player/move", {"player": "p1", "to": {"type": "zone", "id": zone}})
        assert status == 200 and done["ok"] is True
        assert call("GET", "/api/player/travel?player=p1")[1]["queued"]["kind"] == "move"

        status, refused = call("POST", "/api/player/move", {"player": "p1", "to": {"type": "zone", "id": "nowhere"}})
        assert status == 400 and refused["ok"] is False and refused["error"]

        status, refused = call("POST", "/api/player/sleep", {"player": "p1", "at": "wake"})
        assert status == 400 and refused["error"] == "they are not asleep"

        status, refused = call("POST", "/api/player/sleep", {"player": "p1", "at": "moon"})
        assert status == 400 and refused["error"]
    finally:
        server.shutdown()
        server.server_close()


def test_travel_view_without_a_character_says_so(started):
    session.start(CONTENT_DIR, "travel-none", "none")
    session._state["characters"].clear()
    server, call = _serve()
    try:
        status, view = call("GET", "/api/player/travel?player=p9")
        assert status == 200 and view == {"available": False}
    finally:
        server.shutdown()
        server.server_close()
