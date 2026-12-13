"""The Level Up screen's data (levelup.py): the server works out what a character was like before and after new levels, and the page only shows it.
One record per run of levels the player has not seen, however many; it carries the stats, the hit point and mana maxima and the skills; it waits
until the player has read it, and it is kept with a saved world."""
from pathlib import Path

import pytest

from worldgod import creation, cycle, levelup, saves, session
from worldgod.character import xp_to_reach
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def hero():
    session.start(CONTENT_DIR, "level-up", "none")
    session._state["characters"].clear()
    session._state["queued"].clear()
    made = session.create_character("p1", {"name": "Tess", "classes": ["swordsman"]})
    world, content = session.current()
    yield world, content, world.npcs[made["id"]]
    session._state["characters"].clear()
    session._state["queued"].clear()


def _pay(world, person, amount):
    """Experience as the world pays it: onto the list a dungeon, a fight or a hunt writes to, taken up by the action tick (or a run's exit)."""
    world.pending_xp.append((person.id, float(amount), "", 1.0))
    cycle._grant_xp(world, content_of(world), world.cycle)


def content_of(world):
    return world.content


def _to_next(world, content, person, levels=1):
    cfg = content.config["character"]
    return xp_to_reach(person.level + levels, cfg) - person.xp


def test_no_record_until_a_level_is_gained(hero):
    world, content, person = hero
    assert session.player_view("p1")["level_up"] is None
    _pay(world, person, 1)
    assert session.player_view("p1")["level_up"] is None


def test_one_level_gives_the_before_and_after_the_server_worked_out(hero):
    world, content, person = hero
    old_level, old_stats = person.level, dict(person.stats)
    from worldgod.combat import combatant_of_person
    old_hp = round(combatant_of_person(world, person).max_hp, 1)
    _pay(world, person, _to_next(world, content, person))
    rec = session.player_view("p1")["level_up"]
    assert rec is not None
    assert (rec["level_from"], rec["level_to"], rec["levels"]) == (old_level, old_level + 1, 1)
    assert rec["class"] == "swordsman" and rec["class_label"] == "Swordsman"
    assert [s["id"] for s in rec["stats"]] == ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
    for s in rec["stats"]:
        assert s["from"] == round(old_stats[s["id"]], 1) and s["to"] == round(person.stats[s["id"]], 1)
        assert s["change"] == round(s["to"] - s["from"], 1) and s["changed"] == (abs(s["change"]) >= levelup.SMALL)
    assert any(s["changed"] for s in rec["stats"]), "a swordsman grows in some stat each level"
    assert rec["hp"]["from"] == old_hp
    assert rec["hp"]["to"] == round(combatant_of_person(world, person).max_hp, 1) and rec["hp"]["changed"]
    assert rec["mp"]["to"] >= rec["mp"]["from"]


def test_quiet_stats_are_told_apart_from_notable_ones():
    # stats grow in fractions (an F grade about 0.15 a level): "notable" is a quarter point a level or more, which the page does not dim
    assert levelup._change(8.0, 9.0) == {"from": 8.0, "to": 9.0, "change": 1.0, "changed": True, "notable": True}
    assert levelup._change(8.0, 8.1)["notable"] is False and levelup._change(8.0, 8.1)["changed"] is True
    assert levelup._change(8.0, 8.0) == {"from": 8.0, "to": 8.0, "change": 0.0, "changed": False, "notable": False}
    assert levelup._change(8.0, 8.6, levels=3)["notable"] is False and levelup._change(8.0, 8.8, levels=3)["notable"] is True


def test_each_stat_says_whether_it_is_notable_by_its_growth(hero):
    world, content, person = hero
    _pay(world, person, _to_next(world, content, person))
    rec = session.player_view("p1")["level_up"]
    assert all(s["notable"] == (s["change"] >= levelup.NOTABLE_PER_LEVEL - 1e-9) for s in rec["stats"])
    grades = content.classes["swordsman"]["grades"]
    str_row = next(s for s in rec["stats"] if s["id"] == "STR")
    assert grades["STR"] == "B" and str_row["notable"] and str_row["change"] >= 0.8


def test_several_levels_at_once_make_one_record_with_the_total_change(hero):
    world, content, person = hero
    start, stats = person.level, dict(person.stats)
    _pay(world, person, _to_next(world, content, person, levels=3))
    rec = session.player_view("p1")["level_up"]
    assert (rec["level_from"], rec["level_to"], rec["levels"]) == (start, start + 3, 3)
    assert all(s["to"] == round(person.stats[s["id"]], 1) and s["from"] == round(stats[s["id"]], 1) for s in rec["stats"])


def test_levels_gained_before_the_screen_is_read_join_the_same_record(hero):
    world, content, person = hero
    start, stats = person.level, dict(person.stats)
    _pay(world, person, _to_next(world, content, person))
    first = session.player_view("p1")["level_up"]
    _pay(world, person, _to_next(world, content, person))
    rec = session.player_view("p1")["level_up"]
    assert (rec["level_from"], rec["level_to"]) == (start, start + 2)
    assert first["level_to"] == start + 1
    assert all(s["from"] == round(stats[s["id"]], 1) for s in rec["stats"]), "the first 'before' is kept"


def test_the_record_waits_until_it_is_read_then_the_next_level_starts_a_new_one(hero):
    world, content, person = hero
    _pay(world, person, _to_next(world, content, person))
    assert session.player_view("p1")["level_up"] is not None
    assert session.player_view("p1")["level_up"] is not None, "reading the state does not clear it"
    assert session.level_up_seen("p1") == {"seen": True}
    assert session.player_view("p1")["level_up"] is None
    assert session.level_up_seen("p1") == {"seen": False}
    here = person.level
    _pay(world, person, _to_next(world, content, person))
    rec = session.player_view("p1")["level_up"]
    assert (rec["level_from"], rec["level_to"]) == (here, here + 1)


def test_new_skills_are_flagged_with_their_descriptions_and_the_list_is_whole(hero):
    world, content, person = hero
    # swordsman skills by level: swordsmans_drill 1, sword_strike 3, parry 6
    person.level = 5
    person.xp = xp_to_reach(5, content.config["character"])
    from worldgod.skills import learn
    learn(world, person, content)
    assert "parry" not in person.skills
    known = set(person.skills)
    _pay(world, person, _to_next(world, content, person))
    assert person.level == 6 and "parry" in person.skills
    rec = session.player_view("p1")["level_up"]
    assert set(rec["new_skills"]) == set(person.skills) - known and "parry" in rec["new_skills"]
    by_id = {s["id"]: s for s in rec["skills"]}
    assert set(by_id) == set(person.skills), "every skill they know is listed"
    assert by_id["parry"]["new"] and by_id["parry"]["description"] == content.skills["parry"]["description"]
    assert by_id["parry"]["label"] == content.skills["parry"]["label"]
    assert not by_id["swordsmans_drill"]["new"]
    flags = [s["new"] for s in rec["skills"]]
    assert flags == sorted(flags, reverse=True), "the new ones come first"


def test_experience_that_does_not_level_makes_no_snapshot(hero, monkeypatch):
    world, content, person = hero
    calls = []
    real = levelup.snapshot
    monkeypatch.setattr(levelup, "snapshot", lambda *a, **k: calls.append(1) or real(*a, **k))
    _pay(world, person, 1)
    assert calls == []


def test_only_a_player_character_gets_a_record(hero):
    world, content, person = hero
    other = next(n for n in world.npcs.values() if not n.controlled_by and n.level < content.config["character"]["max_level"])
    world.pending_xp.append((other.id, float(_to_next(world, content, other)), "", 1.0))
    cycle._grant_xp(world, content, world.cycle)
    assert other.id not in world.settings.get("level_ups", {})


def test_a_record_survives_a_save_and_a_load(hero):
    world, content, person = hero
    _pay(world, person, _to_next(world, content, person, levels=2))
    before = session.player_view("p1")["level_up"]
    saves.save(world, "level-up-pending")
    loaded = saves.load("level-up-pending").world
    assert levelup.record(loaded, content, person.id) == before


def test_the_top_level_makes_no_record(hero):
    world, content, person = hero
    person.level = content.config["character"]["max_level"]
    person.xp = xp_to_reach(person.level, content.config["character"])
    _pay(world, person, 500)
    assert session.player_view("p1")["level_up"] is None


# --- a dungeon run pays its experience as the party comes out ----------------------------------------------------------------

def test_a_dungeon_runs_experience_is_paid_at_its_exit_and_the_level_it_earns_is_waiting():
    from instance_helpers import come_out
    from test_dungeon_choices import ready_party
    from worldgod.dungeon_choices import enter_dungeon
    content = load_content(CONTENT_DIR)
    world, dungeon, hero, mate = ready_party(content, "level-up-run")
    cfg = content.config["character"]
    hero.level, mate.level = 5, 5
    hero.xp = xp_to_reach(5, cfg)
    mate.xp = hero.xp
    before = {"level": hero.level, "mate": mate.level}
    world.cycle = 1
    entered = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    assert entered["outcome"] == "away"
    assert not levelup.pending(world, hero.id), "nothing is paid while they are inside"
    # the run is worth more than a level to the hero (the rest waits for the action tick, like anyone's)
    hero.xp = xp_to_reach(6, cfg) - 0.01
    record = come_out(world, content, entered)
    assert record["outcome"] not in ("refused", "closed")
    assert not world.pending_xp or all(p[0] not in (hero.id, mate.id) for p in world.pending_xp), "their experience was paid as they came out"
    rec = levelup.record(world, content, hero.id)
    assert rec is not None and rec["level_from"] == before["level"] and rec["level_to"] > before["level"]
    assert levelup.record(world, content, mate.id) is None, "a companion the player does not control gets no screen"
