"""The skills menu shows each learned skill's description, as the skill book does, and no description names a stat requirement (docs/PLAYTEST_FIXES.md, P4:
stat requirements were removed in ec2334a, so "Needs 14 intelligence" is wrong)."""
import re
from pathlib import Path

import pytest

from worldgod.content import load_content

ROOT = Path(__file__).resolve().parents[1]
STATS = r"(strength|dexterity|constitution|intelligence|wisdom|charisma|agility|STR|DEX|CON|INT|WIS|CHA|AGI)"


@pytest.fixture(scope="module")
def content():
    return load_content(ROOT / "content")


def test_no_description_names_a_stat_requirement(content):
    pattern = re.compile(rf"\b(needs?|requires?|required)\b[^.]*\b\d+\s+{STATS}\b|\b(needs?|requires?)\s+\d+\b", re.I)
    found = []
    for table in (content.skills, content.abilities, content.classes):
        for key, spec in table.items():
            text = spec.get("description", "") if isinstance(spec, dict) else ""
            if pattern.search(text):
                found.append((key, text))
    assert found == []


def test_the_skills_menu_draws_a_learned_skills_description():
    js, css = (ROOT / "src" / "worldgod" / "player" / n for n in ("screen_skills.js", "player.css"))
    js, css = js.read_text(encoding="utf-8"), css.read_text(encoding="utf-8")
    assert "n.status === 'learned' && n.description" in js and 'class="desc"' in js
    assert ".node .desc" in css
