"""What class a computer-played person takes up, and when (src/worldgod/class_choice.py, docs/MONSTERS_G12.md section 10)."""
import random
from pathlib import Path

import pytest

from standins import stand_in
from worldgod import class_choice, reclass
from worldgod.content import build_world, load_content
from worldgod.schedule import day_beats

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}
    return c


@pytest.fixture
def world(content):
    return build_world(content, "class-choice-test")


def person_of(world, content, cls="villager", wealth=500.0, level=5):
    person = stand_in(world, content, "pat", cls, faction=None, level=level)
    person.protected = False
    person.wealth = wealth
    return person


def open_the_door(content, **changes):
    """Every gate open: restless, thinking of it today, settled at once."""
    cfg = content.config["class_choice"]
    cfg.update({"restless_share": 2.0, "consider_chance": 2.0, "min_days_in_class": 0, "min_levels_in_class": 0})
    cfg.update(changes)


def test_every_number_is_in_config_and_the_rule_is_on(content):
    cfg = content.config["class_choice"]
    assert cfg["enabled"] is True
    for key in ("min_days_in_class", "coin_margin", "coin_reserve", "restless_share", "consider_chance", "line_bonus", "caste_stay", "bold_share", "taste", "need",
                "fit_weight", "fit_min", "fit_max", "fit_power"):
        assert key in cfg


def test_a_person_settles_before_thinking_of_another_class(world, content):
    person = person_of(world, content)
    person.class_since = 100
    days = content.config["class_choice"]["min_days_in_class"]
    world.cycle = 100 + days * day_beats(content) - 1
    assert not class_choice.settled(world, content, person)
    world.cycle += 1
    assert class_choice.settled(world, content, person)


def test_a_person_must_gain_the_levels_before_another_class(world, content):
    open_the_door(content, min_levels_in_class=3)
    person = person_of(world, content, level=5)
    person.class_log = [("villager", 4)]  # level 5 is the second level in it
    assert not class_choice.settled(world, content, person)
    person.level = 6
    assert class_choice.settled(world, content, person)


def test_a_class_change_resets_the_time_in_class(world, content):
    from worldgod.progression import change_class
    person = person_of(world, content, level=10)
    change_class(world, content, person, "swordsman", 777)
    assert person.class_since == 777


def test_the_lesson_must_leave_comfortable_coin(world, content):
    cfg = content.config["class_choice"]
    person = person_of(world, content)
    need = 20 * cfg["coin_margin"] + cfg["coin_reserve"]
    person.wealth = need - 0.01
    assert not class_choice.comfortable(content, person, 20)
    person.wealth = need
    assert class_choice.comfortable(content, person, 20)


def test_no_options_before_settling_or_without_the_urge_or_the_coin(world, content):
    open_the_door(content)
    person = person_of(world, content)
    assert reclass.options(world, content, person)  # every gate open: something is on offer
    cfg = content.config["class_choice"]
    cfg["min_days_in_class"] = 10
    assert reclass.options(world, content, person) == []  # not settled
    cfg["min_days_in_class"] = 0
    cfg["restless_share"] = 0.0
    assert reclass.options(world, content, person) == []  # not the restless kind
    cfg["restless_share"] = 2.0
    person.wealth = 1.0
    assert reclass.options(world, content, person) == []  # no coin to spare
    person.wealth = 500.0
    person.protected = True
    assert reclass.options(world, content, person) == []  # the protected never change


def test_a_person_offers_exactly_one_class_and_it_is_the_same_all_day(world, content):
    open_the_door(content)
    person = person_of(world, content)
    first = reclass.options(world, content, person)
    assert len(first) == 1 and first[0] != person.cls
    assert reclass.options(world, content, person) == first  # asked again, the same answer
    world.cycle += 1  # a later beat of the same day
    assert reclass.options(world, content, person) == first


def test_the_choice_uses_the_persons_own_stream_not_the_shared_dice(world, content):
    open_the_door(content)
    person = person_of(world, content)
    before = random.getstate()
    reclass.options(world, content, person)
    assert random.getstate() == before
    twin = person_of(build_world(content, "class-choice-test"), content)
    assert reclass.options(world, content, twin) == reclass.options(world, content, person)  # same seed and person, same pick


def test_a_new_seed_can_pick_differently_over_many_days(world, content):
    open_the_door(content)
    person = person_of(world, content)
    picks = set()
    for day in range(40):
        world.cycle = day * day_beats(content)
        picks.update(reclass.options(world, content, person))
    assert len(picks) > 2  # a weighted pick, not one fixed class


def test_most_people_prefer_a_safe_trade_and_only_the_bold_take_a_martial_class(world, content):
    open_the_door(content, bold_share=0.0)  # no one is bold
    person = person_of(world, content, level=5)  # a villager, with only the basic classes to choose from
    picks = {reclass.options(world, content, person)[0] for day in range(60) for _ in [setattr(world, "cycle", day * day_beats(content))]}
    castes = {content.classes[c]["caste"] for c in picks}
    assert castes <= {"laborer", "noble", "combat"}
    counts = {"combat": 0, "other": 0}
    for day in range(300):
        world.cycle = day * day_beats(content)
        got = reclass.options(world, content, person)
        counts["combat" if content.classes[got[0]]["caste"] == "combat" else "other"] += 1
    assert counts["combat"] < counts["other"] / 3  # a safe person rarely takes a martial class


def test_a_bold_person_takes_martial_classes(world, content):
    open_the_door(content, bold_share=2.0)  # everyone is bold
    person = person_of(world, content, level=5)
    counts = {"combat": 0, "other": 0}
    for day in range(300):
        world.cycle = day * day_beats(content)
        got = reclass.options(world, content, person)
        counts["combat" if content.classes[got[0]]["caste"] == "combat" else "other"] += 1
    assert counts["combat"] > counts["other"]


def test_the_next_step_of_their_line_outweighs_a_stranger(world, content):
    open_the_door(content)
    person = person_of(world, content, cls="swordsman", level=30)
    steps = set(reclass.next_steps(world, content, person))
    assert steps
    step = sorted(steps)[0]
    other = next(c for c in sorted(content.classes) if c not in steps and c != "swordsman" and content.classes[c].get("caste") == "noble")
    assert class_choice.weight(world, content, person, step, steps) > class_choice.weight(world, content, person, other, steps)


def test_a_food_shortage_lifts_the_trades_that_feed_the_realm(world, content):
    person = person_of(world, content, level=30)
    cfg = content.config["class_choice"]
    cfg["need"]["food"]["below"] = 1e9  # always short
    short = class_choice.need_of(world, content, "farmer")
    world.cycle += day_beats(content)  # the memo is by day
    cfg["need"]["food"]["below"] = -1  # never short
    plenty = class_choice.need_of(world, content, "farmer")
    assert short == cfg["need"]["food"]["bonus"] and plenty == 1.0
    assert class_choice.need_of(world, content, "tailor") == 1.0  # a trade that does not feed anyone is not lifted
    assert person  # (the person only anchors the world)


def test_too_few_fighters_lifts_the_martial_basics(world, content):
    cfg = content.config["class_choice"]
    cfg["need"]["fighters"]["below"] = 1e9
    assert class_choice.need_of(world, content, "swordsman") == cfg["need"]["fighters"]["bonus"]
    advanced = next(c for c, s in content.classes.items() if s.get("caste") == "combat" and s.get("tier") != "basic")
    assert class_choice.need_of(world, content, advanced) == 1.0


def test_the_fit_lifts_a_class_that_grows_what_the_person_is_best_at(world, content):
    person = person_of(world, content)
    person.stats = {s: 10.0 for s in class_choice.STATS}
    person.stats["STR"] = 30.0
    cfg = content.config["class_choice"]
    strong = next(c for c, s in content.classes.items() if (s.get("grades") or {}).get("STR") == "A")
    weak = next(c for c, s in content.classes.items() if (s.get("grades") or {}).get("STR") in ("F", "E") and s.get("grades"))
    assert class_choice.fit_of(content, person, strong) > 1.0 > class_choice.fit_of(content, person, weak)
    assert cfg["fit_min"] <= class_choice.fit_of(content, person, weak) <= cfg["fit_max"]


def test_with_the_rule_off_every_affordable_class_is_offered_as_before(world, content):
    content.config["class_choice"]["enabled"] = False
    person = person_of(world, content, wealth=500.0)
    got = reclass.options(world, content, person)
    assert len(got) > 5 and person.cls not in got


def test_a_players_desk_list_is_not_changed_by_the_rule(world, content):
    person = person_of(world, content)
    person.controlled_by = "player-1"
    content.config["class_choice"]["enabled"] = True
    on = reclass.options(world, content, person)
    content.config["class_choice"]["enabled"] = False
    assert reclass.options(world, content, person) == on


def test_a_villager_who_has_the_level_leans_to_a_trade_that_feeds_the_realm(world, content):
    open_the_door(content, bold_share=0.0)
    person = person_of(world, content, level=30)  # level 30 opens the laborer trades, which are the villager's own line
    counts = {"laborer": 0, "other": 0}
    for day in range(200):
        world.cycle = day * day_beats(content)
        got = reclass.options(world, content, person)
        counts["laborer" if content.classes[got[0]]["caste"] == "laborer" else "other"] += 1
    assert counts["laborer"] > counts["other"]


def test_the_militia_draft_is_unlimited_by_default_and_leaves_workers_when_a_floor_is_set(world, content):
    from worldgod.roster import draft_open
    assert content.config["militia"]["keep_commoners"] == 0.0  # as it was: the realm may draft every commoner (docs/MONSTERS_G12.md, 10.4)
    region = next(rid for rid in world.regions if sum(1 for p in world.people_in(rid) if p.faction is None and p.cls == "villager") > 3)
    assert draft_open(world, region)
    world.settings["militia"]["keep_commoners"] = 0.99  # a floor no region can keep
    assert not draft_open(world, region)
    world.settings["militia"]["keep_commoners"] = 0.0001
    assert draft_open(world, region)
