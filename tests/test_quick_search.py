"""Navigation 3: quick search ("/" or Ctrl+K). The palette is built in the page from the player's own state, so what it can list is what the engine
already tells that character: exits.sites only holds sites they know of (fog), the menu is theirs. These pin that, and read the page script for
how it opens, what it reads, and that Esc and Enter go through the same paths as everything else."""
from pathlib import Path

import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import locations, session

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"
SEARCH = (PAGE / "screen_search.js").read_text(encoding="utf-8")
INDEX = (PAGE / "index.html").read_text(encoding="utf-8")


@pytest.fixture
def newcomer():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def test_the_exits_the_palette_lists_never_include_a_site_the_character_does_not_know(newcomer):
    world, content, hero = newcomer
    view = session.player_view(PLAYER)["location"]
    known = locations.known_sites(world, hero)
    assert {s["id"] for s in view["exits"]["sites"]} <= set(known)
    fogged = [s for s in world.sites.values() if s.id != hero.site and s.id not in known]
    assert fogged, "the starter world should have sites the newcomer has not heard of"
    listed = {s["id"] for s in view["exits"]["sites"]}
    assert not any(s.id in listed for s in fogged)
    assert all(p["id"] in world.sites[hero.site].places for p in view["exits"]["places"])   # places: only this settlement's own


def test_every_place_the_palette_can_walk_to_has_a_time_and_an_open_flag(newcomer):
    world, content, hero = newcomer
    view = session.player_view(PLAYER)["location"]
    assert view["exits"]["places"] and all(p["beats"] > 0 and "open" in p for p in view["exits"]["places"])
    assert all(z["beats"] > 0 for z in view["exits"]["zones"])


def test_the_palette_reads_only_the_state_and_runs_the_pages_own_walks_and_actions():
    assert "WG.get(" not in SEARCH and "WG.post(" not in SEARCH and "fetch(" not in SEARCH          # nothing it lists comes from anywhere else
    assert "loc.exits" in SEARCH and "WG.town.verbList('')" in SEARCH
    assert SEARCH.count("WG.moveTo(") >= 3 and "WG.doStep(n)" in SEARCH and "WG.townClick({target: b})" in SEARCH
    assert "off: why" in SEARCH and "WG.toast('Not now', x.off)" in SEARCH                           # a refused row says why and stays open


def test_it_opens_on_slash_outside_fields_and_ctrl_k_everywhere_and_never_in_a_fight_or_over_a_dialog():
    assert "e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !typing" in SEARCH
    assert "e.key.toLowerCase() === 'k'" in SEARCH
    assert "!WG.combatActive && !WG.pendingRunCard && !document.querySelector('dialog[open]')" in SEARCH


def test_the_dialog_is_labelled_keyboard_driven_and_has_a_button_for_phones_and_desktops():
    assert '<dialog id="searchDialog"' in INDEX and 'role="combobox"' in INDEX and 'aria-controls="searchList"' in INDEX and 'role="listbox"' in INDEX
    assert INDEX.count("data-open-search") == 2 and 'aria-keyshortcuts="/ Control+K"' in INDEX      # the header button, desktop and phone
    assert "ArrowDown" in SEARCH and "ArrowUp" in SEARCH and "aria-activedescendant" in SEARCH and "aria-selected" in SEARCH
    assert "Escape" not in SEARCH                                                                     # Esc is the dialog's own close (core.js leaves open dialogs alone)
    assert "/play/screen_search.js" in INDEX
