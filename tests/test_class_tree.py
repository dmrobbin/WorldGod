"""The class tree (progression.class_tree, shown on the creation card and on the lesson and realm-offer cards): a basic class, the advanced classes it unlocks,
and the epic classes each of those unlocks, built from the content's own prerequisites. Every class is shown to everyone (the codex hides none), so no node is
ever hidden or "???"."""
import json
from pathlib import Path

import pytest

from worldgod import creation
from worldgod.content import build_world, load_content
from worldgod.progression import class_children, class_label, class_root, class_tree, prerequisite_gaps, prerequisites_met, preview

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def basics(content):
    return sorted(cid for cid, spec in content.classes.items() if spec.get("tier") == "basic" and not spec.get("special"))


def walk(node):
    yield node
    for kid in node["children"]:
        yield from walk(kid)


def a_person(content, seed="class-tree"):
    world = build_world(content, seed)
    person = next(p for p in world.npcs.values() if not p.controlled_by)
    person.class_history = {}
    return world, person


def test_there_are_basic_classes_to_check(content):
    assert len(basics(content)) >= 20


def test_every_basic_class_roots_its_own_tree_and_lists_exactly_what_names_it(content):
    for cid in basics(content):
        tree = class_tree(content, cid)
        root = tree["root"]
        assert root["id"] == cid and tree["target"] == cid and class_root(content, cid) == cid
        named = sorted(k for k, s in content.classes.items() if not s.get("special") and cid in ((s.get("prerequisites") or {}).get("classes") or {}))
        assert sorted(c["id"] for c in root["children"]) == named, cid
        assert tree["advanced"] == len(named)
        for adv in root["children"]:
            assert content.classes[adv["id"]]["tier"] == "advanced"
            epics = sorted(k for k, s in content.classes.items() if not s.get("special") and adv["id"] in ((s.get("prerequisites") or {}).get("classes") or {}))
            assert sorted(c["id"] for c in adv["children"]) == epics, adv["id"]
            for epic in adv["children"]:
                assert content.classes[epic["id"]]["tier"] == "epic" and epic["children"] == []
        assert tree["nodes"] == sum(1 for _ in walk(root))


def test_each_link_says_what_it_needs_from_the_content_prerequisites(content):
    for cid in basics(content):
        for node in walk(class_tree(content, cid)["root"]):
            wanted = (content.classes[node["id"]].get("prerequisites") or {}).get("classes") or {}
            assert {n["class"]: n["level"] for n in node["needs"]} == wanted
            assert [n["text"] for n in node["needs"]] == [f"{class_label(c)} {lv}" for c, lv in wanted.items()]
            assert node["label"] == class_label(node["id"]) and node["description"] == content.classes[node["id"]].get("description", "")


def test_the_swordsman_example_reads_as_the_brief_says(content):
    root = class_tree(content, "fighter")["root"]
    blade = next(n for n in root["children"] if n["id"] == "blademaster")
    assert blade["needs"][0]["text"] == f"Fighter {content.classes['blademaster']['prerequisites']['classes']['fighter']}"
    assert [c["id"] for c in blade["children"]] == ["warlord_of_blades"]
    assert blade["children"][0]["needs"][0]["text"].startswith("Blademaster ")


def test_a_basic_class_with_no_advanced_class_has_an_empty_tree(content):
    empty = [cid for cid in basics(content) if not class_children(content, cid)]
    assert "herald" in empty
    for cid in empty:
        tree = class_tree(content, cid)
        assert tree["advanced"] == 0 and tree["nodes"] == 1 and tree["root"]["children"] == []


def test_a_class_with_many_branches_lists_them_all(content):
    widest = max(basics(content), key=lambda c: len(class_children(content, c)))
    assert class_tree(content, widest)["advanced"] >= 5
    assert widest == "villager"


def test_an_advanced_or_epic_class_shows_the_tree_it_grows_in(content):
    for target, root in (("blademaster", "fighter"), ("warlord_of_blades", "fighter")):
        tree = class_tree(content, target)
        assert tree["root"]["id"] == root and tree["target"] == target
        assert target in {n["id"] for n in walk(tree["root"])}


def test_every_advanced_and_epic_class_is_in_exactly_one_tree_and_no_royal_class_is_in_any(content):
    seen = {}
    for cid in basics(content):
        for node in walk(class_tree(content, cid)["root"]):
            assert node["id"] not in seen, f"{node['id']} is in the {seen.get(node['id'])} and {cid} trees"
            seen[node["id"]] = cid
    gated = {cid for cid, s in content.classes.items() if s.get("tier") in ("advanced", "epic") and not s.get("special")}
    assert gated <= set(seen)
    royal = {cid for cid, s in content.classes.items() if s.get("special")}
    assert royal and not (royal & set(seen))


def test_a_royal_class_is_nobodys_branch_and_has_a_tree_of_its_own_only(content):
    for cid in (c for c, s in content.classes.items() if s.get("special")):
        assert cid not in [k for b in content.classes for k in class_children(content, b)]
        assert class_tree(content, cid)["root"]["id"] == cid


def test_the_tree_is_plain_json(content):
    for cid in basics(content):
        assert json.loads(json.dumps(class_tree(content, cid))) == class_tree(content, cid)


def test_without_a_person_nodes_carry_no_player_flags(content):
    node = class_tree(content, "fighter")["root"]
    assert not any(k in node for k in ("current", "qualifies", "gaps"))


def test_the_flags_agree_with_the_gate_itself(content):
    world, person = a_person(content)
    need = content.classes["blademaster"]["prerequisites"]["classes"]["fighter"]
    for cls, level, history in (("villager", 1, {}), ("fighter", need - 1, {}), ("fighter", need, {}), ("villager", 1, {"fighter": need})):
        person.cls, person.level, person.class_history = cls, level, dict(history)
        for cid in basics(content):
            for node in walk(class_tree(content, cid, person, world)["root"]):
                gaps = prerequisite_gaps(world, person, node["id"])
                assert node["current"] == (person.cls == node["id"])
                assert node["gaps"] == [g["label"] for g in gaps]
                assert node["qualifies"] == (person.cls != node["id"] and prerequisites_met(world, person, node["id"]) is None)


def test_the_current_class_is_marked_and_a_met_gate_is_marked_ready(content):
    world, person = a_person(content)
    need = content.classes["blademaster"]["prerequisites"]["classes"]["fighter"]
    person.cls, person.level = "fighter", need
    nodes = {n["id"]: n for n in walk(class_tree(content, "blademaster", person, world)["root"])}
    assert nodes["fighter"]["current"] and not nodes["fighter"]["qualifies"]
    assert nodes["blademaster"]["qualifies"] and nodes["blademaster"]["gaps"] == []
    assert not nodes["warlord_of_blades"]["qualifies"] and nodes["warlord_of_blades"]["gaps"]


def test_the_cards_and_the_preview_carry_the_tree(content):
    cards = creation.starting_cards(content)["classes"]
    assert len(cards) >= 9   # ten until the Duelist merged into the Rogue (G14 T5b)
    for card in cards:
        assert card["tree"] == class_tree(content, card["id"]) and card["tree"]["root"]["id"] == card["id"]
    world, person = a_person(content)
    pv = preview(world, content, person, "blademaster")
    assert pv["tree"] == class_tree(content, "blademaster", person, world)
    assert pv["tree"]["root"]["id"] == class_root(content, "blademaster") == "fighter"


# --- names (title_case): small words stay lower case ------------------------------------------------------------------

def test_title_case_keeps_small_words_lower_and_apostrophes_whole():
    from worldgod.names import title_case
    assert title_case("warlord_of_blades") == "Warlord of Blades"
    assert title_case("queen's guard") == "Queen's Guard"
    assert title_case("of the road") == "Of the Road"      # the first word is always a capital
    assert title_case("half-elf scout") == "Half-Elf Scout"
    assert title_case("fighter") == "Fighter" and title_case("") == ""


def test_every_class_label_the_pages_show_is_title_cased_the_same_way(content):
    from worldgod.codex import _cname
    from worldgod.names import title_case
    assert class_label("warlord_of_blades") == _cname("warlord_of_blades") == "Warlord of Blades"
    for cid in content.classes:
        assert class_label(cid) == title_case(cid) == _cname(cid)
    cards = {c["id"]: c["label"] for c in creation.starting_cards(content)["classes"]}
    assert all(label == class_label(cid) for cid, label in cards.items())
    assert class_tree(content, "fighter")["root"]["children"][0]["label"] == class_label(class_tree(content, "fighter")["root"]["children"][0]["id"])
    assert not [cid for cid in content.classes if " Of " in class_label(cid) or " The " in class_label(cid) or " And " in class_label(cid)]
