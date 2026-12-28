"""G14 T25: the playthrough fixes. A pick prompt carries each option's name and what it does; the Class window of a human has its own data; the class card's
notes are not marked "Unavailable"."""
from pathlib import Path

import pytest

from worldgod import session

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"


def _made(cls):
    session.start(CONTENT_DIR, "g14-t25", "none")
    session._state["characters"].clear()
    session._state["queued"].clear()
    made = session.create_character("p1", {"name": "Tess", "classes": [cls]})
    world, content = session.current()
    return world, content, world.npcs[made["id"]]


@pytest.fixture
def arcanist():
    yield _made("arcanist")
    session._state["characters"].clear()
    session._state["queued"].clear()


@pytest.fixture
def cleric():
    yield _made("order_cleric")
    session._state["characters"].clear()
    session._state["queued"].clear()


def test_a_spell_pick_is_offered_with_each_spells_name_and_what_it_does(arcanist):
    world, content, person = arcanist
    session._sync_pick_prompts()
    picks = [p for p in session.pending_prompts() if p.get("kind") == "pick"]
    assert len(picks) == 2 and all(p["label"] == "Choose a spell" for p in picks)
    for prompt in picks:
        assert [c["id"] for c in prompt["choices"]] == prompt["options"]
        flame = next(c for c in prompt["choices"] if c["id"] == "flame_bolt")
        assert flame["label"] == "Flame Bolt" and "fire damage" in flame["note"]


def test_a_cleric_is_offered_the_two_cleric_spells_by_name(cleric):
    world, content, person = cleric
    session._sync_pick_prompts()
    prompt = next(p for p in session.pending_prompts() if p.get("kind") == "pick")
    assert {c["label"] for c in prompt["choices"]} == {"Aegis of Faith", "Warding Circle"}
    assert all(c["note"] for c in prompt["choices"])


def test_the_class_window_reads_the_class_its_level_and_what_it_leads_to(arcanist):
    world, content, person = arcanist
    view = session.class_view("p1")
    assert view["label"] == "Arcanist" and view["tier"] == "basic" and view["family"] == "arcane" and view["class_level"] == 1
    assert {s["id"] for s in view["steps"]} >= {"fire_mage", "ice_mage", "lightning_mage", "spellblade", "warlock"}
    fire = next(s for s in view["steps"] if s["id"] == "fire_mage")
    assert not fire["ready"] and fire["needs"] == [{"text": "Arcanist 10", "met": False, "have": 1}]
    assert view["tree"]["root"]["id"] == "arcanist" and view["growth"] and view["trained_in"]


def test_the_class_window_says_a_class_is_ready_when_its_needs_are_met(arcanist):
    world, content, person = arcanist
    person.class_history["arcanist"] = 10
    fire = next(s for s in session.class_view("p1")["steps"] if s["id"] == "fire_mage")
    assert fire["ready"] and fire["needs"][0]["met"]


def test_the_class_window_has_no_character_to_read_for_nobody():
    session.start(CONTENT_DIR, "g14-t25b", "none")
    session._state["characters"].clear()
    assert "error" in session.class_view("p9")


def test_the_page_has_a_class_window_and_the_rail_opens_it():
    html = (PLAYER_DIR / "index.html").read_text(encoding="utf-8")
    shell = (PLAYER_DIR / "shell.js").read_text(encoding="utf-8")
    assert 'id="win-class"' in html and "/play/screen_yourclass.js" in html and (PLAYER_DIR / "screen_yourclass.js").exists()
    assert "tabs: [{label: 'Class', win: 'win-class'}]" in shell and "'win-class'" in shell.split("WINDOW_VIEWS = [")[1].split("]")[0]


def test_the_class_card_marks_its_notes_as_notes_not_as_unavailable():
    js = (PLAYER_DIR / "screen_class.js").read_text(encoding="utf-8")
    css = (PLAYER_DIR / "player.css").read_text(encoding="utf-8")
    assert 'class="class-warn">\' + esc(p.gear_line)' in js and ".class-warn" in css
    assert "You are already at this level or below" not in js
