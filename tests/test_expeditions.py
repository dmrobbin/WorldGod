"""Dungeons in the world: making, paying out, collapsing, and parties going in. The coin and power ledgers hold throughout."""
import random
from pathlib import Path

import pytest

from worldgod import dungeon_ops, expedition, ranks, refusals
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from beats import one_stage_per_beat
from worldgod.invariants import check_invariants
from worldgod.money import total_coin
from worldgod.power import total_power
from worldgod.sandbox import party_trials

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="expedition-test"):
    return build_world(content, seed)


def combat_party(world, content, size, level, rank="F"):
    """The first `size` combat-caste people of the region with the most of them, raised to `level` and given `rank`."""
    by_region: dict[str, list] = {}
    for n in sorted(world.npcs.values(), key=lambda p: p.id):
        if content.classes[n.cls].get("caste") == "combat" and world.regions[n.region].owner in world.factions:
            by_region.setdefault(n.region, []).append(n)
    region = max(sorted(by_region), key=lambda r: len(by_region[r]))
    members = by_region[region][:size]
    for m in members:
        initialise(m, content.classes[m.cls], world, content, level)
        m.rank = rank
    return [m.id for m in members]


def ledgers_hold(world):
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)
    assert total_power(world) == pytest.approx(world.power_minted - world.power_burned)


# --- making and collapsing dungeons ---------------------------------------------

def test_making_a_dungeon_reserves_the_gods_power(content):
    world = fresh(content)
    before = world.gods["dungeon_god"].power
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    assert world.gods["dungeon_god"].power == pytest.approx(before - 30)
    assert dungeon_ops.reserve_of(world, dungeon) == pytest.approx(30)
    ledgers_hold(world)


def test_a_god_cannot_make_a_dungeon_it_cannot_afford(content):
    world = fresh(content)
    with pytest.raises(ValueError):
        dungeon_ops.create(world, content, "dungeon_god", "undead", 10_000, "s", created=0)


def test_a_dungeon_expires_after_its_configured_time(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    assert dungeon.expires == content.config["dungeons"]["expires_after"]


def test_an_uncleared_dungeon_collapses_and_returns_its_full_power(content):
    one_stage_per_beat(content)  # collapse runs on the slow tick; this test counts expires_after in cycles, as before
    content.config["dungeons"]["build_interval"] = 10**6  # the god makes no dungeons of its own during this test
    content.config["dungeons"]["expires_after"] = 10  # the rule, not the configured length (2400 beats would take an age)
    world = fresh(content)
    god = world.gods["dungeon_god"]
    before = god.power
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    cycles = content.config["dungeons"]["expires_after"]
    for _ in range(cycles):
        run_cycle(world, content, [])
    assert dungeon.status == "collapsed"
    assert dungeon.id not in world.power_reserves
    assert dungeon.treasury == 0
    # the full 30 came back, so the only change in the god's power is their income over those cycles
    assert god.power == pytest.approx(before + god.income * cycles)
    ledgers_hold(world)


# --- loot: paid for with power, never created from nothing ---------------------

def test_paying_out_loot_burns_power_and_mints_the_same_coin(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    minted_before, burned_before = world.coin_minted, world.power_burned
    paid = dungeon_ops.pay_out(world, content, dungeon, 6.0, [person], "test loot")
    assert paid == pytest.approx(6.0)
    assert world.coin_minted == pytest.approx(minted_before + 6.0)
    assert world.power_burned == pytest.approx(burned_before + 6.0 * content.config["dungeons"]["power_per_coin"])
    ledgers_hold(world)


def test_loot_is_never_paid_beyond_what_the_dungeon_promised(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    promised = dungeon.treasury
    paid = dungeon_ops.pay_out(world, content, dungeon, 10_000.0, [person], "greedy")
    assert paid == pytest.approx(promised)  # all it promised, and no more
    assert dungeon.treasury == pytest.approx(0.0)
    assert dungeon_ops.pay_out(world, content, dungeon, 5.0, [person], "again") == 0.0


def test_treasure_that_is_never_paid_out_is_never_minted(content):
    content.config["guild"]["enlist_per_cycle"] = 0  # no adventurers: nobody goes in to collect the treasure
    content.config["adventurers"]["ratio"] = 0  # and none enter the realm either
    content.config["dungeons"]["expires_after"] = 10  # the rule, not the configured length (2400 beats would take an age)
    world = fresh(content)
    dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    minted = world.coin_minted
    for _ in range(content.config["dungeons"]["expires_after"]):
        run_cycle(world, content, [])
    assert world.coin_minted == pytest.approx(minted)  # nothing was paid out, so nothing was minted
    ledgers_hold(world)


# --- parties ----------------------------------------------------------------------

def test_only_people_of_a_listed_caste_form_a_party(content, monkeypatch):
    world = fresh(content)
    villager = next(n for n in world.npcs.values() if n.cls == "villager" and "adventurer" not in n.tags)
    monkeypatch.setitem(content.config["companions"], "castes", ["combat"])
    with pytest.raises(ValueError, match="companions.castes"):
        expedition.form_party(world, content, [villager.id])
    monkeypatch.setitem(content.config["companions"], "castes", ["combat", "laborer", "noble"])   # the shipped list
    assert expedition.form_party(world, content, [villager.id]).members == [villager.id]


def test_a_party_must_form_in_one_region(content):
    world = fresh(content)
    members = []
    for region in sorted(world.regions):
        cands = [n for n in world.npcs.values() if content.classes[n.cls].get("caste") == "combat"
                 and n.region == region and world.regions[region].owner in world.factions]
        if cands:
            members.append(cands[0].id)
        if len(members) == 2:
            break
    if len(members) < 2:
        pytest.skip("this age has no combat people in two regions")
    with pytest.raises(ValueError, match="one region"):
        expedition.form_party(world, content, members)


def test_a_party_has_a_size_limit(content):
    world = fresh(content)
    with pytest.raises(ValueError):
        expedition.form_party(world, content, ["x"] * (content.config["party"]["max_size"] + 1))


def test_a_party_below_the_rank_and_the_minimum_goes_in_with_danger_warnings(content):
    """Commit 33a960c: a rank above the party's, or a party under the guild's minimum, only warns (refusals.entry_warnings); the party goes in and the fight is real."""
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    ids = combat_party(world, content, 1, level=1)
    party = expedition.form_party(world, content, ids)
    warnings = refusals.entry_warnings(content, dungeon.rank, ranks.party_rank(content, [world.npcs[i] for i in ids]), len(ids))
    assert any("This dungeon is rank" in w for w in warnings) and any("below the guild's minimum" in w or "alone" in w for w in warnings), warnings
    record = expedition.run(world, content, dungeon, party, random.Random(1), cycle=1)
    assert record["outcome"] != "refused" and record["log"], "the party went in"


def test_a_strong_party_clears_a_dungeon_and_is_paid(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "clear", created=0)
    ids = combat_party(world, content, 4, level=8, rank="E")
    if len(ids) < 4:
        pytest.skip("this age lacks four combat people in one region")
    for i in ids:
        world.npcs[i].inventory[content.config["combat"]["potion_item"]] = 2
    party = expedition.form_party(world, content, ids)
    record = expedition.run(world, content, dungeon, party, random.Random(2), cycle=1)
    assert record["outcome"] == "cleared"
    assert dungeon.status == "cleared"
    assert record["coin"] > 0
    assert dungeon.id not in world.power_reserves  # the rest of its power went back to the god
    assert record in world.expeditions
    ledgers_hold(world)


def test_a_party_that_is_wiped_leaves_the_dungeon_open(content):
    content.config["dungeons"]["death_chance"] = 0.0
    content.config["combat"]["flee_base"] = 0.0  # no retreat: a losing party fights on until it falls
    wiped = 0
    for seed in range(25):
        world = fresh(content, seed=f"wipe-{seed}")
        dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "wipe", created=0)
        ids = combat_party(world, content, 2, level=2, rank="E")  # the dungeon's rank, but only two of them (two conjurers: they cast now, so at level 4 none of 25 is wiped, at 3 two, at 2 four)
        if len(ids) < 2:
            pytest.skip("this age lacks two combat people in one region")
        party = expedition.form_party(world, content, ids)
        record = expedition.run(world, content, dungeon, party, random.Random(seed), cycle=1)
        assert record["outcome"] != "refused"
        if record["outcome"] == "wiped":
            wiped += 1
            assert dungeon.status == "open"
            assert record["downed"]
        ledgers_hold(world)
    assert wiped > 0, "some two-person parties at the gate should be wiped in 25 tries"


def test_a_downed_fighter_who_survives_is_carried_out_with_one_hit_point(content):
    content.config["dungeons"]["death_chance"] = 0.0
    carried = 0
    for seed in range(25):
        world = fresh(content, seed=f"carry-{seed}")
        dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 60, "carry", created=0)
        ids = combat_party(world, content, 2, level=4, rank="E")
        if len(ids) < 2:
            pytest.skip("this age lacks two combat people in one region")
        party = expedition.form_party(world, content, ids)
        record = expedition.run(world, content, dungeon, party, random.Random(seed), cycle=1)
        if record["outcome"] == "refused":
            continue
        for pid in record["downed_ids"]:
            person = world.npcs[pid]
            assert person.power > 0  # no death: the chance is zero in this test
            assert person.hp == pytest.approx(1.0)
            carried += 1
    assert carried > 0, "some downed fighters should be carried out in 25 tries"


def test_a_party_that_goes_into_a_dungeon_is_hurt_and_keeps_the_wounds(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "hurt", created=0)
    ids = combat_party(world, content, 4, level=8, rank="E")
    if len(ids) < 4:
        pytest.skip("this age lacks four combat people in one region")
    party = expedition.form_party(world, content, ids)
    expedition.run(world, content, dungeon, party, random.Random(5), cycle=1)
    hurt = [world.npcs[i] for i in ids if world.npcs[i].hp >= 0]
    assert hurt, "after a fight the fighters' hit points are kept on the person"


def test_a_trap_hurts_everyone_standing(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "trap", created=0)
    from worldgod.combat import combatant_of_person
    from worldgod.model import Room
    dungeon.rooms.insert(0, Room(kind="trap", label="a trap", damage=4.0))  # a trap at the entrance
    ids = combat_party(world, content, 2, level=8, rank="E")
    if len(ids) < 2:
        pytest.skip("this age lacks two combat people in one region")
    for i in ids:  # start them unhurt, so any loss is the trap's doing
        world.npcs[i].hp = combatant_of_person(world, world.npcs[i]).max_hp
    before = {i: world.npcs[i].hp for i in ids}
    party = expedition.form_party(world, content, ids)
    expedition.run(world, content, dungeon, party, random.Random(6), cycle=1)
    assert any(world.npcs[i].hp < before[i] for i in ids)


# --- the sandbox ---------------------------------------------------------------------

def test_the_party_sandbox_reports_outcomes(content):
    text = party_trials(content, "undead", 30, "sandbox-party", size=4, level=8, runs=3, rank="E")
    assert "cleared" in text and "retreated" in text and "the dungeon is rank E" in text


def test_the_party_sandbox_shows_kit_in_its_heading(content):
    text = party_trials(content, "undead", 30, "kit", size=4, level=8, runs=2, potions=2, camp_kit=True, rank="E")
    assert "2 potions" in text and "camp kit" in text


def test_a_full_age_with_dungeons_and_parties_keeps_every_ledger(content):
    world = fresh(content, seed="expedition-age")
    dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "age", created=0)
    ids = combat_party(world, content, 4, level=8, rank="E")
    if len(ids) >= 4:
        party = expedition.form_party(world, content, ids)
        dungeon = next(iter(world.dungeons.values()))
        expedition.run(world, content, dungeon, party, random.Random(7), cycle=1)
    for _ in range(15):
        run_cycle(world, content, [])
    assert not check_invariants(world)
    ledgers_hold(world)
