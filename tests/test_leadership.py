"""T45 Leadership (docs/LEADERSHIP.md): a party's limit is the base size plus its leader's leadership, never above the largest; only the leader invites; a party over its limit takes no one new;
foes scale up above four; the guild's own groups keep their size of their own until the config says otherwise."""
import copy

import pytest

from test_dungeon_loop import _at_the_mouth, started  # noqa: F401 (a fixture)
from test_sign_on_flow import PLAYER, _fresh, _halls
from worldgod import dungeon, help as helpmod, leadership, locations, party, party_scaling, saves, session
from worldgod.adventuring import _group_size


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def _lead(world, hero, n):
    """Give the hero leadership n through a test-only passive (the noble classes come in phase 3)."""
    sid = f"test_lead_{n}"
    world.content.skills.setdefault(sid, {"class": hero.cls, "level": 1, "kind": "passive", "gear": "any", "mp": 0, "label": f"Test leadership {n}", "description": "", "effect": {"leadership": n}})
    hero.active_skills = [s for s in hero.active_skills if not s.startswith("test_lead_")] + ([sid] if n else [])


def _hall(world, content, hero):
    hall = _halls(world)[0]
    locations.put(world, hero, hall.site, hall.id)
    locations.note_met(world)
    session.interact(PLAYER, "sign_on_guild", None)


def _take(world, content, hero, count):
    for _ in range(count):
        who = session.menu_view("recruit", PLAYER, {})["people"][0]["id"]
        session.interact(PLAYER, "ask_along", who)


# --- the value and the limit ----------------------------------------------------------------------------------------------------------------

def test_with_no_leadership_the_limit_is_the_base_size(hero_world):
    world, content, hero = hero_world
    assert content.config["party"]["base_size"] == 4 and content.config["party"]["max_size"] == 10
    assert leadership.leadership(world, content, hero) == 0 and party.limit(world, content, hero) == 4


def test_each_point_of_leadership_adds_one_member_up_to_the_largest_party(hero_world):
    world, content, hero = hero_world
    seen = []
    for n in range(0, 9):
        _lead(world, hero, n)
        assert leadership.leadership(world, content, hero) == n
        seen.append(party.limit(world, content, hero))
    assert seen == [4, 5, 6, 7, 8, 9, 10, 10, 10]


def test_leadership_never_grows_with_level_and_is_a_whole_number(hero_world):
    world, content, hero = hero_world
    _lead(world, hero, 2)
    low = leadership.leadership(world, content, hero)
    hero.level = 30
    assert leadership.leadership(world, content, hero) == low == 2 and isinstance(low, int)
    assert party.limit(world, content, hero) == 6


def test_leadership_is_read_when_asked_so_taking_the_skill_off_lowers_it_at_once(hero_world):
    world, content, hero = hero_world
    _lead(world, hero, 3)
    assert party.limit(world, content, hero) == 7
    _lead(world, hero, 0)
    assert party.limit(world, content, hero) == 4


def test_gear_can_carry_leadership_through_the_same_key(hero_world):
    world, content, hero = hero_world
    from worldgod import combat
    assert "leadership" in combat.gear_effect_keys()


# --- the content check ------------------------------------------------------------------------------------------------------------------------

def test_the_shipped_content_has_no_leadership_problem(hero_world):
    _world, content, _hero = hero_world
    assert leadership.content_problems(content) == []


@pytest.mark.parametrize("amount", [1.5, 0, -1, True, "2"])
def test_a_leadership_that_is_not_a_whole_number_of_one_or_more_is_a_content_error(hero_world, amount):
    _world, content, hero = hero_world
    other = copy.copy(content)
    other.skills = dict(content.skills)
    other.skills["bad_lead"] = {"class": "blademaster", "level": 1, "kind": "passive", "effect": {"leadership": amount}}
    assert any("bad_lead" in line and "whole number" in line for line in leadership.content_problems(other))


def test_leadership_belongs_to_a_passive(hero_world):
    _world, content, _hero = hero_world
    other = copy.copy(content)
    other.skills = dict(content.skills)
    other.skills["bad_lead"] = {"class": "blademaster", "level": 1, "kind": "active", "effect": {"leadership": 1}}
    assert any("bad_lead" in line and "passive" in line for line in leadership.content_problems(other))


# --- who may invite, and a party over its limit -----------------------------------------------------------------------------------------------

def test_a_party_takes_no_more_than_the_limit(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    _take(world, content, hero, 3)
    now = party.standing(world, content, hero)
    assert (now["size"], now["limit"], now["full"], now["over"]) == (4, 4, True, False)
    assert "The party is full." in now["why"]
    view = session.menu_view("recruit", PLAYER, {})
    assert view["party"]["full"] and view["party"]["max"] == 4 and view["party"]["room"] == 0 and "The party is full." in view["party"]["why"]
    with pytest.raises(ValueError, match="The party is full"):
        session.interact(PLAYER, "ask_along", view["people"][0]["id"])


def test_leadership_makes_room_for_one_more_per_point(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    _take(world, content, hero, 3)
    _lead(world, hero, 2)
    assert not party.standing(world, content, hero)["full"]
    _take(world, content, hero, 2)
    now = party.standing(world, content, hero)
    assert (now["size"], now["limit"], now["full"]) == (6, 6, True)


def test_a_follower_cannot_lead_or_invite(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    world.settings.setdefault("parties", {})["someone-else"] = [hero.id]
    assert "cannot lead" in party.problem(world, content, hero, [])


def test_a_party_over_its_limit_keeps_everyone_and_takes_no_one_new(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    _lead(world, hero, 3)
    _take(world, content, hero, 6)
    assert party.standing(world, content, hero)["size"] == 7
    _lead(world, hero, 0)                                   # the leadership fell
    kept = party.members(world, hero.id)
    now = party.standing(world, content, hero)
    assert len(kept) == 6 and (now["size"], now["limit"], now["over"], now["full"]) == (7, 4, True, True)
    assert "over its limit of 4" in now["why"]
    newcomer = session.menu_view("recruit", PLAYER, {})["people"]
    assert newcomer and all(not p["ask"]["ok"] and "over its limit of 4" in p["ask"]["reason"] for p in newcomer)
    assert party.problem(world, content, hero, kept) == ""                   # the same people are still a party
    assert party.problem(world, content, hero, kept[:2]) == ""               # and it may shrink
    party.apply(world, content, hero.id, kept[:2])
    assert party.members(world, hero.id) == kept[:2]
    assert not party.standing(world, content, hero)["full"]


def test_a_party_dissolves_when_its_leader_dies(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    _take(world, content, hero, 2)
    mates = party.members(world, hero.id)
    assert len(mates) == 2
    del world.npcs[hero.id]
    party.follow(world, content)
    assert hero.id not in world.settings.get("parties", {}) and not (set(mates) & party.followers(world))


def test_a_dungeon_entry_over_the_leaders_limit_is_refused_and_leadership_lets_it_in(started):
    world, content, hero, dungeon = started
    mates = [n for n in sorted(world.npcs.values(), key=lambda n: n.id)
             if n.site and n.place and not n.controlled_by and not n.hidden and "wild" not in n.tags
             and n.region == world.zones[dungeon.zone].region and content.classes.get(n.cls, {}).get("caste") == "combat"][:6]
    assert len(mates) >= 5
    mouth = _at_the_mouth(world, hero, dungeon)
    for mate in mates:
        locations.put(world, mate, mouth.id, hero.place)
    from worldgod import dungeon_choices
    refused = dungeon_choices.enter_dungeon(world, content, hero, dungeon.id, [m.id for m in mates[:4]], {}, world.cycle)
    assert refused["outcome"] == "refused" and "at most 4" in refused["reason"]
    _lead(world, hero, 1)
    assert dungeon_choices.enter_dungeon(world, content, hero, dungeon.id, [m.id for m in mates[:4]], {}, world.cycle)["outcome"] != "refused"


def test_the_help_texts_quote_the_base_size_and_the_largest(hero_world):
    _world, content, _hero = hero_world
    nums = helpmod.numbers(content)
    assert (nums["min_party"], nums["base_party"], nums["max_party"]) == (2, 4, 10)
    text = helpmod.fill(content, "A party of {min_party} to {base_party}, up to {max_party}")
    assert text == "A party of 2 to 4, up to 10"
    assert helpmod.help_problems(content) == []


def test_the_party_screen_says_how_many_of_how_many(hero_world):
    world, content, hero = hero_world
    _hall(world, content, hero)
    view = session.menu_view("party", PLAYER, {})
    assert (view["size"], view["max"], view["room"], view["leadership"], view["base"], view["full"]) == (1, 4, 3, 0, 4, False)
    _take(world, content, hero, 3)
    view = session.menu_view("party", PLAYER, {})
    assert (view["size"], view["max"], view["room"], view["full"]) == (4, 4, 0, True)
    assert "The party is full." in view["why"] and "The party is full." in view["empty"]["candidates"]


def test_the_notice_board_and_the_dungeon_options_name_the_leaders_own_limit(hero_world):
    world, content, hero = hero_world
    _lead(world, hero, 2)
    opts = session.dungeon_options(PLAYER)
    assert all(d["party"]["max"] == 6 for d in opts["dungeons"]) or not opts["dungeons"]


# --- foes above the reference size ------------------------------------------------------------------------------------------------------------

def _rooms(world):
    out = []
    for d in world.dungeons.values():
        for room in d.rooms:
            if room.kind in ("encounter", "boss"):
                out.append(room)
    return out


def test_a_party_of_four_or_fewer_meets_the_rooms_as_they_are(hero_world):
    world, content, _hero = hero_world
    rooms = _rooms(world)
    assert rooms
    for room in rooms:
        group = dungeon.foes_of(room)
        for size in (1, 2, 3, 4):
            assert party_scaling.scaled_group(content, group, size) is group


def test_a_larger_party_meets_tougher_foes_and_each_member_earns_what_one_of_four_does(hero_world):
    world, content, _hero = hero_world
    assert content.config["dungeons"]["party_scaling"]["mode"] == "hp"
    for room in _rooms(world):
        group = dungeon.foes_of(room)
        for size in (6, 8, 10):
            tough = party_scaling.scaled_group(content, group, size)
            share = size / 4
            assert len(tough) == len(group)
            assert [f.hp for f in tough] == pytest.approx([f.hp * share ** 1.75 for f in group])
            assert sum(f.xp for f in tough) / size == pytest.approx(sum(f.xp for f in group) / 4)     # a member earns what a member of four does
            assert [f.attack for f in tough] == [f.attack for f in group]


def test_the_extra_foes_mode_adds_foes_and_they_give_more(hero_world):
    world, content, _hero = hero_world
    content.config["dungeons"]["party_scaling"]["mode"] = "foes"
    for room in _rooms(world):
        group = dungeon.foes_of(room)
        bigger = party_scaling.scaled_group(content, group, 6)
        assert len(bigger) >= len(group)
        assert sum(f.xp for f in bigger) >= sum(f.xp for f in group) - 1e-9
        assert party_scaling.scaled_group(content, group, 6) == bigger       # no randomness
        assert dungeon.foes_of(room) == group                                 # the dungeon's own room is never changed


def test_the_scaling_can_be_switched_off_and_the_exponent_is_the_config_s(hero_world):
    world, content, _hero = hero_world
    room = _rooms(world)[0]
    group = dungeon.foes_of(room)
    cfg = content.config["dungeons"]["party_scaling"]
    cfg["enabled"] = False
    assert party_scaling.scaled_group(content, group, 10) is group
    cfg["enabled"], cfg["mode"], cfg["hp_exponent"] = True, "hp", 1.0
    grown = party_scaling.scaled_group(content, group, 6)
    assert [f.hp for f in grown] == pytest.approx([f.hp * 1.5 for f in group]) and len(grown) == len(group)


def test_a_run_meets_the_rooms_for_the_size_of_the_party_that_went_in_and_a_computer_party_only_when_the_config_says_so(hero_world, monkeypatch):
    import random
    from test_expeditions import combat_party
    from worldgod import dungeon_ops, expedition
    world, content, _hero = hero_world
    seen = []
    real = party_scaling.scaled_group
    monkeypatch.setattr(party_scaling, "scaled_group", lambda c, g, size: (seen.append(size), real(c, g, size))[1])
    ids = combat_party(world, content, 6, level=9, rank="E")
    if len(ids) < 6:
        pytest.skip("this age lacks six combat people in one region")
    made = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "lead", created=0)
    expedition.run(world, content, made, expedition.form_party(world, content, ids), random.Random(3), cycle=1)
    assert seen == []                                                          # a computer party is not scaled (party_scaling.cpu is false)
    content.config["dungeons"]["party_scaling"]["cpu"] = True
    again = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "lead2", created=0)
    for i in ids:
        world.npcs[i].hp = -1.0
    expedition.run(world, content, again, expedition.form_party(world, content, ids), random.Random(3), cycle=2)
    assert seen and set(seen) == {6}


def test_a_party_hunt_meets_a_tougher_creature_in_proportion(hero_world):
    from worldgod import wild
    world, content, hero = hero_world
    rep = {"kind": "x", "line": "x", "stage": "x", "name": "Adder", "label": "Adder", "rating": "F", "level": 3, "pace": 1.0, "surprise": False, "band": "near", "warning": "",
           "adds": [{"kind": "x", "line": "x", "stage": "x", "name": "", "label": "Adder", "rating": "F", "level": 3, "pace": 1.0, "surprise": False}]}
    for size in (1, 2, 3, 4):
        assert party_scaling.scaled_rep(content, rep, size) is rep
    big = party_scaling.scaled_rep(content, rep, 8)
    assert big is not rep and big["hp_mult"] == pytest.approx(2 ** 1.75) and big["reward_mult"] == pytest.approx(2.0) and rep.get("hp_mult") is None
    assert wild.reward_share(content, big) == pytest.approx(wild.reward_share(content, rep) * 2.0)
    content.config["dungeons"]["party_scaling"]["mode"] = "foes"
    more = party_scaling.scaled_rep(content, rep, 6)
    assert len(more["adds"]) == len(rep["adds"]) + 2 and len(rep["adds"]) == 1
    rep["surprise"] = True
    elder = party_scaling.scaled_rep(content, rep, 6)
    assert elder["adds"] == rep["adds"] and elder["hp_mult"] > 1.0


# --- the guild's own groups -------------------------------------------------------------------------------------------------------------------

def test_the_guilds_groups_keep_their_size_until_the_config_says_otherwise(hero_world):
    world, content, hero = hero_world
    group = [hero]
    assert _group_size(world, content, group) == 6
    content.config["party"]["cpu_follows_limit"] = True
    assert _group_size(world, content, group) == 4
    _lead(world, hero, 3)
    assert _group_size(world, content, group) == 7


# --- saves ------------------------------------------------------------------------------------------------------------------------------------

def test_an_older_world_gets_the_party_block_scaling_and_the_help_texts(hero_world):
    world, content, hero = hero_world
    from test_sign_on_flow import CONTENT_DIR
    from worldgod.content import load_content
    fresh = load_content(CONTENT_DIR)   # the current content; the world's own is made old
    mine = world.content
    mine.config.pop("party")
    mine.config["dungeons"].pop("party_scaling")
    for term in mine.help["terms"]:
        if term["id"] in ("dungeon", "party"):
            term["text"] = "A party of {min_party} to {max_party}"
    saves._adopt_leadership(world, fresh)
    assert mine.config["party"] == fresh.config["party"] and mine.config["dungeons"]["party_scaling"] == fresh.config["dungeons"]["party_scaling"]
    assert party.limit(world, mine, hero) == 4
    assert all("{base_party}" in t["text"] for t in mine.help["terms"] if t["id"] in ("dungeon", "party"))


def test_the_format_is_18_and_the_step_is_registered():
    assert saves.FORMAT_VERSION >= 18 and saves.MIGRATIONS[17]
