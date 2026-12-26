"""Explore in the Proving Halls: what an adventurer does from a rest area instead of going on (docs/PROVING_HALLS.md).

The adventurer searches the side passages (the hunt's own search time, config time.durations.hunt_wild). When the search ends it has found one of ten things, drawn by config
`halls.explore.odds`: a lone foe, a wounded foe, an ambush, a shrine, a spring, a cache, a trapped chest, a purse, supplies, or nothing. A result with a choice is kept as a **card**
(`person.halls["card"]`); a choice that ends in a fight sends the party into a one-room fight (halls.send_fight) that is played out as a floor is; a choice that does not is paid at once. What a
result leaves behind (a shrine's blessing or curse) is kept in `person.halls["effects"]` and lands on the adventurer at the start of the next floor or fight. The result is told on a short card
(`person.halls["result"]`). A find is a piece of the adventurer's tier and never above the boss's prize (halls.find_grade). Nobody but the adventurer's own player ever sees this; every draw is from
the world's seed, the adventurer and the beat, and a world with no player never reaches this file (the digests held). The building blocks are explore_core.py's, shared with the Depths' Explore.
"""
from __future__ import annotations

import random

from . import explore_core as core
from . import halls
from .model import Event

RESULTS = ("foe", "wounded", "ambush", "shrine", "spring", "cache", "trap", "purse", "supplies", "nothing")
FIGHTS = {"foe": "fight", "wounded": "fight", "ambush": "fight"}


def _cfg(content) -> dict:
    return (halls.cfg(content).get("explore")) or {}


def _text(content, rid: str) -> dict:
    return ((_cfg(content).get("text") or {}).get(rid)) or {}


def pending(person) -> dict | None:
    """The card of a result that waits on a choice, or None."""
    return (getattr(person, "halls", None) or {}).get("card") or None


def _floor_of(content, person) -> int:
    """The floor the rest area follows: the one just cleared (the foes and finds are its own)."""
    return max(0, int((halls.run_of(person) or {}).get("next", 1)) - 1)


# --- starting a search -------------------------------------------------------------------------------------------------------------------------

def refusal(world, content, person) -> str:
    run = halls.run_of(person)
    if pending(person):
        return "decide what you found first"
    if run and int(run.get("searches", 0)) >= int(_cfg(content).get("per_stop", 3)):
        return "there is nothing more to find from this rest area: go on"
    return ""


def preview(world, content, person) -> dict:
    from . import costs
    run = halls.run_of(person) or {}
    beats = costs.beats_of(content, "hunt_wild")
    why = refusal(world, content, person)
    left = max(0, int(_cfg(content).get("per_stop", 3)) - int(run.get("searches", 0)))
    return {"text": str((_cfg(content).get("text") or {}).get("search", "")), "search": costs.duration_label(beats, content), "beats": beats, "left": left, "eligible": not why, "reason": why}


def start(world, content, person, beat: int) -> dict:
    """Go looking from the rest area: the adventurer is held for the search, and what it finds is drawn when the search ends."""
    from . import activities, costs
    beats = costs.beats_of(content, "hunt_wild")
    run = halls.run_of(person)
    run["searches"] = int(run.get("searches", 0)) + 1
    person.halls.pop("result", None)
    out = activities.begin(world, content, person, "halls_search", beats, "Searching the side passages", "", began=beat, halls=True)
    world.events.append(Event(cycle=beat, kind="halls", actor=person.id, action="explore", text=f"{person.name} searches the side passages, and will be back by {out['until']}."))
    return {"outcome": "away", "what": "explore", "return_at": beat + beats}


def finish(world, content, person, shift: dict, beat: int) -> None:
    """The search is over (activities.finish): what it found is made, and either kept as a card for the player's choice or told."""
    found(world, content, person, shift["began"], beat)


def found(world, content, person, began: int, beat: int) -> None:
    table = {k: float(v) for k, v in (_cfg(content).get("odds") or {}).items() if k in RESULTS and float(v) > 0}
    rng = random.Random(f"{world.seed}:halls-explore:{person.id}:{began}")
    rid = core.weighted(table, rng)
    person.halls["last_explore"] = rid
    kind, body = BUILD[rid](world, content, person, rng, began, beat)
    if kind == "card":
        person.halls["card"] = body
        world.events.append(Event(cycle=beat, kind="halls", actor=person.id, action="explore", text=f"{person.name} finds something: {body['title'].lower()}."))
    else:
        _tell(world, person, body)


def _tell(world, person, result: dict) -> None:
    person.halls["result"] = result


# --- the results -------------------------------------------------------------------------------------------------------------------------------
# Each builder returns ("card", card) for a choice or ("done", result) for what needs none.

def _foe(world, content, person, rng, hp: float = 1.0, carry: list | None = None) -> dict:
    """A creature of the floor just cleared: a stage its theme holds, at the floor's level and pace (a fight record, halls.fight_dungeon)."""
    from . import dungeon
    k = _floor_of(content, person)
    row = halls.floors(content)[k]
    theme = content.dungeons["labyrinth_themes"][halls.theme_for(world, content, halls.week_of(world, content), k)]
    entry = rng.choice(list(theme["room_monsters"]))
    line_id, stage_id, _ = dungeon.line_entry(content, entry)
    stage = next(st for st in content.monsters[line_id]["stages"] if st["id"] == stage_id)
    from .names import title_case
    label = title_case(str(stage.get("label", stage_id)).replace("_", " "))
    return {"id": f"{person.id}-{person.halls['run']['id']}-{k}-{rng.randrange(10**6)}", "line": line_id, "stage": stage_id, "label": label, "level": int(row["foe_level"]),
            "pace": float(row.get("pace", 1.0)), "rank": row["rank"], "hp": float(hp), "carry": list(carry or [])}


def _find(world, content, person, rng) -> dict:
    """A modest find: a piece of the adventurer's tier, graded below the boss's prize, stowed in their pack."""
    from . import gear
    rank = halls.floors(content)[_floor_of(content, person)]["rank"]
    item = halls.prize_item(world, content, rank, rng, [person], grade=halls.find_grade(content, rank))
    piece = gear.make_item(world, person.region, item["category"], item["material"], item["grade"], owner=person.id)
    piece.stowed = True
    label = gear.label(piece)
    person.halls["run"]["earned"]["items"].append({"label": label, "grade": item["grade"], "prize": False})
    return {"label": label, "grade": item["grade"]}


def _b_foe(world, content, person, rng, began, beat):
    spec = _foe(world, content, person, rng)
    t = _text(content, "foe")
    return "card", core.card(t, rng, "foe", began, [core.choice(t, "fight"), core.choice(t, "avoid")], {"fight": spec})


def _b_wounded(world, content, person, rng, began, beat):
    spec = _foe(world, content, person, rng, hp=float((_cfg(content).get("wounded") or {}).get("hp", 0.55)))
    t = _text(content, "wounded")
    return "card", core.card(t, rng, "wounded", began, [core.choice(t, "fight"), core.choice(t, "avoid")], {"fight": spec})


def _b_ambush(world, content, person, rng, began, beat):
    carry = [{"status": "weaken", "turns": 2, "amount": 0.4, "label": "Ambushed", "when": "fight"}]   # the foe strikes first: the adventurer starts the fight weakened
    spec = _foe(world, content, person, rng, carry=carry)
    t = _text(content, "ambush")
    return "card", core.card(t, rng, "ambush", began, [core.choice(t, "fight")], {"fight": spec})


def _b_shrine(world, content, person, rng, began, beat):
    t = _text(content, "shrine")
    return "card", core.card(t, rng, "shrine", began, [core.choice(t, "pray"), core.choice(t, "leave")], {})


def _b_cache(world, content, person, rng, began, beat):
    t = _text(content, "cache")
    return "card", core.card(t, rng, "cache", began, [core.choice(t, "take"), core.choice(t, "leave")], {})


def _b_trap(world, content, person, rng, began, beat):
    t = _text(content, "trap")
    return "card", core.card(t, rng, "trap", began, [core.choice(t, "disarm"), core.choice(t, "leave")], {})


def _b_spring(world, content, person, rng, began, beat):
    from .healing import heal, wounds
    from .mana import pool
    t = _text(content, "spring")
    conf = _cfg(content).get("spring") or {}
    _, most = wounds(world, person)
    heal(world, person, float(conf.get("heal", 0.5)) * most)
    full = pool(world, person)
    person.mp = min(full, person.mp + float(conf.get("mana", 0.5)) * full)
    return "done", core.done(str(t.get("title", "A spring")), core.say(t.get("intro"), rng), beat, lines=[str(t.get("done", ""))])


def _b_purse(world, content, person, rng, began, beat):
    t = _text(content, "purse")
    k = _floor_of(content, person)
    rank = halls.floors(content)[k]["rank"]
    paid = halls.pay_coin(world, content, person, float(halls.cfg(content)["coin"]["per_floor"].get(rank, 0.0)) * float((_cfg(content).get("purse") or {}).get("share", 0.5)) * halls.reward_share(world, content, person, k))
    person.halls["run"]["earned"]["coin"] = round(person.halls["run"]["earned"]["coin"] + paid, 2)
    return "done", core.done(str(t.get("title", "A purse")), core.say(t.get("intro"), rng), beat, lines=[str(t.get("done", "")) + (f" ({paid:g} coin)" if paid else " (the Halls pay no more coin this week)")], coin=paid)


def _b_supplies(world, content, person, rng, began, beat):
    t = _text(content, "supplies")
    item = content.config["combat"]["potion_item"]
    count = int((_cfg(content).get("supplies") or {}).get("potions", 1))
    person.inventory[item] = person.inventory.get(item, 0) + count
    person.halls["run"]["earned"]["items"].append({"label": f"{count} healing potion" + ("s" if count != 1 else ""), "grade": "", "prize": False})
    return "done", core.done(str(t.get("title", "Supplies")), core.say(t.get("intro"), rng), beat, lines=[str(t.get("done", ""))])


def _b_nothing(world, content, person, rng, began, beat):
    t = _text(content, "nothing")
    return "done", core.done(str(t.get("title", "Nothing")), core.say(t.get("intro"), rng), beat, lines=[str(t.get("done", ""))])


BUILD = {"foe": _b_foe, "wounded": _b_wounded, "ambush": _b_ambush, "shrine": _b_shrine, "spring": _b_spring, "cache": _b_cache, "trap": _b_trap, "purse": _b_purse,
         "supplies": _b_supplies, "nothing": _b_nothing}


# --- answering a card --------------------------------------------------------------------------------------------------------------------------

def choose_refusal(world, content, person, cid: str) -> str:
    card = pending(person)
    if not card:
        return "there is nothing to decide"
    if cid not in [c["id"] for c in card["choices"]]:
        return "that is not one of the choices"
    return ""


def choose(world, content, person, cid: str, n: int) -> dict:
    """The adventurer answers the card: a fight begins, or the result is paid at once."""
    card = pending(person)
    rid = card["id"]
    state = person.halls
    state.pop("card", None)
    rng = random.Random(f"{world.seed}:halls-explore:{person.id}:{card['beat']}:{cid}")
    t = _text(content, rid)
    if cid == FIGHTS.get(rid):
        return halls.send_fight(world, content, person, card["data"]["fight"], n)
    if cid in ("avoid", "leave"):
        state["result"] = core.done(str(card["title"]), "You go back to the rest area.", n)
        return {"outcome": "done", "what": "choose"}
    if cid == "pray":
        conf = _cfg(content).get("shrine") or {}
        blessed = rng.random() < float(conf.get("buff_chance", 0.6))
        eff = dict(rng.choice(list(conf["buffs"] if blessed else conf["curses"])))
        eff["when"] = "fight"
        core.add_effect(state, eff)
        text = f"{'A warmth settles on you' if blessed else 'A chill settles on you'}: {eff.get('label', eff['status'])}, for the next floor."
        state["result"] = core.done(str(card["title"]), text, n, lines=[str(_cfg(content)["text"].get("effects", ""))])
    elif cid == "take":
        found_item = _find(world, content, person, rng)
        state["result"] = core.done(str(card["title"]), f"You take {found_item['label']}.", n, lines=["It is in your pack."], item=found_item)
    elif cid == "disarm":
        conf = _cfg(content).get("trap") or {}
        if rng.random() < float(conf.get("disarm", 0.6)):
            found_item = _find(world, content, person, rng)
            state["result"] = core.done(str(card["title"]), f"The lock gives. Inside: {found_item['label']}.", n, lines=["It is in your pack."], item=found_item)
        else:
            from .healing import wounds
            hp, most = wounds(world, person)
            lost = float(conf.get("damage", 0.25)) * most
            person.hp = max(1.0, hp - lost)
            state["result"] = core.done(str(card["title"]), "The trap goes off.", n, lines=[f"It takes {lost:.0f} hit points."])
    world.events.append(Event(cycle=n, kind="halls", actor=person.id, action="explore", text=f"{person.name} {t.get(cid, {}).get('label', cid).lower()}."))
    return {"outcome": "done", "what": "choose"}
