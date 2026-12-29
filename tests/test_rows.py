"""Soft rows (docs/EQUIPMENT_G11.md, D3 and 3.1): a back-row fighter is harder to hit in melee while the front row stands, and easier once it has fallen."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, combatant_of_person, fight, row_mod, strike_estimate
from worldgod.content import build_world, load_content
from worldgod.model import NPC, Room
from worldgod.character import initialise
from worldgod import gear

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def cfg_on(content, **change):
    cfg = copy.deepcopy(content.config["combat"])
    cfg["rows"] = {**cfg["rows"], "enabled": True, **change}
    return cfg


def f(key, side, row="front", hp=30.0, **extra):
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=30.0, attack=5.0, armour=0.0, speed=5.0, row=row, **extra)


def test_rows_are_on_in_the_content_and_switching_them_off_changes_nothing(content):
    assert content.config["combat"]["rows"]["enabled"] is True   # on since G11 T15
    cfg = cfg_on(content, enabled=False)
    front, back, foe = f("a", "party"), f("b", "party", "back"), f("x", "foes")
    assert row_mod(cfg, foe, back, [front, back, foe], "melee") == 0.0


def test_melee_at_a_back_row_loses_hit_chance_while_the_front_stands(content):
    cfg = cfg_on(content)
    front, back, foe = f("a", "party"), f("b", "party", "back"), f("x", "foes")
    pool = [front, back, foe]
    assert row_mod(cfg, foe, back, pool, "melee") == pytest.approx(-0.15)
    assert row_mod(cfg, foe, front, pool, "melee") == 0.0                 # the front row is hit as ever
    plain = strike_estimate(cfg, foe, back, 10, "bludgeoning")["hit"]
    behind = strike_estimate(cfg, foe, back, 10, "bludgeoning", mod=row_mod(cfg, foe, back, pool, "melee"))["hit"]
    assert plain - behind == 15


def test_a_fallen_front_row_leaves_the_back_row_easier_to_hit(content):
    cfg = cfg_on(content)
    front, back, foe = f("a", "party", hp=0.0), f("b", "party", "back"), f("x", "foes")
    assert row_mod(cfg, foe, back, [front, back, foe], "melee") == pytest.approx(0.15)


def test_ranged_blows_spells_and_reach_ignore_the_rows(content):
    cfg = cfg_on(content)
    front, back, foe = f("a", "party"), f("b", "party", "back"), f("x", "foes")
    pool = [front, back, foe]
    assert row_mod(cfg, foe, back, pool, "ranged") == 0.0
    assert row_mod(cfg, foe, back, pool, "melee", reach=True) == 0.0


def test_a_back_row_attacker_pays_nothing(content):
    cfg = cfg_on(content)
    back, foe = f("b", "party", "back"), f("x", "foes")
    assert row_mod(cfg, back, foe, [back, foe], "melee") == 0.0


def test_the_size_of_the_penalty_is_the_configs(content):
    cfg = cfg_on(content, back_penalty=0.3)
    front, back, foe = f("a", "party"), f("b", "party", "back"), f("x", "foes")
    assert row_mod(cfg, foe, back, [front, back, foe], "melee") == pytest.approx(-0.3)


def test_a_fight_with_rows_off_is_the_same_fight_whatever_the_rows(content):
    """The content has rows on (see the first test), so this switches them off on a copy, as its name says. (It used to run on the content as it is: with rows on a back-row fighter
    is harder to hit, and the two fights happened to come out alike on its one seed at combat.hit_base 0.75, and differ at 0.85. Nothing leaks: the only thing a row changes in a
    fight is `row_mod`, which is zero with rows off, and many seeds are checked.)"""
    off = copy.deepcopy(content)
    off.config["combat"]["rows"]["enabled"] = False

    def run(row, seed):
        party = [f("a", "party"), f("b", "party", row)]
        foes = [f("x", "foes"), f("y", "foes")]
        return fight(off, random.Random(seed), party, foes)
    for seed in range(25):
        assert run("front", seed) == run("back", seed), seed
    on = copy.deepcopy(content)   # and the control: with rows on, the back row does change fights
    assert any(fight(on, random.Random(s), [f("a", "party"), f("b", "party", "back")], [f("x", "foes"), f("y", "foes")]) != fight(on, random.Random(s), [f("a", "party"), f("b", "party")], [f("x", "foes"), f("y", "foes")]) for s in range(25))


def test_a_fight_with_rows_on_hits_the_back_row_less(content):
    on = copy.deepcopy(content)
    on.config["combat"]["rows"]["enabled"] = True
    off = copy.deepcopy(content)
    off.config["combat"]["rows"]["enabled"] = False

    def hits(c):
        n = 0
        for seed in range(60):
            party = [f("a", "party", hp=1000.0), f("b", "party", "back", hp=1000.0)]
            foes = [f("x", "foes")]
            res = fight(c, random.Random(seed), party, foes, can_flee=False)
            n += sum(1 for line in res.log if line.endswith("misses b."))
        return n
    assert hits(on) > hits(off)


def test_the_row_comes_from_the_weapon_in_hand(content):
    world = build_world(content, "rows")
    person = NPC(id="r", name="r", faction=None, region="capital", archetype="villager", protected=False, cls="arcanist", order_affinity=50.0)
    initialise(person, content.classes["arcanist"], world, content, start_level=5)
    world.npcs["r"] = person
    assert combat.row_of(world, person) == "front"                      # empty hands
    gear.make_item(world, "capital", "staff", "gems", "E", owner="r")
    assert combat.row_of(world, person) == "back" and combatant_of_person(world, person).row == "back"
    fighter = NPC(id="s", name="s", faction=None, region="capital", archetype="villager", protected=False, cls="fighter", order_affinity=50.0)
    initialise(fighter, content.classes["fighter"], world, content, start_level=5)
    world.npcs["s"] = fighter
    gear.make_item(world, "capital", "martial_weapon", "iron", "E", owner="s")
    assert combat.row_of(world, fighter) == "front"


def test_a_monster_room_may_stand_back_and_a_save_without_the_field_reads_front():
    room = Room(kind="encounter", hp=10, attack=2, armour=0, speed=3)
    assert combat.combatant_of_monster(room, "m", "m").row == "front"
    room.row = "back"
    assert combat.combatant_of_monster(room, "m", "m").row == "back"
    del room.__dict__["row"]            # a room from a save made before the field
    assert combat.combatant_of_monster(room, "m", "m").row == "front"
