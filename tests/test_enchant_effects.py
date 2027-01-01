"""Enchantment effects: each generic effect key does what its name says in a fight."""
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, fight
from worldgod.content import load_content
from worldgod.enchant_keys import DAMAGE, STATUS, enchant_problems, known_key
from worldgod.gear import enchant_lines

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def fighter(key, side, **kw):
    base = dict(hp=100, max_hp=100, attack=5, armour=0, speed=1, attack_type="slashing")
    base.update(kw)
    return Combatant(key=key, name=key.title(), side=side, **base)


def first_blow(attacker, target, hit=" hits "):
    """Run fights until the attacker's first blow lands (a blow can miss), and return that fight's log."""
    for seed in range(1, 60):
        live = {"log": []}
        fight(CONTENT, random.Random(seed), [attacker], [target], can_flee=False, live=live)
        if any(hit in line for line in live["log"]):
            return live["log"]
        attacker = fighter(attacker.key, attacker.side, **{k: getattr(attacker, k) for k in
                                                       ("attack", "armour", "speed", "attack_type", "lifesteal",
                                                        "on_hit", "on_struck", "when_struck", "resist")})
        target = fighter(target.key, target.side, **{k: getattr(target, k) for k in
                                                     ("attack", "armour", "speed", "attack_type", "lifesteal",
                                                      "on_hit", "on_struck", "when_struck", "resist")},
                         hp=target.max_hp)
    raise AssertionError("no blow landed in 60 fights")


def test_the_catalogue_uses_only_known_keys():
    assert enchant_problems(CONTENT) == []


@pytest.mark.parametrize("key", [f"{t}_bonus" for t in DAMAGE] + [f"{t}_resist" for t in DAMAGE]
                         + [f"{s}_on_hit" for s in STATUS] + [f"{s}_on_struck" for s in STATUS]
                         + [f"{s}_when_struck" for s in STATUS] + ["lifesteal", "stat_STR"])
def test_every_generated_key_is_known_and_has_words(key):
    assert known_key(key)
    cfg = CONTENT.config["gear"]
    cfg["enchantment"]["options"]["_probe"] = {"effect": {key: 0.1}}
    try:
        lines = enchant_lines(cfg, "_probe", "F")
    finally:
        del cfg["enchantment"]["options"]["_probe"]
    assert lines and key not in lines[0]  # words, not the raw key


def test_an_unknown_key_is_reported_by_the_catalogue_check():
    cfg = CONTENT.config["gear"]["enchantment"]["options"]
    cfg["_bad"] = {"label": "Bad", "kinds": ["weapon"], "rarity": "common", "description": "x", "effect": {"nonsense": 1}}
    try:
        assert any("unknown effect key nonsense" in p for p in enchant_problems(CONTENT))
    finally:
        del cfg["_bad"]


def test_a_resist_cuts_that_damage_type():
    plain = first_blow(fighter("a", "party", attack=20), fighter("t", "foes", hp=500, max_hp=500))
    resisted = first_blow(fighter("a", "party", attack=20), fighter("t", "foes", hp=500, max_hp=500,
                                                                     resist={"slashing": 0.5}))
    dealt = lambda log: float(next(line for line in log if "hits T" in line).split(" for ")[1].split(" ")[0])
    assert dealt(resisted) == pytest.approx(dealt(plain) * 0.5, rel=0.02)


def test_on_hit_gives_the_target_its_status():
    log = first_blow(fighter("a", "party", on_hit={"stagger": 1.0}), fighter("t", "foes", hp=500, max_hp=500))
    assert any("T is stagger from A's gear." in line for line in log)


def test_on_struck_gives_the_attacker_its_status():
    log = first_blow(fighter("a", "party", hp=500, max_hp=500), fighter("w", "foes", on_struck={"fear": 1.0}), hit="A's attack hits W")
    assert any("A is fear from W's gear." in line for line in log)


def test_when_struck_gives_the_wearer_its_status():
    log = first_blow(fighter("a", "party", hp=500, max_hp=500), fighter("w", "foes", when_struck={"shield": 1.0}), hit="A's attack hits W")
    assert any("W gains shield from its gear." in line for line in log)


def test_lifesteal_gives_back_part_of_what_is_landed():
    log = first_blow(fighter("a", "party", lifesteal=0.5, hp=50), fighter("t", "foes", hp=500, max_hp=500))
    landed = float(next(line for line in log if " hits " in line).split(" for ")[1].split(" ")[0])
    taken = float(next(line for line in log if "takes back" in line).split("takes back ")[1].split(" ")[0])
    assert taken == pytest.approx(0.5 * landed, abs=0.06)


def test_a_rooted_fighter_cannot_retreat():
    from worldgod.combat import Combatant  # noqa: F811
    attacker = fighter("a", "party", status={"root": {"turns": 3, "amount": 0.0}}, hp=10, max_hp=100)
    foe = fighter("f", "foes", hp=500, max_hp=500)
    live = {"log": []}
    fight(CONTENT, random.Random(1), [attacker], [foe], can_flee=True, controllers={"a": lambda a, al, en: ("retreat",)},
          live=live)
    assert any("is rooted and cannot retreat" in line for line in live["log"])


def test_root_is_in_the_status_list_and_so_in_the_enchantments():
    from worldgod.combat import STATUSES
    assert "root" in STATUSES and "root" in STATUS_NAMES()
    assert known_key("root_on_hit") and known_key("root_on_struck") and known_key("root_when_struck")


def STATUS_NAMES():
    from worldgod.enchant_keys import STATUS
    return STATUS


def test_every_status_and_damage_type_used_in_content_is_registered():
    """A status or damage type used by an ability, spell or action must be in the shared lists, so the engine and the
    enchantments know it."""
    from worldgod.combat import DAMAGE_TYPES, ELEMENT_STATUSES, STANCES, STAT_STATUSES, STATUSES, TURN_STATUSES
    used_status, used_type = set(), set()
    for spec in list(CONTENT.abilities.values()):
        if spec.get("type") and spec.get("kind") == "damage":
            used_type.add(spec["type"])
        effects = spec.get("effects", [])
        if isinstance(effects, dict):
            effects = effects.get("apply", []) or []
            used_status.update(s for s in (spec.get("effects", {}).get("cleanse", []) or []))
        for eff in effects:
            used_status.add(eff["status"])
    for action in CONTENT.actions.values():
        for eff in action.get("effects", {}).get("status", []) or []:
            used_status.add(eff["status"])
    # the stat-buff, turn and element statuses of G14 are kept out of STATUSES on purpose (it makes the enchantment keys): they are known to the engine all the same
    known = set(STATUSES) | set(STAT_STATUSES) | set(TURN_STATUSES) | set(ELEMENT_STATUSES) | set(STANCES)
    assert used_status <= known, sorted(used_status - known)
    assert used_type <= set(DAMAGE_TYPES), sorted(used_type - set(DAMAGE_TYPES))
