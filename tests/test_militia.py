"""The Crown drafts by need: officers only, where the garrison is under its target, which threat raises (src/worldgod/militia.py, docs/MONSTERS_G12.md section 11)."""
import random
from pathlib import Path

import pytest

from worldgod import agents, militia
from worldgod.content import build_world, load_content
from worldgod.model import NPC
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}
    return c


@pytest.fixture
def world(content):
    w = build_world(content, "militia-test")
    w.factions["crown"].treasury = 1e6  # the payroll cover (ten cycles of wages) is not what these tests are about
    return w


def officer_in(world, region="ashford", cls="steward"):
    return next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.region == region and n.faction == "crown" and n.cls == cls)


def soldier_in(world, region="ashford"):
    return next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.region == region and n.faction == "crown" and n.cls == "pikeman")


def set_target(world, region, share):
    world.settings["militia"]["base_share"] = share
    world.settings["militia"]["max_share"] = max(share, world.settings["militia"]["max_share"])


def test_the_start_garrisons_hold_at_the_base_share_and_nothing_drafts_when_nothing_threatens(world, content):
    base = content.config["militia"]["base_share"]
    for region in ("capital", "ashford", "thornpass", "lowmere"):
        assert militia.garrison_share(world, region) >= base - 0.02, region  # the starting garrison roughly holds
    for n in list(world.npcs.values()):  # no brood anywhere, no wild, no dungeon, no death
        if n.faction == "brood" or "wild" in n.tags:
            del world.npcs[n.id]
    world.dungeons.clear()
    world.settings["militia"]["base_share"] = 0.20
    assert militia.threat(world, "ashford") == 0.0
    assert not militia.draft_open(world, officer_in(world))  # at or over target: no draft


def test_only_an_officer_drafts(world, content):
    set_target(world, "ashford", 0.9)
    assert militia.draft_open(world, officer_in(world))
    assert militia.is_officer(world, officer_in(world, "capital", "king"))
    assert not militia.draft_open(world, soldier_in(world))  # a pikeman never drafts
    sentinel = next(n for n in world.npcs.values() if n.faction == "crown" and n.cls == "sentinel")
    assert not militia.is_officer(world, sentinel)
    courtier = next(n for n in world.npcs.values() if n.faction == "crown" and n.cls == "courtier")
    assert not militia.is_officer(world, courtier)  # nobles who are not officers do not draft either
    for n in world.npcs.values():
        if n.role == "leader" and n.faction == "crown":
            assert militia.is_officer(world, n)


def test_the_candidates_and_the_requirement_follow_the_gate(world, content):
    action = content.actions["recruit_commoner"]
    officer, soldier = officer_in(world), soldier_in(world)
    set_target(world, "ashford", 0.9)
    assert agents._candidate_targets(action, officer, world)  # commoners to draft
    assert agents._candidate_targets(action, soldier, world) == []
    commoner = agents._candidate_targets(action, officer, world)[0]
    assert requirements_met(action, officer, world, commoner) is None
    assert requirements_met(action, soldier, world, commoner) is not None
    set_target(world, "ashford", 0.0)
    world.settings["militia"]["max_share"] = 0.0
    assert agents._candidate_targets(action, officer, world) == []  # garrison over target
    assert requirements_met(action, officer, world, commoner) is not None


def test_threat_raises_the_target_and_each_weight_is_config(world, content):
    cfg = world.settings["militia"]
    rid = "ashford"  # beside marrow, the brood's land
    quiet = militia.target_share(world, rid)
    marrow_brood = [n for n in world.npcs.values() if n.faction == "brood" and n.region == "marrow"]
    assert marrow_brood
    beside = cfg["threat"]["brood_next"] * len(marrow_brood)
    assert militia.threat(world, rid) == pytest.approx(beside)
    for _ in range(50):  # a surge: fifty more brood creatures where the brood is
        clone = NPC.__new__(NPC)
        clone.__dict__.update(marrow_brood[0].__dict__)
        clone.id = f"surge-{_}"
        world.npcs[clone.id] = clone
    assert militia.threat(world, rid) == pytest.approx(beside + 50 * cfg["threat"]["brood_next"])
    assert militia.target_share(world, rid) > quiet
    cfg["threat"]["brood_next"] = 0.0
    assert militia.threat(world, rid) == 0.0  # no weight, no effect


def test_wild_dungeon_and_violent_death_each_add_their_weight(world, content):
    cfg = world.settings["militia"]["threat"]
    for n in list(world.npcs.values()):
        if n.faction == "brood":
            del world.npcs[n.id]
    base = militia.threat(world, "lowmere")
    assert base == 0.0 or base == pytest.approx(cfg["dungeon"] * 0)  # nothing there at the start
    person = next(n for n in world.npcs.values() if n.region == "lowmere" and n.faction == "crown")
    del world.npcs[person.id]
    person.cause_of_harm = "struck down by a thing in combat"
    world.dead[person.id] = person
    world.death_cycle[person.id] = world.cycle
    assert militia.threat(world, "lowmere") == pytest.approx(base + cfg["violent_death"])
    world.cycle += (cfg["death_days"] + 1) * 240  # an old death no longer counts
    assert militia.threat(world, "lowmere") == pytest.approx(base)
    person.cause_of_harm = "starved in the famine"
    world.death_cycle[person.id] = world.cycle
    assert militia.threat(world, "lowmere") == pytest.approx(base)  # famine is not violence


def test_the_target_is_capped(world, content):
    cfg = world.settings["militia"]
    cfg["threat"]["brood_next"] = 5.0
    assert militia.target_share(world, "ashford") == cfg["max_share"]


def test_appeal_follows_the_gap(world, content):
    cfg = world.settings["militia"]
    officer = officer_in(world)
    share = militia.garrison_share(world, "ashford")
    world.settings["militia"]["threat"]["brood_next"] = 0.0
    cfg["base_share"], cfg["max_share"] = share, 1.0
    assert militia.appeal(world, officer) == 0.0  # at target: none
    cfg["base_share"] = share + cfg["full_gap"] / 2
    assert militia.appeal(world, officer) == pytest.approx(0.5)
    cfg["base_share"] = share + cfg["full_gap"] * 3
    assert militia.appeal(world, officer) == 1.0  # far under: full


def test_a_scored_draft_is_weaker_the_smaller_the_gap(world, content):
    cfg = world.settings["militia"]
    officer = officer_in(world)
    cfg["threat"]["brood_next"] = 0.0
    scores = {}
    share = militia.garrison_share(world, "ashford")
    for label, gap in (("small", 0.02), ("large", 0.2)):
        cfg["base_share"], cfg["max_share"] = share + gap, 1.0
        _, scored = agents.choose_action(officer, world, content, random.Random(1))
        scores[label] = max(c.gain for c in scored if c.action_id == "recruit_commoner" and c.eligible)
    assert scores["large"] > scores["small"] > 0


def test_keep_commoners_is_still_a_backstop(world, content):
    cfg = world.settings["militia"]
    set_target(world, "ashford", 0.9)
    officer = officer_in(world)
    assert militia.draft_open(world, officer)
    cfg["keep_commoners"] = 0.99
    assert not militia.draft_open(world, officer)
    assert content.config["militia"]["keep_commoners"] == 0.99  # (the world reads the same config)
