"""T47 (docs/LABOUR_PIPELINE.md): a player's work puts materials in their own pack, scaled by their own skills with rare finds for the matching trade; a player's recipe draws on the pack first, buys the
rest at the region's price, and puts the piece in their stash with their name on it; the Make window reads the same numbers. A computer worker or maker is unchanged."""
import random
from pathlib import Path

import pytest

from worldgod import gathering, gear, locations, making, rules, saves, session
from worldgod.agents import player_menu
from worldgod.character import initialise

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


def _world(cls="villager", level=1):
    session.AUTOSAVE = False
    session.start(CONTENT_DIR, "starter", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Tess", "classes": ["villager"]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    if cls != "villager":
        hero.cls = cls
        hero.archetype = content.classes[cls]["archetype"]
        initialise(hero, content.classes[cls], world, content, level)
    locations.settle(world, content)
    return world, content, hero


def _at(world, hero, kind):
    place = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == kind and p.site.startswith("settlement:" + hero.region))
    locations.put(world, hero, place.site, place.id)


def _work(world, hero, action_id, beats=22):
    session.queue_action(PLAYER, action_id, None)
    session._advance(beats)


@pytest.fixture
def fields():
    world, content, hero = _world()
    _at(world, hero, "outskirts")
    yield world, content, hero
    session._state["characters"].clear()


# --- gathering -------------------------------------------------------------------------------------------------------------------------------------

def test_a_gathering_shift_puts_the_haul_in_the_pack_when_it_ends(fields):
    world, content, hero = fields
    session.queue_action(PLAYER, "farm_fields", None)
    session._advance(1)
    assert hero.shift and hero.shift["kind"] == "labour" and hero.shift["until"] - world.cycle >= 19   # held for the shift: nothing is in the pack yet
    assert not hero.inventory.get("grain")
    session._advance(21)
    assert not hero.shift and hero.inventory.get("grain", 0) >= 2
    assert "in the pack" in [e.text for e in world.events if e.actor == hero.id][-1]


def test_the_workers_own_skills_add_to_the_haul_and_the_card_names_them(fields):
    world, content, hero = fields
    hero.active_skills = ["honest_work", "old_hands", "hardy"]
    world.memo_clear() if hasattr(world, "memo_clear") else None
    got = gathering.gather(world, content, hero, content.actions["farm_fields"], {"grain": 100}, random.Random(1))
    assert got["bonus"] == pytest.approx(0.10) and got["items"]["grain"] == 110
    assert [n for n, _ in got["sources"]] == ["Old Hands", "Hardy", "Honest Work"]
    words = gathering.text(got)
    assert "+5% from Old Hands" in words and "+3% from Hardy" in words and "+2% from Honest Work" in words


def test_the_yield_cap_limits_what_skills_add(fields):
    world, content, hero = fields
    content.config["work"]["yield_cap"] = 0.04
    hero.active_skills = ["honest_work", "old_hands", "hardy"]
    assert gathering.multiplier(world, content, hero)[0] == pytest.approx(0.04)


def test_the_realm_being_full_does_not_stop_a_player_and_the_region_gets_its_share_only_while_short(fields):
    world, content, hero = fields
    region = world.regions[hero.region]
    for r in world.regions.values():
        r.stock["grain"] = 500.0                        # the realm "has enough grain already": a computer worker is refused
    entry = next(e for e in player_menu(world, content, hero, adventure=True) if e["action"] == "farm_fields")
    assert entry["eligible"]
    npc = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and n.region == hero.region and n.archetype == "farmer")
    assert rules.requirements_met(content.actions["farm_fields"], npc, world, None) == "the realm has enough grain already"   # a computer person is refused, as before
    before = sum(r.stock["grain"] for r in world.regions.values())
    _work(world, hero, "farm_fields")
    assert hero.inventory.get("grain", 0) >= 2
    assert sum(r.stock["grain"] for r in world.regions.values()) <= before + 1e-9   # the full realm took none of the shift (it may have eaten)
    for r in world.regions.values():
        r.stock["grain"] = 0.0
    _work(world, hero, "farm_fields")
    assert sum(r.stock["grain"] for r in world.regions.values()) >= 0.6 - 1e-9        # short of grain: the region's share is added, as it always was


def test_a_player_who_gathers_is_paid_in_goods_not_the_odd_coin(fields):
    world, content, hero = fields
    coin = hero.wealth
    _work(world, hero, "farm_fields")
    assert hero.wealth == pytest.approx(coin)


def test_a_computer_workers_shift_is_the_same_as_ever(fields):
    world, content, hero = fields
    npc = next(n for n in world.npcs.values() if not n.controlled_by)
    action = content.actions["farm_fields"]
    assert not rules.gathers(action, npc) and not rules.is_make(content.actions["craft_weapon"], npc)
    result = rules.apply_effects(action, npc, None, world, random.Random(2))
    assert "gathered" not in result and not npc.inventory.get("grain")


def test_rare_finds_follow_the_trade_a_villager_has_a_small_chance_and_others_none(fields):
    world, content, hero = fields
    cfg = content.config["work"]
    cfg["finds"]["farm_fields"] = [{"item": "herbs", "qty": 2, "chance": 1.0}]
    assert gathering.find_share(content, hero, "farm_fields") == 0.25                         # the villager: a small share
    hero.cls = "farmer"
    assert gathering.find_share(content, hero, "farm_fields") == 1.0 and gathering.find_share(content, hero, "mine_ore") == 0.0   # a farmer's fields, not a smith's ore
    hero.cls = "estate_master"
    assert gathering.find_share(content, hero, "farm_fields") == 1.0                          # the epic of the trade
    hero.cls = "fighter"
    assert gathering.find_share(content, hero, "farm_fields") == 0.0
    hero.cls = "farmer"
    got = gathering.gather(world, content, hero, content.actions["farm_fields"], {"grain": 4}, random.Random(3))
    assert got["finds"] == {"herbs": 2} and hero.inventory["herbs"] == 2 and "rare find: 2 herbs" in gathering.text(got)


def test_every_player_can_work_every_kind_of_gathering_whatever_their_class(fields):
    world, content, hero = fields
    from worldgod.agents import available_actions
    assert {"farm_fields", "mine_ore", "hunt_game", "fish_river"} <= set(available_actions(hero, world, content))


# --- making ----------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def bench():
    world, content, hero = _world("blacksmith", 14)
    _at(world, hero, "smithy")
    hero.wealth = 100.0
    world.cycle = 120
    yield world, content, hero
    session._state["characters"].clear()


def _stash(world, hero):
    return [g for g in world.gear.values() if g.owner == hero.id and g.maker == hero.id]


def test_a_recipe_uses_the_pack_first_and_buys_the_shortfall_at_the_regions_price(bench):
    world, content, hero = bench
    hero.inventory["iron"] = 1.0
    stock = sum(r.stock.get("iron", 0.0) for r in world.regions.values())
    plan = making.plan(world, content, hero, {"iron": 2, "coal": 1})
    rows = {r["item"]: r for r in plan["rows"]}
    assert rows["iron"]["use"] == 1 and rows["iron"]["buy"] == 1 and rows["coal"]["buy"] == 1
    assert plan["cost"] == pytest.approx(rows["iron"]["cost"] + rows["coal"]["cost"]) and plan["cost"] > 0
    coin = hero.wealth
    full = making.plan(world, content, hero, content.actions["craft_weapon"]["effects"]["region_consume"])
    session.queue_action(PLAYER, "craft_weapon", None)
    session._advance(1)
    assert not hero.inventory.get("iron") and hero.wealth == pytest.approx(coin - full["cost"])   # the pack's iron went first and the coin was paid as the work began, at the price shown
    session._advance(21)
    assert len(_stash(world, hero)) == 1
    assert full["cost"] > 0 and hero.wealth == pytest.approx(coin - full["cost"])           # and the coin paid is the price of what was bought, no more
    assert sum(r.stock.get("iron", 0.0) for r in world.regions.values()) < stock + 1e-9


def test_the_piece_goes_to_the_stash_with_the_makers_name_and_not_to_the_ground(bench):
    world, content, hero = bench
    for item, n in (("iron", 2), ("coal", 1), ("lumber", 1)):
        hero.inventory[item] = float(n)
    coin = hero.wealth
    _work(world, hero, "craft_weapon")
    [piece] = _stash(world, hero)
    assert piece.stowed and piece.owner == hero.id and not piece.listed and piece.region == hero.region
    assert hero.wealth == pytest.approx(coin)                                              # all from the pack: nothing bought, and no customer paid
    assert "is in your stash, made by Tess" in [e.text for e in world.events if e.actor == hero.id][-1]
    from worldgod import equipment
    assert equipment.piece(world, content, hero, piece)["made_by"] == "Tess"


def test_there_is_no_partial_make_a_refusal_names_what_is_missing_and_takes_nothing(bench):
    world, content, hero = bench
    hero.inventory["iron"] = 1.0
    hero.wealth = 1.0
    entry = next(e for e in player_menu(world, content, hero, adventure=True) if e["action"] == "craft_weapon")
    assert not entry["eligible"] and "you lack" in entry["reason"] and "coin" in entry["reason"]
    with pytest.raises(ValueError):
        session.queue_action(PLAYER, "craft_weapon", None)
    assert hero.inventory["iron"] == 1.0 and hero.wealth == 1.0 and not _stash(world, hero)
    hero.wealth = 100.0
    for r in world.regions.values():
        r.stock["coal"] = 0.0
    assert "no coal to sell you" in making.refusal(world, content, hero, content.actions["craft_weapon"])


def test_a_recipe_takes_the_benchs_time_and_its_piece_comes_at_the_end(bench):
    world, content, hero = bench
    for item, n in (("iron", 2), ("coal", 1), ("lumber", 1)):
        hero.inventory[item] = float(n)
    session.queue_action(PLAYER, "craft_weapon", None)
    session._advance(1)
    assert hero.shift and not _stash(world, hero)
    session._advance(21)
    assert len(_stash(world, hero)) == 1


def test_a_computer_smith_still_leaves_the_piece_on_the_ground(bench):
    world, content, hero = bench
    smith = next(n for n in world.npcs.values() if n.archetype == "blacksmith" and not n.controlled_by)
    before = set(world.gear)
    made = gear.forge(world, smith, "medium_martial", "iron", random.Random(4), None)
    assert made.owner is None and made.listed is not None and not made.stowed and made.maker == smith.id and made.id not in before


def test_the_make_window_lists_recipes_with_inputs_odds_and_the_pieces_it_could_make(bench):
    world, content, hero = bench
    hero.inventory["iron"] = 1.0
    view = making.view(world, content, hero)
    assert not view["refusal"] and view["coin"] == 100 and any(r["id"] == "craft_weapon" for r in view["recipes"])
    row = next(r for r in view["recipes"] if r["id"] == "craft_weapon")
    assert row["can"] and {i["item"] for i in row["inputs"]} == {"iron", "coal", "lumber"} and row["time"]["beats"] == 20
    out = making.detail(world, content, hero, "craft_weapon")
    assert out["cap"] == gear.quality_cap(content, hero.level) and abs(sum(o["share"] for o in out["odds"]) - 1.0) < 1e-6
    assert out["pieces"] and all(p["best"]["amount"] >= p["worst"]["amount"] for p in out["pieces"]) and out["mark"] == "Tess"
    with pytest.raises(ValueError):
        making.detail(world, content, hero, "craft_cloak")      # the tailor's, not the smith's


def test_the_make_window_row_is_there_for_a_maker_and_says_why_not_for_anyone_else(bench):
    world, content, hero = bench
    entry = next(e for e in player_menu(world, content, hero, adventure=True) if e["action"] == "workbench")
    assert entry["eligible"]
    assert next(e for e in player_menu(world, content, hero, adventure=True) if e["action"] == "craft_weapon").get("unlisted")   # the window does it
    hero.cls = "villager"
    hero.archetype = "villager"
    world.memo_clear() if hasattr(world, "memo_clear") else None
    assert "knows no craft" in making.window_refusal(world, content, hero)
    assert making.view(world, content, hero)["refusal"]


def test_the_masterwork_chance_shows_in_the_odds(bench):
    world, content, hero = bench
    plain = making.detail(world, content, hero, "craft_weapon")
    from worldgod.skills import passive_total
    odds = making._odds(content, "C", 0.5)
    assert abs(sum(o["share"] for o in odds) - 1.0) < 1e-6 and odds[0]["share"] > making._odds(content, "C", 0.0)[0]["share"]
    assert plain["masterwork"] == passive_total(world, hero, "craft")


# --- saves -----------------------------------------------------------------------------------------------------------------------------------------

def test_an_older_save_gets_the_worker_pipeline_from_the_current_content():
    world, content, hero = _world()
    from worldgod.content import load_content
    now = load_content(CONTENT_DIR)
    for key in ("work", "make"):
        world.content.config.pop(key, None)
    for key in ("farm_fields", "mine_ore", "hunt_game", "fish_river"):
        world.content.actions[key]["effects"].pop("gather", None)
    world.content.actions.pop("workbench", None)
    saves._adopt_workers(world, now)
    assert world.content.config["work"]["yield_cap"] == now.config["work"]["yield_cap"] and world.content.config["make"]["beats"] == 20
    assert world.content.actions["farm_fields"]["effects"]["gather"] == {"grain": 2}
    assert "workbench" in world.content.actions and saves.FORMAT_VERSION >= 20
    session._state["characters"].clear()


def test_a_party_setting_out_leaves_the_work_config_alone():
    # world.settings is the content's config: party.py keeps who is still walking under settings["gathering"] and drops it when no one is,
    # so the worker config must not share that key (it was `gathering` before; a party's follow wiped it and the next shift raised KeyError)
    world, content, hero = _world()
    from worldgod import party
    assert world.settings is content.config
    before = dict(content.config["work"])
    party._set_gathering(world, hero.id, {})
    party.follow(world, content)
    assert content.config["work"] == before and "gathering" not in world.settings
