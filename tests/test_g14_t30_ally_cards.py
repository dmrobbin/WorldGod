"""G14 T30: an ally's card in the fight says what it is (class or stage, level, rank), its hit points and mana, and the numbers it fights with now. The engine writes
those numbers on the tape (`calc`, party fighters only: attack, armour, ward, dodge, crit, speed, hit), read by the same functions the fight and the estimate use, and
the page only draws them."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat, knowledge
from worldgod.combat import Combatant, calc_view, fight, strike_estimate
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
KEYS = {"attack", "armour", "ward", "dodge", "crit", "speed", "hit"}


@pytest.fixture(scope="module")
def content():
    c = copy.deepcopy(load_content(CONTENT_DIR))
    c.config["combat"].update({"max_rounds": 3})
    c.abilities["t_rally"] = {"label": "Rally", "kind": "buff", "type": "none", "stat": "STR", "scale": 0.3, "target": "self", "mp": 2,
                              "effects": [{"status": "attack_up", "turns": 4, "amount": 0.35}, {"status": "dodge_up", "turns": 4, "amount": 0.12}]}
    c.abilities["t_hex"] = {"label": "Hex", "kind": "damage", "type": "arcane", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 0,
                            "effects": [{"status": "armour_down", "turns": 4, "amount": 0.5}, {"status": "slow", "turns": 3, "amount": 0.4}]}
    return c


def f(key, side, hp=40.0, attack=10.0, armour=2.0, speed=5.0, **extra):
    extra.setdefault("stats", {"STR": 12.0, "INT": 12.0})
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=armour, speed=speed, **extra)


def party():
    return [f("hero", "party", kind="Fighter", level=5, rank="F", mp=8.0, mp_max=8.0, ward=1.0, dodge=0.05, abilities=["t_rally"]),
            f("a2", "party", kind="Pikeman", level=6, rank="F", mp=10.0, mp_max=10.0, armour=6.0),
            f("a3", "party", kind="Hatchling", level=2, rank="F", line="Serpent line", hp=14.0),
            f("a4", "party", kind="Archer", level=5, rank="F", mp=12.0, mp_max=12.0, row="back")]


def foes():
    return [f("w1", "foes", hp=80.0, attack=9.0, abilities=["t_hex"]), f("w2", "foes", hp=80.0, attack=11.0, speed=3.0)]


def ctrl(actor, allies, enemies):
    if actor.mp >= 2 and "attack_up" not in actor.status:
        return ("ability", "t_rally", actor.key)
    return ("blow", enemies[0])


def tape(content):
    live = {"log": [], "events": []}
    fight(content, random.Random(3), party(), foes(), can_flee=False, live=live, controllers={"hero": ctrl})
    return live["events"]


def test_the_lineup_gives_each_ally_its_class_level_rank_vitals_and_numbers(content):
    lineup = tape(content)[0]
    allies = [x for x in lineup["fighters"] if x["side"] == "party"]
    assert len(allies) == 4
    for a in allies:
        assert a["kind"] and a["level"] and a["rank"] and a["max_hp"] > 0 and "mp_max" in a and set(a["calc"]) == KEYS
    pip = next(a for a in allies if a["key"] == "a3")
    assert pip["kind"] == "Hatchling" and pip["line"] == "Serpent line" and pip["mp_max"] == 0   # a creature: its stage where a class goes, its line beside it, no mana
    assert not [x for x in lineup["fighters"] if x["side"] == "foes" and "calc" in x]            # a foe's numbers are not the player's to read


def test_the_foes_get_no_numbers_after_the_player_filter(content):
    shown = knowledge.combat_events_for_player(content, tape(content), "hero")
    for e in shown:
        for key in (e.get("calc") or {}):
            assert key in ("hero", "a2", "a3", "a4")


def test_the_numbers_are_the_engines_own(content):
    """calc is what `calc_view` reads off the fighter: the armour is the one a blow meets (`_armour_of`), the dodge the one a blow is dodged by, the hit the estimate's."""
    me, a2, foe_list = party()[0], party()[1], foes()
    view = calc_view(content.config["combat"], a2, foe_list)
    assert view["armour"] == 6.0 and view["attack"] == 10.0 and view["speed"] == 5.0 and view["crit"] == round(a2.crit_chance * 100)
    mean = round(sum(strike_estimate(content.config["combat"], a2, x, a2.attack, a2.attack_type)["hit"] for x in foe_list) / len(foe_list))
    assert view["hit"] == mean
    assert view["dodge"] == round(combat._dodge_of(a2, "blow", None) * 100)


def test_a_buff_changes_the_shown_numbers_and_a_debuff_lowers_them(content):
    events = tape(content)
    base = {x["key"]: x["calc"] for x in events[0]["fighters"] if x["side"] == "party"}
    seen = {k: dict(v) for k, v in base.items()}
    for e in events:
        for k, v in (e.get("calc") or {}).items():
            seen[k] = v
    assert seen["hero"]["attack"] == pytest.approx(base["hero"]["attack"] * 1.35, abs=0.1) and seen["hero"]["attack"] > base["hero"]["attack"]   # Rally: attack up 35%
    assert seen["hero"]["dodge"] == base["hero"]["dodge"] + 12                                                                                   # and dodge up 12 points
    debuffed = [k for k in seen if seen[k]["armour"] < base[k]["armour"]]
    assert debuffed and all(seen[k]["speed"] < base[k]["speed"] for k in debuffed)                                                               # Hex: armour down, slowed
    assert all(set(v) == KEYS for e in events for v in (e.get("calc") or {}).values())


def test_an_event_carries_only_the_numbers_that_changed(content):
    events = tape(content)
    changed = [e for e in events[1:] if e.get("calc")]
    assert changed and len(changed) < len(events) - 1
    assert all(len(e["calc"]) < 4 for e in changed if e["type"] == "turn")


def test_the_page_draws_the_cards_from_the_tape():
    js = (PLAYER_DIR / "screen_combat.js").read_text(encoding="utf-8")
    css = (PLAYER_DIR / "player.css").read_text(encoding="utf-8")
    assert "e.calc" in js and "calc0: f.calc" in js and "function calcHtml(f)" in js
    for key in ("'attack'", "'armour'", "'ward'", "'dodge'", "'crit'", "'speed'", "'hit'"):
        assert key in js.split("const CALC", 1)[1].split("function calcHtml", 1)[0]
    assert 'class="seg c20 hp"' in js and 'class="seg c20 mp"' in js and 'class="calc"' in js and "'Rank '" in js
    assert "WG.tag('Acting', 'now')" in js and "chipsHtml(f, stat)" in js          # the Acting tag and the status and stack chips stay
    assert "#view-combat .fx-cards .unit .calc" in css and "#view-combat ul#sideList" in css
    assert js.count('class="calc"') == 1                                          # only an ally's card has the numbers: a foe's card is as it was
