"""G10, step T13: what the far tier (tier 2) does and does not do (docs/CPUS_G10.md, 4.3 and 4.4): it is scored at most once in far_every
beats, it is not placed, an interrupt still ends a commitment, a person who comes near stops what they were doing and is placed by the clock,
and a tier never changes what an action does."""
import copy
from pathlib import Path

import pytest

from worldgod import commitments, creation, lod, locations
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, _apply_action, run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _focused(content, region="lowmere", seed="far", near_steps=0):
    c = copy.deepcopy(content)
    c.config["lod"] = {**c.config["lod"], "focus": "regions", "focus_regions": [region], "near_steps": near_steps}
    return build_world(c, seed), c


def _cpus(world):
    return [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by]


def _far(world):
    return [n for n in _cpus(world) if lod.tier_of(world, n) == 2]


def _run(world, c, beats):
    for _ in range(beats):
        run_cycle(world, c, [])


def test_a_far_person_is_scored_less_often_than_a_near_one(content):
    """A far choice holds a person for a day, so they are scored about once in it, plus when something interrupts them (a purse run dry at
    the daily check is the common one) and the first, shorter stretch after they went far."""
    world, c = _focused(content)
    _run(world, c, 252)  # the first stretch of every far person's commitment (between one window and a day) is over
    far_ids = {n.id for n in _far(world)}
    near_ids = {n.id for n in _cpus(world)} - far_ids
    assert far_ids and near_ids
    first = len(world.decisions)
    _run(world, c, 240)
    per_person: dict = {}
    for d in world.decisions[first:]:
        per_person[d.npc_id] = per_person.get(d.npc_id, 0) + 1
    far_mean = sum(per_person.get(i, 0) for i in far_ids) / len(far_ids)
    near_mean = sum(per_person.get(i, 0) for i in near_ids if i in world.npcs) / len(near_ids)
    assert 0.5 < far_mean < 0.9 * near_mean, (far_mean, near_mean)


def test_far_decisions_are_spread_over_the_day_not_piled_on_one_window(content):
    world, c = _focused(content)
    _run(world, c, 252)
    far_ids = {n.id for n in _far(world)}
    first = len(world.decisions)
    _run(world, c, 240)
    windows = {(d.cycle // 12) % 20 for d in world.decisions[first:] if d.npc_id in far_ids}
    assert len(windows) >= 10


def test_a_far_person_is_not_walked_to_a_place_for_what_they_do(content):
    world, c = _focused(content)
    _run(world, c, 12)
    far = _far(world)
    assert far
    _run(world, c, 120)
    for person in far:
        if person.id in world.npcs and person.zone:
            assert locations.HOME_MARK not in person.place, "nobody far is left behind their own door"


def test_far_people_are_still_found_by_the_site_they_live_in(content):
    world, c = _focused(content)
    _run(world, c, 24)
    far = [n for n in _far(world) if n.home]
    assert far
    for person in far:
        assert locations.site_of(person)


def test_a_far_commitment_still_runs_and_an_interrupt_still_ends_it(content):
    world, c = _focused(content)
    _run(world, c, 250)
    committed = [n for n in _far(world) if commitments.active(n, world.cycle) and n.commit["action"]]
    assert committed, "far people hold commitments of a day or more"
    person = committed[0]
    commitments.interrupt(person, "hungry")
    assert person.commit is None


def test_a_far_choice_that_commits_commits_for_at_least_far_every(content):
    world, c = _focused(content)
    person = _cpus(world)[0]
    commitments.commit(world, c, person, "crown_tithe", None, 1000, far=480)
    assert person.commit["action"] == "crown_tithe" and person.commit["until"] - 1000 >= 480
    commitments.commit(world, c, person, "crown_tithe", None, 1000)
    assert person.commit["until"] - 1000 < 480
    commitments.commit(world, c, person, "buy_potion", None, 1000, far=480)
    assert person.commit is None, "a counter does not commit, far or near: they are scored on their next beat"
    commitments.commit(world, c, person, None, None, 1000, far=480)
    assert person.commit["until"] - 1000 == 24, "a choice of nothing waits the usual short while"
    commitments.commit(world, c, person, "buy_potion", None, 1000)
    assert person.commit is None, "near, a counter commits to nothing"


def test_a_person_who_comes_near_drops_their_commitment_keeps_their_beat_and_is_placed_by_the_clock(content):
    world, c = _focused(content, near_steps=0)
    _run(world, c, 250)
    far = [n for n in _far(world) if commitments.active(n, world.cycle) and n.commit["action"]]
    assert far
    person = far[0]
    region, offset = person.region, person.decide_offset
    c.config["lod"]["focus_regions"] = [region]  # the centre moves to their region
    world.settings["lod"]["focus_regions"] = [region]
    # the next window's first beat is where the tiers are worked out
    while world.cycle % 12:
        run_cycle(world, c, [])
    lod.update(world, c, world.cycle)
    assert lod.tier_of(world, person) < 2
    assert person.commit is None and person.decide_offset == offset
    locations.settle(world, c)
    assert person.place and person.site, "placed by the clock in their own site"


def test_a_player_walking_in_does_not_make_a_burst_of_events(content):
    world, c = _focused(content, region="lowmere", near_steps=0)
    _run(world, c, 250)
    quiet = len(world.events)
    _run(world, c, 12)
    base = len(world.events) - quiet
    other = next(r for r in world.regions if r != "lowmere" and any(n.region == r for n in _cpus(world)) and lod.tier_of(world, next(n for n in _cpus(world) if n.region == r)) == 2)
    c.config["lod"]["focus_regions"] = ["lowmere", other]
    world.settings["lod"]["focus_regions"] = ["lowmere", other]
    before = len(world.events)
    _run(world, c, 12)
    assert len(world.events) - before < max(3 * base, 20)


def _state(world, person):
    from worldgod.agents import coin_of
    return (round(coin_of(world, person), 4), {f.id: round(f.treasury, 4) for f in world.factions.values()},
            {r.id: r.owner for r in world.regions.values()}, len(world.events), world.coin_minted)


def test_a_tier_does_not_change_what_an_action_does(content):
    """The same action from the same state, applied to a far person and (with the tiers off) to a near one, leaves the same state behind."""
    import random
    world, c = _focused(content)
    _run(world, c, 250)
    committed = [n for n in _far(world) if commitments.active(n, world.cycle) and n.commit["action"]]
    assert committed
    seen = set()
    for person in committed:
        action = person.commit["action"]
        if action in seen:
            continue
        seen.add(action)
        results = []
        for far in (True, False):
            w = copy.deepcopy(world)
            if not far:
                w.settings["lod"] = {**w.settings["lod"], "enabled": False}
            p = w.npcs[person.id]
            assert lod.is_far(w, p) is far
            intent = Intent(actor_id=p.id, kind="action", action_id=action, target_id=person.commit["target"], timestamp=0.5, source="npc")
            done = _apply_action(intent, w, c, random.Random(5), w.cycle)
            results.append((done, _state(w, p)))
        assert results[0] == results[1], action
        if len(seen) >= 6:
            break
    assert seen


def test_a_far_person_whose_action_moved_their_region_is_placed_in_the_new_one(content):
    """A brood spreading into another region (or a caravan) is far like everyone there, but it is not left standing in the region it left: the
    same-site rule would never find it, and the Crown's hunters would never meet it. (Found by the 100-day parity run: far regions lost no brood.)"""
    world, c = _focused(content)
    _run(world, c, 24)
    person = next(n for n in _far(world) if n.zone)
    other = next(r for r in sorted(world.regions) if r != person.region and any(n.region == r for n in _cpus(world)))
    person.region = other
    locations.settle(world, c, {person.id: ("crown_tithe", None)})
    assert world.zones[person.zone].region == other
    assert locations.site_of(person) == "" or world.zones[world.sites[locations.site_of(person)].zone].region == other
    person.region = world.zones[person.zone].region  # (leave the world as it was)
    locations.settle(world, c)
    assert world.zones[person.zone].region == person.region
