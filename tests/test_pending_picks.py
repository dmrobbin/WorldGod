"""Pending picks (docs/PLAYABLE_PLAN.md, T10): a level-up offers a controlled person a choice (a skill from a group, or a spell)
and waits for their answer. A CPU person still chooses at random, as before."""
from pathlib import Path

import pytest

from worldgod import skills as skills_module
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from worldgod.skills import _grant, apply_picks, learn

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def slot_with_options(content):
    """The first choice slot with at least two options, all of one class."""
    by_slot = {}
    for sid, spec in content.skills.items():
        if spec.get("choice"):
            by_slot.setdefault(spec["choice"], []).append(sid)
    slot = sorted(k for k, v in by_slot.items() if len(v) >= 2)[0]
    options = sorted(by_slot[slot])
    assert len({content.skills[o]["class"] for o in options}) == 1
    return slot, options, content.skills[options[0]]["class"], max(content.skills[o]["level"] for o in options)


def person_in(content, seed, cls, level, controlled_by=""):
    world = build_world(content, seed)
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.cls = cls
    person.level = level
    person.stats = {s: 40.0 for s in STATS}
    person.skills = []
    person.skill_levels = {}
    person.known_spells = []
    person.spell_picks = 0
    person.focus_picks = 0
    person.active_skills = []
    person.pending_picks = []
    person.controlled_by = controlled_by
    return world, person


def offers(person, kind="skill"):
    return [p for p in person.pending_picks if p["kind"] == kind]


def answer(person, pick_id, choice):
    return Intent(actor_id=person.id, kind="action", source="player", player_id=person.controlled_by or "p",
                  payload={"choices": {"pick": {"id": pick_id, "choice": choice}}})


def test_a_cpu_person_still_chooses_a_group_skill_at_random(content):
    slot, options, cls, level = slot_with_options(content)
    world, person = person_in(content, "cpu-pick", cls, level)
    learn(world, person, content)
    assert len([o for o in options if o in person.skills]) == 1  # one of the group was learned
    assert person.pending_picks == []


def test_a_controlled_person_is_offered_the_group_and_not_given_it(content):
    slot, options, cls, level = slot_with_options(content)
    world, person = person_in(content, "offer", cls, level, controlled_by="player-1")
    learn(world, person, content)
    assert not [o for o in options if o in person.skills]
    assert len(offers(person)) == 1
    pending = offers(person)[0]
    assert pending["id"] == f"slot:{slot}"
    assert [o["id"] for o in pending["options"]] == options
    learn(world, person, content)  # asking again offers it once only
    assert len(offers(person)) == 1


def test_an_answer_applies_and_clears_the_offer(content):
    slot, options, cls, level = slot_with_options(content)
    world, person = person_in(content, "answer", cls, level, controlled_by="player-1")
    learn(world, person, content)
    pick_id = offers(person)[0]["id"]
    apply_picks(world, content, [answer(person, pick_id, options[-1])], world.cycle + 1)
    assert options[-1] in person.skills
    assert not offers(person)
    assert any(e.kind == "pick" and e.actor == person.id for e in world.events)


def test_a_bad_answer_is_a_logged_failure_and_the_offer_stays(content):
    slot, options, cls, level = slot_with_options(content)
    world, person = person_in(content, "bad", cls, level, controlled_by="player-1")
    learn(world, person, content)
    pick_id = offers(person)[0]["id"]
    apply_picks(world, content, [answer(person, pick_id, "not_an_option")], 1)
    assert not [o for o in options if o in person.skills]
    assert len(offers(person)) == 1
    assert any(e.kind == "failed" and e.actor == person.id for e in world.events)


def test_run_cycle_applies_the_answers_before_anything_else(content, monkeypatch):
    world, person = person_in(content, "order", "villager", 1, controlled_by="player-1")
    seen = []
    real = skills_module.apply_picks

    def recorder(w, c, intents, n):
        seen.append((n, len(intents)))
        real(w, c, intents, n)

    monkeypatch.setattr(skills_module, "apply_picks", recorder)
    # a collect intent with no commission: the cycle logs it as a failure, and the answer rides along on it
    ride_along = Intent(actor_id=person.id, kind="collect", commission_id="none", source="player",
                        player_id="player-1", payload={"choices": {"pick": {"id": "none", "choice": "none"}}})
    run_cycle(world, content, [ride_along])
    assert seen == [(world.cycle, 1)]


def test_a_pick_answer_sent_as_its_own_intent_is_applied_and_not_refused(content):
    slot, options, cls, level = slot_with_options(content)
    world, person = person_in(content, "pick-kind", cls, level, controlled_by="player-1")
    learn(world, person, content)
    pick_id = offers(person)[0]["id"]
    own = Intent(actor_id=person.id, kind="pick", source="player", player_id="player-1",
                 payload={"choices": {"pick": {"id": pick_id, "choice": options[0]}}})
    run_cycle(world, content, [own])  # must not raise: a pick is a kind of intent the cycle accepts
    assert options[0] in person.skills
    assert not offers(person)


def test_a_spell_pick_is_offered_to_a_controlled_person_and_answered(content):
    book = next(s for s, spec in content.skills.items() if spec.get("spell_picks") and spec.get("class"))
    cls = content.skills[book]["class"]
    world, person = person_in(content, "spell-offer", cls, content.skills[book]["level"], controlled_by="player-1")
    _grant(world, person, content, book)
    assert person.spell_picks == 0  # a controlled person is offered the pick, not given it
    spells = offers(person, "spell")
    assert len(spells) == content.skills[book]["spell_picks"]
    spell = spells[0]["options"][0]["id"]
    apply_picks(world, content, [answer(person, spells[0]["id"], spell)], 1)
    assert spell in person.known_spells
    assert all(p["id"] != spells[0]["id"] for p in person.pending_picks)


def test_a_cpu_person_still_gets_spell_picks_as_before(content):
    book = next(s for s, spec in content.skills.items() if spec.get("spell_picks") and spec.get("class"))
    cls = content.skills[book]["class"]
    world, person = person_in(content, "spell-cpu", cls, content.skills[book]["level"])
    _grant(world, person, content, book)
    assert person.spell_picks == content.skills[book]["spell_picks"]
    assert person.pending_picks == []
