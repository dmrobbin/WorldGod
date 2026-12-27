"""G14 T5: the class ids that were renamed (conjurer, swordsman, skirmisher, duelist) and the alias table that lets an old id find its class."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import roster
from worldgod.content import load_content
from worldgod.model import NPC
from worldgod.roster import alias_person, canonical_class

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def test_an_old_class_id_resolves_to_the_new_one(content):
    for old, new in (("conjurer", "arcanist"), ("swordsman", "fighter"), ("skirmisher", "rogue"), ("duelist", "rogue"), ("pikeman", "pikeman")):
        assert canonical_class(old, content) == new
    assert not any(old in content.classes for old in roster.CLASS_ALIASES)


def test_an_id_the_content_defines_is_left_alone():
    old_world = SimpleNamespace(classes={"duelist": {}, "swordsman": {}})   # a save carries the content it was written with
    assert canonical_class("duelist", old_world) == "duelist" and canonical_class("swordsman", old_world) == "swordsman"


def test_the_duelist_merged_into_the_rogue_by_the_t5b_rules(content):
    rogue = content.classes["rogue"]
    assert "duelist" not in content.classes
    assert rogue["grades"]["STR"] == "C" and rogue["grades"]["CHA"] == "D" and rogue["archetype"] == "bandit" and rogue["jobs"] == ["raid", "hide"]
    assert {"light_martial", "ranged", "offhand", "rapier", "short_sword", "dagger", "war_fan"} <= set(rogue["weapons"]) and rogue["shields"] == ["light"]
    for cid in ("shadowstalker", "fencing_master"):
        assert content.classes[cid]["prerequisites"]["classes"] == {"rogue": 10}
    duelist_skills = {"duellists_poise": 1, "duellists_thrust": 3, "riposte": 6, "stranglehold": 9, "measure": 12, "fleet_step": 15, "counter_thrust": 18, "flourish": 20}
    for sid, level in duelist_skills.items():
        assert content.skills[sid]["class"] == "rogue" and content.skills[sid]["level"] == level, sid
    assert "duelist_identity" not in content.skills and content.skills["rogue_identity"]["class"] == "rogue"
    assert not [s for s, spec in content.skills.items() if spec.get("class") == "duelist"]
    assert roster.problems(content) == []


def test_a_person_with_both_old_histories_keeps_the_higher_level(content):
    person = NPC(id="p", name="P", faction=None, region="capital", archetype="villager", protected=False, cls="duelist", order_affinity=50.0)
    person.class_history = {"skirmisher": 7, "duelist": 11, "swordsman": 3}
    person.class_log = [("duelist", 1)]
    person.skills = ["duelist_identity", "skirmisher_identity", "riposte"]
    person.active_skills = ["duelist_identity", "skirmisher_identity"]
    person.skill_levels = {"duelist_identity": 1, "skirmisher_identity": 1, "riposte": 6}
    alias_person(person, content)
    assert person.cls == "rogue" and person.class_history == {"rogue": 11, "fighter": 3} and person.class_log == [("rogue", 1)]
    assert person.skills == ["rogue_identity", "riposte"] and person.active_skills == ["rogue_identity"]
    assert person.skill_levels == {"rogue_identity": 1, "riposte": 6}
