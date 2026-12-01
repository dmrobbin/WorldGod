from pathlib import Path

import pytest

from worldgod.content import FILES, parse_content
from worldgod.studio import apply_changes, render_page, settings_fields, read_texts
from worldgod.yamledit import set_scalar

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"

SAMPLE = """# top comment
balance:
  decay: 0.1        # how fast it drifts
  threshold: 70
other:
  decay: 9          # same key name, different section
"""


def test_set_scalar_keeps_comments_and_layout():
    out = set_scalar(SAMPLE, ["balance", "decay"], 0.25)
    assert "decay: 0.25        # how fast it drifts" in out
    assert out.startswith("# top comment\n")


def test_set_scalar_only_touches_the_right_section():
    out = set_scalar(SAMPLE, ["other", "decay"], 3)
    assert "  decay: 0.1" in out          # balance.decay untouched
    assert "  decay: 3          # same key" in out


def test_set_scalar_writes_bools_and_ints():
    text = "factions:\n  crown:\n    can_ally: true\n    tolerance: 5\n"
    out = set_scalar(text, ["factions", "crown", "can_ally"], False)
    out = set_scalar(out, ["factions", "crown", "tolerance"], 8)
    assert "can_ally: false" in out and "tolerance: 8" in out


def test_set_value_replaces_an_inventory_mapping_in_place():
    from worldgod.yamledit import set_value
    text = "npcs:\n  pa:\n    name: x\n    inventory: {ore: 1}   # starting holdings\n"
    out = set_value(text, ["npcs", "pa", "inventory"], {"ore": 3, "supplies": 2})
    assert "inventory: {ore: 3, supplies: 2}   # starting holdings" in out


def test_set_value_adds_a_missing_key_to_its_block():
    from worldgod.yamledit import set_value
    text = "npcs:\n  pa:\n    name: x\n    power: 2\n"
    out = set_value(text, ["npcs", "pa", "wealth"], 4)
    assert "  pa:\n    wealth: 4\n" in out
    assert out.count("power: 2") == 1


def test_set_value_refuses_a_missing_parent():
    from worldgod.yamledit import set_value
    with pytest.raises(KeyError):
        set_value("npcs:\n  pa:\n    name: x\n", ["nowhere", "pa", "wealth"], 4)


def test_set_scalar_refuses_a_missing_path():
    with pytest.raises(KeyError):
        set_scalar(SAMPLE, ["balance", "nope"], 1)


def test_settings_cover_config_factions_goddesses_and_people():
    texts = read_texts(CONTENT_DIR)
    paths = {(f["file"], ".".join(f["path"])) for f in settings_fields(texts)}
    assert ("config.yaml", "balance.decay") in paths
    assert ("config.yaml", "goddesses.dire_below") in paths
    assert ("world.yaml", "factions.crown.desired_score") in paths
    assert ("world.yaml", "goddesses.chaos.power") in paths
    assert ("world.yaml", "npcs.maw.level") in paths


def test_a_valid_change_is_applied_and_still_validates():
    texts = read_texts(CONTENT_DIR)
    new = apply_changes(texts, [{"file": "world.yaml", "path": ["factions", "crown", "desired_score"], "value": 60}])
    parse_content(new)  # does not raise
    assert "desired_score: 60" in new["world.yaml"]


def test_an_invalid_change_is_rejected_and_nothing_is_written():
    texts = read_texts(CONTENT_DIR)
    with pytest.raises(ValueError):
        apply_changes(texts, [{"file": "world.yaml", "path": ["factions", "crown", "leader"], "value": "nobody"}])


def test_page_has_run_and_save_controls():
    page = render_page(read_texts(CONTENT_DIR), recent=[])
    assert "Run simulation" in page and "Save settings" in page
    assert 'data-file="world.yaml"' in page and "desired_score" in page
    assert "Faction: The Crown" in page


def test_every_content_file_is_known():
    assert set(FILES) == {"config.yaml", "actions.yaml", "archetypes.yaml", "world.yaml", "classes.yaml", "skills.yaml", "recipes.yaml", "dungeons.yaml", "abilities.yaml", "monsters.yaml", "mutations.yaml", "spells.yaml", "wild.yaml"}


def test_starting_resources_page_has_goddess_starting_power():
    from worldgod.studio import render_factions_page
    page = render_factions_page(read_texts(CONTENT_DIR))
    assert "Goddesses" in page
    assert 'data-path="[&quot;goddesses&quot;, &quot;discord&quot;, &quot;power&quot;]"' in page


def test_settings_page_styles_its_navigation_as_buttons():
    page = render_page(read_texts(CONTENT_DIR), recent=[])
    assert ".nav a" in page and "Starting resources" in page
