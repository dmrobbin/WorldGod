"""K1: combat names a move after the skill that gives it, one entry for a move however many skills give it, and no monster a player can grow into holds two actives on one move.

Before: combat read the ability's label, so a Chick's Chick Peck showed as Quick Knife (fifteen skills share that move), and an Evil chicken that carried two skills on it listed the move twice."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import creation, monster_player as mp, monsters, session
from worldgod.combat import ability_views, combatant_of_person, fight
from worldgod.content import build_world, load_content
from worldgod.model import NPC

ROOT = Path(__file__).resolve().parents[1]
GEAR = [{"category": "martial_weapon", "material": "iron", "grade": "E"}, {"category": "light_armour", "material": "wool", "grade": "E"}]
PLAYER = "p1"


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


def _monster(content, line, stage_ids, seed="k1"):
    """A creature of the line, put through the named stages in order (their skills taught as an evolution teaches them)."""
    from worldgod.character import initialise
    world = build_world(content, seed)
    person = NPC(id="mon", name="Mon", faction=None, region=sorted(world.regions)[0], archetype="brood_spawn", protected=False, cls="brood_spawn", order_affinity=5.0)
    world.npcs[person.id] = person
    initialise(person, monsters.growth_class(content, content.classes["brood_spawn"], line, content.monsters[line]["stages"][0]["id"]), world, content, 8)
    monsters.start_line(content, person, line, 0)
    for lid, sid in stage_ids:
        stage = next(s for s in content.monsters[lid]["stages"] if s["id"] == sid)
        person.biomass = float(stage.get("cost", 0))
        person.monster_line = lid
        monsters.evolve(content, person, stage, 0)
    return world, person


def _views(content, world, person):
    c = combatant_of_person(world, person)
    foe = copy.deepcopy(c)
    foe.key, foe.side = "foe", "foes"
    return c, ability_views(content.abilities, c, [c], [foe])


def test_a_chick_is_shown_its_own_move_by_name(content):
    world, chick = _monster(content, "chick", [])
    c, views = _views(content, world, chick)
    labels = [v["label"] for v in views]
    assert "Chick Peck" in labels and "Quick Knife" not in labels and "Fluff Up" in labels


def test_the_log_names_a_chicks_peck_after_the_skill_not_the_move(content):
    world, chick = _monster(content, "chick", [])
    foe = combatant_of_person(world, chick)
    foe.key, foe.side, foe.name = "wall", "foes", "Training dummy"
    foe.max_hp = foe.hp = 400.0
    me = combatant_of_person(world, chick)
    me.abilities = ["chick_peck"]   # only the peck, so the fight shows it
    result = fight(content, random.Random(3), [me], [foe], can_flee=False)
    text = "\n".join(result.log)
    assert "Chick Peck" in text and "Quick Knife" not in text


def test_an_evil_chicken_has_no_duplicate_entries_and_each_move_has_its_own_name(content):
    world, hen = _monster(content, "chick", [("evil_chicken", "evil_chicken")])
    c, views = _views(content, world, hen)
    ids = [v["id"] for v in views]
    assert len(ids) == len(set(ids)), ids
    labels = [v["label"] for v in views]
    assert len(labels) == len(set(labels)) and {"Chick Peck", "Evil Peck"} <= set(labels) and "Quick Knife" not in labels


def test_a_monster_that_replaces_a_skill_with_its_upgrade_names_the_upgrade(content):
    world, boss = _monster(content, "chick", [("evil_chicken", "evil_chicken"), ("evil_chicken", "cockatrice"), ("evil_chicken", "basilisk"), ("evil_chicken", "chimera")])
    c, views = _views(content, world, boss)
    labels = [v["label"] for v in views]
    assert "Chicken Talon" in labels and "Evil Peck" not in labels


# --- the collapse rule -------------------------------------------------------------------------------------------------------------------

def _two_on_one_move(content):
    """A copy of the content where two chick skills share one move."""
    content.skills["evil_peck"]["ability"] = content.skills["chick_peck"]["ability"]
    return content


def test_two_skills_on_one_move_are_one_entry_named_after_the_one_learned_last(content):
    content = _two_on_one_move(content)
    world, hen = _monster(content, "chick", [("evil_chicken", "evil_chicken")])
    assert hen.skills.index("chick_peck") < hen.skills.index("evil_peck")
    c, views = _views(content, world, hen)
    entries = [v for v in views if v["id"] == "chick_peck"]
    assert len(entries) == 1 and entries[0]["label"] == "Evil Peck"
    hen.skills.remove("chick_peck")
    hen.skills.append("chick_peck")   # now the Chick's skill was learned last
    c, views = _views(content, world, hen)
    assert [v["label"] for v in views if v["id"] == "chick_peck"] == ["Chick Peck"]


def test_a_move_keeps_the_place_of_the_first_skill_that_gave_it(content):
    content = _two_on_one_move(content)
    world, hen = _monster(content, "chick", [("evil_chicken", "evil_chicken")])
    c = combatant_of_person(world, hen)
    assert c.abilities.count("chick_peck") == 1
    assert c.abilities.index("chick_peck") == min(i for i, a in enumerate(c.abilities) if a == "chick_peck")


def test_a_skill_that_needs_a_weapon_in_hand_follows_the_same_rule(content):
    """Two skills on one move, one usable and one locked: the move is shown once, usable (not also greyed)."""
    content = copy.deepcopy(content)
    world, hen = _monster(content, "chick", [("evil_chicken", "evil_chicken")])
    content.skills["evil_peck"]["ability"] = content.skills["chick_peck"]["ability"]
    content.skills["evil_peck"]["gear"] = "martial_weapon"   # asks a weapon a chicken does not hold
    c = combatant_of_person(world, hen)
    assert "chick_peck" in c.abilities and "chick_peck" not in c.locked


# --- a class skill is named after itself ------------------------------------------------------------------------------------------------------

def test_a_swordsmans_sword_strike_is_named_sword_strike_in_the_seat_view_and_the_log(content):
    world = build_world(content, "k1-sword")
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["fighter"], "level": 5, "gear": GEAR}, "p1-character-x", "capital", player_id=PLAYER)
    assert "sword_strike" in hero.skills
    c = combatant_of_person(world, hero)
    assert c.ability_names["sword_strike"] == "Sword Strike"
    foe = copy.deepcopy(c)
    foe.key, foe.side, foe.name = "dummy", "foes", "Dummy"
    foe.max_hp = foe.hp = 300.0
    foe.abilities = []
    assert "Sword Strike" in [v["label"] for v in ability_views(content.abilities, c, [c], [foe])]
    result = fight(content, random.Random(5), [c], [foe], can_flee=False)
    text = "\n".join(result.log)
    assert "Sword Strike" in text and "Power Strike" not in text


# --- the content: no creature a player can grow into holds two actives on one move ----------------------------------------------------------------------

def _paths(content):
    lines = content.monsters

    def walk(line, idx, held, path):
        stage = lines[line]["stages"][idx]
        held = dict(held)
        for sk in stage["skills"]:
            if sk.get("upgrade_of"):
                held.pop(sk["upgrade_of"], None)
        for sk in stage["skills"]:
            held[sk["id"]] = sk
        path = path + [f"{line}/{stage['id']}"]
        yield path, held
        if idx + 1 < len(lines[line]["stages"]):
            yield from walk(line, idx + 1, held, path)
        for ref in stage.get("branches") or []:
            other, _, sid = ref.partition("/")
            yield from walk(other, [s["id"] for s in lines[other]["stages"]].index(sid), held, path)

    for start in mp.starting_lines(content):
        yield from walk(start, 0, {}, [])


def test_no_monster_path_a_player_can_take_holds_two_actives_on_one_move(base):
    bad = []
    for path, held in _paths(base):
        by = {}
        for sid, sk in held.items():
            if sk["kind"] == "active":
                by.setdefault(sk["ability"], []).append(sid)
        bad += [(path[-1], ab, sids) for ab, sids in by.items() if len(sids) > 1]
    assert bad == [], bad[:5]


def test_an_upgrade_that_replaces_a_skill_gives_a_different_move(base):
    bad = []
    for lid, line in base.monsters.items():
        skills = {sk["id"]: sk for st in line["stages"] for sk in st["skills"]}
        for st in line["stages"]:
            for sk in st["skills"]:
                old = sk.get("upgrade_of")
                if old in skills and sk["kind"] == "active" and skills[old].get("ability") == sk.get("ability"):
                    bad.append((lid, sk["id"], old))
    assert bad == []


# --- F1/F4: a class skill is its own move ---------------------------------------------------------------------------------------------------

def test_no_class_skill_shares_an_ability_with_another_skill(base):
    """Two skills on one ability show as one move in a fight. A class skill has its own ability, named after it; only monster skills may share one among themselves."""
    users: dict = {}
    for sid, sk in base.skills.items():
        if sk.get("ability"):
            users.setdefault(sk["ability"], []).append(sid)
    shared = {a: ids for a, ids in users.items() if len(ids) > 1 and any(base.skills[i].get("class") for i in ids)}
    assert shared == {}, shared


# G14 T1: one name per skill, across every class skill and spell (docs/CLASS_TREES_G14.md section 5)

def _norm(label: str) -> str:
    """A label as a player would tell it apart: case, '&' and punctuation do not make a different name."""
    import re
    return re.sub(r"[^a-z0-9]+", " ", label.lower().replace("&", " and ")).strip()


def label_collisions(content) -> dict:
    """Every label two or more class skills or spells share, beyond what config `skills.shared_labels` allows. Monster skills are
    not class skills (a monster's moves are checked by the path tests above); abilities are not named to the player when a skill gives them."""
    holders: dict = {}
    for sid, sk in content.skills.items():
        if not sk.get("monster"):
            holders.setdefault(_norm(sk.get("label", sid)), []).append("skill " + sid)
    for sid, sp in content.spells.items():
        holders.setdefault(_norm(sp["label"]), []).append("spell " + sid)
    allowed = {_norm(e["label"]): int(e["max"]) for e in content.config["skills"].get("shared_labels", [])}
    return {label: ids for label, ids in holders.items() if len(ids) > allowed.get(label, 1)}


def test_every_class_skill_and_spell_has_its_own_name(base):
    assert label_collisions(base) == {}


def test_a_declared_shared_label_has_a_reason_and_a_cap(base):
    for entry in base.config["skills"]["shared_labels"]:
        assert entry["label"] and entry["why"] and int(entry["max"]) >= 2, entry


def test_a_new_duplicate_is_caught_even_when_only_the_case_differs(content):
    content.skills["twin_a"] = {"class": "fighter", "level": 1, "kind": "passive", "label": "Hit And Run"}
    found = label_collisions(content)
    assert list(found) == ["hit and run"] and "skill twin_a" in found["hit and run"]


def test_the_declared_exception_is_a_cap_not_a_licence(content):
    for sid in [s for s, v in content.skills.items() if str(v.get("label", "")).lower() == "smite"]:   # the two Clerics' Smites already use the cap (G14 T21)
        del content.skills[sid]
    for i in range(3):
        content.skills[f"smite_{i}"] = {"class": "fighter", "level": 1, "kind": "passive", "label": "Smite"}
    assert "smite" in label_collisions(content)
    del content.skills["smite_2"]
    assert "smite" not in label_collisions(content)
