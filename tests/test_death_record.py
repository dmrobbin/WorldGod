"""A death says where the person fell and what hurt them."""
from pathlib import Path

from worldgod import succession
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def test_a_death_names_the_place_and_what_killed_them():
    content = load_content(CONTENT_DIR)
    world = build_world(content, "death-record")
    npc = next(p for p in world.npcs.values() if p.region and not p.hidden)
    region_name = world.regions[npc.region].name
    npc.cause_of_harm = "starved in the famine in Ashford"
    succession._die(world, content, npc, n=3)
    death = [e for e in world.events if e.kind == "death" and e.actor == npc.id]
    assert death, "the death was not recorded"
    assert death[-1].text == f"{npc.name} has fallen in {region_name}, starved in the famine in Ashford."


def test_a_death_with_no_known_cause_still_names_the_place():
    content = load_content(CONTENT_DIR)
    world = build_world(content, "death-plain")
    npc = next(p for p in world.npcs.values() if p.region and not p.hidden)
    region_name = world.regions[npc.region].name
    succession._die(world, content, npc, n=1)
    death = [e for e in world.events if e.kind == "death" and e.actor == npc.id]
    assert death[-1].text == f"{npc.name} has fallen in {region_name}."
