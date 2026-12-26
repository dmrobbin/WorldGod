"""X1: a player's party earns its experience after each fight in a dungeon or labyrinth, not when the run ends. What is paid stays paid (a wipe, a death on the
way out); a member who gains a level mid-run fights the next room as who they now are (new hit and mana pools, same hit points and mana); a computer's run
is as it was (survivors paid when it ends)."""
import random
from pathlib import Path

import pytest

from worldgod import dungeon_ops, expedition
from worldgod.character import initialise, xp_to_reach
from worldgod.content import build_world, load_content
from worldgod.model import NPC, Room

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "player-1"


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    c.config["xp"]["tier_rule"]["enabled"] = False                 # a room pays its own `xp`, so the sums below are plain
    c.config["xp"]["global_multiplier"] = 1.0
    c.config["xp"].setdefault("total_level_divider", {})["enabled"] = False
    return c


class Seat:
    def __init__(self):
        self.asked = []

    def choose(self, actor, combat, enemies):
        self.asked.append(actor.key)
        return ("blow", enemies[0])

    def ask(self, prompt):
        return {"kind": "room", "choice": prompt["options"][0]}


def party(content, seed, seated, level=8):
    world = build_world(content, seed)
    region = next(n for n in world.npcs.values() if n.cls == "villager").region
    members = []
    for k in range(2):
        person = NPC(id=f"hero-{k}", name=f"Hero {k + 1}", faction="crown", region=region, archetype="guard", protected=False, cls="swordsman",
                     controlled_by=PLAYER if (k == 0 and seated) else "")
        initialise(person, content.classes["swordsman"], world, content, level)
        person.rank = "F"
        world.npcs[person.id] = person
        members.append(person)
    if seated:
        world.settings["seats"] = {PLAYER: Seat()}
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, seed, created=0)
    dungeon.rank = "F"
    return world, dungeon, members


WEAK = dict(kind="encounter", hp=4.0, attack=0.5, armour=0.0, speed=3.0)
STRONG = dict(kind="encounter", hp=2000.0, attack=400.0, armour=0.0, speed=20.0)


def run(world, content, dungeon, members, rooms, seed="x1", spy=None):
    dungeon.rooms = rooms
    group = expedition.form_party(world, content, [m.id for m in members])
    real = expedition.fight
    seen = []

    def watch(content_, rng, fighting, foes, **kw):
        seen.append({f.key: (f.level, f.max_hp, f.hp, f.mp, f.mp_max, list(f.abilities)) for f in fighting})
        return real(content_, rng, fighting, foes, **kw)
    expedition.fight = watch
    try:
        record = expedition.run(world, content, dungeon, group, random.Random(seed), cycle=1)
    finally:
        expedition.fight = real
    return record, seen


def test_a_seated_run_pays_each_fight_when_it_ends_not_at_the_end_of_the_run(content):
    world, dungeon, members = party(content, "x1-now", True)
    me = members[0]
    world.settings["seats"][PLAYER].asked.clear()
    start = me.xp
    seen_xp = []
    real = expedition.fight

    def watch(content_, rng, fighting, foes, **kw):
        seen_xp.append(me.xp)   # what the player holds as the next fight begins
        return real(content_, rng, fighting, foes, **kw)
    expedition.fight = watch
    try:
        dungeon.rooms = [Room(label="skeleton", xp=6.0, **WEAK), Room(label="ghoul", xp=6.0, **WEAK)]
        group = expedition.form_party(world, content, [m.id for m in members])
        record = expedition.run(world, content, dungeon, group, random.Random("x1"), cycle=1)
    finally:
        expedition.fight = real
    assert seen_xp[0] == pytest.approx(start) and seen_xp[1] == pytest.approx(start + 3.0)   # room 1's share (6 between two standing) is in by room 2
    assert me.xp == pytest.approx(start + 6.0) and not [p for p in world.pending_xp if p[0] in {m.id for m in members}]   # nothing left to pay at the end


def test_a_member_who_levels_in_room_one_fights_room_two_as_their_new_level_with_their_hit_points_carried_over(content):
    world, dungeon, members = party(content, "x1-level", True)
    me = members[0]
    me.xp = xp_to_reach(me.level + 1, content.config["character"]) - 1.0   # one short of the next level: room 1's share is enough
    level = me.level
    record, seen = run(world, content, dungeon, members, [Room(label="skeleton", xp=40.0, **WEAK), Room(label="ghoul", xp=2.0, **WEAK)])
    assert len(seen) == 2 and me.level > level
    one, two = seen[0][me.id], seen[1][me.id]
    assert one[0] == level and two[0] == me.level          # room 2's fighter is the new level
    assert two[1] > one[1]                                 # a bigger hit point pool
    assert record["xp_by"][me.id] >= 20.0                  # the run still records what each earned


def test_a_levelled_fighter_keeps_the_hit_points_and_mana_it_had_and_its_statuses(content):
    world, dungeon, members = party(content, "x1-carry", True)
    me = members[0]
    me.xp = xp_to_reach(me.level + 1, content.config["character"]) - 1.0
    level = me.level
    spent = []
    real = expedition.fight

    def watch(content_, rng, fighting, foes, **kw):
        mine = next(f for f in fighting if f.key == me.id)
        if not spent:                                       # room 1: the player starts hurt and with some mana spent
            mine.hp, mine.mp = mine.hp * 0.5, mine.mp * 0.5
            spent.append((mine.hp, mine.mp))
            result = real(content_, rng, fighting, foes, **kw)
            spent.append((mine.hp, mine.mp, mine.max_hp, mine.mp_max))
        else:
            spent.append((mine.hp, mine.mp, mine.max_hp, mine.mp_max, mine.level))
            result = real(content_, rng, fighting, foes, **kw)
        return result
    expedition.fight = watch
    try:
        dungeon.rooms = [Room(label="skeleton", xp=40.0, **WEAK), Room(label="ghoul", xp=2.0, **WEAK)]
        group = expedition.form_party(world, content, [m.id for m in members])
        expedition.run(world, content, dungeon, group, random.Random("x1"), cycle=1)
    finally:
        expedition.fight = real
    after_one, before_two = spent[1], spent[2]
    assert before_two[0] == pytest.approx(after_one[0]) and before_two[1] == pytest.approx(after_one[1])   # hit points and mana as room 1 left them: a level heals nothing
    assert before_two[4] > level and before_two[2] > after_one[2] and before_two[3] >= after_one[3]          # the pools themselves are the new level's


def test_a_seated_run_that_wipes_after_earning_keeps_what_it_earned(content):
    world, dungeon, members = party(content, "x1-wipe", True)
    me = members[0]
    start = me.xp
    record, seen = run(world, content, dungeon, members, [Room(label="skeleton", xp=8.0, **WEAK), Room(label="ogre", xp=50.0, **STRONG)])
    assert record["outcome"] == "wiped"
    assert me.xp == pytest.approx(start + 4.0)             # room 1's half of 8, kept after the party fell
    assert record["xp_by"][me.id] == pytest.approx(4.0) and record["xp"] == pytest.approx(8.0)   # the card says what the run earned in all, the fallen included
    assert not [p for p in world.pending_xp if p[0] in {m.id for m in members}]


def test_a_seated_runs_members_are_paid_exactly_once_in_total(content):
    world, dungeon, members = party(content, "x1-once", True)
    before = {m.id: m.xp for m in members}
    record, _ = run(world, content, dungeon, members, [Room(label="a", xp=6.0, **WEAK), Room(label="b", xp=4.0, **WEAK), Room(label="c", xp=2.0, **WEAK)])
    assert record["outcome"] == "cleared"
    for m in members:
        assert m.xp - before[m.id] == pytest.approx(record["xp_by"][m.id]) == pytest.approx(6.0)   # (6 + 4 + 2) / 2 each, once
    assert record["xp"] == pytest.approx(12.0)
    assert not world.pending_xp


def test_a_computers_run_is_as_it_was_its_survivors_are_paid_when_it_ends(content):
    world, dungeon, members = party(content, "x1-cpu", False)
    before = {m.id: m.xp for m in members}
    record, _ = run(world, content, dungeon, members, [Room(label="a", xp=6.0, **WEAK), Room(label="b", xp=4.0, **WEAK)])
    assert record["outcome"] == "cleared"
    assert {m.id: m.xp for m in members} == before                          # nothing paid during the run, nothing yet on its end either
    owed = {pid: amount for pid, amount, *_ in world.pending_xp}
    assert owed == {m.id: pytest.approx(5.0) for m in members}              # queued for the action tick, as before
    assert record["xp"] == pytest.approx(10.0) and record["xp_by"] == {m.id: pytest.approx(5.0) for m in members}


# --- the level the run brings, read while the run waits for the player ---------------------------------------------------------------------

def test_a_level_can_be_marked_read_while_a_run_holds_the_request_lock(content):
    """A seated run holds `session._lock` until it ends, and waits at each room's question: reading the level-up screen there must not wait on it."""
    import threading
    from worldgod import cycle, session
    session.start(CONTENT_DIR, "x1-ack", "none")
    session._state["characters"].clear()
    made = session.create_character("p1", {"name": "Tess", "classes": ["swordsman"]})
    world, content = session.current()
    person = world.npcs[made["id"]]
    world.pending_xp.append((person.id, xp_to_reach(person.level + 1, content.config["character"]) - person.xp, "", 1.0))
    cycle._grant_xp(world, content, world.cycle)
    assert session.player_view("p1")["level_up"] is not None
    held, release = threading.Event(), threading.Event()

    def hold():
        with session._lock:
            held.set()
            release.wait(10)
    thread = threading.Thread(target=hold)
    thread.start()
    held.wait(5)
    try:
        session.LOCK_WAIT, saved = 1.0, session.LOCK_WAIT
        assert session.level_up_seen("p1") == {"seen": True}
    finally:
        session.LOCK_WAIT = saved
        release.set()
        thread.join()
        session._state["characters"].clear()


def test_the_page_shows_a_level_between_rooms_and_the_run_card_says_what_was_earned():
    page = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"
    levelup, dungeons = (page / "screen_levelup.js").read_text(encoding="utf-8"), (page / "screen_dungeons.js").read_text(encoding="utf-8")
    assert "const betweenRooms = WG.combatView && WG.combatView.kind === 'room';" in levelup
    assert "if ((WG.combatActive || WG.skipBusy) && !betweenRooms) return true;" in levelup          # never over a fight or its recap; over a room's question, yes
    assert dungeons.count("<dt>Experience earned</dt>") == 3 and "<dt>Experience</dt>" not in dungeons   # a run card says what the run earned, not when it was paid (the three cards: the Depths, the Proving Halls, a dungeon)


# --- a monster's pack member who levels mid-run --------------------------------------------------------------------------------------------

def test_a_pack_member_who_levels_in_a_floors_first_room_fights_the_next_at_the_new_level_and_is_paid_once(content, monkeypatch):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import test_depths as td
    from worldgod import monster_pack as pack, session
    session.AUTOSAVE = False
    session.start(CONTENT_DIR, "x1-pack", "none")
    session._state["characters"].clear()
    world, content = session.current()
    content.config["xp"]["tier_rule"]["enabled"] = False
    content.config["xp"]["global_multiplier"] = 1.0
    content.config["xp"].setdefault("total_level_divider", {})["enabled"] = False
    try:
        session.create_character("p1", {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
        player = world.npcs[session._state["characters"]["p1"]]
        td.easy(content)
        td.strong(player, 8)
        content.config["depths"]["pack"]["size"]["F"] = 1
        out = pack.recruit(world, content, player, "ant_larva", "ant_larva", 3)
        assert out["outcome"] == "joined", out
        mate = out["member"]
        mate.xp = xp_to_reach(mate.level + 1, content.config["character"]) - 0.01   # a hair short: any share of room 1 is enough
        mate_start_level, mate_start_xp, player_start_level = mate.level, mate.xp, player.level
        seen, left = [], []
        real = expedition.fight

        def watch(content_, rng, fighting, foes, **kw):
            seen.append({f.key: (f.level, f.max_hp, f.hp, f.mp) for f in fighting})
            result = real(content_, rng, fighting, foes, **kw)
            left.append({f.key: (f.hp, f.mp) for f in fighting})   # what the fight left them with
            return result
        monkeypatch.setattr(expedition, "fight", watch)
        td.go("floor")
        rec = world.expeditions[-1]
        assert rec["outcome"] == "cleared" and len(seen) >= 2
        first, second = seen[0][mate.id], seen[1][mate.id]
        assert mate.level > mate_start_level
        assert first[0] == mate_start_level and second[0] > mate_start_level          # room 2's member is the one made after room 1 paid them
        assert second[1] > first[1] and second[2] < second[1]                           # a bigger hit point pool, and not filled up to it
        assert second[2] == pytest.approx(left[0][mate.id][0]) and second[3] == pytest.approx(left[0][mate.id][1])   # the hit points and mana room 1 left them: a level heals nothing
        assert pytest.approx(mate.xp - mate_start_xp) == rec["xp_by"][mate.id]          # paid once in all: what the run says each earned is what the member holds
        assert not [p for p in world.pending_xp if p[0] == mate.id]                      # nothing queued for the run's end
        assert seen[1][player.id][0] == player_start_level == seen[0][player.id][0]      # the player's own fighter is as it was
        assert player.xp > 0 and rec["xp_by"][player.id] > 0
    finally:
        session._state["characters"].clear()
