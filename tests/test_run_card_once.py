"""A run card shows once, when its run ends, and never again when a page opens or a save loads. The old gate was a localStorage key, which belongs to
the browser and not to the game: a fresh page, or a save loaded over another game, saw the loaded world's last run as unseen and showed it over the
goal bar. The suite has no browser, so these check the wiring; the behaviour was checked on a copy of a save whose last run was cleared (no card on
load) at 1280."""
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_run_card_is_gated_by_what_this_page_has_been_told_not_by_the_browser():
    d = _src("screen_dungeons.js")
    assert "worldgod.runSeen" not in d
    assert "let runKnown;" in d and "function showRunOnce(s)" in d
    # the first run the page learns of (the world it opened on) is taken as known, not shown
    assert "if (runKnown === undefined) { runKnown = key; return; }" in d
    assert "if (key !== runKnown) WG.showRunCard(s);" in d
    # a page that started with no run still shows the first one that ends
    assert "if (!j.run && runKnown === undefined) runKnown = null;" in d


def test_loading_a_save_forgets_the_runs_so_the_loaded_game_opens_quietly():
    d, saves = _src("screen_dungeons.js"), _src("screen_saves.js")
    assert "WG.forgetRuns = function () { runKnown = undefined; };" in d
    assert "WG.forgetRuns()" in saves and saves.index("WG.closeAll();") < saves.index("WG.forgetRuns()")
