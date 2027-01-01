"""T50 (docs/LABOUR_PIPELINE.md, section 6): a new labourer's or noble's first goal is not the fighter's guild sign-on. A labourer's leads to their trade (the fields, the woods, the bench of their craft),
a faith noble's to the temple; a fighter's, and the other nobles' (who lead a party like anyone: nothing of a noble's own is in the game yet), stay the guild's."""
from pathlib import Path

import pytest

from worldgod import creation, locations, saves, session
from worldgod.agents import player_menu
from worldgod.content import build_world, load_content, validate_content
from worldgod.journal import first_step_problems

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"

# the venue (place kind) of the action each trade leads with, in the capital (which has every kind of place: a labourer starts there)
LABOUR = {"villager": ("farm_fields", "outskirts"), "farmer": ("farm_fields", "outskirts"), "hunter": ("hunt_game", "outskirts"), "blacksmith": ("workbench", "smithy"),
          "tailor": ("workbench", "workshop"), "healer": ("workbench", "infirmary"), "innkeeper": ("work", "inn")}
NOON = 120   # the shops are open (a day is 240 beats and the game begins at midnight)


@pytest.fixture(scope="module", autouse=True)
def _no_autosave():
    old = session.AUTOSAVE
    session.AUTOSAVE = False
    yield
    session.AUTOSAVE = old


def _new(cid, noon=False):
    session.start(CONTENT_DIR, "first-steps", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Tess", "classes": [cid]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    if noon:
        world.cycle = NOON
    return world, content, hero


def _creatable(content, *castes):
    return [c["id"] for c in creation.options(content)["classes"] if content.classes[c["id"]].get("caste") in castes]


def _goal():
    return session.player_view(PLAYER)["goal"]


def _at(world, hero, kind):
    site = "settlement:capital-capital"
    place = next(p for p in world.sites[site].places if world.places[p].kind == kind)
    locations.put(world, hero, site, place)


def test_every_labourer_class_on_the_create_screen_starts_with_their_trade():
    _, content, _ = _new("villager")
    classes = _creatable(content, "laborer")
    assert set(LABOUR) <= set(classes)
    for cid in classes:
        _, content, hero = _new(cid)
        goal = _goal()
        assert goal["id"] == f"trade:{LABOUR[cid][0]}", (cid, goal)
        assert "guild" not in goal["text"].lower() and goal["step"] is not None and goal["step"]["kind"] in ("move", "wait", "action")
        assert {g["id"] for g in session.journal_view(PLAYER)["goals"]} <= {goal["id"], "sell", "return"}   # no dungeon, potion or hunt for a worker


def test_the_first_step_leads_to_the_place_of_the_trade_and_the_action_can_be_taken_there():
    for cid, (action, venue) in LABOUR.items():
        world, content, hero = _new(cid, noon=True)
        step = _goal()["step"]
        assert step["kind"] == "move" and world.places[step["to"]["id"]].kind == venue, (cid, step)
        _at(world, hero, venue)
        goal = _goal()
        if action == "work":   # odd jobs wait for the employer to come in (the innkeeper's inn: the keeper arrives in the afternoon)
            assert goal["id"] == "trade:work" and goal["step"]["kind"] in ("action", "wait"), (cid, goal)
            continue
        assert goal["step"]["kind"] == "action" and goal["step"]["action"] == action, (cid, goal)
        entry = next(e for e in player_menu(world, content, hero, adventure=True) if e["action"] == action)
        assert entry["eligible"], (cid, entry["reason"])


def test_a_new_game_begins_at_night_so_the_first_step_is_a_walk_to_a_shut_place_that_opens_at_seven():
    """The page reads a shut walk as "Wait until 07:00" and marks its place on the map as the goal (shell.js, screen_placemap.js), as it does for any shut place."""
    world, _, _ = _new("farmer")
    step = _goal()["step"]
    assert step["kind"] == "move" and step["open"] is False and step["opens"] == 7
    assert world.places[step["to"]["id"]].kind == "outskirts"
    world2, _, _ = _new("blacksmith")
    step = _goal()["step"]
    assert step["kind"] == "move" and step["open"] is False and step["opens"] == 8 and world2.places[step["to"]["id"]].kind == "smithy"


def test_a_workers_haul_is_sold_before_working_again():
    world, content, hero = _new("farmer", noon=True)
    hero.inventory = {"grain": 4}
    assert _goal()["id"] == "sell"
    assert session.journal_view(PLAYER)["goals"][1]["id"] == "trade:farm_fields"


def test_every_faith_noble_prays_and_the_others_keep_the_guild():
    _, content, _ = _new("priest")
    for cid in _creatable(content, "noble"):
        _, content, hero = _new(cid)
        faith = content.classes[cid].get("family") == "faith"
        goal = _goal()
        assert goal["id"] == ("trade:pray" if faith else "sign_on"), (cid, goal)
        assert goal["step"] is not None


def test_a_faith_noble_who_has_prayed_today_goes_on_to_the_guild():
    world, content, hero = _new("priest", noon=True)
    _at(world, hero, "temple")
    assert _goal()["step"]["action"] == "pray"
    session.queue_action(PLAYER, "pray", None)
    for _ in range(8):   # (a skip stops when someone is met)
        session.skip(PLAYER, until={"beats": 30})
        if hero.prayed_count:
            break
    assert hero.prayed_count == 1
    assert _goal()["id"] in ("sign_on", "hear_of_a_dungeon")


def test_the_start_line_names_no_first_stop():
    _, content, _ = _new("farmer")
    assert "guild" not in next(r for r in content.help["first_hour"] if r["id"] == "begin")["text"].lower()


def test_a_fighters_first_goal_is_still_the_guild():
    _, _, _ = _new("fighter")
    assert _goal()["id"] == "sign_on"


def test_the_first_steps_are_checked_in_the_content():
    content = load_content(CONTENT_DIR)
    assert validate_content(content) == [] and first_step_problems(content) == []
    content.config["first_steps"]["laborer"]["farmer"] = [{"action": "no_such_action"}]
    content.config["first_steps"]["combat"] = {}
    content.config["first_steps"]["laborer"]["tailor"] = [{"action": "workbench", "at": "no_such_place"}]
    assert len(first_step_problems(content)) == 3


def test_an_older_save_gets_the_first_steps():
    now = load_content(CONTENT_DIR)
    world = build_world(load_content(CONTENT_DIR), "first-steps-save")
    world.content.config.pop("first_steps")
    saves._adopt_first_steps(world, now)
    for row in world.content.help["first_hour"]:
        if row["id"] == "begin":
            row["text"] = "Your story starts in town, with a little coin to your name. The guild hall is a fine first stop."
    saves._adopt_first_steps(world, now)
    assert world.content.config["first_steps"] == now.config["first_steps"]
    assert next(r for r in world.content.help["first_hour"] if r["id"] == "begin")["text"] == "Your story starts in town, with a little coin to your name."
    assert saves.FORMAT_VERSION >= 23 and 22 in saves.MIGRATIONS
