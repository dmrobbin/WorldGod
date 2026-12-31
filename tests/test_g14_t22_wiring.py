"""G14 T22: every active skill has an action with a label and a one-line description, and every class is in the create pickers where it belongs."""
from pathlib import Path

import pytest

from worldgod import creation
from worldgod.content import load_content, validate_content

CONTENT = load_content(Path(__file__).resolve().parent.parent / "content")
ACTIVES = sorted(sid for sid, s in CONTENT.skills.items() if s.get("kind") == "active")


def test_the_content_validates():
    assert validate_content(CONTENT) == []


def test_there_are_active_skills_to_check():
    assert len(ACTIVES) > 300


@pytest.mark.parametrize("sid", ACTIVES)
def test_every_active_skill_has_an_action_with_a_label_and_a_one_line_description(sid):
    skill = CONTENT.skills[sid]
    action = CONTENT.actions.get(skill.get("action"))
    assert action is not None, f"{sid} names no action ({skill.get('action')!r})"
    assert str(action.get("label", "")).strip(), f"{skill['action']} has no label"
    text = action.get("description")
    assert isinstance(text, str) and text.strip(), f"{skill['action']} has no description"
    assert "\n" not in text and "\r" not in text, f"{skill['action']}: the description is more than one line"
    assert text == text.strip()


def test_an_active_skills_ability_exists():
    assert [sid for sid in ACTIVES if CONTENT.skills[sid].get("ability") and CONTENT.skills[sid]["ability"] not in CONTENT.abilities] == []


def test_every_class_is_in_the_create_picker_tree_once_under_its_caste_family_and_tier():
    every = creation._every_class(CONTENT)
    cells: dict[str, list[tuple]] = {}
    for caste in creation.class_castes(CONTENT, every):
        for fam in caste["families"]:
            for tier, ids in fam["tiers"].items():
                for cid in ids:
                    cells.setdefault(cid, []).append((caste["caste"], fam["family"], tier))
    assert sorted(cells) == sorted(every)
    for cid, found in cells.items():
        spec = CONTENT.classes[cid]
        assert found == [(spec["caste"], spec.get("family") or spec["caste"], spec.get("tier", "basic"))], cid


def test_every_basic_class_is_a_starting_card_in_its_family():
    cards = creation.starting_cards(CONTENT)["classes"]
    by_id = {c["id"]: c for c in cards}
    assert sorted(by_id) == creation.starting_classes(CONTENT)
    castes = CONTENT.config["new_game"]["start_castes"]   # T46: every basic class of every caste that may start a game
    basics = sorted(k for k, v in CONTENT.classes.items() if v.get("caste") in castes and v.get("tier", "basic") == "basic" and not v.get("special"))
    assert sorted(by_id) == basics
    for cid, card in by_id.items():
        assert (card["caste"], card["family"]) == (CONTENT.classes[cid]["caste"], CONTENT.classes[cid].get("family") or CONTENT.classes[cid]["caste"])
    assert {"order_cleric", "chaos_cleric", "archer", "fighter", "warder"} <= set(by_id)
