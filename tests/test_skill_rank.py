"""U3 server side: the combat skill list's rows say where each move comes from and how it ranks (skill_rank), so the page groups and sorts with no rules of its own: source, from, rank,
rank_order, learned_level; passives in their own list; a skill whose gear is not worn comes through greyed with the engine's reason. View only: the fight itself is unchanged."""
import copy
from pathlib import Path

import pytest

from worldgod import combat, monsters, seat as seat_mod, skill_rank
from worldgod.combat import combatant_of_person
from worldgod.content import build_world, load_content
from worldgod.model import NPC

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def base():
    return load_content(ROOT / "content")


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


def _human(content, cls="blademaster", level=30, skills=()):
    from worldgod.character import initialise
    world = build_world(content, "u3-rank")
    person = NPC(id="hero", name="Hero", faction=None, region=sorted(world.regions)[0], archetype="adventurer", protected=False, cls=cls, order_affinity=5.0)
    world.npcs[person.id] = person
    initialise(person, content.classes[cls], world, content, level)
    person.skills = list(skills)
    person.active_skills = list(person.skills)
    return world, person


def _monster(content, line, stage_ids, seed="u3-rank"):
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


def _wait_view(world, person):
    """What the seat shows the page on this person's turn (the wait view), taken without waiting for an answer."""
    content = world.content
    me = combatant_of_person(world, person)
    foe = copy.deepcopy(me)
    foe.key, foe.side, foe.name = "foe", "foes", "Foe"
    seat = seat_mod.Seat()
    seen = {}

    def answer(self):
        seen["view"] = dict(self.view)
        return {"kind": "brace"}
    seat.__class__._wait, original = answer, seat_mod.Seat._wait
    try:
        combat._seat_turn(seat, [me, foe], combat._cfg(content), can_flee=False, abilities=content.abilities, world=world, person=person)(me, [me], [foe])
    finally:
        seat_mod.Seat._wait = original
    return seen["view"]


def _row(rows, ability):
    return next(r for r in rows if r["id"] == ability)


def test_a_human_with_two_classes_sorts_advanced_before_basic_and_higher_levels_first(content):
    world, hero = _human(content, skills=["sword_strike", "blademasters_strike", "sentinels_bash"])
    view = _wait_view(world, hero)
    tier = {"basic": 1, "advanced": 2, "epic": 3}
    strike = _row(view["abilities"], "blademasters_strike")
    assert strike["source"] == "class" and strike["from"] == "Blademaster" and strike["rank"] == "Advanced" and strike["learned_level"] == 1
    assert strike["rank_order"] == tier[content.classes["blademaster"]["tier"]] * 1000 + 1
    basic = _row(view["abilities"], "sword_strike")
    assert basic["from"] == "Fighter" and basic["rank"] == "Basic" and basic["learned_level"] == 1 and basic["rank_order"] == 1 * 1000 + 1
    ordered = sorted(view["abilities"], key=lambda r: -r["rank_order"])
    assert [r["id"] for r in ordered].index("blademasters_strike") < [r["id"] for r in ordered].index("sword_strike")   # an advanced class's skill before a basic one's
    assert all(set(r) >= {"source", "from", "rank", "rank_order", "learned_level"} for r in view["abilities"])


def test_within_one_class_the_higher_level_comes_first(content):
    world, hero = _human(content, skills=["blademasters_strike", "blade_storm"])
    rows = {r["id"]: r for r in _wait_view(world, hero)["abilities"]}
    assert rows["blade_storm"]["learned_level"] == 30 and rows["blademasters_strike"]["learned_level"] == 1
    assert rows["blade_storm"]["rank_order"] > rows["blademasters_strike"]["rank_order"]


def test_two_skills_on_one_move_are_one_row_that_carries_the_skill_learned_last(content):
    content.skills["sword_strike"]["ability"] = content.skills["blade_storm"]["ability"] = "power_strike"   # class skills have a move each now (F4); put two on one to test the merge
    world, hero = _human(content, skills=["sword_strike", "blade_storm"])   # both give power_strike: the fighter's at 1, the blademaster's at 30
    rows = [r for r in _wait_view(world, hero)["abilities"] if r["id"] == "power_strike"]
    assert len(rows) == 1 and rows[0]["from"] == "Blademaster" and rows[0]["learned_level"] == 30 and rows[0]["rank"] == "Advanced"
    assert rows[0]["label"] == "Blade Storm"   # named as before (K1)


def test_a_skill_whose_gear_is_not_worn_comes_through_greyed_with_the_reason(content):
    world, hero = _human(content, cls="sentinel", skills=["sentinels_bash"])   # (G13: a skill of another line is greyed for its line first)
    rows = _wait_view(world, hero)["abilities"]
    bash = _row(rows, content.skills["sentinels_bash"]["ability"])
    assert bash["usable"] is False and bash["reason"] == "Needs a shield in your left hand." and bash["from"] == "Sentinel" and bash["targets"] == []
    world, hero = _human(content, cls="fighter", skills=["sword_strike"])
    sword = _row(_wait_view(world, hero)["abilities"], "sword_strike")
    assert sword["usable"] is False and sword["reason"] == "Needs a martial weapon."   # the weapon in hand is the older rule, and still the same words


def test_a_skill_of_another_line_is_left_out_of_the_fight_list_and_counted(content):
    world, hero = _human(content, cls="fighter", skills=["shield_rush"])   # (not the Sentinel's Bash: a starred core skill works in every line)
    view = _wait_view(world, hero)
    assert content.skills["shield_rush"]["ability"] not in [a["id"] for a in view["abilities"]]
    assert view["off_line"] == 1


def test_spells_and_scrolls_have_their_own_source_and_scrolls_sort_last(content):
    book = next(sid for sid, s in content.skills.items() if s.get("spell_picks", 0) > 0 and s.get("class") in content.classes)
    world, hero = _human(content, cls="arcanist", level=30, skills=["sword_strike", book])
    hero.known_spells = ["spark_dart"]
    hero.inventory["scroll_spark_dart"] = 2
    view = _wait_view(world, hero)
    spell = _row(view["abilities"], "spark_dart")
    assert spell["source"] == "spell" and spell["from"] == "Arcanist" and spell["rank"] == "Basic" and spell["learned_level"] == 1 and spell["rank_order"] == 1001
    scroll = _row(view["scrolls"], "spark_dart")
    assert scroll["source"] == "scroll" and scroll["from"] == "Scroll" and scroll["rank_order"] == 0 and scroll["learned_level"] is None and scroll["qty"] == 2 and scroll["rank"] == "Basic"
    assert all(scroll["rank_order"] < r["rank_order"] for r in view["abilities"] if r["source"] != "scroll")


def test_passives_are_listed_apart_with_their_source_and_rank(content):
    world, hero = _human(content, skills=["sword_strike", "fighters_drill", "blademasters_strike"])
    view = _wait_view(world, hero)
    ids = [p["id"] for p in view["passives"]]
    assert "fighters_drill" in ids and "sword_strike" not in ids and "blademasters_strike" not in ids   # an active is not a passive
    drill = next(p for p in view["passives"] if p["id"] == "fighters_drill")
    assert drill["source"] == "class" and drill["from"] == "Fighter" and drill["rank"] == "Basic" and drill["on"] is True
    assert drill["text"] == content.skills["fighters_drill"]["description"] and drill["label"] == content.skills["fighters_drill"]["label"]
    assert [p["rank_order"] for p in view["passives"]] == sorted((p["rank_order"] for p in view["passives"]), reverse=True)


def test_a_monster_with_two_stages_ranks_by_the_rating_of_the_stage_that_taught_the_move(content):
    world, hen = _monster(content, "chick", [("evil_chicken", "evil_chicken")])
    rows = {r["label"]: r for r in _wait_view(world, hen)["abilities"]}
    chick, evil = rows["Chick Peck"], rows["Evil Peck"]
    assert chick["source"] == "species" and chick["from"] == "Mean Chick" and chick["rank"] == "F" and chick["rank_order"] // 1000 == 1
    assert evil["source"] == "species" and evil["from"] == "Evil Chicken" and evil["rank"] == "E" and evil["rank_order"] // 1000 == 2
    assert evil["rank_order"] > chick["rank_order"] and evil["learned_level"] is not None


def test_a_monsters_body_parts_are_passives_ranked_by_tier_below_every_species_skill(content):
    world, hen = _monster(content, "chick", [("evil_chicken", "evil_chicken")])
    hen.mutations = {"head": "hooked_beak", "torso": "thick_hide"}
    hen.mutation_order = ["hooked_beak", "thick_hide"]
    view = _wait_view(world, hen)
    beak = next(p for p in view["passives"] if p["id"] == "hooked_beak")
    assert beak["source"] == "mutation" and beak["from"] == "Head" and beak["rank"] == "T2" and beak["rank_order"] == 20 and beak["learned_level"] is None
    assert beak["text"] == monsters.mutation_words(content.mutations["hooked_beak"])
    species = [p for p in view["passives"] if p["source"] == "species"]
    assert species and all(p["rank_order"] > beak["rank_order"] for p in species)
    assert view["passives"][-1]["source"] == "mutation"   # highest rank first: the parts come last


def test_the_ranks_are_view_only(content):
    world, hero = _human(content, skills=["sword_strike", "blademasters_strike"])
    before = combatant_of_person(world, hero)
    _wait_view(world, hero)
    after = combatant_of_person(world, hero)
    assert before.abilities == after.abilities and before.locked == after.locked and skill_rank.ability_ranks(world, hero)["sword_strike"]["rank"] == "Basic"
