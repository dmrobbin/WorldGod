"""The Elemental Avatar: a special class the System's Elemental Avatar quest opens to a character who knows every Fire Mage, Ice Mage and Lightning Mage spell (trigger knows_spells,
reward unlock). Its own pieces of the engine: Elemental Tide (`mana_tide`, a share of the mana pool back every other turn) and Final Genesis (`mp_all`: it needs a full pool and spends it)."""
import copy
import random

import pytest

from test_g14_t12_engine import f, go, lone, spell
from test_g14_t37_quests import CONTENT_DIR, _plain_world
from worldgod import progression, quests, reclass, sacred
from worldgod.combat import ability_views, spell_cost
from worldgod.content import load_content

LINES = ("fire_mage", "ice_mage", "lightning_mage")


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _mage(level=30):
    world, content, hero = _plain_world(level=level, cls="arcanist")
    return world, content, hero


def _learn_all(content, hero, but: str = ""):
    hero.known_spells = list(hero.known_spells) + [s for s, spec in sorted(content.spells.items()) if spec.get("line") in LINES and s != but and s not in hero.known_spells]


# --- the content ------------------------------------------------------------------------------------------------------------------------------------

def test_the_class_is_special_opened_by_its_quest_and_draws_on_every_element_line(content):
    spec = content.classes["elemental_avatar"]
    assert spec["special"] and spec["unlocked_by"] == "elemental_avatar" and spec["family"] == "arcane" and spec["tier"] == "epic"
    assert set(spec["spell_lines"]) >= {"arcanist", *LINES, "pyromancer", "cryosorcerer", "stormcaster", "elementalist", "elemental_avatar"}
    own = {s for s, sp in content.spells.items() if sp["line"] == "elemental_avatar"}
    assert own == {"flameward", "frostward", "stormward", "kindle_the_host", "winters_court", "thunder_chorus", "avatar_sunfall", "glacial_tomb", "heavens_lance", "final_genesis"}
    assert content.spells["final_genesis"]["level"] == 100 and content.spells["final_genesis"]["mp_all"] is True
    assert content.skills["elemental_tide"]["effect"] == {"mana_tide": 0.08}


def test_the_quest_is_valid_and_a_bad_unlock_or_spell_list_is_named(content):
    assert quests.problems(content) == []
    spec = content.system_quests["elemental_avatar"]
    assert spec["when"] == [{"knows_spells": list(LINES)}] and spec["reward"]["unlock"] == "elemental_avatar"
    bad = load_content(CONTENT_DIR)
    bad.system_quests["elemental_avatar"]["when"] = [{"knows_spells": ["no_such_line"]}]
    bad.system_quests["other"] = {**copy.deepcopy(spec), "name": "Other"}
    bad.system_quests["fake"] = {**copy.deepcopy(spec), "name": "Fake", "reward": {"unlock": "fighter"}}
    found = quests.problems(bad)
    assert any("system quest elemental_avatar" in p and "knows_spells" in p for p in found)
    assert any("system quest other" in p and "not this quest" in p for p in found)
    assert any("system quest fake" in p and "special class" in p for p in found)


# --- the quest ----------------------------------------------------------------------------------------------------------------------------------------

def test_the_quest_waits_until_every_spell_of_the_three_lines_is_known():
    world, content, hero = _mage()
    qid = f"system:elemental_avatar:{hero.id}:0"
    last = sorted(s for s, sp in content.spells.items() if sp["line"] == "lightning_mage")[-1]
    _learn_all(content, hero, but=last)
    quests.offer_for(world, content, hero)
    assert qid not in world.adv_quests, "one spell short: not yet"
    hero.known_spells.append(last)
    quests.offer_for(world, content, hero)
    assert world.adv_quests[qid].status == "offered"


def test_finishing_the_quest_opens_the_class_in_reclass():
    world, content, hero = _mage()
    _learn_all(content, hero)
    quests.offer_for(world, content, hero)
    quest = world.adv_quests[f"system:elemental_avatar:{hero.id}:0"]
    quests.system_apply(world, content, hero, "accept", quest.id)
    assert progression.prerequisites_met(world, hero, "elemental_avatar") == "opened only by a quest"
    quests.on_kills(world, content, hero, ["elemental_line"] * 3)
    assert quest.status == "done" and "elemental_avatar" in sacred.unlocked(hero)
    assert progression.prerequisites_met(world, hero, "elemental_avatar") is None
    assert "The Elemental Avatar is open to you in Reclass." in quest.reward.get("lines", [])
    assert any("Elemental Avatar opens in Reclass" in w for w in quests._reward_words(content, quest.reward, quest))


def test_a_save_made_before_the_class_gets_it_and_the_quest_on_load(content):
    world, _c, hero = _mage()
    mine = world.content
    for table, key in ((mine.classes, "elemental_avatar"), (mine.system_quests, "elemental_avatar"), (mine.spells, "final_genesis"), (mine.abilities, "final_genesis"), (mine.skills, "elemental_tide")):
        table.pop(key, None)
    mine.quests.pop("elite_roadside", None)
    mine.config["quests"].pop("elite", None)
    sacred.adopt(world, content)
    assert "elemental_avatar" in mine.classes and "elemental_avatar" in mine.system_quests and "elite_roadside" in mine.quests
    assert "final_genesis" in mine.spells and "final_genesis" in mine.abilities and "elemental_tide" in mine.skills and "elite" in mine.config["quests"]
    sacred.adopt(world, content)   # idempotent
    assert mine.classes["elemental_avatar"] == content.classes["elemental_avatar"]


# --- the engine ---------------------------------------------------------------------------------------------------------------------------------------

def test_elemental_tide_gives_mana_back_every_other_turn(content):
    me = f("me", "party", mp=10.0, mp_max=100.0, ak={"mana_tide": 0.08})
    res, events, c, live = go(content, [me], [f("foe", "foes", attack=0.0, speed=1.0)], rounds=4)
    gains = [line for line in live["log"] if line.startswith("me draws back")]
    assert gains == ["me draws back 8.0 mana.", "me draws back 8.0 mana."], "on the second and fourth turns"
    plain = f("me", "party", mp=10.0, mp_max=100.0)
    res2, _e, _c, live2 = go(content, [plain], [f("foe", "foes", attack=0.0, speed=1.0)], rounds=4)
    assert not any("draws back" in line for line in live2["log"])


def test_final_genesis_needs_a_full_pool_and_spends_all_of_it(content):
    spec = spell("Final Genesis", mp=0, mp_all=True, target="all_enemies", scale=12.0)
    me = f("me", "party", mp=50.0, mp_max=60.0, abilities=["genesis"])
    assert spell_cost(me, spec) == 60.0
    views = ability_views({"genesis": spec}, me, [me], [f("foe", "foes")], content.config["combat"])
    assert views[0]["usable"] is False and views[0]["mp"] == 60.0 and views[0]["reason"] == "Needs full mana (60). You have 50."
    me.mp = 60.0
    assert ability_views({"genesis": spec}, me, [me], [f("foe", "foes")], content.config["combat"])[0]["usable"] is True
    res, events, me, foe = lone(content, "genesis", spec, me=f("me", "party", mp=60.0, mp_max=60.0, abilities=["genesis"]))
    assert res.mp["me"] == pytest.approx(0.0) and res.hp["foe"] < 1000.0
