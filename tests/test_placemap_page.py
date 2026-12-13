"""The Main screen draws the place map (screen_placemap.js) from location.map. The suite has no browser, so these check the wiring in the page's
files: the markup the script draws into, the script being loaded, and the rules that keep the map usable (the same places in a list, a way to
skip the map by keyboard, a phone drawing, no colour that ignores the theme)."""
import re
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_page_has_the_three_columns_and_the_script_is_loaded():
    html = _src("index.html")
    for part in ('class="main-left"', 'class="main-centre"', 'class="main-side"', 'id="mainMap"', 'id="mainLast"', 'id="pmMapBtn"', 'id="pmListBtn"'):
        assert part in html, part
    assert html.index("/play/screen_main.js") < html.index("/play/screen_placemap.js") < html.index("/play/main.js")
    # the equipment card sits under Status (the left column), the log under the map (the centre), and the old Main-only log box steps aside
    left = html[html.index('class="main-left"'):html.index('class="main-centre"')]
    centre = html[html.index('class="main-centre"'):html.index('class="main-side"')]
    assert 'id="mainStatus"' in left and 'id="mainEquip"' in left and 'id="mainMapWin"' in centre and 'id="mainLogWin"' in centre
    assert "onMain ||" in _src("shell.js") and "mainLast" in _src("shell.js")


def test_the_map_is_drawn_from_the_servers_layout_and_walks_with_the_one_walk():
    js = _src("screen_placemap.js")
    assert "loc.map" in js and "layouts[mode]" in js and "WG.moveTo(t.to" in js and "WG.moveTo({type: 'zone'" in js
    assert "WG.placeMap" in _src("screen_placemap.js") and "WG.placeMap.draw(loc)" in _src("screen_main.js")
    assert "Math.random" not in js, "the drawing must be the same every time it is drawn"


def test_the_map_has_a_list_a_keyboard_way_round_it_and_a_phone_drawing():
    js, css = _src("screen_placemap.js"), _src("player.css")
    assert "worldgod.mapview" in js and "listHtml" in js                       # Map / List, remembered
    assert "data-pm-skip" in js and ".pm-skip:focus" in css                    # skip the map to the list
    assert "tabindex=\"0\"" in js and "ArrowLeft" in js and "e.key === 'Enter'" in js   # every place is a stop; arrows move between them
    assert "aria-label" in js and "aria-pressed" in js
    assert "li[data-for]" in js and 'data-for="' in _src("screen_location.js")  # the list and the map light each other
    assert re.search(r"@media \(max-width: 760px\) \{\s*\.pm-wide \{ display: none; \} \.pm-tall \{ display: block; \}", css)
    assert "order: 4" in css and "#mainMapWin { order: 1; }" in css            # phone: the map first, the log last


def test_the_drawing_uses_the_pages_colour_tokens_so_it_follows_the_theme():
    css = _src("player.css")
    block = css[css.index("===== 9. The place map"):]
    assert "var(--ink)" in block and "var(--signal)" in block and "var(--danger)" in block
    assert not re.search(r"#[0-9a-fA-F]{6}\b", block), "a fixed colour in the map's style would ignore the light theme"


def test_a_room_numbers_its_stations_like_the_list_and_has_a_door_and_number_keys():
    js, main = _src("screen_placemap.js"), _src("screen_main.js")
    assert "WG.mainActionList" in js and "WG.mainActionList = list" in main                 # one list feeds the rows and the stations
    assert "dataset.for = 'st-'" in main and 'data-id="st-' in js                          # row n and station n light each other
    assert "STATIONS" in main and "b.click()" in js                                        # a station presses its row's own button
    assert "numberKey" in js and "/^[1-6]$/" in js and "dialog[open]" in js                 # number keys: not in a field, not over a window or dialog
    assert "m.exit" in js and "WG.moveTo(out.to" in js                                     # the door is the walk out to the square
    assert 'data-map="interior"' in _src("player.css")                                     # in a room the actions come first
    assert "const goal = s.goal" in main                                                    # the goal's action leads its class


def test_the_trail_says_a_name_once_and_the_ways_out_are_numbered():
    main, js = _src("screen_main.js"), _src("screen_placemap.js")
    assert "kind.toLowerCase() === String(t.name).toLowerCase() ? ''" in main               # "Square", not "Square SQUARE"
    assert js.count('<ul class="rows indexed">') >= 3                                      # places, ways out and the groups all carry the number column


def test_stations_are_services_then_jobs_with_the_anywhere_actions_after_and_unnumbered():
    main, js = _src("screen_main.js"), _src("screen_placemap.js")
    assert "e.slot === 'service' ? 0 : e.slot === 'job' ? 1 : 2" in main                    # the server's classes decide the order, not a list in JS
    assert "e.action === goal ? 0" in main and "tier(a.e) - tier(b.e)" in main             # services, then jobs; the goal first within its class
    assert "filter(e => e.slot === 'service' || e.slot === 'job').slice(0, STATIONS)" in main   # only they get a station: row n is station n
    assert "WG.mainActionList = list" in main and '<p class="lab main-anywhere">Other actions</p><ul class="rows">' in main   # the rest: listed, no number
    assert "pm-bay" not in js and "pm-bay" not in _src("player.css")                       # fewer than six stations: no empty bays drawn
    assert "e.eligible" in js and "'lock'" in js                                            # a locked service keeps its station, dashed with a lock
