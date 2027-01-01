"""N1: every stage of the four brood lines is labelled "Brood ...", so a bare "Larva" is not left to stand alone (ids are unchanged)."""
from pathlib import Path

from worldgod import wild
from worldgod.content import load_content
from worldgod.names import title_case

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")
BROOD_LINES = ("marrow_brood", "spinner_brood", "stalker_brood", "burrower_brood")


def test_every_brood_stage_label_starts_with_brood():
    for line_id in BROOD_LINES:
        for stage in CONTENT.monsters[line_id]["stages"]:
            assert stage["label"].lower().startswith("brood "), (line_id, stage["id"], stage["label"])
    assert [s["label"] for s in CONTENT.monsters["marrow_brood"]["stages"]][:2] == ["Brood Larva", "Brood Drone"]
    assert CONTENT.monsters["marrow_brood"]["stages"][-1]["label"] == "Brood sovereign"   # already said it once: not "Brood Brood"
    assert not any("brood brood" in s["label"].lower() for line_id in BROOD_LINES for s in CONTENT.monsters[line_id]["stages"])


def test_the_ids_did_not_change():
    assert [s["id"] for s in CONTENT.monsters["marrow_brood"]["stages"]][:3] == ["larva", "drone", "warrior"]


def test_the_wild_entry_for_a_brood_stage_carries_its_stage_label():
    assert CONTENT.wild["lurker"]["label"] == "Brood Lurker"   # (content validation holds an entry to its stage's label)


def test_a_name_with_part_adjectives_still_reads_and_the_line_is_still_shown():
    assert title_case("Brood Larva") == "Brood Larva"
    assert " ".join(("twin-headed", title_case("Brood Larva"))) == "twin-headed Brood Larva"
    assert wild.line_tag("Marrow brood", "Brood Larva") == "Marrow brood"       # "Brood Larva  ·  Marrow brood": the name does not hold the line's label
    assert wild.line_tag("Marrow brood", "Brood sovereign") == "Marrow brood"
    assert wild.line_tag("Blue slime", "Blue slime") == ""                 # the rule that skips a redundant line is unchanged


def test_every_lines_first_stage_in_a_fight_says_what_line_it_is():
    """A creature whose own name is its line's label ("Ant larva", "Mean chick", "Spirit") is shown by its family ("Bug"), so no first stage stands alone
    in a fight: the fighter sent to the page carries a `line`."""
    from worldgod.combat import _line_field
    for line_id, line in CONTENT.monsters.items():
        first = line["stages"][0]
        c = wild.combatant_of_stage(CONTENT, line_id, first["id"], "k", first["label"])
        shown = _line_field(c).get("line")   # the line is shown unless the creature's own name already holds it ("Armed ape" in the Ape line)
        assert shown or wild.line_label(CONTENT, line_id).lower() in first["label"].lower(), (line_id, first["label"], c.line)
    assert wild.line_label(CONTENT, "ant_larva") == "Bug" and wild.line_label(CONTENT, "marrow_brood") == "Marrow brood" and wild.line_label(CONTENT, "serpent_line") == "Serpent"
