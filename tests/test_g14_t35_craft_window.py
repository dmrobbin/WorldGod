"""G14 T35: the Enhance and Enchant windows at the crafters (craft.py). The action is the existing `commission_enhance` / `commission_enchant` and runs with the same rules and numbers; the
window lists the character's gear (worn and in the pack, a piece the service cannot work on greyed with the reason), and for the piece chosen shows the cost, the chance, what a failure
leaves, the time and what the piece would become. Reading changes nothing; a refusal says why and changes nothing."""
import random
from pathlib import Path

import pytest

from test_g14_t31_trade import _snapshot, _stage
from test_sign_on_flow import PLAYER
from worldgod import agents, craft, equipment, gear, session, shop
from worldgod.rules import coin_of

PLAYER_DIR = Path(__file__).resolve().parents[1] / "src" / "worldgod" / "player"


def _spare(world, hero, category="dagger", material="iron", n=1):
    rng, out = random.Random(9), []
    for _ in range(n):
        piece = gear.forge(world, hero, category, material, rng)
        piece.owner, piece.stowed, piece.listed = hero.id, True, ""
        out.append(piece)
    return out


def _enchanter_stage():
    """A workshop with an enchanter in it, and a character who carries essence and coin."""
    world, content, hero = _stage("workshop", wealth=5000.0)
    staff = sorted((n for n in world.npcs.values() if n.workplace == hero.place and not n.controlled_by), key=lambda n: n.id)
    staff[0].cls = "enchanter"
    hero.inventory = {"brood_essence_F": 2.0, "brood_essence_C": 1.0}
    return world, content, hero, staff[0]


def _menu():
    return session.player_view(PLAYER)["menu"]


def _commission(action, target, choices):
    return session.interact(PLAYER, action, target, choices)


# --- the rows ---------------------------------------------------------------------------------------------------------------------------------------

def test_a_smithy_lists_one_improve_row_and_keeps_the_other_crafters_rows_unlisted():
    world, content, hero = _stage("smithy")
    rows = [e for e in _menu() if e["action"] == "commission_enhance"]
    assert len(rows) == 2, "both smiths stay on the menu (the engine's choices name one)"
    listed = [e for e in rows if not e.get("unlisted")]
    assert len(listed) == 1 and listed[0]["window"] == "enhance" and listed[0]["eligible"]
    assert all(e["window"] == "enhance" for e in rows)


def test_a_workshop_lists_one_enchant_row():
    world, content, hero, enchanter = _enchanter_stage()
    rows = [e for e in _menu() if e["action"] == "commission_enchant" and e["target"] is not None]
    assert [e["target"] for e in rows if not e.get("unlisted")] == [enchanter.id]


def test_the_engines_own_choice_without_a_piece_is_untouched():
    """A computer (and a caller that names no piece) still has the dearest piece worked on, as before: the window only adds a way to name one."""
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero, "longsword", "mythril")[0]
    owned = [g for g in gear.by_owner(world)[hero.id] if g.enhancement < gear.enhance_cap(content)]
    assert gear.commission_item(world, hero) is max(owned, key=lambda g: (gear.value(world, g), g.id)) and gear.commission_item(world, hero) is spare
    assert craft.SERVICES == {"commission_enhance": "enhance", "commission_enchant": "enchant"}


# --- the improve window -----------------------------------------------------------------------------------------------------------------------------

def test_the_view_lists_worn_and_pack_pieces_and_greys_what_the_service_cannot_improve():
    world, content, hero = _stage("smithy")
    spare, maxed, away = _spare(world, hero, n=3)
    maxed.enhancement = gear.enhance_cap(content)
    away.custody = "someone"
    view = craft.view(world, content, hero, "commission_enhance", None)
    rows = {p["id"]: p for p in view["pieces"]}
    assert view["service"] == "enhance" and not view["refusal"] and view["title"] == "Improve gear"
    assert rows[spare.id]["worn"] is False and rows[spare.id]["reason"] == "" and rows[spare.id]["to"] == 1
    assert all(p["worn"] for p in view["pieces"] if p["id"] in {g.id for g in gear.worn_items(world, hero.id)})
    assert rows[maxed.id]["reason"].startswith("already at +9")
    assert away.id not in rows, "a piece with a crafter is not in your hands"
    assert [p["worn"] for p in view["pieces"]] == sorted((p["worn"] for p in view["pieces"]), reverse=True), "worn pieces first"


def test_a_piece_shows_the_engines_cost_chance_and_both_crafters_numbers():
    world, content, hero = _stage("smithy")
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    view = craft.view(world, content, hero, "commission_enhance", None)
    first = world.npcs[view["target"]]
    row = next(p for p in view["pieces"] if p["id"] == sword.id)
    assert row["cost"] == pytest.approx(gear.enhance_cost(content, 0, world, first)) and row["chance"] == pytest.approx(gear.enhance_chance(content, 0, world, first))
    d = craft.detail(world, content, hero, "commission_enhance", view["target"], sword.id)
    assert d["cost"] == {"coin": pytest.approx(row["cost"]), "essence": None} and d["chance"] == pytest.approx(row["chance"]) and (d["from"], d["to"]) == (0, 1)
    assert {c["id"] for c in d["crafters"]} == {c["id"] for c in view["crafters"]}
    for c in d["crafters"]:
        assert c["cost"] == pytest.approx(gear.enhance_cost(content, 0, world, world.npcs[c["id"]]))
        assert c["chance"] == pytest.approx(gear.enhance_chance(content, 0, world, world.npcs[c["id"]]))
    assert d["time"]["beats"] == content.config["gear"]["enhancement"]["turnaround_beats"] and "unchanged" in d["failure"] and not d["refusal"]


def test_a_worn_piece_shows_the_characters_numbers_before_and_after_and_a_pack_piece_shows_it_as_worn():
    world, content, hero = _stage("smithy")
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    spare = _spare(world, hero, "longsword")[0]
    worn = craft.detail(world, content, hero, "commission_enhance", None, sword.id)["compare"]
    attack = next(r for r in worn["changes"] if r["stat"] == "attack")
    assert worn["worn"] and attack["delta"] > 0 and attack["better"] and attack["new"] > attack["now"]
    assert worn["bonus_after"]["amount"] > worn["bonus_now"]["amount"]
    packed = craft.detail(world, content, hero, "commission_enhance", None, spare.id)["compare"]
    assert not packed["worn"] and packed["slot_label"] == "Right hand" and next(r for r in packed["changes"] if r["stat"] == "attack")["delta"] > 0


def test_reading_the_window_changes_nothing():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    before = _snapshot(world, hero)
    gear_before = {g.id: (g.enhancement, g.stowed, g.custody, g.owner) for g in world.gear.values()}
    view = craft.view(world, content, hero, "commission_enhance", None)
    for p in view["pieces"]:
        craft.detail(world, content, hero, "commission_enhance", None, p["id"])
    assert _snapshot(world, hero) == before and {g.id: (g.enhancement, g.stowed, g.custody, g.owner) for g in world.gear.values()} == gear_before and spare.owner == hero.id


def test_leaving_a_piece_runs_the_existing_action_and_the_piece_goes_to_the_crafter():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    view = craft.view(world, content, hero, "commission_enhance", None)
    coin = coin_of(world, hero)
    text = " ".join(e["text"] for e in _commission("commission_enhance", view["target"], {"piece": spare.id})["events"])
    assert spare.custody == view["target"] and spare.job == "enhance" and not spare.ready
    assert coin_of(world, hero) == pytest.approx(coin), "nothing is paid until the work is done"
    assert "commissioned" in text
    assert spare.id not in {p["id"] for p in craft.view(world, content, hero, "commission_enhance", None)["pieces"]}


def test_either_crafter_can_be_chosen_and_the_other_row_is_still_good_for_the_engine():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    view = craft.view(world, content, hero, "commission_enhance", None)
    other = next(c["id"] for c in view["crafters"] if c["id"] != view["target"])
    _commission("commission_enhance", other, {"piece": spare.id})
    assert spare.custody == other


def test_a_purse_too_thin_is_refused_in_the_window_with_the_engines_words_and_nothing_changes():
    world, content, hero = _stage("smithy", wealth=10.0)
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    d = craft.detail(world, content, hero, "commission_enhance", None, sword.id)
    assert d["refusal"] == "cannot afford the attempt" and d["short"] == pytest.approx(d["cost"]["coin"] - 10.0)
    before = _snapshot(world, hero)
    with pytest.raises(ValueError, match="cannot afford the attempt"):
        _commission("commission_enhance", d["crafter"]["id"], {"piece": sword.id})
    assert _snapshot(world, hero) == before and sword.custody is None


def test_a_piece_at_the_limit_is_refused_by_the_window_and_the_engine():
    world, content, hero = _stage("smithy")
    spare = _spare(world, hero)[0]
    spare.enhancement = gear.enhance_cap(content)
    d = craft.detail(world, content, hero, "commission_enhance", None, spare.id)
    assert d["reason"].startswith("already at +9") and "cost" not in d
    with pytest.raises(ValueError):
        _commission("commission_enhance", craft.view(world, content, hero, "commission_enhance", None)["target"], {"piece": spare.id})
    assert spare.custody is None


def test_the_window_refuses_what_is_not_the_characters_or_not_a_crafter():
    world, content, hero = _stage("smithy")
    stranger = next(g for g in world.gear.values() if g.owner not in (None, hero.id))
    with pytest.raises(ValueError):
        craft.detail(world, content, hero, "commission_enhance", None, stranger.id)
    with pytest.raises(ValueError):
        craft.view(world, content, hero, "buy_gear", None)
    assert craft.view(world, content, hero, "commission_enhance", "nobody")["refusal"] == "they are not here"


# --- the enchant window -----------------------------------------------------------------------------------------------------------------------------

def test_an_enchant_piece_lists_its_options_with_the_engines_chance_and_cost():
    world, content, hero, enchanter = _enchanter_stage()
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    view = craft.view(world, content, hero, "commission_enchant", None)
    assert view["service"] == "enchant" and [e["grade"] for e in view["essences"]] == ["F", "C"] and view["title"] == "Enchant gear"
    d = craft.detail(world, content, hero, "commission_enchant", enchanter.id, sword.id)
    assert {o["id"] for o in d["options"]} == set(gear.enchant_options_for(content, sword))
    for o in d["options"]:
        assert o["cost"] == pytest.approx(gear.enchant_cost(content, o["id"])) and o["chance"] == pytest.approx(gear.enchant_success(content, o["id"]))
        assert o["lines"] and o["description"]
    assert d["grade"] == "C", "the best grade carried is the engine's own default"
    assert d["cost"]["essence"] == {"grade": "C", "count": 1} and "lose the essence" in d["failure"] and not d["refusal"]
    assert d["compare"]["slot_label"] == "Right hand"


def test_the_essence_grade_and_option_chosen_change_the_terms_and_the_lines():
    world, content, hero, enchanter = _enchanter_stage()
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    weak = craft.detail(world, content, hero, "commission_enchant", enchanter.id, sword.id, "hardened", "F")
    strong = craft.detail(world, content, hero, "commission_enchant", enchanter.id, sword.id, "hardened", "C")
    assert (weak["option"], weak["grade"], strong["grade"]) == ("hardened", "F", "C")
    assert weak["lines"] != strong["lines"]
    atk = lambda d: next((r["delta"] for r in d["compare"]["changes"] if r["stat"] == "attack"), 0)
    assert atk(strong) > atk(weak) > 0, "an attack enchantment shows in the character's numbers, stronger with a better essence"
    assert weak["cost"]["coin"] == pytest.approx(gear.enchant_cost(content, "hardened"))


def test_leaving_a_piece_to_be_enchanted_keeps_the_choices_with_it():
    world, content, hero, enchanter = _enchanter_stage()
    spare = _spare(world, hero, "longsword")[0]
    d = craft.detail(world, content, hero, "commission_enchant", enchanter.id, spare.id, "keen", "F")
    assert not d["refusal"]
    _commission("commission_enchant", enchanter.id, {"piece": spare.id, "option": "keen", "essence": "F"})
    assert spare.custody == enchanter.id and spare.job == "enchant" and spare.wish == {"option": "keen", "essence": "F"}


def test_without_essence_the_window_says_so_and_the_engine_refuses():
    world, content, hero, enchanter = _enchanter_stage()
    hero.inventory = {}
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    d = craft.detail(world, content, hero, "commission_enchant", enchanter.id, sword.id)
    assert d["refusal"] == "you carry no brood essence to imbue it with" and d["has_essence"] is False and d["grade"] == "F"
    before = _snapshot(world, hero)
    with pytest.raises(ValueError, match="no brood essence"):
        _commission("commission_enchant", enchanter.id, {"piece": sword.id, "option": "keen", "essence": "F"})
    assert _snapshot(world, hero) == before


def test_the_engine_refuses_a_player_in_the_second_person_and_a_computer_in_the_third():
    """T36: a player reads the refusal ("you carry no brood essence..."); a computer's reason, which reaches the decision logs, keeps "they"."""
    from worldgod.rules import requirements_met
    world, content, hero, enchanter = _enchanter_stage()
    hero.inventory = {}
    action = content.actions["commission_enchant"]
    assert hero.controlled_by
    assert requirements_met(action, hero, world, enchanter.id) == "you carry no brood essence to imbue it with"
    for piece in list(gear.by_owner(world).get(hero.id, ())):
        piece.owner = None
    assert requirements_met(action, hero, world, enchanter.id) == "you have no gear to be enchanted"
    world2, content2, hero2 = _stage("smithy")
    for piece in list(gear.by_owner(world2).get(hero2.id, ())):
        piece.owner = None
    smith = next(n for n in world2.npcs.values() if n.archetype == "blacksmith" and n.workplace == hero2.place)
    assert requirements_met(content2.actions["commission_enhance"], hero2, world2, smith.id) == "you have no gear to be enhanced"
    cpu = next(n for n in world.npcs.values() if not n.controlled_by and n.id != enchanter.id)
    assert requirements_met(action, cpu, world, enchanter.id).startswith("they ")


def test_an_enchanted_piece_and_one_nothing_suits_are_greyed():
    world, content, hero, enchanter = _enchanter_stage()
    done, _ = _spare(world, hero, "longsword", n=2)
    done.enchantment, done.enchant_name = "keen", "Keen"
    rows = {p["id"]: p for p in craft.view(world, content, hero, "commission_enchant", None)["pieces"]}
    assert rows[done.id]["reason"] == "already enchanted (Keen): one enchantment to a piece"
    assert not any(not p["reason"] and p.get("options", 0) == 0 for p in rows.values())


def test_a_crafters_skills_change_the_enchantment_chance_the_window_shows(monkeypatch):
    world, content, hero, enchanter = _enchanter_stage()
    sword = next(g for g in gear.worn_items(world, hero.id) if g.slot == "right_hand")
    from worldgod import skills
    real = skills.passive_total
    monkeypatch.setattr(skills, "passive_total", lambda w, p, key: 0.1 if (key == "enchant_success" and p.id == enchanter.id) else real(w, p, key))
    d = craft.detail(world, content, hero, "commission_enchant", enchanter.id, sword.id, "keen", "F")
    assert d["chance"] == pytest.approx(min(1.0, gear.enchant_success(content, "keen") + 0.1))


# --- the page ---------------------------------------------------------------------------------------------------------------------------------------

def test_the_page_wiring_and_the_windows_classes_exist():
    html = (PLAYER_DIR / "index.html").read_text(encoding="utf-8")
    shell = (PLAYER_DIR / "shell.js").read_text(encoding="utf-8")
    css = (PLAYER_DIR / "player.css").read_text(encoding="utf-8")
    js = (PLAYER_DIR / "screen_craft.js").read_text(encoding="utf-8")
    assert 'id="win-craft"' in html and "screen_craft.js" in html and shell.count("win-craft") == 2
    assert "WG.openCraft(entry" in (PLAYER_DIR / "screen_class.js").read_text(encoding="utf-8")
    for cls in ("cw-row", "cw-name", "cw-terms", "cw-compare", "cw-picks", "cw-select"):
        assert f".{cls}" in css and cls in js
