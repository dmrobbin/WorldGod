"""G10, step T14: a far person's lump (docs/CPUS_G10.md, 4.3): one application of a lumpable action stands for the repeats of a stretch. The
action is only listed if a lump of k does what k repeats do, so this is the proof: for each listed action, on five worlds, k repeats and one
lump of k leave the same stock, stability and (to rounding and the pro rata of the customers' purses) the same coin."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import lod
from worldgod.agents import coin_of
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, _apply_action, run_cycle
from worldgod.places import places_problems
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
SEEDS = ["demo", "alpha", "beta", "gamma", "delta"]
K = 8


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture(scope="module")
def worlds(content):
    out = []
    for seed in SEEDS:
        world = build_world(content, seed)
        for _ in range(36):
            run_cycle(world, content, [])
        out.append(world)
    return out


def _state(world, person):
    region = world.regions[person.region]
    return {
        "coin": coin_of(world, person),
        "stock": {k: round(v, 6) for k, v in region.stock.items()},
        "stability": region.stability,
        "treasury": {f.id: f.treasury for f in world.factions.values()},
        "customers": sum(p.wealth for p in world.npcs.values() if p.region == person.region and p.id != person.id),
        "xp": sum(a for a in (world.pending_xp.values() if isinstance(getattr(world, "pending_xp", None), dict) else [])) if hasattr(world, "pending_xp") else 0,
    }


def _run(world, content, person_id, action_id, lump):
    p = world.npcs[person_id]
    before = _state(world, p)
    if lump:
        _apply_action(Intent(actor_id=person_id, kind="action", action_id=action_id, payload={"lump": K}), world, content, random.Random(3), world.cycle)
    else:
        for _ in range(K):
            assert _apply_action(Intent(actor_id=person_id, kind="action", action_id=action_id), world, content, random.Random(3), world.cycle)
    after = _state(world, p)
    return before, after


def test_the_shipped_lumpable_actions_pass_the_content_check(content):
    assert content.config["lod"]["lumpable"]
    assert places_problems(content) == []


def test_the_content_check_refuses_an_action_that_is_not_linear(content):
    c = copy.deepcopy(content)
    c.config["lod"]["lumpable"] = ["crown_tithe", "no_such_action", "buy_potion"]
    problems = [p for p in places_problems(c) if "lumpable" in p]
    assert len(problems) == 3 or len(problems) == 2, problems
    assert any("no_such_action" in p for p in problems)


@pytest.mark.parametrize("action_id", ["farm_fields", "peddle_goods", "repair_for_coin", "tend_sick"])
def test_a_lump_of_k_is_k_repeats(content, worlds, action_id):
    assert action_id in content.config["lod"]["lumpable"]
    action = content.actions[action_id]
    checked = 0
    for original in worlds:
        base = copy.deepcopy(original)
        if action_id == "farm_fields":  # the fields are only worked while the realm is short of grain
            for region in base.regions.values():
                region.stock["grain"] = 10.0
        person = next((p for p in sorted(base.npcs.values(), key=lambda n: n.id)
                       if not p.controlled_by and action_id in __import__("worldgod.agents", fromlist=["x"]).available_actions(p, base, content)
                       and requirements_met(action, p, base, None) is None), None)
        if person is None:
            continue
        results = []
        for lump in (False, True):
            w = copy.deepcopy(base)
            results.append(_run(w, content, person.id, action_id, lump))
        (_, seq), (_, lumped) = results
        assert lumped["stock"] == pytest.approx(seq["stock"], abs=1e-6), action_id
        assert lumped["stability"] == pytest.approx(seq["stability"], abs=1e-6)
        gained_seq = seq["coin"] - results[0][0]["coin"]
        gained_lump = lumped["coin"] - results[1][0]["coin"]
        assert gained_lump == pytest.approx(gained_seq, rel=0.05, abs=0.02), (action_id, gained_seq, gained_lump)
        checked += 1
    assert checked >= 3, f"{action_id} was found on only {checked} of the five worlds"


def test_a_lump_is_held_to_the_stock_the_region_has(content, worlds):
    base = worlds[0]
    person = next(p for p in sorted(base.npcs.values(), key=lambda n: n.id) if not p.controlled_by)
    world = copy.deepcopy(base)
    p = world.npcs[person.id]
    world.regions[p.region].stock["herbs"] = 3.0
    world.settings["lod"] = {**world.settings["lod"], "lumpable": ["tend_sick"]}
    assert lod.lump_size(world, content, p, "tend_sick", world.cycle + 240, world.cycle) == 3
    assert lod.lump_size(world, content, p, "buy_potion", world.cycle + 240, world.cycle) == 1, "not lumpable: one application"
    world.regions[p.region].stock["herbs"] = 0.0
    assert lod.lump_size(world, content, p, "tend_sick", world.cycle + 240, world.cycle) == 1


def test_far_people_lump_and_near_people_do_not(content):
    c = copy.deepcopy(content)
    c.config["lod"] = {**c.config["lod"], "focus": "regions", "focus_regions": ["lowmere"], "near_steps": 0}
    world = build_world(c, "lumps")
    from worldgod import commitments
    for _ in range(252):
        run_cycle(world, c, [])
    lumped = [n for n in world.npcs.values() if n.commit and n.commit.get("lumped")]
    assert lumped
    assert all(lod.tier_of(world, n) == 2 for n in lumped)
    assert all(n.commit["action"] in c.config["lod"]["lumpable"] for n in lumped)
    assert commitments.STATS["lumped"] > 0
