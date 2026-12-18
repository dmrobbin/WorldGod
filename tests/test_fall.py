"""The fall of a player's character (fall.py): every time one is beaten down to nothing the world stops and the player chooses to continue their legend
(a wheel against the chance of death) or to fade into history. The wheel's stop is drawn when the character falls, from the world seed, so a reload,
a save and load, or a replay cannot change it. CPU people never come here."""
import copy
from pathlib import Path

import pytest

from worldgod import combat, creation, fall, saves, session, succession
from worldgod.content import build_world, load_content
from worldgod.playerchar import untouchable

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _hero(content, seed="fall-a", player="p1", reclasses=0):
    world = build_world(content, seed)
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 3}, "p1-character-x", "capital", player_id=player)
    person.reclasses = reclasses
    return world, person


# --- the chance, as it is told ----------------------------------------------------------------------------------------------

def test_the_chance_is_told_as_it_is():
    assert fall.odds_text(0.3333) == "1 in 3"
    assert fall.odds_text(1 / 5) == "1 in 5" and fall.odds_text(1 / 6) == "1 in 6"
    assert fall.odds_text(0.4) == "40 in 100" and fall.odds_text(1.0) == "certain" and fall.odds_text(0.0) == "never"


def test_each_class_change_lowers_the_chance_as_it_does_in_a_dungeon(content):
    for reclasses, odds in ((0, "1 in 3"), (1, "1 in 5"), (2, "1 in 6")):
        world, person = _hero(content, reclasses=reclasses)
        assert fall.begin(world, content, person, "road", "beaten", "You were beaten.")
        assert fall.view(world, content, person)["odds"] == odds


# --- who is asked -----------------------------------------------------------------------------------------------------------

def test_only_a_character_a_player_is_playing_falls_to_a_wheel(content):
    world, cpu = _hero(content, player="")
    assert not fall.begin(world, content, cpu, "road", "beaten", "x") and cpu.fall is None and cpu.hp != 0.0
    world, held = _hero(content)
    held.held = True
    assert not fall.begin(world, content, held, "road", "beaten", "x") and held.fall is None  # a held character cannot die at all
    world, stand_in = _hero(content)
    stand_in.stand_in = True
    assert not fall.begin(world, content, stand_in, "road", "beaten", "x")


def test_a_fallen_character_waits_where_they_stand_and_nothing_can_touch_them(content):
    world, hero = _hero(content)
    zone, site = hero.zone, hero.site
    assert fall.begin(world, content, hero, "dungeon", "from wounds", "You fell.")
    assert hero.fall and hero.hp == 0.0 and hero.power > 0 and (hero.zone, hero.site) == (zone, site)
    assert untouchable(hero) and not succession.doomed(content, hero)
    hero.power = 0.0  # even a death step finds them untouchable until they have chosen
    succession.resolve_deaths(world, content, world.cycle)
    assert hero.id in world.npcs and fall.pending(world) == [hero]
    assert fall.begin(world, content, hero, "road", "again", "x") and hero.fall["kind"] == "dungeon"  # a second blow is not a second fall


# --- the wheel --------------------------------------------------------------------------------------------------------------

def test_the_wheels_stop_is_drawn_from_the_world_seed_and_the_fall_not_from_when_you_ask(content):
    world1, hero1 = _hero(content, seed="fall-seed")
    world2, hero2 = _hero(content, seed="fall-seed")
    fall.begin(world1, content, hero1, "road", "c", "w")
    world2.cycle = world1.cycle
    fall.begin(world2, content, hero2, "road", "c", "w")
    assert hero1.fall["roll"] == hero2.fall["roll"] and 0.0 <= hero1.fall["roll"] < 1.0
    world3, hero3 = _hero(content, seed="another-seed")
    fall.begin(world3, content, hero3, "road", "c", "w")
    assert hero3.fall["roll"] != hero1.fall["roll"]
    world4, hero4 = _hero(content, seed="fall-seed")
    world4.cycle = world1.cycle + 1
    fall.begin(world4, content, hero4, "road", "c", "w")
    assert hero4.fall["roll"] != hero1.fall["roll"]  # a different fall is a different draw


def test_continuing_lives_when_the_wheel_stops_outside_the_end_and_dies_inside_it(content):
    for roll, dies in ((0.0, True), (0.3, True), (0.34, False), (0.99, False)):
        world, hero = _hero(content)
        fall.begin(world, content, hero, "dungeon", "from wounds taken in the crypt", "You fell.")
        hero.fall["roll"] = roll
        events = fall.apply(world, content, hero.id, hero.fall["id"], "continue")
        assert events
        assert (hero.id in world.dead) == dies and (hero.id in world.npcs) == (not dies)
        if dies:
            assert world.graves[hero.id]["cause"] == "from wounds taken in the crypt" and hero.id not in world.npcs
            assert hero.controlled_by in world.released_players
        else:
            assert hero.fall is None and hero.hp == 1.0 and hero.power > 0 and hero.last_fall["died"] is False


def test_fading_into_history_always_dies_whatever_the_wheel_held(content):
    world, hero = _hero(content)
    fall.begin(world, content, hero, "hunt", "beaten by the red slime on a hunt", "You were beaten.")
    hero.fall["roll"] = 0.99  # the wheel would have spared them
    fall.apply(world, content, hero.id, hero.fall["id"], "fade")
    assert hero.id in world.dead and world.graves[hero.id]["cause"] == "beaten by the red slime on a hunt"
    assert any("has fallen" in e.text and e.kind == "death" for e in world.events)


def test_an_answer_that_does_not_fit_what_is_waiting_does_nothing(content):
    world, hero = _hero(content)
    assert fall.apply(world, content, hero.id, "road:1", "fade") == []  # nothing is waiting
    fall.begin(world, content, hero, "road", "c", "w")
    assert fall.apply(world, content, hero.id, "road:999", "fade") == [] and fall.apply(world, content, hero.id, hero.fall["id"], "run") == []
    assert hero.fall and hero.id in world.npcs


# --- the other ways to fall -------------------------------------------------------------------------------------------------

def test_an_ability_that_drops_a_player_to_zero_asks_the_player_and_a_cpu_still_dies_by_the_roll(content, monkeypatch):
    from worldgod import expedition
    monkeypatch.setattr(expedition, "death_chance", lambda content_, person: 1.0)
    world, hero = _hero(content)
    _, foe = _hero(content, player="")
    foe.id, foe.name = "foe-x", "Brigand"
    world.npcs[foe.id] = foe
    ability = next(a for a in world.content.abilities if world.content.abilities[a]["type"] in combat.PHYSICAL)
    hero.hp = 1.0
    combat.ability_hit(world, foe, hero, ability)
    assert hero.fall and hero.fall["kind"] == "struck" and hero.power > 0 and "Brigand" in hero.fall["cause"]
    world2, victim = _hero(content, player="")
    world2.npcs[foe.id] = foe
    victim.hp = 1.0
    combat.ability_hit(world2, foe, victim, ability)
    assert victim.fall is None and victim.power == 0.0


def test_a_character_who_becomes_a_stand_in_while_fallen_is_spared(content):
    from worldgod import playerchar
    world, hero = _hero(content)
    fall.begin(world, content, hero, "dungeon", "c", "w")
    assert playerchar.abandon(world, "p1") and hero.controlled_by == "p1"  # there is no walking away from a fall
    assert playerchar.log_off(world, "p1") and not hero.held
    playerchar.mark_stand_in(world, "p1")
    assert hero.fall is None and hero.hp == 1.0 and hero.stand_in and hero.id in world.npcs and fall.pending(world) == []


# --- a session: the world waits, the answer is logged, a save and a load change nothing -------------------------------------

@pytest.fixture
def played():
    session.start(CONTENT_DIR, "fall-session", "none")
    session._state["characters"].clear()
    session._state["queued"].clear()
    made = session.create_character("p1", {"name": "Tess", "classes": ["swordsman"]})
    world, content = session.current()
    yield world, content, world.npcs[made["id"]]
    session._state["characters"].clear()
    session._state["queued"].clear()


def test_while_a_fall_waits_the_world_and_every_choice_wait_with_it(played):
    world, content, hero = played
    fall.begin(world, content, hero, "road", "beaten on the road", "You were beaten.")
    view = session.player_view("p1")
    assert view["fall"]["odds"] == "1 in 3" and view["fall"]["name"] == "Tess" and "roll" not in view["fall"] and view["prompts"] == []
    cycle = world.cycle
    with pytest.raises(session.WaitingForPlayer) as waiting:
        session.advance(1)
    assert waiting.value.prompts[0]["kind"] == "fall" and world.cycle == cycle
    for attempt in (lambda: session.queue_action("p1", "work", None), lambda: session.interact("p1", "buy", None), lambda: session.skip("p1", until={"beats": 1}),
                    lambda: session.queue_move("p1", {"type": "stop"}), lambda: session.queue_sleep("p1", "inn"), lambda: session.abandon_character("p1"),
                    lambda: session.log_off_character("p1")):
        with pytest.raises(session.FallWaiting):
            attempt()
    with pytest.raises(ValueError):
        session.answer_fall("p1", "maybe")


def test_the_answer_is_a_logged_instant_and_a_death_leaves_the_player_at_creation(played):
    world, content, hero = played
    fall.begin(world, content, hero, "hunt", "beaten on a hunt", "You were beaten.")
    answer = session.answer_fall("p1", "fade")
    assert answer["died"] is True and answer["choice"] == "fade" and answer["seq"] >= 1
    logged = world.instant_log[world.cycle][-1]["intent"]
    assert logged["kind"] == "fall" and logged["payload"]["choice"] == "fade"
    view = session.player_view("p1")
    assert view["fallen"] is True and view["character"] is None and view["fallen_note"] is not None
    assert hero.id in world.dead and "p1" in world.released_players


def test_a_life_goes_on_and_the_world_runs_again(played):
    world, content, hero = played
    fall.begin(world, content, hero, "dungeon", "from wounds", "You fell.")
    hero.fall["roll"] = 0.9
    answer = session.answer_fall("p1", "continue")
    assert answer["died"] is False and answer["roll"] == 0.9 and answer["chance"] == pytest.approx(1 / 3, abs=1e-3)
    assert session.player_view("p1")["fall"] is None and hero.hp >= 1.0
    session.advance(1)  # nothing holds the world any more


def test_saving_and_loading_around_a_fall_cannot_change_how_the_wheel_lands(played, monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    world, content, hero = played
    fall.begin(world, content, hero, "road", "beaten on the road", "You were beaten.")
    record = copy.deepcopy(hero.fall)
    saves.save(world, "fallen")
    reloaded = saves.load("fallen").world
    twin = reloaded.npcs[hero.id]
    assert twin.fall == record and twin.hp == 0.0
    # the same answer on the original world and on the loaded one: the same stop, the same outcome, however many times it is tried
    outcomes = []
    for w, who in ((world, hero), (reloaded, twin), (saves.load("fallen").world, None)):
        who = who or w.npcs[hero.id]
        fall.apply(w, content, who.id, who.fall["id"], "continue")
        outcomes.append((who.last_fall["roll"], who.last_fall["died"], who.id in w.dead))
    assert outcomes[0] == outcomes[1] == outcomes[2] and outcomes[0][0] == round(record["roll"], 4)
