"""G14 T23 (docs/CLASS_TREES_G14.md, section 7): format 13, the class trees. An old world (carrying the old class, skill, spell, ability and action tables) is moved to the current
ones when it is loaded with the current content: classes and skills renamed, dead ids dropped, removed spells refunded as picks, the carried tables and config swapped in, and each
living person learns what their level now gives. A world given no content stays as it was and is marked, so a later load can finish."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import saves
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content, validate_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
OLD_CLASSES = ("conjurer", "swordsman", "skirmisher", "duelist")


@pytest.fixture(scope="module")
def current():
    return load_content(CONTENT_DIR)


def people(world, cls="villager", n=3):
    return [p for p in sorted(world.npcs.values(), key=lambda p: p.id) if p.cls == cls and not p.controlled_by and not p.away][:n]


def old_world(seed="t23"):
    """A world as a format 12 build wrote it: its own content holds the old class ids and tables, and lacks what G14 added to the config and the home rules."""
    world = build_world(load_content(CONTENT_DIR), seed)
    mine = world.content
    for old, new in (("conjurer", "arcanist"), ("swordsman", "fighter"), ("skirmisher", "rogue"), ("duelist", "rogue")):
        mine.classes[old] = copy.deepcopy(mine.classes[new])
    del mine.classes["arcanist"], mine.classes["fighter"]
    cfg = mine.config
    cfg["guild"]["training"] = ["swordsman" if c == "fighter" else c for c in cfg["guild"]["training"]]
    cfg["new_game"]["start_class"] = "swordsman"
    cfg["combat"].pop("shock_stun")
    cfg["gear"]["enhancement"]["crafters"] = [c for c in cfg["gear"]["enhancement"]["crafters"] if c != "rune_master"]
    mine.places["homes"]["by_class"] = [r for r in mine.places["homes"]["by_class"] if "family" not in r]
    mine.spells["mend_touch"] = copy.deepcopy(mine.spells["warding_touch"])   # a spell G14 removed
    mine.skills["conjurer_identity"] = {"class": "conjurer", "level": 1, "kind": "passive", "label": "Spark Mind", "description": "x", "gear": "any", "mp": 0, "effect": {"attack": 0.01}}   # a skill G14 removed
    return world


def test_the_format_is_13_and_the_step_is_registered():
    assert saves.FORMAT_VERSION >= 13 and 12 in saves.MIGRATIONS and saves.MIGRATIONS[12]


def test_a_conjurer_becomes_an_arcanist_and_keeps_its_spells(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level = "conjurer", 12
    p.class_history, p.class_log = {"conjurer": 12}, [("conjurer", 1)]
    p.known_spells = ["spark_dart", "flame_bolt"]
    p.skills = ["conjurer_spell_book"]
    saves.migrate(world, 12, current)
    assert p.cls == "arcanist" and p.class_history == {"arcanist": 12} and p.class_log == [("arcanist", 1)]
    assert p.known_spells == ["spark_dart", "flame_bolt"] and "conjurer_spell_book" in p.skills
    assert "conjurer" not in world.content.classes and "arcanist" in world.content.classes


def test_a_person_who_held_both_skirmisher_and_duelist_becomes_a_rogue_with_the_higher_level(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level = "duelist", 20
    p.class_history = {"skirmisher": 14, "duelist": 20}
    p.class_log = [("skirmisher", 1), ("duelist", 15)]
    saves.migrate(world, 12, current)
    assert p.cls == "rogue" and p.class_history == {"rogue": 20} and p.class_log == [("rogue", 1)]
    q = people(world)[1]
    q.cls, q.level, q.class_history, q.class_log = "skirmisher", 30, {"skirmisher": 30, "duelist": 9}, [("duelist", 1), ("skirmisher", 10)]
    saves.migrate(world, 12, current)   # a second pass changes nothing
    assert q.class_history == {"rogue": 30} and p.class_history == {"rogue": 20}


def test_a_swordsman_becomes_a_fighter_and_an_old_skill_id_is_renamed(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level, p.class_history = "swordsman", 10, {"swordsman": 10}
    p.skills, p.active_skills, p.skill_levels = ["swordsmans_drill"], ["swordsmans_drill"], {"swordsmans_drill": 3}
    saves.migrate(world, 12, current)
    assert p.cls == "fighter" and "fighters_drill" in p.skills and "swordsmans_drill" not in p.skills
    assert p.skill_levels.get("fighters_drill") == 3 and "swordsmans_drill" not in p.skill_levels


def test_a_removed_skill_is_dropped_and_nothing_dangles(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level = "conjurer", 5
    p.skills, p.active_skills, p.skill_levels = ["conjurer_identity", "conjurer_spell_book"], ["conjurer_identity"], {"conjurer_identity": 1, "conjurer_spell_book": 2}
    saves.migrate(world, 12, current)
    assert "conjurer_identity" not in p.skills + p.active_skills and "conjurer_identity" not in p.skill_levels and "conjurer_spell_book" in p.skills
    for q in list(world.npcs.values()) + list(world.dead.values()):
        assert all(s in world.content.skills for s in q.skills + q.active_skills), q.id
        assert all(s in world.content.spells for s in q.known_spells), q.id


def test_a_removed_spell_is_refunded_as_a_pick_and_its_focus_as_focus_picks(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level = "conjurer", 12
    p.skills, p.known_spells, p.focus = ["conjurer_spell_book", "conjurer_spell_focus"], ["mend_touch", "spark_dart"], {"mend_touch": 2, "spark_dart": 1}
    p.spell_picks = p.focus_picks = 0
    saves.migrate(world, 12, current)
    assert "mend_touch" not in p.known_spells and "mend_touch" not in p.focus and p.known_spells[0] == "spark_dart"
    assert len(p.known_spells) + p.spell_picks >= 2   # the pick came back (a computer-played person spends it at once on a spell they can cast)
    assert sum(p.focus.values()) + p.focus_picks >= 3   # spark_dart's one tier and the two of the removed spell


def test_a_players_refunded_pick_is_offered_not_given(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level, p.controlled_by = "conjurer", 12, "p1"
    p.skills, p.known_spells, p.pending_picks, p.spell_picks = ["conjurer_spell_book"], ["mend_touch"], [], 0
    saves.migrate(world, 12, current)
    assert p.known_spells == [] and p.spell_picks == 0
    assert [pick["kind"] for pick in p.pending_picks] == ["spell"] and p.pending_picks[0]["options"]
    assert len({pick["id"] for pick in p.pending_picks}) == len(p.pending_picks)


def test_a_waiting_pick_loses_the_options_that_no_longer_exist(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level, p.controlled_by = "conjurer", 12, "p1"
    p.skills = ["conjurer_spell_book"]
    p.pending_picks = [{"id": "spell:0:1", "kind": "spell", "label": "Choose a spell", "options": [{"id": "mend_touch", "label": "x"}, {"id": "spark_dart", "label": "y"}]}]
    saves.migrate(world, 12, current)
    assert [o["id"] for o in p.pending_picks[0]["options"]] == ["spark_dart"]


def test_the_carried_content_takes_the_current_tables_and_config(current):
    world = old_world()
    saves.migrate(world, 12, current)
    mine = world.content
    assert set(mine.classes) == set(current.classes) and set(mine.skills) == set(current.skills) and set(mine.spells) == set(current.spells)
    assert set(mine.abilities) == set(current.abilities) and set(mine.actions) == set(current.actions) and mine.monsters.keys() == current.monsters.keys()
    assert mine.config["combat"]["shock_stun"] == 0.25 and "rune_master" in mine.config["gear"]["enhancement"]["crafters"]
    assert "swordsman" not in mine.config["guild"]["training"] and "fighter" in mine.config["guild"]["training"] and mine.config["new_game"]["start_class"] == "fighter"
    assert validate_content(mine) == []
    assert mine is not current and mine.classes is not current.classes   # a copy, so the world's own content is its own


def test_the_home_rules_for_the_faith_priests_are_added_before_the_combat_cottage(current):
    world = old_world()
    saves.migrate(world, 12, current)
    rules = world.content.places["homes"]["by_class"]
    assert rules == current.places["homes"]["by_class"]
    again = copy.deepcopy(world.content.places["homes"]["by_class"])
    saves.migrate(world, 12, current)
    assert world.content.places["homes"]["by_class"] == again   # not added twice


def test_an_archmage_keeps_the_class(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level, p.class_history = "archmage", 70, {"conjurer": 30, "archmage": 70}
    saves.migrate(world, 12, current)
    assert p.cls == "archmage" and p.class_history == {"arcanist": 30, "archmage": 70}


def test_a_monster_skill_that_a_class_skill_now_uses_is_renamed(current):
    world = old_world()
    world.content.skills["called_shot"] = {"level": 1, "kind": "active", "label": "Called Shot", "description": "x", "gear": "any", "mp": 0}   # the armed ape's, owned by no class
    p = people(world)[0]
    p.skills, p.active_skills = ["called_shot"], []
    saves.migrate(world, 12, current)
    assert p.skills == ["armed_called_shot"] or "armed_called_shot" in p.skills
    assert "called_shot" not in p.skills


def test_every_living_person_learns_what_their_class_and_level_now_give(current):
    world = old_world()
    p = people(world)[0]
    p.cls, p.level, p.class_history, p.skills = "swordsman", 30, {"swordsman": 30}, []
    saves.migrate(world, 12, current)
    held = {s for s in p.skills if current.skills[s].get("class") == "fighter"}
    assert held and all(current.skills[s]["level"] <= 30 for s in held)


def test_a_person_of_an_unchanged_class_fights_with_the_same_numbers(current):
    world = old_world()
    smiths = people(world, "blacksmith", 2) or people(world, "villager", 2)
    before = [combatant_of_person(world, p) for p in smiths]
    saves.migrate(world, 12, current)
    after = [combatant_of_person(world, p) for p in smiths]
    for a, b in zip(before, after):
        assert (a.max_hp, a.attack, a.armour, a.speed, a.ward) == pytest.approx((b.max_hp, b.attack, b.armour, b.speed, b.ward))


def test_without_the_current_content_the_world_stays_as_it_was_and_is_marked(tmp_path, monkeypatch, current):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world = old_world()
    p = people(world)[0]
    p.cls, p.level, p.class_history = "conjurer", 8, {"conjurer": 8}
    monkeypatch.setattr(saves, "FORMAT_VERSION", 12)
    saves.save(world, "old")
    monkeypatch.setattr(saves, "FORMAT_VERSION", 13)
    loaded = saves.load("old")   # no content: nothing to take the trees from
    assert loaded.migrated_from == 12 and loaded.world.g14_pending is True
    assert loaded.world.npcs[p.id].cls == "conjurer" and "conjurer" in loaded.world.content.classes
    saves.save(loaded.world, "still-old")   # saved as format 13 and marked
    again = saves.load("still-old", current)   # a later load that has the content finishes it
    q = again.world.npcs[p.id]
    assert q.cls == "arcanist" and again.world.g14_pending is False and "arcanist" in again.world.content.classes
    assert saves.load("still-old", current).world.g14_pending is False   # and a world already moved is not moved again


def test_an_old_save_loads_with_the_current_content_and_the_world_runs_on(tmp_path, monkeypatch, current):
    from worldgod import cycle
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world = old_world()
    for p in people(world, n=2):
        p.cls = "swordsman"
    monkeypatch.setattr(saves, "FORMAT_VERSION", 12)
    saves.save(world, "twelve")
    monkeypatch.setattr(saves, "FORMAT_VERSION", 13)
    loaded = saves.load("twelve", current)
    assert loaded.migrated_from == 12 and loaded.world.g14_migrated is True
    for _ in range(3):
        cycle.run_cycle(loaded.world, loaded.world.content)
    assert all(p.cls in loaded.world.content.classes for p in loaded.world.npcs.values())


def test_an_old_build_fingerprint_is_told_from_the_new_one(tmp_path, monkeypatch, current):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world = old_world()
    monkeypatch.setattr(saves, "build_fingerprint", lambda root=None: "old-build")
    saves.save(world, "fp")
    monkeypatch.undo()
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    assert saves.load("fp", current).same_build is False
