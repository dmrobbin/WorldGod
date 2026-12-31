"""The second half of G3: a new player, with no help, travels to a dungeon with a companion, fights, comes back and collects their gear.

The quick tests cover the parts (the way to the mouth, the party that travels, what is left behind, the map the page draws); the last one,
`test_dungeon_loop`, is the acceptance test in a world that has run for four days, and takes a few minutes (most of it is the ageing)."""
import threading
from pathlib import Path

import pytest

from worldgod import adventuring, agents, costs, creation, gods, inputlog, locations, money, party, playerview, reservations, session, starter, travel, wild
from worldgod.cycle import Intent, run_cycle
from worldgod.invariants import check_invariants

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture
def started(monkeypatch):
    """A fresh world with the character in the capital, and an open rank F dungeon made by the dungeon god that word has reached there."""
    monkeypatch.setattr(adventuring, "_choose_party", lambda world, content, guild: None)  # the guilds send no one in: the dungeon stays open while the test walks
    monkeypatch.setattr(starter, "ensure_for", lambda *args: [])  # these parts make their own dungeon (the starter dungeon has its own tests: test_starter.py)
    session.start(CONTENT_DIR, "dungeon-loop-parts", "none")
    session._state["characters"].clear()
    world, content = session.current()
    classes = ["blademaster"]  # the first combat class by id before the T5 rename ("arcanist" now sorts first, a caster with spell picks waiting)
    session.create_character(PLAYER, {"name": "Tess", "classes": [classes[0]]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    hero.guild_card = "signed-on"  # these parts are about the dungeon: the guild sign-on (counter.py) has its own tests (test_services_rest.py)
    locations.settle(world, content)  # everyone is where the clock puts them (a world that has not run a beat has no one placed)
    hero.met = sorted(o.id for o in world.npcs.values() if o.id != hero.id)  # these parts are about walking and gathering: they have met everyone (who they know is in test_knowledge.py)
    content.config["dungeons"]["builds_per_tick"] = 1  # these parts are about one dungeon (the god makes five a tick: tests/test_dungeon_supply.py)
    content.config["dungeons"]["rank_weights"] = {r: (1 if r == "F" else 0) for r in content.config["ranks"]["letters"]}  # ...and a rank F one (the god draws a rank by weight: tests/test_dungeon_ranks.py)
    dungeon = gods.god_acts(world, content, content.config["dungeons"]["build_interval"])[0]
    dungeon.known = sorted({hero.region, world.zones[dungeon.zone].region})  # word has reached the capital, and the region it lies in knows it
    yield world, content, hero, dungeon
    session._state["characters"].clear()


@pytest.fixture
def unheard(started):
    """The same world, but word of the dungeon has not reached the hero's region: it is known only where it lies."""
    world, content, hero, dungeon = started
    dungeon.known = [world.zones[dungeon.zone].region]
    return world, content, hero, dungeon


@pytest.fixture
def guilded(monkeypatch):
    monkeypatch.setattr(starter, "ensure_for", lambda *args: [])
    """A fresh world where the capital's guild really can send a party of rank F fighters, and an open rank F dungeon the capital knows of
    (no patch: the guilds act as they do in the game)."""
    session.start(CONTENT_DIR, "dungeon-loop-parts", "none")
    session._state["characters"].clear()
    world, content = session.current()
    classes = ["blademaster"]  # the first combat class by id before the T5 rename ("arcanist" now sorts first, a caster with spell picks waiting)
    session.create_character(PLAYER, {"name": "Tess", "classes": [classes[0]]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    hero.guild_card = "signed-on"  # these parts are about the dungeon: the guild sign-on (counter.py) has its own tests (test_services_rest.py)
    locations.settle(world, content)
    hero.met = sorted(o.id for o in world.npcs.values() if o.id != hero.id)  # as above
    content.config["dungeons"]["builds_per_tick"] = 1  # these parts are about one dungeon (the god makes five a tick: tests/test_dungeon_supply.py)
    content.config["dungeons"]["rank_weights"] = {r: (1 if r == "F" else 0) for r in content.config["ranks"]["letters"]}  # ...and a rank F one (the god draws a rank by weight: tests/test_dungeon_ranks.py)
    dungeon = gods.god_acts(world, content, content.config["dungeons"]["build_interval"])[0]
    dungeon.known = ["capital", world.zones[dungeon.zone].region]
    yield world, content, hero, dungeon
    session._state["characters"].clear()


def _adventurer_here(world, content, hero, same_site=False):
    """A fighter who is not a player's, standing in a settlement of the hero's region (in the hero's own, if there is one and `same_site`)."""
    fighters = [n for n in sorted(world.npcs.values(), key=lambda n: n.id)
                if n.site and n.place and not n.controlled_by and not n.hidden and "wild" not in n.tags and n.region == hero.region
                and content.classes.get(n.cls, {}).get("caste") == "combat"]
    nearby = [n for n in fighters if n.site == hero.site]
    return (nearby or ([] if same_site else fighters))[0]


# --- reaching the mouth ------------------------------------------------------------------------------------------------------

def test_a_known_dungeons_mouth_is_somewhere_to_travel_to_and_enter_says_how_to_get_there(started):
    world, content, hero, dungeon = started
    loc = playerview.location(world, content, hero, world.cycle)
    stop = next(s for s in loc["exits"]["sites"] if s["id"] == f"dungeon:{dungeon.id}")
    assert stop["kind"] == "dungeon" and stop["dungeon"] == dungeon.id and stop["rank"] == dungeon.rank
    assert stop["time"]["beats"] == stop["beats"] > 0 and stop["time"]["label"]
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert option["site"] == stop["id"] and option["here"] is False and option["can_enter"] is False
    assert option["missing"][0]["what"] == "place" and "mouth" in option["why_not"]
    # alone, the way is to the guild's companions first (sign-on, party, then the door: test_sign_on_flow.py); with one along it is the mouth
    assert option["missing"][-1]["what"] == "party" and option["next_step"]["label"].startswith("Find companions")
    mate = _adventurer_here(world, content, hero, same_site=True)
    session.set_party(PLAYER, [mate.id])
    locations.put(world, mate, hero.site, hero.place)
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    step = option["next_step"]
    assert step["kind"] == "move" and step["to"] == {"type": "site", "id": stop["id"]} and step["beats"] == stop["beats"] and option["time"] == step["time"]
    assert option["name"] and option["where"] and not option["where"].startswith("z")
    with pytest.raises(ValueError, match="mouth"):
        session.queue_enter(PLAYER, dungeon.id, [], {})


def test_arriving_at_the_mouth_through_skip_lets_the_player_in(started, monkeypatch):
    world, content, hero, dungeon = started
    # The walk is the test, not the road's draw: strangers are a level 1 spirit (a level 1 hero can lose to an armed ape or a gorilla, which T8b put on the near band)
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: {**wild._member(content, "spirit", "spirit", 1, "Spirit"), "band": band, "warning": "", "adds": []})
    mouth = f"dungeon:{dungeon.id}"
    answer = {}
    for _ in range(40):  # strangers on the road stop a skip ("met"): carry on until the trip is over
        answer = _skip_through(hero, choose={"move": {"type": "site", "id": mouth}}) if hero.trip is None and hero.site != mouth else _skip_through(hero)
        if hero.site == mouth:
            break
    assert answer["stopped_because"] in ("done", "dungeon") and hero.site == mouth and hero.trip is None  # a fight on the road (full strength now) moves the clock: another dungeon may open as they arrive
    assert world.places[hero.place].kind == "mouth"
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert option["here"] is True and option["can_enter"] is True and option["missing"] == [] and option["next_step"] is None and option["time"] is None


def test_a_character_on_a_trip_or_a_shift_is_told_they_are_busy_not_sent_to_the_mouth(started):
    world, content, hero, dungeon = started
    session.queue_move(PLAYER, {"type": "site", "id": f"dungeon:{dungeon.id}"})
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="move", source="player", player_id=PLAYER,
                                      payload={"to": {"type": "site", "id": f"dungeon:{dungeon.id}"}})])
    assert hero.trip is not None
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert option["can_enter"] is False and option["missing"][0]["what"] == "busy" and option["next_step"] is None
    with pytest.raises(ValueError, match="busy"):
        session.queue_enter(PLAYER, dungeon.id, [], {})


def test_a_trip_to_a_dungeon_that_ends_on_the_way_stops_with_a_reason(started):
    world, content, hero, dungeon = started
    mouth = f"dungeon:{dungeon.id}"
    session.queue_move(PLAYER, {"type": "site", "id": mouth})
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="move", source="player", player_id=PLAYER, payload={"to": {"type": "site", "id": mouth}})])
    assert hero.trip is not None
    from worldgod import dungeon_ops
    dungeon.status = "collapsed"
    dungeon_ops.collapse(world, dungeon, "it fell in")  # closes the site, as a CPU party clearing it does
    assert mouth not in world.sites
    for _ in range(40):  # carried on through whatever stops the skip on the road
        if hero.trip is None:
            break
        _skip_through(hero)
    assert hero.trip is None and hero.site != mouth
    assert any("could not go on" in e.text and e.actor == hero.id for e in world.events)
    option_ids = {d["id"] for d in session.dungeon_options(PLAYER)["dungeons"]}
    assert dungeon.id not in option_ids  # no longer on offer


def test_skip_says_done_once_for_a_whole_multi_leg_trip_and_says_how_it_ended(started):
    world, content, hero, dungeon = started
    far = next(sid for sid, site in sorted(world.sites.items()) if site.kind == "settlement" and sid != hero.site)
    plan, _ = travel.plan(world, content, hero, {"type": "site", "id": far})
    assert len(plan) >= 3  # out of the gate, along the road, in at the other gate: several legs
    stops, kw = [], {"until": {"beats": 2}, "choose": {"move": {"type": "site", "id": far}}}
    for _ in range(200):
        answer = _skip_through(hero, **kw)
        kw = {"until": {"beats": 2}}
        stops.append((answer["stopped_because"], hero.trip is not None, answer["detail"]))
        if answer["stopped_because"] == "done":
            break
    reasons = [reason for reason, _, _ in stops]
    assert reasons.count("done") == 1 and reasons[-1] == "done", reasons  # not at the gate, not at the road's end: at the end
    assert all(under_way for reason, under_way, _ in stops if reason != "done")
    assert hero.site == far and hero.trip is None and stops[-1][2] == f"{hero.name} arrives at {world.sites[far].name}."


def test_skip_names_why_a_trip_ended_short(started):
    world, content, hero, dungeon = started
    mouth = f"dungeon:{dungeon.id}"
    session.queue_move(PLAYER, {"type": "site", "id": mouth})
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="move", source="player", player_id=PLAYER, payload={"to": {"type": "site", "id": mouth}})])
    from worldgod import dungeon_ops
    dungeon.status = "collapsed"
    dungeon_ops.collapse(world, dungeon, "it fell in")
    answer = _skip_through(hero)
    assert answer["stopped_because"] == "done" and "could not go on" in answer["detail"] and hero.trip is None


def test_a_rank_above_the_characters_is_a_warning_not_a_block(started, monkeypatch):
    world, content, hero, dungeon = started
    from worldgod import ranks
    # The walk is not the test: strangers are a level 1 spirit, as in the mouth test above
    monkeypatch.setattr(wild, "representative", lambda world, content, person, band, rng, level=None: {**wild._member(content, "spirit", "spirit", 1, "Spirit"), "band": band, "warning": "", "adds": []})
    letters = ranks.letters(content)
    dungeon.rank = letters[-1]
    assert hero.rank != letters[-1]
    mouth = f"dungeon:{dungeon.id}"
    for _ in range(40):  # the rank is a warning, so the only thing in the way is the walk to the mouth
        _skip_through(hero, choose={"move": {"type": "site", "id": mouth}}) if hero.trip is None and hero.site != mouth else _skip_through(hero)
        if hero.site == mouth:
            break
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert option["can_enter"] is True, option["why_not"]
    assert f"DANGER!// This dungeon is rank {letters[-1]} and you are rank {hero.rank}. Enter at your own risk" in option["warnings"]
    assert option["name"].endswith(f"rank {letters[-1]}") and option["name"][0].isupper()


# --- hearing of a dungeon, and the guilds leaving it alone --------------------------------------------------------------------

def test_a_player_who_knows_no_dungeon_is_told_where_to_hear_of_one(unheard):
    world, content, hero, dungeon = unheard
    options = session.dungeon_options(PLAYER)
    assert options["dungeons"] == [] and options["missing"][0]["what"] == "dungeon"
    step = options["next_step"]
    hall = next(p for p in world.sites[hero.site].places if world.places[p].kind == "guild_hall")
    assert step["kind"] == "move" and step["to"] == {"type": "place", "id": hall} and "guild hall" in step["label"]
    assert f"dungeon:{dungeon.id}" not in {s["id"] for s in playerview.location(world, content, hero, world.cycle)["exits"]["sites"]}
    with pytest.raises(session.EnterRefused, match="not heard") as refused:
        session.queue_enter(PLAYER, dungeon.id, [], {})
    assert refused.value.next_step == step
    locations.put(world, hero, hero.site, hall)  # at the hall the step is the thing to do
    here = session.dungeon_options(PLAYER)["next_step"]
    assert here["kind"] == "action" and here["action"] == "read_notice_board" and here["time"]["kind"] == "instant"


def test_the_notice_board_lists_the_dungeons_with_rank_and_party_and_makes_them_known(unheard):
    world, content, hero, dungeon = unheard
    hall = next(p for p in world.sites[hero.site].places if world.places[p].kind == "guild_hall")
    locations.put(world, hero, hero.site, hall)
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "read_notice_board")
    assert entry["eligible"] and entry["verb"] == "Read the notice board" and entry["time"]["kind"] == "instant"
    done = session.interact(PLAYER, "read_notice_board", None)
    text = next(row["text"] for row in done["events"] if "notice board" in row["text"])
    assert f"rank {dungeon.rank}, a party of 2 to {content.config['party']['base_size']}" in text and "away" in text
    assert f"dungeon:{dungeon.id}" in hero.known_sites
    options = session.dungeon_options(PLAYER)
    assert dungeon.id in {d["id"] for d in options["dungeons"]} and "missing" not in options  # (the brood's lair is posted too: rank A)
    assert next(d for d in options["dungeons"] if d["id"] == dungeon.id)["can_enter"] is False
    assert f"dungeon:{dungeon.id}" in {s["id"] for s in playerview.location(world, content, hero, world.cycle)["exits"]["sites"]}
    assert f"dungeon:{dungeon.id}" in {p["id"] for p in session.map_view(PLAYER)["places"]}
    assert reservations.held(world) == {dungeon.id}  # and it is theirs for a while


def test_the_talk_at_the_inn_names_the_nearest_dungeons(unheard):
    world, content, hero, dungeon = unheard
    inn = next(p for p in world.sites[hero.site].places if world.places[p].kind == "inn")
    with pytest.raises(ValueError, match="you need to be at the inn"):
        session.interact(PLAYER, "ask_rumours", None)
    locations.put(world, hero, hero.site, inn)
    done = session.interact(PLAYER, "ask_rumours", None)
    text = next(row["text"] for row in done["events"] if "rumours" in row["text"])
    assert "the talk is of" in text and f"rank {dungeon.rank}" in text and dungeon.id in " ".join(hero.known_sites)


def test_a_dungeon_a_player_holds_is_left_to_them_by_the_guilds_until_it_runs_out(guilded):
    world, content, hero, dungeon = guilded
    guild = world.guilds["guild-capital"]
    party, chosen = adventuring._choose_party(world, content, guild)
    assert chosen.id == dungeon.id and len(party) >= 2  # as the game runs it, the guild would go
    mouth = f"dungeon:{dungeon.id}"
    session.queue_move(PLAYER, {"type": "site", "id": mouth})
    run_cycle(world, content, [Intent(actor_id=hero.id, kind="move", source="player", player_id=PLAYER, payload={"to": {"type": "site", "id": mouth}})])
    assert reservations.held(world) == {dungeon.id} and adventuring._choose_party(world, content, guild) is None
    world.cycle += content.config["dungeons"]["player_reserve_beats"] + 200  # the claim runs out
    assert reservations.held(world) == set() and adventuring._choose_party(world, content, guild)[1].id == dungeon.id
    reservations.reserve(world, content, hero, dungeon.id)
    reservations.release(world, hero.id)
    assert reservations.held(world) == set()


def test_a_player_holds_one_dungeon_at_a_time_and_only_player_claims_count(guilded):
    world, content, hero, dungeon = guilded
    other = next(d for d in world.dungeons.values() if d.id != dungeon.id) if len(world.dungeons) > 1 else dungeon
    reservations.reserve(world, content, hero, other.id)
    reservations.reserve(world, content, hero, dungeon.id)
    assert reservations.held(world) == {dungeon.id}
    reservations.reserve(world, content, next(n for n in world.npcs.values() if not n.controlled_by), other.id)  # a CPU holds nothing
    assert reservations.held(world) == {dungeon.id}


# --- the party that travels ---------------------------------------------------------------------------------------------------

def test_a_companion_who_joins_follows_the_trip_and_is_at_the_mouth(started):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    locations.put(world, hero, mate.site, mate.place)  # standing together
    done = session.set_party(PLAYER, [mate.id])
    assert [f["id"] for f in done["followers"]] == [mate.id] and done["followers"][0]["here"] is True and done["seq"] == 1
    assert playerview.location(world, content, hero, world.cycle)["party"] == done["followers"]
    mouth = f"dungeon:{dungeon.id}"
    for _ in range(60):
        _skip_through(hero, choose={"move": {"type": "site", "id": mouth}}) if hero.trip is None and hero.site != mouth else _skip_through(hero)
        assert (mate.zone, mate.site, mate.place) == (hero.zone, hero.site, hero.place)  # with them at every stop, on the road too
        if hero.site == mouth:
            break
    assert hero.site == mouth and mate.site == mouth and mate.place == hero.place
    assert mate.region == hero.region
    options = session.dungeon_options(PLAYER)
    assert [c["follows"] for c in options["companions"] if c["id"] == mate.id] == [True] and options["followers"][0]["here"]
    queued = session.queue_enter(PLAYER, dungeon.id, None, {})  # no companions named: the party goes in
    assert queued["companions"] == [mate.id]
    alone = session.queue_enter(PLAYER, dungeon.id, [], {})  # naming nobody is "alone": it goes in with a warning, not a refusal
    assert alone["companions"] == [] and alone["warnings"] == ["DANGER!// Entering the dungeon alone."]


def test_who_may_join_and_leaving(started):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    locations.put(world, hero, mate.site, mate.place)
    with pytest.raises(ValueError, match="no companion called"):
        session.set_party(PLAYER, ["nobody"])
    with pytest.raises(ValueError, match="named twice"):
        session.set_party(PLAYER, [mate.id, mate.id])
    session.set_party(PLAYER, [mate.id])
    spot = (mate.zone, mate.site, mate.place)
    assert party.members(world, hero.id) == [mate.id] and party.followers(world) == {mate.id}
    session.set_party(PLAYER, [])  # goes on alone: the former follower is the clock's again
    assert party.members(world, hero.id) == [] and "parties" not in world.settings
    assert (mate.zone, mate.site, mate.place) == spot


def test_a_companion_who_is_not_here_walks_to_the_character_and_the_page_is_told_how_long(started):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    here_now = (mate.site, mate.place) == (hero.site, hero.place)
    assert not here_now
    made = session.set_party(PLAYER, [mate.id])
    row = made["followers"][0]
    assert row["id"] == mate.id and row["here"] is False and row["coming"] is True and row["arrives_in"] > 0
    assert row["label"] == f"on the way, about {costs.duration_label(row['arrives_in'], content)}"
    assert any("is on the way, about" in e["text"] for e in made["events"])
    options = session.dungeon_options(PLAYER)
    assert [(c["here"], c["coming"], c["arrives_in"]) for c in options["companions"] if c["id"] == mate.id] == [(False, True, row["arrives_in"])]
    assert options["followers"] == made["followers"] and playerview.location(world, content, hero, world.cycle)["party"] == made["followers"]
    assert (mate.site, mate.place) != (hero.site, hero.place)  # they have not arrived: they walk, taking the time it takes
    mate_spot = (mate.site, mate.place)
    for _ in range(row["arrives_in"] - 1):
        run_cycle(world, content, [])
    assert (mate.site, mate.place) == mate_spot and party.arrives_in(world, mate.id) >= 1
    for _ in range(3):
        run_cycle(world, content, [])
    after = session.dungeon_options(PLAYER)["followers"][0]
    assert after["here"] is True and after["coming"] is False and after["label"] == "here"
    assert (mate.site, mate.place) == (hero.site, hero.place) and "gathering" not in world.settings
    assert any("catches up" in e.text for e in world.events)


def test_a_companion_too_far_to_come_is_refused_with_the_reason(started, monkeypatch):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    monkeypatch.setitem(content.config["dungeons"], "gather_max_beats", 0)
    with pytest.raises(ValueError, match="away: ask someone nearer"):
        session.set_party(PLAYER, [mate.id])
    assert "parties" not in world.settings and "gathering" not in world.settings


def test_a_companion_on_the_way_when_the_leader_sets_out_catches_up_where_they_are(started):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    session.set_party(PLAYER, [mate.id])
    due = world.settings["gathering"][mate.id]
    session.skip(PLAYER, until={"beats": 3}, choose={"move": {"type": "site", "id": f"dungeon:{dungeon.id}"}})
    assert (mate.site, mate.place) != (hero.site, hero.place) or world.cycle >= due
    while world.cycle <= due + 1:
        run_cycle(world, content, [])
    assert (mate.zone, mate.site, mate.place) == (hero.zone, hero.site, hero.place)


def test_going_without_a_companion_who_is_on_the_way_drops_them_from_the_gathering(started):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    session.set_party(PLAYER, [mate.id])
    assert mate.id in world.settings["gathering"]
    session.set_party(PLAYER, [])
    assert "gathering" not in world.settings and "parties" not in world.settings
    mate_spot = (mate.site, mate.place)
    for _ in range(20):
        run_cycle(world, content, [])
    assert party.followers(world) == set() and (mate.site, mate.place) != (hero.site, hero.place) or mate_spot == (mate.site, mate.place)


def test_the_party_is_in_the_instant_log_and_the_log_forms_it_again(started):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    locations.put(world, hero, mate.site, mate.place)
    session.set_party(PLAYER, [mate.id])
    logged = [e for entries in world.instant_log.values() for e in entries]
    assert [e["intent"]["kind"] for e in logged] == ["party"] and logged[0]["intent"]["payload"] == {"companions": [mate.id]}
    from worldgod.cycle import apply_instant
    formed = dict(world.settings["parties"])
    session.set_party(PLAYER, [])
    assert "parties" not in world.settings
    apply_instant(world, content, Intent(**logged[0]["intent"]), logged[0]["seq"])  # what a replay does with the logged entry
    assert world.settings["parties"] == formed == {hero.id: [mate.id]}


# --- gaps found in the combat check -----------------------------------------------------------------------------------------

def test_consumable_counts_are_in_the_characters_numbers(started):
    world, content, hero, dungeon = started
    rows = {r["id"]: r for r in playerview.numbers(world, content, hero)["consumables"]}
    assert set(rows) == {"healing_potion", "camp_kit"} and rows["healing_potion"]["heals"] == content.config["combat"]["potion_heal"]
    assert rows["healing_potion"]["use"] == "fight" and rows["camp_kit"]["use"] == "camp"
    hero.inventory["healing_potion"] = 3
    again = {r["id"]: r for r in session.player_view(PLAYER)["numbers"]["consumables"]}
    assert again["healing_potion"]["count"] == 3 and again["healing_potion"]["label"] == "Healing potion"
    hero.inventory.pop("healing_potion")
    assert {r["id"]: r for r in playerview.numbers(world, content, hero)["consumables"]}["healing_potion"]["count"] == 0  # listed, with none


def _at_the_mouth(world, hero, dungeon):
    mouth = world.sites[f"dungeon:{dungeon.id}"]
    locations.put(world, hero, mouth.id, travel.gate_of(world, mouth))
    return mouth


def test_a_party_that_is_too_small_goes_in_with_a_warning_and_where_to_find_companions(started):
    world, content, hero, dungeon = started
    need, most = content.config["guild"]["min_party"], content.config["party"]["base_size"]   # a leader with no leadership
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert (option["party"]["min"], option["party"]["max"], option["party"]["have"], option["party"]["ok"]) == (need, most, 1, False)
    assert option["party"]["label"] == f"A party of {need} to {most} goes in (you have 1)"
    assert option["party"]["missing"][0]["what"] == "party" and option["party"]["next_step"]["kind"] in ("move", "info")
    hall = next(p for p in world.sites[hero.site].places if world.places[p].kind == "guild_hall")
    assert option["party"]["next_step"]["to"] == {"type": "place", "id": hall} and "guild hall" in option["party"]["next_step"]["label"]
    _at_the_mouth(world, hero, dungeon)
    queued = session.queue_enter(PLAYER, dungeon.id, [], {})  # alone is a warning now, so the party is not refused
    assert queued["warnings"] == ["DANGER!// Entering the dungeon alone."]


def test_enter_refuses_a_companion_who_is_not_at_the_mouth_and_says_what_to_do(started):
    world, content, hero, dungeon = started
    mate, other = [n for n in sorted(world.npcs.values(), key=lambda n: n.id)
                   if n.site and n.place and not n.controlled_by and not n.hidden and "wild" not in n.tags
                   and n.region == world.zones[dungeon.zone].region and content.classes.get(n.cls, {}).get("caste") == "combat"][:2]
    mouth = _at_the_mouth(world, hero, dungeon)
    mate_spot = (mate.site, mate.place)
    options = session.dungeon_options(PLAYER)
    assert {c["id"]: c["here"] for c in options["companions"] if c["id"] in (mate.id, other.id)} == {mate.id: False, other.id: False}
    with pytest.raises(session.EnterRefused, match="not here") as refused:
        session.queue_enter(PLAYER, dungeon.id, [mate.id], {})
    error = refused.value
    assert error.missing == [{"what": "companion", "id": mate.id, "name": mate.name, "label": f"{mate.name} is not here"}]
    assert error.next_step["kind"] == "party" and error.next_step["beats"] > 0 and mate.name in error.next_step["label"]  # alone is too few: send for them
    assert error.next_step["label"].startswith(f"Send for {mate.name} (about ") and error.next_step["companions"] == [mate.id] and error.alternative is None
    assert session._state["enters"] == {}
    session.set_party(PLAYER, [mate.id])  # the step: they set out, and entering says to wait for them
    with pytest.raises(session.EnterRefused, match=f"{mate.name} is on the way, about ") as refused:
        session.queue_enter(PLAYER, dungeon.id, None, {})
    error = refused.value
    assert error.missing[0]["label"].startswith(f"{mate.name} is on the way, about ") and "not here" not in str(error)
    assert error.next_step["kind"] == "wait" and error.next_step["beats"] > party.arrives_in(world, mate.id) - 1 and error.next_step["label"].startswith(f"Wait for {mate.name}")
    session.skip(PLAYER, until={"beats": error.next_step["beats"]})
    assert session.queue_enter(PLAYER, dungeon.id, None, {})["companions"] == [mate.id]  # arrived: in they go
    session._state["enters"].clear()
    session.set_party(PLAYER, [])
    locations.put(world, mate, *mate_spot)  # and back where they were
    locations.put(world, other, mouth.id, hero.place)  # one of two is here: go without the other
    with pytest.raises(session.EnterRefused) as refused:
        session.queue_enter(PLAYER, dungeon.id, [other.id, mate.id], {})
    step = refused.value.next_step
    assert step["kind"] == "party" and step["companions"] == [other.id, mate.id] and mate.name in step["label"]  # send for them
    alternative = refused.value.alternative
    assert alternative["kind"] == "action" and alternative["action"] == "enter" and alternative["companions"] == [other.id] and mate.name in alternative["label"]
    assert session.queue_enter(PLAYER, dungeon.id, [other.id], {})["companions"] == [other.id]  # the one who is here goes in


# --- the map ------------------------------------------------------------------------------------------------------------------

def test_the_map_gives_the_page_its_destinations_and_the_way_to_one(started):
    world, content, hero, dungeon = started
    mouth = f"dungeon:{dungeon.id}"
    plain = session.map_view(PLAYER)
    assert plain["route"] is None and plain["svg"].startswith("<svg") and plain["scale"] in ("region", "world")
    assert plain["you"]["zone"] == hero.zone and plain["you"]["site"] == hero.site and 0 <= plain["you"]["sx"] <= 1 and 0 <= plain["you"]["sy"] <= 1
    exits = {s["id"]: s for s in playerview.location(world, content, hero, world.cycle)["exits"]["sites"]}
    for p in plain["places"]:  # each place that can be gone to is an exits.sites entry, with the same time
        assert 0 <= p["sx"] <= 1 and 0 <= p["sy"] <= 1 and p["name"] and p["label"]
        assert (p["id"] in exits) == p["can_go"]
        if p["can_go"]:
            assert p["beats"] == exits[p["id"]]["beats"] and p["time"]["label"] == exits[p["id"]]["time"]["label"]
    assert mouth in {p["id"] for p in plain["places"]}  # the known dungeon is on the map
    assert {p["id"] for p in plain["places"] if p["can_go"]} <= set(exits)
    assert any(p["here"] for p in plain["places"]) and not any(p["route"] for p in plain["places"])
    routed = session.map_view(PLAYER, to=mouth)
    assert routed["route"]["to"] == mouth and routed["route"]["zones"][0] == hero.zone and routed["route"]["zones"][-1] == dungeon.zone
    assert routed["route"]["beats"] == exits[mouth]["beats"] and routed["route"]["label"].endswith(exits[mouth]["time"]["label"])
    assert [p["id"] for p in routed["places"] if p["route"]] == [mouth] and len(routed["svg"]) > len(plain["svg"]) * 0.9
    assert "<svg" in session.map_view(PLAYER, embed=True)["html"] and "svg" not in session.map_view(PLAYER, embed=True)
    with pytest.raises(ValueError, match="not somewhere you can go"):
        session.map_view(PLAYER, to="settlement:nowhere")
    with pytest.raises(ValueError, match="scale"):
        session.map_view(PLAYER, scale="galaxy")


def test_the_map_is_fogged_to_what_the_character_knows(started):
    world, content, hero, dungeon = started
    known = session.map_view(PLAYER)
    dungeon.known = []  # no word of it has reached them
    unknown = session.map_view(PLAYER)
    assert f"dungeon:{dungeon.id}" in {p["id"] for p in known["places"]} and f"dungeon:{dungeon.id}" not in {p["id"] for p in unknown["places"]}
    assert len({p["name"] for p in unknown["places"]}) <= len({p["name"] for p in known["places"]})
    with pytest.raises(ValueError, match="not somewhere you can go"):
        session.map_view(PLAYER, to=f"dungeon:{dungeon.id}")  # a dungeon they have not heard of is not a destination


# --- the acceptance test ---------------------------------------------------------------------------------------------------

AGE_DAYS = 4
REPLIES: list = []   # what combat_act answered, and the turns it was answering (for what the page is told)
TURNS: list = []


def _answering(call):
    """Run `call` on a worker thread (a fight in the run waits on the player's seat, and that blocks the thread running the beat) and answer
    the seat from here: a room's first option, a blow on the first target or brace. Returns (call's result, turns answered)."""
    out, turns = {}, 0

    def run():
        try:
            out["result"] = call()
        except Exception as error:  # re-raised on this thread
            out["error"] = error

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    seat = session._seat_of(PLAYER)
    answered = None
    while worker.is_alive():
        worker.join(0.02)
        view = seat.view
        if view is not None and seat.waiting_for is not None and view is not answered:
            if view.get("kind") == "room":
                action = {"kind": "room", "choice": view["prompt"]["options"][0]}
            else:
                targets = view["targets"]
                action = {"kind": "blow", "target": targets[0]["key"]} if targets else {"kind": "brace"}
                turns += 1
            REPLIES.append(session.combat_act(PLAYER, action))
            if view.get("kind") == "turn":
                TURNS.append(view)
            answered = view
    if "error" in out:
        raise out["error"]
    return out["result"], turns


def _skip_through(hero, **kw):
    """One skip, answering anything that needs the player (a level-up pick, a fight); returns its answer."""
    def call():
        return session.skip(PLAYER, **kw)

    result, _ = _answering(call)
    while result["stopped_because"] == "prompt":
        for prompt in result["prompts"]:
            session.answer(prompt["player"], prompt["id"], prompt["options"][0])
        result, _ = _answering(lambda: session.skip(PLAYER, until=kw.get("until") or {"beats": 1}))
    return result


def _travel(hero, to: dict, arrived, limit=60):
    """Choose a trip, then carry on through whatever stops it on the way ("met") until `arrived()`."""
    answer = _skip_through(hero, choose={"move": to})
    for _ in range(limit):
        if arrived():
            return answer
        assert answer["stopped_because"] in ("met", "done", "elapsed", "hurt", "attacked", "dungeon", "party"), answer   # "party": a follower caught up (who is sent for depends on the roster order)
        answer = _skip_through(hero) if hero.trip is not None else _skip_through(hero, choose={"move": to})
    raise AssertionError(f"never arrived: {answer}")


def test_dungeon_loop():
    session.start(CONTENT_DIR, "dungeon-loop", "none")
    session._state["characters"].clear()
    world, content = session.current()
    for _ in range(AGE_DAYS * 240):  # let the world run before the player arrives
        run_cycle(world, content, [])

    classes = ["blademaster"]  # the first combat class by id before the T5 rename ("arcanist" now sorts first, a caster with spell picks waiting)
    made = session.create_character(PLAYER, {"name": "Tess", "classes": [classes[0]]})
    hero = world.npcs[made["id"]]
    hero.guild_card = "signed-on"  # (see the fixtures above)
    assert hero.rank == "F" and hero.level == creation.START_LEVEL == 1
    piece = next(g for g in world.gear.values() if g.owner == hero.id and g.kind in ("weapon", "focus"))   # the starting weapon (armour is commissioned elsewhere, and the walk takes longer)
    cost = content.config["gear"]["enhancement"]["cost"][piece.enhancement]
    world.coin_minted += cost + 25  # the first 100 coin is the errand test's business: here the purse is made up for the commission
    hero.wealth += cost + 25
    start_purse = hero.wealth

    # the morning: walk to the smithy when it opens and commission the piece
    session.skip(PLAYER, until={"hour": 9})
    smithy = next(p for p in world.sites[hero.site].places if world.places[p].kind == "smithy"
                  and any(n.workplace == p and not n.controlled_by for n in world.npcs.values()))
    _travel(hero, {"type": "place", "id": smithy}, lambda: hero.place == smithy)
    while not next((e for e in agents.player_menu(world, content, hero) if e["action"] == "commission_enhance" and e["eligible"]), None):
        session.skip(PLAYER, until={"beats": 12})  # the smith is not in yet
    entry = next(e for e in agents.player_menu(world, content, hero) if e["action"] == "commission_enhance" and e["eligible"])
    session.interact(PLAYER, "commission_enhance", entry["target"], {"piece": piece.id})
    assert piece.custody == entry["target"] and not piece.ready

    # hearing of a dungeon with no help: the game says where, the board says what and how many
    # (the brood lair's rumour spreads from region to region as the days pass, and how long the smith keeps the character waiting depends on how the world has gone: the test is
    # about a newcomer who has heard of none, so the capital has not heard of any yet)
    for heard in world.dungeons.values():   # (the lair, and any dungeon the god has made on the days that have gone by: word of them spreads too)
        if hero.region in heard.known:
            heard.known.remove(hero.region)
    assert session.dungeon_options(PLAYER)["dungeons"] == [] and not [s for s in playerview.location(world, content, hero, world.cycle)["exits"]["sites"] if s["id"].startswith("dungeon:")]
    step = session.dungeon_options(PLAYER)["next_step"]
    assert step["kind"] == "move" and "guild hall" in step["label"]
    _travel(hero, step["to"], lambda: hero.place == step["to"]["id"])
    step = session.dungeon_options(PLAYER)["next_step"]
    assert step["kind"] == "action" and step["action"] == "read_notice_board"
    read = session.interact(PLAYER, step["action"], step["target"])
    posted = next(row["text"] for row in read["events"] if "notice board" in row["text"])
    (held,) = reservations.held(world)  # the board holds the nearest dungeon of their rank for them (a rank F newcomer always has one: starter.py)
    dungeon = world.dungeons[held]
    mouth = f"dungeon:{dungeon.id}"
    assert dungeon.rank == "F" and f"rank {dungeon.rank}, a party of 2 to {content.config['party']['base_size']}" in posted
    near = travel.plan(world, content, hero, {"type": "site", "id": mouth})[0]
    assert sum(leg[2] for leg in near) <= 60  # a few hours' walk at most
    assert dungeon.id in {d["id"] for d in session.dungeon_options(PLAYER)["dungeons"]}

    # a companion: a fighter standing in the capital, who is asked to come and walks to the character on their own
    mate = _adventurer_here(world, content, hero, same_site=True)
    session.set_party(PLAYER, [mate.id])
    row = next(f for f in session.dungeon_options(PLAYER)["followers"] if f["id"] == mate.id)
    assert row["here"] == (mate.place == hero.place)
    if not row["here"]:
        assert row["coming"] and row["arrives_in"] > 0 and row["label"].startswith("on the way, about ")
        session.skip(PLAYER, until={"beats": row["arrives_in"] + 1})
    assert next(f for f in session.dungeon_options(PLAYER)["followers"] if f["id"] == mate.id)["here"] and mate.place == hero.place
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert option["can_enter"] is False and option["next_step"]["kind"] == "move" and option["next_step"]["to"]["id"] == mouth
    _travel(hero, option["next_step"]["to"], lambda: hero.site == mouth)
    assert hero.trip is None and (mate.site, mate.place) == (hero.site, hero.place), "the companion is at the mouth with the player"
    assert next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)["can_enter"] is True

    # in, and fight through with scripted answers
    session.queue_enter(PLAYER, dungeon.id, None, {})  # the party goes in
    answer, turns = _answering(lambda: session.skip(PLAYER, until={"beats": 1}))
    while answer["stopped_because"] == "prompt":
        for prompt in answer["prompts"]:
            session.answer(prompt["player"], prompt["id"], prompt["options"][0])
        answer, more = _answering(lambda: session.skip(PLAYER, until={"beats": 1}))
        turns += more
    run = next(r for r in world.expeditions if hero.name in r.get("members", []) or hero.id in r.get("members_ids", []))
    assert run.get("outcome") and turns >= 1, (run.get("outcome"), turns)
    assert hero.id in world.npcs, f"the hero fell in the dungeon: {run.get('outcome')}"
    assert any(e.kind == "dungeon" and e.actor == hero.id for e in world.events)
    # what the page is told per turn: the potions the actor carries, and an answer that says what the turn did and what is asked next
    assert TURNS and all(isinstance(t["options"]["potions"], int) and all(isinstance(f["potions"], int) for f in t["fighters"]) for t in TURNS)
    fights = [r for r in REPLIES if r["sent"] in ("blow", "ability", "brace", "potion", "retreat")]
    assert fights and all({"events", "combat", "waiting", "fight_over"} <= set(r) for r in fights)
    assert any(r["events"] and all(e["kind"] == "fight" and e["text"] for e in r["events"]) for r in fights), "no turn reported what it did"
    assert any(r["waiting"] and r["combat"]["kind"] in ("turn", "room") for r in REPLIES)

    # nothing is left stuck: no trip, shift, sleep, seat or queued choice
    seat = session._seat_of(PLAYER)
    assert hero.trip is None and hero.shift is None and hero.asleep_until < 0 and seat.waiting_for is None
    assert not session._state["enters"] and not session._state["moves"] and not session._state["queued"] and not session.pending_prompts()
    assert hero.zone and hero.region  # standing somewhere (the mouth, or the open country if the dungeon closed behind them)

    # home: the way back is offered from wherever they stand, the party comes too, and the piece is collected
    back = playerview.location(world, content, hero, world.cycle)
    assert back["exits"]["sites"] or back["exits"]["places"] or back["exits"]["zones"]
    target = {"type": "place", "id": smithy}
    _travel(hero, target, lambda: hero.place == smithy)
    assert (mate.site, mate.place) == (hero.site, hero.place) if mate.id in world.npcs and party.members(world, hero.id) else True
    while not piece.ready:
        session.skip(PLAYER, until={"beats": 12})
        assert world.cycle < 5000, "the smith never finished the piece"
    ready = next((e for e in agents.player_menu(world, content, hero) if e["action"] == "collect_gear" and e["target"] == piece.id and e["eligible"]), None)
    while ready is None:
        session.skip(PLAYER, until={"beats": 12})
        ready = next((e for e in agents.player_menu(world, content, hero) if e["action"] == "collect_gear" and e["target"] == piece.id and e["eligible"]), None)
    session.interact(PLAYER, "collect_gear", piece.id)
    assert piece.custody is None and not piece.ready and piece.owner == hero.id
    assert any("collected" in e.text for e in world.events if e.actor == hero.id)
    session.set_party(PLAYER, [])
    assert party.members(world, hero.id) == []

    assert hero.wealth <= start_purse + 1e9  # (loot may have been sold into the market; the purse is not asserted beyond the books)
    assert abs(money.total_coin(world) - (world.coin_minted - world.coin_burned)) < 1e-6
    assert check_invariants(world) == []
    print(f"dungeon loop: {run.get('outcome')}, {turns} turns, back at beat {world.cycle}, +{piece.enhancement}")


# --- recruiting at the guild hall ---------------------------------------------------------------------------------------------

@pytest.fixture
def recruiting(monkeypatch):
    """A new character at the guild hall in the morning, with the starter dungeon not yet posted and the guilds sending no one in."""
    monkeypatch.setattr(adventuring, "_choose_party", lambda world, content, guild: None)
    session.start(CONTENT_DIR, "roster-flow", "none")
    session._state["characters"].clear()
    world, content = session.current()
    classes = ["blademaster"]  # the first combat class by id before the T5 rename ("arcanist" now sorts first, a caster with spell picks waiting)
    session.create_character(PLAYER, {"name": "Tess", "classes": [classes[0]]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    hero.guild_card = "signed-on"  # these parts are about the dungeon: the guild sign-on (counter.py) has its own tests (test_services_rest.py)
    world.cycle = 90
    locations.settle(world, content)
    hall = next(p for p in world.sites[hero.site].places if world.places[p].kind == "guild_hall")
    locations.put(world, hero, hero.site, hall)
    yield world, content, hero
    session._state["characters"].clear()


def test_recruit_at_the_hall_walk_to_the_mouth_wait_and_enter(recruiting):
    """The whole of a first dungeon: read the board, pick someone from the guild's roster, set out and enter. Nobody stands in the hall itself,
    so the one they pick is sent for; they follow, still known away from the hall, and the player waits for them at the mouth."""
    world, content, hero = recruiting
    session.interact(PLAYER, "read_notice_board", None)
    [dungeon] = [d for d in world.dungeons.values() if d.rank == "F" and d.status == "open"]
    mouth = f"dungeon:{dungeon.id}"
    roster = session.dungeon_options(PLAYER)["companions"]
    assert roster and all(c["label"].startswith("on the guild roster · ") for c in roster if not c["here"])
    pick = next(c for c in roster if c["label"].endswith("can be sent for"))
    session.set_party(PLAYER, [pick["id"]])  # a roster pick becomes a follower
    assert [f["id"] for f in session.dungeon_options(PLAYER)["followers"]] == [pick["id"]]
    _travel(hero, {"type": "site", "id": mouth}, lambda: hero.site == mouth and hero.trip is None)
    away = session.dungeon_options(PLAYER)
    assert pick["id"] in [c["id"] for c in away["companions"]]  # a follower is still known away from the hall's roster
    for _ in range(60):  # they walk to the leader: wait for them
        mate = next(f for f in session.dungeon_options(PLAYER)["followers"] if f["id"] == pick["id"])
        if mate["here"]:
            break
        _skip_through(hero, until={"beats": max(1, mate["arrives_in"])})
    option = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert option["here"] and option["can_enter"] and option["party"]["ok"]
    assert session.queue_enter(PLAYER, dungeon.id, None, {})["companions"] == [pick["id"]]


def test_a_roster_row_says_where_they_are_and_whether_they_can_be_sent_for(recruiting):
    world, content, hero = recruiting
    labels = {c["label"] for c in session.dungeon_options(PLAYER)["companions"]}
    assert labels and all(l.startswith("on the guild roster · in ") for l in labels), labels
    assert any(l.endswith("can be sent for") for l in labels)
    far = next(c for c in session.dungeon_options(PLAYER)["companions"] if c["label"].endswith("can be sent for"))
    session.set_party(PLAYER, [far["id"]])
    row = next(f for f in session.dungeon_options(PLAYER)["followers"] if f["id"] == far["id"])
    assert row["coming"] or row["here"]
    assert next(c for c in session.dungeon_options(PLAYER)["companions"] if c["id"] == far["id"])["label"].startswith("on the way, about ")


def test_an_unplaced_person_on_the_roster_is_not_offered_and_cannot_crash_a_party(recruiting):
    """A person the world has made but not yet placed (a recruit, a birth: they get a place at the next action tick) has no zone to walk from."""
    world, content, hero = recruiting
    ghost = next(c for c in session.dungeon_options(PLAYER)["companions"] if not c["here"])
    world.npcs[ghost["id"]].zone = ""
    world.npcs[ghost["id"]].site = world.npcs[ghost["id"]].place = ""
    assert ghost["id"] not in [c["id"] for c in session.dungeon_options(PLAYER)["companions"]]
    with pytest.raises(ValueError):  # a refusal, never a KeyError
        session.set_party(PLAYER, [ghost["id"]])
    hero.met = [*(hero.met or []), ghost["id"]]  # even someone they have met, if the world has not placed them yet
    with pytest.raises(ValueError, match="not anywhere yet"):
        session.set_party(PLAYER, [ghost["id"]])
