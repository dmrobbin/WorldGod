"""Faction leaders set the collective order, and factions reach for allies when threatened.

Every faction issues an order every cycle, so every faction acts, not only the strong ones.
Members of a faction weight their actions toward the order (see agents.choose_action).
"""
from __future__ import annotations

from .model import Event, OrderRecord, public_name
from .relations import allied, get_relation, shift_relation

# (verb, primary tags, secondary tags). Primary tags get the full directive bonus,
# secondary tags half. Every order also asks members to grow the faction, so no faction
# only ever pushes its main agenda.
ORDERS = {
    # Foci: what a ruler directs the faction toward when no side is out of tolerance.
    "focus_recruitment": ("focus on recruiting the people of its land", ["recruit"], ["order"]),
    "focus_defense": ("focus on defending its land", ["defense", "hunt"], ["recruit"]),
    "focus_offense": ("focus on raiding its neighbours", ["raid"], ["recruit"]),
    "focus_favour": ("focus on winning a goddess's favour", ["faith"], ["economy"]),
    "focus_supply": ("focus on keeping the realm fed and equipped", ["economy"], ["recruit"]),
    "press_order": ("press for order", ["order"], ["recruit", "hunt"]),
    "press_chaos": ("press for chaos", ["chaos"], ["recruit"]),
    "raid": ("raid a hostile neighbour", ["raid"], ["recruit"]),
    "muster": ("muster new recruits", ["recruit"], []),
    "hunt": ("hunt the enemies inside its borders", ["hunt"], ["order", "recruit"]),
}


def _say(world, n: int, kind: str, text: str, actor: str | None = None, action: str | None = None) -> None:
    world.events.append(Event(cycle=n, kind=kind, text=text, actor=actor, action=action))


def _leader(world, faction):
    return world.npcs[faction.leader_id]


def _hostile_neighbour(world, faction, cfg) -> bool:
    for region in world.regions.values():
        if region.owner != faction.id:
            continue
        for neighbour_id in region.neighbors:
            owner = world.regions[neighbour_id].owner
            if owner != faction.id and get_relation(world, faction.id, owner) <= cfg["hostile_threshold"]:
                return True
    return False


def _threatened_by_hostiles(world, faction) -> bool:
    """An enemy the faction can act against is inside its territory."""
    territory = {r.id for r in world.regions.values() if r.owner == faction.id}
    hostile_limit = world.settings["factions"]["hostile_threshold"]
    return any(
        n.region in territory and n.faction is not None and n.faction != faction.id
        and get_relation(world, faction.id, n.faction) <= hostile_limit
        for n in world.npcs.values()
    )


def faction_in_need(world, faction) -> bool:
    """A faction is in need when its order is out of tolerance, or enemies are inside its borders."""
    out_of_tolerance = abs(world.pressure.score - faction.desired_score) > faction.tolerance
    return out_of_tolerance or _threatened_by_hostiles(world, faction)


def choose_order(world, faction, content) -> str:
    """The leader's read of the world: out of tolerance means act, otherwise hold or raid."""
    if _threatened_by_hostiles(world, faction):
        return "hunt"
    score = world.pressure.score
    if score < faction.desired_score - faction.tolerance:
        return "press_order"
    if score > faction.desired_score + faction.tolerance:
        return "press_chaos"
    return choose_focus(world, faction, content)


def hostile_owners(world, faction, cfg) -> list[str]:
    """The factions holding land next to this faction's land that it is at odds with."""
    owners = set()
    for region in world.regions.values():
        if region.owner != faction.id:
            continue
        for neighbour_id in region.neighbors:
            owner = world.regions[neighbour_id].owner
            if owner != faction.id and get_relation(world, faction.id, owner) <= cfg["hostile_threshold"]:
                owners.add(owner)
    return sorted(owners)


def choose_focus(world, faction, content) -> str:
    """The most pressing need, as a ruler sees it: people first, then defence or offence, then favour."""
    from .population import faction_capacity, faction_population
    from .economy import FOOD, pooled
    cfg = content.config
    # a ruler makes sure the people are fed and armed before anything else
    people = sum(faction_population(world, f.id) for f in world.factions.values())
    food = sum(pooled(world, item) for item in FOOD)
    from .gear import unclaimed
    if food < 2 * people * cfg["map"]["food_per_person"] or len(unclaimed(world, "weapon")) < 2:
        return "focus_supply"
    capacity = faction_capacity(world, faction.id)
    if capacity and faction_population(world, faction.id) / capacity < cfg["population"]["focus_recruit_ratio"]:
        return "focus_recruitment"
    rivals = hostile_owners(world, faction, cfg["factions"])
    if rivals:
        strongest = max(world.faction_power(r) for r in rivals)
        return "focus_defense" if strongest > world.faction_power(faction.id) else "focus_offense"
    if not any(faction.id in g.favoured for g in world.goddesses.values()):
        return "focus_favour"
    return "focus_recruitment"


def wants_allies(world, faction, content) -> tuple[bool, str]:
    """Weak factions seek safety in numbers; order-loving factions unite when chaos rises."""
    cfg = content.config
    rivals = [f for f in world.factions if f != faction.id]
    if faction.reluctant:
        # Reluctant factions only reach for allies when a hostile rival is a dire threat.
        dire = [r for r in rivals
                if get_relation(world, faction.id, r) <= cfg["factions"]["hostile_threshold"]
                and world.faction_power(r) >= world.faction_power(faction.id) * cfg["factions"]["dire_ratio"]]
        if dire:
            return True, "a dire threat from " + world.factions[max(dire, key=world.faction_power)].name
        return False, ""
    strongest = max((world.faction_power(r) for r in rivals), default=0.0)
    if world.faction_power(faction.id) * cfg["factions"]["threat_ratio"] < strongest:
        return True, "safety in numbers"
    if world.pressure.score < cfg["balance"]["chaos_threshold"] and faction.desired_score > 0:
        return True, "turmoil"
    return False, ""


def decide_orders(world, content, n: int) -> None:
    for faction in world.factions.values():
        if faction.extinct:
            continue
        key = choose_order(world, faction, content)
        verb, tags, secondary = ORDERS[key]
        leader = _leader(world, faction)
        if faction.order_name != key:  # a new order arrives: its members stop what they were committed to and decide afresh (commitments.py)
            from .commitments import interrupt
            for member in world.npcs.values():
                if member.faction == faction.id:
                    interrupt(member, "order")
        faction.order_name = key
        faction.order_tags = list(tags)
        faction.order_secondary = list(secondary)
        text = f"{public_name(leader)} orders {faction.name} to {verb}."
        world.orders.append(OrderRecord(cycle=n, faction=faction.id, name=key, tags=list(tags), text=text))
        _say(world, n, "order", text, actor=leader.id, action=key)


def run_diplomacy(world, content, n: int) -> None:
    cfg = content.config["factions"]
    for faction in world.factions.values():
        if faction.extinct:
            continue
        wants, reason = wants_allies(world, faction, content)
        if not wants or not faction.can_ally:
            continue
        leader = _leader(world, faction)
        partners = [
            g for g in world.factions.values()
            if g.id != faction.id and g.can_ally and not g.extinct and g.human == faction.human
            and not allied(world, faction.id, g.id, cfg["alliance_threshold"])
            and get_relation(world, faction.id, g.id) > cfg["hostile_threshold"]
        ]
        if not partners:
            # Say so once when isolation starts, not every cycle it lasts.
            if not faction.isolated:
                _say(world, n, "diplomacy",
                     f"{faction.name} seeks allies ({reason}), but no one will stand with it.",
                     actor=leader.id)
            faction.isolated = True
            continue
        faction.isolated = False

        partner = max(partners, key=lambda g: (get_relation(world, faction.id, g.id), g.id))
        partner_wants, _ = wants_allies(world, partner, content)
        if partner.reluctant:
            accepted = partner_wants  # reluctant factions only join when they are in dire need
        else:
            from .charisma import diplomacy_relief
            bar = cfg["accept_threshold"] - diplomacy_relief(world, _leader(world, partner))
            accepted = partner_wants or get_relation(world, partner.id, faction.id) >= bar
        if accepted:
            shift_relation(world, faction.id, partner.id, cfg["alliance_gain"],
                           f"alliance formed ({reason})", n)
            _say(world, n, "diplomacy",
                 f"{faction.name} and {partner.name} form an alliance ({reason}).", actor=leader.id)
        else:
            _say(world, n, "diplomacy",
                 f"{partner.name} declines {faction.name}'s offer of an alliance.", actor=leader.id)
