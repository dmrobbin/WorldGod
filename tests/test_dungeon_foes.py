"""Several foes to a dungeon room (dungeon.py add_foes, expedition.py): how many a room holds by the dungeon's rank and room kind, mixed kinds,
distinct names, each foe weaker than a lone one so the room is about as hard as before, and the experience and loot each gives."""
import copy
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import dungeon_ops, expedition
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.dungeon import foe_names, foes_of, generate
from worldgod.model import Room

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def theme_of(content, rank):
    """A spend that makes a dungeon of this rank (its middle strength)."""
    from worldgod import ranks
    from worldgod.dungeon import spend_for
    return spend_for(content.config["dungeons"], ranks.mid_strength(content, rank))


def no_foes(content):
    """The same content with no extra foes anywhere: what a dungeon was before."""
    plain = copy.deepcopy(content)
    foes = plain.config["dungeons"]["foes"]
    for kind in ("encounter", "boss"):
        for rank in foes[kind]:
            foes[kind][rank] = [0, 0]
    return plain


# --- how many ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("rank", ["F", "E", "D", "C", "B", "A"])
def test_a_rooms_foes_stay_in_the_range_the_rank_gives(content, rank):
    foes_cfg = content.config["dungeons"]["foes"]
    seen_encounter, seen_boss = set(), set()
    for n in range(40):
        dungeon = generate(content, "undead", theme_of(content, rank), "range", f"d{n}")
        assert dungeon.rank == rank
        for room in dungeon.rooms:
            if room.kind == "encounter":
                seen_encounter.add(len(room.adds))
            elif room.kind == "boss":
                seen_boss.add(len(room.adds))
    low, high = foes_cfg["encounter"][rank]
    assert min(seen_encounter) >= low and max(seen_encounter) <= high
    low, high = foes_cfg["boss"][rank]
    assert min(seen_boss) >= low and max(seen_boss) <= high
    assert min(seen_boss) >= 1  # a boss always has a retinue, at every rank
    if high > low:
        assert len(seen_boss) > 1  # and the range is used


def test_stronger_dungeons_put_more_foes_in_a_room(content):
    def average(rank):
        counts = [len(foes_of(room)) for n in range(40) for room in generate(content, "insects", theme_of(content, rank), "more", f"d{n}").rooms
                  if room.kind == "encounter"]
        return sum(counts) / len(counts)
    assert average("F") < average("D") < average("A")


def test_a_dungeon_is_the_same_every_time_it_is_made(content):
    a = generate(content, "insects", 120, "same", "d1")
    b = generate(content, "insects", 120, "same", "d1")
    assert [(r.kind, r.label, round(r.hp, 6), [(x.label, round(x.hp, 6)) for x in r.adds]) for r in a.rooms] == \
           [(r.kind, r.label, round(r.hp, 6), [(x.label, round(x.hp, 6)) for x in r.adds]) for r in b.rooms]


def test_adding_foes_leaves_the_layout_of_the_rooms_as_it_was(content):
    """The extra foes are drawn from their own stream: the kinds of room, and the monster each one is made from, do not move."""
    plain = no_foes(content)
    for n in range(10):
        with_foes = generate(content, "undead", 150, "layout", f"d{n}")
        without = generate(plain, "undead", 150, "layout", f"d{n}")
        assert [(r.kind, r.label) for r in with_foes.rooms] == [(r.kind, r.label) for r in without.rooms]
        assert all(not r.adds for r in without.rooms)


# --- what they are ----------------------------------------------------------------------------------------------------

def test_a_boss_room_holds_the_boss_first_and_its_retinue_after(content):
    dungeon = generate(content, "undead", theme_of(content, "C"), "boss", "d1")
    boss = dungeon.rooms[-1]
    group = foes_of(boss)
    assert group[0] is boss and boss.label == "Skeleton Knight" and len(group) >= 3
    assert all(f.kind == "encounter" for f in group[1:])  # only the room's own monster is a boss
    assert all(f.label in ("skeleton", "ghoul", "wight") for f in group[1:])


def test_foes_are_mixed_where_the_theme_has_other_monsters(content):
    mixed = copy.deepcopy(content)
    mixed.config["dungeons"]["foes"]["mixed_chance"] = 1.0
    for n in range(20):
        for room in generate(mixed, "undead", theme_of(mixed, "C"), "mix", f"d{n}").rooms:
            if room.kind == "encounter" and room.adds:
                assert room.adds[0].label != room.label  # always another kind
    single = copy.deepcopy(content)
    single.config["dungeons"]["foes"]["mixed_chance"] = 0.0
    for n in range(20):
        for room in generate(single, "undead", theme_of(single, "C"), "mix", f"d{n}").rooms:
            if room.kind == "encounter":
                assert all(add.label == room.label for add in room.adds)  # always the same kind


def test_a_theme_with_one_monster_cannot_mix(content):
    one = copy.deepcopy(content)
    one.dungeons["themes"]["undead"]["room_monsters"] = ["skeleton"]
    one.config["dungeons"]["foes"]["mixed_chance"] = 1.0
    for n in range(10):
        for room in generate(one, "undead", theme_of(one, "C"), "one", f"d{n}").rooms:
            assert all(add.label == "skeleton" for add in room.adds)


def test_names_tell_the_foes_apart():
    assert foe_names(["skeleton"]) == ["Skeleton"]
    assert foe_names(["giant spider", "giant spider", "giant wasp"]) == ["Giant Spider A", "Giant Spider B", "Giant Wasp"]
    assert foe_names(["Skeleton Knight", "skeleton", "skeleton", "skeleton"]) == ["Skeleton Knight", "Skeleton A", "Skeleton B", "Skeleton C"]


def test_a_room_from_an_older_save_has_no_adds():
    old = SimpleNamespace(kind="encounter", label="skeleton")  # no `adds` at all
    assert foes_of(old) == [old]
    assert foes_of(SimpleNamespace(kind="camp")) == []


# --- how hard, how rich -----------------------------------------------------------------------------------------------

def test_each_foe_in_a_crowded_room_is_weaker_than_a_lone_one(content):
    plain = no_foes(content)
    crowded = 0
    for n in range(30):
        with_foes = generate(content, "undead", theme_of(content, "C"), "weak", f"d{n}")
        without = generate(plain, "undead", theme_of(plain, "C"), "weak", f"d{n}")
        for room, alone in zip(with_foes.rooms, without.rooms):
            if room.kind == "encounter" and room.adds:
                crowded += 1
                assert room.hp < alone.hp and room.attack < alone.attack
                for foe in foes_of(room):
                    if foe.label == alone.label:  # the same kind of monster, made at the same strength
                        assert foe.hp < alone.hp and foe.attack < alone.attack
    assert crowded > 5


def test_a_crowded_room_is_about_as_hard_as_a_lone_monster_was(content):
    """Total hit points times total attack (the group's weight in a fight) stays within a small multiple of the lone monster's: the party is not
    asked for several times the work. (The 100-day bar and the dungeon trials measure the real rates.)"""
    plain = no_foes(content)
    ratios = []
    for n in range(30):
        with_foes = generate(content, "undead", theme_of(content, "C"), "hard", f"d{n}")
        without = generate(plain, "undead", theme_of(plain, "C"), "hard", f"d{n}")
        for room, alone in zip(with_foes.rooms, without.rooms):
            if room.kind == "encounter" and room.adds:
                group = foes_of(room)
                k = len(group)
                ratios.append(sum(f.hp for f in group) * sum(f.attack for f in group) / (alone.hp * alone.attack))
    assert ratios and 0.8 < sum(ratios) / len(ratios) < 3.0 and max(ratios) < 4.5


def test_experience_and_loot_scale_with_the_foes(content):
    """Each foe gives a share of what a lone monster did, and together they give somewhat more, not several times more."""
    plain = no_foes(content)
    for n in range(30):
        with_foes = generate(content, "undead", theme_of(content, "D"), "pay", f"d{n}")
        without = generate(plain, "undead", theme_of(plain, "D"), "pay", f"d{n}")
        for room, alone in zip(with_foes.rooms, without.rooms):
            if room.kind == "encounter" and room.adds:
                group = foes_of(room)
                total = sum(f.xp for f in group)
                assert alone.xp * 0.6 < total < alone.xp * 3.0  # a stronger kind among them (a wight beside a skeleton) pays more
                assert all(f.xp < alone.xp for f in group if f.label == alone.label)
                if alone.loot:
                    assert sum(sum(f.loot.values()) for f in group if f.label == room.label) <= sum(alone.loot.values()) * 2.0
            if room.kind == "boss":
                assert room.xp == pytest.approx(alone.xp)  # the boss keeps all its experience; its retinue's is on top
                assert sum(f.xp for f in foes_of(room)) > alone.xp


def test_castle_guards_in_a_crowded_room_all_carry_the_extra_loot(content):
    foes_cfg = content.config["dungeons"]["foes"]
    guards_checked = 0
    for n in range(60):
        for room in generate(content, "undead", theme_of(content, "C"), "castle", f"d{n}").rooms:
            if room.kind == "encounter" and room.locked and room.adds:
                share = foes_cfg["foe_scale"][str(min(len(room.adds) + 1, 5))]["reward"]
                for foe in foes_of(room):
                    base = {"skeleton": "skeleton", "ghoul": "ghoul", "wight": "wight"}[foe.label]
                    for item, qty in content.dungeons["monsters"][base].get("loot", {}).items():
                        assert foe.loot[item] == pytest.approx(qty * share * content.config["castle"]["guard_loot"], abs=0.002)
                        guards_checked += 1
    assert guards_checked


# --- the run ----------------------------------------------------------------------------------------------------------

def party_of(world, content, size, level):
    by_region = {}
    for n in sorted(world.npcs.values(), key=lambda p: p.id):
        if content.classes[n.cls].get("caste") == "combat" and world.regions[n.region].owner in world.factions:
            by_region.setdefault(n.region, []).append(n)
    region = max(sorted(by_region), key=lambda r: len(by_region[r]))
    members = by_region[region][:size]
    for m in members:
        initialise(m, content.classes[m.cls], world, content, level)
        m.rank = "F"
    return members


def test_a_party_fights_every_foe_in_a_room_and_each_kill_pays(content):
    world = build_world(content, "foes-run")
    members = party_of(world, content, 4, 20)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "foes-run", created=0)
    dungeon.rank = "F"
    weak = dict(kind="encounter", hp=5.0, attack=1.0, armour=0.0, speed=3.0)
    room = Room(label="skeleton", xp=10.0, loot={"iron": 1.0}, **weak)
    room.adds = [Room(label="skeleton", xp=6.0, loot={"iron": 0.5}, **weak), Room(label="ghoul", xp=4.0, loot={}, **weak)]
    dungeon.rooms = [room]
    party = expedition.form_party(world, content, [m.id for m in members])
    record = expedition.run(world, content, dungeon, party, random.Random("foes-run"), cycle=1)
    assert record["outcome"] == "cleared" and not record["died"]
    fight = record["rooms"][0]["fight"]
    assert fight["foes"] == ["Skeleton A", "Skeleton B", "Ghoul"] and fight["foe"] == "Skeleton A, Skeleton B and Ghoul"
    assert record["xp"] == pytest.approx(10.0 + 6.0 + 4.0)  # every foe that fell paid its experience once, divided evenly among the four who stood (5 each)
    assert all(share == pytest.approx(5.0) for share in record["xp_by"].values())
    assert record["loot"]["iron"] == pytest.approx(1.5)  # and left its loot
    log = " ".join(record["log"])
    assert "Skeleton A falls" in log or "Skeleton B falls" in log or "Ghoul falls" in log


def test_the_fight_line_up_names_and_keys_every_foe(content):
    from worldgod.combat import combatant_of_monster
    group = [Room(kind="encounter", label="giant spider", hp=9.0, attack=3.0), Room(kind="encounter", label="giant spider", hp=9.0, attack=3.0)]
    names = foe_names([g.label for g in group])
    keys = ["0-foe", "0-foe-2"]
    foes = [combatant_of_monster(g, k, n) for g, k, n in zip(group, keys, names)]
    assert [f.name for f in foes] == ["Giant Spider A", "Giant Spider B"] and [f.key for f in foes] == keys and not any(f.boss for f in foes)


def test_a_boss_in_a_room_with_adds_is_still_the_only_boss(content):
    from worldgod.combat import combatant_of_monster
    dungeon = generate(content, "undead", theme_of(content, "C"), "boss-flag", "d1")
    room = dungeon.rooms[-1]
    flags = [combatant_of_monster(f, f"k{n}", f.label).boss for n, f in enumerate(foes_of(room))]
    assert flags[0] and not any(flags[1:])
