"""Adventurers and their guilds: enlisting, resting, going out, and selling loot. Every coin is moved, never made."""
from pathlib import Path

import pytest

from worldgod import adventuring
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.money import _balance, total_coin
from worldgod.power import total_power

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="guild-test"):
    return build_world(content, seed)


def ledgers_hold(world):
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)
    assert total_power(world) == pytest.approx(world.power_minted - world.power_burned)


def guild_of(world, region="capital"):
    return next(g for g in world.guilds.values() if g.region == region)


def test_every_city_has_a_guild(content):
    world = fresh(content)
    cities = {s.region for s in world.settlements.values() if s.kind == "city"}
    assert {g.region for g in world.guilds.values()} == cities


def test_the_realm_funds_its_guild_from_its_treasury_without_making_coin(content):
    world = fresh(content)
    guild = guild_of(world)
    owner = world.factions[world.regions[guild.region].owner]
    owner.treasury = 400.0
    before_total, before_purse = total_coin(world), guild.purse
    adventuring.fund_guilds(world, content)
    assert guild.purse == pytest.approx(before_purse + content.config["guild"]["funding"])
    assert total_coin(world) == pytest.approx(before_total)


def test_a_realm_below_the_floor_does_not_fund_its_guild(content):
    world = fresh(content)
    guild = guild_of(world)
    world.factions[world.regions[guild.region].owner].treasury = content.config["guild"]["treasury_floor"]
    before = guild.purse
    adventuring.fund_guilds(world, content)
    assert guild.purse == pytest.approx(before)


def test_a_guild_enlists_a_villager_with_a_signing_purse(content):
    world = fresh(content)
    guild = guild_of(world)
    guild.purse = 100.0
    villager = next(p for p in world.npcs.values() if p.region == guild.region and p.cls == "villager"
                    and p.faction is None)
    villager.level = content.config["guild"]["enlist_min_level"]
    before_total = total_coin(world)
    joined = adventuring.enlist(world, content, guild, n=1)
    assert len(joined) == content.config["guild"]["enlist_per_cycle"]
    recruit = joined[0]  # the guild takes the highest-level villager first
    assert "adventurer" in recruit.tags
    assert recruit.cls in content.config["adventurers"]["classes"]
    assert _balance(world, ("person", recruit.id)) >= content.config["guild"]["signing_purse"]
    assert total_coin(world) == pytest.approx(before_total)


def test_a_guild_with_no_coin_signs_no_one(content):
    world = fresh(content)
    guild = guild_of(world)
    guild.purse = 0.0
    assert adventuring.enlist(world, content, guild, n=1) == []


def test_a_villager_below_the_enlist_level_is_not_asked(content):
    world = fresh(content)
    guild = guild_of(world)
    guild.purse = 100.0
    for p in world.npcs.values():
        if p.region == guild.region and p.cls == "villager":
            p.level = 1
    assert adventuring.enlist(world, content, guild, n=1) == []


def test_a_hurt_adventurer_pays_for_a_full_rest(content):
    world = fresh(content)
    guild = guild_of(world)
    person = next(p for p in world.npcs.values() if p.region == guild.region and p.faction is None)
    person.tags.append("adventurer")
    person.wealth = 5.0
    person.hp = 1.0
    guild_before = guild.purse
    adventuring.rest_at_guild(world, content, guild, n=1)
    assert person.hp == -1.0  # full
    assert person.wealth == pytest.approx(5.0 - content.config["guild"]["inn_cost"])
    assert guild.purse == pytest.approx(guild_before + content.config["guild"]["inn_cost"])


def test_a_hurt_adventurer_who_cannot_pay_stays_hurt(content):
    world = fresh(content)
    guild = guild_of(world)
    person = next(p for p in world.npcs.values() if p.region == guild.region and p.faction is None)
    person.tags.append("adventurer")
    person.wealth = 0.0
    person.hp = 1.0
    adventuring.rest_at_guild(world, content, guild, n=1)
    assert person.hp == pytest.approx(1.0)


def test_loot_is_sold_to_the_guild_and_the_party_is_paid(content):
    world = fresh(content)
    guild = guild_of(world)
    guild.purse = 200.0
    members = [p for p in world.npcs.values() if p.region == guild.region and p.faction is None][:2]
    for m in members:
        m.wealth = 0.0
    guild.stock = {"iron": 4.0}
    before_total = total_coin(world)
    paid = adventuring.sell_loot(world, content, guild, members, n=1)
    assert paid > 0
    assert sum(_balance(world, ("person", m.id)) for m in members) == pytest.approx(paid)
    assert guild.stock.get("iron", 0.0) < 4.0
    assert total_coin(world) == pytest.approx(before_total)


def test_a_guild_that_cannot_pay_keeps_the_loot(content):
    world = fresh(content)
    guild = guild_of(world)
    guild.purse = 0.0
    guild.stock = {"iron": 4.0}
    members = [p for p in world.npcs.values() if p.region == guild.region and p.faction is None][:1]
    assert adventuring.sell_loot(world, content, guild, members, n=1) == 0.0
    assert guild.stock["iron"] == pytest.approx(4.0)


def test_with_no_adventurers_no_party_goes_out(content):
    world = fresh(content)
    guild = guild_of(world)
    assert adventuring._choose_party(world, content, guild) is None


def test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger(content):
    world = fresh(content, seed="guild-age")
    for _ in range(60):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    ledgers_hold(world)
    assert any(e.kind == "guild" for e in world.events)  # some villagers were signed on
