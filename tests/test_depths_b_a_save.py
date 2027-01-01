"""A world saved when the Depths had four floors (F to C) takes the B and A floors on load (saves.py format 26): the floors and the B and A rows of every table under
config `depths`, from the current content. What the world had is not touched; a monster past the C warden goes on to B, and one that has emerged stays out."""
import copy
from pathlib import Path

from worldgod import depths, saves
from worldgod.content import build_world, load_content

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def _strip_b_a(table):
    """What a four-floor world carries: every table keyed by the floors' ranks without its B and A rows (a table of the ranks above the floors, `biomass_above`, had them)."""
    if isinstance(table, dict):
        if table and all(k in saves.RANKS for k in table) and any(k in ("F", "E", "D", "C") for k in table):
            for rank in ("B", "A"):
                table.pop(rank, None)
        for value in table.values():
            _strip_b_a(value)


def _old_world():
    content = load_content(CONTENT_DIR)
    world = build_world(content, "depths-b-a")
    world.content = copy.deepcopy(world.content)
    _strip_b_a(world.content.config["depths"])
    return world, content


def test_a_four_floor_world_takes_the_b_and_a_floors_and_every_table_row_of_the_current_content():
    world, content = _old_world()
    assert depths.ranks(world.content) == ["F", "E", "D", "C"]
    saves.migrate(world, 25, content)
    assert depths.ranks(world.content) == ["F", "E", "D", "C", "B", "A"]   # in order: B and A come after C
    assert world.content.config["depths"] == content.config["depths"]


def test_what_the_world_already_had_is_not_touched_and_the_step_can_run_twice():
    world, content = _old_world()
    world.content.config["depths"]["floors"]["C"]["warden_level"] = 33   # a world's own number for a floor it had
    world.content.config["depths"]["biomass_per_kill"]["C"] = 2.5
    saves.migrate(world, 25, content)
    saves.migrate(world, 25, content)
    assert world.content.config["depths"]["floors"]["C"]["warden_level"] == 33
    assert world.content.config["depths"]["biomass_per_kill"]["C"] == 2.5
    assert world.content.config["depths"]["biomass_per_kill"]["B"] == content.config["depths"]["biomass_per_kill"]["B"]


def test_past_the_c_warden_the_b_floor_opens_instead_of_the_way_out():
    world, content = _old_world()
    c_index = depths.ranks(world.content).index("C")
    assert c_index + 1 == len(depths.ranks(world.content))   # before: C is the last floor, its warden the way out
    saves.migrate(world, 25, content)
    assert depths.ranks(world.content)[c_index + 1] == "B"
    assert depths.warden_of(world.content, "B")["level"] == content.config["depths"]["floors"]["B"]["warden_level"]
    assert depths.warden_of(world.content, "A")["rank"] == "A"


def test_a_world_with_no_current_content_keeps_its_four_floors():
    world, _ = _old_world()
    saves.migrate(world, 25, None)
    assert depths.ranks(world.content) == ["F", "E", "D", "C"]
