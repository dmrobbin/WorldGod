"""While a fight plays back, the Status card and the character panel show HP and MP as of the event on screen (the server writes them to the person only
when the fight ends), and the fighter's own card says its MP in numbers. The suite has no browser, so these check the wiring in the page's files; the
behaviour was checked in a real fight (an arcanist casting each turn) at 1280 and 375."""
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_hp_and_mp_follow_the_played_event_in_both_places_they_are_drawn():
    combat, core, main, shell = _src("screen_combat.js"), _src("core.js"), _src("screen_main.js"), _src("shell.js")
    assert "WG.liveNumbers" in core and "WG.combatVitals" in core
    assert "WG.liveNumbers(s.numbers)" in main and "WG.drawStatus = " in main           # the Status card
    assert "WG.liveNumbers(n)" in shell and "live.mp.now" in shell                      # the character panel
    assert "mp: me.mp_max ? me.mp : null" in combat and "WG.drawStatus()" in combat     # set from the event being shown, and the card redrawn
    assert "syncVitals();" in combat and "syncVitals(e.fighters.find" in combat         # every played event, and the line-up before the first one
    assert "WG.combatVitals = null" in combat                                           # the fight over: back to the server's numbers


def test_a_fighters_card_says_its_mp_in_numbers_with_a_readable_bar():
    combat, css = _src("screen_combat.js"), _src("player.css")
    assert 'class="pstate num"' in combat and "' / ' + Math.round(f.mp_max) + ' MP'" in combat   # U4: "31 / 37 HP · 8 / 10 MP" on the card of your side
    assert "' of ' + Math.round(f.mp_max) + ' mana'" in combat                                   # and said in full to a screen reader
    assert "#view-combat .fx-cards .unit .pstate" in css
