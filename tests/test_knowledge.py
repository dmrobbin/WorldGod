"""G6: the play page shows only what the character knows (docs/KNOWLEDGE_G6.md).

The contract: what the player endpoints send carries none of the simulation's numbers. A field the page does not print is still one
`fetch` away, so the test looks at the JSON, not at the page. The god's view (`knowledge.set_god`) is the one switch that adds them back,
under a `god` key.

These are views only: nothing here runs a beat the digests would see.
"""
import json
import random
import threading
import time
from pathlib import Path

import pytest

from worldgod import creation, gods, knowledge, locations, session, starter, studio
from worldgod.content import load_content
from worldgod.combat import Combatant, fight, seated_controllers
from worldgod.seat import Seat

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"

# keys that are the simulation's, wherever they would appear in what a player is sent (the god block excepted)
FORBIDDEN = {"strength", "treasury", "realm_score", "drives", "spend", "faction_power", "goddesses", "traits", "hidden_traits", "decision"}
# a number about a person that belongs to the person it is about: only the character's own blocks may carry them
OWN_ONLY = {"power", "wealth"}
OWN_BLOCKS = {"character", "numbers", "equipment", "pending_levy"}


@pytest.fixture(autouse=True)
def god_off():
    knowledge.set_god(False)
    yield
    knowledge.set_god(False)


@pytest.fixture
def newcomer():
    """A new character at the capital's guild hall, in a world where nothing has been posted yet (the starter dungeon is made when they ask)."""
    session.start(CONTENT_DIR, "knowledge", "none")
    session._state["characters"].clear()
    world, content = session.current()
    cls = next(c["id"] for c in creation.options(content)["classes"] if content.classes[c["id"]].get("caste") == "combat")
    session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    locations.settle(world, content)
    hall = next(p for p in world.sites[hero.site].places if world.places[p].kind == "guild_hall")
    locations.put(world, hero, hero.site, hall)
    yield world, content, hero
    session._state["characters"].clear()


def player_answers() -> dict:
    """Everything the page can ask a player endpoint for, as it would be sent (through JSON)."""
    out = {"state": session.player_view(PLAYER), "dungeons": session.dungeon_options(PLAYER), "rooms": session.run_view(PLAYER),
           "combat": session.combat_view(PLAYER), "tree": session.tree_view(PLAYER), "travel": studio.travel_view(PLAYER),
           "claimable": {"people": session.claimable()}}
    try:
        out["map"] = session.map_view(PLAYER)
    except ValueError:
        pass
    return json.loads(json.dumps(out))


def walk(node, path=()):
    """Every (path, key, value) in a JSON tree, not descending into a `god` block."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "god":
                continue
            yield path, key, value
            yield from walk(value, path + (key,))
    elif isinstance(node, list):
        for i, item in enumerate(node):
            yield from walk(item, path + (i,))


def leaks(answers: dict) -> list:
    found = []
    for endpoint, answer in answers.items():
        for path, key, _ in walk(answer):
            if key in FORBIDDEN:
                found.append(f"{endpoint}: {'.'.join(map(str, path + (key,)))}")
            if key in OWN_ONLY and not (endpoint == "state" and path and path[0] in OWN_BLOCKS):
                found.append(f"{endpoint}: {'.'.join(map(str, path + (key,)))} (another person's number)")
    return found


# --- S0: the contract and the reproductions --------------------------------------------------------------------------------------------

def test_a_player_answer_carries_none_of_the_simulations_numbers(newcomer):
    session.interact(PLAYER, "read_notice_board", None)  # a dungeon is posted, so there is a dungeon to describe
    assert leaks(player_answers()) == []


def test_a_foe_in_a_fight_is_a_word_and_a_bar_not_hit_points():
    """The seat's own view keeps the numbers (the fight needs them); the answer the page gets does not."""
    content, hero, foes, seat, run = _fight_in_progress()
    try:
        view = session.combat_view(PLAYER)
        assert view["waiting"] and view["kind"] == "turn"
        for f in view["fighters"]:
            if f["side"] == "foes":
                assert not ({"hp", "max_hp", "potions"} & set(f)), f
            else:
                assert {"hp", "max_hp"} <= set(f)  # your own and your party's numbers are yours
        assert leaks({"combat": json.loads(json.dumps(view))}) == []
    finally:
        _end_fight(seat, run)


def test_the_gods_spend_is_not_part_of_the_players_story(newcomer):
    """Reading the board for the first time makes the starter dungeon, and the god's line about it ("... spend 1.2") is the world's, not theirs."""
    world, content, hero = newcomer
    rows = session.interact(PLAYER, "read_notice_board", None)["events"]
    assert any("notice board" in r["text"] for r in rows)
    assert not [r for r in rows if "spend" in r["text"] or "makes a" in r["text"]], rows
    assert any("spend" in e.text for e in world.events)  # it is still in the world's own stream


def test_a_stranger_is_not_a_companion_to_choose(newcomer):
    """Everyone with a fighter's class in the region used to be offered by name. Now: people they have met, and the guild's roster where they stand at the hall."""
    world, content, hero = newcomer
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind not in ("guild_hall",))
    locations.put(world, hero, hero.site, square)
    strangers = [o for o in world.npcs.values() if o.region == hero.region and o.id != hero.id and not o.hidden and o.id not in (hero.met or [])
                 and content.classes.get(o.cls, {}).get("caste") == "combat"]
    assert strangers, "the test is meaningful only if there are strangers in the region"
    listed = {c["id"] for c in session.dungeon_options(PLAYER)["companions"]}
    beside = {o.id for o in world.npcs.values() if o.place == hero.place}  # whoever stands with them can be asked
    assert listed <= set(hero.met or []) | beside, sorted(listed - set(hero.met or []) - beside)


def test_an_undiscovered_dungeon_is_not_drawn_on_the_map(newcomer):
    """The map's fog is by zone, and the home region's zones are all known, so a dungeon nobody has told them of used to be drawn (name, rank, status)."""
    world, content, hero = newcomer
    dungeon = _hidden_dungeon_in_the_home_region(world, content, hero)
    drawn = [p["name"] for p in session.map_view(PLAYER)["places"] if p["kind"] == "dungeon"]
    assert drawn == []


def test_a_dungeon_they_have_been_told_of_is_drawn(newcomer):
    world, content, hero = newcomer
    dungeon = _hidden_dungeon_in_the_home_region(world, content, hero)
    hero.known_sites.append(f"dungeon:{dungeon.id}")
    assert [p["name"] for p in session.map_view(PLAYER)["places"] if p["kind"] == "dungeon"]


def _hidden_dungeon_in_the_home_region(world, content, hero):
    from worldgod import dungeon_ops, sitelife
    from worldgod.gods import _spend_for
    god = next(g for g in sorted(world.gods.values(), key=lambda g: g.id) if g.domain == "dungeons")
    zone = next(z for z in sorted(world.zones.values(), key=lambda z: z.id) if z.region == hero.region and not z.settlement and not z.dungeon)
    dungeon = dungeon_ops.create(world, content, god.id, sorted(k for k, v in content.dungeons["themes"].items() if not v.get("lair"))[0],
                                 _spend_for(content, god, "F"), "knowledge-hidden", created=world.cycle)
    dungeon.zone, dungeon.known = zone.id, []  # in the home region, and word of it has reached no one
    zone.dungeon = dungeon.id
    sitelife.open_dungeon_site(world, dungeon)
    hero.known_sites = [s for s in (hero.known_sites or []) if s != f"dungeon:{dungeon.id}"]
    return dungeon


# --- S1: the god's view ---------------------------------------------------------------------------------------------------------------

def test_the_gods_view_is_off_by_default_and_its_numbers_ride_under_a_god_key(newcomer):
    session.interact(PLAYER, "read_notice_board", None)
    assert "god" not in session.player_view(PLAYER) and "god" not in session.dungeon_options(PLAYER)["dungeons"][0]
    knowledge.set_god(True)
    seen = session.player_view(PLAYER)["god"]
    assert "realm_score" in seen["overview"] and "treasury" in seen["overview"]["factions"][0] and "map" not in seen["overview"]
    entry = session.dungeon_options(PLAYER)["dungeons"][0]
    assert entry["god"]["strength"] > 0 and "strength" not in entry
    assert leaks(json.loads(json.dumps({"dungeons": session.dungeon_options(PLAYER), "state": session.player_view(PLAYER)}))) == []  # the contract ignores the god key


def test_the_gods_view_does_not_depend_on_the_mode(newcomer):
    for mode in ("adventure", "world"):
        session.set_mode(mode)
        assert "god" not in session.player_view(PLAYER)
        knowledge.set_god(True)
        assert "god" in session.player_view(PLAYER)
        knowledge.set_god(False)


def test_the_studio_takes_a_god_flag():
    assert "--god" in Path(studio.__file__).read_text(encoding="utf-8")


# --- S2: the easy leaks -----------------------------------------------------------------------------------------------------------------

def _stand_where_someone_is(world, hero, content=None):
    """Move the hero to a place in their town where someone with a trade is standing (a smith, a healer, an innkeeper), so there are people to name."""
    world.cycle = 90  # mid-morning: the shops are open and their people are in them
    locations.settle(world, content or session.current()[1])
    for pid in world.sites[hero.site].places:
        if any(o.place == pid and o.workplace == pid and o.id != hero.id and o.asleep_until < 0 for o in world.npcs.values()):
            locations.put(world, hero, hero.site, pid)
            if session.player_view(PLAYER)["location"]["here"]:
                return
    raise AssertionError("no place in town has anyone working in it")


def _dungeon(content, rank, strength):
    return type("D", (), {"rank": rank, "strength": strength})()


def test_a_dungeon_is_a_phrase_against_your_rank_and_its_place_in_its_band():
    content = load_content(CONTENT_DIR)
    words = content.config["knowledge"]["difficulty"]
    floors = content.config["ranks"]["strength_floor"]
    d = lambda rank, strength, own="F": knowledge.difficulty(content, _dungeon(content, rank, strength), own)
    assert d("F", 0.42) == words["fair"]  # F's band is 0 to 1.0: 0.42 is in the middle third
    assert d("F", 0.1) == words["easy"] and d("F", 0.9) == words["hard"]
    assert d("F", 0.333) == words["easy"] and d("F", 0.334) == words["fair"] and d("F", 0.667) == words["hard"]  # the cut points
    assert d("E", 1.0, "E") == words["easy"] and d("E", 2.0, "E") == words["hard"]
    assert d("D", 2.5) == words["far_above"] and d("E", 1.5) == words["above"]
    assert d("F", 0.5, "E") == words["below"] and d("F", 0.5, "D") == words["far_below"]
    assert d("A", floors["A"] + 0.1, "A") == words["easy"] and d("A", 20.0, "A") == words["hard"]  # the top rank has no ceiling: its band is as wide as B's
    assert knowledge.difficulty(content, _dungeon(content, "A", 12.0), "F") == words["far_above"]  # the brood lair


def test_the_dungeon_list_gives_words_not_a_strength(newcomer):
    world, content, hero = newcomer
    session.interact(PLAYER, "read_notice_board", None)
    entry = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["rank"] == "F")
    assert "strength" not in entry and entry["feel"] in content.config["knowledge"]["difficulty"].values()
    assert entry["rank"] == "F"  # the guild's letter stays


def test_a_menu_target_comes_with_its_name(newcomer):
    world, content, hero = newcomer
    _stand_where_someone_is(world, hero)
    menu = session.player_view(PLAYER)["menu"]
    named = [e for e in menu if e["target"] is not None]
    assert named and all(e["target_name"] and e["target_name"] != e["target"] for e in named)


def test_the_roster_at_the_guild_hall_shows_name_class_and_rank(newcomer):
    world, content, hero = newcomer
    people = session.dungeon_options(PLAYER)["companions"]  # they stand in the guild hall
    assert people and all({"name", "cls", "rank"} <= set(c) for c in people)
    assert not [k for c in people for k in c if k in ("power", "level", "wealth", "hp")]


def test_a_stranger_cannot_be_asked_to_follow_by_id(newcomer):
    world, content, hero = newcomer
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind != "guild_hall")
    locations.put(world, hero, hero.site, square)
    stranger = next(o for o in sorted(world.npcs.values(), key=lambda n: n.id) if o.region == hero.region and o.id != hero.id and not o.hidden
                    and o.id not in (hero.met or []) and o.place != hero.place
                    and content.classes.get(o.cls, {}).get("caste") == "combat")
    with pytest.raises(ValueError, match="do not know"):
        session.set_party(PLAYER, [stranger.id])


def test_a_place_they_have_not_heard_of_is_not_somewhere_they_can_name(newcomer):
    world, content, hero = newcomer
    dungeon = _hidden_dungeon_in_the_home_region(world, content, hero)
    assert f"dungeon:{dungeon.id}" not in [s["id"] for s in studio.travel_view(PLAYER)["exits"]["sites"]]
    with pytest.raises(ValueError, match="do not know"):
        session.queue_move(PLAYER, {"type": "site", "id": f"dungeon:{dungeon.id}"})


def test_the_open_ground_around_them_has_a_name(newcomer):
    world, content, hero = newcomer
    zones = studio.travel_view(PLAYER)["exits"]["zones"]
    assert zones and all(z["name"] and not z["name"].startswith("z-") for z in zones)


# --- S3: the fight ------------------------------------------------------------------------------------------------------------------------

def test_a_foe_reads_as_a_word_by_the_share_of_hit_points_left():
    content = load_content(CONTENT_DIR)
    c = lambda hp: knowledge.condition(content, hp, 100)
    assert c(100) == {"fraction": 1.0, "condition": "unhurt"} and c(75)["condition"] == "unhurt" and c(74)["condition"] == "hurt"
    assert c(40)["condition"] == "hurt" and c(39)["condition"] == "bloodied" and c(15)["condition"] == "bloodied"
    assert c(14)["condition"] == "near death" and c(1)["condition"] == "near death" and c(0) == {"fraction": 0.0, "condition": "down"}
    assert c(-5)["condition"] == "down"


def test_the_gods_view_adds_the_foes_numbers_to_a_fight():
    content, hero, foes, seat, run = _fight_in_progress()
    try:
        knowledge.set_god(True)
        view = session.combat_view(PLAYER)
        assert [f["max_hp"] for f in view["god"]["fighters"] if f["side"] == "foes"] == [60.0]
        assert not [f for f in view["fighters"] if f["side"] == "foes" and "max_hp" in f]
        mine = [f for f in view["fighters"] if f["side"] == "party"]
        assert mine and all("hp" in f and "potions" in f for f in mine)
    finally:
        knowledge.set_god(False)
        _end_fight(seat, run)


# --- S4: how someone looks, and how the realm stands ----------------------------------------------------------------------------------------

def test_someone_looks_weaker_or_stronger_by_their_power_over_yours():
    content = load_content(CONTENT_DIR)
    look = lambda other: knowledge.look(content, 10.0, other)
    assert look(4) == "looks much weaker than you" and look(7) == "looks weaker than you" and look(10) == "looks about your match"
    assert look(15) == "looks stronger than you" and look(30) == "looks much stronger than you" and look(400) == "looks far beyond you"
    assert look(5) == "looks weaker than you" and look(12.5) == "looks stronger than you"  # the cut points: a band starts at its lower edge
    assert knowledge.look(content, 0.0, 5) == "looks far beyond you"


def test_the_people_with_you_carry_a_look_and_no_numbers(newcomer):
    world, content, hero = newcomer
    _stand_where_someone_is(world, hero)
    here = session.player_view(PLAYER)["location"]["here"]
    assert here and all(p["look"].startswith("looks ") for p in here)
    assert leaks(json.loads(json.dumps({"state": session.player_view(PLAYER)}))) == []


def test_the_realm_is_words_and_the_inn_says_them(newcomer):
    world, content, hero = newcomer
    assert knowledge.realm_words(content, -90) != knowledge.realm_words(content, 0) != knowledge.realm_words(content, 90)
    assert knowledge.realm_words(content, 0) == "The realm is quiet, for now."
    inn = next(p for p in world.sites[hero.site].places if world.places[p].kind == "inn")
    locations.put(world, hero, hero.site, inn)
    world.pressure.score = -40.0
    told = next(r["text"] for r in session.interact(PLAYER, "ask_rumours", None)["events"] if "the talk is of" in r["text"])
    assert knowledge.realm_words(content, -40.0) in told
    assert "-40" not in told


# --- helpers for a seated fight --------------------------------------------------------------------------------------------------------

def _fight_in_progress():
    session.start(CONTENT_DIR, "knowledge-fight", "none")
    session._state["characters"].clear()
    world, content = session.current()
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = PLAYER
    session._state["characters"][PLAYER] = person.id
    seat = Seat()
    world.settings["seats"] = {PLAYER: seat}
    hero = Combatant(key=person.id, name="Tess", side="party", hp=40, max_hp=40, attack=3, armour=0.0, speed=20, potions=2)
    ally = Combatant(key="ann", name="Ann", side="party", hp=30, max_hp=30, attack=3, armour=0.0, speed=5, potions=1)
    foes = [Combatant(key="bog", name="Bog", side="foes", hp=60, max_hp=60, attack=1, armour=0.0, speed=1, potions=3)]
    live = {"log": [], "round": 0}
    controllers = seated_controllers(world, [hero, ally], foes, can_flee=False, live=live)
    run = threading.Thread(target=lambda: fight(content, random.Random(7), [hero, ally], foes, can_flee=False, controllers=controllers, live=live))
    run.start()
    deadline = time.time() + 30
    while seat.view is None and time.time() < deadline:
        time.sleep(0.002)
    return content, hero, foes, seat, run


def _end_fight(seat, run):
    deadline = time.time() + 60
    while run.is_alive() and time.time() < deadline:
        if seat.view is not None:
            seat.view = None
            seat.act({"kind": "brace"})
        time.sleep(0.002)
    run.join(timeout=60)
    session._state["characters"].clear()


# --- the guild roster, site names and a party that cannot be made ------------------------------------------------------------------------

def test_a_dungeons_site_is_named_like_a_name(newcomer):
    world, content, hero = newcomer
    session.interact(PLAYER, "read_notice_board", None)
    names = [s.name for s in world.sites.values() if s.kind == "dungeon"]
    assert names and all(n == " ".join(w.capitalize() for w in n.split(" ")) for n in names), names


def test_the_studio_answers_a_party_that_cannot_be_made_with_a_refusal_never_a_500(newcomer, monkeypatch):
    import http.client
    world, content, hero = newcomer
    server = studio.StudioServer(("127.0.0.1", 0), studio.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]

    def post(body):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        connection.request("POST", "/api/player/party", json.dumps(body), {"content-type": "application/json"})
        answer = connection.getresponse()
        return answer.status, json.loads(answer.read())

    try:
        assert post({"player": PLAYER, "companions": ["nobody"]})[0] == 400  # an ordinary refusal
        monkeypatch.setattr(session, "set_party", lambda *a: {}["missing"])  # and a failure nobody foresaw is still words, not a 500
        status, answer = post({"player": PLAYER, "companions": []})
        assert status == 400 and answer["ok"] is False and "KeyError" in answer["error"]
    finally:
        server.shutdown()
        server.server_close()


# --- small fixes after the first browser check ------------------------------------------------------------------------------------------

def test_a_new_characters_roster_is_not_empty_before_the_first_tick():
    session.start(CONTENT_DIR, "knowledge-roster", "none")
    session._state["characters"].clear()
    world, content = session.current()
    cls = next(c["id"] for c in creation.options(content)["classes"] if content.classes[c["id"]].get("caste") == "combat")
    session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
    assert world.cycle == 0 and all(n.zone for n in world.npcs.values() if "wild" not in n.tags or n.zone)
    hero = world.npcs[session._state["characters"][PLAYER]]
    hall = next(p for p in world.sites[hero.site].places if world.places[p].kind == "guild_hall")
    locations.put(world, hero, hero.site, hall)
    assert session.dungeon_options(PLAYER)["companions"]
    session._state["characters"].clear()


def test_a_refused_enter_is_an_answer_not_an_error(newcomer):
    import http.client
    world, content, hero = newcomer
    server = studio.StudioServer(("127.0.0.1", 0), studio.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        connection.request("POST", "/api/player/enter", json.dumps({"player": PLAYER, "dungeon": "nowhere", "companions": []}), {"content-type": "application/json"})
        answer = connection.getresponse()
        body = json.loads(answer.read())
        assert answer.status == 200 and body["ok"] is False and body["error"]
    finally:
        server.shutdown()
        server.server_close()
