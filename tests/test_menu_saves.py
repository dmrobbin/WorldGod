"""M9 of docs/MENUS_G7.md: save slots (two autosaves, three manual), their cards, a confirmed load that replaces the world, and the problems."""
import json

import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import locations, saves, session, slots


@pytest.fixture
def hero_world(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    monkeypatch.setattr(session, "AUTOSAVE", False)
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()
    session._state.pop("autosave", None)


def _at_an_inn(world, hero):
    world.cycle = 120
    locations.settle(world, session.current()[1])
    inn = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == "inn" and p.site == hero.site)
    locations.put(world, hero, inn.site, inn.id)


def _story(world, after):
    return [(e.cycle, e.kind, e.text) for e in world.events if e.cycle > after]


def test_empty_slots_say_so_and_a_save_makes_a_card(hero_world):
    world, content, hero = hero_world
    view = session.menu_view("saves", PLAYER, {})
    assert [c["slot"] for c in view["slots"]] == ["slot-1", "slot-2", "slot-3"] and [c["slot"] for c in view["auto"]] == ["auto-1", "auto-2"]
    assert all(c["empty"] for c in view["slots"] + view["auto"]) and "No saves yet" in view["empty"] and view["can_save"] and view["can_load"]
    done = session.save_slot(PLAYER, "slot-2")["card"]
    assert not done["empty"] and done["ok"] and done["same_build"] and done["character"]["name"] == "Tess" and done["when"].startswith("Day ")
    assert done["where"] and done["bytes"] > 0 and done["reason"] == "saved by you" and "saved_at" in done
    assert json.loads((saves.SAVES_DIR / "slot-2.json").read_text(encoding="utf-8"))["slot"] == "slot-2"
    assert (saves.SAVES_DIR / "slot-2.save").read_bytes().startswith(saves.MAGIC)             # compressed
    assert session.menu_view("saves", PLAYER, {})["empty"] == ""
    with pytest.raises(ValueError, match="three slots"):
        session.save_slot(PLAYER, "auto-1")
    with pytest.raises(ValueError, match="not a save slot"):
        session.save_slot(PLAYER, "../evil")


def test_a_load_must_be_confirmed_and_then_replaces_the_world_and_plays_on_the_same(hero_world):
    world, content, hero = hero_world
    session.advance(30)
    marker = world.cycle
    seats_before = dict(world.settings["seats"])
    session.save_slot(PLAYER, "slot-1")
    assert world.settings["seats"] == seats_before and world.decisions            # saving trims a copy, never the live world
    session.advance(25)
    live = _story(world, marker)
    with pytest.raises(ValueError, match="Loading replaces"):
        session.load_slot(PLAYER, "slot-1")                                      # not confirmed: nothing changes
    assert session.current()[0] is world and world.cycle == marker + 25
    done = session.load_slot(PLAYER, "slot-1", confirm=True)
    new_world = session.current()[0]
    assert new_world is not world and new_world.cycle == marker == done["beat"] and done["has_character"] and done["same_build"]
    assert session._state["characters"][PLAYER] == hero.id and PLAYER in new_world.settings["seats"]
    session.advance(25)
    assert _story(new_world, marker) == live                                     # the loaded world carries on exactly as the live one did
    assert [h["cycle"] for h in session._state["history"]][0] == marker + 1       # the page's history starts over from the save


def test_damaged_newer_and_other_build_saves_say_what_is_wrong_and_leave_the_world_alone(hero_world):
    world, content, hero = hero_world
    session.save_slot(PLAYER, "slot-1")
    session.save_slot(PLAYER, "slot-2")
    session.save_slot(PLAYER, "slot-3")
    # damaged: the file no longer matches its card
    (saves.SAVES_DIR / "slot-1.save").write_bytes(b"junk")
    # unreadable, though it looks the right size
    meta = json.loads((saves.SAVES_DIR / "slot-2.json").read_text(encoding="utf-8"))
    (saves.SAVES_DIR / "slot-2.save").write_bytes(saves.MAGIC + b"x" * (meta["bytes"] - len(saves.MAGIC)))
    # written by a newer game
    newer = json.loads((saves.SAVES_DIR / "slot-3.json").read_text(encoding="utf-8"))
    newer["format"] = saves.FORMAT_VERSION + 1
    (saves.SAVES_DIR / "slot-3.json").write_text(json.dumps(newer), encoding="utf-8")
    cards = {c["slot"]: c for c in session.menu_view("saves", PLAYER, {})["slots"]}
    assert not cards["slot-1"]["ok"] and "damaged" in cards["slot-1"]["problem"]
    assert cards["slot-2"]["ok"]                                                  # looks fine until it is read
    assert not cards["slot-3"]["ok"] and "newer version" in cards["slot-3"]["problem"]
    for slot, text in (("slot-1", "damaged"), ("slot-2", "cannot be read"), ("slot-3", "newer version")):
        with pytest.raises(ValueError, match=text):
            session.load_slot(PLAYER, slot, confirm=True)
        assert session.current()[0] is world and world.cycle == 0
    with pytest.raises(ValueError, match="empty"):
        session.load_slot(PLAYER, "auto-1", confirm=True)


def test_a_save_from_another_build_warns_and_still_loads(hero_world):
    world, content, hero = hero_world
    session.save_slot(PLAYER, "slot-1")
    meta = json.loads((saves.SAVES_DIR / "slot-1.json").read_text(encoding="utf-8"))
    meta["build"] = "someone-elses-build"
    (saves.SAVES_DIR / "slot-1.json").write_text(json.dumps(meta), encoding="utf-8")
    card = session.menu_view("saves", PLAYER, {})["slots"][0]
    assert card["ok"] and card["same_build"] is False and "different version" in card["warning"]
    with pytest.raises(ValueError, match="different version"):
        session.load_slot(PLAYER, "slot-1")
    session.load_slot(PLAYER, "slot-1", confirm=True)
    # a save with no card at all lists and loads, and says its time and place are unknown
    (saves.SAVES_DIR / "slot-1.json").unlink()
    card = session.menu_view("saves", PLAYER, {})["slots"][0]
    assert card["ok"] and "not known" in card["note"]


def test_autosaves_rotate_at_bedtime_and_a_failure_never_stops_the_choice(hero_world, monkeypatch, tmp_path):
    world, content, hero = hero_world
    monkeypatch.setattr(session, "AUTOSAVE", True)
    _at_an_inn(world, hero)
    names = []
    for _ in range(3):
        world.cycle += 5
        session.queue_sleep(PLAYER, "inn")
        names.append(session._state["autosave"]["slot"])
        session._state["moves"].clear()
    assert names == ["auto-1", "auto-2", "auto-1"]                                # the older of the two is written over
    auto = session.menu_view("saves", PLAYER, {})["auto"]
    assert all(not c["empty"] and c["reason"] == "when you went to bed" for c in auto) and auto[0]["beat"] > auto[1]["beat"]
    blocker = tmp_path / "blocked"
    blocker.write_text("a file where the folder should be")
    monkeypatch.setattr(saves, "SAVES_DIR", blocker)
    session.queue_sleep(PLAYER, "inn")                                            # still queued
    assert PLAYER in session._state["moves"]
    problem = session.menu_view("saves", PLAYER, {})["autosave"]["problem"]
    assert problem and "did not work" in problem


def test_the_saves_list_and_a_load_work_with_no_session_running(tmp_path, monkeypatch):
    """The start screen shows Load before any world exists: the list, and a load, need no character and no world."""
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    monkeypatch.setattr(session, "AUTOSAVE", False)
    world, content, hero = _fresh()
    session.save_slot(PLAYER, "slot-1")
    session._state["world"] = None
    session._state["characters"].clear()
    try:
        view = session.menu_view("saves", PLAYER, {})
        assert view["slots"][0]["ok"] and not view["slots"][0]["empty"] and view["auto"][0]["empty"]
        assert view["can_load"] and view["why_not_load"] == ""
        done = session.load_slot(PLAYER, "slot-1", confirm=True)
        assert done["loaded"] and session.current()[0] is not None and done["has_character"]
    finally:
        session._state["characters"].clear()
        session._state["world"] = None
        session._state.pop("autosave", None)


def test_with_two_players_only_the_host_may_save_or_load(hero_world):
    world, content, hero = hero_world
    from worldgod.seat import Seat
    world.settings["seats"]["p2"] = Seat()
    session._state["characters"]["p2"] = hero.id                                  # a second seat (the same body is enough for the rule)
    with pytest.raises(ValueError, match="Only the host"):
        session.save_slot("p2", "slot-1")
    view = session.menu_view("saves", "p2", {})
    assert not view["can_save"] and not view["can_load"] and "Only the host" in view["why_not_load"]
    assert session.save_slot(PLAYER, "slot-1")["card"]["ok"]
    with pytest.raises(ValueError, match="Only the host"):
        session.load_slot("p2", "slot-1", confirm=True)
    session._state["characters"].pop("p2")


def test_a_plain_save_still_loads_and_a_slot_is_far_smaller_than_the_world(hero_world):
    world, content, hero = hero_world
    session.advance(60)
    plain = saves.save(world, "plain")
    slot = slots.write(world, content, "slot-1", hero, "saved by you")
    assert saves.load("plain").world.cycle == world.cycle and not plain.read_bytes().startswith(saves.MAGIC)
    assert slot["bytes"] < plain.stat().st_size / 5, (slot["bytes"], plain.stat().st_size)
