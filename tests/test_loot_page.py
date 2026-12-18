"""The loot pop-up (P7): the page shows a chest's loot question as a modal of its own, sends Need, Greed or Pass through the room answer, and shows every roll. The
suite has no browser, so these check the wiring; the behaviour was checked in a real dungeon run (a gold chest, two items and an epic chest, with a companion) at 1280 and 1024."""
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_page_has_the_dialog_and_loads_its_script_before_the_fight_screen():
    html = _src("index.html")
    assert 'id="lootDialog"' in html and 'id="lootBody"' in html and 'id="lootActs"' in html
    assert html.index("screen_loot.js") < html.index("screen_combat.js")


def test_a_loot_question_opens_the_pop_up_and_the_answer_goes_through_the_room_answer():
    js = _src("screen_combat.js")
    assert "p.room_kind === 'loot'" in js and "WG.loot.show(p, choice => sendCombat({kind: 'room', choice: choice}))" in js
    assert "WG.loot.isOpen()" in js and "WG.loot.hide()" in js and "WG.loot.retry(j.error)" in js


def test_the_pop_up_shows_every_roll_and_who_won_and_esc_does_not_answer():
    js = _src("screen_loot.js")
    assert "data-loot=\"need\"" in js and "data-loot=\"greed\"" in js and "data-loot=\"pass\"" in js and "data-loot=\"continue\"" in js
    assert "r.rolls" in js and "'Wins'" in js and "left behind" in js and "split among those standing" in js
    assert "addEventListener('cancel', e => e.preventDefault())" in js
