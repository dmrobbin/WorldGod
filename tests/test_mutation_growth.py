"""Mutation growth: each evolution grows config monsters.mutations_per_evolution parts, and an upgrade is on offer as soon as
the part it improves is held, even while other slots are still open."""
from pathlib import Path

from worldgod.brood import new_hatchling
from worldgod.content import build_world, load_content
from worldgod.monsters import grow_mutation

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def marrow(seed="mutation-growth"):
    world = build_world(CONTENT, seed)
    creature = new_hatchling(world, CONTENT.config["factions"]["roles"]["monsters"], "marrow", CONTENT)
    creature.monster_line = "marrow_brood"
    return world, creature


def grown_events(world):
    return [e for e in world.events if e.kind == "monster" and " grows " in e.text]


def test_an_evolution_grows_the_configured_number_of_parts():
    count = CONTENT.config["monsters"]["mutations_per_evolution"]
    assert count == 3
    world, creature = marrow()
    grow_mutation(world, CONTENT, creature, cycle=1)
    assert len(grown_events(world)) == count


def test_a_held_part_can_be_upgraded_while_other_slots_are_open():
    world, creature = marrow()
    creature.stage = "warrior"   # a D stage is dealt tier 2 parts (config monsters.part_tiers); a larva only tier 1
    creature.mutations = {"torso": "thicker_chitin"}
    creature.mutation_order = ["thicker_chitin"]
    seen = []

    def chooser(w, p, options):
        seen.append(list(options))
        return "thicker_chitin_ii" if "thicker_chitin_ii" in options else options[0]

    world.settings["mutation_chooser"] = chooser
    grow_mutation(world, CONTENT, creature, cycle=1)
    assert any("thicker_chitin_ii" in options for options in seen)  # offered with slots still open
    assert creature.mutations["torso"] == "thicker_chitin_ii"
    assert len(creature.mutations) < 6  # other slots are still open
