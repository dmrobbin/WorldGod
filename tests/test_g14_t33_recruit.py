"""G14 T33: the Recruit window. One Recruit row where ask_along was offered, the per-person rows unlisted, a list of everyone ask_along would accept, read-only, and the asking done by
ask_along itself (so no chance, term or party rule is the window's)."""
import json
from pathlib import Path

import pytest

from test_sign_on_flow import PLAYER, _fresh, _halls
from worldgod import agents, knowledge, locations, party, recruit, session
from worldgod.rules import requirements_met

PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _at_hall(world, content, hero):
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    locations.note_met(world)
    session.interact(PLAYER, "sign_on_guild", None)
    return hall


def _menu(world, content, hero):
    return agents.player_menu(world, content, hero, adventure=True)


def _view():
    return session.menu_view("recruit", PLAYER, {})


def _snapshot(world, hero):
    return json.dumps({"cycle": world.cycle, "events": len(world.events), "parties": world.settings.get("parties"), "gather": world.settings.get("gathering"),
                       "hero": [hero.hp, hero.wealth, hero.place, hero.met, hero.seen, hero.story], "log": world.input_log, "instants": world.instant_log}, default=str, sort_keys=True)


# --- the row -----------------------------------------------------------------------------------------------------------------------------------

def test_one_recruit_row_and_no_per_person_ask_rows_in_the_lists(hero_world):
    world, content, hero = hero_world
    _at_hall(world, content, hero)
    menu = _menu(world, content, hero)
    recruits = [e for e in menu if e["action"] == "recruit"]
    assert len(recruits) == 1 and recruits[0]["eligible"] and not recruits[0].get("unlisted") and recruits[0]["target"] is None
    asks = [e for e in menu if e["action"] == "ask_along"]
    assert asks and all(e.get("unlisted") is True for e in asks)         # still on the menu, for the window and the engine, and skipped by every list
    assert [e for e in menu if e["action"] == "ask_along" and e["target"] and not e.get("unlisted")] == []


def test_away_from_the_hall_and_the_inns_the_row_says_where_fighters_are_asked_and_the_way(hero_world):
    world, content, hero = hero_world
    row = next(e for e in _menu(world, content, hero) if e["action"] == "recruit")
    assert not row["eligible"] and row["reason"] == "fighters are asked at the guild hall or an inn"
    assert row["next_step"] and row["next_step"]["kind"] in ("move", "info")
    assert recruit.gate(world, content, hero) == row["reason"]
    assert _view()["refusal"] == row["reason"] and _view()["people"] == []


def test_the_computers_never_see_the_recruit_action_and_the_content_check_passes(hero_world):
    world, content, hero = hero_world
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.archetype in content.archetypes)
    assert "recruit" not in agents.available_actions(cpu, world, content)
    assert recruit.problems(content) == []
    assert content.actions["recruit"]["time"]["kind"] == "instant" and content.actions["ask_along"]["time"]["kind"] == "instant"   # the same time cost as asking one person


# --- who is listed -----------------------------------------------------------------------------------------------------------------------------

def test_the_list_is_everyone_ask_along_would_take_sorted_by_level_then_name(hero_world):
    world, content, hero = hero_world
    _at_hall(world, content, hero)
    view = _view()
    ids = [p["id"] for p in view["people"]]
    assert len(ids) > content.config["companions"]["menu_max"]            # the menu's rows stop at menu_max by closeness; the window shows everyone
    assert ids == [o.id for o in recruit.eligible(world, content, hero)]
    keys = [(-p["level"], p["name"].casefold(), p["id"]) for p in view["people"]]
    assert keys == sorted(keys)
    for p in view["people"]:
        assert requirements_met(content.actions["ask_along"], hero, world, p["id"]) is None, p["name"]
        assert p["ask"] == {"ok": True, "reason": ""}
    assert set(party.candidates(world, content, hero)) <= set(ids)       # the menu's few are among them
    nearest = sorted((world.npcs[i] for i in ids), key=lambda o: party.closeness_key(hero, o))[:content.config["companions"]["menu_max"]]
    assert [o.id for o in nearest] == party.candidates(world, content, hero)
    not_listed = [n for n in world.npcs.values() if n.id not in ids and not n.controlled_by and n.id != hero.id][:25]
    known = knowledge.known_people(world, content, hero)
    for other in not_listed:           # whoever is not listed, ask_along does not take, or the player does not know them (a stranger of another caste, someone away, someone who follows another)
        assert requirements_met(content.actions["ask_along"], hero, world, other.id) is not None or other.id in party.members(world, hero.id) or other.id not in known


def test_a_row_shows_name_level_class_rank_gear_and_numbers(hero_world):
    world, content, hero = hero_world
    _at_hall(world, content, hero)
    people = _view()["people"]
    row = next(p for p in people if p["slots"])
    assert row["name"] and row["level"] >= 1 and row["cls"] and row["cls_label"] and row["rank"]
    other = world.npcs[row["id"]]
    from worldgod.gear import worn_items, label
    worn = {g.slot: g for g in worn_items(world, other.id)}
    assert {s["slot"] for s in row["slots"]} == set(worn) and all(s["grade"] == worn[s["slot"]].quality and s["name"] == label(worn[s["slot"]]) for s in row["slots"])
    assert all(s["bonus"]["text"] for s in row["slots"])
    assert set(row["stats"]) == {"attack", "armour", "ward", "dodge", "speed"} and row["stats"]["attack"] > 0
    assert row["max_hp"] > 0 and 0 < row["hp"] <= row["max_hp"] and row["max_mp"] >= 0
    far = next((p for p in people if not p["here"]), None)
    if far:
        assert far["walk"]          # someone not here says how long they take to come
    assert all(p["walk"] == "" for p in people if p["here"])


def test_reading_the_window_changes_nothing(hero_world):
    world, content, hero = hero_world
    _at_hall(world, content, hero)
    before = _snapshot(world, hero)
    first, second = _view(), _view()
    assert _snapshot(world, hero) == before
    assert json.dumps(first, default=str, sort_keys=True) == json.dumps(second, default=str, sort_keys=True)


def test_a_retired_person_is_not_listed_and_ask_along_refuses_them(hero_world):
    world, content, hero = hero_world
    _at_hall(world, content, hero)
    retired = [n for n in world.npcs.values() if "retired" in n.tags and not n.controlled_by and content.classes.get(n.cls, {}).get("caste") == "combat"]
    assert len(retired) >= 16                                              # the authored guards and the retired masters
    listed = {p["id"] for p in _view()["people"]}
    assert listed and not listed & {n.id for n in retired}
    assert not {n.id for n in retired} & set(party.candidates(world, content, hero))     # nor in the menu's own few
    for n in retired[:5]:
        assert requirements_met(content.actions["ask_along"], hero, world, n.id) == f"{n.name} has retired"
    with pytest.raises(ValueError, match="has retired"):
        session.interact(PLAYER, "ask_along", retired[0].id)
    assert party.members(world, hero.id) == []
    assert all(p["level"] < 50 or "retired" not in world.npcs[p["id"]].tags for p in _view()["people"])


# --- asking ------------------------------------------------------------------------------------------------------------------------------------

def test_asking_through_the_window_is_ask_along_and_the_person_leaves_the_list(hero_world):
    world, content, hero = hero_world
    _at_hall(world, content, hero)
    before = _view()
    pick = before["people"][0]
    session.interact(PLAYER, "ask_along", pick["id"])                     # what the Ask button sends
    assert party.members(world, hero.id) == [pick["id"]]
    after = _view()
    assert pick["id"] not in {p["id"] for p in after["people"]} and len(after["people"]) == len(before["people"]) - 1
    assert after["party"]["size"] == 2 and after["party"]["room"] == before["party"]["room"] - 1 and after["party"]["members"] == [{"id": pick["id"], "name": pick["name"]}]
    assert after["party"]["max"] == content.config["party"]["base_size"] and after["party"]["min"] == content.config["guild"]["min_party"]
    session.interact(PLAYER, "part_ways", pick["id"])                     # parting ways is as it was
    assert party.members(world, hero.id) == []


def test_a_full_party_lists_the_same_people_each_refused_for_that_one_reason(hero_world):
    world, content, hero = hero_world
    _at_hall(world, content, hero)
    most = content.config["party"]["base_size"]
    for _ in range(most - 1):
        session.interact(PLAYER, "ask_along", _view()["people"][0]["id"])
    full = _view()
    assert full["party"]["size"] == most and full["party"]["room"] == 0
    assert full["people"] and all(p["ask"]["ok"] is False and p["ask"]["reason"] == "The party is full. A leader with more leadership can lead more people." for p in full["people"])
    with pytest.raises(ValueError, match="The party is full"):
        session.interact(PLAYER, "ask_along", full["people"][0]["id"])
    assert len(party.members(world, hero.id)) == most - 1                 # nothing changed


def test_someone_who_was_taken_while_the_window_was_open_is_refused_with_the_engines_reason(hero_world):
    world, content, hero = hero_world
    _at_hall(world, content, hero)
    pick = _view()["people"][0]
    world.settings.setdefault("parties", {})["someone-else"] = [pick["id"]]      # another leader has taken them
    with pytest.raises(ValueError, match="already follows someone"):
        session.interact(PLAYER, "ask_along", pick["id"])
    assert pick["id"] not in {p["id"] for p in _view()["people"]}


def test_nobody_here_says_where_people_are_found(hero_world):
    world, content, hero = hero_world
    empty_inn = next((p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == "inn" and not world.sites[p.site].kind == "dungeon"
                      and not [o for o in locations.people_at(world, p.id) if o != hero.id]), None)
    assert empty_inn is not None, "an inn with nobody in it at the start of the day"
    locations.put(world, hero, empty_inn.site, empty_inn.id)
    hero.met = []                                                         # at an inn only those met or standing here can be asked
    view = _view()
    assert view["people"] == [] and view["refusal"] == "" and view["where"] == "guild hall or inn"
    assert "guild hall" in view["empty"] and "inn" in view["empty"]
    row = next(e for e in _menu(world, content, hero) if e["action"] == "recruit")
    assert row["eligible"]                                                # the window opens, and says so, rather than a shut row


# --- the page ----------------------------------------------------------------------------------------------------------------------------------

def test_the_page_wires_the_window_and_keeps_its_own_class_names():
    html = (PLAYER_DIR / "index.html").read_text(encoding="utf-8")
    assert 'id="win-recruit"' in html and "/play/screen_recruit.js" in html
    js = (PLAYER_DIR / "screen_recruit.js").read_text(encoding="utf-8")
    assert "/api/player/recruit" in js and "WG.interactNow('ask_along'" in js and "WG.openRecruit" in js and "windowHooks['win-recruit']" in js
    assert "'Escape'" not in js                                           # Escape and Back are the shell's: the window does not catch them
    assert "ArrowDown" in js and "Home" in js and "End" in js
    assert "tr-row" not in js and "tw-row" not in js and "rq-row" in js
    css = (PLAYER_DIR / "player.css").read_text(encoding="utf-8")
    assert ".rq-row" in css and "/* The Recruit window" in css
    loc = (PLAYER_DIR / "screen_location.js").read_text(encoding="utf-8")
    assert "'recruit'" in loc and "ask_along" in loc
    assert "WG.openRecruit" in (PLAYER_DIR / "screen_class.js").read_text(encoding="utf-8")
    assert "win-recruit" in (PLAYER_DIR / "shell.js").read_text(encoding="utf-8")
