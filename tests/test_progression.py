from pathlib import Path
import random

import pytest

from worldgod.character import advance
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.gear import equip, make_item, stash_items, worn
from worldgod.model import Champion
from worldgod.progression import change_class, class_at, prerequisite_gaps, prerequisites_met, rebuild_stats, retained_share
from worldgod.rules import apply_effects, requirements_met
from standins import stand_in

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}  # these tests are about the class change's own rules, with people placed by region; where a CPU must stand is tests/test_cpu_scope_kinds.py
    return c


def fresh(content, seed="progression-test"):
    return build_world(content, seed)


def make_shadowstalker_ready(world, sable):
    """Sable meets every shadowstalker prerequisite: level 8, DEX above 15, and Skirmisher's Cut."""
    sable.stats["DEX"] = 20
    sable.level = 12
    sable.skills = ["skirmishers_cut"]


def test_replaying_growth_reproduces_a_persons_stats_exactly(content):
    world = fresh(content)
    for person in world.npcs.values():
        before = dict(person.stats)
        rebuild_stats(world, person, content)
        for stat in before:
            assert person.stats[stat] == pytest.approx(before[stat]), (person.id, stat)


def test_a_class_change_drops_the_level_to_the_reset_level_and_removes_the_growth_above_it(content):
    world = fresh(content)
    king = world.npcs["aldren"]  # level 30
    before_stats = dict(king.stats)
    change_class(world, content, king, "young_noble", 1)
    assert king.level == content.config["progression"]["reset_level"] and king.cls == "young_noble"
    # the first change keeps all of the old stats (retained_share is 1.0 for a first change), on top of the replay
    from worldgod.progression import retained_share
    assert retained_share(content, king.reclasses) == 1.0
    assert sum(king.stats.values()) >= sum(before_stats.values()) * 0.99


def test_a_class_change_keeps_five_percent_of_the_old_stats_on_top_of_the_replay(content):
    world = fresh(content)
    king = world.npcs["aldren"]
    before = dict(king.stats)
    change_class(world, content, king, "young_noble", 1)
    after = dict(king.stats)
    rebuild_stats(world, king, content)  # the pure replay of the class history
    replay = dict(king.stats)
    keep = retained_share(content, king.reclasses)
    for stat in after:
        assert after[stat] == pytest.approx(replay[stat] + keep * before[stat])


def test_the_new_class_grows_the_person_at_their_next_level(content):
    world = fresh(content)
    king = world.npcs["aldren"]
    change_class(world, content, king, "archmage", 1)
    reset = content.config["progression"]["reset_level"]
    assert class_at(king, reset) == "king" and class_at(king, reset + 1) == "archmage"
    king.xp = 10 ** 9  # enough experience for many level-ups
    before = dict(king.stats)
    advance(king, content, world)
    assert king.level > reset
    assert any(king.stats[s] != before[s] for s in king.stats)


def test_worn_gear_is_stowed_on_a_class_change_and_can_be_put_back_on(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    change_class(world, content, edda, "sentinel", 1)  # same class: only the gear matters here
    assert worn(world, "edda", "right_hand") is None
    assert stash_items(world, "edda"), "the stash holds what was taken off"
    world.regions[edda.region].stock  # the stash is the person's own, not the ground's
    equip(world, edda)
    assert worn(world, "edda", "right_hand") is not None


def test_every_skill_is_kept_on_a_class_change_and_those_of_another_line_stop_working(content):
    """G13: nothing is forgotten. A skill of another line stays in the book, greyed out; the core skill keeps working."""
    from worldgod.skills import in_tree, usable_now
    world = fresh(content)
    edda = world.npcs["edda"]
    edda.skills = ["fortitude", "shield_wall_drill", "sword_strike"]
    change_class(world, content, edda, "archmage", 1)
    assert {"fortitude", "shield_wall_drill", "sword_strike"} <= set(edda.skills), "every skill carries over"
    assert in_tree(content, edda.cls, "fortitude"), "a core skill works in every line"
    assert not in_tree(content, edda.cls, "shield_wall_drill") and not in_tree(content, edda.cls, "sword_strike")
    assert not usable_now(world, edda, "shield_wall_drill")


def test_a_protected_person_cannot_change_class(content):
    world = fresh(content)
    king = world.npcs["aldren"]
    assert requirements_met(content.actions["train_with"], king, world, "swordsman") == "the protected cannot change class"


def test_no_trainer_is_needed_and_the_cost_is_paid_at_the_guild_desk(content):
    world = fresh(content)
    sable = stand_in(world, content, "sable", "skirmisher")
    make_shadowstalker_ready(world, sable)
    sable.protected = False
    sable.wealth = 100
    assert not [n for n in world.npcs.values() if n.cls == "shadowstalker"]  # no shadowstalker is anywhere: the class is taken up all the same
    assert prerequisites_met(world, sable, "shadowstalker") is None
    assert requirements_met(content.actions["train_with"], sable, world, "shadowstalker") is None
    before = sable.wealth
    from worldgod.reclass import desk_account
    from worldgod.money import _balance
    account = desk_account(world, sable.region)
    held = _balance(world, account)
    apply_effects(content.actions["train_with"], sable, "shadowstalker", world, random.Random(0))
    assert sable.cls == "shadowstalker"
    assert sable.wealth == pytest.approx(before - content.classes["shadowstalker"]["training_cost"])
    assert _balance(world, account) == pytest.approx(held + content.classes["shadowstalker"]["training_cost"])  # the fee lands at the desk


def test_a_cpu_person_takes_up_a_class_it_qualifies_for_at_the_desk_by_the_ordinary_choice(content):
    from worldgod import agents
    content.config["class_choice"]["enabled"] = False  # the old rule: every class it can pay for is on offer, the day it can pay (the settled, weighted pick is tests/test_cpu_class_choice.py)
    world = fresh(content)
    sable = stand_in(world, content, "sable", "skirmisher")
    make_shadowstalker_ready(world, sable)
    sable.protected = False
    sable.wealth = 100
    sable.archetype = "guard"  # an archetype whose actions include train_with
    options = agents._candidate_targets(content.actions["train_with"], sable, world)
    assert "shadowstalker" in options and "skirmisher" not in options  # a class it qualifies for, never its own
    assert "blademaster" not in options and "archmage" not in options  # nor one it does not qualify for or cannot pay for
    sable.wealth = 0
    assert agents._candidate_targets(content.actions["train_with"], sable, world) == []
    sable.wealth = 100
    _, scored = agents.choose_action(sable, world, content, random.Random(0))
    chosen = next((c for c in scored if c.action_id == "train_with" and c.target_id == "shadowstalker" and c.eligible), None)
    assert chosen is not None  # it is among the options the CPU scores, with the same gain as any other class
    apply_effects(content.actions["train_with"], sable, chosen.target_id, world, random.Random(0))
    assert sable.cls == "shadowstalker"


def test_a_trainee_who_cannot_afford_the_training_is_refused(content):
    world = fresh(content)
    sable = stand_in(world, content, "sable", "skirmisher")
    make_shadowstalker_ready(world, sable)
    sable.protected = False
    sable.wealth = 0
    assert requirements_met(content.actions["train_with"], sable, world, "shadowstalker") == "cannot afford the training"


def test_the_shadowstalker_needs_a_level_8_skirmisher_and_no_stat(content):
    world = fresh(content)
    sable = stand_in(world, content, "sable", "skirmisher")
    make_shadowstalker_ready(world, sable)
    assert prerequisites_met(world, sable, "shadowstalker") is None
    sable.cls = "villager"
    sable.class_history = {"skirmisher": 7}
    assert prerequisites_met(world, sable, "shadowstalker") == "needs Skirmisher level 8 (you have 7)"
    sable.class_history = {"skirmisher": 8}
    sable.stats["DEX"] = 1  # no stat is asked for: the class level is the whole gate (Daryl, 2026-12-05)
    assert prerequisites_met(world, sable, "shadowstalker") is None
    assert not any(row["what"] == "stat" for row in prerequisite_gaps(world, sable, "shadowstalker"))


def test_a_champion_keeps_her_blessing_when_the_new_class_suits_her(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    world.champions.append(Champion(npc_id="edda", goddess_id="order", cycle=0, expires_cycle=-1,
                                    boost=6, side="order", tier="minor", cost=15))
    change_class(world, content, edda, "sentinel", 1)  # guards are order
    assert any(c.npc_id == "edda" for c in world.champions)


def test_a_champion_is_abandoned_when_the_new_class_serves_the_other_side(content):
    world = fresh(content)
    edda = world.npcs["edda"]
    goddess = world.goddesses["order"]
    before = goddess.power
    world.champions.append(Champion(npc_id="edda", goddess_id="order", cycle=0, expires_cycle=-1,
                                    boost=6, side="order", tier="minor", cost=15))
    change_class(world, content, edda, "shadowstalker", 1)  # the shadowstalker serves chaos, not order
    assert not any(c.npc_id == "edda" for c in world.champions)
    assert goddess.power > before


def test_a_battle_credits_the_victor_with_a_kill_by_their_weapon(content):
    from worldgod.battle import battle
    from worldgod.model import NPC
    world = fresh(content)
    for n in list(world.npcs.values()):
        if n.region == "ashford":
            del world.npcs[n.id]
    attacker = NPC(id="a", name="A", faction="brood", region="ashford", archetype="brawler", protected=False,
                   power=30.0, cls="brawler")
    defender = NPC(id="d", name="D", faction="crown", region="thornpass", archetype="sentinel", protected=False,
                   power=0.6)  # one blow from falling
    for n in world.npcs.values():  # the defender stands alone in Thornpass, so the kill is the test's own
        if n.region == "thornpass" and n.faction == "crown":
            n.region = "capital"
    world.npcs["a"], world.npcs["d"] = attacker, defender
    make_item(world, "ashford", "light_weapon", "iron", "C", owner="a")
    world.regions["thornpass"].owner = "crown"
    world.regions["thornpass"].defense = 0
    battle(world, attacker, world.regions["thornpass"], random.Random(0))
    assert attacker.kills.get("light_weapon", 0) == 1


def test_a_full_age_with_class_changes_stays_consistent(content):
    world = build_world(content, "progression-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]


def test_a_noble_basic_class_costs_a_flat_price_from_the_config_and_no_other_class_does(content):
    from worldgod.progression import training_cost
    flat = content.config["progression"]["noble_basic_cost"]
    assert flat == 100
    noble_basic = [c for c, s in content.classes.items() if s.get("caste") == "noble" and s.get("tier", "basic") == "basic" and not s.get("prerequisites") and not s.get("special")]
    assert len(noble_basic) >= 10 and all(training_cost(content, c) == flat for c in noble_basic)
    assert training_cost(content, "swordsman") == content.classes["swordsman"].get("training_cost", content.config["progression"]["default_cost"])
    assert training_cost(content, "shadowstalker") == content.classes["shadowstalker"]["training_cost"]
    others = [c for c, s in content.classes.items() if c not in noble_basic and not s.get("special")]
    assert any(training_cost(content, c) != flat for c in others)
    content.config["progression"]["noble_basic_cost"] = 250  # the number is the config's
    assert all(training_cost(content, c) == 250 for c in noble_basic)

