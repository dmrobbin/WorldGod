"""T46 (docs/LEADERSHIP.md, phase 2): every class is playable and can be asked along. The create screen offers every basic class of every human caste, a worker or a noble is free to ask once met,
the hall's roster lists fighters only, a non-combat leader goes into dungeons with the people they bring, the party's rank is its fighters', and a non-combat follower fights as a computer member."""
import random

import pytest

from test_sign_on_flow import PLAYER, _fresh, _halls
from worldgod import creation, dungeon_ops, expedition, kitcheck, knowledge, locations, party, ranks, recruit, saves, session


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _of(world, content, caste, count=1, exclude=()):
    out = [n for n in sorted(world.npcs.values(), key=lambda n: n.id) if content.classes.get(n.cls, {}).get("caste") == caste and not n.controlled_by and not n.hidden
           and "wild" not in n.tags and "retired" not in n.tags and n.region == "capital" and n.id not in exclude]
    return out[:count]


def _hall(world, content, hero):
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    locations.note_met(world)
    session.interact(PLAYER, "sign_on_guild", None)


# --- the create screen ---------------------------------------------------------------------------------------------------------------------

def test_the_create_screen_offers_every_basic_class_of_every_human_caste(hero_world):
    _world, content, _hero = hero_world
    ids = creation.starting_classes(content)
    basic = {c for c, s in content.classes.items() if s.get("caste") in ("combat", "laborer", "noble") and s.get("tier", "basic") == "basic" and not s.get("special")}
    assert set(ids) == basic and {"villager", "priest", "courtier", "fighter"} <= set(ids)
    cards = creation.starting_cards(content)["classes"]
    assert {c["caste"] for c in cards} == {"combat", "laborer", "noble"} and sorted(c["id"] for c in cards) == ids
    assert all(c["kit"] for c in cards)


def test_every_starting_class_has_a_kit_it_can_use_and_can_be_made(hero_world):
    _world, content, _hero = hero_world
    assert kitcheck.report(content) == []
    for cid in [c for c in creation.starting_classes(content) if content.classes[c]["caste"] != "combat"]:
        world, person, _report = creation.build(content, {"name": "Test", "classes": [cid]})
        assert person.cls == cid and person.hp != 0


def test_a_player_can_begin_as_a_villager_and_as_a_noble(hero_world):
    world, content, _hero = hero_world
    for cls in ("villager", "young_noble"):
        session._state["characters"].clear()
        session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
        assert world.npcs[session._state["characters"][PLAYER]].cls == cls


# --- who can be asked --------------------------------------------------------------------------------------------------------------------

def test_the_halls_roster_lists_fighters_and_a_met_worker_or_noble_is_known(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    villager, noble = _of(world, content, "laborer")[0], _of(world, content, "noble")[0]
    roster = knowledge.known_people(world, content, hero)
    fighters = {o.id for o in world.npcs.values() if o.region == hero.region and content.classes.get(o.cls, {}).get("caste") == "combat"}
    assert fighters and fighters <= roster
    away = [o for o in world.npcs.values() if o.region == hero.region and o.place != hero.place and content.classes.get(o.cls, {}).get("caste") in ("laborer", "noble")
            and o.id not in (hero.met or [])]
    assert away and not ({o.id for o in away} & roster)                  # a stranger at work is not on the roster
    hero.met = list(hero.met or []) + [villager.id, noble.id]
    assert {villager.id, noble.id} <= knowledge.known_people(world, content, hero)


def test_a_met_villager_and_noble_can_be_asked_along_free_and_are_labelled(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    villager, noble = _of(world, content, "laborer")[0], _of(world, content, "noble")[0]
    for other in (villager, noble):
        locations.put(world, other, hero.site, hero.place)
    locations.note_met(world)
    view = session.menu_view("recruit", PLAYER, {})
    rows = {p["id"]: p for p in view["people"]}
    assert rows[villager.id]["caste"] == "laborer" and rows[villager.id]["caste_label"] == "Labourer" and rows[noble.id]["caste_label"] == "Noble"
    assert {c["id"] for c in view["castes"]} == {"combat", "laborer", "noble"}
    assert any(p["caste"] == "combat" for p in view["people"])
    before = hero.wealth
    session.interact(PLAYER, "ask_along", villager.id)
    session.interact(PLAYER, "ask_along", noble.id)
    assert party.members(world, hero.id) == [villager.id, noble.id] and hero.wealth == before          # free, and no roll
    members = {m["id"]: m for m in party.view(world, hero.id, content)}
    assert members[villager.id]["caste_label"] == "Labourer"


def test_asking_along_is_refused_only_for_a_caste_the_config_leaves_out(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    villager = _of(world, content, "laborer")[0]
    locations.put(world, villager, hero.site, hero.place)
    content.config["companions"]["castes"] = ["combat"]
    assert party.problem(world, content, hero, [villager.id]) == f"{villager.name} cannot be asked along"
    content.config["companions"]["castes"] = ["combat", "laborer", "noble"]
    assert party.problem(world, content, hero, [villager.id]) == ""


# --- dungeons -------------------------------------------------------------------------------------------------------------------------------

def test_a_party_rank_is_its_fighters_and_a_party_with_none_has_the_leaders(hero_world):
    world, content, _hero = hero_world
    fighter, other = _of(world, content, "combat", 2)
    noble, villager = _of(world, content, "noble")[0], _of(world, content, "laborer")[0]
    fighter.rank, other.rank, noble.rank, villager.rank = "C", "B", "F", "F"
    assert ranks.party_rank(content, [noble, villager, fighter, other]) == "C"      # the labourer's and the noble's F do not set it
    assert ranks.party_rank(content, [noble, villager]) == "F"                      # no fighter: the leader's rank
    noble.rank, villager.rank = "D", "F"
    assert ranks.party_rank(content, [noble, villager]) == "D" and ranks.party_rank(content, [villager, noble]) == "F"


def test_a_noncombat_leader_goes_into_a_dungeon_with_fighters_and_a_villager(hero_world):
    world, content, hero = hero_world
    fighters = _of(world, content, "combat", 2)
    villager = _of(world, content, "laborer")[0]
    for m in (hero, *fighters, villager):
        m.level, m.rank = 12, "E"
    session._state["characters"].clear()
    made = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "t46", created=0)
    got = expedition.form_party(world, content, [fighters[0].id, villager.id, fighters[1].id])
    record = expedition.run(world, content, made, got, random.Random(4), cycle=1)
    assert record["outcome"] != "refused" and record["log"]
    assert any(villager.id in {e["id"] for e in room.get("party_hp", [])} for room in record["rooms"])     # the villager fought as a computer member, with their own hit points


def test_a_noncombat_leader_is_not_refused_by_the_party_check(hero_world):
    world, content, hero = hero_world
    noble = _of(world, content, "noble")[0]
    villager = _of(world, content, "laborer")[0]
    assert expedition.form_party(world, content, [noble.id, villager.id]).members
    content.config["companions"]["castes"] = ["combat"]
    with pytest.raises(ValueError, match="caste that goes into dungeons"):
        expedition.form_party(world, content, [noble.id, villager.id])


def test_the_death_chance_reads_the_class_changes_and_not_the_caste(hero_world):
    world, content, _hero = hero_world
    fighter, villager = _of(world, content, "combat")[0], _of(world, content, "laborer")[0]
    fighter.reclasses = villager.reclasses = 0
    assert expedition.death_chance(content, villager) == expedition.death_chance(content, fighter) == content.config["dungeons"]["death_chance"]


# --- saves -------------------------------------------------------------------------------------------------------------------------------

def test_an_older_world_gets_the_caste_config(hero_world):
    from test_sign_on_flow import CONTENT_DIR
    from worldgod.content import load_content
    world, _content, _hero = hero_world
    fresh = load_content(CONTENT_DIR)
    mine = world.content
    mine.config["companions"].pop("castes")
    mine.config["new_game"].pop("start_castes")
    saves._adopt_castes(world, fresh)
    assert mine.config["companions"]["castes"] == ["combat", "laborer", "noble"] and mine.config["new_game"]["start_castes"] == ["combat", "laborer", "noble"]
    assert saves.FORMAT_VERSION >= 19 and saves.MIGRATIONS[18]
