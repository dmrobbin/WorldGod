"""The designer page is generated from the current content, so its lists match the game's."""
from pathlib import Path

from worldgod.content import load_content
from worldgod.designer import build

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def test_the_designer_page_is_built_from_the_content(tmp_path):
    content = load_content(CONTENT_DIR)
    page = build(content, tmp_path / "index.html")
    html = page.read_text(encoding="utf-8")
    assert "__DATA__" not in html
    assert "const D = {" in html
    assert '"conjurer_spell_book"' in html and '"conjurer"' in html  # existing skills and classes are offered
    assert '"fire"' in html  # the damage types are offered as effects
    assert "</script>" in html and html.count("</script>") == 1  # the data cannot close the script early


def test_the_examples_form_a_consistent_monster_line():
    """The starter brood line, with its skills nested under their stages and its new abilities added, has no problems."""
    import dataclasses

    from worldgod.designer import EXAMPLES
    from worldgod.monsters import problems

    content = load_content(CONTENT_DIR)
    abilities = dict(content.abilities)
    abilities.update(EXAMPLES["abilities"])
    skills = dict(content.skills)
    for sid, skill in EXAMPLES["skills"].items():
        if "monster" not in skill:
            skills[sid] = skill
    stages_of = {}
    for sid, skill in EXAMPLES["skills"].items():
        if "monster" in skill:
            entry = {"id": sid, **{k: v for k, v in skill.items() if k not in ("monster", "stage", "notes")}}
            stages_of.setdefault((skill["monster"], skill["stage"]), []).append(entry)
    lines = {}
    for lid, line in EXAMPLES["lines"].items():
        stages = []
        for stage in line["stages"]:
            stages.append({**stage, "skills": stages_of.get((lid, stage["id"]), [])})
        lines[lid] = {**line, "stages": stages}
    # the starter line is the one the world's hatchlings join: the config names the real brood line, so point it at the example
    starter = next(iter(EXAMPLES["lines"]))
    config = {**content.config, "monsters": {**content.config["monsters"], "default_line": starter}}
    merged = dataclasses.replace(content, abilities=abilities, skills=skills, config=config)
    assert problems(lines, merged) == []
