from pathlib import Path
import random

import pytest

from worldgod.battle import strength
from worldgod.charisma import diplomacy_relief, persuade_chance, rally, recruit_chance, trade_factor
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="charisma-test"):
    return build_world(content, seed)


def set_cha(person, value):
    person.stats["CHA"] = value


def test_a_charismatic_recruiter_is_more_likely_to_succeed(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    set_cha(edda, 10)
    average = recruit_chance(world, edda)
    set_cha(edda, 40)
    assert recruit_chance(world, edda) > average


def test_a_refused_recruit_stays_a_commoner(content):
    content.config["charisma"]["recruit_chance"] = 0.0
    world = fresh(content)
    commoner = next(n for n in world.npcs.values() if n.region == "capital" and n.faction is None)
    result = apply_effects(content.actions["recruit_commoner"], world.npcs["edda"], commoner.id, world,
                           random.Random(0))
    assert commoner.faction is None and result["refused"] == commoner.name


def test_trade_pays_more_for_the_charismatic_and_costs_less(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    set_cha(edda, 10)
    assert trade_factor(world, edda, 4.0) == pytest.approx(1.0)
    set_cha(edda, 30)
    assert trade_factor(world, edda, 4.0) > 1.0
    assert trade_factor(world, edda, -2.0) < 1.0


def test_a_cost_never_falls_below_half(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    set_cha(edda, 500)
    assert trade_factor(world, edda, -2.0) == pytest.approx(0.5)


def test_persuasion_rises_with_charisma(content):
    from standins import stand_in
    world = fresh(content)
    vampire = stand_in(world, content, "envoy", "herald", "crown", "capital", level=20)
    set_cha(vampire, 10)
    low = persuade_chance(world, vampire, 0.5)
    set_cha(vampire, 30)
    assert persuade_chance(world, vampire, 0.5) > low


def test_only_a_leader_rallies_their_side(content):
    world = fresh(content)
    aldren = world.npcs["aldren"]  # the king, a leader
    edda = world.npcs["edda"]      # a guard, not a leader
    set_cha(aldren, 40)
    assert rally(world, aldren) > 0
    assert rally(world, edda) == 0


def test_a_rallying_leader_strengthens_everyone_on_their_side(content):
    world = fresh(content)
    aldren, edda = world.npcs["aldren"], world.npcs["edda"]
    set_cha(aldren, 40)
    alone = strength(world, edda, "defence", [edda])
    side = [aldren, edda]
    together = strength(world, edda, "defence", side)
    assert together > alone


def test_diplomacy_is_easier_with_a_charismatic_leader(content):
    from standins import stand_in
    world = fresh(content)
    leader = stand_in(world, content, "envoy-lead", "sentinel", "crown", "capital", level=20)
    leader.role = "leader"
    set_cha(leader, 10)
    assert diplomacy_relief(world, leader) == pytest.approx(0.0)
    set_cha(leader, 30)
    assert diplomacy_relief(world, leader) > 0


def test_the_bard_can_use_a_chord_and_it_costs_its_mana(content):
    from worldgod.skills import skill_actions
    world = fresh(content)
    lyra = world.npcs["lyra"]
    chord = next(s for s, v in content.skills.items() if v.get("class") == "bard" and v["kind"] == "active")
    lyra.skills = [chord]
    action = content.skills[chord]["action"]
    assert action in skill_actions(lyra, content)
    assert content.actions[action]["effects"]["spend_mp"] == content.skills[chord]["mp"]


def test_a_full_age_with_charisma_stays_consistent(content):
    world = build_world(content, "charisma-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
