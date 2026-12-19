"""The gear index (docs/EQUIPMENT_G11.md, T1): gear by owner gives exactly what a scan of every piece gives, in the same order, however the gear changes."""
import dataclasses
import pickle
from pathlib import Path

import pytest

from worldgod import gear, saves
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _scan_worn(world, pid):
    return [g for g in world.gear.values() if g.owner == pid and not g.stowed]


def _scan_stash(world, pid):
    return [g for g in world.gear.values() if g.owner == pid and g.stowed]


def _scan_worn_slot(world, pid, slot):
    for item in world.gear.values():
        if item.owner == pid and item.slot == slot and not item.stowed:
            return item
    return None


def _agree(world):
    owners = {g.owner for g in world.gear.values() if g.owner is not None}
    for pid in sorted(owners | set(list(world.npcs)[:50])):
        assert gear.worn_items(world, pid) == _scan_worn(world, pid), pid
        assert gear.stash_items(world, pid) == _scan_stash(world, pid), pid
        for slot in world.content.config["gear"]["slots"]:
            assert gear.worn(world, pid, slot) is _scan_worn_slot(world, pid, slot), (pid, slot)
        assert gear.by_owner(world).get(pid, []) == [g for g in world.gear.values() if g.owner == pid]


def test_the_index_agrees_with_a_scan_through_two_days(content):
    world = build_world(content, "gear-index")
    assert sum(1 for g in world.gear.values() if g.owner) > 20
    for beat in range(480):
        run_cycle(world, content, [])
        if beat % 80 == 79:
            _agree(world)


def test_every_way_gear_changes_is_seen(content):
    world = build_world(content, "gear-index-2")
    holder = next(pid for pid in sorted(world.npcs) if gear.worn_items(world, pid))
    other = next(pid for pid in sorted(world.npcs) if pid != holder)
    item = gear.worn_items(world, holder)[0]
    _agree(world)
    item.owner = other                                   # given away by a plain assignment (a test, a script)
    assert item in gear.worn_items(world, other) and item not in gear.worn_items(world, holder)
    item.stowed = True                                   # stowed: no owner changes, the filter sees it
    assert item in gear.stash_items(world, other) and item not in gear.worn_items(world, other)
    made = gear.make_item(world, "capital", "martial_weapon", "iron", "E", owner=other)   # a new piece
    assert made in by_owner_of(world, other)
    del world.gear[made.id]                              # a piece deleted
    assert made not in by_owner_of(world, other)
    dropped = gear.drop_all(world, world.npcs[other])    # a fall
    assert dropped and gear.worn_items(world, other) == [] and gear.stash_items(world, other) == []
    _agree(world)


def by_owner_of(world, pid):
    return gear.by_owner(world).get(pid, [])


def test_a_shallow_copy_with_its_own_gear_table_does_not_disturb_the_world(content):
    """equipment._fighter_if copies the world and changes the copy's gear: the world's own lists stay what they were."""
    world = build_world(content, "gear-index-3")
    holder = next(pid for pid in sorted(world.npcs) if gear.worn_items(world, pid))
    before = list(gear.worn_items(world, holder))
    import copy
    clone = copy.copy(world)
    clone.gear = dict(world.gear)
    gid = before[0].id
    clone.gear[gid] = dataclasses.replace(world.gear[gid], stowed=True)
    assert [g.id for g in gear.worn_items(clone, holder)] == [g.id for g in before[1:]]
    assert gear.worn_items(world, holder) == before


def test_the_index_is_never_saved(content, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world = build_world(content, "gear-index-4")
    gear.by_owner(world)
    assert world.gear_index is not None
    saves.save(world, "idx")
    assert world.gear_index is not None                   # put back after the write
    loaded = saves.load("idx").world
    assert loaded.gear_index is None
    _agree(loaded)


def test_reading_the_index_changes_nothing_that_shows_in_the_worlds_state():
    """The index is a cache. Building or rebuilding it on a read must not show in repr(world) or in == (test_placemap compares repr before and after a read)."""
    content = load_content(CONTENT_DIR)
    world = build_world(content, "gear-index-repr")
    before = repr(world)
    gear.by_owner(world)                       # built by a read
    from worldgod import locations
    locations.site_index(world)                # the place and site indexes are caches too
    assert repr(world) == before and world.gear_index is not None and world.place_index is not None and world.site_index is not None
    from worldgod.model import GEAR_EPOCH
    GEAR_EPOCH[0] += 7                         # anything bumping the epoch (any world's gear) makes the next read rebuild it
    gear.by_owner(world)
    assert repr(world) == before
