"""Land features and names (docs/LOCATION_MODEL.md, 4.7): derived from terrain at world build, named from original syllable
lists, and used to name settlements set to `name: auto`. Terrain is never touched."""
import copy
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import pytest

from worldgod import features, names, saves
from worldgod.content import FILES, OPTIONAL_FILES, build_world, load_content, parse_content
from worldgod.invariants import feature_problems

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
SEEDS = ("demo", "alpha", "beta", "gamma")
# What the rules of 4.7 give on the shipped content: kind -> how many features, per seed.
EXPECTED_COUNTS = {
    "demo": {"river": 5, "hills": 4, "mountains": 5, "wood": 6, "marsh": 3},
    "alpha": {"river": 3, "hills": 8, "mountains": 2, "wood": 7, "marsh": 5},
    "beta": {"river": 4, "hills": 3, "mountains": 4, "wood": 7, "marsh": 9},
    "gamma": {"river": 6, "hills": 4, "mountains": 7, "wood": 4, "marsh": 7},
}
# A hash of every feature on the four seeds. A change to a syllable list or a naming rule moves it, on purpose: look at the
# names, and then record the new value here.
FEATURES_DIGEST = "9ddea07e9c65701d"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture(scope="module")
def worlds(content):
    return {seed: build_world(content, seed) for seed in SEEDS}


def _texts():
    names_ = [*FILES, *OPTIONAL_FILES]
    return {name: (CONTENT_DIR / name).read_text(encoding="utf-8") for name in names_ if (CONTENT_DIR / name).exists()}


# --- names -----------------------------------------------------------------------------------------------------------

SYLLABLES = {"onset": ["b", "d", "k", "th"], "nucleus": ["a", "e", "ou"], "coda": ["l", "r", "nd"], "ending": ["an", "is", "or"]}


def test_a_name_is_four_to_nine_letters_and_never_three_of_a_kind():
    assert names.is_usable("Dravis") and names.is_usable("thorndan".replace("d", "k"))
    assert not names.is_usable("Oba") and not names.is_usable("Thornwallxy")  # too short, too long
    assert not names.is_usable("Baaal") and not names.is_usable("Dravis", avoid=["dravis"])


def test_a_name_is_made_the_same_way_every_time_and_is_never_one_already_used():
    first = [names.make_name(random.Random(f"x:{i}"), SYLLABLES) for i in range(30)]
    assert first == [names.make_name(random.Random(f"x:{i}"), SYLLABLES) for i in range(30)]
    assert all(n[0].isupper() and names.is_usable(n.lower()) for n in first)
    rng = random.Random("taken")
    taken = {names.make_name(random.Random("taken"), SYLLABLES)}
    again = names.make_name(rng, SYLLABLES, taken=taken)
    assert again.lower() not in {t.lower() for t in taken}


def test_two_vowels_are_never_run_together_where_the_syllables_meet():
    syllables = {"onset": ["b"], "nucleus": ["ea"], "coda": ["n"], "ending": ["an"]}
    assert all(names.make_name(random.Random(i), syllables) == "Beanan" for i in range(20))  # the coda is forced in


def test_a_list_too_small_for_the_names_already_used_says_so():
    tiny = {"onset": ["b"], "nucleus": ["a"], "coda": ["n"], "ending": ["ar"]}
    with pytest.raises(ValueError, match="no free name"):
        names.make_name(random.Random(1), tiny, taken={"Banar", "Bar", "Bandar"})


def test_a_suffix_is_joined_without_doubling_a_letter():
    assert names.join("Axis", "ford") == "Axisford"
    assert names.join("Axis", "stead") == "Axistead"
    assert names.apply_pattern("{name}ford", "Axis") == "Axisford"
    assert names.apply_pattern("{name} Town", "Axis") == "Axis Town"
    assert names.apply_pattern("Lake {name}", "Axis") == "Lake Axis"
    assert names.apply_pattern("{name}", "Axis") == "Axis"


# --- the features ----------------------------------------------------------------------------------------------------

def test_the_rules_give_the_features_measured_in_the_design(worlds):
    for seed in SEEDS:
        assert dict(Counter(f.kind for f in worlds[seed].features.values())) == EXPECTED_COUNTS[seed], seed
    assert sum(len(w.features) for w in worlds.values()) == 23 + 25 + 27 + 28


def test_features_are_the_same_on_a_rebuild_and_different_for_another_seed(content, worlds):
    again = build_world(content, "demo")
    assert again.features == worlds["demo"].features
    assert [f.name for f in worlds["alpha"].features.values()] != [f.name for f in worlds["demo"].features.values()]


def test_a_feature_covers_the_terrain_it_was_made_from_and_is_numbered_in_order(worlds):
    for w in worlds.values():
        assert feature_problems(w) == []
        by_kind = {}
        for fid, f in w.features.items():
            by_kind.setdefault(f.kind, []).append(f)
            assert fid == f"{f.kind}:{len(by_kind[f.kind])}"
            assert f.zones == sorted(f.zones) and all(w.zones[z].terrain == f.terrain for z in f.zones)
        for kind, items in by_kind.items():  # numbered by the first zone's id
            assert [f.zones[0] for f in items] == sorted(f.zones[0] for f in items)


def test_a_river_has_a_course_that_is_a_chain_of_neighbouring_zones(worlds):
    rivers = [f for w in worlds.values() for f in w.features.values() if f.kind == "river"]
    assert rivers and all(len(f.course) >= 2 for f in rivers)
    for w in worlds.values():
        for f in w.features.values():
            if f.kind != "river":
                assert f.course == []
                continue
            zones = [w.zones[z] for z in f.course]
            assert all(abs(a.x - b.x) + abs(a.y - b.y) == 1 for a, b in zip(zones, zones[1:]))
            assert (zones[0].y, zones[0].x) <= (zones[-1].y, zones[-1].x)  # listed from the smaller (y, x) end
            assert f.anchor == f.course[len(f.course) // 2]
            assert set(f.zones) <= set(f.course) | set(f.zones)


def test_a_title_is_the_name_in_one_of_its_patterns_and_names_are_unique(content, worlds):
    patterns = content.places["features"]["kinds"]
    for w in worlds.values():
        assert len({f.name.lower() for f in w.features.values()}) == len(w.features)
        for f in w.features.values():
            options = {names.apply_pattern(p, f.name) for p in patterns[f.kind]["titles"]}
            assert f.title in options
            assert f.name.lower() not in {r.name.lower() for r in w.regions.values()}


def test_every_settlement_stands_within_reach_of_a_named_feature(content, worlds):
    reach = content.places["features"]["reach"]
    for w in worlds.values():
        for s in w.settlements.values():
            assert features.nearest_feature(w, s.zone, reach) != "", (w.seed, s.name)


def test_the_nearest_feature_is_the_nearest_with_water_before_land_on_a_tie(worlds):
    w = worlds["demo"]
    for s in w.settlements.values():
        fid = features.nearest_feature(w, s.zone, 4)
        z = w.zones[s.zone]
        here = min(abs(z.x - w.zones[a].x) + abs(z.y - w.zones[a].y) for a in set(w.features[fid].zones) | set(w.features[fid].course))
        for other in w.features.values():
            d = min(abs(z.x - w.zones[a].x) + abs(z.y - w.zones[a].y) for a in set(other.zones) | set(other.course))
            assert d >= here  # no feature is nearer
    assert features.nearest_feature(w, "z0-0", 0) in ("", *w.features)
    assert features.nearest_feature(w, "nowhere", 4) == ""


def test_terrain_is_not_touched(content):
    plain = parse_content({k: v for k, v in _texts().items() if k != "places.yaml"})
    assert plain.places is None
    with_features, without = build_world(content, "terrain"), build_world(plain, "terrain")
    assert with_features.features and without.features == {}
    assert {z.id: (z.terrain, z.yields, z.region) for z in with_features.zones.values()} == \
           {z.id: (z.terrain, z.yields, z.region) for z in without.zones.values()}


def test_the_model_is_dormant_without_places_or_when_switched_off(content):
    assert features.build_features(build_world(content, "off"), parse_content({k: v for k, v in _texts().items() if k != "places.yaml"})) == {}
    off = copy.deepcopy(content)
    off.config["location"]["enabled"] = False
    assert features.build_features(build_world(content, "off"), off) == {}


def test_the_names_on_four_seeds_are_recorded(worlds):
    digest = hashlib.sha256()
    for seed in SEEDS:
        for fid in sorted(worlds[seed].features):
            f = worlds[seed].features[fid]
            digest.update(json.dumps([seed, f.id, f.kind, f.name, f.title, f.zones, f.course, f.anchor, f.terrain]).encode())
    assert digest.hexdigest()[:16] == FEATURES_DIGEST


# --- naming a settlement from its feature ----------------------------------------------------------------------------

def _auto_content():
    texts = _texts()
    old = "    - name: Millbrook\n      kind: village"
    assert texts["world.yaml"].count(old) == 1
    texts["world.yaml"] = texts["world.yaml"].replace(old, "    - name: auto\n      kind: village")
    return parse_content(texts)


def test_a_settlement_set_to_auto_takes_its_name_from_the_feature_beside_it_and_the_rest_keep_theirs():
    content = _auto_content()
    world = build_world(content, "auto")
    new = [s for s in world.settlements.values() if s.zone == "z1-5"][0]  # where Millbrook stands
    fid = world.sites[f"settlement:{new.id}"].feature  # the feature its site was assigned: the name and the places agree
    assert fid in features.ranked_features(world, new.zone, content.places["features"]["reach"])
    assert new.name != "auto" and world.features[fid].name.lower() in new.name.lower()
    assert new.id == f"capital-{new.name.lower().replace(' ', '-')}"
    assert sorted(s.name for s in world.settlements.values() if s.zone != "z1-5") == sorted(
        ["Capital", "Ashford", "Stonebridge", "Thornpass", "Briar Ford", "Lowmere", "Reedsend", "Fenwick"])
    assert build_world(content, "auto").settlements.keys() == world.settlements.keys()  # and it is the same on a rebuild


def test_a_taken_name_is_replaced_and_then_prefixed(content, worlds):
    w = worlds["demo"]
    first = features.auto_settlement_name(w, content, "capital", 0, "z1-5", set())
    second = features.auto_settlement_name(w, content, "capital", 0, "z1-5", {first})
    assert second != first and second.lower() != first.lower()
    options = {features.auto_settlement_name(w, content, "capital", 0, "z1-5", set(taken)) for taken in [set()]}
    everything = set()
    for _ in range(12):
        name = features.auto_settlement_name(w, content, "capital", 0, "z1-5", everything)
        everything.add(name)
    assert any(n.startswith(("Upper ", "Lower ")) for n in everything)
    assert len({n.lower() for n in everything}) == len(everything)


def test_a_settlement_with_no_feature_in_reach_gets_a_name_of_its_own(content, worlds):
    w = copy.copy(worlds["demo"])
    w.features = {}
    name = features.auto_settlement_name(w, content, "capital", 0, "z1-5", set())
    assert name and names.is_usable(name.split()[0].lower())


# --- a saved world ----------------------------------------------------------------------------------------------------

def test_a_format_1_save_gets_the_same_features_as_a_fresh_build_of_its_seed(content, tmp_path, monkeypatch):
    import gzip, shutil
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    with gzip.open(CONTENT_DIR.parent / "tests" / "fixtures" / "save_v1.save.gz", "rb") as src, open(tmp_path / "old.save", "wb") as dst:
        shutil.copyfileobj(src, dst)
    migrated = saves.load("old", content).world
    fresh = build_world(content, "fixture-v1")
    assert migrated.features and migrated.features == fresh.features
    assert sorted(s.name for s in migrated.settlements.values()) == sorted(s.name for s in fresh.settlements.values())
    assert saves.load("old").world.features == {}  # given no content, the carried one has no places.yaml: nothing is built


def test_the_checks_fire_on_broken_features(worlds):
    w = copy.deepcopy(worlds["demo"])
    f = next(f for f in w.features.values() if f.kind == "river")
    f.course = [f.course[0], f.course[-1]] if len(f.course) > 2 else f.course + ["z19-13"]
    assert any("jumps" in p for p in feature_problems(w))
    f.zones = ["z99-99"]
    assert any("does not exist" in p for p in feature_problems(w))
    other = next(o for o in w.features.values() if o.id != f.id)
    other.name = f.name
    assert any("are both called" in p for p in feature_problems(w))
    other.name = next(iter(w.regions.values())).name
    assert any("has the name of the region" in p for p in feature_problems(w))
