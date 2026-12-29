"""The Proving Halls (docs/PROVING_HALLS.md, T14): twelve floors for a player's adventurer, a rest area between every two, a gate after each rank, a prize chest drawn when it is opened,
the daily entry, the weekly falloff, the capped coin, Explore between floors, and the fact that a world with no player's adventurer never sees any of it."""
import sys
import threading
import time
from pathlib import Path

import pytest

from test_sign_on_flow import PLAYER, _fresh
from worldgod import gear, halls, halls_explore, instance, locations, session
from worldgod.content import load_content, validate_content
from worldgod.healing import wounds

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def hero_world():
    """A started session with a player's adventurer standing at the Halls' door, strong enough that the floors are not left to the dice (the rules are tested here, not the balance)."""
    world, content, hero = _fresh("halls-tests")
    door = world.places[halls.entrance_place(world)]
    locations.put(world, hero, door.site, door.id)
    hero.level = 60
    hero.hp = -1.0
    for row in content.config["halls"]["floors"]:
        row["pace"] = 0.05
    yield world, content, hero
    session._state["characters"].clear()


def _answer(view):
    if view.get("kind") == "room":
        opts = view["prompt"]["options"]
        if "need" in opts:
            return {"kind": "room", "choice": "need"}
        return {"kind": "room", "choice": next((o for o in opts if o != "retreat"), opts[0])}
    for a in view.get("abilities", []):
        if a.get("usable") and a.get("targets"):
            return {"kind": "ability", "ability": a["id"], "target": a["targets"][0]}
    targets = view.get("targets") or []
    return {"kind": "blow", "target": targets[0]["key"]} if targets else {"kind": "brace"}


def play(call, limit=240):
    """Run `call` (a session.skip) while a scripted seat answers the rooms and the turns."""
    out = {}

    def work():
        try:
            out["r"] = call()
        except Exception as e:   # pragma: no cover - re-raised below
            out["e"] = e
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    end, done = time.time() + limit, None
    while worker.is_alive() and time.time() < end:
        worker.join(0.01)
        seat = session._seat_of(PLAYER)
        view = seat.view if seat else None
        if view is not None and seat.waiting_for is not None and view is not done:
            try:
                session.combat_act(PLAYER, _answer(view))
            except ValueError:
                pass
            done = view
    assert not worker.is_alive(), "the run did not finish"
    if "e" in out:
        raise out["e"]
    return out["r"]


def go(what, **kw):
    session.queue_halls(PLAYER, what, **kw)
    return play(lambda: session.skip(PLAYER))



DAY = None


def _next_day(world, content):
    from worldgod import schedule
    world.cycle = (world.cycle // schedule.day_beats(content) + 1) * schedule.day_beats(content) + 1


# --- the config and the content ---------------------------------------------------------------------------------------------------------------

def test_twelve_floors_two_to_a_rank_and_the_content_is_valid(content):
    assert validate_content(content) == []
    ranks = [f["rank"] for f in content.config["halls"]["floors"]]
    assert ranks == list("FFEEDDCCBBAA")
    assert [halls.is_gate(content, k) for k in range(12)] == [False, True] * 6
    for rank in "FEDCBA":
        assert halls.themes_of(content, rank), f"no labyrinth theme of rank {rank}"
        for tid in halls.themes_of(content, rank):
            theme = content.dungeons["labyrinth_themes"][tid]
            assert theme["boss"]["label"]


def test_a_floors_theme_is_rolled_by_the_week_and_is_the_same_for_everyone(hero_world):
    world, content, hero = hero_world
    for k in range(12):
        theme = halls.theme_for(world, content, 3, k)
        assert content.dungeons["labyrinth_themes"][theme]["rank"] == halls.rank_of_floor(content, k)
        assert halls.theme_for(world, content, 3, k) == theme
    weeks = {halls.theme_for(world, content, w, 0) for w in range(40)}
    assert len(weeks) > 1                                 # the theme changes with the week
    assert halls.week_of(world, content) == 0
    world.cycle += 7 * 240
    assert halls.week_of(world, content) == 1


def test_a_floor_is_made_from_the_week_with_no_coin_or_chest_but_the_prize_and_is_the_same_each_time(hero_world):
    world, content, hero = hero_world
    a, b = halls.floor_dungeon(world, content, 5, 2), halls.floor_dungeon(world, content, 5, 2)
    assert [r.kind for r in a.rooms] == [r.kind for r in b.rooms] and a.theme == b.theme and a.id == b.id
    for room in a.rooms:
        assert room.coin == 0.0 and not room.hoard
        if room.kind == "boss":
            assert room.chests == [{"kind": "item", "prize": True, "rank": "D", "floor": 5, "value": 0.0}]   # only its tier: no piece yet
        else:
            assert room.chests == []
    assert a.treasury == 0.0


# --- the prize ----------------------------------------------------------------------------------------------------------------------------------

def test_an_unopened_prize_chest_holds_no_item_and_opening_gives_a_piece_of_its_tier(hero_world):
    import random
    world, content, hero = hero_world
    for rank in "FEDCBA":
        floor = halls.floor_dungeon(world, content, "FFEEDDCCBBAA".index(rank), 0)
        chest = next(c for r in floor.rooms for c in r.chests)
        assert "item" not in chest and chest["rank"] == rank and chest["value"] == 0.0
        for seed in range(25):
            item = halls.prize_item(world, content, rank, random.Random(seed), [hero])
            assert item["grade"] == rank and item["enhancement"] == 0
            assert content.config["gear"]["materials"][item["material"]]["tier"] == rank
            assert gear.can_make(content, item["material"], item["category"])
    low = halls.prize_item(world, content, "A", random.Random(1), [hero], grade=halls.find_grade(content, "A"))
    assert low["grade"] == "B" and halls.find_grade(content, "F") == "F"        # a find is below the prize, and F has nothing below it


def test_the_prize_is_drawn_when_the_chest_is_opened_and_both_floors_of_a_tier_give_the_same_kind(hero_world):
    from worldgod import loot
    world, content, hero = hero_world
    first, second = halls.floor_dungeon(world, content, 0, 0), halls.floor_dungeon(world, content, 1, 0)
    c1 = next(c for r in first.rooms for c in r.chests)
    c2 = next(c for r in second.rooms for c in r.chests)
    assert {k: v for k, v in c1.items() if k != "floor"} == {k: v for k, v in c2.items() if k != "floor"}
    from worldgod.model import Party
    party = Party(id="x-party", members=[hero.id], region=hero.region)
    result = loot.resolve(world, content, first, party, 5, 0, 0, c1, [hero], "the boss", seat=None, me=None)
    assert c1["item"]["grade"] == "F" and result["grade"] == "F" and result["kind"] == "item" and result["value"] == 0.0
    again = halls.floor_dungeon(world, content, 0, 0)
    assert "item" not in next(c for r in again.rooms for c in r.chests)   # a floor made again holds an unopened chest


# --- the entrance and who may go in -------------------------------------------------------------------------------------------------------------

def test_the_door_is_made_with_the_first_adventurer_a_player_plays_and_not_before():
    from worldgod.content import build_world
    content = load_content(CONTENT_DIR)
    world = build_world(content, "no-player")
    assert not [p for p in world.places.values() if p.kind == "proving_halls"]
    assert all(not n.halls for n in world.npcs.values())
    session.start(CONTENT_DIR, "halls-door", "none")
    session._state["characters"].clear()
    world, content = session.current()
    assert not [p for p in world.places.values() if p.kind == "proving_halls"]
    from test_sign_on_flow import _fresh as fresh
    world, content, hero = fresh("halls-door2")
    doors = [p for p in world.places.values() if p.kind == "proving_halls"]
    assert len(doors) == 1 and world.sites[doors[0].site].kind == "settlement"
    session._state["characters"].clear()


def test_only_a_players_adventurer_goes_in(hero_world):
    world, content, hero = hero_world
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and "adventurer" in n.tags)
    assert halls.can_enter(world, content, cpu, "start", {}) == "only a player's adventurer goes into the Halls"
    assert halls.view(world, content, cpu) is None
    assert halls.can_enter(world, content, hero, "start", {}) == ""
    away = next(p for p in world.places.values() if p.kind == "guild_hall")
    locations.put(world, hero, away.site, away.id)
    assert "door of the Proving Halls" in halls.can_enter(world, content, hero, "start", {})


def test_a_world_with_no_player_has_no_halls_state(content):
    from worldgod.content import build_world
    world = build_world(content, "quiet")
    for n in world.npcs.values():
        assert not n.halls and not halls.in_run(n)


# --- a climb ------------------------------------------------------------------------------------------------------------------------------------

def _run(world):
    return halls.run_of(world.npcs[session._state["characters"][PLAYER]])


def test_a_climb_rests_between_every_floor_and_leaves_only_at_a_gate(hero_world):
    from worldgod import money
    world, content, hero = hero_world
    minted = world.coin_minted
    go("start")
    run = _run(world)
    assert run["at"] == "rest" and run["next"] == 1 and not hero.away and halls.in_run(hero)
    view = session.player_view(PLAYER)["halls"]["run"]
    assert view["cleared"]["number"] == 1 and view["floor"]["number"] == 2 and not view["can_leave"] and view["why"]["leave"] == content.config["halls"]["text"]["held"]
    assert halls.can_enter(world, content, hero, "leave") == content.config["halls"]["text"]["held"]   # inside a rank there is no way out
    with pytest.raises(ValueError, match="no way out|shut"):
        session.queue_halls(PLAYER, "leave")
    assert halls.can_enter(world, content, hero, "go") == ""
    assert hero.place == halls.entrance_place(world) and hero.id not in locations.place_index(world).get(hero.place, [])   # standing nowhere in the world meanwhile
    # the rest area mends: hurt, an hour's rest (or until healed) gives back what the Depths' rest area does
    hero.hp = 5.0
    before = wounds(world, hero)[0]
    go("rest", hours="healed")
    assert wounds(world, hero)[0] > before + 1 and run["at"] == "rest"
    go("go")
    run = _run(world)
    assert run["next"] == 2 and run["at"] == "rest"
    view = session.player_view(PLAYER)["halls"]["run"]
    assert view["gate"] and view["can_leave"] and view["cleared"]["rank"] == "F"
    assert world.coin_minted > minted and money.total_coin(world) == pytest.approx(world.coin_minted)   # the Halls' coin is new coin, in the ledger
    go("leave")
    assert not halls.in_run(hero) and hero.halls["last"]["why"] == "left" and hero.halls["last"]["reached"] == 2
    assert hero.id in locations.place_index(world)[hero.place]                                           # back in the world, at the door


def test_a_person_may_go_in_once_a_day_and_a_new_climb_starts_at_the_first_floor(hero_world):
    world, content, hero = hero_world
    go("start")
    go("go")
    go("leave")
    assert "tomorrow" in halls.can_enter(world, content, hero, "start", {})
    with pytest.raises(ValueError, match="tomorrow"):
        session.queue_halls(PLAYER, "start")
    _next_day(world, content)
    assert halls.can_enter(world, content, hero, "start", {}) == ""
    go("start")
    assert _run(world)["next"] == 1 and _run(world)["start"] == 0                                        # the first floor again, not where the last climb stopped
    content.config["halls"]["entries_per_day"] = 0
    go("go")
    go("leave")
    assert halls.can_enter(world, content, hero, "start", {}) == ""                                      # 0 means no limit (for testing)


def test_a_fall_ends_the_climb_and_the_next_one_starts_from_the_first_floor(hero_world):
    world, content, hero = hero_world
    hero.level = 1
    content.config["halls"]["floors"][0]["pace"] = 30.0
    go("start")
    assert hero.fall and not halls.in_run(hero) and hero.halls["last"]["why"] == "fell"                 # the wheel waits on the player, as anywhere
    assert hero.id in locations.place_index(world)[hero.place]


def test_a_fall_in_the_safe_setting_is_a_knock_out_at_one_hit_point(hero_world):
    world, content, hero = hero_world
    hero.level = 1
    content.config["halls"]["fall"] = "safe"
    content.config["halls"]["floors"][0]["pace"] = 30.0
    go("start")
    assert not hero.fall and hero.power > 0 and not halls.in_run(hero) and hero.halls["last"]["why"] == "fell"
    assert hero.hp == pytest.approx(1.0)


def test_a_floor_pays_less_to_someone_who_has_cleared_it_again_this_week_and_the_prize_is_not_cut(hero_world):
    world, content, hero = hero_world
    content.config["halls"]["entries_per_day"] = 0
    table = content.config["halls"]["reward_by_clear"]
    assert [halls.reward_share(world, content, hero, 0)] == [1.0]
    rows = []
    for _ in range(3):
        go("start")
        rec = world.expeditions[-1]
        rows.append((rec["halls"]["share"], rec["xp"], rec["coin_paid"], len(rec.get("won", []))))
        go("leave") if halls.can_enter(world, content, hero, "leave") == "" else _end(world, hero)
    assert [r[0] for r in rows] == table[:3]
    assert rows[1][1] < rows[0][1] and rows[2][1] < rows[1][1]
    assert rows[1][2] < rows[0][2] or rows[0][2] == 0
    assert all(r[3] == 1 for r in rows)                                                                  # the prize came each time, and whole
    world.cycle += 7 * 240                                                                               # the week turns: the count starts again
    assert halls.reward_share(world, content, hero, 0) == 1.0


def _end(world, hero):
    halls.end_run(world, world.content, hero, world.cycle, "left")


def test_the_halls_coin_is_capped_each_week_and_comes_from_one_named_source(hero_world):
    from worldgod import money
    world, content, hero = hero_world
    cap = content.config["halls"]["coin"]["per_week"]
    assert halls.coin_left(world, content, hero) == cap
    start = hero.wealth
    assert halls.pay_coin(world, content, hero, 5.0) == 5.0 and hero.wealth == pytest.approx(start + 5.0)
    assert halls.pay_coin(world, content, hero, cap) == pytest.approx(cap - 5.0)                         # no more than the week's cap leaves
    assert halls.pay_coin(world, content, hero, 1.0) == 0.0 and halls.coin_left(world, content, hero) == 0.0
    assert money.total_coin(world) == pytest.approx(world.coin_minted)
    assert any(e.metric == "coin" and e.source == "Proving Halls" and e.subject == f"person:{hero.id}" for e in world.ledger)   # the one named source, in the ledger
    world.cycle += 7 * 240
    assert halls.coin_left(world, content, hero) == cap                                                  # a new week


# --- Explore between floors -----------------------------------------------------------------------------------------------------------------------

def _rng(n=1):
    import random
    return random.Random(n)


def test_the_halls_rest_is_offered_even_when_the_adventurer_is_already_rested(hero_world):
    from worldgod.healing import wounds
    from worldgod.mana import pool
    world, content, hero = hero_world
    go("start")
    hp, most = wounds(world, hero)
    hero.hp = most
    hero.mp = pool(world, hero)
    assert halls.can_enter(world, content, hero, "rest") == ""


def test_explore_from_a_rest_area_searches_for_time_and_leaves_a_card_or_a_result(hero_world):
    world, content, hero = hero_world
    go("start")
    assert halls.can_enter(world, content, hero, "explore") == ""
    go("explore")
    assert hero.halls["run"]["searches"] == 1 and (hero.halls.get("card") or hero.halls.get("result"))
    if hero.halls.get("card"):
        assert halls.can_enter(world, content, hero, "go") == "decide what you found first"
        assert halls.can_enter(world, content, hero, "explore") == "decide what you found first"
        assert halls.can_enter(world, content, hero, "choose", {"to": "nonsense"}) == "that is not one of the choices"


def test_a_rest_area_allows_only_so_many_searches(hero_world):
    world, content, hero = hero_world
    go("start")
    content.config["halls"]["explore"]["per_stop"] = 1
    go("explore")
    hero.halls.pop("card", None)
    assert "nothing more to find" in halls.can_enter(world, content, hero, "explore")
    go("go")
    assert hero.halls["run"]["searches"] == 0                                                            # the next rest area is a new stop


def test_every_result_is_made_and_a_find_is_a_piece_of_the_tier_never_above_the_prize(hero_world):
    world, content, hero = hero_world
    go("start")
    for rid, build in halls_explore.BUILD.items():
        kind, body = build(world, content, hero, _rng(7), 10, 10)
        assert kind in ("card", "done") and body["title"]
        if kind == "card":
            assert body["choices"] and all(c["label"] for c in body["choices"])
    before = [g.id for g in world.gear.values() if g.owner == hero.id]
    state = hero.halls
    for seed in range(30):
        found = halls_explore._find(world, content, hero, _rng(seed))
        assert found["grade"] == "F"                                                                     # floor 1's tier is F, and F has nothing below it
    made = [g for g in world.gear.values() if g.owner == hero.id and g.id not in before]
    assert len(made) == 30 and all(g.stowed and content.config["gear"]["materials"][g.material]["tier"] == "F" for g in made)
    assert len(state["run"]["earned"]["items"]) >= 30
    state["run"]["next"] = 12                                                                            # at the top, a find is a rank below the prize and still of the tier's materials
    found = halls_explore._find(world, content, hero, _rng(1))
    assert found["grade"] == "B" and gear.GRADES.index(found["grade"]) < gear.GRADES.index("A")


def test_a_shrines_blessing_lands_on_the_next_floor_and_is_used_up(hero_world):
    world, content, hero = hero_world
    go("start")
    hero.halls["card"] = {"id": "shrine", "title": "A shrine", "text": "", "choices": [{"id": "pray", "label": "Pray", "hint": ""}, {"id": "leave", "label": "Leave it", "hint": ""}], "data": {}, "beat": 3}
    go("choose", to="pray")
    assert hero.halls["effects"] and hero.halls["result"]["title"] == "A shrine" and not hero.halls.get("card")
    shown = session.player_view(PLAYER)["halls"]["run"]
    assert shown["effects"] and shown["result"]
    go("go")
    assert hero.halls["effects"] == []                                                                   # it landed on the floor's fighters


def test_a_lone_foe_is_a_one_room_fight_and_the_adventurer_comes_back_to_the_rest_area(hero_world):
    world, content, hero = hero_world
    go("start")
    halls_explore.found(world, content, hero, 40, 41)
    for _ in range(20):                                                                                   # draw until a fight card comes up
        if (hero.halls.get("card") or {}).get("id") in ("foe", "wounded", "ambush"):
            break
        hero.halls.pop("card", None)
        halls_explore.found(world, content, hero, 41 + _, 42 + _)
    card = hero.halls["card"]
    assert card["data"]["fight"]["level"] == 1 and card["choices"]
    level = hero.level
    go("choose", to="fight")
    rec = world.expeditions[-1]
    assert rec["halls"]["what"] == "fight" and rec["outcome"] == "cleared" and rec["xp"] > 0
    assert hero.halls["run"]["at"] == "rest" and hero.halls["run"]["next"] == 1 and not hero.halls.get("card")   # the same rest area, a fight later


def test_nothing_of_the_halls_is_a_dungeon_of_the_world(hero_world):
    world, content, hero = hero_world
    go("start")
    assert not [d for d in world.dungeons if str(d).startswith("halls")]
    assert not [e for e in world.events if e.kind == "expedition" and "halls" in e.text]
    assert halls.view(world, content, hero)["run"]["at"] == "rest"


# --- companions, the run card, saves -----------------------------------------------------------------------------------------------------------

def _companion(world, hero):
    cpu = next(n for n in sorted(world.npcs.values(), key=lambda n: n.id) if not n.controlled_by and "adventurer" in n.tags and n.region == hero.region and not n.away
               and n.cls in world.content.classes and world.content.classes[n.cls].get("caste") == "combat")
    return cpu


def test_a_companion_waits_in_the_rest_area_with_the_adventurer_and_comes_out_with_them(hero_world):
    world, content, hero = hero_world
    cpu = _companion(world, hero)
    cpu.level = 60
    go("start", companions=[cpu.id])
    run = _run(world)
    assert run["party"] == [cpu.id] and cpu.away == "halls" and halls.in_run(hero) and not hero.away
    assert instance.away_note(world, cpu).startswith("away in")
    assert halls.can_enter(world, content, hero, "start", {"companions": [cpu.id]}) == "you are already in the Halls"
    go("go")
    assert cpu.away == "halls" and run["next"] == 2
    go("leave")
    assert cpu.away == "" and not halls.in_run(hero)


def test_a_companion_who_is_busy_or_already_in_is_refused(hero_world):
    world, content, hero = hero_world
    cpu = _companion(world, hero)
    cpu.away = "somewhere"
    assert "away" in halls.can_enter(world, content, hero, "start", {"companions": [cpu.id]})
    cpu.away = ""
    assert "no companion called" in halls.can_enter(world, content, hero, "start", {"companions": ["nobody"]})
    other = next(n for n in world.npcs.values() if n.region != hero.region and not n.controlled_by)
    assert "same region" in halls.can_enter(world, content, hero, "start", {"companions": [other.id]})


def test_a_floor_pays_experience_after_each_fight_and_the_run_card_tells_the_prize(hero_world):
    world, content, hero = hero_world
    hero.level = 3
    xp_before = hero.xp
    go("start")
    rec = world.expeditions[-1]
    assert rec["xp"] > 0 and hero.halls["run"]["earned"]["xp"] > 0
    card = session.run_view(PLAYER)["run"]["summary"]
    assert card["halls"]["number"] == 1 and card["dungeon"] == "floor 1 of the Proving Halls"
    assert any("prize" in line for line in card["lines"]) and card["chests"]["items"] and card["coin"] >= 1.0
    assert card["title"].startswith("Floor 1 is clear")


def test_a_climb_survives_a_save_and_a_format_11_save_loads(hero_world, tmp_path, monkeypatch):
    from worldgod import saves
    world, content, hero = hero_world
    go("start")
    hero.halls["card"] = {"id": "shrine", "title": "A shrine", "text": "", "choices": [{"id": "pray", "label": "Pray", "hint": ""}], "data": {}, "beat": 3}
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    saves.save(world, "mid-climb")
    loaded = saves.load("mid-climb", load_content(CONTENT_DIR))
    again = loaded.world.npcs[hero.id]
    assert again.halls["run"]["next"] == 1 and again.halls["card"]["id"] == "shrine" and halls.in_run(again) and loaded.migrated_from == saves.FORMAT_VERSION
    assert halls.view(loaded.world, loaded.world.content, again)["run"]["card"]["title"] == "A shrine"
    # a world saved before the Halls (format 11): its people get the empty record, its content gets the Halls
    for n in world.npcs.values():
        n.__dict__.pop("halls", None)
    world.content.config.pop("halls")
    for tid in [t for t in world.content.dungeons["labyrinth_themes"] if t.startswith("halls_")]:
        world.content.dungeons["labyrinth_themes"].pop(tid)
    world.content.places["kinds"].pop("proving_halls")
    saves.migrate(world, 11, load_content(CONTENT_DIR))
    assert hero.halls == {} and len(world.content.config["halls"]["floors"]) == 12 and halls.themes_of(world.content, "A") and "proving_halls" in world.content.places["kinds"]
    assert saves.FORMAT_VERSION >= 12 and 11 in saves.MIGRATIONS


# --- the page ----------------------------------------------------------------------------------------------------------------------------------

def test_the_player_page_has_the_halls_view_script_and_routes():
    page = ROOT / "src" / "worldgod" / "player"
    html = (page / "index.html").read_text(encoding="utf-8")
    assert 'id="view-halls"' in html and 'id="mainHalls"' in html and "screen_halls.js" in html
    studio = (ROOT / "src" / "worldgod" / "studio.py").read_text(encoding="utf-8")
    assert "/api/player/halls" in studio and "/api/player/halls/told" in studio
    js = (page / "screen_halls.js").read_text(encoding="utf-8")
    assert "WG.drawHalls" in js and "data-hl-go" in js and "/api/player/halls" in js
    assert "WG.inHalls" in (page / "core.js").read_text(encoding="utf-8") and "view-halls" in (page / "shell.js").read_text(encoding="utf-8")


def content_text(world, rank):
    return session.current()[1].config["halls"]["text"]["rest"][rank]


def test_the_page_is_told_the_halls_and_nothing_for_a_cpu(hero_world):
    world, content, hero = hero_world
    view = session.player_view(PLAYER)["halls"]
    assert view["run"] is None and len(view["floors"]) == 12 and view["entrance"]["here"] and view["entrance"]["can"]
    assert [f["rank"] for f in view["floors"]] == list("FFEEDDCCBBAA") and view["floors"][1]["gate"] and not view["floors"][0]["gate"]
    assert view["entries"] == {"today": 0, "limit": 1} and view["coin"]["cap"] == 120.0
    go("start")
    run = session.player_view(PLAYER)["halls"]["run"]
    assert run["at"] == "rest" and run["cleared"]["number"] == 1 and run["floor"]["number"] == 2 and run["can"]["go"] and run["rest_text"]
    assert run["explore"]["left"] == 3 and run["earned"]["items"][0]["prize"] is True
    floors = session.player_view(PLAYER)["halls"]["floors"]
    assert floors[0]["clears"] == 1 and floors[0]["share"] == pytest.approx(0.8)   # the clear is counted when the floor's boss falls, so the list agrees with its CLEARED tag
    assert run["rest_text"] == content_text(world, "F")
    assert session.player_view(PLAYER)["goal"]["step"]["kind"] == "halls"


def test_a_fight_on_a_floor_is_titled_with_the_halls_and_the_floor_and_the_rest_text_does_not_name_the_depths(hero_world, monkeypatch):
    world, content, hero = hero_world
    hero.level = 3
    seen = []
    plain = _answer

    def spy(view):
        seat = session._seat_of(PLAYER)
        seen.extend(e.get("where") for e in (seat.events or []) if e.get("type") == "lineup")
        return plain(view)
    monkeypatch.setattr(sys.modules[__name__], "_answer", spy)
    go("start")
    wheres = [w for w in seen if w]
    theme = content.dungeons["labyrinth_themes"][halls.theme_for(world, content, halls.week_of(world, content), 0)]["label"]
    assert wheres and all(w == f"the Proving Halls · floor 1 ({theme})" for w in wheres), wheres
    page = ROOT / "src" / "worldgod" / "player" / "screen_halls.js"
    assert "Depths" not in page.read_text(encoding="utf-8")


def test_the_rest_area_is_told_in_the_rank_of_the_floor_that_comes_next(hero_world):
    world, content, hero = hero_world
    go("start")
    assert session.player_view(PLAYER)["halls"]["run"]["rest_text"] == content.config["halls"]["text"]["rest"]["F"]   # floor 2 is rank F
    run = hero.halls["run"]
    run["next"] = 2   # the gate after floor 2: floor 3 is rank E
    assert session.player_view(PLAYER)["halls"]["run"]["rest_text"] == content.config["halls"]["text"]["rest"]["E"]
