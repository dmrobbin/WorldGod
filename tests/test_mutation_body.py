"""The monster body view (M1): the Mutations window's slots with what each could take, the totals of the parts, and the evolve plan's body (the slots as they will be, with each pick marked
new, improved or replaced); and the page files that draw the figure."""
from pathlib import Path

import pytest

from worldgod import monster_player as mp, monsters, session

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "worldgod" / "player"
PLAYER = "p1"
CHICKEN = {"head": "hooked_beak", "torso": "thick_hide", "tail": "lashing_tail"}


def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


@pytest.fixture
def make(monkeypatch):
    """A player's monster put at a stage with parts already grown (every path's other needs waived: these tests are about the body, not the road to it)."""
    monkeypatch.setattr(monsters, "unmet", lambda *a, **k: [])

    def build(line, stage, held):
        session.start(ROOT / "content", "mutation-body-tests", "none")
        session._state["characters"].clear()
        world, content = session.current()
        session.create_character(PLAYER, {"name": "Bloop", "monster": "chick"}, starting_only=True)
        p = world.npcs[session._state["characters"][PLAYER]]
        p.monster_line, p.stage, p.level, p.biomass, p.stage_cycle = line, stage, 45, 60.0, -10 ** 6
        p.mutations, p.mutation_order = dict(held), list(held.values())
        return world, content, p
    yield build
    session._state["characters"].clear()


def test_each_slot_of_the_view_lists_what_it_could_grow_by_the_engines_own_rules(make):
    world, content, p = make("evil_chicken", "basilisk", CHICKEN)
    v = mp.mutations_view(world, content, p)
    assert v["category"] == "beast" and v["category_label"] == "Beast"
    by = {s["slot"]: s for s in v["slots"]}
    assert [r["id"] for r in by["torso"]["grows"]] == ["hardened_hide"] and by["torso"]["part"]["id"] == "thick_hide"   # the part improves in the slot that holds its base
    assert {"heavy_forelimbs", "wing_spread"} <= {r["id"] for r in by["forelimbs"]["options"]} and by["forelimbs"]["empty"]
    listed = [r for s in v["slots"] for key in ("grows", "options") for r in s[key]]
    assert all(r["tier"] <= v["tier_cap"] for r in listed)   # the stage's tier cap holds
    assert {r["id"] for r in listed} == set(monsters.part_options(content, p))   # nothing the pick screens would not offer, and nothing left out
    assert not any(content.mutations[r["id"]].get("family") == "slime" for r in listed)   # the line's pools hold
    assert not any(r["id"] == "hooked_beak" for r in listed)   # a part already held is not offered again
    assert set(listed[0]) >= {"id", "label", "tier", "text", "exclusive", "graft", "opens"}


def test_a_full_slot_offers_an_exclusive_part_as_a_replacement(make):
    world, content, p = make("evil_chicken", "chimera", CHICKEN)
    head = next(s for s in mp.mutations_view(world, content, p)["slots"] if s["slot"] == "head")
    horns = next(r for r in head["options"] if r["id"] == "goat_horns")
    assert horns["exclusive"] and head["part"]["id"] == "hooked_beak"   # the part held there is what it would replace


def test_the_totals_add_up_the_passive_parts_and_word_the_triggered_ones(make):
    world, content, p = make("evil_chicken", "basilisk", CHICKEN)
    totals = mp.part_totals(content, p)
    assert totals[:2] == ["+5% defence", "+4% basic attack damage"] and totals[2].startswith("On hit: 30% chance to make the target bleed")
    assert mp.mutations_view(world, content, p)["totals"] == totals[:2]   # the plate on the body shows only the summed numbers; the trigger stays in its slot's box
    assert mp.part_totals(content, p, False) == totals[:2]
    assert mp.part_totals(content, make("evil_chicken", "basilisk", {})[2]) == []


def test_the_plan_body_marks_each_pick_new_improved_or_replaced_and_changes_nothing(make):
    world, content, p = make("evil_chicken", "basilisk", CHICKEN)
    to = "evil_chicken/chimera"
    before = dict(p.mutations)
    empty = mp.evolution_plan(world, content, p, to, [])["body"]
    assert empty["category"] == "beast" and all(s["pick"] is None for s in empty["slots"]) and empty["grafts"] == []
    plan = mp.evolution_plan(world, content, p, to, ["goat_horns", "strong_haunches", "hardened_hide"])
    body = plan["body"]
    assert [s["slot"] for s in body["slots"]] == monsters.slots_of(content, p)
    by = {s["slot"]: s for s in body["slots"]}
    assert by["head"]["pick"]["kind"] == "swap" and by["head"]["part"]["id"] == "hooked_beak" and by["head"]["pick"]["id"] == "goat_horns"
    assert by["hindlimbs"]["pick"]["kind"] == "new" and by["hindlimbs"]["part"] is None and by["hindlimbs"]["empty"]
    assert by["torso"]["pick"]["kind"] == "up" and by["torso"]["part"]["id"] == "thick_hide"
    assert by["tail"]["pick"] is None and by["forelimbs"]["pick"] is None
    assert all(not s["opened"] for s in body["slots"])
    assert p.mutations == before   # a plan draws the body, it does not change it
    assert all(o["slot_key"] for o in plan["picks"])


def test_a_part_improved_in_the_same_evolution_keeps_the_mark_of_the_pick_before_it(make):
    world, content, p = make("evil_chicken", "basilisk", CHICKEN)
    plan = mp.evolution_plan(world, content, p, "evil_chicken/chimera", ["strong_haunches", "driving_haunches"])
    pick = next(s for s in plan["body"]["slots"] if s["slot"] == "hindlimbs")["pick"]
    assert pick["id"] == "driving_haunches" and pick["kind"] == "new"   # an empty slot that ends up with the better part is still a new part


def test_a_graft_pick_is_listed_apart_and_opens_a_slot_on_the_body(make):
    world, content, p = make("marrow_brood", "warrior", {})
    to = "marrow_brood/spitter"
    assert "twin_heads" in [o["id"] for o in mp.evolution_plan(world, content, p, to, [])["options"]]
    body = mp.evolution_plan(world, content, p, to, ["twin_heads"])["body"]
    assert body["category"] == "monstrosity" and [g["id"] for g in body["grafts"]] == ["twin_heads"] and body["grafts"][0]["opens"] == "Second head"
    second = next(s for s in body["slots"] if s["slot"] == "head_2")
    assert second["opened"] and second["empty"] and second["pick"] is None and second["label"] == "Second head"
    assert not any(s["pick"] for s in body["slots"])   # the graft is not a part of any slot


def test_the_plan_body_and_the_window_say_what_the_plate_shows(make):
    world, content, p = make("evil_chicken", "basilisk", CHICKEN)
    v = mp.mutations_view(world, content, p)
    assert v["rating"] == "C" and v["stage_label"] == "Basilisk" and v["category_label"] == "Beast" and v["totals"]
    body = mp.evolution_plan(world, content, p, "evil_chicken/chimera", ["goat_horns"])["body"]
    assert body["rating"] == "B" and body["name"] == "Chimera" and body["category_label"] == "Beast"   # the stage the monster becomes, not the one it is
    assert body["totals"] == mp.part_totals(content, mp._plan_walk(world, content, p, "evil_chicken/chimera", ["goat_horns"])["sim"], False)
    assert not any(t.startswith(("On hit", "When struck", "At the start")) for t in body["totals"])
    assert mp.evolution_plan(world, content, p, "evil_chicken/chimera", [])["body"]["totals"] != body["totals"]   # the picks change what the parts add up to


def test_the_window_and_the_evolve_screens_draw_the_one_frame_with_no_creature_drawn():
    mu, dp, css = _src("screen_mutations.js"), _src("screen_depths.js"), _src("player.css")
    assert "WG.bodyFigure = function" in mu and "data-bf-slot" in mu and "From your parts" in mu and "Would replace" in mu and "Grows into" in mu
    assert "Nothing yet" in mu and "bf-plate" in mu and "bf-rank" in mu and "BODY_ORDER" in mu and "Math.ceil(slots.length / 2)" in mu   # a plate between two columns, the slots in body order
    for gone in ("OUTLINES", "OUTLINE_OF", "<svg", "<path", "<ellipse", "layout(", "leader("):
        assert gone not in mu, gone   # no creature is drawn: every line of a body type would share the one outline
    for gone in (".bf-stage", ".bf-art", ".bf-fig", ".bf-lead", ".bf-dot", ".bf-eye", ".bf-totals"):
        assert gone not in css, gone
    assert "WG.bodyFigure({category: b.category, kindLabel: b.category_label, rank: b.rating, name: b.name, totals: b.totals, slots: b.slots, plan: true" in dp
    assert "Your body after evolving" in dp and "Evolve, losing" in dp and "Fills empty" in dp and "Now: " in dp and "Empty now" in dp
    assert "You lose ' + s.part.label" in dp and "grows in its place" in dp
    assert css.count("/* M1 begin") == 1 and "/* M1 end */" in css and css.index("/* M1 begin") > css.index("/* ===== 7.")
