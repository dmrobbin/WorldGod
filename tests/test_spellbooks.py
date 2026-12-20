"""Spell books and scrolls (docs/EQUIPMENT_G11.md, 3.7): casting needs the Spell book skill; a book teaches its spell to any class and is used up; a
scroll is cast once from the Items group at no mana, needing neither skill nor knowledge, and teaches nothing; both sell at the market by tier; a dungeon
holds some in chests of their own that move no other chest."""
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod import chests, counter, loot, lore, pack, spellbooks
from worldgod.combat import Combatant, combatant_of_person, fight, seated_controllers
from worldgod.content import build_world, load_content
from worldgod.creation import build
from worldgod.spells import castable, has_spell_book, uncastable

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


def make(cls: str, level: int):
    world, person, _ = build(CONTENT, {"name": "Test", "classes": [cls], "level": level})
    person.known_spells, person.focus, person.spell_picks, person.focus_picks = [], {}, 0, 0  # a computer-played caster spends its picks on the way up (D15): these tests start with a blank book
    return world, person


def fighter(key, side, hp=30.0, attack=2.0, speed=5.0, **kw):
    return Combatant(key=key, name=key.title(), side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **kw)


class Scripted:
    def __init__(self, choice):
        self.choice, self.asked = choice, 0

    def choose(self, actor, combat, enemies):
        self.asked += 1
        return self.choice(actor, combat, enemies)


def test_the_pack_keys_and_labels_follow_the_spell():
    assert spellbooks.book_id("spark_dart") == "book_spark_dart" and spellbooks.scroll_id("spark_dart") == "scroll_spark_dart"
    assert spellbooks.parse(CONTENT, "book_spark_dart") == ("book", "spark_dart")
    assert spellbooks.parse(CONTENT, "scroll_spark_dart") == ("scroll", "spark_dart")
    assert spellbooks.parse(CONTENT, "book_nonsense") is None and spellbooks.parse(CONTENT, "iron") is None
    assert spellbooks.label(CONTENT, "book_spark_dart") == "Book of Spark Dart"
    assert spellbooks.label(CONTENT, "scroll_spark_dart") == "Scroll of Spark Dart"


def test_prices_follow_the_spells_tier():
    for tier in ("basic", "advanced", "epic"):
        spell = next(s for s, v in sorted(CONTENT.spells.items()) if v["tier"] == tier)
        cfg = CONTENT.config["spells"]
        assert spellbooks.price(CONTENT, spellbooks.book_id(spell)) == cfg["book_price"][tier]
        assert spellbooks.price(CONTENT, spellbooks.scroll_id(spell)) == cfg["scroll_price"][tier]
        assert spellbooks.sale_price(CONTENT, spellbooks.book_id(spell)) == cfg["book_price"][tier] * cfg["sell_share"]
    assert cfg["book_price"]["basic"] < cfg["book_price"]["advanced"] < cfg["book_price"]["epic"]
    assert all(cfg["scroll_price"][t] < cfg["book_price"][t] for t in cfg["book_price"])  # a scroll is one cast; a book is for good


def test_casting_needs_the_spell_book_skill_and_the_page_is_told_why():
    world, person = make("conjurer", 30)
    person.spell_picks = 1
    from worldgod.spells import pick_spell
    pick_spell(world, person, CONTENT, "spark_dart")
    assert has_spell_book(CONTENT, person) and "spark_dart" in castable(CONTENT, person)
    person.skills = [s for s in person.skills if not CONTENT.skills[s].get("spell_picks")]
    assert not has_spell_book(CONTENT, person)
    assert castable(CONTENT, person) == []
    assert uncastable(CONTENT, person) == {"spark_dart": "Needs the Spell book skill."}
    assert "spark_dart" not in combatant_of_person(world, person).abilities
    assert combatant_of_person(world, person).locked["spark_dart"] == "Needs the Spell book skill."


def test_a_book_teaches_any_class_and_is_used_up():
    world, person = make("swordsman", 5)  # no spell book skill at all
    assert "spark_dart" not in person.known_spells
    person.inventory["book_spark_dart"] = 1
    assert "book_spark_dart" in lore.carried(CONTENT, person)
    assert lore.read_refusal(world, CONTENT, person, "book_spark_dart") == ""
    said = lore.read(world, CONTENT, person, "book_spark_dart")
    assert "Spark Dart" in said
    assert "spark_dart" in person.known_spells and "book_spark_dart" not in person.inventory
    assert castable(CONTENT, person) == []  # knowing it is not casting it: that wants the skill
    assert uncastable(CONTENT, person)["spark_dart"] == "Needs the Spell book skill."


def test_a_book_of_a_known_spell_is_refused_and_a_scroll_is_not_read():
    world, person = make("conjurer", 30)
    person.known_spells.append("spark_dart")
    person.inventory.update({"book_spark_dart": 1, "scroll_spark_dart": 2})
    assert "already know" in lore.read_refusal(world, CONTENT, person, "book_spark_dart")
    assert "cast in a fight" in lore.read_refusal(world, CONTENT, person, "scroll_spark_dart")
    assert lore.read_refusal(world, CONTENT, person, "book_ember") == "you do not carry that"
    assert "scroll_spark_dart" not in lore.carried(CONTENT, person)


def test_the_pack_lists_books_and_scrolls_with_what_the_market_pays():
    world, person = make("swordsman", 5)
    person.inventory.update({"book_spark_dart": 1, "scroll_spark_dart": 3})
    rows = {r["id"]: r for r in pack.rows(world, CONTENT, person)}
    assert rows["book_spark_dart"]["group"] == rows["scroll_spark_dart"]["group"] == "readables"
    assert rows["book_spark_dart"]["can_use"] and not rows["scroll_spark_dart"]["can_use"]
    assert rows["scroll_spark_dart"]["count"] == 3
    assert rows["scroll_spark_dart"]["value"] == pytest.approx(3 * spellbooks.sale_price(CONTENT, "scroll_spark_dart"))
    assert not any(r["group"] == "materials" and r["id"].startswith(("book_", "scroll_")) for r in rows.values())


def test_a_scroll_is_cast_once_at_no_mana_with_neither_skill_nor_knowledge():
    world = build_world(CONTENT, "scroll-fight")
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = "player-1"
    person.inventory["scroll_spark_dart"] = 2
    done = {"n": 0}

    def choice(actor, combat, enemies):
        if done["n"] == 0 and actor.scrolls.get("spark_dart"):
            done["n"] += 1
            return ("scroll", "spark_dart", enemies[0])
        return ("brace",)

    seat = Scripted(choice)
    world.settings["seats"] = {"player-1": seat}
    me = combatant_of_person(world, person)
    assert me.scrolls == {"spark_dart": 2} and "spark_dart" not in me.abilities  # carried, not known
    me.hp = me.max_hp = 500
    foes = [fighter("bog", "foes", hp=60, attack=0.5, speed=1)]
    result = fight(CONTENT, random.Random(3), [me], foes, controllers=seated_controllers(world, [me], foes))
    assert result.scrolls_used == {person.id: {"spark_dart": 1}}
    assert any("scroll of Spark Dart" in line for line in result.log)
    assert "spark_dart" not in person.known_spells  # a scroll teaches nothing
    assert me.scrolls == {"spark_dart": 1}
    spellbooks.spend(CONTENT, person, result.scrolls_used[person.id])
    assert person.inventory["scroll_spark_dart"] == 1
    spellbooks.spend(CONTENT, person, {"spark_dart": 1})
    assert "scroll_spark_dart" not in person.inventory


def test_a_scroll_the_seat_names_without_having_it_does_nothing():
    world = build_world(CONTENT, "no-scroll")
    person = next(n for n in world.npcs.values() if n.cls == "villager")
    person.controlled_by = "player-1"
    world.settings["seats"] = {"player-1": Scripted(lambda a, c, e: ("scroll", "spark_dart", e[0]) if c else ("brace",))}
    me = combatant_of_person(world, person)
    me.hp = me.max_hp = 500
    foes = [fighter("bog", "foes", hp=20, attack=0.1, speed=1)]
    result = fight(CONTENT, random.Random(4), [me], foes, controllers=seated_controllers(world, [me], foes))
    assert result.scrolls_used == {}


def test_the_market_buys_books_and_scrolls_whole_at_a_share_of_their_price():
    world, person = make("swordsman", 5)
    person.inventory.update({"book_spark_dart": 1, "scroll_spark_dart": 3})
    assert {"book_spark_dart", "scroll_spark_dart"} <= set(counter.sellable(world, CONTENT, person))
    stock = dict(world.regions[person.region].stock)
    units, coin = counter.quote(world, CONTENT, person, "scroll_spark_dart", "market")
    assert units == 3
    each = spellbooks.sale_price(CONTENT, "scroll_spark_dart") * (1.0 - counter.board(CONTENT)["tax"])
    assert coin == pytest.approx(3 * each)
    before = person.wealth if hasattr(person, "wealth") else None
    counter.sell(world, CONTENT, person, "scroll_spark_dart", "market")
    assert "scroll_spark_dart" not in person.inventory
    assert world.regions[person.region].stock == stock  # a book or a scroll moves no stock


def test_spell_chests_are_rolled_from_a_stream_of_their_own():
    assert CONTENT.config["dungeons"]["chests"]["spells"]["tier_by_rank"]["A"] == "epic"
    seen = {"book": 0, "scroll": 0}
    for seed in range(40):
        world = build_world(CONTENT, f"spell-chests-{seed}")
        from worldgod import dungeon_ops
        dungeon = dungeon_ops.create(world, CONTENT, "dungeon_god", "undead", 30, "s", created=0)
        first = chests.spell_chests(world, CONTENT, dungeon)
        assert first == chests.spell_chests(world, CONTENT, dungeon)  # the same every time
        for index, chest in first:
            assert chest["kind"] == "spell" and chest["value"] == 0.0 and not chest["epic"]
            kind, spell = spellbooks.parse(CONTENT, chest["item_id"])
            assert CONTENT.spells[spell]["tier"] == CONTENT.config["dungeons"]["chests"]["spells"]["tier_by_rank"][dungeon.rank]
            assert dungeon.rooms[index].kind != "start"
            seen[kind] += 1
    assert seen["book"] > 0 and seen["scroll"] > 0


def test_spell_chests_move_no_other_chest_and_cost_the_dungeon_nothing():
    from worldgod import dungeon_ops
    world = build_world(CONTENT, "spell-chest-neutral")
    dungeon = dungeon_ops.create(world, CONTENT, "dungeon_god", "undead", 30, "s", created=0)
    plain = random.Random(f"{world.seed}:chests:{dungeon.id}")
    expect = chests.roll(CONTENT, dungeon, plain)
    start = dungeon.treasury
    due = chests.come_due(world, CONTENT, dungeon, cycle=1)
    others = [c for r in dungeon.rooms for c in r.chests if c["kind"] != "spell"]
    assert sorted(c["value"] for c in others) == sorted(c["value"] for c in expect)
    assert due["chests"] == len(expect)
    assert dungeon.treasury - start == pytest.approx(sum(c["value"] for c in expect))


def _party(world, people):
    return SimpleNamespace(id="party-1"), SimpleNamespace(id="dungeon-1"), people


def test_a_player_rolls_for_a_spell_chest_and_wins_it_into_the_pack():
    world, person = make("swordsman", 5)
    person.controlled_by = "player-1"
    ally = next(n for n in world.npcs.values() if n.cls == "villager" and n.id != person.id)
    party, dungeon, standing = _party(world, [person, ally])
    chest = {"kind": "spell", "value": 0.0, "epic": False, "item_id": "book_spark_dart"}
    result = loot.resolve(world, CONTENT, dungeon, party, 1, 2, 0, chest, standing, "Room 3")
    assert result["kind"] == "spell" and result["winner"] == person.id  # a computer member passes on a book
    assert [r["choice"] for r in result["rolls"] if r["id"] == person.id] == ["need"]  # it teaches them something
    assert "Book of Spark Dart" in loot.line(result)
    dungeon.zone = None
    assert loot.award(world, CONTENT, dungeon, chest, result) is None
    assert person.inventory.get("book_spark_dart") == 1


def test_a_book_the_player_already_knows_is_greeded_and_a_computer_party_leaves_it():
    world, person = make("conjurer", 30)
    person.controlled_by = "player-1"
    person.known_spells.append("spark_dart")
    party, dungeon, standing = _party(world, [person])
    chest = {"kind": "spell", "value": 0.0, "epic": False, "item_id": "book_spark_dart"}
    result = loot.resolve(world, CONTENT, dungeon, party, 1, 2, 0, chest, standing, "Room 3")
    assert result["rolls"][0]["choice"] == "greed" and result["rolls"][0]["fit"] == "known"
    person.controlled_by = ""
    result = loot.resolve(world, CONTENT, dungeon, party, 1, 2, 0, chest, standing, "Room 3")
    assert result["left_behind"] and result["winner"] is None
    assert "left behind" in loot.line(result)
