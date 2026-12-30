"""Chest loot (docs/PLAYTEST_FIXES.md, P7): gold is split in whole coins among the members standing and the remainder goes to the opener; each item
is rolled for, Need or Greed or Pass, the highest roll wins and any Need beats any Greed; everyone passing leaves the item behind. A computer member never
says Need while a player is in the party; in an all-computer party they choose by class fit. Every roll is seeded."""
import random
from pathlib import Path

import pytest

from worldgod import dungeon_ops, loot
from worldgod.content import build_world, load_content
from worldgod.creation import make_into
from instance_helpers import enter_and_come_out as enter_dungeon

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


class Dice:
    """A die that gives the numbers it is told to."""
    def __init__(self, *numbers):
        self.numbers = list(numbers)

    def randint(self, lo, hi):
        return self.numbers.pop(0)


# ---- the rules, one at a time ----------------------------------------------------------------------------------------------------------

def test_gold_is_split_in_whole_coins_and_the_remainder_goes_to_the_opener():
    assert loot.split_gold(100, 3) == (33.0, 34.0)
    assert loot.split_gold(100, 4) == (25.0, 25.0)
    assert loot.split_gold(37.5, 2) == (18.0, 19.5)            # a fraction of a coin is part of the remainder
    share, extra = loot.split_gold(7.9, 3)
    assert (share, extra) == (2.0, 3.9) and share * 2 + extra == pytest.approx(7.9)
    assert loot.split_gold(50, 1) == (50.0, 50.0)


def test_the_opener_is_the_player_else_the_first_member_standing():
    class P:
        def __init__(self, pid, by=""):
            self.id, self.controlled_by = pid, by
    assert loot.opener_of([P("a"), P("b", "player-1"), P("c")]).id == "b"
    assert loot.opener_of([P("a"), P("b")]).id == "a"
    assert loot.opener_of([]) is None


def test_any_need_beats_any_greed_and_the_highest_roll_wins():
    choices = {"a": "greed", "b": "need", "c": "need", "d": "pass"}
    rolls, winner = loot.roll_for(Dice(99, 12, 40), choices, ["a", "b", "c", "d"])
    assert winner == "c"                                       # a rolled 99 on Greed, but the Needs are the only ones in it; c's 40 beats b's 12
    assert [r["id"] for r in rolls] == ["a", "b", "c"]         # a pass does not roll
    rolls, winner = loot.roll_for(Dice(5, 77), {"a": "greed", "b": "greed"}, ["a", "b"])
    assert winner == "b"


def test_a_tie_is_rolled_again_among_those_tied_and_shown():
    rolls, winner = loot.roll_for(Dice(50, 50, 30, 80), {"a": "need", "b": "need"}, ["a", "b"])
    assert winner == "b" and all(r["again"] for r in rolls)


def test_everyone_passing_has_no_winner():
    rolls, winner = loot.roll_for(Dice(), {"a": "pass", "b": "pass"}, ["a", "b"])
    assert rolls == [] and winner is None


def test_a_computer_member_never_needs_while_a_player_is_in_the_party():
    for fit in ("upgrade", "usable", "forbidden"):
        assert loot.cpu_choice(fit, True) in ("greed", "pass")
    assert loot.cpu_choice("upgrade", True) == "greed" and loot.cpu_choice("usable", True) == "pass"


def test_an_all_computer_party_chooses_by_class_fit():
    assert loot.cpu_choice("upgrade", False) == "need"
    assert loot.cpu_choice("usable", False) == "greed"
    assert loot.cpu_choice("forbidden", False) == "pass"


# ---- a whole run ------------------------------------------------------------------------------------------------------------------------

class LootSeat:
    """A player's seat: answers the claim from `claim`, goes on at each result, and keeps what it was asked. Fights are blows."""
    def __init__(self, claim="need"):
        self.claim = claim
        self.asked: list[dict] = []
        self.options: dict = {}
        self.order: list = []

    def ask(self, prompt):
        self.asked.append(prompt)
        if prompt["room_kind"] == "loot":
            return {"kind": "room", "choice": self.claim if prompt["stage"] == "claim" else "continue"}
        return {"kind": "room", "choice": prompt["options"][0]}

    def choose(self, actor, combat, enemies):
        return ("blow", enemies[0])


def chest_run(content, seed, claim="need", seated=True, with_chests=None):
    content.config["dungeons"]["build_interval"] = 10 ** 6
    world = build_world(content, seed)
    hero, _ = make_into(world, content, {"name": "Ren", "classes": ["blademaster"], "level": 20}, "pc-ren", "capital", player_id="player-1")
    mate, _ = make_into(world, content, {"name": "Sol", "classes": ["blademaster"], "level": 20}, "npc-sol", "capital")
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, seed, created=0)
    dungeon.rank = "F"
    dungeon.known = ["capital"]
    dungeon.chests_rolled = True                                # the chests are the ones this test puts in
    dungeon.treasury = 10_000.0
    for room in dungeon.rooms:
        room.chests = []
    for k, chest in enumerate(with_chests or []):
        dungeon.rooms[k % len(dungeon.rooms)].chests.append(dict(chest))
    seat = LootSeat(claim)
    if seated:
        world.settings["seats"] = {"player-1": seat}
        record = enter_dungeon(world, content, hero, dungeon.id, [mate.id], {}, 1)
    else:
        from worldgod import expedition
        for person in (hero, mate):
            person.controlled_by = ""
            person.rank = "A"
        party = expedition.form_party(world, content, [hero.id, mate.id])
        record = expedition.run(world, content, dungeon, party, random.Random(1), cycle=2)
    return record, seat, world, dungeon, hero, mate


ITEM = {"kind": "item", "value": 40.0, "epic": False, "item": {"category": "martial_weapon", "material": "iron", "grade": "C", "enhancement": 1, "value": 40.0}}
GOLD = {"kind": "gold", "value": 25.0, "epic": False}


def test_a_player_is_asked_to_claim_an_item_then_shown_every_roll(content):
    record, seat, world, dungeon, hero, mate = chest_run(content, "loot-asked", with_chests=[ITEM])
    prompts = [p for p in seat.asked if p["room_kind"] == "loot"]
    if record["outcome"] != "cleared":
        pytest.skip("the run did not reach its chest")
    assert [p["stage"] for p in prompts] == ["claim", "result"]
    assert prompts[0]["options"] == ["need", "greed", "pass"] and prompts[0]["default"] == "pass"
    shown = prompts[1]["result"]
    assert {r["name"] for r in shown["rolls"]} == {"Ren", "Sol"}               # every member is on the list
    assert sum(1 for r in shown["rolls"] if r["won"]) == 1
    assert all(r["choice"] != "need" or r["id"] == hero.id for r in shown["rolls"])   # the computer member did not need with a player there


def test_the_winner_is_given_the_piece_and_no_coin_is_made_for_it(content):
    record, seat, world, dungeon, hero, mate = chest_run(content, "loot-award", claim="need", with_chests=[ITEM])
    if record["outcome"] != "cleared":
        pytest.skip("the run did not reach its chest")
    won = record["won"]
    assert len(won) == 1
    piece = world.gear[won[0]["id"]]
    assert piece.owner == won[0]["winner"] and piece.stowed and piece.enhancement == 1 and piece.quality == "C"
    assert "sold" not in record


def test_the_same_seed_gives_the_same_rolls(content):
    first = chest_run(content, "loot-same", with_chests=[ITEM, GOLD, ITEM])[0]
    second = chest_run(load_content(CONTENT_DIR), "loot-same", with_chests=[ITEM, GOLD, ITEM])[0]
    assert first.get("chest_loot") == second.get("chest_loot") and first.get("chest_loot")


def test_a_player_who_passes_and_a_party_that_cannot_use_it_leave_the_item_behind(content):
    record, seat, world, dungeon, hero, mate = chest_run(content, "loot-pass", claim="pass", with_chests=[ITEM])
    if record["outcome"] != "cleared":
        pytest.skip("the run did not reach its chest")
    result = record["chest_loot"][0]
    if result["winner"] is None:                               # the computer member passed too: the chest goes back to its room
        assert sum(len(r.chests) for r in dungeon.rooms) == 1 and "won" not in record
    else:                                                      # the computer member wanted it: it was theirs, and the player's pass was honoured
        assert result["winner"] == mate.id


def test_a_gold_chest_is_split_among_those_standing_and_the_ledgers_hold(content):
    record, seat, world, dungeon, hero, mate = chest_run(content, "loot-gold", with_chests=[GOLD])
    if record["outcome"] != "cleared":
        pytest.skip("the run did not reach its chest")
    result = record["chest_loot"][0]
    paid = {row["name"]: row["amount"] for row in result["split"]}
    assert result["kind"] == "gold" and paid == {"Ren": 13.0, "Sol": 12.0}   # the player opens: the odd coin is theirs
    from worldgod.money import total_coin
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned)


def test_a_party_of_computer_members_rolls_by_class_fit_and_is_never_asked(content):
    record, seat, world, dungeon, hero, mate = chest_run(content, "loot-cpu", seated=False, with_chests=[ITEM])
    assert not seat.asked
    if record["outcome"] != "cleared":
        pytest.skip("the run did not reach its chest")
    result = record["chest_loot"][0]
    for row in result["rolls"]:
        assert row["choice"] == loot.cpu_choice(row["fit"], False)


def test_a_chest_with_no_one_standing_to_open_it_has_a_line():
    from worldgod import loot
    for kind in ("gold", "item"):
        result = {"room": 2, "chest": 0, "epic": False, "members": [], "opener": None, "left_behind": True, "kind": kind}
        assert loot.line(result) == "A chest is left behind: no one is standing to open it."


# ---- supplies chests (T41): potions, a camp kit, a brood essence ---------------------------------------------------------------------------

POTIONS = {"kind": "supplies", "value": 24.0, "epic": False, "supply": {"item": "healing_potion", "label": "Healing potion", "count": 3, "grade": ""}}
ESSENCE = {"kind": "supplies", "value": 50.0, "epic": False, "supply": {"item": "brood_essence_F", "label": "Brood essence (F)", "count": 1, "grade": "F"}}


def test_a_computer_member_greeds_supplies_and_a_computer_party_only_needs_healing_potions():
    assert loot.supplies_choice(True, True) == "greed" and loot.supplies_choice(False, True) == "greed"
    assert loot.supplies_choice(True, False) == "need" and loot.supplies_choice(False, False) == "greed"


def test_supplies_are_named_plainly():
    from worldgod import chests
    assert chests.supply_label(POTIONS["supply"]) == "3 Healing potions"
    assert chests.supply_label({**POTIONS["supply"], "count": 1}) == "Healing potion"
    assert chests.supply_label({"item": "camp_kit", "label": "Camp kit", "count": 1}) == "Camp kit"
    assert chests.supply_label(ESSENCE["supply"]) == "Brood essence (F)"


def test_a_player_is_asked_to_claim_supplies_and_the_winner_gets_the_count_in_their_pack(content):
    record, seat, world, dungeon, hero, mate = chest_run(content, "loot-supplies", claim="need", with_chests=[POTIONS])
    if record["outcome"] != "cleared":
        pytest.skip("the run did not reach its chest")
    prompts = [p for p in seat.asked if p["room_kind"] == "loot"]
    assert [p["stage"] for p in prompts] == ["claim", "result"]
    item = prompts[0]["item"]
    assert item["label"] == "3 Healing potions" and item["category"] == "supplies" and item["fit"] == "supplies" and item["value"] == 24.0 and item["blurb"]
    shown = prompts[1]["result"]
    assert shown["kind"] == "supplies" and shown["label"] == "3 Healing potions" and shown["count"] == 3 and shown["winner"] == hero.id   # the player Needed, the computer member Greeded
    assert record["won"][0]["label"] == "3 Healing potions" and record["won"][0]["id"] == "healing_potion"
    assert hero.inventory.get("healing_potion", 0) >= 3 and "sold" not in record


def test_supplies_a_player_passes_on_go_to_the_computer_member_or_stay_in_the_dungeon(content):
    record, seat, world, dungeon, hero, mate = chest_run(content, "loot-supplies-pass", claim="pass", with_chests=[ESSENCE])
    if record["outcome"] != "cleared":
        pytest.skip("the run did not reach its chest")
    result = record["chest_loot"][0]
    assert result["kind"] == "supplies" and result["label"] == "Brood essence (F)"
    assert result["winner"] == mate.id and mate.inventory.get("brood_essence_F", 0) >= 1   # the computer member Greeds supplies, so it is theirs


def test_a_computer_party_needs_healing_potions_and_the_chest_costs_the_dungeon_nothing_more(content):
    record, seat, world, dungeon, hero, mate = chest_run(content, "loot-supplies-cpu", seated=False, with_chests=[POTIONS])
    if record["outcome"] != "cleared":
        pytest.skip("the run did not reach its chest")
    result = record["chest_loot"][0]
    assert result["kind"] == "supplies" and result["winner"] in (hero.id, mate.id) and result["need_won"]
    from worldgod.money import total_coin
    assert total_coin(world) == pytest.approx(world.coin_minted - world.coin_burned) and "sold" not in record   # supplies pay no coin: like an item, their value stays with the dungeon
