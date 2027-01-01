"""G14 T38: System quests (quests.py, content/quests.yaml `system:`). The System gives a quest straight to a player's character: no board, no guild, no sign-on. It has the guild quests' core
(name, goals, reward, optional fail and penalty) and their goal kinds and hooks, plus a trigger (`when`), an offer the player Accepts or Declines (or a mandatory quest assigned with no
choice), no turn-in (it completes on the spot and pays), minted coin and a fine that leaves the economy. The shipped content has no System quest, so these tests load synthetic ones."""
import copy
import random
from pathlib import Path

import pytest

from test_g14_t31_trade import _stage
from test_g14_t37_quests import _board, _ledger, _plain_world
from test_sign_on_flow import PLAYER
from worldgod import agents, counter, gear, quests, saves, session, story
from worldgod.content import load_content
from worldgod.cycle import run_cycle
from worldgod.money import total_coin

PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def _spec(**over) -> dict:
    spec = {"name": "First Blood", "text": "Kill two blue slimes.", "when": [{"level_at_least": 2}],
            "goals": [{"kind": "kill", "line": "blue_slime", "need": 2}], "reward": {"coin": 30, "xp": 20, "item": {"iron": 2}}}
    spec.update(over)
    return spec


def _world(system: dict | None = None, level: int = 5):
    """A world of its own with a player's character in it (no seat in the session) and these System quests in its content."""
    world, content, hero = _plain_world(level=level)
    content.system_quests = system if system is not None else {"first_blood": _spec()}
    return world, content, hero


def _qid(hero, tid="first_blood", n=0):
    return f"system:{tid}:{hero.id}:{n}"


def _given(world, content, hero, tid="first_blood", n=0):
    quests.offer_for(world, content, hero)
    return world.adv_quests[_qid(hero, tid, n)]


def _accept(world, content, hero, tid="first_blood", n=0):
    quest = _given(world, content, hero, tid, n) if _qid(hero, tid, n) not in world.adv_quests else world.adv_quests[_qid(hero, tid, n)]
    quests.system_apply(world, content, hero, "accept", quest.id)
    return quest


def _told(world, hero, kind="system_quest"):
    return [e.text for e in world.events if e.kind == kind and e.actor == hero.id]


# --- the shipped content, the content check --------------------------------------------------------------------------------------------------------------

def test_the_shipped_content_has_only_the_holy_champion_quest_and_an_empty_section_is_fine():
    content = load_content(CONTENT_DIR)
    assert set(content.system_quests) == {"holy_champion", "elemental_avatar"} and quests.problems(content) == []   # (T39: it is given only to a character who holds a blessed weapon)
    world, content, hero = _plain_world(level=9)
    before = (list(world.events), dict(world.adv_quests))
    quests.sweep(world, content, world.cycle)
    assert world.adv_quests == {} and (list(world.events), dict(world.adv_quests)) == before
    content.system_quests = {}
    assert quests.problems(content) == []


def test_problems_catches_a_bad_trigger_a_deposit_and_an_unknown_reward_kind():
    content = load_content(CONTENT_DIR)
    content.system_quests = {
        "ok": _spec(),
        "bad_trigger": _spec(when=[{"moon_is_full": True}]),
        "bad_value": _spec(when=[{"level_at_least": "high"}, {"rank_at_least": "Z"}, {"class_is": "no_such_class"}, {"signed_on": "yes"}]),
        "deposit": _spec(penalty={"deposit": 10}),
        "reward_kind": _spec(reward={"title": "Slayer"}),
        "no_when": {k: v for k, v in _spec().items() if k != "when"},
        "no_reward": _spec(reward={}),
        "self": _spec(when=[{"quest_done": "self"}]),
        "unknown_key": _spec(rank="F"),
        "blow": _spec(text="Land a blow."),
        "two_keys": _spec(when=[{"level_at_least": 2, "day_at_least": 3}]),
        "bad_flag": _spec(mandatory="yes", repeat_beats=0),
        "bad_fail": _spec(fail={"condition": "sneezed"}),
        "bad_goal": _spec(goals=[{"kind": "kill", "line": "no_such_line", "need": 1}]),
    }
    found = " | ".join(quests.problems(content))
    for needle in ("moon_is_full", "'high'", "'Z'", "no_such_class", "needs true or false", "takes no deposit", "'title'", "needs `when`", "needs a reward", "cannot wait on itself",
                   "has no 'rank'", "says \"blow\"", "one name and its value", "repeat_beats must be", "sneezed", "no_such_line"):
        assert needle in found, needle
    assert "system quest ok" not in found
    content.system_quests = {"ok": _spec(), "after": _spec(when=[{"quest_done": "ok"}])}
    assert quests.problems(content) == []


def test_the_system_actions_are_required_only_when_there_are_system_quests():
    content = load_content(CONTENT_DIR)
    for aid in quests.SYSTEM_ACTIONS:
        content.actions.pop(aid)
    content.system_quests = {}   # (the shipped content has the Holy Champion quest since T39)
    assert quests.problems(content) == []
    content.system_quests = {"ok": _spec()}
    assert len([p for p in quests.problems(content) if "is missing" in p]) == 4


# --- the triggers ----------------------------------------------------------------------------------------------------------------------------------------

def _set(**attrs):
    def apply(world, content, hero):
        for key, value in attrs.items():
            setattr(hero, key, value)
    return apply


def _prior_done(world, content, hero):
    qid = "system:prior:" + hero.id + ":0"
    world.adv_quests[qid] = quests.Quest(id=qid, name="Prior", template="prior", giver="system", region=hero.region, status="done", taker=hero.id, source="system", closed=0)


def _day(n):
    def apply(world, content, hero):
        world.cycle = (n - 1) * quests._beats_per_day(content)
    return apply


# (the trigger as written in `when`, what makes it false, what makes it true)
TRIGGERS = [
    ({"level_at_least": 6}, _set(level=1), _set(level=6)),
    ({"rank_at_least": "D"}, _set(rank="E"), _set(rank="D")),
    ({"class_is": "fighter"}, _set(cls="arcanist"), _set(cls="fighter")),
    ({"signed_on": True}, _set(guild_card=""), _set(guild_card="any guild")),
    ({"day_at_least": 3}, _day(2), _day(3)),
    ({"quest_done": "prior"}, _set(), _prior_done),
    ({"dungeons_cleared_at_least": 4}, _set(rank="F", clears=0), _set(rank="E", clears=1)),   # (clears_to_promote is 3: one rank climbed and one clear since is four)
]


@pytest.mark.parametrize("when,false,true", TRIGGERS, ids=[next(iter(t[0])) for t in TRIGGERS])
def test_each_trigger_holds_only_when_its_condition_does(when, false, true):
    world, content, hero = _world({"prior": _spec(name="Prior", when=[{"day_at_least": 9999}]), "gated": _spec(when=[when])})
    assert content.config["ranks"]["clears_to_promote"] == 3
    assert quests.problems(content) == []
    false(world, content, hero)
    assert quests.offer_for(world, content, hero) == 0 and _qid(hero, "gated") not in world.adv_quests
    true(world, content, hero)
    assert quests.offer_for(world, content, hero) == 1 and world.adv_quests[_qid(hero, "gated")].status == "offered"


def test_all_the_triggers_of_a_quest_must_hold_and_a_new_trigger_is_one_table_entry(monkeypatch):
    world, content, hero = _world({"both": _spec(when=[{"level_at_least": 3}, {"class_is": "arcanist"}])}, level=5)
    assert quests.offer_for(world, content, hero) == 0
    hero.cls = "arcanist"
    assert quests.offer_for(world, content, hero) == 1
    monkeypatch.setitem(quests.CHECKS, "always", (lambda world, content, person, arg: True, lambda content, arg: ""))
    content.system_quests = {"new": _spec(when=[{"always": 1}])}
    assert quests.problems(content) == []
    assert quests.offer_for(world, content, hero) == 1 and _qid(hero, "new") in world.adv_quests


# --- offer, accept, decline ------------------------------------------------------------------------------------------------------------------------------

def test_an_offer_is_stored_told_and_waits_until_it_is_answered():
    world, content, hero = _world()
    quest = _given(world, content, hero)
    assert (quest.status, quest.source, quest.giver, quest.taker, quest.seen) == ("offered", "system", "system", hero.id, True)
    assert _told(world, hero) == ["The System offered Tess a quest: First Blood, kill 2 blue slimes."]
    assert quests.offer_for(world, content, hero) == 0 and len(world.adv_quests) == 1, "it is offered once while it waits"
    for _ in range(3):
        quests.sweep(world, content, world.cycle + 1)
    assert quest.status == "offered" and quests.notice(world, content, hero)["name"] == "First Blood"


def test_accepting_makes_it_active_with_its_clock_and_declining_is_free_and_final():
    world, content, hero = _world({"timed": _spec(name="Timed", fail={"deadline_beats": 100}, penalty={"coin": 5}), "other": _spec(name="Other", text="Another.")})
    world.cycle = 50
    quests.offer_for(world, content, hero)
    timed, other = world.adv_quests[_qid(hero, "timed")], world.adv_quests[_qid(hero, "other")]
    before = (hero.wealth, _ledger(world), dict(hero.inventory))
    assert quests.system_apply(world, content, hero, "accept", timed.id).startswith("Tess accepted a System quest: Timed, kill 2 blue slimes")
    assert (timed.status, timed.accepted, timed.deadline) == ("active", 50, 150)
    assert quests.system_apply(world, content, hero, "decline", other.id) == "Tess declined a System quest: Other."
    assert (other.status, other.closed, other.note) == ("declined", 50, "you turned it down")
    assert (hero.wealth, _ledger(world), dict(hero.inventory)) == before, "neither answer moves any coin or item"
    for beat in range(51, 60):
        quests.sweep(world, content, beat)
    assert other.status == "declined" and len(world.adv_quests) == 2, "a declined offer never comes again"
    assert quests.notice(world, content, hero) is None
    assert quests.system_refusal(world, content, hero, "accept", other.id) == "there is nothing there to accept"
    assert quests.system_refusal(world, content, hero, "decline", timed.id) == "that is not an offer waiting for you"


def test_several_offers_queue_oldest_first_and_say_how_many_wait():
    world, content, hero = _world({"a": _spec(name="A"), "b": _spec(name="B"), "c": _spec(name="C")})
    world.cycle = 10
    quests.offer_for(world, content, hero)
    world.adv_quests[_qid(hero, "a")].posted = 12   # (offered together, they come in order of when they were posted, then by id)
    first = quests.notice(world, content, hero)
    assert first["waiting"] == 3 and first["kind"] == "offer" and first["name"] == "B"
    quests.system_apply(world, content, hero, "decline", first["id"])
    second = quests.notice(world, content, hero)
    assert second["waiting"] == 2 and second["name"] == "C"
    quests.system_apply(world, content, hero, "accept", second["id"])
    assert quests.notice(world, content, hero)["name"] == "A" and quests.notice(world, content, hero)["waiting"] == 1


def test_a_computer_person_is_never_given_a_system_quest():
    world, content, hero = _world()
    cpu = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by)
    cpu.level = 30
    assert quests.offer_for(world, content, cpu) == 0
    quests.sweep(world, content, world.cycle)
    assert all(q.taker == hero.id for q in world.adv_quests.values())
    assert quests.system_gate(world, content, cpu) == "only a player's character is given System quests"
    assert quests.notice(world, content, cpu) is None


def test_a_monster_form_is_given_one_only_when_the_quest_says_so(monkeypatch):
    from worldgod import monster_player
    monkeypatch.setattr(monster_player, "is_monster", lambda person: True)
    world, content, hero = _world({"plain": _spec(), "beast": _spec(monster=True)})
    assert quests.offer_for(world, content, hero) == 1
    assert _qid(hero, "beast") in world.adv_quests and _qid(hero, "plain") not in world.adv_quests


# --- mandatory -------------------------------------------------------------------------------------------------------------------------------------------

def test_a_mandatory_quest_is_assigned_active_with_no_decline_and_no_give_up_until_it_is_acknowledged():
    world, content, hero = _world({"must": _spec(name="Must", mandatory=True, fail={"deadline_beats": 40})})
    world.cycle = 7
    quest = _given(world, content, hero, "must")
    assert (quest.status, quest.seen, quest.accepted, quest.deadline) == ("active", False, 7, 47)
    assert _told(world, hero) == ["The System gave Tess a quest: Must, kill 2 blue slimes."]
    note = quests.notice(world, content, hero)
    assert note["kind"] == "assigned" and note["mandatory"] and note["waiting"] == 1
    assert quests.system_refusal(world, content, hero, "decline", quest.id) == "that is not an offer waiting for you"
    assert quests.system_refusal(world, content, hero, "abandon", quest.id) == "the System does not let you give that up"
    assert quests.system_apply(world, content, hero, "seen", quest.id) == "" and quest.seen, "reading it is quiet: no log line"
    assert quests.notice(world, content, hero) is None and quest.status == "active"
    assert quests.system_refusal(world, content, hero, "accept", quest.id) == "there is nothing there to accept"
    assert quests.system_refusal(world, content, hero, "abandon", quest.id) == "the System does not let you give that up"
    spec = content.system_quests["must"]
    quest.status = "offered"   # (what the refusal says of a mandatory quest that were somehow an offer)
    assert quests.system_refusal(world, content, hero, "decline", quest.id) == "the System does not let you decline that"
    assert spec["mandatory"] is True


def test_an_optional_quest_can_be_given_up_and_pays_its_fine():
    world, content, hero = _world({"opt": _spec(penalty={"coin": 10})})
    hero.wealth = 25.0
    world.coin_minted += 25.0
    quest = _accept(world, content, hero, "opt")
    ledger = _ledger(world)
    assert quests.system_refusal(world, content, hero, "abandon", quest.id) == ""
    assert quests.system_apply(world, content, hero, "abandon", quest.id) == "Tess gave up a System quest: First Blood, a fine of 10 coin is paid."
    assert (quest.status, quest.note, hero.wealth) == ("abandoned", "you gave it up", 15.0)
    assert _ledger(world) == pytest.approx(ledger), "the fine is burned: it is in the ledger"


# --- completing and paying -------------------------------------------------------------------------------------------------------------------------------

def test_the_last_goal_completes_the_quest_on_the_spot_and_pays_minted_coin_xp_and_items(monkeypatch):
    from worldgod import cycle
    gave = []
    monkeypatch.setattr(cycle, "queue_xp", lambda world, content, person_id, amount, **k: gave.append((person_id, amount)))
    world, content, hero = _world()
    quest = _accept(world, content, hero)
    ledger, wealth, minted = _ledger(world), hero.wealth, world.coin_minted
    quests.on_kills(world, content, hero, ["blue_slime"])
    assert quest.status == "active" and quest.goals[0]["have"] == 1
    quests.on_kills(world, content, hero, ["blue_slime", "red_slime"])
    assert (quest.status, quest.closed) == ("done", world.cycle)
    assert hero.wealth == wealth + 30 and world.coin_minted == minted + 30 and hero.inventory.get("iron") == 2.0
    assert gave == [(hero.id, 20.0)]
    assert _ledger(world) == pytest.approx(ledger), "minted coin is counted: the ledger balances"
    told = _told(world, hero)
    assert told[-2:] == ["First Blood: done (kill 2 blue slimes).", "System quest complete: First Blood. Reward: 30 coin, 20 experience, 2 iron."]
    assert any(r.metric == "coin" and r.source == "system quest reward: First Blood" and r.delta == 30 for r in world.ledger), "recorded with a clear system reason"
    assert quests.notice(world, content, hero)["kind"] == "complete", "it waits to be read (T38b)"


def test_the_coin_is_minted_through_the_ledger_with_a_system_reason():
    world, content, hero = _world({"coin": _spec(reward={"coin": 12})})
    quest = _accept(world, content, hero, "coin")
    start = len(world.ledger)
    quests.on_kills(world, content, hero, ["blue_slime"] * 2)
    rows = [r for r in world.ledger[start:] if r.metric == "coin"]
    assert rows and rows[0].delta == 12 and "system quest reward" in rows[0].source and quest.status == "done"
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


def test_a_reward_kind_is_a_table_entry_and_each_one_tells_and_pays_itself(monkeypatch):
    paid = []
    monkeypatch.setitem(quests.REWARDS, "title", {"words": lambda v, quest=None: [f"the title {v}"], "pay": lambda world, content, person, quest, v: paid.append(v), "check": lambda content, v: ""})
    world, content, hero = _world({"t": _spec(reward={"title": "Slayer", "coin": 5})})
    assert quests.problems(content) == []
    _accept(world, content, hero, "t")
    quests.on_kills(world, content, hero, ["blue_slime"] * 2)
    assert paid == ["Slayer"] and "Reward: 5 coin, the title Slayer." in _told(world, hero)[-1]


def test_other_goal_kinds_complete_the_same_way_a_clear_and_a_reach():
    world, content, hero = _world({"clear": _spec(name="Clear", goals=[{"kind": "clear", "rank": "F", "need": 1}], reward={"coin": 7}),
                                   "walk": _spec(name="Walk", goals=[{"kind": "reach", "region": "away", "need": 1}], reward={"xp": 5})})
    clear, walk = _accept(world, content, hero, "clear"), _accept(world, content, hero, "walk")
    quests.on_clear(world, content, hero, "F")
    assert clear.status == "done" and hero.wealth == 7
    other = next(r for r in world.regions if r != hero.region)
    hero.region = other
    quests.sweep(world, content, world.cycle + 1)
    assert walk.status == "done"


def test_a_delivery_is_counted_from_the_pack_and_taken_when_the_goals_are_met():
    world, content, hero = _world({"hand": _spec(name="Hand", goals=[{"kind": "deliver", "item": "iron", "need": 3}], reward={"coin": 9})})
    hero.inventory = {"iron": 2.0}
    quest = _accept(world, content, hero, "hand")
    quests.sweep(world, content, world.cycle + 1)
    assert quest.status == "active" and hero.inventory == {"iron": 2.0}, "short: nothing is taken"
    hero.inventory["iron"] = 5.0
    quests.sweep(world, content, world.cycle + 2)
    assert quest.status == "done" and hero.inventory == {"iron": 2.0} and hero.wealth == 9, "taken from the pack at completion, no turn-in"


def test_a_delivered_piece_of_gear_is_removed_from_the_world_not_shelved():
    world, content, hero = _world({"hand": _spec(name="Hand", goals=[{"kind": "deliver", "gear": "dagger", "need": 1}], reward={"coin": 9})})
    piece = gear.forge(world, hero, "dagger", "iron", random.Random(3))
    piece.owner, piece.stowed, piece.slot = hero.id, True, ""
    quest = _accept(world, content, hero, "hand")
    quests.sweep(world, content, world.cycle + 1)
    assert quest.status == "done" and piece.id not in world.gear and not [g for g in world.gear.values() if g.listed == "market" and g.id == piece.id]


# --- failing ---------------------------------------------------------------------------------------------------------------------------------------------

def test_a_missed_deadline_fails_it_and_the_fine_is_at_most_what_the_character_carries():
    world, content, hero = _world({"late": _spec(name="Late", fail={"deadline_beats": 30}, penalty={"coin": 10})})
    hero.wealth = 4.0
    world.coin_minted += 4.0
    quest = _accept(world, content, hero, "late")
    ledger, burned = _ledger(world), world.coin_burned
    quests.sweep(world, content, quest.deadline - 1)
    assert quest.status == "active"
    quests.sweep(world, content, quest.deadline)
    assert (quest.status, quest.note, hero.wealth) == ("failed", "the time ran out", 0.0)
    assert world.coin_burned == burned + 4.0 and _ledger(world) == pytest.approx(ledger)
    assert _told(world, hero)[-1] == "System quest failed: Late, because the time ran out, a fine of 4 coin is paid."


def test_a_wipe_fails_the_quest_that_fails_on_it_and_a_full_purse_pays_the_whole_fine():
    world, content, hero = _world({"w": _spec(name="W", fail={"condition": "wiped"}, penalty={"coin": 10})})
    hero.wealth = 50.0
    world.coin_minted += 50.0
    quest = _accept(world, content, hero, "w")
    quests.on_wiped(world, content, hero)
    assert (quest.status, quest.note, hero.wealth) == ("failed", "your party was wiped out", 40.0)


def test_a_fallen_character_fails_it_with_no_fine_and_the_books_still_balance():
    world, content, hero = _world({"f": _spec(name="F", penalty={"coin": 10})})
    quest = _accept(world, content, hero, "f")
    del world.npcs[hero.id]
    ledger = _ledger(world)
    quests.sweep(world, content, world.cycle + 1)
    assert (quest.status, quest.note) == ("failed", "their character has fallen") and _ledger(world) == pytest.approx(ledger)


def test_a_quest_with_no_penalty_costs_nothing_to_fail():
    world, content, hero = _world({"n": _spec(fail={"deadline_beats": 5})})
    hero.wealth = 20.0
    quest = _accept(world, content, hero, "n")
    quests.sweep(world, content, quest.deadline)
    assert quest.status == "failed" and hero.wealth == 20.0 and _told(world, hero)[-1] == "System quest failed: First Blood, because the time ran out."


# --- repeating -------------------------------------------------------------------------------------------------------------------------------------------

def test_a_quest_without_repeat_beats_is_given_once_ever_and_one_with_it_again_after_that_long():
    world, content, hero = _world({"once": _spec(name="Once"), "again": _spec(name="Again", repeat_beats=100)})
    world.cycle = 10
    for tid in ("once", "again"):
        quests.offer_for(world, content, hero)
        quests.system_apply(world, content, hero, "accept", _qid(hero, tid))
    quests.on_kills(world, content, hero, ["blue_slime"] * 2)
    assert {q.status for q in world.adv_quests.values()} == {"done"} and world.adv_quests[_qid(hero, "again")].closed == 10
    for beat in (11, 60, 109):
        assert quests.offer_for(world, content, hero, beat) == 0
    assert quests.offer_for(world, content, hero, 110) == 1
    assert _qid(hero, "again", 1) in world.adv_quests and _qid(hero, "once", 1) not in world.adv_quests
    assert world.adv_quests[_qid(hero, "again", 1)].status == "offered"
    assert quests.offer_for(world, content, hero, 5000) == 0, "it waits while it is waiting"


def test_a_repeat_needs_its_triggers_still_to_hold_and_a_declined_one_never_repeats():
    world, content, hero = _world({"r": _spec(name="R", repeat_beats=10)})
    quests.offer_for(world, content, hero, 0)
    quests.system_apply(world, content, hero, "accept", _qid(hero, "r"))
    quests.on_kills(world, content, hero, ["blue_slime"] * 2)
    hero.level = 1
    assert quests.offer_for(world, content, hero, 500) == 0
    hero.level = 5
    assert quests.offer_for(world, content, hero, 500) == 1
    quests.system_apply(world, content, hero, "decline", _qid(hero, "r", 1))
    assert quests.offer_for(world, content, hero, 5000) == 0


def test_a_failed_quest_may_repeat_too():
    world, content, hero = _world({"r": _spec(name="R", fail={"deadline_beats": 5}, repeat_beats=20)})
    quests.offer_for(world, content, hero, 0)
    quests.system_apply(world, content, hero, "accept", _qid(hero, "r"))
    world.cycle = 50
    quests.sweep(world, content, 50)
    assert world.adv_quests[_qid(hero, "r")].status == "failed"
    assert quests.offer_for(world, content, hero, 60) == 0 and quests.offer_for(world, content, hero, 70) == 1


# --- the store, saves ------------------------------------------------------------------------------------------------------------------------------------

def test_offers_and_assignments_survive_a_save_and_a_load(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = _world({"opt": _spec(name="Opt"), "must": _spec(name="Must", mandatory=True)})
    quests.offer_for(world, content, hero)
    before = quests.notice(world, content, hero)
    assert before["waiting"] == 2
    saves.save(world, "sys-round")
    loaded = saves.load("sys-round", content)
    hero2 = loaded.world.npcs[hero.id]
    again = quests.notice(loaded.world, loaded.world.content, hero2)
    assert again == before and {q.status for q in loaded.world.adv_quests.values()} == {"offered", "active"}
    assert loaded.world.adv_quests[_qid(hero, "must")].seen is False
    quests.system_apply(loaded.world, loaded.world.content, hero2, "accept", again["id"])
    assert quests.notice(loaded.world, loaded.world.content, hero2)["waiting"] == 1


def test_a_format_14_save_loads_and_gets_the_system_actions_and_the_system_quests(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = _world({})
    for aid in quests.SYSTEM_ACTIONS:
        world.content.actions.pop(aid, None)
    world.content.config["quests"].pop("max_active", None)
    world.content.system_quests = None
    old = world.adv_quests["old"] = quests.Quest(id="old", name="Old", template="slime_cull", giver="guild-x", region=hero.region, status="active", taker=hero.id)
    del old.__dict__["source"], old.__dict__["seen"]   # a quest as an older save held it: no such fields
    monkeypatch.setattr(saves, "FORMAT_VERSION", 14)
    saves.save(world, "old14")
    monkeypatch.setattr(saves, "FORMAT_VERSION", 15)
    current = load_content(CONTENT_DIR)
    current.system_quests = {"first_blood": _spec()}
    loaded = saves.load("old14", current)
    assert loaded.migrated_from == 14
    mine = loaded.world.content
    assert set(quests.SYSTEM_ACTIONS) <= set(mine.actions) and mine.config["quests"]["max_active"] == 3 and mine.system_quests == {"first_blood": _spec()}
    kept = loaded.world.adv_quests["old"]
    assert (kept.source, kept.seen) == ("guild", True), "an older quest is a guild quest"
    assert saves.load("old14").world.adv_quests["old"].source == "guild", "without content the world still loads"


# --- no player, determinism ------------------------------------------------------------------------------------------------------------------------------

def test_a_world_with_no_player_never_touches_it(monkeypatch):
    world, content, hero = _world()
    del world.npcs[hero.id]
    assert not any(n.controlled_by for n in world.npcs.values())
    touched = []
    monkeypatch.setattr(quests, "offer_for", lambda *a, **k: touched.append(a) or 0)
    ledger, events = _ledger(world), len(world.events)
    quests.sweep(world, content, world.cycle + 1)
    assert touched == [] and world.adv_quests == {} and _ledger(world) == ledger and len(world.events) == events


def test_a_beat_of_the_cycle_gives_the_offer_to_a_player_and_changes_nothing_for_a_world_without_one():
    world, content, hero = _world()
    run_cycle(world, content, [])
    assert world.adv_quests[_qid(hero)].status == "offered"
    plain, pcontent, phero = _world()
    del plain.npcs[phero.id]
    run_cycle(plain, pcontent, [])
    assert plain.adv_quests == {}


# --- the guild board is its own thing --------------------------------------------------------------------------------------------------------------------

def test_the_boards_window_shows_guild_quests_only_and_the_cap_counts_them_only():
    world, content, hero = _board()
    content.system_quests = {"a": _spec(name="A"), "b": _spec(name="B", mandatory=True), "c": _spec(name="C"), "d": _spec(name="D")}
    content.config["quests"]["slots"] = 20
    content.config["quests"]["max_active"] = 1
    hero.level = 5
    quests.offer_for(world, content, hero)
    for tid in ("a", "c"):
        quests.system_apply(world, content, hero, "accept", _qid(hero, tid))
    system_active = [q for q in world.adv_quests.values() if q.source == "system" and q.status == "active"]
    assert len(system_active) == 3
    view = quests.view(world, content, hero)
    assert view["active"] == [] and view["closed"] == [] and all(r["source"] == "guild" for r in view["posted"])
    first = quests.offers(world, content, hero)[0]
    assert quests.refusal(world, content, hero, "accept", first.id) == "", "three System quests do not fill the guild's cap of one"
    session.interact(PLAYER, "quest_accept", None, {"quest": first.id})
    assert quests.refusal(world, content, hero, "accept", quests.offers(world, content, hero)[0].id) == "you already carry 1 quests"
    assert quests.refusal(world, content, hero, "abandon", system_active[0].id) == "that is not one of your active quests"
    assert quests.refusal(world, content, hero, "turn_in", system_active[0].id) == "that is not one of your active quests"


def test_the_journal_and_the_goal_list_mark_a_system_quest_apart_from_a_guild_quest():
    world, content, hero = _board()
    content.system_quests = {"sys": _spec(name="Sys", fail={"deadline_beats": 90}, penalty={"coin": 5})}
    hero.level = 5
    guild_quest = quests.offers(world, content, hero)[0]
    session.interact(PLAYER, "quest_accept", None, {"quest": guild_quest.id})
    quests.offer_for(world, content, hero)
    quests.system_apply(world, content, hero, "accept", _qid(hero, "sys"))
    rows = quests.journal_rows(world, content, hero)
    assert [r["source"] for r in rows] == ["system", "guild"] and rows[0]["penalty_text"] == "Failing costs a fine of 5 coin, at most what you carry."
    assert rows[0]["reward"]["payer"] == "the System" and rows[0]["deposit"] == 0 and rows[0]["limit"]
    lines = quests.goal_lines(world, content, hero)
    by_id = {l["id"]: l for l in lines}
    assert by_id[f"quest:{_qid(hero, 'sys')}"]["tag"] == "System" and "tag" not in by_id[f"quest:{guild_quest.id}"]
    assert by_id[f"quest:{_qid(hero, 'sys')}"]["text"] == "Sys: kill 2 blue slimes (0 of 2)"
    quests.system_apply(world, content, hero, "abandon", _qid(hero, "sys"))
    shown = quests.journal_rows(world, content, hero)
    assert [r["status"] for r in shown if r["source"] == "system"] == ["abandoned"]
    other = _world({"d": _spec(name="D")})
    quests.offer_for(*other[:3])
    quests.system_apply(other[0], other[1], other[2], "decline", _qid(other[2], "d"))
    assert quests.journal_rows(*other[:3]) == [], "a declined offer never began: it is not in the journal"


# --- the menu --------------------------------------------------------------------------------------------------------------------------------------------

def test_the_system_actions_are_on_the_menu_unlisted_and_the_session_answers_through_them():
    world, content, hero = _board()
    content.system_quests = {"opt": _spec(name="Opt"), "no": _spec(name="No")}
    hero.level = 5
    menu = {e["action"]: e for e in agents.player_menu(world, content, hero)}
    for aid in quests.SYSTEM_ACTIONS:
        assert aid in menu and menu[aid]["unlisted"], aid
        assert story.group_of("action", "service", aid) == "system"
    assert set(quests.SYSTEM_ACTIONS) <= quests.UNLISTED
    assert not any(menu[aid]["eligible"] for aid in quests.SYSTEM_ACTIONS), "nothing waits: the rows are on the menu but not eligible (so a computer-run character never weighs them)"
    assert menu["system_quest_accept"]["reason"] == "no System quest is waiting for that"
    quests.offer_for(world, content, hero)
    menu = {e["action"]: e for e in agents.player_menu(world, content, hero)}
    assert menu["system_quest_accept"]["eligible"] and menu["system_quest_decline"]["eligible"] and not menu["system_quest_abandon"]["eligible"]
    session.interact(PLAYER, "system_quest_accept", None, {"quest": _qid(hero, "opt")})
    assert world.adv_quests[_qid(hero, "opt")].status == "active"
    out = session.interact(PLAYER, "system_quest_decline", None, {"quest": _qid(hero, "no")})
    assert world.adv_quests[_qid(hero, "no")].status == "declined"
    assert any("declined a System quest" in e["text"] and e["text"] == "Tess declined a System quest: No." and e["action"] == "system_quest_decline" for e in out["events"])
    with pytest.raises(ValueError, match="no System quest is waiting for that"):   # (nothing waits now: the row is not eligible)
        session.interact(PLAYER, "system_quest_accept", None, {"quest": _qid(hero, "no")})
    assert quests.system_refusal(world, content, hero, "accept", "system:nothing:x:0") == "that is not a System quest of yours"
    assert quests.system_refusal(world, content, hero, "accept", _qid(hero, "no")) == "there is nothing there to accept"
    out = session.interact(PLAYER, "system_quest_abandon", None, {"quest": _qid(hero, "opt")})
    assert world.adv_quests[_qid(hero, "opt")].status == "abandoned"


def test_the_player_view_carries_the_notice_and_a_mandatory_quest_is_acknowledged_through_the_menu():
    world, content, hero = _board()
    content.system_quests = {"must": _spec(name="Must", mandatory=True)}
    hero.level = 5
    assert session.player_view(PLAYER)["system_quest"] is None
    quests.offer_for(world, content, hero)
    note = session.player_view(PLAYER)["system_quest"]
    assert note["name"] == "Must" and note["kind"] == "assigned" and note["mandatory"] and note["waiting"] == 1
    with pytest.raises(ValueError, match="does not let you give that up"):
        session.interact(PLAYER, "system_quest_abandon", None, {"quest": note["id"]})
    out = session.interact(PLAYER, "system_quest_seen", None, {"quest": note["id"]})
    assert session.player_view(PLAYER)["system_quest"] is None and world.adv_quests[note["id"]].status == "active"
    assert not any(e["action"] == "system_quest_seen" for e in out["events"]), "reading a notice is not a log line"


def test_the_story_lines_are_in_the_system_group():
    assert story.group_of("system_quest") == "system" and story.group_of("quest") == "people"


# --- words and the page ----------------------------------------------------------------------------------------------------------------------------------

def test_the_system_quests_say_attack_never_blow():
    content = load_content(CONTENT_DIR)
    words = " ".join(a.get("help", "") + a.get("verb", "") + a.get("label", "") for k, a in content.actions.items() if k.startswith("system_quest")).lower()
    assert "blow" not in words
    header = (CONTENT_DIR / "quests.yaml").read_text(encoding="utf-8").lower().replace("blows", "")
    assert "blow" not in header


def test_the_page_has_the_system_notice_and_marks_a_system_quest_in_the_journal():
    html = (PLAYER_DIR / "index.html").read_text(encoding="utf-8")
    notice = (PLAYER_DIR / "screen_systemquest.js").read_text(encoding="utf-8")
    journal = (PLAYER_DIR / "screen_journal.js").read_text(encoding="utf-8")
    shell = (PLAYER_DIR / "shell.js").read_text(encoding="utf-8")
    assert 'id="sysQuestDialog"' in html and "/play/screen_systemquest.js" in html and html.index("screen_levelup.js") < html.index("screen_systemquest.js")
    assert "state.system_quest" in notice and "system_quest_accept" in notice and "system_quest_decline" in notice and "Acknowledge" in notice
    assert "'cancel'" in notice and "preventDefault" in notice, "Esc does not answer for the player"
    assert "sysQuestDialog" in (PLAYER_DIR / "screen_levelup.js").read_text(encoding="utf-8"), "a level-up waits for the System notice"
    assert "WG.tag('System', 'sys')" in journal and "system_quest_abandon" in journal and "q.mandatory" in journal
    assert "s.goal.tag === 'System'" in shell


# --- T38b: the quest-complete and quest-failed notices ---------------------------------------------------------------------------------------------------

def _done(world, content, hero, tid="first_blood"):
    """Accept `tid` and play it to its end (two slimes), paying through a patched xp queue so a test can read what was paid."""
    quest = _accept(world, content, hero, tid)
    quests.on_kills(world, content, hero, ["blue_slime"] * 2)
    return quest


def test_a_completed_system_quest_waits_to_be_read_and_the_notice_says_what_it_paid(monkeypatch):
    from worldgod import cycle
    monkeypatch.setattr(cycle, "queue_xp", lambda *a, **k: None)
    world, content, hero = _world()
    quest = _done(world, content, hero)
    assert (quest.status, quest.seen) == ("done", False)
    note = quests.notice(world, content, hero)
    assert note["kind"] == "complete" and note["name"] == "First Blood" and note["waiting"] == 1
    assert note["reward"]["words"] == ["30 coin", "20 experience", "2 iron"] and note["handed"] == []
    assert [g["done"] for g in note["goals"]] == [True]
    assert quest.id in {q.id for q in quests.mine(world, hero, source="system")}, "it stays in the player's rows until it is read"
    assert quests.system_refusal(world, content, hero, "seen", quest.id) == ""
    assert quests.system_apply(world, content, hero, "seen", quest.id) == ""
    assert quest.seen and quests.notice(world, content, hero) is None
    assert quests.system_refusal(world, content, hero, "seen", quest.id) == "there is nothing there to acknowledge", "it is read once"
    assert quest.status == "done" and hero.wealth >= 30, "reading it moves nothing: the pay was at completion"


def test_a_delivery_notice_says_what_was_handed_over(monkeypatch):
    from worldgod import cycle
    monkeypatch.setattr(cycle, "queue_xp", lambda *a, **k: None)
    world, content, hero = _world({"hand": _spec(name="Hand", goals=[{"kind": "deliver", "item": "iron", "need": 5}], reward={"coin": 9})})
    hero.inventory = {"iron": 7.0}
    quest = _accept(world, content, hero, "hand")
    quests.sweep(world, content, world.cycle + 1)
    assert quest.status == "done"
    note = quests.notice(world, content, hero)
    assert note["kind"] == "complete" and note["handed"] == ["5 iron"] and hero.inventory == {"iron": 2.0}


def test_a_completion_notice_survives_a_save_and_a_load(tmp_path, monkeypatch):
    from worldgod import cycle
    monkeypatch.setattr(cycle, "queue_xp", lambda *a, **k: None)
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = _world()
    _done(world, content, hero)
    before = quests.notice(world, content, hero)
    saves.save(world, "sys-done")
    loaded = saves.load("sys-done", content)
    hero2 = loaded.world.npcs[hero.id]
    assert quests.notice(loaded.world, loaded.world.content, hero2) == before
    assert loaded.world.adv_quests[_qid(hero)].seen is False
    quests.system_apply(loaded.world, loaded.world.content, hero2, "seen", before["id"])
    assert quests.notice(loaded.world, loaded.world.content, hero2) is None


def test_notices_queue_in_the_order_they_happened_offers_behind_and_ahead_of_a_completion(monkeypatch):
    from worldgod import cycle
    monkeypatch.setattr(cycle, "queue_xp", lambda *a, **k: None)
    world, content, hero = _world({"a": _spec(name="A"), "b": _spec(name="B", mandatory=True)})
    world.cycle = 10
    quests.offer_for(world, content, hero)   # A is offered at beat 10 and B is assigned at beat 10 (mandatory)
    quest_a = world.adv_quests[_qid(hero, "a")]
    quest_b = world.adv_quests[_qid(hero, "b")]
    quests.system_apply(world, content, hero, "accept", quest_a.id)
    world.cycle = 20
    quests.on_kills(world, content, hero, ["blue_slime"] * 2)
    assert quest_a.status == "done" and quest_b.status == "done"
    content.system_quests["c"] = _spec(name="C")
    world.cycle = 15
    quests.offer_for(world, content, hero)   # C is offered at beat 15: before A and B closed at 20, after nothing else
    order = []
    while (note := quests.notice(world, content, hero)):
        order.append((note["name"], note["kind"], note["waiting"]))
        quests.system_apply(world, content, hero, "decline" if note["kind"] == "offer" else "seen", note["id"])
    assert [(n, k) for n, k, _ in order] == [("C", "offer"), ("A", "complete"), ("B", "complete")]
    assert [w for *_, w in order] == [3, 2, 1]


def test_a_quest_assigned_and_still_unread_queues_with_the_rest_in_order(monkeypatch):
    world, content, hero = _world({"a": _spec(name="A"), "m": _spec(name="M", mandatory=True)})
    world.cycle = 5
    quests.offer_for(world, content, hero)
    world.adv_quests[_qid(hero, "a")].posted = 8   # (the offer came later than the assignment)
    first = quests.notice(world, content, hero)
    assert (first["name"], first["kind"], first["waiting"]) == ("M", "assigned", 2)
    quests.system_apply(world, content, hero, "seen", first["id"])
    assert quests.notice(world, content, hero)["name"] == "A"


def test_a_failure_notice_carries_the_reason_and_the_fine_paid():
    world, content, hero = _world({"late": _spec(name="Late", fail={"deadline_beats": 30}, penalty={"coin": 10})})
    hero.wealth = 4.0
    world.coin_minted += 4.0
    quest = _accept(world, content, hero, "late")
    quests.sweep(world, content, quest.deadline)
    assert (quest.status, quest.seen) == ("failed", False)
    note = quests.notice(world, content, hero)
    assert note["kind"] == "failed" and note["why"] == "The time ran out" and note["fine_paid"] == 4.0, "the fine is what was taken, not what was asked"
    quests.system_apply(world, content, hero, "seen", quest.id)
    assert quests.notice(world, content, hero) is None


def test_a_wipe_failure_notice_says_so_and_a_quest_with_no_fine_says_zero():
    world, content, hero = _world({"w": _spec(name="W", fail={"condition": "wiped"}, penalty={"coin": 10}), "n": _spec(name="N", fail={"deadline_beats": 5})})
    hero.wealth = 50.0
    world.coin_minted += 50.0
    quests.offer_for(world, content, hero)
    quest_w = _accept(world, content, hero, "w")
    quest_n = _accept(world, content, hero, "n")
    quests.on_wiped(world, content, hero)
    quests.sweep(world, content, quest_n.deadline)
    notes = {}
    while (note := quests.notice(world, content, hero)):
        notes[note["name"]] = note
        quests.system_apply(world, content, hero, "seen", note["id"])
    assert notes["W"]["why"] == "Your party was wiped out" and notes["W"]["fine_paid"] == 10.0
    assert notes["N"]["why"] == "The time ran out" and notes["N"]["fine_paid"] == 0.0 and quest_w.status == "failed"


def test_giving_up_and_a_fallen_character_make_no_failure_notice():
    world, content, hero = _world({"opt": _spec(penalty={"coin": 10})})
    hero.wealth = 25.0
    world.coin_minted += 25.0
    quest = _accept(world, content, hero, "opt")
    quests.system_apply(world, content, hero, "abandon", quest.id)
    assert quest.status == "abandoned" and quest.seen and quests.notice(world, content, hero) is None, "the player chose it: nothing to read"
    world2, content2, hero2 = _world({"f": _spec(name="F", penalty={"coin": 10})})
    quest2 = _accept(world2, content2, hero2, "f")
    del world2.npcs[hero2.id]
    quests.sweep(world2, content2, world2.cycle + 1)
    assert quest2.status == "failed" and quest2.seen, "no one is there to read it"


def test_a_computer_person_gets_no_notice_and_a_world_with_no_player_is_unchanged(monkeypatch):
    from worldgod import cycle
    monkeypatch.setattr(cycle, "queue_xp", lambda *a, **k: None)
    world, content, hero = _world()
    quest = _done(world, content, hero)
    hero.controlled_by = ""
    assert quests.notice(world, content, hero) is None, "(a notice is for a player: a computer-run person never reads one)"
    hero.controlled_by = "player"
    assert quests.notice(world, content, hero) is not None and quest.seen is False
    plain, pcontent, phero = _world()
    del plain.npcs[phero.id]
    ledger, events = _ledger(plain), len(plain.events)
    quests.sweep(plain, pcontent, plain.cycle + 1)
    assert plain.adv_quests == {} and _ledger(plain) == ledger and len(plain.events) == events


def test_the_seen_action_is_eligible_only_while_a_notice_is_waiting_and_is_not_a_log_line(monkeypatch):
    from worldgod import cycle
    monkeypatch.setattr(cycle, "queue_xp", lambda *a, **k: None)
    world, content, hero = _board()
    content.system_quests = {"must": _spec(name="Must", mandatory=True)}
    hero.level = 5
    menu = {e["action"]: e for e in agents.player_menu(world, content, hero)}
    assert menu["system_quest_seen"]["unlisted"] and not menu["system_quest_seen"]["eligible"]
    quests.offer_for(world, content, hero)
    menu = {e["action"]: e for e in agents.player_menu(world, content, hero)}
    assert menu["system_quest_seen"]["eligible"], "an assignment is read through it"
    note = session.player_view(PLAYER)["system_quest"]
    session.interact(PLAYER, "system_quest_seen", None, {"quest": note["id"]})
    menu = {e["action"]: e for e in agents.player_menu(world, content, hero)}
    assert not menu["system_quest_seen"]["eligible"]
    quests.on_kills(world, content, hero, ["blue_slime"] * 2)
    menu = {e["action"]: e for e in agents.player_menu(world, content, hero)}
    assert menu["system_quest_seen"]["eligible"], "a completion is read through it"
    note = session.player_view(PLAYER)["system_quest"]
    assert note["kind"] == "complete"
    before = len(world.events)
    out = session.interact(PLAYER, "system_quest_seen", None, {"quest": note["id"]})
    assert session.player_view(PLAYER)["system_quest"] is None
    assert not any(e["action"] == "system_quest_seen" for e in out["events"]) and not [e for e in world.events[before:] if e.kind == "system_quest"]
    with pytest.raises(ValueError, match="no System quest is waiting"):
        session.interact(PLAYER, "system_quest_seen", None, {"quest": note["id"]})


def test_the_log_says_the_system_gave_a_mandatory_quest_and_the_player_accepted_an_optional_one():
    world, content, hero = _world({"opt": _spec(name="Opt"), "must": _spec(name="Must", mandatory=True)})
    quests.offer_for(world, content, hero)
    texts = _told(world, hero)
    assert "The System gave Tess a quest: Must, kill 2 blue slimes." in texts and not any("accepted a System quest: Must" in t for t in texts)
    assert quests.system_apply(world, content, hero, "accept", _qid(hero, "opt")).startswith("Tess accepted a System quest: Opt")
    assert not any(" in Capital" in t for t in texts)


def test_the_page_reads_the_ended_notices_and_a_level_up_waits_for_them():
    notice = (PLAYER_DIR / "screen_systemquest.js").read_text(encoding="utf-8")
    levelup = (PLAYER_DIR / "screen_levelup.js").read_text(encoding="utf-8")
    journal = (PLAYER_DIR / "screen_journal.js").read_text(encoding="utf-8")
    assert "Quest complete" in notice and "Quest failed" in notice and "Rewards received" in notice and "Handed over" in notice and "system_quest_seen" in notice and "Continue" in notice
    assert "WG.state.system_quest" in levelup, "the quest's window first, then the level"
    assert "q.seen" in journal
