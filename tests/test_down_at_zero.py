"""A fighter who reads 0 hit points is down (docs/PLAYTEST_FIXES.md, P2). The page shows whole hit points, but a blow could leave a sliver (0.04): the hero showed
"0 / 40", was still alive by the engine's own rule (hit points above 0), and took another turn before the defeat was settled. The turn order and the death check were
right; the fix is that less than `combat.down_below` (half a hit point, what the page rounds to 0) is none, for blows, damage over time and abilities used outside a fight."""
import copy
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _f(key, side, hp, attack, speed):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed)


def _solo_fights(content, seeds):
    """A lone hero, played by a controller that always strikes, against one to three foes: every fight's events."""
    for seed in seeds:
        rng = random.Random(seed)
        hero = _f("hero", "party", rng.uniform(8, 30), rng.uniform(2, 6), rng.uniform(3, 9))
        foes = [_f(f"m{i}", "foes", rng.uniform(15, 40), rng.uniform(3, 9), rng.uniform(2, 8)) for i in range(rng.randint(1, 3))]
        for foe in foes:
            if rng.random() < 0.4:
                foe.on_hit = {"poison": 0.5, "bleed": 0.5, "burn": 0.5}
        asked = []

        def controller(actor, allies, enemies):
            asked.append(actor.hp)
            return ("blow", min((e for e in enemies if e.hp > 0), key=lambda e: e.hp))

        live = {"log": [], "round": 0}
        result = fight(content, rng, [hero], foes, can_flee=False, controllers={"hero": controller}, live=live)
        yield seed, live["events"], asked, result


def _hero_hp_after(event):
    if event["type"] == "turn":
        return [t["hp_after"] for t in event["targets"] if t["key"] == "hero"]
    if event["type"] == "tick" and event["actor"] == "hero":
        return [event["hp_after"]]
    return []


def _slivers_then_acts(content, seeds):
    """Fights where the hero was left under half a hit point and still got a turn."""
    bad = []
    for seed, events, asked, result in _solo_fights(content, seeds):
        down = None
        for e in events:
            if e["type"] == "turn" and e["actor"] == "hero" and down is not None:
                bad.append((seed, down, e["seq"]))
            if any(hp < 0.5 for hp in _hero_hp_after(e)) and down is None:
                down = e["seq"]
    return bad


def test_a_hero_left_under_half_a_hit_point_is_down_and_takes_no_more_turns(content):
    assert content.config["combat"]["down_below"] == 0.5
    assert _slivers_then_acts(content, range(1500)) == []


def test_the_old_rule_did_give_a_turn_at_zero(content):
    """The same fights with the setting off (a save made before it existed): the bug, so the test above is shown to bite."""
    old = copy.deepcopy(content)
    del old.config["combat"]["down_below"]
    assert _slivers_then_acts(old, range(1500)), "no sliver case in these seeds: widen the range"


def test_every_hero_hit_point_in_an_event_is_either_zero_with_a_fall_or_at_least_half(content):
    for seed, events, asked, result in _solo_fights(content, range(300)):
        for e in events:
            if e["type"] == "turn":
                for t in e["targets"]:
                    if t["key"] == "hero":
                        assert t["hp_after"] == 0 and t["fell"] or t["hp_after"] >= 0.5, (seed, t)
        assert all(hp >= 0.5 for hp in asked), "the hero was asked for a turn while down"
