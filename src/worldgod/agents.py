"""NPC decisions. Each NPC scores what its archetype wants and picks one action.

NPCs decide from the start-of-cycle state, so decisions don't depend on the order
they're made in.
"""
from __future__ import annotations

from bisect import bisect_left

from .gear import by_owner, can_enchant, can_enhance
from .goddess import blessing_goddess, champion_actions, champion_tags, favour_bonus
from .locations import here_ok, reachable, scope_for, site_of, temple_in_site, where_to_find
from .schedule import shielded
from .model import Candidate, World
from .progression import proclaimable
from .rules import coin_of, is_enemy, is_human, requirements_met, venue_gap


PROVIDER_KINDS = ("smith_in_region", "enchanter_in_region", "healer_in_region")  # kinds that name a provider of a service


def _cpu_may_deal_with(npc, other) -> bool:
    """A CPU person pays a provider's fee, and the player shield (docs/TIMESCALE_PLAN.md) keeps the CPU's coin from moving to or from a
    player's character for now: a CPU does not pick a player's character as its smith, enchanter, healer or master. (A player is never
    asked: this is for the CPU's lists.) With the rule at the site the pool is small enough for a player to be picked, so it is stated."""
    return bool(getattr(npc, "controlled_by", "")) or not shielded(other)


def _candidate_targets(action: dict, npc, world: World) -> list[str | None]:
    kind = action.get("target")
    if kind is None:
        return [None]
    scope = scope_for(world, npc, kind)  # "region" unless the same-place rule is switched on for this kind and this kind of person

    def people():
        """Who is close enough to deal with: the region's people, as ever, or only those at the same zone, site or place."""
        here = world.people_in(npc.region)
        if scope == "region":
            return here
        if scope == "site" and not getattr(npc, "controlled_by", "") and site_of(npc):
            # a CPU at the site rule: the list is the same for everyone of the site, so it is worked out once per decision phase (G10, T13). It is
            # `here_ok` written out for this case: the same site (`in_scope`), and one the CPU can reach (`reachable`)
            mine = site_of(npc)
            return world.memo(("people_site", npc.region, mine, kind),
                              lambda: [o for o in here if (o.site or o.home) == mine and reachable(world, o, kind)])
        return [o for o in here if here_ok(world, npc, o, kind)]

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
    if kind == "class_to_take":  # a class the guild desk offers (reclass.py): a player's every class they qualify for and the next steps they do not yet, a CPU's every class it qualifies for and can pay for
        from . import reclass
        return reclass.options(world, world.content, npc)
    if kind == "smith_in_region":  # a person here who can enhance gear, other than the person asking
        return [o.id for o in people()
                if o.id != npc.id and can_enhance(world.content, o) and _cpu_may_deal_with(npc, o)]
    if kind == "enchanter_in_region":  # a person here who can imbue brood enchantments, other than the person asking
        return [o.id for o in people()
                if o.id != npc.id and can_enchant(world.content, o) and _cpu_may_deal_with(npc, o)]
    if kind == "healer_in_region":  # a person here who sells healing potions, other than the person asking (the CPU never buys: not in its actions)
        from .potions import can_sell
        return [o.id for o in people() if o.id != npc.id and can_sell(world.content, o) and _cpu_may_deal_with(npc, o)]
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
    if kind == "follower_here":  # whoever follows the player's character
        if not getattr(npc, "controlled_by", ""):
            return []
        from .party import members
        return members(world, npc.id)
    if kind == "companion_here":  # a fighter the player could ask along, at the places config companions.places names (party.py)
        if not getattr(npc, "controlled_by", ""):
            return []
        from .party import candidates
        return candidates(world, world.content, npc)
    if kind == "hunt_band":  # the bands of the wild a player's character may hunt in (activities.py); the CPU hunts through resolve_wild
        if not getattr(npc, "controlled_by", ""):
            return []
        from .activities import hunt_bands
        return hunt_bands(world, world.content, npc)
    if kind == "sellable_in_pack":  # the materials a player's character carries that the market trades in (counter.py)
        if not getattr(npc, "controlled_by", ""):
            return []
        from .counter import sellable
        return sellable(world, world.content, npc)
    if kind == "readable_in_pack":  # what a player's character carries to read: the map and the guide (lore.py)
        if not getattr(npc, "controlled_by", "") or not npc.inventory:
            return []
        from .lore import carried
        return carried(world.content, npc)
    if kind in ("stowed_gear", "worn_gear"):  # a player's own pieces, put away or on (gear.py; the Equipment window)
        if not getattr(npc, "controlled_by", ""):
            return []
        return sorted(g.id for g in by_owner(world).get(npc.id, ()) if not g.custody and not g.ready and g.stowed == (kind == "stowed_gear"))
    if kind == "own_gear":  # every piece of the player's own, worn or put away (the Rune Master's Masterwork)
        if not getattr(npc, "controlled_by", ""):
            return []
        return sorted(g.id for g in by_owner(world).get(npc.id, ()) if not g.custody and not g.ready)
    if kind == "gear_in_custody":  # gear this smith is holding for enhancement
        return sorted(g.id for g in world.gear.values() if g.custody == npc.id and not g.ready)  # finished work waits for its owner
    if kind == "ready_gear":  # a piece of mine the crafter has finished and is keeping for me
        return sorted(g.id for g in by_owner(world).get(npc.id, ()) if g.ready)
    if kind == "noble_in_region":  # a noble of the realm who can be proclaimed heir
        return [o.id for o in people()
                if o.faction == npc.faction and o.id != npc.id and proclaimable(world, o)]
    if kind == "commoner_in_region":
        if world.regions[npc.region].owner != npc.faction:
            return []
        from .militia import draft_open
        if not draft_open(world, npc):  # only an officer drafts, and only where the garrison is under its target (militia.py)
            return []
        return [o.id for o in people()
                if o.faction is None and o.cls == "villager" and o.id != npc.id]
    if kind == "rival_temple":
        gid = blessing_goddess(world, npc)
        here = world.regions[npc.region].neighbors + [npc.region]
        return sorted(t.id for t in world.temples.values()
                      if t.goddess != gid and t.region in here
                      and (scope != "place" or (bool(t.place) and t.place == npc.place))
                      and (scope != "site" or temple_in_site(world, npc, t)))
    if kind in ("human_in_region", "hostile_in_region"):
        if world.decision_memo is not None and (scope == "region" or (scope == "site" and not getattr(npc, "controlled_by", "") and site_of(npc))):
            return _kind_in_region(world, npc, kind, scope)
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


def _kind_in_region(world: World, npc, kind: str, scope: str = "region") -> list[str]:
    """The people of a region (or, at scope "site", of the asker's site, those who can be reached) who are human, or who are enemies of
    this person's faction, by id, other than the person asking. Nothing changes while NPCs choose, so each list is worked out once per
    phase and each asker only has itself taken out. It reads everyone there, those away in a dungeon too, exactly as the scan it
    replaces did (`here_ok` for each person)."""
    def everyone_by(key) -> dict:
        grouped: dict[str, list] = {}
        for other in sorted(world.npcs.values(), key=lambda n: n.id):
            grouped.setdefault(key(other), []).append(other)
        return grouped
    if scope == "region":
        where = npc.region
        pool = world.memo("everyone_by_region", lambda: everyone_by(lambda o: o.region)).get(where, [])
        keep = lambda o: True
    else:  # the site the asker belongs to; a person who cannot be reached (behind their own door) is left out
        where = site_of(npc)
        pool = world.memo("everyone_by_site", lambda: everyone_by(site_of)).get(where, [])
        keep = lambda o: reachable(world, o, kind)
    if kind == "human_in_region":
        ids = world.memo(("humans", scope, where), lambda: [o.id for o in pool if keep(o) and is_human(world, o)])
    else:  # being an enemy depends on the asker's faction alone
        ids = world.memo(("hostiles", scope, where, npc.faction), lambda: [o.id for o in pool if keep(o) and is_enemy(world, npc, o)])
    at = bisect_left(ids, npc.id)
    return ids[:at] + ids[at + 1:] if at < len(ids) and ids[at] == npc.id else list(ids)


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
    from . import quests
    if getattr(npc, "controlled_by", "") and quests.rite_wanted(world, npc):   # the Sacred Rite is on a player's menu only while a System quest asks it of them (quests.py, T39)
        available.append("sacred_rite")
    if getattr(npc, "controlled_by", ""):  # a player can use every service a place offers, whatever their class (docs/LOCATION_MODEL.md, 5)
        services = (getattr(content, "places", None) or {}).get("services", {})
        extras = list(dict.fromkeys([*(s["action"] for s in services.values() if s.get("action")),  # (once each: a service's action is not listed again below)
                                     "collect_gear", "equip_piece", "stow_piece", "trade_market", "trade_smithy", "trade_workshop", "trade_guild", "trade_healer", "recruit", "work", "workbench", "farm_fields", "mine_ore", "hunt_game", "fish_river", "ask_rumours", "read_notice_board", "ask_about", "buy_map", "buy_field_guide", "read_lore", "learn_class", "drink_potion", "rest_at_inn", "rest_open", "sell_at_market", "sell_at_guild", "sign_on_guild", "rest_at_guild", "buy_camp_kit", "buy_essence", "buy_gear", "buy_gear_workshop", "buy_gear_market", "commission_gear", "commission_gear_workshop", "pray", "hunt_wild", "ask_along", "part_ways", "quest_board", "quest_accept", "quest_abandon", "quest_turn_in", "system_quest_accept", "system_quest_decline", "system_quest_abandon", "system_quest_seen"]))
        available += [a for a in extras if a in content.actions and a not in available]
    from .skills import skill_actions
    available += [a for a in skill_actions(npc, content, world) if a not in available]
    return available


def player_menu(world: World, content, person, adventure: bool = False) -> list[dict]:
    """Every action a controlled person could take, with each target: the same candidates the CPU scores, but
    unscored. Each entry says whether it can be taken now and, if not, why. Sorted so the eligible ones come first.

    Each entry also says `where` (the kind of place it is done at, "here" or "anywhere") and `group` (service, work, craft, pack, realm, crime,
    scholar, fight, other): the page lists a verb where it belongs and keeps no list of ids. With `adventure` the groups config `menu.adventure_hides`
    names (the realm's levers, crime, research, skill fights) are left out: a player's adventure is not the realm's work. Only this menu is
    filtered: `available_actions`, which the autopilot and the CPU score, is not."""
    from . import costs
    hidden = set((content.config.get("menu") or {}).get("adventure_hides") or []) if adventure else set()
    from . import trade
    from . import recruit
    from . import quests, making
    unlisted = set((content.config.get("menu") or {}).get("unlisted") or []) | trade.line_actions(content) | recruit.UNLISTED | quests.UNLISTED   # the page's lists skip these (the Equipment screen and the Trade window do them): they stay on the menu
    line_of = trade.vendor_of_line(content)
    from .monster_player import allowed_actions
    only = allowed_actions(content, person)   # a player's monster has a short menu of its own; a human has all of them
    entries = []
    for action_id in available_actions(person, world, content):
        if hidden and costs.group_of(content, action_id) in hidden:
            continue
        if only is not None and action_id not in only:
            continue
        action = content.actions[action_id]
        targets = _candidate_targets(action, person, world)
        kind = action.get("target")
        if not targets and kind in PROVIDER_KINDS and scope_for(world, person, kind) != "region":
            # no one to deal with here: say where one is to be found, so the menu is never just silent
            entries.append({"action": action_id, "label": action.get("label", action_id), "target": None, "eligible": False,
                            "reason": where_to_find(world, content, kind)})
        if kind == "class_to_take" and (not targets or venue_gap(action, person, world)):  # the desk is not open to them here: one row says why, not a row per class
            targets = []
            entries.append({"action": action_id, "label": action.get("label", action_id), "target": None, "eligible": False,
                            "reason": requirements_met(action, person, world, None)})
        if not targets and kind == "companion_here":  # no one to ask here: say where fighters are to be found
            from .party import asking_place
            entries.append({"action": action_id, "label": action.get("label", action_id), "target": None, "eligible": False,
                            "reason": "no one here is free to come along" if asking_place(world, content, person) else "fighters are asked at the guild hall or an inn"})
        if not targets and kind == "employer_here":  # no one to work for here: say where the odd jobs are
            from .work import nobody_hiring
            entries.append({"action": action_id, "label": action.get("label", action_id), "target": None, "eligible": False,
                            "reason": nobody_hiring(world, content, person)})
        if len(targets) > 1 and kind in ((content.config.get("menu") or {}).get("one_row_kinds") or []):  # the staff all give it alike: one row
            targets = [next((t for t in targets if requirements_met(action, person, world, t) is None), targets[0])]
        for target_id in targets:
            reason = requirements_met(action, person, world, target_id)
            entries.append({"action": action_id, "label": action.get("label", action_id), "target": target_id,
                            "eligible": reason is None, "reason": reason or ""})
    from .refusals import for_entry
    memo: dict = {}  # steps every ineligible entry would repeat (where to earn coin) are worked out once per menu
    for entry in entries:
        entry.update(for_entry(world, content, person, entry, memo))  # time, cost, and for a refusal what is missing and the next step
        entry["where"], entry["group"] = costs.where_of(content, entry["action"]), costs.group_of(content, entry["action"])
        if entry["action"] in unlisted or making.is_recipe(content.actions[entry["action"]]):   # a recipe is made in the Make window (making.py): the menu keeps it, the lists skip it
            entry["unlisted"] = True
        if entry["action"] in line_of:  # a buy or a sell done in a Trade window: the window's action, for a button that would send the player there
            entry["trade"] = line_of[entry["action"]]
        if content.actions[entry["action"]].get("target") == "class_to_take":  # the desk is the guild hall, the trainers' hall or the town hall: the kind where this player stands, or where theirs is
            from .reclass import desk_gap
            entry["where"] = desk_gap(world, content, person) or (world.places[person.place].kind if person.place in world.places else entry["where"])
        if content.actions[entry["action"]].get("effects", {}).get("lesson") and entry["eligible"] and entry["target"] in content.classes:  # what the class would do, before anything changes
            from .progression import preview
            entry["preview"] = preview(world, content, person, entry["target"])
        if content.actions[entry["action"]].get("target") == "class_to_take" and entry["target"] in content.classes:  # what the page groups the desk's list by
            from .reclass import blurb, next_steps
            spec = content.classes[entry["target"]]
            entry["class"] = {"tier": spec.get("tier", "basic"), "caste": spec.get("caste", ""), "next": entry["target"] in next_steps(world, content, person),
                              "description": blurb(content, entry["target"])}
        handed = content.actions[entry["action"]].get("effects", {}).get("hand_over_gear")
        if handed:  # what a commission lets the player pick: the piece, the enchantment and the essence
            from .gear import commission_picker
            entry["picker"] = commission_picker(world, content, person, "enchant" if handed == "enchant" else "enhance")
        shopping = content.actions[entry["action"]].get("effects", {})
        if (shopping.get("buy_gear") or shopping.get("commission_gear")) and venue_gap(content.actions[entry["action"]], person, world) is None:  # what is for sale at this counter, or what it takes orders for (only where the player stands at it)
            from . import shop
            entry["shop"] = shop.view(world, content, person, shopping.get("buy_gear") or shopping.get("commission_gear"), "buy" if shopping.get("buy_gear") else "commission")
        if content.actions[entry["action"]].get("target") == "sellable_in_pack":  # how much of it there is, and what it is worth to them
            from .counter import quote
            where = content.actions[entry["action"]]["effects"]["sell_goods"]
            entry["carried"] = round((person.inventory or {}).get(entry["target"], 0.0), 2)  # all of it in the pack
            entry["qty"] = round(quote(world, content, person, entry["target"], where)[0], 2)  # and how much of that the buyer's purse takes now
        if content.actions[entry["action"]].get("effects", {}).get("hunt") and entry["target"] is not None:  # what the hunt would be, before it is chosen
            from .activities import hunt_preview
            entry["preview"] = hunt_preview(world, content, person, entry["target"])
        if content.actions[entry["action"]].get("effects", {}).get("sign_on"):  # the short card of what signing on gives
            from .counter import sign_on_card
            entry["preview"] = sign_on_card(content)
        if entry["target"] is not None:  # the name the page shows for the target: it never shows the id
            from .costs import target_name
            entry["target_name"] = target_name(world, entry["target"]) or ""
    from . import craft
    window: dict = {}   # a service a crafter gives (improve, enchant) is one row for the place, which opens its window (craft.py): the crafters are chosen there. The others stay on the menu, unlisted
    for entry in entries:
        if entry["action"] in craft.SERVICES and entry["target"] is not None:
            entry["window"] = craft.service_of(entry["action"])
            if entry["action"] not in window or (entry["eligible"] and not window[entry["action"]]["eligible"]):
                window[entry["action"]] = entry
    for entry in entries:
        if entry.get("window") and window[entry["action"]] is not entry:
            entry["unlisted"] = True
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
        for target_id in _candidate_targets(action, npc, world):
            if purse_short:
                reason = "not enough gold"
            else:
                reason = requirements_met(action, npc, world, target_id)
            if reason is not None:
                candidates.append(Candidate(action_id, target_id, eligible=False, reason=reason))
                continue
            gain = sum(arch["drives"].get(d, 0.0) * v for d, v in action.get("gains", {}).items())
            risk_penalty = action.get("risk", 0.0) * arch["risk_aversion"]
            noise = rng.uniform(0, cfg["noise"])
            drive = directive
            if "recruit_commoner" in action.get("effects", {}):  # the draft's appeal follows the gap between the garrison and its target (militia.py)
                from .militia import appeal
                scale = appeal(world, npc)
                gain *= scale
                drive = directive * scale
            candidates.append(Candidate(
                action_id, target_id, eligible=True,
                gain=gain, risk_penalty=risk_penalty, noise=noise, directive=drive,
                blessing=blessing, score=gain - risk_penalty + noise + drive,
            ))

    eligible = [c for c in candidates if c.eligible]
    best = max(eligible, key=lambda c: c.score, default=None)
    if best is None or best.score < cfg["act_threshold"]:
        return None, candidates
    return best, candidates
