"""Battles: an attack on a region is a tournament of small honourable duels between the people on each side.

Each round, a group of up to `battle.group_size` fighters from each side meets in a fight (the same engine as a dungeon,
see combat.py). Hit points carry over: a fighter who survives a round goes on into the next one, wounded. Between rounds,
everyone still standing may be healed: healers mend the most hurt, and potions are drunk. A fighter who falls leaves the
battle. Each fallen fighter rolls for death (see expedition.death_chance), and the kills are credited to who landed the
killing blow.

Defenders also get a bonus from the land they hold (its fortifications, terrain and settlements), added to their armour.
Allies of each side fight alongside it when they are in the region. The attack succeeds if every defender falls. The
bracket is recorded in world.battles, so the report can draw it.
"""
from __future__ import annotations

from . import spellbooks
from .combat import combatant_of_person, fight, max_hp_of
from .defence import land_defence
from .expedition import death_chance
from .gear import by_owner, proficiency, value, worn
from .model import Event
from .relations import allied
from .charisma import rally
from .skills import passive_total, skill


def _standing(world, person) -> bool:
    from .playerchar import untouchable
    if untouchable(person):  # a held or stand-in character is not drawn into a battle
        return False
    return person.power >= world.settings["succession"]["death_power"] and (person.hp < 0 or person.hp > 0)


def _weapon_value(world, person) -> float:
    """What the person's weapon or focus in hand adds to their strength, scaled by how skilled they are with it."""
    item = worn(world, person.id, "right_hand")
    if item is None or item.kind not in ("weapon", "focus"):
        return 0.0
    return value(world, item) * proficiency(world.content, person, item)


def strength(world, person, role: str = "attack", side=None) -> float:
    """Power, raised by the weapon in hand and by the person's switched-on skills. Used to order the fighters in the
    bracket, and to decide whether an attack is worth making. The fights themselves use combat.py.

    role is "attack" or "defence". A defender's shield wall grows with each other defender who has it.
    """
    cfg = world.settings["battle"]
    multiplier = 1 + cfg["weapon_scale"] * _weapon_value(world, person)
    if world.content.classes.get(person.cls, {}).get("caste") == "combat":  # adventurers are worth more the higher their rank
        multiplier += cfg["rank_bonus"].get(getattr(person, "rank", "F"), 0.0)
        from .legacy import bonus as legacy_bonus
        multiplier += legacy_bonus(world, person)
    multiplier += passive_total(world, person, "strength")
    if side is not None:  # a leader on the side rallies every fighter on it
        multiplier += max((rally(world, p) for p in side if p.role == "leader"), default=0.0)
    if role == "attack":
        multiplier += passive_total(world, person, "attack")
    else:
        multiplier += passive_total(world, person, "defence")
        if side is not None:  # e.g. shield wall: each other defender with the same skill adds to it
            for sid in person.active_skills:
                per_ally = skill(world.content, sid).get("effect", {}).get("per_ally", 0.0)
                if per_ally:
                    friends = sum(1 for other in side if other.id != person.id and sid in other.active_skills)
                    multiplier += per_ally * friends
    return person.power * multiplier


def armour(world, person) -> float:
    """What the person's armour and shield add to their defence, scaled by how skilled they are in them."""
    return sum(value(world, g) * proficiency(world.content, person, g)
               for g in by_owner(world).get(person.id, ()) if g.kind == "armor")


def _side(world, faction_ids: set[str], region_id: str) -> list:
    return [n for n in sorted(world.npcs.values(), key=lambda n: n.id)
            if n.region == region_id and n.faction in faction_ids]


def _allies_of(world, faction_id: str) -> set[str]:
    threshold = world.settings["factions"]["alliance_threshold"]
    return {faction_id} | {f for f in world.factions
                           if f != faction_id and allied(world, faction_id, f, threshold)}


def sides(world, actor, region):
    """The attacking side's fighters (from the actor's region) and the defending side's (in the region)."""
    attackers = _side(world, _allies_of(world, actor.faction), actor.region)
    defender_faction = region.owner
    defenders = _side(world, _allies_of(world, defender_faction), region.id) if defender_faction else []
    return attackers, defenders


def attack_is_winnable(world, actor, region) -> bool:
    """An attack is only made when the attackers' combined strength is at least the defenders' (with their land).

    Commanders do not send their people to certain death, so the attack is held back until it is winnable.
    """
    cfg = world.settings["battle"]
    attackers, defenders = sides(world, actor, region)
    fortress = 1 + land_defence(world, world.content, region) / cfg["fortify_scale"]
    attack = sum(strength(world, p, "attack", attackers) for p in attackers if _standing(world, p))
    defence = sum(strength(world, p, "defence", defenders) for p in defenders if _standing(world, p)) * fortress
    return attack >= defence * cfg["attack_margin"]


def _fighter(world, person, side: str, fortress: float = 1.0):
    """The person as a fighter in a round. Defenders' armour and ward are raised by the land they hold."""
    c = combatant_of_person(world, person, side=side)
    if side == "foes":
        c.armour *= fortress
        c.ward *= fortress
    return c


def _heal_side(world, members: list, cfg: dict) -> list[str]:
    """Between rounds: healers mend the most hurt, and potions are drunk, until no one can. Returns what was done."""
    content = world.content
    ccfg = content.config["combat"]
    done: list[str] = []
    for healer in sorted(members, key=lambda p: p.id):
        if healer.power <= 0:
            continue
        mender = next((sid for sid in healer.skills if content.skills[sid].get("ability")
                       and content.abilities[content.skills[sid]["ability"]]["kind"] == "heal"), None)
        if mender is None:
            continue
        spec = content.abilities[content.skills[mender]["ability"]]
        hurt = []
        for member in members:
            if member.power <= 0:
                continue
            c = _fighter(world, member, "party")
            if c.hp < ccfg["heal_below"] * c.max_hp and member.hp > 0:
                hurt.append((member.hp / c.max_hp, member.id, member, c))
        if not hurt:
            break
        h = _fighter(world, healer, "party")
        if healer.mp < spec["mp"]:
            continue
        _, _, patient, pc = min(hurt, key=lambda t: (t[0], t[1]))
        amount = h.stats.get(spec["stat"], 0.0) * spec["scale"] * h.might
        patient.hp = min(pc.max_hp, pc.hp + amount)
        healer.mp -= spec["mp"]
        done.append(f"{healer.name} mends {patient.name} for {amount:.1f}")
    for member in sorted(members, key=lambda p: p.id):
        if member.power <= 0:
            continue
        c = _fighter(world, member, "party")
        if member.inventory.get(ccfg["potion_item"], 0) >= 1 and c.hp < ccfg["potion_below"] * c.max_hp and member.hp > 0:
            member.hp = min(c.max_hp, c.hp + ccfg["potion_heal"])
            member.inventory[ccfg["potion_item"]] -= 1
            done.append(f"{member.name} drinks a healing potion")
    return done


def _credit_kill(world, killer, victim) -> None:
    weapon = worn(world, killer.id, "right_hand")
    category = weapon.category if weapon else "bare_hands"
    killer.kills[category] = killer.kills.get(category, 0) + 1


def battle(world, actor, region, rng) -> bool:
    """Fight for a region, as a bracket of rounds. Returns True if the attackers take it.

    Each round, the strongest standing fighters of each side (up to the group size) fight. Those who fall leave the
    battle, and each rolls for death. Those who survive stay in, with their hit points as they are. Then the field is
    healed, and the next round begins. A side is beaten when none of its fighters is left standing.
    """
    cfg = world.settings["battle"]
    attackers, defenders = sides(world, actor, region)
    fortress = 1 + land_defence(world, world.content, region) / cfg["fortify_scale"]
    group = cfg.get("group_size", 2)
    content = world.content
    record = {"cycle": world.cycle, "region": region.name, "attackers": actor.faction,
              "defenders": region.owner, "rounds": [], "winner": ""}
    a_pool = [p for p in attackers if _standing(world, p)]
    d_pool = [p for p in defenders if _standing(world, p)]
    fallen_names: dict[str, list[str]] = {"attackers": [], "defenders": []}

    for number in range(1, cfg["rounds"] + 1):
        if not a_pool or not d_pool:
            break
        a_pool.sort(key=lambda p: (-strength(world, p, "attack", attackers), p.id))
        d_pool.sort(key=lambda p: (-strength(world, p, "defence", defenders), p.id))
        group_a, group_d = a_pool[:group], d_pool[:group]
        party = [_fighter(world, p, "party") for p in group_a]
        foes = [_fighter(world, p, "foes", fortress) for p in group_d]
        from .combat import seated_controllers
        live = {"log": [], "round": 0}  # the fight's round and turn order, for a seated soldier's timeline
        result = fight(content, rng, party, foes, can_flee=False, live=live,
                       controllers=seated_controllers(world, party, foes, can_flee=False, live=live))  # a controlled soldier waits for their turn
        by_id = {p.id: p for p in group_a + group_d}
        for pid, person in by_id.items():
            person.hp = result.hp.get(pid, person.hp)
            person.mp = result.mp.get(pid, person.mp)
            if pid in result.potions_used:
                person.inventory[content.config["combat"]["potion_item"]] = max(
                    0, person.inventory.get(content.config["combat"]["potion_item"], 0) - result.potions_used[pid])
            if pid in result.scrolls_used:
                spellbooks.spend(content, person, result.scrolls_used[pid])
        for pid in result.fallen:
            victim = by_id[pid]
            victim.hp = 0.0
            if victim.id in {p.id for p in attackers}:
                fallen_names["attackers"].append(victim.name)
            else:
                fallen_names["defenders"].append(victim.name)
            killer_id = result.killers.get(pid)
            if killer_id and killer_id in by_id:
                _credit_kill(world, by_id[killer_id], victim)
            dies = rng.random() < death_chance(content, victim)  # drawn for everyone, so the battle's stream is the same whether or not a player is in it
            killer = by_id.get(killer_id) if killer_id else None
            from . import fall
            if fall.begin(world, content, victim, "battle", (f"struck down by {killer.name} in the battle for {region.name}" if killer else f"fell in the battle for {region.name}"),
                          f"You fell in the battle for {region.name}."):
                world.events.append(Event(cycle=world.cycle, kind="battle", text=f"{victim.name} falls in the battle for {region.name}.", actor=victim.id))  # a player's soldier: their player chooses (fall.py)
            elif dies:
                victim.cause_of_harm = (f"struck down by {killer.name} in the battle for {region.name}" if killer
                                        else f"fell in the battle for {region.name}")
                victim.power = 0.0  # it dies: the cycle's death step records it
                world.events.append(Event(cycle=world.cycle, kind="battle",
                                          text=f"{victim.name} falls in the battle for {region.name} and dies.",
                                          actor=victim.id))
            else:
                victim.hp = 1.0  # carried out with one hit point; out of this battle
        a_pool = [p for p in a_pool if p.id not in result.fallen and p.power > 0]
        d_pool = [p for p in d_pool if p.id not in result.fallen and p.power > 0]
        record["rounds"].append({
            "number": number,
            "attackers": [p.name for p in group_a],
            "defenders": [p.name for p in group_d],
            "winner": "attackers" if (result.winner == "party") else ("defenders" if result.winner == "foes" else "draw"),
        })
        for side_members in (a_pool, d_pool):  # between rounds: the wounded may be healed
            _heal_side(world, side_members, cfg)

    won = not d_pool and bool(a_pool)
    record["winner"] = "attackers" if won else "defenders"
    record["fallen"] = fallen_names  # who fell on each side, by name, so a death can be traced to the battle
    world.battles.append(record)
    text = (f"Battle for {region.name} ({len(record['rounds'])} rounds): "
            f"attackers lost {len(fallen_names['attackers'])}, defenders lost {len(fallen_names['defenders'])}. "
            f"{'The attackers hold the field' if won else 'The defenders hold the field'}.")
    world.events.append(Event(cycle=world.cycle, kind="battle", text=text, actor=actor.id))
    return won
