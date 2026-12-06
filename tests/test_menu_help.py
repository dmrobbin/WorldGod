"""M7 of docs/MENUS_G7.md: the Help window and the help line on every action a player can choose."""
import pytest

from test_sign_on_flow import CONTENT_DIR, PLAYER, _fresh
from worldgod import creation, help as helpwords, session
from worldgod.agents import player_menu


@pytest.fixture
def hero_world():
    world, content, hero = _fresh()
    yield world, content, hero
    session._state["characters"].clear()


def test_every_action_a_player_can_choose_says_what_it_does(hero_world):
    """Every class's adventure menu, plus the services and counters a character may use anywhere, resolves to a real sentence."""
    world, content, hero = hero_world
    seen: set = set()
    for option in creation.options(content)["classes"]:
        session._state["characters"].clear()
        made = session.create_character(PLAYER, {"name": "Tess", "classes": [option["id"]]})
        for entry in player_menu(world, content, world.npcs[made["id"]], adventure=True):
            seen.add(entry["action"])
            assert entry.get("help"), f"{entry['action']} has no help line (class {option['id']})"
    from worldgod.agents import available_actions
    session._state["characters"].clear()
    made = session.create_character(PLAYER, {"name": "Tess", "classes": [creation.options(content)["classes"][0]["id"]]})
    extras = [a for a in available_actions(world.npcs[made["id"]], world, content) if content.actions[a].get("group", "other") in ("service", "pack", "work", "craft")]
    for action in set(extras) | seen:
        text = helpwords.line(content, action)
        assert text.endswith("."), f"{action}: {text!r}"
        assert "{" not in text, f"{action} left a placeholder in: {text!r}"


def test_the_sleep_rows_and_log_off_carry_help(hero_world):
    world, content, hero = hero_world
    rows = {e["action"]: e for e in session.player_view(PLAYER)["menu"] if e.get("intent")}
    assert {"sleep_at_inn", "log_off"} <= set(rows) and all(r["help"] for r in rows.values())


def test_the_glossary_is_searchable_linked_and_filled_from_the_config(hero_world):
    world, content, hero = hero_world
    view = session.menu_view("help", PLAYER, {})
    assert view["count"] == view["total"] >= 40 and view["keys"] and view["howto"] and not view["empty"]
    first = view["terms"][0]
    assert first["id"] == "rank" and str(content.config["ranks"]["clears_to_promote"]) in first["text"] and "{" not in first["text"]
    assert all(s["label"] for t in view["terms"] for s in t["see"])                       # every cross-reference leads to a term
    found = session.menu_view("help", PLAYER, {"q": "PARTY"})
    assert found["count"] and all("party" in (t["label"] + t["text"]).lower() for t in found["terms"])
    esc = session.menu_view("help", PLAYER, {"q": "esc"})
    assert [k["keys"] for k in esc["keys"]] == ["Esc"] and "undo" not in esc["keys"][0]["does"] and esc["howto"] == []
    assert [h["id"] for h in session.menu_view("help", PLAYER, {"q": "sell"})["howto"]] == ["sell_loot"]
    assert session.menu_view("help", PLAYER, {"term": "mana"})["term"]["label"] == "Mana"
    nothing = session.menu_view("help", PLAYER, {"q": "zzzzqq"})
    assert nothing["terms"] == [] and nothing["total"] == view["total"] and "Nothing in the glossary" in nothing["empty"] and nothing["keys"] == [] and nothing["howto"] == []
    with pytest.raises(ValueError):
        session.menu_view("help", PLAYER, {"term": "no_such_term"})


def test_the_content_check_catches_bad_help():
    from worldgod.content import load_content
    content = load_content(CONTENT_DIR)
    assert helpwords.help_problems(content) == []
    content.help["terms"].append({"id": "x", "label": "X", "text": "Needs {nothing_known}.", "see": ["missing"]})
    problems = helpwords.help_problems(content)
    assert any("missing" in p for p in problems) and any("nothing_known" in p for p in problems)
    content.help["terms"].pop()
    content.actions["sign_on_guild"].pop("help")
    assert any("sign_on_guild" in p for p in helpwords.help_problems(content))
