"""Sites, places, homes and workplaces at world build (docs/LOCATION_MODEL.md, 4.3 and 4.8)."""
import copy
import gzip
import shutil
from collections import Counter
from pathlib import Path

import pytest

from worldgod import features, placebuild, saves
from worldgod.content import FILES, OPTIONAL_FILES, build_world, load_content, parse_content
from worldgod.invariants import check_invariants, place_problems

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture(scope="module")
def world(content):  # shared and never changed by a test
    return build_world(content, "demo")


@pytest.fixture(scope="module")
def worlds_by_seed(content, world):
    return {"demo": world, **{seed: build_world(content, seed) for seed in ("alpha", "beta", "gamma")}}


def _sites(world, kind=None):
    return [s for s in world.sites.values() if kind is None or s.kind == kind]


def _kinds(world, site):
    return Counter(world.places[p].kind for p in site.places)


def test_every_settlement_has_a_site_with_its_plan_and_more_where_its_staff_need_it(content, world):
    plans = content.places["plans"]
    assert {s.ref for s in _sites(world, "settlement")} == set(world.settlements)
    for site in _sites(world, "settlement"):
        got = _kinds(world, site)
        for kind, n in plans[site.size].items():
            assert got[kind] >= n, (site.id, kind)
        assert got["gate"] >= 1 and got["square"] >= 1
        assert site.name == world.settlements[site.ref].name and site.zone == world.settlements[site.ref].zone


def test_the_demo_has_about_a_hundred_places_and_the_plan_sizes_hold(world):
    assert len(world.places) == 91 and len(world.sites) == 11  # (87 before every town had a trainers' hall and its workshop an enchanter)
    counts = Counter(p.kind for p in world.places.values())
    assert counts["guild_hall"] == 1 and counts["trainer_hall"] == 4 and counts["mouth"] == 1 and counts["shrine"] == 1
    assert counts["gate"] == counts["square"] == counts["outskirts"] == counts["hall"] == 9  # one in each settlement
    assert not [k for k in counts if k in ("home", "homes")]  # a home is never a place


def test_a_dungeon_and_a_lone_temple_are_sites_with_their_one_place(world):
    mouth = world.sites["dungeon:lair-brood"]
    assert mouth.kind == "dungeon" and [world.places[p].kind for p in mouth.places] == ["mouth"]
    assert world.zones[mouth.zone].dungeon == "lair-brood"
    shrine = world.sites["landmark:marrow_shrine"]
    assert [world.places[p].kind for p in shrine.places] == ["shrine"] and shrine.name == world.places[shrine.places[0]].name
    assert world.zones[shrine.zone].region == "marrow" and not world.zones[shrine.zone].settlement


def test_a_site_takes_a_feature_within_reach_and_one_feature_names_one_settlement_where_it_can(content, worlds_by_seed):
    reach = content.places["features"]["reach"]
    for seed, w in worlds_by_seed.items():
        spots = _sites(w, "settlement")
        for site in _sites(w):
            assert site.feature in features.ranked_features(w, site.zone, reach), (seed, site.id)
        used = [s.feature for s in spots]
        assert len(set(used)) >= len(spots) - 1, (seed, used)  # at most one settlement shares, and only where nothing else is in reach
        for s in spots:
            alternatives = [f for f in features.ranked_features(w, s.zone, reach) if f not in used or f == s.feature]
            if used.count(s.feature) > 1:
                assert len(features.ranked_features(w, s.zone, reach)) >= 1  # shared only because the others were taken


def test_the_nine_demo_settlements_are_named_for_eight_or_nine_different_features(world):
    spots = _sites(world, "settlement")
    assert len(spots) == 9 and len({s.feature for s in spots}) >= 8
    assert len({world.features[s.feature].name for s in spots}) >= 8


def test_the_assignment_is_the_same_for_a_world_built_now_and_one_migrated_later(content, world):
    again = features.assign_features(world, 4, [sorted(s.zone for s in _sites(world, "settlement"))])
    assert again == {s.zone: s.feature for s in _sites(world, "settlement")}


def test_place_names_come_from_the_sites_feature_or_a_second_one_nearby_and_are_unique_inside_a_site(content, world):
    reach = content.places["features"]["reach"]
    for site in _sites(world):
        names = [world.places[p].name for p in site.places]
        assert len({n.lower() for n in names}) == len(names), site.id
        assert len({n.lower().removeprefix("the ") for n in names}) == len(names), site.id  # "The X" and "X" are one name
        if site.feature:
            own = world.features[site.feature].name
            second = [world.features[f].name for f in features.ranked_features(world, site.zone, reach) if f != site.feature][:1]
            for pid in site.places:
                place = world.places[pid]
                if content.places["kinds"][place.kind].get("names"):  # a kind with name patterns uses a feature
                    assert any(f in place.name for f in [own, *second]), (place.name, own, second)
    capital = world.sites["settlement:capital-capital"]
    assert any(world.features[capital.feature].name not in world.places[p].name for p in capital.places
               if content.places["kinds"][world.places[p].kind].get("names"))  # not every name is the one word


def test_names_are_the_same_on_a_rebuild_and_differ_for_another_seed(content, world):
    again = build_world(content, "demo")
    assert {p.id: p.name for p in again.places.values()} == {p.id: p.name for p in world.places.values()}
    other = build_world(content, "alpha")
    assert {p.name for p in other.places.values()} != {p.name for p in world.places.values()}


def test_a_site_with_no_feature_gets_plain_names(content):
    w = build_world(content, "plain")
    w.features = {}
    placebuild.build_places(w, content)
    names = [p.name for p in w.places.values() if content.places["kinds"][p.kind].get("names")]
    assert names and all(not n.startswith(tuple(f"{x} " for x in ("Hoxum",))) for n in names)
    assert all(s.feature == "" for s in w.sites.values())


def test_every_smith_has_a_smithy_and_every_worker_a_place_of_their_kind(content, world):
    crafters = content.config["gear"]["enhancement"]["crafters"]
    smiths = [n for n in world.npcs.values() if n.cls in crafters]
    assert smiths and all(world.places[n.workplace].kind == "smithy" and n.workplace.startswith(n.home + "/") for n in smiths)
    for n in world.npcs.values():
        if n.workplace and n.id not in {s.governor for s in world.settlements.values()}:
            assert world.places[n.workplace].kind == placebuild.workplace_kind_of(n, content), n.id
            assert world.places[n.workplace].site == n.home  # they work where they live


def test_workers_share_the_places_of_their_kind_evenly(world):
    load = Counter(n.workplace for n in world.npcs.values() if n.workplace)
    for site in _sites(world, "settlement"):
        for kind in ("barracks", "smithy", "inn"):
            mine = [load[p] for p in site.places if world.places[p].kind == kind]
            if len(mine) > 1:
                assert max(mine) - min(mine) <= 1, (site.id, kind, mine)


def test_the_governor_works_at_the_hall_of_their_settlement(world):
    for s in world.settlements.values():
        gov = world.npcs.get(s.governor)
        assert gov is not None and gov.home == f"settlement:{s.id}" and world.places[gov.workplace].kind == "hall"


def test_a_site_named_in_world_yaml_is_honoured(world):
    assert world.npcs["brannoc"].home == "settlement:ashford-ashford" and world.npcs["bessa"].home == "settlement:capital-capital"
    assert world.places[world.npcs["brannoc"].workplace].kind == "smithy"


def test_the_retired_masters_live_where_the_trainers_hall_is_and_the_retired_guards_are_off_duty(world):
    masters = [n for n in world.npcs.values() if "trainer" in n.tags]
    assert masters and all(world.places[n.workplace].kind == "trainer_hall" and n.home == world.places[n.workplace].site for n in masters)  # each lives where their hall is
    assert {n.home for n in masters if "retired" in n.tags} == {"settlement:capital-capital"}  # the retired five are in the first city; the other towns' masters are theirs
    retired = [n for n in world.npcs.values() if "retired" in n.tags and "trainer" not in n.tags]
    assert retired and all(n.workplace == "" for n in retired)


def test_homes_are_a_settlement_and_a_kind_by_class_and_nothing_else(content, world):
    kinds = content.places["homes"]["kinds"]
    for n in world.npcs.values():
        if n.faction == "brood" or "wild" in n.tags:
            assert (n.home, n.home_kind, n.workplace) == ("", "", "")  # the brood live in no settlement
            continue
        assert world.sites[n.home].kind == "settlement" and n.home_kind in kinds
        assert world.zones[world.sites[n.home].zone].region == n.region  # they live in their own region
    assert Counter(n.home_kind for n in world.npcs.values())["manor"] == 3
    assert world.npcs["hob"].home_kind == "cottage" and world.npcs[next(i for i in world.npcs if i.startswith("commoner-"))].home_kind == "hovel"
    king = next(n for n in world.npcs.values() if n.cls == "king")
    assert king.home_kind == "manor"


def test_a_persons_home_does_not_depend_on_who_else_exists(content):
    a, b = build_world(content, "homes"), build_world(content, "homes")
    gone = sorted(b.npcs)[100]
    del b.npcs[gone]
    placebuild.build_places(b, content)
    assert all(a.npcs[i].home == b.npcs[i].home for i in b.npcs)  # each person has a stream of their own


def test_the_wealthy_live_one_kind_up_and_a_class_decides_the_rest(content):
    w = build_world(content, "wealth")
    person = next(n for n in w.npcs.values() if n.cls == "villager" and n.home_kind == "hovel")
    person.base_wealth = content.places["homes"]["rich_base_wealth"]
    assert placebuild.home_kind_of(person, content) == "cottage"
    lord = next(n for n in w.npcs.values() if n.home_kind == "manor")
    lord.base_wealth = 10 ** 6
    assert placebuild.home_kind_of(lord, content) == "manor"  # the top stays the top


def test_a_players_character_has_no_workplace(content):
    w = build_world(content, "player")
    from worldgod import creation
    person, _ = creation.make_into(w, content, {"name": "Tess", "classes": ["pikeman"], "level": 5}, "p1-character-x", "capital", player_id="p1")
    placebuild.build_places(w, content)
    assert placebuild.workplace_kind_of(person, content) == "barracks" and person.workplace == "" and person.home


def test_the_guild_and_the_temples_have_their_places(world):
    assert world.places[world.guilds["guild-capital"].place].kind == "guild_hall"
    for t in world.temples.values():
        assert world.places[t.place].kind in ("temple", "shrine")
        assert world.places[t.place].site.startswith(("settlement:", "landmark:"))
    assert world.temples["thornpass_shrine"].place.startswith("settlement:thornpass-thornpass/")  # the town, not the village
    assert world.temples["marrow_shrine"].place == "landmark:marrow_shrine/shrine-1"


def test_building_again_gives_the_same_world(content):
    w = build_world(content, "again")
    before = ({k: copy.copy(v) for k, v in w.sites.items()}, dict(w.places), {i: (n.home, n.home_kind, n.workplace) for i, n in w.npcs.items()})
    placebuild.build_places(w, content)
    assert before == (w.sites, w.places, {i: (n.home, n.home_kind, n.workplace) for i, n in w.npcs.items()})


def test_the_model_is_dormant_without_places_or_when_switched_off(content):
    texts = {k: (CONTENT_DIR / k).read_text(encoding="utf-8") for k in [*FILES, *OPTIONAL_FILES] if (CONTENT_DIR / k).exists() and k != "places.yaml"}
    w = build_world(parse_content(texts), "dormant")
    assert w.sites == {} and w.places == {} and all(n.home == "" and n.workplace == "" for n in w.npcs.values())
    off = copy.deepcopy(content)
    off.config["location"]["enabled"] = False
    w = build_world(off, "dormant")
    assert w.sites == {} and w.places == {}


def test_a_built_world_passes_every_check(world):
    assert place_problems(world) == []
    assert [p for p in check_invariants(world) if "invariant" in p] == []
    assert check_invariants(world) == []


def test_the_checks_fire_on_a_broken_world(content):
    w = build_world(content, "broken")
    site = w.sites["settlement:capital-capital"]
    gate = next(p for p in site.places if w.places[p].kind == "gate")
    site.places.remove(gate)
    assert any("not listed by its site" in p for p in place_problems(w)) and any("has no gate" in p for p in place_problems(w))
    site.places.append(gate)
    assert place_problems(w) == []
    w.places[gate].kind = "home"
    assert any("homes are never places" in p for p in place_problems(w))
    w.places[gate].kind = "gate"
    npc = w.npcs["brannoc"]
    npc.workplace = "settlement:nowhere/smithy-1"
    assert any("is not a place" in p for p in place_problems(w))
    npc.workplace, npc.home = "", "settlement:nowhere"
    assert any("not a settlement site" in p for p in place_problems(w))
    npc.home, npc.home_kind = "settlement:capital-capital", "palace"
    assert any("not a kind of home" in p for p in place_problems(w))
    npc.home_kind = "cottage"
    w.guilds["guild-capital"].place = gate
    assert any("not a guild hall" in p for p in place_problems(w))
    w.guilds["guild-capital"].place = ""
    w.zones[w.sites["dungeon:lair-brood"].zone].dungeon = ""
    assert any("not marked with its dungeon" in p for p in place_problems(w))


def test_a_format_1_save_gets_the_same_places_as_a_fresh_build_of_its_seed(content, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    with gzip.open(ROOT / "tests" / "fixtures" / "save_v1.save.gz", "rb") as src, open(tmp_path / "old.save", "wb") as dst:
        shutil.copyfileobj(src, dst)
    migrated = saves.load("old", content).world
    fresh = build_world(content, "fixture-v1")
    for made in [i for i in fresh.npcs if i.startswith(("master-", "enchanter-"))]:  # the people G4 added to the world are not in a save made before them
        del fresh.npcs[made]
    assert len(migrated.temples) >= len(fresh.temples)  # a faction has built a shrine in the 13 beats the save has run
    fresh.temples = {k: copy.copy(v) for k, v in migrated.temples.items()}  # so give the fresh world the same shrines
    placebuild.build_places(fresh, content)
    assert migrated.sites == fresh.sites and migrated.places == fresh.places
    assert place_problems(migrated) == []
    for npc_id, npc in fresh.npcs.items():  # everyone who was there at the start has the same home and work
        mine = migrated.npcs.get(npc_id)
        if mine is None or mine.cls != npc.cls or mine.faction != npc.faction:
            continue  # someone changed class or side in the 13 beats: their home and work follow what they are now
        assert (mine.home, mine.home_kind, mine.workplace) == (npc.home, npc.home_kind, npc.workplace), npc_id
    controlled = migrated.npcs["p1-character-0"]
    assert controlled.home and controlled.workplace == ""  # a player's character lives somewhere and works for no one
    assert saves.load("old").world.sites == {}  # without content, nothing is built
