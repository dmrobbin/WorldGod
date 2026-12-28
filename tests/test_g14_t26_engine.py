"""G14 T26 (docs/CLASS_TREES_G14.md): what the Phalanx Spear and Phalanx Marshal need of the fight, tested with stub fighters.

Block for the allies in the holder's row (Marshal's Line), less melee damage for the allies in the back row (Unbroken Line), a Set that strikes every foe at a share of its blow (Hedge of Spears), an ability
that reaches only the allies in one row (`ally_row`: Locked Shields), and a passive that counts only while Set (`self_has: [set]`: Braced Spear). None of it is read for a fighter who holds none of it."""
import copy
from pathlib import Path

import pytest

from worldgod.combat import stat_mod
from worldgod.content import load_content, validate_content as validate
from test_g14_t20_engine import ab, f, go, idle, lost, me

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def test_the_marshals_line_gives_the_row_block_and_the_unbroken_line_covers_the_back_row(content):
    seen = {}

    def watch(actor, allies, enemies):
        by = {a.key: a for a in allies}
        seen["row_block"] = stat_mod(by["mate"], "block", "blow", "melee")
        seen["back_block"] = stat_mod(by["rear"], "block", "blow", "melee")
        seen["self_block"] = stat_mod(actor, "block", "blow", "melee")
        seen["rear_melee"] = stat_mod(by["rear"], "resist", "blow", "melee")
        seen["rear_ranged"] = stat_mod(by["rear"], "resist", "blow", "ranged")
        seen["mate_melee"] = stat_mod(by["mate"], "resist", "blow", "melee")
        return ("blow", enemies[0])
    hero = me([], ak={"beside_block": 0.1, "back_cover": 0.25})
    mate, rear = f("mate", "party", speed=2.0), f("rear", "party", speed=2.0, row="back")
    go(content, [hero, mate, rear], [idle()], controllers={"me": watch})
    assert seen == {"row_block": pytest.approx(0.1), "back_block": 0, "self_block": 0, "rear_melee": pytest.approx(0.25), "rear_ranged": 0, "mate_melee": 0}


def test_ally_row_reaches_only_the_allies_in_that_row(content):
    spec = {"t_buff": {"label": "Test Buff", "kind": "buff", "type": "none", "stat": "CON", "scale": 0.3, "target": "all_allies", "ally_row": "front", "mp": 0,
                       "effects": [{"status": "resist_up", "turns": 2, "amount": 0.2}]}}
    mate, rear = f("mate", "party", speed=2.0), f("rear", "party", speed=2.0, row="back")
    hero = me(["t_buff"])
    go(content, [hero, mate, rear], [idle()], spec)
    assert "resist_up" in hero.status and "resist_up" in mate.status and not rear.status


def test_a_set_with_hedge_of_spears_strikes_every_foe_at_its_share_and_one_without_strikes_the_first(content):
    spec = {"t_set": ab("Test Set", target="self", set={"turns": 1})}

    def strikes(ak):
        foes = [f("a", "foes", hp=100000.0, attack=0.0, speed=1.0), f("b", "foes", hp=100000.0, attack=0.0, speed=1.0)]
        res, _ = go(content, [me(["t_set"], ak=ak)], foes, spec)
        return lost(res, "a"), lost(res, "b")
    plain, hedge = strikes({}), strikes({"set_every": 0.8})
    assert sorted(plain) == [0, pytest.approx(20.0)]
    assert hedge == (pytest.approx(16.0), pytest.approx(16.0))


def test_a_passive_that_counts_only_while_set_is_valid_and_a_buff_row_must_be_front_or_back(content):
    assert validate(content) == []
    bad = copy.deepcopy(content)
    bad.abilities["locked_shields"]["ally_row"] = "middle"
    assert any("ally_row" in e for e in validate(bad))
    bad = copy.deepcopy(content)
    bad.abilities["spear_wall_thrust"]["ally_row"] = "front"
    assert any("ally_row" in e for e in validate(bad))
