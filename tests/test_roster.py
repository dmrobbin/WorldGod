"""The roster's targets add up to the goal doc's total, and the roster check reports the classes that differ from them."""
import copy
from pathlib import Path

import pytest

from worldgod import roster
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def test_the_targets_add_up_to_the_goal_docs_total():
    assert roster.total() == 105   # 104 before the Holy Champion quest added the Sacred Armsman (2026-12-29); 102 before T26 added the Phalanx Spear and the Phalanx Marshal; 100 before T21 (the six Cleric classes arrive; four of them were noble faith classes of the same names); 96 before T20 added the Vanguard, the Dragoon, the Ravager and the Lord of the Line; 89 before T19 added the Archer, the Sharpshooter, the Warbow, the Martial Artist, the Marksman, the Arrowstorm and the Grandmaster; 86 before T18 added the Ranger, the Blade Virtuoso and the Deadeye; 82 before T17 added the Blade Dancer, the Warbreaker, the Sword Saint and the Dreadnought; 80 before T16 added the Phantasmist and the Dominator; 79 before T15 added the Rune Master; 78 before T13 added the Runeblade; 71 before T12 added the three mages and four epic classes (G14 T12); 72 until the Duelist merged into the Rogue (G14 T5b); 72 again when the Archer arrives (T18)


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_a_class_outside_the_targets_is_reported(content):
    content.classes["test_extra"] = copy.deepcopy(content.classes["halberdier"])
    content.classes["test_extra"]["caste"] = "noble"
    content.classes["test_extra"]["family"] = "faith"
    content.classes["test_extra"]["tier"] = "epic"
    assert any("noble/faith/epic" in p for p in roster.problems(content))


def test_the_roster_matches_the_targets(content):
    # this is the swap gate: the live roster passes only once the new roster has replaced the old one
    assert roster.problems(content) == []
