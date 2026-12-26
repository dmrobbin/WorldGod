"""C1, the creation screen: the picker is a tree (caste > family > class for a character, family > line > species for a monster) beside the detail of the pick, with the name,
a summary of the pick and Create in a bar that never scrolls away. The suite has no browser, so this pins what the cards give the tree (each offered option once, with the branch
it sits under) and the wiring in the page files; the layout itself is checked with real shots."""
import re
from pathlib import Path

from worldgod import creation, monster_player
from worldgod.content import load_content

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "src" / "worldgod" / "player"
CONTENT = load_content(ROOT / "content")


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_every_offered_class_is_one_card_under_its_caste_and_family():
    cards = creation.starting_cards(CONTENT)["classes"]
    ids = [c["id"] for c in cards]
    assert sorted(ids) == creation.starting_classes(CONTENT) and len(set(ids)) == len(ids)   # the same set the creation endpoint offers, each once
    for c in cards:
        spec = CONTENT.classes[c["id"]]
        assert c["caste"] == spec["caste"] and c["family"] == spec["family"] and c["caste"] and c["family"], c["id"]
    tree: dict = {}
    for c in cards:
        tree.setdefault(c["caste"], {}).setdefault(c["family"], []).append(c["id"])
    assert sum(len(v) for fam in tree.values() for v in fam.values()) == len(cards)
    assert set(tree["combat"]) == {"martial", "arcane"} and "swordsman" in tree["combat"]["martial"] and "warder" in tree["combat"]["arcane"]


def test_every_offered_species_is_one_card_under_its_family_and_line():
    cards = monster_player.cards(CONTENT)["monsters"]
    ids = [m["id"] for m in cards]
    assert ids == monster_player.starting_lines(CONTENT) or sorted(ids) == sorted(monster_player.starting_lines(CONTENT))
    assert len(set(ids)) == len(ids)
    for m in cards:
        line = CONTENT.monsters[m["id"]]
        assert m["family"] == line["family"] and m["family"], m["id"]
        assert m["line_label"] and m["label"] and m["rating"] == "F"
    fams = {}
    for m in cards:
        fams.setdefault(m["family"], []).append(m["id"])
    assert set(fams["bug"]) == {"ant_larva", "grub"} and fams["brood"] == ["marrow_brood"]   # a family with one line still has its own branch


def test_the_page_groups_the_cards_by_those_fields_in_an_aria_tree():
    js = _src("screen_start.js")
    assert "x.caste" in js and "x.family" in js and "x.line_label" in js and "countOf" in js   # the branches: caste > family > class, family > line > species, each with its count
    assert "role=\"tree\"" in _src("index.html") and "role=\"treeitem\"" in js and "aria-expanded" in js and "aria-selected" in js
    for key in ("ArrowDown", "ArrowUp", "ArrowRight", "ArrowLeft", "Home", "End", "'Enter'", "' '"):
        assert key in js, key
    assert "tabIndex = li === want ? 0 : -1" in js   # the roving tabindex: one item holds the tab stop
    assert "trail(k, picked[k])" in js   # the branch with the pick is the one open
    assert "input[name=\"cClass\"]" not in js and "input[name=\"cMonster\"]" not in js


def test_the_name_summary_and_create_button_sit_in_one_bar_after_both_panes():
    html = _src("index.html")
    create = html[html.index('id="view-create"'):]
    create = create[:create.index("</section>")]
    order = [create.index(s) for s in ('id="cPick"', 'id="cDetail"', 'class="cc-bar"', 'id="cName"', 'id="cSummary"', 'id="cMake"', 'id="createMsg"')]
    assert order == sorted(order)   # the tab order: the tree, the detail, then the name and Create
    bar = create[create.index('class="cc-bar"'):]
    assert all(s in bar for s in ('id="cName"', 'id="cSummary"', 'id="cMake"', 'id="createMsg"'))   # all four live in the bar, so an error shows there
    assert 'id="cDetail" tabindex="0"' in create   # the detail scrolls, so the keyboard can reach it
    js = _src("screen_start.js")
    assert "e.key === 'Enter'" in js and "$('cName').addEventListener('keydown'" in js   # Enter in the name creates


def test_the_panes_scroll_inside_a_window_that_fits_the_page_and_the_bar_is_not_a_scroller():
    css = _src("player.css")
    block = css[css.index("/* C1 begin"):css.index("/* C1 end */")]
    assert re.search(r"\.cc-window \{[^}]*height: calc\(100vh - var\(--bar-h", block)
    assert re.search(r"\.cc-in \{[^}]*flex-direction: column", block)
    assert re.search(r"\.cc-panes \{[^}]*flex: 1 1 auto; min-height: 0", block)
    assert re.search(r"\.cc-pick, \.cc-detail \{[^}]*overflow-y: auto", block)
    assert re.search(r"\.cc-bar \{[^}]*flex: none", block) and "overflow" not in block[block.index(".cc-bar {"):block.index(".cc-name")]
    assert ".class-row" not in css and ".class-picker" not in css and ".class-list" not in css   # the old stacked cards are gone


def test_a_species_card_names_its_line_as_a_foe_card_does_and_the_page_uses_it():
    from worldgod import wild
    by = {m["id"]: m for m in monster_player.cards(CONTENT)["monsters"]}
    assert by["ant_larva"]["line_kind"] == "Bug line" and by["chick"]["line_kind"] == "Bird line" and by["blue_slime"]["line_kind"] == "Slime line"   # a line named for its species says what kind it is
    assert by["marrow_brood"]["line_kind"] == "Marrow brood" and by["cat_line"]["line_kind"] == wild.line_label(CONTENT, "cat_line")
    assert all(m["line_kind"] == wild.line_label(CONTENT, m["id"]) for m in by.values())
    js = _src("screen_start.js")
    assert js.count("x.line_kind || x.line_label") == 1 and "m.line_kind || m.line_label" in js   # the summary and the detail's subtitle
    assert "function lineBranch" in js and "l + ' line'" in js   # the line's branch says "Ant Larva line" when its label is only its species' name


def test_the_class_tree_wraps_its_show_button_under_the_text_in_a_narrow_pane():
    css = _src("player.css")
    assert re.search(r"\.ct-sub \{[^}]*flex-wrap: wrap", css) and re.search(r"\.ct-need \{[^}]*flex: 0 1 auto", css)
    assert ".ctree { container-type: inline-size; container-name: ct; }" in css and "@container ct (max-width: 520px)" in css
