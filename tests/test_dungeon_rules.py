"""Dungeon layout rules (dungeon.generate, config dungeons.min_fights / max_camps), the rest that is not offered to a fresh party, and the mutations every
boss grows (config dungeons.boss_mutations, drawn from content/mutations.yaml by the theme's `mutation_families`)."""
import random
from pathlib import Path

import pytest

from worldgod import dungeon_ops, ranks
from worldgod.combat import combatant_of_monster, mutate, Combatant
from worldgod.content import build_world, load_content, validate_content
from worldgod.creation import make_into
from worldgod.dungeon import boss_mutations, generate, spend_for
from worldgod.expedition import form_party, party_is_fresh, run
from worldgod.model import Room

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def layouts(content, per=40):
    cfg = content.config["dungeons"]
    for theme in sorted(content.dungeons["themes"]):
        for rank in "FEDCBA":
            for i in range(per):
                yield theme, rank, generate(content, theme, spend_for(cfg, ranks.mid_strength(content, rank)), f"rules{i}", f"d{i}")


# --- layout --------------------------------------------------------------------------------------------------------------

def test_every_layout_keeps_the_three_rules(content):
    cfg = content.config["dungeons"]
    for theme, rank, d in layouts(content):
        kinds = [r.kind for r in d.rooms]
        assert kinds[-1] == "boss"
        fights = sum(k in ("encounter", "boss") for k in kinds)
        assert fights >= cfg["min_fights"], (theme, rank, kinds)
        camps = [i for i, k in enumerate(kinds) if k == "camp"]
        assert len(camps) <= cfg["max_camps"], (theme, rank, kinds)
        first_fight = next(i for i, k in enumerate(kinds) if k in ("encounter", "boss"))
        assert all(i > first_fight for i in camps), (theme, rank, kinds)


def test_a_layout_that_already_kept_the_rules_is_untouched_by_them(content):
    """The rules turn rooms into fights from a stream of their own, so only a layout that broke them changes: with the rules off the same dungeons come out
    the same wherever they kept the rules."""
    loose = load_content(CONTENT_DIR)
    loose.config["dungeons"].update(min_fights=1, max_camps=99)
    cfg = content.config["dungeons"]
    same = changed = 0
    for theme in sorted(content.dungeons["themes"]):
        for i in range(30):
            spend = spend_for(cfg, ranks.mid_strength(content, "D"))
            a, b = generate(content, theme, spend, f"keep{i}", f"d{i}"), generate(loose, theme, spend, f"keep{i}", f"d{i}")
            ka, kb = [r.kind for r in a.rooms], [r.kind for r in b.rooms]
            fights = sum(k in ("encounter", "boss") for k in kb)
            first = next(j for j, k in enumerate(kb) if k in ("encounter", "boss"))
            kept = fights >= 3 and kb.count("camp") <= 2 and all(j > first for j, k in enumerate(kb) if k == "camp")
            if kept and len(a.rooms) == len(b.rooms):
                assert ka == kb
                same += 1
            else:
                changed += 1
    assert same > 0


def test_the_smallest_dungeon_has_room_for_its_fights(content):
    d = generate(content, "undead", 0.1, "tiny", "d0")  # almost no spend: the smallest layout there is
    assert len(d.rooms) >= content.config["dungeons"]["min_fights"]
    assert sum(r.kind in ("encounter", "boss") for r in d.rooms) >= content.config["dungeons"]["min_fights"]


def test_the_content_validator_checks_the_new_config(content):
    assert validate_content(content) == []
    bad = load_content(CONTENT_DIR)
    bad.config["dungeons"]["min_fights"] = 0
    bad.config["dungeons"]["boss_mutations"] = {"count": [3, 2], "tiers": [1]}
    del bad.dungeons["themes"]["undead"]["boss"]["mutation_families"]
    errors = " | ".join(validate_content(bad))
    assert "min_fights" in errors and "boss_mutations" in errors and "mutation_families" in errors


# --- boss mutations --------------------------------------------------------------------------------------------------------

def test_every_boss_has_two_or_three_mutations_from_distinct_slots_in_its_families(content):
    want = content.config["dungeons"]["boss_mutations"]
    seen = set()
    for theme, rank, d in layouts(content, per=15):
        if content.dungeons["themes"][theme]["boss"].get("line"):   # a boss built from a line's stage (T54) has its stage's parts and draws none
            assert d.rooms[-1].mutations == []
            continue
        ids = d.rooms[-1].mutations
        fams = set(content.dungeons["themes"][theme]["boss"]["mutation_families"])
        assert want["count"][0] <= len(ids) <= want["count"][1], (theme, ids)
        slots = [content.mutations[m]["slot"] for m in ids]
        assert len(set(slots)) == len(slots)
        assert all(content.mutations[m]["family"] in fams and content.mutations[m]["tier"] in want["tiers"] for m in ids)
        seen.update(ids)
    assert len(seen) > 10  # a varied draw, not the same three parts


def test_a_bosss_mutations_are_fixed_by_its_seed_and_do_not_move_the_layout(content):
    cfg = content.config["dungeons"]
    spend = spend_for(cfg, ranks.mid_strength(content, "D"))
    a, b = generate(content, "undead", spend, "same", "d1"), generate(content, "undead", spend, "same", "d1")
    assert a.rooms[-1].mutations == b.rooms[-1].mutations and [r.kind for r in a.rooms] == [r.kind for r in b.rooms]
    boss = content.dungeons["themes"]["undead"]["boss"]
    assert boss_mutations(content, cfg, boss, random.Random("x")) == boss_mutations(content, cfg, boss, random.Random("x"))
    assert boss_mutations(content, {**cfg, "boss_mutations": {}}, boss, random.Random("x")) == []


def test_only_the_boss_carries_mutations_and_a_save_without_them_still_loads(content):
    d = generate(content, "insects", spend_for(content.config["dungeons"], 2.0), "who", "d2")
    assert all(not r.mutations for r in d.rooms[:-1]) and all(not a.mutations for r in d.rooms for a in r.adds)
    old = Room(kind="boss", label="Old Boss", hp=10, attack=2, armour=1, speed=3)
    assert combatant_of_monster(old, "k", "Old Boss", content=content).marks == []  # no mutations: no marks, nothing changed


def fighter(**kw):
    base = dict(key="b", name="Boss", side="foes", hp=100.0, max_hp=100.0, attack=10.0, armour=2.0, speed=5.0)
    base.update(kw)
    return Combatant(**base)


def test_a_passive_part_changes_the_stats_and_a_triggered_one_is_carried(content):
    c = fighter()
    mutate(content, c, ["thicker_chitin", "compound_eyes", "venomous_barbs"])
    assert c.armour > 2.0 and c.dodge == pytest.approx(0.05)
    assert any(m.get("trigger") == "on_hit_landed" for m in c.mutations)
    assert [m["id"] for m in c.marks] == ["thicker_chitin", "compound_eyes", "venomous_barbs"] and all(m["text"] for m in c.marks)
    assert c.hp == c.max_hp == 100.0  # nothing here adds hit points
    c = fighter()
    mutate(content, c, ["extra_muscle_ii"])
    assert c.max_hp > 100.0 and c.hp == c.max_hp and c.attack > 10.0  # constitution gives hit points, strength and attack hit harder


def test_the_boss_in_a_run_carries_its_marks_into_the_line_up(content):
    world = build_world(content, "marks")
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 30}, "pc-ren", "capital", player_id="player-1")
    d = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "marks", created=0)
    d.rank = "F"
    d.rooms = [d.rooms[-1]]
    party = form_party(world, content, [hero.id])
    live = {}
    from worldgod import combat
    seen = {}
    real = combat.fight

    def spy(content_, rng, party_, foes, **kw):
        seen["marks"] = [dict(m) for f in foes for m in f.marks]
        seen["boss"] = [f.boss for f in foes]
        return real(content_, rng, party_, foes, **kw)
    import worldgod.expedition as ex
    ex.fight = spy
    try:
        run(world, content, d, party, random.Random("marks"), cycle=1)
    finally:
        ex.fight = real
    assert [m["id"] for m in seen["marks"]] == d.rooms[-1].mutations and True in seen["boss"]


# --- a rest that gives nothing is not offered ------------------------------------------------------------------------------

def test_party_is_fresh_needs_full_hit_points_and_full_mana(content):
    world = build_world(content, "fresh")
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["arcanist"], "level": 10}, "pc-ren", "capital", player_id="player-1")
    from worldgod.combat import combatant_of_person
    f = combatant_of_person(world, hero)
    people = {hero.id: hero}
    assert party_is_fresh([f], people)
    f.hp -= 1
    assert not party_is_fresh([f], people)
    f.hp = f.max_hp
    hero.mp = max(f.mp_max - 1, 0.0)
    assert f.mp_max > 0 and not party_is_fresh([f], people)
    hero.mp = -1.0  # never spent
    assert party_is_fresh([f], people)


def camp_run(content, seed, hurt: bool):
    world = build_world(content, seed)
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 30}, "pc-ren", "capital", player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 30}, "npc-sol", "capital")
    kit = content.config["combat"]["camp_item"]
    hero.inventory[kit] = 1
    d = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, seed, created=0)
    d.rank = "F"
    d.rooms = [Room(kind="camp", label="a safe room"), d.rooms[-1]]
    if hurt:
        hero.hp = 5.0
    party = form_party(world, content, [hero.id, mate.id])
    record = run(world, content, d, party, random.Random(seed), cycle=1)
    return record, hero, kit


def test_a_fresh_party_is_not_offered_a_rest_and_keeps_its_kit(content):
    record, hero, kit = camp_run(content, "fresh-camp", hurt=False)
    room = record["rooms"][0]
    assert room["kind"] == "camp" and room["camp"] == {"choice": "none", "kit_used": False, "fresh": True} and room["outcome"] == "fresh"
    assert hero.inventory[kit] == 1
    assert any("Everyone is fresh" in line for line in record["log"])


def test_a_hurt_party_still_rests_and_uses_the_kit(content):
    record, hero, kit = camp_run(content, "hurt-camp", hurt=True)
    room = record["rooms"][0]
    assert room["outcome"] == "rested" and room["camp"]["kit_used"] is True and not room["camp"].get("fresh")
    assert hero.inventory[kit] == 0


def test_a_seat_is_not_asked_about_a_rest_for_a_fresh_party(content):
    world = build_world(content, "seat-camp")
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 30}, "pc-ren", "capital", player_id="player-1")
    d = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "seat-camp", created=0)
    d.rank = "F"
    d.rooms = [Room(kind="camp", label="a safe room"), d.rooms[-1]]
    asked = []

    class Seat:
        def ask(self, q):
            asked.append(q["room_kind"])
            return {"choice": "fight" if q["room_kind"] in ("encounter", "boss") else "use"}
    import worldgod.expedition as ex
    real = ex.party_seat if hasattr(ex, "party_seat") else None
    from worldgod import combat
    real_seat = combat.party_seat
    combat.party_seat = lambda world_, members: Seat()
    try:
        run(world, content, d, form_party(world, content, [hero.id]), random.Random("seat"), cycle=1)
    finally:
        combat.party_seat = real_seat
    assert "camp" not in asked and "boss" in asked
