"""A monster as a player's character (docs/LABYRINTHS.md, step L2): the lines a player may begin as and their cards, the character itself, its Species, Mutations and
Skills windows, the menus it keeps and the ones it loses, the rules that keep the world from evolving or renaming it, the level the ladder asks of it, and the fact that
player combat already drives a monster's actives, summons and phases."""
import random
import re
import threading
import time
from pathlib import Path

import pytest

from worldgod import creation, journal, monster_creation, monster_player as mp, monsters, session, wild
from worldgod.combat import combatant_of_person, fight, seated_controllers
from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.seat import Seat

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "worldgod" / "player"
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"
LINES = {"ant_larva", "blue_slime", "cat_line", "chick", "dark_wolf", "elemental_line", "grub", "marrow_brood", "monkey", "serpent_line", "undead_spirit"}


@pytest.fixture
def content():
    c = load_content(CONTENT_DIR)
    yield c
    c.config.pop("mutation_chooser", None)


@pytest.fixture
def played():
    """A started session with a player who is a blue slime."""
    session.start(CONTENT_DIR, "monster-player", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
    yield world, content, world.npcs[session._state["characters"][PLAYER]]
    session._state["characters"].clear()


# --- the lines a player may begin as -------------------------------------------------------------------------------

def test_a_player_may_begin_as_any_line_whose_first_stage_is_rated_f(content):
    assert set(mp.starting_lines(content)) == LINES
    for lid in mp.starting_lines(content):
        assert content.monsters[lid]["stages"][0]["rating"] == "F"
    others = {l for l in set(content.monsters) - LINES if not content.monsters[l].get("trial_only")}   # (the goddesses' hosts begin at F too, and are never a start: trials.py)
    assert others and all(content.monsters[l]["stages"][0].get("rating") != "F" for l in others)
    assert all(content.monsters[l]["stages"][0]["rating"] == "F" and l not in mp.starting_lines(content) for l in set(content.monsters) - LINES - others)


def test_each_card_says_what_the_creation_screen_shows(content):
    cards = mp.cards(content)
    assert cards["default"] in LINES and {c["id"] for c in cards["monsters"]} == LINES
    for card in cards["monsters"]:
        first = content.monsters[card["id"]]["stages"][0]
        assert card["label"] and card["line_label"] and card["rating"] == "F" and card["strengths"] and len(card["strengths"]) == 2
        assert [s["id"] for s in card["slots"]] == monsters.body_slots(content, card["id"], first["id"])
        assert any(s["label"] == "Temperament" for s in card["slots"])   # the trait slot every body has
        assert [a["id"] for a in card["abilities"]] == [s["id"] for s in first["skills"]] and all(a["description"] for a in card["abilities"])
        assert card["parts"] and all(g["parts"] for g in card["parts"])
        assert card["ends"], "where the line leads"
        tree = card["tree"]
        assert tree["root"]["id"] == f"{card['id']}/{first['id']}" and tree["nodes"] >= 2 and tree["advanced"] and tree["target"] == tree["root"]["id"]


def test_the_cards_tree_is_in_the_shape_the_class_tree_draws(content):
    def walk(n):
        assert {"id", "label", "tier", "description", "needs", "requires", "children"} <= set(n)
        assert n["tier"] in ("basic", "advanced", "epic") and all("text" in x for x in n["needs"]) and n["requires"] == []
        for k in n["children"]:
            walk(k)
    for card in mp.cards(content)["monsters"]:
        walk(card["tree"]["root"])
        assert card["tree"]["root"]["tier"] == "basic" and all(k["tier"] == "advanced" for k in card["tree"]["root"]["children"])


def test_the_parts_a_card_lists_are_parts_the_line_can_grow(content):
    for card in mp.cards(content)["monsters"]:
        ids = {p["id"] for g in card["parts"] for p in g["parts"]}
        probe = type("P", (), {})()
        probe.monster_line, probe.stage = card["id"], content.monsters[card["id"]]["stages"][0]["id"]
        first_pool = {m for m, spec in content.mutations.items() if monsters.part_in_pool(content, probe, spec)}
        assert first_pool <= ids, "everything the first stage can grow is shown"
        for mid in ids:
            assert mid in content.mutations


def test_the_start_cards_carry_the_monsters_too(content):
    cards = creation.starting_cards(content)
    assert {c["id"] for c in cards["monsters"]["monsters"]} == LINES and cards["classes"]


# --- the character -------------------------------------------------------------------------------------------------

def test_a_monster_is_a_person_of_its_line_at_level_1_controlled_by_its_player(content):
    world = build_world(content, "mk")
    person, report = mp.make_monster(world, content, {"line": "marrow_brood", "name": "Gnash"}, "p1-character-1", "capital", PLAYER)
    first = content.monsters["marrow_brood"]["stages"][0]
    assert person.id in world.npcs and person.name == "Gnash" and person.level == 1
    assert (person.monster_line, person.stage, person.cls, person.controlled_by) == ("marrow_brood", first["id"], "brood_spawn", PLAYER)
    assert person.faction is None, "on no side: the brood's logic never counts it"
    assert set(s["id"] for s in first["skills"]) <= set(person.skills)
    assert person.mutations == {} and person.place, "placed in the world (the Depths come in L3)"
    assert person.region == "capital" and report == []
    assert mp.is_monster(person) and not mp.is_monster(next(p for p in world.npcs.values() if p.cls == "villager"))


def test_a_monster_without_a_name_is_called_what_it_is(content):
    world = build_world(content, "mk2")
    person, _ = mp.make_monster(world, content, {"line": "cat_line"}, "p1-character-1", "capital", PLAYER)
    assert person.name == "Kitten"


def test_only_a_line_that_begins_at_rank_f_may_be_made(content):
    world = build_world(content, "mk3")
    with pytest.raises(ValueError, match="begins as one of"):
        mp.make_monster(world, content, {"line": "zombie"}, "p1-character-1", "capital", PLAYER)
    with pytest.raises(ValueError):
        mp.make_monster(world, content, {"line": "nothing"}, "p1-character-1", "capital", PLAYER)
    with pytest.raises(ValueError, match="no region"):
        mp.make_monster(world, content, {"line": "cat_line"}, "p1-character-1", "nowhere", PLAYER)
    mp.make_monster(world, content, {"line": "cat_line"}, "p1-character-1", "capital", PLAYER)
    with pytest.raises(ValueError, match="already in the world"):
        mp.make_monster(world, content, {"line": "cat_line"}, "p1-character-1", "capital", PLAYER)


@pytest.mark.parametrize("line", sorted(LINES))
def test_every_starting_line_can_be_made_and_fights(content, line):
    world = build_world(content, f"mk-{line}")
    person, _ = mp.make_monster(world, content, {"line": line}, "p1-character-1", "capital", PLAYER)
    fighter = combatant_of_person(world, person)
    assert fighter.max_hp > 0 and fighter.attack > 0 and fighter.abilities


def test_the_session_makes_a_monster_with_no_purse_and_no_human_welcome(played):
    world, content, person = played
    assert mp.is_monster(person) and person.controlled_by == PLAYER and person.wealth == 0
    assert PLAYER in world.settings["seats"], "its fights wait on its player's turn like any character's"
    view = session.player_view(PLAYER)
    assert view["character"]["kind"] == "monster" and view["character"]["species"]["stage_label"] == "Blue Slime"
    assert view["numbers"]["species"] == "Blue Slime" and view["numbers"]["level"] == 1
    with pytest.raises(ValueError, match="already has a character"):
        session.create_character(PLAYER, {"monster": "cat_line"}, starting_only=True)


def test_the_session_refuses_a_monster_that_is_not_a_starting_line_and_a_class_list_is_unchanged():
    session.start(CONTENT_DIR, "monster-refuse", "none")
    session._state["characters"].clear()
    with pytest.raises(ValueError, match="begins as one of"):
        session.create_character(PLAYER, {"monster": "skeleton"}, starting_only=True)
    session.create_character(PLAYER, {"name": "Tess", "classes": ["fighter"]}, starting_only=True)
    world, content = session.current()
    human = world.npcs[session._state["characters"][PLAYER]]
    assert human.wealth > 0 and not mp.is_monster(human)
    assert session.player_view(PLAYER)["character"]["kind"] == "human"
    session._state["characters"].clear()


def test_a_human_character_has_no_species_and_cannot_open_the_monster_windows():
    session.start(CONTENT_DIR, "monster-human", "none")
    session._state["characters"].clear()
    session.create_character(PLAYER, {"name": "Tess", "classes": ["fighter"]}, starting_only=True)
    assert session.player_view(PLAYER)["numbers"]["species"] is None
    for name in ("species", "mutations"):
        with pytest.raises(ValueError, match="only a monster"):
            session.menu_view(name, PLAYER, {})
    session._state["characters"].clear()


# --- the windows ---------------------------------------------------------------------------------------------------

def test_the_species_window_tells_the_line_the_stage_and_the_way_on(played):
    world, content, person = played
    view = session.menu_view("species", PLAYER, {})
    assert (view["line"], view["stage"], view["stage_label"], view["rating"], view["level"]) == ("blue_slime", "blue_slime", "Blue Slime", "F", 1)
    assert view["categories"] == ["Ooze", "Elemental"] and view["strengths"] == ["CON", "DEX"]
    assert [s["id"] for s in view["skills"]] == [s["id"] for s in content.monsters["blue_slime"]["stages"][0]["skills"]] and all(s["learned"] for s in view["skills"])
    assert {c["stage"] for c in view["choices"]} == {"red_slime", "green_slime", "yellow_slime"}
    assert all(c["branch"] and not c["ready"] for c in view["choices"]), "a level 1 slime is ready for none of them"
    root = view["tree"]["root"]
    assert root["current"] is True and root["id"] == "blue_slime/blue_slime" and view["tree"]["target"] == root["id"]
    red = next(k for k in root["children"] if k["id"] == "red_slime/red_slime")
    assert red["qualifies"] is False and any("level 5" in g.lower() for g in red["gaps"])


def test_what_a_stage_asks_of_a_player_is_the_ladders_level(content):
    world = build_world(content, "ladder")
    person, _ = mp.make_monster(world, content, {"line": "blue_slime"}, "p1-character-1", "capital", PLAYER)
    red = content.monsters["red_slime"]["stages"][0]
    assert not (red.get("requires") or {}).get("level"), "the content asks none of a branch's first stage"
    assert mp.level_floor(content, red) == 5 and mp.level_floor(content, content.monsters["marrow_brood"]["stages"][2]) == 12
    gaps = mp.missing(content, person, red, world.cycle)
    assert len(gaps) == 2 and gaps[0].startswith("1 bio-mass") and gaps[1] == "level 5", "a branch's first stage costs at least 1 bio-mass now (B1)"
    person.biomass = 1.0
    assert mp.missing(content, person, red, world.cycle) == ["level 5"]
    assert monsters.unmet(content, person, red, world.cycle) == []   # a CPU monster takes it as it comes
    person.level = 5
    assert mp.missing(content, person, red, world.cycle) == []
    drone = content.monsters["marrow_brood"]["stages"][1]
    needs = [n["text"] for n in mp.needs_of(content, None, drone, 0)]
    assert needs[:2] == ["1 bio-mass", "Level 5"], "the drone costs 1 bio-mass now (B1), then asks the ladder's level"


def test_the_needs_show_progress_and_what_is_met(played):
    world, content, person = played
    adder = content.monsters["serpent_line"]["stages"][1]
    person.biomass = 8.0
    person.level = 9   # the Adder asks level 9 (S1; D's rung is 12)
    texts = {n["text"]: n["met"] for n in mp.needs_of(content, person, adder, world.cycle)}
    assert texts["8 bio-mass (you have 8.0)"] is True and texts["Level 9 (you are 9)"] is True
    assert any("at this stage" in t and "cycle" not in t and not met for t, met in texts.items())   # in the clock's units (L3), never cycles


def test_the_mutations_window_shows_each_slot_and_each_part(content):
    world, grown = monster_creation.build_monster(content, {"line": "marrow_brood", "stage": 1, "specimen": True})
    grown.controlled_by = PLAYER
    view = mp.mutations_view(world, content, grown)
    assert [s["slot"] for s in view["slots"]] == monsters.slots_of(content, grown)
    held = {s["part"]["id"] for s in view["slots"] if not s["empty"]} | {g["part"]["id"] for g in view["grafts"]}
    assert held == set(grown.mutations.values()) and view["grown"] == len(grown.mutations)
    for s in view["slots"]:
        if not s["empty"]:
            assert s["part"]["label"] and s["part"]["text"].endswith(".") and not s["part"]["text"].lower().startswith("it ")
    assert view["tier_cap"] == monsters.tier_cap(content, grown) and view["per_evolution"] == 3


def test_a_graft_is_shown_beside_the_body_and_not_in_a_slot(content):
    world, creature = monster_creation.build_monster(content, {"line": "marrow_brood", "stage": 1, "specimen": True})
    graft = next(m for m, spec in content.mutations.items() if spec.get("grants_slot") and spec.get("pool") == "category" and monsters.part_in_pool(content, creature, spec))
    creature.mutations = {monsters.GRAFT + content.mutations[graft]["grants_slot"]: graft}
    view = mp.mutations_view(world, content, creature)
    assert [g["part"]["id"] for g in view["grafts"]] == [graft] and view["grafts"][0]["label"].startswith("Graft: ")
    assert all(s["empty"] for s in view["slots"]) or graft not in {s["part"]["id"] for s in view["slots"] if not s["empty"]}


def test_the_skills_window_lists_the_stages_skills_by_stage(played):
    world, content, person = played
    tree = session.tree_view(PLAYER)["tree"]
    assert tree["spine"] == [] and tree["branch"]["label"] == "Blue Slime skills"
    [cluster] = tree["branch"]["clusters"]
    assert cluster["open"] and "your stage" in cluster["label"].lower()
    assert [n["id"] for n in cluster["nodes"]] == [s["id"] for s in content.monsters["blue_slime"]["stages"][0]["skills"]]
    assert all(n["status"] == "learned" for n in cluster["nodes"])
    assert tree["progress"]["skills"] == person.skills


def test_the_skills_window_shows_the_next_stages_skills_locked_until_it_is_reached(content):
    world = build_world(content, "sk")
    person, _ = mp.make_monster(world, content, {"line": "marrow_brood"}, "p1-character-1", "capital", PLAYER)
    view = mp.skills_view(world, content, person)
    clusters = view["tree"]["branch"]["clusters"]
    assert len(clusters) == 2 and "next" in clusters[1]["label"].lower()
    assert all(n["status"] == "locked" and n["reason"].startswith("evolve to") for n in clusters[1]["nodes"])


# --- the menus ---------------------------------------------------------------------------------------------------------

def test_a_monsters_menu_holds_only_what_a_monster_can_do(played):
    world, content, person = played
    allowed = set(content.config["monsters"]["player"]["actions"])
    actions = {m["action"] for m in session.player_view(PLAYER)["menu"]}
    assert "rest_open" in actions
    assert {a for a in actions if a not in ("sleep_at_inn", "sleep_at_depths", "log_off")} <= allowed, "no guild, shop, craft or work"   # a monster below has one bed: the rest area's (L3)
    from worldgod.agents import player_menu
    assert {e["action"] for e in player_menu(world, content, person)} <= allowed


def test_a_humans_menu_is_still_the_whole_list():
    session.start(CONTENT_DIR, "monster-human-menu", "none")
    session._state["characters"].clear()
    session.create_character(PLAYER, {"name": "Tess", "classes": ["fighter"]}, starting_only=True)
    world, content = session.current()
    from worldgod.agents import player_menu
    from worldgod.monster_player import allowed_actions
    assert allowed_actions(content, world.npcs[session._state["characters"][PLAYER]]) is None
    assert len({e["action"] for e in player_menu(world, content, world.npcs[session._state["characters"][PLAYER]])}) > 10
    session._state["characters"].clear()


def test_a_monster_is_not_told_to_sign_on_with_the_guild(played):
    world, content, person = played
    goals = journal.goals(world, content, person, session.dungeon_options(PLAYER), [])
    assert [g["id"] for g in goals][:2] == ["floor", "warden"] and all("guild" not in g["text"].lower() for g in goals)   # the Depths' own goals (L3)


def test_every_screen_a_monster_keeps_reads_without_error(played):
    world, content, person = played
    for name in ("journal", "log", "pack", "equipment", "party", "people", "rest", "help", "saves", "species", "mutations"):
        assert isinstance(session.menu_view(name, PLAYER, {}), dict), name
    session.tree_view(PLAYER)
    session.dungeon_options(PLAYER)
    view = session.player_view(PLAYER)
    assert view["equipment"] == [] and view["numbers"]["hp"]["max"] > 0
    from worldgod import slots
    assert slots._kind(content, person) == "Blue Slime"


# --- the world leaves it alone -------------------------------------------------------------------------------------------

def test_the_world_never_evolves_or_renames_a_players_monster(content):
    world = build_world(content, "no-evolve")
    mine, _ = mp.make_monster(world, content, {"line": "serpent_line", "name": "Sable"}, "p1-character-1", "capital", PLAYER)
    mine.level, mine.biomass, mine.stage_cycle = 20, 50.0, -100
    cpu = monster_creation.build_monster(content, {"line": "serpent_line", "stage": 0})[1]
    cpu.level, cpu.biomass, cpu.stage_cycle = 20, 50.0, -100
    assert not monsters.unmet(content, mine, monsters.next_stage(content, mine), world.cycle), "it could evolve"
    monsters.evolve_monsters(world, content, world.cycle)
    assert mine.stage == "serpent_hatchling" and mine.name == "Sable"
    cpu_world = build_world(content, "no-evolve-cpu")
    cpu_world.npcs[cpu.id] = cpu
    cpu.region = "capital"
    monsters.evolve_monsters(cpu_world, content, cpu_world.cycle)
    assert cpu.stage != "serpent_hatchling", "a CPU monster still evolves when it is ready"
    monsters.grow_mutation(world, content, mine, world.cycle)
    assert mine.name == "Sable", "growing a part keeps the name its player gave"


def test_a_world_runs_on_with_a_monster_player_in_it(content):
    world = build_world(content, "runs-on")
    mine, _ = mp.make_monster(world, content, {"line": "cat_line", "name": "Mew"}, "p1-character-1", "capital", PLAYER)
    for _ in range(40):
        run_cycle(world, content, [])
    assert mine.id in world.npcs and mine.name == "Mew" and mine.stage == "kitten" and mine.monster_line == "cat_line"


# --- player combat drives a monster's actives ----------------------------------------------------------------------------

def test_player_combat_drives_a_monsters_signature_summon_and_phase(content):
    line = content.monsters["marrow_brood"]
    index = next(i for i, s in enumerate(line["stages"]) if s["id"] == "queens_guard")
    world, creature = monster_creation.build_monster(content, {"line": "marrow_brood", "stage": index, "specimen": True})
    creature.controlled_by = PLAYER
    seat = Seat()
    world.settings["seats"] = {PLAYER: seat}
    hero = combatant_of_person(world, creature)
    assert {"brood_swarm_sweep", "call_the_brood"} <= set(hero.abilities) and hero.phases
    foe = wild.combatant_of_stage(content, "marrow_brood", "queens_guard", "foe", "Foe", level=50)
    foe.hp = foe.max_hp = foe.max_hp * 3
    party, foes = [hero], [foe]
    controllers = seated_controllers(world, party, foes, can_flee=False)
    box = {}
    worker = threading.Thread(target=lambda: box.update(r=fight(content, random.Random(3), party, foes, can_flee=False, controllers=controllers)))
    worker.start()
    used, shown = [], []
    deadline = time.time() + 120
    while worker.is_alive() and time.time() < deadline:
        view = seat.view
        if view is not None:
            options = {a["id"]: a for a in view["abilities"]}
            shown.append(set(options))
            pick = next((a for a in ("call_the_brood", "brood_swarm_sweep") if a in options and options[a]["usable"]), None)
            if pick:
                used.append(pick)
                seat.act({"kind": "ability", "ability": pick, "target": (options[pick]["targets"] or [None])[0]})
            else:
                seat.act({"kind": "blow", "target": "foe"})
        time.sleep(0.002)
    worker.join(timeout=30)
    result = box["r"]
    assert shown and {"brood_swarm_sweep", "call_the_brood"} <= shown[0], "the seat is offered the stage's actives, the signature and the summon among them"
    assert used and used[0] == "call_the_brood"
    log = "\n".join(result.log)
    assert re.search(r"Drone answers .*Queen's Guard's call", log), "the summon's creatures came to the player's side"
    assert "shrieks, and the swarm quickens" in log, "the phase fired for the player's monster as for any"
    assert result.abilities_used[hero.key] >= 1


# --- the page's files ----------------------------------------------------------------------------------------------------

def _src(name):
    return (PAGE / name).read_text(encoding="utf-8")


def test_the_page_has_the_creation_tab_the_two_windows_and_their_scripts():
    html = _src("index.html")
    for needle in ('id="cKindMonster"', 'id="cMonsters"', 'id="win-species"', 'id="win-mutations"', '/play/screen_species.js', '/play/screen_mutations.js', 'data-human-only'):
        assert needle in html, needle
    assert "monster" in _src("screen_start.js") and "/api/player/create" in _src("screen_start.js")
    assert "win-species" in _src("shell.js") and "win-mutations" in _src("shell.js") and "MONSTER_RAIL" in _src("shell.js") and "HUMAN_RAIL" in _src("shell.js")
    assert "/api/player/species" in _src("screen_species.js") and "/api/player/mutations" in _src("screen_mutations.js")
    assert "words" in _src("screen_class_tree.js") and "tiers" in _src("screen_class_tree.js")


def test_the_species_and_mutation_routes_are_served(content):
    from worldgod import studio
    assert {"species", "mutations"} <= studio._menu_names()
