"""NPC decisions. Each NPC scores what its archetype wants and picks one action.

NPCs decide from the start-of-cycle state, so decisions don't depend on the order
they're made in.
"""
from __future__ import annotations

from .model import Candidate, World
from .rules import requirements_met


def _candidate_targets(action: dict, npc, world: World) -> list[str | None]:
    kind = action.get("target")
    if kind is None:
        return [None]
    if kind == "npc_in_region":
        # NPCs only steal from unprotected people; protected ones are safe from NPC crime.
        return [
            other.id for other in sorted(world.npcs.values(), key=lambda n: n.id)
            if other.region == npc.region and other.id != npc.id
            and not other.protected and other.wealth > 0
        ]
    if kind == "adjacent_enemy_region":
        return sorted(
            rid for rid in world.regions[npc.region].neighbors
            if world.regions[rid].owner != npc.faction
        )
    raise ValueError(f"unknown target kind {kind!r}")


def choose_action(npc, world: World, content, rng) -> tuple[Candidate | None, list[Candidate]]:
    """Score every option this NPC could take.

    Returns (chosen, all_candidates). chosen is None if nothing clears the threshold.
    """
    arch = content.archetypes[npc.archetype]
    cfg = content.config["npc"]
    faction = world.factions.get(npc.faction) if npc.faction else None
    order_tags = set(faction.order_tags) if faction else set()
    candidates: list[Candidate] = []
    for action_id in arch["actions"]:
        action = content.actions[action_id]
        directive = (content.config["factions"]["directive_bonus"]
                     if set(action.get("tags", [])) & order_tags else 0.0)
        for target_id in _candidate_targets(action, npc, world):
            reason = requirements_met(action, npc, world, target_id)
            if reason is not None:
                candidates.append(Candidate(action_id, target_id, eligible=False, reason=reason))
                continue
            gain = sum(arch["drives"].get(d, 0.0) * v for d, v in action.get("gains", {}).items())
            risk_penalty = action.get("risk", 0.0) * arch["risk_aversion"]
            noise = rng.uniform(0, cfg["noise"])
            candidates.append(Candidate(
                action_id, target_id, eligible=True,
                gain=gain, risk_penalty=risk_penalty, noise=noise, directive=directive,
                score=gain - risk_penalty + noise + directive,
            ))

    eligible = [c for c in candidates if c.eligible]
    best = max(eligible, key=lambda c: c.score, default=None)
    if best is None or best.score < cfg["act_threshold"]:
        return None, candidates
    return best, candidates
