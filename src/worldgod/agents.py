"""NPC decisions. Each NPC scores what its archetype wants and picks one action.

NPCs decide from the start-of-cycle state, so decisions don't depend on the order
they're made in.
"""
from __future__ import annotations

from .gear import can_enchant, can_enhance
from .goddess import blessing_goddess, champion_actions, champion_tags, favour_bonus
from .locations import here_ok, in_scope, scope_for, where_to_find
from .schedule import shielded
from .model import Candidate, World
from .progression import proclaimable
from .rules import coin_of, is_enemy, is_human, requirements_met


PROVIDER_KINDS = ("smith_in_region", "enchanter_in_region", "trainer_in_region", "healer_in_region")  # kinds that name a provider of a service


def _candidate_targets(action: dict, npc, world: World) -> list[str | None]:
    kind = action.get("target")
    if kind is None:
        return [None]
    scope = scope_for(world, npc, kind)  # "region" unless the same-place rule is switched on for this kind and this kind of person

    def people():
        """Who is close enough to deal with: the region's people, as ever, or only those at the same zone, site or place."""
        here = world.people_in(npc.region)
        return here if scope == "region" else [o for o in here if in_scope(world, npc, o, scope)]

    if kind == "npc_in_region":
        # NPCs only steal from unprotected people; protected ones are safe from NPC crime.
        return [
            other.id for other in people()
            if other.id != npc.id
            and not other.protected and other.wealth > 0
            and not shielded(other)  # the player shield: no one robs a player's character (for now)
        ]
    if kind == "adjacent_region":
        return sorted(world.regions[npc.region].neighbors)
    if kind == "trainer_in_region":  # anyone else here may teach; the rules decide who can afford and qualify
        # the list for everyone of this class in this region is shared during a decision phase; only the asker is removed
        if scope != "region":
            return [o.id for o in people() if o.cls != npc.cls and o.id != npc.id]
        others = world.memo(("trainers", npc.region, npc.cls),
                            lambda: [o.id for o in world.people_in(npc.region) if o.cls != npc.cls])
        return [i for i in others if i != npc.id]
    if kind == "smith_in_region":  # a person here who can enhance gear, other than the person asking
        return [o.id for o in people()
                if o.id != npc.id and can_enhance(world.content, o)]
    if kind == "enchanter_in_region":  # a person here who can imbue brood enchantments, other than the person asking
        return [o.id for o in people()
                if o.id != npc.id and can_enchant(world.content, o)]
    if kind == "healer_in_region":  # a person here who sells healing potions, other than the person asking (the CPU never buys: not in its actions)
        from .potions import can_sell
        return [o.id for o in people() if o.id != npc.id and can_sell(world.content, o)]
    if kind == "employer_here":  # whoever runs the place a player's character stands in; the CPU takes no odd jobs yet
        if not getattr(npc, "controlled_by", ""):
            return []
        from .work import employer_of
        return sorted(o.id for o in people() if employer_of(world, world.content, npc, o))
    if kind == "talker_here":  # someone at this place who can tell a player's character of somewhere new: the place's staff and people met (the CPU asks no one)
        if not getattr(npc, "controlled_by", "") or not npc.place:
            return []
        from .lore import can_ask
        from .locations import people_at
        return sorted(o for o in people_at(world, npc.place)
                      if o != npc.id and not world.npcs[o].controlled_by and not world.npcs[o].hidden and "wild" not in world.npcs[o].tags
                      and (world.npcs[o].workplace == npc.place or o in (npc.met or [])) and can_ask(world, world.content, npc, world.npcs[o]))
    if kind == "readable_in_pack":  # what a player's character carries to read: the map and the guide (lore.py)
        if not getattr(npc, "controlled_by", "") or not npc.inventory:
            return []
        from .lore import carried
        return carried(world.content, npc)
    if kind == "gear_in_custody":  # gear this smith is holding for enhancement
        return sorted(g.id for g in world.gear.values() if g.custody == npc.id and not g.ready)  # finished work waits for its owner
    if kind == "ready_gear":  # a piece of mine the crafter has finished and is keeping for me
        return sorted(g.id for g in world.gear.values() if g.owner == npc.id and g.ready)
    if kind == "noble_in_region":  # a noble of the realm who can be proclaimed heir
        return [o.id for o in people()
                if o.faction == npc.faction and o.id != npc.id and proclaimable(world, o)]
    if kind == "commoner_in_region":
        if world.regions[npc.region].owner != npc.faction:
            return []
        return [o.id for o in people()
                if o.faction is None and o.cls == "villager" and o.id != npc.id]
    if kind == "rival_temple":
        gid = blessing_goddess(world, npc)
        here = world.regions[npc.region].neighbors + [npc.region]
        return sorted(t.id for t in world.temples.values()
                      if t.goddess != gid and t.region in here
                      and (scope != "place" or (bool(t.place) and t.place == npc.place)))
    if kind in ("human_in_region", "hostile_in_region"):
        found = []
        for other in sorted(world.npcs.values(), key=lambda n: n.id):
            if other.id == npc.id or not here_ok(world, npc, other, kind):
                continue
            if kind == "human_in_region" and is_human(world, other):
                found.append(other.id)
            if kind == "hostile_in_region" and is_enemy(world, npc, other):
                found.append(other.id)
        return found
    if kind == "adjacent_enemy_region":
        return sorted(
            rid for rid in world.regions[npc.region].neighbors
            if world.regions[rid].owner != npc.faction
        )
    raise ValueError(f"unknown target kind {kind!r}")


def blessing_changed(candidates: list[Candidate], chosen: Candidate | None) -> bool:
    """Would the choice differ without the blessing's bonus? If so, the blessing decided it."""
    eligible = [c for c in candidates if c.eligible]
    if chosen is None or not eligible:
        return False
    without = max(eligible, key=lambda c: c.score - c.blessing)
    return (without.action_id, without.target_id) != (chosen.action_id, chosen.target_id)


def available_actions(npc, world: World, content) -> list[str]:
    """The actions this person could take at all, before requirements and targets: their archetype's, their faction's,
    their blessing's and their skills'. The CPU scores this list, and a player's town menu lists the same one."""
    arch = content.archetypes[npc.archetype]
    faction = world.factions.get(npc.faction) if npc.faction else None
    available = list(arch["actions"]) + (list(faction.actions) if faction else [])
    if faction and world.cycle < faction.dormant_cycles:  # a dormant faction holds its own actions back for now
        available = [a for a in available if a not in faction.actions]
    available += [a for a in champion_actions(world, npc) if a not in available]
    if getattr(npc, "controlled_by", ""):  # a player can use every service a place offers, whatever their class (docs/LOCATION_MODEL.md, 5)
        services = (getattr(content, "places", None) or {}).get("services", {})
        extras = list(dict.fromkeys([*(s["action"] for s in services.values() if s.get("action")),  # (once each: a service's action is not listed again below)
                                     "collect_gear", "work", "ask_rumours", "read_notice_board", "ask_about", "buy_map", "buy_field_guide", "read_lore"]))
        available += [a for a in extras if a in content.actions and a not in available]
    from .skills import skill_actions
    available += [a for a in skill_actions(npc, content, world) if a not in available]
    return available


def player_menu(world: World, content, person) -> list[dict]:
    """Every action a controlled person could take, with each target: the same candidates the CPU scores, but
    unscored. Each entry says whether it can be taken now and, if not, why. Sorted so the eligible ones come first."""
    entries = []
    for action_id in available_actions(person, world, content):
        action = content.actions[action_id]
        targets = _candidate_targets(action, person, world)
        kind = action.get("target")
        if not targets and kind in PROVIDER_KINDS and scope_for(world, person, kind) != "region":
            # no one to deal with here: say where one is to be found, so the menu is never just silent
            entries.append({"action": action_id, "label": action.get("label", action_id), "target": None, "eligible": False,
                            "reason": where_to_find(world, content, kind)})
        if not targets and kind == "employer_here":  # no one to work for here: say where the odd jobs are
            from .work import nobody_hiring
            entries.append({"action": action_id, "label": action.get("label", action_id), "target": None, "eligible": False,
                            "reason": nobody_hiring(world, content, person)})
        for target_id in targets:
            reason = requirements_met(action, person, world, target_id)
            entries.append({"action": action_id, "label": action.get("label", action_id), "target": target_id,
                            "eligible": reason is None, "reason": reason or ""})
    from .refusals import for_entry
    memo: dict = {}  # steps every ineligible entry would repeat (where to earn coin) are worked out once per menu
    for entry in entries:
        entry.update(for_entry(world, content, person, entry, memo))  # time, cost, and for a refusal what is missing and the next step
        if entry["target"] is not None:  # the name the page shows for the target: it never shows the id
            from .costs import target_name
            entry["target_name"] = target_name(world, entry["target"]) or ""
    return sorted(entries, key=lambda e: (not e["eligible"], e["label"], str(e["target"])))


def choose_action(npc, world: World, content, rng) -> tuple[Candidate | None, list[Candidate]]:
    """Score every option this NPC could take.

    Returns (chosen, all_candidates). chosen is None if nothing clears the threshold.
    """
    if "wild" in npc.tags:  # wild creatures roam; nobody decides for them
        return None, []
    arch = content.archetypes[npc.archetype]
    cfg = content.config["npc"]
    faction = world.factions.get(npc.faction) if npc.faction else None
    order_tags = set(faction.order_tags) if faction else set()
    secondary_tags = set(faction.order_secondary) if faction else set()
    blessed_tags = champion_tags(world, npc.id)
    candidates: list[Candidate] = []
    for action_id in available_actions(npc, world, content):
        action = content.actions[action_id]
        tags = set(action.get("tags", []))
        bonus = content.config["factions"]["directive_bonus"]
        directive = bonus if tags & order_tags else (bonus / 2 if tags & secondary_tags else 0.0)
        if tags & blessed_tags:
            directive += content.config["goddesses"]["champion_bonus"]
            blessing = content.config["goddesses"]["champion_bonus"]
        else:
            blessing = 0.0
        directive += favour_bonus(world, content, npc)
        # requirements_met checks the purse before anything else, and that check does not depend on the target, so a
        # purse too small for this action rules out every target without asking each one (same reason, same result)
        purse_short = (coin_of(world, npc) < action.get("requires", {}).get("wealth_min", 0)
                       and not action.get("effects", {}).get("enhance"))  # a smith's enhance is paid by the piece's owner: asked per piece
        by_class: dict = {}  # a trainer's answer depends only on their class (train_with: no requirements, one change of class)
        trainer_action = action.get("target") == "trainer_in_region"
        for target_id in _candidate_targets(action, npc, world):
            if purse_short:
                reason = "not enough gold"
            elif trainer_action:
                cls = world.npcs[target_id].cls
                if cls not in by_class:
                    by_class[cls] = requirements_met(action, npc, world, target_id)
                reason = by_class[cls]
            else:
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
                blessing=blessing, score=gain - risk_penalty + noise + directive,
            ))

    eligible = [c for c in candidates if c.eligible]
    best = max(eligible, key=lambda c: c.score, default=None)
    if best is None or best.score < cfg["act_threshold"]:
        return None, candidates
    return best, candidates
