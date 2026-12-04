"""The topographic map: deterministic, complete, valid XML, readable colours, and quick enough to draw on demand."""
import hashlib
import platform
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from topomap_fixtures import with_features
from worldgod import topomap
from worldgod.content import build_world, load_content
from worldgod.model import Feature
from worldgod.topomap import FEATURE_FALLBACK, FEATURE_STYLE, PALETTES, TERRAIN, contrast, debug_height_svg, embed, map_places, topo_svg

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
SVG = "{http://www.w3.org/2000/svg}"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture(scope="module")
def world(content):
    return build_world(content, "demo")


def _markers(root):
    return [g for g in root.iter(f"{SVG}g") if g.get("class") == "topo-marker"]


def _sites_only(places):
    """The settlements and dungeons, which have markers. Land features are named on the map, not marked."""
    return [p for p in places if p["kind"] != "feature"]


def test_same_world_same_svg(content):
    assert topo_svg(build_world(content, "demo")) == topo_svg(build_world(content, "demo"))


def test_different_seed_different_svg(content):
    assert topo_svg(build_world(content, "demo")) != topo_svg(build_world(content, "another-age"))


def test_noise_is_stable():
    """The noise is seeded without Python's salted string hash, so these values hold in every process."""
    assert topomap.seed_int("demo") == topomap.seed_int("demo")
    assert topomap.seed_int("demo") != topomap.seed_int("other")
    assert topomap.value_noise(1.3, 2.7, 5) == topomap.value_noise(1.3, 2.7, 5)
    assert 0.0 <= topomap.value_noise(1.3, 2.7, 5) <= 1.0


def test_output_is_valid_xml_in_every_palette(world):
    for name in PALETTES:
        root = ET.fromstring(topo_svg(world, name))
        assert root.tag == f"{SVG}svg"
        assert root.get("role") == "img"
        assert root.get("viewBox")


def test_every_settlement_and_dungeon_has_a_marker(world):
    root = ET.fromstring(topo_svg(world))
    marks = _markers(root)
    zones_with = {}
    for g in marks:
        zones_with.setdefault(g.get("data-zone"), []).append(g.get("data-kind"))
    for zone in world.zones.values():
        if zone.settlement:
            assert zone.settlement in zones_with.get(zone.id, []), f"no marker for the {zone.settlement} in {zone.id}"
        if zone.dungeon:
            assert "dungeon" in zones_with.get(zone.id, []), f"no marker for the dungeon in {zone.id}"
    assert len(world.settlements) >= 1 and any(z.dungeon for z in world.zones.values())  # the demo world has some
    for g in marks:   # each marker names itself
        assert g.find(f"{SVG}title") is not None and g.find(f"{SVG}title").text


def test_marker_shapes_differ_by_kind(world):
    """Not colour alone: each kind of place is a different shape (its element signature differs)."""
    root = ET.fromstring(topo_svg(world))
    shapes = {}
    for g in _markers(root):
        sig = tuple(sorted(child.tag.replace(SVG, "") + "".join(sorted(child.keys())) for child in g if child.tag != f"{SVG}title"))
        shapes.setdefault(g.get("data-kind"), set()).add(sig)
    kinds = list(shapes)
    for i, a in enumerate(kinds):
        for b in kinds[i + 1:]:
            assert not (shapes[a] & shapes[b]), f"{a} and {b} markers look alike"


def test_svg_is_accessible(world):
    root = ET.fromstring(topo_svg(world))
    assert root.find(f"{SVG}title") is not None and root.find(f"{SVG}title").text
    assert root.find(f"{SVG}desc") is not None and len(root.find(f"{SVG}desc").text) > 40
    ids = {el.get("id") for el in root.iter() if el.get("id")}
    for ref in root.get("aria-labelledby").split():
        assert ref in ids


def test_two_maps_on_one_page_need_no_clashing_ids(world):
    a = re.findall(r'id="([^"]+)"', topo_svg(world, "scan", uid="a"))
    b = re.findall(r'id="([^"]+)"', topo_svg(world, "scan", uid="b"))
    assert a and not set(a) & set(b)


def test_all_one_terrain_does_not_crash(content):
    for terrain in ("plains", "mountains", "river"):
        w = build_world(content, "flat")
        for z in w.zones.values():
            z.terrain = terrain
        root = ET.fromstring(topo_svg(w))
        assert len(_markers(root)) >= 1


def test_unknown_terrain_name_is_drawn_as_plain_ground(content):
    w = build_world(content, "odd")
    next(iter(w.zones.values())).terrain = "lava"
    ET.fromstring(topo_svg(w))


def test_empty_world_and_single_zone(content):
    w = build_world(content, "tiny")
    keep = next(iter(w.zones.values()))
    w.zones = {keep.id: keep}
    ET.fromstring(topo_svg(w))
    w.zones = {}
    ET.fromstring(topo_svg(w))


def test_fog_hides_what_is_not_known(world):
    sites = [z for z in world.zones.values() if z.settlement]
    known = {sites[0].id}
    root = ET.fromstring(topo_svg(world, known=known))
    assert {g.get("data-zone") for g in _markers(root)} == known
    assert topo_svg(world, known=known) != topo_svg(world)
    assert ET.fromstring(topo_svg(world, known=set())).tag == f"{SVG}svg"   # nothing known: all fog, still valid
    assert not _markers(ET.fromstring(topo_svg(world, known=set())))


def test_unknown_palette_and_scale_are_refused(world):
    with pytest.raises(ValueError):
        topo_svg(world, palette="neon")
    with pytest.raises(ValueError):
        topo_svg(world, scale="galaxy")


def test_every_config_terrain_has_a_height(content):
    """A terrain added to config.yaml must be given a height here, on purpose."""
    missing = [t for t in content.config["terrain"] if t not in TERRAIN]
    assert not missing, f"add {missing} to topomap.TERRAIN"
    assert set(topomap.terrain_names(build_world(content, "demo"))) == set(content.config["terrain"])


def test_heights_follow_terrain(world):
    """Mountains sit higher than plains, plains higher than the river."""
    assert TERRAIN["mountains"][0] > TERRAIN["hills"][0] > TERRAIN["plains"][0] > TERRAIN["marsh"][0] > TERRAIN["river"][0]
    field, h = topomap.build_heights(world, 4)
    nx = field.nx
    by_terrain = {}
    for z in world.zones.values():
        by_terrain.setdefault(z.terrain, []).append(h[int((z.y + 0.5) * 4) * nx + int((z.x + 0.5) * 4)])
    mean = {t: sum(v) / len(v) for t, v in by_terrain.items()}
    assert mean["mountains"] > mean["plains"] > mean["river"]


def test_palette_contrast_meets_wcag_aa():
    for name, pal in PALETTES.items():
        for key in ("label", "label_dim", "label_water", "label_range"):   # text: 4.5 : 1
            assert contrast(pal[key], pal["bg"]) >= 4.5, f"{name}.{key} is {contrast(pal[key], pal['bg']):.2f}"
        for key in ("city", "town", "village", "dungeon", "cleared", "collapsed"):   # graphics: 3 : 1
            assert contrast(pal[key], pal["bg"]) >= 3.0, f"{name}.{key} is {contrast(pal[key], pal['bg']):.2f}"
        assert contrast(pal["halo"], pal["bg"]) < 1.05   # the halo is the background, so text is read against it
        assert contrast(pal["frame"], pal["bg"]) >= 3.0


def _uncached(fn):
    def run():
        topomap.clear_cache()
        return fn()
    return run


def test_render_time_of_the_default_map(world):
    """The slow case: nothing cached, the whole terrain built. Under a second on PyPy."""
    topo_svg(world)   # warm up the JIT
    best = min(_timed(_uncached(lambda: topo_svg(world))) for _ in range(3))
    print(f"\ntopo_svg 20x14, nothing cached: {best * 1000:.0f} ms ({platform.python_implementation()})")
    limit = 1.0 if platform.python_implementation() == "PyPy" else 4.0
    assert best < limit


def test_debug_view_is_valid_xml(world):
    ET.fromstring(debug_height_svg(world))


def _timed(fn) -> float:
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


# ---------------------------------------------------------------------------------------------------------------------
# Region scale
# ---------------------------------------------------------------------------------------------------------------------

def _viewbox(svg_text):
    return [float(v) for v in ET.fromstring(svg_text).get("viewBox").split()]


def _label_texts(root):
    for g in root.iter(f"{SVG}g"):
        if g.get("class") == "topo-labels":
            return [t.text for t in g.iter(f"{SVG}text")]
    return []


def test_region_view_is_valid_deterministic_and_zoomed(world):
    for rid in world.regions:
        svg = topo_svg(world, scale="region", region=rid)
        root = ET.fromstring(svg)
        assert root.get("data-scale") == "region"
        assert svg == topo_svg(world, scale="region", region=rid)
    capital = topo_svg(world, scale="region", region="capital")
    whole = topo_svg(world)
    # zoomed: each zone takes more room than in the world view (the map is smaller than the world's, yet zones are bigger)
    assert "CAPITAL" in capital and _viewbox(capital)[2] < _viewbox(whole)[2]


def test_region_view_labels_every_settlement_and_dungeon_it_shows(world):
    for rid in world.regions:
        root = ET.fromstring(topo_svg(world, scale="region", region=rid))
        names = set(_label_texts(root))
        for place in _sites_only(topomap.map_places(world, region=rid)):
            assert place["name"] in names, f"{place['name']} has no label in the {rid} view"
            assert any(g.get("data-zone") == place["zone"] for g in _markers(root))


def test_region_view_shows_the_same_land_as_the_world(world):
    """A point's height depends only on where it is, so a zoomed window has the same hills, sampled more finely."""
    view = topomap.make_view(world, "region", "capital")
    wide, h_world = topomap.build_heights(world, 6)
    zoom, h_zoom = topomap.build_heights(world, 12, (view.x0, view.y0, view.w, view.h))
    checked = 0
    for j in range(0, zoom.ny, 2):
        for i in range(0, zoom.nx, 2):
            wi, wj = view.x0 * 6 + i // 2, view.y0 * 6 + j // 2          # the world sample at the same place
            assert h_zoom[j * zoom.nx + i] == pytest.approx(h_world[wj * wide.nx + wi], abs=1e-9)
            checked += 1
    assert checked > 100


def test_region_view_names_its_region_and_its_neighbours(world):
    root = ET.fromstring(topo_svg(world, scale="region", region="deepwood"))
    desc = root.find(f"{SVG}desc").text
    assert "Deepwood" in root.find(f"{SVG}title").text and "neighbours" in desc


def test_region_view_errors(world):
    with pytest.raises(ValueError):
        topo_svg(world, scale="region")                       # no region named
    with pytest.raises(ValueError):
        topo_svg(world, scale="region", region="atlantis")


def test_region_view_with_fog_and_all_one_terrain(content):
    w = build_world(content, "flat-region")
    for z in w.zones.values():
        z.terrain = "hills"
    root = ET.fromstring(topo_svg(w, scale="region", region="marrow", known=set()))
    assert not _markers(root)


# ---------------------------------------------------------------------------------------------------------------------
# map_places
# ---------------------------------------------------------------------------------------------------------------------

def test_map_places_lists_every_place_with_what_a_page_needs(world):
    places = topomap.map_places(world)
    sites = _sites_only(places)
    dungeons = [z for z in world.zones.values() if z.dungeon]
    assert len(sites) == len({z.id for z in world.zones.values() if z.settlement}) + len(dungeons)
    for p in sites:
        assert set(p) >= {"id", "name", "kind", "zone", "region", "region_name", "terrain", "status", "rank", "in_region",
                          "label", "x", "y", "sx", "sy"}
        assert p["name"] and p["label"] and p["kind"] in ("city", "town", "village", "dungeon")
        assert 0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 and 0 <= p["sx"] <= 1 and 0 <= p["sy"] <= 1
        assert p["region_name"] == world.regions[p["region"]].name
    assert {p["kind"] for p in places if p["zone"] in {z.id for z in dungeons}} >= {"dungeon"}
    assert [p["kind"] for p in places] == sorted((p["kind"] for p in places), key=topomap.SITE_ORDER.get)
    assert places == topomap.map_places(world)


def test_map_places_match_the_markers_in_the_svg(world):
    """The fractions line up with where the SVG puts each marker, so a hit target sits exactly on it."""
    for region in (None, "thornpass"):
        svg = topo_svg(world, scale="region" if region else "world", region=region)
        root = ET.fromstring(svg)
        vb = _viewbox(svg)
        want = {(p["zone"], p["kind"]): p for p in _sites_only(topomap.map_places(world, region=region))}
        got = {(g.get("data-zone"), g.get("data-kind")): g for g in _markers(root)}
        assert set(want) == set(got)
        for key, g in got.items():
            x, y = [float(v) for v in re.search(r"translate\(([-\d.]+) ([-\d.]+)\)", g.get("transform")).groups()]
            assert x == pytest.approx(want[key]["sx"] * vb[2], abs=0.2)
            assert y == pytest.approx(want[key]["sy"] * vb[3], abs=0.2)


def test_map_places_follow_the_fog(world):
    sites = [z for z in world.zones.values() if z.settlement]
    known = {sites[0].id, sites[1].id}
    places = _sites_only(topomap.map_places(world, known=known))
    assert {p["zone"] for p in places} <= known and places
    assert topomap.map_places(world, known=set()) == []
    assert {p["zone"] for p in places} == {g.get("data-zone") for g in _markers(ET.fromstring(topo_svg(world, known=known)))}


def test_map_places_for_a_region_include_the_neighbours_edges(world):
    places = topomap.map_places(world, region="capital")
    assert any(p["in_region"] for p in places)
    assert all(p["region"] == "capital" for p in places if p["in_region"])
    assert all(p["region"] != "capital" for p in places if not p["in_region"])
    assert len(places) < len(topomap.map_places(world))
    with pytest.raises(ValueError):
        topomap.map_places(world, region="atlantis")


def test_map_places_of_an_empty_world(content):
    w = build_world(content, "empty")
    w.zones = {}
    assert topomap.map_places(w) == []


# ---------------------------------------------------------------------------------------------------------------------
# The route
# ---------------------------------------------------------------------------------------------------------------------

def _walk(world, a, b):
    za, zb = world.zones[a], world.zones[b]
    x, y, out = za.x, za.y, [a]
    while (x, y) != (zb.x, zb.y):
        x += (zb.x > x) - (zb.x < x)
        y += (zb.y > y) - (zb.y < y)
        out.append(f"z{x}-{y}")
    return out


def _group_order(root):
    return [g.get("class") for g in root.iter(f"{SVG}g") if g.get("class", "").startswith("topo-")]


def test_route_is_drawn_over_the_terrain_and_under_the_markers(world):
    route = _walk(world, "z2-3", "z7-6")
    root = ET.fromstring(topo_svg(world, route=route))
    order = _group_order(root)
    assert "topo-route" in order
    assert order.index("topo-route") < order.index("topo-markers") < order.index("topo-labels")
    group = next(g for g in root.iter(f"{SVG}g") if g.get("class") == "topo-route")
    assert group.get("data-zones").split() == route
    assert "route of" in root.find(f"{SVG}desc").text
    assert topo_svg(world, route=route) != topo_svg(world)


def test_no_route_means_no_route_layer(world):
    for route in (None, [], ["nowhere", "z-1--1"]):
        assert "topo-route" not in _group_order(ET.fromstring(topo_svg(world, route=route)))


def test_a_one_zone_route_and_repeats_do_not_crash(world):
    ET.fromstring(topo_svg(world, route=["z2-3"]))
    ET.fromstring(topo_svg(world, route=["z2-3", "z2-3", "z3-3", "bogus", "z3-3"]))
    ET.fromstring(topo_svg(world, scale="region", region="capital", route=_walk(world, "z2-3", "z7-6")))


def test_labels_keep_off_the_route(world):
    """A town's name is not written over the route line: the label moves to another side or is dropped."""
    route = _walk(world, "z2-3", "z7-6")
    with_route = ET.fromstring(topo_svg(world, route=route))
    without = ET.fromstring(topo_svg(world))
    def spots(root):
        g = next(g for g in root.iter(f"{SVG}g") if g.get("class") == "topo-labels")
        return {t.text: (t.get("x"), t.get("y")) for t in g.iter(f"{SVG}text")}
    assert spots(with_route) != spots(without)


# ---------------------------------------------------------------------------------------------------------------------
# The cache
# ---------------------------------------------------------------------------------------------------------------------

def test_changing_the_fog_or_route_hits_the_cache(world):
    topomap.clear_cache()
    first = topo_svg(world)
    misses, hits = topomap.cache_stats["misses"], topomap.cache_stats["hits"]
    assert misses > 0
    sites = [z.id for z in world.zones.values() if z.settlement]
    topo_svg(world, known=set(sites[:3]))
    topo_svg(world, known=set(sites[:5]), route=sites[:3])
    assert topomap.cache_stats["misses"] == misses            # the terrain was not rebuilt
    assert topomap.cache_stats["hits"] - hits >= 4
    assert topo_svg(world) == first                           # and the cached terrain draws the same map


def test_cache_misses_when_the_land_changes(content):
    w = build_world(content, "mutable")
    before = topo_svg(w)
    zone = next(iter(w.zones.values()))
    zone.terrain = "mountains" if zone.terrain != "mountains" else "river"
    assert topo_svg(w) != before                              # not served from a stale entry
    assert topomap.world_signature(w) != topomap.world_signature(build_world(content, "mutable"))


def test_each_palette_and_view_has_its_own_cache_entry(world):
    topomap.clear_cache()
    scan = topo_svg(world, "scan")
    ember = topo_svg(world, "ember")
    region = topo_svg(world, "scan", scale="region", region="capital")
    assert len({scan, ember, region}) == 3
    assert topo_svg(world, "ember") == ember and topo_svg(world, "scan", scale="region", region="capital") == region


def test_the_cache_makes_fog_changes_fast(world):
    known = {z.id for z in world.zones.values() if z.x < 9}
    topo_svg(world, known=known)
    cold = min(_timed(_uncached(lambda: topo_svg(world, known=known))) for _ in range(3))
    topo_svg(world)   # fill the cache
    warm = min(_timed(lambda: topo_svg(world, known=known)) for _ in range(5))
    print(f"\nfog change: {cold * 1000:.0f} ms with nothing cached, {warm * 1000:.1f} ms with the terrain cached")
    assert warm < cold / 3


# ---------------------------------------------------------------------------------------------------------------------
# Phone width
# ---------------------------------------------------------------------------------------------------------------------

def test_svg_scales_but_never_below_a_legible_width(world):
    world_svg = topo_svg(world)
    root = ET.fromstring(world_svg)
    assert root.get("preserveAspectRatio") == "xMidYMin meet"
    style = root.get("style")
    vb = _viewbox(world_svg)
    min_w = int(re.search(r"min-width:(\d+)px", style).group(1))
    assert "width:100%" in style and "height:auto" in style
    assert min_w == pytest.approx(vb[2] * 0.95, abs=1)
    # the smallest place label renders no smaller than MIN_LABEL_PX at the minimum width
    assert 10 * min_w / vb[2] >= topomap.MIN_LABEL_PX - 0.01
    region_svg = topo_svg(world, scale="region", region="capital")
    rvb = _viewbox(region_svg)
    rmin = int(re.search(r"min-width:(\d+)px", ET.fromstring(region_svg).get("style")).group(1))
    assert 13 * rmin / rvb[2] >= topomap.MIN_LABEL_PX - 0.01 and rmin / rvb[2] < 0.8   # zoomed text allows a narrower minimum


def test_min_width_can_be_set_or_removed(world):
    assert "min-width" not in ET.fromstring(topo_svg(world, min_width=None)).get("style")
    assert "min-width:500px" in ET.fromstring(topo_svg(world, min_width=500)).get("style")


def test_embed_is_a_keyboard_reachable_scroll_container(world):
    page = embed(topo_svg(world), "World map")
    root = ET.fromstring(page)
    assert root.tag == "div" and root.get("role") == "region" and root.get("tabindex") == "0"
    assert "overflow-x:auto" in root.get("style") and "World map" in root.get("aria-label")
    assert root.find(f"{SVG}svg") is not None


def test_the_map_rectangle_is_published_for_hit_targets(world):
    root = ET.fromstring(topo_svg(world))
    fx, fy, fw, fh = [float(v) for v in root.get("data-map").split()]
    vb = _viewbox(topo_svg(world))
    assert 0 < fx < 0.1 and 0 < fy < 0.2 and 0.8 < fw < 1 and 0.5 < fh < 1
    assert fx * vb[2] == pytest.approx(16, abs=0.1)


def test_route_colour_is_readable(world):
    for name, pal in PALETTES.items():
        assert contrast(pal["route"], pal["bg"]) >= 3.0, name


# ---------------------------------------------------------------------------------------------------------------------
# Land features (docs/LOCATION_MODEL.md 4.7)
# ---------------------------------------------------------------------------------------------------------------------

# sha1 of topo_svg(world) for the demo world, as it rendered before land features were drawn. A world with no features
# must keep rendering to exactly these bytes. Change it only on purpose, and say why.
NO_FEATURES_WORLD_SHA1 = "70afaee1e7c024ab6a24ef6e950774fa27ea4e47"


@pytest.fixture(scope="module")
def featured(content):
    return with_features(build_world(content, "demo"))


def _group(root, cls):
    for g in root.iter(f"{SVG}g"):
        if g.get("class") == cls:
            return g
    return None


def _feature_labels(root):
    """(feature id, label text) for each feature name drawn on the map. A name along a river is in a textPath."""
    g = _group(root, "topo-features")
    if g is None:
        return []
    out = []
    for t in g.iter(f"{SVG}text"):
        path = t.find(f"{SVG}textPath")
        text = path.text if path is not None else t.find(f"{SVG}title").tail
        out.append((t.get("data-feature"), text))
    return out


def test_features_are_drawn_when_present(featured):
    svg = topo_svg(featured)
    root = ET.fromstring(svg)
    rivers = _group(root, "topo-rivers")
    assert rivers is not None and len(rivers.findall(f"{SVG}path")) == 2    # a shadow and a line, for every river at once
    assert any(p.get("class") == "topo-extents" for p in root.iter(f"{SVG}path"))
    labels = _feature_labels(root)
    assert labels, "no feature names were drawn"
    titles = {f.id: f.title for f in featured.features.values()}
    for fid, text in labels:
        assert text in (titles[fid], titles[fid].upper()), (fid, text)
    drawn = {featured.features[fid].kind for fid, _ in labels}
    assert {"river", "mountains", "hills", "wood"} <= drawn


def test_features_are_drawn_in_the_region_view(featured):
    root = ET.fromstring(topo_svg(featured, scale="region", region="ashford"))
    assert _feature_labels(root), "the region view names no feature"


def test_no_features_output_is_unchanged(content):
    w = build_world(content, "demo")
    w.features = {}
    svg = topo_svg(w)
    assert hashlib.sha1(svg.encode("utf-8")).hexdigest() == NO_FEATURES_WORLD_SHA1
    for cls in ("topo-rivers", "topo-features", "topo-extents"):
        assert cls not in svg


def test_region_captions_are_off_by_default(world):
    assert "topo-captions" not in topo_svg(world, scale="region", region="capital")
    assert "topo-captions" in topo_svg(world, scale="region", region="capital", zone_captions=True)


def test_a_feature_with_no_known_zone_is_not_drawn(featured):
    f = featured.features["hills:1"]
    known = set(featured.zones) - set(f.zones) - set(f.course)
    svg = topo_svg(featured, known=known)
    assert f'data-feature="{f.id}"' not in svg
    assert f.title not in svg
    assert _feature_labels(ET.fromstring(svg))   # the others are still there


def test_a_feature_with_a_known_anchor_is_named(featured):
    f = featured.features["hills:1"]
    labelled = {fid for fid, _ in _feature_labels(ET.fromstring(topo_svg(featured, known={f.anchor})))}
    assert f.id in labelled


def test_fog_hides_the_name_when_only_the_edge_of_a_feature_is_known(featured):
    f = featured.features["hills:1"]
    known = set(f.zones) - {f.anchor}
    root = ET.fromstring(topo_svg(featured, known=known))
    assert f.id not in {fid for fid, _ in _feature_labels(root)}


def test_fog_then_full_map_on_the_same_cache_key(featured):
    topomap.clear_cache()
    topo_svg(featured, known={featured.features["hills:1"].anchor})
    full = topo_svg(featured)
    topomap.clear_cache()
    assert full == topo_svg(featured)


def test_map_places_lists_features_last_with_what_a_page_needs(featured):
    places = map_places(featured)
    feats = [p for p in places if p["kind"] == "feature"]
    assert {p["id"] for p in feats} == set(featured.features)
    assert places[len(places) - len(feats):] == feats
    for p in feats:
        f = featured.features[p["id"]]
        assert p["name"] == f.title and p["zone"] == f.anchor and p["feature_kind"] == f.kind
        assert p["label"].startswith(f.title)
        assert 0 <= p["x"] <= 1 and 0 <= p["y"] <= 1


def test_map_places_hides_features_the_viewer_does_not_know(featured):
    assert all(p["kind"] != "feature" for p in map_places(featured, known=set()))
    f = featured.features["hills:1"]
    listed = [p["id"] for p in map_places(featured, known={f.anchor}) if p["kind"] == "feature"]
    assert listed == [f.id]


def test_features_are_deterministic(content, featured):
    assert topo_svg(featured) == topo_svg(featured)
    topomap.clear_cache()
    first = topo_svg(featured)
    topomap.clear_cache()
    assert first == topo_svg(featured)
    assert map_places(featured) == map_places(featured)
    assert with_features(build_world(content, "demo")).features == featured.features


def test_a_lake_and_an_unknown_kind_are_drawn_in_their_style(content):
    w = build_world(content, "demo")
    by_xy = {(z.x, z.y): z for z in w.zones.values()}
    block = [by_xy[(x, y)] for x in (6, 7) for y in (6, 7)]
    fen = [by_xy[(x, y)] for x, y in ((2, 2), (2, 3), (3, 2))]    # the world map names a feature of at least 3 zones
    w.features = {
        "lake:1": Feature(id="lake:1", kind="lake", name="Mere", title="Lake Mere", zones=sorted(z.id for z in block),
                          course=[], anchor=block[0].id, terrain="river"),
        "fen:1": Feature(id="fen:1", kind="fen", name="Old", title="Old Fen", zones=sorted(z.id for z in fen), course=[],
                         anchor=fen[0].id, terrain="marsh"),
    }
    pal = PALETTES["scan"]
    root = ET.fromstring(topo_svg(w))
    labels = dict(_feature_labels(root))
    assert labels == {"lake:1": "Lake Mere", "fen:1": "Old Fen"}
    elements = {t.get("data-feature"): t for t in _group(root, "topo-features").iter(f"{SVG}text")}
    assert elements["lake:1"].get("font-style") == "italic"
    assert elements["lake:1"].get("fill") == pal["label_water"]
    assert elements["fen:1"].get("fill") == pal[FEATURE_FALLBACK["colour"]]
    assert set(FEATURE_STYLE) >= {"river", "lake", "hills", "mountains", "wood", "marsh"}


def test_a_feature_whose_anchor_is_not_a_zone_is_ignored(content):
    w = build_world(content, "demo")
    w.features = {"hills:1": Feature(id="hills:1", kind="hills", name="Gone", title="Gone Hills", zones=["z999-999"],
                                     course=[], anchor="z999-999", terrain="hills")}
    assert "Gone Hills" not in topo_svg(w)
    assert all(p["kind"] != "feature" for p in map_places(w))


@pytest.mark.parametrize("palette", sorted(PALETTES))
def test_features_are_valid_xml_in_every_palette_and_view(featured, palette):
    ET.fromstring(topo_svg(featured, palette))
    ET.fromstring(topo_svg(featured, palette, scale="region", region="ashford"))


def test_hills_and_ranges_are_quieter_than_region_names(featured):
    """Ranges and hills must not read as the bold, spaced region names: smaller, regular weight, title case, and in the
    quieter label colour rather than the region colour."""
    root = ET.fromstring(topo_svg(featured))
    pal = PALETTES["scan"]
    seen = set()
    for t in _group(root, "topo-features").iter(f"{SVG}text"):
        kind = t.get("data-kind")
        if kind not in ("hills", "mountains"):
            continue
        seen.add(kind)
        assert int(t.get("font-weight")) <= 500, kind
        assert t.get("fill") == pal["label_range"] != pal["label_dim"], kind
        assert float(t.get("font-size")) <= 10.5, kind
        label = t.find(f"{SVG}title").tail
        assert label == label.title(), label             # title case, not capitals
    assert seen == {"hills", "mountains"}


def test_a_river_along_a_straight_row_of_zones_bends(content):
    """Zone centres in one row would give a ruler-straight river; the course must bend across that row, keep its
    ends, and bend the same way every time."""
    cell = 20.0
    row = [(100 + 20 * k, 50.0) for k in range(8)]
    bent = topomap._meander(row, cell, seed=1234)
    assert bent[0] == row[0] and bent[-1] == row[-1]
    assert max(abs(y - 50.0) for _, y in bent) > 0.1 * cell          # it leaves the row
    assert max(abs(y - 50.0) for _, y in bent) <= 0.35 * cell + 1e-9   # by no more than the amplitude
    assert topomap._meander(row, cell, seed=1234) == bent
    assert topomap._meander(row, cell, seed=99) != bent


def _zone_xy(zid):
    x, y = zid[1:].split("-")
    return int(x), int(y)


def _pairs(segments):
    return [frozenset(p) for seg in segments for p in zip(seg, seg[1:])]


def test_no_river_course_jumps_or_doubles_back(content, featured):
    """Every course steps between neighbouring zones and no zone pair is drawn twice, for the engine's rivers and the
    fixture rivers alike."""
    engine = build_world(content, "demo").features
    for feats in (engine, featured.features):
        for f in feats.values():
            if f.kind != "river":
                continue
            for a, b in zip(f.course, f.course[1:]):
                (ax, ay), (bx, by) = _zone_xy(a), _zone_xy(b)
                assert max(abs(ax - bx), abs(ay - by)) == 1, (f.id, a, b)
            pairs = _pairs(topomap._course_segments(f.course))
            assert len(pairs) == len(set(pairs)), f.id


def test_an_out_and_back_course_is_drawn_as_a_main_line_and_a_branch():
    """A course that goes out along a spur and back over the same zones is drawn once per pair: the main line, then the
    branch from where it turns back."""
    course = ["z0-0", "z1-0", "z2-0", "z3-0", "z2-0", "z1-0", "z1-1"]
    segments = topomap._course_segments(course)
    assert segments == [["z0-0", "z1-0", "z2-0", "z3-0"], ["z1-0", "z1-1"]]
    pairs = _pairs(segments)
    assert len(pairs) == len(set(pairs))
    assert topomap._course_segments(["z0-0", "z1-0", "z2-0"]) == [["z0-0", "z1-0", "z2-0"]]
