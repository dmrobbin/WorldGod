"""M6 of docs/MENUS_G7.md: the Rest window gathers every way to recover, with what each gives and where to go when it cannot be done here."""
import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import locations, session
from worldgod.healing import wounds


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _go(world, hero, kind):
    place = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == kind and p.site == hero.site)
    locations.put(world, hero, place.site, place.id)


def _ids(view):
    return [o["id"] for o in view["options"]]


def test_an_unhurt_character_sees_the_ways_to_rest_and_none_is_marked_useful_for_wounds(hero_world):
    world, content, hero = hero_world
    view = session.menu_view("rest", PLAYER, {})
    assert view["state"]["label"] == "Rested" and not view["state"]["hurt"]
    assert {"rest_at_inn", "rest_at_guild", "sleep_at_inn"} <= set(_ids(view))
    assert all(o["gives"] for o in view["options"])
    assert not next(o for o in view["options"] if o["id"] == "treat_wounds")["useful"]


def test_a_hurt_character_sees_treatment_first_with_a_step_when_it_is_far(hero_world):
    world, content, hero = hero_world
    hero.hp = wounds(world, hero)[1] * 0.3
    view = session.menu_view("rest", PLAYER, {})
    assert view["state"]["label"] == "Badly hurt" and view["state"]["hurt"]
    treat = next(o for o in view["options"] if o["id"] == "treat_wounds")
    assert next(o for o in view["options"] if o["id"] == "rest_open")["useful"]
    assert treat["useful"] and not treat["eligible"] and treat["next_step"]["kind"] in ("move", "info")
    # at the infirmary it is the first thing listed when the healer is in; with the healer out the free rest in the open is the first that can be done,
    # and the treatment is listed after it with its reason
    world.cycle = 120
    _go(world, hero, "infirmary")
    options = session.menu_view("rest", PLAYER, {})["options"]
    treat = next(o for o in options if o["id"] == "treat_wounds")
    assert (options[0]["id"] == "treat_wounds") if treat["eligible"] else (options[0]["id"] == "rest_open" and treat["reason"])


def test_a_busy_character_is_told_so_not_shown_nothing(hero_world):
    world, content, hero = hero_world
    hero.asleep_until = world.cycle + 20
    view = session.menu_view("rest", PLAYER, {})
    assert view["options"] and not any(o["eligible"] for o in view["options"] if o["id"].startswith("sleep"))
    assert session.menu_view("rest", PLAYER, {}) == view          # reading changes nothing
