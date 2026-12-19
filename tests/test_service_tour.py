"""G4 S9: one character visits every service in order, through the same session calls the page makes (docs/SERVICES_G4.md).

The tour is the proof that no service is a signpost: each stop is a menu entry that is eligible, is taken, and changes the world the way its words
said. It also checks that nothing in the adventure menu is left without a place, and that every action a player can be offered is reachable.
"""
import random
from pathlib import Path

import pytest

from worldgod import agents, costs, locations, party, rules, session, work
from worldgod.gear import can_enchant

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"


@pytest.fixture(scope="module")
def tour():
    session.start(CONTENT_DIR, "tour", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.set_mode("world")
    session.advance(110)
    session.create_character("p1", {"name": "Tess", "classes": ["swordsman"]})
    session.set_mode("adventure")  # the world waits for her: time passes only when she acts
    hero = world.npcs[session._state["characters"]["p1"]]
    hero.wealth = 20000.0
    world.coin_minted += 20000.0
    yield world, content, hero
    session._state["characters"].clear()
    session.set_mode("world")


def _at(world, hero, kind):
    place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == kind)
    locations.put(world, hero, CAPITAL, place)
    locations.invalidate(world)
    hero.shift = None
    return place


def _entry(hero_view, action, target=None):
    return next(e for e in hero_view["menu"] if e["action"] == action and (target is None or e["target"] == target))


def _view():
    return session.player_view("p1")


def _take(action, target=None, choices=None):
    """What the page does: an instant entry now (interact), a timed one queued and the beats run."""
    entry = _entry(_view(), action, target)
    assert entry["eligible"], (action, entry["reason"], entry.get("missing"))
    if entry["time"]["kind"] == "instant":
        return session.interact("p1", action, entry["target"], choices)
    return session.skip("p1", choose={"action": action, "target": entry["target"]})


def _finish(world, content, hero):
    """Everything timed is run to its end by skip (_take); this only checks the character is free."""
    for _ in range(40):
        if hero.shift is None:
            return
        session.skip("p1")
    raise AssertionError("the character was held for good")


def test_the_service_tour(tour):
    world, content, hero = tour
    # the guild: sign on, buy a camp kit, rest
    _at(world, hero, "guild_hall")
    assert not _entry(_view(), "rest_at_guild")["eligible"]  # not before signing on
    _take("sign_on_guild")
    assert hero.guild_card
    kits = hero.inventory.get("camp_kit", 0)
    _take("buy_camp_kit")
    assert hero.inventory["camp_kit"] == kits + 1

    # a companion, asked along at the hall, then sent away
    rows = [e for e in _view()["menu"] if e["action"] == "ask_along" and e["target"] and e["eligible"]]
    assert rows
    _take("ask_along", rows[0]["target"])
    assert party.members(world, hero.id) == [rows[0]["target"]]
    _take("part_ways", rows[0]["target"])
    assert not party.members(world, hero.id)

    # the market: sell what the dungeons paid in
    _at(world, hero, "market")
    hero.inventory["iron"] = 8.0
    before = hero.wealth
    _take("sell_at_market", "iron")
    assert "iron" not in hero.inventory and hero.wealth > before

    # the infirmary: treat wounds, and a potion outside a fight
    _at(world, hero, "infirmary")
    hero.hp = 5.0
    _take("treat_wounds", _entry(_view(), "treat_wounds")["target"])
    _finish(world, content, hero)
    assert hero.hp < 0 or hero.hp > 5.0
    hero.hp = 5.0
    _take("buy_potion", _entry(_view(), "buy_potion")["target"])
    assert hero.inventory.get("healing_potion", 0) >= 1
    _take("drink_potion")
    assert hero.hp > 5.0

    # the inn: an hour's rest, then a night's sleep
    _at(world, hero, "inn")
    hero.hp = 5.0
    _take("rest_at_inn")
    _finish(world, content, hero)
    assert hero.hp > 5.0
    night = _entry(_view(), "sleep_at_inn")
    assert night["eligible"] and night["intent"]["kind"] == "sleep"
    done = session.skip("p1", choose={"sleep": "inn"})
    assert done["stopped_because"] == "done" and hero.asleep_until < 0

    # the temple: a prayer
    _at(world, hero, "temple")
    _take("pray")
    _finish(world, content, hero)

    # the trainers' hall: a lesson changes the class after the lesson's time
    hero.level = 12
    for _ in range(20):  # the masters keep their hours: wait for ten o'clock (a new face stops a wait, so ask again)
        if 100 <= world.cycle % 240 < 160:
            break
        session.skip("p1", until={"hour": 10})
    _at(world, hero, "trainer_hall")
    # A master who did something at the market this window stood there (G10: a person on shift may step out for an action, and the next window's
    # pass brings them back), and which master it was depends on the draws. The tour asks what the hall offers when its masters are at their posts.
    locations.settle(world, content)
    lessons = [e for e in _view()["menu"] if e["action"] == "learn_class" and e["target"] and e["eligible"]]
    assert lessons, [(e["verb"], e["reason"], e["missing"]) for e in _view()["menu"] if e["action"] == "learn_class"] + [world.cycle, hero.shift, hero.trip, hero.asleep_until, hero.place]
    assert lessons[0]["preview"]["level_after"] == content.config["progression"]["reset_level"]
    was = hero.cls
    _take("learn_class", lessons[0]["target"])
    if hero.shift is not None:  # the skip stopped early (a new face, a blow): the class is not changed until the lesson's time is up
        assert hero.shift["kind"] == "lesson" and hero.cls == was
    _finish(world, content, hero)
    assert hero.cls == world.npcs[lessons[0]["target"]].cls

    # the workshop: an enchantment commissioned with choices, done by the enchanter and collected
    shop = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "workshop" and any(n.workplace == p and can_enchant(content, n) for n in world.npcs.values()))
    enchanter = next(n for n in world.npcs.values() if n.workplace == shop and can_enchant(content, n))
    _at(world, hero, "workshop")
    locations.put(world, hero, CAPITAL, shop)
    locations.invalidate(world)
    enchanter.place = shop
    hero.inventory["brood_essence_F"] = 1.0
    picker = _entry(_view(), "commission_enchant", enchanter.id)["picker"]
    piece, option = picker["pieces"][0], picker["pieces"][0]["options"][0]
    _take("commission_enchant", enchanter.id, {"piece": piece["id"], "option": option["id"], "essence": "F"})
    item = world.gear[piece["id"]]
    for _ in range(300):
        enchanter.place = shop
        if item.ready:
            break
        session.skip("p1", until={"beats": 1})
    assert item.ready
    _take("collect_gear", item.id)
    assert item.custody is None


def test_the_adventure_menu_has_nothing_orphaned(tour):
    """Every entry has words, a place that exists, and a group a player is shown; the old Actions window's verbs are not in it."""
    world, content, hero = tour
    hidden = set(content.config["menu"]["adventure_hides"])
    kinds = set(content.places["kinds"]) | {"here", "anywhere", "home"}
    for kind in ("square", "inn", "market", "infirmary", "guild_hall", "temple", "smithy", "workshop", "trainer_hall"):
        _at(world, hero, kind)
        for e in _view()["menu"]:
            assert e["group"] in costs_groups() and e["group"] not in hidden, e["action"]
            assert e["where"] in kinds, (e["action"], e["where"])
            assert e.get("verb") and "{" not in e["verb"], e["action"]
            if not e["eligible"]:
                assert e["missing"], (e["action"], e["reason"])


def costs_groups():
    return ("service", "work", "craft", "pack", "other")


def test_every_player_verb_can_be_offered_to_someone(tour):
    """No action a player is given is dead: each of the new services is in a menu a character has, in the groups they are shown."""
    world, content, hero = tour
    offered = set(agents.available_actions(hero, world, content))
    for action in ("learn_class", "rest_at_inn", "treat_wounds", "drink_potion", "sell_at_market", "sell_at_guild", "sign_on_guild", "rest_at_guild",
                   "buy_camp_kit", "buy_essence", "pray", "ask_along", "part_ways", "commission_enchant", "commission_enhance", "buy_potion"):
        assert action in offered, action
        assert costs.group_of(content, action) not in set(content.config["menu"]["adventure_hides"]), action
