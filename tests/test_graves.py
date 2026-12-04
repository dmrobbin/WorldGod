"""Dead player characters are kept whole, with a grave record, and a new character's id is never one the dead hold
(docs/LOCATION_MODEL.md, 6.9 and 14.13)."""
from pathlib import Path

import pytest

from worldgod import creation, retention, saves, session, succession
from worldgod.content import build_world, load_content
from worldgod.gear import make_item
from worldgod.invariants import check_invariants, grave_problems

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "graves")


def _hero(world, content, person_id="p1-character-0", player="p1"):
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": 5},
                                   person_id=person_id, region="capital", player_id=player)
    return person


def _kill(world, content, person):
    person.power = 0.0
    succession.resolve_deaths(world, content, world.cycle + 1)


def test_a_dead_player_character_is_kept_whole_with_a_grave(world, content):
    hero = _hero(world, content)
    hero.zone, hero.site, hero.place = "z2-3", "", ""
    hero.inventory["healing_potion"] = 2.0
    hero.cause_of_harm = "from a fall"
    make_item(world, "capital", "martial_weapon", "iron", "D", owner=hero.id)
    make_item(world, "capital", "heavy_armour", "iron", "D", owner=hero.id)
    owned = sorted(g.id for g in world.gear.values() if g.owner == hero.id)
    skills, cls, level = list(hero.skills), hero.cls, hero.level
    _kill(world, content, hero)

    assert hero.id not in world.npcs and world.dead[hero.id] is hero
    assert (hero.skills, hero.cls, hero.level, hero.controlled_by) == (skills, cls, level, "p1")  # nothing was wiped
    grave = world.graves[hero.id]
    assert grave["player"] == "p1" and grave["name"] == "Tess" and grave["cause"] == "from a fall"
    assert grave["zone"] == "z2-3" and grave["region"] == "capital"
    assert grave["inventory"] == {"healing_potion": 2.0}
    assert grave["gear"] == owned and owned  # the pieces it owned, which are now on the ground
    assert all(world.gear[i].owner is None for i in owned)
    assert world.released_players == ["p1"]
    assert grave_problems(world) == [] and check_invariants(world) == []


def test_a_cpu_person_who_dies_has_no_grave(world, content):
    npc = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id)
               if n.cls == "villager" and not n.protected and not n.controlled_by)
    _kill(world, content, npc)
    assert npc.id in world.dead and world.graves == {}


def test_trimming_and_fast_forwarding_never_touch_the_dead(world, content):
    hero = _hero(world, content)
    _kill(world, content, hero)
    world.cycle = 100_000  # far past anything a trim window keeps
    retention.trim(world)
    assert hero.id in world.dead and hero.id in world.graves
    session.start(CONTENT_DIR, "graves-fast-forward", "none")
    live, live_content = session.current()
    made = _hero(live, live_content, "p1-character-x")
    _kill(live, live_content, made)
    session.fast_forward(1, "minute")  # a fast-forward trims the logs after every beat
    assert made.id in live.dead and made.id in live.graves


def test_a_new_character_never_gets_the_id_of_a_dead_one(world, content):
    first_id = creation.next_character_id(world, "p1")
    first = _hero(world, content, first_id)
    _kill(world, content, first)
    # the count of living and dead people falls when raiders scatter: the old rule then handed out the same number again
    for npc in sorted(world.npcs.values(), key=lambda n: n.id)[:1]:
        world.scattered[npc.id] = world.npcs.pop(npc.id)
    old_rule = f"p1-character-{len(world.dead) + len(world.npcs)}"
    assert old_rule == first_id  # the hole: the old rule would have reused it
    second_id = creation.next_character_id(world, "p1")
    assert second_id != first_id and second_id not in world.dead and second_id not in world.npcs
    _hero(world, content, second_id)
    assert first_id in world.dead and second_id in world.npcs  # both exist, apart


def test_ids_only_ever_rise_and_keep_the_old_numbers_while_nothing_collides(world, content):
    n = len(world.npcs) + len(world.dead)
    assert creation.next_character_id(world, "p1") == f"p1-character-{n}"  # as before the counter existed
    assert world.next_character == n + 1
    ids = [creation.next_character_id(world, "p2") for _ in range(3)]
    assert ids == [f"p2-character-{n + 1}", f"p2-character-{n + 2}", f"p2-character-{n + 3}"]


def test_make_into_refuses_an_id_the_dead_or_the_scattered_hold(world, content):
    hero = _hero(world, content)
    _kill(world, content, hero)
    with pytest.raises(ValueError, match="already in the world"):
        _hero(world, content, hero.id)
    npc = next(iter(world.npcs.values()))
    world.scattered[npc.id] = world.npcs.pop(npc.id)
    with pytest.raises(ValueError, match="already in the world"):
        _hero(world, content, npc.id)


def test_a_player_can_make_a_new_character_straight_after_a_death():
    session.start(CONTENT_DIR, "graves-session", "none")
    classes = creation.options(session.current()[1])["classes"]
    spec = {"name": "Tess", "classes": [classes[0]["id"]]}
    first = session.create_character("p1", spec)
    world, content = session.current()
    _kill(world, content, world.npcs[first["id"]])
    assert first["id"] in world.dead
    second = session.create_character("p1", {**spec, "name": "Tess again"})
    assert second["id"] != first["id"] and second["id"] in world.npcs
    assert world.graves[first["id"]]["name"] == "Tess"


def test_the_grave_survives_a_save(world, content, tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    hero = _hero(world, content)
    _kill(world, content, hero)
    saves.save(world, "grave")
    loaded = saves.load("grave").world
    assert hero.id in loaded.dead and loaded.graves[hero.id]["player"] == "p1" and loaded.next_character == world.next_character


def test_the_grave_checks_fire_on_a_broken_world(world, content):
    hero = _hero(world, content)
    _kill(world, content, hero)
    assert grave_problems(world) == []
    del world.graves[hero.id]
    assert any("no grave record" in p for p in grave_problems(world))
    world.graves[hero.id] = {}
    world.npcs[hero.id] = hero  # living and dead at once
    assert any("both living and dead" in p for p in grave_problems(world))
    del world.npcs[hero.id], world.dead[hero.id]
    assert any("must be kept" in p for p in grave_problems(world))
