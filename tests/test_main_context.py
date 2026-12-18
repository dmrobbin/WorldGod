"""P5: the Main screen ranks its existing cards for where the player stands. At the mouth of a dungeon the dungeon leads, with Enter, Party and
Leave on its card; in a room the actions lead; at the square and in the open the places lead. Taking off gear and parting ways sink below what
the place is for. The suite has no browser, so these check the wiring; the layout was checked on a dungeon mouth at 1280 and 1024."""
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_context_is_named_on_the_main_screen_and_drives_the_order():
    main, css = _src("screen_main.js"), _src("player.css")
    assert "root.dataset.ctx = " in main and "'dungeon'" in main and "'room'" in main and "'town'" in main and "'wild'" in main
    assert main.count("setContext();") >= 2                                    # with the Main screen, and again when the dungeons arrive
    assert '#view-home[data-ctx="dungeon"] .main-side .main-dungeons { order: -2; }' in css
    assert '#view-home[data-ctx="dungeon"] .main-side .main-actions { order: -1; }' in css


def test_the_dungeon_you_stand_at_has_enter_party_and_leave_on_its_card():
    main = _src("screen_main.js")
    assert "function hereCard(x, loc)" in main and 'data-open-party="1"' in main and 'data-dungeon="' in main
    assert "function leaveStep(loc)" in main and "data-trail-go=" in main
    assert "WG.open('win-party', pt)" in main and "WG.moveTo(JSON.parse(lv.dataset.trailGo)" in main
    assert "d.dungeons.find(x => x.here)" in main


def test_parting_ways_and_taking_off_gear_do_not_lead_the_actions():
    main = _src("screen_main.js")
    assert "e.action === 'stow_piece' || e.action === 'part_ways' ? 2" in main
