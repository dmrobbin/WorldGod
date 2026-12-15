"""The player shield (docs/TIMESCALE_PLAN.md) holds through a fast-forward: a controlled character keeps their coin through a
levy taken on the slow tick, and keeps their power through a famine in the same region, while a CPU neighbour does not."""
from pathlib import Path

import pytest

from worldgod import money, session

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def world_and_content():
    session.start(CONTENT_DIR, "shield-fast-forward", "none")
    return session.current()


def test_the_shields_hold_through_a_fast_forward(world_and_content, monkeypatch):
    world, content = world_and_content
    taken = []
    real_transfer = money.transfer

    def recording(w, src, dst, amount, reason):
        if reason == "shield test levy":
            taken.append((src, amount))
        return real_transfer(w, src, dst, amount, reason)

    monkeypatch.setattr(money, "transfer", recording)
    villagers = [n for n in world.npcs.values() if n.cls == "villager" and not n.protected][:3]
    assert len(villagers) == 3, "the seed world needs three unprotected villagers"
    region = villagers[0].region
    for person in villagers:
        person.region = region
        person.wealth = 1_000.0
        person.power = 50.0
        person.base_power = 50.0
    shielded, neighbour, payee = villagers
    shielded.controlled_by = "player-1"

    money.queue_levy(world, region, 20.0, money.person_account(world, payee), "shield test levy")
    # a real famine, set up on purpose (it used to follow from poor people who could not pay): the land holds a thousandth of what
    # people need, so everyone is short on the weekly tick whatever coin they carry
    monkeypatch.setitem(content.config["map"], "food_per_person", content.config["map"]["food_per_person"] * 1000)
    world.unfed = {p.id for p in world.npcs.values() if p.region == region}  # everyone here is hungry

    session.fast_forward(7, "day")  # a week of beats: includes a slow tick, where the levy runs, and the weekly tick, where the famine runs

    assert "starved" in (neighbour.cause_of_harm or ""), "the famine should have reached the CPU neighbour"
    assert "starved" not in (shielded.cause_of_harm or ""), "the famine must not reach the shielded character"
    assert shielded.power > neighbour.power, "the neighbour lost famine damage; the shielded character did not"
    paid_by = [src for src, _ in taken]
    assert ("person", shielded.id) not in paid_by, "the shielded character paid a levy"
    assert ("person", neighbour.id) in paid_by, "the levy should have been taken from the CPU neighbour"


def test_a_guild_does_not_sign_a_controlled_villager():
    from worldgod import adventuring
    from worldgod.content import build_world, load_content
    content = load_content(CONTENT_DIR)
    world = build_world(content, "guild-shield")
    guild = next(iter(world.guilds.values()))
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.region = guild.region
    person.faction = None
    person.level = content.config["guild"]["enlist_min_level"]
    person.controlled_by = "player-1"
    joined = adventuring.enlist(world, content, guild, 1)
    assert person not in joined
    assert person.cls == "villager"  # the player decides their own character, so the guild does not change their class
