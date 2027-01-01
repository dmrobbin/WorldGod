"""G14 T37: the guild board's quests for players (quests.py, content/quests.yaml). A quest is a name, goals and a reward, and sometimes a time limit or a failure condition and a penalty.

Phase 1, the record and its life: the store (`World.adv_quests`, a different thing from the world-mode `World.quests`), save format 14 and its migration, the coin (the reward is set aside from a
named payer when the quest is taken, the deposit goes in with it, and the books balance at every step), the lifecycle (offered, active, done, failed, abandoned), players only.
Phase 2, the goal kinds: kill (a hunt, a labyrinth fight), clear, deliver, reach. Phase 3, the board (a stream of its own, a few notices for a rank, refreshed on a schedule), the window
(reads only), the menu, the Journal, and the lines the player is told."""
import copy
import random
from pathlib import Path

import pytest

from test_g14_t31_trade import _snapshot, _stage
from test_sign_on_flow import PLAYER
from test_ranks_and_xp import combat_people
from worldgod import counter, creation, encounters, expedition, gear, locations, quests, saves, session, wild
from worldgod.content import build_world, load_content
from worldgod.money import total_coin, treasury_of, _balance, _set
from worldgod.rules import coin_of

PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


def _board():
    """The character at the guild hall, with plenty of coin."""
    world, content, hero = _stage("guild_hall", wealth=500.0)
    hero.guild_card = counter.guild_of(world, hero.region).id   # signed on: the board is the guild's, for its members
    return world, content, hero


def _offer(world, content, hero, template: str):
    found = next((q for q in quests.offers(world, content, hero) if q.template == template), None)
    assert found is not None, f"{template} is not on the board: {[q.template for q in quests.offers(world, content, hero)]}"
    return found


def _take(world, content, hero, template: str):
    """Take a quest by its template through the menu, as the window does (the board is made wide enough that the draw does not decide the test)."""
    content.config["quests"]["slots"] = 20
    offer = _offer(world, content, hero, template)
    session.interact(PLAYER, "quest_accept", None, {"quest": offer.id})
    return world.adv_quests[offer.id]


def _plain_world(player="q37", level=15, cls="fighter"):
    """A world of its own with a player's character in it who has no seat in the session, so a fight is played out by the engine and does not wait on a page."""
    content = load_content(CONTENT_DIR)
    world = build_world(content, "q37-world")
    hero, _ = creation.make_into(world, content, {"name": "Tess", "classes": [cls], "level": level}, f"{player}-character-x", "capital", player_id=player)
    return world, content, hero


def _active(world, content, hero, template: str) -> "quests.Quest":
    """A quest of this template already taken by the character (the hooks are what is tested here, not the board)."""
    guild = counter.guild_of(world, hero.region)
    quest = quests._make(world, content, guild, template, f"{guild.id}:0:F:{template}", 0)
    quest.taker, quest.status, quest.accepted = hero.id, "active", world.cycle
    world.adv_quests[quest.id] = quest
    return quest


def _ledger(world):
    return total_coin(world) - (world.coin_minted - world.coin_burned)


# --- phase 1: the record, its store and its saves ------------------------------------------------------------------------------------------------

def test_a_new_world_has_an_empty_quest_store_apart_from_the_world_mode_commission():
    world, content, hero = _board()
    assert world.adv_quests == {} and isinstance(world.quests, list), "the two stores do not mix"
    assert content.quests and set(content.quests) >= {"slime_cull", "first_floor", "red_tide"}


def test_the_content_is_consistent_and_a_bad_quest_is_named():
    content = load_content(CONTENT_DIR)
    assert quests.problems(content) == []
    bad = copy.deepcopy(content)
    bad.quests["slime_cull"]["goals"][0]["line"] = "no_such_line"
    bad.quests["slime_cull"]["reward"]["payer"] = "the king"
    bad.quests["red_tide"]["fail"] = {"condition": "sneezed"}
    found = " ".join(quests.problems(bad))
    assert "no_such_line" in found and "the king" in found and "sneezed" in found
    wording = copy.deepcopy(content)
    wording.quests["slime_cull"]["text"] = "A blow for the guild."
    assert any("blow" in p for p in quests.problems(wording))


def test_the_save_format_is_14_with_a_step_from_13():
    assert saves.FORMAT_VERSION >= 14 and 13 in saves.MIGRATIONS and saves.MIGRATIONS[13]


def test_a_taken_quest_survives_a_save_and_a_load_with_its_escrow(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = _board()
    quest = _take(world, content, hero, "first_floor")
    assert quest.deposit_held == 12.0 and quest.reward_held == 120.0
    saves.save(world, "quest-round")
    loaded = saves.load("quest-round", content)
    assert loaded.migrated_from == saves.FORMAT_VERSION
    again = loaded.world.adv_quests[quest.id]
    assert (again.status, again.taker, again.goals, again.reward_held, again.deposit_held, again.deadline) == (quest.status, quest.taker, quest.goals, 120.0, 12.0, quest.deadline)
    assert total_coin(loaded.world) == pytest.approx(total_coin(world))


def test_a_format_13_save_loads_with_an_empty_store_and_the_content_it_needs(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = _board()
    del world.__dict__["adv_quests"]
    world.content.quests = None
    world.content.config.pop("quests", None)
    for aid in ("quest_board", "quest_accept", "quest_abandon", "quest_turn_in"):
        world.content.actions.pop(aid, None)
    monkeypatch.setattr(saves, "FORMAT_VERSION", 13)
    saves.save(world, "old13")
    monkeypatch.setattr(saves, "FORMAT_VERSION", 14)
    loaded = saves.load("old13", load_content(CONTENT_DIR))   # the current content is a copy of its own: the world's content is the one stripped above
    assert loaded.migrated_from == 13 and loaded.world.adv_quests == {}
    mine = loaded.world.content
    assert mine.quests and mine.config["quests"]["slots"] == 3 and {"quest_board", "quest_accept"} <= set(mine.actions)
    bare = saves.load("old13")   # without content: the world still loads, with the empty store and nothing to post
    assert bare.world.adv_quests == {}


# --- the coin ---------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("template,payer", [("iron_for_the_forge", "guild"), ("first_floor", "region")])
def test_the_reward_is_set_aside_from_the_named_payer_when_the_quest_is_taken_and_no_coin_is_made(template, payer):
    world, content, hero = _board()
    content.config["quests"]["slots"] = 20
    owed = _offer(world, content, hero, template)
    account = quests._payer(world, owed.region, payer)
    before, minted, ledger = _balance(world, account), world.coin_minted, _ledger(world)
    quest = _take(world, content, hero, template)
    assert _balance(world, account) == pytest.approx(before - quest.reward["coin"]) and quest.reward_held == quest.reward["coin"]
    assert quest.reward["payer"] == payer and world.coin_minted == minted and _ledger(world) == pytest.approx(ledger)


def test_a_quest_the_payer_cannot_cover_is_not_posted_and_cannot_be_taken():
    world, content, hero = _board()
    guild = counter.guild_of(world, hero.region)
    content.config["quests"]["slots"] = 20
    assert any(q.template == "iron_for_the_forge" for q in quests.offers(world, content, hero))
    guild.purse = 29.0
    assert not [q for q in quests.offers(world, content, hero) if q.reward["payer"] == "guild" and q.reward["coin"] > 29.0]
    assert quests.refusal(world, content, hero, "accept", f"{guild.id}:{quests.period_of(world, content)}:F:iron_for_the_forge") == "that quest is not on the board"


def test_a_deposit_is_taken_on_accept_and_comes_back_when_it_is_turned_in():
    world, content, hero = _board()
    hero.inventory = {"iron": 5.0}
    quest = _take(world, content, hero, "first_floor")
    assert hero.wealth == pytest.approx(500.0 - 12.0) and quest.deposit_held == 12.0
    quest.goals[0]["have"] = 1
    ledger, minted = _ledger(world), world.coin_minted
    text = " ".join(e["text"] for e in session.interact(PLAYER, "quest_turn_in", None, {"quest": quest.id})["events"])
    assert quest.status == "done" and quest.reward_held == 0 and quest.deposit_held == 0
    assert hero.wealth == pytest.approx(500.0 - 12.0 + 12.0 + 120.0) and "paid 120 coin and 40 experience" in text and "deposit of 12 coin back" in text
    assert _ledger(world) == pytest.approx(ledger) and world.coin_minted == minted


def test_a_failed_quest_forfeits_the_deposit_and_the_reward_goes_back_to_the_payer():
    world, content, hero = _board()
    quest = _take(world, content, hero, "first_floor")
    payer = quests._payer(world, quest.region, "region")
    drawn = _balance(world, payer)
    ledger = _ledger(world)
    world.cycle = quest.deadline
    quests.sweep(world, content, world.cycle)
    assert quest.status == "failed" and quest.note == "the time ran out" and quest.closed == world.cycle
    assert hero.wealth == pytest.approx(500.0 - 12.0), "the deposit is lost"
    assert _balance(world, payer) == pytest.approx(drawn + 120.0 + 12.0) and _ledger(world) == pytest.approx(ledger)
    assert quest.reward_held == 0 and quest.deposit_held == 0


def test_a_fine_is_paid_to_the_payer_from_what_the_character_has_and_no_more():
    world, content, hero = _board()
    hero.rank = "E"   # a rank E quest: the character is promoted to see it
    quest = _take(world, content, hero, "red_tide")
    assert quest.penalty == {"coin": 15.0}
    hero.wealth = 4.0
    world.coin_burned += 0.0
    ledger = _ledger(world)
    quests.on_wiped(world, content, hero)
    assert quest.status == "failed" and hero.wealth == 0.0 and _ledger(world) == pytest.approx(ledger)
    assert "a fine of 4 coin is paid" in " ".join(e.text for e in world.events if e.kind == "quest")


def test_giving_a_quest_up_loses_the_deposit_and_the_reward_goes_back():
    world, content, hero = _board()
    quest = _take(world, content, hero, "first_floor")
    ledger = _ledger(world)
    text = " ".join(e["text"] for e in session.interact(PLAYER, "quest_abandon", None, {"quest": quest.id})["events"])
    assert quest.status == "abandoned" and hero.wealth == pytest.approx(488.0) and "deposit of 12 coin is lost" in text
    assert _ledger(world) == pytest.approx(ledger) and quest.reward_held == 0 and quest.deposit_held == 0
    with pytest.raises(ValueError, match="not one of your active quests"):
        session.interact(PLAYER, "quest_abandon", None, {"quest": quest.id})


def test_a_taken_quest_is_not_offered_again_this_period_and_a_second_take_is_refused():
    world, content, hero = _board()
    quest = _take(world, content, hero, "iron_for_the_forge")
    assert quest.id not in {q.id for q in quests.offers(world, content, hero)}
    assert quests.refusal(world, content, hero, "accept", quest.id) == "you have already taken that quest"


def test_a_character_who_is_poor_cannot_put_down_the_deposit():
    world, content, hero = _board()
    hero.wealth = 5.0
    content.config["quests"]["slots"] = 20
    offer = _offer(world, content, hero, "first_floor")
    assert quests.refusal(world, content, hero, "accept", offer.id) == "the deposit is 12 coin and you carry 5"
    with pytest.raises(ValueError, match="the deposit is 12 coin"):
        session.interact(PLAYER, "quest_accept", None, {"quest": offer.id})
    assert world.adv_quests == {}


def test_the_number_of_quests_carried_is_limited():
    world, content, hero = _board()
    content.config["quests"]["slots"] = 8
    content.config["quests"]["max_active"] = 2
    for name in ("guild", "region"):
        _set(world, quests._payer(world, hero.region, name), 5000.0)   # the payers are rich enough that the purses do not decide the test
    taken = 0
    for q in quests.offers(world, content, hero)[:3]:
        if quests.refusal(world, content, hero, "accept", q.id):
            assert "you already carry 2 quests" in quests.refusal(world, content, hero, "accept", q.id)
            break
        session.interact(PLAYER, "quest_accept", None, {"quest": q.id})
        taken += 1
    assert taken == 2


# --- players only -----------------------------------------------------------------------------------------------------------------------------------

def test_no_computer_person_takes_a_quest_and_the_board_is_not_theirs():
    world, content, hero = _board()
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.region == hero.region)
    assert quests.gate(world, content, cpu) == "only a player's character takes the guild's quests"
    assert quests.offers(world, content, cpu) == []
    from worldgod import agents
    for aid in ("quest_board", "quest_accept", "quest_abandon", "quest_turn_in"):
        assert aid not in agents.available_actions(cpu, world, content)
        assert aid in agents.available_actions(hero, world, content)


def test_with_the_location_model_dormant_the_content_still_checks_and_the_board_skips_place_quests():
    content = load_content(CONTENT_DIR)
    content.places = None
    assert quests.problems(content) == []
    assert not any(any(g["kind"] == "reach" and g.get("place_kind") for g in content.quests[t]["goals"]) for t in quests._eligible_templates(content, "F"))
    assert "next_region" in quests._eligible_templates(content, "F")
    off = load_content(CONTENT_DIR)
    off.config["location"]["enabled"] = False
    assert quests.problems(off) == [] and "temple_errand" not in quests._eligible_templates(off, "F")
    off.quests["temple_errand"]["goals"][0]["place_kind"] = ""
    assert "reach goal" in " ".join(quests.problems(off))


def test_a_character_who_has_not_signed_on_with_the_guild_is_told_to_first():
    world, content, hero = _board()
    hero.guild_card = ""
    assert quests.gate(world, content, hero) == "sign on with the guild first"
    assert quests.offers(world, content, hero) == []
    view = quests.view(world, content, hero)
    assert view["refusal"] == "sign on with the guild first"
    hero.guild_card = counter.guild_of(world, hero.region).id
    assert quests.gate(world, content, hero) == "" and quests.offers(world, content, hero)


# --- the goals --------------------------------------------------------------------------------------------------------------------------------------

def test_a_kill_goal_counts_the_line_in_a_real_hunt_and_says_how_far_it_is():
    world, content, hero = _plain_world(level=15)
    quest = _active(world, content, hero, "slime_cull")
    rep = {**wild._member(content, "blue_slime", None, 1, ""), "band": "near", "warning": "", "adds": []}
    assert encounters.settle(world, content, hero, rep, random.Random("kill"), "{name} meets a {foe}.") == "party"
    assert quest.goals[0]["have"] == 1
    told = [e.text for e in world.events if e.kind == "quest" and e.actor == hero.id]
    assert told == ["Slime Cull: 1 of 5 (kill 5 blue slimes)."]
    other = {**wild._member(content, "red_slime", None, 1, ""), "band": "near", "warning": "", "adds": []}
    assert encounters.settle(world, content, hero, other, random.Random("kill2"), "{name} meets a {foe}.") == "party"
    assert quest.goals[0]["have"] == 1, "another line does not count"


def test_a_group_counts_each_creature_that_fell_and_the_goal_stops_at_its_need():
    world, content, hero = _board()
    quest = _take(world, content, hero, "slime_cull")
    quests.on_kills(world, content, hero, ["blue_slime"] * 4 + ["red_slime"])
    assert quest.goals[0]["have"] == 4
    quests.on_kills(world, content, hero, ["blue_slime"] * 4)
    assert quest.goals[0]["have"] == 5
    told = [e.text for e in world.events if e.kind == "quest"]
    assert told[-2:] == ["Slime Cull: done (kill 5 blue slimes).", "Slime Cull is ready to turn in at the guild board in " + world.regions[quest.region].name + "."]


def test_a_labyrinth_fight_counts_lines_for_the_players_standing_and_a_flat_monster_counts_for_nothing():
    world, content, hero = _board()
    quest = _take(world, content, hero, "slime_cull")
    quests.on_kills(world, content, hero, ["", "", "blue_slime"])
    assert quest.goals[0]["have"] == 1
    cpu = next(n for n in world.npcs.values() if not n.controlled_by)
    quests.on_kills(world, content, cpu, ["blue_slime"])
    assert quest.goals[0]["have"] == 1


def test_clearing_a_dungeon_counts_for_the_players_who_come_out_and_only_at_the_rank_asked():
    from worldgod import dungeon_ops
    world, content, hero = _plain_world(level=8)
    quest = _active(world, content, hero, "first_floor")
    quest.goals[0]["params"]["rank"] = "E"
    ids = combat_people(world, content, 3, level=8, rank="E")
    hero.rank = "E"
    for who in [hero] + [world.npcs[i] for i in ids]:
        who.inventory["potion"] = 2.0
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "q-clear", created=0)
    party = expedition.form_party(world, content, [hero.id] + ids)
    record = expedition.run(world, content, dungeon, party, random.Random(4), cycle=world.cycle)
    if record["outcome"] != "cleared":
        pytest.skip(f"this party did not clear it ({record['outcome']})")
    assert quest.goals[0]["have"] == 1
    assert [e.text for e in world.events if e.kind == "quest"][-1].startswith("Clear the Lowest Hole is ready to turn in")
    quests.on_clear(world, content, hero, "E")
    assert quest.goals[0]["have"] == 1, "a goal stops at its need"


def test_a_clear_below_the_rank_asked_does_not_count_and_one_above_does():
    world, content, hero = _board()
    content.quests["supply_run"]["rank"] = "F"
    quest = _take(world, content, hero, "supply_run")
    quest.goals[1]["params"]["rank"] = "E"
    quests.on_clear(world, content, hero, "F")
    assert quest.goals[1]["have"] == 0
    quests.on_clear(world, content, hero, "D")
    assert quest.goals[1]["have"] == 1


def test_a_party_wiped_out_fails_the_quest_that_fails_on_it():
    from worldgod import dungeon_ops
    world, content, hero = _plain_world(level=1)
    quest = _active(world, content, hero, "red_tide")
    content.config["combat"]["flee_base"] = 0.0   # no running: a party that is losing fights on
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "insects", 90, "q-wipe", created=0)
    party = expedition.form_party(world, content, [hero.id])
    record = expedition.run(world, content, dungeon, party, random.Random(1), cycle=world.cycle)
    if record["outcome"] != "wiped":
        pytest.skip(f"the lone level 1 character was not wiped ({record['outcome']})")
    assert quest.status == "failed" and quest.note == "your party was wiped out"


def test_a_delivery_is_counted_from_the_pack_and_taken_at_the_board_when_it_is_turned_in():
    world, content, hero = _board()
    hero.inventory = {"iron": 3.0}
    quest = _take(world, content, hero, "iron_for_the_forge")
    row = quests.view(world, content, hero)["active"][0]
    assert row["goals"][0]["have"] == 3 and not row["ready"] and row["turn_in"] == "not finished: hand in 5 iron"
    with pytest.raises(ValueError, match="not finished"):
        session.interact(PLAYER, "quest_turn_in", None, {"quest": quest.id})
    hero.inventory["iron"] = 7.0
    guild = world.guilds[quest.giver]
    stock = guild.stock.get("iron", 0.0)
    text = " ".join(e["text"] for e in session.interact(PLAYER, "quest_turn_in", None, {"quest": quest.id})["events"])
    assert quest.status == "done" and hero.inventory["iron"] == 2.0 and guild.stock["iron"] == stock + 5.0 and "paid 30 coin" in text


def test_a_delivered_piece_comes_from_the_pack_not_from_what_is_worn_and_goes_on_the_markets_shelf():
    world, content, hero = _board()
    quest = _take(world, content, hero, "guild_dagger")
    worn = next(g for g in gear.worn_items(world, hero.id) if g.category == "dagger") if any(g.category == "dagger" for g in gear.worn_items(world, hero.id)) else None
    for piece in [g for g in gear.by_owner(world).get(hero.id, ()) if g.category == "dagger"]:
        piece.stowed, piece.slot = False, "right_hand"   # one worn dagger: it does not count
    assert quests.view(world, content, hero)["active"][0]["goals"][0]["have"] == 0
    spare = gear.forge(world, hero, "dagger", "iron", random.Random(3))
    spare.owner, spare.stowed, spare.listed = hero.id, True, ""
    assert quests.view(world, content, hero)["active"][0]["goals"][0]["have"] == 1
    session.interact(PLAYER, "quest_turn_in", None, {"quest": quest.id})
    assert spare.owner is None and spare.listed == "market" and spare.region == quest.region and quest.status == "done"


def test_reaching_a_place_of_a_kind_and_reaching_another_region_are_found_by_the_beat():
    world, content, hero = _board()
    temple = _take(world, content, hero, "temple_errand")
    courier = _take(world, content, hero, "next_region")   # both are taken at this board, before the walk
    quests.sweep(world, content, world.cycle)
    assert temple.goals[0]["have"] == 0
    place = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == "temple")
    locations.put(world, hero, place.site, place.id)
    quests.sweep(world, content, world.cycle)
    assert temple.goals[0]["have"] == 1 and temple.status == "active"
    far = next((p for p in sorted(world.places.values(), key=lambda p: p.id) if world.zones[world.sites[p.site].zone].region != courier.region), None)
    if far is None:
        pytest.skip("this world has places in one region only")
    locations.put(world, hero, far.site, far.id)
    quests.sweep(world, content, world.cycle)
    assert courier.goals[0]["have"] == 1


def test_a_quest_with_several_goals_is_ready_only_when_every_goal_is_met():
    world, content, hero = _board()
    content.quests["supply_run"]["rank"] = "F"
    hero.inventory = {"hide": 4.0}
    quest = _take(world, content, hero, "supply_run")
    quests.on_kills(world, content, hero, ["green_slime"] * 3)
    quests.on_clear(world, content, hero, "F")
    assert all(g["have"] >= g["need"] for g in quest.goals if g["kind"] != "deliver")
    assert quests.goals_met(world, content, hero, quest)
    hero.inventory = {"hide": 3.0}
    assert not quests.goals_met(world, content, hero, quest)
    hero.inventory = {"hide": 4.0}
    text = " ".join(e["text"] for e in session.interact(PLAYER, "quest_turn_in", None, {"quest": quest.id})["events"])
    assert "paid 220 coin and 110 experience and 3 iron" in text and hero.inventory["iron"] >= 3.0 and hero.inventory.get("hide", 0) == 0


def test_the_fallen_and_the_late_lose_their_quests_and_the_escrow_is_released():
    world, content, hero = _board()
    quest = _take(world, content, hero, "first_floor")
    del world.npcs[hero.id]   # their purse leaves the ledger with them: what is measured is what the board does after that
    ledger = _ledger(world)
    quests.sweep(world, content, world.cycle)
    assert quest.status == "failed" and quest.note == "their character has fallen" and quest.reward_held == 0 and quest.deposit_held == 0
    assert _ledger(world) == pytest.approx(ledger)


# --- the board --------------------------------------------------------------------------------------------------------------------------------------

def test_the_board_shows_a_few_notices_for_the_rank_and_the_same_ones_to_everyone_of_it():
    world, content, hero = _board()
    first = quests.offers(world, content, hero)
    assert 1 <= len(first) <= content.config["quests"]["slots"] and {q.template for q in first} <= {t for t, s in content.quests.items() if s["rank"] == "F"}
    assert [q.id for q in quests.offers(world, content, hero)] == [q.id for q in first]


def test_a_character_of_rank_e_sees_rank_e_and_f_notices_and_never_a_higher_one():
    world, content, hero = _board()
    content.config["quests"]["slots"] = 20
    hero.rank = "E"
    seen = {content.quests[q.template]["rank"] for q in quests.offers(world, content, hero)}
    assert seen == {"E", "F"}
    hero.rank = "D"
    assert {content.quests[q.template]["rank"] for q in quests.offers(world, content, hero)} == {"D", "E"}   # (the elite hunts brought rank D notices: test_elite_hunt.py)


def test_the_board_changes_on_its_schedule_and_a_new_period_posts_new_ids():
    world, content, hero = _board()
    content.config["quests"]["slots"] = 3
    seen = {}
    for period in range(6):
        world.cycle = period * content.config["quests"]["refresh_beats"] + 5
        offered = quests.offers(world, content, hero)
        seen[period] = {q.template for q in offered}
        assert all(q.id.split(":")[1] == str(period) for q in offered) and all(q.posted == period * 480 for q in offered)
    assert len({frozenset(v) for v in seen.values()}) > 1, "the notices are not the same every time"
    world.cycle = 5
    assert {q.template for q in quests.offers(world, content, hero)} == seen[0]


def test_the_board_draws_from_a_stream_of_its_own_and_reading_it_moves_nothing():
    world, content, hero = _board()
    random.seed(11)
    state = random.getstate()
    before = _snapshot(world, hero)
    events, stored = len(world.events), dict(world.adv_quests)
    session.quests_view(PLAYER, {})
    session.quests_view(PLAYER, {})
    quests.view(world, content, hero)
    assert random.getstate() == state, "no draw from the global stream"
    assert _snapshot(world, hero) == before and len(world.events) == events and world.adv_quests == stored


def test_the_window_reads_the_board_with_every_field_the_page_shows():
    world, content, hero = _board()
    view = session.quests_view(PLAYER, {})
    assert view["refusal"] == "" and view["guild"] and view["refreshes_in"] and view["max_active"] == 3 and view["active"] == [] and view["closed"] == []
    for q in view["posted"]:
        assert {"id", "name", "text", "goals", "reward", "limit", "deposit", "fine", "condition", "penalty_text", "accept"} <= set(q)
        assert q["accept"]["ok"] and q["goals"][0]["text"] and q["reward"]["words"]
    deposit = next((q for q in view["posted"] if q["deposit"]), None)
    if deposit:
        assert "deposit of" in deposit["penalty_text"] and deposit["limit"]


def test_a_character_away_from_a_guild_gets_a_refusal_not_a_board():
    world, content, hero = _stage("market")
    view = quests.view(world, content, hero)
    assert view["posted"] == [] or view["refusal"] == ""
    menu = {e["action"]: e for e in session.player_view(PLAYER)["menu"]}
    assert not menu["quest_board"]["eligible"] and "guild" in menu["quest_board"]["reason"]


def test_the_menu_has_one_quest_board_row_and_the_three_operations_unlisted():
    world, content, hero = _board()
    menu = session.player_view(PLAYER)["menu"]
    rows = {e["action"]: e for e in menu if e["action"].startswith("quest_")}
    assert set(rows) == {"quest_board", "quest_accept", "quest_abandon", "quest_turn_in"}
    assert rows["quest_board"]["eligible"] and not rows["quest_board"].get("unlisted")
    assert all(rows[a].get("unlisted") for a in ("quest_accept", "quest_abandon", "quest_turn_in"))
    assert "quests" in session.MENU_VIEWS


def test_a_quest_that_is_not_on_the_board_is_refused_with_the_boards_words_and_nothing_changes():
    world, content, hero = _board()
    before = _snapshot(world, hero)
    with pytest.raises(ValueError, match="that quest is not on the board"):
        session.interact(PLAYER, "quest_accept", None, {"quest": "guild-capital:99:F:slime_cull"})
    with pytest.raises(ValueError, match="not one of your active quests"):
        session.interact(PLAYER, "quest_turn_in", None, {"quest": "nope"})
    assert _snapshot(world, hero) == before and world.adv_quests == {}


def test_taking_a_quest_takes_no_time_and_says_what_was_taken():
    world, content, hero = _board()
    cycle = world.cycle
    offer = _offer(world, content, hero, "first_floor")
    out = session.interact(PLAYER, "quest_accept", None, {"quest": offer.id})
    assert world.cycle == cycle
    text = out["events"][0]["text"]
    assert "took a quest from the board" in text and "Clear the Lowest Hole" in text and "a deposit of 12 coin put down" in text and "2 days to do it" in text


# --- the journal and the goal line ----------------------------------------------------------------------------------------------------------------------

def test_the_journal_lists_active_and_ended_quests_and_the_goal_line_points_at_the_next_step():
    world, content, hero = _board()
    hero.inventory = {}
    quest = _take(world, content, hero, "slime_cull")
    journal = session.journal_view(PLAYER)
    assert journal["quests"][0]["name"] == "Slime Cull" and journal["quests"][0]["goals"][0]["have"] == 0
    quest_goal = next(g for g in journal["goals"] if g["id"] == f"quest:{quest.id}")
    assert quest_goal["text"] == "Slime Cull: kill 5 blue slimes (0 of 5)"
    quests.on_kills(world, content, hero, ["blue_slime"] * 5)
    goals = session.journal_view(PLAYER)["goals"]
    ready = next(g for g in goals if g["id"] == f"quest:{quest.id}")
    assert ready["text"] == "Turn in Slime Cull at the guild board" and ready["step"]["action"] == "quest_board"
    session.interact(PLAYER, "quest_turn_in", None, {"quest": quest.id})
    after = session.journal_view(PLAYER)["quests"]
    assert after[0]["status"] == "done" and not any(g["id"].startswith("quest:") for g in session.journal_view(PLAYER)["goals"])


def test_the_journal_has_no_quests_section_until_a_quest_is_taken():
    world, content, hero = _board()
    assert "quests" not in session.journal_view(PLAYER)


def test_progress_completion_and_failure_each_reach_the_players_story():
    world, content, hero = _board()
    quest = _take(world, content, hero, "first_floor")
    quests.on_clear(world, content, hero, "F")
    world.cycle = quest.deadline + 3
    quests.sweep(world, content, world.cycle)
    kinds = [(e.kind, e.actor) for e in world.events if e.kind == "quest"]
    assert kinds and all(actor == hero.id for _, actor in kinds)
    from worldgod import story
    assert story.group_of("quest") == "people"
    rows = session._event_rows(world, [e for e in world.events if e.kind == "quest"])
    assert any("ready to turn in" in r["text"] for r in rows)


def test_a_failed_quest_by_time_says_why_and_what_it_cost():
    world, content, hero = _board()
    quest = _take(world, content, hero, "first_floor")
    world.cycle = quest.deadline
    quests.sweep(world, content, world.cycle)
    assert [e.text for e in world.events if e.kind == "quest"][-1] == "Quest failed: Clear the Lowest Hole, because the time ran out, your deposit of 12 coin is lost."
    row = quests.view(world, content, hero)["closed"][0]
    assert row["status"] == "failed" and row["note"] == "the time ran out"


# --- the page ------------------------------------------------------------------------------------------------------------------------------------------

def test_the_page_wiring_and_the_quest_classes_exist():
    html = (PLAYER_DIR / "index.html").read_text(encoding="utf-8")
    shell = (PLAYER_DIR / "shell.js").read_text(encoding="utf-8")
    css = (PLAYER_DIR / "player.css").read_text(encoding="utf-8")
    js = (PLAYER_DIR / "screen_quests.js").read_text(encoding="utf-8")
    assert 'id="win-quests"' in html and "/play/screen_quests.js" in html and 'id="win-journal-quests"' in html and 'id="journalQuests"' in html
    assert shell.count("win-quests") == 2 and shell.count("win-journal-quests") == 3
    assert "WG.openQuests(entry" in (PLAYER_DIR / "screen_class.js").read_text(encoding="utf-8")
    assert "'quest_board'" in (PLAYER_DIR / "screen_location.js").read_text(encoding="utf-8")
    for cls in ("qb-goals", "qb-confirm", "qb-tick"):
        assert f".{cls}" in css and cls in js + (PLAYER_DIR / "screen_journal.js").read_text(encoding="utf-8")
    assert "quest_accept" in js and "quest_turn_in" in js and "quest_abandon" in js and "qbGiveUpYes" in js
    assert "const blocked = !!q.turn_in" in js and "(blocked || busy ? ' disabled' : '')" in js, "Turn in is off only while the board says why it cannot be done"


def test_the_player_text_of_the_quests_says_attack_never_blow():
    content = load_content(CONTENT_DIR)
    words = " ".join(f"{s['name']} {s['text']}" for s in content.quests.values()) + " ".join(a.get("help", "") + a.get("verb", "") for k, a in content.actions.items() if k.startswith("quest_"))
    assert "blow" not in words.lower()
    assert 6 <= len(content.quests) <= 16 and {g["kind"] for s in content.quests.values() for g in s["goals"]} == {"kill", "clear", "deliver", "reach", "elite"}   # (elite: test_elite_hunt.py)
    assert {s["rank"] for s in content.quests.values()} == {"F", "E", "D", "C", "B"}   # (D to B: the elite hunts)
    assert any(s.get("fail", {}).get("deadline_beats") and s.get("penalty", {}).get("deposit") for s in content.quests.values())
