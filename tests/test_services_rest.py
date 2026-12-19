"""G4 S3 and S4: sleeping and resting at the inn, treating wounds at the infirmary, drinking a potion (docs/SERVICES_G4.md)."""
import random
from pathlib import Path

import pytest

from worldgod import agents, costs, locations, rules, session, sleeping, work
from worldgod.healing import missing_hp, wounds

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"


@pytest.fixture(scope="module")
def town():
    session.start(CONTENT_DIR, "services", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.set_mode("world")
    session.advance(110)  # the middle of the morning
    session.create_character("p1", {"name": "Hero", "classes": ["swordsman"]})
    hero = world.npcs[session._state["characters"]["p1"]]
    yield world, content, hero
    session._state["characters"].clear()


def _go(world, hero, kind):
    place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == kind)
    locations.put(world, hero, CAPITAL, place)
    locations.invalidate(world)
    hero.shift = None
    hero.asleep_until = -1
    return place


def _row(world, content, hero, action):
    return next(e for e in session.player_view("p1")["menu"] if e["action"] == action)


def _finish(world, content, hero):
    until = hero.shift["until"]
    work.finish_shifts(world, content, until - 1)
    assert hero.shift is not None
    work.finish_shifts(world, content, until)
    assert hero.shift is None


# --- S3: the inn ---------------------------------------------------------------------------------------------------------------------

def test_the_inn_offers_a_night_an_hours_rest_and_to_stop_playing_each_with_its_time_and_fee(town):
    world, content, hero = town
    inn = _go(world, hero, "inn")
    hero.wealth = 20.0
    keeper = sleeping.keeper_of(world, inn)
    assert keeper is not None
    night, hour, off = (_row(world, content, hero, a) for a in ("sleep_at_inn", "rest_at_inn", "log_off"))
    assert night["eligible"] and night["intent"] == {"kind": "sleep", "at": "inn"} and night["cost"]["coin"] == sleeping.fee(content)
    assert night["time"]["beats"] > hour["time"]["beats"] == costs.beats_of(content, "rest_at_inn")
    assert hour["eligible"] and hour["cost"]["coin"] == content.config["location"]["rest_hour"]["fee"] and hour["where"] == "inn" and hour["group"] == "service"
    assert off["eligible"] and off["intent"] == {"kind": "log_off"}
    assert "until" in night["verb"]


def test_away_from_an_inn_every_sleep_verb_says_where_to_go(town):
    world, content, hero = town
    _go(world, hero, "square")
    for action in ("sleep_at_inn", "rest_at_inn", "log_off"):
        row = _row(world, content, hero, action)
        assert not row["eligible"] and row["missing"], action
        assert row["next_step"] and row["next_step"]["kind"] in ("move", "info"), action


def test_an_inn_with_no_keeper_says_so_and_where_a_kept_one_is(town):
    world, content, hero = town
    inn = _go(world, hero, "inn")
    hero.wealth = 20.0
    staff = [n for n in world.npcs.values() if n.workplace == inn]
    others = [p for p in world.sites[CAPITAL].places if world.places[p].kind == "inn" and p != inn and sleeping.keeper_of(world, p)]
    for n in staff:
        n.workplace = ""
    try:
        assert sleeping.keeper_of(world, inn) is None
        for action in ("sleep_at_inn", "rest_at_inn"):
            row = _row(world, content, hero, action)
            assert not row["eligible"] and any("keeps" in m["label"] for m in row["missing"]), action
            if others:
                assert row["next_step"] and row["next_step"]["kind"] == "move"
    finally:
        for n in staff:
            n.workplace = inn


def test_an_hours_rest_pays_the_keeper_holds_the_character_and_gives_back_a_share(town):
    world, content, hero = town
    inn = _go(world, hero, "inn")
    hero.wealth = 20.0
    _, most = wounds(world, hero)
    hero.hp = 1.0
    keeper = sleeping.keeper_of(world, inn)
    before, paid_before = hero.wealth, keeper.wealth
    result = rules.apply_effects(content.actions["rest_at_inn"], hero, None, world, random.Random(1))
    assert result["rest_until"] and hero.shift["kind"] == "rest" and hero.wealth == before - 0.5 and keeper.wealth == paid_before + 0.5
    assert hero.hp == 1.0  # nothing yet
    _finish(world, content, hero)
    share = content.config["location"]["rest_hour"]["heal"]
    assert hero.hp == pytest.approx(1.0 + share * most)
    assert rules.requirements_met(content.actions["rest_at_inn"], hero, world, None) is None


def test_a_character_who_cannot_pay_for_the_hour_is_told_what_it_costs(town):
    world, content, hero = town
    _go(world, hero, "inn")
    hero.wealth = 0.1
    row = _row(world, content, hero, "rest_at_inn")
    assert not row["eligible"]
    coin = next(m for m in row["missing"] if m["what"] == "coin")
    assert coin["need"] == 0.5 and coin["have"] == pytest.approx(0.1)
    assert row["next_step"] is not None


# --- S4: the healer ------------------------------------------------------------------------------------------------------------------

def test_a_healer_treats_wounds_for_a_price_by_what_is_missing_and_there_is_one_row_for_the_service(town):
    world, content, hero = town
    _go(world, hero, "infirmary")
    hero.wealth = 100.0
    hero.hp = -1.0
    well = [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "treat_wounds"]
    assert len(well) == 1 and not well[0]["eligible"] and "not hurt" in well[0]["reason"]
    hero.hp = 5.0
    gone = missing_hp(world, hero)
    rows = [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "treat_wounds"]
    assert len(rows) == 1, "one row for the service, not one for each healer"
    row = rows[0]
    price = max(content.config["healing"]["min_price"], round(gone * content.config["healing"]["price_per_hp"], 1))
    assert row["eligible"] and row["cost"]["coin"] == price and row["time"]["beats"] == costs.beats_of(content, "treat_wounds") and row["where"] == "infirmary"
    healers = [p for p in agents.player_menu(world, content, hero) if p["action"] == "buy_potion"]
    assert len(healers) == 1
    healer = world.npcs[row["target"]]
    paid, was = hero.wealth, healer.wealth
    rules.apply_effects(content.actions["treat_wounds"], hero, healer.id, world, random.Random(1))
    assert hero.shift["kind"] == "treat" and hero.wealth == pytest.approx(paid - price) and healer.wealth == pytest.approx(was + price)
    _finish(world, content, hero)
    assert missing_hp(world, hero) == 0


def test_treatment_is_refused_without_the_coin_and_says_how_much(town):
    world, content, hero = town
    _go(world, hero, "infirmary")
    hero.hp = 5.0
    hero.wealth = 0.0
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "treat_wounds")
    assert not row["eligible"] and any(m["what"] == "coin" for m in row["missing"]) and row["next_step"] is not None


def test_a_potion_can_be_drunk_outside_a_fight_and_the_menu_says_when_it_cannot(town):
    world, content, hero = town
    _go(world, hero, "square")
    item = content.config["combat"]["potion_item"]
    hero.hp = 5.0
    hero.inventory.pop(item, None)
    row = _row(world, content, hero, "drink_potion")
    assert not row["eligible"] and any("potion" in m["label"] for m in row["missing"]) and row["next_step"] is not None
    assert row["group"] == "pack" and row["where"] == "anywhere" and row["time"]["kind"] == "instant"
    hero.inventory[item] = 2
    assert _row(world, content, hero, "drink_potion")["eligible"]
    result = rules.apply_effects(content.actions["drink_potion"], hero, None, world, random.Random(1))
    assert hero.inventory[item] == 1 and hero.hp == pytest.approx(5.0 + content.config["combat"]["potion_heal"]) and result["drank"]
    hero.hp = -1.0
    assert "not hurt" in _row(world, content, hero, "drink_potion")["reason"]


def test_the_cpu_never_sees_the_new_player_verbs(town):
    world, content, hero = town
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.archetype == hero.archetype)
    assert not {"rest_at_inn", "treat_wounds", "drink_potion", "learn_class"} & set(agents.available_actions(cpu, world, content))


# --- S5: the counters ----------------------------------------------------------------------------------------------------------------

def _where(world, hero, kind):
    return _go(world, hero, kind)


def test_the_market_board_buys_what_is_carried_the_treasury_pays_less_the_tax_and_the_stock_grows(town):
    from worldgod.money import price, treasury_of, _balance
    world, content, hero = town
    _where(world, hero, "market")
    hero.shift = None
    hero.inventory = {"iron": 7.0}
    world.regions[hero.region].stock["iron"] = 50.0
    treasury = treasury_of(world, hero.region)
    world.factions[treasury[1]].treasury = 1000.0
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "sell_at_market" and e["target"] == "iron")
    tax = content.config["market"]["board"]["tax"]
    expect = 7 * price(world, hero.region, "iron") * (1 - tax)
    assert row["eligible"] and row["qty"] == 7 and "Iron" in row["verb"] and row["where"] == "market" and row["time"]["kind"] == "instant"
    assert row["cost"]["earns"] == pytest.approx(expect, abs=0.01)
    coin, held = hero.wealth, world.factions[treasury[1]].treasury
    from worldgod.money import total_coin
    total = total_coin(world)
    result = rules.apply_effects(content.actions["sell_at_market"], hero, "iron", world, random.Random(1))
    assert "iron" not in hero.inventory and hero.wealth == pytest.approx(coin + expect)
    assert world.factions[treasury[1]].treasury == pytest.approx(held - expect)
    assert world.regions[hero.region].stock["iron"] == pytest.approx(57.0)
    assert total_coin(world) == pytest.approx(total) and result["sold"]  # coin moved, none made or lost


def test_a_poor_treasury_buys_what_it_can_and_an_empty_one_says_so(town):
    from worldgod.money import treasury_of
    world, content, hero = town
    _where(world, hero, "market")
    hero.inventory = {"iron": 100.0}
    world.regions[hero.region].stock["iron"] = 50.0
    t = world.factions[treasury_of(world, hero.region)[1]]
    t.treasury = 10.0
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "sell_at_market")
    assert row["eligible"] and row["cost"]["earns"] <= 10.0 + 1e-6
    rules.apply_effects(content.actions["sell_at_market"], hero, "iron", world, random.Random(1))
    assert 0 < hero.inventory["iron"] < 100.0
    t.treasury = 0.0
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "sell_at_market")
    assert not row["eligible"] and row["missing"] and row["next_step"]


def test_away_from_the_market_a_sale_says_where_to_go_and_the_pack_lists_what_it_is_worth(town):
    from worldgod import playerview
    world, content, hero = town
    _go(world, hero, "square")
    hero.inventory = {"iron": 3.0, "healing_potion": 1}
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "sell_at_market")
    assert not row["eligible"] and row["missing"][0]["what"] == "place" and row["next_step"]["kind"] == "move"
    pack = playerview.pack(world, content, hero)
    assert [r["id"] for r in pack] == ["iron"] and pack[0]["value"] > 0 and pack[0]["label"] == "Iron"


def test_signing_on_at_the_guild_is_required_before_a_dungeon_and_gives_a_card(town):
    world, content, hero = town
    _go(world, hero, "guild_hall")
    hero.guild_card = ""
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "sign_on_guild")
    assert row["eligible"] and row["preview"]["gives"] and row["where"] == "guild_hall"
    from worldgod import refusals
    missing, step = refusals.enter_refusal(world, content, hero, next(iter(world.dungeons.values())), "sign on at the guild hall first")
    assert missing[0]["what"] == "guild" and step["kind"] == "action" and step["action"] == "sign_on_guild"  # at the counter: the step is the sign-on itself
    rules.apply_effects(content.actions["sign_on_guild"], hero, None, world, random.Random(1))
    assert hero.guild_card
    assert next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "sign_on_guild")["reason"] == "you are already signed on"


def test_the_guild_rests_a_signed_on_character_fully_for_its_fee_and_sells_camp_kits(town):
    world, content, hero = town
    _go(world, hero, "guild_hall")
    hero.wealth = 50.0
    hero.guild_card = ""
    hero.hp = 3.0
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "rest_at_guild")
    assert not row["eligible"] and row["next_step"]["action"] == "sign_on_guild"
    hero.guild_card = next(iter(world.guilds))
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "rest_at_guild")
    assert row["eligible"] and row["cost"]["coin"] == content.config["guild"]["inn_cost"]
    rules.apply_effects(content.actions["rest_at_guild"], hero, None, world, random.Random(1))
    _finish(world, content, hero)
    assert missing_hp(world, hero) == 0
    kits = hero.inventory.get("camp_kit", 0)
    rules.apply_effects(content.actions["buy_camp_kit"], hero, None, world, random.Random(1))
    assert hero.inventory["camp_kit"] == kits + 1


# --- S7 and S8: the temple and companions ---------------------------------------------------------------------------------------------

def test_praying_holds_the_character_and_gives_a_small_gift_of_experience_once_a_day(town, xp_paid):
    world, content, hero = town
    _go(world, hero, "temple")
    hero.shift = None
    row = _row(world, content, hero, "pray")
    cfg = content.config["prayer"]
    assert row["eligible"] and row["where"] == "temple" and row["time"]["beats"] == costs.beats_of(content, "pray") and row["cost"]["coin"] == 0
    day = world.cycle // 240
    for _ in range(cfg["per_day"] + 1):
        rules.apply_effects(content.actions["pray"], hero, None, world, random.Random(1))
        assert hero.shift["kind"] == "pray"
        _finish(world, content, hero)
    gifts = [x for x in xp_paid if x[0] == hero.id and x[1] == float(cfg["xp"])]
    assert len(gifts) == cfg["per_day"] and hero.prayed_day == day
    _go(world, hero, "square")
    assert not _row(world, content, hero, "pray")["eligible"] and _row(world, content, hero, "pray")["next_step"]


def test_a_character_asks_a_known_fighter_to_come_along_free_and_can_part_ways(town):
    from worldgod import party
    world, content, hero = town
    _go(world, hero, "square")
    row = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "ask_along")
    assert row["target"] is None and not row["eligible"] and row["next_step"]
    hall = _go(world, hero, "guild_hall")
    rows = [e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "ask_along" and e["target"]]
    assert rows and len(rows) <= content.config["companions"]["menu_max"]
    pick = next((e for e in rows if e["eligible"]), None)
    assert pick is not None and pick["cost"]["coin"] == 0 and pick["verb"].startswith("Ask ") and pick["target_name"] in pick["verb"]
    seq = world.instant_seq
    session.interact("p1", "ask_along", pick["target"])
    assert party.members(world, hero.id) == [pick["target"]] and world.instant_seq == seq + 1
    assert pick["target"] not in {e["target"] for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "ask_along"}
    away = next(e for e in agents.player_menu(world, content, hero, adventure=True) if e["action"] == "part_ways")
    assert away["eligible"] and away["target"] == pick["target"]
    session.interact("p1", "part_ways", pick["target"])
    assert party.members(world, hero.id) == []


# --- skip: a night is not stopped by a name ------------------------------------------------------------------------------------------

def test_a_meeting_does_not_stop_a_night_or_the_going_to_bed(town, monkeypatch):
    world, content, hero = town
    _go(world, hero, "inn")
    hero.wealth = 50.0
    session.set_mode("adventure")
    try:
        real, calls = session._watch, {"n": 0}

        ruler = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.role == "leader" and not n.controlled_by)  # someone who matters (session.who_matters)

        def meeting_every_beat(w, person, pid, look_for_dungeons=False):  # someone new turns up in each beat of the skip
            calls["n"] += 1
            if calls["n"] % 2 == 0:  # (the second look of a beat: the character has now met the ruler, as note_met would have written down)
                person.met = [*(person.met or []), ruler.id]
            return real(w, person, pid, look_for_dungeons)
        monkeypatch.setattr(session, "_watch", meeting_every_beat)
        answer = session.skip("p1", choose={"sleep": "inn"})
        assert answer["stopped_because"] == "done" and answer["beats"] > 40 and hero.asleep_until < 0
        # an awake wait is still stopped by a new face that matters
        calls["n"] = 0
        awake = session.skip("p1", until={"beats": 30})
        assert awake["stopped_because"] == "met" and awake["beats"] == 1
    finally:
        session.set_mode("world")


def test_a_bed_time_that_never_ran_does_not_outlast_a_new_choice(town):
    world, content, hero = town
    _go(world, hero, "inn")
    hero.wealth = 50.0
    session.queue_sleep("p1", "inn")
    assert session._state["moves"]["p1"].kind == "sleep"
    session.queue_action("p1", "drink_potion", None) if _row(world, content, hero, "drink_potion")["eligible"] else session.queue_action("p1", "rest_at_inn", None)
    assert "p1" not in session._state["moves"], "the bed time is replaced by the new choice"
    session.queue_sleep("p1", "inn")
    assert "p1" not in session._state["queued"], "and going to bed replaces an action chosen for the same beat"
    session._state["moves"].pop("p1", None)


# --- selling and logging off, as the page does them (session.interact) --------------------------------------------------------------------

def _interact(world, hero, action, item):
    session.set_mode("adventure")
    try:
        return session.interact("p1", action, item)
    finally:
        session.set_mode("world")


def _morning(world):
    """The counters are open: the middle of the morning (the earlier tests in this module have moved the clock on)."""
    world.cycle += (110 - world.cycle) % 240


def _pack_count(hero, item):
    return next((r["count"] for r in session.player_view("p1")["numbers"]["pack"] if r["id"] == item), 0)


def test_a_market_sale_empties_that_part_of_the_pack_keeps_the_coin_whole_and_reads_in_words(town):
    from worldgod.money import price, total_coin, treasury_of
    world, content, hero = town
    _morning(world)
    _go(world, hero, "market")
    hero.inventory = {"iron": 7.0}
    t = world.factions[treasury_of(world, hero.region)[1]]
    t.treasury = 1000.0
    coin, held, total = hero.wealth, t.treasury, total_coin(world)
    tax = content.config["market"]["board"]["tax"]
    paid = 7 * price(world, hero.region, "iron") * (1 - tax)
    answer = _interact(world, hero, "sell_at_market", "iron")
    text = answer["events"][0]["text"]
    assert _pack_count(hero, "iron") == 0 and "iron" not in hero.inventory
    assert hero.wealth == pytest.approx(coin + paid) and t.treasury == pytest.approx(held - paid)
    assert total_coin(world) == pytest.approx(total)  # coin moved; none made, none lost (the tax stays in the treasury, unpaid)
    assert "sold iron at the market, 7 iron for" in text and "  " not in text and "{" not in text


def test_a_sale_the_guilds_purse_cannot_cover_says_how_much_sold_and_leaves_the_rest_in_the_pack(town):
    from worldgod.money import total_coin
    world, content, hero = town
    _morning(world)
    _go(world, hero, "guild_hall")
    hero.inventory = {"gems": 2.0}
    guild = next(g for g in world.guilds.values() if g.region == hero.region)
    guild.purse = 4.0
    coin, total = hero.wealth, total_coin(world)
    row = next(e for e in session.player_view("p1")["menu"] if e["action"] == "sell_at_guild" and e["target"] == "gems")
    assert row["carried"] == 2.0 and 0 < row["qty"] < 2.0 and row["verb"].startswith("Sell some Gems (") and " of 2)" in row["verb"]
    answer = _interact(world, hero, "sell_at_guild", "gems")
    text = answer["events"][0]["text"]
    assert hero.wealth == pytest.approx(coin + 4.0) and guild.purse == pytest.approx(0.0)
    assert 0 < _pack_count(hero, "gems") < 2.0 and _pack_count(hero, "gems") == pytest.approx(2.0 - row["qty"], abs=0.01)
    assert total_coin(world) == pytest.approx(total)
    assert "sold gems to the guild, 0.3 of 2 gems for 4 coin (the guild could pay for no more)" in text
    assert "  " not in text and "0.2666" not in text


def test_logging_off_answers_with_a_plain_line_the_page_can_show(town):
    from worldgod import playerchar
    world, content, hero = town
    hero.held = False
    _go(world, hero, "inn")
    answer = session.log_off_character("p1")
    try:
        assert answer["held"] and len(answer["events"]) == 1
        assert answer["events"][0]["text"].startswith("You have stopped playing here. Hero stays at ") and answer["events"][0]["text"].endswith("until you come back.")
    finally:
        session.log_on_character("p1")
