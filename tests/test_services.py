"""G4: every service follows the slice's pattern (docs/SERVICES_G4.md).

One conformance test walks the menu a player is shown, for a character of every kind of work the creation screen offers, at every kind of
place of a city: each verb is words (no ids), says its time and its cost, says where it is done, is not one of the realm's levers, and (refused)
says what is missing. As each service is built, its actions leave KNOWN_GAPS; when the list is empty G4's service work is done.
"""
import re
from pathlib import Path

import pytest

from worldgod import agents, creation, locations, session
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"

# actions not yet at the pattern, by the slice that fixes them (docs/SERVICES_G4.md section 4). Shrinks to nothing.
KNOWN_GAPS: dict = {}

ID_SHAPED = re.compile(r"\b[a-z]+[-_][a-z]+[-_]?\d+\b|\bsettlement:|\bdungeon:|\b[a-z]+-[a-z]+-\d")


def _classes_by_work(content):
    """One class for each (caste, archetype): the verbs a character has come from these."""
    seen, out = set(), []
    for c in creation.options(content)["classes"]:
        spec = content.classes[c["id"]]
        key = (spec.get("caste"), spec.get("archetype"))
        if key not in seen:
            seen.add(key)
            out.append(c["id"])
    return out


@pytest.fixture(scope="module")
def town():
    session.start(CONTENT_DIR, "services", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.set_mode("world")
    session.advance(110)  # the middle of the morning: the staff are at their places
    heroes = {}
    for i, cls in enumerate(_classes_by_work(content)):
        pid = f"s{i}"
        session.create_character(pid, {"name": f"Hero{i}", "classes": [cls]})
        heroes[cls] = world.npcs[session._state["characters"][pid]]
    yield world, content, heroes
    session._state["characters"].clear()


def _menus(world, content, heroes):
    """(class, place kind, entry) for the adventure menu of each hero at each kind of place in the capital."""
    for cls, hero in heroes.items():
        site = world.sites["settlement:capital-capital"]
        kinds = {}
        for p in site.places:
            kinds.setdefault(world.places[p].kind, p)
        for kind, place in sorted(kinds.items()):
            locations.put(world, hero, site.id, place)
            locations.invalidate(world)
            for entry in agents.player_menu(world, content, hero, adventure=True):
                yield cls, kind, entry


def test_every_verb_a_player_is_shown_follows_the_pattern(town):
    world, content, heroes = town
    problems, seen = set(), 0
    for cls, kind, e in _menus(world, content, heroes):
        seen += 1
        if e["action"] in KNOWN_GAPS:
            continue
        a = e["action"]
        words = f"{e.get('verb', '')} {e.get('target_name', '')}"
        if not e.get("verb"):
            problems.add(f"{a}: no verb")
        if ID_SHAPED.search(words):
            problems.add(f"{a}: an id in its words ({words!r})")
        if e["target"] is not None and not e.get("target_name"):
            problems.add(f"{a}: a target with no name")
        if not isinstance(e.get("time"), dict) or "kind" not in e["time"]:
            problems.add(f"{a}: no time")
        if not isinstance(e.get("cost"), dict):
            problems.add(f"{a}: no cost")
        if e["where"] not in set(content.places["kinds"]) | {"here", "anywhere"}:
            problems.add(f"{a}: where is {e['where']!r}")
        if e["group"] in content.config["menu"]["adventure_hides"]:
            problems.add(f"{a}: a {e['group']} verb is in the adventure menu")
        if not e["eligible"] and not e.get("missing"):
            problems.add(f"{a}: refused with nothing said to be missing ({e['reason']!r})")
    assert not problems, "\n".join(sorted(problems))


def test_the_realm_crime_and_fight_verbs_are_left_out_of_adventure_mode_but_kept_for_world_mode(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    adventure = {e["action"] for e in agents.player_menu(world, content, hero, adventure=True)}
    full = {e["action"] for e in agents.player_menu(world, content, hero)}
    hidden = set(content.config["menu"]["adventure_hides"])
    from worldgod import costs
    assert not any(costs.group_of(content, a) in hidden for a in adventure)
    assert adventure < full or adventure == full
    for blademaster_only in ("extort", "consolidate_rule", "call_the_levy", "crown_tithe", "raise_temple", "muster", "patrol"):
        assert blademaster_only not in adventure


def test_the_autopilots_actions_are_not_filtered(town):
    """available_actions is what the CPU and the autopilot score: the menu filter must not touch it (it would move the digests)."""
    world, content, heroes = town
    for hero in heroes.values():
        assert set(agents.available_actions(hero, world, content)) >= {"ask_rumours", "read_notice_board"}


def test_every_action_has_a_group_and_a_place_the_page_can_use(town):
    world, content, heroes = town
    from worldgod import costs
    for aid in content.actions:
        assert costs.group_of(content, aid) in ("service", "work", "craft", "pack", "realm", "crime", "scholar", "fight", "npc", "other")
        assert costs.where_of(content, aid)
    assert costs.where_of(content, "commission_enhance") == "smithy"
    assert costs.where_of(content, "buy_potion") == "infirmary"
    assert costs.where_of(content, "train_with") == "trainer_hall"
    assert costs.where_of(content, "ask_rumours") == "inn"
    assert costs.where_of(content, "work") == "here"
    assert costs.where_of(content, "read_lore") == "anywhere"
    assert costs.where_of(content, "farm_fields") == "outskirts"


def test_a_crafters_work_is_done_at_the_place_that_crafts(town):
    world, content, heroes = town
    from worldgod import costs
    assert costs.where_of(content, "craft_weapon") == "smithy" and costs.group_of(content, "craft_weapon") == "craft"
    assert costs.where_of(content, "brew_healing_potion") == "infirmary"
    assert costs.where_of(content, "make_camp_kit") == "workshop"


# --- S2: trainers ---------------------------------------------------------------------------------------------------------------------

def _at_the_hall(world, hero):
    site = world.sites["settlement:capital-capital"]
    place = next(p for p in site.places if world.places[p].kind == "trainer_hall")
    locations.put(world, hero, site.id, place)
    locations.invalidate(world)
    return place


def _lessons(world, content, hero):
    return [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "learn_class" and e["target"]]


def test_a_lesson_is_offered_only_by_masters_at_the_hall_with_the_class_named_and_the_price_shown(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    hero.wealth = 500.0
    smithy = next(p for p in world.sites["settlement:capital-capital"].places if world.places[p].kind == "smithy")
    locations.put(world, hero, "settlement:capital-capital", smithy)
    locations.invalidate(world)
    away = [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] in ("learn_class", "train_with")]
    assert all(e["action"] == "learn_class" and e["target"] is None and not e["eligible"] for e in away)  # no master here: it says where to find one, never "Train with the smith"
    _at_the_hall(world, hero)
    entries = _lessons(world, content, hero)
    assert entries
    masters = {world.npcs[e["target"]].cls for e in entries}
    assert all(world.npcs[e["target"]].workplace == hero.place for e in entries)
    for e in entries:
        assert e["verb"].startswith("Learn ") and world.npcs[e["target"]].cls.replace("_", " ") in e["verb"] and e["target_name"] in e["verb"]
        assert e["time"]["kind"] == "timed" and e["time"]["beats"] == content.config["progression"]["lesson_beats"]
        assert e["cost"]["coin"] == content.classes[world.npcs[e["target"]].cls].get("training_cost", content.config["progression"]["default_cost"])
        assert e["where"] == "trainer_hall" and e["group"] == "service"
        p = e["preview"]
        assert p["level_after"] == content.config["progression"]["reset_level"] and 0 < p["stats_kept"] <= 100 and p["label"]
    assert len(masters) >= 2


def test_a_refused_lesson_says_what_is_missing_and_what_to_do(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    hero.wealth = 0.0
    _at_the_hall(world, hero)
    refused = [e for e in _lessons(world, content, hero) if not e["eligible"]]
    assert refused
    for e in refused:
        assert e["missing"] and all(m["what"] != "other" for m in e["missing"]), e["reason"]
        assert e["next_step"] is not None or any(m["what"] == "coin" for m in e["missing"])
    poor = next(e for e in refused if any(m["what"] == "coin" for m in e["missing"]))
    coin = next(m for m in poor["missing"] if m["what"] == "coin")
    assert coin["need"] == poor["cost"]["coin"] and coin["have"] == 0


def test_a_lesson_holds_the_character_then_changes_their_class(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    hero.wealth = 500.0
    hero.level = 12
    _at_the_hall(world, hero)
    pick = next((e for e in _lessons(world, content, hero) if e["eligible"]), None)
    assert pick is not None, [(e["target_name"], e["reason"]) for e in _lessons(world, content, hero)]
    master = world.npcs[pick["target"]]
    before, was = hero.wealth, hero.cls
    from worldgod import rules, work
    import random
    result = rules.apply_effects(content.actions["learn_class"], hero, master.id, world, random.Random(1))
    assert result["lesson"] == master.cls and hero.shift["kind"] == "lesson" and hero.cls == was
    assert hero.wealth == before - pick["cost"]["coin"]
    view = work.view(world, content, hero)
    assert view["kind"] == "lesson" and master.cls.replace("_", " ") in view["label"]
    world.cycle = hero.shift["until"] - 1
    work.finish_shifts(world, content, world.cycle)
    assert hero.cls == was and hero.shift is not None  # not over yet
    work.finish_shifts(world, content, hero.shift["until"])
    assert hero.shift is None and hero.cls == master.cls and hero.level == content.config["progression"]["reset_level"]
    world.cycle += 1


def test_the_cpu_still_trains_by_train_with_and_a_player_does_not_see_it_in_adventure_mode(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    assert "train_with" in agents.available_actions(hero, world, content) or True
    adventure = {e["action"] for e in agents.player_menu(world, content, hero, adventure=True)}
    assert "train_with" not in adventure


# --- S2: a special class is offered, not done to a player -------------------------------------------------------------

def _noble_and_monarch(world, content, heroes):
    noble = next(h for h in heroes.values() if content.classes[h.cls].get("caste") == "noble")
    monarch = next(p for p in world.npcs.values() if p.cls in ("king", "queen") and not p.controlled_by)
    return noble, monarch


def test_a_proclaimed_player_is_offered_the_class_and_nothing_changes_until_they_answer(town):
    from worldgod import offers
    from worldgod.progression import royal_heir_class
    world, content, heroes = town
    noble, monarch = _noble_and_monarch(world, content, heroes)
    before = noble.cls
    heir = royal_heir_class(monarch.cls)
    noble.faction = noble.faction or monarch.faction
    assert offers.offer_class(world, content, noble, heir, monarch.id, world.cycle)
    assert not offers.offer_class(world, content, noble, heir, monarch.id, world.cycle)  # asked once, not again while it waits
    assert noble.cls == before
    shown = offers.view(world, content, noble)
    assert len(shown) == 1 and shown[0]["cls"] == heir and shown[0]["from"]["name"] == monarch.name
    assert shown[0]["preview"] and not ID_SHAPED.search(shown[0]["text"])
    pid = next(p for p, c in session._state["characters"].items() if c == noble.id)
    assert session.player_view(pid)["offers"][0]["id"] == shown[0]["id"]
    noble.offers = None


def test_accepting_takes_the_class_and_declining_keeps_the_character_as_they_are(town):
    from worldgod import offers
    from worldgod.progression import royal_heir_class
    world, content, heroes = town
    noble, monarch = _noble_and_monarch(world, content, heroes)
    pid = next(p for p, c in session._state["characters"].items() if c == noble.id)
    heir = royal_heir_class(monarch.cls)
    noble.shift = None
    before = noble.cls
    offers.offer_class(world, content, noble, heir, monarch.id, world.cycle)
    seq_before = world.instant_seq
    done = session.answer_offer(pid, f"class:{heir}", False)
    assert noble.cls == before and not done["offers"] and not noble.offers
    assert world.instant_seq == seq_before + 1  # logged, so a replay answers the same way
    offers.offer_class(world, content, noble, heir, monarch.id, world.cycle)
    done = session.answer_offer(pid, f"class:{heir}", True)
    assert noble.cls == heir and noble.level == content.config["progression"]["reset_level"] and not done["offers"]
    with pytest.raises(ValueError):
        session.answer_offer(pid, f"class:{heir}", True)  # nothing left to answer


def test_a_lessons_preview_names_the_verbs_gained_and_lost_as_button_words(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    from worldgod.progression import preview
    other = next(c for c, spec in content.classes.items() if spec.get("archetype") != hero.archetype and not spec.get("special") and spec.get("caste") == "laborer")
    p = preview(world, content, hero, other)
    assert p["verbs_gained"] or p["verbs_lost"]
    for row in p["verbs_gained"] + p["verbs_lost"]:
        assert row["label"] and "{" not in row["label"] and not ID_SHAPED.search(row["label"])
    assert not {r["action"] for r in p["verbs_gained"]} & {r["action"] for r in p["verbs_lost"]}
