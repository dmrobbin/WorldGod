"""P6 and U4: the desktop fight layout. Top to bottom: the turn strip (round, a chip a fighter, the playback and speed controls), the foes as a grid of cards, the
Last line with the Fight log button, your side as a row of cards, the command bar; the whole log opens under the Last line. Damage and healing are whole numbers, and
each fighter's floating numbers sit over the card's free corner, side by side. The suite has no browser, so these check the wiring in the page's files; the layout
was checked with 1, 3, 5 and 6 foes and a side of 1 and 3, for a human and for a monster, at 1280 and 1024."""
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_grid_runs_top_to_bottom_foes_last_log_side_command():
    css, html = _src("player.css"), _src("index.html")
    assert ".fx-grid { display: flex; flex-direction: column;" in css                                                     # one column (not a grid: a grid cell would hold the sticky command bar in place)
    assert ".fx-foes { order: 1; } .fx-last { order: 2; } .fx-log { order: 3; } .fx-side { order: 4; } .fx-cmd { order: 5; }" in css
    assert ".fx-grid > .boxes { display: contents; }" in css and ".fx-grid > .boxes[hidden] { display: none; }" in css   # the foes, the Last line and your side are items of the one column
    assert "#view-combat ul.fx-cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));" in css          # three to a row; a fourth wraps
    order = [html.index(i) for i in ('id="fxTop"', 'id="foeList"', 'id="fxLast"', 'id="sideList"', 'id="fxCmd"', 'id="fxLogWin"')]
    assert order == sorted(order)                                                                                         # the page reads in the same order it draws


def test_the_turn_strip_is_the_round_a_chip_a_fighter_and_the_controls():
    js, css, html = _src("screen_combat.js"), _src("player.css"), _src("index.html")
    strip = html[html.index('id="fxTop"'):html.index('id="fxGrid"')]
    for part in ('id="combatRound"', 'id="combatOrder"', 'id="fxPause"', 'id="fxNext"', 'id="fxSkip"', 'name="fxSpeed" value="slow"', 'value="normal"', 'value="fast"'):
        assert part in strip, part                                                          # the speed and playback controls live at the end of the strip
    assert "'<span class=\"nw\"> · now</span>'" in js and "is-done" in js and "is-fallen" in js   # "Name · now" for whoever acts, the ones who have acted dimmed
    assert ".init li.is-now { background: var(--signal);" in css and ".init li.is-done {" in css      # amber means now
    assert ".fx-strip > .lab { flex: none; }" in css and ".init { display: flex; flex: 1 1 auto; flex-wrap: wrap;" in css and ".fx-ctl { display: flex; flex: none;" in css   # the round stays left, the chips wrap in their own box, the controls drop to a second line before they squeeze them


def test_the_command_bar_is_stuck_to_the_bottom_of_the_screen_and_the_fights_own_log_replaces_the_page_log():
    css, js, shell = _src("player.css"), _src("screen_combat.js"), _src("shell.js")
    assert "#view-combat .fx-cmd { position: sticky; bottom: 0;" in css and "background: var(--panel-solid); border-top: 1px solid var(--line-hi);" in css
    assert "const whatIs = f => f.kind || " in js                                                                          # your side's tag is the class or species the server sends
    assert "$('fxCmd').scrollIntoView" not in js                                                                          # it is always in view: nothing scrolls to it
    assert "WG.combatActive ||" in shell[shell.index("$('logBox').hidden"):shell.index("renderRail();")]                    # the page's Log box is not under a fight's field


def test_the_last_line_holds_the_latest_entry_and_the_log_opens_under_it():
    js, css, html = _src("screen_combat.js"), _src("player.css"), _src("index.html")
    assert 'id="fxLastText" role="status" aria-live="polite"' in html                      # the live region is kept: a screen reader hears each new line
    assert 'id="fxLogBtn" aria-expanded="false" aria-controls="fxLogWin"' in html and 'id="fxLogWin"' in html and 'id="combatLog"' in html and "hidden>" in html[html.index('id="fxLogWin"'):html.index('id="combatLog"')]
    assert "function setLast(" in js and "setCard" not in js and "const RECENT" not in js    # the five-row card is gone
    assert "addLog(" in js and "newRound(" in js                                           # the round-by-round history is still written, whole, to the log
    assert "function toggleLog(" in js and "e.key.toLowerCase() !== 'l'" in js            # L and the button open it
    assert "if (logOpen && phase === 'fight') { toggleLog(false); return true; }" in js    # Esc closes it
    assert "$('fxLogWin').hidden = solo || (!out && !logOpen)" in js                       # the conclusion still shows the whole log
    assert ".fx-last {" in css and ".fx-log .fx-scroll { max-height: 300px;" in css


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
    # T40: three pages (Usable now, Can't use now, Passive) in place of the source tabs, and under each page a heading for where a row comes from
    for part in ("['usable', 'Usable']", "['cant', \"Can't use now\"]", "['passive', 'Passive']", "label: 'Spells'", "label: 'Scrolls'", "label: 'Other'", "class=\"cmd-group-t cp-group\"", "role=\"tab\""):
        assert part in js, part
    for gone in ("'Species'", "'Mutations'", "[['all', 'All']"):
        assert gone not in js, gone
    assert 'role="tablist"' in _src("index.html") and 'aria-selected="true"' in _src("player.css")
    # a row does not repeat its source beside the name when it sits under that heading, and the footer fits the page
    assert "r.from && r.from !== heading" in js and "popRowHtml(r, n++, g.label)" in js
    assert "These can't be used right now; each says why \u00b7 Esc closes" in js.replace("\u00b7", "\u00b7") or "These can't be used right now; each says why · Esc closes" in js
    assert "Always on; nothing to click · Esc closes" in js and "Click a skill to use it on ' + targetName() + ' · Up and Down move · Esc closes" in js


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


def test_a_foe_card_is_name_line_level_target_bar_state_and_next_move():
    js, css = _src("screen_combat.js"), _src("player.css")
    for part in ('<small class="ln"></small><span class="lv"></span>', 'seg c20 foe', 'class="fx-state"', 'class="fx-next"', "WG.tag('Target', 'foe')", "Math.max(1, Math.round(pct / 5))"):
        assert part in js, part                                                              # a foe that stands keeps at least one of its twenty segments
    assert "#view-combat .seg.c20" in css and "5% - 2px" in css and "#view-combat .fx-cards .unit.side-foes.sel { border-color: var(--danger);" in css
    assert "WG.tag('Acting', 'now')" in js and "sideKind(f)" in js and 'class="pstate num"' in js   # your side: name, Acting or what it is and its level, HP / MP and row or status


def test_the_skills_list_does_not_leak_focus():
    js = _src("screen_combat.js")
    assert "$('cmdPop').addEventListener('focusout'" in js and "closePop(false)" in js                    # focus moved to something else on the page: the list is put away
    assert "e.key === 'Tab'" in js and "document.activeElement === f[f.length - 1]" in js and "e.shiftKey && document.activeElement === f[0]" in js   # Tab out of either end: closed, focus back on the opener
    assert ".cb-cmd, #battleBoxes .unit-btn" in js                                                         # the opener buttons and the foe cards keep it open (a foe card retargets)
