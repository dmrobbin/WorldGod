"""G14 T21c: a computer-played healer weighs a heal by what it would really restore and how hurt the ally is, on the scale a damage ability is scored on.

Before, a heal scored `2 x scale` (a few points) against a damage ability's full power (a hundred), so a CPU Cleric with any damage skill never healed."""
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, combatant_of_person, fight, heal_score
from worldgod.content import load_content
from worldgod.creation import build

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")
BELOW = CONTENT.config["combat"]["heal_below"]


def mate(key="tank", hp=60.0, max_hp=300.0):
    return Combatant(key=key, name=key, side="party", hp=hp, max_hp=max_hp, attack=15.0, armour=2.0, speed=1.0, stats={"STR": 10.0, "CON": 10.0, "WIS": 10.0})


def foes(n=2):
    return [Combatant(key=f"g{i}", name=f"g{i}", side="foes", hp=400.0, max_hp=400.0, attack=25.0, armour=0.0, speed=1.0, stats={"STR": 10.0, "CON": 10.0}) for i in range(n)]


def cleric(cls=("order_cleric",), level=30, spells=None):
    world, person, _ = build(CONTENT, {"name": "T", "classes": list(cls), "level": level})
    if spells is not None:
        person.known_spells = list(spells)
    hero = combatant_of_person(world, person)
    hero.mp = hero.mp_max = 200.0
    return hero


def run(hero, ally_hp, seed=3):
    live = {"log": []}
    fight(CONTENT, random.Random(seed), [hero, mate(hp=ally_hp)], foes(), can_flee=False, live=live)
    return live["log"]


def first_move(log):
    return next(line for line in log if line.startswith("T mends") or line.startswith("T's"))


def test_a_cpu_order_cleric_with_an_ally_at_twenty_percent_heals_first():
    log = run(cleric(), 60.0)
    assert first_move(log).startswith("T mends tank")


def test_it_still_heals_first_with_aegis_of_faith_in_its_book():
    log = run(cleric(spells=["aegis_of_faith"]), 60.0)
    assert first_move(log).startswith("T mends tank")
    log = run(cleric(spells=["warding_circle", "aegis_of_faith"]), 60.0)
    assert first_move(log).startswith("T mends tank")


def test_nobody_heals_a_full_party():
    log = run(cleric(), 300.0)
    assert first_move(log).startswith("T's Smite")


def test_an_ally_at_the_share_where_the_cpu_begins_to_mend_is_not_mended():
    log = run(cleric(), BELOW * 300.0)   # not below it
    assert first_move(log).startswith("T's Smite")


def test_a_heal_is_worth_what_it_restores_times_how_hurt_the_ally_is():
    hero = cleric()
    spec = CONTENT.abilities["healing_light"]
    gift = 138.0
    near, dying = mate(hp=0.59 * 300.0), mate(hp=15.0)
    assert heal_score(hero, spec, [hero, near], near, BELOW) == pytest.approx(min(gift, 300.0 - near.hp) * (1.0 + 2.0 * (BELOW - 0.59) / BELOW), rel=0.01)
    assert heal_score(hero, spec, [hero, dying], dying, BELOW) == pytest.approx(gift * (1.0 + 2.0 * (BELOW - 0.05) / BELOW), rel=0.02)
    assert heal_score(hero, spec, [hero, dying], dying, BELOW) > 2 * heal_score(hero, spec, [hero, near], near, BELOW) * 0.9


def test_a_heal_cannot_be_worth_more_than_the_ally_is_missing():
    hero = cleric()
    spec = CONTENT.abilities["healing_light"]
    almost = mate(hp=290.0)
    assert heal_score(hero, spec, [hero, almost], almost, BELOW) <= 10.0 * 3.0 + 1e-6


def test_the_circle_counts_the_total_it_would_restore():
    hero = cleric(spells=["warding_circle"])
    spec = CONTENT.abilities["warding_circle"]
    one, two = mate("a", hp=60.0), mate("b", hp=60.0)
    alone = heal_score(hero, spec, [one], one, BELOW)
    both = heal_score(hero, spec, [one, two], one, BELOW)
    assert both == pytest.approx(2 * alone, rel=0.01)
    healthy = mate("c", hp=300.0)   # a full ally adds nothing to the total
    assert heal_score(hero, spec, [one, healthy], one, BELOW) == pytest.approx(alone, rel=0.01)


def test_a_priest_heals_too():   # (the same Priest the old content had: the class is unchanged)
    world, person, _ = build(CONTENT, {"name": "T", "classes": ["priest"], "level": 12})
    hero = combatant_of_person(world, person)
    hero.mp = hero.mp_max = 200.0
    log = run(hero, 60.0)
    assert any(line.startswith("T mends tank") for line in log)
