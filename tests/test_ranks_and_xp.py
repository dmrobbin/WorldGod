"""Ranks (F to A), experience from fights, the safe room, the brood lair, and training. Coin and power still balance."""
import random
from pathlib import Path

import pytest

from worldgod import adventuring, dungeon_ops, expedition, ranks, refusals
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from beats import one_stage_per_beat
from worldgod.dungeon import generate
from worldgod.money import _balance, total_coin
from worldgod.power import total_power

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="ranks-test"):
    return build_world(content, seed)


def combat_people(world, content, size, level=5, rank="F"):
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


# --- ranks ------------------------------------------------------------------------

def test_a_dungeon_is_ranked_by_the_band_its_strength_reaches(content):
    floors = content.config["ranks"]["strength_floor"]
    assert ranks.rank_for_strength(content, 0.3) == "F"
    assert ranks.rank_for_strength(content, floors["E"] - 0.01) == "F"
    assert ranks.rank_for_strength(content, floors["E"]) == "E"
    assert ranks.rank_for_strength(content, floors["D"] + 0.01) == "D"
    assert ranks.rank_for_strength(content, floors["A"] + 0.5) == "A"


def test_the_middle_of_a_band_is_ranked_as_that_band(content):
    for rank in ranks.letters(content):
        assert ranks.rank_for_strength(content, ranks.mid_strength(content, rank)) == rank


def test_a_party_is_as_strong_as_its_lowest_member(content):
    world = fresh(content)
    a, b = combat_people(world, content, 2)
    world.npcs[a].rank, world.npcs[b].rank = "D", "C"
    assert ranks.party_rank(content, [world.npcs[a], world.npcs[b]]) == "D"


def test_an_adventurer_is_promoted_after_enough_clears_of_their_own_rank(content):
    world = fresh(content)
    person = world.npcs[combat_people(world, content, 1)[0]]
    need = content.config["ranks"]["clears_to_promote"]
    for _ in range(need - 1):
        person.clears += 1
        assert not ranks.promote_if_due(content, person)
    person.clears += 1
    assert ranks.promote_if_due(content, person)
    assert person.rank == "E" and person.clears == 0


def test_the_top_rank_is_not_promoted_further(content):
    world = fresh(content)
    person = world.npcs[combat_people(world, content, 1, rank="A")[0]]
    person.clears = 99
    assert not ranks.promote_if_due(content, person)
    assert person.rank == "A"


# --- experience from fights ---------------------------------------------------------

def test_a_party_that_kills_a_monster_gains_experience(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "xp", created=0)
    ids = combat_people(world, content, 2, level=5, rank="E")
    party = expedition.form_party(world, content, ids)
    expedition.run(world, content, dungeon, party, random.Random(1), cycle=1)
    gained = sum(amount for _, amount, _, _ in world.pending_xp)
    assert gained > 0


def test_a_retreating_party_keeps_the_experience_it_earned(content):
    content.config["combat"]["flee_base"] = 1.0  # a party that is losing runs at once
    retreats = 0
    for seed in range(20):
        world = fresh(content, seed=f"retreat-{seed}")
        dungeon = dungeon_ops.create(world, content, "dungeon_god", "insects", 90, "retreat", created=0)  # rank B
        ids = combat_people(world, content, 2, level=5, rank="B")
        if len(ids) < 2:
            pytest.skip("this age lacks two combat people in one region")
        party = expedition.form_party(world, content, ids)
        record = expedition.run(world, content, dungeon, party, random.Random(seed), cycle=1)
        if record["outcome"] == "retreated":
            retreats += 1
            assert dungeon.status == "open"  # a retreat does not end the dungeon
            assert record["xp"] > 0 or record["rooms_cleared"] == 0  # what they earned before running is kept
            assert sum(amount for _, amount, _, _ in world.pending_xp) == pytest.approx(record["xp"])
    assert retreats > 0, "a rank B party against a rank B dungeon should retreat at least once in 20 tries"


def test_a_fighter_who_dies_in_the_dungeon_earns_nothing_from_that_run(content):
    content.config["dungeons"]["death_chance"] = 1.0  # every downed fighter dies
    deaths = 0
    for seed in range(20):
        world = fresh(content, seed=f"death-{seed}")
        dungeon = dungeon_ops.create(world, content, "dungeon_god", "insects", 90, "death", created=0)
        ids = combat_people(world, content, 2, level=2, rank="B")
        if len(ids) < 2:
            pytest.skip("this age lacks two combat people in one region")
        party = expedition.form_party(world, content, ids)
        expedition.run(world, content, dungeon, party, random.Random(seed), cycle=1)
        dead = {i for i in ids if world.npcs[i].power <= 0}
        queued = {pid for pid, _, _, _ in world.pending_xp}
        deaths += len(dead)
        assert not (dead & queued)
    assert deaths > 0, "some fighters should fall and die in 20 tries"


# --- the safe room -----------------------------------------------------------------

def test_every_dungeon_with_room_for_one_has_a_safe_room_before_its_boss(content):
    """The middle room before the boss is a safe room, unless the layout rules need it as a fight (a dungeon of three rooms is two fights and the boss;
    dungeons.min_fights), so every dungeon of four rooms or more has one."""
    checked = 0
    for seed in range(15):
        dungeon = generate(content, "undead", 60, f"safe-{seed}", "d")
        if len(dungeon.rooms) >= 4:
            checked += 1
            assert any(r.kind == "camp" for r in dungeon.rooms[:-1]), seed
    assert checked >= 5


def test_a_dungeon_monster_gives_experience_scaled_by_strength(content):
    dungeon = generate(content, "undead", 60, "xp-scale", "d")
    monster = next(r for r in dungeon.rooms if r.kind == "encounter")
    assert monster.xp > 0
    share = 1.0  # a room with company pays each foe a share of the lone monster's experience (tests/test_dungeon_foes.py)
    if monster.adds:
        share = content.config["dungeons"]["foes"]["foe_scale"][str(min(len(monster.adds) + 1, 5))]["reward"]
    assert monster.xp == pytest.approx(content.dungeons["monsters"][
        next(k for k, v in content.dungeons["monsters"].items() if v["label"] == monster.label)]["xp"] * dungeon.strength * share)


# --- the brood lair -----------------------------------------------------------------

def test_the_brood_lair_is_part_of_every_world_and_never_expires(content):
    content.config["dungeons"]["expires_after"] = 10  # the rule, not the configured length (2400 beats would take an age)
    world = fresh(content)
    lair = world.dungeons["lair-brood"]
    assert lair.permanent and lair.status == "open" and lair.rank == "A"
    assert lair.zone and world.zones[lair.zone].region == "marrow"
    for _ in range(content.config["dungeons"]["expires_after"] + 5):
        run_cycle(world, content, [])
    assert world.dungeons["lair-brood"].status == "open"


def test_the_brood_lair_holds_queen_maw_and_no_coin(content):
    world = fresh(content)
    lair = world.dungeons["lair-brood"]
    assert lair.rooms[-1].label == "Queen Maw"
    assert lair.treasury == 0


def test_a_rookie_party_enters_the_brood_lair_with_a_danger_warning(content):
    """A dungeon above the party's rank is no longer refused (commit 33a960c): the entry carries a DANGER line (refusals.entry_warnings) and the party goes in."""
    world = fresh(content)
    ids = combat_people(world, content, 3, level=10, rank="F")
    party = expedition.form_party(world, content, ids)
    lair = world.dungeons["lair-brood"]
    warnings = refusals.entry_warnings(content, lair.rank, ranks.party_rank(content, [world.npcs[i] for i in ids]), len(ids))
    assert any(w.startswith("DANGER!//") and f"rank {lair.rank}" in w and "rank F" in w for w in warnings), warnings
    record = expedition.run(world, content, lair, party, random.Random(4), cycle=1)
    assert record["outcome"] != "refused" and record["party_rank"] == "F"


def test_the_god_never_makes_the_lair_theme(content):
    one_stage_per_beat(content)  # the dungeon god acts on the strategic tick; this test runs forty cycles, as before
    world = fresh(content)
    for _ in range(40):
        run_cycle(world, content, [])
    made = [d for d in world.dungeons.values() if d.god == "dungeon_god"]
    assert made and all(d.theme != "brood_lair" for d in made)


# --- parties and ranks ------------------------------------------------------------------

def test_a_party_may_enter_a_dungeon_above_its_rank_and_is_warned(content):
    """Commit 33a960c: a rank above the party's is a warning, not a refusal. A party over the maximum is still refused (see test_expeditions)."""
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "above", created=0)  # rank E
    ids = combat_people(world, content, 2, level=5, rank="F")
    party = expedition.form_party(world, content, ids)
    warnings = refusals.entry_warnings(content, dungeon.rank, "F", len(ids))
    assert any(w.startswith("DANGER!//") and "rank E" in w and "rank F" in w for w in warnings), warnings
    assert refusals.entry_warnings(content, "F", "F", content.config["guild"]["min_party"]) == [], "no warning when the party is at the dungeon's rank and the guild's minimum"
    assert expedition.run(world, content, dungeon, party, random.Random(5), cycle=1)["outcome"] != "refused"


def test_a_clear_promotes_survivors_who_share_the_dungeons_rank(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "promote", created=0)  # rank E
    ids = combat_people(world, content, 4, level=8, rank="E")
    if len(ids) < 4:
        pytest.skip("this age lacks four combat people in one region")
    for i in ids:
        world.npcs[i].inventory[content.config["combat"]["potion_item"]] = 2
    party = expedition.form_party(world, content, ids)
    record = expedition.run(world, content, dungeon, party, random.Random(6), cycle=1)
    assert record["outcome"] == "cleared"
    for i in ids:
        if world.npcs[i].power > 0:
            assert world.npcs[i].clears == 1


def test_adventurers_only_go_into_a_dungeon_of_their_own_rank(content):
    world = fresh(content)
    guild = next(iter(world.guilds.values()))
    for other in world.npcs.values():  # only the party below is independent: the seeded adventurers stay out
        if "adventurer" in other.tags:
            other.faction = "crown"
    members = combat_people(world, content, 3, level=5, rank="D")
    for i in members:
        world.npcs[i].faction = None
        world.npcs[i].region = guild.region
        world.npcs[i].hp = -1.0
    # only a rank F dungeon is open here: the rank D party must not take it
    rookie = dungeon_ops.create(world, content, "dungeon_god", "undead", 8, "rookies", created=0)
    rookie.known = [guild.region]
    rookie.rank = "F"
    for d in world.dungeons.values():
        if d.id != rookie.id and d.id != "lair-brood":
            d.status = "closed"
    assert adventuring._choose_party(world, content, guild) is None


# --- training ---------------------------------------------------------------------------

def test_a_survivor_trains_once_and_pays_the_guild_the_fee(content):
    world = fresh(content)
    guild = next(iter(world.guilds.values()))
    person = world.npcs[combat_people(world, content, 1, level=6, rank="F")[0]]
    person.faction = None
    person.region = guild.region
    person.cls = "adventurer"
    person.wealth = 50.0
    person.stats = {k: 1.0 for k in person.stats}  # no stat is asked for: the level is the whole gate (Daryl, 2026-12-05)
    before_total, before_purse = total_coin(world), guild.purse
    trained = adventuring.train(world, content, guild, [person], n=1)
    fee = content.config["guild"]["training_fee"]
    assert trained == [person]
    assert person.cls in content.config["guild"]["training"]
    assert guild.purse == pytest.approx(before_purse + fee)
    assert total_coin(world) == pytest.approx(before_total)
    again = adventuring.train(world, content, guild, [person], n=2)
    assert again == []  # already trained: no second fee, no second loss of level
    assert guild.purse == pytest.approx(before_purse + fee)


def test_a_full_age_with_ranks_the_lair_and_training_keeps_every_ledger(content):
    world = fresh(content, seed="ranks-age")
    for _ in range(80):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    ledgers_hold(world)
    assert world.dungeons["lair-brood"].status == "open"


def test_the_top_of_the_ladder_is_a_well_built_level_50_party(content):
    # measured: a well-built level 50 party (mythril, grade A armour) clears about half of strength 7 dungeons
    assert 6.5 <= ranks.mid_strength(content, "A") <= 8.0
    assert content.config["lair"]["strength"] > content.config["ranks"]["strength_floor"]["A"] * 1.5
