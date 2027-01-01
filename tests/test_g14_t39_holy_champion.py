"""G14 T39: the first real System quest, Holy Champion (content/quests.yaml `system:`, quests.py). A character who owns a blessed weapon (gear.yaml `relics`) is offered it: travel to a temple of the
goddess who made the weapon and perform the Sacred Rite, which opens her trial (T42); passing it swears them (sacred.swear), which opens the Sacred Armsman. The framework pieces it brought: the `holds_relic` and `unsworn` triggers, the binding
of a quest to the thing that triggered it (and the words filled in from it), the `perform` goal, the `lost_relic` failure, the `swear` reward, and the Sacred Rite action."""
import copy
from pathlib import Path

import pytest

from test_g14_t31_trade import _stage, _trade
from test_g14_t37_quests import _ledger, _plain_world
from test_sign_on_flow import PLAYER, _fresh
from worldgod import agents, gear, locations, quests, sacred, saves, session, trade
from worldgod.content import load_content

PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"

def _words(content, relic="lumenveil", goddess="Halvetia", temple=""):
    """The offer's text as the content's template reads, filled with the relic's name, the goddess and the temple (so a test does not pin the wording, which is content)."""
    text = content.system_quests["holy_champion"]["text"]
    return text.replace("{item}", gear.relics(content)[relic]["name"]).replace("{goddess}", goddess).replace("{temple}", temple)



def _give(world, content, hero, relic="lumenveil"):
    gear.give_relic(world, content, hero.id, relic)
    return next(g for g in world.gear.values() if g.relic == relic)


def _offered(world, content, hero, relic="lumenveil"):
    piece = _give(world, content, hero, relic)
    quests.offer_for(world, content, hero)
    return piece, next(q for q in world.adv_quests.values() if q.template == "holy_champion" and q.bound["relic"] == relic)


def _accepted(world, content, hero, relic="lumenveil"):
    piece, quest = _offered(world, content, hero, relic)
    quests.system_apply(world, content, hero, "accept", quest.id)
    return piece, quest


def _at_temple(world, content, hero, temple_id):
    place = world.places[world.temples[temple_id].place]
    locations.put(world, hero, place.site, place.id)
    hero.shift = None
    return place


def _entry(hero, action="sacred_rite"):
    world, content = session.current()
    return [e for e in agents.player_menu(world, content, hero) if e["action"] == action]


@pytest.fixture(autouse=True)
def _the_trial_is_passed(monkeypatch):
    """These tests are about the quest and the rite: the goddess's trial (trials.py, test_trials.py) is passed at once, as the rite opens it."""
    from worldgod import trials
    monkeypatch.setattr(trials, "begin", lambda world, content, person, purpose, goddess_id, n, **extra: quests.on_trial(world, content, person, purpose, goddess_id, True, n))


@pytest.fixture
def played():
    """A player's character in the session (the page's own calls reach it), at the capital."""
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


# --- the content ---------------------------------------------------------------------------------------------------------------------------------------------

def test_the_shipped_quest_is_valid_and_is_the_only_system_quest():
    content = load_content(CONTENT_DIR)
    assert quests.problems(content) == []
    assert set(content.system_quests) == {"holy_champion", "elemental_avatar"}   # (the Elemental Avatar: test_elemental_avatar.py)
    spec = content.system_quests["holy_champion"]
    assert spec["name"] == "Holy Champion" and spec["reward"] == {"swear": True} and spec["fail"] == {"condition": "lost_relic"} and not spec.get("mandatory") and "deadline_beats" not in spec["fail"]
    assert {"holds_relic": True} in spec["when"] and {"unsworn": True} in spec["when"]
    assert spec["goals"] == [{"kind": "perform", "action": "sacred_rite", "at": "temple_of_bound_goddess", "need": 1}, {"kind": "trial", "need": 1}]
    assert "sacred_rite" in content.actions and content.actions["sacred_rite"]["player_venue"] == ["temple", "shrine"]


def _bad(**over):
    content = load_content(CONTENT_DIR)
    spec = copy.deepcopy(content.system_quests["holy_champion"])
    spec.update(over)
    content.system_quests = {"holy": spec}
    return " | ".join(quests.problems(content))


def test_the_content_check_names_what_is_wrong_with_a_bound_quest():
    assert "which is not one of {item}, {goddess}, {temple}" in _bad(text="Take {weapon} to {goddess}.")
    assert "nothing binds this quest" in _bad(when=[{"level_at_least": 1}], goals=[{"kind": "kill", "line": "blue_slime", "need": 1}], reward={"coin": 5}, fail={}, text="Go to {temple}.")
    assert "needs a trigger that binds" in _bad(when=[{"level_at_least": 1}], text="Plain.")   # perform at a bound temple, swear, lost_relic: each needs it
    assert "reward swear needs a trigger that binds" in _bad(when=[{"level_at_least": 1}], text="Plain.", goals=[{"kind": "kill", "line": "blue_slime", "need": 1}], fail={})
    assert "lost_relic needs a trigger that binds" in _bad(when=[{"level_at_least": 1}], text="Plain.", goals=[{"kind": "kill", "line": "blue_slime", "need": 1}], reward={"coin": 5})
    assert "needs true (any relic) or the id of a relic" in _bad(when=[{"holds_relic": "excalibur"}, {"unsworn": True}])
    assert "at most one trigger can bind it" in _bad(when=[{"holds_relic": "lumenveil"}, {"holds_relic": "riftbrand"}])
    assert "a perform goal names an action that exists" in _bad(goals=[{"kind": "perform", "action": "no_such_action", "at": "temple_of_bound_goddess", "need": 1}])
    assert "a perform goal's `at` must be one of" in _bad(goals=[{"kind": "perform", "action": "sacred_rite", "at": "the_moon", "need": 1}])
    assert "reward swear needs true" in _bad(reward={"swear": 3})
    assert "the failure condition 'lost_everything' must be one of" in _bad(fail={"condition": "lost_everything"})
    assert "is not one of kill, clear, deliver, reach" in _guild_perform()


def _guild_perform():
    content = load_content(CONTENT_DIR)
    content.quests["slime_cull"]["goals"] = [{"kind": "perform", "action": "pray", "at": "temple_of_bound_goddess", "need": 1}]
    return " | ".join(quests.problems(content))


def test_a_relic_of_a_goddess_who_cannot_be_sworn_to_is_a_content_problem():
    content = load_content(CONTENT_DIR)
    content.gear["relics"]["lumenveil"]["goddess"] = "nobody"
    assert "not a goddess that can be sworn to" in " | ".join(quests.problems(content))


# --- the trigger: a relic is held -----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("relic,goddess,name", [("lumenveil", "order", "Halvetia"), ("riftbrand", "chaos", "Nyxara")])
def test_a_relic_given_by_the_admin_starts_the_quest_for_that_relic(played, relic, goddess, name):
    world, content, hero = played
    assert quests.offer_for(world, content, hero) == 0, "nothing is held: nothing is offered"
    out = session.admin_give_relic(PLAYER, relic)
    assert out["item"]
    run = session.player_view(PLAYER)
    quests.offer_for(world, content, hero)   # (the beat's sweep does this: one beat of the world)
    note = quests.notice(world, content, hero)
    assert note["kind"] == "offer" and note["name"] == "Holy Champion" and not note["mandatory"] and note["limit"] == ""
    quest = world.adv_quests[note["id"]]
    assert quest.bound["relic"] == relic and quest.bound["piece"] == out["item"] and quest.bound["goddess"] == goddess and quest.bound["goddess_name"] == name
    assert note["text"] == _words(content, relic, name, quest.bound["temple"]) and gear.relics(content)[relic]["name"] in note["text"] and name in note["text"]
    assert note["goals"][0]["text"] == f"Perform the Sacred Rite at a temple of {name}" and note["reward"]["words"] == [f"Sworn to {name}", "Sacred Armsman opens in Reclass"]
    assert note["condition_text"] == f"Fails if you no longer hold {gear.relics(content)[relic]['name']}." and note["penalty_text"] == ""
    assert run["started"]


def test_every_relic_binds_the_quest_to_its_own_goddess_and_the_rite_is_hers_alone():
    """T43: all of the blessed weapons, one after another: given, the offer names the goddess who blessed it, and the rite is refused at a temple of the other goddess and heard at a temple of hers."""
    world, content, hero = _plain_world()
    relics = gear.relics(content)
    assert len(relics) == 28
    temples = {side: next(t for t in sorted(world.temples.values(), key=lambda t: t.id) if t.goddess == side and t.place) for side in ("order", "chaos")}
    for rid, spec in sorted(relics.items()):
        world.adv_quests.clear()
        for item in [g for g in world.gear.values() if getattr(g, "relic", "")]:
            del world.gear[item.id]
        piece, quest = _offered(world, content, hero, rid)
        goddess = quests._goddess_name(world, spec["goddess"])
        other = "chaos" if spec["goddess"] == "order" else "order"
        assert goddess == world.goddesses[spec["goddess"]].name.split(",")[0]
        assert quest.bound["relic"] == rid and quest.bound["goddess"] == spec["goddess"] and quest.bound["goddess_name"] == goddess, rid
        assert spec["name"] in quest.bound["text"] and goddess in quest.bound["text"] and quests._goddess_name(world, other) not in quest.bound["text"], rid
        quests.system_apply(world, content, hero, "accept", quest.id)
        _at_temple(world, content, hero, temples[other].id)
        assert quests.rite_refusal(world, content, hero) == f"this temple is not {goddess}'s: the rite is performed at a temple of {goddess}", rid
        _at_temple(world, content, hero, temples[spec["goddess"]].id)
        assert quests.rite_refusal(world, content, hero) == "", rid
    assert sum(1 for r in relics.values() if r["goddess"] == "order") == sum(1 for r in relics.values() if r["goddess"] == "chaos") == 14


def test_the_reward_names_the_class_the_oath_unlocks_from_the_content(played):
    """The second reward line comes from the class sacred.swear opens (sacred.CLASS_ID), named by the content, and is stored with the quest."""
    from worldgod import sacred
    from worldgod.progression import class_label
    world, content, hero = played
    session.admin_give_relic(PLAYER, "lumenveil")
    quests.offer_for(world, content, hero)
    quest = world.adv_quests[quests.notice(world, content, hero)["id"]]
    assert quest.bound["class_name"] == class_label(sacred.CLASS_ID) == "Sacred Armsman"
    quest.bound["class_name"] = "Warden of Dawn"
    assert quests.row(world, content, hero, quest)["reward"]["words"] == ["Sworn to Halvetia", "Warden of Dawn opens in Reclass"]
    del quest.bound["class_name"]   # a quest bound before the class was named: the oath alone
    assert quests.row(world, content, hero, quest)["reward"]["words"] == ["Sworn to Halvetia"]


def test_a_beat_of_the_world_gives_it_and_it_is_given_once_for_each_relic_apart(played):
    world, content, hero = played
    _give(world, content, hero, "lumenveil")
    quests.sweep(world, content, world.cycle + 1)
    assert [q.bound["relic"] for q in world.adv_quests.values()] == ["lumenveil"]
    quests.sweep(world, content, world.cycle + 2)
    assert len(world.adv_quests) == 1, "once, while it waits"
    _give(world, content, hero, "riftbrand")   # a second relic starts its own
    quests.sweep(world, content, world.cycle + 3)
    assert sorted(q.bound["relic"] for q in world.adv_quests.values()) == ["lumenveil", "riftbrand"]
    assert len({q.id for q in world.adv_quests.values()}) == 2
    queue = []
    while (note := quests.notice(world, content, hero)):
        queue.append((note["kind"], world.adv_quests[note["id"]].bound["relic"], note["waiting"]))
        quests.system_apply(world, content, hero, "decline", note["id"])
    assert queue == [("offer", "lumenveil", 2), ("offer", "riftbrand", 1)]
    quests.sweep(world, content, world.cycle + 9)
    assert len(world.adv_quests) == 2, "a declined one never comes again, for that relic"


def test_a_worn_stowed_or_crafter_held_relic_all_count_as_held():
    world, content, hero = _plain_world()
    piece = _give(world, content, hero)
    piece.stowed = False
    assert quests.offer_for(world, content, hero) == 1
    world2, content2, hero2 = _plain_world()
    piece2 = _give(world2, content2, hero2)
    piece2.custody, piece2.job = "somebody", "enchant"
    assert quests.offer_for(world2, content2, hero2) == 1, "(it is still theirs while a crafter has it)"


def test_a_character_who_is_already_sworn_is_not_offered_it_again_even_with_a_second_relic():
    world, content, hero = _plain_world()
    _give(world, content, hero, "lumenveil")
    sacred.swear(world, content, hero, "order")
    assert hero.sworn == "order"
    assert quests.offer_for(world, content, hero) == 0
    _give(world, content, hero, "riftbrand")
    assert quests.offer_for(world, content, hero) == 0 and world.adv_quests == {}


def test_nothing_is_offered_to_a_computer_person_or_a_world_with_no_player():
    world, content, hero = _plain_world()
    _give(world, content, hero)
    hero.controlled_by = ""
    ledger, events = _ledger(world), len(world.events)
    quests.sweep(world, content, world.cycle + 1)
    assert world.adv_quests == {} and _ledger(world) == ledger and len(world.events) == events
    assert quests.notice(world, content, hero) is None and quests.rite_wanted(world, hero) is False
    assert "sacred_rite" not in agents.available_actions(hero, world, content)


# --- the text is filled when it is offered, and kept ---------------------------------------------------------------------------------------------------------------------

def test_the_text_is_filled_from_the_binding_and_never_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = _plain_world()
    piece, quest = _offered(world, content, hero)
    text = _words(content, "lumenveil", "Halvetia", quest.bound["temple"])   # (what the template filled with the bound words says, read before the content moves on)
    assert quest.bound["text"] == text and quest.bound["item"] == "Lumenveil" and quest.bound["temple"] == "The Quiet Chapel of Geandon in Capital"
    assert "{" not in text and "Lumenveil" in text and "Halvetia" in text, "every word of the template was filled"
    before = quests.notice(world, content, hero)
    assert before["text"] == text
    content.gear["relics"]["lumenveil"]["name"] = "Something Else"   # (content moves on; the quest does not)
    content.system_quests["holy_champion"]["text"] = "A different text for {item}."
    assert quests.notice(world, content, hero)["text"] == text
    saves.save(world, "t39-round")
    loaded = saves.load("t39-round", None)
    hero2 = loaded.world.npcs[hero.id]
    again = quests.notice(loaded.world, loaded.world.content, hero2)
    assert again == before and loaded.world.adv_quests[quest.id].bound == quest.bound


def test_the_nearest_temple_is_the_nearest_of_hers_by_the_road():
    world, content, hero = _plain_world()
    _give(world, content, hero, "riftbrand")
    quests.offer_for(world, content, hero)
    chaos = next(q for q in world.adv_quests.values())
    from worldgod import travel
    beats = {tid: travel.travel_beats(world, content, hero.zone, world.sites[world.places[t.place].site].zone) for tid, t in world.temples.items() if t.goddess == "chaos"}
    assert set(beats) == {"marrow_shrine", "thornpass_shrine"} and beats["marrow_shrine"] != beats["thornpass_shrine"]
    nearest = min(beats, key=beats.get)
    assert chaos.bound["temple"] == {"marrow_shrine": "The Dealum Shrine", "thornpass_shrine": "Saixar Shrine in Thornpass"}[nearest], "(a lone shrine is called by its own name)"


# --- accepting and declining --------------------------------------------------------------------------------------------------------------------------------------------

def test_accepting_makes_it_active_with_no_clock_and_declining_is_final():
    world, content, hero = _plain_world()
    piece, quest = _offered(world, content, hero)
    assert quests.system_refusal(world, content, hero, "decline", quest.id) == "" and quests.system_refusal(world, content, hero, "accept", quest.id) == ""
    world.cycle = 40
    log = quests.system_apply(world, content, hero, "accept", quest.id)
    assert (quest.status, quest.deadline, quest.accepted) == ("active", -1, 40)
    assert log == "Tess accepted a System quest: Holy Champion, perform the Sacred Rite at a temple of Halvetia; pass Halvetia's trial."
    for beat in range(41, 60):
        quests.sweep(world, content, beat)
    assert quest.status == "active", "no deadline: it waits for as long as the weapon is theirs"
    world2, content2, hero2 = _plain_world()
    _, other = _offered(world2, content2, hero2)
    assert quests.system_apply(world2, content2, hero2, "decline", other.id) == "Tess declined a System quest: Holy Champion."
    quests.sweep(world2, content2, 99)
    assert other.status == "declined" and len(world2.adv_quests) == 1 and quests.notice(world2, content2, hero2) is None


# --- the Sacred Rite -------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_rite_is_not_on_anyones_menu_without_the_quest(played):
    world, content, hero = played
    assert "sacred_rite" not in agents.available_actions(hero, world, content)
    assert _entry(hero) == []
    _at_temple(world, content, hero, "capital_shrine")
    assert _entry(hero) == [], "not even at a temple"
    _give(world, content, hero)
    quests.offer_for(world, content, hero)
    assert _entry(hero) == [], "an offer not yet accepted is no quest"


def test_the_rite_is_refused_at_the_wrong_goddesss_temple_and_away_from_a_temple(played):
    world, content, hero = played
    _, quest = _accepted(world, content, hero)
    place = world.places[hero.place]
    locations.put(world, hero, place.site, place.id)
    [row] = _entry(hero)
    assert not row["eligible"] and row["reason"] == "the rite is performed at a temple of Halvetia" or row["reason"].startswith("you need to be at the temple")
    _at_temple(world, content, hero, "thornpass_shrine")   # a temple of Nyxara
    [row] = _entry(hero)
    assert not row["eligible"] and row["reason"] == "this temple is not Halvetia's: the rite is performed at a temple of Halvetia"
    with pytest.raises(ValueError, match="not Halvetia's"):
        session.queue_action(PLAYER, "sacred_rite", None)
    _at_temple(world, content, hero, "capital_shrine")
    [row] = _entry(hero)
    assert row["eligible"] and row["time"]["kind"] == "timed" and row["time"]["beats"] == 10 and row["where"] == "temple" and row["group"] == "service"
    assert quest.status == "active"


def test_the_rite_is_only_for_a_player_and_not_while_busy(played):
    world, content, hero = played
    _accepted(world, content, hero)
    _at_temple(world, content, hero, "capital_shrine")
    assert quests.rite_refusal(world, content, hero) == ""
    hero.shift = {"kind": "pray", "until": world.cycle + 5, "label": "x"}
    assert quests.rite_refusal(world, content, hero) == "you are busy"
    hero.shift = None
    hero.controlled_by = ""
    assert quests.rite_refusal(world, content, hero) == "only a player's character can perform the Sacred Rite"


def test_the_rite_is_done_at_a_lone_shrine_of_her_own_too(played):
    world, content, hero = played
    # (a quest for the Chaos blade, at the Dealum shrine: a lone place of kind shrine)
    _accepted(world, content, hero, "riftbrand")
    place = _at_temple(world, content, hero, "marrow_shrine")
    assert place.kind == "shrine" and quests.rite_refusal(world, content, hero) == ""
    [row] = _entry(hero)
    assert row["eligible"], row["reason"]


def test_performing_the_rite_takes_an_hour_and_completes_the_quest_and_swears(played):
    world, content, hero = played
    piece, quest = _accepted(world, content, hero)
    place = _at_temple(world, content, hero, "capital_shrine")
    start = world.cycle
    out = session.skip(PLAYER, choose={"action": "sacred_rite", "target": None})
    assert world.cycle >= start + 10, "an hour is ten beats"
    for _ in range(40):
        if hero.shift is None:
            break
        session.skip(PLAYER)
    assert quest.status == "done" and [g["have"] for g in quest.goals] == [1, 1]
    assert (hero.sworn, hero.sworn_to, hero.faith) == ("order", "order", "order") and "sacred_armsman" in sacred.unlocked(hero)
    texts = [e.text for e in world.events if e.actor == hero.id]
    assert any(t.startswith("Tess finishes the Sacred Rite at ") for t in texts) and any(t.startswith("System quest complete: Holy Champion. Reward: Sworn to Halvetia, Sacred Armsman opens in Reclass.") for t in texts)
    note = quests.notice(world, content, hero)
    assert note["kind"] == "complete" and note["lines"] == ["You are sworn to Halvetia, Goddess of Order. The Sacred Armsman is open to you in Reclass."]
    assert note["reward"]["words"] == ["Sworn to Halvetia", "Sacred Armsman opens in Reclass"] and note["handed"] == []
    assert place.kind == "temple"


def test_completion_calls_swear_and_shows_what_it_says(monkeypatch):
    called = []
    monkeypatch.setattr(sacred, "swear", lambda world, content, person, goddess: called.append((person.id, goddess)) or "A line from the goddess.")
    world, content, hero = _plain_world()
    _accepted(world, content, hero)
    _at_temple(world, content, hero, "capital_shrine")
    from worldgod import activities
    activities.finish(world, content, hero, {"kind": "sacred_rite", "until": world.cycle, "at": hero.place}, world.cycle)
    assert called == [(hero.id, "order")]
    note = quests.notice(world, content, hero)
    assert note["kind"] == "complete" and note["lines"] == ["A line from the goddess."]
    assert "A line from the goddess." in [e.text for e in world.events if e.kind == "system_quest"][-1]
    assert not getattr(hero, "sworn", ""), "(the real oath is the stub's: nothing was set)"


def test_the_rite_done_at_the_wrong_temple_counts_for_nothing():
    world, content, hero = _plain_world()
    _, quest = _accepted(world, content, hero)
    _at_temple(world, content, hero, "thornpass_shrine")
    from worldgod import activities
    activities.finish(world, content, hero, {"kind": "sacred_rite", "until": world.cycle, "at": hero.place}, world.cycle)
    assert quest.status == "active" and quest.goals[0]["have"] == 0 and not getattr(hero, "sworn", "")


def test_a_second_quest_that_finishes_after_the_oath_does_not_swear_again():
    world, content, hero = _plain_world()
    _, lum = _accepted(world, content, hero, "lumenveil")
    _, rift = _accepted(world, content, hero, "riftbrand")
    _at_temple(world, content, hero, "capital_shrine")
    from worldgod import activities
    activities.finish(world, content, hero, {"kind": "sacred_rite", "until": world.cycle, "at": hero.place}, world.cycle)
    assert lum.status == "done" and hero.sworn == "order" and rift.status == "active"
    _at_temple(world, content, hero, "thornpass_shrine")
    activities.finish(world, content, hero, {"kind": "sacred_rite", "until": world.cycle, "at": hero.place}, world.cycle)
    assert rift.status == "done" and hero.sworn == "order" and hero.sworn_to == "order", "one oath: re-swearing is for later"
    assert quests.notice(world, content, hero)["kind"] == "complete"
    quests.system_apply(world, content, hero, "seen", lum.id)
    assert quests.notice(world, content, hero)["lines"] == ["You are already sworn to Halvetia, Goddess of Order."]


def test_the_goal_line_points_at_the_next_step():
    world, content, hero = _plain_world()
    _accepted(world, content, hero)
    [line] = quests.goal_lines(world, content, hero)
    assert line["text"] == "Holy Champion: perform the Sacred Rite at a temple of Halvetia (0 of 1)" and line["tag"] == "System"
    assert line["step"]["kind"] == "move" and "Perform the Sacred Rite" in line["step"]["label"]   # (the capital's own temple is another place of the city)
    _at_temple(world, content, hero, "capital_shrine")
    assert quests.goal_lines(world, content, hero)[0]["step"]["kind"] == "action" and quests.goal_lines(world, content, hero)[0]["step"]["action"] == "sacred_rite"


# --- losing the weapon fails the quest -----------------------------------------------------------------------------------------------------------------------------------

def _failed(world, content, hero, quest, ledger=None):
    assert quest.status == "failed", quest.status
    assert quest.note == "you no longer hold Lumenveil"
    note = quests.notice(world, content, hero)
    assert note["kind"] == "failed" and note["why"] == "You no longer hold Lumenveil" and note["fine_paid"] == 0.0
    assert [e.text for e in world.events if e.kind == "system_quest"][-1] == "System quest failed: Holy Champion, because you no longer hold Lumenveil."
    if ledger is not None:
        assert _ledger(world) == pytest.approx(ledger)


def test_each_way_of_losing_the_weapon_fails_it_with_no_fine():
    ways = {
        "dropped on a fall": lambda w, h, p: (setattr(p, "owner", None), setattr(p, "stowed", False)),
        "taken by another": lambda w, h, p: setattr(p, "owner", next(n.id for n in w.npcs.values() if not n.controlled_by)),
        "destroyed": lambda w, h, p: w.gear.pop(p.id),
        "sold to a counter": lambda w, h, p: (setattr(p, "owner", None), setattr(p, "listed", "market"), setattr(p, "stowed", False)),
    }
    for how, lose in ways.items():
        world, content, hero = _plain_world()
        hero.wealth = 30.0
        piece, quest = _accepted(world, content, hero)
        ledger = _ledger(world)
        lose(world, hero, piece)
        quests.sweep(world, content, world.cycle + 1)
        _failed(world, content, hero, quest, ledger)
        assert hero.wealth == 30.0 and quest.penalty == {}, how


def test_a_piece_with_a_crafter_is_not_lost():
    world, content, hero = _plain_world()
    piece, quest = _accepted(world, content, hero)
    smith = next(n for n in world.npcs.values() if n.archetype == "blacksmith")
    piece.custody, piece.job, piece.commissioned = smith.id, "enhance", world.cycle
    quests.sweep(world, content, world.cycle + 1)
    assert quest.status == "active" and quests.after_action(world, content, hero) == []
    piece.ready = True
    quests.sweep(world, content, world.cycle + 2)
    assert quest.status == "active", "(ready to collect, and still theirs)"


def test_a_fall_that_leaves_the_weapon_on_the_ground_fails_it():
    world, content, hero = _plain_world()
    piece, quest = _accepted(world, content, hero)
    from worldgod import fall
    assert hasattr(fall, "__name__")
    piece.owner, piece.stowed = None, False   # what a fall does to a piece the character carried: it lies where they fell (gear.py)
    quests.sweep(world, content, world.cycle + 1)
    _failed(world, content, hero, quest)


def test_an_offer_not_yet_accepted_is_not_failed_by_losing_the_weapon():
    world, content, hero = _plain_world()
    piece, quest = _offered(world, content, hero)
    piece.owner = None
    quests.sweep(world, content, world.cycle + 1)
    assert quest.status == "offered", "(an offer that is turned down or never answered is just an offer)"


def test_selling_the_weapon_at_a_counter_fails_the_quest_at_once():
    world, content, hero = _stage("market")
    piece, quest = _accepted(world, content, hero)
    out = _trade("trade_market", {"sell": [{"item": f"piece:{piece.id}", "qty": 1}]})
    assert quest.status == "failed"
    assert any("System quest failed: Holy Champion, because you no longer hold Lumenveil." in e["text"] for e in out["events"])
    note = session.player_view(PLAYER)["system_quest"]
    assert note["kind"] == "failed" and note["why"] == "You no longer hold Lumenveil"


def test_a_sale_of_something_else_leaves_the_quest_alone():
    world, content, hero = _stage("market")
    piece, quest = _accepted(world, content, hero)
    other = gear.forge(world, hero, "dagger", "iron", __import__("random").Random(3))
    other.owner, other.stowed, other.listed = hero.id, True, ""
    _trade("trade_market", {"sell": [{"item": f"piece:{other.id}", "qty": 1}]})
    assert quest.status == "active"


# --- the warning before a sale -----------------------------------------------------------------------------------------------------------------------------------------------

def test_the_trade_window_warns_that_selling_the_weapon_fails_the_quest():
    for counter_kind, action in (("market", "trade_market"), ("smithy", "trade_smithy")):
        world, content, hero = _stage(counter_kind)
        piece = _give(world, content, hero)
        quests.offer_for(world, content, hero)
        lines = {l["key"]: l for l in trade.view(world, content, hero, action)["sell"] if l.get("gear")}
        assert lines[f"piece:{piece.id}"]["quest_warning"] == "", "an offer does not depend on it yet"
        quest = next(iter(world.adv_quests.values()))
        quests.system_apply(world, content, hero, "accept", quest.id)
        lines = {l["key"]: l for l in trade.view(world, content, hero, action)["sell"] if l.get("gear")}
        assert lines[f"piece:{piece.id}"]["quest_warning"] == "Selling Lumenveil fails Holy Champion", counter_kind
        assert all(l["quest_warning"] == "" for k, l in lines.items() if k != f"piece:{piece.id}")


def test_the_page_asks_before_it_sells_a_piece_a_quest_depends_on():
    page = (PLAYER_DIR / "screen_trade.js").read_text(encoding="utf-8")
    assert "quest_warning" in page and "Sell anyway" in page and "Keep it" in page
    notice = (PLAYER_DIR / "screen_systemquest.js").read_text(encoding="utf-8")
    assert "q.lines" in notice and 'aria-label="Reward"' in notice


# --- saves and the rest of the game --------------------------------------------------------------------------------------------------------------------------------------------

def test_a_format_15_save_gets_the_rite_and_the_quest(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = _plain_world()
    del world.content.actions["sacred_rite"]
    world.content.system_quests = {}
    monkeypatch.setattr(saves, "FORMAT_VERSION", 15)
    saves.save(world, "t39-old")
    monkeypatch.setattr(saves, "FORMAT_VERSION", 16)
    loaded = saves.load("t39-old", load_content(CONTENT_DIR))
    assert loaded.migrated_from == 15
    assert "sacred_rite" in loaded.world.content.actions and set(loaded.world.content.system_quests) >= {"holy_champion"}
    assert saves.FORMAT_VERSION >= 16 and 15 in saves.MIGRATIONS and saves.MIGRATIONS[15]


def test_a_quest_from_an_older_save_reads_no_binding():
    from worldgod.model import Quest
    quest = Quest(id="q", name="Q", template="t", giver="system", region="capital", fail={"condition": "lost_relic"}, status="active", taker="x", source="system", bound={"item": "A"})
    del quest.__dict__["bound"]   # (an older save's quest has no `bound` in its record: it reads the class's)
    assert quest.bound is None
    world, content, hero = _plain_world()
    assert quests._relic_lost(world, hero, quest) is False and quests._condition_text(quest) == "Fails if you no longer hold the weapon."


def test_the_sacred_rite_has_its_story_group_and_its_words():
    from worldgod import story
    assert story.group_of("action", "service", "sacred_rite") == "system"
    content = load_content(CONTENT_DIR)
    assert content.actions["sacred_rite"]["verb"] == "Perform the Sacred Rite" and "blow" not in str(content.actions["sacred_rite"]).lower()


# --- the whole way: a relic, the quest, the rite, the oath, and the class at the desk ----------------------------------------------------------------------------------------

def test_from_a_relic_to_the_sacred_armsman_at_the_guild_desk(played):
    from worldgod import reclass
    world, content, hero = played
    hero.level = 15
    hero.wealth = 500.0
    world.coin_minted += 500.0
    stranger = next(p for p in sorted(world.npcs.values(), key=lambda p: p.id) if p.id != hero.id and not p.controlled_by and content.classes.get(p.cls, {}).get("caste") == "combat")
    assert "sacred_armsman" not in [r["id"] for r in reclass.desk_rows(world, content, hero)]
    # the weapon comes (the admin's call), the next beat offers the quest, and the character accepts it through the menu
    out = session.admin_give_relic(PLAYER, "lumenveil")
    quests.sweep(world, content, world.cycle + 1)
    note = session.player_view(PLAYER)["system_quest"]
    assert note["kind"] == "offer" and note["name"] == "Holy Champion" and note["text"] == _words(content, "lumenveil", "Halvetia", world.adv_quests[note["id"]].bound["temple"])
    session.interact(PLAYER, "system_quest_accept", None, {"quest": note["id"]})
    quest = world.adv_quests[note["id"]]
    assert quest.status == "active" and quest.bound["piece"] == out["item"]
    # away from any temple the rite is not on offer; at the temple of the other goddess it is refused; at hers it is done
    assert quests.rite_refusal(world, content, hero) != ""
    _at_temple(world, content, hero, "thornpass_shrine")
    assert not _entry(hero)[0]["eligible"]
    _at_temple(world, content, hero, "capital_shrine")
    assert _entry(hero)[0]["eligible"]
    session.skip(PLAYER, choose={"action": "sacred_rite", "target": None})
    for _ in range(40):
        if hero.shift is None:
            break
        session.skip(PLAYER)
    assert quest.status == "done" and hero.sworn == "order" and sacred.unlocked(hero) == {"sacred_armsman"}
    done = session.player_view(PLAYER)["system_quest"]
    assert done["kind"] == "complete" and done["lines"] and "Sacred Armsman is open to you in Reclass" in done["lines"][0]
    session.interact(PLAYER, "system_quest_seen", None, {"quest": done["id"]})
    # the desk lists it for this character and not for anyone else
    hall = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == "guild_hall" and p.site.startswith("settlement:"))
    locations.put(world, hero, hall.site, hall.id)
    hero.shift = None
    from worldgod import counter
    hero.guild_card = counter.guild_of(world, hero.region).id   # (signed on: the desk teaches the guild's members)
    rows = {r["id"]: r for r in reclass.desk_rows(world, content, hero)}
    assert "sacred_armsman" in rows and rows["sacred_armsman"]["eligible"], {k: v for k, v in rows.get("sacred_armsman", {}).items() if k != "description"}
    assert "sacred_armsman" not in [r["id"] for r in reclass.desk_rows(world, content, stranger)]
    # and the lesson action takes it
    entry = next(e for e in session.player_view(PLAYER)["menu"] if e["action"] == "learn_class" and e["target"] == "sacred_armsman")
    assert entry["eligible"], entry["reason"]
    session.skip(PLAYER, choose={"action": "learn_class", "target": "sacred_armsman"})
    for _ in range(80):
        if hero.shift is None:
            break
        session.skip(PLAYER)
    assert hero.cls == "sacred_armsman", hero.cls


# --- the admin tool in World mode: a blessed weapon on request ---------------------------------------------------------------------------------------------------------------

def _studio():
    import http.client
    import json
    import threading
    from worldgod import studio
    server = studio.StudioServer(("127.0.0.1", 0), studio.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(method, path, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
        connection.request(method, path, json.dumps(body) if body is not None else None, {"content-type": "application/json"})
        answer = connection.getresponse()
        data = answer.read()
        connection.close()
        return json.loads(data)
    return server, call


def test_the_admin_list_names_every_relic_and_the_route_gives_it_and_the_offer_follows(played):
    world, content, hero = played
    server, call = _studio()
    try:
        listed = call("GET", "/api/admin/relics")
        assert listed["ok"]
        rows = {r["id"]: r for r in listed["relics"]}
        assert set(rows) == set(gear.relics(content)) and len(rows) == 28
        assert (rows["riftbrand"]["name"], rows["riftbrand"]["type"], rows["riftbrand"]["goddess"]) == ("Riftbrand", "Longsword", "Nyxara") and not rows["riftbrand"]["in_world"]
        assert [r["name"] for r in listed["relics"]] == sorted(r["name"] for r in listed["relics"])
        done = call("POST", "/api/admin/relic", {"player": PLAYER, "relic": "riftbrand"})
        assert done["ok"] and world.gear[done["item"]].relic == "riftbrand" and world.gear[done["item"]].owner == hero.id
        assert {r["id"]: r["in_world"] for r in call("GET", "/api/admin/relics")["relics"]}["riftbrand"]
        assert quests.notice(world, content, hero) is None, "the offer comes at the beat's sweep, not at the giving"
        quests.offer_for(world, content, hero)   # (one beat of the world)
        note = quests.notice(world, content, hero)
        assert note["kind"] == "offer" and note["name"] == "Holy Champion" and "Riftbrand" in note["text"] and "Nyxara" in note["text"]
        # the same relic again, and one that is not, and no character: each says why
        assert "already in the world" in call("POST", "/api/admin/relic", {"player": PLAYER, "relic": "riftbrand"})["error"]
        assert "no relic called" in call("POST", "/api/admin/relic", {"player": PLAYER, "relic": "excalibur"})["error"]
        assert "no character" in call("POST", "/api/admin/relic", {"player": "p9", "relic": "lumenveil"})["error"]
    finally:
        server.shutdown()
        server.server_close()


def test_the_admin_panel_is_in_the_world_panel_and_only_there():
    page = (PLAYER_DIR / "index.html").read_text(encoding="utf-8")
    shell = (PLAYER_DIR / "shell.js").read_text(encoding="utf-8")
    box = page[page.index('id="timeBox"'):page.index('id="moreSheet"')]
    assert 'id="adminBox"' in box and 'id="adminRelic"' in box and 'id="adminGive"' in box, "it sits in the World mode panel (timeBox), which adventure mode hides"
    assert "adminSync(mode === 'play' && worldOn)" in shell and "box.hidden = !shown || !name" in shell
    assert "/api/admin/relics" in shell and "/api/admin/relic'" in shell and "r.name + ' \\u2014 ' + r.type" in shell
    assert "'<optgroup label=\"' + esc(g) + '\">'" in shell and "byGoddess[r.goddess]" in shell, "one group for each goddess, labelled with her name"
