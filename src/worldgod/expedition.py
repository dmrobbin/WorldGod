"""Expeditions: a party of adventurers goes through a dungeon, room by room, and comes back.

Rules:
  - Only a party of people of the combat caste, from the same region, can go. Its rank is the lowest rank among its
    members (ranks.py). It may not enter a dungeon ranked above it.
  - Rooms are taken in order. An encounter is a fight (combat.py). A trap hurts everyone standing. A safe room
    (a camp) needs a camp kit to heal: one kit, carried by someone in the party, heals everyone in the room and is used
    up. Mana comes back for everyone, kit or no kit. A treasure room pays out its coin. The boss room
    ends the run if the party wins.
  - Hit points, potions and wounds carry from room to room and into the next run.
  - Every monster that falls gives experience to the fighters who are still standing, scaled by the dungeon's
    strength. A party that retreats keeps the experience it earned. Experience is paid to survivors at the end of
    the run, so a fighter who dies earns nothing from the run in which they died.
  - A fighter whose hit points run out is downed. A downed fighter who is not finished off is carried out with one
    hit point. A run that downs everyone is a wipe. A party that flees keeps the dungeon open.
  - When a run ends, each downed fighter may die (config `death_chance`). A death sets their power to zero, which
    the cycle's death step (succession.py) then records.
  - Clearing a dungeon promotes its survivors who share its rank, once they have enough such clears (ranks.py).
  - Loot the party carries out goes into the party's stash. Coin goes straight to those standing at the time.
"""
from __future__ import annotations

from . import dungeon_ops, instance, power, ranks
from .names import title_case
from .dungeon import foe_names, foes_of
from .combat import Combatant, camp_gain, combatant_of_monster, combatant_of_person, fight
from .model import Event, Party
from .rules import is_human


def rest_in_safe_room(world, combat_cfg: dict, fighters: list, people: dict, use_kit: bool = True) -> bool:
    """A safe room: one camp kit, carried by someone in the party, heals every fighter in it, and that kit is used up.
    Mana comes back for everyone, kit or no kit. Returns whether a kit was used. A party that chooses to keep its kit
    (use_kit False) rests without using one."""
    from .mana import rest as mana_rest
    item = combat_cfg["camp_item"]
    carrier = None if not use_kit else next(
        (people[f.key] for f in fighters if f.key in people and people[f.key].inventory.get(item, 0) >= 1), None)
    if carrier is not None:
        carrier.inventory[item] -= 1
        for f in fighters:
            f.hp += camp_gain(combat_cfg, f, has_kit=True)
    for f in fighters:
        if f.key in people:
            mana_rest(world, people[f.key])
    return carrier is not None


def party_is_fresh(fighters: list, people: dict) -> bool:
    """Whether everyone in `fighters` is at full hit points and full mana, so a rest would give them nothing. A person whose mana reads below zero has never
    spent any (full); a fighter with no mana pool has nothing to restore."""
    for f in fighters:
        if f.hp < f.max_hp - 1e-6:
            return False
        person = people.get(f.key)
        mp = f.mp if person is None or person.mp < 0 else min(person.mp, f.mp_max)
        if mp < f.mp_max - 1e-6:
            return False
    return True


def death_chance(content, person) -> float:
    """A downed fighter's chance of dying: the base chance if they have never changed class, and 1 / (offset +
    reclasses) after. The more they have been reclassed, the harder they are to kill."""
    cfg = content.config["dungeons"]
    reclasses = getattr(person, "reclasses", 0)
    if reclasses == 0:
        return cfg["death_chance"]
    return 1.0 / (cfg["death_reclass_offset"] + reclasses)


def _living_person(world, person_id: str):
    return world.npcs.get(person_id) or world.players.get(person_id)


def form_party(world, content, member_ids: list[str], party_id: str | None = None) -> Party:
    """Gather a party. Raises ValueError with the reason if the members cannot go together."""
    cfg = content.config["dungeons"]
    if not member_ids:
        raise ValueError("a party needs at least one member")
    if len(member_ids) > cfg["max_party"]:
        raise ValueError(f"a party holds at most {cfg['max_party']} people")
    members = []
    for pid in member_ids:
        person = _living_person(world, pid)
        if person is None:
            raise ValueError(f"{pid} is not living")
        if person.id in world.npcs and not is_human(world, person):
            raise ValueError(f"{person.name} is not a person")
        if "adventurer" not in person.tags and content.classes[person.cls].get("caste") != "combat":
            raise ValueError(f"{person.name} is a {person.cls}, not an adventurer or of the combat caste")
        members.append(person)
    regions = {p.region for p in members}
    if len(regions) > 1:
        raise ValueError("the party must form in one region")
    pid = party_id or f"party-{len(world.parties) + 1}"
    party = Party(id=pid, members=list(member_ids), region=regions.pop())
    world.parties[pid] = party
    return party


def run(world, content, dungeon, party: Party, rng, cycle: int, policy: dict | None = None) -> dict:
    """Send a party through a dungeon. Returns the record of the run (also kept in world.expeditions).

    policy holds the party's choices, given up front: "chests" is "open" (the default) or "skip" (a cleared room's chests
    are left where they are), and "camp" is "use" (the default) or "skip" (the party keeps its camp kit in a safe room)."""
    policy = policy or {}
    cfg = content.config["dungeons"]
    combat_cfg = content.config["combat"]
    dungeon.last_entered = cycle  # regeneration waits until no one has entered for rest_cycles
    record = {"cycle": cycle, "dungeon": dungeon.id, "theme": dungeon.theme, "party": party.id,
              "members": [], "outcome": "", "rooms_cleared": 0, "downed": [], "downed_ids": [], "died": [], "coin": 0.0,
              "loot": {}, "xp": 0.0, "dungeon_rank": dungeon.rank, "party_rank": "", "log": [], "rooms": []}

    members = [m for m in (_living_person(world, pid) for pid in party.members) if m is not None]
    record["members"] = [m.name for m in members]
    if dungeon.status != "open":
        record["outcome"] = "closed"
        return _finish(world, record)
    party_rank = ranks.party_rank(content, members)
    record["party_rank"] = party_rank
    if not members or ranks.index(content, dungeon.rank) > ranks.index(content, party_rank):
        record["outcome"] = "refused"
        record["log"].append(f"a party of rank {party_rank} may not enter a rank {dungeon.rank} dungeon")
        return _finish(world, record)

    from .chests import come_due
    due = come_due(world, content, dungeon, cycle)  # the first party in makes the dungeon's chests due
    if due["chests"]:
        record["chests"] = due["chests"]
        record["log"].append(f"{due['chests']} treasure chests are due ({due['coin']:.1f} coin of loot).")
    if due["debt"] > 1e-9:
        record["log"].append(f"{dungeon.god} cannot pay the full tax and is in debt.")

    fighters = {m.id: combatant_of_person(world, m, side="party") for m in members}
    people = {m.id: m for m in members}
    opened: list[tuple[int, dict, dict]] = []  # (room, chest, what the party's roll for it came to) from the rooms this run cleared, settled when the run ends
    downed: set[str] = set()
    xp_earned = {m.id: 0.0 for m in members}

    def standing() -> list[Combatant]:
        return [c for key, c in fighters.items() if key not in downed and c.hp > 0]

    def settle(key: str) -> None:
        """A fighter's hit points are kept on their person, so they carry into the next room and the next run."""
        person = people[key]
        person.hp = fighters[key].hp
        if fighters[key].hp <= 0 and key not in downed:
            downed.add(key)
            record["downed"].append(person.name)
            record["downed_ids"].append(key)
            record["log"].append(f"{person.name} is downed.")

    def snap(entry: dict) -> None:
        """The party's hit points after a room, for the run's room-by-room record."""
        entry["party_hp"] = [{"id": key, "name": people[key].name, "hp": round(fighters[key].hp, 2)}
                             for key in fighters if key in people]

    outcome = "cleared"
    sealed = False  # a castle room has been entered: no retreat from here
    from .combat import party_seat
    room_seat = party_seat(world, members)  # a seated member answers the questions a room asks; a CPU party is never asked
    for index, room in enumerate(dungeon.rooms):
        if room.locked:
            sealed = True
        if not standing():
            outcome = "wiped"
            break
        instance.note_room(world, party.id, index + 1, len(dungeon.rooms))  # the page's "room 3 of 5" while the party is in (a CPU party has no instance)
        entry = {"index": index, "kind": room.kind, "label": getattr(room, "label", room.kind),
                 "can_retreat": not sealed, "outcome": None, "fight": None, "chests": None, "camp": None,
                 "party_hp": []}
        record["rooms"].append(entry)
        if room.kind in ("encounter", "boss"):
            group = foes_of(room)  # the room's own monster first, then the foes that stand with it
            names = foe_names([f.label for f in group])
            if room_seat is not None and not sealed:  # the party may retreat here, so the seat decides: fight or retreat
                answer = room_seat.ask({"id": f"room-{index}", "kind": "room", "room": index, "room_kind": room.kind,
                                        "label": _names_text(names), "foes": names, "question": "fight or retreat",
                                        "options": ["fight", "retreat"]})
                if answer.get("choice") == "retreat":
                    entry["outcome"] = "retreated"
                    record["log"].append(f"The party retreats from the {room.label} without a fight.")
                    snap(entry)
                    outcome = "retreated"
                    break
            from .wild import RATING_LEVEL
            foe_keys = [f"{index}-foe" if n == 0 else f"{index}-foe-{n + 1}" for n in range(len(group))]  # the room's own monster keeps the plain key
            foes = [combatant_of_monster(f, key, name, level=RATING_LEVEL.get(dungeon.rank, 0), rank=dungeon.rank, content=content)  # a level for the line-up: the dungeon's rank as one
                    for f, key, name in zip(group, foe_keys, names)]
            from .combat import seated_controllers
            fighting = standing()
            live = {"log": [], "round": 0, "kind": "room", "where": f"{title_case(dungeon.theme)}, room {index + 1} of {len(dungeon.rooms)}", "expects_rewards": True}  # the fight's round and turn order, for the page's timeline
            result = fight(content, rng, fighting, foes, can_flee=not sealed, live=live,
                           controllers=seated_controllers(world, fighting, foes, can_flee=not sealed, live=live))  # a controlled member waits for their turn
            record["log"].extend(result.log)
            entry["fight"] = {"foe": _names_text(names), "foes": names, "winner": result.winner, "rounds": result.rounds}
            from . import lore
            for label in dict.fromkeys(f.label for f in group):  # a controlled member now knows each kind of foe a little better (once for each kind)
                kind = [(f, key) for f, key in zip(group, foe_keys) if f.label == label]
                lore.learn_foe(world, content, people, fighters, kind[0][0], any(key in result.fallen for _, key in kind))
            for key in fighters:
                if key in people and key in result.hp:
                    fighters[key].hp = result.hp[key]
                    people[key].mp = result.mp.get(key, people[key].mp)  # mana spent in the fight stays spent
                    record["abilities"] = record.get("abilities", 0) + result.abilities_used.get(key, 0)
                    if key in result.potions_used:
                        people[key].inventory[combat_cfg["potion_item"]] = max(
                            0, people[key].inventory.get(combat_cfg["potion_item"], 0) - result.potions_used[key])
                        fighters[key].potions = int(people[key].inventory.get(combat_cfg["potion_item"], 0))
                    settle(key)
            xp_before = dict(xp_earned)
            for f, foe_key in zip(group, foe_keys):
                if foe_key in result.fallen:  # a kill: its experience is one pool, divided evenly among those still standing (a party earns what one fighter would)
                    sharers = [key for key in fighters if key in people and fighters[key].hp > 0 and key not in downed]
                    for key in sharers:
                        xp_earned[key] += f.xp / len(sharers)
            for material, amount in result.loot.items():
                record["loot"][material] = record["loot"].get(material, 0.0) + amount
                party.stash[material] = party.stash.get(material, 0.0) + amount

            def paid_by_fight(coin_each: float = 0.0) -> None:  # what this fight paid, for the page's conclusion (the run pays the experience when it ends)
                from .combat import set_rewards
                set_rewards(live, content, people, {k: xp_earned[k] - xp_before[k] for k in xp_earned}, coin={k: coin_each for k in people},
                            owed=dict(xp_earned), when="run_end")
            if result.winner != "party":
                paid_by_fight()  # a flight or a defeat pays what had fallen before it
            if result.winner == "fled":
                outcome = "retreated"
                entry["outcome"] = "retreated"
                snap(entry)
                break
            if result.winner == "foes":
                outcome = "wiped"
                entry["outcome"] = "wiped"
                snap(entry)
                break
            entry["outcome"] = "won"
            record["rooms_cleared"] += 1
            if room.kind == "boss":
                recipients = [people[c.key] for c in standing() if c.key in people]
                paid = dungeon_ops.pay_out(world, content, dungeon, room.coin, recipients, f"loot from {dungeon.id}")
                record["coin"] += paid
                record["log"].append(f"The {room.label} falls. {paid:.1f} coin is paid out.")
                paid_by_fight(paid / len(recipients) if recipients else 0.0)
            else:
                paid_by_fight()
        elif room.kind == "trap":
            for c in standing():
                c.hp = max(0.0, c.hp - room.damage)
                settle(c.key)
            record["log"].append(f"A trap springs on the party for {room.damage:.1f} each.")
            entry["outcome"] = "trap"
            entry["damage"] = room.damage
            record["rooms_cleared"] += 1
        elif room.kind == "camp":  # a safe room: a camp kit heals everyone in it
            here = standing()
            use_kit = policy.get("camp", "use") == "use"
            if party_is_fresh(here, people):  # a rest would give no one anything: it is not offered, a camp kit is not spent, and no one is asked
                entry["camp"] = {"choice": "none", "kit_used": False, "fresh": True}
                entry["outcome"] = "fresh"
                record["log"].append("The party reaches a safe room. Everyone is fresh, so there is nothing to rest from.")
            else:
                if room_seat is not None:  # the seat decides for this room: use or skip the camp kit
                    answer = room_seat.ask({"id": f"room-{index}-camp", "kind": "room", "room": index, "room_kind": "camp",
                                            "label": room.label, "question": "use or skip the camp kit",
                                            "options": ["use", "skip"]})
                    use_kit = answer.get("choice") != "skip"
                used = rest_in_safe_room(world, combat_cfg, here, people, use_kit=use_kit)
                entry["camp"] = {"choice": "use" if use_kit else "skip", "kit_used": used}
                entry["outcome"] = "rested"
                for c in here:
                    settle(c.key)
                if not use_kit:
                    record["log"].append("The party rests in a safe room and keeps its camp kit.")
                else:
                    record["log"].append("The party rests in a safe room. A camp kit is used up and everyone is healed."
                                         if used else "The party rests in a safe room, but no one carries a camp kit.")
            record["rooms_cleared"] += 1
        elif room.kind == "treasure":
            recipients = [people[c.key] for c in standing() if c.key in people]
            paid = dungeon_ops.pay_out(world, content, dungeon, room.coin, recipients,
                                       f"treasure from {dungeon.id}")
            record["coin"] += paid
            record["log"].append(f"The party finds {paid:.1f} coin.")
            entry["outcome"] = "treasure"
            entry["coin"] = paid
            record["rooms_cleared"] += 1
        chest_count = len(room.chests)
        chests_open = policy.get("chests", "open") == "open"
        if chest_count and room_seat is not None:  # the seat decides for this room: open or skip
            answer = room_seat.ask({"id": f"room-{index}-chests", "kind": "room", "room": index,
                                    "room_kind": "chests", "label": room.label, "question": "open or skip the chests",
                                    "options": ["open", "skip"]})
            chests_open = answer.get("choice") != "skip"
        if chest_count:
            entry["chests"] = ({"opened": chest_count, "skipped": 0} if chests_open
                               else {"opened": 0, "skipped": chest_count})
        if chests_open:
            here = [people[c.key] for c in standing() if c.key in people]
            me = next((p for p in here if getattr(p, "controlled_by", "")), None)
            _open_room_chests(world, content, dungeon, party, cycle, room, index, opened, record, here,
                              room_seat if me is not None else None, me, getattr(room, "label", room.kind))
        snap(entry)  # the party's hit points once the room is done

    if outcome == "wiped":  # the chests go back to the rooms they came from; the dungeon keeps them
        for index, chest, _ in opened:
            dungeon.rooms[index].chests.append(chest)
        record["log"].append("The party is wiped out: the chests it had opened go back to their rooms.")
    else:
        _settle_chests(world, content, dungeon, opened, [people[m.id] for m in members if m.id in people], record, party)
    if outcome == "cleared":
        dungeon.status = "cleared"
        back = dungeon_ops.collapse(world, dungeon, f"{dungeon.id} is cleared")
        record["log"].append(f"{dungeon.id} is cleared. {back:.1f} power returns to its god.")
    record["outcome"] = outcome

    for key in list(downed):  # a downed fighter may not survive the trip out
        person = people[key]
        if rng.random() < death_chance(content, person):
            person.cause_of_harm = f"from wounds taken in the {dungeon.theme.replace('_', ' ')} dungeon"
            person.power = 0.0
            record["died"].append(person.name)
            record["log"].append(f"{person.name} dies of their wounds.")
        else:
            person.hp = max(1.0, person.hp)
    survivors = [m for m in members if m.power > 0]
    for person in survivors:  # experience is paid out now, to those who came out alive
        if xp_earned[person.id] > 0:
            world.pending_xp.append((person.id, xp_earned[person.id], "", 1.0))
            record["xp"] += xp_earned[person.id]
        if outcome == "cleared" and person.rank == dungeon.rank:
            person.clears += 1
            if ranks.promote_if_due(content, person):
                record["log"].append(f"{person.name} is promoted to rank {person.rank}.")
                world.events.append(Event(cycle=cycle, kind="rank", actor=person.id,
                                          text=f"{person.name} is promoted to rank {person.rank}."))
    # what each member came out with, for the result summary (runsummary.py); read only, nothing in the simulation looks at these
    record["xp_by"] = {person.id: round(xp_earned[person.id], 2) for person in survivors}
    record["hurt"] = [person.name for person in survivors if person.id not in downed and fighters[person.id].hp < fighters[person.id].max_hp - 1e-6]
    return _finish(world, record)


def _names_text(names: list[str]) -> str:
    """A room's foes in words: "Skeleton", "Skeleton and Ghoul", "Skeleton Knight, Skeleton A and Skeleton B"."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _open_room_chests(world, content, dungeon, party, cycle: int, room, index: int, opened: list, record: dict, standing: list,
                      seat, me, room_label: str) -> None:
    """A cleared room gives up its chests to the run: the members standing share each one (loot.py: gold split, items rolled for, the
    player asked through the seat), and it is settled when the run ends."""
    from . import loot
    if room.chests:
        record["log"].append(f"The party opens {len(room.chests)} chest{'s' if len(room.chests) != 1 else ''}.")
    for n, chest in enumerate(room.chests):
        result = loot.resolve(world, content, dungeon, party, cycle, index, n, chest, standing, room_label, seat=seat, me=me)
        record["log"].append(loot.line(result))
        record.setdefault("chest_loot", []).append(result)
        opened.append((index, chest, result))
    room.chests = []


def _settle_chests(world, content, dungeon, opened: list, members: list, record: dict, party) -> None:
    """Settle what a run opened, as the party shared it when each chest opened (loot.py). Gold is paid from the dungeon's treasury to
    the members who were standing, in whole coins, the remainder to the opener. A won item is given to its winner as a piece of gear
    (its value stays in the dungeon's treasury, which goes back to its god when the dungeon closes). An item everyone passed on is left
    behind: its chest goes back to its room and the dungeon keeps it."""
    from . import loot
    by_id = {p.id: p for p in members}
    for index, chest, result in opened:
        if result.get("kind") == "gold":
            recipients = [by_id[row["id"]] for row in result.get("split", []) if row["id"] in by_id]
            opener = by_id.get(result.get("opener"))
            paid = dungeon_ops.pay_out(world, content, dungeon, chest["value"], recipients, f"chest gold from {dungeon.id}", opener=opener) if recipients else 0.0
            record["coin"] += paid
            if paid < chest["value"] - 1e-6:
                record["log"].append(f"The dungeon can only pay {paid:.1f} of the chest's {chest['value']:.1f} gold.")
        elif result.get("winner"):
            piece = loot.award(world, content, dungeon, chest, result)
            record.setdefault("won", []).append({"id": piece.id, "label": result["label"], "winner": result["winner"], "winner_name": result["winner_name"],
                                                 "grade": result["grade"], "value": result["value"]})
        else:
            dungeon.rooms[index].chests.append(chest)  # no one wanted it: the dungeon keeps it


def _finish(world, record: dict) -> dict:
    world.expeditions.append(record)
    world.events.append(_event(record))
    return record


def _event(record: dict):
    text = (f"Party {record['party']} (rank {record['party_rank'] or '-'}) went into {record['dungeon']} "
            f"(rank {record['dungeon_rank']}): {record['outcome']}, {record['rooms_cleared']} rooms cleared, "
            f"{record['xp']:.0f} experience, {record['coin']:.1f} coin.")
    return Event(cycle=record["cycle"], kind="expedition", text=text)
