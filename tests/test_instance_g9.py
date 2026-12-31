"""G9, the dungeon as its own instance (docs/TIME_G9.md, Daryl's decision 1): while a party is inside a dungeon it is away from the world, and the world
goes on without it. The run takes world time (config dungeons.time), the dungeon is occupied, nothing in the world reaches the party, and the run's
result lands when it comes out, in the world as it stands by then."""
import copy
import dataclasses
from pathlib import Path

import pytest

from instance_helpers import come_out
from test_dungeon_choices import ready_party  # noqa: F401
from test_dungeon_loop import _adventurer_here, _answering, _skip_through, _travel, started  # noqa: F401  (the fixture is used by name)
from worldgod import adventuring, dungeon_ops, expedition, instance, locations, party, rules, saves, session
from worldgod.content import load_content
from worldgod.cycle import run_cycle
from worldgod.dungeon_choices import enter_dungeon
from worldgod.model import Event

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def _fields(person) -> dict:
    return {k: v for k, v in dataclasses.asdict(person).items() if k not in ("away", "decide_offset")}   # decide_offset is a cache of a seeded number (commitments.offset), not world state


def _go_in(content, seed, at=1, prep=None):
    world, dungeon, hero, mate = ready_party(content, seed)
    world.cycle = at
    if prep:
        prep(world, hero, mate)   # how they stand as they go in
    entered = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, at)
    assert entered["outcome"] == "away", entered
    return world, dungeon, hero, mate, entered


# --- going in ----------------------------------------------------------------------------------------------------------------

def test_going_in_takes_the_party_out_of_the_world_and_occupies_the_dungeon(content):
    world, dungeon, hero, mate, entered = _go_in(content, "away-in")
    rooms = len(dungeon.rooms)
    cfg = content.config["dungeons"]["time"]
    assert instance.duration(content, dungeon) == max(cfg["min_beats"], cfg["beats_per_room"] * rooms)
    assert entered["return_at"] == 1 + instance.duration(content, dungeon)
    assert hero.away == mate.away == dungeon.id and dungeon.occupied_by == entered["party"]
    assert instance.inside(world, hero.id) == dungeon.id
    assert instance.view(world, hero.id) == {"dungeon": dungeon.id, "room": 0, "rooms": rooms, "playing": False}   # away: no room is being played yet
    assert dungeon.status == "open" and not world.expeditions, "the run's result is applied at the exit, not at the entry"
    assert "away in" in instance.away_note(world, hero)
    # nobody else may go in, and nobody can go in twice
    refused = enter_dungeon(world, content, mate, dungeon.id, [], {}, 2)
    assert refused["outcome"] == "refused" and ("inside" in refused["reason"] or "away" in refused["reason"])


def test_a_run_through_a_short_dungeon_takes_at_least_the_minimum(content):
    world, dungeon, hero, mate = ready_party(content, "away-min")
    dungeon.rooms = dungeon.rooms[:1]
    assert instance.duration(content, dungeon) == content.config["dungeons"]["time"]["min_beats"]
    dungeon.rooms = dungeon.rooms * 9
    assert instance.duration(content, dungeon) == 9 * content.config["dungeons"]["time"]["beats_per_room"]


# --- the world goes on, and does not reach them -----------------------------------------------------------------------------

def test_the_world_goes_on_without_the_party_and_nothing_in_it_reaches_them(content):
    def prep(world, *people):
        from worldgod.combat import combatant_of_person
        for person in people:
            person.wealth = 500.0
            person.hp = combatant_of_person(world, person).max_hp * 0.7   # hurt (but rested enough to go in): they would mend if the world reached them
            person.mp = 0.0

    world, dungeon, hero, mate, entered = _go_in(content, "away-beats", at=236, prep=prep)   # the 240th beat (hunger, rent, levies, the dungeon's regrowth) falls inside
    before = {p.id: _fields(p) for p in (hero, mate)}
    names = (hero.name, mate.name)
    events_at = len(world.events)
    dungeon.last_entered = 236
    while world.cycle < entered["return_at"] - 1:
        run_cycle(world, content, [])
        assert hero.away and mate.away
        assert {p.id: _fields(p) for p in (hero, mate)} == before, f"the world reached them on beat {world.cycle}"
        assert hero.id not in world.unfed and mate.id not in world.unfed
        assert hero not in world.people_in(hero.region) and hero.id not in locations.people_at(world, hero.place or "-")
        assert not [e for e in world.events[events_at:] if any(n in e.text for n in names) and e.kind != "invariant"]
        assert dungeon.occupied_by == entered["party"] and dungeon.status == "open" and not world.expeditions
    assert world.cycle >= 240, "a slow beat went by with them away"
    assert dungeon.last_entered == 236   # (it did not refill or change while they were in)
    run_cycle(world, content, [])   # their time is up on this beat: they come out
    assert world.cycle == entered["return_at"] and not hero.away and not mate.away and not dungeon.occupied_by
    assert world.expeditions[-1]["party"] == entered["party"] and world.expeditions[-1]["cycle"] == entered["return_at"]
    assert not [e for e in world.events if e.kind == "invariant"], "the world touched them"
    assert "instances" not in world.settings


def test_a_person_who_is_away_cannot_be_acted_on_or_asked(content):
    world, dungeon, hero, mate, entered = _go_in(content, "away-refuse")
    stranger = next(p for p in world.npcs.values() if p.region == hero.region and not p.away and not p.controlled_by and "wild" not in p.tags)
    action = next(a for a in content.actions.values() if a.get("target") == "npc_in_region")
    assert "inside a dungeon" in rules.requirements_met(action, mate, world, stranger.id)
    assert "away in" in rules.requirements_met(action, stranger, world, mate.id)
    stranger.controlled_by = "p-other"
    assert "away in" in party.problem(world, content, stranger, [mate.id])
    from worldgod import knowledge
    assert mate.id not in knowledge.known_people(world, content, stranger)


def test_nothing_is_decided_for_a_party_that_is_away(content):
    world, dungeon, hero, mate, entered = _go_in(content, "away-choose")
    from worldgod.cycle import _npc_intents
    import random
    intents = []
    for beat in range(content.config["time"]["clocks"]["action_every"]):  # each person's own beat comes round once in a window
        world.cycle = beat
        intents += _npc_intents(world, content)
    assert intents
    assert not [i for i in intents if i.actor_id in (hero.id, mate.id)]


# --- the guilds' parties ----------------------------------------------------------------------------------------------------

def _guild_world(content, seed):
    """A world with a guild whose rested adventurers can go into one open dungeon of their rank."""
    from worldgod.character import initialise
    from worldgod.model import NPC
    world, dungeon, hero, mate = ready_party(content, seed)
    hero.controlled_by = ""
    guild = next(iter(world.guilds.values()))
    dungeon.known = [guild.region]
    for k in range(3):
        person = NPC(id=f"adv-{k}", name=f"Adventurer {k + 1}", faction=None, region=guild.region, archetype="guard", protected=False, cls="fighter")
        initialise(person, content.classes["fighter"], world, content, 20)
        person.rank = dungeon.rank
        person.tags.append("adventurer")
        world.npcs[person.id] = person
    for person in (hero, mate):
        person.faction = None
        person.tags.append("adventurer")
        person.region = guild.region
    return world, dungeon, guild


def test_a_guilds_party_goes_away_for_the_run_and_comes_back_with_its_result(content):
    world, dungeon, guild = _guild_world(content, "away-guild")
    world.cycle = 12
    sent = adventuring.adventure(world, content, 12)
    assert len(sent) == 1 and sent[0]["kind"] == "guild"
    record = sent[0]
    members = [world.npcs[m] for m in record["members"]]
    assert all(m.away == dungeon.id for m in members) and dungeon.occupied_by == record["party"]
    assert not adventuring.roster(world, guild) or not set(record["members"]) & {p.id for p in adventuring.roster(world, guild)}
    assert adventuring.adventure(world, content, 12) == [], "the dungeon is occupied: no other party goes in"
    assert not world.expeditions and dungeon.status == "open"
    while world.cycle < record["return_at"]:
        run_cycle(world, content, [])
    assert all(not m.away for m in members) and not dungeon.occupied_by
    assert world.expeditions[-1]["party"] == record["party"] and world.expeditions[-1]["cycle"] == record["return_at"]
    assert dungeon.status in ("open", "cleared")


def test_an_occupied_dungeon_neither_collapses_nor_regrows(content):
    world, dungeon, hero, mate, entered = _go_in(content, "away-hold")
    dungeon.expires = 2
    world.cycle = 10
    assert dungeon_ops.expire_due(world, 10) == [] and dungeon.status == "open"
    dungeon.treasury = 0.0
    dungeon.treasure_cap = 50.0
    assert dungeon_ops.regenerate(world, content, 10 ** 6) == 0.0 and dungeon.treasury == 0.0
    instance.leave(world, entered["party"])
    assert dungeon_ops.expire_due(world, 10) == [dungeon] and dungeon.status == "collapsed"


# --- the result lands at the exit -------------------------------------------------------------------------------------------

def test_a_death_inside_is_applied_on_the_way_out_not_before(content, monkeypatch):
    world, dungeon, hero, mate, entered = _go_in(content, "away-death")
    from worldgod.combat import Result

    def lost(content_, rng, party_, foes, **kw):
        return Result(winner="foes", rounds=1, log=["they are beaten"], hp={c.key: 0.0 for c in party_}, potions_used={}, fallen=[c.key for c in party_], loot={})

    monkeypatch.setattr(expedition, "fight", lost)
    monkeypatch.setattr(expedition, "death_chance", lambda content_, person: 1.0)
    for _ in range(entered["return_at"] - world.cycle - 1):
        run_cycle(world, content, [])
        assert hero.power > 0 and hero.id in world.npcs, "they cannot die while away"
    record = come_out(world, content, entered)
    assert record["outcome"] == "wiped" and record["died"] == [mate.name]  # the companion's death is rolled as ever; the player's character waits on their choice (fall.py)
    assert hero.power > 0 and hero.fall and hero.fall["kind"] == "dungeon" and not hero.away and mate.id not in world.npcs
    from worldgod import fall
    fall.apply(world, content, hero.id, hero.fall["id"], "fade")
    assert hero.id in world.dead and hero.id in world.graves


def test_the_run_is_settled_at_the_beat_they_come_out(content):
    world, dungeon, hero, mate, entered = _go_in(content, "away-settle", at=5)
    purse = hero.wealth
    record = come_out(world, content, entered)
    assert record["cycle"] == entered["return_at"] != 5
    assert record["away"] == {"entered": 5, "returned": entered["return_at"], "beats": entered["return_at"] - 5, "news": record["away"]["news"]}
    assert world.expeditions[-1] is record or world.expeditions[-1]["party"] == record["party"]
    assert record["coin_by"][hero.id] == round(hero.wealth - purse, 2)
    assert record["entered_by"] == hero.id


# --- a save made while they are away ----------------------------------------------------------------------------------------

def test_a_save_made_while_they_are_away_carries_the_instance(content, monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, dungeon, hero, mate, entered = _go_in(content, "away-save")
    saves.save(world, "mid-run")
    again = saves.load("mid-run").world
    h, m = again.npcs[hero.id], again.npcs[mate.id]
    d = again.dungeons[dungeon.id]
    assert h.away == m.away == dungeon.id and d.occupied_by == entered["party"] and again.settings["instances"][entered["party"]]["return_at"] == entered["return_at"]
    assert instance.view(again, hero.id)["dungeon"] == dungeon.id
    while again.cycle < entered["return_at"]:
        run_cycle(again, content, [])
    assert not h.away and not m.away and not d.occupied_by and again.expeditions[-1]["party"] == entered["party"]


# --- the player's own run, through the session ------------------------------------------------------------------------------

def _at_the_mouth(started):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    locations.put(world, hero, mate.site, mate.place)
    session.set_party(PLAYER, [mate.id])
    mouth = f"dungeon:{dungeon.id}"
    for _ in range(60):
        if hero.site == mouth:
            break
        _skip_through(hero, choose={"move": {"type": "site", "id": mouth}}) if hero.trip is None else _skip_through(hero)
    assert hero.site == mouth and mate.site == mouth
    from worldgod.combat import combatant_of_person
    for member in (hero, mate):   # the walk may meet a roadside foe (what it meets moves with any change to the world's draws), and a party that is hurt is refused at the door: these parts are about the run, so they arrive rested
        member.hp = combatant_of_person(world, member).max_hp
    return world, content, hero, mate, dungeon


def test_the_players_run_takes_world_time_and_ends_with_a_while_you_were_away(started, monkeypatch):
    world, content, hero, mate, dungeon = _at_the_mouth(started)
    entered_at = world.cycle
    wait = instance.duration(content, dungeon)
    seen = []
    real = session.run_cycle

    def watching(w, c, intents=(), progress=None):
        events = real(w, c, intents, progress=progress)
        seen.append({"cycle": w.cycle, "view": instance.view(w, hero.id), "state": session.player_view(PLAYER)["instance"],
                     "away": (hero.away, mate.away), "expeditions": len(w.expeditions)})
        if w.cycle == entered_at + 3:   # something the world does while they are in
            w.events.append(Event(cycle=w.cycle, kind="famine", text=f"Famine grips {w.regions[next(iter(w.regions))].name}: 3 of 4 people are starving."))
        return events

    monkeypatch.setattr(session, "run_cycle", watching)
    session.queue_enter(PLAYER, dungeon.id, None, {})
    answer, _ = _answering(lambda: session.skip(PLAYER, until={"beats": 60}))
    while answer["stopped_because"] == "prompt":
        for prompt in answer["prompts"]:
            session.answer(prompt["player"], prompt["id"], prompt["options"][0])
        answer, _ = _answering(lambda: session.skip(PLAYER, until={"beats": 60}))
    assert answer["stopped_because"] in ("done", "hurt", "goal", "dungeon"), answer
    # the world's beats went by while they were away, and the page was told so
    assert world.cycle >= entered_at + wait and world.cycle == answer["to_beat"]
    inside = [row for row in seen if row["away"] == (dungeon.id, dungeon.id)]
    assert len(inside) >= wait - 1 and all(row["state"] is not None and row["state"]["dungeon"] == dungeon.id for row in inside)
    assert all(row["expeditions"] == 0 for row in inside), "the result is applied when they come out"
    assert [row["cycle"] for row in seen] == list(range(entered_at + 1, world.cycle + 1))
    assert not hero.away and not mate.away and session.player_view(PLAYER)["instance"] is None
    summary = answer["run_summary"]
    assert summary["away"]["beats"] == world.cycle - entered_at - 0 or summary["away"]["beats"] >= wait
    assert summary["away"]["label"] and summary["away"]["from"] != summary["away"]["to"]
    assert any("Famine has gripped" in line for line in summary["away"]["news"]), summary["away"]
    assert "away" in summary["lines"][1].lower()


def test_a_dungeon_with_a_party_in_it_is_shown_as_taken(started):
    world, content, hero, dungeon = started
    dungeon.occupied_by = "someone-party-1"
    entry = next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)
    assert entry["taken"] and not entry["can_enter"] and "another party is inside" in entry["why_not"]
    assert entry["inside"]["beats"] == instance.duration(content, dungeon) and entry["inside"]["label"]
    dungeon.occupied_by = ""
    assert not next(d for d in session.dungeon_options(PLAYER)["dungeons"] if d["id"] == dungeon.id)["taken"]


def test_a_companion_who_is_away_is_shown_as_away_and_cannot_be_named(started):
    world, content, hero, dungeon = started
    mate = _adventurer_here(world, content, hero)
    locations.put(world, hero, mate.site, mate.place)
    mate.away = dungeon.id
    options = session.dungeon_options(PLAYER)
    row = next(c for c in options["companions"] if c["id"] == mate.id)
    assert row["away"] and not row["here"] and "away in" in row["label"]
    hero.met = [*(hero.met or []), mate.id]
    book = session.people_view(PLAYER, {"q": mate.name})
    entry = next(r for r in book["rows"] if r["id"] == mate.id)
    assert "away in" in entry["away"] and not entry["here"] and entry["step"] is None


# --- two players: one is away, the other's world goes on ----------------------------------------------------------------------

def test_while_one_player_is_away_the_other_carries_on_and_the_run_lands_in_the_others_skip():
    from test_two_seats import _two, _walk
    from worldgod import gods
    world, content, a, b, smith, square, inn = _two()
    content.config["dungeons"]["rank_weights"] = {r: (1 if r == "F" else 0) for r in content.config["ranks"]["letters"]}   # a rank F dungeon (the god draws a rank by weight)
    dungeon = gods.god_acts(world, content, content.config["dungeons"]["build_interval"])[0]
    dungeon.known = sorted({a.region, world.zones[dungeon.zone].region})
    party_ = expedition.form_party(world, content, [a.id], party_id="p1-party-test")
    entered = instance.send(world, content, party_, [a], dungeon, world.cycle, "player", {"person": a.id, "n": world.cycle, "choices": {}})
    assert a.away == dungeon.id and not b.away and session.player_view("p1")["instance"]["dungeon"] == dungeon.id and session.player_view("p2")["instance"] is None
    session.leave_seat("p1")   # (no one answers for Ada here: the seat answers for her)
    walked = session.skip("p2", choose=_walk(inn))
    assert walked["stopped_because"] == "done" and b.place == inn and a.away, "Bryn's walk is not held up by Ada being inside"
    with pytest.raises(ValueError, match="inside a dungeon"):
        session.queue_action("p1", "rest_open", None)
    waited = session.skip("p2", until={"beats": instance.duration(content, dungeon) + 5})
    assert not a.away and world.expeditions and world.expeditions[-1]["party"] == "p1-party-test", waited
    assert world.cycle >= entered["return_at"] and not b.away


def test_a_game_saved_while_the_party_is_away_loads_still_away_and_the_run_carries_on(started, monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero, mate, dungeon = _at_the_mouth(started)
    session.set_mode("world")   # (time runs on request: the entry is made on one beat and the party is away after it)
    session.queue_enter(PLAYER, dungeon.id, None, {})
    session.advance(1)
    assert hero.away == dungeon.id and mate.away == dungeon.id
    session.save_slot(PLAYER, "slot-1")
    session.advance(2)   # the world goes on after the save
    session.load_slot(PLAYER, "slot-1", confirm=True)
    world, content = session.current()
    hero, mate = world.npcs[hero.id], world.npcs[mate.id]
    assert hero.away == mate.away == dungeon.id and world.dungeons[dungeon.id].occupied_by
    assert session.player_view(PLAYER)["instance"]["dungeon"] == dungeon.id
    session.set_mode("adventure")
    answer, _ = _answering(lambda: session.skip(PLAYER, until={"beats": 60}))
    while answer["stopped_because"] == "prompt":
        for prompt in answer["prompts"]:
            session.answer(prompt["player"], prompt["id"], prompt["options"][0])
        answer, _ = _answering(lambda: session.skip(PLAYER, until={"beats": 60}))
    assert not hero.away and not mate.away and not world.dungeons[dungeon.id].occupied_by
    assert answer["run_summary"] is not None and answer["run_summary"]["away"]["beats"] >= instance.duration(content, world.dungeons[dungeon.id]) - 1
    assert answer["stopped_because"] == "done" and answer["detail"] == "You are out of the dungeon."
