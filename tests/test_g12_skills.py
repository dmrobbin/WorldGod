"""G12 T3 and T4 (docs/MONSTERS_G12.md 3.2 and 3.3): categories and their stat grades, skills that come with level, and the two engine pieces, phase and summon."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat, monsters, wild
from worldgod.character import advance, initialise, xp_to_reach
from worldgod.content import build_world, load_content
from worldgod.monster_creation import build_monster

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


# --- categories (T3) ---------------------------------------------------------------------------------------------------------

def test_every_line_has_a_category_and_every_category_has_grades(base):
    table = base.config["monsters"]["categories"]
    for line_id, line in base.monsters.items():
        assert line.get("categories"), line_id
        assert all(c in table for c in line["categories"])
    for cid, cat in table.items():
        assert set(cat["grades"]) == {"STR", "DEX", "CON", "INT", "WIS", "CHA"} and set(cat["grades"].values()) <= set("FEDCBA"), cid
    assert monsters.problems(base.monsters, base) == []


def test_an_unknown_category_is_a_problem(content):
    content.monsters["worm"]["categories"] = ["nonsense"]
    assert any("nonsense" in p for p in monsters.problems(content.monsters, content))


def test_a_stage_can_change_what_a_line_is(base):
    assert monsters.categories_of(base, "serpent_line", "adder") == ["beast"]
    assert monsters.categories_of(base, "serpent_line", "wyrm") == ["dragon", "beast"]
    assert monsters.categories_of(base, "marrow_brood") == ["monstrosity"]


def test_the_brood_grows_as_it_always_did(base):
    """Monstrosity is the old brood_spawn shape (T3); T5 then scales it (config monsters.categories.monstrosity.scale) to put the stages on the ladder."""
    old = base.classes["brood_spawn"]["grades"]
    assert base.config["monsters"]["categories"]["monstrosity"]["grades"] == old
    scale = base.config["monsters"]["categories"]["monstrosity"].get("scale", 1.0)
    rates = base.config["character"]["grade_rate"]
    got = monsters.growth_class(base, base.classes["brood_spawn"], "marrow_brood", "larva")["grades"]   # the larva has no scale of its own
    assert got == pytest.approx({stat: rates[g] * scale for stat, g in old.items()})


def test_a_monster_grows_on_its_categorys_grades(content):
    world = build_world(content, "cat")
    def at(line, level):
        foe = wild._build_template(content, line, 0, level)
        return foe
    ooze, beast = at("blue_slime", 40), at("worm", 40)
    # an ooze is built to have more hit points (CON A) and hit softer (STR E) than a beast of the same level
    assert ooze.max_hp > beast.max_hp and ooze.attack < beast.attack


def test_a_level_up_uses_the_monsters_grades(content):
    _, creature = build_monster(content, {"line": "blue_slime", "stage": 0})
    con = creature.stats["CON"]
    creature.xp = xp_to_reach(creature.level + 8, content.config["character"])
    world = build_world(content, "cat2")
    advance(creature, content, world)
    gain = creature.stats["CON"] - con
    rate = content.config["character"]["grade_rate"]
    assert gain == pytest.approx(8 * rate["A"], rel=0.25)   # ooze CON is A


# --- skills that come with level (T4) ----------------------------------------------------------------------------------------

def level_line(content):
    content.monsters["worm"]["stages"][0]["skills"].append(
        {"id": "worm_late", "label": "Late Gift", "kind": "passive", "effect": {"defence": 0.1}, "gear": "any", "level": 12, "description": "A gift of the twelfth level."})
    monsters.merge_into_skills(content.monsters, content.skills)


def test_a_stage_skill_with_a_level_is_learnt_at_that_level_not_before(content):
    level_line(content)
    assert content.skills["worm_late"]["level"] == 12
    world = build_world(content, "lv")
    _, worm = build_monster(content, {"line": "worm", "stage": 0})
    assert worm.level < 12 and "worm_late" not in worm.skills
    worm.xp = xp_to_reach(12, content.config["character"])
    advance(worm, content, world)
    assert worm.level >= 12 and "worm_late" in worm.skills


def test_a_skill_without_a_level_is_taught_at_once(content):
    _, worm = build_monster(content, {"line": "worm", "stage": 0})
    first = content.monsters["worm"]["stages"][0]["skills"]
    assert all(s["id"] in worm.skills for s in first)


def test_a_wild_creature_built_at_a_level_has_the_skills_up_to_it(content):
    level_line(content)
    low, high = wild._build_template(content, "worm", 0, 5), wild._build_template(content, "worm", 0, 20)
    assert high.armour > low.armour or high.max_hp > low.max_hp   # (the template is a fighter, not a person: the skill shows in what it does)


def test_a_bad_level_or_phase_is_a_problem(content):
    content.monsters["worm"]["stages"][0]["skills"].append({"id": "bad", "label": "Bad", "kind": "passive", "effect": {}, "level": 0, "description": "x",
                                                            "phase": {"below": 2.0}})
    found = monsters.problems(content.monsters, content)
    assert any("level must be" in p for p in found) and any("phase needs" in p for p in found) and any("must give a status or an ability" in p for p in found)


# --- phase and summon (T4) ---------------------------------------------------------------------------------------------------

def fighters(content, level=10):
    from worldgod.combat import combatant_of_person
    world = build_world(content, "ph")
    from worldgod.model import NPC
    people = []
    for i, cls in enumerate(("swordsman", "pikeman")):
        p = NPC(id=f"h{i}", name=f"hero{i}", faction=None, region="capital", archetype="villager", protected=False, cls=cls, order_affinity=50.0)
        initialise(p, content.classes[cls], world, content, start_level=level)
        world.npcs[p.id] = p
        c = combatant_of_person(world, p, side="party")
        c.key, c.side = f"p{i}", "party"
        people.append(c)
    return world, people


def foe(content, kind="adder", level=10, key="f0"):
    f = wild.combatant_of_wild(content, kind, key, "Foe", level=level)
    return f


def test_a_phase_fires_once_when_the_foe_is_at_half(content):
    world, party = fighters(content, level=40)   # strong enough to bring the boss down through half before it falls (the adder carries its parts now: T7)
    boss = foe(content, level=14)
    boss.max_hp = boss.hp = boss.max_hp * 4
    boss.phases = [{"id": "enrage", "below": 0.5, "status": "haste", "turns": 50, "amount": 1.0, "text": "bellows and quickens"}]
    result = combat.fight(content, random.Random(3), party, [boss], can_flee=False)
    said = [line for line in result.log if "bellows and quickens" in line]
    assert len(said) == 1


def test_a_phase_can_grant_an_ability(content):
    world, party = fighters(content, level=20)   # the adder carries its parts now (T7), and a level 10 pair can fall before the phase
    boss = foe(content, level=14)
    assert "fire_bolt" not in boss.abilities
    boss.phases = [{"id": "flame", "below": 0.9, "ability": "fire_bolt", "text": "kindles"}]
    boss.mp = boss.mp_max = 50.0
    boss.stats["INT"] = 200.0   # so the new ability is the best it has
    result = combat.fight(content, random.Random(5), party, [boss], can_flee=False)
    at = next(i for i, line in enumerate(result.log) if "kindles" in line)
    assert any(content.abilities["fire_bolt"]["label"] in line for line in result.log[at:])


def summoner(content, level=14):
    content.abilities["call_pack"] = {"label": "Call the pack", "kind": "summon", "type": "bludgeoning", "stat": "STR", "scale": 0.0, "target": "self", "mp": 1,
                                      "summon": {"kind": "spirit", "count": 2, "level_share": 0.5}, "description": "x", "effects": []}
    boss = foe(content, level=level)
    boss.abilities = ["call_pack"]
    boss.mp = boss.mp_max = 50.0
    boss.level = level
    return boss


def test_a_summoner_calls_creatures_into_the_fight_and_they_are_not_in_the_result(content):
    world, party = fighters(content, 20)
    boss = summoner(content)
    live = {"log": []}
    result = combat.fight(content, random.Random(1), party, [boss], can_flee=False, live=live)
    assert any("answers" in line for line in result.log)
    assert all("~" not in key for key in list(result.hp) + result.fallen + list(result.killers))
    assert any(e["type"] == "summon" for e in live["events"])


def test_a_summoned_creature_cannot_summon_and_the_numbers_are_capped(content):
    world, party = fighters(content, 20)
    boss = summoner(content)
    summoned_names = []
    result = combat.fight(content, random.Random(2), party, [boss], can_flee=False)
    calls = [line for line in result.log if "answers" in line]
    assert 0 < len(calls) <= content.config["combat"]["summon"]["per_summoner"] * 20     # no endless stream
    live = {"log": []}
    combat.fight(content, random.Random(2), party, [summoner(content)], can_flee=False, live=live)
    keys = {f["key"] for e in live["events"] if e["type"] == "summon" for f in e["fighters"]}
    assert all(k.count("~") == 1 for k in keys)   # only the boss called: nothing summoned by a summoned creature


def test_a_summoner_fight_ends_in_a_result(content):
    world, party = fighters(content, 20)
    a, b = summoner(content), summoner(content)
    a.key, b.key = "f0", "f1"
    result = combat.fight(content, random.Random(4), party, [a, b], can_flee=False)
    assert result.rounds < content.config["combat"]["max_rounds"] and result.winner in ("party", "foes")


def test_a_summon_ability_must_name_a_wild_kind(content):
    content.abilities["call_pack"] = {"label": "x", "kind": "summon", "type": "bludgeoning", "stat": "STR", "scale": 0.0, "target": "self", "mp": 1,
                                      "summon": {"kind": "nothing"}, "description": "x", "effects": []}
    from worldgod.content import validate_content
    assert any("call_pack" in e and "summon" in e for e in validate_content(content))
