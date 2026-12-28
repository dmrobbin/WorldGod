"""G13: the skill rules (docs/CLASS_TREES_G14.md section 3). A skill is core (works in every line) or belongs to a line (a basic class and the classes that grow
from it). A class change forgets nothing: a skill of the line you left stays in the book, greyed out with the reason, its passive off and its move locked, and it wakes
when you come back, upgrades and all."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import creation, skilltree, skill_rank
from worldgod.combat import ability_views, combatant_of_person
from worldgod.content import build_world, load_content
from worldgod.progression import change_class, preview
from worldgod.skills import in_tree, is_core, learn, off_line_skills, skill_actions, skill_line, tree_line, tree_root, unmet_line, update_passives, usable_now

ROOT = Path(__file__).resolve().parents[1]
GEAR = [{"category": "martial_weapon", "material": "iron", "grade": "E"}, {"category": "light_armour", "material": "wool", "grade": "E"}]


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


def hero(content, cls="fighter", level=12, seed="g13"):
    world = build_world(content, seed)
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": [cls], "level": level, "gear": GEAR}, "p1-character-x", "capital", player_id="p1")
    update_passives(world, content, 0, only=person)
    return world, person


# --- the model --------------------------------------------------------------------------------------------------------------------------

def test_every_skill_is_core_a_monsters_or_belongs_to_a_line_or_a_family(base):
    for sid, spec in base.skills.items():
        if is_core(base, sid):
            assert skill_line(base, sid) is None
        elif spec.get("class"):
            assert spec["class"] in base.classes, sid
            assert skill_line(base, sid) in base.classes, sid
            assert tree_line(base, sid).startswith("Needs the "), sid
        else:
            assert spec.get("family"), f"{sid} belongs to no class and no family"


def test_the_line_of_a_class_is_its_basic_class(base):
    assert tree_root(base, "fighter") == "fighter"
    assert tree_root(base, "blademaster") == "fighter"
    assert tree_root(base, "warlord_of_blades") == "fighter"
    assert tree_root(base, "arcanist") == tree_root(base, "warlock") == "arcanist"


def test_a_class_skill_works_in_its_line_and_not_outside_it(base):
    assert in_tree(base, "fighter", "guard_break") and in_tree(base, "blademaster", "guard_break")   # (Sword Strike is a core skill of the Fighter since T17)
    assert not in_tree(base, "arcanist", "guard_break")
    assert tree_line(base, "guard_break") == "Needs the Fighter line."


def test_a_core_skill_and_a_monsters_skill_work_in_every_line(base):
    core = next(s for s, v in base.skills.items() if v.get("role") == "core" and v.get("class"))
    monster = next(s for s, v in base.skills.items() if v.get("monster"))
    for cls in ("fighter", "arcanist", "pikeman", "villager"):
        assert in_tree(base, cls, core) and in_tree(base, cls, monster)


def test_a_family_skill_works_in_every_class_of_the_family(base):
    sid = next(s for s, v in base.skills.items() if v.get("family") and not v.get("class") and v.get("role") != "core")
    family = base.skills[sid]["family"]
    inside = next(c for c, v in base.classes.items() if family in v.get("families", []))
    outside = next(c for c, v in base.classes.items() if family not in v.get("families", []))
    assert in_tree(base, inside, sid) and not in_tree(base, outside, sid)
    assert tree_line(base, sid) == f"Needs a {family.replace('_', ' ')} class."


# --- a class change ---------------------------------------------------------------------------------------------------------------------

def test_nothing_is_forgotten_on_a_class_change(content):
    world, p = hero(content)
    before = list(p.skills)
    change_class(world, content, p, "arcanist", 1)
    assert set(before) <= set(p.skills)


def test_a_skill_of_the_line_left_is_greyed_out_and_its_passive_stops(content):
    world, p = hero(content, cls="bard")   # (every passive of the Fighter is core since T17, and of the Brawler since T19)
    passive = next(s for s in p.skills if content.skills[s]["kind"] == "passive" and not is_core(content, s) and content.skills[s].get("class") == "bard")
    assert passive in p.active_skills
    change_class(world, content, p, "arcanist", 1)
    update_passives(world, content, 1, only=p)
    assert passive in p.skills and passive not in p.active_skills
    assert not usable_now(world, p, passive) and unmet_line(world, p, passive) == "Needs the Bard line."


def test_the_fight_menu_leaves_out_a_skill_of_another_line_and_counts_it(content):
    world, p = hero(content)
    active = next(s for s in p.skills if content.skills[s].get("ability") and content.skills[s].get("class") == "fighter" and not is_core(content, s))
    ability = content.skills[active]["ability"]
    change_class(world, content, p, "arcanist", 1)
    c = combatant_of_person(world, p)
    foe = copy.deepcopy(c)
    foe.key, foe.side, foe.name = "dummy", "foes", "Dummy"
    foe.max_hp = foe.hp = 300.0
    assert ability not in c.abilities and ability not in c.locked   # off, and not listed at all (the Skills window lists it)
    assert not [v for v in ability_views(content.abilities, c, [c], [foe], content.config["combat"]) if v["id"] == ability]
    assert active in off_line_skills(world, p)


def test_a_skill_of_another_line_gives_no_action(content):
    world, p = hero(content)
    acting = [s for s in p.skills if content.skills[s]["kind"] == "active" and content.skills[s].get("action") and content.skills[s].get("class") == "fighter"]
    if not acting:
        pytest.skip("no active fighter skill with an action in this content")
    action = content.skills[acting[0]]["action"]
    assert action in skill_actions(p, content, world)
    change_class(world, content, p, "arcanist", 1)
    assert action not in skill_actions(p, content, world)


def test_coming_back_wakes_the_skill_with_its_upgrade(content):
    world, p = hero(content, cls="bard")
    held = set(p.skills)
    change_class(world, content, p, "arcanist", 1)
    change_class(world, content, p, "bard", 2)
    update_passives(world, content, 2, only=p)
    assert held <= set(p.skills)
    passive = next(s for s in held if content.skills[s]["kind"] == "passive" and content.skills[s].get("class") == "bard" and not is_core(content, s)
                   and usable_now(world, p, s))
    assert passive in p.active_skills


def test_an_advanced_class_of_the_same_line_keeps_every_skill_working(content):
    world, p = hero(content, level=12)
    swordsman_skills = [s for s in p.skills if content.skills[s].get("class") == "fighter"]
    assert swordsman_skills
    change_class(world, content, p, "blademaster", 1)
    assert all(in_tree(content, p.cls, s) for s in swordsman_skills)
    assert preview(world, content, p, "blademaster")["skills"]["same_line"] is True


# --- what the screens are given --------------------------------------------------------------------------------------------------------

def test_the_class_card_says_what_would_grey_out_and_what_would_wake(content):
    world, p = hero(content)
    card = preview(world, content, p, "arcanist")["skills"]
    assert card["same_line"] is False and card["line_now"] == "Fighter" and card["line_new"] == "Arcanist"
    assert card["greyed"] and all(isinstance(x, str) for x in card["greyed"]) and card["woken"] == []
    change_class(world, content, p, "arcanist", 1)
    back = preview(world, content, p, "fighter")["skills"]
    assert back["woken"] and set(back["woken"]) == set(card["greyed"])


def test_the_skill_screen_lists_the_skills_kept_from_another_line(content):
    world, p = hero(content)
    assert skilltree.other_lines(world, content, p) == []
    change_class(world, content, p, "arcanist", 1)
    groups = skilltree.other_lines(world, content, p)
    assert "Fighter" in [g["label"] for g in groups]   # (the martial family's own skills grey out too: they work only in a martial class)
    line = next(g for g in groups if g["label"] == "Fighter")
    assert all(n["status"] == "learned" and n["unmet"] == "Needs the Fighter line." for n in line["nodes"])
    assert [n["level"] for n in line["nodes"]] == sorted(n["level"] for n in line["nodes"])


def test_a_passive_of_another_line_is_not_in_the_fight_list(content):
    world, p = hero(content)
    before = {r["id"] for r in skill_rank.passives_of(world, p)}
    change_class(world, content, p, "arcanist", 1)
    listed = {r["id"] for r in skill_rank.passives_of(world, p)}
    off = set(off_line_skills(world, p))
    assert off and not (listed & off)
    assert before - listed, "the passives of the old line left the list"


def test_the_skill_book_says_which_skills_the_character_holds_and_which_are_off(content, monkeypatch):
    from worldgod import session
    world, p = hero(content, cls="brawler")   # (the Fighter's own skills are core or work in every martial line)
    change_class(world, content, p, "arcanist", 1)
    monkeypatch.setattr(session, "current", lambda: (world, content))
    monkeypatch.setitem(session._state["characters"], "p1", p.id)
    book = session.skill_browse(cls="brawler", player_id="p1")["class"]
    held = [n for c in book["branch"]["clusters"] for n in c["nodes"] if n.get("held") and n.get("unmet")]
    assert held and all(n["unmet"] == "Needs the Brawler line." for n in held)
    one = session.skill_browse(skill=held[0]["id"], player_id="p1")["skill"]
    assert one["held"] is True and one["unmet"] == "Needs the Brawler line."
    assert "held" not in session.skill_browse(skill=held[0]["id"])["skill"]   # without a player the book is the same catalogue as before


def test_an_upgrade_is_kept_for_a_return(content):
    from worldgod.skills import replaced
    sid = "battle_rhythm_ii"   # (no skill of a line has an upgrade since T19; a family skill's upgrade is kept for a return to the family in the same way)
    base = content.skills[sid]["upgrade_of"]
    assert not is_core(content, sid) and not is_core(content, base)
    world, p = hero(content, cls="fighter")
    p.skills = [x for x in p.skills if x not in (sid, base)] + [base, sid]
    change_class(world, content, p, "arcanist", 1)
    assert base in p.skills and sid in p.skills and base in replaced(content, p)
    assert not usable_now(world, p, sid)
    change_class(world, content, p, "fighter", 2)
    assert base in p.skills and sid in p.skills and in_tree(content, p.cls, sid) and base in replaced(content, p)
