"""Armour and accessory types (docs/EQUIPMENT_FULL_LIST.md, E1a): 32 named armour types and 15 accessories, each with a trait that does something;
the ring slots take rings and bracelets; a type's status resistance works; a world saved before the names takes them."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat, enchant_keys, gear, saves
from worldgod.character import initialise
from worldgod.combat import Combatant, STATUSES, fight
from worldgod.content import build_world, load_content
from worldgod.model import NPC

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
WEIGHTS = ("clothing", "light", "medium", "heavy")
ARMOUR_SLOTS = ("head", "torso", "arms", "waist", "legs", "boots", "cape")
ACCESSORY_SLOTS = ("amulet", "earring", "neck")


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _armour(content):
    cats = content.config["gear"]["categories"]
    return {cid: i for cid, i in cats.items() if i["kind"] == "armor" and i["slot"] in ARMOUR_SLOTS}


def _accessories(content):
    return {cid: i for cid, i in content.config["gear"]["categories"].items() if i["family"] == "accessory"}


def test_every_armour_slot_has_all_four_weights_and_the_torso_has_two_of_each(content):
    cells = {}
    for cid in _armour(content):
        cells.setdefault((content.config["gear"]["categories"][cid]["slot"], gear.weight_of(content, cid)), []).append(cid)
    for slot in ARMOUR_SLOTS:
        for weight in WEIGHTS:
            want = 2 if slot == "torso" else 1
            assert len(cells.get((slot, weight), [])) == want, (slot, weight, cells.get((slot, weight)))
    assert len(_armour(content)) == 32


def test_there_are_fifteen_accessories_three_to_a_slot_and_a_ring_slot_takes_rings_and_bracelets(content):
    accessories = _accessories(content)
    assert len(accessories) == 15
    for slot in ACCESSORY_SLOTS:
        assert len([c for c, i in accessories.items() if i["slot"] == slot]) == 3, slot
    rings = [c for c, i in accessories.items() if i["slot"] in ("accessory_1", "accessory_2")]
    assert len(rings) == 6
    assert all(accessories[c]["slots"] == ["accessory_1", "accessory_2"] for c in rings)


def test_every_armour_and_accessory_type_has_a_name_a_trait_and_effect_keys_the_game_reads(content):
    for cid, info in {**_armour(content), **_accessories(content)}.items():
        assert info.get("label"), cid
        assert info.get("trait"), cid
        assert info.get("effect"), cid
        for key in info["effect"]:
            assert key in gear.TRAIT_KEYS or key in ("block", "counter_hit", "counter_dodge") or enchant_keys.known_key(key), (cid, key)
    labels = [i["label"] for i in {**_armour(content), **_accessories(content)}.values()]
    assert len(labels) == len(set(labels)), "every piece has its own name"


def test_a_recipe_for_a_type_may_make_its_variants(content):
    variants = content.gear["variants"]
    cats = content.config["gear"]["categories"]
    for base, options in variants.items():
        assert base in options and all(o in cats for o in options)
    world = build_world(content, "variants")
    smith = NPC(id="s", name="s", faction=None, region="capital", archetype="villager", protected=False, cls="fighter", order_affinity=50.0)
    initialise(smith, content.classes["fighter"], world, content, start_level=5)
    made = [gear.forge(world, smith, "ring", "gems", random.Random(1)) for _ in range(40)]
    assert {g.category for g in made} == {"ring", "signet_ring", "band_of_iron"}
    assert {gear.label(g) for g in made} == {"Sapphire ring", "Signet ring", "Band of iron"}


def _wearer(content):
    world = build_world(content, "rings")
    person = NPC(id="t", name="t", faction=None, region="capital", archetype="villager", protected=False, cls="fighter", order_affinity=50.0)
    initialise(person, content.classes["fighter"], world, content, start_level=5)
    world.npcs["t"] = person
    return world, person


def test_two_rings_and_a_bracelet_fill_the_ring_slots_the_lesser_ring_is_replaced(content):
    world, person = _wearer(content)
    ring = gear.make_item(world, "capital", "ring", "gems", "E", owner="t")
    ring.stowed = True
    assert gear.fit_slot(world, person, ring) == "accessory_1"
    ring.stowed = False
    bangle = gear.make_item(world, "capital", "jade_bracelet", "gems", "E", owner="t")
    bangle.stowed = True
    assert gear.fit_slot(world, person, bangle) == "accessory_2"
    bangle.stowed = False
    second = gear.make_item(world, "capital", "signet_ring", "gems", "E", owner="t")
    second.stowed = True
    assert gear.worn(world, "t", "accessory_1") is ring and gear.worn(world, "t", "accessory_2") is bangle
    lesser = ring if gear.value(world, ring) <= gear.value(world, bangle) else bangle
    assert gear.fit_slot(world, person, second) == lesser.slot
    bangle.stowed = True   # accessory_2 is free: a ring goes there
    assert gear.fit_slot(world, person, second) == "accessory_2"


def test_the_equipment_window_offers_a_ring_under_each_slot_it_fits(content):   # (R1: the player picks the slot; it was the one slot the engine would choose)
    from worldgod import equipment
    world, person = _wearer(content)
    ring = gear.make_item(world, "capital", "ring", "gems", "E", owner="t")
    ring.stowed = True
    view = equipment.view(world, content, person)
    offered = {s["slot"]: [o["id"] for o in s["options"]] for s in view["slots"]}
    assert offered["accessory_1"] == [ring.id] and offered["accessory_2"] == [ring.id]
    ring2 = gear.make_item(world, "capital", "bone_bangle", "gems", "E", owner="t")
    ring.stowed = False
    ring2.stowed = True
    offered = {s["slot"]: [o["id"] for o in s["options"]] for s in equipment.view(world, content, person)["slots"]}
    assert offered["accessory_2"] == [ring2.id] and offered["accessory_1"] == [ring2.id]   # in the free slot, or in place of the ring: the page defaults to the free one


def test_worn_traits_reach_the_fighter(content):
    world, person = _wearer(content)
    bare = combat.combatant_of_person(world, person)
    for cid in ("heavy_armour", "helmet", "waist_medium", "greaves", "cape_medium", "torc", "choker_of_thorns", "feather_drop"):
        gear.make_item(world, "capital", cid, "iron", "E", owner="t")
    c = combat.combatant_of_person(world, person)
    assert c.block == pytest.approx(bare.block + 0.04)
    assert c.status_resist["stagger"] == pytest.approx(0.22) and c.status_resist["bleed"] == pytest.approx(0.05) and c.status_resist["slow"] == pytest.approx(0.08)
    assert c.resist["ice"] == pytest.approx(0.06)
    assert c.on_struck["bleed"] == pytest.approx(0.10)
    assert c.hit_bonus == pytest.approx(bare.hit_bonus - 0.01)


def test_fire_and_poison_resistance_from_gear_are_taken_once(content):
    world, person = _wearer(content)
    for cid in ("tunic", "brigandine"):
        gear.make_item(world, "capital", cid, "iron", "E", owner="t")
    c = combat.combatant_of_person(world, person)
    assert c.fire_resist == pytest.approx(0.05) and c.poison_resist == pytest.approx(0.05)
    assert not c.resist.get("fire") and not c.resist.get("poison")
    c.ward = 0.0
    plain = combat._after_defence(Combatant(key="a", name="a", side="foes", hp=9, max_hp=9, attack=1, armour=0, speed=1), 100.0, "fire")
    assert combat._after_defence(c, 100.0, "fire") == pytest.approx(plain * 0.95)


def test_fire_resistance_from_a_skill_and_from_gear_each_count_once(content):
    # the pyromancer's Fireproof (25% fire) comes from a passive; a tunic's 5% from the gear: both are taken, neither twice
    from worldgod.creation import build
    world, person, _ = build(content, {"name": "T", "classes": ["pyromancer"], "level": 10})
    for g in [g for g in world.gear.values() if g.owner == person.id]:
        del world.gear[g.id]
    skill_only = combat.combatant_of_person(world, person)
    assert skill_only.resist.get("fire") == pytest.approx(0.25) and skill_only.fire_resist == 0.0
    gear.make_item(world, person.region, "tunic", "iron", "E", owner=person.id).stowed = False
    both = combat.combatant_of_person(world, person)
    assert both.fire_resist == pytest.approx(0.05) and both.resist.get("fire") == pytest.approx(0.25)
    foe = Combatant(key="a", name="a", side="foes", hp=9, max_hp=9, attack=1, armour=0, speed=1)
    both.ward = 0.0
    assert combat._after_defence(both, 100.0, "fire") == pytest.approx(combat._after_defence(foe, 100.0, "fire") * 0.75 * 0.95)


def _plain(key, side, **extra):
    return Combatant(key=key, name=key, side=side, hp=500.0, max_hp=500.0, attack=1.0, armour=0.0, speed=5.0, **extra)


def test_a_status_resist_shrugs_off_a_share_of_the_statuses_that_land():
    sure = _plain("a", "party", status_resist={"stagger": 1.0})
    for _ in range(20):
        combat._apply_status(sure, "stagger", 1, 1.0)
    assert "stagger" not in sure.status
    none = _plain("b", "party", status_resist={"stagger": 0.0})
    combat._apply_status(none, "stagger", 1, 1.0)
    assert "stagger" in none.status
    half = _plain("c", "party", status_resist={"slow": 0.5})
    landed = 0
    for _ in range(400):
        half.status.clear()
        half.hp -= 0.01
        combat._apply_status(half, "slow", 1, 1.0)
        landed += "slow" in half.status
    assert 140 < landed < 260
    other = _plain("d", "party", status_resist={"stagger": 1.0})
    combat._apply_status(other, "bleed", 2, 1.0)
    assert "bleed" in other.status                       # only the status it resists


def test_every_status_resist_key_is_known():
    for s in STATUSES:
        assert enchant_keys.known_key(f"{s}_resist")


def test_a_world_saved_before_the_names_takes_them_and_keeps_its_pieces(content):
    content = copy.deepcopy(content)
    world = build_world(content, "old-world")
    cats = world.content.config["gear"]["categories"]
    old = load_content(CONTENT_DIR)
    for cid in ("robe", "ring", "heavy_armour", "head_clothing"):
        for key in ("label", "trait", "effect", "names", "slots"):
            cats[cid].pop(key, None)
    for cid in ("tunic", "signet_ring"):
        cats.pop(cid, None)
    world.content.gear["variants"] = {}
    robe = gear.make_item(world, "capital", "robe", "wool", "E", owner=None, name="mage's vestment")
    plain = gear.make_item(world, "capital", "ring", "gems", "E")
    assert gear.label(robe) == "Mage's vestment" and gear.label(plain).startswith("Gems ring")
    gear.adopt_names(world, old)
    assert cats["robe"]["label"] == "Robe" and cats["robe"]["effect"] == {"ward": 0.04} and "tunic" in cats and "signet_ring" in cats
    assert gear.label(robe) == "Robe" and gear.label(plain) == "Sapphire ring"
    assert robe.category == "robe" and plain.category == "ring"        # the same pieces, under their new names
    assert world.content.gear["variants"]["ring"] == ["ring", "signet_ring", "band_of_iron"]
    again = copy.deepcopy(cats)
    gear.adopt_names(world, old)
    assert cats == again                                               # adopting twice changes nothing


def test_a_saved_world_loads_with_the_names(content, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    content = copy.deepcopy(content)
    world = build_world(content, "old-save")
    current = load_content(CONTENT_DIR)
    for cid in ("robe", "ring"):
        for key in ("label", "trait", "effect", "names", "slots"):
            world.content.config["gear"]["categories"][cid].pop(key, None)
    saves.save(world, "old-save")
    loaded = saves.load("old-save", current).world
    cats = loaded.content.config["gear"]["categories"]
    assert cats["robe"]["label"] == "Robe" and cats["ring"]["slots"] == ["accessory_1", "accessory_2"]
