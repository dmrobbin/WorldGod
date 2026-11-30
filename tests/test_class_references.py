"""Config and the world's people must name classes that exist. A rewrite that drops a class must fail validation."""
from pathlib import Path

import pytest

from worldgod.content import load_content, validate_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def test_the_live_content_names_only_classes_that_exist(content):
    assert not [e for e in validate_content(content) if "does not exist" in e]


def test_a_missing_guild_training_class_is_reported(content):
    content.config["guild"]["training"].append("no_such_class")
    assert any("guild.training" in e and "no_such_class" in e for e in validate_content(content))


def test_a_missing_subsidy_class_is_reported(content):
    content.config["economy"]["subsidy"]["classes"].append("no_such_class")
    assert any("subsidy" in e and "no_such_class" in e for e in validate_content(content))


def test_a_person_with_a_missing_class_is_reported(content):
    content.world["npcs"]["aldren"]["class"] = "no_such_class"
    assert any("world.npcs.aldren" in e for e in validate_content(content))
