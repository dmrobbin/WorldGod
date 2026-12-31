"""G14 T42: a goddess's trial (trials.py, docs/TRIALS.md). The Sacred Rite opens it: two fights against the other side's host, her rest area, and her own host's warden, solo, scaled to the
character's level. Winning it swears the character in (sacred.swear, as before); a loss, a retreat or a flight casts them out for a day, alive, with the quest kept. The hosts are two monster lines
(`order_host`, `chaos_host`) met only in trials."""
import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_g14_t39_holy_champion import _accepted, _at_temple, played  # noqa: F401  (the fixture)
from test_halls import _answer as base_answer, play
from test_sign_on_flow import PLAYER
from worldgod import activities, instance, monster_player, monsters, quests, sacred, saves, schedule, session, trials, wild
from worldgod.combat import Combatant, alignment_of, stat_mod
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
HOSTS = {"order": "order_host", "chaos": "chaos_host"}


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


# --- the two hosts -----------------------------------------------------------------------------------------------------------------------------------

def test_each_host_is_a_trial_only_line_of_six_stages_with_its_side_and_exclusive_parts_on_the_top(content):
    for side, lid in HOSTS.items():
        line = content.monsters[lid]
        assert line["side"] == side and line["trial_only"] is True and line["categories"] == ["divine"]
        assert [s["rating"] for s in line["stages"]] == list("FEDCBA")
        top = line["stages"][-1]["id"]
        mine = [m for m, s in content.mutations.items() if s["pool"] == "exclusive" and s["exclusive"] == f"{lid}/{top}"]
        assert len(mine) == 2, mine
        for stage in line["stages"]:
            assert alignment_of(content, SimpleNamespace(monster_line=lid, cls="")) == side
            assert any(sk["kind"] == "active" for sk in stage["skills"]) and sum(1 for sk in stage["skills"] if sk.get("signature")) == 1
            for sk in stage["skills"]:
                if sk["kind"] == "active":
                    assert sk["action"] in content.actions and sk["ability"] in content.abilities
    assert monsters.problems(content.monsters, content) == []


def test_a_host_is_met_only_in_a_trial(content):
    assert not set(HOSTS.values()) & set(monster_player.starting_lines(content))
    assert not any(e.get("line") in HOSTS.values() or e.get("monster") in HOSTS.values() for e in content.wild.values())
    mentioned = " ".join(str(t.get("room_monsters", "")) + str(t.get("boss", "")) for t in (content.dungeons.get("labyrinth_themes") or {}).values())
    assert "host" not in mentioned
    for line in content.monsters.values():   # nothing evolves into a host
        for st in line["stages"]:
            assert not any(str(b).startswith(tuple(HOSTS.values())) for b in st.get("branches") or [])


def test_a_host_stage_counts_for_its_side_in_a_fight(content):
    for side, lid in HOSTS.items():
        for st in content.monsters[lid]["stages"]:
            assert wild.combatant_of_stage(content, lid, st["id"], "k", "n", level=10).alignment == side


def test_her_chosen_foe_hits_the_other_hosts_foe_and_not_her_own_warden():
    from test_sacred import _sworn_armsman
    for goddess, relic, foes, own in (("order", "lumenveil", "chaos_host", "order_host"), ("chaos", "riftbrand", "order_host", "chaos_host")):
        world, content, hero, item = _sworn_armsman(goddess, relic)
        from worldgod.combat import combatant_of_person
        me = combatant_of_person(world, hero, "party")
        foe = wild.combatant_of_stage(content, foes, content.monsters[foes]["stages"][0]["id"], "f", "foe")
        warden = wild.combatant_of_stage(content, own, content.monsters[own]["stages"][0]["id"], "w", "warden")
        assert stat_mod(me, "attack", "blow", "melee", "slashing", foe) == pytest.approx(0.1)
        assert stat_mod(me, "attack", "blow", "melee", "slashing", warden) == 0.0


# --- what a trial is made of --------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("level,rating", [(1, "F"), (4, "F"), (5, "E"), (11, "E"), (12, "D"), (21, "D"), (22, "C"), (34, "C"), (35, "B"), (49, "B"), (50, "A"), (90, "A")])
def test_the_warden_is_the_hosts_stage_at_the_characters_ladder_rating(content, level, rating):
    assert trials.rating_for_level(content, level) == rating


@pytest.mark.parametrize("goddess,own,other", [("order", "order_host", "chaos_host"), ("chaos", "chaos_host", "order_host")])
def test_the_warden_is_her_own_host_and_the_two_fights_are_the_other_hosts_a_rating_or_two_lower(played, goddess, own, other):
    world, content, hero = played
    hero.level = 22   # C
    spec = trials.spec_for(world, content, hero, trials.KIND, goddess)
    legs = [r["leg"] for r in spec["rooms"]]
    assert legs == ["fight", "fight", "rest", "warden"]
    first, second, _, warden = spec["rooms"]
    assert (warden["line"], warden["rating"], warden["level"]) == (own, "C", 22) and (warden["pace"], warden["hp"]) == tuple(content.config["trials"]["goddess"]["warden_tuning"][warden["stage"]][k] for k in ("pace", "hp"))
    assert (first["line"], first["rating"]) == (other, "E") and (second["line"], second["rating"]) == (other, "D")
    # a weaker stage is met at its own level (the one it is tuned at), the warden at the character's
    assert (first["level"], second["level"]) == (first["own_level"], second["own_level"]) == (5, 12)
    goddess_conf = content.config["trials"]["goddess"]
    for foe in (first, second):
        tune = (goddess_conf["foe_tuning"].get(foe["stage"]) or {})
        assert (foe["pace"], foe["hp"]) == (tune.get("pace", goddess_conf["foe_pace"]), tune.get("hp", goddess_conf["foe_hp"]))
    content.config["trials"]["goddess"]["foe_level"] = "character"
    assert [r["level"] for r in trials.spec_for(world, content, hero, trials.KIND, goddess)["rooms"] if r["leg"] == "fight"] == [22, 22]
    content.config["trials"]["goddess"]["foe_level"] = "stage"
    hero.level = 1   # F: nothing lower than F
    spec = trials.spec_for(world, content, hero, trials.KIND, goddess)
    assert [r.get("rating") for r in spec["rooms"] if r["leg"] != "rest"] == ["F", "F", "F"]


def test_a_goddess_of_neither_side_has_no_trial(played):
    world, content, hero = played
    with pytest.raises(ValueError, match="neither|not a goddess"):
        trials.spec_for(world, content, hero, trials.KIND, "nobody")


def test_the_run_is_a_line_of_a_start_two_fights_a_rest_and_a_sealed_warden_with_no_pay(played):
    world, content, hero = played
    hero.level = 30
    spec = trials.spec_for(world, content, hero, trials.KIND, "order")
    floor = trials.dungeon_of(world, content, spec, "t")
    assert [r.kind for r in floor.rooms] == ["start", "encounter", "encounter", "camp", "boss"]
    words = content.config["trials"]["text"]
    assert floor.rooms[3].label == words["rest"]
    assert [r.label for r in (floor.rooms[1], floor.rooms[2], floor.rooms[4])] == [spec["rooms"][0]["label"], spec["rooms"][1]["label"], spec["rooms"][3]["label"]], "(a foe keeps its own name: the room is named by the prompt)"
    assert [trials._room_label(content, spec, i) for i in range(4)] == [words["first"], words["second"], words["rest"], words["warden"]]
    assert [r.locked for r in floor.rooms] == [False, False, False, False, True]
    for room in floor.rooms:
        assert room.coin == 0.0 and room.xp == 0.0 and not room.loot and not room.hoard and not room.chests
    assert floor.rooms[1].line == "chaos_host" and floor.rooms[4].line == "order_host" and not getattr(floor, "layout", None)


# --- the rite opens it, and the quest hears how it went ------------------------------------------------------------------------------------------------

def _rite(world, content, hero):
    """Perform the rite (an hour) and play the trial out with a scripted seat. Returns the trial's record."""
    _at_temple(world, content, hero, "capital_shrine")
    play(lambda: session.skip(PLAYER, choose={"action": "sacred_rite", "target": None}))
    for _ in range(60):
        if not hero.away and hero.shift is None:
            break
        play(lambda: session.skip(PLAYER))
    return next((r for r in reversed(world.expeditions) if r.get("trial")), None)


def _easy(content, pace=0.03):
    content.config["trials"]["goddess"].update(foe_pace=pace, warden_pace=pace, foe_tuning={}, warden_tuning={}, foe_hp=1.0, warden_hp=1.0)


def test_winning_the_trial_swears_the_character_in_and_pays_nothing_else(played):
    world, content, hero = played
    _easy(content)
    hero.level, hero.hp = 20, -1.0
    piece, quest = _accepted(world, content, hero)
    coin = hero.wealth
    record = _rite(world, content, hero)
    assert record["trial"]["passed"] is True and record["outcome"] == "cleared"
    assert quest.status == "done" and [g["have"] for g in quest.goals] == [1, 1]
    assert (hero.sworn, hero.sworn_to) == ("order", "order") and "sacred_armsman" in sacred.unlocked(hero)
    assert hero.wealth == coin and not (record.get("xp_by") or {}).get(hero.id) and not record.get("loot") and not hero.away and not [i for i in instance._table(world).values()]
    assert quests.notice(world, content, hero)["kind"] == "complete"
    assert any("passes Halvetia's trial" in e.text for e in world.events)
    from worldgod import runsummary
    card = runsummary.summary(world, content, hero, record)
    words = content.config["trials"]["text"]
    assert card["trial"] is True and card["title"] == words["won"] and card["dungeon"] == words["name"] and card["rooms"]["cleared"] == 4 and card["coin"] == 0 and card["away"]


def test_a_loss_casts_them_out_alive_with_the_quest_kept_and_a_day_to_wait(played):
    world, content, hero = played
    content.config["trials"]["goddess"].update(foe_pace=30.0, warden_pace=30.0, foe_tuning={}, warden_tuning={})   # nothing can be won
    hero.level, hero.hp = 3, -1.0
    piece, quest = _accepted(world, content, hero)
    day = schedule.day_beats(content)
    record = _rite(world, content, hero)
    assert record["trial"]["passed"] is False
    from worldgod import runsummary
    assert runsummary.summary(world, content, hero, record)["title"] == content.config["trials"]["text"]["lost"]
    assert hero.power > 0 and hero.hp >= 1.0 and not getattr(hero, "fall", None) and hero.id in world.npcs
    assert quest.status == "active" and [g["have"] for g in quest.goals] == [0, 0] and not getattr(hero, "sworn", "")
    assert quest.bound["retry_beat"] == quest.bound["cast_out_beat"] + day
    note = quests.notice(world, content, hero)
    assert note["kind"] == "cast_out" and note["cast_out"].startswith("She has cast you out. She will hear the rite again at ") and note["when"] in note["cast_out"]
    quests.system_apply(world, content, hero, "seen", quest.id)
    assert quests.notice(world, content, hero) is None
    # the rite is not heard until the day is out, and the journal says so
    why = quests.rite_refusal(world, content, hero)
    assert why.startswith("She has cast you out") and note["when"] in why
    [line] = [g for g in quests.goal_lines(world, content, hero) if g["id"] == f"quest:{quest.id}"]
    assert "She has cast you out" in line["text"] and line["step"] is None
    world.cycle = quest.bound["retry_beat"]
    assert quests.rite_refusal(world, content, hero) in ("", why) and quests.cast_out_wait(world, content, hero) == ""
    assert quests.goal_lines(world, content, hero)[0]["step"]["action"] == "sacred_rite"


def test_after_the_day_the_rite_opens_the_trial_again_and_a_second_try_can_win(played):
    world, content, hero = played
    content.config["trials"]["goddess"].update(foe_pace=30.0, warden_pace=30.0, foe_tuning={}, warden_tuning={})
    hero.level, hero.hp = 3, -1.0
    piece, quest = _accepted(world, content, hero)
    _rite(world, content, hero)
    assert quest.bound["cast_out_beat"] is not None and quest.status == "active"
    _easy(content)
    world.cycle = max(world.cycle, quest.bound["retry_beat"]) + 1
    hero.hp = -1.0
    record = _rite(world, content, hero)
    assert record["trial"]["passed"] is True and quest.status == "done" and hero.sworn == "order"


def test_a_retreat_from_the_first_fight_casts_them_out_and_says_so_in_the_prompt(played, monkeypatch):
    world, content, hero = played
    hero.level, hero.hp = 12, -1.0
    piece, quest = _accepted(world, content, hero)
    seen = []

    def answer(view):
        if view.get("kind") == "room":
            seen.append(view["prompt"])
            return {"kind": "room", "choice": "retreat"}
        return base_answer(view)
    import test_halls
    monkeypatch.setattr(test_halls, "_answer", answer)
    record = _rite(world, content, hero)
    assert record["trial"]["passed"] is False and record["outcome"] == "retreated"
    assert quest.status == "active" and quest.bound["retry_beat"] and [g["have"] for g in quest.goals] == [0, 0]
    first = seen[0]
    words = content.config["trials"]["text"]
    assert first["title"] == words["first"] and first["options"] == ["fight", "retreat"]
    assert first["option_text"]["retreat"][1].startswith("Ends the trial: she casts you out. You may return at ") and first["option_text"]["fight"][0] == "Fight"
    assert quests.notice(world, content, hero)["kind"] == "cast_out"


def test_the_wardens_prompt_says_the_door_seals_and_offers_one_answer(played, monkeypatch):
    world, content, hero = played
    _easy(content)
    hero.level, hero.hp = 12, -1.0
    piece, quest = _accepted(world, content, hero)
    seen = []

    def answer(view):
        if view.get("kind") == "room":
            seen.append(view["prompt"])
        return base_answer(view)
    import test_halls
    monkeypatch.setattr(test_halls, "_answer", answer)
    _rite(world, content, hero)
    warden = [p for p in seen if p.get("room_kind") == "boss"][-1]
    words = content.config["trials"]["text"]
    assert warden["title"] == words["warden"] and warden["options"] == ["fight"] and warden["question"] == "enter the sealed room"
    spec = trials.spec_for(world, content, hero, trials.KIND, "order")
    assert warden["message"] == words["warden_wait"].format(name=spec["rooms"][-1]["label"]) and warden["option_text"]["fight"] == [words["enter"], ""]
    assert "sealed" not in warden and warden["message"].startswith("Her warden, ") and "no retreat" in warden["message"]
    assert [p["title"] for p in seen if p.get("room_kind") == "encounter"][:2] == [words["first"], words["second"]]
    assert all(p["title"] == words["rest"] and p["message"] == words["rested"] and p["options"] == ["use"] for p in seen if p.get("room_kind") == "camp"), "(her rest, when it is asked, says where they are)"


def test_her_rest_is_worded_in_the_runs_prompts(played):
    world, content, hero = played
    spec = trials.spec_for(world, content, hero, trials.KIND, "order")
    words = content.config["trials"]["text"]
    rest = trials._prompts(world, content, spec, "Day 2")[3]
    assert rest["title"] == words["rest"] and rest["message"] == words["rested"] and rest["option_text"] == {"use": [words["rest_do"], ""]}


def test_a_busy_character_is_not_sent_in_and_the_rite_is_not_counted(played):
    world, content, hero = played
    piece, quest = _accepted(world, content, hero)
    _at_temple(world, content, hero, "capital_shrine")
    hero.fall = {"x": 1}
    activities.finish(world, content, hero, {"kind": "sacred_rite", "until": world.cycle, "at": hero.place}, world.cycle)
    assert [g["have"] for g in quest.goals] == [0, 0] and not hero.away
    hero.fall = None


def test_the_goal_names_the_trial_and_the_quest_text_gives_only_the_hook(played):
    world, content, hero = played
    piece, quest = _accepted(world, content, hero)
    texts = [quests.goal_text(world, content, g) for g in quest.goals]
    assert texts == ["Perform the Sacred Rite at a temple of Halvetia", "Pass Halvetia's trial"]
    # the text is the hook and the first step: how the trial plays out (its fights, rest, retreat and retries) is left to be experienced
    for explained in ("two fights", "a rest", "casts you out", "cast you out", "try again", "retry"):
        assert explained not in quest.bound["text"]
    assert "Sacred Rite" in quest.bound["text"]
    for line in (content.actions["sacred_rite"]["help"], *(content.config["trials"]["text"][k] for k in ("first", "second", "rest", "warden", "rest_do", "fight", "enter", "won", "lost", "name"))):
        assert "two fights" not in line and "retry" not in line.lower() and "try again" not in line   # the rite's help and the room titles do not explain the trial ahead of time


# --- saves -------------------------------------------------------------------------------------------------------------------------------------------

def test_a_format_16_world_gets_the_hosts_the_trial_config_and_the_goal(played):
    world, content, hero = played
    piece, quest = _accepted(world, content, hero)
    mine = world.content
    for lid in HOSTS.values():   # as a world from before has it: none of it
        mine.monsters.pop(lid, None)
    for sid in [s for s, v in mine.skills.items() if v.get("monster") in HOSTS.values()]:
        mine.skills.pop(sid)
    mine.config.pop("trials", None)
    quest.goals = quest.goals[:1]
    mine.system_quests["holy_champion"]["goals"] = mine.system_quests["holy_champion"]["goals"][:1]
    saves.migrate(world, 16, load_content(CONTENT_DIR))
    assert set(HOSTS.values()) <= set(mine.monsters) and mine.config["trials"]["hosts"] == HOSTS
    assert any(v.get("monster") == "order_host" for v in mine.skills.values()) and "void_bolt" in mine.abilities and "cha4_bolt" in mine.actions
    assert any(s.get("exclusive", "").startswith("chaos_host/") for s in mine.mutations.values())
    assert [g["kind"] for g in quest.goals] == ["perform", "trial"] and quest.goals[1]["params"]["goddess"] == "order"
    assert [g["kind"] for g in mine.system_quests["holy_champion"]["goals"]] == ["perform", "trial"]
    assert saves.FORMAT_VERSION >= 17 and saves.MIGRATIONS[16]


# --- the words --------------------------------------------------------------------------------------------------------------------------------------

def test_every_word_of_the_trial_and_the_hosts_is_in_content(content):
    words = content.config["trials"]["text"]
    assert {"first", "second", "rest", "warden", "warden_wait", "rested", "rest_do", "retreat", "fight", "enter", "cast_out", "won", "lost", "name"} <= set(words)
    for text in words.values():
        assert "blow" not in text.lower()
    for lid in HOSTS.values():
        assert content.monsters[lid]["label"] and all(st["label"] for st in content.monsters[lid]["stages"])
