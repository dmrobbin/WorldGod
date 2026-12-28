"""A player's own character is paid and changed at once, between two beats (docs/TIME_G9.md, "Instant for the player").

  - experience (a hunt, a prayer, an action, a dungeon run) is paid the moment it is earned, so the level shows straight away; a CPU person's waits for the
    action tick, as before; the dead earn nothing;
  - a pick (a skill from a slot, a spell) is learnt when it is answered, through apply_instant;
  - passives switch on or off the moment gear, skills or class change.
"""
from pathlib import Path

import pytest

from worldgod import cycle, session
from worldgod.character import xp_to_reach
from worldgod.cycle import Intent, apply_instant

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def hero():
    session.start(CONTENT_DIR, "player-instant", "none")
    session._state["characters"].clear()
    session._state["queued"].clear()
    made = session.create_character("p1", {"name": "Tess", "classes": ["fighter"]})
    world, content = session.current()
    yield world, content, world.npcs[made["id"]]
    session._state["characters"].clear()
    session._state["queued"].clear()


def _cpu(world):
    return next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and "wild" not in n.tags)


def test_a_players_experience_is_paid_the_moment_it_is_earned(hero):
    world, content, person = hero
    before = person.xp
    cycle.queue_xp(world, content, person.id, 3.0)
    assert person.xp == before + 3.0
    assert not [x for x in world.pending_xp if x[0] == person.id]


def test_a_cpu_persons_experience_still_waits_for_the_action_tick(hero):
    world, content, _ = hero
    other = _cpu(world)
    before = other.xp
    cycle.queue_xp(world, content, other.id, 3.0)
    assert other.xp == before
    assert [x for x in world.pending_xp if x[0] == other.id]
    cycle._grant_xp(world, content, world.cycle)
    assert other.xp == before + 3.0


def test_a_level_earned_by_a_prayer_is_on_the_character_at_once(hero):
    world, content, person = hero
    from worldgod import activities
    person.xp = xp_to_reach(person.level + 1, content.config["character"]) - 1.0   # one point short of the next level
    level = person.level
    activities.finish(world, content, person, {"kind": "pray", "until": world.cycle}, world.cycle)
    assert person.level == level + 1
    assert session.player_view("p1")["level_up"] is not None   # the Level Up screen has its record straight away


def test_a_character_at_the_death_threshold_is_not_paid_and_the_dead_never_are(hero):
    world, content, person = hero
    person.power = content.config["succession"]["death_power"] - 0.01   # below the threshold (a person exactly on it lives: a level-1 character stands there)
    before = person.xp
    cycle.queue_xp(world, content, person.id, 50.0)
    assert person.xp == before                       # not paid early: they are about to fall
    assert [x for x in world.pending_xp if x[0] == person.id]
    world.dead[person.id] = world.npcs.pop(person.id)   # and once fallen, the action tick drops what was owed
    cycle._grant_xp(world, content, world.cycle)
    assert world.dead[person.id].xp == before
    assert not [x for x in world.pending_xp if x[0] == person.id]


def _drop_passive(person, sid):
    person.skills = [s for s in person.skills if s != sid]
    person.active_skills = [s for s in person.active_skills if s != sid]


def test_a_pick_answered_on_the_page_is_learnt_at_once_and_its_passive_is_on(hero):
    world, content, person = hero
    sid = "fighters_drill"
    assert content.skills[sid]["kind"] == "passive"
    _drop_passive(person, sid)
    person.pending_picks = [{"id": "slot:test", "kind": "skill", "label": "Choose a skill",
                             "options": [{"id": sid, "label": sid}]}]
    session._sync_pick_prompts()
    beat = world.cycle
    session.answer("p1", "slot:test", sid)
    assert world.cycle == beat                         # no beat passed
    assert sid in person.skills and sid in person.active_skills
    assert not person.pending_picks
    assert any(e.kind == "pick" for e in world.events[-5:])
    assert world.instant_log.get(beat), "the answer is logged with the counter transactions, so a replay learns it at the same point"


def test_a_refused_pick_stays_pending_and_is_a_failed_row(hero):
    world, content, person = hero
    person.pending_picks = [{"id": "slot:test", "kind": "skill", "label": "Choose a skill",
                             "options": [{"id": "white_heat", "label": "x"}]}]   # a level 20 skill of another class
    events = apply_instant(world, content, Intent(actor_id=person.id, kind="pick", source="player", player_id="p1",
                           payload={"choices": {"pick": {"id": "slot:test", "choice": "white_heat"}}}), 1)
    assert [e.kind for e in events] == ["failed"]
    assert person.pending_picks


def test_a_players_passives_follow_their_gear_and_class_at_once(hero):
    world, content, person = hero
    assert person.active_skills == [] or "fighters_drill" in person.active_skills
    person.active_skills = []
    cycle.refresh_passives(world, content, person)
    assert "fighters_drill" in person.active_skills
    from worldgod.progression import change_class
    change_class(world, content, person, "brawler", world.cycle)   # a change of class takes the old class's passives off, the new ones come on
    assert "fighters_drill" in person.active_skills   # a core skill of the Fighter works in every line (every passive of the Fighter is core since T17)
    assert any(content.skills[s]["kind"] == "passive" and content.skills[s].get("class") == "brawler" for s in person.active_skills)


def test_a_cpu_persons_passives_keep_the_action_ticks_pace(hero):
    world, content, _ = hero
    other = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and "wild" not in n.tags
                 and any(content.skills[s]["kind"] == "passive" for s in n.skills))
    other.active_skills = []
    cycle.refresh_passives(world, content, other)
    assert other.active_skills == []                   # refresh_passives is the player's path only


def test_a_skill_id_the_content_no_longer_defines_is_not_learnable(hero):
    # an old save's pending pick may name a skill that has since been removed: it is refused, not a crash
    from worldgod import skills
    world, content, person = hero
    assert skills.learnable(content, person, "a_skill_that_was_removed") is False
