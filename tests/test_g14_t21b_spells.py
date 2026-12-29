"""G14 T21b (Daryl, 2026-12-27: "Give cleric the spell casting ability and add these spells to their spell list"): the Cleric spell line (Warding Circle, Aegis of Faith), the two
Cleric Spell Books, and the faith tree's right to cast them. The Clerics' actives stay skills."""
import pytest

from worldgod import spells
from worldgod.content import validate_content
from worldgod.creation import build
from worldgod.combat import combatant_of_person
from test_g14_t21_classes import CONTENT, PATH, ally, foe, hero, make, play, said, took
from test_k1_move_names import label_collisions

FAITH = ("order_cleric", "high_priest", "saint", "chaos_cleric", "inquisitor", "grand_inquisitor")


def test_the_content_is_valid_and_the_names_are_still_unique():
    assert validate_content(CONTENT) == [] and label_collisions(CONTENT) == {}


def test_the_cleric_line_holds_the_two_spells_with_their_old_numbers():
    line = {sid: s for sid, s in CONTENT.spells.items() if s["line"] == "cleric"}
    assert sorted(line) == ["aegis_of_faith", "warding_circle"]
    circle, aegis = line["warding_circle"], line["aegis_of_faith"]
    assert (circle["kind"], circle["stat"], circle["scale"], circle["target"], circle["mp"], circle["tier"]) == ("heal", "WIS", 0.7, "all_allies", 8, "basic")
    assert (aegis["kind"], aegis["type"], aegis["stat"], aegis["scale"], aegis["target"], aegis["mp"], aegis["tier"]) == ("damage", "radiant", "WIS", 1.6, "all_enemies", 12, "basic")
    assert circle["level"] == aegis["level"] == 1
    assert circle["description"].endswith("Costs 8 mana.") and aegis["description"].endswith("Costs 12 mana.")


def test_the_spell_takes_the_name_the_warder_passive_gave_up():
    assert [sid for sid, s in CONTENT.skills.items() if s["label"] in ("Warding Circle", "Aegis of Faith")] == []   # no skill holds either name
    assert CONTENT.spells["warding_circle"]["label"] == "Warding Circle" and CONTENT.spells["aegis_of_faith"]["label"] == "Aegis of Faith"


def test_only_the_faith_tree_draws_on_the_cleric_line():
    drawing = sorted(cid for cid, spec in CONTENT.classes.items() if "cleric" in spec.get("spell_lines", []))
    assert drawing == sorted(FAITH + ("sacred_armsman",))   # and the Sacred Armsman, whose Sacred Spell Book teaches the Cleric spells (Daryl, 2026-12-29)
    for cid in FAITH:
        assert CONTENT.classes[cid]["spell_lines"] == ["cleric"]


def test_each_basic_cleric_has_a_spell_book_of_one_pick_and_nobody_else_in_the_tree_does():
    for cid, label in (("order_cleric", "Order Cleric Spell Book"), ("chaos_cleric", "Chaos Cleric Spell Book")):
        book = CONTENT.skills[f"{cid}_spell_book"]
        assert (book["class"], book["level"], book["kind"], book["role"], book["spell_picks"], book["label"]) == (cid, 1, "passive", "core", 1, label)
        assert book["description"] == "Learn one Cleric spell." and book["mp"] == 0 and book["gear"] == "any"
    holders = sorted(sid for sid, s in CONTENT.skills.items() if s.get("class") in FAITH and s.get("spell_picks"))
    assert holders == ["chaos_cleric_spell_book", "order_cleric_spell_book"]


def test_a_basic_cleric_may_learn_either_spell_and_no_other_class_may():
    for cid in FAITH:
        assert spells.usable_by(CONTENT, cid, "warding_circle") and spells.usable_by(CONTENT, cid, "aegis_of_faith")
    for cid in ("warder", "arcanist", "fighter", "runesmith"):
        assert not spells.usable_by(CONTENT, cid, "warding_circle") and not spells.usable_by(CONTENT, cid, "aegis_of_faith")


@pytest.mark.parametrize("cls", ["order_cleric", "chaos_cleric"])
def test_a_player_cleric_is_offered_one_spell_from_both(cls):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": 1})
    person.controlled_by = "p1"
    person.known_spells, person.spell_picks, person.pending_picks = [], 0, []
    from worldgod.skills import _offer_spell
    _offer_spell(person, CONTENT)
    assert sorted(o["id"] for o in person.pending_picks[0]["options"]) == ["aegis_of_faith", "warding_circle"]


@pytest.mark.parametrize("cls,want", [("order_cleric", "warding_circle"), ("chaos_cleric", "aegis_of_faith")])
def test_a_cpu_cleric_picks_the_spell_of_its_side(cls, want):
    assert CONTENT.classes[cls]["spell_prefer"] == ("heal" if cls == "order_cleric" else "damage")
    world, person = make(cls, 10)
    person.controlled_by, person.pending_picks, person.known_spells, person.spell_picks = "", [], [], 1
    spells.spend_picks(world, person, CONTENT)
    assert person.known_spells == [want] and person.spell_picks == 0


def test_a_class_with_no_preference_picks_as_before():
    assert sorted([c for c, s in CONTENT.classes.items() if "spell_prefer" in s]) == sorted(FAITH)


def test_a_cleric_with_the_book_casts_what_it_knows():
    world, person = make("order_cleric", 10)
    assert "order_cleric_spell_book" in person.skills
    person.known_spells = ["warding_circle"]
    assert spells.castable(CONTENT, person) == ["warding_circle"]
    assert "warding_circle" in combatant_of_person(world, person).abilities


def test_warding_circle_heals_every_ally_for_seven_tenths_of_wisdom_and_aegis_of_faith_burns_every_foe():
    c = hero("order_cleric", 5)   # (before Faithful Shield, Blessed Ground and Shepherd, which add to a heal)
    wis = c.stats["WIS"]
    a, b = ally("a", hp=100.0), ally("b", hp=100.0)
    res, live = play(c, [("warding_circle",)], allies=[a, b], rounds=1)
    gift = wis * 0.7 * c.might * (1 + c.ak.get("heal_power", 0.0))
    assert res.hp["a"] == pytest.approx(100.0 + gift, rel=0.02) and res.hp["b"] == pytest.approx(100.0 + gift, rel=0.02)
    c = hero("high_priest", 30)
    foes = [foe("f1"), foe("f2")]
    res, live = play(c, [("aegis_of_faith",)], foes=foes, rounds=1)
    assert took(res, "f1") > 0 and took(res, "f2") > 0 and said(live, "Aegis of Faith")
