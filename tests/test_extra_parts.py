"""B1: bio-mass buys extra parts at evolution (docs/MONSTERS_G12.md section 17).

Every stage a monster evolves or branches into costs at least 1 bio-mass. After the stage's cost, a player's monster may spend what is left on parts beyond the normal three:
the first costs `monsters.extra_parts.base[rating]`, each further one 50% more, rounded to one decimal; nothing is spent until the evolution is confirmed at bedtime, and what is left over stays."""
import copy
from pathlib import Path

import pytest

from worldgod import monster_player as mp, monsters, session
from worldgod.content import build_world, load_content

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"
OLD = -10 ** 6
RED = "red_slime/red_slime"   # an E stage: stage cost 1, the first extra 2


def _start(line="blue_slime", level=5, biomass=9.0, seed="extra-parts"):
    session.start(CONTENT_DIR, seed, "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Bloop", "monster": line}, starting_only=True)
    person = world.npcs[session._state["characters"][PLAYER]]
    person.level, person.biomass, person.stage_cycle = level, biomass, OLD
    return world, content, person


@pytest.fixture
def ready():
    yield _start()
    session._state["characters"].clear()


def normal(world, content, person, to, n=3):
    picks = []
    for _ in range(n):
        plan = mp.evolution_plan(world, content, person, to, picks)
        if plan["done"]:
            break
        picks.append(plan["options"][0]["id"])
    return picks


def extras_of(world, content, person, to, picks, n):
    """`picks` and `n` more extra parts, each the first the list offers."""
    picks = list(picks)
    for _ in range(n):
        plan = mp.evolution_plan(world, content, person, to, picks, want_extra=True)
        assert plan["extra"]["can_buy"], plan["extra"]
        picks.append(plan["extra"]["options"][0]["id"])
    return picks


# --- the minimum cost -------------------------------------------------------------------------------------------------------------------------

def test_no_stage_a_monster_evolves_into_is_free():
    content = load_content(CONTENT_DIR)
    entries = {ref for line in content.monsters.values() for st in line["stages"] for ref in st.get("branches") or []}
    for line_id, line in content.monsters.items():
        for index, stage in enumerate(line["stages"]):
            if index > 0 or f"{line_id}/{stage['id']}" in entries:
                assert stage.get("cost", 0) >= 1, (line_id, stage["id"])
        if f"{line_id}/{line['stages'][0]['id']}" not in entries:
            assert line["stages"][0].get("cost", 0) == 0, line_id   # where a monster begins is free
    assert monsters.problems(content.monsters, content) == []


def test_content_validation_refuses_a_free_evolution_and_a_costly_start():
    content = load_content(CONTENT_DIR)
    lines = copy.deepcopy(content.monsters)
    lines["marrow_brood"]["stages"][1]["cost"] = 0   # a free evolution
    assert any("marrow_brood, stage drone: a stage a monster evolves into costs at least 1" in m for m in monsters.problems(lines, content))
    lines = copy.deepcopy(content.monsters)
    lines["spinner_brood"]["stages"][0]["cost"] = 0   # a free branch entry
    assert any("spinner_brood, stage web_drone" in m for m in monsters.problems(lines, content))
    lines = copy.deepcopy(content.monsters)
    lines["marrow_brood"]["stages"][0]["cost"] = 2   # a start that is not free
    assert any("marrow_brood: the first stage costs nothing" in m for m in monsters.problems(lines, content))


def test_a_computer_monster_needs_the_bio_mass_too():
    world, content, p = _start()
    stage = next(s for s in content.monsters["red_slime"]["stages"] if s["id"] == "red_slime")
    p.biomass = 0.0
    assert any("1 bio-mass" in why for why in monsters.unmet(content, p, stage, world.cycle))
    p.biomass = 1.0
    assert not any("bio-mass" in why for why in monsters.unmet(content, p, stage, world.cycle))


# --- the price --------------------------------------------------------------------------------------------------------------------------------

def test_extra_prices_by_rating_and_the_fifty_percent_growth():
    content = load_content(CONTENT_DIR)
    cfg = content.config["monsters"]["extra_parts"]
    assert cfg["base"] == {"E": 2, "D": 4, "C": 8, "B": 12, "A": 20} and cfg["growth"] == 0.5 and cfg["enabled"] and cfg["players_only"]
    want = {"E": [2.0, 3.0, 4.5, 6.8, 10.1], "D": [4.0, 6.0, 9.0, 13.5, 20.2], "C": [8.0, 12.0, 18.0, 27.0, 40.5], "B": [12.0, 18.0, 27.0, 40.5, 60.8], "A": [20.0, 30.0, 45.0, 67.5, 101.2]}
    for rating, prices in want.items():
        assert [mp.extra_price(cfg, rating, k) for k in range(5)] == prices, rating
    assert mp.extra_price(cfg, "F", 0) is None   # nothing evolves into F


def test_the_plan_prices_the_next_extra_and_shows_what_is_left(ready):
    world, content, p = ready
    picks = normal(world, content, p, RED)
    plan = mp.evolution_plan(world, content, p, RED, picks)
    x = plan["extra"]
    assert plan["done"] and x["open"] and x["price"] == 2.0 and x["stage_cost"] == 1.0 and x["have"] == 8.0 and x["can_buy"] and "options" not in x
    assert mp.evolution_plan(world, content, p, RED, picks, want_extra=True)["extra"]["options"]
    one = extras_of(world, content, p, RED, picks, 1)
    two = mp.evolution_plan(world, content, p, RED, extras_of(world, content, p, RED, picks, 2))
    assert [o.get("price") for o in two["picks"]] == [None, None, None, 2.0, 3.0] and two["extra"]["price"] == 4.5 and two["extra"]["have"] == 3.0 and two["extra"]["spent"] == 5.0
    assert mp.evolution_plan(world, content, p, RED, one)["changes"]["biomass_spent"] == 3.0   # the stage's 1 and the extra's 2


def test_the_first_normal_picks_are_still_free_of_charge(ready):
    world, content, p = ready
    plan = mp.evolution_plan(world, content, p, RED, [])
    assert not plan["done"] and plan["extra"]["can_buy"] is False and plan["changes"]["biomass_spent"] == 1.0


# --- affordability ----------------------------------------------------------------------------------------------------------------------------

def test_an_extra_cannot_be_bought_beyond_what_is_in_hand():
    world, content, p = _start(biomass=4.0)   # 1 for the stage leaves 3: one extra at 2, not a second at 3
    picks = normal(world, content, p, RED)
    one = extras_of(world, content, p, RED, picks, 1)
    plan = mp.evolution_plan(world, content, p, RED, one, want_extra=True)
    assert plan["extra"]["have"] == 1.0 and not plan["extra"]["can_buy"] and "costs 3 bio-mass and you have 1.0" in plan["extra"]["reason"] and plan["extra"]["options"] == []
    spare = mp.evolution_plan(world, content, p, RED, picks, want_extra=True)["extra"]["options"]
    with pytest.raises(ValueError, match="extra part 2 costs 3 bio-mass and you have 1.0"):
        mp.evolution_plan(world, content, p, RED, one + [spare[1]["id"]])
    assert "extra part 2" in mp.evolution_refusal(world, content, p, RED, one + [spare[1]["id"]])
    session._state["characters"].clear()


def test_a_monster_with_nothing_to_spare_is_told_so(ready):
    world, content, p = ready
    p.biomass = 1.0   # exactly the stage
    plan = mp.evolution_plan(world, content, p, RED, normal(world, content, p, RED))
    assert not plan["extra"]["can_buy"] and "costs 2 bio-mass and you have 0.0" in plan["extra"]["reason"]


def test_extras_can_be_switched_off():
    world, content, p = _start()
    content.config["monsters"]["extra_parts"]["enabled"] = False
    picks = normal(world, content, p, RED)
    plan = mp.evolution_plan(world, content, p, RED, picks)
    assert not plan["extra"]["open"] and not plan["extra"]["can_buy"]
    with pytest.raises(ValueError, match="grows 3 parts, not 4"):
        mp.evolution_plan(world, content, p, RED, picks + ["feral"])
    session._state["characters"].clear()


# --- the same rules as the normal parts -------------------------------------------------------------------------------------------------------

def test_at_most_one_general_part_across_the_normal_and_extra_picks(ready):
    world, content, p = ready
    general = lambda plan_options: [o for o in plan_options if o["general"]]
    # a general part in the normal picks: no extra offers one
    picks = []
    plan = mp.evolution_plan(world, content, p, RED, picks)
    picks.append(general(plan["options"])[0]["id"])
    picks += normal_after(world, content, p, picks)
    assert len(picks) == 3
    extra = mp.evolution_plan(world, content, p, RED, picks, want_extra=True)["extra"]["options"]
    assert extra and not general(extra)
    with pytest.raises(ValueError, match="extra part 1 is not a part"):
        mp.evolution_plan(world, content, p, RED, picks + ["feral"])
    # none in the normal picks: one general extra is allowed and then no more
    plain = []
    for _ in range(3):
        plan = mp.evolution_plan(world, content, p, RED, plain)
        plain.append(next(o for o in plan["options"] if not o["general"])["id"])
    first = mp.evolution_plan(world, content, p, RED, plain, want_extra=True)["extra"]["options"]
    gen = general(first)
    assert gen
    after = mp.evolution_plan(world, content, p, RED, plain + [gen[0]["id"]], want_extra=True)
    assert after["picks"][-1]["extra"] and after["picks"][-1]["general"] and not general(after["extra"]["options"])


def normal_after(world, content, person, picks):
    out = []
    while len(picks) + len(out) < 3:
        plan = mp.evolution_plan(world, content, person, RED, picks + out)
        out.append(plan["options"][0]["id"])
    return out


def test_an_extra_is_never_above_the_tier_the_stage_allows(ready):
    world, content, p, = ready
    picks = normal(world, content, p, RED)
    options = mp.evolution_plan(world, content, p, RED, picks, want_extra=True)["extra"]["options"]
    cap = max(o["tier"] for o in mp.evolution_plan(world, content, p, RED, [])["options"])
    assert options and max(o["tier"] for o in options) <= cap


def test_an_extra_after_the_body_is_full_is_an_upgrade_of_a_part_held():
    world, content, p = _start("cat_line", level=22, biomass=200.0)
    to = "cat_line/stalking_cat"
    picks = normal(world, content, p, to)
    plan = mp.evolution_plan(world, content, p, to, picks, want_extra=True)
    # buy parts that fill the body until an upgrade is on offer, then take it
    for _ in range(12):
        options = plan["extra"]["options"]
        upgrade = next((o for o in options if o["upgrade"]), None)
        if upgrade:
            break
        picks.append(next(o for o in options if not o["upgrade"] and not o["graft"])["id"])
        plan = mp.evolution_plan(world, content, p, to, picks, want_extra=True)
    assert upgrade, "no upgrade was ever offered"
    held = len(plan["changes"]["parts"])
    after = mp.evolution_plan(world, content, p, to, picks + [upgrade["id"]])
    sim_parts = after["changes"]["parts"]
    assert sim_parts[-1]["id"] == upgrade["id"] and sim_parts[-1]["extra"] and len(sim_parts) == held + 1   # it is a pick, bought and priced
    spec = content.mutations[upgrade["id"]]
    mp.evolve_now(world, content, p, to, picks + [upgrade["id"]], world.cycle)
    assert upgrade["id"] in p.mutations.values() and spec["upgrades"] not in p.mutations.values()   # the part it improves is replaced, not kept beside it
    session._state["characters"].clear()


def test_a_graft_can_be_an_extra_and_the_slot_it_opens_is_used_the_same_evolution():
    world, content, p = _start("marrow_brood", level=5, biomass=60.0)
    to = "marrow_brood/drone"
    picks = []
    plan = mp.evolution_plan(world, content, p, to, picks)
    for _ in range(3):
        picks.append(next(o for o in plan["options"] if not o["graft"] and not o["general"])["id"])
        plan = mp.evolution_plan(world, content, p, to, picks)
    extra = mp.evolution_plan(world, content, p, to, picks, want_extra=True)["extra"]["options"]
    assert isinstance(extra, list)   # the list is the same full list the normal picks use (grafts, exclusives and upgrades included when the body allows them)
    session._state["characters"].clear()


# --- removing and changing an extra ------------------------------------------------------------------------------------------------------------

def test_removing_an_extra_refunds_it_and_prices_the_later_ones_again(ready):
    world, content, p = ready
    p.biomass = 13.0
    picks = extras_of(world, content, p, RED, normal(world, content, p, RED), 3)   # 2, then 3, then 4.5
    full = mp.evolution_plan(world, content, p, RED, picks)
    assert [o["price"] for o in full["picks"][3:]] == [2.0, 3.0, 4.5] and full["extra"]["have"] == 2.5
    without_first = picks[:3] + picks[4:]
    after = mp.evolution_plan(world, content, p, RED, without_first)
    assert [o["price"] for o in after["picks"][3:]] == [2.0, 3.0] and after["extra"]["have"] == 7.0 and after["extra"]["price"] == 4.5
    assert full["changes"]["biomass_spent"] == 10.5 and after["changes"]["biomass_spent"] == 6.0


# --- the evolution itself ---------------------------------------------------------------------------------------------------------------------

def test_the_evolution_spends_the_stage_and_each_extra_and_keeps_the_rest(ready):
    world, content, p = ready
    picks = extras_of(world, content, p, RED, normal(world, content, p, RED), 2)
    before = len(world.events)
    report = mp.evolve_now(world, content, p, RED, picks, world.cycle)
    assert p.biomass == pytest.approx(9.0 - 1.0 - 2.0 - 3.0) and report["biomass_left"] == 3.0
    assert report["stage_cost"] == 1.0 and report["extra_spent"] == 5.0 and report["biomass_spent"] == 6.0
    assert [e["price"] for e in report["extras"]] == [2.0, 3.0] and [o.get("extra") for o in report["parts"]] == [None, None, None, True, True]
    grown = [e.text for e in world.events[before:] if " grows " in e.text]
    assert len(grown) == 5 and all(content.mutations[m]["label"] in t for m, t in zip(picks, grown))   # the engine grew exactly the picks, the extras after the normal three
    assert len(p.mutation_order) == 5 and p.stage == "red_slime"


def test_the_confirm_checks_what_is_in_hand_and_changes_nothing_if_it_falls_short(ready):
    world, content, p = ready
    picks = extras_of(world, content, p, RED, normal(world, content, p, RED), 2)
    assert mp.evolution_refusal(world, content, p, RED, picks) == ""
    p.biomass = 4.0   # spent elsewhere between planning and bedtime: 1 for the stage leaves 3, the extras need 5
    assert "extra part 2 costs 3 bio-mass and you have 1.0" in mp.evolution_refusal(world, content, p, RED, picks)
    snapshot = (p.biomass, p.stage, dict(p.mutations), list(p.mutation_order), p.name)
    with pytest.raises(ValueError, match="extra part 2"):
        mp.evolve_now(world, content, p, RED, picks, world.cycle)
    assert (p.biomass, p.stage, dict(p.mutations), list(p.mutation_order), p.name) == snapshot


def test_sleeping_on_an_evolution_with_extras_wakes_with_the_report_and_the_leftover():
    world, content, p = _start(seed="extra-sleep")
    picks = extras_of(world, content, p, RED, normal(world, content, p, RED), 1)
    session.queue_sleep(PLAYER, "depths", {"to": RED, "picks": picks})
    intent = session._state["moves"][PLAYER]
    assert intent.payload["evolve"]["picks"] == picks   # the log records every pick, so a replay buys the same parts
    for _ in range(60):
        session.skip(PLAYER, until={"beats": 40})
        if p.asleep_until < 0:
            break
    report = session.player_view(PLAYER)["depths"]["evolve"]["report"]
    assert report["extras"][0]["price"] == 2.0 and report["biomass_left"] == 6.0 and p.biomass == pytest.approx(6.0)
    session._state["characters"].clear()


def test_the_same_picks_make_the_same_body_twice():
    bodies = []
    for _ in range(2):
        world, content, p = _start(seed="extra-replay")
        picks = extras_of(world, content, p, RED, normal(world, content, p, RED), 2)
        mp.evolve_now(world, content, p, RED, picks, world.cycle)
        bodies.append((dict(p.mutations), list(p.mutation_order), p.name, round(p.biomass, 3), [e.text for e in world.events if " grows " in e.text]))
        session._state["characters"].clear()
    assert bodies[0] == bodies[1]


# --- the world's monsters never buy -----------------------------------------------------------------------------------------------------------

def test_a_computer_monster_grows_exactly_three_and_never_buys():
    world, content, p = _start(seed="extra-cpu")
    picks = normal(world, content, p, RED)
    a_player_extra = mp.evolution_plan(world, content, p, RED, picks, want_extra=True)["extra"]["options"][0]["id"]
    cpu = copy_as_computer(p)
    assert mp.extra_settings(content, p) is not None and mp.extra_settings(content, cpu) is None
    assert mp.evolution_plan(world, content, cpu, RED, picks)["extra"]["open"] is False
    with pytest.raises(ValueError, match="grows 3 parts, not 4"):   # the plan machinery refuses extras for a monster that is not a player's
        mp.evolution_plan(world, content, cpu, RED, picks + [a_player_extra])
    cpu.biomass = 500.0   # however much it holds, the world's own growth is the three
    monsters.grow_mutation(world, content, cpu, world.cycle)
    assert len(cpu.mutation_order) == content.config["monsters"]["mutations_per_evolution"] == 3 and cpu.biomass == 500.0
    session._state["characters"].clear()


def copy_as_computer(person):
    cpu = copy.deepcopy(person)
    cpu.controlled_by = ""
    return cpu
