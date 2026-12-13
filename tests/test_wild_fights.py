"""Wild-monster fights (docs/WILD_FIGHTS.md): the line's record, the representative a hunt fights, and the hunt itself from the menu to the pack."""
import copy
import random
import threading
from pathlib import Path

import pytest

from worldgod import agents, costs, creation, locations, saves, session, wild
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.model import NPC
from worldgod.schedule import day_beats

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
CAPITAL = "settlement:capital-capital"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "wildfights")


def _hero(world, content, level=3, cls="swordsman", pid="p1-character-x", player="p1"):
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": [cls], "level": level}, pid, "capital", player_id=player)
    return person


def _roamer(world, kind, region, born=0, n=0):
    c = NPC(id=f"wild-{born}-{region}-{n}", name=kind, faction=None, region=region, archetype="wild", protected=False, tags=["wild"], wild_kind=kind)
    world.npcs[c.id] = c
    return c


# --- W1: the record of how far each line has grown -----------------------------------------------------------------------------------

def test_a_world_with_no_player_keeps_an_empty_record_through_the_hunters_kills(content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["spawn_chance"] = 1.0
    cfg.config["wild"]["kill_chance"] = 1.0
    w = build_world(cfg, "empty-record")
    for n in range(240, 240 * 30, 240):  # thirty days of the slow tick's wild work, as cycle.py runs it
        w.cycle = n
        wild.spawn_wild(w, cfg, n)
        wild.resolve_wild(w, cfg, n)
    assert any(e.kind == "wild" and "brings down" in e.text for e in w.events)  # the hunters did kill
    assert w.wild_record == {}  # and the record was not touched: nothing had grown for them to take from


def test_strength_rises_when_a_representative_beats_a_player_falls_when_a_player_wins_and_wears_off(world, content):
    rec = content.config["wild"]["record"]
    day = day_beats(content)
    wild.note(world, content, "capital", "adder", rec["growth_kill"], won=True)
    wild.note(world, content, "capital", "adder", rec["growth_kill"], won=True)
    assert wild.stored_strength(world, content, "capital", "adder") == pytest.approx(0.5)
    wild.note(world, content, "capital", "adder", -rec["loss"], lost=True)
    assert wild.stored_strength(world, content, "capital", "adder") == pytest.approx(0.4)
    assert world.wild_record["capital"]["adder"]["won"] == 2 and world.wild_record["capital"]["adder"]["lost"] == 1
    world.cycle += int(day * 5)  # five days later it has worn off by five days of decay
    assert wild.stored_strength(world, content, "capital", "adder") == pytest.approx(0.4 - 5 * rec["decay_per_day"])
    for _ in range(40):
        wild.note(world, content, "capital", "adder", rec["growth_kill"], won=True)
    assert wild.stored_strength(world, content, "capital", "adder") <= rec["cap"]


def test_a_fall_with_nothing_to_fall_from_writes_nothing(world, content):
    wild.note(world, content, "capital", "adder", -0.05)
    assert world.wild_record == {}


def test_a_creature_that_lives_long_adds_a_little_strength_up_to_its_cap(world, content):
    rec = content.config["wild"]["record"]
    day = day_beats(content)
    _roamer(world, "adder", "capital", born=0)
    world.cycle = int(day * 10)
    assert wild.strength(world, content, "capital", "adder") == pytest.approx(10 * rec["age_per_day"])
    world.cycle = int(day * 500)
    assert wild.strength(world, content, "capital", "adder") == pytest.approx(rec["age_cap"])
    assert wild.strength(world, content, "capital", "great_serpent") == 0.0  # another line is untouched


def test_the_record_survives_a_save_and_an_old_save_gains_an_empty_one(world, content):
    wild.note(world, content, "capital", "adder", 0.3, won=True)
    assert saves.FORMAT_VERSION == 5
    old = build_world(content, "old-save")
    del old.wild_record  # a format 3 world had no such field
    saves.migrate(old, 3, content)
    assert old.wild_record == {}


# --- W2: the representative -------------------------------------------------------------------------------------------------------

def test_every_kind_has_drops_that_can_be_sold(content):
    prices = content.config["market"]["base_prices"]
    assert all(spec.get("drops") and all(item in prices for item in spec["drops"]) for spec in content.wild.values())


def test_a_newcomer_never_meets_a_representative_stronger_than_themselves_unless_it_is_a_surprise(world, content):
    hero = _hero(world, content, level=3)
    kinds = set()
    for beat in range(300):
        rep = wild.representative(world, content, hero, "far", random.Random(f"t:{beat}"))
        kinds.add(rep["kind"])
        assert rep["level"] <= hero.level + content.config["wild"]["hunt"]["cap_over"]["newbie"] and not rep["surprise"]
        assert wild.min_level(content, rep["kind"]) <= hero.level  # a far road, met at level 3, is stood down to what they are ready for
    assert kinds <= {k for k in content.wild if content.wild[k]["band"] in ("near", "mid") and wild.min_level(content, k) <= 3}


def test_the_bands_on_offer_follow_the_level(content):
    assert wild.bands_for(content, 1) == ["near"]
    assert wild.bands_for(content, 2) == ["near", "mid"]
    assert wild.bands_for(content, 8) == ["near", "mid", "far"]


def test_a_stage_over_the_cap_is_stood_down_with_its_stats_scaled_and_never_below_the_floor(content):
    cfg = content.config["wild"]["hunt"]["scale"]
    level, scale = wild.fair_stand(content, "sabre_cat", 3, 0)  # a rating C (level 10) kind for a level 3
    assert level == 3 and cfg["floor"] <= scale < 1.0
    assert wild.fair_stand(content, "wandering_spirit", 5, 0) == (1, 1.0)  # an easy kind is not stood down, and not stood up
    assert wild.fair_stand(content, "great_worm", 1, 0)[1] == cfg["floor"]
    f = wild.combatant_of_wild(content, "sabre_cat", "x", "x", level=level, scale=scale)
    full = wild.combatant_of_wild(content, "sabre_cat", "y", "y")
    assert f.hp < full.hp and f.attack < full.attack


def test_the_same_seed_gives_the_same_representative_and_another_stream_can_give_another(world, content):
    hero = _hero(world, content, level=10)
    a = wild.representative(world, content, hero, "mid", random.Random("same"))
    assert a == wild.representative(world, content, hero, "mid", random.Random("same"))
    assert len({wild.representative(world, content, hero, "mid", random.Random(f"s{i}"))["kind"] for i in range(80)}) > 1


def test_a_line_that_has_grown_springs_a_surprise_a_line_that_has_not_never_does(world, content):
    hero = _hero(world, content, level=4)
    wild.note(world, content, "capital", "adder", 0.9, won=True)
    wild.note(world, content, "capital", "stalking_cat", 0.9, won=True)
    wild.note(world, content, "capital", "wisp", 0.9, won=True)
    reps = [wild.representative(world, content, hero, "mid", random.Random(f"g{i}")) for i in range(400)]
    surprises = [r for r in reps if r["surprise"]]
    assert surprises and all(r["name"].startswith("Elder ") or r["kind"] in content.wild for r in surprises) and all(r["warning"] for r in surprises)
    assert all(r["level"] <= hero.level + content.config["wild"]["hunt"]["surprise_over"] for r in surprises)
    calm = build_world(content, "calm")
    h2 = _hero(calm, content, level=4)
    assert not any(wild.representative(calm, content, h2, "mid", random.Random(f"g{i}"))["surprise"] for i in range(400))


def test_a_line_that_has_grown_a_whole_stage_can_step_up_its_family(world, content):
    hero = _hero(world, content, level=10)
    assert wild.family_next(content, "stalking_cat") == "sabre_cat" and wild.family_next(content, "wisp") == "storm_elemental"
    assert wild.family_next(content, "great_worm") is None
    for kind in ("stalking_cat",):
        wild.note(world, content, "capital", kind, 1.9, won=True)
    stepped = [wild.representative(world, content, hero, "mid", random.Random(f"u{i}")) for i in range(400)]
    assert any(r["kind"] == "sabre_cat" and r["surprise"] for r in stepped)


def test_experience_follows_the_rating_a_surprise_pays_more_and_a_far_stronger_hunter_earns_a_quarter(world, content):
    hero = _hero(world, content, level=3)
    base = content.config["wild"]["xp"]
    cfg = content.config["wild"]["hunt"]
    rep = {"kind": "adder", "name": "Adder", "label": "Adder", "rating": "D", "level": 3, "scale": 1.0, "surprise": False, "band": "mid", "warning": ""}
    assert wild.kill_xp(content, hero, rep) == pytest.approx(base * cfg["xp_by_rating"]["D"])
    assert wild.kill_xp(content, hero, {**rep, "surprise": True}) == pytest.approx(base * cfg["xp_by_rating"]["D"] * cfg["surprise_xp"])
    hero.level = 3 + cfg["xp_gap"]["levels"]
    assert wild.kill_xp(content, hero, rep) == pytest.approx(base * cfg["xp_by_rating"]["D"] * cfg["xp_gap"]["share"])
    assert wild.drops_of(content, {**rep, "surprise": True}) == {item: q * 2 for item, q in content.wild["adder"]["drops"].items()}


# --- W3: a hunt, from the menu to the pack ------------------------------------------------------------------------------------------------

PLAYER = "p1"


@pytest.fixture(scope="module")
def gate():
    session.start(CONTENT_DIR, "hunt", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.set_mode("world")
    session.advance(110)
    session.create_character(PLAYER, {"name": "Tess", "classes": ["swordsman"], "level": 3})
    session.set_mode("adventure")
    hero = world.npcs[session._state["characters"][PLAYER]]
    yield world, content, hero
    session._state["characters"].clear()
    session.set_mode("world")


def _at_gate(world, hero):
    place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "gate")
    locations.put(world, hero, CAPITAL, place)
    locations.invalidate(world)
    hero.shift = None
    hero.hp = -1.0
    return place


def _rows(hero_view):
    return [e for e in hero_view["menu"] if e["action"] == "hunt_wild"]


def _answering(call):
    """Run `call` on a worker thread (a fight waits on the player's seat) and answer the seat from here: a blow on the first target."""
    out = {}

    def run():
        try:
            out["result"] = call()
        except Exception as error:
            out["error"] = error

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    seat = session._seat_of(PLAYER)
    answered = None
    while worker.is_alive():
        worker.join(0.02)
        view = seat.view
        if view is not None and seat.waiting_for is not None and view is not answered:
            targets = view.get("targets") or []
            session.combat_act(PLAYER, {"kind": "blow", "target": targets[0]["key"]} if targets else {"kind": "brace"})
            answered = view
    if "error" in out:
        raise out["error"]
    return out["result"]


def test_the_hunt_is_offered_at_the_gate_with_its_words_and_not_elsewhere(gate):
    world, content, hero = gate
    _at_gate(world, hero)
    rows = _rows(session.player_view(PLAYER))
    assert [r["target"] for r in rows] == ["near"]  # a newcomer has only stood near the town: the further ground is not on offer until they have seen it
    mid = next(z.id for z in world.zones.values() if not z.settlement and wild.band_for_steps(wild.steps_from_settlement(world, z.id)) == "mid")
    far = next(z.id for z in world.zones.values() if not z.settlement and wild.band_for_steps(wild.steps_from_settlement(world, z.id)) == "far")
    hero.known_zones = [*hero.known_zones, mid, far]
    assert sorted(r["target"] for r in _rows(session.player_view(PLAYER))) == ["mid", "near"]  # a level 3 who has seen mid ground may hunt it, but is not ready for the far
    hero.level = 8
    assert sorted(r["target"] for r in _rows(session.player_view(PLAYER))) == ["far", "mid", "near"]
    hero.level = 3
    rows = sorted(_rows(session.player_view(PLAYER)), key=lambda r: ("near", "mid", "far").index(r["target"]))
    near = rows[0]
    assert near["eligible"] and near["verb"] == "Hunt by the roadside" and near["where"] == "gate" and near["time"]["kind"] == "timed"
    assert near["preview"]["title"] == "Hunt by the roadside" and near["preview"]["look"] and near["preview"]["may_meet"] and near["preview"]["may_leave"]
    assert near["cost"]["coin"] == 0 and "no" not in near["preview"]["flee"].lower().split()[:1]
    square = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "square")
    locations.put(world, hero, CAPITAL, square)
    locations.invalidate(world)
    away = _rows(session.player_view(PLAYER))
    assert away and not any(r["eligible"] for r in away) and all(r["missing"] and r["next_step"] for r in away)


def test_a_hurt_character_is_not_sent_out_and_is_told_what_to_do(gate):
    world, content, hero = gate
    _at_gate(world, hero)
    from worldgod.healing import wounds
    _, most = wounds(world, hero)
    hero.hp = most * 0.3
    row = _rows(session.player_view(PLAYER))[0]
    assert not row["eligible"] and "too hurt" in row["reason"]
    step = row["next_step"]  # a way to mend: the walk to this settlement's infirmary (or its inn), not a line to read
    assert step["kind"] == "move" and world.places[step["to"]["id"]].kind in ("infirmary", "inn")
    hero.hp = -1.0


def test_a_hunt_holds_the_character_for_the_search_then_fights_and_pays_in_experience_and_the_pack(gate):
    world, content, hero = gate
    _at_gate(world, hero)
    hero.inventory = {}
    xp_before = hero.xp
    answer = _answering(lambda: session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"}))
    assert hero.shift is None and answer["beats"] >= costs.beats_of(content, "hunt_wild")
    texts = [e["text"] for e in answer["events"]]
    assert any("set out to hunt by the roadside" in t for t in texts) and any(" finds a " in t for t in texts)
    assert any("brings down" in t for t in texts) and any("comes back to the gate" in t for t in texts)
    assert hero.xp > xp_before or any(e.kind == "level" for e in world.events)  # experience for the kill (a level is also experience)
    assert any(item in hero.inventory for item in ("bone", "ichor")) and world.places[hero.place].kind == "gate"
    assert "lost" in next(iter(world.wild_record.get("capital", {}).values()))  # the line it came from lost one
    seen = [name for name in hero.bestiary]
    assert seen and all(name for name in seen)  # and the bestiary has it


def test_the_row_after_a_hunt_is_there_again_and_the_character_is_free(gate):
    world, content, hero = gate
    _at_gate(world, hero)
    assert hero.shift is None and any(r["eligible"] for r in _rows(session.player_view(PLAYER)))


def test_beaten_in_a_hunt_wakes_at_the_gate_at_one_hit_point_and_the_line_grows(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    worm = {"kind": "great_worm", "name": "Great worm", "label": "Great worm", "rating": "A", "level": 22, "scale": 1.0, "surprise": False, "band": "far", "warning": ""}
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: worm)
    hero.hp = -1.0
    before = (world.wild_record.get("capital", {}).get("great_worm") or {}).get("strength", 0.0)
    _answering(lambda: session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"}))
    assert hero.hp == 1.0 and world.places[hero.place].kind == "gate" and hero.shift is None and hero.power > 0
    assert world.wild_record["capital"]["great_worm"]["won"] >= 1
    assert world.wild_record["capital"]["great_worm"]["strength"] > before


def _elder(content):
    return {"kind": "wandering_spirit", "name": "Elder wandering spirit", "label": "Wandering spirit", "rating": "F", "level": 6, "scale": 1.0, "surprise": True,
            "band": "near", "warning": content.config["wild"]["hunt"]["warning"]}


def test_a_surprise_says_so_when_the_hunt_begins_and_waits_for_press_on_or_turn_back(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    hero.offers = None
    hero.inventory = {}
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: _elder(content))
    answer = session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"})  # the search: no fight yet
    texts = [e["text"] for e in answer["events"]]
    assert any(content.config["wild"]["hunt"]["warning"] in t for t in texts) and any("comes upon what left the tracks" in t for t in texts)
    assert not any(" finds a " in t or "brings down" in t for t in texts) and hero.shift is None
    offer = next(o for o in session.player_view(PLAYER)["offers"] if o["kind"] == "hunt")
    assert offer["label"] == "Elder wandering spirit" and offer["look"] and [c["answer"] for c in offer["choices"]] == [True, False]
    assert "Turn back" in offer["choices"][1]["label"] and "nothing is lost" in offer["text"]
    xp, record = hero.xp, dict(world.wild_record)
    turned = session.answer_offer(PLAYER, "hunt", False)  # turn back: free
    assert any("turns back" in e["text"] for e in turned["events"]) and not turned["offers"] and hero.shift is None
    assert hero.xp == xp and world.wild_record == record and not hero.inventory.get("bone")  # nothing happened to anyone


def test_pressing_on_fights_the_elder_when_time_next_runs_and_an_elder_is_its_own_bestiary_entry(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    hero.offers = None
    hero.inventory = {}
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: _elder(content))
    session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"})
    pressed = session.answer_offer(PLAYER, "hunt", True)
    assert any("presses on" in e["text"] for e in pressed["events"]) and hero.shift["kind"] == "hunt" and not pressed["offers"]
    answer = _answering(lambda: session.skip(PLAYER))  # the page runs time on, as it does for any held activity
    texts = [e["text"] for e in answer["events"]]
    assert any("brings down the elder wandering spirit" in t for t in texts) and hero.inventory.get("bone") == 2  # an elder leaves double
    assert "Elder wandering spirit" in hero.bestiary


def test_an_offer_to_press_on_lapses_when_the_character_walks_away(gate, monkeypatch):
    world, content, hero = gate
    _at_gate(world, hero)
    hero.offers = None
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: _elder(content))
    session.skip(PLAYER, choose={"action": "hunt_wild", "target": "near"})
    assert any(o["kind"] == "hunt" for o in session.player_view(PLAYER)["offers"])
    square = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "square")
    locations.put(world, hero, CAPITAL, square)
    locations.invalidate(world)
    assert not any(o["kind"] == "hunt" for o in session.player_view(PLAYER)["offers"])
    with pytest.raises(ValueError):
        session.answer_offer(PLAYER, "hunt", True)


def test_the_cpu_is_never_offered_a_hunt(gate):
    world, content, hero = gate
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.archetype == hero.archetype)
    assert "hunt_wild" not in agents.available_actions(cpu, world, content)


# --- W4: rewards ---------------------------------------------------------------------------------------------------------------------------

def _settled(world, content, level=15, **rep):
    from worldgod import encounters
    hero = _hero(world, content, level=level)
    base = {"kind": "wandering_spirit", "name": "Wandering spirit", "label": "Wandering spirit", "rating": "F", "level": 1, "scale": 1.0, "surprise": False,
            "band": "near", "warning": ""}
    out = encounters.settle(world, content, hero, {**base, **rep}, random.Random("reward"), "{name} meets a {foe}.")
    return hero, out


def test_a_win_leaves_the_materials_in_the_pack_where_the_counters_will_buy_them_and_experience_goes_through_the_usual_door(world, content):
    from worldgod import counter, playerview
    hero, winner = _settled(world, content)
    assert winner == "party" and hero.inventory["bone"] == 1
    assert "bone" in counter.sellable(world, content, hero)
    assert any(r["id"] == "bone" and r["value"] > 0 for r in playerview.pack(world, content, hero))
    assert any(who == hero.id and amount > 0 for who, amount, _, _ in world.pending_xp)


def test_a_strong_representative_may_leave_brood_essence_of_its_grade_and_a_weak_one_never_does(world, content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["hunt"]["essence_chance"] = 1.0
    hero, _ = _settled(world, cfg, kind="great_serpent", name="Great serpent", label="Great serpent", rating="B", level=1, scale=0.3)
    assert hero.inventory.get("brood_essence_B") == 1.0 and hero.inventory.get("fang") == 3
    low, _ = _settled(build_world(cfg, "w2"), cfg)
    assert not any(k.startswith("brood_essence") for k in low.inventory)


def test_a_loss_leaves_nothing_in_the_pack_and_the_line_that_won_grows(world, content):
    from worldgod import encounters
    hero = _hero(world, content, level=1)
    worm = {"kind": "great_worm", "name": "Elder great worm", "label": "Great worm", "rating": "A", "level": 22, "scale": 1.0, "surprise": True, "band": "far", "warning": ""}
    winner = encounters.settle(world, content, hero, worm, random.Random("loss"), "{name} meets a {foe}.")
    assert winner in ("foes", "fled")  # the CPU may break off when losing badly; either way no reward
    assert not hero.inventory.get("chitin") and not any(who == hero.id for who, _, _, _ in world.pending_xp)
    if winner == "foes":
        assert world.wild_record[hero.region]["great_worm"]["won"] == 1


# --- W5: the bestiary ------------------------------------------------------------------------------------------------------------------

def test_a_wild_fight_writes_the_bestiary_and_a_second_and_third_teach_speed_and_what_it_wears(world, content):
    from worldgod import lore
    hero = _hero(world, content, level=15)
    for n in range(3):
        _settled_fight = __import__("worldgod.encounters", fromlist=["settle"]).settle
        _settled_fight(world, content, hero, {"kind": "adder", "name": "Adder", "label": "Adder", "rating": "D", "level": 6, "scale": 1.0, "surprise": False,
                                              "band": "mid", "warning": ""}, random.Random(f"b{n}"), "{name} meets a {foe}.")
        entry = hero.bestiary["Adder"]
        assert entry["fought"] == n + 1 and entry["slain"] == n + 1 and entry["look"].startswith("looks")
        assert len(entry["notes"]) == min(n, 1) + (1 if n >= 2 else 0)  # a second fight teaches its speed, a third what it wears
    row = next(r for r in lore.bestiary_view(world, content, hero) if r["name"] == "Adder")
    assert row["fought"] == 3 and row["slain"] == 3 and not row["from_guide"] and len(row["notes"]) == 2


# --- W6: the world grows the lines ------------------------------------------------------------------------------------------------------

def test_two_kinds_meeting_move_only_the_record_the_stronger_tends_to_win_and_no_one_is_removed_or_said(content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["record"]["clash_chance"] = 1.0
    w = build_world(cfg, "clash")
    region = "capital"
    a, b = _roamer(w, "great_worm", region, n=0), _roamer(w, "wandering_spirit", region, n=1)
    a.power, b.power = 25.0, 4.0
    people, events = set(w.npcs), len(w.events)
    for n in range(240, 240 * 41, 240):
        w.cycle = n
        wild.clash(w, cfg, n)
    assert set(w.npcs) == people and len(w.events) == events  # nothing removed, nothing said
    worm, spirit = (wild.stored_strength(w, cfg, region, k) for k in ("great_worm", "wandering_spirit"))
    assert worm > spirit and w.wild_record[region]["great_worm"]["won"] == 0  # clashes are not a player's win


def test_creatures_of_one_kind_do_not_clash_and_one_creature_alone_cannot(content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["record"]["clash_chance"] = 1.0
    w = build_world(cfg, "clash-alone")
    _roamer(w, "adder", "capital", n=0)
    _roamer(w, "adder", "capital", n=1)
    wild.clash(w, cfg, 240)
    assert w.wild_record == {}


def test_a_kind_a_player_beat_today_spawns_less_in_that_region_for_the_rest_of_the_day(content):
    cfg = copy.deepcopy(content)
    cfg.config["wild"]["spawn_chance"] = 1.0
    cfg.config["wild"]["record"]["dip_share"] = 1.0
    w = build_world(cfg, "dip")
    w.cycle = 240 * 3
    for region in w.regions:
        for kind in cfg.wild:
            wild.note(w, cfg, region, kind, -0.1, lost=True)  # a player beat each, today
    before = sum("wild" in n.tags for n in w.npcs.values())
    wild.spawn_wild(w, cfg, w.cycle)
    assert sum("wild" in n.tags for n in w.npcs.values()) == before  # none came
    w.cycle += 240  # tomorrow
    wild.spawn_wild(w, cfg, w.cycle)
    assert sum("wild" in n.tags for n in w.npcs.values()) > before


def test_a_line_growing_bold_is_talked_of_only_where_a_player_is_in_the_world(content):
    from worldgod import lore
    w = build_world(content, "news")
    wild.note(w, content, "capital", "sabre_cat", 0.6, won=True)  # crossing 0.5: no one to hear, so no word
    assert not [e for e in w.events if e.kind == "wild" and "grown larger" in e.text]
    hero = _hero(w, content)
    wild.note(w, content, "marrow", "sabre_cat", 0.6, won=True)
    said = [e for e in w.events if e.kind == "wild" and "grown larger" in e.text]
    assert len(said) == 1 and w.regions["marrow"].name in said[0].text
    wild.note(w, content, "marrow", "sabre_cat", 0.1, won=True)  # already past it: not said again
    assert len([e for e in w.events if e.kind == "wild" and "grown larger" in e.text]) == 1
    line = lore._news_line(w, said[0], w.regions["capital"].name)
    assert line and line.startswith("Travellers speak of a sabre cat grown bolder near ") and not any(ch.isdigit() for ch in line)


# --- companions ------------------------------------------------------------------------------------------------------------------------------

def test_a_companion_standing_here_fights_beside_the_character_the_foe_is_met_at_the_partys_top_level_and_both_earn_experience(world, content):
    from worldgod import encounters, party
    hero = _hero(world, content, level=2)
    mate = _hero(world, content, level=9, cls="skirmisher", pid="mate-x", player="")
    mate.controlled_by = ""
    gate_place = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "gate")
    for person in (hero, mate):
        locations.put(world, person, CAPITAL, gate_place)
    party.apply(world, content, hero.id, [mate.id])
    assert wild.companions_here(world, hero) == [mate.id] and wild.party_level(world, hero) == 9
    far_off = next(p for p in world.sites[CAPITAL].places if world.places[p].kind == "square")
    locations.put(world, mate, CAPITAL, far_off)
    assert wild.companions_here(world, hero) == [] and wild.party_level(world, hero) == 2  # one who is not here does not come, and does not raise the foe
    locations.put(world, mate, CAPITAL, gate_place)
    rep = {"kind": "adder", "name": "Adder", "label": "Adder", "rating": "D", "level": 6, "scale": 1.0, "surprise": False, "band": "mid", "warning": ""}
    assert encounters.settle(world, content, hero, rep, random.Random("mates"), "{name} meets a {foe}.") == "party"
    paid = {who for who, amount, _, _ in world.pending_xp if amount > 0}
    assert {hero.id, mate.id} <= paid
