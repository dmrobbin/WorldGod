"""The journal: what the character is after and what they have been told (docs/MENUS_G7.md, M1).

Everything here is read from state the engine already keeps. Nothing is written, nothing is random, and a world with no player never calls it,
so the digests cannot move. It owns three things the page used to guess or not show:

    goals(...)      the next sensible steps, in order. The first is the goal line on every screen (player_view["goal"]).
    orders(...)     the pieces the character has handed to a crafter: with the smith, or ready to collect.
    heard(...)      the dungeons they have heard of and the news they have been told.

A goal is {"id", "text", "step"}: `step` is a step in the shape the menu's refusals use (refusals.py: action, move, wait, party or info), so the
page runs it the way it runs any other next step. A character always has at least one goal.
"""
from __future__ import annotations

from . import costs, counter, depths, monster_player, monsters, ranks, refusals, travel
from .healing import wounds

HURT_BELOW = 0.6   # the share of hit points under which mending is the next sensible thing


def rank_next(world, content, person) -> dict | None:
    """What it takes to reach the next rank, in words: {"rank", "needs": [str]}; None at the top. A monster's rank comes from evolving, so its next rank is its next stage's rating."""
    if monster_player.is_monster(person):
        return _monster_next(world, content, person)
    order = ranks.letters(content)
    i = order.index(person.rank) if person.rank in order else 0
    if i + 1 >= len(order):
        return None
    need = content.config["ranks"]["clears_to_promote"]
    left = max(0, need - person.clears)
    plural = "dungeon" if left == 1 else "dungeons"
    return {"rank": order[i + 1], "needs": [f"Clear {left} more rank {person.rank} {plural}" if left else f"Clear one more rank {person.rank} dungeon"]}


def _monster_next(world, content, person) -> dict | None:
    """The next evolution's rating and what stands in its way: the bio-mass, the level floor, and the other requirements (monsters.unmet)."""
    nxt = monsters.next_stage(content, person)
    if nxt is None:
        return None
    needs = [x for x in monsters.unmet(content, person, nxt, world.cycle) if not x.startswith("level ")]
    floor = monster_player.level_floor(content, nxt)
    if person.level < floor:
        needs.insert(0, f"level {floor} (has {person.level})")
    return {"rank": nxt.get("rating") or person.rank, "needs": needs or ["nothing: it can evolve now"]}


def conditions(world, content, person) -> list:
    """What is true of the character now that they might not see on a bar: [{"id", "label", "blurb"}]."""
    out = []
    hp, most = wounds(world, person)
    if most > 0 and hp < most * HURT_BELOW:
        out.append({"id": "hurt", "label": "Badly hurt", "blurb": "Mend your wounds at an infirmary or an inn before you fight."})
    elif most > 0 and hp < most - 1e-6:
        out.append({"id": "wounded", "label": "Wounded", "blurb": "Not at full strength. Rest or be treated."})
    if any(c.npc_id == person.id for c in world.champions):
        out.append({"id": "blessed", "label": "Blessed", "blurb": "A goddess favours you for now."})
    if counter.signed_on(person):
        out.append({"id": "signed_on", "label": "Signed on", "blurb": "The adventurers' guild will take you into its dungeons."})
    elif counter.sign_on_cfg(content)["required"]:
        out.append({"id": "unsigned", "label": "Not signed on", "blurb": "You must sign on at a guild hall to go into a dungeon."})
    if person.away:
        out.append({"id": "inside", "label": "In a dungeon", "blurb": "Your party is inside. The world goes on without you, and you come back to what it did."})
    if person.held or person.stand_in:
        out.append({"id": "away", "label": "Away", "blurb": "Your character is held while you are away."})
    return out


def orders(world, content, person) -> list:
    """Pieces handed to a crafter, [{"id", "name", "where", "place", "state", "ready_in"?, "step"}]: "with the smith" or "ready to collect"."""
    from .gear import by_owner, label
    out = []
    for item in sorted((g for g in by_owner(world).get(person.id, ()) if (g.custody or g.ready)), key=lambda g: g.id):
        crafter = world.npcs.get(item.custody) if item.custody else None
        place = world.places.get(crafter.workplace) if crafter is not None and crafter.workplace else None
        row = {"id": item.id, "name": label(item), "state": "ready to collect" if item.ready else "with the smith",
               "where": _where(world, place), "place": place.id if place is not None else None}
        if not item.ready and crafter is not None and item.commissioned >= 0:
            beats = costs.ready_in(world, content, crafter, item, item.commissioned)
            if beats is not None:
                row["ready_in"] = {"beats": max(0, item.commissioned + beats - world.cycle), "label": costs.duration_label(max(0, item.commissioned + beats - world.cycle), content)}
        row["step"] = _walk_to(world, content, person, place, "Collect it" if item.ready else "Go to the " + content.places["kinds"][place.kind]["label"].lower()) if place is not None else None
        out.append(row)
    return out


def _where(world, place) -> str:
    if place is None:
        return ""
    site = world.sites.get(place.site)
    return f"{place.name} in {site.name}" if site is not None and site.kind == "settlement" else place.name


def _walk_to(world, content, person, place, why: str) -> dict | None:
    """A move step to a known place (this settlement's walk, or the trip), or None when the person is already there."""
    if place is None or person.place == place.id:
        return None
    if place.site == person.site:
        return refusals._go(world, content, person, place, why)
    legs, _ = travel.plan(world, content, person, {"type": "place", "id": place.id})
    if not legs:
        return None
    beats = sum(leg[2] for leg in legs)
    label = costs.duration_label(beats, content)
    return {"kind": "move", "label": f"{why} in {world.sites[place.site].name} ({label})", "to": {"type": "place", "id": place.id}, "beats": beats,
            "open": travel.is_open(world, content, place.id), "time": {"kind": "timed", "beats": beats, "label": label}}


def goals(world, content, person, options: dict | None = None, offers: list | None = None) -> list:
    """The next sensible steps, first the most pressing: [{"id", "text", "step"}]. `options` is session.dungeon_options for the player (it already
    knows the party and the sign-on) and `offers` is offers.view; both are worked out once by the caller."""
    out: list = []
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return out  # busy: the page says what they are doing, and nothing else is theirs to do now
    if depths.is_below(person):   # a monster of the Depths: the rest area's own goals (depths.goals)
        return depths.goals(world, content, person)
    if (getattr(person, "halls", None) or {}).get("run"):   # an adventurer in the Proving Halls: the rest area's own goals (halls.goals)
        from . import halls
        return halls.goals(world, content, person)
    for o in offers or []:
        if o["kind"] != "sign_on":  # a class offer or an elder's hunt waits on an answer
            out.append({"id": f"offer:{o['id']}", "text": f"Answer the offer waiting for you: {o['label']}", "step": None})
    hp, most = wounds(world, person)
    if most > 0 and hp < most * HURT_BELOW:
        out.append({"id": "mend", "text": "Mend your wounds", "step": refusals._heal_step(world, content, person)})
    for order in orders(world, content, person):
        if order["state"] == "ready to collect":
            out.append({"id": f"collect:{order['id']}", "text": f"Collect your {order['name']}" + (f" at the {order['where']}" if order["where"] else ""),
                        "step": order["step"] or {"kind": "action", "action": "collect_gear", "target": None, "label": "Collect it"}})
    from . import quests
    out.extend(quests.goal_lines(world, content, person))   # the jobs taken from the guild board: the next step of each (a ready one says to turn it in)
    dungeons = (options or {}).get("dungeons") or []
    if monster_player.is_monster(person):   # a monster has no guild to sign on with, no board and no smith: its goals are its own (the labyrinth's, docs/LABYRINTHS.md)
        pass
    elif party_caste(content, person) == "laborer":   # a worker's first steps are their trade's (T50); the guild is theirs to find
        out.extend(_worker_goals(world, content, person))
    elif counter.sign_on_cfg(content)["required"] and not counter.signed_on(person):
        out.extend(_caste_goals(world, content, person))
        missing, step = refusals.enter_refusal(world, content, person, _any_dungeon(world), "sign on at the guild hall first")
        out.append({"id": "sign_on", "text": "Sign on with the adventurers' guild", "step": step})
    else:
        out.extend(_caste_goals(world, content, person))
        out.extend(_dungeon_goals(world, content, person, options or {}, dungeons))
    for order in (orders(world, content, person) if not monster_player.is_monster(person) else ()):
        if order["state"] != "ready to collect":
            ready = f", ready in about {order['ready_in']['label']}" if order.get("ready_in") else ""
            out.append({"id": f"wait:{order['id']}", "text": f"Your {order['name']} is with the smith{ready}", "step": order["step"]})
    if not out:
        out.append(_idle(world, content, person))
    return out


def party_caste(content, person) -> str:
    return content.classes.get(getattr(person, "cls", ""), {}).get("caste") or ""


def first_step_rows(content, person) -> list:
    """The actions config `first_steps` lists for this character: by the archetype of a labourer's class or the family of a noble's, else the caste's default. [] for a fighter."""
    from . import gathering
    caste = party_caste(content, person)
    rows = ((content.config.get("first_steps") or {}).get(caste)) or {}
    spec = content.classes.get(person.cls, {})
    key = gathering.trade_of(content, person) if caste == "laborer" else spec.get("family")
    return list(rows.get(key) or rows.get("default") or [])


def first_step_problems(content) -> list[str]:
    """Content check: config `first_steps` names a caste, a key (an archetype or a family, or `default`) and rows that are `{action: an action id, text?: str, at?: a kind of place}`."""
    out: list[str] = []
    kinds = (content.places or {}).get("kinds") or {}   # a content with no places (the model dormant) has no kinds to check `at` against
    for caste, by_key in ((content.config.get("first_steps") or {}).items()):
        if caste not in ("laborer", "noble"):
            out.append(f"config first_steps.{caste}: a fighter's first step is the guild's, so only laborer and noble are listed")
            continue
        for key, rows in (by_key or {}).items():
            for row in rows or []:
                if not isinstance(row, dict) or row.get("action") not in content.actions:
                    out.append(f"config first_steps.{caste}.{key}: {row!r} is not {{action: an action id}}")
                elif row.get("at") is not None and kinds and row["at"] not in kinds:
                    out.append(f"config first_steps.{caste}.{key}: {row['at']!r} is not a kind of place")
    return out


def _prayed_today(world, content, person) -> bool:
    from . import schedule
    return person.prayed_day == world.cycle // schedule.day_beats(content) and getattr(person, "prayed_count", 0) >= content.config["prayer"]["per_day"]


def _trade_goal(world, content, person) -> dict | None:
    """The first of the character's first-step actions that has a step: the action itself where it can be taken, else the menu's walk to the place. Its text is the row's `text`, else the action's verb."""
    for row in first_step_rows(content, person):
        if row["action"] == "pray" and _prayed_today(world, content, person):   # the day's gift is taken: prayer is no longer the next thing to do
            continue
        text = row.get("text") or content.actions[row["action"]]["verb"]
        here = world.places.get(person.place)
        if row.get("at") and (here is None or here.kind != row["at"]):   # a craft's bench is at its own kind of place (the menu's own walk would go to the first of the four)
            step = refusals.step_to(world, content, person, {row["at"]}, text)
            if step is not None:
                return {"id": f"trade:{row['action']}", "text": text, "step": step}   # (a shut place stays a walk that is shut: the page reads "Wait until 07:00" on it and marks the place as the goal on the map)
            continue
        step = _menu_step(world, content, person, row["action"])
        if step is not None:
            return {"id": f"trade:{row['action']}", "text": text, "step": step}
    return None


def _caste_goals(world, content, person) -> list:
    """A noble's first step when their family has one (a faith noble prays at the temple); nothing for a fighter, and for a noble of a family with none (the guild's path is the same as a fighter's)."""
    if party_caste(content, person) != "noble":
        return []
    goal = _trade_goal(world, content, person)
    return [goal] if goal else []


def _worker_goals(world, content, person) -> list:
    """A labourer's goals: leave the wild for town if they are in it, sell what they carry (a worker's haul is the point of the work), and work at their trade. No dungeon, potion or hunt."""
    town = [g for g in _town_goals(world, content, person) if g["id"] in ("return", "sell")]   # (in the open country the way back is the only goal that _town_goals gives)
    trade = _trade_goal(world, content, person)
    return town + ([trade] if trade else [])


def _timed(beats: int, content) -> dict:
    return {"kind": "timed", "beats": beats, "label": costs.duration_label(beats, content)}


def _dungeon_goals(world, content, person, options: dict, dungeons: list) -> list:
    """The goals that lead to a dungeon, in order. Only a dungeon the character's rank allows is ever the goal (one above it is on the board to be
    heard of, not to be walked to). Each state has a step the page can press: take companions along, wait for them, walk to the mouth, go in. After a
    run, or when only dungeons above the rank are known, the town's own chain (_town_goals) comes before a call to hear of another."""
    if not dungeons:
        missing, step = refusals.discovery_refusal(world, content, person)
        return [{"id": "hear_of_a_dungeon", "text": "Hear of a dungeon", "step": step}]
    allowed = ranks.index(content, ranks.party_rank(content, [person]))
    fit = [d for d in dungeons if ranks.index(content, d["rank"]) <= allowed]
    if not fit:
        found = _town_goals(world, content, person)
        missing, step = refusals.discovery_refusal(world, content, person)
        return found + [{"id": "hear_of_a_dungeon", "text": "Hear of a dungeon you can enter", "step": step}]
    d = min(fit, key=lambda d: (not d["can_enter"], not d["here"], (d.get("time") or {}).get("beats", 0), d["id"]))
    party = d.get("party") or {}
    followers = options.get("followers") or []
    have, need = party.get("have", 1), party.get("min", 2)
    out = []
    if have < need:
        coming = [f for f in followers if f["coming"]]
        if coming and have + len(coming) >= need:  # they were asked: the thing to do is let them arrive
            beats = max(f["arrives_in"] for f in coming) + 1
            names = " and ".join(f["name"] for f in coming)
            out.append({"id": "wait_for_party", "text": f"Wait for {names} to reach you",
                        "step": {"kind": "wait", "label": f"Wait for {names} (about {costs.duration_label(beats, content)})", "beats": beats, "time": _timed(beats, content)}})
        else:
            step = _party_step(world, content, person, need - have - len(coming)) or party.get("next_step")
            out.append({"id": "party", "text": f"Find companions: a dungeon takes {party.get('min', 2)} to {party.get('max', 6)}", "step": step})
    elif d["can_enter"]:
        here = [f["id"] for f in followers if f["here"]]
        out.append({"id": "enter", "text": f"Go into {d['name']}",
                    "step": {"kind": "enter", "dungeon": d["id"], "companions": here, "label": f"Go into {d['name']}", "beats": 0}})
    else:
        out.append({"id": "reach", "text": f"Travel to {d['name']}", "step": d.get("next_step")})
    return out + _town_goals(world, content, person)


def _party_step(world, content, person, how_many: int) -> dict | None:
    """Ask the people nearest the character's own strength along, when they stand where companions are asked: a "party" step the page sends as it
    sends any other (POST /api/player/party). None away from the guild hall or an inn (the party's own next step is the walk there)."""
    from . import party
    if how_many < 1 or not party.asking_place(world, content, person) or person.shift or person.trip is not None:
        return None
    picks = party.candidates(world, content, person)[:how_many]
    if not picks:
        return None
    names = " and ".join(world.npcs[c].name for c in picks)
    beats = max([party.walk_beats(world, content, person, world.npcs[c])[0] or 0 for c in picks] + [0])
    when = f" (they reach you in about {costs.duration_label(beats, content)})" if beats else ""
    return {"kind": "party", "label": f"Ask {names} to come along{when}", "companions": list(party.members(world, person.id)) + picks,
            "beats": beats, "time": _timed(beats, content) if beats else {"kind": "instant", "beats": 0, "label": costs.INSTANT_LABEL}}


def _closed_to_wait(world, content, step: dict | None, why: str) -> dict | None:
    """A walk to a place that is shut becomes a wait until it opens: a step the page can press, not a walk to a locked door."""
    if step is not None and step.get("kind") == "move" and step.get("open") is False and step.get("opens") is not None:
        wait = refusals._wait_step(world, content, step["opens"], why)
        wait["time"] = _timed(wait["beats"], content)
        wait["label"] = f"Wait until {step['opens'] % 24:02d}:00 ({wait['time']['label']})"
        return wait
    return step


def _town_goals(world, content, person) -> list:
    """What a character who is not on a dungeon's errand does next, most useful first: leave the wild and go back to a settlement, sell what they
    carry, make the first purchase (a healing potion), hunt for coin and experience. Each is a goal with a step; the first that applies leads."""
    from . import pack, party
    out = []
    here_site = world.sites.get(person.site)
    if here_site is None or here_site.kind != "settlement":
        step = refusals.step_to(world, content, person, {"guild_hall"}, "Head back to town")
        if step is not None:
            out.append({"id": "return", "text": "Head back to town", "step": step})
            return out  # nothing else is done in the open country
    for row in pack.rows(world, content, person):
        if row.get("step"):
            out.append({"id": "sell", "text": "Sell what you carry", "step": row["step"]})
            break
    potion = content.config["combat"]["potion_item"]
    if (person.inventory or {}).get(potion, 0) < 1 and "buy_potion" in content.actions:
        step = _menu_step(world, content, person, "buy_potion")
        price = costs.describe(world, content, person, "buy_potion", None)["cost"]["coin"]
        if step is not None and person.wealth >= price:
            out.append({"id": "first_purchase", "text": "Buy a healing potion", "step": _closed_to_wait(world, content, step, "Buy a healing potion")})
    hunt = _menu_step(world, content, person, "hunt_wild", "near")
    if hunt is not None:
        out.append({"id": "hunt", "text": "Hunt for coin and experience", "step": _closed_to_wait(world, content, hunt, "Hunt")})
    return out


def _menu_step(world, content, person, action: str, target=None) -> dict | None:
    """The step for one of the player's menu actions: the action itself when it can be taken here, else the menu's own next step toward it."""
    from .agents import player_menu
    entries = [e for e in player_menu(world, content, person, adventure=True) if e["action"] == action and (target is None or e["target"] == target)]
    found = next((e for e in entries if e["eligible"]), None)
    if found is not None:
        return {"kind": "action", "action": action, "target": found["target"], "time": found["time"], "cost": found["cost"], "label": found["verb"]}
    for e in entries:
        if e.get("next_step"):
            return e["next_step"]
    return None


def _any_dungeon(world):
    """enter_refusal wants a dungeon to name; the sign-on branch never reads it, so any one will do."""
    from types import SimpleNamespace
    return next(iter(world.dungeons.values()), SimpleNamespace(id="", rank="F"))


def _idle(world, content, person) -> dict:
    """With nothing pressing, a suggestion: never an empty goal line."""
    if monster_player.is_monster(person):
        return {"id": "idle", "text": "Rest, grow stronger, and find your way", "step": {"kind": "info", "label": "Rest in the open"}}
    here = world.places.get(person.place)
    if here is not None and here.kind == "guild_hall" and "read_notice_board" in content.actions:
        info = costs.describe(world, content, person, "read_notice_board", None)
        return {"id": "idle", "text": "The guild board might have work", "step": {"kind": "action", "action": "read_notice_board", "target": None,
                                                                                     "time": info["time"], "cost": info["cost"], "label": "Read the notice board"}}
    step = refusals.step_to(world, content, person, {"guild_hall"}, "The guild board might have work: go to the guild hall")
    return {"id": "idle", "text": "The guild board might have work", "step": step or {"kind": "info", "label": "Ask around at an inn for work"}}


def heard(world, content, person, options: dict | None = None, limit: int = 30) -> list:
    """What they have been told, newest first: the dungeons they know of (with the step toward each) and the news from elsewhere."""
    out = []
    for d in (options or {}).get("dungeons") or []:
        out.append({"kind": "dungeon", "id": d["id"], "text": f"{d['name']}: {d['feel']}" if d.get("feel") else d["name"], "rank": d["rank"],
                    "step": d.get("next_step"), "can_enter": d["can_enter"]})
    for line in reversed(person.news_heard or []):
        out.append({"kind": "news", "text": line})
    return out[:limit]


def view(world, content, person, options: dict | None = None, offers: list | None = None) -> dict:
    """The journal window: {"goal", "goals", "heard", "orders", "held"?, "empty": {...}}. Reads only."""
    from . import reservations
    all_goals = goals(world, content, person, options, offers)
    goal = all_goals[0] if all_goals else None
    out = {"goal": goal, "goals": all_goals, "heard": heard(world, content, person, options), "orders": orders(world, content, person),
           "empty": {"heard": "Nothing yet. Read the notice board at the guild hall, or listen at an inn.",
                     "orders": "No orders. A smith or an enchanter takes commissions at their shop."}}
    from . import quests
    rows = quests.journal_rows(world, content, person)
    if rows:
        out["quests"] = rows
    held = [d for d in ((options or {}).get("dungeons") or []) if d["id"] in reservations.held(world)]
    if held:
        out["held"] = {"id": held[0]["id"], "name": held[0]["name"]}
    return out
