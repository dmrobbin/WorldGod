"""Resolves one world cycle.

Order of play within a cycle:
  1. NPCs decide from the start-of-cycle state.
  2. Player collections are judged against the start-of-cycle state.
     (So a player who returns after a cycle sees the consequences of the last one.)
  3. All world-changing intents (player and NPC) apply in timestamp order.
     (So a theft during the day only takes effect at the boundary, as designed.)
  4. Balance, echo expiry, and invariants.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from .agents import choose_action
from .balance import update_balance
from .factions import decide_orders, run_diplomacy
from .invariants import check_invariants
from .model import Commission, Decision, Echo, Event, NPC, Player, Snapshot, Theft, World
from .relations import decay_relations, shift_relation
from .rules import apply_effects, entity, requirements_met


@dataclass
class Intent:
    actor_id: str
    kind: str                       # "action" | "deliver" | "collect"
    action_id: str | None = None
    target_id: str | None = None
    commission_id: str | None = None
    payload: dict | None = None
    timestamp: float = 0.5          # position within the cycle, 0..1
    source: str = "npc"             # "npc" | "player"


def run_cycle(world: World, content, player_intents=()) -> list[Event]:
    world.cycle += 1
    n = world.cycle
    start = len(world.events)
    rng = random.Random(f"{world.seed}:{n}")

    # Leaders decide from the start-of-cycle state, then members act on those orders.
    decide_orders(world, content, n)
    run_diplomacy(world, content, n)

    npc_intents = _npc_intents(world, content, rng)

    for intent in player_intents:
        if intent.kind == "collect":
            _collect(intent, world, n)

    world_intents = [i for i in player_intents if i.kind != "collect"] + npc_intents
    world_intents.sort(key=lambda i: (i.timestamp, i.actor_id))
    for intent in world_intents:
        if intent.kind == "action":
            _apply_action(intent, world, content, rng, n)
        elif intent.kind == "deliver":
            _deliver(intent, world, n)
        else:
            raise ValueError(f"unknown intent kind {intent.kind!r}")

    messages, balance_record = update_balance(world, content)
    world.balance_log.append(balance_record)
    for message in messages:
        _event(world, n, "balance", message)
    decay_relations(world, content.config["relations"]["decay"])
    _expire_echoes(world, n)
    for problem in check_invariants(world):
        _event(world, n, "invariant", problem)
    world.snapshots.append(Snapshot(
        cycle=n,
        order=world.pressure.order,
        chaos=world.pressure.chaos,
        faction_power={f.id: world.faction_power(f.id) for f in world.factions.values()},
        region_owner={r.id: r.owner for r in world.regions.values()},
        relations=dict(world.relations),
    ))
    return world.events[start:]


def _event(world: World, n: int, kind: str, text: str,
           actor: str | None = None, action: str | None = None) -> None:
    world.events.append(Event(cycle=n, kind=kind, text=text, actor=actor, action=action))


def _npc_intents(world: World, content, rng) -> list[Intent]:
    intents = []
    for npc in sorted(world.npcs.values(), key=lambda n: n.id):
        chosen, candidates = choose_action(npc, world, content, rng)
        world.decisions.append(Decision(
            cycle=world.cycle, npc_id=npc.id,
            threshold=content.config["npc"]["act_threshold"],
            candidates=candidates, chosen=chosen,
        ))
        if chosen is None:
            continue
        intents.append(Intent(
            actor_id=npc.id, kind="action", action_id=chosen.action_id, target_id=chosen.target_id,
            timestamp=rng.random(), source="npc",
        ))
    return intents


def _describe(action: dict, actor, world: World, target_id: str | None) -> str:
    target_name = ""
    if target_id in world.npcs:
        target_name = world.npcs[target_id].name
    elif target_id in world.regions:
        target_name = world.regions[target_id].name
    # Player crimes are public news, so the thief stays anonymous.
    actor_name = "A masked thief" if action.get("crime") and isinstance(actor, Player) else actor.name
    text = f"{actor_name} {action['label'].format(target=target_name)}"
    if "{target}" not in action["label"]:
        text += f" in {world.regions[actor.region].name}"
    return text


def _apply_action(intent: Intent, world: World, content, rng, n: int) -> None:
    action = content.actions[intent.action_id]
    actor = entity(world, intent.actor_id)

    reason = requirements_met(action, actor, world, intent.target_id)
    if reason is not None:
        if intent.source == "player":
            _event(world, n, "failed", f"{actor.name} could not act: {reason}.",
                   actor=actor.id, action=intent.action_id)
        return

    contested_region = world.regions.get(intent.target_id)
    prior_owner = contested_region.owner if contested_region else None
    result = apply_effects(action, actor, intent.target_id, world, rng)
    text = _describe(action, actor, world, intent.target_id)
    cfg = content.config["relations"]
    if result["contest"] == "won":
        text += f". {contested_region.name} changed hands"
    elif result["contest"] == "lost":
        text += ", but the attack was driven back"
    _event(world, n, "crime" if action.get("crime") else "action", text + ".",
           actor=actor.id, action=intent.action_id)

    if result["contest"] and isinstance(actor, NPC) and actor.faction and prior_owner:
        won = result["contest"] == "won"
        shift_relation(world, actor.faction, prior_owner,
                       cfg["raid_won"] if won else cfg["raid_lost"],
                       f"raid on {contested_region.name} ({'won' if won else 'driven back'})", n)

    if action.get("crime") and isinstance(actor, NPC) and intent.target_id in world.npcs:
        victim = world.npcs[intent.target_id]
        shift_relation(world, actor.faction, victim.faction, cfg["theft"],
                       f"theft from {victim.name}", n)

    loot = {item: amount for item, amount in result["taken"].items() if amount > 0}
    if action.get("crime") and isinstance(actor, Player) and loot:
        _spawn_echo(world, content, actor, intent.target_id, loot, n)


def _spawn_echo(world: World, content, thief: Player, victim_id: str, loot: dict, n: int) -> None:
    lifespan = content.config["echo"]["lifespan_cycles"]
    region = world.regions[thief.region]
    echo_id = f"echo-{n}-{len(world.echoes) + 1}"
    world.echoes[echo_id] = Echo(
        id=echo_id,
        name="Masked thief",
        region=thief.region,
        power=thief.power,
        loot=dict(loot),
        created_cycle=n,
        expires_cycle=n + lifespan,
        clue=f"Witnesses describe a masked figure in a lantern-blue cloak, last seen in {region.name}.",
        source_player=thief.id,
    )
    world.thefts.append(Theft(cycle=n, victim=victim_id, thief=thief.id, echo_id=echo_id))
    _event(world, n, "echo", f"Word spreads of a masked thief in {region.name}.", actor=thief.id)


def _deliver(intent: Intent, world: World, n: int) -> None:
    player = world.players[intent.actor_id]
    npc = world.npcs[intent.target_id]
    items: dict = intent.payload["items"]
    missing = [item for item, qty in items.items() if player.inventory.get(item, 0) < qty]
    if missing:
        _event(world, n, "failed", f"{player.name} does not have {', '.join(missing)} to hand over.",
           actor=player.id, action="deliver")
        return

    for item, qty in items.items():
        player.inventory[item] -= qty
        npc.inventory[item] = npc.inventory.get(item, 0) + qty

    offer = intent.payload["commission"]
    commission_id = f"com-{player.id}-{n}"
    world.commissions[commission_id] = Commission(
        id=commission_id,
        player_id=player.id,
        npc_id=npc.id,
        reward=offer["reward"],
        requires=dict(offer["requires"]),
        created_cycle=n,
    )
    _event(world, n, "commission",
           f"{npc.name} agrees to make {player.name} a {offer['reward']} in return for the materials.",
           actor=player.id, action="deliver")


def _collect(intent: Intent, world: World, n: int) -> None:
    commission = world.commissions[intent.commission_id]
    player = world.players[intent.actor_id]
    npc = world.npcs[commission.npc_id]

    if commission.status != "open":
        _event(world, n, "failed", f"{player.name}'s commission is already settled.")
        return

    missing = [item for item, qty in commission.requires.items() if npc.inventory.get(item, 0) < qty]
    if not missing:
        for item, qty in commission.requires.items():
            npc.inventory[item] -= qty
        player.inventory[commission.reward] = player.inventory.get(commission.reward, 0) + 1
        commission.status = "fulfilled"
        _event(world, n, "commission", f"{npc.name} hands {player.name} the {commission.reward}, with thanks.",
               actor=player.id, action="collect")
        return

    commission.status = "robbed"
    theft = next(
        (t for t in reversed(world.thefts)
         if t.victim == npc.id and t.cycle >= commission.created_cycle),
        None,
    )
    world.quests.append({
        "player_id": player.id,
        "kind": "find_thief",
        "commission": commission.id,
        "echo_id": theft.echo_id if theft else None,
        "status": "open",
    })
    _event(world, n, "commission",
           f"{npc.name} apologises to {player.name}: he was robbed and is missing "
           f"{', '.join(missing)}. A new lead is open.", actor=player.id, action="collect")


def _expire_echoes(world: World, n: int) -> None:
    for echo in list(world.echoes.values()):
        if n >= echo.expires_cycle:
            del world.echoes[echo.id]
            _event(world, n, "echo", f"The masked thief in {world.regions[echo.region].name} has vanished.")
