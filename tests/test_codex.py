"""The codex: every class and skill has a page, and every link in it leads to a page that exists."""
import re
from pathlib import Path

import pytest

from worldgod.codex import build
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
HREF = re.compile(r"href='([^'#]+)'")


@pytest.fixture(scope="module")
def codex(tmp_path_factory):
    content = load_content(CONTENT_DIR)
    out = tmp_path_factory.mktemp("codex")
    counts = build(content, out)
    return content, out, counts


def test_every_class_and_skill_has_a_page(codex):
    content, out, counts = codex
    assert counts["classes"] == len(content.classes)
    assert counts["skills"] == len(content.skills)
    for cid in content.classes:
        assert (out / "classes" / f"{cid}.html").exists(), cid
    for sid in content.skills:
        assert (out / "skills" / f"{sid}.html").exists(), sid


def test_the_hub_and_the_lists_exist(codex):
    _, out, _ = codex
    for name in ("index.html", "classes.html", "skills.html", "glossary.html", "style.css"):
        assert (out / name).exists(), name


def test_every_link_in_the_codex_leads_to_a_page(codex):
    _, out, _ = codex
    missing = []
    for page in out.rglob("*.html"):
        for target in HREF.findall(page.read_text(encoding="utf-8")):
            if target.startswith(("http", "mailto")):
                continue
            if not (page.parent / target).resolve().exists():
                missing.append(f"{page.relative_to(out)} -> {target}")
    assert not missing, missing


def test_a_class_page_explains_its_growth_and_prerequisites(codex):
    content, out, _ = codex
    page = (out / "classes" / "halberdier.html").read_text(encoding="utf-8")  # an advanced class has prerequisites
    level = content.classes["halberdier"]["prerequisites"]["classes"]["pikeman"]
    assert "Growth" in page and "Prerequisites" in page
    assert f"Reach level {level} as a pikeman" in page and "STR above" not in page  # a level in the class below, never a stat or a character level


def test_a_skill_page_says_what_it_does(codex):
    content, out, _ = codex
    active = next(s for s, v in content.skills.items() if v.get("kind") == "active" and v.get("action"))
    page = (out / "skills" / f"{active}.html").read_text(encoding="utf-8")
    assert "Used as an action" in page
    assert "{target}" not in page  # placeholders are filled in for the reader


def test_the_progress_column_counts_people_in_the_seed_world(codex):
    _, out, _ = codex
    listing = (out / "classes.html").read_text(encoding="utf-8")
    assert "In seed world" in listing and "Status" in listing
