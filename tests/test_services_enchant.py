"""G4 S6: trainers' halls with masters in every town, and an enchanter at each workshop (docs/SERVICES_G4.md)."""
from pathlib import Path

import pytest

from worldgod import agents, locations, session
from worldgod.gear import can_enchant, label

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def town():
    session.start(CONTENT_DIR, "services", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.set_mode("world")
    session.advance(110)
    session.create_character("p1", {"name": "Hero", "classes": ["swordsman"]})
    hero = world.npcs[session._state["characters"]["p1"]]
    yield world, content, hero
    session._state["characters"].clear()


def _places(world, kind):
    return [(s, p) for s in world.sites.values() if s.kind == "settlement" for p in s.places if world.places[p].kind == kind]


def test_every_town_and_city_has_a_trainers_hall_with_masters_and_a_workshop_with_an_enchanter(town):
    world, content, hero = town
    halls = _places(world, "trainer_hall")
    sizes = {world.settlements[s.id.split(":", 1)[1]].kind for s, _ in halls}
    assert sizes == {"town", "city"} and len(halls) == sum(1 for s in world.settlements.values() if s.kind in ("town", "city"))
    for site, hall in halls:
        masters = [n for n in world.npcs.values() if n.workplace == hall]
        assert len(masters) >= 2, site.id
        assert {n.cls for n in masters} <= set(content.classes)
    for settlement in (s for s in world.settlements.values() if s.kind in ("town", "city")):
        site = world.sites[f"settlement:{settlement.id}"]
        workshops = [p for p in site.places if world.places[p].kind == "workshop"]
        assert any(can_enchant(content, n) and n.workplace in workshops for n in world.npcs.values()), site.id


def _desk_menu(world, content, hero, site, place):
    locations.put(world, hero, site.id, place)
    locations.invalidate(world)
    return [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "learn_class"]


def test_every_settlement_has_a_guild_desk_the_guild_hall_in_a_city_the_trainers_hall_in_a_town_the_town_hall_in_a_village(town):
    from worldgod.reclass import desk_place
    world, content, hero = town
    hero.wealth = 500.0
    hero.guild_card = hero.guild_card or "guild-capital"  # signed on once, at the adventurers' guild
    kinds = {}
    for settlement in world.settlements.values():
        site = world.sites[f"settlement:{settlement.id}"]
        desk = desk_place(world, content, site)
        assert desk, site.id
        kinds.setdefault(settlement.kind, set()).add(world.places[desk].kind)
        rows = _desk_menu(world, content, hero, site, desk)
        assert [e for e in rows if e["eligible"] and e["target"]], (site.id, [(e["target"], e["reason"]) for e in rows][:3])  # at their own settlement's desk a class is offered
        assert all(e["where"] == world.places[desk].kind for e in rows)
        elsewhere = next(p for p in site.places if world.places[p].kind == "market")
        away = _desk_menu(world, content, hero, site, elsewhere)
        assert len(away) == 1 and away[0]["target"] is None and not away[0]["eligible"] and away[0]["where"] == world.places[desk].kind  # one row says where the desk is
    assert kinds == {"city": {"guild_hall"}, "town": {"trainer_hall"}, "village": {"hall"}}
    assert [n for n in world.npcs.values() if world.places.get(n.workplace) is not None and world.places[n.workplace].kind == "trainer_hall"], "the retired masters are still there, as people"


def test_the_enchanter_class_list_is_the_only_switch(town):
    world, content, hero = town
    listed = content.config["gear"]["enchantment"]["enchanters"]
    tailor = next(n for n in world.npcs.values() if n.cls == "master_tailor")
    assert "master_tailor" in listed and can_enchant(content, tailor)
    try:
        content.config["gear"]["enchantment"]["enchanters"] = ["enchanter"]
        assert not can_enchant(content, tailor)
    finally:
        content.config["gear"]["enchantment"]["enchanters"] = listed
    assert can_enchant(content, tailor)


def test_a_player_commissions_an_enchantment_with_their_choices_and_it_is_done_and_collected(town):
    world, content, hero = town
    site = world.sites["settlement:capital-capital"]
    shop = next(p for p in site.places if world.places[p].kind == "workshop" and any(n.workplace == p and can_enchant(content, n) for n in world.npcs.values()))
    enchanter = next(n for n in world.npcs.values() if n.workplace == shop and can_enchant(content, n))
    # the clock has the enchanter at work, and the player standing with them
    world.cycle = max(world.cycle, 0)
    locations.put(world, hero, site.id, shop)
    locations.invalidate(world)
    enchanter.place = shop
    hero.shift = None
    hero.wealth = 10000.0
    hero.inventory["brood_essence_C"] = 2.0
    hero.inventory["brood_essence_F"] = 1.0
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "commission_enchant" and e["target"] == enchanter.id)
    picker = row["picker"]
    assert picker["pieces"] and {e["grade"] for e in picker["essences"]} == {"C", "F"}
    piece = picker["pieces"][0]
    option = piece["options"][0]
    assert option["cost"] > 0 and 0 < option["success"] <= 1 and option["label"]
    gear_id = piece["id"]
    session.interact("p1", "commission_enchant", enchanter.id, {"piece": gear_id, "option": option["id"], "essence": "F"})
    item = world.gear[gear_id]
    assert item.custody == enchanter.id and item.job == "enchant" and item.wish == {"option": option["id"], "essence": "F"}
    coin = hero.wealth
    for _ in range(world.content.config["gear"]["enhancement"].get("turnaround_beats", 0) + 240):
        enchanter.place = shop  # the clock keeps them at their bench
        if item.ready:
            break
        session.advance(1)
    assert item.ready, "the enchanter did the work"
    assert item.enchantment == option["id"] or hero.inventory.get("brood_essence_F", 0) == 0  # taken, or lost with the essence: either way it was tried
    assert hero.inventory.get("brood_essence_F", 0) == 0 and hero.inventory.get("brood_essence_C") == 2.0  # the grade chosen was the one used
    assert hero.wealth <= coin - option["cost"] + 1e-6
