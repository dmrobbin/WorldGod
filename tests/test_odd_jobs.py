"""Odd jobs: a player's character does a shift for the person who runs the place and is paid when it ends (work.py)."""
from pathlib import Path

import pytest

from worldgod import agents, costs, creation, locations, money, playerview, work
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from worldgod.invariants import check_invariants
from worldgod.rules import requirements_met

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def _hero(world, content, smith, pid="p1-character-x"):
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 5,
                                                  "gear": creation.starting_kit(content, "swordsman")}, pid, "ashford", player_id="p1")
    locations.put(world, hero, smith.home, smith.workplace)
    return hero


def _at(world, content, hour):
    world.cycle = hour * 10
    locations.settle(world, content)


def _work(world, hero, smith):
    run_cycle(world, world.content, [Intent(actor_id=hero.id, kind="action", action_id="work", target_id=smith.id,
                                                              source="player", player_id="p1")])


def _run(world, content, beats):
    for _ in range(beats):
        run_cycle(world, content, [])


def _smith_and_hero(world, content, hour=9):
    smith = world.npcs["brannoc"]
    _at(world, content, hour)
    return smith, _hero(world, content, smith)


def _realm(world, smith):
    return world.factions[work.owner_of(world, world.places[smith.workplace])]


def test_a_shift_is_paid_when_it_ends_by_the_realm_and_the_log_names_the_employer(world, content):
    smith, hero = _smith_and_hero(world, content)
    realm = _realm(world, smith)
    before_hero, before_realm, total = hero.wealth, realm.treasury, money.total_coin(world)
    _work(world, hero, smith)
    before_realm, total = realm.treasury, money.total_coin(world)  # that beat's own levies and purchases (staggered CPU actions run on every beat) are not the shift's
    wage = hero.shift["wage"]
    assert 20 * 0.7 <= wage <= 20 * 1.3 and hero.shift["employer"] == smith.id and hero.shift["fund"] == realm.id
    assert hero.wealth == before_hero  # nothing is paid until the shift is done
    beats = costs.beats_of(content, "work")
    assert hero.shift["until"] == world.cycle + beats
    world.cycle = hero.shift["until"] - 1
    work.finish_shifts(world, content, world.cycle)  # one beat early: still working
    assert hero.shift is not None and hero.wealth == before_hero
    world.cycle += 1
    work.finish_shifts(world, content, world.cycle)  # (the rest of the world is left alone, so the purses can be compared)
    assert hero.shift is None
    assert hero.wealth == pytest.approx(before_hero + wage) and realm.treasury == pytest.approx(before_realm - wage)
    assert money.total_coin(world) == pytest.approx(total)
    assert money.total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)
    pay = [e for e in world.events if e.kind == "work" and e.actor == hero.id]
    assert len(pay) == 1 and smith.name in pay[0].text and f"paid {round(wage)} coin" in pay[0].text


def test_the_employer_needs_no_purse_of_their_own(world, content):
    smith, hero = _smith_and_hero(world, content)
    smith.wealth = 0.0
    world.settlements[world.sites[smith.home].ref].purse = 0.0
    assert requirements_met(content.actions["work"], hero, world, smith.id) is None


def test_it_is_refused_when_the_days_wage_fund_is_spent_and_it_refills_the_next_day(world, content):
    smith, hero = _smith_and_hero(world, content)
    realm, cfg = _realm(world, smith), content.config["location"]["work"]["fund"]
    realm.treasury = cfg["floor"] + 10.0  # a day's fund of share * 10: too little for one shift
    work.open_day(world, content)  # the day's budget is fixed at the day boundary, from the treasury as it stands then
    reason = requirements_met(content.actions["work"], hero, world, smith.id)
    assert "spent its wage fund for odd jobs" in reason and realm.name in reason
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "work" and e["target"] == smith.id)
    assert not entry["eligible"] and "wage fund" in entry["reason"]
    _work(world, hero, smith)
    assert hero.shift is None and any(e.kind == "failed" and "wage fund" in e.text for e in world.events)
    realm.treasury = cfg["floor"] + 1000.0
    world.cycle += content.config["time"]["clocks"]["slow_every"]  # the next day: the fund is worked out again from the treasury
    _at(world, content, 9)
    world.cycle += 240
    work.open_day(world, content)  # the slow tick that begins the day
    locations.put(world, smith, smith.home, smith.workplace)
    assert work.fund_left(world, content, realm.id) == pytest.approx(1000.0 * cfg["share"])
    assert requirements_met(content.actions["work"], hero, world, smith.id) is None


def test_shifts_spend_the_days_fund_between_them(world, content):
    smith, hero = _smith_and_hero(world, content)
    realm, cfg = _realm(world, smith), content.config["location"]["work"]["fund"]
    realm.treasury = cfg["floor"] + 50.0 / cfg["share"]  # a fund of 50: two shifts of 20 to 26, not three
    work.open_day(world, content)
    first = work.fund_left(world, content, realm.id)
    _work(world, hero, smith)
    assert work.fund_left(world, content, realm.id) == pytest.approx(first - hero.shift["wage"])


def test_it_is_refused_when_the_place_is_shut_or_the_day_is_too_far_gone_or_not_started(world, content):
    smith, hero = _smith_and_hero(world, content)
    action = content.actions["work"]
    _at(world, content, 20)
    locations.put(world, hero, smith.home, smith.workplace)
    locations.put(world, smith, smith.home, smith.workplace)  # (the smith went home for the night; bring them back)
    assert "shut" in requirements_met(action, hero, world, smith.id)
    _at(world, content, 16)
    locations.put(world, smith, smith.home, smith.workplace)  # open, but a four hour shift would end at 20:00
    assert "too late for a full shift" in requirements_met(action, hero, world, smith.id)
    _at(world, content, 14)
    locations.put(world, smith, smith.home, smith.workplace)  # 14:00 to 18:00 just fits
    assert requirements_met(action, hero, world, smith.id) is None
    world.cycle = 141
    assert "too late for a full shift" in requirements_met(action, hero, world, smith.id)


def test_it_is_refused_when_the_employer_is_not_here(world, content):
    smith, hero = _smith_and_hero(world, content)
    square = locations.first_place(world, world.sites[smith.home], "square")
    locations.put(world, hero, smith.home, square)
    assert requirements_met(content.actions["work"], hero, world, smith.id) == "they are not here"  # the same-place rule
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "work")
    assert entry["target"] is None and not entry["eligible"] and "no one here is hiring" in entry["reason"]
    _work(world, hero, smith)
    assert hero.shift is None and any("they are not here" in e.text for e in world.events if e.kind == "failed")


def test_a_character_on_a_shift_takes_no_other_choice_and_is_told(world, content):
    smith, hero = _smith_and_hero(world, content)
    _work(world, hero, smith)
    assert "already on a shift" in requirements_met(content.actions["work"], hero, world, smith.id)
    view = playerview.location(world, content, hero, world.cycle)
    assert view["shift"]["employer"]["name"] == smith.name and view["shift"]["beats_left"] > 0
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="move", source="player", player_id="p1",
                                      payload={"to": {"type": "place", "id": locations.first_place(world, world.sites[smith.home], "square")}})])
    assert hero.place == smith.workplace and any("they are on a shift" in e.text for e in world.events if e.kind == "failed")


def test_the_cpu_takes_no_odd_jobs(world, content):
    smith = world.npcs["brannoc"]
    _at(world, content, 9)
    assert agents._candidate_targets(content.actions["work"], smith, world) == []
    for npc in world.npcs.values():
        if not npc.controlled_by:
            assert "work" not in agents.available_actions(npc, world, content)


def test_a_better_fit_earns_a_better_wage(world, content):
    smith, hero = _smith_and_hero(world, content)
    place = world.places[smith.workplace]
    hero.stats["STR"] = 10.0
    even = work.wage_for(world, content, hero, place)
    hero.stats["STR"] = 20.0
    strong = work.wage_for(world, content, hero, place)
    hero.stats["STR"] = 0.0
    weak = work.wage_for(world, content, hero, place)
    assert even == 20.0 and weak < even < strong and strong <= 20 * 1.3 + 1e-9 and weak >= 20 * 0.7 - 1e-9


def test_a_levy_the_player_set_up_is_shown_pending_and_announced_when_it_lands(world, content):
    smith, hero = _smith_and_hero(world, content)
    assert playerview.pending_levy(world, content, hero) is None
    money.queue_levy(world, hero.region, 0.1, money.person_account(world, hero), "The Crown: squeezed the townsfolk")
    pending = playerview.pending_levy(world, content, hero)
    assert pending["count"] == 1 and pending["estimate"] > 0 and pending["what"] == ["squeezed the townsfolk"]
    assert pending["arrives_in"] == 240 - world.cycle % 240
    world.cycle = 239
    before = hero.wealth
    run_cycle(world, content, [])  # beat 240: the slow clock
    assert hero.wealth > before and playerview.pending_levy(world, content, hero) is None
    line = next(e for e in world.events if e.kind == "levy" and e.actor == hero.id)
    assert line.text.startswith("Levy collected: +") and "squeezed the townsfolk" in line.text
    assert check_invariants(world) == []


def _commission(world, content, hero, smith):
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="action", action_id="commission_enhance", target_id=smith.id,
                                      source="player", player_id="p1")])
    return next(g for g in world.gear.values() if g.custody == smith.id)


def test_a_smith_does_a_players_piece_after_the_turnaround_even_with_a_thin_purse(world, content):
    smith, hero = _smith_and_hero(world, content, hour=9)
    assert smith.wealth < 100  # the CPU's own rule would keep this smith from the job
    world.coin_minted += 200.0 - hero.wealth
    hero.wealth = 200.0
    item = _commission(world, content, smith=smith, hero=hero)
    commissioned = world.cycle
    turnaround = content.config["gear"]["enhancement"]["turnaround_beats"]
    while world.cycle < commissioned + turnaround - 2:
        run_cycle(world, content, [])
    assert not item.ready  # not before its time
    while world.cycle < commissioned + turnaround + 12 and not item.ready:
        run_cycle(world, content, [])
    assert item.ready and item.custody == smith.id and item.owner == hero.id
    assert hero.wealth <= 100.0 + 1e-6 or hero.wealth < 200.0  # the owner paid for the attempt
    assert money.total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


def test_a_piece_goes_back_untouched_if_the_owner_can_no_longer_pay(world, content):
    smith, hero = _smith_and_hero(world, content, hour=9)
    world.coin_minted += 200.0 - hero.wealth
    hero.wealth = 200.0
    item = _commission(world, content, hero, smith)
    world.coin_burned += hero.wealth  # spent it elsewhere in the meantime
    hero.wealth = 0.0
    for _ in range(content.config["gear"]["enhancement"]["turnaround_beats"] + 12):
        run_cycle(world, content, [])
    assert item.custody is None and not item.ready and item.enhancement == 0
    assert any("back unworked" in e.text for e in world.events if e.actor == hero.id)


def test_the_days_fund_is_fixed_by_the_world_not_by_when_the_menu_was_read(content):
    """Reads are not logged, so a read must not decide anything: two worlds that differ only in when the menu was first looked at (before
    or after the treasury moved) have the same fund and the same shift."""
    outcomes = []
    for read_early in (True, False):
        world = build_world(content, "demo")
        smith, hero = _smith_and_hero(world, content)
        realm = _realm(world, smith)
        budget = work.fund_left(world, content, realm.id)
        if read_early:
            agents.player_menu(world, content, hero)
        realm.treasury -= 400.0  # the realm spends during the day
        if not read_early:
            agents.player_menu(world, content, hero)  # the first look comes late
        _at(world, content, 17)
        agents.player_menu(world, content, hero)  # and again at another hour
        _at(world, content, 9)
        assert work.fund_left(world, content, realm.id) == pytest.approx(budget)
        _work(world, hero, smith)
        outcomes.append((budget, hero.shift["wage"], work.fund_left(world, content, realm.id)))
    assert outcomes[0] == pytest.approx(outcomes[1])


def test_each_slow_tick_fixes_the_next_days_fund_from_the_treasuries_as_they_stand(content):
    world = build_world(content, "demo")
    cfg = content.config["location"]["work"]["fund"]
    assert world.work_fund["day"] == 0 and set(world.work_fund) == {"day", *world.factions}
    slow = content.config["time"]["clocks"]["slow_every"]
    _run(world, content, slow - 1)
    assert world.work_fund["day"] == 0
    treasuries = {fid: f.treasury for fid, f in world.factions.items()}
    run_cycle(world, content, [])  # the slow tick that begins day 1
    assert world.work_fund["day"] == 1
    assert world.work_fund["crown"] == pytest.approx(max(0.0, treasuries["crown"] - cfg["floor"]) * cfg["share"])
