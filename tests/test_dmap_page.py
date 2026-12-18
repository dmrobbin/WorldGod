"""The dungeon map on the page (P8): a "which way" question is drawn as a map in the place map's style and answered through the room answer. The suite has no
browser, so these check the wiring; the behaviour was checked in a real dungeon run (a map of eight rooms with a mix of traps, monsters and treasure, walked by
list and by clicking the map, and a walk back to the start to retreat) at 1280 and 1024."""
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_page_loads_the_map_script_before_the_fight_screen_that_uses_it():
    html = _src("index.html")
    assert html.index("screen_dmap.js") < html.index("screen_combat.js")


def test_a_which_way_question_draws_the_map_and_both_the_map_and_the_list_answer_it():
    js = _src("screen_combat.js")
    assert "p.room_kind === 'move'" in js and "drawMove(p)" in js and "WG.dmap.svg(p)" in js and "WG.dmap.exits(p)" in js
    assert "'.dm-room.go'" in js and "sendCombat({kind: 'room', choice: g.dataset.room})" in js   # a lit room on the map is a button
    assert "data-room=\"retreat\"" in js and "p.retreat" in js   # the way out is offered only where the server says so (the start room)
    assert "movedOn" in js   # the map stays up while the party walks on, and the page goes idle when the run is over


def test_the_map_draws_what_is_known_and_marks_the_end_zone_and_the_party():
    js = _src("screen_dmap.js")
    assert "END" in js and "ZONE" in js and "pm-you" in js and "role=\"button\"" in js and "tabindex=\"0\"" in js
    for word in ("NOISE", "GLINT", "WARM"):
        assert word in js   # what can be told of a room from next door
    assert "They only suggest: you decide" in js   # the computer members' leanings are suggestions


def test_the_map_is_scaled_to_the_room_there_is_and_the_header_counts_rooms_explored():
    js, shell = _src("screen_dmap.js"), _src("shell.js")
    assert "function fit(root)" in js and "window.innerHeight" in js and "menubar" in js   # what is left of the window's height is the map's
    assert "WG.dmap.fit($('combatCommands'))" in _src("screen_combat.js")
    assert "s.instance.map ?" in shell and "' explored'" in shell


def test_coin_is_shown_in_whole_numbers_on_the_page():
    core = _src("core.js")
    assert "WG.coin = v =>" in core and "WG.purse = v =>" in core and "Math.floor" in core
    assert "WG.purse(n.coin)" in _src("shell.js") and "WG.purse(n.coin)" in _src("screen_main.js") and "WG.purse(n.coin)" in _src("screen_sheet.js")
    assert "WG.coin(s.coin || 0)" in _src("screen_dungeons.js")
