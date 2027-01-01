"""The dark wolves (docs/TODO.md, "New monster family: Dark wolves"): a beast line of cub, pup and adult that branches into a STR warrior line (chieftain, king: the
pack leaders) and an INT shadow line of full casters, met in the wild, the Depths and the Proving Halls, and open to a player as a starting line."""
from pathlib import Path

import pytest

from worldgod import monster_player, monsters, wild
from worldgod.content import load_content

ROOT = Path(__file__).resolve().parents[1]
LINES = ("dark_wolf", "dark_wolf_warrior", "dark_wolf_shadow")


@pytest.fixture(scope="module")
def content():
    return load_content(ROOT / "content")


def stage(content, line, sid):
    return next(s for s in content.monsters[line]["stages"] if s["id"] == sid)


def grades(content, line, sid):
    rates = content.config["character"]["grade_rate"]
    g = monsters.growth_class(content, content.classes["brood_spawn"], line, sid)["grades"]
    return {k: (rates[v] if isinstance(v, str) else v) for k, v in g.items()}


def test_the_three_lines_run_cub_to_adult_then_split_into_warriors_and_shadows(content):
    assert [s["id"] for s in content.monsters["dark_wolf"]["stages"]] == ["dark_wolf_cub", "dark_wolf_pup", "dark_wolf"]
    assert [s["id"] for s in content.monsters["dark_wolf_warrior"]["stages"]] == ["wolf_warrior", "wolf_chieftain", "wolf_king"]
    assert [s["id"] for s in content.monsters["dark_wolf_shadow"]["stages"]] == ["shadow_wolf", "night_paw", "umbral_wolf"]
    assert stage(content, "dark_wolf", "dark_wolf")["branches"] == ["dark_wolf_warrior/wolf_warrior", "dark_wolf_shadow/shadow_wolf"]
    ratings = [s["rating"] for line in LINES for s in content.monsters[line]["stages"]]
    assert ratings == ["F", "E", "D", "C", "B", "A", "C", "B", "A"]
    assert all(content.monsters[line]["family"] == "wolf" and not content.monsters[line].get("side") for line in LINES)   # a beast stands on neither side
    assert monsters.problems(content.monsters, content) == []


def test_a_player_can_begin_as_a_cub(content):
    assert "dark_wolf" in monster_player.starting_lines(content)
    # no rebirth: a line's rebirth returns to the first stage of the line the creature is on, so a flagged branch would send a wolf king back to a
    # wolf warrior, and a flagged dark_wolf would let the adult (the top of its own line) prestige before it branches. The ape family has none for the same reason.
    assert not any(content.monsters[line].get("rebirth") for line in LINES)


def test_the_shadows_grow_as_casters_and_the_warriors_as_fighters(content):
    warrior, shadow = grades(content, "dark_wolf_warrior", "wolf_warrior"), grades(content, "dark_wolf_shadow", "shadow_wolf")
    assert shadow["INT"] > warrior["INT"] * 3   # elemental growth (INT A) against a beast's (INT F)
    assert warrior["STR"] > shadow["STR"]
    assert monsters.categories_of(content, "dark_wolf_shadow", "shadow_wolf") == ["elemental", "beast"]
    assert content.monsters["dark_wolf_shadow"]["slots"] == content.config["monsters"]["categories"]["beast"]["slots"]   # a wolf's body, not an elemental's


def test_warriors_fight_at_the_front_and_shadows_cast_from_the_back(content):
    for line, row in (("dark_wolf", "front"), ("dark_wolf_warrior", "front"), ("dark_wolf_shadow", "back")):
        for st in content.monsters[line]["stages"]:
            assert monsters.stage_row(content, content.monsters[line], st) == row, st["id"]
    umbral = wild._build_template(content, "dark_wolf_shadow", 2, 50)
    hits = [content.abilities[a] for a in umbral.abilities if content.abilities[a]["kind"] == "damage"]
    assert hits and all(a["stat"] == "INT" for a in hits)


def test_the_pack_leaders_call_wolves_of_real_stages(content):
    for aid, line, sid in (("pack_call", "dark_wolf", "dark_wolf"), ("warband_call", "dark_wolf_warrior", "wolf_warrior")):
        summon = content.abilities[aid]["summon"]
        assert (summon["line"], summon["stage"]) == (line, sid) and summon["count"] == 2
        assert stage(content, line, sid)
    king = wild._build_template(content, "dark_wolf_warrior", 2, 50)
    assert "warband_call" in king.abilities and "pack_call" not in king.abilities   # the king's call replaces the chieftain's
    assert "kings_command" in king.abilities and "chieftains_howl" not in king.abilities


def test_every_wolf_is_met_in_the_wild_in_its_band(content):
    wolves = {k: e for k, e in content.wild.items() if e["line"] in LINES}
    assert {k: e["band"] for k, e in wolves.items()} == {
        "dark_wolf_cub": "near", "dark_wolf_pup": "near", "dark_wolf": "mid", "wolf_warrior": "mid", "shadow_wolf": "mid",
        "wolf_chieftain": "far", "night_paw": "far", "wolf_king": "far", "umbral_wolf": "far"}
    for kind, entry in wolves.items():
        line, index, st = wild.stage_spec(content, kind)
        assert st["rating"] == entry["rating"] and entry["drops"]


def test_wolves_live_in_the_depths_and_the_proving_halls(content):
    themes = content.dungeons["labyrinth_themes"]
    assert "dark_wolf/dark_wolf_cub" in themes["depths_f_den"]["room_monsters"]
    assert "dark_wolf/dark_wolf_pup" in themes["depths_e_troop"]["room_monsters"]
    assert "dark_wolf/dark_wolf" in themes["depths_d_stalk"]["room_monsters"]
    for tid, rank, boss in (("depths_c_wolfrun", "C", "wolf_warrior"), ("halls_b_pack", "B", "wolf_chieftain"), ("halls_a_den", "A", "wolf_king")):
        theme = themes[tid]
        assert theme["rank"] == rank and theme["boss"]["stage"] == boss
        for ref in theme["room_monsters"] + [f"{theme['boss']['line']}/{theme['boss']['stage']}"]:
            line, sid = ref.split("/")
            assert stage(content, line, sid)["rating"] == rank, ref


def test_the_two_apex_wolves_have_parts_of_their_own(content):
    own = {}
    for pid, part in content.mutations.items():
        if part.get("pool") == "exclusive" and part.get("family") == "wolf":
            own.setdefault(part["exclusive"], []).append(part["slot"])
    assert own == {"dark_wolf/dark_wolf": ["head", "torso"], "dark_wolf_warrior/wolf_king": ["torso", "head"], "dark_wolf_shadow/umbral_wolf": ["head", "torso"],
                   "dark_wolf_warrior/wolf_chieftain": ["torso", "tail"], "dark_wolf_shadow/night_paw": ["torso", "head"]}   # (T55: every B and A stage has specials)
