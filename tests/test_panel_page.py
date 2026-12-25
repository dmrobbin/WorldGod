"""U2: a rail window is a panel beside the rail, over the Main screen (which stays drawn under it, inert and dimmed), not a view that replaces it. The suite has no
browser, so these check the wiring in the page's files; the behaviour was checked in a real game at 1280 and 1024 (a human and a monster)."""
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_windows_are_sections_of_one_panel_with_a_title_back_close_and_tabs():
    html = _src("index.html")
    assert 'id="panel"' in html and 'role="dialog"' in html and 'aria-labelledby="windowTitle"' in html
    assert 'id="panelBody"' in html and 'id="panelClose"' in html and 'id="panelScrim"' in html and 'id="backBtn"' in html and 'id="slotTabs"' in html
    body = html[html.index('id="panelBody"'):html.index('id="panelScrim"')]
    for win in ("win-sheet", "win-equip", "win-mutations", "win-tree", "win-map", "win-dungeons", "win-travel", "win-journal-now", "win-saves"):
        assert 'id="' + win + '"' in body, win
    assert 'id="view-home"' not in body and 'id="view-depths"' not in body and 'id="view-combat"' not in html[html.index('id="panelBody"'):html.index('id="panelScrim"')]


def test_the_main_screen_stays_on_screen_under_a_panel_and_is_inert():
    shell = _src("shell.js")
    assert "const panelId = mode === 'play' && !WG.combatActive && top ? top.id : null;" in shell
    assert "$(id).hidden = id !== show && id !== panelId;" in shell                      # the base view and the panel's window are the two on screen
    assert "$(id).inert = !!panelId" in shell and "'view-home', 'view-depths'" in shell
    assert "window.scrollTo(0, 0)" not in _src("core.js").split("WG.open = function")[1].split("WG.back")[0]   # opening a window does not scroll the page


def test_a_panel_is_sized_by_window_and_closes_four_ways():
    shell, core = _src("shell.js"), _src("core.js")
    for size in ("'narrow'", "'mid'", "'wide'"):
        assert size in shell
    assert "'win-equip': 'wide'" in shell and "'win-sheet': 'narrow'" in shell and "'win-mutations': 'wide'" in shell and "'win-tree': 'wide'" in shell
    assert "$('panelClose').addEventListener('click', () => WG.closeAll(true))" in shell and "$('panelScrim').addEventListener('click', () => WG.closeAll(true))" in shell
    assert "e.key !== 'Tab'" in shell and "WG.closeAll(true)" in shell                   # Tab off either end closes it and goes back to the opener
    assert "WG.closeAll = function (focus)" in core and "WG.stack[0].opener" in core
    assert "WG.back = function" in core and "WG.stack.pop()" in core                      # Esc and Back still go one step


def test_the_status_cards_no_longer_repeat_the_top_bars_meters():
    for name in ("screen_main.js", "screen_depths.js"):
        js = _src(name)
        assert "WG.meter('HP'" not in js and "WG.meter('MP'" not in js and "WG.meter('XP'" not in js, name
    assert "to level" in _src("screen_main.js") and "bio-mass" in _src("screen_depths.js")


def test_the_panel_css_is_one_block():
    css = _src("player.css")
    assert css.count("/* U2 begin") == 1 and css.count("/* U2 end */") == 1
    block = css[css.index("/* U2 begin"):css.index("/* U2 end */")]
    for rule in (".panel {", ".panel-scrim {", ".panel-body {", ".panel-x {"):
        assert rule in block, rule


def test_a_prompt_that_arrives_under_a_panel_is_announced_in_a_notice_with_a_show_button():
    shell, core, css = _src("shell.js"), _src("core.js"), _src("player.css")
    assert "function announcePrompts(prompts)" in shell and "announcePrompts(prompts);" in shell
    assert "promptIds.has(p.id) || !WG.top()" in shell                                   # only a new prompt, and only while a window is open: one already waiting raises nothing
    assert "stay: true" in shell and "label: 'Show'" in shell and "WG.closeAll(false)" in shell and "button[data-prompt]" in shell
    assert "WG.toast = function (title, text, kind, opts)" in core and "opts.stay" in core and "opts.button" in core
    assert ".toasts .btn { pointer-events: auto;" in css


def test_the_panel_title_shows_a_focus_ring_only_after_a_key():
    shell, css = _src("shell.js"), _src("player.css")
    assert "dataset.input = 'pointer'" in shell and "dataset.input = 'key'" in shell
    assert 'html[data-input="pointer"] .panel-head strong:focus { outline: none; }' in css
