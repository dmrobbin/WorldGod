"""The same-place rule (docs/LOCATION_MODEL.md, section 8): a player deals with a person only at the same place; the CPU rule is
the region's, as before. The switch is config location.rules."""
import copy
from pathlib import Path

import pytest

from worldgod import agents, creation, dungeon_choices, gods, locations, playerchar, session
from worldgod.content import build_world, load_content
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def _hero(world, content, place, pid="p1-character-x", player="p1"):
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 5}, pid, "capital", player_id=player)
    locations.put(world, hero, world.places[place].site, place)
    return hero


def _entry(world, content, hero, action, target=None, **kw):
    return next((e for e in agents.player_menu(world, content, hero) if e["action"] == action and (target is None or e["target"] == target)), None)


def _smithy(world, site):
    return next(p for p in world.sites[site].places if world.places[p].kind == "smithy" and any(n.workplace == p for n in world.npcs.values()))


def test_the_scopes_mean_what_they_say(world, content):
    a = _hero(world, content, f"{CAPITAL}/gate-1")
    b = _hero(world, content, f"{CAPITAL}/gate-1", pid="p2-character-x", player="p2")
    c = _hero(world, content, f"{CAPITAL}/square-1", pid="p3-character-x", player="p3")
    assert locations.in_scope(world, a, b, "place") and not locations.in_scope(world, a, c, "place")
    assert locations.in_scope(world, a, c, "site") and locations.in_scope(world, a, c, "zone") and locations.in_scope(world, a, c, "region")
    far = world.npcs["thornpass-thornpass-leader-1"] if "thornpass-thornpass-leader-1" in world.npcs else next(n for n in world.npcs.values() if n.region == "thornpass")
    assert not locations.in_scope(world, a, far, "region")
    assert locations.in_scope(world, a, a, "place")  # a person is where they are


def test_a_kind_that_is_not_listed_is_the_regions_rule_and_the_cpus_list_holds_only_site_kinds(world, content):
    listed = content.config["location"]["rules"]["cpu"]  # G10 switches the CPU's kinds on one at a time, always at the site (docs/CPUS_G10.md)
    assert set(listed.values()) <= {"site"}
    cpu = next(n for n in world.npcs.values() if n.cls == "swordsman" and not n.controlled_by)
    for kind in ("smith_in_region", "npc_in_region", "venue", "something_new"):
        assert locations.scope_for(world, cpu, kind) == listed.get(kind, "region")
    assert locations.scope_for(world, cpu, "something_new") == "region"
    hero = _hero(world, content, f"{CAPITAL}/square-1")
    assert locations.scope_for(world, hero, "smith_in_region") == "place" and locations.scope_for(world, hero, "something_new") == "region"


def test_with_the_players_list_emptied_a_player_sees_every_provider_in_the_region(world, content):
    off = copy.deepcopy(content)
    off.config["location"]["rules"]["player"] = {}
    w = build_world(off, "demo")
    hero = _hero(w, off, f"{CAPITAL}/square-1")
    smiths = {e["target"] for e in agents.player_menu(w, off, hero) if e["action"] == "commission_enhance"}
    assert smiths == {n.id for n in w.people_in("capital") if n.cls in off.config["gear"]["enhancement"]["crafters"]} and len(smiths) >= 2


def test_a_player_at_the_square_is_told_where_to_find_a_smith_and_at_the_smithy_is_offered_one(world, content):
    smithy = _smithy(world, CAPITAL)
    smith = next(n for n in world.npcs.values() if n.workplace == smithy)
    hero = _hero(world, content, f"{CAPITAL}/square-1")
    world.cycle = 90
    locations.settle(world, content)
    entry = _entry(world, content, hero, "commission_enhance")
    assert entry["target"] is None and not entry["eligible"] and "find one at the smithy" in entry["reason"] and "08:00" in entry["reason"]
    locations.put(world, hero, CAPITAL, smithy)
    assert _entry(world, content, hero, "commission_enhance", smith.id)["target"] == smith.id
    assert {e["target"] for e in agents.player_menu(world, content, hero) if e["action"] == "commission_enhance"} == {
        n.id for n in world.npcs.values() if n.place == smithy and n.cls in content.config["gear"]["enhancement"]["crafters"]}  # only those here
    world.cycle = 200  # evening: the smith has gone home, and the player finds the smithy empty
    locations.settle(world, content)
    locations.put(world, hero, CAPITAL, smithy)
    assert _entry(world, content, hero, "commission_enhance")["target"] is None


def test_a_choice_is_checked_again_when_the_beat_runs(world, content):
    smithy = _smithy(world, CAPITAL)
    smith = next(n for n in world.npcs.values() if n.workplace == smithy)
    hero = _hero(world, content, smithy)
    world.cycle = 90
    locations.settle(world, content)
    hero.wealth = 500.0
    from worldgod.gear import make_item
    make_item(world, "capital", "martial_weapon", "iron", "E", owner=hero.id)
    assert requirements_met(content.actions["commission_enhance"], hero, world, smith.id) is None
    world.cycle = 200
    locations.settle(world, content)  # the smith went home before the beat ran
    assert requirements_met(content.actions["commission_enhance"], hero, world, smith.id) == "they are not here"


def test_a_player_does_an_action_where_it_is_done(world, content):
    hero = _hero(world, content, f"{CAPITAL}/square-1")
    market = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "market")
    fields = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "outskirts")
    assert "you need to be at the fields for that" == requirements_met(content.actions["farm_fields"], hero, world, None)
    assert "you need to be at the market for that" == requirements_met(content.actions["trade_grain"], hero, world, None)
    locations.put(world, hero, CAPITAL, market)
    assert "need to be at" not in (requirements_met(content.actions["trade_grain"], hero, world, None) or "")
    locations.put(world, hero, CAPITAL, fields)
    assert "need to be at" not in (requirements_met(content.actions["farm_fields"], hero, world, None) or "")


def test_a_cpu_is_never_asked_to_be_anywhere(world, content):
    cpu = next(n for n in world.npcs.values() if n.archetype == "villager" and n.home and not n.controlled_by)
    assert "need to be at" not in (requirements_met(content.actions["farm_fields"], cpu, world, None) or "")


def test_a_blessed_player_can_only_desecrate_the_shrine_they_stand_at(world, content):
    from worldgod.model import Champion
    hero = _hero(world, content, f"{CAPITAL}/square-1")
    world.champions.append(Champion(npc_id=hero.id, goddess_id="chaos", cycle=0, expires_cycle=-1, boost=1.0, side="chaos"))
    temple = world.temples["capital_shrine"]  # the order goddess's shrine
    assert requirements_met(content.actions["desecrate_temple"], hero, world, temple.id) == "you are not at that shrine"
    locations.put(world, hero, CAPITAL, temple.place)
    assert requirements_met(content.actions["desecrate_temple"], hero, world, temple.id) is None


def test_a_player_logs_off_at_an_inn_and_nowhere_else_when_there_are_places(world, content):
    session.start(CONTENT_DIR, "logoff-test", "none")
    classes = creation.options(session.current()[1])["classes"]
    session.create_character("p1", {"name": "Tess", "classes": [classes[0]["id"]]})
    w, c = session.current()
    person = w.npcs[session._state["characters"]["p1"]]
    assert "at an inn" in playerchar.log_off(w, "p1")
    inn = next(p for p in w.sites[CAPITAL].places if w.places[p].kind == "inn")
    locations.put(w, person, CAPITAL, inn)
    assert playerchar.log_off(w, "p1") is None and person.held


def test_a_dungeon_is_entered_only_at_its_mouth(world, content):
    made = gods.god_acts(world, content, content.config["dungeons"]["build_interval"])
    dungeon = made[0]
    dungeon.rank = "F"
    dungeon.known = ["capital"]  # word of it has reached the capital
    hero = _hero(world, content, f"{CAPITAL}/square-1")
    refused = dungeon_choices.enter_dungeon(world, content, hero, dungeon.id, [], {}, world.cycle)
    assert refused["outcome"] == "refused" and "mouth of the dungeon" in refused["reason"]
    locations.put(world, hero, f"dungeon:{dungeon.id}", world.sites[f"dungeon:{dungeon.id}"].places[0])
    again = dungeon_choices.enter_dungeon(world, content, hero, dungeon.id, [], {}, world.cycle)
    assert "mouth of the dungeon" not in again.get("reason", "")  # it goes on to the party-size rule instead


def test_the_session_says_why_a_dungeon_cannot_be_entered_yet():
    session.start(CONTENT_DIR, "mouth-test", "none")
    classes = creation.options(session.current()[1])["classes"]
    session.create_character("p1", {"name": "Tess", "classes": [classes[0]["id"]]})
    w, c = session.current()
    w.npcs[session._state["characters"]["p1"]].guild_card = "signed-on"  # the sign-on comes before the mouth (test_sign_on_flow.py)
    made = gods.god_acts(w, c, c.config["dungeons"]["build_interval"])
    made[0].rank = "F"
    made[0].known = ["capital"]
    options = session.dungeon_options("p1")
    entry = next(d for d in options["dungeons"] if d["id"] == made[0].id)
    assert not entry["can_enter"] and "mouth" in entry["why_not"]
