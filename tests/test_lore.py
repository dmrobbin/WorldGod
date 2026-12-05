"""G6 S5 and S6: what a character learns (docs/KNOWLEDGE_G6.md, lore.py).

The map starts as the places they have been, not the whole country; a person tells of a place; a map and a field guide are bought and read; a
foe fought is written in the bestiary; word from elsewhere is a delayed line at the inn. All of it is written only for a controlled person.
"""
import random
from pathlib import Path

import pytest

from worldgod import agents, creation, knowledge, locations, lore, playermap, rules, rumours, session, travel
from worldgod.model import Event

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture(autouse=True)
def god_off():
    knowledge.set_god(False)
    yield
    knowledge.set_god(False)


@pytest.fixture
def hero():
    """A new character at the capital's guild hall."""
    session.start(CONTENT_DIR, "lore", "none")
    session._state["characters"].clear()
    world, content = session.current()
    cls = next(c["id"] for c in creation.options(content)["classes"] if content.classes[c["id"]].get("caste") == "combat")
    session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
    person = world.npcs[session._state["characters"][PLAYER]]
    locations.settle(world, content)
    yield world, content, person
    session._state["characters"].clear()


def _stand_at(world, person, kind):
    site = world.sites[person.site]
    place = next(p for p in site.places if world.places[p].kind == kind)
    locations.put(world, person, site.id, place)
    return place


def _other_country(world, person):
    """A settlement site in a country that is not the character's own."""
    return next(s for s in sorted(world.sites.values(), key=lambda s: s.id)
                if s.kind == "settlement" and world.zones[s.zone].region != person.home_region)


def test_a_new_character_knows_their_own_countrys_settlements_and_not_the_rest_of_the_map(hero):
    world, content, person = hero
    home = person.home_region
    assert home and person.region == home
    known = locations.known_sites(world, person)
    own = {s.id for s in world.sites.values() if s.kind == "settlement" and world.zones[s.zone].region == home}
    elsewhere = {s.id for s in world.sites.values() if s.kind == "settlement" and world.zones[s.zone].region != home}
    assert own and own <= known
    assert elsewhere and not (elsewhere & known)
    zones = playermap.known_zones(world, content, person)
    everything = {z.id for z in world.zones.values() if z.region == home}
    assert everything - zones, "a character who has not been anywhere does not have the whole country on their map"


def test_going_somewhere_puts_it_and_the_zones_beside_it_on_the_map(hero):
    world, content, person = hero
    far = max((z for z in world.zones.values() if z.region == person.home_region),
              key=lambda z: abs(z.x - world.zones[person.zone].x) + abs(z.y - world.zones[person.zone].y))
    assert far.id not in playermap.known_zones(world, content, person)
    locations.set_zone(world, person, far.id)
    assert far.id in person.known_zones
    assert set(travel.neighbours(world, far.id)) <= set(person.known_zones)
    assert far.id in playermap.known_zones(world, content, person)


def test_a_zone_you_stand_on_gives_you_its_settlement(hero):
    world, content, person = hero
    site = _other_country(world, person)
    assert site.id not in locations.known_sites(world, person)
    locations.set_zone(world, person, site.zone)
    assert site.id in person.known_sites and site.id in locations.known_sites(world, person)


def test_a_settlement_you_have_not_heard_of_is_not_somewhere_you_can_name(hero):
    world, content, person = hero
    site = _other_country(world, person)
    with pytest.raises(ValueError, match="do not know"):
        session.queue_move(PLAYER, {"type": "site", "id": site.id})
    person.known_sites = [*(person.known_sites or []), site.id]
    assert session.queue_move(PLAYER, {"type": "site", "id": site.id})["moving"]["id"] == site.id


def test_only_a_players_character_can_ask_read_or_buy(hero):
    world, content, person = hero
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and "wild" not in n.tags)
    for action in ("ask_about", "buy_map", "buy_field_guide", "read_lore"):
        assert action in agents.available_actions(person, world, content)
        assert action not in agents.available_actions(cpu, world, content)


def _teller(world, person, region):
    """Someone who works here (at any hour) and is of another country, so has something to tell."""
    teller = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and "wild" not in n.tags and n.home and n.id != person.id)
    locations.put(world, teller, person.site, person.place)
    teller.workplace = person.place
    teller.region = region
    locations.invalidate(world)
    return teller


def test_someone_names_the_nearest_place_you_do_not_know_and_only_once_a_day(hero):
    world, content, person = hero
    _stand_at(world, person, "guild_hall")
    locations.invalidate(world)
    other = next(r for r in sorted(world.regions) if r != person.home_region)
    teller = _teller(world, person, other)
    options = lore._unknown_to(world, person, teller)
    assert options and all(world.zones[world.sites[s].zone].region == other or world.sites[s].kind == "dungeon" for s in options)
    line = lore.ask(world, content, person, teller)
    assert world.sites[options[0]].name.lower() in line.lower() and options[0] in person.known_sites
    assert world.sites[options[0]].zone in person.known_zones
    assert "lore" not in line and not any(ch.isdigit() for ch in line.split(",")[0])
    assert lore.ask_refusal(world, content, person, teller) == "they have told you what they know for today"
    world.cycle += content.config["calendar"]["day_beats"] if "day_beats" in content.config.get("calendar", {}) else 240
    assert lore.ask_refusal(world, content, person, teller) in ("", "they have nothing new to tell you")


def test_ask_is_a_menu_entry_with_the_askers_name_when_there_is_something_to_learn(hero):
    world, content, person = hero
    _stand_at(world, person, "guild_hall")
    locations.invalidate(world)
    other = next(r for r in sorted(world.regions) if r != person.home_region)
    teller = _teller(world, person, other)
    entries = [e for e in agents.player_menu(world, content, person) if e["action"] == "ask_about"]
    assert [e["target"] for e in entries] == [teller.id] and entries[0]["eligible"]
    assert entries[0]["target_name"] == teller.name


def test_a_traveller_map_is_bought_at_the_market_then_read_for_the_country_next_door(hero):
    world, content, person = hero
    _stand_at(world, person, "market")
    person.wealth = 200.0
    buy = content.actions["buy_map"]
    assert rules.requirements_met(buy, person, world, None) is None
    result = rules.apply_effects(buy, person, None, world, random.Random(1))
    assert person.inventory["traveller_map"] == 1 and "Traveller's map" in result["bought_lore"]
    assert rules.requirements_met(buy, person, world, None) == "you already carry one"
    assert [row["id"] for row in lore.pack_view(world, content, person)] == ["traveller_map"]
    read = content.actions["read_lore"]
    assert agents._candidate_targets(read, person, world) == ["traveller_map"]
    assert rules.requirements_met(read, person, world, "traveller_map") is None
    before = set(locations.known_sites(world, person))
    result = rules.apply_effects(read, person, "traveller_map", world, random.Random(1))
    learned = set(locations.known_sites(world, person)) - before
    assert learned and all(world.sites[s].kind == "settlement" for s in learned)
    assert len({world.zones[world.sites[s].zone].region for s in learned}) == 1  # one country
    assert person.inventory["traveller_map"] == 0 and "it shows" in result["read_lore"]
    assert agents._candidate_targets(read, person, world) == []


def test_a_map_costs_its_price_and_a_poor_character_cannot_buy_it(hero):
    world, content, person = hero
    _stand_at(world, person, "market")
    person.wealth = 1.0
    assert rules.requirements_met(content.actions["buy_map"], person, world, None) == "cannot afford it"
    from worldgod import costs
    assert costs.describe(world, content, person, "buy_map", None)["cost"]["coin"] == content.config["knowledge"]["items"]["traveller_map"]["price"]


def test_a_field_guide_opens_the_foes_of_the_dungeons_you_know_of(hero):
    world, content, person = hero
    person.inventory["field_guide"] = 1
    assert lore.read_refusal(world, content, person, "field_guide") == "you know of no dungeon it could tell you of"
    dungeon = next(d for d in world.dungeons.values() if d.status == "open") if any(d.status == "open" for d in world.dungeons.values()) else None
    if dungeon is None:
        from worldgod import dungeon as dungeon_module
        dungeon = dungeon_module.generate(content, next(iter(content.dungeons["themes"])), 12.0, "lore", "lore-1")
        dungeon.status = "open"
        world.dungeons[dungeon.id] = dungeon
    dungeon.known = [person.region]
    text = lore.read(world, content, person, "field_guide")
    assert text.startswith("it tells of ")
    foes = {r.label for r in dungeon.rooms if r.kind in ("encounter", "boss")}
    assert foes <= set(person.bestiary)
    assert person.inventory["field_guide"] == 0
    rows = lore.bestiary_view(world, content, person)
    assert all(row["fought"] == 0 and row["from_guide"] and row["look"].startswith("looks ") for row in rows)


def test_a_fight_writes_the_foe_in_the_bestiary_and_a_second_and_third_teach_more(hero):
    world, content, person = hero
    from worldgod.combat import combatant_of_person
    from worldgod.model import Room
    room = Room(kind="encounter", label="skeleton", hp=14, attack=4, armour=1, speed=4)
    me = combatant_of_person(world, person)
    people, fighters = {person.id: person}, {person.id: me}
    lore.learn_foe(world, content, people, fighters, room, True)
    entry = person.bestiary["skeleton"]
    assert (entry["fought"], entry["slain"], entry["notes"]) == (1, 1, [])
    assert entry["look"].startswith("looks ")
    lore.learn_foe(world, content, people, fighters, room, False)
    assert (entry["fought"], entry["slain"]) == (2, 1) and len(entry["notes"]) == 1
    lore.learn_foe(world, content, people, fighters, room, True)
    assert len(person.bestiary["skeleton"]["notes"]) == 2
    view = lore.bestiary_view(world, content, person)
    assert view[0]["name"] == "Skeleton" and view[0]["fought"] == 3 and not view[0]["from_guide"]
    assert lore.lore_view(world, content, person)["bestiary"] == view


def test_only_a_controlled_person_keeps_a_bestiary(hero):
    world, content, person = hero
    from worldgod.combat import combatant_of_person
    from worldgod.model import Room
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and "wild" not in n.tags)
    lore.learn_foe(world, content, {cpu.id: cpu}, {cpu.id: combatant_of_person(world, cpu)}, Room(kind="encounter", label="ghoul", hp=18, attack=5), True)
    assert cpu.bestiary is None
    lore.visit(world, cpu)
    assert cpu.known_zones is None


def test_a_foe_you_know_carries_what_you_know_of_it_in_a_fight(hero):
    world, content, person = hero
    person.bestiary = {"skeleton": {"fought": 2, "slain": 1, "look": "looks weaker than you", "notes": ["strikes first"]}}
    view = {"actor": "me", "fighters": [{"key": "me", "name": "Tess", "side": "party", "hp": 10, "max_hp": 10},
                                       {"key": "f", "name": "skeleton", "side": "foes", "condition": "unhurt", "fraction": 1.0},
                                       {"key": "g", "name": "ghoul", "side": "foes", "condition": "unhurt", "fraction": 1.0}]}
    rows = {f["key"]: f for f in session._with_foe_lore(PLAYER, view)["fighters"]}
    assert rows["f"]["lore"] == {"look": "looks weaker than you", "notes": ["strikes first"]}
    assert "lore" not in rows["g"] and "lore" not in rows["me"]


def _event(world, age_days, kind, text, actor=None):
    world.events.append(Event(cycle=world.cycle - int(age_days * 240), kind=kind, text=text, actor=actor))
    world.events.sort(key=lambda e: e.cycle)  # the world's stream is in order


def test_news_from_elsewhere_is_a_delayed_line_with_no_numbers_and_told_once(hero):
    world, content, person = hero
    world.cycle = 2000
    far = next(r for r in world.regions.values() if r.id != person.region)
    near = world.regions[person.region]
    _event(world, 2, "famine", f"Famine grips {far.name}: 96 of 315 people are starving.")
    _event(world, 2, "famine", f"Famine grips {near.name}: 20 of 100 people are starving.")  # here: not news
    _event(world, 0.5, "famine", f"Famine grips {far.name}: 10 of 30 people are starving.")  # too fresh: word has not come
    _event(world, 9, "wild", f"A adder appears near {far.name}.")  # too old
    _event(world, 3, "wild", f"A wisp appears near {far.name}.")
    lines = lore.news(world, content, person, 5)
    assert f"Famine has gripped {far.name}." in lines
    assert f"A wisp has been seen near {far.name}." in lines
    assert not any(near.name in line or "adder" in line for line in lines)
    assert not any(ch.isdigit() for line in lines for ch in line)
    assert lore.news(world, content, person, 5) == []  # told once


def test_the_inn_and_the_board_carry_the_news(hero):
    world, content, person = hero
    world.cycle = 2000
    far = next(r for r in world.regions.values() if r.id != person.region)
    _event(world, 2, "famine", f"Famine grips {far.name}: 96 of 315 people are starving.")
    _stand_at(world, person, "inn")
    text = rumours.hear(world, content, person, "inn")
    assert f"Word from elsewhere: Famine has gripped {far.name}." in text
    again = rumours.hear(world, content, person, "inn")
    assert "Word from elsewhere" not in again


def test_the_lore_endpoint_answers(hero):
    world, content, person = hero
    answer = session.lore_view(PLAYER)
    assert set(answer) == {"bestiary", "pack"} and answer["bestiary"] == [] and answer["pack"] == []
    person.inventory["field_guide"] = 1
    assert [row["id"] for row in session.lore_view(PLAYER)["pack"]] == ["field_guide"]
