"""Labyrinth rooms (docs/LABYRINTHS.md, step L1; the same piece the Proving Halls' T14a needs): a theme's monsters may name a line stage ("line/stage" or
"line/stage@level"), the room carries the line, stage and level, and its foe is built the way a hunt builds a creature, not from flat numbers."""
import copy
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import combat, dungeon, expedition, wild, xp_rules
from worldgod.content import build_world, load_content, validate_content as validate
from worldgod.creation import make_into
from worldgod.dungeon import generate, foes_of, line_entry
from worldgod.model import Room

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"

FLOOR = {"label": "Larval hollow", "rank": "F",
         "room_monsters": ["marrow_brood/larva", "blue_slime/blue_slime", "undead_spirit/spirit"],
         "boss": {"label": "The Warden", "line": "marrow_brood", "stage": "larva"}}


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.dungeons["labyrinth_themes"]["floor_f"] = copy.deepcopy(FLOOR)
    return c


def floor(content, seed="lab", n=1, **kw):
    return generate(content, "floor_f", 5.0, seed, f"lab-{n}", **kw)


def fighting_rooms(d):
    return [r for r in d.rooms if r.kind in ("encounter", "boss")]


# --- the entry -------------------------------------------------------------------------------------------------------

def test_an_entry_names_a_line_stage_and_maybe_a_level(content):
    assert line_entry(content, "marrow_brood/larva") == ("marrow_brood", "larva", None)
    assert line_entry(content, "marrow_brood/drone@9") == ("marrow_brood", "drone", 9)
    assert line_entry(content, {"line": "marrow_brood", "stage": "drone", "level": 7}) == ("marrow_brood", "drone", 7)
    with pytest.raises(KeyError):
        line_entry(content, "marrow_brood/no_such_stage")
    with pytest.raises(KeyError):
        line_entry(content, "no_such_line/larva")


def test_a_labyrinth_theme_is_found_by_id_and_a_world_theme_still_is(content):
    assert dungeon.theme_of(content, "floor_f")["rank"] == "F"
    assert dungeon.theme_of(content, "undead")["label"]


def test_the_gods_never_draw_a_labyrinth_theme(content):
    import inspect
    from worldgod import gods
    assert "labyrinth_themes" not in inspect.getsource(gods)
    assert "floor_f" not in content.dungeons["themes"]


# --- the rooms --------------------------------------------------------------------------------------------------------

def test_every_foe_room_is_a_line_stage_with_that_creatures_numbers(content):
    d = floor(content)
    assert d.rank == "F"
    rooms = fighting_rooms(d)
    assert rooms and d.rooms[-1].kind == "boss"
    for room in rooms:
        for foe in foes_of(room):
            assert foe.line and foe.stage and foe.level >= 1
            index = next(i for i, s in enumerate(content.monsters[foe.line]["stages"]) if s["id"] == foe.stage)
            made = wild._template(content, foe.line, index, foe.level)
            assert foe.armour == made.armour and foe.speed == made.speed
            assert foe.hp > 0 and foe.attack > 0
    lone = [r for r in rooms if not r.adds and r.kind == "encounter"]
    for room in lone:  # a foe that stands alone is the creature in full
        index = next(i for i, s in enumerate(content.monsters[room.line]["stages"]) if s["id"] == room.stage)
        made = wild._template(content, room.line, index, room.level)
        assert room.hp == pytest.approx(made.max_hp) and room.attack == pytest.approx(made.attack)


def test_the_foes_level_is_the_entrys_then_the_floors_then_the_stages_own(content):
    content.dungeons["labyrinth_themes"]["floor_f"]["room_monsters"] = ["marrow_brood/drone@9", "marrow_brood/drone"]
    own = int(next(s for s in content.monsters["marrow_brood"]["stages"] if s["id"] == "drone")["requires"]["level"])
    levels: set = set()
    for n in range(12):
        for room in fighting_rooms(floor(content, n=n)):
            if room.kind == "encounter":
                levels.add(room.level)
    assert levels == {9, own}
    levels = set()
    for n in range(12):
        for room in fighting_rooms(floor(content, n=n, foe_level=14)):
            if room.kind == "encounter":
                levels.add(room.level)
    assert levels == {9, 14}


def test_a_stage_that_asks_for_no_level_is_built_at_1(content):
    for room in fighting_rooms(floor(content)):
        if room.stage == "larva":
            assert room.level == 1


def test_a_line_room_pays_what_a_hunt_of_the_same_creature_pays(content):
    d = floor(content, "pay", 1)
    for room in d.rooms:
        if room.kind == "encounter" and not room.adds:
            rating = content.monsters[room.line]["stages"][[s["id"] for s in content.monsters[room.line]["stages"]].index(room.stage)]["rating"]
            assert room.xp == pytest.approx(wild.stage_xp(content, room.level, rating))
            assert room.loot == wild.stage_drops(content, room.line, room.stage, rating)
    # a stage that has a wild entry drops that entry's material, by its rating
    assert wild.stage_drops(content, "undead_spirit", "spirit", "F") == {"bone": 2}
    assert wild.stage_drops(content, "marrow_brood", "larva", "F") == {}   # not a wild entry: nothing to drop


def test_the_hunts_own_experience_is_unchanged_by_the_shared_helper(content):
    person = SimpleNamespace(level=1)
    rep = {"kind": "spirit", "rating": "F", "level": 3, "surprise": True, "stage": None}
    cfg = wild.hunt_cfg(content)
    from worldgod.character import xp_cost
    want = xp_cost(3, content.config["character"]) * cfg["xp_level_share"] * cfg["xp_by_rating"]["F"] * cfg["surprise_xp"]
    assert wild.kill_xp(content, person, rep) == want


def test_a_room_of_several_foes_makes_each_weaker_and_shares_the_reward(content):
    found = False
    for n in range(30):
        for room in fighting_rooms(floor(content, n=n)):
            if room.adds and room.kind == "encounter":
                found = True
                index = next(i for i, s in enumerate(content.monsters[room.line]["stages"]) if s["id"] == room.stage)
                made = wild._template(content, room.line, index, room.level)
                assert room.hp < made.max_hp and room.attack < made.attack  # weaker than a lone one
                assert room.xp < wild.stage_xp(content, room.level, made.rank)
                return
    assert found, "no room of several foes in 30 floors"


def test_a_line_boss_has_a_retinue_and_draws_no_mutations(content):
    boss = floor(content).rooms[-1]
    assert boss.kind == "boss" and boss.line == "marrow_brood" and boss.label == "The Warden"
    assert boss.adds, "a boss always has a retinue"
    assert boss.mutations == []


def test_the_same_seed_makes_the_same_floor_and_another_makes_another(content):
    def sketch(d):
        return [(r.kind, r.line, r.stage, r.level, round(r.hp, 3), len(r.adds)) for r in d.rooms]
    assert sketch(floor(content, "a", 1)) == sketch(floor(content, "a", 1))
    assert sketch(floor(content, "a", 1)) != sketch(floor(content, "b", 2))


def test_a_line_room_is_not_made_stronger_by_the_dungeons_strength(content):
    weak = generate(content, "floor_f", 2.0, "s", "d1")
    strong = generate(content, "floor_f", 40.0, "s", "d1")
    for a, b in zip(fighting_rooms(weak), fighting_rooms(strong)):
        if a.kind == "encounter" and not a.adds and not b.adds:
            assert a.hp == pytest.approx(b.hp)


# --- the foe in a fight ----------------------------------------------------------------------------------------------

def test_a_line_room_fights_as_the_creature_a_hunt_builds(content):
    room = Room(kind="encounter", label="Skeleton", line="skeleton", stage="skeleton", level=5, hp=1, attack=1)
    index = 0
    made = wild._template(content, "skeleton", index, 5)
    room.hp, room.attack = made.max_hp, made.attack
    foe = combat.combatant_of_monster(room, "k", "Skeleton", content=content)
    assert foe.max_hp == pytest.approx(made.max_hp) and foe.attack == pytest.approx(made.attack)
    assert foe.level == 5 and foe.rank == made.rank
    assert foe.abilities == made.abilities and foe.armour == made.armour
    assert foe.key == "k" and foe.name == "Skeleton" and foe.side == "foes"
    other = combat.combatant_of_monster(room, "j", "Skeleton B", content=content)
    foe.hp -= 3
    assert other.hp == other.max_hp, "each foe is its own copy: what a fight does to one never reaches another"


def test_a_weaker_room_makes_the_foes_blow_and_abilities_weaker_by_the_same_share(content):
    full = floor(content, "w", 1)
    room = next(r for r in full.rooms if r.kind == "encounter")
    index = next(i for i, s in enumerate(content.monsters[room.line]["stages"]) if s["id"] == room.stage)
    made = wild._template(content, room.line, index, room.level)
    room.hp, room.attack = made.max_hp * 0.5, made.attack * 0.25
    foe = combat.combatant_of_monster(room, "k", "X", content=content)
    assert foe.max_hp == pytest.approx(made.max_hp * 0.5) and foe.hp == foe.max_hp
    assert foe.attack == pytest.approx(made.attack * 0.25)
    assert foe.might == pytest.approx(made.might * 0.25)


def test_a_line_stage_with_body_parts_carries_them_into_the_fight(content):
    room = _room_of(content, "marrow_brood", "warrior")
    foe = combat.combatant_of_monster(room, "k", "Warrior", content=content)
    assert foe.marks, "the parts of the stages it came through show on the line-up"


def _room_of(content, line, stage):
    return dungeon._line_room(content, f"{line}/{stage}")


def test_a_flat_room_and_a_room_from_an_old_save_are_built_as_before(content):
    flat = SimpleNamespace(kind="encounter", label="skeleton", hp=14.0, attack=4.0, armour=1.0, speed=5.0, loot={"bone": 1}, xp=3.0)  # no line, no row: a save from before
    foe = combat.combatant_of_monster(flat, "k", "Skeleton", content=content)
    assert foe.max_hp == 14.0 and foe.attack == 4.0 and foe.loot == {"bone": 1}
    room = Room(kind="encounter", label="x", hp=3, attack=1)
    assert room.line == "" and room.stage == "" and room.level == 0
    old = Room(kind="encounter", label="x", hp=3, attack=1)
    del old.__dict__["line"], old.__dict__["stage"], old.__dict__["level"]   # an object unpickled from before the fields: the class defaults read through
    assert old.line == "" and dungeon.stage_rating(content, old) == ""
    assert combat.combatant_of_monster(old, "k", "X", content=content).max_hp == 3


def test_the_ordinary_dungeons_are_the_ones_they_were(content):
    d = generate(content, "undead", 10.0, "plain", "d1")
    assert all(not r.line for r in d.rooms + [a for r in d.rooms for a in r.adds])


# --- a run through a floor -------------------------------------------------------------------------------------------

def test_a_party_fights_a_floor_of_line_monsters_and_is_paid_their_experience(content):
    content.config["dungeons"]["build_interval"] = 10 ** 6
    world = build_world(content, "lab-run")
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 20}, "pc-ren", "capital", player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 20}, "npc-sol", "capital")
    d = generate(content, "floor_f", 5.0, "lab-run", "lab-1")
    d.chests_rolled = True   # no chests on a labyrinth floor
    world.dungeons[d.id] = d
    party = expedition.form_party(world, content, [hero.id, mate.id])
    record = expedition.run(world, content, d, party, random.Random("lab-run"), 1)
    fights = [r["fight"] for r in record["rooms"] if r["fight"]]
    assert fights and all(f["winner"] == "party" for f in fights)
    assert record["outcome"] == "cleared"
    names = " ".join(f["foe"] for f in fights).lower()
    assert any(w in names for w in ("larva", "slime", "spirit"))
    owed = sum(f.xp for room in d.rooms for f in foes_of(room))
    assert record["xp"] == pytest.approx(owed, rel=1e-6)   # every foe beaten paid what its room says, shared among those standing


def test_with_the_tier_rule_on_a_line_foe_is_paid_by_its_own_stage(content):
    content.config["xp"]["tier_rule"]["enabled"] = True
    room = _room_of(content, "marrow_brood", "warrior")
    assert dungeon.stage_rating(content, room) == "D"
    assert xp_rules.foe_tier(content, dungeon.stage_rating(content, room), room.level) == xp_rules.rank_tier(content, "D")
    assert dungeon.stage_rating(content, SimpleNamespace(line="")) == ""


# --- the content checks ----------------------------------------------------------------------------------------------

def test_a_labyrinth_theme_with_a_bad_line_or_no_boss_or_rank_is_refused(content):
    assert not [e for e in validate(content) if "labyrinth" in e]
    bad = copy.deepcopy(FLOOR)
    bad["room_monsters"] = ["marrow_brood/nope"]
    content.dungeons["labyrinth_themes"]["bad"] = bad
    assert any("labyrinth theme bad" in e and "nope" in e for e in validate(content))
    del content.dungeons["labyrinth_themes"]["bad"]
    for key, why in (("rank", "needs a rank"), ("boss", "boss naming a line")):
        broken = copy.deepcopy(FLOOR)
        del broken[key]
        content.dungeons["labyrinth_themes"]["bad"] = broken
        assert any("labyrinth theme bad" in e for e in validate(content)), why
        del content.dungeons["labyrinth_themes"]["bad"]
