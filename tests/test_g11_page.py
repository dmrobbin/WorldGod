"""G11 T14, the page: what the screens are given (equipment kind lines, a skill's gear line and whether it is usable now, the create card's kit, the class
card's hands line, the pack's book rows, a spell in the combat view) and the wiring in the page's files (the suite has no browser)."""
import re
from pathlib import Path

from worldgod import creation, equipment, gear, pack, progression, skilltree
from worldgod.combat import Combatant, ability_views, combatant_of_person
from worldgod.content import load_content
from worldgod.creation import build

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "src" / "worldgod" / "player"
CONTENT = load_content(ROOT / "content")


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def _made(cls="swordsman", level=10):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level, "gear": creation.starting_kit(CONTENT, cls)})
    return world, person


def test_a_piece_says_its_family_weight_hands_and_trait():
    world, person = _made()
    item = gear.make_item(world, person.region, "greatsword", "iron", "C", owner=person.id)
    item.stowed = True
    row = equipment.piece(world, CONTENT, person, item)
    assert row["family_label"] == "Heavy martial weapons" and row["hands"] == 2 and row["trait"]
    armour = gear.make_item(world, person.region, "heavy_armour", "iron", "C", owner=person.id)
    row = equipment.piece(world, CONTENT, person, armour)
    assert row["weight_label"] == "Heavy" and row["family_label"] == "Heavy armour"


def test_a_learned_weapon_skill_says_when_the_hands_cannot_use_it():
    world, person = _made()
    tree = skilltree.annotate(world, CONTENT, person, skilltree.class_branch(CONTENT, person.cls))
    nodes = {n["id"]: n for c in tree["clusters"] for n in c["nodes"]}
    strike = next(n for n in nodes.values() if n["status"] == "learned" and n["needs"] and "weapon" in n["needs"])
    assert "unmet" not in strike   # the kit weapon is in hand
    for g in gear.worn_items(world, person.id):
        if g.slot == "right_hand":
            g.stowed = True
    tree = skilltree.annotate(world, CONTENT, person, skilltree.class_branch(CONTENT, person.cls))
    nodes = {n["id"]: n for c in tree["clusters"] for n in c["nodes"]}
    assert nodes[strike["id"]]["unmet"].startswith("Needs a")


def test_the_create_card_lists_each_piece_of_the_kit_with_its_kind():
    cards = creation.starting_cards(CONTENT)
    assert "percent" in cards["untrained"]
    for card in cards["classes"]:
        assert card["kit_detail"] and len(card["kit_detail"]) == len(card["kit"])
        assert all({"label", "family", "hands", "trait"} <= set(k) for k in card["kit_detail"])
        assert all("needs" in a for a in card["abilities"])


def test_the_class_card_says_what_empty_hands_mean():
    world, person = _made()
    card = progression.preview(world, CONTENT, person, "duelist")
    assert card["trained_in"] and "Your hands will be empty" in card["gear_line"]
    for g in list(gear.worn_items(world, person.id)):
        g.stowed = True
    assert progression.preview(world, CONTENT, person, "duelist")["gear_line"] == ""   # nothing worn, nothing put away


def test_a_book_row_in_the_pack_has_a_read_step_and_a_sell_step_and_a_scroll_none_to_refuse():
    world, person = _made()
    person.inventory.update({"book_spark_dart": 1, "scroll_spark_dart": 1})
    rows = {r["id"]: r for r in pack.rows(world, CONTENT, person)}
    assert rows["book_spark_dart"]["step"]["action"] == "read_lore" and rows["book_spark_dart"]["sell"] is not None
    assert rows["scroll_spark_dart"]["use"] is None and rows["scroll_spark_dart"]["step"] is not None


def test_a_spell_the_caster_cannot_cast_is_listed_greyed_and_marked_a_spell():
    world, person = _made("conjurer", 30)
    person.known_spells.append("spark_dart")
    person.skills = [s for s in person.skills if not CONTENT.skills[s].get("spell_picks")]
    me = combatant_of_person(world, person)
    foe = Combatant(key="foe", name="Foe", side="foes", hp=10, max_hp=10, attack=1, armour=0, speed=1)
    views = {v["id"]: v for v in ability_views(CONTENT.abilities, me, [me], [foe], CONTENT.config["combat"])}
    assert views["spark_dart"]["usable"] is False and views["spark_dart"]["spell"] is True and "Spell book" in views["spark_dart"]["reason"]


def test_the_fight_screen_lists_spells_and_scrolls_in_the_skills_list_and_has_two_rows():
    js = _src("screen_combat.js")
    for part in ("['spell', 'Spells']", "'Scroll of ' + a.label", "kind: 'scroll'", "(v.scrolls || [])", "row-label", "f.row === 'back'", "has-rows"):
        assert part in js, part
    css = _src("player.css")
    assert ".cmd-pop {" in css and "ul.fx-cards.has-rows" in css


def test_the_other_screens_read_the_new_fields():
    assert "kindOf" in _src("screen_equip.js") and "opt.blocked" in _src("screen_equip.js") and "also_takes_off" in _src("screen_equip.js")
    assert "n.unmet" in _src("screen_skills.js") and "n.needs" in _src("screen_skills.js")
    assert "kit_detail" in _src("screen_start.js") and "gear_line" in _src("screen_class.js") and "r.sell" in _src("screen_pack.js")
