"""G8, the engine side (docs/GUIDANCE_G8.md): starting classes and their cards, a new game, the party list order, the goal line from the first sign-on to
the first cleared dungeon (played, with the player's own turns), the result summary, the fallen state, the Help window's commands and the first-hour
lines. The page is Lumi's; these are the shapes it reads."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from worldgod import creation, help as helptext, party, session, story
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _new(cls="fighter", name="Tess"):
    session.new_game(CONTENT_DIR)
    session._state["characters"].clear()
    session.create_character(PLAYER, {"name": name, "classes": [cls]}, starting_only=True)
    return session.current()


# --- starting classes, cards and a new game -------------------------------------------------------------------------------------------------

def test_a_new_player_chooses_among_every_basic_class_and_fighter_is_the_default(content):   # ten until the Duelist merged into the Rogue (G14 T5b), ten again with the Archer (G14 T19), twelve with the two Clerics (G14 T21)
    cards = creation.starting_cards(content)
    ids = [c["id"] for c in cards["classes"]]
    assert len(ids) == 27 and cards["default"] == "fighter"   # twelve combat, one laborer, fourteen noble (T46)
    assert all(content.classes[i].get("tier", "basic") == "basic" and content.classes[i].get("caste") in ("combat", "laborer", "noble") for i in ids)
    assert sum(1 for i in ids if content.classes[i].get("caste") == "combat") == 12
    assert [c["id"] for c in cards["classes"] if c["default"]] == ["fighter"]


def test_every_card_says_what_the_class_is_and_what_it_starts_with(content):
    for card in creation.starting_cards(content)["classes"]:
        assert card["label"] and card["role"], card["id"]
        assert card["abilities"] or card["caste"] == "laborer", card["id"]   # the villager has no skill yet (the labour rework gives it some)
        for ability in card["abilities"]:
            assert {"id", "label", "kind", "description"} <= set(ability) and "sure" not in ability  # no stat gates a skill: every one is theirs from the start
        assert card["kit"], card["id"]  # the basic kit it is dressed in


def test_the_create_route_refuses_an_advanced_class_but_the_studio_may_make_one(content):
    session.new_game(CONTENT_DIR)
    advanced = next(c for c, spec in content.classes.items() if spec.get("tier") != "basic" and spec.get("caste") == "combat")
    with pytest.raises(ValueError):
        session.create_character(PLAYER, {"name": "A", "classes": [advanced]}, starting_only=True)
    made = session.create_character(PLAYER, {"name": "A", "classes": [advanced]})
    assert made["cls"] == advanced


def test_a_new_game_uses_the_default_seed_scenario_none_and_adventure_mode(content):
    answer = session.new_game(CONTENT_DIR)
    settings = content.config["new_game"]
    assert (answer["seed"], answer["scenario"], answer["mode"]) == (settings["seed"], "none", "adventure")
    assert answer["cycle"] == 0 and answer["time"]["clock"] == "00:00"  # a game begins at midnight
    assert answer["classes"]["default"] == "fighter" and "intro" in answer
    assert session.mode() == "adventure"
    assert session.new_game(CONTENT_DIR, "otherworld")["seed"] == "otherworld"


# --- the party list ------------------------------------------------------------------------------------------------------------------------

def test_the_party_list_is_ordered_by_closeness_to_the_players_level_and_marks_the_far_beyond(content):
    world, _ = _new()
    hero = world.npcs[session._state["characters"][PLAYER]]
    near = next(p for p in world.npcs.values() if p.id != hero.id)
    for other in list(world.npcs.values())[:40]:
        if other.id == hero.id:
            continue
        fit = party.fit(content, hero, other)
        assert fit["fit"] in ("weaker", "suits", "stronger", "far_beyond") and fit["fit_label"]
    assert party.fit(content, hero, near)["look"]
    ordered = sorted((p for p in world.npcs.values() if p.id != hero.id), key=lambda o: party.closeness_key(hero, o))
    keys = [party.closeness_key(hero, o)[:2] for o in ordered]
    assert keys == sorted(keys)


# --- the goal line, played ----------------------------------------------------------------------------------------------------------------

def _do(step):
    kind = step["kind"]
    if kind == "action":
        if step.get("time", {}).get("kind") == "instant":
            return session.interact(PLAYER, step["action"], step.get("target"))
        return session.skip(PLAYER, choose={"action": step["action"], "target": step.get("target")})
    if kind == "move":
        return session.skip(PLAYER, choose={"move": step["to"]})
    if kind == "wait":
        return session.skip(PLAYER, until={"beats": step["beats"]})
    if kind == "party":
        return session.set_party(PLAYER, step["companions"])
    raise AssertionError(f"a step of kind {kind} was not expected here")


def _played_run(step):
    """Enter a dungeon with the goal's own step and answer every turn the fight asks for: the player's own turns."""
    session.queue_enter(PLAYER, step["dungeon"], step["companions"], {})
    out, turns = {}, []
    worker = threading.Thread(target=lambda: out.update(r=session.skip(PLAYER)), daemon=True)
    worker.start()
    deadline = time.time() + 600
    while worker.is_alive() and time.time() < deadline:
        view = session.combat_view(PLAYER)
        if not view.get("waiting"):
            time.sleep(0.03)
            continue
        if view["kind"] == "room":
            session.combat_act(PLAYER, {"kind": "room", "choice": view["prompt"]["options"][0]})
        else:
            turns.append(view)
            targets = view.get("targets") or []
            session.combat_act(PLAYER, {"kind": "blow", "target": targets[0]["key"]} if targets else {"kind": "brace"})
    worker.join(5)
    return out["r"], turns


def _goal():
    return session.player_view(PLAYER)["goal"]


def test_the_first_dungeon_is_played_by_following_the_goal_line_and_ends_with_a_summary_and_a_way_back():
    world, content = _new()
    seen = []
    for _ in range(40):  # follow the goal's own step until it is the one that goes in
        goal = _goal()
        seen.append(goal["step"]["kind"])
        if goal["step"]["kind"] == "enter":
            break
        if goal["step"]["kind"] == "action" and goal["step"].get("action") == "sign_on_guild":
            session.answer_offer(PLAYER, "sign_on", True)
            continue
        _do(goal["step"])
    assert "party" in seen and "wait" in seen, seen  # companions were asked, then waited for
    step = _goal()["step"]
    assert step["kind"] == "enter" and step["dungeon"] and step["companions"]
    result, turns = _played_run(step)
    assert turns, "the player took no turn of their own in the dungeon"
    assert all(t["actor"] == session._state["characters"][PLAYER] for t in turns)
    summary = result["run_summary"]
    assert summary and summary["outcome"] in ("cleared", "retreated", "wiped") and summary["lines"] and summary["title"]
    assert session.run_view(PLAYER)["run"]["summary"]["title"] == summary["title"]
    flat = str(summary).lower()
    assert "hp" not in flat and "power" not in flat and "max_hp" not in flat  # no hit points and no power numbers
    if summary["outcome"] == "cleared":
        assert summary["rank_progress"]["line"] and summary["coin"] >= 0
        assert _goal()["step"]["kind"] == "move"  # the way back is one button
        label = _goal()["step"]["label"].lower()
        assert "town" in label or "head back" in label or "infirmary" in label   # a level-1 hero comes out hurt: the way on is the infirmary


def test_the_goal_never_points_at_a_dungeon_above_the_characters_rank():
    world, content = _new()
    for _ in range(12):
        goal = _goal()
        step = goal["step"] or {}
        if step.get("dungeon"):
            assert world.dungeons[step["dungeon"]].rank == "F"
            return
        if step.get("action") == "sign_on_guild":
            session.answer_offer(PLAYER, "sign_on", True)
            continue
        if step["kind"] in ("action", "move", "wait", "party"):
            _do(step)
        else:
            break


def test_a_skip_in_place_is_not_stopped_by_a_wound_that_is_not_there():
    world, _ = _new()
    person = world.npcs[session._state["characters"][PLAYER]]
    assert person.hp == -1  # nothing has hurt them yet: the stored value is the 'untouched' marker
    answer = session.skip(PLAYER, until={"beats": 5})
    assert answer["stopped_because"] == "elapsed"


# --- a fallen character ----------------------------------------------------------------------------------------------------------------------

def test_the_log_and_the_journal_still_open_after_a_death_and_give_the_cause():
    from worldgod import succession
    world, content = _new()
    person = world.npcs[session._state["characters"][PLAYER]]
    person.cause_of_harm = "from wounds taken in the insects dungeon"
    succession._die(world, content, person, world.cycle)
    view = session.player_view(PLAYER)
    assert view["fallen"] and view["goal"]["step"]["kind"] == "create"
    note = view["fallen_note"]
    assert note["cause"] and note["name"] == "Tess" and note["summary"]
    log = session.log_view(PLAYER, {})
    assert log["fallen"]["cause"] == note["cause"]
    assert "fallen" in str(log).lower()  # the last line of their own log says what happened
    journal = session.journal_view(PLAYER)
    assert journal["fallen"]["cause"] == note["cause"] and journal["goal"]["step"]["kind"] == "create"


# --- Help: every command, and the first-hour lines ------------------------------------------------------------------------------------------

def test_help_lists_every_player_command_with_an_id_a_verb_and_its_help(content):
    view = helptext.view(content)
    commands = view["commands"]
    ids = {c["id"] for c in commands}
    assert {"sleep_at_inn", "sleep_at_home", "log_off"} <= ids
    assert {"sign_on_guild", "buy_potion", "treat_wounds"} <= ids
    assert not ids & {"keep_order", "patrol"}  # the realm's levers are not a player's commands
    for c in commands:
        assert {"id", "kind", "verb", "group", "where", "help", "written"} == set(c)
        assert c["verb"].strip()
    assert view["commands_total"] == len(commands)
    assert {c["id"] for c in helptext.view(content, q="potion")["commands"]} <= ids


def test_first_hour_content_is_the_six_lines_and_empty_lines_are_not_said(content):
    assert helptext.help_problems(content) == []
    assert sorted(r["id"] for r in content.help["first_hour"]) == sorted(helptext.FIRST_HOUR)
    if all(not r["text"] for r in content.help["first_hour"]):  # until Daryl writes them nothing is said
        world, _ = _new()
        person = world.npcs[session._state["characters"][PLAYER]]
        assert session.current()[0] is world and not any(r.get("once") for r in person.story or [])


def test_a_written_first_hour_line_is_said_once_to_the_character(content, monkeypatch):
    fake = {**content.help, "first_hour": [{**r, "text": f"Line {r['id']}."} for r in content.help["first_hour"]]}
    monkeypatch.setattr(content, "help", fake, raising=False)
    world, loaded = _new()
    monkeypatch.setattr(loaded, "help", fake, raising=False)
    person = world.npcs[session._state["characters"][PLAYER]]
    person.story = []
    assert story.say_once(person, "begin", 0, loaded) == "Line begin."
    assert story.say_once(person, "begin", 1, loaded) == ""  # said already
    assert [r["once"] for r in person.story] == ["begin"]


# --- the studio routes the page calls ---------------------------------------------------------------------------------------------------------

def _serve():
    import json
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


def test_the_routes_start_a_game_offer_the_cards_refuse_an_advanced_class_and_list_the_commands(content):
    advanced = next(c for c, spec in content.classes.items() if spec.get("tier") != "basic" and spec.get("caste") == "combat")
    server, call = _serve()
    try:
        status, game = call("POST", "/api/session/newgame", {})
        assert status == 200 and game["ok"] and game["scenario"] == "none" and game["mode"] == "adventure" and game["classes"]["default"] == "fighter"
        status, options = call("GET", "/api/player/options")
        assert status == 200 and options["default"] == "fighter" and len(options["classes"]) == 27
        status, refused = call("POST", "/api/player/create", {"player": "p1", "spec": {"name": "Tess", "classes": [advanced]}})
        assert status == 400 and not refused["ok"] and "begins as" in refused["error"]
        status, made = call("POST", "/api/player/create", {"player": "p1", "spec": {"name": "Tess", "classes": ["fighter"]}})
        assert status == 200 and made["ok"] and made["mode"] == "adventure" and made["character"]["first_hour"] == [t for t in (helptext.first_hour_line(content, k) for k in ("begin", "midnight")) if t]
        status, helpview = call("GET", "/api/player/help")
        assert status == 200 and len(helpview["commands"]) > 70 and {"id", "verb", "help"} <= set(helpview["commands"][0])
    finally:
        server.shutdown()
        server.server_close()
