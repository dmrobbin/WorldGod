from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.factions import choose_focus
from worldgod.population import faction_capacity, faction_population, grow, new_commoner, region_population
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["location"]["rules"]["cpu"] = {}  # these tests are about the recruiting's own rules, with people placed by region; where a CPU must stand to do it is tests/test_cpu_scope_kinds.py
    return c


def fresh(content, seed="population-test"):
    return build_world(content, seed)


def test_the_land_starts_with_its_commoners(content):
    world = fresh(content)
    commoners = [n for n in world.npcs.values() if n.id.startswith("commoner-capital-0-")]
    made = sum(1 for n in world.npcs.values() if n.region == "capital" and n.id.startswith(("master-", "enchanter-")))  # each master the services needed took a villager's place (retirees.seed_services)
    assert made and len(commoners) == content.world["regions"]["capital"]["commoners"] - made
    assert all(n.faction is None and n.cls == "villager" for n in commoners)


def test_people_are_born_where_there_is_room(content):
    world = fresh(content)
    content.config["population"]["birth_rate"] = 1.0
    before = region_population(world, "capital")
    grow(world, content, 1)
    assert region_population(world, "capital") > before


def test_a_full_land_has_no_births(content):
    world = fresh(content)
    content.config["population"]["birth_rate"] = 1.0
    region = world.regions["marrow"]
    region.capacity = region_population(world, "marrow")
    before = region_population(world, "marrow")
    grow(world, content, 1)
    assert region_population(world, "marrow") == before


def test_commoners_do_not_count_toward_faction_power(content):
    world = fresh(content)
    before = world.faction_power("crown")
    new_commoner(world, content, "capital", 1, 0, level=5)
    assert world.faction_power("crown") == before


def test_recruitment_takes_a_commoner_from_the_factions_own_land(content):
    from standins import stand_in
    world = fresh(content)
    world.factions["crown"].treasury = 10000  # the realm must be able to pay the payroll of another man (payroll_cover)
    edda = world.npcs["edda"]
    commoner = next(n for n in world.npcs.values() if n.region == "capital" and n.faction is None)
    action = content.actions["recruit_commoner"]
    assert requirements_met(action, edda, world, commoner.id) is not None  # a sentinel is a soldier, not an officer (militia.py): she does not draft
    edda.role = "leader"
    world.settings["militia"]["base_share"] = 0.9  # and a leader drafts where the garrison is under its target (tests/test_militia.py)
    world.settings["militia"]["max_share"] = 0.9
    assert requirements_met(action, edda, world, commoner.id) is None
    rival = stand_in(world, content, "rival-lead", "sentinel", "brood", "capital", level=20)  # a faction the capital is not its own
    rival.wealth = 10
    assert requirements_met(action, rival, world, commoner.id) == "this land is not yours to recruit from"


def test_a_recruit_joins_the_faction_as_militia(content):
    from worldgod.rules import apply_effects
    import random
    content.config["charisma"]["recruit_chance"] = 1.0  # a sure recruit: the chance itself is tested elsewhere
    world = fresh(content)
    commoner = next(n for n in world.npcs.values() if n.region == "capital" and n.faction is None)
    apply_effects(content.actions["recruit_commoner"], world.npcs["edda"], commoner.id, world, random.Random(0))
    assert commoner.faction == "crown" and commoner.cls == "pikeman"


def test_a_ruler_short_of_people_focuses_on_recruiting(content):
    world = fresh(content)
    from worldgod.gear import make_item
    world.regions["capital"].stock.update({"grain": 10000})  # fed
    for _ in range(2):  # armed: a few weapons lie about the realm for the Crown to take up
        make_item(world, "capital", "weapon", "iron", "D")
    for region in world.regions.values():
        if region.owner == "crown":
            region.capacity = 1000   # the Crown's land can hold far more than it has
    assert choose_focus(world, world.factions["crown"], content) == "focus_recruitment"


def test_a_full_realm_has_no_population_shortfall(content):
    world = fresh(content)
    assert faction_population(world, "crown") <= faction_capacity(world, "crown")


def test_a_full_age_with_population_stays_consistent(content):
    world = build_world(content, "population-age")
    for _ in range(100):
        run_cycle(world, content, [])
    assert not [e for e in world.events if e.kind == "invariant"]
    assert all(r.capacity >= 0 for r in world.regions.values())
