"""Monster rebirth: a top-stage monster returns to its line's first stage, keeps its stats, loses its mutations, and grows
faster after each rebirth."""
import random
from pathlib import Path

import pytest

from worldgod.brood import new_hatchling
from worldgod.content import build_world, load_content
from worldgod.monsters import (can_rebirth, evolve, line_of, next_stage, rebirth, rebirth_label, rebirth_multiplier,
                               refresh_name)

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")
REBIRTH_LINES = ["marrow_brood", "ant_worker", "serpent_line", "cat_line", "elemental_line"]


def top_monster(line_id="marrow_brood", seed="rebirth"):
    world = build_world(CONTENT, seed)
    creature = new_hatchling(world, CONTENT.config["factions"]["roles"]["monsters"], "marrow", CONTENT)
    line = CONTENT.monsters[line_id]
    creature.monster_line = line_id
    creature.stage = line["stages"][-1]["id"]
    creature.stats = {s: 20.0 for s in ("STR", "DEX", "CON", "INT", "WIS", "CHA")}
    creature.mutations = {"head": "test_part"}
    creature.mutation_order = ["test_part"]
    return world, creature


def test_the_five_lines_that_end_in_a_top_stage_are_flagged():
    flagged = sorted(k for k, v in CONTENT.monsters.items() if v.get("rebirth"))
    assert flagged == sorted(REBIRTH_LINES)


def test_a_top_stage_monster_on_a_flagged_line_can_be_reborn():
    world, creature = top_monster()
    assert can_rebirth(CONTENT, creature)


def test_a_monster_below_the_top_stage_cannot_be_reborn():
    world, creature = top_monster()
    creature.stage = CONTENT.monsters["marrow_brood"]["stages"][0]["id"]
    assert not can_rebirth(CONTENT, creature)


def test_a_rebirth_returns_to_the_first_stage_keeps_stats_and_clears_mutations():
    world, creature = top_monster()
    stats = dict(creature.stats)
    rebirth(CONTENT, creature, cycle=5)
    assert creature.stage == CONTENT.monsters["marrow_brood"]["stages"][0]["id"]
    assert creature.stats == stats
    assert creature.mutations == {} and creature.mutation_order == []
    assert creature.rebirths == 1
    assert creature.stage_cycle == 5


def test_the_first_rebirth_doubles_growth_and_the_second_triples_it():
    assert rebirth_multiplier(CONTENT, type("P", (), {"rebirths": 0})()) == 1.0
    assert rebirth_multiplier(CONTENT, type("P", (), {"rebirths": 1})()) == 2.0
    assert rebirth_multiplier(CONTENT, type("P", (), {"rebirths": 2})()) == 3.0
    assert rebirth_multiplier(CONTENT, type("P", (), {"rebirths": 3})()) == 4.0


def test_growth_after_a_rebirth_is_multiplied():
    world, creature = top_monster()
    line = line_of(CONTENT, creature)
    creature.stage = line["stages"][0]["id"]
    stage = next_stage(CONTENT, creature)
    stage = dict(stage, growth={"STR": 1.0})
    before = creature.stats["STR"]
    evolve(CONTENT, creature, stage, cycle=1)
    assert creature.stats["STR"] - before == pytest.approx(1.0)  # no rebirth yet
    creature.rebirths = 1
    before = creature.stats["STR"]
    evolve(CONTENT, creature, stage, cycle=2)
    assert creature.stats["STR"] - before == pytest.approx(2.0)  # the first rebirth doubles it


def test_names_follow_the_config_then_rebirth_n():
    assert rebirth_label(CONTENT, 1) == "elite"
    assert rebirth_label(CONTENT, 2) == "scion"
    assert rebirth_label(CONTENT, 3) == "paragon"
    assert rebirth_label(CONTENT, 4) == "rebirth 4"


def test_the_name_carries_the_rebirth():
    world, creature = top_monster()
    rebirth(CONTENT, creature, cycle=1)
    refresh_name(CONTENT, creature)
    assert creature.name.startswith("Elite ")
