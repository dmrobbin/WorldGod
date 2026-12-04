"""The G3 slice's acceptance test, in a world that has run for ten days: a new character earns the coin for a first enhance by odd jobs at the smithy, commissions it, waits
and collects it. Beats are run directly (not through the session's pacing), so it takes several minutes (most of it is the ten days of ageing)."""
from pathlib import Path

from worldgod import agents, money, schedule, session, travel
from worldgod.cycle import Intent, run_cycle
from worldgod.invariants import check_invariants

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def _beat(world, content, *intents):
    run_cycle(world, content, list(intents))


def _entry(world, content, hero, action, target=None):
    return next((e for e in agents.player_menu(world, content, hero)
                 if e["action"] == action and (target is None or e["target"] == target) and e["target"] is not None), None)


def _player(hero, **kw):
    return Intent(actor_id=hero.id, kind=kw.pop("kind", "action"), source="player", player_id="p1", **kw)


AGE_DAYS = 10  # players join a world that has been running: purses and treasuries are not as they were on day 1


def test_a_new_character_earns_an_enhance_by_odd_jobs_then_commissions_waits_and_collects():
    session.start(CONTENT_DIR, "errand-slice", "none")
    session._state["characters"].clear()
    world, content = session.current()
    for _ in range(AGE_DAYS * 240):  # let the world run before the player arrives
        _beat(world, content)
    made = session.create_character("p1", {"name": "Tess", "classes": ["swordsman"]})
    hero = world.npcs[made["id"]]
    assert {g.category for g in world.gear.values() if g.owner == hero.id} == {"martial_weapon", "light_armour"}  # the starting kit
    piece = next(g for g in world.gear.values() if g.owner == hero.id and g.category == "martial_weapon")
    start_coin, start_beat = hero.wealth, world.cycle

    # walk to the smithy when it opens
    while schedule.calendar(world, content).hour < 8:
        _beat(world, content)
    smithy = next(p for p in world.sites[hero.site].places if world.places[p].kind == "smithy"
                  and any(n.workplace == p and not n.controlled_by for n in world.npcs.values()))
    legs, why = travel.plan(world, content, hero, {"type": "place", "id": smithy})
    assert legs is not None, why
    _beat(world, content, _player(hero, kind="move", payload={"to": {"type": "place", "id": smithy}}))
    while hero.trip or hero.place != smithy:
        _beat(world, content)

    # odd jobs until there is enough for a first enhance
    cost = content.config["gear"]["enhancement"]["cost"][piece.enhancement]
    wages, shifts = [], 0
    while hero.wealth < cost and world.cycle < start_beat + 6 * 240:
        job = _entry(world, content, hero, "work")
        if job and job["eligible"]:
            before = hero.wealth
            _beat(world, content, _player(hero, action_id="work", target_id=job["target"]))
            assert hero.shift is not None and hero.wealth == before  # paid when it ends, not before
            while hero.shift:
                _beat(world, content)
            shifts += 1
            wages.append(hero.wealth - before)
            assert any(e.kind == "work" and e.actor == hero.id and world.npcs[job["target"]].name in e.text for e in world.events[-6:])
        else:
            _beat(world, content)  # the work day is over, or has not begun: wait it out
    days = (world.cycle - start_beat) / 240
    assert hero.wealth >= cost, f"only {hero.wealth:.1f} coin after {days:.1f} days"
    # the character starts with the config starting_coin (50), so the first 100 coin needs 3 shifts: 1.5 days (2.5 days and 5 shifts at 10)
    assert 1.0 <= days <= 4.0 and shifts >= 3, (days, shifts)
    assert max(wages) <= content.config["location"]["work"]["wage"] * 1.31 and min(wages) > 0
    assert money.total_coin(world) == money.total_coin(world) and abs(money.total_coin(world) - (world.coin_minted - world.coin_burned)) < 1e-6

    # commission the enhancement at the smithy, once it is open and the hero is there
    while not (_entry(world, content, hero, "commission_enhance") or {}).get("eligible"):
        _beat(world, content)
    smith = _entry(world, content, hero, "commission_enhance")["target"]
    purse = hero.wealth
    _beat(world, content, _player(hero, action_id="commission_enhance", target_id=smith))
    assert piece.custody == smith and not piece.ready

    # wait for the smith, then collect
    waited = 0
    while not piece.ready and waited < 400:
        _beat(world, content)
        waited += 1
    assert piece.ready, "the smith never finished the piece"
    assert waited >= content.config["gear"]["enhancement"]["turnaround_beats"] - 1
    assert hero.wealth == purse - cost or hero.wealth < purse  # the owner paid for the attempt, win or lose
    while not (_entry(world, content, hero, "collect_gear", piece.id) or {}).get("eligible"):
        _beat(world, content)
    _beat(world, content, _player(hero, action_id="collect_gear", target_id=piece.id))
    assert piece.custody is None and not piece.ready and piece.owner == hero.id
    assert piece.enhancement in (0, 1) and any("collected" in e.text for e in world.events if e.actor == hero.id)
    assert abs(money.total_coin(world) - (world.coin_minted - world.coin_burned)) < 1e-6
    assert check_invariants(world) == []
    print(f"errand: {days:.2f} days, {shifts} shifts, wages {min(wages):.1f}-{max(wages):.1f}, enhancement +{piece.enhancement}")
