"""Treasure chests (docs/CHEST_DESIGN.md): rolled from the extra gold, due when a party first goes in, opened when their room
is cleared, settled by the run's outcome, and the god goes into debt when it cannot pay the tax."""
from pathlib import Path

import pytest

from worldgod import chests, dungeon_ops, expedition
from worldgod.character import initialise
from worldgod.content import build_world, load_content
from worldgod.money import total_coin
from worldgod.power import total_power
from worldgod.tester import make_allies

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="chests-test"):
    world = build_world(content, seed)
    content.config["dungeons"]["build_interval"] = 10**6  # the god makes no dungeons of its own during these tests
    return world


def party_in(world, content, size=2, level=20):
    """Adventurers of the combat caste (a party can only be made of them), ranked high enough for these dungeons."""
    from worldgod.model import NPC
    members = []
    for k in range(size):
        p = NPC(id=f"chest-hero-{k}", name=f"Hero {k + 1}", faction="crown", region="capital", archetype="guard",
                protected=False, cls="fighter")
        initialise(p, content.classes["fighter"], world, content, level)
        p.rank = "A"
        world.npcs[p.id] = p
        members.append(p)
    return members


def ledgers_hold(world):
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)
    assert total_power(world) == pytest.approx(world.power_minted - world.power_burned)


def test_the_extra_gold_is_the_4x_rate_less_the_old_rate(content):
    old = content.config["dungeons"]["reference_treasure"]  # treasure_of(reference_spend) at the old rate
    spend = content.config["dungeons"]["reference_spend"]
    assert chests.extra_gold(content, spend) == pytest.approx(old * 3)


def test_chests_are_rolled_from_the_extra_gold_and_never_exceed_it(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    due = chests.come_due(world, content, dungeon, cycle=1)
    assert due["chests"] > 0
    assert due["coin"] <= dungeon.chest_budget + 1e-6
    placed = sum(1 for r in dungeon.rooms for c in r.chests if c["kind"] != "spell")
    assert placed == due["chests"]


def test_chests_come_due_once_when_a_party_first_goes_in(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    first = chests.come_due(world, content, dungeon, cycle=1)
    second = chests.come_due(world, content, dungeon, cycle=2)
    assert first["chests"] > 0 and second["chests"] == 0


def test_a_dungeon_nobody_enters_costs_the_god_no_chest_power(content):
    world = fresh(content)
    god = world.gods["dungeon_god"]
    before = god.power
    dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    assert god.power == pytest.approx(before - 30)  # only the spend; no chest tax until someone goes in
    ledgers_hold(world)


def test_a_god_in_debt_cannot_make_a_dungeon(content):
    world = fresh(content)
    world.gods["dungeon_god"].power = -5.0
    with pytest.raises(ValueError, match="in debt"):
        dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)


def test_a_god_that_cannot_pay_the_tax_goes_into_debt(content):
    world = fresh(content)
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
    world.gods["dungeon_god"].power = 0.0  # nothing left to pay the tax with
    due = chests.come_due(world, content, dungeon, cycle=1)
    assert due["debt"] > 0
    assert chests.in_debt(world, "dungeon_god")


def test_a_run_settles_its_chests_by_outcome_and_keeps_the_ledgers(content):
    import random
    for seed in range(1, 7):
        world = fresh(content, seed=f"chest-run-{seed}")
        dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "s", created=0)
        allies = party_in(world, content)
        party = expedition.form_party(world, content, [a.id for a in allies])
        record = expedition.run(world, content, dungeon, party, random.Random(seed), cycle=2)
        due = record.get("chests", 0)
        left = sum(1 for r in dungeon.rooms for c in r.chests if c["kind"] != "spell")  # a spell book or scroll is left where it lies by a party with no player in it
        if record["outcome"] == "cleared":
            assert left == 0  # every room was cleared, so every chest was opened and settled
        elif record["outcome"] == "wiped":
            assert left == due  # the chests the run opened went back to their rooms
        ledgers_hold(world)


# ---- the even draw (T41, docs/CHEST_DESIGN.md decisions 4 and 5) -----------------------------------------------------------------------------

import collections
import random
from types import SimpleNamespace

SPEND = {"F": (3, 29), "E": (30, 62), "D": (63, 110), "C": (111, 190), "B": (191, 290), "A": (291, 450)}   # what a dungeon of the rank burns on its treasure, as real ones do (the budgets are 4x what the old rate paid)


def _type_of(content, chest):
    if chest["kind"] != "item":
        return chest["kind"]
    return {"weapon": "weapon", "armor": "armour", "focus": "focus", "trinket": "trinket"}[content.config["gear"]["categories"][chest["item"]["category"]]["kind"]]


def _rolled(content, rank, n=300):
    low, high = SPEND[rank]
    out = []
    for i in range(n):
        r = random.Random(f"{rank}-{i}")
        rooms = [SimpleNamespace(kind="start")] + [SimpleNamespace(kind="room")] * r.randint(4, 8)
        dungeon = SimpleNamespace(chest_budget=chests.extra_gold(content, r.uniform(low, high)), rank=rank, rooms=rooms)
        out.append((dungeon, chests.roll(content, dungeon, random.Random(f"{rank}-roll-{i}"))))
    return out


@pytest.mark.parametrize("rank", ["F", "E", "D", "C", "B", "A"])
def test_chests_are_diverse_over_many_dungeons(content, rank):
    rolled = _rolled(content, rank)
    every = [c for _, cs in rolled for c in cs]
    items = collections.Counter((c["item"]["material"], c["item"]["category"], c["item"]["grade"], c["item"]["enhancement"]) for c in every if c["kind"] == "item")
    assert max(items.values()) / len(every) <= 0.10, items.most_common(3)          # no single piece dominates (it was one piece in 70 to 99 chests of 100)
    types = collections.Counter(_type_of(content, c) for c in every if not c["epic"])      # an epic is the top of any type, so it can add one the rank has no pool for
    wanted = {"gold", "supplies"} | set(chests.gear_pool(content, rank))                       # every type the rank can fill
    assert set(types) == wanted and all(types[t] / len(every) >= 0.10 for t in wanted), types
    pool = {category for kind in chests.gear_pool(content, rank).values() for category in kind}
    assert pool <= {c["item"]["category"] for c in every if c["kind"] == "item"}      # every category the rank can make turns up
    assert {c["item"]["grade"] for c in every if c["kind"] == "item" and not c["epic"]} == {rank}
    cap = chests.enhancement_cap(content, rank)
    assert max(c["item"]["enhancement"] for c in every if c["kind"] == "item" and not c["epic"]) == cap
    assert all(abs(sum(c["value"] for c in cs) - d.chest_budget) <= 1.0 for d, cs in rolled), "a dungeon pays out its budget"
    assert all(len(cs) <= len(d.rooms) - 1 for d, cs in rolled)                     # one chest to a room that can hold one


def test_a_chest_roll_is_the_same_for_the_same_seed(content):
    a = [cs for _, cs in _rolled(content, "F", 20)]
    b = [cs for _, cs in _rolled(content, "F", 20)]
    assert a == b


def test_a_gear_chest_draws_from_what_the_rank_can_make_and_a_supplies_chest_is_priced_at_the_market(content):
    from worldgod import counter, gear, potions
    for rank in "FEDCBA":
        pool = chests.gear_pool(content, rank)
        for kind, categories in pool.items():
            for category, materials in categories.items():
                for material in materials:
                    below = "FEDCBA"["FEDCBA".index(rank) - 1] if rank != "F" else "F"                  # the rank's own tier and the tier below
                    assert content.config["gear"]["materials"][material]["tier"] in (rank, below) and gear.can_make(content, material, category)
    options = {o["item"]: o for o in chests.supply_options(content, "F")}
    assert options["healing_potion"]["unit"] == potions.price(content) and options["camp_kit"]["unit"] == counter.camp_kit_price(content) and options["brood_essence_F"]["unit"] == 50.0
    drawn = [c for _, cs in _rolled(content, "F", 60) for c in cs if c["kind"] == "supplies"]
    assert drawn and all(c["value"] == pytest.approx(c["supply"]["count"] * {o["item"]: o["unit"] for o in chests.supply_options(content, "F")}[c["supply"]["item"]]) for c in drawn)
    assert all(1 <= c["supply"]["count"] <= (3 if c["supply"]["item"] == "healing_potion" else 1) for c in drawn)


def test_an_epic_is_at_most_one_to_a_dungeon_the_top_of_a_type_and_varies(content):
    from worldgod import gear
    random_rolls = [cs for _, cs in _rolled(content, "D", 300)]
    epics = [[c for c in cs if c["epic"]] for cs in random_rolls]
    assert max(len(e) for e in epics) == 1 and 0.04 <= sum(1 for e in epics if e) / len(epics) <= 0.14      # rolled once for the dungeon, at the rank's 8 percent
    pieces = [e[0]["item"] for e in epics if e and e[0]["kind"] == "item"]
    assert len({(p["category"], p["material"]) for p in pieces}) > 3, "the epic piece varies"
    for p in pieces:
        assert p["grade"] == "A" and p["enhancement"] > chests.enhancement_cap(content, "D")
        best = max(((gear.GRADES.index(str(m.get("tier", "F"))), m.get(content.config["gear"]["categories"][p["category"]]["kind"], 0), n) for n, m in content.config["gear"]["materials"].items()
                    if m.get(content.config["gear"]["categories"][p["category"]]["kind"], 0) > 0 and not m.get("drop") and not m.get("relic") and gear.can_make(content, n, p["category"])))[2]
        assert p["material"] == best, p                                                     # the top material that can make the category


def test_an_epic_that_does_not_fit_is_tried_one_enhancement_lower_then_skipped(content):
    import random
    full = chests.epic_piece(content, "weapon", "D", random.Random(3), 1e9)
    assert full["item"]["enhancement"] == content.config["gear"]["enhancement"]["max"]
    lower = chests.epic_piece(content, "weapon", "D", random.Random(3), full["value"] - 0.01)
    assert lower is None or lower["item"]["enhancement"] < full["item"]["enhancement"]
    assert chests.epic_piece(content, "weapon", "D", random.Random(3), 0.5) is None


def test_the_pool_is_the_ranks_tier_and_the_tier_below(content):
    tiers = lambda rank: {content.config["gear"]["materials"][m]["tier"] for kinds in chests.gear_pool(content, rank).values() for ms in kinds.values() for m in ms}
    assert tiers("F") == {"F"} and tiers("D") == {"D", "E"} and tiers("C") == {"C", "D"} and tiers("A") == {"A", "B"}
    assert {"weapon", "armour"} <= set(chests.gear_pool(content, "C")), "C chests hold weapons and armour now (from D materials)"
