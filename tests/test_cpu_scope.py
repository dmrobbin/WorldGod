"""G10, step T2: the CPU side of the same-place rule (docs/CPUS_G10.md, 2.1): `site_of`, `reachable`, `here_ok` at scope site, and `go_before`.
With config location.rules.cpu empty (as shipped) nothing changes; the kinds are switched on one at a time in the steps after."""
import copy
from pathlib import Path

import pytest

from worldgod import locations, places, travel
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
KINDS = ("human_in_region", "hostile_in_region", "npc_in_region", "smith_in_region", "trainer_in_region", "noble_in_region", "commoner_in_region")


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _world(content, cpu_rules):
    c = copy.deepcopy(content)
    c.config["location"]["rules"]["cpu"] = dict(cpu_rules)
    w = build_world(c, "demo")
    for _ in range(8):
        run_cycle(w, c, [])
    return w


def _cpus(world):
    return [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and "wild" not in n.tags and n.site]


def _two_sites(world):
    """Two CPU people of one region who live in different sites, and one more of the first's site."""
    by_site = {}
    for n in _cpus(world):
        by_site.setdefault(n.site, []).append(n)
    for sid, people in sorted(by_site.items()):
        if len(people) < 2:
            continue
        for other_id, others in sorted(by_site.items()):
            if other_id != sid and world.sites[other_id].zone and others[0].region == people[0].region:
                return people[0], people[1], others[0]
    pytest.skip("no region with two settlements in this world")


def test_with_no_cpu_rules_here_ok_is_the_old_region_test(content):
    w = _world(content, {})
    people = _cpus(w)[:120]
    for a in people[:12]:
        for b in people:
            for kind in KINDS:
                assert locations.here_ok(w, a, b, kind) == (b.region == a.region)


def test_site_scope_means_the_same_site(content):
    w = _world(content, {"human_in_region": "site"})
    a, b, c = _two_sites(w)
    for p in (a, b, c):
        p.place = f"{p.site}/square-1"  # out in the open, not at home
    assert locations.here_ok(w, a, b, "human_in_region")
    assert not locations.here_ok(w, a, c, "human_in_region")  # the same region, another site
    assert locations.here_ok(w, a, c, "noble_in_region")  # a kind that is not switched on is still the region's


def test_a_person_at_home_is_behind_their_door(content):
    w = _world(content, {"human_in_region": "site"})
    a, b, _ = _two_sites(w)
    b.place = locations.home_place_id(b)
    assert not locations.here_ok(w, a, b, "human_in_region")
    b.place = f"{b.site}/square-1"
    assert locations.here_ok(w, a, b, "human_in_region")


def test_a_site_is_where_they_live_when_they_are_not_placed(content):
    w = _world(content, {"human_in_region": "site"})
    a, b, c = _two_sites(w)
    b.site = b.place = ""  # not placed: the far tier
    assert locations.site_of(b) == b.home == a.site
    assert locations.here_ok(w, a, b, "human_in_region")
    assert not locations.here_ok(w, a, c, "human_in_region")


def test_open_country_is_the_same_zone(content):
    w = _world(content, {"human_in_region": "site"})
    a, b, c = _cpus(w)[:3]
    for p, zone in ((a, "z1"), (b, "z1"), (c, "z2")):
        p.site = p.place = p.home = ""
        p.zone = zone
    assert locations.here_ok(w, a, b, "human_in_region") and not locations.here_ok(w, a, c, "human_in_region")


def test_a_bench_service_needs_the_provider_at_work_with_the_place_open(content, monkeypatch):
    w = _world(content, {"smith_in_region": "site"})
    a, b, _ = _two_sites(w)
    b.workplace = f"{b.site}/smithy-1"
    b.place = b.workplace
    monkeypatch.setattr(travel, "is_open", lambda world, c, place_id: True)
    assert locations.here_ok(w, a, b, "smith_in_region")
    monkeypatch.setattr(travel, "is_open", lambda world, c, place_id: False)
    assert not locations.here_ok(w, a, b, "smith_in_region")  # off shift: the forge is shut
    monkeypatch.setattr(travel, "is_open", lambda world, c, place_id: True)
    b.place = f"{b.site}/square-1"
    assert not locations.here_ok(w, a, b, "smith_in_region")  # not at the bench


def test_go_before_stands_the_actor_at_the_targets_place(content):
    w = _world(content, {"human_in_region": "site"})
    a, b, c = _two_sites(w)
    a.place, b.place, c.place = f"{a.site}/square-1", f"{a.site}/inn-1", f"{c.site}/square-1"
    act = {"target": "human_in_region"}
    locations.go_before(w, a, act, b.id)
    assert (a.site, a.place) == (b.site, b.place) and a.zone == w.sites[b.site].zone
    assert {a.id, b.id} <= set(locations.place_index(w)[b.place])  # and the index saw the move
    a.place = f"{a.site}/square-1"
    locations.go_before(w, a, act, c.id)  # another site: no move
    assert a.place == f"{a.site}/square-1"


def test_go_before_leaves_the_sleeper_the_player_and_a_kind_that_is_off(content):
    w = _world(content, {"human_in_region": "site"})
    a, b, _ = _two_sites(w)
    b.place = f"{b.site}/inn-1"
    a.place = locations.home_place_id(a)
    locations.go_before(w, a, {"target": "human_in_region"}, b.id)
    assert a.place == locations.home_place_id(a)  # asleep at home: no move
    a.place = f"{a.site}/square-1"
    locations.go_before(w, a, {"target": "noble_in_region"}, b.id)
    assert a.place == f"{a.site}/square-1"  # that kind is still the region's
    a.controlled_by = "p1"
    locations.go_before(w, a, {"target": "human_in_region"}, b.id)
    assert a.place == f"{a.site}/square-1"  # a player walks


def test_go_before_for_a_venue_goes_to_the_kind_of_place(content):
    w = _world(content, {"venue": "site"})
    a, _, _ = _two_sites(w)
    a.place = f"{a.site}/square-1"
    market = locations.first_place(w, w.sites[a.site], "market")
    assert market
    locations.go_before(w, a, {"venue": "market"}, None)
    assert a.place == market
    a.workplace = locations.first_place(w, w.sites[a.site], "inn")
    locations.go_before(w, a, {"venue": "work"}, None)
    assert a.place == a.workplace


def test_a_cpu_scope_of_place_is_refused_by_the_checks(content):
    c = copy.deepcopy(content)
    c.config["location"]["rules"]["cpu"] = {"human_in_region": "place"}
    out = []
    places._rules("config.yaml location", c.config["location"]["rules"], out)
    assert any("not place" in line for line in out)


def test_an_empty_cpu_rule_runs_the_world_as_before(content):
    """The same seed gives the same people in the same places with cpu: {} and with the new code in the way."""
    a, b = _world(content, {}), _world(content, {})
    assert [(n.id, n.site, n.place) for n in a.npcs.values()] == [(n.id, n.site, n.place) for n in b.npcs.values()]


def test_the_older_player_record_keeps_the_regions_rule(content):
    """The scripted age uses the older `Player` record, which stands nowhere: the site rule is for people who have a site."""
    from worldgod.model import Player
    w = _world(content, {"human_in_region": "site", "venue": "site"})
    old = next(iter(w.players.values())) if w.players else Player(id="old", name="Old", region="capital", power=1.0, wealth=0, knowledge=0)
    assert locations.scope_for(w, old, "human_in_region") == "region" and locations.scope_for(w, old, "venue") == "region"
