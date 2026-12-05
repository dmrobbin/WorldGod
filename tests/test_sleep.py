"""Sleep at an inn or at home, the fee to the innkeeper, and waking rested (docs/LOCATION_MODEL.md, 6.6)."""
from pathlib import Path

import pytest

from worldgod import creation, inputlog, locations, playerchar, schedule, session, sleeping, succession, travel
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from worldgod.invariants import check_invariants, sleep_problems
from worldgod.money import _balance, total_coin

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "sleep")


def inn_with_keeper(world):
    keeper = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.workplace and world.places[n.workplace].kind == "inn")
    return keeper, keeper.workplace


def hero_at(world, content, place, pid="p1-character-x", player="p1", wealth=20.0):
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 3}, pid, "capital", player_id=player)
    locations.put(world, person, world.places[place].site, place)
    world.coin_minted += wealth - person.wealth  # the purse is endowed, as session.create_character does, so the ledger balances
    person.wealth = wealth
    return person


def go_to_bed(world, content, person, at, beat=None):
    return sleeping.go_to_bed(world, content, person, at, world.cycle if beat is None else beat)


def test_sleeping_at_an_inn_pays_the_keeper_through_the_ledger_and_wakes_in_the_morning(world, content):
    keeper, inn = inn_with_keeper(world)
    hero = hero_at(world, content, inn)
    world.cycle = 230  # 23:00
    before = (_balance(world, ("person", hero.id)), _balance(world, ("person", keeper.id)), total_coin(world))
    assert go_to_bed(world, content, hero, "inn") == ""
    fee = content.config["location"]["inn"]["fee"]
    assert _balance(world, ("person", hero.id)) == before[0] - fee and _balance(world, ("person", keeper.id)) == before[1] + fee
    assert total_coin(world) == pytest.approx(before[2])  # the coin moved, none was made or lost
    assert hero.asleep_until == schedule.beat_of_next(230, content, 6) == 300
    assert any(e.kind == "sleep" and "goes to bed at the inn" in e.text for e in world.events)
    assert sleep_problems(world) == [] and check_invariants(world) == []


def test_the_keeper_is_the_lowest_id_person_who_works_at_that_inn(world, content):
    keeper, inn = inn_with_keeper(world)
    staff = sorted(n.id for n in world.npcs.values() if n.workplace == inn)
    assert sleeping.keeper_of(world, inn).id == staff[0]


def test_an_inn_with_no_keeper_gives_no_room_and_a_person_who_cannot_pay_gets_none(world, content):
    keeper, inn = inn_with_keeper(world)
    hero = hero_at(world, content, inn)
    hero.wealth = 0.0
    assert "cannot pay" in go_to_bed(world, content, hero, "inn")
    hero.wealth = 20.0
    for n in world.npcs.values():
        if n.workplace == inn:
            n.workplace = ""
    assert "no one keeps" in go_to_bed(world, content, hero, "inn")
    assert hero.asleep_until == -1 and hero.wealth == 20.0


def test_a_person_can_only_sleep_at_an_inn_or_at_their_own_home(world, content):
    square = locations.first_place(world, world.sites[CAPITAL], "square")
    hero = hero_at(world, content, square)
    assert "only sleep at an inn" in go_to_bed(world, content, hero, "inn")
    assert "no home" in go_to_bed(world, content, hero, "home")
    assert "not somewhere to sleep" in go_to_bed(world, content, hero, "tree")
    hero.home = CAPITAL
    assert "when you are there" in go_to_bed(world, content, hero, "home")
    locations.put(world, hero, CAPITAL, locations.home_place_id(hero))
    assert go_to_bed(world, content, hero, "home") == "" and hero.wealth == 20.0  # at home it is free
    assert sleep_problems(world) == []


def test_other_refusals(world, content):
    _, inn = inn_with_keeper(world)
    hero = hero_at(world, content, inn)
    hero.held = True
    assert "logged off" in go_to_bed(world, content, hero, "inn")
    hero.held = False
    hero.trip = object()
    assert "on a trip" in go_to_bed(world, content, hero, "inn")
    hero.trip = None
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.home)
    assert "only a player" in go_to_bed(world, content, cpu, "inn")
    assert go_to_bed(world, content, hero, "inn") == ""
    assert "already asleep" in go_to_bed(world, content, hero, "inn")


def test_the_wake_beat_restores_hit_points_and_mana_and_an_early_wake_does_not(world, content):
    _, inn = inn_with_keeper(world)
    hero = hero_at(world, content, inn)
    hero.hp, hero.mp = 3.0, 0.0
    world.cycle = 230
    go_to_bed(world, content, hero, "inn")
    sleeping.wake_due(world, content, 299)
    assert hero.asleep_until == 300 and hero.hp == 3.0
    sleeping.wake_due(world, content, 300)
    assert hero.asleep_until == -1 and hero.hp == -1.0 and hero.mp > 0
    assert any(e.text.endswith("wakes, rested.") for e in world.events)
    hero.hp = 2.0
    go_to_bed(world, content, hero, "inn", beat=310)
    assert sleeping.wake_early(world, content, hero, 320) == "" and hero.asleep_until == -1 and hero.hp == 2.0
    assert sleeping.wake_early(world, content, hero, 320) == "they are not asleep"


def test_a_sleeper_cannot_be_affected_or_killed_and_takes_no_other_choice(world, content):
    _, inn = inn_with_keeper(world)
    hero = hero_at(world, content, inn)
    go_to_bed(world, content, hero, "inn")
    assert playerchar.untouchable(hero)
    hero.power = 0.0
    succession.resolve_deaths(world, content, world.cycle + 1)
    assert hero.id in world.npcs  # a sleeper cannot die
    thief = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.archetype == "thief")
    run_cycle(world, content, [Intent(actor_id=thief.id, kind="action", action_id="steal", target_id=hero.id, source="player", player_id="p9")])
    assert any(e.kind == "failed" and "cannot be affected" in e.text for e in world.events)
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="move", source="player", player_id="p1", payload={"to": {"type": "site", "id": CAPITAL}})])
    assert any(e.kind == "failed" and "they are asleep" in e.text for e in world.events)


def test_the_intent_is_logged_and_a_replay_gives_the_same_night(content):
    a, b = build_world(content, "sleep-replay"), build_world(content, "sleep-replay")
    for w in (a, b):
        keeper, inn = inn_with_keeper(w)
        hero_at(w, content, inn)
    intent = Intent(actor_id="p1-character-x", kind="sleep", source="player", player_id="p1", timestamp=0.5, payload={"at": "inn"})
    run_cycle(a, content, [intent])
    assert a.input_log[1]["p1"][0]["kind"] == "sleep" and a.npcs["p1-character-x"].asleep_until == 60
    for _ in range(59):
        run_cycle(a, content)
    run_cycle(b, content, inputlog.intents_for(a, 1))
    for _ in range(59):
        run_cycle(b, content)
    ha, hb = a.npcs["p1-character-x"], b.npcs["p1-character-x"]
    assert ha.asleep_until == hb.asleep_until == -1 and ha.wealth == hb.wealth == 19.0 and ha.hp == hb.hp == -1.0  # only the fee left their purse (14.2 is fixed)
    assert a.cycle == 60 and any(e.text.endswith("wakes, rested.") for e in a.events)
    assert total_coin(a) == pytest.approx(a.coin_minted - a.coin_burned)


def test_the_page_is_told_what_is_offered(world, content):
    keeper, inn = inn_with_keeper(world)
    hero = hero_at(world, content, inn)
    world.cycle = 230
    offer = sleeping.options(world, content, hero, 230)
    assert {k: offer[k] for k in ("available", "at", "fee", "wakes", "why_not", "missing", "next_step")} == {
        "available": True, "at": ["inn"], "fee": 1.0, "wakes": "06:00", "why_not": "", "missing": [], "next_step": None}
    assert offer["time"]["kind"] == "timed" and offer["time"]["beats"] == 69
    square = locations.first_place(world, world.sites[CAPITAL], "square")
    locations.put(world, hero, CAPITAL, square)
    off = sleeping.options(world, content, hero, 230)
    assert off["available"] is False and off["at"] == [] and off["why_not"]


def test_a_sleeping_player_is_never_made_a_stand_in_and_session_queues_the_choice():
    session.start(CONTENT_DIR, "sleep-session", "none")
    classes = creation.options(session.current()[1])["classes"]
    session.create_character("p1", {"name": "Tess", "classes": [classes[0]["id"]]})
    world, content = session.current()
    person = world.npcs[session._state["characters"]["p1"]]
    with pytest.raises(ValueError, match="only sleep at an inn"):
        session.queue_sleep("p1", "inn")
    with pytest.raises(ValueError, match="not asleep"):
        session.queue_sleep("p1", "wake")
    keeper, inn = inn_with_keeper(world)
    locations.put(world, person, world.places[inn].site, inn)
    person.wealth = 20.0
    session.queue_sleep("p1", "inn")
    session.advance(1)
    assert person.asleep_until == 60
    session._state["last_input"]["p1"] = world.cycle - 10_000  # no input for ever
    session._check_stand_ins()
    assert not person.stand_in
    session.queue_sleep("p1", "wake")
    session.advance(1)
    assert person.asleep_until == -1


def test_the_checks_fire_on_a_broken_sleeper(world, content):
    square = locations.first_place(world, world.sites[CAPITAL], "square")
    hero = hero_at(world, content, square)
    hero.asleep_until = 300
    assert any("not an inn or their own home" in p for p in sleep_problems(world))
    _, inn = inn_with_keeper(world)
    locations.put(world, hero, CAPITAL, inn)
    assert sleep_problems(world) == []
    hero.trip = object()
    assert any("on a trip" in p for p in sleep_problems(world))
    hero.trip = None
    cpu = next(n for n in world.npcs.values() if not n.controlled_by)
    cpu.asleep_until = 100
    assert any("only a player" in p for p in sleep_problems(world))
