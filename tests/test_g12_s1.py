"""S1 (docs/MONSTERS_G12.md section 19): the Adder is easier to reach. A stage may ask a level below its rating's rung (never above it), and a line's first stage may carry
`start_stats`: stats a creature is born with, once, on top of its level's. The serpent's Hatchling has them (it has no E stage to grow in) and the Adder asks level 9."""
import copy
from pathlib import Path

import pytest

from worldgod import monster_player as mp, monsters, wild
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.model import NPC

ROOT = Path(__file__).resolve().parents[1]
START = {"DEX": 2, "CON": 2, "STR": 1}


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


def _adder(c):
    return next(s for s in c.monsters["serpent_line"]["stages"] if s["id"] == "adder")


def _born(content, line="serpent_line", seed="s1"):
    world = build_world(content, seed)
    person = NPC(id="born", name="Born", faction=None, region=sorted(world.regions)[0], archetype="brood_spawn", protected=False, cls="brood_spawn", order_affinity=5.0)
    world.npcs[person.id] = person
    initialise(person, monsters.growth_class(content, content.classes["brood_spawn"], line, content.monsters[line]["stages"][0]["id"]), world, content, 1)
    plain = dict(person.stats)
    monsters.start_line(content, person, line, 0)
    return person, plain


# --- the level ------------------------------------------------------------------------------------------------------------------------

def test_the_adder_asks_level_9_and_a_player_monster_is_asked_the_same(base):
    adder = _adder(base)
    assert adder["rating"] == "D" and adder["requires"]["level"] == 9 and base.config["monsters"]["ladder"]["D"] == 12
    assert mp.level_floor(base, adder) == 9
    # a stage that states no level still has its rating's rung, and one that states its rung keeps it
    assert mp.level_floor(base, base.monsters["serpent_line"]["stages"][2]) == 35
    assert mp.level_floor(base, {"rating": "E"}) == 5 and mp.level_floor(base, {"rating": "D", "requires": {"level": 12}}) == 12


def test_a_player_monster_at_level_9_may_evolve_into_the_adder_and_one_at_8_may_not(base):
    adder = _adder(base)
    person, _ = _born(base)
    person.biomass = 8.0
    person.stage_cycle = -100
    person.level = 8
    assert any("level 9" in m for m in mp.missing(base, person, adder, 0))
    person.level = 9
    assert mp.missing(base, person, adder, 0) == []


def test_a_cpu_serpent_evolves_at_9_too(base):
    person, _ = _born(base)
    person.biomass = 8.0
    person.stage_cycle = -100
    person.level = 8
    assert "level 9" in monsters.unmet(base, person, _adder(base), 0)
    person.level = 9
    assert monsters.unmet(base, person, _adder(base), 0) == []


# --- the rule -------------------------------------------------------------------------------------------------------------------------

def test_a_level_above_the_rung_or_not_above_the_rung_below_is_a_problem(content):
    assert monsters.problems(content.monsters, content) == []
    adder = _adder(content)
    for level in (12, 9, 6):
        adder["requires"]["level"] = level
        assert monsters.problems(content.monsters, content) == [], level
    adder["requires"]["level"] = 13
    assert any("level 13 is not on the ladder" in p for p in monsters.problems(content.monsters, content))
    for level in (5, 1, 0):
        adder["requires"]["level"] = level
        assert any("not on the ladder" in p for p in monsters.problems(content.monsters, content)), level


def test_a_mythic_level_is_still_allowed_on_an_a_stage_and_nowhere_else(content):
    wyrm = next(s for s in content.monsters["serpent_line"]["stages"] if s["id"] == "wyrm")
    wyrm["requires"]["level"] = 80
    assert monsters.problems(content.monsters, content) == []
    adder = _adder(content)
    adder["requires"]["level"] = 80
    assert any("not on the ladder" in p for p in monsters.problems(content.monsters, content))


# --- start_stats ----------------------------------------------------------------------------------------------------------------------

def test_the_hatchling_carries_start_stats(base):
    assert base.monsters["serpent_line"]["stages"][0]["start_stats"] == START
    others = [(lid, st["id"]) for lid, line in base.monsters.items() for i, st in enumerate(line["stages"]) if "start_stats" in st and (lid, i) != ("serpent_line", 0)]
    assert others == [], "only the Hatchling has them for now"


def test_start_stats_are_added_once_when_a_creature_is_put_on_the_line(base):
    person, plain = _born(base)
    for stat, amount in START.items():
        assert person.stats[stat] == pytest.approx(plain[stat] + amount), stat
    for stat in set(plain) - set(START):
        assert person.stats[stat] == pytest.approx(plain[stat]), stat


def test_a_line_without_start_stats_is_not_touched(base):
    person, plain = _born(base, "cat_line")
    assert person.stats == plain


def test_rebirth_does_not_give_start_stats_again(base):
    person, _ = _born(base)
    before = dict(person.stats)
    monsters.rebirth(base, person, 5)
    assert person.stats == before and person.rebirths == 1


def test_growth_is_not_start_stats(base):
    """The branch-entry stages' `growth` still applies only on evolving: the Adder's CON +1 is given once, on the evolve."""
    person, _ = _born(base)
    before = dict(person.stats)
    person.biomass = 8.0
    monsters.evolve(base, person, _adder(base), 0)
    assert person.stats["CON"] == pytest.approx(before["CON"] + 1) and person.stats["DEX"] == pytest.approx(before["DEX"])


def test_a_wild_hatchling_and_a_player_hatchling_are_born_with_them(base):
    from worldgod import creation
    world = build_world(base, "s1-player")
    person, report = mp.make_monster(world, base, {"line": "serpent_line"}, "p1-character-1", "capital", "p1")
    bare = copy.deepcopy(base)
    del bare.monsters["serpent_line"]["stages"][0]["start_stats"]
    world2 = build_world(bare, "s1-player")
    plain, _ = mp.make_monster(world2, bare, {"line": "serpent_line"}, "p1-character-1", "capital", "p1")
    for stat, amount in START.items():
        assert person.stats[stat] == pytest.approx(plain.stats[stat] + amount), stat
    mine, theirs = wild._template(base, "serpent_line", 0, 1), wild._template(bare, "serpent_line", 0, 1)
    assert mine.max_hp > theirs.max_hp and mine.attack > theirs.attack, "a wild hatchling is built with them"


# --- start_stats is validated ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [{"LUCK": 1}, {"DEX": 0}, {"DEX": -1}, {"DEX": "two"}, {"DEX": True}, ["DEX"], 3])
def test_a_bad_start_stats_is_a_problem(content, bad):
    content.monsters["serpent_line"]["stages"][0]["start_stats"] = bad
    assert any("start_stats" in p for p in monsters.problems(content.monsters, content))
