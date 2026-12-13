"""The Equipment window (with its figure) and the Main card (no figure: a named chip for each of the 14 slots) name every gear slot.
Daryl found the Main card showed four slots by name and the other ten as unlabelled dots, so the dots went. These read the page script, because
the page has no browser test of its own: the slot list in it must be the content's list, and the Main card must make a named chip for each."""
import re
from pathlib import Path

import pytest

from worldgod.content import load_content

PAGE = Path(__file__).resolve().parent.parent / "src" / "worldgod" / "player"


def _script() -> str:
    return (PAGE / "screen_equip.js").read_text(encoding="utf-8")


def _order() -> list[str]:
    m = re.search(r"const ORDER = \[([^\]]*)\]", _script())
    assert m, "screen_equip.js has no ORDER list"
    return re.findall(r"'([a-z_0-9]+)'", m.group(1))


@pytest.fixture(scope="module")
def slots():
    return list(load_content(PAGE.parents[2] / "content").config["gear"]["slots"])


def test_the_page_lists_exactly_the_contents_gear_slots(slots):
    order = _order()
    assert sorted(order) == sorted(slots), (sorted(set(slots) - set(order)), sorted(set(order) - set(slots)))
    assert len(order) == len(set(order))


def test_every_slot_has_a_position_on_the_figure_and_a_label(slots):
    js = _script()
    box = js[js.index("const BOX = {"):js.index("};", js.index("const BOX = {"))]
    label = js[js.index("const LABEL = {"):js.index("};", js.index("const LABEL = {"))]
    for slot in slots:
        assert re.search(rf"\b{slot}:\s*\{{", box), f"{slot} has no place on the doll"
        assert re.search(rf"\b{slot}:\s*'", label), f"{slot} has no label"


def test_the_main_card_names_every_slot_not_only_the_accessories():
    js = _script()
    assert "chips: ORDER.map(k => chipButton(by[k]))" in js
    assert "ACCESSORY.map(k => chipButton" not in js
    assert "markerButton" not in js and "pd-mark" not in js          # no figure and no dots on the Main card
    main = (PAGE / "screen_main.js").read_text(encoding="utf-8")
    assert "pd-mini-stage" not in main and "c.stage" not in main and "c.chips" in main
    assert "stageArt()" in js                                         # the Equipment window keeps its figure
