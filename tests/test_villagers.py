from pathlib import Path
import random

import pytest

from worldgod.character import job_factor, xp_breakdown
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.progression import prerequisites_met, change_class
from worldgod.rules import apply_effects, requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="villagers-test"):
    return build_world(content, seed)


def a_villager(world):
    return next(n for n in world.npcs.values() if n.cls == "villager")


def test_a_villager_learns_from_any_action_at_double_rate(content):
    world = fresh(content)
    v = a_villager(world)
    cls = content.classes["villager"]
    assert job_factor(cls, {"hide"}, 1.0, content.config["character"]) == 1.0  # not their job, still counts
    amount, _, _ = xp_breakdown(world, content, v, {"tags": ["hide"], "threat": "low"})
    assert amount == pytest.approx(content.config["character"]["xp_per_action"] * 2.0)


def test_a_villager_who_is_the_target_of_an_action_learns_a_little(content):
    from worldgod.cycle import Intent, _apply_action
    world = fresh(content)
    v = a_villager(world)
    v.protected, v.wealth = False, 5.0
    from standins import stand_in
    thief = stand_in(world, content, "sable", "duelist", region=v.region)
    thief.power = 10.0
    _apply_action(Intent(actor_id=thief.id, kind="action", action_id="steal", target_id=v.id),
                  world, content, random.Random(0), 1)
    booked = [p for p in world.pending_xp if p[0] == v.id]
    assert booked, "the villager who was robbed learns from it"
    assert booked[-1][1] > 0


def test_villagers_grow_slowly(content):
    cls = content.classes["villager"]
    assert all(grade in ("D", "E", "F") for grade in cls["grades"].values())


def test_a_low_level_villager_is_not_powerful(content):
    from worldgod.character import derive_power
    world = fresh(content)
    v = a_villager(world)
    guard = world.npcs["edda"]
    v.level = 3
    derive_power(v, content.config["character"])  # power follows level, as it does after a class change
    v.power = v.base_power
    assert v.power < guard.power


def test_productive_work_needs_the_right_land(content):
    world = fresh(content)
    v = a_villager(world)
    v.region = "thornpass"  # mountains and hills, no plains or rivers
    for region in world.regions.values():
        region.stock["grain"] = 0.0  # the realm needs grain, so only the land can stop the work
    assert requirements_met(content.actions["farm_fields"], v, world) == "the land here does not suit this work"


def test_work_only_happens_when_the_realm_is_short(content):
    world = fresh(content)
    v = a_villager(world)
    for region in world.regions.values():
        region.stock["game"] = 1000.0
    assert requirements_met(content.actions["hunt_game"], v, world) == "the realm has enough game already"


def test_villagers_have_work_for_each_need(content):
    arch = content.archetypes["villager"]["actions"]
    for action in ("farm_fields", "mine_ore", "hunt_game", "fish_river", "peddle_goods", "repair_for_coin"):
        assert action in arch


def test_each_advanced_labor_class_asks_for_a_level_as_a_villager_and_has_a_trainer(content):
    world = fresh(content)
    labor_advanced = [name for name, spec in content.classes.items()
                      if spec.get("family") == "labor" and spec.get("tier") == "advanced"]
    assert labor_advanced, "the labor family has advanced classes"
    for cls in labor_advanced:
        assert content.classes[cls]["prerequisites"]["classes"].get("villager", 0) > 1, cls  # the villager level is the whole gate
        assert any(n.cls == cls for n in world.npcs.values()), f"no trainer of {cls}"


def test_a_villager_trains_as_a_smith_only_at_the_smiths_level(content):
    world = fresh(content)
    v = a_villager(world)
    need = content.classes["blacksmith"]["prerequisites"]["classes"]["villager"]
    v.stats["STR"] = 1.0  # no stat is asked for: the villager level is the gate
    v.class_history = {}
    v.level = need
    assert prerequisites_met(world, v, "blacksmith") is None
    v.level = need - 1
    assert prerequisites_met(world, v, "blacksmith") == f"needs Villager level {need} (you have {need - 1})"


def test_a_villager_who_becomes_a_tailor_takes_up_the_tailors_work(content):
    world = fresh(content)
    v = a_villager(world)
    v.level = 10
    change_class(world, content, v, "tailor", 1)
    assert v.cls == "tailor" and v.archetype == "tailor"
    assert v.level == content.config["progression"]["reset_level"]


def test_survival_skills_are_core_and_survive_a_class_change(content):
    world = fresh(content)
    v = a_villager(world)
    v.level = 10
    v.skills = ["hardy", "nimble"]
    change_class(world, content, v, "sentinel", 1)
    assert "hardy" in v.skills  # the core skill survives; nimble is a labor specialty, learned back by the labor family


def test_a_full_age_of_villagers_stays_consistent(content):
    world = build_world(content, "villagers-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
