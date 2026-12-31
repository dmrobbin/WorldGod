"""Expeditions: a party of adventurers goes through a dungeon, room by room, and comes back.

Rules:
  - Only a party of people of the combat caste, from the same region, can go. Its rank is the lowest rank among its
    members (ranks.py). A dungeon ranked above it is entered with a DANGER warning, not refused.
  - A dungeon is a map (maps.py): the party starts in the start room and chooses the next room from the doors of the one it is in. Members vote
    (with a player in the party only the players vote, and the computer members' favourites are only suggestions); the most votes wins and a tie is a
    coin flip. The way out is the start room: walk back to it and retreat (a castle's sealed rooms shut behind the party, so there is none from
    there). A computer party that is badly hurt heads back to the start by the same rule. A dungeon with no map (a save made before maps) is a line of
    rooms taken in order, with a fight-or-retreat question at each fight.
  - A room is met the first time the party enters it, whatever it holds, in this order: a trap hurts everyone standing, then monsters are a
    fight (combat.py), then treasure pays out its coin, then the chests are opened. A safe room (a camp) needs a camp kit to heal: one kit,
    carried by someone in the party, heals everyone in the room and is used up. Mana comes back for everyone, kit or no kit. The boss, in
    the end zone, ends the run if the party wins.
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

import logging
import random

from . import dungeon_ops, instance, maps, party_scaling, power, ranks, spellbooks, xp_rules
from .names import title_case
from .dungeon import foe_names, foes_of, has_hoard, has_trap, stage_rating

# The run trace: one INFO line for each room entered, fight, move and exit, so a run's path can be read back in a console. Not player-facing (that is record["log"]).
trace = logging.getLogger("worldgod.trace")
from .wild import line_label, line_tag
from .combat import Combatant, camp_gain, combatant_of_monster, combatant_of_person, fight
from .model import Event, Party
from .money import coins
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
    person = world.npcs.get(person_id) or world.players.get(person_id)
    if person is None and "-pack-" in person_id:   # a member of a player's monster's pack (monster_pack.py) is on the player, not in the world
        from .monster_pack import member_of
        person = member_of(world, person_id)
    return person


def form_party(world, content, member_ids: list[str], party_id: str | None = None) -> Party:
    """Gather a party. Raises ValueError with the reason if the members cannot go together."""
    cfg = content.config["dungeons"]
    if not member_ids:
        raise ValueError("a party needs at least one member")
    most = content.config["party"]["max_size"]
    if len(member_ids) > most:
        raise ValueError(f"a party holds at most {most} people")
    members = []
    for pid in member_ids:
        person = _living_person(world, pid)
        if person is None:
            raise ValueError(f"{pid} is not living")
        if person.id in world.npcs and not is_human(world, person):
            raise ValueError(f"{person.name} is not a person")
        if "adventurer" not in person.tags and content.classes[person.cls].get("caste") not in (content.config.get("companions") or {}).get("castes", ["combat"]):
            raise ValueError(f"{person.name} is a {person.cls}, not an adventurer or of a caste that goes into dungeons (companions.castes)")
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
    are left where they are), and "camp" is "use" (the default) or "skip" (the party keeps its camp kit in a safe room).

    A labyrinth's run (docs/LABYRINTHS.md, the Depths) has policy["labyrinth"] = {"cleared": set of room numbers, "cause", "where"}: the dungeon is a floor that is
    not in the world (a god made no part of it and no treasury backs it), so nothing is paid from a treasury, no chest is rolled, no rank is asked or promoted, and
    clearing it collapses nothing. A room cleared earlier the same day is walked through (it holds nothing), a room cleared in this run is added to the set, and the
    party may leave from any room that is not sealed. `record["kills"]` lists the rating of each foe beaten, for what a monster earns from them."""
    policy = policy or {}
    lab = policy.get("labyrinth")
    cfg = content.config["dungeons"]
    combat_cfg = content.config["combat"]
    dungeon.last_entered = cycle  # regeneration waits until no one has entered for rest_cycles
    record = {"cycle": cycle, "dungeon": dungeon.id, "theme": dungeon.theme, "party": party.id,
              "members": [], "outcome": "", "rooms_cleared": 0, "downed": [], "downed_ids": [], "died": [], "coin": 0.0,
              "loot": {}, "xp": 0.0, "dungeon_rank": dungeon.rank, "party_rank": "", "log": [], "rooms": []}

    if lab is not None:
        record["labyrinth"] = True  # the world is told nothing of it (_finish)
    members = [m for m in (_living_person(world, pid) for pid in party.members) if m is not None]
    record["members"] = [m.name for m in members]
    if dungeon.status != "open":
        record["outcome"] = "closed"
        return _finish(world, record)
    party_rank = ranks.party_rank(content, members)
    record["party_rank"] = party_rank
    if not members:  # rank and party size are warnings (refusals.entry_warnings), not a refusal
        record["outcome"] = "refused"
        record["log"].append("a party needs at least one member")
        return _finish(world, record)

    from .chests import come_due
    due = come_due(world, content, dungeon, cycle) if lab is None else {"chests": 0, "coin": 0.0, "debt": 0.0}  # the first party in makes the dungeon's chests due (a labyrinth has none)
    if due["chests"]:
        record["chests"] = due["chests"]
        record["log"].append(f"{due['chests']} treasure chests are due ({coins(due['coin'])} coin of loot).")
    if due["debt"] > 1e-9:
        record["log"].append(f"{dungeon.god} cannot pay the full tax and is in debt.")

    fighters = {m.id: combatant_of_person(world, m, side="party") for m in members}
    carried: dict[str, list] = {}   # the damage a monster carried in from Explore, kept so a fighter made again after a level-up has it too
    if lab is not None and lab.get("what"):   # what a monster carries from Explore (a poison, a pool's blessing, a warden studied) lands on it as the run begins (explore.py)
        from . import explore
        for m in members:
            if getattr(m, "controlled_by", "") and (getattr(m, "depths", None) or {}).get("effects"):
                carried[m.id] = [e for e in explore.apply_effects(content, m, fighters[m.id], lab["what"]) if e.get("damage")]
    if lab is not None and lab.get("carry"):   # what an adventurer carries from the Halls' Explore (a blessing, a curse) lands on them as the run begins (halls_explore.py)
        from . import explore_core
        for m in members:
            for eff in lab["carry"].get(m.id, ()):
                explore_core.apply_effect(fighters[m.id], eff)
                if eff.get("damage"):
                    carried.setdefault(m.id, []).append(eff)
    people = {m.id: m for m in members}
    opened: list[tuple[int, dict, dict]] = []  # (room, chest, what the party's roll for it came to) from the rooms this run cleared, settled when the run ends
    downed: set[str] = set()
    xp_earned = {m.id: 0.0 for m in members}
    xp_extra = {m.id: 0.0 for m in members}   # of that, what the punch-up bonus added (xp_rules.punch_up_mult): a player's kill of a foe above their level pays more

    def foe_level(f) -> int:
        """The level a foe is shown at: a line's stage at its own level, a flat-stat monster at the level of its dungeon's rank in a line-up (wild.RATING_LEVEL)."""
        from .wild import RATING_LEVEL
        return int(f.level) if getattr(f, "line", "") else RATING_LEVEL.get(dungeon.rank, 0)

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
    levels_seen = {m.id: m.level for m in members}   # each member's level as their fighter was made (a seated run pays after each fight, so a level can come mid-run)

    def pay_now(owed: dict) -> dict:
        """A seated run (a player's party) pays each fight's experience as soon as the fight is over, and it stays paid whatever comes after: a wipe, a death on the
        way out. {id: experience} in; {id: the levels reached} out. A member who reaches a level is made again as a fighter (`refresh`). A computer's run pays
        its survivors when it ends instead (below), so the stream of every unseated run is as it was."""
        from .cycle import _grant_xp
        before = {key: people[key].level for key in owed if key in people}
        paying = {key for key, amount in owed.items() if amount > 1e-9 and key in people}
        for key in paying:
            world.pending_xp.append((key, owed[key], "", 1.0))
            record["xp"] += owed[key]
        if paying:
            _grant_xp(world, content, cycle, only=paying)
        out = {key: list(range(before[key] + 1, people[key].level + 1)) for key in before}
        for key in paying:
            if people[key].level != levels_seen[key]:
                refresh(key)
        return out

    def refresh(key: str) -> None:
        """A member who has gained a level fights the next room as who they are now: new hit points and mana pools, stats, blows, skills and passives. What they
        carry stays as it is (hit points, mana, statuses, potions, the damage a monster brought in), and nothing is healed: a level raises the pools, not what is in them."""
        old, person = fighters[key], people[key]
        levels_seen[key] = person.level
        person.hp, person.mp = old.hp, old.mp
        new = combatant_of_person(world, person, side="party")
        new.hp, new.mp = min(old.hp, new.max_hp), min(old.mp, new.mp_max)
        new.status, new.potions = old.status, old.potions
        for eff in carried.get(key, ()):
            from . import explore
            explore.apply_effect(new, {"damage": eff["damage"]})
        fighters[key] = new
    mapped = maps.is_mapped(dungeon)  # a dungeon made before maps is a line of rooms, played in order
    map_cfg = cfg.get("map") or {}
    entered: set[int] = set()  # the rooms the party has been in (each is met once, the first time)
    record["path"] = []  # the rooms the party went through, in order (a map: the way it walked, backtracking and all)
    told: list[str] = []  # what happened in the room the party has just met, in a line each, for the map's "which way" question
    slain: dict[int, set] = {}  # a room the party fled from (a player's party on a map): the foes already beaten there, who stay beaten when it tries the room again
    sprung: set[int] = set()    # and the rooms whose trap has already gone off

    def play_room(index: int, room) -> str | None:
        """Meet everything in a room, in order: the trap first, then the monsters, then the treasure (and the chests last). Returns None when the party carries on,
        or "wiped" / "retreated" when the run ends here."""
        nonlocal sealed
        if room.locked:
            sealed = True
        if not standing():
            return "wiped"
        entered.add(index)
        record["path"].append(index)
        trace.info("%s | party %s | enter room %d (%s, %s)%s", dungeon.id, party.id, index, room.kind, getattr(room, "label", room.kind),
                   " [already cleared today]" if lab is not None and index in lab["cleared"] else "")
        told.clear()
        instance.note_room(world, party.id, len(entered) if mapped else index + 1, len(dungeon.rooms), explored=mapped)  # the page's "room 3 of 5" while the party is in (a CPU party has no instance)
        if lab is not None and index in lab["cleared"]:  # cleared earlier today: nothing is left in it
            record["rooms"].append({"index": index, "kind": room.kind, "label": getattr(room, "label", room.kind), "can_retreat": not sealed, "line": not mapped,
                                    "outcome": "cleared", "fight": None, "chests": None, "camp": None, "party_hp": []})
            told.append("The room is empty: you cleared it earlier today.")
            return None
        entry = {"index": index, "kind": room.kind, "label": getattr(room, "label", room.kind),
                 "can_retreat": not sealed, "line": not mapped, "outcome": None, "fight": None, "chests": None, "camp": None,
                 "party_hp": []}
        record["rooms"].append(entry)
        if has_trap(room) and index not in sprung:  # the trap comes first: it hurts everyone standing
            sprung.add(index)
            for c in standing():
                c.hp = max(0.0, c.hp - room.damage)
                settle(c.key)
            record["log"].append(f"A trap springs on the party for {room.damage:.1f} each.")
            told.append(f"A trap springs: {room.damage:.0f} damage to each of you.")
            entry["outcome"] = "trap"
            entry["damage"] = room.damage
        if room.kind in ("encounter", "boss") and standing():
            group = foes_of(room)  # the room's own monster first, then the foes that stand with it
            if room_seat is not None or party_scaling.settings(content).get("cpu"):   # a party above the reference size meets more (a computer party only when the config says so)
                group = party_scaling.scaled_group(content, group, len(members))
            names = foe_names([f.label for f in group])
            prompt = dict(((lab or {}).get("prompts") or {}).get(index) or {})   # a labyrinth may word a room's question (a goddess's trial: trials.py): a title, a note, the words of each answer, and a sealed room still asks (one answer)
            if room_seat is not None and not mapped and (not sealed or prompt.pop("sealed", False)):  # a dungeon with no map: the party may retreat here, so the seat decides: fight or retreat
                prompt.pop("sealed", None)
                answer = room_seat.ask({"id": f"room-{index}", "kind": "room", "room": index, "room_kind": room.kind,
                                        "label": _names_text(names), "foes": names, "question": "fight or retreat" if not sealed else "enter the sealed room",
                                        "lines": [line_tag(line_label(content, getattr(f, "line", "")), n) for f, n in zip(group, names)],   # the line of each foe the name does not already say (wild.line_tag)
                                        "options": ["fight", "retreat"] if not sealed else ["fight"], **prompt})
                if answer.get("choice") == "retreat":
                    entry["outcome"] = "retreated"
                    record["log"].append(f"The party retreats from the {room.label} without a fight.")
                    snap(entry)
                    return "retreated"
            from .wild import RATING_LEVEL
            foe_keys = [f"{index}-foe" if n == 0 else f"{index}-foe-{n + 1}" for n in range(len(group))]  # the room's own monster keeps the plain key
            if index in slain:   # a room the party fled and has come back to: what it beat stays beaten, the rest stand again whole
                keep = [n for n, key in enumerate(foe_keys) if key not in slain[index]]
                group, foe_keys, names = [group[n] for n in keep], [foe_keys[n] for n in keep], [names[n] for n in keep]
            foes = [combatant_of_monster(f, key, name, level=RATING_LEVEL.get(dungeon.rank, 0), rank=dungeon.rank, content=content)  # a level for the line-up: the dungeon's rank as one
                    for f, key, name in zip(group, foe_keys, names)]
            from .combat import seated_controllers
            fighting = standing()
            where = (f"{title_case(dungeon.theme)}, the end zone" if room.kind == "boss" else title_case(dungeon.theme)) if mapped else f"{title_case(dungeon.theme)}, room {index + 1} of {len(dungeon.rooms)}"
            if lab is not None and lab.get("room_where"):
                where = (lab.get("room_wheres") or {}).get(index) or lab["room_where"]   # a labyrinth that names its own floors (the Proving Halls) says so on the fight's screen (a trial, each room)
            live = {"log": [], "round": 0, "kind": "room", "where": where, "expects_rewards": True}  # the fight's round and turn order, for the page's timeline
            can_flee = not sealed  # any room that is not sealed, mapped or not; a player's call rolls its chance (combat.flee_chance), a computer party flees when it is losing
            trace.info("%s | party %s | room %d fight: %s, against %d party members", dungeon.id, party.id, index, _names_text(names), len(fighting))
            result = fight(content, rng, fighting, foes, can_flee=can_flee, live=live,
                           controllers=seated_controllers(world, fighting, foes, can_flee=can_flee, live=live))  # a controlled member waits for their turn
            record["log"].extend(result.log)
            trace.info("%s | party %s | room %d fight over: winner %s after %s rounds", dungeon.id, party.id, index, result.winner, result.rounds)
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
                    if key in result.scrolls_used:
                        spellbooks.spend(content, people[key], result.scrolls_used[key])
                    settle(key)
            xp_before, extra_before = dict(xp_earned), dict(xp_extra)
            killed = [f for f, foe_key in zip(group, foe_keys) if foe_key in result.fallen]
            if world.adv_quests and killed:   # a quest to kill a monster line (quests.py): the players still standing count each creature of a line that fell
                from . import quests
                for key in [k for k in fighters if k in people and fighters[k].hp > 0 and k not in downed]:
                    quests.on_kills(world, content, people[key], [getattr(f, "line", "") or "" for f in killed])
            if lab is not None:
                record.setdefault("kills", []).extend(stage_rating(content, f) or dungeon.rank for f in killed)
                record.setdefault("kill_levels", []).extend(foe_level(f) for f in killed)   # alongside `kills`: the bio-mass bonus is the punch-up rule's, by level
                if len(fighters) > 1:   # a monster with a pack (monster_pack.py): who stood to share each foe's bio-mass, as the experience is shared
                    standing_now = [key for key in fighters if key in people and fighters[key].hp > 0 and key not in downed]
                    record.setdefault("kill_sharers", []).extend(list(standing_now) for _ in killed)
            if xp_rules.tier_rule_on(content):  # config xp.tier_rule: the fight pays by the foes' tier against each fighter's, at most a level, shared among those standing
                foe = xp_rules.foe_tier(content, dungeon.rank, xp_rules.cfg(content)["tier_rule"]["rank_level"].get(dungeon.rank, 0))
                lined = [f for f in killed if getattr(f, "line", "")]
                if lined:  # a labyrinth's foe is its stage at its level: its own tier, the highest of the foes beaten
                    foe = max(xp_rules.foe_tier(content, stage_rating(content, f), f.level) for f in lined)
                sharers = [key for key in fighters if key in people and fighters[key].hp > 0 and key not in downed]
                for key in sharers if killed else ():
                    pay = min(len(killed) * xp_rules.pay(content, people[key], foe), xp_rules.cap(content, people[key])) / len(sharers) * (lab or {}).get("xp_scale", {}).get(key, 1.0)  # (the Halls cut what a floor pays by how often it was cleared this week)
                    mult = sum(xp_rules.punch_up_mult(content, people[key], foe_level(f)) for f in killed) / len(killed)   # the average over the foes beaten
                    xp_earned[key] += pay * mult
                    xp_extra[key] += pay * (mult - 1.0)
            else:
                for f in killed:  # a kill: its experience is one pool, divided evenly among those still standing (a party earns what one fighter would)
                    sharers = [key for key in fighters if key in people and fighters[key].hp > 0 and key not in downed]
                    for key in sharers:
                        pay = f.xp / len(sharers) * (lab or {}).get("xp_scale", {}).get(key, 1.0)   # the pool is divided first; then each one's own level against this foe's decides the bonus
                        mult = xp_rules.punch_up_mult(content, people[key], foe_level(f))
                        xp_earned[key] += pay * mult
                        xp_extra[key] += pay * (mult - 1.0)
            for material, amount in result.loot.items():
                record["loot"][material] = record["loot"].get(material, 0.0) + amount
                party.stash[material] = party.stash.get(material, 0.0) + amount

            fight_levels = pay_now({k: xp_earned[k] - xp_before[k] for k in xp_earned}) if room_seat is not None else None   # a player's party is paid now

            def paid_by_fight(coin_each: float = 0.0) -> None:  # what this fight paid, for the page's conclusion (a computer's run pays the experience when it ends)
                from .combat import set_rewards
                paid = {k: xp_earned[k] - xp_before[k] for k in xp_earned}
                set_rewards(live, content, people, paid, coin={k: coin_each for k in people}, owed=dict(xp_earned), when="run_end" if fight_levels is None else "now", levels=fight_levels,
                            bonus={k: paid[k] / (paid[k] - (xp_extra[k] - extra_before[k])) for k in paid if xp_extra[k] - extra_before[k] > 1e-9})
            if result.winner != "party":
                paid_by_fight()  # a flight or a defeat pays what had fallen before it
            if result.winner == "fled":
                snap(entry)
                if mapped and room_seat is not None:   # a player's party on a map breaks away to the room it came from; this room stays as it was (its beaten foes beaten, the rest whole)
                    slain.setdefault(index, set()).update(k for k in foe_keys if k in result.fallen)
                    entry["outcome"] = "fled"
                    record["log"].append("The party breaks away and falls back.")
                    return "fled"
                entry["outcome"] = "retreated"
                return "retreated"
            if result.winner == "foes":
                entry["outcome"] = "wiped"
                snap(entry)
                return "wiped"
            entry["outcome"] = "won"
            slain.pop(index, None)   # (a room fled from earlier is now done like any other)
            told.append(f"The party defeats {_names_text(names)}.")
            if room.kind == "boss" and lab is None:
                recipients = [people[c.key] for c in standing() if c.key in people]
                paid = dungeon_ops.pay_out(world, content, dungeon, room.coin, recipients, f"loot from {dungeon.id}")
                record["coin"] += paid
                record["log"].append(f"The {room.label} falls. {coins(paid)} coin is paid out.")
                paid_by_fight(paid / len(recipients) if recipients else 0.0)
            else:
                paid_by_fight()
        if room.kind == "camp":  # a safe room: a camp kit heals everyone in it
            here = standing()
            use_kit = policy.get("camp", "use") == "use"
            if party_is_fresh(here, people):  # a rest would give no one anything: it is not offered, a camp kit is not spent, and no one is asked
                entry["camp"] = {"choice": "none", "kit_used": False, "fresh": True}
                entry["outcome"] = "fresh"
                record["log"].append("The party reaches a safe room. Everyone is fresh, so there is nothing to rest from.")
            else:
                prompt = ((lab or {}).get("prompts") or {}).get(index)
                if room_seat is not None and (lab is None or prompt):  # the seat decides for this room: use or skip the camp kit (a labyrinth's safe room asks nothing, unless it words its own question: a goddess's trial says "her rest")
                    answer = room_seat.ask({"id": f"room-{index}-camp", "kind": "room", "room": index, "room_kind": "camp",
                                            "label": room.label, "question": "use or skip the camp kit" if lab is None else "rest",
                                            "options": ["use", "skip"] if lab is None else ["use"], **(prompt or {})})
                    use_kit = answer.get("choice") != "skip"
                used = rest_in_safe_room(world, combat_cfg, here, people, use_kit=use_kit)
                if lab is not None:  # a labyrinth's safe room needs no kit: a monster has no pack, so the room itself mends it
                    for c in here:
                        c.hp = c.max_hp
                    use_kit, used = True, False
                entry["camp"] = {"choice": "use" if use_kit else "skip", "kit_used": used}
                entry["outcome"] = "rested"
                for c in here:
                    settle(c.key)
                if not use_kit:
                    record["log"].append("The party rests in a safe room and keeps its camp kit.")
                else:
                    record["log"].append("The party rests in a safe room. A camp kit is used up and everyone is healed."
                                         if used else "The party rests in a safe room and is healed." if lab is not None else "The party rests in a safe room, but no one carries a camp kit.")
        if room.kind == "camp":
            told.append(record["log"][-1])
        if room.kind != "boss" and has_hoard(room) and lab is None:  # the treasure comes last
            recipients = [people[c.key] for c in standing() if c.key in people]
            if recipients:
                paid = dungeon_ops.pay_out(world, content, dungeon, room.coin, recipients,
                                           f"treasure from {dungeon.id}")
                record["coin"] += paid
                record["log"].append(f"The party finds {coins(paid)} coin.")
                told.append(f"The party finds {coins(paid)} coin.")
                if room.kind == "treasure":
                    entry["outcome"] = "treasure"
                entry["coin"] = paid
        chest_count = len(room.chests)
        chests_open = policy.get("chests", "open") == "open"
        if chest_count and room_seat is not None and lab is None:  # the seat decides for this room: open or skip (a labyrinth's chest, the Halls' prize, is always opened)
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
        if room.kind != "start":
            record["rooms_cleared"] += 1
        if lab is not None and room.kind not in ("start", "camp"):
            lab["cleared"].add(index)  # a labyrinth's room stays cleared until the day turns
        snap(entry)  # the party's hit points once the room is done
        trace.info("%s | party %s | leave room %d: outcome %s", dungeon.id, party.id, index, entry["outcome"] or "cleared")
        return None

    def decide(here: int, options: list, retreat_ok: bool, moves: int, news: list) -> str:
        """The party chooses where to go next: a room number (as text) or "retreat" (from the start room). With a player in the party only the players vote
        (the computer members' favourites are shown to them as suggestions); a computer party votes by preference. The most votes wins, and a tie is
        settled by a coin flip (a seeded draw: the same run goes the same way)."""
        choices = maps.preference(dungeon, here, options, entered, sealed, 1.0, map_cfg, False) + (["retreat"] if retreat_ok else [])  # the likeliest way first, the boss's door and the way out last
        if len(choices) == 1:
            trace.info("%s | party %s | from room %d: only one way on (%s), no vote", dungeon.id, party.id, here, choices[0])
            return choices[0]
        cap_hit = moves >= int(map_cfg.get("step_cap", 4)) * len(dungeon.rooms)
        voters = [key for key in fighters if key in people and key in {c.key for c in standing()}]

        def favourite(key: str) -> str:
            share = 0.0 if cap_hit else fighters[key].hp / max(fighters[key].max_hp, 1e-9)
            return maps.preference(dungeon, here, options, entered, sealed, share, map_cfg, retreat_ok, vote_rng)[0]

        seats = world.settings.get("seats") or {}
        players = [(key, seats[people[key].controlled_by]) for key in voters if getattr(people[key], "controlled_by", "") in seats]
        votes: dict[str, str] = {}
        if players:
            mates = [key for key in voters if key not in {k for k, _ in players}]
            suggest = [{"name": people[key].name, "choice": favourite(key)} for key in mates]
            default = "retreat" if retreat_ok else str(maps.back_toward_start(dungeon, here, options))
            for key, seat in players:
                answer = seat.ask({"id": f"move-{moves}", "kind": "room", "room": here, "room_kind": "move", "label": dungeon.rooms[here].label,
                                   "question": "which way", "options": choices, "default": default, "retreat": retreat_ok,
                                   "map": maps.view(dungeon, here, entered, sealed, fled=set(slain)), "suggest": suggest, "news": news,
                                   "party": [{"name": people[k].name, "hp": round(fighters[k].hp, 1), "max_hp": round(fighters[k].max_hp, 1)} for k in voters],
                                   "vote_by": people[key].name, "labyrinth": lab is not None})
                pick = answer.get("choice")
                votes[key] = pick if pick in choices else default
        else:
            votes = {key: favourite(key) for key in voters}
        choice, flipped = maps.tally(votes, vote_rng)
        trace.info("%s | party %s | from room %d: votes %s -> %s%s", dungeon.id, party.id, here, votes, choice, " (coin flip)" if flipped else "")
        record.setdefault("moves", []).append({"from": here, "to": choice, "votes": {people[k].name: v for k, v in votes.items()}, "coin": flipped})
        if flipped:
            record["log"].append("The party is split on which way to go; a coin flip settles it.")
        return choice

    def walk() -> str:
        """Play a map: the start room, then wherever the party chooses to go, until the boss falls (cleared), the party is wiped out, or it walks back to
        the start and retreats. A room is met the first time the party enters it; going back through it costs nothing."""
        nonlocal sealed
        here, moves = 0, 0
        status = play_room(0, dungeon.rooms[0])
        while True:
            if status == "fled":   # back to the room it came from (the start room, from the first): the room it fled stays uncleared
                back = record["path"][-2] if len(record["path"]) >= 2 else 0
                record["path"].append(back)
                here, status = back, None
                moves += 1
                told.clear()
                told.append("The party breaks away and falls back.")
                instance.note_room(world, party.id, len(entered), len(dungeon.rooms), explored=True)
            if status:
                return status
            if not standing():
                return "wiped"
            if dungeon.rooms[here].kind == "boss":
                return "cleared"
            news = list(told)
            options = maps.exits(dungeon, here, entered, sealed)
            retreat_ok = (here == 0 or lab is not None) and not sealed and not (lab or {}).get("no_retreat")  # a labyrinth's party may leave from any room that is not sealed (the Halls' may not: the way out is the gate between floors)
            if not options and not retreat_ok:
                return "retreated"  # nowhere left to go (cannot happen on a made map)
            choice = decide(here, options, retreat_ok, moves, news)
            if choice == "retreat":
                record["log"].append("The party walks back to the start and leaves the dungeon." if lab is None else "The party leaves the floor and goes back to the rest area.")
                return "retreated"
            moves += 1
            here = int(choice)
            told.clear()
            if here in entered and here not in slain:   # a room it fled from is met again
                record["path"].append(here)
                instance.note_room(world, party.id, len(entered), len(dungeon.rooms), explored=True)
                status = None
            else:
                status = play_room(here, dungeon.rooms[here])

    vote_rng = random.Random(f"{dungeon.seed}:{dungeon.id}:{party.id}:{cycle}:votes")  # the party's coin flips and arguments over which way to go
    if mapped:
        outcome = walk()
    else:
        for index, room in enumerate(dungeon.rooms):
            status = play_room(index, room)
            if status:
                outcome = status
                break

    if outcome == "wiped":  # the chests go back to the rooms they came from; the dungeon keeps them
        for index, chest, _ in opened:
            dungeon.rooms[index].chests.append(chest)
        record["log"].append("The party is wiped out: the chests it had opened go back to their rooms.")
    else:
        _settle_chests(world, content, dungeon, opened, [people[m.id] for m in members if m.id in people], record, party)
    if outcome == "cleared" and lab is None:
        dungeon.status = "cleared"
        back = dungeon_ops.collapse(world, dungeon, f"{dungeon.id} is cleared")
        record["log"].append(f"{dungeon.id} is cleared. {back:.1f} power returns to its god.")
    record["outcome"] = outcome
    trace.info("%s | party %s | run over: outcome %s, rooms %s", dungeon.id, party.id, outcome, record["path"])

    if world.adv_quests and outcome == "wiped":   # a quest that fails when the party is wiped out (quests.py)
        from . import quests
        for person in members:
            quests.on_wiped(world, content, person)
    for key in list(downed):  # a downed fighter may not survive the trip out
        person = people[key]
        dies = rng.random() < death_chance(content, person)  # drawn for everyone, so the run's stream is the same whether or not a player is in it
        cause = f"from wounds taken in the {dungeon.theme.replace('_', ' ')} dungeon" if lab is None else lab["cause"]
        from . import fall
        if lab is not None and lab.get("fall") == "safe":   # the Halls' gentle setting: carried out at one hit point, and lives
            person.hp = max(1.0, person.hp)
            record["log"].append(f"{person.name} is carried out, barely breathing, and lives.")
            record.setdefault("carried_out", []).append(person.name)
        elif fall.begin(world, content, person, "dungeon", cause, f"You fell in the {dungeon.theme.replace('_', ' ')} dungeon." if lab is None else lab["where"]):
            record["log"].append(f"{person.name} is carried out, barely breathing: their fate waits on the wheel.")  # a player's character: the player chooses (fall.py)
        elif dies or (lab is not None and (getattr(person, "depths", None) or {}).get("pack_of")):   # a member of a monster's pack that goes down is lost for good (monster_pack.py)
            person.cause_of_harm = cause
            person.power = 0.0
            record["died"].append(person.name)
            record["log"].append(f"{person.name} dies of their wounds.")
        else:
            person.hp = max(1.0, person.hp)
    survivors = [m for m in members if m.power > 0]
    for person in survivors:  # a computer's run pays its experience now, to those who came out alive (a player's party was paid after each fight)
        if xp_earned[person.id] > 0 and room_seat is None:
            world.pending_xp.append((person.id, xp_earned[person.id], "", 1.0))
            record["xp"] += xp_earned[person.id]
        if world.adv_quests and outcome == "cleared" and lab is None:   # a quest to clear a dungeon of a rank (quests.py)
            from . import quests
            quests.on_clear(world, content, person, dungeon.rank)
        if outcome == "cleared" and person.rank == dungeon.rank and lab is None:
            person.clears += 1
            if ranks.promote_if_due(content, person):
                record["log"].append(f"{person.name} is promoted to rank {person.rank}.")
                world.events.append(Event(cycle=cycle, kind="rank", actor=person.id,
                                          text=f"{person.name} is promoted to rank {person.rank}."))
    # what each member came out with, for the result summary (runsummary.py); read only, nothing in the simulation looks at these
    paid_to = survivors if room_seat is None else [m for m in members if m.power > 0 or xp_earned[m.id] > 1e-9]   # what a player's party earned stays earned, whoever it was that fell
    record["xp_by"] = {person.id: round(xp_earned[person.id], 2) for person in paid_to}
    if any(xp_extra[person.id] > 1e-9 for person in paid_to):   # a run with no bonus keeps its record as it was
        record["xp_bonus"] = {person.id: round(xp_extra[person.id], 2) for person in paid_to if xp_extra[person.id] > 1e-9}   # of it, what the punch-up bonus added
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
            record.setdefault("won", []).append({"id": piece.id if piece is not None else result["item_id"], "label": result["label"], "winner": result["winner"], "winner_name": result["winner_name"],
                                                 "grade": result["grade"], "value": result["value"]})
        else:
            dungeon.rooms[index].chests.append(chest)  # no one wanted it: the dungeon keeps it


def _finish(world, record: dict) -> dict:
    world.expeditions.append(record)
    if not record.get("labyrinth"):  # a labyrinth's run is the monster's own business: no event for the world's news
        world.events.append(_event(record))
    return record


def _event(record: dict):
    text = (f"Party {record['party']} (rank {record['party_rank'] or '-'}) went into {record['dungeon']} "
            f"(rank {record['dungeon_rank']}): {record['outcome']}, {record['rooms_cleared']} rooms cleared, "
            f"{record['xp']:.0f} experience, {coins(record['coin'])} coin.")
    return Event(cycle=record["cycle"], kind="expedition", text=text)
