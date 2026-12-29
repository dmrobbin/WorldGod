"""The adventurers' guild board's quests for players (G14 T37).

A quest is a name, one or more goals and a reward; some have a time limit or a failure condition and a penalty. This is its own store, `World.adv_quests`, and has nothing
to do with `World.quests` (the world-mode commission, cycle.py). Only a player's character takes one, and only at the guild hall of a guild: no computer-played person ever does,
so a world without a player never reaches any of this and the digests cannot move.

The board. What a guild posts is worked out, not stored: for the guild, the board period (`config quests.refresh_beats`) and the rank of the one who looks, a stream of its own
(`random.Random` on the world's seed, the guild, the period and the rank; the world's streams are never drawn from) picks `slots` quests from content/quests.yaml that are for that rank
(its own and `rank_window` above). So reading the board changes nothing, and it shows the same notices to everyone of a rank. A notice is left off the board when its payer could not cover
its coin reward, and when someone has taken it. Taking one stores the record (status "offered" -> "active").

Money. When a quest is taken the guild sets its reward aside (the payer's purse -> the quest's escrow) and the taker's deposit, if it asks one, goes into the escrow too. Turned in, the
whole escrow goes to the taker; lost, it goes back to the payer, and a fine is paid to the payer from the taker's purse. `money.total_coin` counts the escrow, so no coin is made or lost.
The reward is paid when the quest is turned in at the board, not when its goals are met: a delivery is only handed over there, the guild checks the work there, and one place to be paid keeps
a player from losing a reward to a stray beat. The escrow means the guild can always pay what it posted.

Progress is a small hook for each kind of goal (a kill in a hunt or a labyrinth fight, a dungeon cleared, arriving at a place); `sweep` runs once a beat while any quest is taken (reach goals,
deadlines, a character who has fallen). A delivery is counted from what the character carries when the board is read and taken when the quest is turned in.
"""
from __future__ import annotations

import random

from . import costs, counter, placebuild, ranks
from .model import Event, Quest

KINDS = ("kill", "clear", "deliver", "reach")
OPS = ("accept", "abandon", "turn_in")
UNLISTED = frozenset({"quest_accept", "quest_abandon", "quest_turn_in"})   # the menu marks these `unlisted`: the lists show the one Quest board row, and the window sends them
PAYERS = ("guild", "region")
CONDITIONS = ("wiped",)
RECENT = 5   # how many closed quests the window keeps showing


def cfg(content) -> dict:
    return (content.config.get("quests") or {}) if getattr(content, "config", None) else {}


def templates(content) -> dict:
    return getattr(content, "quests", None) or {}


# --- the content check -----------------------------------------------------------------------------------------------------------------------------

def problems(content) -> list[str]:
    """What is wrong with content/quests.yaml and config quests, as readable lines. Content with no quests.yaml asks nothing."""
    quests = getattr(content, "quests", None)
    if quests is None:
        return []
    out = []
    letters = ranks.letters(content)
    conf = cfg(content)
    for key in ("slots", "refresh_beats", "rank_window"):
        if not isinstance(conf.get(key), int) or conf[key] < (0 if key == "rank_window" else 1):
            out.append(f"config quests.{key}: needs a whole number")
    for aid in ("quest_board", "quest_accept", "quest_abandon", "quest_turn_in"):
        if aid not in content.actions:
            out.append(f"quests: the action {aid} is missing")
    markets = content.config.get("market", {}).get("base_prices", {})
    categories = content.config.get("gear", {}).get("categories", {})
    place_kinds = (content.places or {}).get("kinds", {})
    for qid, spec in sorted(quests.items()):
        who = f"quest {qid}"
        if spec.get("rank") not in letters:
            out.append(f"{who}: rank {spec.get('rank')!r} is not a rank")
        for key in ("name", "text"):
            if not isinstance(spec.get(key), str) or not spec[key].strip():
                out.append(f"{who}: needs a {key}")
        if "blow" in f"{spec.get('name', '')} {spec.get('text', '')}".lower().replace("blows", "blow"):
            out.append(f"{who}: says \"blow\": the words are attack and hit")
        goals = spec.get("goals")
        if not goals or not isinstance(goals, list):
            out.append(f"{who}: needs at least one goal")
            goals = []
        for goal in goals:
            kind = goal.get("kind")
            if kind not in KINDS:
                out.append(f"{who}: goal kind {kind!r} is not one of {', '.join(KINDS)}")
                continue
            if not isinstance(goal.get("need"), int) or goal["need"] < 1:
                out.append(f"{who}: a {kind} goal needs a whole number `need` of at least 1")
            if kind == "kill" and goal.get("line") not in content.monsters:
                out.append(f"{who}: kill goal names the line {goal.get('line')!r}, which is not a monster line")
            if kind == "clear" and goal.get("rank") not in letters:
                out.append(f"{who}: clear goal names the rank {goal.get('rank')!r}")
            if kind == "deliver" and not (goal.get("item") in markets) ^ (goal.get("gear") in categories):
                out.append(f"{who}: a deliver goal names one material the market trades in (item) or one category of gear (gear)")
            if kind == "reach":
                # with the location model dormant (no places.yaml, or switched off) there are no kinds of place to check against, as places_problems checks nothing then
                named = bool(goal.get("place_kind")) if not placebuild.enabled(content) else goal.get("place_kind") in place_kinds
                if not ((goal.get("region") == "away") ^ named):
                    out.append(f"{who}: a reach goal names `region: away` or a `place_kind` that exists")
        reward = spec.get("reward") or {}
        if not isinstance(reward.get("coin"), (int, float)) or reward["coin"] < 0:
            out.append(f"{who}: the reward needs a coin sum (0 or more)")
        if reward.get("payer", "guild") not in PAYERS:
            out.append(f"{who}: the payer {reward.get('payer')!r} must be one of {', '.join(PAYERS)}")
        for item in (reward.get("item") or {}):
            if item not in markets:
                out.append(f"{who}: the reward item {item!r} is not a material")
        fail = spec.get("fail") or {}
        for key in fail:
            if key not in ("deadline_beats", "condition"):
                out.append(f"{who}: fail has no {key!r}")
        if "deadline_beats" in fail and (not isinstance(fail["deadline_beats"], int) or fail["deadline_beats"] < 1):
            out.append(f"{who}: deadline_beats must be a whole number of beats")
        if "condition" in fail and fail["condition"] not in CONDITIONS:
            out.append(f"{who}: the failure condition {fail['condition']!r} must be one of {', '.join(CONDITIONS)}")
        penalty = spec.get("penalty") or {}
        for key in penalty:
            if key not in ("deposit", "coin"):
                out.append(f"{who}: penalty has no {key!r}")
    return out


# --- the board --------------------------------------------------------------------------------------------------------------------------------------

def gate(world, content, person) -> str:
    """Why this person cannot use a guild board ("" when they can): only a player's own character does, not a monster, and only one who has signed on with the guild."""
    from . import monster_player
    if not getattr(person, "controlled_by", ""):
        return "only a player's character takes the guild's quests"
    if monster_player.is_monster(person):
        return "a monster takes no jobs from the guild"
    if not templates(content):
        return "the guild has no quests posted"
    if counter.guild_of(world, person.region) is None:
        return "there is no guild here"
    if not counter.signed_on(person):
        return "sign on with the guild first"
    return ""


def period_of(world, content) -> int:
    return world.cycle // max(1, cfg(content).get("refresh_beats", 480))


def _payer(world, region_id: str, name: str):
    return counter._payer(world, region_id, "guild" if name == "guild" else "market")


def _balance(world, account) -> float:
    from .money import _balance
    return _balance(world, account) if account is not None else 0.0


def _beats_per_day(content) -> int:
    return max(1, round(1440 / costs.minutes_per_beat(content)))


def span(beats: int, content) -> str:
    """"2 days", "1 day 6 h", "4 h": a number of beats as the board says it."""
    per = _beats_per_day(content)
    days, rest = divmod(int(beats), per)
    left = costs.duration_label(rest, content) if rest else ""
    if not days:
        return left or "less than a minute"
    return f"{days} day{'s' if days != 1 else ''}" + (f" {left}" if left else "")


def _make(world, content, guild, tid: str, offer_id: str, posted: int) -> Quest:
    spec = templates(content)[tid]
    goals = [{"kind": g["kind"], "params": {k: v for k, v in g.items() if k not in ("kind", "need")}, "need": int(g["need"]), "have": 0} for g in spec["goals"]]
    reward = {"coin": float(spec["reward"].get("coin", 0)), "payer": spec["reward"].get("payer", "guild")}
    for key in ("xp", "item"):
        if spec["reward"].get(key):
            reward[key] = dict(spec["reward"][key]) if key == "item" else float(spec["reward"][key])
    return Quest(id=offer_id, name=spec["name"], template=tid, giver=guild.id, region=guild.region, goals=goals, reward=reward, fail=dict(spec.get("fail") or {}),
                 penalty=dict(spec.get("penalty") or {}), status="offered", posted=posted)


def _eligible_templates(content, rank: str) -> list[str]:
    own, window = ranks.index(content, rank), cfg(content).get("rank_window", 1)
    out = []
    sited = placebuild.enabled(content)
    for tid, spec in sorted(templates(content).items()):
        if not sited and any(g["kind"] == "reach" and g.get("place_kind") for g in spec["goals"]):
            continue   # no places to walk to while the location model is dormant: the board does not post it
        gap = own - ranks.index(content, spec["rank"])
        if 0 <= gap <= window:
            out.append(tid)
    return out


def offers(world, content, person) -> list[Quest]:
    """What the board of the guild in the character's region posts for them now: Quest records (status "offered") that are not stored. Reads only."""
    if gate(world, content, person):
        return []
    guild = counter.guild_of(world, person.region)
    rank = ranks.party_rank(content, [person])
    period = period_of(world, content)
    rng = random.Random(f"quests|{world.seed}|{guild.id}|{period}|{rank}")   # the board's own stream: nothing else draws from it, and it draws from nothing else
    picks = _eligible_templates(content, rank)
    picks = rng.sample(picks, min(cfg(content).get("slots", 3), len(picks)))
    posted = period * max(1, cfg(content).get("refresh_beats", 480))
    out = []
    for tid in sorted(picks):
        offer_id = f"{guild.id}:{period}:{rank}:{tid}"
        if offer_id in world.adv_quests:
            continue   # taken (by anyone) this period
        quest = _make(world, content, guild, tid, offer_id, posted)
        if not _can_pay(world, quest):
            continue   # the payer could not cover it: it is not posted
        out.append(quest)
    return out


def _can_pay(world, quest: Quest) -> bool:
    return _balance(world, _payer(world, quest.region, quest.reward["payer"])) + 1e-9 >= quest.reward["coin"]


def mine(world, person, *statuses) -> list[Quest]:
    """The quests this character took, oldest first, with one of the given statuses (any, when none are given)."""
    found = [q for q in world.adv_quests.values() if q.taker == person.id and (not statuses or q.status in statuses)]
    return sorted(found, key=lambda q: (q.accepted, q.id))


# --- goals: what they say and how far along they are ------------------------------------------------------------------------------------------------

def _plain(item: str) -> str:
    return item.replace("_", " ")


def _low(text: str) -> str:
    """The first letter small, the rest as it is (a rank letter stays a capital): "Kill 5 blue slimes" -> "kill 5 blue slimes"."""
    return text[:1].lower() + text[1:]


def goal_text(world, content, goal: dict) -> str:
    """"Kill 5 blue slimes", "Clear 2 dungeons of rank E or higher", "Hand in 5 iron", "Reach a temple"."""
    from . import wild
    need, p = goal["need"], goal["params"]
    if goal["kind"] == "kill":
        line = str((content.monsters.get(p["line"]) or {}).get("label") or "") or _plain(p["line"])
        return f"Kill {need} {line.lower()}{'s' if need != 1 else ''}"
    if goal["kind"] == "clear":
        return f"Clear {need} dungeon{'s' if need != 1 else ''} of rank {p['rank']}" + ("" if p["rank"] == ranks.letters(content)[-1] else " or higher")
    if goal["kind"] == "deliver":
        if "item" in p:
            return f"Hand in {need} {_plain(p['item'])}"
        from .gear import category_info
        return f"Hand in {need} {_plain(category_info(content, p['gear']).get('label') or p['gear']).lower()}"
    if p.get("region") == "away":
        return "Reach another region"
    kinds = (content.places or {}).get("kinds", {})
    label = str((kinds.get(p.get("place_kind")) or {}).get("label") or _plain(p.get("place_kind", "place"))).lower()
    return f"Reach {'an' if label[:1] in 'aeiou' else 'a'} {label}"


def _gear_pieces(world, person, category: str) -> list:
    """The pieces of this category in the pack (not worn, not with a crafter), the cheapest first: what a delivery takes."""
    from . import gear
    mine_ = [g for g in gear.by_owner(world).get(person.id, ()) if g.category == category and g.stowed and not (g.custody or g.ready or g.job)]
    return sorted(mine_, key=lambda g: (gear.worth(world, g), g.id))


def carried(world, content, person, goal: dict) -> int:
    """How much of a delivery goal the character carries now."""
    p = goal["params"]
    if "item" in p:
        return int((person.inventory or {}).get(p["item"], 0.0) + 1e-9)
    return len(_gear_pieces(world, person, p["gear"]))


def have_of(world, content, person, quest: Quest, goal: dict) -> int:
    """Progress on a goal as the board shows it: what the hooks counted, and for a delivery what is carried (while the quest is active)."""
    if goal["kind"] == "deliver" and quest.status == "active" and person is not None:
        return min(goal["need"], carried(world, content, person, goal))
    return min(goal["need"], goal["have"])


def goals_met(world, content, person, quest: Quest) -> bool:
    return all(have_of(world, content, person, quest, g) >= g["need"] for g in quest.goals)


# --- rows for the window ---------------------------------------------------------------------------------------------------------------------------

def _reward_words(content, reward: dict) -> list[str]:
    from .money import coins
    out = []
    if reward.get("coin"):
        out.append(f"{coins(reward['coin'])} coin")
    if reward.get("xp"):
        out.append(f"{round(reward['xp'])} experience")
    for item, n in sorted((reward.get("item") or {}).items()):
        out.append(f"{n} {_plain(item)}")
    return out


def _payer_label(world, content, quest: Quest) -> str:
    return "the guild" if quest.reward["payer"] == "guild" else "the realm's treasury"


def row(world, content, person, quest: Quest) -> dict:
    """One quest as the page shows it: {"id", "name", "text", "status", "goals", "reward", "deadline", "deposit", "fine", "condition", "ready", "why_not", ...}. Reads only."""
    from .money import coins
    spec = templates(content).get(quest.template) or {}
    goals = []
    for g in quest.goals:
        have = have_of(world, content, person, quest, g)
        goals.append({"kind": g["kind"], "text": goal_text(world, content, g), "need": g["need"], "have": have, "done": have >= g["need"]})
    deposit, fine = float(quest.penalty.get("deposit", 0.0)), float(quest.penalty.get("coin", 0.0))
    out = {"id": quest.id, "name": quest.name, "text": spec.get("text", ""), "status": quest.status, "rank": spec.get("rank", ""), "goals": goals,
           "reward": {"coin": quest.reward["coin"], "xp": quest.reward.get("xp", 0.0), "items": dict(quest.reward.get("item") or {}), "words": _reward_words(content, quest.reward),
                      "payer": _payer_label(world, content, quest)},
           "deposit": deposit, "fine": fine, "condition": quest.fail.get("condition", ""),
           "condition_text": "Fails if your party is wiped out in a dungeon." if quest.fail.get("condition") == "wiped" else "",
           "limit": span(quest.fail["deadline_beats"], content) if quest.fail.get("deadline_beats") else "",
           "penalty_text": _penalty_text(quest), "note": quest.note}
    if quest.status == "active":
        left = quest.deadline - world.cycle if quest.deadline >= 0 else None
        out["time_left"] = {"beats": left, "label": span(max(0, left), content) if left is not None else ""} if left is not None else None
        out["ready"] = all(g["done"] for g in goals)
        out["held"] = {"reward": round(quest.reward_held, 2), "deposit": round(quest.deposit_held, 2)}
    return out


def _penalty_text(quest: Quest) -> str:
    from .money import coins
    bits = []
    if quest.penalty.get("deposit"):
        bits.append(f"you put down a deposit of {coins(quest.penalty['deposit'])} coin, which you get back when you turn it in and lose if you fail or give up")
    if quest.penalty.get("coin"):
        bits.append(f"failing or giving up costs a fine of {coins(quest.penalty['coin'])} coin")
    return ("; ".join(bits)[:1].upper() + "; ".join(bits)[1:] + ".") if bits else ""


def view(world, content, person) -> dict:
    """The Quest board window: {"refusal", "guild", "coin", "refreshes_in", "posted": [rows], "active": [rows], "closed": [rows], "max_active"}. Reads only."""
    reason = gate(world, content, person)
    out = {"refusal": reason, "guild": "", "coin": round(person.wealth, 2), "posted": [], "active": [], "closed": [], "max_active": cfg(content).get("max_active", 3)}
    if reason:
        return out
    guild = counter.guild_of(world, person.region)
    refresh = max(1, cfg(content).get("refresh_beats", 480))
    out["guild"] = guild.name
    out["refreshes_in"] = span(refresh - world.cycle % refresh, content)
    out["posted"] = [_with_ask(world, content, person, row(world, content, person, q), q) for q in offers(world, content, person)]
    out["active"] = [row(world, content, person, q) for q in mine(world, person, "active")]
    for r in out["active"]:
        r["turn_in"] = refusal(world, content, person, "turn_in", r["id"])
        r["abandon_ok"] = not refusal(world, content, person, "abandon", r["id"])
    out["closed"] = [row(world, content, person, q) for q in reversed(mine(world, person, "done", "failed", "abandoned"))][:RECENT]
    return out


def _with_ask(world, content, person, r: dict, quest: Quest) -> dict:
    r["accept"] = {"ok": not refusal(world, content, person, "accept", quest.id), "reason": refusal(world, content, person, "accept", quest.id)}
    return r


# --- the rules ---------------------------------------------------------------------------------------------------------------------------------------

def refusal(world, content, person, op: str, quest_id: str) -> str:
    """Why this operation on this quest cannot be done now ("" when it can). The window shows it, and `session.interact` and the engine's requirements say the same words."""
    from .money import coins
    if op not in OPS:
        return "that is not something the board does"
    why = gate(world, content, person)
    if why:
        return why
    stored = world.adv_quests.get(quest_id)
    if op == "accept":
        if stored is not None:
            return "someone has already taken that quest" if stored.taker != person.id else "you have already taken that quest"
        quest = next((q for q in offers(world, content, person) if q.id == quest_id), None)
        if quest is None:
            return "that quest is not on the board"
        if len(mine(world, person, "active")) >= cfg(content).get("max_active", 3):
            return f"you already carry {cfg(content).get('max_active', 3)} quests"
        if any(q.template == quest.template for q in mine(world, person, "active")):
            return "you already have that quest"
        if not _can_pay(world, quest):
            return "the payer cannot cover that reward just now"
        deposit = float(quest.penalty.get("deposit", 0.0))
        if person.wealth + 1e-9 < deposit:
            return f"the deposit is {coins(deposit)} coin and you carry {coins(person.wealth)}"
        return ""
    if stored is None or stored.taker != person.id or stored.status != "active":
        return "that is not one of your active quests"
    if op == "turn_in":
        if person.region != stored.region:
            return "that board is in another region"
        short = [g for g in stored.goals if have_of(world, content, person, stored, g) < g["need"]]
        if short:
            return "not finished: " + "; ".join(_low(goal_text(world, content, g)) for g in short)
    return ""


def _event(world, person, text: str) -> None:
    world.events.append(Event(cycle=world.cycle, kind="quest", text=text, actor=person.id if person is not None else None))


def _hold(world, account, quest: Quest, amount: float, reason: str) -> None:
    """The payer's coin moves into the quest's escrow (the reward)."""
    from .money import _balance as bal, _set
    _set(world, account, bal(world, account) - amount)
    quest.reward_held += amount
    world.record("coin", f"escrow:{quest.id}", reason, amount)


def _release(world, quest: Quest, account, reward: float, deposit: float, reason: str) -> float:
    from .money import _balance as bal, _set
    total = reward + deposit
    quest.reward_held = max(0.0, quest.reward_held - reward)
    quest.deposit_held = max(0.0, quest.deposit_held - deposit)
    if quest.reward_held < 1e-9:
        quest.reward_held = 0.0
    if quest.deposit_held < 1e-9:
        quest.deposit_held = 0.0
    _set(world, account, bal(world, account) + total)
    world.record("coin", f"{account[0]}:{account[1]}", reason, total)
    return total


def apply(world, content, person, op: str, quest_id: str) -> str:
    """Do the operation (the engine's `quest` effect). Returns what the log adds after the action's own words (": Slime Cull ..."). The caller has already refused what cannot be done."""
    from .money import _balance as bal, _set, coins, person_account
    if op == "board":
        return ""
    if refusal(world, content, person, op, quest_id):
        return ""
    if op == "accept":
        quest = next(q for q in offers(world, content, person) if q.id == quest_id)
        world.adv_quests[quest.id] = quest
        quest.taker, quest.status, quest.accepted = person.id, "active", world.cycle
        if quest.fail.get("deadline_beats"):
            quest.deadline = world.cycle + int(quest.fail["deadline_beats"])
        _hold(world, _payer(world, quest.region, quest.reward["payer"]), quest, quest.reward["coin"], f"{person.name} takes {quest.name}")
        deposit = float(quest.penalty.get("deposit", 0.0))
        if deposit:
            who = person_account(world, person)
            _set(world, who, bal(world, who) - deposit)
            quest.deposit_held = deposit
            world.record("coin", f"escrow:{quest.id}", f"{person.name} puts down a deposit for {quest.name}", deposit)
        extra = f", a deposit of {coins(deposit)} coin put down" if deposit else ""
        extra += f", {span(quest.fail['deadline_beats'], content)} to do it" if quest.fail.get("deadline_beats") else ""
        return f": {quest.name}, {'; '.join(_low(goal_text(world, content, g)) for g in quest.goals)}{extra}"
    quest = world.adv_quests[quest_id]
    if op == "turn_in":
        return _turn_in(world, content, person, quest)
    return f": {quest.name}" + _close(world, content, person, quest, "abandoned", "you gave it up")


def _turn_in(world, content, person, quest: Quest) -> str:
    from .money import coins, person_account
    from .cycle import queue_xp
    for g in quest.goals:   # a delivery is taken from the pack now, and goes to the guild
        if g["kind"] != "deliver":
            continue
        _take(world, content, person, quest, g)
        g["have"] = g["need"]
    paid = _release(world, quest, person_account(world, person), quest.reward_held, quest.deposit_held, f"{person.name} turns in {quest.name}")
    got = [f"{coins(quest.reward['coin'])} coin"] if quest.reward["coin"] else []
    if quest.reward.get("xp"):
        queue_xp(world, content, person.id, float(quest.reward["xp"]))
        got.append(f"{round(quest.reward['xp'])} experience")
    for item, n in sorted((quest.reward.get("item") or {}).items()):
        person.inventory[item] = person.inventory.get(item, 0.0) + n
        got.append(f"{n} {_plain(item)}")
    quest.status, quest.closed = "done", world.cycle
    back = f", and your deposit of {coins(quest.penalty['deposit'])} coin back" if quest.penalty.get("deposit") else ""
    return f": {quest.name}, paid {' and '.join(got) or 'nothing'}{back}"


def _take(world, content, person, quest: Quest, goal: dict) -> None:
    """Hand a delivery goal's items to the board: a material goes to the guild's stock, a piece goes on the market's shelf of the guild's region."""
    guild = world.guilds.get(quest.giver)
    p = goal["params"]
    if "item" in p:
        person.inventory[p["item"]] = person.inventory.get(p["item"], 0.0) - goal["need"]
        if person.inventory[p["item"]] < 1e-9:
            person.inventory.pop(p["item"], None)
        if guild is not None:
            guild.stock[p["item"]] = guild.stock.get(p["item"], 0.0) + goal["need"]
        return
    for piece in _gear_pieces(world, person, p["gear"])[:goal["need"]]:
        piece.stowed, piece.owner, piece.region, piece.listed = False, None, quest.region, "market"


def _close(world, content, person, quest: Quest, status: str, why: str) -> str:
    """A quest ends badly (failed, or given up): the reward goes back to the payer, the deposit is lost to it, and a fine is paid to it from the taker's purse (what they have, at most)."""
    from .money import coins, person_account, transfer
    payer = _payer(world, quest.region, quest.reward["payer"])
    reward, deposit = quest.reward_held, quest.deposit_held
    _release(world, quest, payer, reward, deposit, f"{quest.name} {status}")
    fine = 0.0
    if quest.penalty.get("coin") and person is not None:
        fine = transfer(world, person_account(world, person), payer, float(quest.penalty["coin"]), f"{person.name} pays a fine for {quest.name}")
    quest.status, quest.closed, quest.note = status, world.cycle, why
    bits = []
    if deposit:
        bits.append(f"your deposit of {coins(deposit)} coin is lost")
    if fine:
        bits.append(f"a fine of {coins(fine)} coin is paid")
    return f", {' and '.join(bits)}" if bits else ""


# --- progress hooks ----------------------------------------------------------------------------------------------------------------------------------

def _active(world, person_id: str) -> list[Quest]:
    return sorted((q for q in world.adv_quests.values() if q.status == "active" and q.taker == person_id), key=lambda q: (q.accepted, q.id))


def _progress(world, content, person, quest: Quest, goal: dict, add: int) -> None:
    """Add to a counted goal, say how far it is, and say when the quest is ready to turn in."""
    before = goal["have"]
    goal["have"] = min(goal["need"], goal["have"] + add)
    if goal["have"] == before:
        return
    text = goal_text(world, content, goal)
    if goal["have"] >= goal["need"]:
        _event(world, person, f"{quest.name}: done ({_low(text)}).")
    else:
        _event(world, person, f"{quest.name}: {goal['have']} of {goal['need']} ({_low(text)}).")
    if goal["have"] >= goal["need"] and all(have_of(world, content, person, quest, g) >= g["need"] for g in quest.goals):
        _event(world, person, f"{quest.name} is ready to turn in at the guild board in {_region_name(world, quest.region)}.")


def _region_name(world, region_id: str) -> str:
    region = world.regions.get(region_id)
    return region.name if region is not None else region_id


def on_kills(world, content, person, lines: list[str]) -> None:
    """A fight was won (a hunt, a labyrinth fight): `lines` is the monster line of each creature that fell. Counts toward the character's kill goals."""
    if not world.adv_quests or not lines or not getattr(person, "controlled_by", ""):
        return
    for quest in _active(world, person.id):
        for goal in quest.goals:
            if goal["kind"] == "kill" and goal["have"] < goal["need"]:
                n = sum(1 for line in lines if line == goal["params"]["line"])
                if n:
                    _progress(world, content, person, quest, goal, n)


def on_clear(world, content, person, rank: str) -> None:
    """A dungeon of this rank was cleared by a party the character came out of."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return
    for quest in _active(world, person.id):
        for goal in quest.goals:
            if goal["kind"] == "clear" and goal["have"] < goal["need"] and ranks.index(content, rank) >= ranks.index(content, goal["params"]["rank"]):
                _progress(world, content, person, quest, goal, 1)


def on_wiped(world, content, person) -> None:
    """A party the character was in was wiped out in a dungeon: a quest that fails on it is lost."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return
    for quest in _active(world, person.id):
        if quest.fail.get("condition") == "wiped":
            _fail(world, content, person, quest, "your party was wiped out")


def _reached(world, content, person, goal: dict, quest: Quest) -> bool:
    p = goal["params"]
    if p.get("region") == "away":
        return bool(person.region) and person.region != quest.region and not person.away
    place = world.places.get(person.place)
    return place is not None and place.kind == p.get("place_kind")


def sweep(world, content, beat: int) -> None:
    """Once a beat while any quest is taken: reach goals, deadlines, and a character who is gone. No randomness; reads and writes only the quest store, the escrow and the payer."""
    for quest in sorted((q for q in world.adv_quests.values() if q.status == "active"), key=lambda q: q.id):
        person = world.npcs.get(quest.taker)
        if person is None:
            _fail(world, content, None, quest, "their character has fallen")
            continue
        for goal in quest.goals:
            if goal["kind"] == "reach" and goal["have"] < goal["need"] and _reached(world, content, person, goal, quest):
                _progress(world, content, person, quest, goal, 1)
        if quest.deadline >= 0 and beat >= quest.deadline:
            _fail(world, content, person, quest, "the time ran out")


def _fail(world, content, person, quest: Quest, why: str) -> None:
    detail = _close(world, content, person, quest, "failed", why)
    if person is not None:
        _event(world, person, f"Quest failed: {quest.name}, because {why}{detail}.")


# --- the journal and the goal line ---------------------------------------------------------------------------------------------------------------------

def journal_rows(world, content, person) -> list[dict]:
    """The Journal's Quests section: the active quests with their progress, then the last few that ended."""
    if not world.adv_quests:
        return []
    return [row(world, content, person, q) for q in mine(world, person, "active")] + [row(world, content, person, q) for q in list(reversed(mine(world, person, "done", "failed", "abandoned")))[:RECENT]]


def goal_lines(world, content, person) -> list[dict]:
    """A goal for each active quest, pointing at its next step: [{"id", "text", "step"}]. Ready ones (turn in at the board) first, then by the nearest deadline."""
    from . import refusals
    if not world.adv_quests:
        return []
    out = []
    for quest in sorted(mine(world, person, "active"), key=lambda q: (not goals_met(world, content, person, q), q.deadline if q.deadline >= 0 else 1 << 30, q.id)):
        done = goals_met(world, content, person, quest)
        if done:
            where = world.places.get(person.place)
            if where is not None and where.kind == "guild_hall" and person.region == quest.region:
                info = costs.describe(world, content, person, "quest_board", None)
                step = {"kind": "action", "action": "quest_board", "target": None, "time": info["time"], "cost": info["cost"], "label": "Open the quest board"}
            else:
                step = refusals.step_to(world, content, person, {"guild_hall"}, f"Turn in {quest.name} at the guild hall")
            out.append({"id": f"quest:{quest.id}", "text": f"Turn in {quest.name} at the guild board", "step": step})
            continue
        todo = next(g for g in quest.goals if have_of(world, content, person, quest, g) < g["need"])
        text = f"{quest.name}: {_low(goal_text(world, content, todo))} ({have_of(world, content, person, quest, todo)} of {todo['need']})"
        step = None
        if todo["kind"] == "deliver":
            step = None
        elif todo["kind"] == "reach" and todo["params"].get("place_kind"):
            step = refusals.step_to(world, content, person, {todo["params"]["place_kind"]}, f"Go to a {todo['params']['place_kind'].replace('_', ' ')}")
        out.append({"id": f"quest:{quest.id}", "text": text, "step": step})
    return out
