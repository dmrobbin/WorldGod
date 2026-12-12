"""A created character starts in the basic kit of their class, as a new adventurer does."""
from pathlib import Path

import pytest

from worldgod import creation, gear, session
from worldgod.content import load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CONTENT = load_content(CONTENT_DIR)


@pytest.fixture
def started():
    session.start(CONTENT_DIR, "starting-kit", "none")
    session._state["characters"].clear()
    yield
    session._state["characters"].clear()


@pytest.mark.parametrize("cls", sorted(CONTENT.classes))
def test_every_class_gets_a_kit_it_may_wear(cls):
    kit = creation.starting_kit(CONTENT, cls)
    info = CONTENT.classes[cls]
    assert kit, "every class starts with something"
    for entry in kit:
        assert entry["category"] not in info.get("forbidden", [])
        assert entry["grade"] == "E"
    weapon = [e for e in kit if CONTENT.config["gear"]["categories"][e["category"]]["kind"] in ("weapon", "focus")]
    skilled = [c for c in creation.WEAPON_ORDER if c in info.get("proficient", []) and c not in info.get("forbidden", [])]
    assert len(weapon) == 1 and (weapon[0]["category"] in skilled or not skilled)
    assert any(e["material"] == "wool" for e in kit)


def test_a_swordsman_starts_with_an_iron_weapon_and_wool_light_armour_worn(started):
    made = session.create_character("p1", {"name": "Tess", "classes": ["swordsman"]})
    world, _ = session.current()
    held = [g for g in world.gear.values() if g.owner == made["id"]]
    by_category = {g.category: g for g in held}
    assert set(by_category) == {"martial_weapon", "light_armour"}
    assert (by_category["martial_weapon"].material, by_category["martial_weapon"].quality) == ("iron", "E")
    assert (by_category["light_armour"].material, by_category["light_armour"].quality) == ("wool", "E")
    assert not any(g.stowed for g in held)
    assert gear.worn(world, made["id"], "torso") is by_category["light_armour"]


def test_a_conjurer_gets_a_focus_and_a_robe_because_light_armour_is_forbidden(started):
    made = session.create_character("p1", {"name": "Mira", "classes": ["conjurer"]})
    world, _ = session.current()
    categories = sorted(g.category for g in world.gear.values() if g.owner == made["id"])
    assert categories == ["robe", "staff"]


def test_gear_named_in_the_spec_is_not_added_to(started):
    made = session.create_character("p1", {"name": "Tess", "classes": ["swordsman"],
                                           "gear": [{"category": "martial_weapon", "material": "iron", "grade": "C"}]})
    world, _ = session.current()
    held = [g for g in world.gear.values() if g.owner == made["id"]]
    assert [(g.category, g.quality) for g in held] == [("martial_weapon", "C")]


def test_the_player_view_lists_the_worn_kit_with_what_each_piece_adds(started):
    made = session.create_character("p1", {"name": "Tess", "classes": ["swordsman"]})
    view = session.player_view("p1")
    pieces = {p["slot"]: p for p in view["equipment"]}
    assert set(pieces) == {"right_hand", "torso"}
    weapon, armour = pieces["right_hand"], pieces["torso"]
    assert (weapon["kind"], weapon["material"], weapon["grade"], weapon["enhancement"]) == ("weapon", "iron", "E", 0)
    assert (armour["kind"], armour["material"], armour["grade"]) == ("armor", "wool", "E")
    assert weapon["name"] == "Iron martial weapon" and weapon["condition"] == "sound" and weapon["proficiency"] == 1.0
    assert weapon["bonus"]["type"] == "attack" and weapon["bonus"]["amount"] > 0
    assert armour["bonus"]["type"] == "armour" and armour["bonus"]["amount"] > 0
    # the armour listed is the armour the fight counts: nothing else is worn, plus what Fortitude (a martial skill every swordsman has from the start,
    # as no stat gates a skill) adds: its share of the piece and its flat points
    world, _ = session.current()
    from worldgod.combat import _cfg
    from worldgod.skills import passive_total
    person = world.npcs[session._state["characters"]["p1"]]
    defence = passive_total(world, person, "defence")
    assert defence > 0 and "fortitude" in person.skills
    counted = armour["bonus"]["amount"] * (1 + defence) + defence * _cfg(world.content)["defence_base"]
    assert abs(view["numbers"]["combat"]["armour"] - counted) < 0.2
    gear_item = world.gear[weapon["id"]]
    gear_item.custody = "someone"
    assert [p for p in session.player_view("p1")["equipment"] if p["slot"] == "right_hand"][0]["condition"] == "with the smith"


def test_a_character_with_nothing_worn_has_an_empty_list(started):
    session.create_character("p1", {"name": "Bare", "classes": ["swordsman"], "gear": [{"category": "none"}]})
    assert session.player_view("p1")["equipment"] == []
