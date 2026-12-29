"""The Sacred Armsman (sacred.py, the Holy Champion System quest's reward): the oath sworn at the Sacred Rite, the special class it opens in one character's Reclass list,
the skills of each oath, Her Chosen Foe against the other side, and the goddess's favour (counted and shown; nothing acts on it yet)."""
from types import SimpleNamespace

import pytest

from test_g14_t37_quests import CONTENT_DIR, _plain_world
from worldgod import gear, progression, reclass, sacred, skills
from worldgod.combat import Combatant, alignment_of, combatant_of_person, stat_mod
from worldgod.content import load_content
from worldgod.schedule import day_beats


def _sworn_armsman(goddess="order", relic="lumenveil", level=15):
    """A player's character who swore to the goddess and took the class, holding her blessed weapon."""
    world, content, hero = _plain_world(level=level)
    gear.give_relic(world, content, hero.id, relic)
    sacred.swear(world, content, hero, goddess)
    progression.change_class(world, content, hero, sacred.CLASS_ID, world.cycle)
    item = next(g for g in world.gear.values() if g.relic == relic)
    for g in gear.worn_items(world, hero.id):
        if g.slot == "right_hand":
            g.stowed = True
    item.stowed = False
    from worldgod.cycle import refresh_passives
    refresh_passives(world, content, hero, world.cycle)
    return world, content, hero, item


def _foe(alignment):
    return Combatant(key="foe", name="foe", side="foes", hp=10.0, max_hp=10.0, attack=1.0, armour=0.0, speed=1.0, alignment=alignment)


# --- the class in the content ------------------------------------------------------------------------------------------------------------------------------

def test_the_class_is_special_opened_by_a_quest_in_both_families_and_grows_a_in_every_stat():
    content = load_content(CONTENT_DIR)
    spec = content.classes["sacred_armsman"]
    assert spec["special"] and spec["unlocked_by"] == "holy_champion"
    assert spec["families"] == ["martial", "faith"] and set(spec["grades"].values()) == {"A"}
    assert "sacred_armsman" not in progression.class_children(content, "fighter")


def test_the_oath_skills_and_the_vows_are_where_the_design_puts_them():
    content = load_content(CONTENT_DIR)
    s = content.skills
    assert (s["sacred_strike_order"]["sworn"], s["sacred_strike_chaos"]["sworn"]) == ("order", "chaos")
    assert s["sacred_strike_order"]["label"] == s["sacred_strike_chaos"]["label"] == "Sacred Strike"
    assert {s[k]["choice"] for k in ("sacred_spell_book", "blessed_guard")} == {"first_vow"} and s["blessed_guard"]["level"] == 20
    assert {s[k]["choice"] for k in ("sacred_focus", "blessed_ward")} == {"second_vow"} and s["blessed_ward"]["level"] == 30
    assert s["her_chosen_foe"]["gear"] == "relic" and skills.weapon_line(content, "her_chosen_foe") == "Needs a blessed weapon."


# --- the oath and the Reclass list -------------------------------------------------------------------------------------------------------------------------

def test_swearing_sets_the_oath_and_her_faith_and_opens_the_class_to_that_character_only():
    world, content, hero = _plain_world()
    other = next(p for p in world.npcs.values() if p.id != hero.id and content.classes.get(p.cls, {}).get("caste") == "combat")
    assert not reclass.learnable(content, "sacred_armsman", hero)
    assert progression.prerequisites_met(world, hero, "sacred_armsman") == "opened only by a quest"
    line = sacred.swear(world, content, hero, "chaos")
    assert (hero.sworn, hero.sworn_to, hero.faith) == ("chaos", "chaos", "chaos")
    assert "Nyxara" in line and "Reclass" in line and sacred.unlocked(hero) == {"sacred_armsman"}
    assert reclass.learnable(content, "sacred_armsman", hero) and progression.prerequisites_met(world, hero, "sacred_armsman") is None
    assert not reclass.learnable(content, "sacred_armsman", other) and not reclass.learnable(content, "sacred_armsman")   # a CPU's list never has it
    assert any(e.kind == "sacred" and e.actor == hero.id for e in world.events)
    with pytest.raises(ValueError):
        sacred.swear(world, content, hero, "nobody")
    row = next(r for r in reclass.desk_rows(world, content, hero) if r["id"] == "sacred_armsman")
    assert row["families"] == ["martial", "faith"] and row["tier"] == "advanced"   # the desk names both families (the page says "Martial and Faith")
    assert not any(r["id"] == "sacred_armsman" for r in reclass.desk_rows(world, content, other))


def test_a_sworn_armsman_learns_the_strike_of_their_oath_only():
    world, content, hero, _ = _sworn_armsman("order")
    assert hero.cls == "sacred_armsman"
    assert "sacred_strike_order" in hero.skills and "sacred_strike_chaos" not in hero.skills
    assert "devotion" in hero.skills and "fortitude" in hero.skills   # a faith family skill and a martial one: both families are open
    hero.level = 10
    skills.learn(world, hero, content)
    assert "halvetias_mercy" in hero.skills and "nyxaras_ruin" not in hero.skills


def test_the_first_vow_is_a_choice_offered_at_level_20():
    world, content, hero, _ = _sworn_armsman("chaos", "riftbrand")
    hero.level = 20
    skills.learn(world, hero, content)
    pick = next(p for p in hero.pending_picks if p["id"] == "slot:first_vow")
    assert {o["id"] for o in pick["options"]} == {"sacred_spell_book", "blessed_guard"}


# --- Her Chosen Foe ------------------------------------------------------------------------------------------------------------------------------------

def test_her_chosen_foe_strikes_the_other_side_harder_with_a_blessed_weapon_in_hand():
    world, content, hero, item = _sworn_armsman("order")
    me = combatant_of_person(world, hero, "party")
    assert stat_mod(me, "attack", "blow", "melee", "slashing", _foe("chaos")) == pytest.approx(0.1)
    assert stat_mod(me, "attack", "blow", "melee", "slashing", _foe("order")) == 0.0
    assert stat_mod(me, "attack", "blow", "melee", "slashing", _foe("")) == 0.0
    item.stowed = True   # the blessed weapon put away: the passive is off
    from worldgod.cycle import refresh_passives
    refresh_passives(world, content, hero, world.cycle)
    bare = combatant_of_person(world, hero, "party")
    assert stat_mod(bare, "attack", "blow", "melee", "slashing", _foe("chaos")) == 0.0


def test_the_sides_of_monsters_and_people():
    content = load_content(CONTENT_DIR)
    assert alignment_of(content, SimpleNamespace(monster_line="zombie", cls="")) == "chaos"
    assert alignment_of(content, SimpleNamespace(monster_line="blue_slime", cls="")) == ""
    assert alignment_of(content, SimpleNamespace(monster_line="", cls="blademaster")) == "order"
    from worldgod.wild import combatant_of_stage
    first = content.monsters["skeleton"]["stages"][0]["id"]
    assert combatant_of_stage(content, "skeleton", first, "s", "Skeleton").alignment == "chaos"


# --- favour ----------------------------------------------------------------------------------------------------------------------------------------------

def test_favour_rises_with_her_side_falls_twice_as_fast_with_the_other_is_held_and_drifts_home():
    world, content, hero = _plain_world()
    sacred.count_act(world, content, hero, {"tags": ["order"]})   # not sworn: nothing
    assert hero.favour == 0.0
    sacred.swear(world, content, hero, "order")
    sacred.count_act(world, content, hero, {"tags": ["order"]}, times=3)
    sacred.count_act(world, content, hero, {"tags": ["chaos", "hunt"]})
    sacred.count_act(world, content, hero, {"tags": ["hunt"]})
    assert sacred.favour(world, content, hero) == pytest.approx(1.0)
    for _ in range(30):
        sacred.count_act(world, content, hero, {"tags": ["chaos"]})
    assert sacred.favour(world, content, hero) == -sacred.FAVOUR_CAP
    world.cycle += 3 * day_beats(content)
    assert sacred.favour(world, content, hero) == pytest.approx(-sacred.FAVOUR_CAP + 3)
    view = sacred.oath_view(world, content, hero)
    assert view["goddess"] == world.goddesses["order"].name and view["side"] == "order" and view["word"] == "Wrathful"


def test_a_world_from_before_the_class_adopts_it_and_can_take_it():
    import copy
    world, content, hero = _plain_world()
    world.content = copy.deepcopy(world.content)
    old = world.content
    old.classes.pop("sacred_armsman")
    for sid in [s for s, spec in old.skills.items() if spec.get("class") == "sacred_armsman"]:
        old.skills.pop(sid)
        old.abilities.pop(sid, None)
        old.actions.pop(sid, None)
    old.monsters["zombie"].pop("side")
    sacred.adopt(world, content)
    sacred.adopt(world, content)   # idempotent
    assert "sacred_armsman" in old.classes and "sacred_strike_order" in old.skills and "nyxaras_ruin" in old.abilities and "halvetias_mercy" in old.actions
    assert old.monsters["zombie"]["side"] == "chaos"
    sacred.swear(world, old, hero, "order")
    progression.change_class(world, old, hero, "sacred_armsman", world.cycle)
    assert "sacred_strike_order" in hero.skills


def test_someone_who_swore_nothing_has_no_oath_to_show():
    world, content, hero = _plain_world()
    assert sacred.oath_view(world, content, hero) is None and sacred.favour(world, content, hero) == 0.0
