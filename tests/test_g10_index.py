"""G10, step T1: lookups by site and the per-phase candidate lists give exactly the answers the scans gave (docs/CPUS_G10.md, 6).

Nothing here changes a result: the indexes are derived, never saved, and the old scan is still the path outside a decision phase, so
the two can be compared person by person."""
import copy
from pathlib import Path

import pytest

from worldgod import agents, locations
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
KINDS = ("human_in_region", "hostile_in_region")


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture(scope="module", params=["region", "site"])
def world(content, request):
    """The same world with the CPU's human and hostile kinds at the region (as the game was) and at the site (G10)."""
    c = copy.deepcopy(content)
    c.config["location"]["rules"]["cpu"] = {} if request.param == "region" else {"human_in_region": "site", "hostile_in_region": "site"}
    w = build_world(c, "demo")
    for _ in range(30):
        run_cycle(w, c, [])
    # the demo's brood and crown are enemies already, but the brood keep to their own place: put one among the crown's people, so the
    # hostile lists are not all empty
    crown = next(n for n in sorted(w.npcs.values(), key=lambda n: n.id) if n.faction == "crown" and n.site)
    brood = next(n for n in sorted(w.npcs.values(), key=lambda n: n.id) if n.faction == "brood")
    brood.region = crown.region
    locations.put_here(w, brood, crown.site, locations.first_place(w, w.sites[crown.site], "square"))
    brood.home = crown.site
    for n in [n for n in sorted(w.npcs.values(), key=lambda n: n.id) if n.faction == "crown" and n.site == crown.site][:6]:
        locations.put_here(w, n, crown.site, locations.first_place(w, w.sites[crown.site], "square"))  # out of doors, so they can be reached
    return w


def _enter_phase(world):
    """The state cycle._decide sets up around the choosing, without choosing."""
    world.region_npcs = {r: [] for r in world.regions}
    for n in sorted(world.npcs.values(), key=lambda n: n.id):
        if not n.away:
            world.region_npcs.setdefault(n.region, []).append(n)
    world.decision_memo = {}


def _leave_phase(world):
    world.region_npcs = world.decision_memo = None


def _action_for(kind):
    return {"target": kind}


def test_candidate_lists_match_the_scan_for_everyone(world):
    old = {}
    for npc in sorted(world.npcs.values(), key=lambda n: n.id):
        for kind in KINDS:
            old[npc.id, kind] = agents._candidate_targets(_action_for(kind), npc, world)  # outside a phase: the scan
    _enter_phase(world)
    try:
        new = {}
        for npc in sorted(world.npcs.values(), key=lambda n: n.id):
            for kind in KINDS:
                new[npc.id, kind] = agents._candidate_targets(_action_for(kind), npc, world)
    finally:
        _leave_phase(world)
    assert new == old
    assert any(old[k] for k in old if k[1] == "human_in_region")
    assert any(old[k] for k in old if k[1] == "hostile_in_region"), "the test world must have someone with an enemy, or it proves nothing"


def test_asking_leaves_the_shared_lists_alone(world):
    _enter_phase(world)
    try:
        first = sorted(world.npcs.values(), key=lambda n: n.id)[0]
        got = agents._candidate_targets(_action_for("human_in_region"), first, world)
        got.append("someone-else")
        again = agents._candidate_targets(_action_for("human_in_region"), first, world)
    finally:
        _leave_phase(world)
    assert "someone-else" not in again and first.id not in again


def test_the_site_index_matches_a_scan(world):
    index = locations.site_index(world)
    scan = {}
    for pid in sorted(world.npcs):
        person = world.npcs[pid]
        if (person.site or person.home) and not person.away:
            scan.setdefault(person.site or person.home, []).append(pid)
    assert index == scan and scan
    for site_id, ids in scan.items():
        assert locations.people_on_site(world, site_id) == ids
    assert locations.people_on_site(world, "no-such-site") == []


def test_the_place_index_matches_a_scan(world):
    scan = {}
    for pid in sorted(world.npcs):
        person = world.npcs[pid]
        if person.place and not person.away:
            scan.setdefault(person.place, []).append(pid)
    assert locations.place_index(world) == scan


def test_the_site_index_follows_a_move(world, content):
    person = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.site and not n.controlled_by and n.trip is None)
    before = locations.site_index(world)
    assert person.id in before[person.site]
    other = next(s for s in sorted(world.sites) if s != person.site and world.sites[s].places)
    old_site = person.site
    locations.put(world, person, other, world.sites[other].places[0])
    after = locations.site_index(world)
    assert person.id in after[other] and person.id not in after.get(old_site, [])
    locations.put(world, person, old_site, world.sites[old_site].places[0])


def test_the_site_lists_of_the_other_kinds_match_here_ok(content):
    """G10, T13: for a CPU at the site rule the people-of-a-kind lists are worked out once per (region, site, kind) per phase, with `here_ok` written
    out. They must be what `here_ok` gives, person by person, for every kind that reads them."""
    w = build_world(content, "demo")
    for _ in range(30):
        run_cycle(w, content, [])
    kinds = ("smith_in_region", "enchanter_in_region", "healer_in_region", "trainer_in_region", "noble_in_region", "commoner_in_region", "npc_in_region")
    assert all(locations.scope_for(w, next(iter(w.npcs.values())), k) == "site" for k in kinds), "the shipped rules put these kinds at the site"
    askers = [n for n in sorted(w.npcs.values(), key=lambda n: n.id) if not n.controlled_by][::7]
    outside = {(n.id, k): agents._candidate_targets({"target": k}, n, w) for n in askers for k in kinds}
    _enter_phase(w)
    try:
        inside = {(n.id, k): agents._candidate_targets({"target": k}, n, w) for n in askers for k in kinds}
        for n in askers:
            for k in kinds:
                for other_id in inside[n.id, k]:
                    assert locations.here_ok(w, n, w.npcs[other_id], k), (n.id, k, other_id)
    finally:
        _leave_phase(w)
    assert inside == outside
    from worldgod.schedule import shielded
    for n in askers:  # and nobody is missing: the theft list, rebuilt from `here_ok` alone
        want = [o.id for o in w.people_in(n.region) if o.id != n.id and not o.protected and o.wealth > 0 and not shielded(o)
                and locations.here_ok(w, n, o, "npc_in_region")]
        assert inside[n.id, "npc_in_region"] == want
    assert any(inside[key] for key in inside), "the test world must have someone to find, or it proves nothing"
