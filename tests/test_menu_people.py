"""M5 of docs/MENUS_G7.md: the Party window and the People book."""
import pytest

from test_sign_on_flow import PLAYER, _fresh, _halls
from worldgod import locations, session


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _fighters_at_hall(world, content, hero):
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    locations.note_met(world)
    return hall


def _meet_someone(world, content, hero):
    """Stand in an inn where someone is (the hall is empty at the start of the day), so the character meets them."""
    world.cycle = 120
    locations.settle(world, content)
    inn = next(p for p in sorted(world.places.values(), key=lambda p: p.id)
               if p.kind == "inn" and 1 <= len(locations.people_at(world, p.id)) <= locations.MEET_LIMIT and not world.sites[p.site].kind == "dungeon")
    locations.put(world, hero, inn.site, inn.id)
    locations.note_met(world)
    assert hero.met
    return inn


def test_met_people_are_listed_with_where_they_were_last_seen(hero_world):
    world, content, hero = hero_world
    inn = _meet_someone(world, content, hero)
    assert set(hero.seen) >= set(hero.met)
    view = session.menu_view("people", PLAYER, {})
    assert view["total"] == len(hero.met) == view["count"] or view["more"]
    row = view["rows"][0]
    assert row["last_seen"]["where"] and row["last_seen"]["when"].startswith("Day ") and row["here"]
    # walk away: the same person is now somewhere else, with a step back to where they were seen
    elsewhere = next(p for p in sorted(world.places.values(), key=lambda p: p.id) if p.site == hero.site and p.id != inn.id)
    locations.put(world, hero, elsewhere.site, elsewhere.id)
    far = next(r for r in session.menu_view("people", PLAYER, {})["rows"] if not r["here"])
    assert far["step"] is None or far["step"]["kind"] in ("move",)
    assert session.menu_view("people", PLAYER, {"where": "here"})["count"] <= view["count"]


def test_people_states_empty_search_filters_and_bad_input(hero_world):
    world, content, hero = hero_world
    hero.met, hero.seen = [], {}
    empty = session.menu_view("people", PLAYER, {})
    assert empty["rows"] == [] and empty["total"] == 0 and "not met anyone" in empty["empty"]
    _meet_someone(world, content, hero)
    hero.met = sorted(world.npcs)[:200]   # a long book
    big = session.menu_view("people", PLAYER, {})
    assert len(big["rows"]) <= 60 and big["more"] == (big["count"] > 60)
    name = big["rows"][0]["name"]
    found = session.menu_view("people", PLAYER, {"q": name.split()[0].upper()})
    assert any(r["name"] == name for r in found["rows"]) or found["more"]
    none = session.menu_view("people", PLAYER, {"q": "zzzzqq"})
    assert none["rows"] == [] and "Nobody matches" in none["empty"]
    with pytest.raises(ValueError):
        session.menu_view("people", PLAYER, {"where": "nowhere"})


def test_the_party_window_for_a_loner_then_a_companion(hero_world):
    world, content, hero = hero_world
    alone = session.menu_view("party", PLAYER, {})
    assert alone["members"] == [] and alone["size"] == 1 and alone["room"] == content.config["dungeons"]["max_party"] - 1
    assert "go alone" in alone["empty"]["members"] and alone["asking"]["here"] is False and alone["asking"]["next_step"]["kind"] == "move"
    _fighters_at_hall(world, content, hero)
    session.interact(PLAYER, "sign_on_guild", None)
    at_hall = session.menu_view("party", PLAYER, {})
    assert at_hall["asking"]["here"] and at_hall["asking"]["candidates"]
    first = next(c for c in at_hall["asking"]["candidates"] if c["step"])
    assert first["step"]["action"] == "ask_along" and first["condition"]["label"] in ("Unhurt", "Wounded", "Badly hurt")
    session.interact(PLAYER, "ask_along", first["id"])
    joined = session.menu_view("party", PLAYER, {})
    [member] = joined["members"]
    assert member["id"] == first["id"] and member["rank"] and member["condition"]["max"] > 0 and member["step"]["action"] == "part_ways"
    assert joined["size"] == 2 and joined["room"] == at_hall["room"] - 1
    assert session.menu_view("people", PLAYER, {"where": "party"})["rows"][0]["in_party"]
    assert first["id"] not in {c["id"] for c in joined["asking"]["candidates"]}
    session.interact(PLAYER, "part_ways", first["id"])
    assert session.menu_view("party", PLAYER, {})["members"] == []


def test_reading_changes_nothing(hero_world):
    world, content, hero = hero_world
    _meet_someone(world, content, hero)
    before = (list(hero.met), dict(hero.seen), world.cycle, len(world.events), dict(world.settings.get("parties") or {}))
    for name in ("people", "party"):
        session.menu_view(name, PLAYER, {})
    assert (list(hero.met), dict(hero.seen), world.cycle, len(world.events), dict(world.settings.get("parties") or {})) == before
