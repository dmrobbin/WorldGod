"""The place map (placemap.py): the layout the Main page draws for where the character stands. playerview.location carries it as "map".
It is seeded from the world seed and the site, never from the world's own streams, and it changes nothing: the same world draws the same map,
and drawing it moves no digest."""
import json

import pytest

from test_sign_on_flow import PLAYER, _fresh, _halls
from worldgod import locations, placemap, session, travel

MODES = ("wide", "tall")


@pytest.fixture
def newcomer():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _map():
    return session.player_view(PLAYER)["location"]["map"]


def _snapshot(world):
    return repr(world)   # every field of every dataclass, in order


def _overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def _check_town(m, places):
    """The town map's invariants for one settlement, in both layouts."""
    assert m["kind"] == "town" and {t["id"] for t in m["tiles"]} == set(places)
    labels = [(t["label"], t["sub"]) for t in m["tiles"]]
    assert len(set(labels)) == len(labels), "two tiles would read the same"
    for mode in MODES:
        lay = m["layouts"][mode]
        assert set(lay["at"]) == set(places), "every place has a slot"
        boxes = list(lay["at"].values())
        for box in boxes:
            assert 0 <= box[0] and box[0] + box[2] <= lay["cols"] and 0 <= box[1] and box[1] + box[3] <= lay["rows"]
        for i, a in enumerate(boxes):
            assert not any(_overlap(a, b) for b in boxes[i + 1:]), "tiles overlap"
        for pid, (label, sub) in lay["lines"].items():
            assert all(len(line) <= lay["line"] for line in label + sub), (pid, label, sub)
            assert 1 <= len(label) <= 2 and len(sub) <= 2
        cx, cy = lay["cols"] // 2, lay["rows"] // 2   # the square in the middle, the gate below it, the fields at the corner
        kinds = {t["id"]: t["kind"] for t in m["tiles"]}
        at = {kinds[pid]: box for pid, box in lay["at"].items() if kinds[pid] in ("square", "gate", "outskirts")}
        assert at["square"][:2] == [cx, cy] and at["gate"][:2] == [cx, lay["rows"] - 1] and at["outskirts"][:2] == [0, lay["rows"] - 1]
        assert lay["cols"] * lay["rows"] >= len(places)
        for road in lay["roads"]:   # roads run through the square
            assert road[0] <= cx + .5 <= road[2] or road[1] <= cy + .5 <= road[3]


def test_the_22_place_city_has_a_slot_for_everyone_and_no_two_tiles_read_alike(newcomer):
    world, content, hero = newcomer
    capital = next(s for s in world.sites.values() if s.kind == travel.SETTLEMENT and s.size == "city")
    assert len(capital.places) == 22   # 21 and the Proving Halls' door (halls.ensure_entrance), made with the first player's adventurer
    locations.put(world, hero, capital.id, locations.first_place(world, capital, "square"))
    m = _map()
    _check_town(m, capital.places)
    assert len(m["tiles"]) == 22 and m["title"] == capital.name
    assert [t["kind"] for t in m["tiles"]].count("proving_halls") == 1   # the Halls' door has its own tile (and a slot: _check_town)
    inns = [t for t in m["tiles"] if t["kind"] == "inn"]
    assert len(inns) == 3 and len({t["sub"] for t in inns}) == 3 and all(t["sub"] for t in inns)   # three inns, three sub-labels


def test_every_settlement_of_every_size_lays_out(newcomer):
    world, content, hero = newcomer
    sizes = set()
    for site in world.sites.values():
        if site.kind != travel.SETTLEMENT:
            continue
        sizes.add(site.size)
        locations.put(world, hero, site.id, locations.first_place(world, site, "square"))
        _check_town(_map(), site.places)
    assert {"village", "city"} <= sizes


def test_the_nearest_slots_to_the_square_go_to_the_places_that_matter_most(newcomer):
    world, content, hero = newcomer
    capital = next(s for s in world.sites.values() if s.kind == travel.SETTLEMENT and s.size == "city")
    locations.put(world, hero, capital.id, locations.first_place(world, capital, "square"))
    m = _map()
    lay = m["layouts"]["wide"]
    cx, cy = lay["cols"] // 2, lay["rows"] // 2
    dist = {t["kind"]: abs(lay["at"][t["id"]][0] - cx) + abs(lay["at"][t["id"]][1] - cy) * 1.3 for t in m["tiles"]}
    far = max(dist[k] for k in ("barracks", "workshop"))
    assert dist["guild_hall"] <= far and dist["hall"] <= far


def test_the_map_is_deterministic_and_changes_nothing(newcomer):
    world, content, hero = newcomer
    before = _snapshot(world)
    first = json.loads(json.dumps(_map()))
    second = _map()
    assert first == second
    assert _snapshot(world) == before, "drawing the map must change nothing"
    assert json.dumps(first, sort_keys=True)   # plain data the page can carry


def test_the_layout_is_the_same_at_any_hour_only_the_open_flags_move(newcomer):
    world, content, hero = newcomer
    a = _map()
    world.cycle += 120   # half a day on
    b = _map()
    assert a["layouts"] == b["layouts"]
    assert [t["open"] for t in a["tiles"]] != [t["open"] for t in b["tiles"]]   # (shops that shut at night open by day)


def test_the_layout_depends_on_the_world_seed_and_the_site():
    first, second = [], []
    for seed, out in (("starter", first), ("other", second)):
        world, content, hero = _fresh(seed)
        out.append(session.player_view(PLAYER)["location"]["map"]["layouts"]["wide"]["at"])
        session._state["characters"].clear()
    assert first != second


def test_edges_come_only_from_the_zone_exits_and_sites_only_from_the_known(newcomer):
    world, content, hero = newcomer
    view = session.player_view(PLAYER)["location"]
    m = view["map"]
    zones = {z["id"]: z for z in view["exits"]["zones"]}
    for side, edge in m["edges"].items():
        assert side in "nesw"
        if edge is not None:
            assert edge["id"] in zones and edge["beats"] == zones[edge["id"]]["beats"] and edge["to"] == {"type": "zone", "id": edge["id"]}
            assert {"n": "north", "e": "east", "s": "south", "w": "west"}[side] == zones[edge["id"]]["dir"]
    # open country: the sites it shows are ones the character knows (or stands in), in this zone
    locations.set_zone(world, hero, next(z for z in world.zones if world.zones[z].settlement and z == hero.zone))
    wild = _map()
    assert wild["kind"] == "wild" and wild["title"]
    known = {s["id"] for s in session.player_view(PLAYER)["location"]["exits"]["sites"]}
    for t in wild["tiles"]:
        assert t["id"] in known and world.sites[t["id"]].zone == hero.zone and t["to"] == {"type": "site", "id": t["id"]}
    for mode in MODES:
        lay = wild["layouts"][mode]
        boxes = list(lay["at"].values()) + [lay["you"] + [1, 1]]
        for box in boxes:
            assert 0 <= box[0] < lay["cols"] and 0 <= box[1] < lay["rows"]
        assert len({tuple(b[:2]) for b in boxes}) == len(boxes), "no two things share a slot"


def test_open_country_draws_a_known_dungeon_mouth_in_its_own_zone(newcomer):
    world, content, hero = newcomer
    site = next(s for s in world.sites.values() if s.kind == "dungeon")
    hero.known_sites = list(hero.known_sites or []) + [site.id]
    locations.set_zone(world, hero, site.zone)
    wild = _map()
    [mouth] = [t for t in wild["tiles"] if t["id"] == site.id]
    assert mouth["kind"] == "dungeon" and mouth["rank"] and mouth["beats"] >= 0
    assert site.id in wild["layouts"]["wide"]["at"] and site.id in wild["layouts"]["tall"]["at"]


def test_inside_a_building_the_map_is_its_interior_and_outdoors_it_is_the_town(newcomer):
    world, content, hero = newcomer
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    m = _map()
    assert m["kind"] == "interior" and m["plan"] in placemap.PLANS and m["title"] == hall.name and m["place_kind"] == "guild_hall"
    for mode in MODES:
        lay = m["layouts"][mode]
        assert len(lay["stations"]) >= 6 and lay["door"] and lay["you"] and lay["people"]
        for box in lay["stations"] + [lay["decor"], lay["door"]]:
            assert box[0] >= 0 and box[1] >= 0 and box[0] + box[2] <= lay["cols"] + 1e-9 and box[1] + box[3] <= lay["rows"] + 1e-9
        for i, a in enumerate(lay["stations"]):
            assert not any(_overlap(a, b) for b in lay["stations"][i + 1:]), "stations overlap"
    for kind in ("square", "gate", "outskirts"):
        locations.put(world, hero, hall.site, locations.first_place(world, world.sites[hall.site], kind))
        assert _map()["kind"] == "town"


def test_every_plan_is_clean_in_both_layouts():
    """Six stations, a decor tile and a door that sit inside the plan and never on one another; the people and the character stand in the clear."""
    for name, plan in placemap.PLANS.items():
        for mode in MODES:
            lay = plan[mode]
            boxes = lay["stations"] + [lay["decor"], lay["door"]]
            assert len(lay["stations"]) == 6, (name, mode)
            for i, a in enumerate(boxes):
                assert a[0] >= 0 and a[1] >= 0 and a[0] + a[2] <= lay["cols"] + 1e-9 and a[1] + a[3] <= lay["rows"] + 1e-9, (name, mode, a)
                assert not any(_overlap(a, b) for b in boxes[i + 1:]), (name, mode, a)
            for x, y in lay["people"] + [lay["you"]]:
                assert 0 < x < lay["cols"] and 0 < y < lay["rows"]
                assert not any(_overlap([x - .25, y - .25, .5, .5], b) for b in boxes), (name, mode, "someone stands on a tile", x, y)
            spots = lay["people"] + [lay["you"]]
            for i, a in enumerate(spots):
                assert all(abs(a[0] - b[0]) >= .6 or abs(a[1] - b[1]) >= .6 for b in spots[i + 1:]), (name, mode, "two people on one spot")


def test_a_place_has_a_door_out_to_the_square_with_its_walk(newcomer):
    world, content, hero = newcomer
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    out = _map()["exit"]
    square = locations.first_place(world, world.sites[hall.site], "square")
    assert out["to"] == {"type": "place", "id": square} and out["name"] == "Square" and out["beats"] > 0 and out["time"]["label"]
    assert out["beats"] == session.player_view(PLAYER)["location"]["trail"][2]["go"]["beats"]   # the same walk the trail's Back takes


def test_every_kind_of_place_has_an_inside_or_is_the_town_itself(newcomer):
    world, content, hero = newcomer
    for kind in content.places["kinds"]:
        assert kind in placemap.KINDS or kind in placemap.OUTDOORS, f"{kind} has no interior plan"
    for plan, mode_layouts in placemap.PLANS.items():
        for mode in MODES:
            lay = mode_layouts[mode]
            for box in lay["stations"]:
                assert box[2] > 0 and box[3] > 0


def test_a_trip_and_a_dungeon_have_no_map(newcomer):
    world, content, hero = newcomer
    site = next(s for s in world.sites.values() if s.kind == "dungeon")
    locations.put(world, hero, site.id, "")
    assert placemap.build(world, content, hero, {}, {}) is None
    locations.put(world, hero, next(s.id for s in world.sites.values() if s.kind == travel.SETTLEMENT), "")
    hero.trip = object()
    assert placemap.build(world, content, hero, {}, {}) is None
    hero.trip = None


def test_sub_labels_tell_same_kind_places_apart_and_never_repeat_the_kind():
    names = {"a": "The Fearkys Market", "b": "The Fearkys Exchange", "c": "Fearkys Tavern", "d": "The Zunda Tavern", "e": "The Last Inn of Fearkys"}
    got = placemap.subs(names)
    assert len(set(got.values())) == 5 and all(len(v) <= placemap.LINE_MAX["wide"] for v in got.values())
    assert placemap.subs({"a": "The Fearkys Market", "b": "The Fearkys Exchange"}, "Market") == {"a": "Fearkys", "b": "Exchange"}
    twins = placemap.subs({"a": "Old Stalls", "b": "Old Stalls"})   # the same name twice: a number is the last resort
    assert len(set(twins.values())) == 2
    assert placemap.subs({"a": "Fearkys Forge"}) == {"a": "Fearkys"}


def test_lines_break_at_a_space_and_never_overrun():
    assert placemap._lines("Anvil", 11) == ["Anvil"]
    assert placemap._lines("Hollow Tongs", 11) == ["Hollow", "Tongs"]
    for text in ("Hollow Tongs of Zunda Workshop Extended", "Supercalifragilistic", "A B"):
        assert all(len(line) <= 11 for line in placemap._lines(text, 11)) and len(placemap._lines(text, 11)) <= 2


# ---- Stations: the place's own services, then jobs, then anywhere-actions (placemap.slot_of; the menu carries it as "slot") -------------------------

def _slots_at(world, hero, kind):
    pl = next(p for p in world.places.values() if p.kind == kind and p.site == hero.site)
    locations.put(world, hero, pl.site, pl.id)
    by = {}
    for e in session.player_view(PLAYER)["menu"]:
        by.setdefault(e["slot"], set()).add(e["action"])
    return by


def test_every_menu_entry_has_a_slot_and_a_place_gets_its_own_services_first(newcomer):
    world, content, hero = newcomer
    hero.guild_card = "signed-on"
    for kind in ("smithy", "inn", "guild_hall", "workshop", "market", "temple", "square"):
        pl = next(p for p in world.places.values() if p.kind == kind and p.site == hero.site)
        locations.put(world, hero, pl.site, pl.id)
        menu = session.player_view(PLAYER)["menu"]
        assert menu and all(e["slot"] in ("service", "job", "general") for e in menu), kind
    smithy = _slots_at(world, hero, "smithy")
    assert "commission_enhance" in smithy["service"] and "work" in smithy["job"]
    assert "stow_piece" in smithy["general"] and "work" not in smithy["service"]
    inn = _slots_at(world, hero, "inn")
    assert {"ask_rumours", "sleep_at_inn"} <= inn["service"] and "log_off" in inn["service"]
    guild = _slots_at(world, hero, "guild_hall")
    assert {"read_notice_board", "sign_on_guild"} <= guild["service"] and "buy_field_guide" in guild["service"]
    assert "commission_enchant" in _slots_at(world, hero, "workshop")["service"]


def test_another_places_action_and_asking_someone_along_are_general_not_services(newcomer):
    world, content, hero = newcomer
    hero.guild_card = "signed-on"
    for kind in ("smithy", "inn", "guild_hall", "workshop"):
        slots = _slots_at(world, hero, kind)
        assert "ask_along" not in slots.get("service", set()) | slots.get("job", set()), kind
        for a in slots.get("service", set()):                       # a service is this place's own, or something the place offers wherever
            assert content.actions.get(a, {}).get("target") not in placemap.COMPANION_TARGETS, (kind, a)


def test_slot_of_reads_the_entry_and_the_actions_data_and_names_no_action():
    content = type("C", (), {"actions": {"ask": {"target": "companion_here"}, "pray": {}, "tidy": {}}})()
    f = placemap.slot_of
    assert f(content, {"action": "x", "group": "work", "where": "smithy"}, "smithy") == "job"
    assert f(content, {"action": "pray", "where": "temple"}, "temple") == "service"            # the entry's place is this place's kind
    assert f(content, {"action": "pray", "where": "temple"}, "inn") == "general"               # another place's action, shown for reference
    assert f(content, {"action": "tidy", "where": "here"}, "inn") == "service"                 # "here": offered by this place
    assert f(content, {"action": "ask", "where": "here"}, "inn") == "general"                  # a companion's action is not a place service
    assert f(content, {"action": "tidy", "where": "anywhere"}, "inn") == "general"
    assert not hasattr(placemap, "SERVICES"), "the split comes from the data, not a list of action names"


def test_the_slot_is_only_a_label_it_moves_no_digest(newcomer):
    world, content, hero = newcomer
    before = _snapshot(world)
    session.player_view(PLAYER)
    assert _snapshot(world) == before
