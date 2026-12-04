"""The skill screen's tree: the family's spine, a class branch in level bands, and a choice that closes its other side."""
from pathlib import Path

from worldgod import skilltree
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def test_the_spine_is_the_family_core_in_level_order():
    content = load_content(CONTENT_DIR)
    spine = skilltree.spine(content, "martial")
    assert spine, "the martial family should have shared skills"
    assert all(n["family_core"] for n in spine)
    levels = [n["level"] for n in spine]
    assert levels == sorted(levels)


def test_a_class_branch_holds_each_of_its_own_skills_once_in_level_bands():
    content = load_content(CONTENT_DIR)
    cid = "juggernaut" if "juggernaut" in content.classes else next(iter(content.classes))
    own = [sid for sid, s in content.skills.items() if s.get("class") == cid]
    branch = skilltree.class_branch(content, cid)
    seen = [n["id"] for c in branch["clusters"] for n in c["nodes"]]
    assert sorted(seen) == sorted(own)
    for cluster in branch["clusters"]:
        levels = [n["level"] for n in cluster["nodes"]]
        assert levels == sorted(levels)
        assert all(not n["family_core"] for n in cluster["nodes"])


def test_taking_one_side_of_a_choice_closes_the_other_for_good():
    node = {"id": "crowd_favour", "label": "Crowd Favour", "choice": "troubadour_27", "level": 27,
            "requires": {}, "requires_skills": [], "kind": "active", "mp": 0, "family_core": False,
            "description": "", "upgrade_of": None}
    state = skilltree._state_of(None, None, None, node, set(), {"troubadour_27": "Ballad of War"})
    assert state == {"status": "closed", "taken": "Ballad of War"}
