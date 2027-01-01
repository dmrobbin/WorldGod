"""Elite hunts: a guild board quest to defeat one elite monster near the town within a week (goal kind `elite`, quests.mark_elite / elite_rep / on_elite). The monster is picked when the
quest is taken and found by a hunt in the goal's band in the guild's region; failing or giving up makes every wild line of the region stronger (penalty `wild`)."""
import copy
import random

from test_g14_t37_quests import CONTENT_DIR, _board, _ledger, _plain_world
from worldgod import activities, counter, encounters, quests, wild
from worldgod.content import load_content

ELITES = ("elite_roadside", "elite_hills", "elite_hills_hunt", "elite_far")


def _taken(world, content, hero, template: str = "elite_roadside"):
    """The quest taken by the character as the board's accept does it (the elite is picked then)."""
    guild = counter.guild_of(world, hero.region)
    quest = quests._make(world, content, guild, template, f"{guild.id}:0:{content.quests[template]['rank']}:{template}", 0)
    world.adv_quests[quest.id] = quest
    quest.taker, quest.status, quest.accepted = hero.id, "active", world.cycle
    quest.deadline = world.cycle + int(quest.fail["deadline_beats"])
    quests.mark_elite(world, content, hero, quest)
    return quest


def test_the_elite_quests_are_board_quests_for_ranks_e_to_b_with_a_week_and_a_wild_penalty():
    world, content, hero = _board()
    assert quests.problems(content) == []
    assert [content.quests[t]["rank"] for t in ELITES] == ["E", "D", "C", "B"]
    for t in ELITES:
        spec = content.quests[t]
        assert spec["goals"][0]["kind"] == "elite" and spec["fail"]["deadline_beats"] == 7 * 240 and spec["penalty"]["wild"] > 0


def test_a_bad_elite_goal_and_a_bad_wild_penalty_are_named():
    content = load_content(CONTENT_DIR)
    content.quests["elite_roadside"]["goals"][0]["band"] = "moon"
    content.quests["elite_hills"]["penalty"]["wild"] = -1
    content.system_quests["x"] = {"name": "X", "text": "x", "when": [{"level_at_least": 2}], "goals": [{"kind": "elite", "band": "near", "need": 1}], "reward": {"xp": 5}}
    found = quests.problems(content)
    assert any("elite_roadside" in p and "band" in p for p in found)
    assert any("elite_hills" in p and "penalty wild" in p for p in found)
    assert any("system quest x" in p and "elite goal is the guild's" in p for p in found)


def test_taking_the_quest_picks_one_elite_a_stage_up_and_the_same_one_every_time():
    world, content, hero = _plain_world(level=15)
    quest = _taken(world, content, hero, "elite_hills")
    elite = quest.goals[0]["params"]["elite"]
    _band, kinds = wild.ready_kinds(content, "mid", hero.level)
    assert elite["kind"] in kinds and elite["name"].startswith("Elite ")
    up = wild.next_stage(content, elite["kind"])
    assert elite["stage"] == (up or wild.stage_spec(content, elite["kind"])[2]["id"])
    assert elite["level"] == (hero.level if up else hero.level + content.config["quests"]["elite"]["over"])
    again = copy.deepcopy(quest)
    again.goals[0]["params"].pop("elite")
    quests.mark_elite(world, content, hero, again)
    assert again.goals[0]["params"]["elite"] == elite, "its own stream: the same quest picks the same elite"
    assert quests.goal_text(world, content, quest.goals[0]) == f"Defeat the {elite['name']} (hunt in the hills)"


def test_a_hunt_in_the_band_in_the_guilds_region_finds_the_elite_and_others_do_not():
    world, content, hero = _plain_world(level=15)
    quest = _taken(world, content, hero, "elite_hills")
    rep = quests.elite_rep(world, content, hero, "mid")
    assert rep is not None and rep["elite"] == quest.id and rep["surprise"] and rep["adds"] == [] and rep["warning"]
    assert rep["name"] == quest.goals[0]["params"]["elite"]["name"]
    assert quests.elite_rep(world, content, hero, "near") is None, "another band draws as it always did"
    hero.region = next(r for r in world.regions if r != quest.region)
    assert quests.elite_rep(world, content, hero, "mid") is None, "only near the guild's own town"


def test_start_hunt_holds_the_elite_for_the_search():
    world, content, hero = _plain_world(level=15)
    quest = _taken(world, content, hero, "elite_hills")
    out = activities.start_hunt(world, content, hero, "mid")
    assert hero.shift["rep"]["elite"] == quest.id and out["hunt_warning"] == content.config["quests"]["elite"]["warning"]


def test_bringing_the_elite_down_meets_the_goal_and_the_board_pays_it():
    world, content, hero = _plain_world(level=15)
    quest = _taken(world, content, hero, "elite_roadside")
    rep = quests.elite_rep(world, content, hero, "near")
    rep["level"], rep["hp_mult"] = 1, 0.05   # a creature that falls at once: the hook is what is tested, not the fight
    assert encounters.settle(world, content, hero, rep, random.Random("elite"), "{name} finds {foe}.") == "party"
    assert quest.goals[0]["have"] == 1 and quests.goals_met(world, content, hero, quest)
    assert quests.elite_rep(world, content, hero, "near") is None, "met: the hunts draw as before"


def test_failing_the_elite_quest_makes_every_wild_line_of_the_region_stronger():
    world, content, hero = _board()
    quest = _taken(world, content, hero, "elite_roadside")
    before = {k: wild.stored_strength(world, content, quest.region, k) for k in content.wild}
    ledger = _ledger(world)
    quests.sweep(world, content, quest.deadline)
    assert quest.status == "failed" and quest.note == "the time ran out"
    for k in content.wild:
        assert wild.stored_strength(world, content, quest.region, k) == min(content.config["wild"]["record"]["cap"], before[k] + 0.5)
    told = [e.text for e in world.events if e.kind == "wild"]
    assert any("was never brought down" in t and "grow bolder" in t for t in told)
    assert any("grow stronger" in e.text for e in world.events if e.kind == "quest")
    assert abs(_ledger(world) - ledger) < 1e-6


def test_giving_the_elite_quest_up_also_makes_the_wilds_stronger():
    world, content, hero = _board()
    quest = _taken(world, content, hero, "elite_roadside")
    quests._close(world, content, hero, quest, "abandoned", "you gave it up")
    kind = sorted(content.wild)[0]
    assert wild.stored_strength(world, content, quest.region, kind) > 0


def test_the_board_row_says_what_failing_costs():
    world, content, hero = _board()
    quest = _taken(world, content, hero, "elite_roadside")
    row = quests.row(world, content, hero, quest)
    assert "wild monsters around the town grow stronger" in row["penalty_text"]
    assert row["goals"][0]["text"].startswith("Defeat the Elite ")
