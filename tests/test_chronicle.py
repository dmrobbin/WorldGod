from pathlib import Path

import pytest

from worldgod.chronicle import chronicle, chronicle_markdown
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.report import render_report
from worldgod.scenarios import blacksmith_commission

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


_RUNS = {}  # the tests below only read a finished age, so each (cycles, seed) is simulated once


def run(content, cycles, seed="chronicle"):
    if (cycles, seed) not in _RUNS:
        world = build_world(content, seed)
        scripted = blacksmith_commission()
        for _ in range(cycles):
            run_cycle(world, content, scripted.get(world.cycle + 1, []))
        _RUNS[(cycles, seed)] = world
    return _RUNS[(cycles, seed)]


def test_empty_world_has_no_story(content):
    world = build_world(content, "empty")
    assert chronicle(world, content) == []


def test_story_has_prologue_chapters_and_epilogue(content):
    world = run(content, 25)
    titles = [s["title"] for s in chronicle(world, content)]
    assert titles[0] == "Prologue" and titles[-1] == "Epilogue"
    chapters = [t for t in titles if t.startswith("Chapter")]
    assert len(chapters) == 3  # 25 cycles at 10 per chapter


def test_story_is_the_same_every_time_for_the_same_run(content):
    a = chronicle_markdown(run(content, 15), content)
    b = chronicle_markdown(run(content, 15), content)
    assert a == b


def test_story_names_the_big_events(content):
    world = run(content, 30)
    text = chronicle_markdown(world, content)
    big = [e for e in world.events if "changed hands" in e.text]
    if big:
        assert big[0].text.rstrip(".") in text or "changed hands" in text


def test_story_never_reveals_a_masked_thief(content):
    world = run(content, 10)
    text = chronicle_markdown(world, content)
    assert "Player B" not in text


def test_story_has_no_doubled_articles(content):
    text = chronicle_markdown(run(content, 5), content)
    assert "The The" not in text and "the The" not in text


def test_report_contains_the_chronicle(content):
    world = run(content, 12)
    html = render_report(world, content)
    assert 'id="chronicle"' in html and "Epilogue" in html
