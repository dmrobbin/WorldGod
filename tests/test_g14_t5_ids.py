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
    rogue_skills = {"footwork": 1, "quick_stab": 1, "dirty_trick": 4, "opportunist": 7, "ambush": 9, "envenom": 12, "hit_and_run": 15, "stranglehold": 18}   # (the T18 Rogue: the Skirmisher's and the Duelist's old skills are gone)
    for sid, level in rogue_skills.items():
        assert content.skills[sid]["class"] == "rogue" and content.skills[sid]["level"] == level, sid
    assert "duelist_identity" not in content.skills and "rogue_identity" not in content.skills
    assert not [s for s, spec in content.skills.items() if spec.get("class") == "duelist"]
    assert roster.problems(content) == []


def test_a_person_with_both_old_histories_keeps_the_higher_level(content):
    person = NPC(id="p", name="P", faction=None, region="capital", archetype="villager", protected=False, cls="duelist", order_affinity=50.0)
    person.class_history = {"skirmisher": 7, "duelist": 11, "swordsman": 3}
    person.class_log = [("duelist", 1)]
    person.skills = ["duelist_identity", "skirmisher_identity", "quick_stab"]
    person.active_skills = ["duelist_identity", "skirmisher_identity"]
    person.skill_levels = {"duelist_identity": 1, "skirmisher_identity": 1, "quick_stab": 1}
    alias_person(person, content)
    assert person.cls == "rogue" and person.class_history == {"rogue": 11, "fighter": 3} and person.class_log == [("rogue", 1)]
    assert person.skills == ["quick_stab"] and person.active_skills == []                      # (the two identity skills are gone from the content, and an old save drops them)
    assert person.skill_levels == {"quick_stab": 1}
