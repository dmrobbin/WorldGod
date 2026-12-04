"""Takeover, abandon, log-off, stand-in and death as an automatic abandon (docs/PLAYABLE_PLAN.md, T11). All keyed by player id."""
from pathlib import Path

import pytest

from worldgod import money, playerchar, succession, treasury
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def a_villager(world):
    return next(n for n in world.npcs.values() if n.cls == "villager")


def test_a_player_claims_one_existing_person_and_no_one_else_can_claim_them(content):
    world = build_world(content, "claim")
    person = a_villager(world)
    assert playerchar.claim(world, content, "p1", person.id) is None
    assert person.controlled_by == "p1"
    assert playerchar.claim(world, content, "p1", a_villager_other(world, person).id) == "you already control a character"
    assert playerchar.claim(world, content, "p2", person.id) == f"{person.name} is already controlled by another player"


def a_villager_other(world, person):
    return next(n for n in world.npcs.values() if n.cls == "villager" and n is not person)


def test_abandon_returns_the_person_to_the_cpu_from_the_next_beat(content):
    from beats import one_stage_per_beat
    one_stage_per_beat(content)
    world = build_world(content, "abandon")
    person = a_villager(world)
    playerchar.claim(world, content, "p1", person.id)
    run_cycle(world, content, [])
    assert person.id not in {d.npc_id for d in world.decisions}  # the CPU leaves a controlled person alone
    assert playerchar.abandon(world, "p1") is None
    assert person.controlled_by == ""
    run_cycle(world, content, [])
    assert person.id in {d.npc_id for d in world.decisions}  # and decides for them from the next beat


def test_a_character_logs_off_only_at_an_inn_or_home_and_a_held_character_costs_nothing(content):
    world = build_world(content, "logoff")
    person = a_villager(world)
    playerchar.claim(world, content, "p1", person.id)
    from worldgod import locations
    square = locations.first_place(world, world.sites[person.home], "square")
    locations.put(world, person, person.home, square)
    assert playerchar.log_off(world, "p1") == "a character can only log off at an inn or at home"  # not in the square, though there is a town
    inn = locations.first_place(world, world.sites[person.home], "inn")
    locations.put(world, person, person.home, inn)
    assert playerchar.log_off(world, "p1") is None
    assert person.held is True
    person.wealth = 500.0
    before = money._balance(world, money.person_account(world, person))
    treasury.living_costs(world, content)  # rent and tax would take from anyone else
    assert money._balance(world, money.person_account(world, person)) == pytest.approx(before)
    assert playerchar.log_on(world, "p1") is None
    assert person.held is False


def test_a_stand_in_cannot_be_affected_but_still_buys_food_and_pays_no_rent_or_tax(content):
    world = build_world(content, "stand-in")
    person = a_villager(world)
    playerchar.claim(world, content, "p1", person.id)
    assert playerchar.mark_stand_in(world, "p1") is None
    assert person.stand_in is True
    intent = Intent(actor_id=a_villager_other(world, person).id, kind="action", action_id="steal",
                    target_id=person.id, source="player", player_id="p2")
    run_cycle(world, content, [intent])
    assert any(e.kind == "failed" and "cannot be affected" in e.text for e in world.events)
    person.wealth = 500.0
    before = money._balance(world, money.person_account(world, person))
    treasury.living_costs(world, content)
    assert money._balance(world, money.person_account(world, person)) == before  # players pay no rent or tax for now (location.player_upkeep)
    treasury.buy_food(world, content, content.config["map"]["food_per_person"], 1e9)
    assert money._balance(world, money.person_account(world, person)) < before  # food is still bought


def test_a_controlled_characters_death_is_an_automatic_abandon(content):
    world = build_world(content, "death")
    person = a_villager(world)
    playerchar.claim(world, content, "p1", person.id)
    person.power = 0.0  # below the death threshold
    succession.resolve_deaths(world, content, 1)
    assert person.id in world.dead
    assert world.released_players == ["p1"]  # the player is released to return to character creation
    assert any(e.kind == "player" and "returns to character creation" in e.text for e in world.events)
