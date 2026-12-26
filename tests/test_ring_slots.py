"""R1: the player picks which ring slot a ring or a bracelet goes in (equip_piece takes an optional `slot`). With no slot the engine fits it as it always did,
so the computers and the old callers are unchanged; the Equipment window asks which to replace when both slots are full."""
from pathlib import Path

import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import equipment, gear, session

PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    for g in [g for g in world.gear.values() if g.owner == hero.id and g.slot in ("accessory_1", "accessory_2")]:
        del world.gear[g.id]
    yield world, content, hero
    session._state["characters"].clear()


def _ring(world, hero, category, slot=None, stowed=False, material="iron", grade="C"):
    item = gear.make_item(world, hero.region, category, material, grade, owner=hero.id)
    item.stowed = stowed
    if slot:
        item.slot = slot
    return item


def _both_full(world, hero):
    a = _ring(world, hero, "ring", "accessory_1", material="mythril", grade="A")     # the better piece, in the first slot
    b = _ring(world, hero, "bracelet", "accessory_2", material="iron", grade="D")    # the lesser, in the second
    spare = _ring(world, hero, "signet_ring", stowed=True)
    return a, b, spare


def test_an_explicit_slot_puts_the_piece_there_and_stows_what_was_there(hero_world):
    world, content, hero = hero_world
    a, b, spare = _both_full(world, hero)
    session.interact(PLAYER, "equip_piece", spare.id, {"slot": "accessory_1"})
    assert gear.worn(world, hero.id, "accessory_1") is spare and a.stowed                 # the better ring was the one replaced: the player said so
    assert gear.worn(world, hero.id, "accessory_2") is b and not b.stowed
    session.interact(PLAYER, "equip_piece", a.id, {"slot": "accessory_2"})
    assert gear.worn(world, hero.id, "accessory_2") is a and b.stowed and gear.worn(world, hero.id, "accessory_1") is spare


def test_a_slot_the_piece_does_not_fit_is_refused_and_nothing_changes(hero_world):
    world, content, hero = hero_world
    a, b, spare = _both_full(world, hero)
    with pytest.raises(ValueError, match="can be worn in accessory 1 or accessory 2, not the torso"):
        session.interact(PLAYER, "equip_piece", spare.id, {"slot": "torso"})
    helmet = _ring(world, hero, "helmet", stowed=True)
    with pytest.raises(ValueError, match="worn in the head slot only, not the accessory 1"):
        session.interact(PLAYER, "equip_piece", helmet.id, {"slot": "accessory_1"})
    assert spare.stowed and helmet.stowed and not a.stowed and not b.stowed
    assert gear.slot_refusal(world, hero, helmet, "head") == ""


def test_with_no_slot_a_ring_goes_where_it_always_went(hero_world):
    world, content, hero = hero_world
    a, b, spare = _both_full(world, hero)
    session.interact(PLAYER, "equip_piece", spare.id)                                       # both full: the lesser ring's place
    assert gear.worn(world, hero.id, "accessory_2") is spare and b.stowed and not a.stowed
    spare.stowed = True
    a.stowed = True                                                                         # one slot free: it takes that one
    spare.slot = "accessory_2"
    session.interact(PLAYER, "equip_piece", a.id)
    assert gear.worn(world, hero.id, "accessory_1") is a and not a.stowed


def test_a_piece_with_one_slot_takes_a_named_slot_that_is_its_own(hero_world):
    world, content, hero = hero_world
    helmet = _ring(world, hero, "helmet", stowed=True)
    session.interact(PLAYER, "equip_piece", helmet.id, {"slot": "head"})
    assert gear.worn(world, hero.id, "head") is helmet


def test_the_window_offers_a_ring_in_each_ring_slot_with_the_change_for_that_slot(hero_world):
    world, content, hero = hero_world
    a, b, spare = _both_full(world, hero)
    view = session.menu_view("equipment", PLAYER, {})
    row = next(p for p in view["stowed"] if p["id"] == spare.id)
    assert row["fits"] == ["accessory_1", "accessory_2"]
    one = next(o for s in view["slots"] if s["slot"] == "accessory_1" for o in s["options"] if o["id"] == spare.id)
    two = next(o for s in view["slots"] if s["slot"] == "accessory_2" for o in s["options"] if o["id"] == spare.id)
    assert one["slot"] == "accessory_1" and two["slot"] == "accessory_2"
    assert one["changes"] != two["changes"]                                                   # what it replaces differs, and so does the change it makes
    assert next(p for p in view["stowed"] if p["id"] == spare.id)["fits"] and not [s for s in view["slots"] if s["slot"] == "head" and s["options"]]
    helmet = _ring(world, hero, "helmet", stowed=True)
    view = session.menu_view("equipment", PLAYER, {})
    assert [s["slot"] for s in view["slots"] if any(o["id"] == helmet.id for o in s["options"])] == ["head"]   # a one-slot piece is offered in its slot only


def test_the_window_asks_which_ring_to_replace_when_both_are_full_and_uses_a_free_slot_without_asking():
    src = (PLAYER_DIR / "screen_equip.js").read_text(encoding="utf-8")
    assert "Which to replace?" in src and "data-target" in src and "data-keep" in src                   # the two buttons and Cancel
    assert "fitsOf(p).length > 1" in src and "fits.find(f => !wornIn(f))" in src                           # exactly one free slot: used without asking
    assert "{slot: b.dataset.into}" in src                                                                # the chosen slot goes to the engine
    assert "chosen.kind === 'slot' && p && fitsOf(p).length > 1" in src                                    # a worn slot, then a stowed ring: it goes there
    assert ">Cancel</button>" in src and "tg-" in src


def test_the_rule_itself_refuses_a_wrong_slot_for_any_caller(hero_world):
    from worldgod.cycle import Intent, apply_instant
    world, content, hero = hero_world
    a, b, spare = _both_full(world, hero)
    intent = Intent(actor_id=hero.id, kind="action", action_id="equip_piece", target_id=spare.id, source="player", player_id=PLAYER, payload={"choices": {"slot": "legs"}})
    apply_instant(world, content, intent, 9001)
    assert spare.stowed and not a.stowed and not b.stowed and spare.slot != "legs"                       # refused where the action runs: nothing moved
