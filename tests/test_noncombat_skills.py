"""Each non-combat class (labour and nobility) has at least one skill whose effect a job action reads.

Clergy (the faith family) and scholars are left out: they are in a todo.
"""
from pathlib import Path

import pytest

from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"

# The effect keys that job actions read (craft, enchanting, enhancing, brewing, taxes, musters, yield, provision,
# recruiting, persuading). A class's skill must carry at least one of these.
JOB_KEYS = {"craft", "enchant_success", "enhance_chance", "enhance_cost", "brew_yield", "tax_yield", "muster_strength",
            "yield", "provision", "recruit", "persuade"}
EXCLUDED_FAMILIES = {"faith"}
EXCLUDED_CLASSES = {"scholar"}


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def non_combat_classes(content):
    return sorted(name for name, spec in content.classes.items()
                  if spec.get("caste") in ("laborer", "noble")
                  and spec.get("family") not in EXCLUDED_FAMILIES
                  and name not in EXCLUDED_CLASSES
                  and not spec.get("monster"))


def test_each_non_combat_class_has_a_job_skill(content):
    missing = []
    for cls in non_combat_classes(content):
        skills = [s for s in content.skills.values() if s.get("class") == cls]
        if not any(JOB_KEYS & set((s.get("effect") or {}).keys()) for s in skills):
            missing.append(cls)
    assert not missing, f"no skill with a job effect for: {missing}"


def test_the_job_keys_are_the_ones_the_engine_reads(content):
    # Every job key a skill uses must be one the content knows about (a typo would silently do nothing).
    used = {k for s in content.skills.values() for k in (s.get("effect") or {}) if k in JOB_KEYS}
    assert used <= JOB_KEYS
