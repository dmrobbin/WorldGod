"""Shared rules: when an action may run, and what it changes.

Used by NPC decisions and by the cycle, so both play by the same rules.
"""
from __future__ import annotations

from .gear import claimable, equip, forge, fully_equipped, on_ground, sell
from .money import customers_coin
from .model import NPC, World, clamp
from .locations import here_ok, scope_for, temple_in_site
from .schedule import shielded
from .relations import get_relation
from .names import title_case
from .progression import prerequisites_met, training_cost  # progression imports only model, so this cannot loop

# Effect keys handled directly. Prefixed keys (target_stock_*, stock_*) are handled too.
SIMPLE_EFFECTS = {
    "wealth", "knowledge", "power", "order", "chaos",
    "stability", "defense", "contest", "target_wealth", "target_power",
}


def entity(world: World, eid: str):
    if eid in world.npcs:
        return world.npcs[eid]
    if eid in world.players:
        return world.players[eid]
    raise KeyError(f"unknown entity {eid!r}")


def is_human(world: World, npc: NPC) -> bool:
    """Independents are people too. Monsters, such as the brood, are not human."""
    if "wild" in npc.tags or getattr(npc, "monster_line", ""):
        return False  # wild creatures and monsters are not people
    return npc.faction is None or world.factions[npc.faction].human


def is_enemy(world: World, actor, npc: NPC) -> bool:
    """Hostile by relation, or belonging to a faction the actor is at war with."""
    if npc.faction is None or getattr(actor, "faction", None) is None or npc.faction == actor.faction:
        return False
    return get_relation(world, actor.faction, npc.faction) <= world.settings["factions"]["hostile_threshold"]


def coin_of(world: World, actor) -> float:
    """The coin a person can spend. A faction's leader spends from the treasury: the realm's coin, not their own."""
    if isinstance(actor, NPC) and actor.role == "leader" and actor.faction in world.factions:
        return world.factions[actor.faction].treasury
    return actor.wealth


def _power_of(world: World, actor) -> float:
    """A faction member's power counts toward the faction; a player's is their own."""
    return world.faction_power(actor.faction) if isinstance(actor, NPC) and actor.faction else actor.power


def _who(world: World, actor) -> str:
    """Who an action is credited to in the ledger: the faction for faction members."""
    if isinstance(actor, NPC) and actor.faction:
        return world.factions[actor.faction].name
    return actor.name


def _takes_from_target(effects: dict) -> bool:
    """Whether an action's effects take coin or goods from its target: a robbery."""
    return any(key == "target_wealth" or key.startswith("target_stock_") for key in effects)


def _players_piece(world: World, item_id) -> bool:
    """Whether a piece of gear belongs to a player's character: the crafter's own purse is not what pays for that work."""
    item = world.gear.get(item_id)
    owner = world.npcs.get(item.owner) if item is not None and item.owner else None
    return owner is not None and bool(owner.controlled_by)


def venue_gap(action: dict, actor, world: World) -> str | None:
    """The kind of place a player must be at for this action, if they are somewhere else (None: they are where it is done, or it needs no place)."""
    if action.get("target") == "class_to_take" and getattr(actor, "controlled_by", "") and scope_for(world, actor, "venue") == "place":  # the guild desk: any settlement's (reclass.py)
        from .reclass import desk_gap
        return desk_gap(world, world.content, actor)
    venue = (action.get("player_venue") if getattr(actor, "controlled_by", "") else None) or action.get("venue")  # (`player_venue`: a place only a player's character is held to)
    if venue and getattr(actor, "controlled_by", "") and scope_for(world, actor, "venue") == "place":  # a player does it where it is done
        kinds = (getattr(world.content, "places", None) or {}).get("kinds", {})
        venues = venue if isinstance(venue, list) else [venue]   # (`player_venue` may name several kinds of place: the Sacred Rite is done at a temple or a lone shrine)
        if venues[0] in kinds:
            where = world.places.get(actor.place)
            if where is None or where.kind not in venues:
                return venues[0]
    return None


def gathers(action: dict, actor) -> bool:
    """A player's gathering shift (effects.gather, gathering.py): what they gather goes in their own pack, so the realm's stock and its customers' coin neither stop it nor pay for it."""
    return bool((action.get("effects") or {}).get("gather")) and bool(getattr(actor, "controlled_by", ""))


def is_make(action: dict, actor) -> bool:
    """A player working a recipe (making.py): its inputs come from their pack and the market, its piece goes to their stash, and no customer pays for it."""
    effects = action.get("effects") or {}
    return bool(getattr(actor, "controlled_by", "")) and ("forge" in effects or "brew" in effects)


def requirements_met(action: dict, actor, world: World, target_id: str | None = None) -> str | None:
    """Return None if the action may run now, otherwise the reason it can't."""
    req = action.get("requires", {})
    effects = action.get("effects", {})

    if getattr(actor, "away", ""):
        return f"{actor.name} is inside a dungeon"  # (instance.py: away from the world until they come out)
    if target_id is not None and target_id in world.npcs and world.npcs[target_id].away:
        from .instance import away_note
        return f"{world.npcs[target_id].name} is {away_note(world, world.npcs[target_id])}"
    wrong_place = venue_gap(action, actor, world)
    if wrong_place:
        return f"you need to be at the {world.content.places['kinds'][wrong_place]['label'].lower()} for that"

    if _takes_from_target(effects) and target_id in world.npcs and shielded(world.npcs[target_id]) and not shielded(actor):
        return "they are beyond a thief's reach"  # the player shield: no one robs a player's character (for now)
    if coin_of(world, actor) < req.get("wealth_min", 0) and not ((effects.get("enhance") or effects.get("enchant")) and _players_piece(world, target_id)):
        return "not enough gold"  # (a smith working a player's piece needs no purse of their own: the owner pays, checked below)
    pay = action.get("effects", {}).get("treasury_pay", 0)
    if pay and isinstance(actor, NPC) and actor.faction in world.factions:  # a realm's cost: its treasury keeps a floor
        floor = world.content.config["economy"]["subsidy"]["treasury_floor"]  # the realm keeps this much for its people
        if world.factions[actor.faction].treasury - pay < floor:
            return "the realm's treasury is too low to pay for it"
    if effects.get("hatch") and isinstance(actor, NPC) and world.regions[actor.region].owner != actor.faction:
        return "it can only hatch in its own land"  # a creature out in other people's land does not breed there
    if effects.get("hatch") and isinstance(actor, NPC):
        from .monsters import line_of, stage_index
        line = line_of(world.content, actor)
        # a creature breeds once it has reached the rank in its own line (its third stage, by default)
        if line is not None and stage_index(line, actor.stage) < world.content.config["brood"]["hatch_rank"]:
            return "too young to hatch"  # only a mature creature breeds, so larvae do not spawn larvae
    if "payroll_cover" in req and isinstance(actor, NPC) and actor.faction in world.factions:
        # a realm takes on new men only if its treasury can pay their wages for that many cycles
        wages = world.content.config["economy"]["wages"]
        if world.wage_bills is not None and actor.faction in world.wage_bills:
            bill = world.wage_bills[actor.faction]  # cached for the decision phase, when nothing is hired or paid
        else:
            bill = sum(wages.get(n.cls, 0.0) for n in world.npcs.values() if n.faction == actor.faction)
        if world.factions[actor.faction].treasury < req["payroll_cover"] * bill:
            return "the realm cannot pay the wages of another man"
    if effects.get("buy_essence"):  # the market sells essence the region holds, for the price of its grade
        from .gear import essence_refusal
        reason = essence_refusal(world, actor)
        if reason:
            return reason
    if effects.get("trade"):  # a counter's Trade window (trade.py): the counter must be open to them, and a basket, when one is named, a basket this counter deals in
        from . import trade
        healer = world.npcs.get(target_id)
        if healer is not None and scope_for(world, actor, "healer_in_region") != "region" and not here_ok(world, actor, healer, "healer_in_region"):
            return "they are not here"
        reason = trade.refusal(world, world.content, actor, effects["trade"], target_id, (world.choices or {}).get("basket"), deep=False) if (world.choices or {}).get("basket") is not None \
            else trade.gate(world, world.content, actor, effects["trade"], target_id)
        if reason:
            return reason
    if effects.get("quest"):  # the guild board's quests (quests.py): a player's character, at a guild hall, and the one named quest, when there is one, a thing the board does
        from . import quests
        reason = quests.gate(world, world.content, actor)
        if not reason and (world.choices or {}).get("quest"):
            reason = quests.refusal(world, world.content, actor, effects["quest"], (world.choices or {}).get("quest"))
        if reason:
            return reason
    if effects.get("system_quest"):  # an answer to a System quest (quests.py, T38): a player's character, and the one named quest, when there is one
        from . import quests
        reason = quests.system_gate(world, world.content, actor, effects["system_quest"])
        if not reason and (world.choices or {}).get("quest"):
            reason = quests.system_refusal(world, world.content, actor, effects["system_quest"], (world.choices or {}).get("quest"))
        if reason:
            return reason
    if effects.get("work"):  # odd jobs: the place hires, is open, the shift fits the day, and the employer can pay
        from .work import refusal
        employer = world.npcs.get(target_id)
        if employer is not None and scope_for(world, actor, "employer_here") != "region" and not here_ok(world, actor, employer, "employer_here"):
            return "they are not here"
        reason = refusal(world, world.content, actor, target_id)
        if reason:
            return reason
    if effects.get("lesson"):  # a lesson at the guild desk: the character is free, and the class can be taken (the desk's own rules are with class_to_take below)
        if actor.shift or actor.trip is not None or actor.asleep_until >= 0:
            return "you are busy"
    if effects.get("ask_along"):  # at the guild hall or an inn, a fighter who can come (party.problem says who cannot, and why)
        from . import party
        if not party.asking_place(world, world.content, actor):
            return "ask at the guild hall or an inn"
        reason = party.problem(world, world.content, actor, party.members(world, actor.id) + [target_id])
        if reason:
            return reason
    if effects.get("recruit"):  # the Recruit window (recruit.py): where a fighter can be asked along
        from . import party
        if not party.asking_place(world, world.content, actor):
            return "fighters are asked at the guild hall or an inn"
    if effects.get("make_window"):   # the Make window (making.py): a character whose class works a craft done at this kind of place
        from . import making
        reason = making.window_refusal(world, world.content, actor)
        if reason:
            return reason
    if effects.get("part_ways"):
        from . import party
        if target_id not in party.members(world, actor.id):
            return "they are not with you"
    if effects.get("hunt"):  # a hunt beyond the gate, in a band of the wild (activities.py)
        from .activities import hunt_refusal
        reason = hunt_refusal(world, world.content, actor, target_id)
        if reason:
            return reason
    if effects.get("sacred_rite"):  # the Sacred Rite (quests.py, T39): a player's character with a System quest that asks for it, at a temple of the goddess it names
        from . import quests
        reason = quests.rite_refusal(world, world.content, actor)
        if reason:
            return reason
    if effects.get("pray"):
        from .activities import pray_refusal
        reason = pray_refusal(world, world.content, actor)
        if reason:
            return reason
    if effects.get("sell_goods"):  # a material from the pack, at the market board or the guild's counter (counter.py)
        from . import counter
        reason = counter.sell_refusal(world, world.content, actor, target_id, effects["sell_goods"])
        if reason:
            return reason
    if effects.get("sign_on"):
        from . import counter
        reason = counter.sign_on_refusal(world, world.content, actor)
        if reason:
            return reason
    if effects.get("guild_rest"):
        from . import counter
        reason = counter.guild_rest_refusal(world, world.content, actor)
        if reason:
            return reason
    if effects.get("buy_camp_kit"):
        from . import counter
        reason = counter.camp_kit_refusal(world, world.content, actor)
        if reason:
            return reason
    if effects.get("rest"):  # an hour at an inn: the night's rules and the hour's fee
        from .sleeping import can_rest
        reason = can_rest(world, world.content, actor)
        if reason:
            return reason
    if effects.get("rest_open"):  # an hour in the open: only a rested-out character is refused, and a busy one
        from .sleeping import open_rest_refusal
        reason = open_rest_refusal(world, world.content, actor)
        if reason:
            return reason
    if effects.get("treat_wounds"):  # the healer here treats the wounds, for the price by what is missing
        from .healing import treat_refusal
        healer = world.npcs.get(target_id)
        if healer is not None and scope_for(world, actor, "healer_in_region") != "region" and not here_ok(world, actor, healer, "healer_in_region"):
            return "they are not here"
        reason = treat_refusal(world, world.content, actor, healer)
        if reason:
            return reason
    if effects.get("drink_potion"):
        from .healing import drink_refusal
        reason = drink_refusal(world, world.content, actor)
        if reason:
            return reason
    if effects.get("ask_about"):  # a person here tells of a place: they must be here, have something new, and not have been asked today (lore.py)
        from . import lore
        teller = world.npcs.get(target_id)
        if teller is not None and not (actor.place and teller.place == actor.place):
            return "they are not here"
        reason = lore.ask_refusal(world, world.content, actor, teller)
        if reason:
            return reason
    if effects.get("buy_lore"):  # a map or a guide at the counter, for its price, one at a time
        from . import lore
        reason = lore.buy_refusal(world, world.content, actor, effects["buy_lore"])
        if reason:
            return reason
    if effects.get("read_lore"):  # something in the pack to read, that would tell them something new
        from . import lore
        reason = lore.read_refusal(world, world.content, actor, target_id)
        if reason:
            return reason
    if effects.get("buy_gear") or effects.get("commission_gear"):  # a counter's stock, its plain tier, or an order (shop.py)
        from . import shop
        reason = (shop.buy_refusal(world, world.content, actor, effects["buy_gear"], world.choices) if effects.get("buy_gear")
                  else shop.commission_refusal(world, world.content, actor, effects["commission_gear"], world.choices))
        if reason:
            return reason
    if effects.get("equip_piece") and (world.choices or {}).get("slot"):  # the player named the slot: it must be one this piece fits (a ring or a bracelet: either ring slot)
        from .gear import slot_refusal
        reason = slot_refusal(world, actor, world.gear.get(target_id), world.choices["slot"])
        if reason:
            return reason
    if effects.get("finish_commission"):  # a piece a customer ordered, in this maker's hands and not yet made
        from . import shop
        reason = shop.finish_refusal(world, world.content, actor, target_id)
        if reason:
            return reason
    if effects.get("buy_potion"):  # a healing potion from a healer who stands here, for the coin the healer asks (potions.py)
        from . import potions
        healer = world.npcs.get(target_id)
        if healer is not None and scope_for(world, actor, "healer_in_region") != "region" and not here_ok(world, actor, healer, "healer_in_region"):
            return "they are not here"  # the person may have left the place since the choice was made
        reason = potions.refusal(world, world.content, actor, healer)
        if reason:
            return reason
    if effects.get("enchant"):  # an enchantment needs gear the enchanter holds with no enchantment yet, brood essence, and the owner's coin
        from .gear import carried_essence, enchant_cost, enchant_options_for
        item = world.gear.get(target_id)
        if item is None or item.custody != actor.id or item.ready:
            return "that gear is not in the enchanter's hands"
        if item.enchantment:
            return "it already carries an enchantment"
        payer = world.npcs.get(item.owner, actor) if item.owner else actor
        if carried_essence(world, payer) is None:
            return "they carry no brood essence to imbue it with"
        if "option" in world.choices and world.choices["option"] not in enchant_options_for(world.content, item):
            return "that enchantment does not suit this piece"
        if "essence" in world.choices and payer.inventory.get(f"brood_essence_{world.choices['essence']}", 0.0) < 1.0:
            return "they do not carry that grade of essence"
        cheapest = min(enchant_cost(world.content, o) for o in enchant_options_for(world.content, item))
        if coin_of(world, payer) < cheapest:
            return "the owner cannot afford the attempt"
    if effects.get("enhance"):  # an enhancement attempt needs gear the smith holds, room below the cap, and the owner's coin
        from .gear import enhance_cap, enhance_cost
        item = world.gear.get(target_id)
        if item is None or item.custody != actor.id or item.ready:
            return "that gear is not in the smith's hands"
        if item.enhancement >= enhance_cap(world.content):
            return "it is already at its limit"
        payer = world.npcs.get(item.owner, actor) if item.owner else actor  # the owner of the gear pays for its upgrade
        if coin_of(world, payer) < enhance_cost(world.content, item.enhancement, world, actor):
            return "the owner cannot afford the attempt"
    if effects.get("hand_over_gear") == "enchant":  # a client commissions an enchantment: gear with no buff yet, brood essence, the coin
        from .gear import can_enchant, carried_essence, commission_enchant_item, enchant_cost, enchant_options_for
        enchanter = world.npcs.get(target_id)
        if enchanter is None or not can_enchant(world.content, enchanter):
            return "not an enchanter"
        if scope_for(world, actor, "enchanter_in_region") != "region" and not here_ok(world, actor, enchanter, "enchanter_in_region"):
            return "they are not here"  # the person may have left the place since the choice was made
        item = commission_enchant_item(world, actor)
        you = bool(getattr(actor, "controlled_by", ""))   # a player reads these as "you"; a computer's reason stays in the third person
        if item is None:
            return "you have no gear to be enchanted" if you else "they have no gear to be enchanted"
        if carried_essence(world, actor) is None:
            return "you carry no brood essence to imbue it with" if you else "they carry no brood essence to imbue it with"
        if "option" in world.choices and world.choices["option"] not in enchant_options_for(world.content, item):
            return "that enchantment does not suit this piece"
        if "essence" in world.choices and actor.inventory.get(f"brood_essence_{world.choices['essence']}", 0.0) < 1.0:
            return "you do not carry that grade of essence"
        cheapest = min(enchant_cost(world.content, o) for o in enchant_options_for(world.content, item))
        if coin_of(world, actor) < cheapest:
            return "cannot afford the attempt"
    elif effects.get("hand_over_gear"):  # a client commissions an enhancement: they need gear to hand over and the coin for it
        from .gear import can_enhance, commission_item, enhance_cost
        smith = world.npcs.get(target_id)
        if smith is None or not can_enhance(world.content, smith):
            return "not a smith who can enhance"
        if scope_for(world, actor, "smith_in_region") != "region" and not here_ok(world, actor, smith, "smith_in_region"):
            return "they are not here"  # the person may have left the place since the choice was made
        item = commission_item(world, actor)
        if item is None:
            return "you have no gear to be enhanced" if getattr(actor, "controlled_by", "") else "they have no gear to be enhanced"
        if coin_of(world, actor) < enhance_cost(world.content, item.enhancement, world, smith):
            return "cannot afford the attempt"
    if actor.knowledge < req.get("knowledge_min", 0):
        return "not learned enough"
    if "region_stability_min" in req and world.regions[actor.region].stability < req["region_stability_min"]:
        return "the region is too unsettled"
    for item, need in req.get("stock", {}).items():
        if actor.inventory.get(item, 0) < need:
            return f"not enough {item}"
    from .economy import pooled
    if req.get("room"):
        crowd = len(world.region_npcs.get(actor.region, [])) if world.region_npcs is not None else sum(
            1 for n in world.npcs.values() if n.region == actor.region)
        if crowd >= world.regions[actor.region].capacity:
            return "there is no room left in the land"
    if "food_min" in req:
        from .economy import food_available
        if food_available(world) < req["food_min"]:
            return "there is not enough food to hatch"
    if is_make(action, actor):   # a player's making draws on their pack first and buys the rest, or is refused whole (making.py); work already begun has its materials
        from . import making
        reason = "" if (world.choices or {}).get("resumed") else making.refusal(world, world.content, actor, action)
        if reason:
            return reason
    else:
        for item, need in req.get("region", {}).items():
            if pooled(world, item) < need:
                return f"the realm has no {item} to spare"
    # Gear is carried by the person: a guard patrols only with a weapon and armour in hand.
    if req.get("equipped") and not fully_equipped(world, actor):
        return "the guard is unequipped: needs everything their class wears"
    if req.get("gear_to_take_up") and not claimable(world, actor):
        return "there is nothing lying here to take up"
    if "settlement_purse" in req:  # only the governor of a town may spend its purse on improving it
        from .treasury import settlement_in
        spot = settlement_in(world, actor.region)
        if spot is None:
            return "there is no town here to improve"
        if spot.governor != actor.id:
            return "it is not their town to govern"
        if spot.purse < req["settlement_purse"]:
            return "the town's purse cannot pay for that"
    for item, floor in req.get("realm_above", {}).items():  # work only when the realm has a surplus of it
        if pooled(world, item) < floor:
            return f"the realm has no spare {item}"
    for item, limit in req.get("realm_below", {}).items():  # work only when the realm is short of what it makes
        if pooled(world, item) >= limit and not gathers(action, actor):   # (a player who gathers fills their own pack: the realm's fill does not stop them)
            return f"the realm has enough {item} already"
    if "earn" in effects and not gathers(action, actor) and not is_make(action, actor) and customers_coin(world, actor.region, actor.id) < effects["earn"]:
        from .treasury import subsidy_owner
        if subsidy_owner(world, world.content, actor, "work") is None:  # a realm may still pay a specialist in need
            return "no one here has the coin to pay for that"
    if "trade_buy" in effects:
        from .money import price
        spec = effects["trade_buy"]
        if world.regions[actor.region].stock.get(spec["item"], 0.0) < spec["qty"]:
            return f"there is no {spec['item']} to buy here"
        if coin_of(world, actor) < price(world, actor.region, spec["item"]) * spec["qty"]:
            return "cannot afford those goods"
    if "trade_sell" in effects:
        if not any(v > 0 for v in actor.inventory.values()):
            return "nothing to sell"
        if customers_coin(world, actor.region, actor.id) <= 0:
            return "no one here has coin to buy"
    if "travel" in effects:
        from .money import trip_profit
        if target_id not in world.regions[actor.region].neighbors:
            return "not next door"
        if trip_profit(world, actor, target_id) <= 0:
            return "not worth the trip"
    if "terrain" in req and not any(world.zones[z].terrain in req["terrain"]
                                    for z in world.regions[actor.region].zones):
        return "the land here does not suit this work"
    if req.get("smith_level_min", 0) > actor.level:
        return "not skilled enough to work this metal"
    if "skill" in req and req["skill"] not in getattr(actor, "skills", []):
        return "does not know that skill"
    if req.get("mp", 0) > getattr(actor, "mp", 0):
        return "not enough mana"
    for kind, need in req.get("ground_gear", {}).items():
        if len(on_ground(world, actor.region, kind)) < need:
            return f"not enough {kind}s lying about here"
    for kind, cap in ({} if is_make(action, actor) else req.get("ground_gear_below", {})).items():  # no forging into a glut (a player's piece goes to their stash, not the ground)
        if len(on_ground(world, actor.region, kind)) >= cap:
            return f"enough {kind}s are already lying about here"
    if req.get("faction_need"):
        from .factions import faction_in_need
        if not isinstance(actor, NPC) or actor.faction is None or not faction_in_need(world, world.factions[actor.faction]):
            return "no need for it yet"
    if "faction_power_min" in req and _power_of(world, actor) < req["faction_power_min"]:
        return "not strong enough yet"
    if effects.get("contest") and (not isinstance(actor, NPC) or actor.faction is None):
        return "only factions can contest regions"
    if effects.get("contest") and (target_id in world.contested_this_cycle
                                   or (isinstance(actor, NPC) and not actor.controlled_by and target_id in world.contested_window)):
        return "already under attack this cycle"
    if effects.get("contest") and target_id in world.regions:
        from .battle import attack_is_winnable
        if not attack_is_winnable(world, actor, world.regions[target_id]):
            return "they would not win that fight"
    if ("target_power" in effects or "ability_hit" in effects) and (
            target_id in world.drained_this_cycle or (isinstance(actor, NPC) and not actor.controlled_by and target_id in world.drained_window)):
        return "already drained this cycle"

    if effects.get("build_temple"):
        if not isinstance(actor, NPC) or actor.faction is None:
            return "only a faction can raise a shrine"
        from .goddess import goddess_for_faction
        gid = goddess_for_faction(world, actor.faction)
        if any(t.region == actor.region and t.goddess == gid for t in world.temples.values()):
            return "a shrine to her already stands here"

    kind = action.get("target")
    if kind == "rival_temple":
        from .goddess import blessing_goddess
        temple = world.temples.get(target_id)
        gid = blessing_goddess(world, actor)
        if temple is None:
            return "no such shrine"
        if gid is None:
            return "only the blessed can desecrate shrines"
        if temple.goddess == gid:
            return "her own shrine"
        if temple.region != actor.region and temple.region not in world.regions[actor.region].neighbors:
            return "too far away"
        scope = scope_for(world, actor, kind)
        if scope == "place" and (not temple.place or temple.place != actor.place):
            return "you are not at that shrine"
        if scope == "site" and not temple_in_site(world, actor, temple):
            return "that shrine is not in this settlement"
    elif kind == "npc_in_region":
        target = world.npcs.get(target_id)
        if target is None:
            return "no such person"
        if not here_ok(world, actor, target, kind):
            return "they are not here"
        if target.wealth < req.get("target_wealth_min", 0):
            return "they have nothing worth taking"
    elif kind == "noble_in_region":
        from .progression import proclaimable
        target = world.npcs.get(target_id)
        if target is None or not here_ok(world, actor, target, kind) or not proclaimable(world, target):
            return "not a noble of the realm who can be named heir"
    elif kind == "commoner_in_region":
        target = world.npcs.get(target_id)
        if target is None or not here_ok(world, actor, target, kind) or target.faction is not None:
            return "not one of the common people here"
        if world.regions[actor.region].owner != getattr(actor, "faction", None):
            return "this land is not yours to recruit from"
        from .militia import draft_open
        if not draft_open(world, actor):
            return "the garrison here is enough, or this is not an officer's to order"
    elif kind in ("human_in_region", "hostile_in_region"):
        target = world.npcs.get(target_id)
        if target is None or not here_ok(world, actor, target, kind) or target.id == actor.id:
            return "they are not here"
        if kind == "human_in_region" and not is_human(world, target):
            return "not one of the living"
        if kind == "hostile_in_region" and not is_enemy(world, actor, target):
            return "not an enemy"
    elif kind == "class_to_take":  # the guild desk (reclass.py): any class the character qualifies for, with no master to find
        from . import reclass
        if getattr(actor, "controlled_by", ""):
            reason = reclass.desk_refusal(world, world.content, actor)
            if reason:
                return reason
        if target_id is None:
            return "there is no class to take up"
        if not reclass.learnable(world.content, target_id, actor):
            return "no such class is taken up here"
        if actor.protected:
            return "the protected cannot change class"
        if target_id == actor.cls:
            return "already of that class"
        if actor.wealth < training_cost(world.content, target_id):  # the cheap check first: most candidates fail it
            return "cannot afford the training"
        reason = prerequisites_met(world, actor, target_id)
        if reason is not None:
            return reason
    elif kind == "own_gear":   # Masterwork: one piece of the actor's own, once a week, if it can still be raised
        item = world.gear.get(target_id)
        if item is None or item.owner != actor.id:
            return "that is not yours"
        if item.custody or item.ready:
            return "it is with the crafter"
        from .gear import GRADES
        if item.quality == GRADES[-1]:
            return "it cannot be made finer"
        week = world.content.config["time"]["clocks"]["weekly_every"]
        if world.cycle - actor.masterwork < week:
            return "the next Masterwork waits for the week to pass"
    elif kind in ("stowed_gear", "worn_gear"):
        item = world.gear.get(target_id)
        if item is None or item.owner != actor.id:
            return "that is not yours"
        if item.custody or item.ready:
            return "it is with the crafter"
        if kind == "stowed_gear":
            if not item.stowed:
                return "you are already wearing it"
            from .gear import forbidden
            if forbidden(world.content, actor, item.category):
                return "your class cannot use that"
            from .gear import hands_blocked
            full = hands_blocked(world, actor, item)
            if full:
                return full
        elif item.stowed:
            return "it is already put away"
    elif kind == "ready_gear":
        item = world.gear.get(target_id)
        if item is None or item.owner != actor.id or not item.ready:
            return "there is nothing of yours waiting to be collected"
        holder = world.npcs.get(item.custody)
        if holder is None:
            return "the one who held it is gone"
        if scope_for(world, actor, kind) == "place":
            from .travel import is_open
            if not holder.workplace or actor.place != holder.workplace:
                return "it is kept at the crafter's workplace"
            if not is_open(world, world.content, holder.workplace):
                return "the place is shut"
    elif kind == "adjacent_enemy_region":
        if target_id not in world.regions[actor.region].neighbors:
            return "not next door"
        if world.regions[target_id].owner == getattr(actor, "faction", None):
            return "already held by them"
    return None


def apply_effects(action: dict, actor, target_id: str | None, world: World, rng, scale: int = 1) -> dict:
    """Apply an action's effects. Returns what changed hands, any contest outcome, and any conversion. `scale` > 1 is a far person's lump
    (lod.py): the amounts of the effects in lod.LUMP_EFFECTS times the repeats it stands for, and nothing else about the action changes."""
    result: dict = {"taken": {}, "contest": None, "converted": None}
    region = world.regions[actor.region]
    target = world.npcs.get(target_id)
    who = _who(world, actor)
    named = target.name if target else (title_case(target_id) if target_id in world.content.classes else "a region")  # (a class at the guild desk is named by its words)
    label = f"{who}: {action['label'].replace('{target}', named)}"
    subject = actor.faction if isinstance(actor, NPC) and actor.faction else ""

    lying_low = isinstance(actor, NPC) and actor.faction in world.laid_low
    for key, value in action.get("effects", {}).items():
        if scale > 1:
            if key in ("earn", "stability"):
                value = value * scale
            elif key in ("region_produce", "region_consume"):
                value = {item: amount * scale for item, amount in value.items()}
        if key == "wealth":  # a cost: coin spent on the realm leaves the economy. There are no flat grants.
            from .money import person_account, spend
            if value > 0:
                raise ValueError(f"action {action['label']!r} grants coin outright: earn or levy it instead")
            spend(world, person_account(world, actor), -value, label, actor.region)  # paid to the settlement that collects there, not burned (money.spend)
        elif key == "treasury_pay":  # a cost paid from the realm's treasury, not the actor's purse (it is burnt, as coin spent is)
            if "recruit_commoner" in action.get("effects", {}):
                continue  # a recruit is paid for only when it succeeds (see recruit_commoner below)
            from .money import burn
            if isinstance(actor, NPC) and actor.faction in world.factions and value > 0:
                burn(world, ("treasury", actor.faction), value, label)
        elif key == "knowledge":
            actor.knowledge = max(0.0, actor.knowledge + value)
        elif key == "power":
            before = actor.power
            amount = value
            if "recruit" in action.get("tags", []):  # musters: a commander's skill drills more people into the ranks
                from .skills import passive_total
                amount = value * (1 + passive_total(world, actor, "muster_strength"))
            actor.power = max(0.0, actor.power + amount)
            world.record("power", subject, label, actor.power - before)
        elif key == "lay_low":
            pass  # the faction's chaos and coin are damped for the cycle; see cycle.run_cycle
        elif key == "hatch":
            from .economy import take_food
            from .brood import new_hatchling
            take_food(world, world.settings["brood"]["hatch_food"], prefer=actor.region)
            result["hatched"] = new_hatchling(world, actor.faction, actor.region, world.content).id
        elif key == "order":  # pushes the realm's score toward order
            world.record("score", "", label, world.pressure.shift(value))
        elif key == "chaos":  # pushes the realm's score toward chaos
            if lying_low:
                value *= world.settings["lay_low"]["chaos_kept"]
            world.record("score", "", label, world.pressure.shift(-value))
        elif key == "stability":
            region.stability = clamp(region.stability + value, 0, 100)
        elif key == "defense":
            region.defense = max(0.0, region.defense + value)
        elif key == "target_wealth":  # robbery: coin moves from the victim to the thief
            from .money import person_account, transfer
            if shielded(target) and not shielded(actor):
                continue  # (requirements_met refuses this first; the shield is checked here too, where the coin would move)
            taken = transfer(world, person_account(world, target), person_account(world, actor), -value, label)
            result["taken"]["gold"] = taken
            from .commitments import interrupt
            interrupt(target, "attacked")  # robbed
        elif key == "earn" and (gathers(action, actor) or is_make(action, actor)):
            pass   # a player who gathers is paid in what they gather, and one who makes in what they make
        elif key == "earn":  # work and trade: the people of the region pay for what the actor does
            from .charisma import trade_factor
            from .money import customers_coin, pay_from_locals, person_account
            from .treasury import subsidy_for, subsidy_owner
            market = world.settings["market"]
            wanted = value * trade_factor(world, actor, value)
            short = wanted - customers_coin(world, actor.region, actor.id)
            backer = subsidy_owner(world, world.content, actor, "work") if short > 0 else None  # checked before paying
            pay_from_locals(world, actor.region, wanted, person_account(world, actor), label, market["tax"],
                            exclude=actor.id)
            if backer is not None:  # the realm covers what the customers could not pay
                subsidy_for(world, backer, actor, short, label)
        elif key == "levy":  # taxes and tithes: set up here, taken from the people of the region on the slow tick
            from .money import purse_of, queue_levy, treasury_of
            dst = purse_of(world, actor.region) or treasury_of(world, actor.region)
            if dst is not None:
                from .skills import passive_total  # a steward's or king's skill brings in more of the same levy
                queue_levy(world, actor.region, value * (1 + passive_total(world, actor, "tax_yield")), dst, label)
        elif key == "loot":  # plunder and extortion: set up here, taken from the people of the region on the slow tick
            from .money import person_account, queue_levy
            queue_levy(world, actor.region, value, person_account(world, actor), label)
        elif key == "trade_buy":  # a merchant buys goods from a region's stock at its price
            from .money import person_account, price, purse_of, transfer, treasury_of
            item, qty = value["item"], value["qty"]
            market = world.settings["market"]
            cost = price(world, actor.region, item) * qty
            account = person_account(world, actor)
            tax_to = treasury_of(world, actor.region)
            if tax_to is not None:
                transfer(world, account, tax_to, cost * market["tax"], f"{label} (market tax)")
            market_to = purse_of(world, actor.region) or tax_to
            transfer(world, account, market_to, cost * (1 - market["tax"]), label)
            stock = world.regions[actor.region].stock
            stock[item] = stock.get(item, 0.0) - qty
            actor.inventory[item] = actor.inventory.get(item, 0.0) + qty
        elif key == "trade_sell":  # a merchant sells what they carry to the region's people
            from .money import person_account, pay_from_locals, price
            market = world.settings["market"]
            stock = world.regions[actor.region].stock
            for item in list(actor.inventory):
                units = actor.inventory[item]
                if units <= 0 or item not in market["base_prices"]:
                    continue
                unit = price(world, actor.region, item)
                got = pay_from_locals(world, actor.region, units * unit, person_account(world, actor), label,
                                      market["tax"], exclude=actor.id)
                taken = got / (1 - market["tax"]) if market["tax"] < 1 else 0.0
                sold = min(units, taken / unit) if unit > 0 else 0.0
                actor.inventory[item] = units - sold
                stock[item] = stock.get(item, 0.0) + sold
        elif key == "travel":  # a caravan crosses into another region, and pays the toll there
            from .money import person_account, transfer, treasury_of
            dst = treasury_of(world, target_id)
            if dst is not None:
                transfer(world, person_account(world, actor), dst, world.settings["market"]["toll"],
                         f"{label} (toll)")
            actor.region = target_id
        elif key == "ability_hit":  # an ability used in the world wounds the target's hit points, as in a fight
            from .combat import ability_hit
            world.drained_this_cycle.add(target.id)
            world.drained_window.add(target.id)
            from .commitments import interrupt
            interrupt(target, "attacked")
            ability_hit(world, actor, target, value)
        elif key == "proclaim_heir":  # a king or queen names a noble heir: they take up the royal line at once
            from .progression import change_class, royal_heir_class
            heir_cls = royal_heir_class(actor.cls)
            if heir_cls is not None and target is not None and target.controlled_by:  # a player's class is only ever their own choice: it is offered, to accept or decline
                from .offers import offer_class
                offer_class(world, world.content, target, heir_cls, actor.id, world.cycle)
            elif heir_cls is not None and target is not None:
                change_class(world, world.content, target, heir_cls, world.cycle)
                result["proclaimed"] = target.name
        elif key == "work":  # a shift of odd jobs: the wage is paid when it ends (work.finish_shifts)
            from .work import start
            result.update(start(world, world.content, actor, target_id, world.cycle))
        elif key == "hear_rumours":  # a player asks at the inn or reads the guild's board: dungeons they have not heard of become known to them
            from .rumours import hear
            result["heard"] = hear(world, world.content, actor, value)
        elif key == "lesson":  # the coin goes to the guild desk and the character is held for the lesson; the class comes when it ends (activities.py)
            from .activities import start_lesson
            result.update(start_lesson(world, world.content, actor, target_id))
        elif key == "ask_along":
            from . import party
            party.apply(world, world.content, actor.id, party.members(world, actor.id) + [target_id])
        elif key == "part_ways":
            from . import party
            party.apply(world, world.content, actor.id, [m for m in party.members(world, actor.id) if m != target_id])
        elif key == "make_window":
            pass   # a window to read (making.view); the pieces are made by the recipes' own actions
        elif key == "hunt":
            from .activities import start_hunt
            result.update(start_hunt(world, world.content, actor, target_id))
        elif key == "sacred_rite":
            from .activities import start_rite
            result.update(start_rite(world, world.content, actor))
        elif key == "pray":
            from .activities import start_prayer
            result.update(start_prayer(world, world.content, actor))
        elif key == "sell_goods":
            from . import counter
            result["sold"] = counter.sell(world, world.content, actor, target_id, value)
        elif key == "sign_on":
            from . import counter
            result["signed_on"] = counter.sign_on(world, world.content, actor)
        elif key == "guild_rest":
            from . import counter
            result.update(counter.start_guild_rest(world, world.content, actor))
        elif key == "buy_camp_kit":
            from . import counter
            result["bought_kit"] = counter.buy_camp_kit(world, world.content, actor)
        elif key == "rest":
            from .sleeping import start_rest
            result.update(start_rest(world, world.content, actor))
        elif key == "rest_open":
            from .sleeping import start_open_rest
            result.update(start_open_rest(world, world.content, actor))
        elif key == "treat_wounds":
            from .healing import start_treatment
            result.update(start_treatment(world, world.content, actor, world.npcs[target_id]))
        elif key == "drink_potion":
            from .healing import drink
            result["drank"] = drink(world, world.content, actor)
        elif key == "ask_about":  # a person here names a place the player has not heard of (lore.py)
            from .lore import ask
            result["told"] = ask(world, world.content, actor, target)
        elif key == "buy_lore":  # a map or a guide goes in the pack for its price
            from .lore import buy
            result["bought_lore"] = buy(world, world.content, actor, value)
        elif key == "read_lore":  # what is in the pack is read, and used up
            from .lore import read
            result["read_lore"] = read(world, world.content, actor, target_id)
        elif key == "collect_gear":  # a player takes back a piece the crafter has finished
            from .gear import label
            item = world.gear[target_id]
            item.custody = None
            item.ready = False
            result["collected"] = label(item)
        elif key == "hand_over_gear":  # the client leaves their gear with the smith until the work is done
            from .gear import commission_enchant_item, commission_item, label
            picker = commission_enchant_item if value == "enchant" else commission_item
            item = picker(world, actor)
            item.custody = target.id
            item.commissioned = world.cycle
            item.ready = False
            item.job = "enchant" if value == "enchant" else "enhance"
            item.wish = {k: world.choices[k] for k in ("option", "essence") if k in world.choices} or None if value == "enchant" else None
            result["commissioned"] = label(item)
        elif key == "enchant":  # brood essence the owner carries imbues gear with a permanent buff; the owner pays
            from .gear import carried_essence, enchant_cost, enchant_options_for, enchant_success, label
            from .money import burn, person_account
            item = world.gear[target_id]
            payer = world.npcs.get(item.owner, actor) if item.owner else actor
            grade = world.choices.get("essence") or carried_essence(world, payer)  # a player's choice, else the best carried
            from .skills import passive_total as _pt
            thrift = _pt(world, actor, "essence_thrift")   # Essence Thrift: the enchantment sometimes uses no essence
            if not (thrift and rng.random() < thrift):
                payer.inventory[f"brood_essence_{grade}"] -= 1.0
            options = enchant_options_for(world.content, item)
            option = world.choices.get("option")  # a player's choice, checked in requirements; a computer picks at random
            if option is None:
                option = rng.choice(options)
            from .money import spend
            spend(world, person_account(world, payer), enchant_cost(world.content, option), f"{who} enchants {label(item)}", actor.region, dst=person_account(world, actor))  # the enchanter is paid
            from .skills import passive_total  # an enchanter's skill raises the chance the enchantment takes
            chance = min(1.0, enchant_success(world.content, option) + passive_total(world, actor, "enchant_success"))
            if rng.random() < chance:
                item.enchantment = option
                item.enchant_tier = grade
                item.enchant_name = world.content.config["gear"]["enchantment"]["options"][option]["label"]
                item.enchant_boost = _pt(world, actor, "enchant_strength")
                item.worked = max(item.worked, _pt(world, actor, "worked_value"))
                result["enchanted"] = label(item)
            else:
                result["enchant_failed"] = label(item)
            _return_gear(world, item)  # back to its owner, or kept for them to collect
        elif key == "buy_gear":  # a listed piece or a plain one made on the spot: coin changes hands, none is made or lost (shop.py)
            from . import shop
            result["bought_gear"] = shop.buy(world, world.content, actor, value, world.choices)
        elif key == "commission_gear":  # an order: the piece is made now as the player's, in the keeper's hands until it is done
            from . import shop
            result["commissioned_gear"] = shop.commission(world, world.content, actor, value, world.choices)
        elif key == "finish_commission":  # the keeper makes an ordered piece and is paid for it
            from . import shop
            result["finished_gear"] = shop.finish(world, world.content, actor, target_id, rng)
        elif key == "buy_potion":  # the healer's potion, for the healer's price: coin changes hands, none is made or lost
            from . import potions
            result["bought_potion"] = potions.buy(world, world.content, actor, world.npcs[target_id])
        elif key == "buy_essence":  # a market sells brood essence: the buyer pays the realm, and carries it away
            from .gear import buy_essence
            result["bought_essence"] = buy_essence(world, actor, who)
        elif key == "quest":  # the guild board's quests: take one, give one up, turn one in (quests.py)
            from . import quests
            result["quest"] = quests.apply(world, world.content, actor, value, (world.choices or {}).get("quest") or "")
        elif key == "system_quest":  # accept, decline or give up a System quest (quests.py)
            from . import quests
            result["system_quest"] = quests.system_apply(world, world.content, actor, value, (world.choices or {}).get("quest") or "")
        elif key == "trade":  # a basket at a counter's Trade window: each line is done as its own per-item action would (trade.py)
            from . import trade
            result["traded"] = trade.apply(world, world.content, actor, value, target_id, (world.choices or {}).get("basket"))
        elif key == "masterwork":  # a Rune Master raises one of their own pieces by a grade, once a week
            from .gear import GRADES, label
            item = world.gear[target_id]
            before = label(item)
            item.quality = GRADES[GRADES.index(item.quality) + 1]
            actor.masterwork = world.cycle
            result["masterwork"] = before
        elif key == "enhance":  # gold works a piece of gear up by one; the owner pays, win or lose, and the gear goes back
            from .gear import enhance_chance, enhance_cost, label
            from .money import burn, person_account
            item = world.gear[target_id]
            cost = enhance_cost(world.content, item.enhancement, world, actor)  # the smith's skills make it cheaper
            payer = world.npcs.get(item.owner, actor) if item.owner else actor  # the owner of the gear pays for its upgrade
            from .money import spend
            spend(world, person_account(world, payer), cost, f"{who} enhances {label(item)}", actor.region, dst=person_account(world, actor))  # the smith is paid
            chance = enhance_chance(world.content, item.enhancement, world, actor)  # the smith's skills raise the chance
            from .skills import passive_total as _pt
            if rng.random() < chance:
                step = 1
                double = _pt(world, actor, "enhance_double")   # Greater Enhance: sometimes two levels at once
                if double and rng.random() < double:
                    step = 2
                item.enhancement = min(item.enhancement + step, world.content.config["gear"]["enhancement"]["max"])
                item.worked = max(item.worked, _pt(world, actor, "worked_value"))
                result["enhanced"] = label(item)
            else:
                result["enhance_failed"] = label(item)
                if _pt(world, actor, "enhance_refund") and payer is not actor:   # Flawless Work: a failed enhance costs the owner nothing
                    spend(world, person_account(world, actor), cost, f"{who} returns the coin for {label(item)}", actor.region, dst=person_account(world, payer))
            _return_gear(world, item)  # back to its owner, or kept for them to collect
        elif key == "target_power":
            world.drained_this_cycle.add(target.id)
            world.drained_window.add(target.id)
            from .commitments import interrupt
            interrupt(target, "attacked")
            before = target.power
            if value < 0:
                target.cause_of_harm = f"from {label}, by {actor.name}"
            target.power = max(0.0, target.power + value)
            world.record("power", target.faction or "", f"{label} (against {target.name})", target.power - before)
        elif key.startswith("target_stock_"):
            if shielded(target) and not shielded(actor):
                continue  # as above: goods are not taken from a player's character either
            item = key[len("target_stock_"):]
            taken = min(target.inventory.get(item, 0.0), -value)
            target.inventory[item] = target.inventory.get(item, 0.0) - taken
            actor.inventory[item] = actor.inventory.get(item, 0.0) + taken
            result["taken"][item] = taken
        elif key.startswith("stock_"):
            item = key[len("stock_"):]
            actor.inventory[item] = max(0.0, actor.inventory.get(item, 0.0) + value)
        elif key == "region_consume" and is_make(action, actor):
            from . import making
            result["made_from"] = (world.choices or {}).get("made_from") or making.take(world, world.content, actor, action, label)   # (taken at the start of the shift, when it ran as one)
        elif key == "region_consume":
            from .economy import take_pooled
            for item, amount in value.items():
                take_pooled(world, item, amount, prefer=actor.region)
        elif key == "region_produce":
            from .economy import pooled
            full = gathers(action, actor) and any(pooled(world, item) >= limit for item, limit in ((action.get("requires") or {}).get("realm_below") or {}).items())
            for item, amount in ({} if full else value).items():   # (a player's shift adds the region's share only while the realm is short of it, as a computer worker's would)
                region.stock[item] = region.stock.get(item, 0.0) + amount
        elif key == "gather":
            if getattr(actor, "controlled_by", ""):
                from .gathering import gather
                result["gathered"] = gather(world, world.content, actor, action, value, rng)
        elif key == "recruit_commoner":
            from .charisma import recruit_chance
            if rng.random() < recruit_chance(world, actor):
                pay = action.get("effects", {}).get("treasury_pay", 0)
                from .skills import passive_total
                if pay > 0 and isinstance(actor, NPC) and passive_total(world, actor, "recruit_terms"):   # Commanding Presence: the recruit joins on better terms
                    pay = pay * (1.0 - passive_total(world, actor, "recruit_terms"))
                if pay > 0 and isinstance(actor, NPC) and actor.faction in world.factions:
                    from .money import spend
                    spend(world, ("treasury", actor.faction), pay, label, actor.region, dst=("person", target.id))  # the realm pays the recruit that joins
                target.faction = actor.faction
                target.role = "member"
                from .roster import MILITIA_CLASS
                target.cls = MILITIA_CLASS
                result["recruited"] = target.name
            else:
                result["refused"] = target.name  # the commoner would not be persuaded this time
        elif key == "build_temple":
            from .goddess import goddess_for_faction
            from .model import Temple
            gid = goddess_for_faction(world, actor.faction)
            tid = f"{gid}-{actor.region}"
            world.temples[tid] = Temple(id=tid, region=actor.region, goddess=gid)
            from .sitelife import add_temple_place
            add_temple_place(world, world.temples[tid])  # a temple place in the region's chief settlement, or a lone shrine
            result["built"] = tid
        elif key == "temple_damage":
            temple = world.temples.get(target_id)
            if temple is not None:
                temple.condition -= world.settings["goddesses"]["temple_damage"]
                if temple.condition <= 0:
                    from .sitelife import remove_temple_place
                    remove_temple_place(world, temple)
                    del world.temples[target_id]
                    result["destroyed"] = target_id
        elif key == "brew":  # a consumable made by the actor: it goes into their inventory
            item = value["item"]
            from .skills import passive_total  # a healer's or brewer's skill makes more from the same brew
            qty = value["qty"] * (1 + passive_total(world, actor, "brew_yield"))
            actor.inventory[item] = actor.inventory.get(item, 0.0) + qty
            result["brewed"] = (item, qty)
        elif key == "forge":
            made = forge(world, actor, value["category"], value["material"], rng, value.get("names"), to=actor if is_make(action, actor) else None)
            result["forged"] = made.id
        elif key == "spend_mp":
            actor.mp = max(0.0, actor.mp - value)
        elif key == "improve":  # a governor spends the town's purse on its walls and housing
            from .treasury import settlement_in
            spot = settlement_in(world, actor.region)
            from .money import circulates, burn, transfer
            homes = sorted(p.id for p in world.npcs.values() if p.home == f"settlement:{spot.id}" and not p.away and p.region == spot.region and is_human(world, p))
            if circulates(world) and homes:  # the town's coin pays the builders, who are its own people, in equal shares
                each = min(value["cost"], spot.purse) / len(homes)
                for pid in homes:
                    transfer(world, ("purse", spot.id), ("person", pid), each, label)
            else:
                burn(world, ("purse", spot.id), value["cost"], label)  # the town's coin is spent on its walls
            spot.defence += value["defence"]
            spot.capacity += value["capacity"]
            world.regions[actor.region].capacity += value["capacity"]
            result["improved"] = spot.name
        elif key == "change_class":
            from . import reclass
            from .progression import change_class
            reclass.pay(world, world.content, actor, target_id, "training")  # the fee lands at the desk (the guild, else the realm's treasury)
            change_class(world, world.content, actor, target_id, world.cycle)
            result["trained"] = target_id
        elif key == "equip":
            result["equipped"] = [g.id for g in equip(world, actor)]
        elif key == "equip_piece":  # a player puts a stowed piece on; whatever was in that slot is put away
            from .gear import fit_slot, hands_of, label, worn
            item = world.gear[target_id]
            item.slot = (world.choices or {}).get("slot") or fit_slot(world, actor, item)   # the slot the player named (checked above), else a free ring slot, else the lesser ring's place
            old = worn(world, actor.id, item.slot)
            if old is not None:
                old.stowed = True
                result["put_away"] = label(old)
            item.stowed = False
            if item.slot == "right_hand" and hands_of(world.content, item.category) >= 2:  # a two-hander takes the other hand too
                left = worn(world, actor.id, "left_hand")
                if left is not None:
                    left.stowed = True
                    result["put_away_too"] = label(left)
        elif key == "stow_piece":  # a player takes a worn piece off and puts it in the pack
            world.gear[target_id].stowed = True
        elif key == "sell_gear":  # gear sold: the people of the region pay for it
            from .money import pay_from_locals, person_account
            sale = sell(world, actor.region, value)
            pay_from_locals(world, actor.region, sale, person_account(world, actor), label,
                            world.settings["market"]["tax"], exclude=actor.id)
        elif key == "contest":
            result["contest"] = _contest(world, actor, target_id, rng)
        else:
            raise ValueError(f"unknown effect {key!r}")
    return result


def _return_gear(world: World, item) -> None:
    """A crafter has finished with a piece. It goes straight back to its owner, as it always did, unless the owner is a player:
    then it is kept at the crafter, ready, until the player comes and collects it (docs/LOCATION_MODEL.md, T13)."""
    owner = world.npcs.get(item.owner) if item.owner else None
    if owner is not None and owner.controlled_by:
        item.ready = True
    else:
        item.custody = None


def _contest(world: World, actor, region_id: str, rng) -> str:
    """An attack on a neighbouring region is fought as a battle. Fortifications fall with the land."""
    from .battle import battle
    world.contested_this_cycle.add(region_id)
    world.contested_window.add(region_id)
    region = world.regions[region_id]
    if battle(world, actor, region, rng):
        region.owner = actor.faction
        region.defense = 0.0  # the new holders build their own
        return "won"
    return "lost"
