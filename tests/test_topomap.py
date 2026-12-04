"""The topographic map: deterministic, complete, valid XML, readable colours, and quick enough to draw on demand."""
import platform
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from worldgod import topomap
from worldgod.content import build_world, load_content
from worldgod.topomap import PALETTES, TERRAIN, contrast, debug_height_svg, topo_svg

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


def test_render_time_of_the_default_map(world):
    topo_svg(world)   # warm up the JIT
    best = min(_timed(lambda: topo_svg(world)) for _ in range(3))
    print(f"\ntopo_svg 20x14, default settings: {best * 1000:.0f} ms ({platform.python_implementation()})")
    limit = 1.0 if platform.python_implementation() == "PyPy" else 4.0
    assert best < limit


def test_debug_view_is_valid_xml(world):
    ET.fromstring(debug_height_svg(world))


def _timed(fn) -> float:
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start
