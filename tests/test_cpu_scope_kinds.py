"""G10, steps T3 to T9: each target kind switched on for CPUs at the site, one step at a time (docs/CPUS_G10.md, 6). The shipped config is
used as it stands, so a step that is switched on has its test here and a step that is not yet on is not asserted."""
import random
from pathlib import Path

import pytest

from worldgod import locations, travel
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, _apply_action
from worldgod.gear import make_item
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def _intent(actor, action, target):
    return Intent(actor_id=actor.id, kind="action", action_id=action, target_id=target.id, timestamp=0.0, source="npc")


def _by_site(world, region="capital"):
    """The region's CPU people grouped by the site they live in."""
    out = {}
    for n in sorted(world.npcs.values(), key=lambda n: n.id):
        if n.region == region and not n.controlled_by and "wild" not in n.tags and n.home:
            out.setdefault(n.home, []).append(n)
    return out


def _stand(world, person, site, place):
    locations.put_here(world, person, site, place)


# --- T3: the smith and the enchanter -------------------------------------------------------------------------------------

def test_the_shipped_config_lists_the_smith_and_the_enchanter_at_the_site(content):
    rules = content.config["location"]["rules"]["cpu"]
    assert rules.get("smith_in_region") == "site" and rules.get("enchanter_in_region") == "site"


def test_a_cpu_client_commissions_only_a_smith_of_its_own_site_who_is_at_the_bench(world, content, monkeypatch):
    sites = _by_site(world)
    home_site, other_site = [s for s, people in sites.items() if len(people) >= 3][:2]
    smith = next(n for n in sites[home_site] if n.cls == "villager")
    smith.cls = "blacksmith"
    client = next(n for n in sites[home_site] if n.id != smith.id and n.cls == "villager")
    far_client = next(n for n in sites[other_site] if n.cls == "villager")
    for c in (client, far_client):
        c.wealth = 1e6
        make_item(world, c.region, "martial_weapon", "iron", "D", owner=c.id)
    bench = locations.first_place(world, world.sites[home_site], "smithy")
    smith.workplace = bench
    action = content.actions["commission_enhance"]
    monkeypatch.setattr(travel, "is_open", lambda w, c, place_id: True)
    _stand(world, smith, home_site, bench)
    _stand(world, client, home_site, locations.first_place(world, world.sites[home_site], "square"))
    _stand(world, far_client, other_site, locations.first_place(world, world.sites[other_site], "square"))
    assert requirements_met(action, client, world, smith.id) is None
    assert requirements_met(action, far_client, world, smith.id) == "they are not here"  # the same region, another settlement
    monkeypatch.setattr(travel, "is_open", lambda w, c, place_id: False)
    assert requirements_met(action, client, world, smith.id) == "they are not here"  # the forge is shut
    monkeypatch.setattr(travel, "is_open", lambda w, c, place_id: True)
    _stand(world, smith, home_site, locations.first_place(world, world.sites[home_site], "square"))
    assert requirements_met(action, client, world, smith.id) == "they are not here"  # not at the bench


def test_a_cpu_client_goes_to_the_smithy_and_the_gear_changes_hands(world, content, monkeypatch):
    sites = _by_site(world)
    home_site = next(s for s, people in sites.items() if len(people) >= 3)
    smith = next(n for n in sites[home_site] if n.cls == "villager")
    smith.cls = "blacksmith"
    client = next(n for n in sites[home_site] if n.id != smith.id and n.cls == "villager")
    client.wealth = 1e6
    item = make_item(world, client.region, "martial_weapon", "iron", "D", owner=client.id)
    bench = locations.first_place(world, world.sites[home_site], "smithy")
    smith.workplace = bench
    monkeypatch.setattr(travel, "is_open", lambda w, c, place_id: True)
    _stand(world, smith, home_site, bench)
    _stand(world, client, home_site, locations.first_place(world, world.sites[home_site], "square"))
    assert _apply_action(_intent(client, "commission_enhance", smith), world, content, random.Random(1), 1)
    assert client.place == bench  # went, then did
    assert item.custody == smith.id  # the piece is with the smith, as for a player's commission


# --- T4: the healer and the rival temple; the guild desk (a class is taken up there, with no master and no trainer kind) --------------------------

def test_the_shipped_config_lists_the_healer_and_the_rival_temple_at_the_site_and_no_trainer(content):
    rules = content.config["location"]["rules"]["cpu"]
    assert all(rules.get(k) == "site" for k in ("healer_in_region", "rival_temple"))
    assert "trainer_in_region" not in rules and "trainer_in_region" not in content.config["location"]["rules"]["player"]


def test_a_cpu_takes_up_a_class_at_the_guild_desk_with_no_master_anywhere(world, content):
    sites = _by_site(world)
    home_site = next(s for s, people in sites.items() if len(people) >= 4)
    client = next(n for n in sites[home_site] if n.cls == "villager")
    for n in world.npcs.values():  # no master of any class is left in the world: nothing gates on them
        n.tags = [t for t in n.tags if t != "trainer"]
    client.wealth = 1e6
    client.level = 30
    client.class_history = {"villager": 30}
    _stand(world, client, home_site, locations.first_place(world, world.sites[home_site], "square"))
    content.config["class_choice"]["enabled"] = False  # the desk's own rules, with every class on offer (the settled, weighted pick is tests/test_cpu_class_choice.py)
    action = content.actions["train_with"]
    from worldgod import agents
    options = agents._candidate_targets(action, client, world)
    assert "swordsman" in options and "villager" not in options
    assert all(requirements_met(action, client, world, cls) is None for cls in options)
    before = client.wealth
    guild = world.guilds["guild-capital"]
    held = guild.purse
    assert _apply_action(Intent(actor_id=client.id, kind="action", action_id="train_with", target_id="swordsman", timestamp=0.0, source="npc"), world, content, random.Random(1), 1)
    assert client.cls == "swordsman" and client.wealth < before
    from worldgod.progression import training_cost
    if world.regions[client.region].id == "capital":
        assert guild.purse == held + training_cost(content, "swordsman")  # the fee lands at the desk
    from worldgod.reclass import desk_place
    desk = desk_place(world, content, world.sites[home_site])
    assert desk and client.place == desk  # it went to its own settlement's desk to do it


def test_a_cpu_desecrates_only_a_shrine_in_its_own_settlement(world, content, monkeypatch):
    from worldgod import agents, goddess
    action = content.actions["desecrate_temple"]
    temple = next(t for t in sorted(world.temples.values(), key=lambda t: t.id) if t.place)
    site = world.places[temple.place].site
    here = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.home == site and not n.controlled_by and n.region == temple.region)
    elsewhere = next((n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.home and n.home != site and n.region == temple.region and not n.controlled_by), None)
    monkeypatch.setattr(goddess, "blessing_goddess", lambda w, p: "some-other-goddess")
    monkeypatch.setattr(agents, "blessing_goddess", lambda w, p: "some-other-goddess")
    _stand(world, here, site, locations.first_place(world, world.sites[site], "square"))
    assert temple.id in agents._candidate_targets(action, here, world)
    assert requirements_met(action, here, world, temple.id) is None
    locations.go_before(world, here, action, temple.id)
    assert here.place == temple.place  # went to the shrine
    if elsewhere is not None:
        _stand(world, elsewhere, elsewhere.home, locations.first_place(world, world.sites[elsewhere.home], "square"))
        assert temple.id not in agents._candidate_targets(action, elsewhere, world)
        assert requirements_met(action, elsewhere, world, temple.id) == "that shrine is not in this settlement"


# --- T5: the noble and the commoner ----------------------------------------------------------------------------------------

def test_the_shipped_config_lists_the_noble_and_the_commoner_at_the_site(content):
    rules = content.config["location"]["rules"]["cpu"]
    assert rules.get("noble_in_region") == "site" and rules.get("commoner_in_region") == "site"


def test_a_cpu_recruits_only_a_villager_standing_in_its_own_settlement(world, content):
    from worldgod import agents
    from worldgod import militia
    world.settings["militia"]["base_share"] = world.settings["militia"]["max_share"] = 0.9  # a garrison under its target, so the officer may draft (militia.py)
    recruiter = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id)
                     if "recruit_commoner" in agents.available_actions(n, world, content) and n.faction and world.regions[n.region].owner == n.faction and n.home
                     and militia.is_officer(world, n))
    villagers = [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.faction is None and n.cls == "villager" and n.region == recruiter.region and n.home]
    near = next(v for v in villagers if v.home == recruiter.home)
    far = next((v for v in villagers if v.home != recruiter.home), None)
    square = lambda site: locations.first_place(world, world.sites[site], "square")
    _stand(world, recruiter, recruiter.home, square(recruiter.home))
    _stand(world, near, near.home, square(near.home))
    action = content.actions["recruit_commoner"]
    assert near.id in agents._candidate_targets(action, recruiter, world)
    _stand(world, near, near.home, locations.home_place_id(near))
    assert near.id not in agents._candidate_targets(action, recruiter, world)  # asleep: not at the door
    if far is not None:
        _stand(world, far, far.home, square(far.home))
        assert far.id not in agents._candidate_targets(action, recruiter, world)
        assert not locations.here_ok(world, recruiter, far, "commoner_in_region")
        world.factions[recruiter.faction].treasury = 1e9  # (the payroll check comes first)
        assert requirements_met(action, recruiter, world, far.id) == "not one of the common people here"


# --- T6: theft and the human target ------------------------------------------------------------------------------------------

def test_the_shipped_config_lists_theft_and_the_human_target_at_the_site(content):
    rules = content.config["location"]["rules"]["cpu"]
    assert rules.get("npc_in_region") == "site" and rules.get("human_in_region") == "site"


def test_a_thief_robs_only_the_unprotected_in_its_own_settlement(world, content):
    from worldgod import agents
    sites = _by_site(world)
    home_site, other_site = [s for s, people in sites.items() if len(people) >= 5][:2]
    thief, mark, protected, sleeper = sites[home_site][:4]
    stranger = sites[other_site][0]
    square = lambda site: locations.first_place(world, world.sites[site], "square")
    for person, site in ((thief, home_site), (mark, home_site), (protected, home_site), (sleeper, home_site), (stranger, other_site)):
        _stand(world, person, site, square(site))
        person.wealth = 50.0
        person.protected = False
        person.controlled_by = ""
    protected.protected = True
    _stand(world, sleeper, home_site, locations.home_place_id(sleeper))
    action = content.actions["steal"]
    found = agents._candidate_targets(action, thief, world)
    assert mark.id in found
    assert protected.id not in found  # shields unchanged: the protected are safe from CPU crime
    assert sleeper.id not in found    # behind their own door
    assert stranger.id not in found   # the same region, another settlement
    assert requirements_met(action, thief, world, stranger.id) == "they are not here"
    assert requirements_met(action, thief, world, sleeper.id) == "they are not here"


def test_a_thief_stands_beside_its_mark_when_it_strikes(world, content):
    sites = _by_site(world)
    home_site = next(s for s, people in sites.items() if len(people) >= 3)
    thief, mark = sites[home_site][:2]
    locations.put_here(world, thief, home_site, locations.first_place(world, world.sites[home_site], "gate"))
    locations.put_here(world, mark, home_site, locations.first_place(world, world.sites[home_site], "inn"))
    mark.wealth = 100.0
    mark.protected = False
    locations.go_before(world, thief, content.actions["steal"], mark.id)
    assert thief.place == mark.place


# --- T7: the hostile target (fights) ------------------------------------------------------------------------------------------

def test_the_shipped_config_lists_the_hostile_target_at_the_site(content):
    assert content.config["location"]["rules"]["cpu"].get("hostile_in_region") == "site"


def test_a_cpu_fights_only_an_enemy_in_its_own_settlement_it_can_reach(world, content):
    from worldgod import agents
    crown = [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.faction == "crown" and n.home]
    brood = [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.faction == "brood"]
    fighter = crown[0]
    other_site = next(n.home for n in crown if n.home != fighter.home and world.sites[n.home].zone and world.zones[world.sites[n.home].zone].region == fighter.region)
    near, far, sleeper = brood[:3]
    for b in (near, far, sleeper):
        b.region = fighter.region
    square = lambda site: locations.first_place(world, world.sites[site], "square")
    _stand(world, fighter, fighter.home, square(fighter.home))
    _stand(world, near, fighter.home, square(fighter.home))
    _stand(world, far, other_site, square(other_site))
    sleeper.home = fighter.home
    _stand(world, sleeper, fighter.home, locations.home_place_id(sleeper))
    action = {"target": "hostile_in_region"}
    found = agents._candidate_targets(action, fighter, world)
    assert near.id in found and far.id not in found and sleeper.id not in found
    assert fighter.id not in found


def test_wild_creatures_are_not_in_the_cpu_target_lists(world, content):
    from worldgod import agents
    wild = [n for n in world.npcs.values() if "wild" in n.tags]
    fighter = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.faction == "crown")
    for creature in wild:  # they are zone-level and hunted by region (wild.hunters_in); no CPU picks them as a hostile person
        assert creature.id not in agents._candidate_targets({"target": "hostile_in_region"}, fighter, world)


# --- T9: a CPU adventurer rests at an inn, and the keeper is paid ---------------------------------------------------------------

def _rest_setup(world):
    from worldgod import adventuring
    guild = next(iter(sorted(world.guilds.values(), key=lambda g: g.id)))
    person = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id)
                  if n.region == guild.region and n.faction is None and n.cls == "villager" and n.home and not n.controlled_by)
    person.tags.append("adventurer")
    person.hp = 0.5  # hurt (-1 is whole)
    person.wealth = 10.0
    return adventuring, guild, person


def test_the_shipped_config_sends_the_cpu_adventurer_to_an_inn(content):
    assert content.config["guild"]["rest_at"] == "inn"


def test_a_hurt_cpu_adventurer_pays_the_keeper_of_the_inn_not_the_guild(world, content):
    adventuring, guild, person = _rest_setup(world)
    inn = locations.first_place(world, world.sites[person.home], "inn")
    from worldgod.sleeping import keeper_of
    keeper = keeper_of(world, inn)
    assert keeper is not None and keeper.id != person.id
    purse, keeper_before = world.guilds[guild.id].purse, keeper.wealth
    coin_before = sum(n.wealth for n in world.npcs.values())
    adventuring.rest_at_guild(world, content, guild, 1)
    assert person.hp == -1.0  # fully rested
    assert keeper.wealth == pytest.approx(keeper_before + content.config["guild"]["inn_cost"])
    assert world.guilds[guild.id].purse == purse
    assert person.wealth == pytest.approx(10.0 - content.config["guild"]["inn_cost"])
    assert person.place == inn  # they went to the inn for it
    assert sum(n.wealth for n in world.npcs.values()) == pytest.approx(coin_before)  # nothing made or lost: coin moved from one purse to another


def test_with_no_keeper_the_guild_is_paid_as_before(world, content):
    adventuring, guild, person = _rest_setup(world)
    for n in world.npcs.values():  # no one keeps an inn anywhere
        if n.workplace and world.places[n.workplace].kind == "inn":
            n.workplace = ""
    purse = world.guilds[guild.id].purse
    adventuring.rest_at_guild(world, content, guild, 1)
    assert world.guilds[guild.id].purse == pytest.approx(purse + content.config["guild"]["inn_cost"])
    assert person.hp == -1.0


def test_a_save_without_the_setting_rests_at_the_guild(world, content):
    adventuring, guild, person = _rest_setup(world)
    del content.config["guild"]["rest_at"]
    try:
        purse = world.guilds[guild.id].purse
        adventuring.rest_at_guild(world, content, guild, 1)
        assert world.guilds[guild.id].purse == pytest.approx(purse + content.config["guild"]["inn_cost"])
    finally:
        content.config["guild"]["rest_at"] = "inn"


# --- T8: the venue ----------------------------------------------------------------------------------------------------------

def test_the_shipped_config_lists_the_venue_at_the_site(content):
    assert content.config["location"]["rules"]["cpu"].get("venue") == "site"


def test_a_cpu_stands_at_the_market_when_it_trades_and_the_clock_takes_it_back(world, content):
    sites = _by_site(world)
    home_site = next(s for s, people in sites.items() if len(people) >= 3 and locations.first_place(world, world.sites[s], "market"))
    trader = next(n for n in sites[home_site] if n.cls == "villager")
    market = locations.first_place(world, world.sites[home_site], "market")
    world.regions[trader.region].stock["grain"] = 100.0
    _stand(world, trader, home_site, locations.first_place(world, world.sites[home_site], "square"))
    before = trader.place
    done = _apply_action(Intent(actor_id=trader.id, kind="action", action_id="peddle_goods", target_id=None, timestamp=0.0, source="npc"),
                         world, content, random.Random(1), 1)
    assert done and before != market
    assert trader.place == market  # went to the market, then sold
    locations.settle(world, content)  # the next pass puts them where the clock says (work, home or the square)
    assert trader.place != market or trader.workplace == market


def test_a_cpu_asleep_at_home_does_not_get_up_for_the_market(world, content):
    sites = _by_site(world)
    home_site = next(s for s, people in sites.items() if len(people) >= 3 and locations.first_place(world, world.sites[s], "market"))
    sleeper = next(n for n in sites[home_site] if n.cls == "villager")
    world.regions[sleeper.region].stock["grain"] = 100.0
    _stand(world, sleeper, home_site, locations.home_place_id(sleeper))
    _apply_action(Intent(actor_id=sleeper.id, kind="action", action_id="peddle_goods", target_id=None, timestamp=0.0, source="npc"),
                  world, content, random.Random(1), 1)
    assert sleeper.place == locations.home_place_id(sleeper)
