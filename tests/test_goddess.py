from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.goddess import assess, diminish, favour_bonus
from worldgod.succession import resolve_deaths

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content):
    world = build_world(content, "goddess-test")
    for g in world.goddesses.values():
        g.power = 0  # each test sets the power it needs
    return world


def last_goddess(world, goddess_id):
    return [r for r in world.goddess_log if r.goddess == goddess_id][-1]


def test_gain_diminishes_once_past_the_knee(content):
    world = fresh(content)
    knee = content.config["goddesses"]["knee"]
    assert diminish(knee, knee) == 1.0
    assert diminish(knee * 2, knee) == pytest.approx(0.5)
    world.pressure.score = -100          # no realm support: base gain only
    world.goddesses["order"].power = 10
    assess(world, content, 1)
    small = last_goddess(world, "order").gained
    world.goddesses["order"].power = 120
    assess(world, content, 2)
    big = last_goddess(world, "order").gained
    assert big < small


def test_goddess_gains_base_power_and_temple_income_regardless_of_the_realm(content):
    world = fresh(content)
    cfg = content.config["goddesses"]
    world.pressure.score = -100          # the realm does not feed her; only her temples and base do
    world.goddesses["order"].power = 10
    assess(world, content, 1)
    temples = sum(t.condition / 100 for t in world.temples.values() if t.goddess == "order")
    assert last_goddess(world, "order").gained == pytest.approx(cfg["base_gain"] + cfg["temple_yield"] * temples)


def test_goddess_waits_when_the_realm_is_not_dire_even_if_rich(content):
    world = fresh(content)
    world.goddesses["order"].power = 500
    world.pressure.score = 10            # comfortably on her side
    assess(world, content, 1)
    record = last_goddess(world, "order")
    assert record.action in ("waits", "proxies") and not record.dire
    assert all(c.tier == "minor" for c in world.champions if c.goddess_id == "order"), "only proxies, never big buffs"


def test_goddess_empowers_the_strongest_tier_she_can_afford_when_dire(content):
    world = fresh(content)
    world.goddesses["order"].power = 100
    world.pressure.score = -60           # share of order is 20, below the dire line
    assess(world, content, 1)
    blessings = [c for c in world.champions if c.goddess_id == "order"]
    assert blessings, "a dire realm should bring a blessing"
    assert blessings[0].tier == "avatar"  # 100 can afford the strongest tier first


def test_she_holds_at_most_max_active_blessings(content):
    world = fresh(content)
    cfg = content.config["goddesses"]
    world.goddesses["order"].power = 1000
    world.pressure.score = -60
    for n in range(1, 6):
        assess(world, content, n)
    assert len([c for c in world.champions if c.goddess_id == "order"]) <= cfg["max_active"]


def test_dire_but_too_poor_waits_and_says_why(content):
    world = fresh(content)
    world.goddesses["order"].power = 1
    world.pressure.score = -60
    assess(world, content, 1)
    record = last_goddess(world, "order")
    assert record.action == "waits" and record.dire
    assert "needs at least" in record.detail
    assert not [c for c in world.champions if c.goddess_id == "order"]


def test_blessing_lasts_until_the_champion_dies_and_returns_part_of_its_cost(content):
    world = fresh(content)
    cfg = content.config["goddesses"]
    world.goddesses["order"].power = 100
    world.pressure.score = -60
    assess(world, content, 1)
    champ = next(c for c in world.champions if c.goddess_id == "order")
    for n in range(2, 30):               # the blessing does not expire with time
        world.pressure.score = 0         # keep the realm quiet so she doesn't spend again
        assess(world, content, n)
    assert champ in world.champions
    before = world.goddesses["order"].power
    world.npcs[champ.npc_id].power = 0   # the champion falls
    resolve_deaths(world, content, 30)
    assert champ not in world.champions
    assert world.goddesses["order"].power == pytest.approx(before + champ.cost * cfg["death_refund"])


def test_a_goddess_never_changes_the_realm_directly(content):
    world = fresh(content)
    world.goddesses["order"].power = 500
    world.pressure.score = -60
    before = world.pressure.score
    assess(world, content, 1)
    assert world.pressure.score == before


def test_champions_are_chosen_from_people_with_enough_affinity(content):
    world = fresh(content)
    world.goddesses["order"].power = 100
    world.pressure.score = -60
    assess(world, content, 1)
    for c in world.champions:
        if c.goddess_id == "order":
            assert world.npcs[c.npc_id].order_affinity >= 50


def test_chaos_goddess_empowers_an_enemy_of_the_order_pushing_empire(content):
    from worldgod.relations import shift_relation
    world = fresh(content)
    world.goddesses["chaos"].power = 200
    world.pressure.score = 50            # order is pushed high: dire for the chaos goddess
    shift_relation(world, "brood", "iron", -60, "test hostility", cycle=0)
    assess(world, content, 1)
    blessed = {world.npcs[c.npc_id].faction for c in world.champions if c.goddess_id == "chaos"}
    assert "iron" not in blessed, "she must never empower the faction she is answering"
    assert "brood" in blessed, "the brood, hostile and bordering the empire, should be empowered"


def test_favour_costs_upkeep_and_boosts_its_faction(content):
    from worldgod.goddess import bond
    world = fresh(content)
    world.goddesses["order"].power = 50
    world.pressure.score = 30            # she has a side, but the realm is not dire
    assess(world, content, 1)
    favoured = world.goddesses["order"].favoured
    assert favoured and world.factions[favoured[0]].desired_score > 0
    member = world.members(favoured[0])[0]
    expected = content.config["goddesses"]["favour_bonus"] * bond(world, "order", favoured[0])
    assert favour_bonus(world, content, member) == pytest.approx(expected)
    assess(world, content, 2)
    assert favoured[0] in world.goddesses["order"].favoured   # kept, while she can pay


def test_she_may_favour_as_many_factions_as_she_likes(content):
    world = fresh(content)
    world.goddesses["order"].power = 2000
    world.pressure.score = 30
    for n in range(1, 12):
        assess(world, content, n)
    favoured = world.goddesses["order"].favoured
    assert favoured == ["crown"]  # the Crown is the only order faction in the two-faction realm
    assert len(set(favoured)) == len(favoured)
