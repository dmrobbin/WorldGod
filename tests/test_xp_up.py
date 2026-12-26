"""XP-up (docs/LABYRINTHS.md 4e, docs/MONSTERS_G12.md 3.8): a kill pays more when the foe is above the player's own level (config xp.punch_up), and a line creature's
line is shown beside its stage name. Players only; each member of a party is compared by themselves, after the pool is divided."""
import copy
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_depths as td   # noqa: E402  (the scripted seat and the easy floors)

from worldgod import combat, depths, session, wild, xp_rules   # noqa: E402
from worldgod.character import initialise, xp_cost   # noqa: E402
from worldgod.content import build_world, load_content, validate_content   # noqa: E402
from worldgod.model import NPC   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"


@pytest.fixture(scope="module")
def base():
    return load_content(CONTENT_DIR)


@pytest.fixture
def content(base):
    return copy.deepcopy(base)


def person(world, content, level, player=True, name=None):
    p = NPC(id=name or f"xp-{level}-{'p' if player else 'c'}", name="x", faction=None, region="capital", archetype="villager", protected=False, cls="swordsman", order_affinity=50.0)
    initialise(p, content.classes["swordsman"], world, content, start_level=level)
    if player:
        p.controlled_by = "somebody"
    world.npcs[p.id] = p
    return p


# --- the multiplier ----------------------------------------------------------------------------------------------------------------------

def test_the_rule_ships_on_for_players_with_a_tenth_a_level_and_a_cap_of_two(base):
    cfg = base.config["xp"]["punch_up"]
    assert cfg == {"enabled": True, "per_level": 0.10, "max": 2.0, "players_only": True, "biomass": True}
    assert validate_content(base) == []


@pytest.mark.parametrize("above,mult", [(0, 1.0), (3, 1.3), (6, 1.6), (10, 2.0), (15, 2.0)])
def test_the_multiplier_by_levels_above(content, above, mult):
    world = build_world(content, "xp-up")
    p = person(world, content, 5)
    assert xp_rules.punch_up_mult(content, p, 5 + above) == pytest.approx(mult)   # capped at x2.0 from ten levels up


def test_no_bonus_at_or_below_the_players_level(content):
    world = build_world(content, "xp-up")
    p = person(world, content, 8)
    for foe in (8, 7, 1, 0):
        assert xp_rules.punch_up_mult(content, p, foe) == 1.0
    assert xp_rules.punch_up_mult(content, p, 9) == pytest.approx(1.1)


def test_a_cpu_person_gets_nothing_and_the_switches_work(content):
    world = build_world(content, "xp-up")
    cpu, human = person(world, content, 5, player=False), person(world, content, 5)
    assert xp_rules.punch_up_mult(content, cpu, 12) == 1.0 and xp_rules.punch_up_mult(content, human, 12) == pytest.approx(1.7)
    content.config["xp"]["punch_up"]["players_only"] = False
    assert xp_rules.punch_up_mult(content, cpu, 12) == pytest.approx(1.7)
    content.config["xp"]["punch_up"]["enabled"] = False
    assert xp_rules.punch_up_mult(content, human, 12) == 1.0 and xp_rules.punch_up_biomass(content, human, 12) == 1.0


def test_the_biomass_follows_its_own_switch(content):
    world = build_world(content, "xp-up")
    p = person(world, content, 5)
    assert xp_rules.punch_up_biomass(content, p, 8) == pytest.approx(1.3)
    content.config["xp"]["punch_up"]["biomass"] = False
    assert xp_rules.punch_up_biomass(content, p, 8) == 1.0 and xp_rules.punch_up_mult(content, p, 8) == pytest.approx(1.3)


def test_the_display_string():
    assert xp_rules.punch_up_text(1.3) == "\u00d71.3 for beating a stronger foe"
    assert xp_rules.punch_up_text(2.0) == "\u00d72 for beating a stronger foe"
    assert xp_rules.punch_up_text(1.25) == "\u00d71.25 for beating a stronger foe"
    assert xp_rules.punch_up_text(1.0) == "" and xp_rules.punch_up_text(0.5) == ""


# --- a hunt: each member's own share, after the division ----------------------------------------------------------------------------------

def rep_at(content, level):
    kind = next(k for k, v in sorted(content.wild.items()) if v["rating"] == "F")
    line, index, st = wild.stage_spec(content, kind)
    return {"kind": kind, "line": line, "stage": st["id"], "name": kind, "label": kind, "rating": st.get("rating") or content.wild[kind]["rating"], "level": level, "pace": 1.0,
            "surprise": False}


def test_a_hunt_pays_each_member_by_their_own_level_after_the_split(content):
    world = build_world(content, "xp-up")
    low, high, cpu = person(world, content, 3), person(world, content, 8), person(world, content, 3, player=False)
    rep = rep_at(content, 10)
    plain = {p.id: wild.fight_xp_parts(content, p, [rep], 1.0)[1] for p in (low, high, cpu)}
    for p, mult in ((low, 1.7), (high, 1.2), (cpu, 1.0)):
        total, base = wild.fight_xp_parts(content, p, [rep], 1.0)
        assert total == pytest.approx(base * mult) and base == pytest.approx(plain[p.id])
        assert wild.fight_xp(content, p, [rep], 1.0) == pytest.approx(total)
        assert total / 3 == pytest.approx(base * mult / 3)   # the split (n of them) is done by the caller, and the bonus rides on each share
    content.config["xp"]["punch_up"]["enabled"] = False
    assert wild.fight_xp_parts(content, low, [rep], 1.0)[0] == pytest.approx(plain[low.id])


def test_each_foe_of_a_group_counts_at_its_own_level(content):
    world = build_world(content, "xp-up")
    p = person(world, content, 5)
    a, b = rep_at(content, 9), rep_at(content, 4)
    total, base = wild.fight_xp_parts(content, p, [a, b], 0.5)
    ka, kb = wild.kill_xp(content, p, a), wild.kill_xp(content, p, b)
    assert base == pytest.approx((ka + kb) * 0.5) and total == pytest.approx((ka * 1.4 + kb * 1.0) * 0.5)   # 4 levels above pays x1.4; a foe below pays x1


def test_with_the_tier_rule_on_the_cap_holds_and_the_bonus_rides_on_what_it_leaves(content):
    content.config["xp"]["tier_rule"]["enabled"] = True
    world = build_world(content, "xp-up")
    p = person(world, content, 12)
    far = next(k for k, v in content.wild.items() if v["rating"] == "A")
    line, index, st = wild.stage_spec(content, far)
    rep = {"kind": far, "line": line, "stage": st["id"], "name": far, "label": far, "rating": "A", "level": 17, "pace": 1.0, "surprise": False}
    total, base = wild.fight_xp_parts(content, p, [rep] * 3, 1.0)
    assert base == pytest.approx(xp_cost(12, content.config["character"]))            # three foes, still one level
    assert total == pytest.approx(base * 1.5)                                          # five levels above: x1.5, on top of the cap
    cpu = person(world, content, 12, player=False)
    assert wild.fight_xp_parts(content, cpu, [rep] * 3, 1.0)[0] == pytest.approx(base)


# --- a dungeon run: a mixed party, each member by themselves -------------------------------------------------------------------------------

def _party_run(content, levels, players):
    from test_ranks_and_xp import combat_people
    from worldgod import dungeon_ops, expedition
    world = build_world(content, "xp-up-run")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "xp", created=0)
    ids = combat_people(world, content, len(levels), level=20, rank="E")
    for pid, level, is_player in zip(ids, levels, players):
        initialise(world.npcs[pid], content.classes[world.npcs[pid].cls], world, content, level)
        world.npcs[pid].rank = "E"
        world.npcs[pid].controlled_by = "somebody" if is_player else ""
    party = expedition.form_party(world, content, ids)
    return ids, expedition.run(world, content, dungeon, party, random.Random(1), cycle=1)


def test_a_mixed_party_is_compared_member_by_member_after_the_split(content, monkeypatch):
    monkeypatch.setitem(wild.RATING_LEVEL, "E", 30)   # a rank E dungeon's foes are shown at level 30 here, so there are levels to punch up through
    levels, players = [22, 28, 22], [True, True, False]
    off = copy.deepcopy(content)
    off.config["xp"]["punch_up"]["enabled"] = False
    ids, plain = _party_run(off, levels, players)
    ids2, paid = _party_run(copy.deepcopy(content), levels, players)
    assert ids == ids2 and plain["xp"] > 0 and paid["xp"] > plain["xp"]
    low, high, cpu = ids
    assert paid["xp_by"][low] == pytest.approx(plain["xp_by"][low] * 1.8, rel=1e-3)        # eight levels above, a player: x1.8 on their own share
    assert paid["xp_by"][high] == pytest.approx(plain["xp_by"][high] * 1.2, rel=1e-3)      # two levels above: x1.2
    assert paid["xp_by"][cpu] == pytest.approx(plain["xp_by"][cpu])                        # a CPU member of the same party gets nothing extra
    assert paid["xp_bonus"][low] == pytest.approx(paid["xp_by"][low] - plain["xp_by"][low], abs=0.02)
    assert cpu not in paid["xp_bonus"]
    from worldgod import runsummary
    world = build_world(content, "xp-up-run")
    # the run card says it, in the description voice, beside the experience
    summary = runsummary.summary(world, content, person(world, content, 22, name=low), paid)
    assert summary["xp_bonus_text"] == "\u00d71.8 for beating a stronger foe" and "\u00d71.8 for beating a stronger foe" in " ".join(summary["lines"])


# --- the Depths: a floor, a hunt and the bio-mass --------------------------------------------------------------------------------------

def _depths_world(seed="xp-up-depths", rule=True, foe_level=4, level=3):
    session.start(CONTENT_DIR, seed, "none")
    session._state["characters"].clear()
    world, content = session.current()
    content.config["xp"]["punch_up"]["enabled"] = rule
    session.create_character(PLAYER, {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
    p = world.npcs[session._state["characters"][PLAYER]]
    td.easy(content)
    content.config["depths"]["floors"]["F"]["foe_level"] = foe_level
    depths._FLOORS.clear()
    p.level = level
    return world, content, p


@pytest.fixture(autouse=True)
def _clean():
    yield
    session._state["characters"].clear()


def test_a_floor_pays_experience_and_bio_mass_with_the_bonus_for_a_foe_above(base):
    out = {}
    for rule in (False, True):
        world, content, p = _depths_world(rule=rule, foe_level=4, level=3)
        xp0, bio0 = p.xp, p.biomass
        td.go("floor")
        record = world.expeditions[-1]
        out[rule] = (record["xp_by"][p.id], p.biomass - bio0, record.get("xp_bonus", {}).get(p.id, 0.0), len(record["kills"]))
    (xp_off, bio_off, extra_off, kills), (xp_on, bio_on, extra_on, kills_on) = out[False], out[True]
    assert kills == kills_on and kills >= 3 and extra_off == 0.0
    assert xp_on == pytest.approx(xp_off * 1.1, rel=1e-3)                  # a foe one level above: x1.1
    assert bio_on == pytest.approx(bio_off * 1.1) and bio_off == pytest.approx(0.5 * kills)
    assert extra_on == pytest.approx(xp_on - xp_off, abs=0.02)
    world, content, p = _depths_world(rule=True, foe_level=4, level=3)
    td.go("floor")
    summary = session.player_view(PLAYER)   # the page's run card reads the summary built from the same record
    from worldgod import runsummary
    s = runsummary.summary(world, content, p, world.expeditions[-1])
    assert s["xp_bonus_text"] == "\u00d71.1 for beating a stronger foe"


def test_no_bonus_for_a_foe_at_the_monsters_level(base):
    world, content, p = _depths_world(foe_level=1, level=3)
    td.go("floor")
    assert not world.expeditions[-1].get("xp_bonus")


def test_a_hunt_shows_the_bonus_and_pays_it_in_bio_mass_too():
    world, content, p = _depths_world(foe_level=6, level=3)   # three levels above: x1.3
    bio0, xp0 = p.biomass, p.xp
    session.queue_depths(PLAYER, "hunt")
    td.play(lambda: session.skip(PLAYER))
    r = p.depths["hunt_result"]
    assert r["outcome"] == "won" and r["bonus"] == pytest.approx(1.3) and r["bonus_text"] == "\u00d71.3 for beating a stronger foe"
    assert r["biomass"] == pytest.approx(0.5 * 1.3) and p.biomass == pytest.approx(bio0 + 0.65)
    world2, content2, p2 = _depths_world(rule=False, foe_level=6, level=3)
    session.queue_depths(PLAYER, "hunt")
    td.play(lambda: session.skip(PLAYER))
    r2 = p2.depths["hunt_result"]
    assert "bonus" not in r2 and r2["xp"] * 1.3 == pytest.approx(r["xp"], rel=1e-3) and r2["biomass"] == 0.5


def test_the_hunt_preview_counts_the_bonus_on_the_bio_mass():
    world, content, p = _depths_world(foe_level=6, level=3)
    h = session.player_view(PLAYER)["depths"]["hunt"]
    assert h["biomass"] == pytest.approx(0.65) and h["bonus_text"] == "\u00d71.3 for beating a stronger foe"
    p.level = 6
    h = session.player_view(PLAYER)["depths"]["hunt"]
    assert h["biomass"] == 0.5 and h["bonus_text"] == ""


def test_the_fight_end_says_it(content):
    import test_fight_outro as tfo
    world = build_world(content, "xp-up")
    p = person(world, content, 3, name="ann")
    events, result, start = tfo.a_fight(content, 3)
    live = {}
    combat.set_rewards(live, content, {"ann": p}, {"ann": 13.0}, bonus={"ann": 1.3})
    o = combat.outro_of(content, events, "ann", live)
    assert o["xp"] == 13.0 and o["xp_bonus"] == 1.3 and o["xp_bonus_text"] == "\u00d71.3 for beating a stronger foe"
    live = {}
    combat.set_rewards(live, content, {"ann": p}, {"ann": 13.0})
    o = combat.outro_of(content, events, "ann", live)
    assert o["xp_bonus"] == 1.0 and o["xp_bonus_text"] == ""


def test_the_hunt_result_the_page_reads_carries_the_note():
    world, content, p = _depths_world(foe_level=6, level=3)
    session.queue_depths(PLAYER, "hunt")
    td.play(lambda: session.skip(PLAYER))
    r = session.player_view(PLAYER)["depths"]["hunt_result"]
    assert r["bonus_text"].startswith("\u00d71.3") and r["xp"] > 0


# --- the line beside a foe's name ---------------------------------------------------------------------------------------------------------

def test_the_line_is_shown_unless_the_name_already_says_it():
    assert wild.line_tag("Serpent", "Hatchling") == "Serpent"
    assert wild.line_tag("Marrow brood", "Larva") == "Marrow brood"
    assert wild.line_tag("Giant worm", "Bully worm") == "Giant worm"
    assert wild.line_tag("Blue slime", "Blue slime") == ""          # the stage is the line's own name
    assert wild.line_tag("Zombie", "Zombie hunk") == ""             # the name holds the line's
    assert wild.line_tag("Undead spirit", "Spirit") == ""           # the line's name holds the stage's
    assert wild.line_tag("Skeleton", "Skeleton knight B") == ""      # a letter for a pair changes nothing
    assert wild.line_tag("", "Hatchling") == "" and wild.line_tag("Serpent", "") == ""


def _lineup(content, line, stage, name):
    foe = wild.combatant_of_stage(content, line, stage, "f1", name, "foes", level=3)
    me = combat.Combatant(key="me", name="Me", side="party", hp=50.0, max_hp=50.0, attack=6.0, armour=0.0, speed=5.0)
    live = {"log": [], "round": 0}
    combat.fight(content, random.Random(1), [me], [foe], can_flee=False, live=live)
    return foe, next(e for e in live["events"] if e["type"] == "lineup"), live["events"]


def test_a_line_creature_carries_its_line_in_the_fight_state_the_page_reads(base):
    from worldgod import knowledge
    foe, first, events = _lineup(base, "serpent_line", "serpent_hatchling", "Hatchling")
    assert foe.line == "Serpent"
    row = next(f for f in first["fighters"] if f["key"] == "f1")
    assert row["line"] == "Serpent" and "line" not in next(f for f in first["fighters"] if f["key"] == "me")   # your own side has none
    shown = knowledge.combat_events_for_player(base, events, "me")
    srow = next(f for f in next(e for e in shown if e["type"] == "lineup")["fighters"] if f["key"] == "f1")
    assert srow["line"] == "Serpent"                      # it reaches the page in the state it reads


def test_the_line_is_left_out_of_the_fight_state_when_redundant(base):
    foe, first, _ = _lineup(base, "serpent_line", "serpent_hatchling", "Serpent hatchling")   # a name that holds the line's label does not repeat it
    assert foe.line == "Serpent" and "line" not in next(f for f in first["fighters"] if f["key"] == "f1")
    foe, first, _ = _lineup(base, "blue_slime", "blue_slime", "Blue slime")                           # a line named for its creature is shown by its family ("Slime"), which "Blue slime" already holds
    assert foe.line == "Slime" and "line" not in next(f for f in first["fighters"] if f["key"] == "f1")
    foe, first, _ = _lineup(base, "ant_larva", "ant_larva", "Hatchling")                             # (the family's name is not in this one's name, so it is shown)
    assert foe.line == "Bug" and next(f for f in first["fighters"] if f["key"] == "f1")["line"] == "Bug"


def test_a_creature_that_is_not_of_a_line_has_none(base):
    me = combat.Combatant(key="me", name="Me", side="party", hp=50.0, max_hp=50.0, attack=6.0, armour=0.0, speed=5.0)
    rat = combat.Combatant(key="r", name="Rat", side="foes", hp=5.0, max_hp=5.0, attack=1.0, armour=0.0, speed=3.0)
    live = {"log": [], "round": 0}
    combat.fight(base, random.Random(1), [me], [rat], can_flee=False, live=live)
    assert all("line" not in f for f in next(e for e in live["events"] if e["type"] == "lineup")["fighters"])


def test_a_roadside_foe_and_the_outro_carry_the_line(base):
    kind = next(k for k, v in sorted(base.wild.items()) if v.get("line") == "serpent_line")
    line, index, st = wild.stage_spec(base, kind)
    rep = wild._member(base, kind, st["id"], 2, "")
    rep.update({"pace": 1.0, "band": "near", "warning": "", "adds": [], "surprise": False})
    foes = wild.foes_of_rep(base, rep, "rep-x")
    assert foes[0].line == "Serpent"
    me = combat.Combatant(key="me", name="Me", side="party", hp=500.0, max_hp=500.0, attack=60.0, armour=5.0, speed=9.0)
    live = {"log": [], "round": 0}
    combat.fight(base, random.Random(1), [me], foes, can_flee=False, live=live)
    o = combat.outro_of(base, live["events"], "me", live)
    fin = next(row for row in o["fighters"] if row["key"] == "me")["finished"]
    assert fin and all(x["line"] == "Serpent" for x in fin)


def test_the_depths_say_the_line_on_the_warden_and_the_hunt_result():
    world, content, p = _depths_world(foe_level=1, level=3)
    w = session.player_view(PLAYER)["depths"]["warden"]
    assert w["label"] == "Ant Larva" and w["line_label"] == "Bug"       # the name is the line's own, so the family says what kind it is
    content.config["depths"]["floors"]["F"]["warden"] = "serpent_line/serpent_hatchling"
    depths._FLOORS.clear()
    assert session.player_view(PLAYER)["depths"]["warden"]["line_label"] == "Serpent"
    seen = {}
    for _ in range(25):                                                    # a hunt's foe is any stage of the floor's rank: its line shows when its name does not say it
        from worldgod import healing
        healing.heal(world, p)
        session.queue_depths(PLAYER, "hunt")
        td.play(lambda: session.skip(PLAYER))
        r = p.depths["hunt_result"]
        line = next(wild.line_label(content, lid) for lid, m in content.monsters.items() if any(s.get("label") == r["foe"] for s in m["stages"]))
        assert r["line_label"] == wild.line_tag(line, r["foe"])
        seen[r["foe"]] = r["line_label"]
        if p.fall:
            break
        session.depths_told(PLAYER, "hunt")
    assert any(seen.values()) and "" in seen.values() or len(seen) >= 2
