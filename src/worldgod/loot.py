"""Chest loot: how a party shares what a chest holds (docs/PLAYTEST_FIXES.md, P7).

When a party opens a chest the whole party is in on it:

  gold   is split evenly in whole coins among the members who are standing. What does not divide (the remainder, and any
         fraction of a coin) goes to the opener, who is the party's player if it has one, else its first member standing.
  supplies (a count of potions, a camp kit or a brood essence) are rolled for like an item and go into the winner's pack; a computer member Greeds them, but a party of computer
         members only Needs healing potions.
  items  are rolled for, MMO style. Each standing member says Need, Greed or Pass. Everyone who did not pass rolls a d100; any Need
         beats any Greed, and within the winning kind the highest roll wins. A tie is rolled again among the tied. If everyone
         passes the item is left behind: the chest goes back to its room and the dungeon keeps it (it is not given to the opener).

A player says their choice in the loot pop-up (the run waits for it, as a fight waits for a turn). A computer member chooses by class fit:
  - with a player in the party a computer member never says Need: Greed for a piece that is an upgrade for their class, else Pass;
  - in a party of computer members only: Need for an upgrade for their class, Greed for a piece their class can wear but that is no
    upgrade, Pass for a piece their class may not use.
Every roll is seeded from the world's seed, the dungeon, the party, the cycle, the room and the chest, so a run is repeatable.
The roll is made when the chest opens; the winners are given their pieces and the coin is paid when the run ends, and a party that is
wiped loses both (its chests go back to their rooms).
"""
from __future__ import annotations

import math
import random

from . import gear
from .model import Gear
from .money import coins

NEED, GREED, PASS = "need", "greed", "pass"
DIE = 100


def split_gold(value: float, count: int) -> tuple[float, float]:
    """(each member's share, the opener's share) of a gold chest: whole coins to all, the remainder to the opener."""
    if count <= 0:
        return 0.0, 0.0
    share = float(math.floor(value / count + 1e-9))
    return share, round(value - share * (count - 1), 4)


def opener_of(people: list):
    """Who opens the chest: the player if the party has one standing, else the first member standing (party order)."""
    for person in people:
        if getattr(person, "controlled_by", ""):
            return person
    return people[0] if people else None


def piece_of(world, item: dict) -> Gear:
    """A chest's item as a piece of gear that belongs to no one yet (for its value and for who can use it)."""
    info = gear.category_info(world.content, item["category"])
    return Gear(id="loot", kind=info["kind"], category=item["category"], slot=info["slot"], material=item["material"],
                quality=item["grade"], region="", owner=None, enhancement=item.get("enhancement", 0), name=info.get("label", ""))


def fit_of(world, person, piece: Gear) -> str:
    """How the piece suits this person's class: "upgrade" (they may use it and it is better than what they wear in its slot, or the
    slot is empty), "usable" (they may use it, but it is no better), or "forbidden" (their class may not use it)."""
    content = world.content
    if gear.forbidden(content, person, piece.category) or piece.slot not in content.config["gear"]["slots"]:
        return "forbidden"
    mine = gear.proficiency(content, person, piece) * gear.value(world, piece)
    worn = gear.worn(world, person.id, piece.slot)
    now = gear.proficiency(content, person, worn) * gear.value(world, worn) if worn is not None else 0.0
    return "upgrade" if mine > now + 1e-9 else "usable"


def supplies_choice(potion: bool, player_in_party: bool) -> str:
    """A computer member's say on a supplies chest: Greed, except that a party of computer members only Needs healing potions."""
    return NEED if potion and not player_in_party else GREED


def cpu_choice(fit: str, player_in_party: bool) -> str:
    if player_in_party:
        return GREED if fit == "upgrade" else PASS  # a computer member never needs while a player is in the party
    return NEED if fit == "upgrade" else GREED if fit == "usable" else PASS


def roll_for(rng: random.Random, choices: dict[str, str], order: list[str]) -> tuple[list[dict], str | None]:
    """Roll for one item. `choices` is member id to Need/Greed/Pass, `order` the members in party order. Returns the rolls
    ({"id", "choice", "roll"} for everyone who did not pass, tie-break rolls marked "again") and the winner's id, or None if all passed."""
    rolls = [{"id": pid, "choice": choices[pid], "roll": rng.randint(1, DIE)} for pid in order if choices[pid] != PASS]
    rows = {r["id"]: r for r in rolls}
    pool = [r["id"] for r in rolls if r["choice"] == NEED] or [r["id"] for r in rolls if r["choice"] == GREED]
    if not pool:
        return rolls, None
    while True:
        best = max(rows[pid]["roll"] for pid in pool)
        tied = [pid for pid in pool if rows[pid]["roll"] == best]
        if len(tied) == 1:
            return rolls, tied[0]
        for pid in tied:  # a tie is rolled again among those tied (shown as a second roll)
            again = rng.randint(1, DIE)
            rows[pid]["again"] = rows[pid].get("again", []) + [again]
            rows[pid]["roll"] = again
        pool = tied


def resolve(world, content, dungeon, party, cycle: int, index: int, n: int, chest: dict, standing: list, room_label: str, seat=None, me=None) -> dict:
    """Share one chest among the members standing (`standing`: their persons, in party order). `seat` and `me` are the player's seat and
    person when the party has a player the page can ask. Returns the result: what the pop-up shows and what the run settles."""
    names = {p.id: p.name for p in standing}
    result = {"room": index, "chest": n, "epic": bool(chest.get("epic")), "members": [{"id": p.id, "name": p.name} for p in standing],
              "opener": None, "left_behind": False}
    if not standing:
        result.update(kind=chest["kind"], left_behind=True)
        return result
    opener = opener_of(standing)
    result["opener"] = opener.id
    player_in = any(getattr(p, "controlled_by", "") for p in standing)
    if chest["kind"] == "gold":
        share, extra = split_gold(chest["value"], len(standing))
        result.update(kind="gold", value=round(chest["value"], 1), share=share, opener_share=extra,
                      split=[{"id": p.id, "name": p.name, "amount": extra if p.id == opener.id else share} for p in standing])
        if seat is not None:
            _tell(seat, party, index, n, "result", result, room_label)
        return result
    if chest["kind"] == "supplies":
        return _resolve_supplies(world, content, dungeon, party, cycle, index, n, chest, standing, room_label, result, names, player_in, seat, me)
    if chest["kind"] == "spell":
        return _resolve_spell(world, content, dungeon, party, cycle, index, n, chest, standing, room_label, result, names, player_in, seat, me)
    if chest.get("prize") and not chest.get("item"):   # the Proving Halls' boss prize (halls.py): the chest holds only its tier until it is opened, and the piece is drawn now
        from . import halls
        chest["item"] = halls.prize_item(world, content, chest["rank"], random.Random(f"{world.seed}:prize:{dungeon.id}:{party.id}:{cycle}:{index}:{n}"), standing)
    item = chest["item"]
    piece = piece_of(world, item)
    label = gear.label(piece)
    choices, fits = {}, {}
    for person in standing:
        fits[person.id] = fit_of(world, person, piece)
        choices[person.id] = cpu_choice(fits[person.id], player_in)
    if seat is not None and me is not None and me.id in choices:
        worn = gear.worn(world, me.id, piece.slot)
        prompt = {"id": f"{party.id}-{index}-loot-{n}-claim", "kind": "room", "room": index, "room_kind": "loot", "stage": "claim", "label": room_label,
                  "question": "claim " + label, "options": [NEED, GREED, PASS], "default": PASS,
                  "item": {"label": label, "category": (gear.category_info(world.content, item["category"]).get("label") or item["category"].replace("_", " ")).lower(), "grade": item["grade"], "value": round(chest["value"], 1),
                           "epic": bool(chest.get("epic")), "slot": piece.slot.replace("_", " "), "wearing": gear.label(worn) if worn is not None else "",
                           "fit": fits[me.id]},
                  "members": [{"id": p.id, "name": p.name, "you": p.id == me.id} for p in standing]}
        answer = seat.ask(prompt)
        choices[me.id] = answer.get("choice") if answer.get("choice") in (NEED, GREED, PASS) else PASS
    rng = random.Random(f"{world.seed}:loot:{dungeon.id}:{party.id}:{cycle}:{index}:{n}")
    rolls, winner = roll_for(rng, choices, [p.id for p in standing])
    rows = {r["id"]: r for r in rolls}
    result.update(kind="item", label=label, category=item["category"], material=item["material"], grade=item["grade"], enhancement=item.get("enhancement", 0),
                  value=round(chest["value"], 1), winner=winner, winner_name=names.get(winner, ""), left_behind=winner is None,
                  need_won=bool(winner and choices[winner] == NEED),
                  rolls=[{"id": p.id, "name": p.name, "choice": choices[p.id], "fit": fits[p.id], "roll": rows[p.id]["roll"] if p.id in rows else None,
                          "again": rows[p.id].get("again", []) if p.id in rows else [], "won": p.id == winner} for p in standing])
    if seat is not None:
        _tell(seat, party, index, n, "result", result, room_label)
    return result


def _resolve_supplies(world, content, dungeon, party, cycle, index, n, chest, standing, room_label, result, names, player_in, seat, me) -> dict:
    """A supplies chest (potions, a camp kit, a brood essence: chests.py) is rolled for like a piece of gear. The winner is given the count in their pack. A computer member
    Greeds it, except that a party of computer members only Needs healing potions; a player says Need, Greed or Pass in the pop-up."""
    from . import chests
    supply = chest["supply"]
    label = chests.supply_label(supply)
    potion = supply["item"] == content.config["combat"]["potion_item"]
    choices, fits = {}, {}
    for person in standing:
        fits[person.id] = "supplies"
        choices[person.id] = supplies_choice(potion, player_in)
    if seat is not None and me is not None and me.id in choices:
        prompt = {"id": f"{party.id}-{index}-loot-{n}-claim", "kind": "room", "room": index, "room_kind": "loot", "stage": "claim", "label": room_label,
                  "question": "claim " + label, "options": [NEED, GREED, PASS], "default": PASS,
                  "item": {"label": label, "category": "supplies", "grade": supply.get("grade", ""), "value": round(chest["value"], 1), "epic": False, "slot": "", "wearing": "",
                           "fit": "supplies", "blurb": chests.supply_blurb(content, supply), "count": supply["count"]},
                  "members": [{"id": p.id, "name": p.name, "you": p.id == me.id} for p in standing]}
        answer = seat.ask(prompt)
        choices[me.id] = answer.get("choice") if answer.get("choice") in (NEED, GREED, PASS) else PASS
    rng = random.Random(f"{world.seed}:loot:{dungeon.id}:{party.id}:{cycle}:{index}:{n}")
    rolls, winner = roll_for(rng, choices, [p.id for p in standing])
    rows = {r["id"]: r for r in rolls}
    result.update(kind="supplies", label=label, item_id=supply["item"], count=int(supply["count"]), category="supplies", material="", grade=supply.get("grade", ""), enhancement=0,
                  value=round(chest["value"], 1), winner=winner, winner_name=names.get(winner, ""), left_behind=winner is None, need_won=bool(winner and choices[winner] == NEED),
                  rolls=[{"id": p.id, "name": p.name, "choice": choices[p.id], "fit": fits[p.id], "roll": rows[p.id]["roll"] if p.id in rows else None,
                          "again": rows[p.id].get("again", []) if p.id in rows else [], "won": p.id == winner} for p in standing])
    if seat is not None:
        _tell(seat, party, index, n, "result", result, room_label)
    return result


def _resolve_spell(world, content, dungeon, party, cycle, index, n, chest, standing, room_label, result, names, player_in, seat, me) -> dict:
    """A spell book or a scroll is rolled for like a piece of gear. Only a player's character reads a book or casts from a scroll (a computer member
    has no use for either), so a party of computer members leaves it where it lies. A player Needs a book that teaches them something and Greeds a
    scroll; a book they already know can be Greeded to sell."""
    from . import spellbooks
    item_id = chest["item_id"]
    kind, spell = spellbooks.parse(content, item_id)
    label = spellbooks.label(content, item_id)
    choices, fits = {}, {}
    for person in standing:
        player = bool(getattr(person, "controlled_by", ""))
        known = spell in person.known_spells
        fits[person.id] = "scroll" if kind == "scroll" else ("known" if known else "new")
        choices[person.id] = (NEED if fits[person.id] == "new" else GREED) if player else PASS
    if seat is not None and me is not None and me.id in choices:
        prompt = {"id": f"{party.id}-{index}-loot-{n}-claim", "kind": "room", "room": index, "room_kind": "loot", "stage": "claim", "label": room_label,
                  "question": "claim " + label, "options": [NEED, GREED, PASS], "default": PASS,
                  "item": {"label": label, "category": "spell " + kind, "grade": content.spells[spell]["tier"], "value": round(spellbooks.price(content, item_id), 1),
                           "epic": False, "slot": "", "wearing": "", "fit": fits[me.id], "spell": spell},
                  "members": [{"id": p.id, "name": p.name, "you": p.id == me.id} for p in standing]}
        answer = seat.ask(prompt)
        choices[me.id] = answer.get("choice") if answer.get("choice") in (NEED, GREED, PASS) else PASS
    rng = random.Random(f"{world.seed}:loot:{dungeon.id}:{party.id}:{cycle}:{index}:{n}")
    rolls, winner = roll_for(rng, choices, [p.id for p in standing])
    rows = {r["id"]: r for r in rolls}
    result.update(kind="spell", label=label, item_id=item_id, category="spell " + kind, material="", grade=content.spells[spell]["tier"], enhancement=0,
                  value=round(spellbooks.price(content, item_id), 1), winner=winner, winner_name=names.get(winner, ""), left_behind=winner is None,
                  need_won=bool(winner and choices[winner] == NEED),
                  rolls=[{"id": p.id, "name": p.name, "choice": choices[p.id], "fit": fits[p.id], "roll": rows[p.id]["roll"] if p.id in rows else None,
                          "again": rows[p.id].get("again", []) if p.id in rows else [], "won": p.id == winner} for p in standing])
    if seat is not None:
        _tell(seat, party, index, n, "result", result, room_label)
    return result


def _tell(seat, party, index: int, n: int, stage: str, result: dict, room_label: str) -> None:
    """Show the player what came of the chest (every roll and who won) and wait for them to go on."""
    seat.ask({"id": f"{party.id}-{index}-loot-{n}-{stage}", "kind": "room", "room": index, "room_kind": "loot", "stage": stage, "label": room_label,
              "question": "the chest's loot", "options": ["continue"], "default": "continue", "result": result})


def award(world, content, dungeon, chest: dict, result: dict) -> Gear | None:
    """Give a won item to its winner as a piece of gear (stowed: it is theirs to put on). Returns the piece. A won spell book or scroll goes into the
    winner's pack instead (spellbooks.give), and so do won supplies (their count of the item); no piece comes back."""
    if result.get("kind") == "spell" and result.get("winner"):
        from . import spellbooks
        winner = world.npcs.get(result["winner"])
        if winner is not None:
            if winner.inventory is None:
                winner.inventory = {}
            spellbooks.give(winner, result["item_id"])
        return None
    if result.get("kind") == "supplies" and result.get("winner"):   # a won supplies chest goes into the winner's pack, as buying it would
        winner = world.npcs.get(result["winner"])
        if winner is not None:
            if winner.inventory is None:
                winner.inventory = {}
            winner.inventory[result["item_id"]] = winner.inventory.get(result["item_id"], 0.0) + float(result["count"])
        return None
    if result.get("kind") != "item" or not result.get("winner"):
        return None
    zone = world.zones.get(dungeon.zone)
    winner = world.npcs.get(result["winner"])
    region = zone.region if zone is not None else (winner.region if winner is not None else "")
    item = gear.make_item(world, region, result["category"], result["material"], result["grade"], owner=result["winner"])
    item.enhancement = result.get("enhancement", 0)
    item.stowed = True
    return item


def line(result: dict) -> str:
    """One line for the run's log."""
    if not result.get("members"):   # no one standing to open it: it is left where it lies
        return "A chest is left behind: no one is standing to open it." + (" (epic)" if result.get("epic") else "")
    if result.get("kind") == "gold":
        return f"A chest holds {coins(result['value'])} gold: {coins(result['share'])} each, {coins(result['opener_share'])} to the opener." + (" (epic)" if result.get("epic") else "")
    if result.get("left_behind"):
        return f"A chest holds {result['label']}. Everyone passes: it is left behind."
    how = "Need" if result["need_won"] else "Greed"
    return f"A chest holds {result['label']}{' (epic)' if result.get('epic') else ''}. {result['winner_name']} wins it ({how}, rolled {next(r['roll'] for r in result['rolls'] if r['won'])})."
