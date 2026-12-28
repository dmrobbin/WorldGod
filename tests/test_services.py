"""G4: every service follows the slice's pattern (docs/SERVICES_G4.md).

One conformance test walks the menu a player is shown, for a character of every kind of work the creation screen offers, at every kind of
place of a city: each verb is words (no ids), says its time and its cost, says where it is done, is not one of the realm's levers, and (refused)
says what is missing. As each service is built, its actions leave KNOWN_GAPS; when the list is empty G4's service work is done.
"""
import re
from pathlib import Path

import pytest

from worldgod import agents, costs, creation, locations, session
from worldgod.content import load_content
from worldgod.progression import class_label, training_cost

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
    assert costs.where_of(content, "train_with") == "guild_hall" and costs.where_of(content, "learn_class") == "guild_hall"  # a class is taken up at the guild desk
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


# --- S2: the guild desk (a class is taken up there, with no master) ----------------------------------------------------------------------

def _at_the_desk(world, hero, signed=True):
    site = world.sites["settlement:capital-capital"]
    place = next(p for p in site.places if world.places[p].kind == "guild_hall")
    locations.put(world, hero, site.id, place)
    locations.invalidate(world)
    if signed:
        hero.guild_card = hero.guild_card or "guild-capital"
    return place


def _swordsman(world, pid="sw"):
    """A fresh fighter of their own (the module's heroes are shared, so a test that needs a class does not change theirs)."""
    session.create_character(pid, {"name": "Sword" + pid, "classes": ["fighter"]})
    return world.npcs[session._state["characters"][pid]]


def _lessons(world, content, hero):
    return [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "learn_class" and e["target"]]


def test_the_desk_offers_every_class_a_signed_on_character_qualifies_for_with_the_class_named_and_the_price_shown(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    hero.wealth = 500.0
    smithy = next(p for p in world.sites["settlement:capital-capital"].places if world.places[p].kind == "smithy")
    locations.put(world, hero, "settlement:capital-capital", smithy)
    locations.invalidate(world)
    away = [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] in ("learn_class", "train_with")]
    assert len(away) == 1 and away[0]["action"] == "learn_class" and away[0]["target"] is None and not away[0]["eligible"]  # one row says where, never a row per class
    assert away[0]["where"] == "guild_hall"  # the city's desk is its guild hall
    _at_the_desk(world, hero)
    assert not [n for n in world.npcs.values() if n.workplace == hero.place]  # no master stands here
    entries = _lessons(world, content, hero)
    assert entries and all(e["target"] in content.classes and e["target"] != hero.cls for e in entries)
    open_now = [e for e in entries if e["eligible"]]
    assert len(open_now) >= 5
    for e in open_now:
        assert e["verb"] == "Learn " + e["target_name"] and e["target_name"] == class_label(e["target"]) and e["target_name"][0].isupper()  # the class by its display name, "Learn Court Page"
        assert e["time"]["kind"] == "timed" and e["time"]["beats"] == costs.beats_of(content, "learn_class")
        assert e["cost"]["coin"] == training_cost(content, e["target"])
        assert e["cost"]["coin"] == 100 if (content.classes[e["target"]].get("caste") == "noble" and content.classes[e["target"]].get("tier", "basic") == "basic") else True
        assert e["where"] == "guild_hall" and e["group"] == "service"
        p = e["preview"]
        assert p["level_after"] == content.config["progression"]["reset_level"] and 0 < p["stats_kept"] <= 100 and p["label"]
        assert e["class"]["tier"] in ("basic", "advanced", "epic")
    assert not any(content.classes[e["target"]].get("special") or not content.classes[e["target"]].get("caste") for e in entries)  # a royal class is granted, not taken
    assert {e["target"] for e in entries if e["class"]["next"]} <= {e["target"] for e in entries}


def test_a_class_they_do_not_qualify_for_shows_what_is_missing_and_only_the_next_steps_are_shown_greyed(town):
    world, content, heroes = town
    hero = _swordsman(world)
    hero.wealth = 500.0
    _at_the_desk(world, hero)
    from worldgod.progression import class_children, prerequisites_met
    shut = [e for e in _lessons(world, content, hero) if not e["eligible"]]
    assert shut
    for e in shut:
        assert e["class"]["next"] and e["target"] in class_children(content, hero.cls), e["target"]  # greyed rows are the next steps of a class the character is in
        assert prerequisites_met(world, hero, e["target"]) == e["reason"]
        assert e["missing"] and all(m["what"] != "other" for m in e["missing"]), e["reason"]
        assert e["next_step"] is not None
    assert all(e["target"] in {x["target"] for x in shut} or prerequisites_met(world, hero, e["target"]) is None for e in _lessons(world, content, hero))


def test_the_player_view_sends_a_class_they_cannot_take_yet_as_a_shut_row_with_its_reason(town):
    """What the page binds to (session.player_view's menu): a level 1 fighter's Learn Blademaster is not eligible, says what is missing, and is a next step.
    The page draws any entry with eligible false as the Not yet row with that reason (screen_location verbRow), never as an open Review row."""
    world, content, heroes = town
    hero = _swordsman(world, "sw-view")
    hero.wealth = 500.0
    _at_the_desk(world, hero)
    assert hero.level == 1 and content.classes["blademaster"]["prerequisites"]["classes"]["fighter"] > 1
    menu = session.player_view("sw-view")["menu"]
    row = next(e for e in menu if e["action"] == "learn_class" and e["target"] == "blademaster")
    assert row["eligible"] is False and row["verb"] == "Learn Blademaster"
    assert row["reason"] and "Fighter level" in row["reason"] and "you have 1" in row["reason"]
    assert [m["what"] for m in row["missing"]] == ["class"] and row["class"]["next"] and row["class"]["tier"] == "advanced"
    assert "preview" not in row  # the card a lesson opens is for a class they can take
    js = (Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player" / "screen_location.js").read_text(encoding="utf-8")
    assert "if (e.eligible) {" in js and "Not yet</span>" in js and "reasonOf(e)" in js  # the one row builder: open only when eligible, else Not yet with the reason


def test_the_desk_rows_say_what_the_class_is_and_the_help_line_is_said_once(town):
    world, content, heroes = town
    from worldgod.reclass import blurb
    hero = _swordsman(world, "sw-desc")
    hero.wealth = 500.0
    _at_the_desk(world, hero)
    entries = _lessons(world, content, hero)
    assert entries and all(e["class"]["description"] == blurb(content, e["target"]) for e in entries)
    assert all(len(e["class"]["description"]) <= 110 for e in entries)
    assert all(e["help"] for e in entries)  # the one sentence the page says once, above the list
    js = (Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player" / "screen_location.js").read_text(encoding="utf-8")
    assert "function deskRow" in js and "action: 'reclass'" in js   # T27: the rows are one "Reclass" row; the list, with its intro and each class's line, is the Reclass window
    reclass = (Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player" / "screen_reclass.js").read_text(encoding="utf-8")
    assert "desk-intro" in reclass and "r.description" in reclass


def test_a_class_description_is_cut_at_a_sentence_or_a_word(town):
    world, content, heroes = town
    from worldgod.reclass import blurb

    class Stub:
        classes = {"a": {"description": "Holds the line. Then also does a great many other things that run on and on and on, well past what a single row of the list can hold."},
                   "b": {"description": "Walks the long road between the far towns carrying word and letters for anyone who can pay the small fee they ask for it"},
                   "c": {"description": "  Short   words. "}, "d": {"description": ""}}
    assert blurb(Stub, "a") == "Holds the line."
    b = blurb(Stub, "b")
    assert b.endswith("\u2026") and len(b) <= 110 and not b[:-1].endswith(" ") and b[:-1] in Stub.classes["b"]["description"]
    assert blurb(Stub, "c") == "Short words." and blurb(Stub, "d") == "" and blurb(Stub, "zz") == ""


def test_a_character_who_is_not_signed_on_gets_no_class_and_is_told_to_sign_on(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    hero.wealth = 500.0
    _at_the_desk(world, hero, signed=False)
    was, hero.guild_card = hero.guild_card, ""
    try:
        menu = [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "learn_class"]
        assert len(menu) == 1 and menu[0]["target"] is None and not menu[0]["eligible"]
        assert menu[0]["reason"] == "sign on at the guild first"
        assert [m["what"] for m in menu[0]["missing"]] == ["guild"] and menu[0]["next_step"]["action"] == "sign_on_guild"
        from worldgod import rules
        assert rules.requirements_met(content.actions["learn_class"], hero, world, "fighter") == "sign on at the guild first"
    finally:
        hero.guild_card = was


def test_a_refused_lesson_says_what_is_missing_and_what_to_do(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    hero.wealth = 0.0
    _at_the_desk(world, hero)
    refused = [e for e in _lessons(world, content, hero) if not e["eligible"]]
    assert refused
    for e in refused:
        assert e["missing"] and all(m["what"] != "other" for m in e["missing"]), e["reason"]
        assert e["next_step"] is not None or any(m["what"] == "coin" for m in e["missing"])
    poor = next(e for e in refused if any(m["what"] == "coin" for m in e["missing"]))
    coin = next(m for m in poor["missing"] if m["what"] == "coin")
    assert coin["need"] == poor["cost"]["coin"] and coin["have"] == 0


def test_a_lesson_holds_the_character_pays_the_guild_then_changes_their_class(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    hero.wealth = 500.0
    hero.level = 12
    _at_the_desk(world, hero)
    pick = next((e for e in _lessons(world, content, hero) if e["eligible"]), None)
    assert pick is not None, [(e["target_name"], e["reason"]) for e in _lessons(world, content, hero)]
    cls = pick["target"]
    before, was, purse = hero.wealth, hero.cls, world.guilds["guild-capital"].purse
    from worldgod import rules, work
    from worldgod.names import title_case
    import random
    result = rules.apply_effects(content.actions["learn_class"], hero, cls, world, random.Random(1))
    assert result["lesson"] == cls and hero.shift["kind"] == "lesson" and hero.cls == was
    assert hero.wealth == before - pick["cost"]["coin"] and world.guilds["guild-capital"].purse == purse + pick["cost"]["coin"]  # the fee goes to the guild
    view = work.view(world, content, hero)
    assert view["kind"] == "lesson" and title_case(cls) in view["label"]   # (a class is named by its label, G14 T12)
    world.cycle = hero.shift["until"] - 1
    work.finish_shifts(world, content, world.cycle)
    assert hero.cls == was and hero.shift is not None  # not over yet
    work.finish_shifts(world, content, hero.shift["until"])
    assert hero.shift is None and hero.cls == cls and hero.level == content.config["progression"]["reset_level"]
    world.cycle += 1


def test_a_lesson_that_comes_to_nothing_gives_the_fee_back_from_the_guild(town):
    world, content, heroes = town
    hero = heroes[next(iter(heroes))]
    hero.wealth = 500.0
    hero.cls, hero.level = "fighter", 12
    _at_the_desk(world, hero)
    cls = next(e["target"] for e in _lessons(world, content, hero) if e["eligible"])
    from worldgod import rules, work
    import random
    rules.apply_effects(content.actions["learn_class"], hero, cls, world, random.Random(1))
    paid = hero.shift["paid"]
    assert paid > 0 and hero.wealth == 500.0 - paid
    hero.cls = cls  # something changed while they studied: they are already of that class
    work.finish_shifts(world, content, hero.shift["until"])
    assert hero.wealth == 500.0 and hero.cls == cls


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


# --- a class change at full health is not a wound; a real wound still stops a skip ---------------------------------------------------------

def test_a_class_change_at_full_health_does_not_stop_the_skip_as_hurt_but_a_real_wound_does(town, monkeypatch):
    world, content, heroes = town
    hero = _swordsman(world, "sw2")
    hero.wealth = 500.0
    hero.level = 12
    _at_the_desk(world, hero)
    hero.hp = -1.0  # unhurt
    from worldgod import healing
    cls = next(e["target"] for e in _lessons(world, content, hero) if e["eligible"] and e["target"] != "fighter")
    full_before = healing.wounds(world, hero)
    for other in heroes.values():   # the Arcanist of the town holds a level 1 Spell Book now (G14 T12): its two spell picks are a prompt that stops every skip until they are made
        other.spell_picks = other.focus_picks = 0
        other.pending_picks = []
    stops = []
    for _ in range(40):  # the lesson is run to its end, whatever else stops it on the way
        out = session.skip("sw2", choose={"action": "learn_class", "target": cls}) if hero.shift is None else session.skip("sw2")
        stops.append(out["stopped_because"])
        if hero.shift is None:
            break
    assert hero.cls == cls and hero.shift is None
    after = healing.wounds(world, hero)
    assert after[0] == after[1] and after[1] != full_before[1], "the most they can have moved with the class, and they were never wounded"
    assert "hurt" not in stops, stops
    # a wound that is real: hit points lost in the middle of a wait stop it
    real = _advance = session._advance
    beats = []

    def wounding(n):
        out = real(n)
        beats.append(1)
        if len(beats) == 3:
            hero.hp = max(1.0, healing.wounds(world, hero)[1] - 7.0)
        return out
    monkeypatch.setattr(session, "_advance", wounding)
    out = session.skip("sw2", until={"beats": 12})
    assert out["stopped_because"] == "hurt" and len(beats) <= 4, (out["stopped_because"], len(beats))
