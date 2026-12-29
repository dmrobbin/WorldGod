"""G14 T29: the Equipment screen (E) handles putting gear on and taking it off, so the action lists no longer show those rows. Only the listing changes: the
engine still offers the two actions (the CPU and the Equipment screen use them), and the lists skip the entries the menu marks `unlisted`."""
from pathlib import Path

import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import agents, gear, quests, recruit, session, trade

PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
EQUIP_ACTIONS = ("equip_piece", "stow_piece")


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _spare(world, hero, category="martial_weapon", material="iron", quality="C"):
    item = gear.make_item(world, hero.region, category, material, quality, owner=hero.id)
    item.stowed = True
    return item


def _menu():
    return session.player_view(PLAYER)["menu"]


def test_the_menu_marks_every_equip_row_unlisted_and_nothing_else(hero_world):
    world, content, hero = hero_world
    spare = _spare(world, hero, quality="A", material="mythril")
    menu = _menu()
    rows = [e for e in menu if e["action"] in EQUIP_ACTIONS]
    assert {e["action"] for e in rows} == set(EQUIP_ACTIONS), "the hero wears a piece and carries a spare, so both kinds of row exist"
    assert any(e["action"] == "equip_piece" and e["target"] == spare.id for e in rows)
    assert all(e.get("unlisted") is True for e in rows)
    # (T31, T33: the per-item buy and sell rows are unlisted too, behind each counter's Trade row, and the per-person ask rows behind Recruit)
    assert not [e for e in menu if e["action"] not in EQUIP_ACTIONS and e.get("unlisted") and e["action"] not in trade.line_actions(content) | recruit.UNLISTED | quests.UNLISTED]


def test_every_gear_slot_kind_is_covered_by_the_two_actions(hero_world):
    """Armour, weapons, shields, rings and accessories are all put on with equip_piece and taken off with stow_piece: no third action puts gear on."""
    world, content, hero = hero_world
    wearing = [a for a, spec in content.actions.items() if (spec.get("effects") or {}).get("equip_piece") or (spec.get("effects") or {}).get("stow_piece")]
    assert sorted(wearing) == sorted(EQUIP_ACTIONS)
    assert set(content.config["menu"]["unlisted"]) == set(EQUIP_ACTIONS)    # (the trade lines are unlisted by trade.line_actions, not this list)


def test_the_lists_skip_what_the_menu_marks_unlisted():
    place = (PLAYER_DIR / "screen_location.js").read_text(encoding="utf-8")
    actions = (PLAYER_DIR / "screen_actions.js").read_text(encoding="utf-8")
    assert "!e.unlisted" in place.split("function verbList", 1)[1].split("function verbsHtml", 1)[0]     # the place, Main, All actions and the search share verbList
    assert "!e.unlisted" in actions                                                                       # the Other actions window
    assert "unlisted" not in (PLAYER_DIR / "screen_equip.js").read_text(encoding="utf-8")                  # the Equipment screen does not read the lists


def test_the_engine_and_the_cpu_still_have_the_actions(hero_world):
    world, content, hero = hero_world
    _spare(world, hero)
    available = agents.available_actions(hero, world, content)
    assert all(a in available for a in EQUIP_ACTIONS)
    assert all(e["action"] in EQUIP_ACTIONS or e["action"] in trade.line_actions(content) | recruit.UNLISTED | quests.UNLISTED or not e.get("unlisted") for e in agents.player_menu(world, content, hero))


def test_the_equipment_screen_still_puts_a_piece_on_and_takes_it_off(hero_world):
    world, content, hero = hero_world
    spare = _spare(world, hero, quality="A", material="mythril")
    old = gear.worn(world, hero.id, spare.slot)
    view = session.menu_view("equipment", PLAYER, {})
    slot = next(s for s in view["slots"] if s["slot"] == spare.slot)
    [option] = slot["options"]
    assert option["step"]["action"] == "equip_piece" and option["id"] == spare.id           # the screen offers it through its own view, not the lists
    session.interact(PLAYER, "equip_piece", spare.id)
    assert gear.worn(world, hero.id, spare.slot) is spare and old.stowed
    session.interact(PLAYER, "stow_piece", spare.id)
    assert spare.stowed and gear.worn(world, hero.id, spare.slot) is None
    js = (PLAYER_DIR / "screen_equip.js").read_text(encoding="utf-8")
    assert "interactNow(action, target, choices)" in js and "'equip_piece'" in js and "'stow_piece'" in js
