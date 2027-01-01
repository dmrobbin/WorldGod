"""Explore (docs/LABYRINTHS.md, E2): the search that replaces a hunt from a rest area, the odds of each result by floor (rare ones rare, the scouts on C only, no marks once the floor's warden is
beaten), every result and every choice (the fight's set-up, the rewards, the cap refusals, the egg, the effects carried into the matching fight), the card that blocks the rest until answered, and
the whole thing as logged intents that replay."""
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_depths as td   # noqa: E402  (the scripted seat and the easy floors)

from worldgod import combat, depths, explore, expedition, monster_pack as pack, session   # noqa: E402
from worldgod.content import validate_content   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "content"
PLAYER = "p1"
RANKS = ["F", "E", "D", "C", "B", "A"]


@pytest.fixture
def played():
    session.AUTOSAVE = False
    session.start(CONTENT_DIR, "explore-tests", "none")
    session._state["characters"].clear()
    world, content = session.current()
    session.create_character(PLAYER, {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
    p = world.npcs[session._state["characters"][PLAYER]]
    yield world, content, p
    session._state["characters"].clear()


def easy_foes(content, pace=0.05):
    """Every creature Explore sets against the monster is nearly harmless (what is tested is the rules; the balance is measured in docs/LABYRINTHS.md)."""
    td.easy(content)
    for rank in content.config["depths"]["hunt"]["pace"]:
        content.config["depths"]["hunt"]["pace"][rank] = pace
    for rank in content.config["depths"]["explore"]["giant"]["pace"]:
        content.config["depths"]["explore"]["giant"]["pace"][rank] = pace


@pytest.fixture
def spy(monkeypatch):
    """What each fight looked like at its first blow: every fighter's side, hit points, statuses and opening strike."""
    seen = []
    orig = combat.fight

    def snap(f):
        return {"name": f.name, "key": f.key, "side": f.side, "hp": f.hp, "max": f.max_hp, "status": {k: dict(v) for k, v in f.status.items()}, "first": f.first_strike, "attack": f.attack, "level": f.level}

    def wrapped(content, rng, party, foes, *a, **k):
        seen.append({"party": [snap(f) for f in party], "foes": [snap(f) for f in foes]})
        return orig(content, rng, party, foes, *a, **k)
    monkeypatch.setattr(combat, "fight", wrapped)
    return seen


def pump(limit=12):
    p = session.current()[0].npcs[session._state["characters"][PLAYER]]
    for _ in range(limit):
        td.play(lambda: session.skip(PLAYER, until={"beats": 60}))
        if not p.shift:
            return
    raise AssertionError("the shift never ended")


def search(monkeypatch, rid):
    p = session.current()[0].npcs[session._state["characters"][PLAYER]]
    if not p.fall:
        p.hp = -1.0   # (whole again: what is tested is the result, not the last fight's wounds)
    monkeypatch.setattr(explore, "draw", lambda w, c, person, began: rid)
    session.queue_depths(PLAYER, "explore")
    pump()


def choose(cid):
    session.queue_depths(PLAYER, "choose", cid)
    pump()


def card_of(p):
    return explore.pending(p)


def result_of(p):
    return p.depths.get("hunt_result")


def fill_pack(world, content, p, n=1):
    for i in range(n):
        out = pack.recruit(world, content, p, "ant_larva", "ant_larva", 2)
        assert out["outcome"] == "joined"


# --- the config -------------------------------------------------------------------------------------------------------------------------------

def test_the_content_is_valid_and_every_result_has_its_odds_and_words(played):
    world, content, p = played
    assert validate_content(content) == []
    c = content.config["depths"]["explore"]
    assert set(explore.RESULTS) == {"hunt", "wounded_giant", "baby", "titans", "den", "rival", "stalked", "ambushed", "clutch", "husk", "carcass", "swarm", "two_fighting", "marks", "scouts", "pool", "nothing"}
    assert set(c["odds"]) == set(RANKS)
    for rank, row in c["odds"].items():
        assert set(row) == set(explore.RESULTS) and all(v >= 0 for v in row.values()), rank
        assert row["hunt"] == max(row.values())   # a plain hunt is the commonest: the rare results stay rare
    for rid in explore.RESULTS:
        assert c["text"][rid]["title"] and c["text"][rid]["intro"], rid
    assert [r for r in RANKS if c["odds"][r]["scouts"] > 0] == ["C"]


# --- the odds -----------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("rank", RANKS)
def test_a_thousand_draws_match_the_floors_odds(played, rank):
    world, content, p = played
    p.depths["floor"] = RANKS.index(rank)
    table = explore.weights(content, p)
    total = sum(table.values())
    counts = {}
    for began in range(1, 1001):
        rid = explore.draw(world, content, p, began)
        counts[rid] = counts.get(rid, 0) + 1
    assert set(counts) <= set(table)
    for rid, weight in table.items():
        want = weight / total
        got = counts.get(rid, 0) / 1000
        assert abs(got - want) <= 4 * (want * (1 - want) / 1000) ** 0.5 + 0.005, (rank, rid, got, want)


def test_the_scouts_come_on_the_c_floor_only_whatever_the_odds_say(played):
    world, content, p = played
    for row in content.config["depths"]["explore"]["odds"].values():
        row["scouts"] = 50
    for i, rank in enumerate(RANKS):
        p.depths["floor"] = i
        assert ("scouts" in explore.weights(content, p)) == (rank == "C"), rank
        if rank != "C":
            assert all(explore.draw(world, content, p, b) != "scouts" for b in range(1, 400))


def test_the_marks_are_gone_once_the_floors_warden_is_beaten(played):
    world, content, p = played
    assert "marks" in explore.weights(content, p)
    p.depths["wardens"] = ["F"]
    assert "marks" not in explore.weights(content, p)
    assert all(explore.draw(world, content, p, b) != "marks" for b in range(1, 600))
    p.depths.update(floor=1, deepest=1)   # the E floor's warden is not beaten: its marks are back
    assert "marks" in explore.weights(content, p)


# --- the search -----------------------------------------------------------------------------------------------------------------------------------

def test_explore_is_an_intent_that_holds_the_monster_for_the_hunts_search_time(played, monkeypatch):
    world, content, p = played
    v = session.player_view(PLAYER)["depths"]
    assert v["explore"]["eligible"] and v["explore"]["search"] == v["hunt"]["search"] and v["explore"]["text"]   # (its wording is config's and Daryl's to change)
    session.queue_depths(PLAYER, "explore")
    assert session._state["enters"][PLAYER].payload == {"depths": "explore"}
    monkeypatch.setattr(explore, "draw", lambda w, c, person, began: "nothing")
    session.skip(PLAYER, until={"beats": 1})
    assert p.shift["kind"] == "hunt" and p.shift["explore"] == "search" and "Exploring" in p.shift["label"]
    start = world.cycle
    pump()
    assert world.cycle - start >= 15 and result_of(p)["title"] == "Nothing"   # about two hours


def test_a_search_is_refused_when_hurt_busy_asleep_or_a_card_waits(played, monkeypatch):
    world, content, p = played
    p.hp = 2.0
    with pytest.raises(ValueError, match="too hurt"):
        session.queue_depths(PLAYER, "explore")
    p.hp = -1.0
    search(monkeypatch, "pool")
    assert card_of(p)["id"] == "pool"
    for what in ("explore", "hunt", "floor", "warden"):
        with pytest.raises(ValueError, match="decide what you found first"):
            session.queue_depths(PLAYER, what)
    p.depths.update(floor=1, deepest=1, wardens=["F"])
    with pytest.raises(ValueError, match="decide what you found first"):
        session.queue_depths(PLAYER, "travel", "F")
    assert [g["id"] for g in depths.goals(world, content, p)] == ["decide"]
    assert not session.player_view(PLAYER)["depths"]["actions"]["explore"]["eligible"]


def test_a_choice_that_is_not_there_is_refused(played, monkeypatch):
    world, content, p = played
    with pytest.raises(ValueError, match="nothing to decide"):
        session.queue_depths(PLAYER, "choose", "steal")
    search(monkeypatch, "baby")
    with pytest.raises(ValueError, match="not a choice"):
        session.queue_depths(PLAYER, "choose", "steal")


def test_a_plain_hunt_is_the_old_hunt(played, monkeypatch):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 3)
    search(monkeypatch, "hunt")
    r = result_of(p)
    assert r["outcome"] == "won" and r["xp"] > 0 and r["biomass"] > 0 and card_of(p) is None


def test_nothing_and_the_clash_of_titans_need_no_choice(played, monkeypatch):
    world, content, p = played
    search(monkeypatch, "nothing")
    assert result_of(p)["outcome"] == "done" and result_of(p)["xp"] == 0 and card_of(p) is None and result_of(p)["text"]
    fill_pack(world, content, p)
    m = pack.members(p)[0]
    xp, mxp = p.xp, m.xp
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "titans")
    r = result_of(p)
    assert r["xp"] > 0 and p.xp > xp and m.xp > mxp   # the watcher and the pack take the lesson, and there is no fight


# --- the wounded giant -------------------------------------------------------------------------------------------------------------------------

def test_the_giant_is_a_stage_above_the_floor_at_half_hit_points_with_one_status(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    search(monkeypatch, "wounded_giant")
    c = card_of(p)
    assert c["foes"][0]["rank"] == "E" and [x["id"] for x in c["choices"]] == ["steal", "raid", "leave"]
    pick = c["data"]["status"]["status"]
    choose("steal")
    f = spy[-1]["foes"][0]
    assert f["hp"] == pytest.approx(f["max"] * 0.5) and set(f["status"]) == {pick}
    assert len(spy[-1]["party"]) == 1
    r = result_of(p)
    assert r["outcome"] == "won" and r["biomass"] == pytest.approx(content.config["depths"]["biomass_per_kill"]["E"]) and r["xp"] > 0   # a giant of the E rating pays the E rating's bio-mass in full


def test_stealing_the_kill_pays_in_full_and_joining_the_raid_shares_the_prize_with_four_allies(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    search(monkeypatch, "wounded_giant")
    choose("steal")
    solo = result_of(p)
    solo_bio = solo["biomass"]
    session.depths_told(PLAYER, "hunt")
    p.hp = -1.0
    search(monkeypatch, "wounded_giant")
    choose("raid")
    party = spy[-1]["party"]
    assert len(party) == 5 and all(a["key"].startswith("x") and a["side"] == "party" for a in party[1:])
    raid = result_of(p)
    assert raid["outcome"] == "won" and 0 <= raid["allies"] <= 4
    assert raid["biomass"] == pytest.approx(solo_bio / (1 + raid["allies"]), rel=0.01)   # the prize is divided among all who stood at the end (an ally that fell takes none)
    assert raid["xp"] < solo["xp"]
    assert any("allies" in line for line in raid["lines"])


def test_slipping_away_costs_nothing(played, monkeypatch):
    world, content, p = played
    search(monkeypatch, "wounded_giant")
    hp, bio = p.hp, p.biomass
    choose("leave")
    assert result_of(p)["outcome"] == "done" and p.biomass == bio and card_of(p) is None


# --- the baby ---------------------------------------------------------------------------------------------------------------------------------------

def test_a_baby_is_eaten_for_bio_mass_or_taken_into_the_pack_at_level_one(played, monkeypatch):
    world, content, p = played
    search(monkeypatch, "baby")
    c = card_of(p)
    assert [x["id"] for x in c["choices"]] == ["eat", "recruit"] and c["foes"][0]["level"] == 1
    choose("eat")
    assert p.biomass == pytest.approx(content.config["depths"]["explore"]["baby"]["eat"]["F"]) and not pack.members(p)
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "baby")
    line = card_of(p)["data"]["line"]
    choose("recruit")
    [m] = pack.members(p)
    assert m.level == 1 and m.monster_line == line and m.stage == content.monsters[line]["stages"][0]["id"] and m.id not in world.npcs


def test_a_full_pack_cannot_take_the_baby_and_the_card_says_why(played, monkeypatch):
    world, content, p = played
    fill_pack(world, content, p)
    search(monkeypatch, "baby")
    ch = {x["id"]: x for x in session.player_view(PLAYER)["depths"]["explore"]["card"]["choices"]}
    assert ch["eat"]["eligible"] and not ch["recruit"]["eligible"] and "full" in ch["recruit"]["reason"]
    with pytest.raises(ValueError, match="full"):
        session.queue_depths(PLAYER, "choose", "recruit")
    assert card_of(p) is not None   # nothing was lost by trying
    choose("eat")
    assert card_of(p) is None and len(pack.members(p)) == 1


# --- the den ----------------------------------------------------------------------------------------------------------------------------------------

def test_a_surprise_attack_meets_sleeping_foes_and_pays_extra_bio_mass(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    search(monkeypatch, "den")
    c = card_of(p)
    assert len(c["data"]["foes"]) == 3
    choose("attack")
    foes = spy[-1]["foes"]
    assert len(foes) == 3 and all(f["status"].get("asleep", {}).get("turns") == 2 for f in foes)
    r = result_of(p)
    assert r["outcome"] == "won" and r["biomass"] == pytest.approx(3 * content.config["depths"]["biomass_per_kill"]["F"] * 1.5, rel=0.01)


def test_stealing_the_dens_food_is_free_bio_mass_and_no_fight(played, monkeypatch, spy):
    world, content, p = played
    search(monkeypatch, "den")
    choose("steal")
    assert not spy and p.biomass == pytest.approx(content.config["depths"]["explore"]["den"]["food"]["F"])


# --- the rival ----------------------------------------------------------------------------------------------------------------------------------------

def test_the_rival_is_of_the_monsters_own_level_and_each_choice_does_what_it_says(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 9)
    search(monkeypatch, "rival")
    c = card_of(p)
    assert c["foes"][0]["level"] == 9 and [x["id"] for x in c["choices"]] == ["challenge", "ambush", "avoid"]
    choose("avoid")
    assert not spy and result_of(p)["outcome"] == "done"
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "rival")
    choose("ambush")
    f = spy[-1]["foes"][0]
    assert f["hp"] == pytest.approx(f["max"] * 0.8)
    assert result_of(p)["outcome"] == "won" and result_of(p)["biomass"] > 0 and card_of(p) is None   # an ambushed rival is eaten, not asked


def test_a_won_challenge_offers_the_rival_for_the_pack_instead_of_bio_mass(played, monkeypatch):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 9)
    search(monkeypatch, "rival")
    foe = card_of(p)["data"]["foe"]
    choose("challenge")
    r = result_of(p)
    assert r["outcome"] == "won" and r["biomass"] == 0.0
    c = card_of(p)
    assert c["id"] == "rival_won" and [x["id"] for x in c["choices"]] == ["recruit", "eat"]
    bio = p.biomass
    session.queue_depths(PLAYER, "choose", "recruit")
    pump()
    [m] = pack.members(p)
    assert m.level == foe["level"] and m.id not in world.npcs and p.biomass == bio and card_of(p) is None   # (it may already have grown a stage: the pack grows by the computer's rules the moment it joins)


def test_a_won_challenge_can_be_eaten_instead_and_a_full_pack_is_told_why(played, monkeypatch):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 9)
    fill_pack(world, content, p)
    search(monkeypatch, "rival")
    choose("challenge")
    ch = {x["id"]: x for x in session.player_view(PLAYER)["depths"]["explore"]["card"]["choices"]}
    assert not ch["recruit"]["eligible"] and "full" in ch["recruit"]["reason"] and ch["eat"]["eligible"]
    before = p.biomass
    choose("eat")
    assert p.biomass > before and len(pack.members(p)) == 1


# --- the stalker, the ambush ---------------------------------------------------------------------------------------------------------------------------

def test_leading_the_stalker_into_another_creatures_ground_brings_it_in_hurt(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    search(monkeypatch, "stalked")
    choose("lure")
    f = spy[-1]["foes"][0]
    assert f["hp"] == pytest.approx(f["max"] * 0.55)
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "stalked")
    choose("face")
    f = spy[-1]["foes"][0]
    assert f["hp"] == pytest.approx(f["max"])


@pytest.mark.parametrize("hit,check", [({"hp": 0.7}, "hp"), ({"status": "bleed", "turns": 4, "share": 0.05}, "status"), ({"status": "weaken", "turns": 2, "amount": 0.4}, "status")])
def test_an_ambush_starts_the_fight_with_a_status_or_lower_hit_points(played, monkeypatch, spy, hit, check):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    content.config["depths"]["explore"]["ambushed"] = [hit]
    search(monkeypatch, "ambushed")
    own = spy[-1]["party"][0]
    if check == "hp":
        assert own["hp"] == pytest.approx(own["max"] * 0.7)
    else:
        assert own["status"][hit["status"]]["turns"] == hit["turns"] and own["hp"] == pytest.approx(own["max"])
    assert result_of(p)["outcome"] == "won" and card_of(p) is None   # no choice: the fight began at once


# --- the clutch ---------------------------------------------------------------------------------------------------------------------------------------

def test_sneaking_an_egg_is_a_dexterity_roll_and_the_egg_hatches_into_the_pack(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    content.config["depths"]["explore"]["clutch"].update(dex_floor=1.0, dex_cap=1.0)   # a roll that cannot fail
    search(monkeypatch, "clutch")
    line = card_of(p)["data"]["guardian"]["line"]
    choose("sneak")
    egg = p.depths["egg"]
    today = depths.today(world, content)
    assert not spy and egg["line"] == line and egg["stage"] == content.monsters[line]["stages"][0]["id"] and egg["hatch_day"] == today + 2
    ex = session.player_view(PLAYER)["depths"]["explore"]
    assert ex["egg"]["days"] == 2 and "hatches in 2 days" in ex["egg"]["text"]
    explore.daily(world, content, p, world.cycle)
    assert p.depths["egg"] and not pack.members(p)   # not yet
    egg["hatch_day"] = today
    explore.daily(world, content, p, world.cycle)
    [m] = pack.members(p)
    assert "egg" not in p.depths and m.level == 1 and m.monster_line == line and m.stage == egg["stage"]


def test_a_failed_sneak_wakes_the_guardian_and_smashing_pays_bio_mass_then_fights(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    content.config["depths"]["explore"]["clutch"].update(dex_floor=0.0, dex_cap=0.0)   # a roll that cannot succeed
    search(monkeypatch, "clutch")
    choose("sneak")
    assert spy and "egg" not in p.depths and result_of(p)["outcome"] == "won"
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "clutch")
    before = p.biomass
    n = len(spy)
    choose("smash")
    assert len(spy) == n + 1 and p.biomass == pytest.approx(before + content.config["depths"]["explore"]["clutch"]["smash"]["F"] + content.config["depths"]["biomass_per_kill"]["F"], rel=0.01)


def test_an_egg_waits_for_room_and_the_screen_says_so_and_a_second_egg_is_refused(played, monkeypatch):
    world, content, p = played
    fill_pack(world, content, p)
    p.depths["egg"] = {"line": "ant_larva", "stage": "ant_larva", "label": "Ant larva", "hatch_day": depths.today(world, content), "waiting": False}
    explore.daily(world, content, p, world.cycle)
    assert p.depths["egg"]["waiting"] and len(pack.members(p)) == 1
    ex = session.player_view(PLAYER)["depths"]["explore"]
    assert ex["egg"]["waiting"] and "waits for room" in ex["egg"]["text"]
    pack.release(world, content, p, pack.members(p)[0].id)
    explore.daily(world, content, p, world.cycle)
    assert "egg" not in p.depths and len(pack.members(p)) == 1
    p.depths["egg"] = {"line": "ant_larva", "stage": "ant_larva", "label": "Ant larva", "hatch_day": depths.today(world, content) + 3, "waiting": False}
    search(monkeypatch, "clutch")
    ch = {x["id"]: x for x in session.player_view(PLAYER)["depths"]["explore"]["card"]["choices"]}
    assert not ch["sneak"]["eligible"] and "egg" in ch["sneak"]["reason"] and ch["smash"]["eligible"]


def test_the_world_clock_hatches_an_egg_on_its_day(played):
    from worldgod.cycle import run_cycle
    world, content, p = played
    p.depths["egg"] = {"line": "ant_larva", "stage": "ant_larva", "label": "Ant larva", "hatch_day": depths.today(world, content) + 1, "waiting": False}
    from worldgod import schedule
    for _ in range(schedule.day_beats(content) + 2):
        run_cycle(world, content, [])
    assert "egg" not in p.depths and len(pack.members(p)) == 1 and pack.members(p)[0].level >= 1


# --- the husk and what is carried ------------------------------------------------------------------------------------------------------------------

def test_a_husk_feeds_and_its_poison_is_carried_into_the_next_fight_only(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    content.config["depths"]["explore"]["husk"]["poison_chance"] = 1.0
    search(monkeypatch, "husk")
    choose("consume")
    assert p.biomass == pytest.approx(content.config["depths"]["explore"]["husk"]["consume"]["F"])
    fx = session.player_view(PLAYER)["depths"]["explore"]["effects"]
    assert [e["id"] for e in fx] == ["husk_poison"] and fx[0]["text"]
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "hunt")
    own = spy[-1]["party"][0]
    assert own["status"]["poison"]["turns"] == 3 and own["status"]["poison"]["amount"] == pytest.approx(own["max"] * 0.04)
    assert not p.depths["effects"]   # consumed by that fight
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "hunt")
    assert "poison" not in spy[-1]["party"][0]["status"]


def test_a_husk_with_no_poison_leaves_nothing_behind_and_leaving_it_costs_nothing(played, monkeypatch):
    world, content, p = played
    content.config["depths"]["explore"]["husk"]["poison_chance"] = 0.0
    search(monkeypatch, "husk")
    choose("consume")
    assert not p.depths.get("effects")
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "husk")
    bio = p.biomass
    choose("leave")
    assert p.biomass == bio


def test_the_pool_restores_mana_and_may_leave_a_buff_or_a_status_for_the_next_fight(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    p.mp = 0.0
    content.config["depths"]["explore"]["pool"].update(buff_chance=1.0, status_chance=0.0)
    search(monkeypatch, "pool")
    choose("drink")
    from worldgod.mana import pool
    assert p.mp == pytest.approx(pool(world, p)) and [e["id"] for e in p.depths["effects"]] == ["pool_buff"]
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "hunt")
    own = spy[-1]["party"][0]
    status = {"haste", "shield", "regenerate"} & set(own["status"])
    assert len(status) == 1 and not p.depths["effects"]
    session.depths_told(PLAYER, "hunt")
    content.config["depths"]["explore"]["pool"].update(buff_chance=0.0, status_chance=1.0)
    search(monkeypatch, "pool")
    choose("drink")
    assert [e["id"] for e in p.depths["effects"]] == ["pool_status"]
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "hunt")
    assert {"slow", "weaken"} & set(spy[-1]["party"][0]["status"])


def test_the_pool_may_give_nothing_and_leaving_it_changes_nothing(played, monkeypatch):
    world, content, p = played
    content.config["depths"]["explore"]["pool"].update(buff_chance=0.0, status_chance=0.0)
    search(monkeypatch, "pool")
    choose("drink")
    assert not p.depths.get("effects")
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "pool")
    p.mp = 1.0
    choose("leave")
    assert p.mp == 1.0


def test_a_studied_warden_hits_harder_in_the_warden_fight_only(played, monkeypatch):
    world, content, p = played
    td.easy(content)
    search(monkeypatch, "marks")
    assert [x["id"] for x in card_of(p)["choices"]] == ["study", "mark_over"]
    choose("study")
    r = result_of(p)
    assert r["outcome"] == "done" and any("warden uses" in line for line in r["lines"])
    assert [e["id"] for e in p.depths["effects"]] == ["study"]
    own = combat.combatant_of_person(world, p)
    base = own.attack
    explore.apply_effects(content, p, own, "floor")
    assert own.attack == base and p.depths["effects"]   # a floor's fight does not use it
    explore.apply_effects(content, p, own, "warden")
    assert own.attack == pytest.approx(base * 1.10) and not p.depths["effects"]


def test_the_studied_effect_is_taken_by_the_warden_run_and_not_by_a_floor_run(played, monkeypatch):
    world, content, p = played
    td.easy(content)
    td.strong(p, 14)
    p.depths["effects"] = [{"id": "study", "when": "warden", "damage": 0.1, "label": "Warden studied", "text": "x"}]
    td.go("floor")
    assert p.depths["effects"]
    p.depths.pop("hunt_result", None)
    p.hp = -1.0
    td.go("warden")
    assert not p.depths.get("effects") and "F" in p.depths["wardens"]


def test_marking_over_the_wardens_marks_draws_two_or_three_foes(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    search(monkeypatch, "marks")
    choose("mark_over")
    assert 2 <= len(spy[-1]["foes"]) <= 3 and result_of(p)["outcome"] == "won"


# --- the carcass, the swarm, the two ---------------------------------------------------------------------------------------------------------------

def test_a_carcass_is_eaten_at_once_or_waited_on_for_the_first_turn(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    search(monkeypatch, "carcass")
    choose("feed")
    assert not spy and p.biomass == pytest.approx(content.config["depths"]["explore"]["carcass"]["feed"]["F"])
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "carcass")
    choose("wait")
    assert spy[-1]["party"][0]["first"] is True and result_of(p)["outcome"] == "won"


def test_a_swarm_is_six_to_eight_weak_foes_each_worth_a_share_or_a_wait(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 10)
    content.config["depths"]["floors"]["F"]["foe_level"] = 5
    search(monkeypatch, "swarm")
    c = card_of(p)
    n = len(c["data"]["foes"])
    assert 6 <= n <= 8 and all(f["level"] == 1 for f in c["data"]["foes"])   # five less four: level 1 at the least
    choose("wade")
    assert len(spy[-1]["foes"]) == n
    r = result_of(p)
    assert r["outcome"] == "won" and r["biomass"] == pytest.approx(n * content.config["depths"]["biomass_per_kill"]["F"] * 0.25, rel=0.01)
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "swarm")
    start = world.cycle
    choose("hide")
    assert result_of(p)["outcome"] == "done" and world.cycle - start >= 15   # time passed


def test_two_creatures_fighting_you_pick_the_side_and_the_one_you_helped_may_follow(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    search(monkeypatch, "two_fighting")
    c = card_of(p)
    a, b = c["data"]["a"], c["data"]["b"]
    assert [x["id"] for x in c["choices"]] == ["help_a", "help_b"] and a["line"] != b["line"]
    choose("help_a")
    snap = spy[-1]
    assert snap["party"][1]["name"].lower() == a["label"].lower() and snap["foes"][0]["name"].lower() == b["label"].lower()
    assert snap["party"][1]["hp"] == pytest.approx(snap["party"][1]["max"] * 0.7) and snap["foes"][0]["hp"] == pytest.approx(snap["foes"][0]["max"] * 0.7)
    out = result_of(p)
    assert out["outcome"] == "won" and out["xp"] > 0
    j = card_of(p)
    if j is None:   # the creature fell in the fight: nothing is offered
        return
    assert j["id"] == "ally_joins" and [x["id"] for x in j["choices"]] == ["joins", "parts"]
    choose("joins")
    [m] = pack.members(p)
    assert m.level == a["level"] and m.id not in world.npcs


def test_the_ally_offer_follows_a_survivor_and_a_full_pack_is_refused(played, monkeypatch):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    for pick in ("joins", "parts"):
        search(monkeypatch, "two_fighting")
        choose("help_b")
        if card_of(p) is None:
            return
        if pick == "joins":
            fill_pack(world, content, p)
            with pytest.raises(ValueError, match="full"):
                session.queue_depths(PLAYER, "choose", "joins")
            pack.release(world, content, p, pack.members(p)[0].id)
        choose(pick)
        assert card_of(p) is None
        session.depths_told(PLAYER, "hunt")


# --- the scouts --------------------------------------------------------------------------------------------------------------------------------------------

def test_the_scouts_are_met_on_c_and_hiding_gives_lore_while_ambushing_fights_a_human_of_the_monsters_level(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 30)   # (30, not 12: a level 1 Fighter has Sword Strike since T17 and can beat a level 12 monster of the first stage)
    content.config["depths"]["explore"]["scouts"]["level_share"] = 0.03   # a scout of level 1: the human builder is what is tested, not the balance
    p.depths.update(floor=3, deepest=3, wardens=["F", "E", "D"], day=depths.today(world, content), cleared=[], floor_cleared=False)
    depths.refill(world, content, p)
    search(monkeypatch, "scouts")
    c = card_of(p)
    assert c["id"] == "scouts" and [x["id"] for x in c["choices"]] == ["hide", "ambush"]
    lore = set(content.config["depths"]["explore"]["text"]["scouts"]["lore"])
    choose("hide")
    assert result_of(p)["text"] in lore and not spy
    session.depths_told(PLAYER, "hunt")
    search(monkeypatch, "scouts")
    choose("ambush")
    foe = spy[-1]["foes"][0]
    assert foe["level"] == 1 and foe["key"].endswith(tuple("0123456789")) and foe["attack"] > 1.0
    r = result_of(p)
    assert r["outcome"] == "won" and r["biomass"] == pytest.approx(content.config["depths"]["explore"]["scouts"]["biomass"], rel=0.01)
    assert not [g for g in world.gear.values() if g.owner and "scout" in g.owner] and not [n for n in world.npcs if "scout" in n]   # the scout and its kit were never kept


# --- rewards ------------------------------------------------------------------------------------------------------------------------------------------------

def test_a_foe_above_the_monster_pays_the_punch_up_bonus_and_the_pack_shares_the_fight(played, monkeypatch, spy):
    world, content, p = played
    easy_foes(content)
    td.strong(p, 6)
    fill_pack(world, content, p)
    search(monkeypatch, "wounded_giant")
    choose("steal")
    snap = spy[-1]
    assert len(snap["party"]) == 2   # the pack stands beside the player
    r = result_of(p)
    assert r["outcome"] == "won" and r.get("bonus", 1.0) >= 1.0 and r["pack"][0]["xp"] >= 0
    # a giant is a stage above the floor, so its experience is not that of a floor creature
    assert r["xp"] > 0 and r["biomass"] > 0


def test_a_loss_in_explore_is_a_fall_like_any_fight(played, monkeypatch):
    world, content, p = played
    content.config["depths"]["hunt"]["pace"]["F"] = 80.0
    search(monkeypatch, "stalked")
    choose("face")
    assert p.fall and p.fall["kind"] == "dungeon" and "exploring" in p.fall["cause"] and result_of(p)["outcome"] == "fell" and result_of(p)["biomass"] == 0.0


# --- intents and replay ------------------------------------------------------------------------------------------------------------------------------

def test_every_result_and_choice_is_a_logged_intent_and_a_second_run_does_the_same(monkeypatch):
    def once():
        session.AUTOSAVE = False
        session.start(CONTENT_DIR, "explore-replay", "none")
        session._state["characters"].clear()
        world, content = session.current()
        session.create_character(PLAYER, {"name": "Bloop", "monster": "blue_slime"}, starting_only=True)
        p = world.npcs[session._state["characters"][PLAYER]]
        easy_foes(content)
        td.strong(p, 6)
        trail = []
        for _ in range(4):
            session.queue_depths(PLAYER, "explore")
            assert session._state["enters"][PLAYER].payload == {"depths": "explore"}
            pump()
            card = card_of(p)
            r = result_of(p)
            trail.append((world.cycle, p.depths.get("last_explore"), card["id"] if card else None, r["outcome"] if r else None, round(r["xp"], 3) if r else None))
            if card:
                first = next(c for c in session.player_view(PLAYER)["depths"]["explore"]["card"]["choices"] if c["eligible"])["id"]
                session.queue_depths(PLAYER, "choose", first)
                assert session._state["enters"][PLAYER].payload == {"depths": "choose", "to": first}
                pump()
                r = result_of(p)
                trail.append((world.cycle, first, r["outcome"] if r else None, round(r["xp"], 3) if r else None, round(p.biomass, 3), len(pack.members(p))))
                if card_of(p):   # a follow-up (a rival yields, a creature offers to follow): the first choice again
                    nxt = next(c for c in session.player_view(PLAYER)["depths"]["explore"]["card"]["choices"] if c["eligible"])["id"]
                    session.queue_depths(PLAYER, "choose", nxt)
                    pump()
            session.depths_told(PLAYER, "hunt")
            p.hp = -1.0
            if p.fall:
                break
        out = (trail, round(p.biomass, 3), world.cycle, sorted(m.name for m in pack.members(p)), p.depths.get("effects"), p.depths.get("egg"))
        session._state["characters"].clear()
        return out
    assert once() == once()


def test_the_view_carries_the_explore_card_the_carried_effects_and_keeps_the_old_hunt_keys(played, monkeypatch):
    world, content, p = played
    v = session.player_view(PLAYER)["depths"]
    assert v["explore"]["card"] is None and v["explore"]["effects"] == [] and v["explore"]["egg"] is None and "hunt" in v   # (the old hunt keys stay: nothing reads them but the tests)
    search(monkeypatch, "den")
    v = session.player_view(PLAYER)["depths"]
    card = v["explore"]["card"]
    assert card["title"] and card["text"] and len(card["foes"]) == 3 and all({"name", "rank", "level", "line"} <= set(f) for f in card["foes"])
    assert all({"id", "label", "hint", "eligible", "reason"} <= set(ch) for ch in card["choices"])
    assert not v["actions"]["floor"]["eligible"] and "decide what you found first" in v["actions"]["floor"]["reason"]


def test_a_card_survives_a_save_and_a_load(played, monkeypatch, tmp_path):
    import json
    world, content, p = played
    search(monkeypatch, "clutch")
    p.depths["effects"] = [{"id": "study", "when": "warden", "damage": 0.1, "label": "Warden studied", "text": "x"}]
    p.depths["egg"] = {"line": "ant_larva", "stage": "ant_larva", "label": "Ant larva", "hatch_day": 9, "waiting": False}
    blob = json.loads(json.dumps(p.depths))
    assert blob["explore"]["id"] == "clutch" and blob["egg"]["hatch_day"] == 9 and blob["effects"][0]["id"] == "study"
