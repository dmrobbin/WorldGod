from pathlib import Path
from html.parser import HTMLParser

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.report import render_report
from worldgod.scenarios import blacksmith_commission

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


class _TagChecker(HTMLParser):
    """Catches unbalanced tags, the most common way hand-built HTML breaks."""
    VOID = {"meta", "link", "br", "img", "input", "line", "path", "rect", "circle"}

    def __init__(self):
        super().__init__()
        self.stack, self.errors = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unexpected </{tag}>, open: {self.stack[-3:]}")
        else:
            self.stack.pop()


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def _run(content, cycles):
    world = build_world(content, "report-test")
    scripted = blacksmith_commission()
    for _ in range(cycles):
        run_cycle(world, content, scripted.get(world.cycle + 1, []))
    return world


def test_report_renders_every_section(content):
    html = render_report(_run(content, 4), content)
    for anchor in ("overview", "balance", "factions", "regions", "people",
                   "decisions", "log", "players", "config"):
        assert f'id="{anchor}"' in html


def test_report_is_well_formed(content):
    checker = _TagChecker()
    checker.feed(render_report(_run(content, 4), content))
    assert checker.errors == []
    assert checker.stack == []


def test_report_shows_the_decision_reasons(content):
    # People decide on the action tick (every 12 beats), so one full action tick is needed for decisions to show.
    html = render_report(_run(content, 12), content)
    assert "score" in html and "gain" in html and "risk" in html
    assert "ineligible" in html  # ruled-out options are shown, not hidden


def test_report_keeps_thief_anonymous_in_public_log_but_shows_designer_view(content):
    html = render_report(_run(content, 2), content)
    assert "masked thief" in html
    assert "Designer view" in html  # the warning that this page holds hidden info


def test_empty_world_still_renders(content):
    html = render_report(build_world(content, "empty"), content)
    assert 'id="balance"' in html
    assert "No cycles yet" in html or "Nothing to chart yet" in html


def test_report_escapes_html_in_player_text(content):
    world = _run(content, 1)
    world.players["pa"].name = "<script>alert(1)</script>"
    html = render_report(world, content)
    assert "<script>alert(1)</script>" not in html
