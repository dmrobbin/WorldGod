"""M4 of docs/MENUS_G7.md: the Equipment window and the two instant actions that change it (equip_piece, stow_piece)."""
import copy

import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import gear, inputlog, session
from worldgod.seat import Seat


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _worn(world, hero, slot):
    return gear.worn(world, hero.id, slot)


def _spare(world, content, hero, category="martial_weapon", material="iron", quality="C"):
    """A second piece of a category the hero may use, owned and stowed."""
    item = gear.make_item(world, hero.region, category, material, quality, owner=hero.id)
    item.stowed = True
    return item


def _slot(view, name):
    return next(s for s in view["slots"] if s["slot"] == name)


def test_the_window_lists_every_slot_with_worn_and_options_and_a_change(hero_world):
    world, content, hero = hero_world
    spare = _spare(world, content, hero, quality="A", material="mythril")
    view = session.menu_view("equipment", PLAYER, {})
    assert [s["slot"] for s in view["slots"]] == list(content.config["gear"]["slots"])
    assert view["can_change"] and view["why_not"] == ""
    hand = _slot(view, spare.slot)
    assert hand["worn"] is not None and hand["worn"]["step"]["action"] == "stow_piece"
    [option] = hand["options"]
    assert option["id"] == spare.id and option["step"]["action"] == "equip_piece" and option["step"]["time"]["kind"] == "instant"
    assert option["change"]["type"] == "attack" and option["change"]["amount"] > 0 and option["change"]["text"].startswith("+")
    assert [p["id"] for p in view["stowed"]] == [spare.id]
    empty = _slot(view, "neck")
    assert empty["worn"] is None and empty["empty"] and empty["options"] == []


def test_putting_on_a_piece_swaps_it_with_what_was_worn_and_is_logged(hero_world):
    world, content, hero = hero_world
    spare = _spare(world, content, hero, quality="A", material="mythril")
    old = _worn(world, hero, spare.slot)
    before = session.player_view(PLAYER)["numbers"]["combat"]["attack"]
    result = session.interact(PLAYER, "equip_piece", spare.id)
    assert _worn(world, hero, spare.slot) is spare and old.stowed and not spare.stowed
    assert any("put on" in e["text"] and "put away" in e["text"] for e in result["events"]), result["events"]
    assert session.player_view(PLAYER)["numbers"]["combat"]["attack"] > before          # the fighter's numbers follow
    assert world.instant_log[world.cycle][-1]["intent"]["action_id"] == "equip_piece"    # logged as an instant
    view = session.menu_view("equipment", PLAYER, {})
    assert [p["id"] for p in view["stowed"]] == [old.id] and _slot(view, spare.slot)["worn"]["id"] == spare.id


def test_taking_a_piece_off_leaves_the_slot_empty_and_says_so(hero_world):
    world, content, hero = hero_world
    item = _worn(world, hero, "right_hand")
    session.interact(PLAYER, "stow_piece", item.id)
    assert item.stowed and _worn(world, hero, "right_hand") is None
    slot = _slot(session.menu_view("equipment", PLAYER, {}), "right_hand")
    assert slot["worn"] is None and slot["wanted"] and "Your class wears" in slot["empty"]
    with pytest.raises(ValueError):
        session.interact(PLAYER, "stow_piece", item.id)    # already put away: not on the menu


def _on_the_old_lists(content, monkeypatch, cls):
    """Nothing is forbidden to a class with `weapons` (unskilled gear is worn at a penalty), so a refusal needs a class on the old lists, as in an old save."""
    old = {k: v for k, v in content.classes[cls].items() if k not in ("weapons", "armour", "shields", "weapon_default")}
    monkeypatch.setitem(content.classes, cls, {**old, "proficient": ["martial_weapon", "light_armour"], "forbidden": ["heavy_armour"]})


def test_refusals_say_why(hero_world, monkeypatch):
    world, content, hero = hero_world
    _on_the_old_lists(content, monkeypatch, hero.cls)
    category = next(c for c in content.config["gear"]["categories"] if gear.forbidden(content, hero, c))
    banned = gear.make_item(world, hero.region, category, "iron", "C", owner=hero.id)
    banned.stowed = True
    with pytest.raises(ValueError, match="cannot use"):
        session.interact(PLAYER, "equip_piece", banned.id)
    row = next(p for p in session.menu_view("equipment", PLAYER, {})["stowed"] if p["id"] == banned.id)
    assert not row["usable"] and row["note"] == "Your class cannot use this."
    option = next(o for s in session.menu_view("equipment", PLAYER, {})["slots"] for o in s["options"] if o["id"] == banned.id)
    assert option["step"] is None
    spare = _spare(world, content, hero, category=next(c for c in content.classes[hero.cls]["proficient"] if c in content.config["gear"]["categories"]))
    # a piece with a crafter is not the character's to change
    spare.custody = next(iter(world.npcs))
    with pytest.raises(ValueError):
        session.interact(PLAYER, "equip_piece", spare.id)
    spare.custody = None
    # busy: asleep, on a trip, in a fight
    hero.asleep_until = world.cycle + 10
    assert "asleep" in session.menu_view("equipment", PLAYER, {})["why_not"]
    with pytest.raises(ValueError, match="busy"):
        session.interact(PLAYER, "equip_piece", spare.id)
    hero.asleep_until = -1
    hero.trip = {"legs": []}
    assert "road" in session.menu_view("equipment", PLAYER, {})["why_not"]
    hero.trip = None
    seat = Seat()
    seat.waiting_for = "fighter-1"
    world.settings.setdefault("seats", {})[PLAYER] = seat
    view = session.menu_view("equipment", PLAYER, {})
    assert not view["can_change"] and "fight" in view["why_not"] and all(o["step"] is None for s in view["slots"] for o in s["options"])
    with pytest.raises(ValueError, match="fight"):
        session.interact(PLAYER, "equip_piece", spare.id)
    seat.waiting_for = None
    session.interact(PLAYER, "equip_piece", spare.id)       # and it works once nothing waits
    assert not spare.stowed


def test_reading_changes_nothing_and_a_replay_does_the_same_swap(hero_world):
    world, content, hero = hero_world
    spare = _spare(world, content, hero, quality="A", material="mythril")
    state = lambda: sorted((g.id, g.stowed, g.owner) for g in world.gear.values())
    before = (state(), world.cycle, len(world.events))
    session.menu_view("equipment", PLAYER, {})
    assert (state(), world.cycle, len(world.events)) == before
    session.interact(PLAYER, "equip_piece", spare.id)
    session.interact(PLAYER, "stow_piece", spare.id)
    first = state()
    log = copy.deepcopy(world.instant_log)
    assert [e["intent"]["action_id"] for e in log[world.cycle]] == ["equip_piece", "stow_piece"]
    # replay the same two instants on a fresh copy of the start
    world2, content2, hero2 = _fresh()
    spare2 = _spare(world2, content2, hero2, quality="A", material="mythril")
    inputlog.replay(world2, content2, {}, log, until=world.cycle)
    assert sorted((g.id, g.stowed, g.owner) for g in world2.gear.values()) == first


def test_the_compare_card_is_a_table_that_matches_what_happens_when_the_piece_goes_on(hero_world):
    world, content, hero = hero_world
    spare = _spare(world, content, hero, quality="A", material="mythril")
    worn = _worn(world, hero, spare.slot)
    before_gear = sorted((g.id, g.stowed) for g in world.gear.values())
    view = session.menu_view("equipment", PLAYER, {})
    assert sorted((g.id, g.stowed) for g in world.gear.values()) == before_gear        # working out the table touched nothing
    hand = _slot(view, spare.slot)
    [option] = hand["options"]
    table = {r["stat"]: r for r in option["changes"]}
    assert option["changes"][0]["stat"] == "attack"                                      # the piece's own stat comes first
    attack = table["attack"]
    assert attack["better"] and attack["delta"] > 0 and attack["new"] == round(attack["now"] + attack["delta"], 1) and attack["label"] == "Attack"
    assert all(set(r) == {"stat", "label", "now", "new", "delta", "better", "unit"} for r in option["changes"])
    assert option["proficiency"]["new"] == option["proficiency_value"] == 1.0
    assert set(option["proficiency"]) == {"now", "new", "label"} and option["proficiency"]["label"].startswith("Trained")
    assert hand["worn"]["changes_if_off"][0]["delta"] < 0 and not hand["worn"]["changes_if_off"][0]["better"]
    assert hand["worn"]["condition"] == "sound" and hand["worn"]["condition_label"] == "In good order" and hand["worn"]["state_label"] == "Worn"
    assert option["state_label"] == "In your pack"
    session.interact(PLAYER, "equip_piece", spare.id)
    after = session.player_view(PLAYER)["numbers"]["combat"]["attack"]
    assert after == attack["new"]                                                         # what the card said is what the fighter became


def test_an_unskilled_piece_says_so_in_the_proficiency_line(hero_world, monkeypatch):
    world, content, hero = hero_world
    _on_the_old_lists(content, monkeypatch, hero.cls)
    banned = next(c for c in content.config["gear"]["categories"] if gear.forbidden(content, hero, c))
    item = gear.make_item(world, hero.region, banned, "iron", "C", owner=hero.id)
    item.stowed = True
    option = next(o for s in session.menu_view("equipment", PLAYER, {})["slots"] for o in s["options"] if o["id"] == item.id)
    assert option["proficiency"]["new"] == 0 and option["proficiency"]["label"].startswith("Your class cannot use this")
