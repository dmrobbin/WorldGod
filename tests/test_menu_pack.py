"""M3 of docs/MENUS_G7.md: the Pack. Rows for what is carried, grouped, with the step to sell or use each; reading it changes nothing."""
import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import locations, session


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _at(world, hero, kind):
    place = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == kind and p.site == hero.site)
    locations.put(world, hero, place.site, place.id)


def _load(hero, content, **items):
    hero.inventory = dict(items)


def test_an_empty_pack_says_what_fills_it(hero_world):
    world, content, hero = hero_world
    hero.inventory = {}
    view = session.menu_view("pack", PLAYER, {})
    assert view["rows"] == [] and view["count"] == 0 and not view["more"] and view["total_value"] == 0 and "empty" in view["empty"]
    assert set(view["groups"]) == {"materials", "consumables", "readables", "other"}


def test_materials_carry_value_and_a_sell_step_that_is_a_move_until_the_character_stands_at_a_market(hero_world):
    world, content, hero = hero_world
    iron = next(i for i in sorted(content.config["market"]["base_prices"]))
    _load(hero, content, **{iron: 3.0})
    view = session.menu_view("pack", PLAYER, {})
    [row] = view["rows"]
    assert row["group"] == "materials" and row["count"] == 3.0 and row["value"] > 0 and view["total_value"] == row["value"]
    assert row["step"]["kind"] == "move"
    world.cycle = 120  # midday: the market is open
    _at(world, hero, "market")
    step = session.menu_view("pack", PLAYER, {})["rows"][0]["step"]
    assert step["kind"] == "action" and step["action"] == "sell_at_market" and step["target"] == iron and "coin" in step["label"]
    entry = next(e for e in session.player_view(PLAYER)["menu"] if e["action"] == "sell_at_market" and e["target"] == iron)
    assert entry["eligible"]  # the step is something the menu agrees to


def test_a_potion_is_drunk_only_when_hurt_and_other_items_are_listed(hero_world):
    world, content, hero = hero_world
    potion = content.config["combat"]["potion_item"]
    _load(hero, content, **{potion: 2, "mystery_dust": 5})
    row = next(r for r in session.menu_view("pack", PLAYER, {"group": "consumables"})["rows"])
    assert row["count"] == 2 and not row["can_use"] and row["use"] == "You are not hurt."
    from worldgod.healing import wounds
    hero.hp = wounds(world, hero)[1] * 0.4
    row = next(r for r in session.menu_view("pack", PLAYER, {"group": "consumables"})["rows"])
    assert row["can_use"] and row["step"]["action"] == "drink_potion"
    assert [r["id"] for r in session.menu_view("pack", PLAYER, {"group": "other"})["rows"]] == ["mystery_dust"]


def test_search_sort_cap_and_bad_params(hero_world):
    world, content, hero = hero_world
    prices = sorted(content.config["market"]["base_prices"])
    _load(hero, content, **{p: float(i + 1) for i, p in enumerate(prices)})
    full = session.menu_view("pack", PLAYER, {})
    assert full["count"] == len(prices) and [r["value"] for r in full["rows"]] == sorted((r["value"] for r in full["rows"]), reverse=True)
    by_name = session.menu_view("pack", PLAYER, {"sort": "name"})
    assert [r["label"] for r in by_name["rows"]] == sorted(r["label"] for r in by_name["rows"])
    capped = session.menu_view("pack", PLAYER, {"limit": "1"})
    assert len(capped["rows"]) == 1 and capped["more"] and capped["count"] == len(prices)
    one = session.menu_view("pack", PLAYER, {"q": prices[0][:3].upper()})
    assert one["rows"] and all(prices[0][:3] in r["id"] or prices[0][:3].lower() in r["label"].lower() for r in one["rows"])
    nothing = session.menu_view("pack", PLAYER, {"q": "zzzz"})
    assert nothing["rows"] == [] and "Nothing matches" in nothing["empty"]
    for bad in ({"group": "weapons"}, {"sort": "weight"}, {"limit": "many"}):
        with pytest.raises(ValueError):
            session.menu_view("pack", PLAYER, bad)


def test_a_hundred_and_a_thousand_rows_are_capped_and_reading_changes_nothing(hero_world):
    world, content, hero = hero_world
    _load(hero, content, **{f"junk_{i:04d}": 1.0 for i in range(1000)})
    before = dict(hero.inventory), world.cycle, len(world.events)
    view = session.menu_view("pack", PLAYER, {"group": "other"})
    assert len(view["rows"]) == 60 and view["count"] == 1000 and view["more"]
    assert (dict(hero.inventory), world.cycle, len(world.events)) == before
