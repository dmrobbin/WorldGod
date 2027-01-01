"""Monster art: a stage's 64 x 64 picture at art/monsters/<line id>/<stage id>.png, sent to the page as an address only where the file is there (art.py)."""
import random
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import art, knowledge, monster_player as mp, wild
from worldgod.combat import combatant_of_monster, combatant_of_person, fight
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def test_every_picture_is_named_for_a_stage_of_its_line_and_is_64_pixels_square(content):
    """A picture named for a stage that does not exist (a typo, a renamed id) would never be shown: it fails here instead."""
    pictures = sorted((art.ART_DIR / "monsters").glob("*/*"))
    assert pictures, "no monster art found"
    for path in pictures:
        line_id, stage_id = path.parent.name, path.stem
        assert path.suffix == ".png", path
        assert line_id in content.monsters, f"{path}: no line {line_id!r}"
        assert stage_id in {s["id"] for s in content.monsters[line_id]["stages"]}, f"{path}: the {line_id} line has no stage {stage_id!r}"
        head = path.read_bytes()[:24]
        assert head[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", head[16:24]) == (64, 64), path


def test_the_bird_line_has_a_picture_for_every_stage(content):
    birds = [l for l, line in content.monsters.items() if line.get("family") == "bird"]
    assert birds
    for line_id in birds:
        for stage in content.monsters[line_id]["stages"]:
            assert art.monster_art(line_id, stage["id"]) == f"/art/monsters/{line_id}/{stage['id']}.png"


def test_an_address_is_given_only_for_a_picture_that_is_there():
    assert art.monster_art("chick", "chick") == "/art/monsters/chick/chick.png"
    assert art.monster_art("chick", "no_such_stage") == ""
    assert art.monster_art("", "") == "" and art.monster_art("../x", "chick") == ""
    assert art.art_of(SimpleNamespace(monster_line="", stage="")) == ""   # a person has no picture yet


def test_the_server_serves_only_pngs_under_art_monsters():
    assert art.art_file("monsters/chick/chick.png") == art.ART_DIR / "monsters" / "chick" / "chick.png"
    for bad in ("monsters/../../src/worldgod/art.py", "monsters/chick/../chick/chick.png", "monsters/chick/chick.txt",
                "portrait/templates/base_guide.png", "monsters/chick/missing.png", "monsters/chick", ""):
        assert art.art_file(bad) is None, bad


def test_a_monster_fighter_carries_its_picture_to_the_page_on_both_sides(content):
    """The player's own monster, a wild creature and a summoned one carry `art` in the line-up; a person and a plain room monster do not. The foe's survives
    what the player is told (knowledge: a foe is a bar and a word, but its picture is what anyone would see)."""
    world = build_world(content, "art-fight")
    chick, _ = mp.make_monster(world, content, {"line": "chick", "name": "Pip"}, "p1-character-1", "capital", "p1")
    human = next(p for p in world.npcs.values() if getattr(p, "cls", "") == "pikeman" and not getattr(p, "monster_line", ""))
    mine, theirs = combatant_of_person(world, chick, "party"), combatant_of_person(world, human, "party")
    hen = wild.combatant_of_stage(content, "evil_chicken", "evil_chicken", "w0", "Evil chicken")
    plain = combatant_of_monster(SimpleNamespace(hp=8.0, attack=1.0, armour=0.0, speed=1.0, loot={}), "m0", "Spider")
    assert mine.art == "/art/monsters/chick/chick.png" and hen.art == "/art/monsters/evil_chicken/evil_chicken.png"
    assert theirs.art == "" and plain.art == ""
    live = {"log": [], "round": 0}
    fight(content, random.Random(1), [mine, theirs], [hen, plain], live=live)
    row = {f["key"]: f for f in live["events"][0]["fighters"]}
    assert row[mine.key]["art"] == mine.art and row["w0"]["art"] == hen.art
    assert "art" not in row[theirs.key] and "art" not in row["m0"]
    told = {f["key"]: f for f in knowledge.combat_events_for_player(content, live["events"], mine.key)[0]["fighters"]}
    assert told["w0"]["art"] == hen.art and "hp" not in told["w0"]


def test_the_species_cards_and_views_carry_the_picture(content):
    cards = {c["id"]: c for c in mp.cards(content)["monsters"]}
    assert cards["chick"]["art"] == "/art/monsters/chick/chick.png" and cards["grub"]["art"] == ""
    world = build_world(content, "art-species")
    chick, _ = mp.make_monster(world, content, {"line": "chick", "name": "Pip"}, "p1-character-1", "capital", "p1")
    view = mp.species_view(world, content, chick)
    assert view["art"] == "/art/monsters/chick/chick.png"
    assert [c["art"] for c in view["choices"] if c["stage"] == "evil_chicken"] == ["/art/monsters/evil_chicken/evil_chicken.png"]
    assert mp.summary(content, chick)["art"] == view["art"]


def test_a_pack_member_carries_its_picture(content):
    from worldgod import monster_pack
    world = build_world(content, "art-pack")
    chick, _ = mp.make_monster(world, content, {"line": "chick", "name": "Pip"}, "p1-character-1", "capital", "p1")
    assert monster_pack.recruit(world, content, chick, "evil_chicken", "evil_chicken", 3)["outcome"] == "joined"
    rows = monster_pack.view(world, content, chick)["members"]
    assert [m["art"] for m in rows] == ["/art/monsters/evil_chicken/evil_chicken.png"]
