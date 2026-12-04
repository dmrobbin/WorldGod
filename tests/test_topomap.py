"""The topographic map: deterministic, complete, valid XML, readable colours, and quick enough to draw on demand."""
import platform
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from worldgod import topomap
from worldgod.content import build_world, load_content
from worldgod.topomap import PALETTES, TERRAIN, contrast, debug_height_svg, embed, topo_svg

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
        for key in ("label", "label_dim"):               # text: 4.5 : 1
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
        for place in topomap.map_places(world, region=rid):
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
    dungeons = [z for z in world.zones.values() if z.dungeon]
    assert len(places) == len({z.id for z in world.zones.values() if z.settlement}) + len(dungeons)
    for p in places:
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
        want = {(p["zone"], p["kind"]): p for p in topomap.map_places(world, region=region)}
        got = {(g.get("data-zone"), g.get("data-kind")): g for g in _markers(root)}
        assert set(want) == set(got)
        for key, g in got.items():
            x, y = [float(v) for v in re.search(r"translate\(([-\d.]+) ([-\d.]+)\)", g.get("transform")).groups()]
            assert x == pytest.approx(want[key]["sx"] * vb[2], abs=0.2)
            assert y == pytest.approx(want[key]["sy"] * vb[3], abs=0.2)


def test_map_places_follow_the_fog(world):
    sites = [z for z in world.zones.values() if z.settlement]
    known = {sites[0].id, sites[1].id}
    places = topomap.map_places(world, known=known)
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
