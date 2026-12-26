"""A monster's pack (docs/LABYRINTHS.md, E1): the cap by the rating of the monster's stage, the engine's recruit and its refusals, members that are never in the world, members that fight beside
the monster in a floor, a hunt and a warden, experience and bio-mass shared as a party shares them (the punch-up bonus on the player's own share only), growth by the computer's rules, permanent
death, rest, release and rename, the fall, the Pack window's data, and the save."""
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_depths as td   # noqa: E402  (the scripted seat and the easy floors)

from worldgod import combat, depths, expedition, fall, locations, monster_pack as pack, monsters, saves, session, succession, wild, xp_rules   # noqa: E402
from worldgod.cycle import Intent, apply_instant, run_cycle   # noqa: E402
from worldgod.healing import wounds   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"
LINE, STAGE = "ant_larva", "ant_larva"   # a creature of the F rating with a line ahead of it


@pytest.fixture
def played():
    session.AUTOSAVE = False
    session.start(CONTENT_DIR, "pack-tests", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
    yield world, content, world.npcs[session._state["characters"][PLAYER]]
    session._state["characters"].clear()


def join(world, content, p, line=LINE, stage=STAGE, level=3, **kw):
    out = pack.recruit(world, content, p, line, stage, level, **kw)
    assert out["outcome"] == "joined", out
    return out["member"]


def raise_cap(content, n=3):
    content.config["depths"]["pack"]["size"]["F"] = n


# --- how big ---------------------------------------------------------------------------------------------------------------------------

def test_the_pack_is_capped_by_the_rating_of_the_monsters_stage(played):
    world, content, p = played
    stages = {"F": ("blue_slime", "blue_slime"), "E": ("red_slime", "red_slime"), "D": ("skeleton", "skeleton_knight"), "C": ("grasshopper", "devil_hopper"),
              "B": ("ant_soldier", "ant_general"), "A": ("serpent_line", "wyrm")}
    for rating, (line, stage) in stages.items():
        p.monster_line, p.stage = line, stage
        assert pack.rating_of(content, p) == rating
    sizes = {}
    for rating, (line, stage) in stages.items():
        p.monster_line, p.stage = line, stage
        sizes[rating] = pack.cap(content, p)
    assert sizes == {"F": 1, "E": 1, "D": 2, "C": 2, "B": 3, "A": 4}


def test_the_config_sets_the_caps_and_a_save_without_it_uses_the_defaults(played):
    world, content, p = played
    content.config["depths"]["pack"]["size"]["F"] = 3
    assert pack.cap(content, p) == 3
    del content.config["depths"]["pack"]   # a save made before the pack has no such section
    assert pack.cap(content, p) == 1 and pack.card(world, content, p)["cap"] == 1


def test_recruit_refuses_when_the_pack_is_full_and_changes_nothing(played):
    world, content, p = played
    first = join(world, content, p)
    out = pack.recruit(world, content, p, LINE, STAGE, 3)
    assert out["outcome"] == "refused" and "full (1 of 1)" in out["reason"]
    assert pack.members(p) == [first] and p.depths["pack_next"] == 2   # no id was used up by the refusal


def test_recruit_refuses_a_human_an_unknown_stage_and_a_creature_that_is_not_a_line(played):
    world, content, p = played
    human = next(n for n in world.npcs.values() if not n.monster_line and not n.depths)
    assert pack.recruit(world, content, human, LINE, STAGE, 3)["outcome"] == "refused"
    assert "no ant_larva/nothing" in pack.recruit(world, content, p, LINE, "nothing", 3)["reason"]
    assert pack.members(p) == []


def test_a_cap_that_falls_takes_no_one_away_and_no_one_new_joins_until_there_is_room(played):
    world, content, p = played
    p.monster_line, p.stage = "skeleton", "skeleton_knight"   # a D creature: two places
    a, b = join(world, content, p), join(world, content, p, level=4)
    p.monster_line, p.stage = "blue_slime", "blue_slime"      # back to a rating of F: one place
    assert pack.cap(content, p) == 1 and len(pack.members(p)) == 2 and pack.card(world, content, p)["over"]
    assert "full (2 of 1)" in pack.recruit(world, content, p, LINE, STAGE, 3)["reason"]
    pack.release(world, content, p, a.id)
    assert pack.members(p) == [b] and pack.recruit(world, content, p, LINE, STAGE, 3)["outcome"] == "refused"   # one is still the cap
    pack.release(world, content, p, b.id)
    assert pack.recruit(world, content, p, LINE, STAGE, 3)["outcome"] == "joined"


# --- who they are, and that the world never sees them ----------------------------------------------------------------------------------

def test_a_member_is_a_real_creature_of_its_line_kept_on_the_player_and_never_in_the_world(played):
    world, content, p = played
    npcs, events = set(world.npcs), len(world.events)
    m = join(world, content, p, "serpent_line", "adder", 6)
    assert m.monster_line == "serpent_line" and m.stage == "adder" and m.level == 6 and m.controlled_by == "" and m.skills and m.mutations   # the parts of the stages before it, grown
    assert m.id == f"{p.id}-pack-1" and m.name and pack.member_of(world, m.id) is m and pack.is_member(m) and not pack.is_member(p)
    assert set(world.npcs) == npcs and m.id not in world.npcs and m.id not in world.dead
    assert all("grows" not in e.text for e in world.events[events:])   # the parts it grew are not the world's news
    assert all(m.id not in ids for ids in locations.place_index(world).values())
    from worldgod.rules import is_human
    assert not is_human(world, m)


def test_members_are_named_from_the_names_lists_and_never_twice(played):
    world, content, p = played
    raise_cap(content, 3)
    names = [join(world, content, p).name for _ in range(3)]
    assert len(set(n.lower() for n in names) | {p.name.lower()}) == 4 and all(n.isalpha() for n in names)


def test_a_member_keeps_the_name_it_was_given_when_it_evolves(played):
    world, content, p = played
    m = join(world, content, p, name="Skitter")
    m.biomass = 100.0
    assert pack.grow(world, content, p, world.cycle) and m.stage != STAGE
    assert m.name == "Skitter"


# --- fighting beside the monster -------------------------------------------------------------------------------------------------------

def test_the_pack_goes_into_a_floor_beside_the_monster_and_shares_what_is_won(played):
    world, content, p = played
    td.easy(content)
    td.strong(p, 8)
    m = join(world, content, p)
    td.go("floor")
    rec = world.expeditions[-1]
    assert rec["outcome"] == "cleared" and rec["members"] == ["Bloop", m.name]
    assert set(rec["xp_by"]) == {p.id, m.id} and rec["kill_sharers"] and all(set(s) == {p.id, m.id} for s in rec["kill_sharers"])
    assert rec["pack"] == [{"id": m.id, "name": m.name, "xp": rec["xp_by"][m.id], "died": False}]
    kills = len(rec["kills"])
    each = float(content.config["depths"]["biomass_per_kill"]["F"]) * kills / 2
    assert p.biomass == pytest.approx(each) and rec["biomass"] == pytest.approx(each, abs=0.01)
    assert m.xp > 0 and rec["xp_by"][m.id] > 0
    from worldgod import runsummary
    assert any(line.startswith(f"{m.name} earned ") for line in runsummary.summary(world, content, p, rec)["lines"])   # the run card tells what the pack earned
    assert not locations.place_index(world).get(m.place or "none")


def test_a_hunt_is_fought_beside_the_pack_and_its_winnings_are_shared(played, monkeypatch):
    world, content, p = played
    td.easy(content)
    td.strong(p, 8)
    m = join(world, content, p)
    seen = []
    real = combat.fight

    def spy(content_, rng, party, foes, *a, **kw):
        seen.append([c.key for c in party])
        return real(content_, rng, party, foes, *a, **kw)
    monkeypatch.setattr(combat, "fight", spy)
    session.queue_depths(PLAYER, "hunt")
    td.play(lambda: session.skip(PLAYER))
    assert seen and set(seen[0]) == {p.id, m.id}
    r = p.depths["hunt_result"]
    assert r["outcome"] == "won" and r["pack"][0]["id"] == m.id and r["pack"][0]["xp"] > 0 and not r["pack"][0]["died"]
    per_kill = float(content.config["depths"]["biomass_per_kill"]["F"])
    assert p.biomass + m.biomass == pytest.approx(per_kill) and m.biomass == pytest.approx(per_kill / 2)   # each took half of the foe's bio-mass


def test_a_warden_has_no_allies_but_the_pack_joins_the_monster(played, monkeypatch):
    world, content, p = played
    td.easy(content)
    td.strong(p, 8)
    m = join(world, content, p)
    seen = []
    real = expedition.fight

    def spy(content_, rng, party, foes, *a, **kw):
        seen.append(([c.key for c in party], [c.side for c in foes]))
        return real(content_, rng, party, foes, *a, **kw)
    monkeypatch.setattr(expedition, "fight", spy)
    td.go("warden")
    assert seen and set(seen[0][0]) == {p.id, m.id} and set(seen[0][1]) == {"foes"} and len(seen[0][1]) == 1   # one warden, and no one with it
    assert world.expeditions[-1]["outcome"] == "cleared" and p.depths["floor"] == 1


def test_only_the_players_own_share_carries_the_punch_up_bonus(played, monkeypatch):
    world, content, p = played
    monkeypatch.setitem(world.settings, "seats", {})   # no seat: the computer plays the fight, so nothing waits on a player
    m = join(world, content, p, "serpent_line", "serpent_hatchling", 12)
    assert xp_rules.punch_up_mult(content, p, 30) > 1.0
    assert xp_rules.punch_up_mult(content, m, 30) == 1.0 and xp_rules.punch_up_biomass(content, m, 30) == 1.0
    foe = {"kind": next(k for k in content.wild if content.wild[k].get("line") == "serpent_line"), "line": "serpent_line", "stage": "serpent_hatchling", "name": "Hatchling", "label": "Hatchling",
           "rating": "F", "level": 30, "pace": 0.05, "surprise": False, "band": "near", "warning": "", "adds": []}
    out = {}
    import random
    from worldgod import encounters
    p.level = 15
    winner = encounters.settle(world, content, p, foe, random.Random(1), "{name} finds {foe}.", underground=True, out=out)
    assert winner == "party"
    assert p.id in out["bonus"] and m.id not in out["bonus"]   # each is compared by themselves, to their own share, and a pack member has no bonus
    assert set(out["gained"]) == {p.id, m.id} and set(out["earners"]) == {p.id, m.id}


# --- losing them -----------------------------------------------------------------------------------------------------------------------

def _fell(monkeypatch, member_id):
    """Let the fight go as it goes, then say the member went down in it: its hit points are nothing when the fight is over."""
    real_fight, real_exp = combat.fight, expedition.fight

    def make(real):
        def wrapped(*a, **kw):
            result = real(*a, **kw)
            if member_id in result.hp:
                result.hp[member_id] = 0.0
            return result
        return wrapped
    monkeypatch.setattr(combat, "fight", make(real_fight))
    monkeypatch.setattr(expedition, "fight", make(real_exp))


def test_a_member_who_goes_down_in_a_floor_is_dead_for_good(played, monkeypatch):
    world, content, p = played
    td.easy(content)
    td.strong(p, 8)
    m = join(world, content, p)
    _fell(monkeypatch, m.id)
    td.go("floor")
    rec = world.expeditions[-1]
    assert m.name in rec["died"] and rec["pack"][0]["died"] and m.id not in rec["xp_by"]
    assert pack.members(p) == [] and any("fell and did not get up" in line for line in p.depths["pack_log"])
    assert pack.recruit(world, content, p, LINE, STAGE, 3)["outcome"] == "joined"   # the place is free again


def test_a_member_who_falls_on_a_hunt_is_dead_and_a_fled_hunt_still_costs_the_fallen(played, monkeypatch):
    world, content, p = played
    td.easy(content)
    td.strong(p, 8)
    m = join(world, content, p)
    _fell(monkeypatch, m.id)
    session.queue_depths(PLAYER, "hunt")
    td.play(lambda: session.skip(PLAYER))
    assert pack.members(p) == [] and p.depths["hunt_result"]["pack"][0]["died"]


def test_a_dead_member_is_not_paid_and_the_run_card_says_who_did_not_come_back(played, monkeypatch):
    world, content, p = played
    td.easy(content)
    td.strong(p, 8)
    m = join(world, content, p)
    _fell(monkeypatch, m.id)
    td.go("floor")
    from worldgod import runsummary
    card = runsummary.summary(world, content, p, world.expeditions[-1])
    assert f"{m.name} did not come back." in card["lines"] and card["pack"][0]["died"]


def test_when_the_monster_dies_the_pack_scatters(played):
    world, content, p = played
    join(world, content, p)
    assert pack.members(p)
    succession._die(world, content, p, world.cycle)
    assert p.id in world.dead and pack.members(world.dead[p.id]) == []


def test_the_fall_screen_says_what_becomes_of_the_pack(played):
    world, content, p = played
    assert fall.view(world, content, p) is None
    m = join(world, content, p)
    assert fall.begin(world, content, p, "dungeon", "from wounds", "You fell.")
    text = fall.view(world, content, p)["pack"]
    assert m.name in text and "they stay at your side" in text and "scatter" in text
    p.fall = None
    assert fall.view(world, content, p) is None


# --- growing and resting ---------------------------------------------------------------------------------------------------------------

def test_a_member_evolves_by_the_computers_rules_and_the_world_hears_nothing(played):
    world, content, p = played
    m = join(world, content, p, "serpent_line", "serpent_hatchling", 12, name="Skitter")
    events = len(world.events)
    assert pack.grow(world, content, p, world.cycle) == []   # nothing to evolve on: no bio-mass yet
    m.biomass, m.stage_cycle = 100.0, -10 ** 6
    lines = pack.grow(world, content, p, world.cycle)
    assert lines and m.stage == "adder" and m.monster_line == "serpent_line" and len(m.mutations) > 1   # the line's next stage, with the parts it grows on the way
    assert len(world.events) == events and m.id not in world.npcs
    assert p.depths["pack_log"][-1] == lines[-1]


def test_a_member_levels_from_the_experience_it_earns(played):
    world, content, p = played
    m = join(world, content, p, level=2)
    level, xp = m.level, m.xp
    world.pending_xp.append((m.id, 400.0, "", 1.0))
    from worldgod.cycle import _grant_xp
    _grant_xp(world, content, world.cycle, only={m.id})
    assert m.xp > xp and m.level > level and world.pending_xp == []


def test_the_world_clock_grows_the_pack_with_the_day(played):
    world, content, p = played
    m = join(world, content, p)
    m.biomass = 100.0
    for _ in range(schedule_day(content) + 2):
        run_cycle(world, content, [])
    assert m.stage != STAGE and m.name and m.id not in world.npcs


def schedule_day(content):
    from worldgod import schedule
    return schedule.day_beats(content)


def test_sleeping_in_the_rest_area_heals_the_pack_and_so_does_an_hours_rest(played):
    world, content, p = played
    m = join(world, content, p)
    m.hp, m.mp = 2.0, 0.0
    session.skip(PLAYER, choose={"sleep": "depths"})
    for _ in range(40):
        if p.asleep_until < 0:
            break
        session.skip(PLAYER)
    assert p.asleep_until < 0
    hp, most = wounds(world, m)
    assert hp == most and m.mp >= 0
    m.hp = 2.0
    pack.rest(world, content, p, 0.25, 0.25)   # an hour's rest: a quarter of the most it can have
    hp2, most = wounds(world, m)
    assert hp2 == pytest.approx(2.0 + 0.25 * most)


def test_a_members_mana_comes_back_with_the_beats(played):
    world, content, p = played
    m = join(world, content, p)
    m.mp, m.hp = 0.0, 5.0
    for _ in range(12):
        run_cycle(world, content, [])
    assert m.mp > 0.0 and m.hp > 5.0   # mana, and the slow mending, as the player has them


# --- release, rename, and the window ---------------------------------------------------------------------------------------------------

def test_the_player_may_rename_a_member_and_the_name_is_checked(played):
    world, content, p = played
    raise_cap(content, 2)
    a, b = join(world, content, p), join(world, content, p)
    out = session.monster_pack_action(PLAYER, "rename", a.id, "  Little   Rok ")
    assert a.name == "Little Rok" and out["pack"]["members"][0]["name"] == "Little Rok"
    for bad, why in (("", "one to 24"), ("x" * 25, "one to 24"), ("R2D2", "letters"), (b.name, "already has that name"), (p.name, "already has that name")):
        with pytest.raises(ValueError, match=why):
            session.monster_pack_action(PLAYER, "rename", a.id, bad)
    assert a.name == "Little Rok"
    with pytest.raises(ValueError, match="not in your pack"):
        session.monster_pack_action(PLAYER, "rename", "nobody", "Fine")


def test_the_player_may_let_a_member_go_and_the_place_is_theirs_again(played):
    world, content, p = played
    m = join(world, content, p)
    out = session.monster_pack_action(PLAYER, "release", m.id)
    assert pack.members(p) == [] and out["pack"]["size"] == 0
    assert pack.recruit(world, content, p, LINE, STAGE, 3)["outcome"] == "joined"
    with pytest.raises(ValueError, match="not in your pack"):
        session.monster_pack_action(PLAYER, "release", m.id)
    with pytest.raises(ValueError, match="not something to do"):
        session.monster_pack_action(PLAYER, "dance", pack.members(p)[0].id)


def test_release_and_rename_are_refused_while_the_monster_is_away_or_fallen(played):
    world, content, p = played
    m = join(world, content, p)
    p.away = "somewhere"
    with pytest.raises(ValueError, match="busy"):
        session.monster_pack_action(PLAYER, "release", m.id)
    p.away = ""
    p.fall = {"id": "x"}
    with pytest.raises(ValueError):
        session.monster_pack_action(PLAYER, "release", m.id)
    p.fall = None


def test_release_is_an_instant_that_a_replay_makes_the_same(played):
    world, content, p = played
    m = join(world, content, p)
    intent = Intent(actor_id=p.id, kind="pack", timestamp=0.5, source="player", player_id=PLAYER, payload={"do": "release", "member": m.id})
    made = apply_instant(world, content, intent, 1)
    assert pack.members(p) == [] and any("leaves" in e.text for e in made)


def test_the_depths_view_and_the_window_carry_the_pack(played):
    world, content, p = played
    raise_cap(content, 2)
    a = join(world, content, p, "serpent_line", "adder", 6)
    b = join(world, content, p)
    card = session.player_view(PLAYER)["depths"]["pack"]
    assert card["size"] == 2 and card["cap"] == 2 and card["full"] and [m["id"] for m in card["members"]] == [a.id, b.id]
    row = card["members"][0]
    assert {"name", "line_label", "stage_label", "rating", "level", "hp", "max_hp", "mp", "max_mp", "hurt"} <= set(row)
    assert row["stage_label"] == "Adder" and row["rating"] == "D"
    window = session.monster_pack_view(PLAYER, {})
    full = window["members"][0]
    assert full["parts"] and full["skills"] and "next" in full and window["text"] and window["sizes"][0] == {"rating": "F", "size": 2}
    assert window["log"][0].startswith(b.name)


def test_an_empty_pack_says_so(played):
    world, content, p = played
    card = session.player_view(PLAYER)["depths"]["pack"]
    assert card["size"] == 0 and card["members"] == [] and card["empty"] and not card["full"] and card["cap"] == 1


def test_a_human_has_no_pack(played):
    world, content, p = played
    session._state["characters"].clear()
    session.start(CONTENT_DIR, "pack-human", "none")
    session.create_character(PLAYER, {"name": "Aldric", "classes": ["swordsman"]}, starting_only=True)
    with pytest.raises(ValueError, match="only a monster"):
        session.monster_pack_view(PLAYER, {})
    assert session.player_view(PLAYER).get("depths") is None


# --- the save --------------------------------------------------------------------------------------------------------------------------

def test_the_pack_is_saved_and_loaded_and_an_old_save_has_an_empty_one(played, tmp_path, monkeypatch):
    world, content, p = played
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    m = join(world, content, p, "serpent_line", "adder", 6, name="Skitter")
    m.hp = 7.0
    saves.save(world, "pack-roundtrip")
    loaded = saves.load("pack-roundtrip", content).world
    q = loaded.npcs[p.id]
    got = pack.members(q)
    assert len(got) == 1 and got[0].name == "Skitter" and got[0].stage == "adder" and got[0].level == 6 and got[0].hp == 7.0 and got[0].mutations == m.mutations and got[0].skills == m.skills
    assert q.depths["pack_next"] == 2 and q.depths["pack_log"] == p.depths["pack_log"]
    assert pack.member_of(loaded, m.id) is got[0]
    # a record from before the pack: nothing of it in the depths record, and nothing breaks
    for key in ("pack", "pack_next", "pack_log"):
        p.depths.pop(key, None)
    saves.save(world, "pack-old")
    old = saves.load("pack-old", content).world.npcs[p.id]
    assert pack.members(old) == [] and pack.card(loaded, content, old)["size"] == 0 and saves.FORMAT_VERSION >= 11   # (was == 11: format 12 added the Proving Halls state, 2026-12-25; the pack came in 11)
    assert pack.recruit(loaded, content, old, LINE, STAGE, 3)["outcome"] == "joined"
