"""Signing on, finding companions and travelling to a dungeon flow together: nobody is sent to a door they cannot open (refusals.step_to, offers.py)."""
from pathlib import Path

import pytest

from worldgod import agents, creation, locations, offers, session

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


def _fresh(seed="starter"):
    session.start(CONTENT_DIR, seed, "none")
    session._state["characters"].clear()
    world, content = session.current()
    cls = next(c["id"] for c in creation.options(content)["classes"] if content.classes[c["id"]].get("caste") == "combat")
    session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    locations.settle(world, content)
    return world, content, hero


def _halls(world):
    return [p for p in world.places.values() if p.kind == "guild_hall"]


def _posted(world, hero):
    """The F dungeon the board posts for a newcomer, read at the hall."""
    session.interact(PLAYER, "read_notice_board", None)
    [dungeon] = [d for d in world.dungeons.values() if d.rank == "F" and d.status == "open"]
    return dungeon


def _option(dungeon):
    return next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)


@pytest.fixture
def at_the_hall():
    world, content, hero = _fresh()
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    yield world, content, hero
    session._state["characters"].clear()


@pytest.fixture
def on_the_road():
    """A newcomer who has read the board at the hall, then stands at the mouth of the dungeon it posted, still not signed on."""
    world, content, hero = _fresh()
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    dungeon = _posted(world, hero)
    mouth = world.sites[f"dungeon:{dungeon.id}"]
    locations.put(world, hero, mouth.id, mouth.places[0])
    yield world, content, hero, dungeon
    session._state["characters"].clear()


def test_a_fresh_character_at_the_hall_is_offered_the_sign_on_card_and_signs_on_there(at_the_hall):
    world, content, hero = at_the_hall
    assert not hero.guild_card
    [card] = [o for o in offers.view(world, content, hero) if o["kind"] == "sign_on"]
    assert card["label"] == "Sign on with the adventurers' guild" and card["preview"]["gives"]
    assert [c["answer"] for c in card["choices"]] == [True, False] and "Sign on" in card["choices"][0]["label"]
    said = session.interact(PLAYER, "read_notice_board", None)["events"]  # reading the board says to sign on, and the card stays: it is theirs to answer
    assert any("Sign on with the guild first" in r["text"] for r in said)
    [dungeon] = [d for d in world.dungeons.values() if d.rank == "F" and d.status == "open"]
    assert any(o["kind"] == "sign_on" for o in offers.view(world, content, hero))
    answer = session.answer_offer(PLAYER, "sign_on", True)
    assert hero.guild_card and not [o for o in answer["offers"] if o["kind"] == "sign_on"]
    assert any("signed on with the adventurers' guild" in r["text"] for r in answer["events"])
    assert not any("Sign on with the guild first" in r["text"] for r in session.interact(PLAYER, "read_notice_board", None)["events"])
    # signed on, at the hall, alone: the next thing is the companions, then the mouth
    option = _option(dungeon)
    assert "sign on" not in option["why_not"] and "mouth" in option["why_not"]
    assert option["next_step"]["label"].startswith("Find companions")


def test_putting_the_card_off_keeps_it_away_until_they_leave_and_come_back(at_the_hall):
    world, content, hero = at_the_hall
    session.answer_offer(PLAYER, "sign_on", False)
    assert not hero.guild_card and not [o for o in offers.view(world, content, hero) if o["kind"] == "sign_on"]
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind != "guild_hall")
    locations.put(world, hero, hero.site, square)
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    assert [o for o in offers.view(world, content, hero) if o["kind"] == "sign_on"]


def test_the_card_is_only_offered_at_a_hall_and_only_to_the_unsigned(at_the_hall):
    world, content, hero = at_the_hall
    hero.guild_card = "guild-capital"
    assert not [o for o in offers.view(world, content, hero) if o["kind"] == "sign_on"]
    assert offers.refusal(world, content, hero, "sign_on") == "there is no such offer"
    hero.guild_card = ""
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind != "guild_hall")
    locations.put(world, hero, hero.site, square)
    assert not [o for o in offers.view(world, content, hero) if o["kind"] == "sign_on"]
    with pytest.raises(ValueError, match="no such offer"):
        session.answer_offer(PLAYER, "sign_on", True)


def test_away_from_a_hall_the_dungeon_step_is_the_trip_to_a_hall_never_the_walk_to_the_mouth(at_the_hall):
    world, content, hero = at_the_hall
    dungeon = _posted(world, hero)
    mouth = f"dungeon:{dungeon.id}"
    hall = _halls(world)[0]
    # in the settlement, off the hall
    square = next(p for p in world.sites[hero.site].places if world.places[p].kind != "guild_hall")
    locations.put(world, hero, hero.site, square)
    option = _option(dungeon)
    assert "sign on" in option["why_not"] and option["missing"][0]["what"] == "guild"
    assert option["next_step"]["kind"] == "move" and option["next_step"]["to"] == {"type": "place", "id": hall.id}
    # at the mouth of the dungeon itself
    locations.put(world, hero, mouth, world.sites[mouth].places[0])
    option = _option(dungeon)
    step = option["next_step"]
    assert option["here"] and not option["can_enter"] and "sign on" in option["why_not"]
    assert step["kind"] == "move" and step["to"] == {"type": "place", "id": hall.id} and step["beats"] > 0
    assert step["label"] == f"Sign on at the guild hall in {world.sites[hall.site].name} ({step['time']['label']})"


def test_the_trip_to_the_hall_can_be_taken_from_the_mouth(on_the_road):
    from worldgod import travel
    world, content, hero, dungeon = on_the_road
    step = _option(dungeon)["next_step"]
    legs, why = travel.plan(world, content, hero, step["to"])
    assert legs and sum(leg[2] for leg in legs) == step["beats"], why
    session.queue_move(PLAYER, step["to"])  # the page does exactly this with the step


def test_signed_on_and_alone_the_way_is_companions_then_the_mouth(on_the_road):
    world, content, hero, dungeon = on_the_road
    hero.guild_card = "guild-capital"
    option = _option(dungeon)
    assert option["here"] and option["can_enter"] and option["next_step"] is None  # signed on and at the door
    assert option["party"]["ok"] is False  # but alone: the party says so, and where to find companions and option["party"]["next_step"]["kind"] == "move"
    assert option["party"]["next_step"]["label"].startswith("Find companions at the guild hall in ")
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    away = _option(dungeon)
    assert away["next_step"]["kind"] == "info" and away["next_step"]["label"].startswith("Find companions")  # at the hall: take someone along


def test_a_guild_hall_always_offers_the_sign_on_row_to_an_unsigned_character():
    for seed in ("starter", "demo"):
        world, content, hero = _fresh(seed)
        halls = _halls(world)
        assert halls, seed
        for hall in halls:
            locations.put(world, hero, hall.site, hall.id)
            hero.guild_card = ""
            row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "sign_on_guild")
            assert row["eligible"], (seed, hall.id, row["reason"])
            assert [o for o in offers.view(world, content, hero) if o["kind"] == "sign_on"], (seed, hall.id)
        session._state["characters"].clear()


def test_at_the_hall_signed_on_and_short_of_a_party_the_step_takes_roster_fighters_along(at_the_hall):
    world, content, hero = at_the_hall
    hero.guild_card = "guild-capital"
    dungeon = _posted(world, hero)
    hall = world.places[hero.place]
    fighters = [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.site and not n.controlled_by and not n.hidden and "wild" not in n.tags
                and n.region == hero.region and content.classes.get(n.cls, {}).get("caste") == "combat"]
    for fighter in fighters[:3]:  # the guild's fighters are at the hall
        locations.put(world, fighter, hall.site, hall.id)
    options = session.dungeon_options(PLAYER)
    here = [c for c in options["companions"] if c["here"] and not c["follows"]]
    assert here, "the hall's roster has fighters who can join"
    option = _option(dungeon)
    step = option["next_step"]
    need = option["party"]["min"] - option["party"]["have"]
    assert step["kind"] == "party" and step["label"].startswith("Take ") and step["label"].endswith(" along")
    assert len(step["companions"]) == need and set(step["companions"]) <= {c["id"] for c in here}
    assert option["party"]["next_step"] == step
    session.set_party(PLAYER, step["companions"])  # what the page does with a party step
    after = _option(dungeon)
    assert after["party"]["ok"] and after["next_step"]["kind"] == "move" and after["next_step"]["to"]["id"] == f"dungeon:{dungeon.id}"


def test_a_hurt_character_away_from_any_healing_is_sent_on_a_trip_to_the_nearer_of_infirmary_and_inn(on_the_road):
    from worldgod import refusals
    world, content, hero, dungeon = on_the_road
    step = refusals._heal_step(world, content, hero)
    assert step["kind"] == "move" and world.places[step["to"]["id"]].kind in ("infirmary", "inn") and step["beats"] > 0
    assert " in " in step["label"] and step["label"].endswith(")")
    inn = next(p for p in world.places.values() if p.kind == "inn")
    locations.put(world, hero, inn.site, inn.id)
    assert refusals._heal_step(world, content, hero)["kind"] == "info"  # at the inn the way is to rest here
