"""Castles in the dungeons of rank C and above, adventurers entering the realm, and the rank bonus in battle."""
import random
from pathlib import Path

import pytest

from worldgod import recruitment
from worldgod.battle import strength
from worldgod.content import build_world, load_content
from worldgod.dungeon import generate, spend_for
from worldgod import dungeon_ops, expedition
from worldgod.character import initialise
from worldgod.money import total_coin
from worldgod.cycle import run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="castle-test"):
    return build_world(content, seed)


def spend_at(content, strength):
    return spend_for(content.config["dungeons"], strength)


# --- castles ----------------------------------------------------------------------

def test_a_rank_e_dungeon_has_no_castle(content):
    dungeon = generate(content, "undead", 30, "no-castle", "d")
    assert dungeon.rank == "E"
    assert not any(r.locked for r in dungeon.rooms)


def test_a_rank_c_dungeon_ends_in_a_sealed_castle(content):
    dungeon = generate(content, "undead", spend_at(content, 3.5), "castle", "d")
    assert dungeon.rank == "C"
    locked = [r for r in dungeon.rooms if r.locked]
    assert locked and locked[-1].kind == "boss"
    assert any(r.kind == "treasure" and r.label == "the vault" for r in dungeon.rooms)


def test_the_vault_holds_the_most_valuable_loot(content):
    dungeon = generate(content, "undead", spend_at(content, 3.5), "vault", "d")
    vault = next(r for r in dungeon.rooms if r.label == "the vault")
    others = [r.coin for r in dungeon.rooms if r is not vault]
    assert vault.coin >= max(others)
    assert vault.coin >= dungeon.treasury * content.config["castle"]["vault_share"] - 1e-6  # at least its share


def test_a_castle_pays_out_its_treasure_in_full(content):
    for seed in ("a", "b", "c"):
        dungeon = generate(content, "insects", spend_at(content, 4.0), seed, "d")
        assert sum(r.coin for r in dungeon.rooms) == pytest.approx(dungeon.treasury)


def test_castle_guards_carry_extra_loot(content):
    dungeon = generate(content, "undead", spend_at(content, 3.5), "guards", "d")
    guards = [r for r in dungeon.rooms if r.locked and r.kind == "encounter"]
    assert guards
    base = content.dungeons["monsters"][next(k for k, v in content.dungeons["monsters"].items()
                                              if v["label"] == guards[0].label)]["loot"]
    for material, amount in base.items():
        assert guards[0].loot[material] == pytest.approx(amount * content.config["castle"]["guard_loot"])


def test_a_party_cannot_retreat_once_it_has_entered_the_castle(content):
    content.config["combat"]["flee_base"] = 1.0  # any losing party would run, if it could
    retreats_inside = 0
    for seed in range(20):
        world = fresh(content, seed=f"sealed-{seed}")
        world.gods["dungeon_god"].power = 1000.0  # a castle costs more power than a god starts with
        dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", spend_at(content, 3.5), "sealed", created=0)
        if not any(r.locked for r in dungeon.rooms):
            pytest.skip("no castle generated")
        first_locked = next(i for i, r in enumerate(dungeon.rooms) if r.locked)
        members = sorted((p for p in world.npcs.values() if content.classes[p.cls].get("caste") == "combat"
                          and world.regions[p.region].owner in world.factions), key=lambda p: p.id)[:3]
        if len(members) < 2:
            pytest.skip("this age lacks combat people")
        for m in members:
            initialise(m, content.classes[m.cls], world, content, 5)
            m.rank = "C"
        party = expedition.form_party(world, content, [m.id for m in members])
        record = expedition.run(world, content, dungeon, party, random.Random(seed), cycle=1)
        if record["outcome"] == "retreated" and record["rooms_cleared"] >= first_locked:
            retreats_inside += 1
    assert retreats_inside == 0


def test_the_lair_is_a_castle(content):
    world = fresh(content)
    lair = world.dungeons["lair-brood"]
    assert any(r.locked for r in lair.rooms)


# --- adventurers entering the realm -------------------------------------------------------

def test_the_realm_starts_with_about_one_adventurer_for_every_five_villagers(content):
    world = fresh(content)
    villagers = recruitment.villager_count(world)
    adventurers = recruitment.adventurer_count(world)
    # the seeded masters (trainers, enchanters) each took a villager's place after the adventurers were counted, so allow for them
    assert adventurers == pytest.approx(villagers * content.config["adventurers"]["ratio"], abs=3)
    assert recruitment.deficit(world, content) <= 0


def test_new_adventurers_start_with_basic_gear_and_a_combat_class(content):
    from worldgod.recruitment import new_adventurer
    world = fresh(content)
    made = [new_adventurer(world, content, 900 + k, 1) for k in range(20)]  # new ones, as they enter the realm
    for person in made:
        assert person.cls in content.config["adventurers"]["classes"] or person.cls == content.config["adventurers"]["noble_class"]
        owned = [g for g in world.gear.values() if g.owner == person.id]
        assert len(owned) >= len(content.config["adventurers"]["gear"])


def test_adventurers_are_a_mix_of_independent_and_loyal(content):
    content.config["adventurers"]["ratio"] = 1.0
    content.config["adventurers"]["loyal_share"] = 0.5
    world = fresh(content, seed="mix")
    factions = {p.faction for p in world.npcs.values() if "adventurer" in p.tags}
    assert None in factions
    assert factions - {None}, "some should be loyal to a major faction"
    assert (factions - {None}) <= set(content.config["adventurers"]["loyal_factions"])


def test_no_adventurers_enter_while_the_realm_has_a_surplus(content):
    world = fresh(content)
    assert recruitment.regulate(world, content, n=1) == []


def test_adventurers_enter_at_most_one_a_cycle_while_short(content):
    world = fresh(content)
    world.npcs = {k: v for k, v in world.npcs.items() if "adventurer" not in v.tags}  # the realm has none
    content.config["adventurers"]["ratio"] = 0.5
    arrived = recruitment.regulate(world, content, n=1)
    assert 0 < len(arrived) <= content.config["adventurers"]["new_per_cycle"]


def test_a_full_age_with_recruitment_and_castles_keeps_every_ledger(content):
    world = fresh(content, seed="castle-age")
    for _ in range(60):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


# --- battle -----------------------------------------------------------------------------

def test_a_higher_rank_adventurer_is_stronger_in_battle(content):
    world = fresh(content)
    person = next(p for p in world.npcs.values() if "adventurer" in p.tags)
    person.rank = "F"
    low = strength(world, person)
    person.rank = "A"
    high = strength(world, person)
    assert high > low
