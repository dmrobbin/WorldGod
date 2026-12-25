"""P6: the desktop fight layout. The fighters in one row, then "What just happened" (the last five), then the command as columns across, then the
fight's log. Damage and healing are whole numbers, and each fighter's floating numbers sit in a strip of their own, side by side, so they never land on
each other or on the condition word. The suite has no browser, so these check the wiring in the page's files; the layout was checked in a real fight
(a dungeon room with a companion) at 1280 and 1024."""
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_grid_runs_top_to_bottom_fighters_card_command_log():
    css = _src("player.css")
    assert 'grid-template-areas: "boxes" "card" "cmd" "log";' in css
    assert ".fx-grid > .boxes { grid-area: boxes; display: flex;" in css and ".fx-grid > .boxes ul { display: flex; flex-wrap: wrap; }" in css
    assert ".fx-grid > .boxes > section { flex: var(--n, 1) 1 0;" in css                  # each window's share of the row is its fighters


def test_what_just_happened_holds_the_last_five_things_shown():
    js = _src("screen_combat.js")
    assert "const RECENT = 5;" in js and "recent.unshift(" in js and "recent.length = Math.min(recent.length, RECENT)" in js
    assert "recent = [];" in js                                                             # a new fight starts the list again
    assert '<ol class="fx-recent">' in js and ".fx-recent" in _src("player.css")


def test_the_command_is_a_bar_with_skills_and_items_opening_a_list_above_it():
    js, css, html = _src("screen_combat.js"), _src("player.css"), _src("index.html")
    for part in ("id: 'strike'", "id: 'skills'", "id: 'items'", "id: 'brace'", "id: 'retreat'", "key: 'A'", "key: 'K'", "key: 'I'", "key: 'G'", "key: 'R'", '<div class="cmdbar"'):
        assert part in js, part
    assert ".cmdbar {" in css and ".cmd-pop {" in css and 'id="cmdPop"' in html and 'id="cpList"' in html
    assert "cmd-cols" not in js and "fxTgt" not in js and "fx-target" not in css            # the columns and the Target radios are gone: the foe cards pick the target
    assert "aria-pressed" in js and "WG.tag('Target', 'foe')" in js and "retarget(f.key)" in js


def test_the_skills_list_is_grouped_sorted_and_keeps_what_cannot_be_used():
    js = _src("screen_combat.js")
    for part in ("rank_order", "Rank ' + esc(r.rank)", "a.source", "v.passives", "'Always on'", "r.why", "closePop(true)", "aria-haspopup=\"dialog\"", "mana:", "name:"):
        assert part in js, part
    for tab in ("'Species'", "'Mutations'", "'Class'", "'Spells'", "'Scrolls'"):
        assert tab in js, tab


def test_damage_and_healing_are_whole_numbers():
    js = _src("screen_combat.js")
    assert "const whole = q =>" in js and js.count("const whole =") == 1
    assert "whole(t.amount)" in js and "whole(t.healed)" in js and "whole(e.amount)" in js
    # no raw amount is written into a card, a log line or a float
    for raw in ("'-' + t.amount", "'+' + t.healed", "'<b class=\"n\">' + t.amount", "' + t.amount + '</span>"):
        assert raw not in js


def test_floating_numbers_have_a_strip_in_the_box_not_a_fixed_corner():
    js, css = _src("screen_combat.js"), _src("player.css")
    assert js.index('class="float-layer"') < js.index('class="foe-lore"')                   # between the name row and the bar, inside the button
    assert "el.style.top" not in js
    assert "#view-combat .float-layer { display: flex; flex-wrap: wrap;" in css
    float_rule = css.split("#view-combat .float { font:")[1].split("}")[0]
    assert "position: absolute" not in float_rule


def test_the_skills_list_does_not_leak_focus():
    js = _src("screen_combat.js")
    assert "$('cmdPop').addEventListener('focusout'" in js and "closePop(false)" in js                    # focus moved to something else on the page: the list is put away
    assert "e.key === 'Tab'" in js and "document.activeElement === f[f.length - 1]" in js and "e.shiftKey && document.activeElement === f[0]" in js   # Tab out of either end: closed, focus back on the opener
    assert ".cb-cmd, #battleBoxes .unit-btn" in js                                                         # the opener buttons and the foe cards keep it open (a foe card retargets)
