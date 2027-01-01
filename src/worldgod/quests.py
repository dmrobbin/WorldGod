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

System quests (T38). The System gives a quest straight to a player's character, with no board: content/quests.yaml `system:`. It has the same core (name, text, goals, reward, optional
fail and penalty) and the same goal kinds and hooks, and a trigger (`when`, a list of named checks that must all hold: CHECKS). When the trigger first holds, `sweep` (once a beat, players only,
no world RNG) offers it: stored in `World.adv_quests` with status "offered" (so a reload keeps it, and several wait in a queue) and the player Accepts or Declines (Declining is free and the offer is gone for good),
or, `mandatory`, it is assigned at once as an active quest with nothing to decline or give up, and shown until the player acknowledges it. There is no turn-in: when every goal is met it completes on the spot and
pays. The reward is a table of kinds (REWARDS: coin, xp, item; one function each to add another). System coin is minted (`money.mint`, recorded as "system quest reward"), and a fine is burned from the purse
(`money.burn`, at most what they carry): the System has no purse, so nothing is escrowed. A System quest does not count toward `max_active`, and a world with no player never reaches any of it.

Progress is a small hook for each kind of goal (a kill in a hunt or a labyrinth fight, a dungeon cleared, arriving at a place); `sweep` runs once a beat while any quest is taken (reach goals,
deadlines, a character who has fallen). A delivery is counted from what the character carries when the board is read and taken when the quest is turned in.
"""
from __future__ import annotations

import random

from . import costs, counter, placebuild, ranks
from .model import Event, Quest

KINDS = ("kill", "clear", "deliver", "reach", "elite")   # elite: an elite monster near the guild's town, picked when the quest is taken (`mark_elite`) and met on a hunt there (`elite_rep`)
SYSTEM_KINDS = (*KINDS, "perform", "trial")   # a goal of doing an action somewhere (T39), or of passing a goddess's trial (T42): only a System quest has either
PERFORM_AT = ("temple_of_bound_goddess",)   # where a perform goal is done: one entry for each kind of place (see `_perform_here`)
OPS = ("accept", "abandon", "turn_in")
SYSTEM_OPS = ("accept", "decline", "abandon", "seen")
SYSTEM_ACTIONS = ("system_quest_accept", "system_quest_decline", "system_quest_abandon", "system_quest_seen")
UNLISTED = frozenset({"quest_accept", "quest_abandon", "quest_turn_in", *SYSTEM_ACTIONS})   # the menu marks these `unlisted`: the lists show the one Quest board row, and the windows send them
PAYERS = ("guild", "region")
CONDITIONS = ("wiped",)
SYSTEM_CONDITIONS = (*CONDITIONS, "lost_relic")   # a System quest bound to a relic also fails when the character no longer owns it
RECENT = 5   # how many closed quests the window keeps showing


def cfg(content) -> dict:
    return (content.config.get("quests") or {}) if getattr(content, "config", None) else {}


def templates(content) -> dict:
    return getattr(content, "quests", None) or {}


# --- the content check -----------------------------------------------------------------------------------------------------------------------------

def _goal_problems(content, who: str, goals, system: bool = False, bound: bool = False) -> list[str]:
    """What is wrong with the goals of one quest (a guild quest or a System quest: the kinds are the same, and a System quest may also have a `perform` goal, which needs it to be bound)."""
    out = []
    letters = ranks.letters(content)
    markets = content.config.get("market", {}).get("base_prices", {})
    categories = content.config.get("gear", {}).get("categories", {})
    place_kinds = (content.places or {}).get("kinds", {})
    if not goals or not isinstance(goals, list):
        return [f"{who}: needs at least one goal"]
    for goal in goals:
        kind = goal.get("kind")
        if kind not in (SYSTEM_KINDS if system else KINDS):
            out.append(f"{who}: goal kind {kind!r} is not one of {', '.join(SYSTEM_KINDS if system else KINDS)}")
            continue
        if kind == "perform":
            if goal.get("action") not in content.actions:
                out.append(f"{who}: a perform goal names an action that exists, not {goal.get('action')!r}")
            if goal.get("at") not in PERFORM_AT:
                out.append(f"{who}: a perform goal's `at` must be one of {', '.join(PERFORM_AT)}")
            elif not bound:
                out.append(f"{who}: `at: {goal['at']}` needs a trigger that binds the quest to a goddess (holds_relic)")
        if kind == "trial" and not bound:
            out.append(f"{who}: a trial goal needs a trigger that binds the quest to a goddess (holds_relic)")
        if not isinstance(goal.get("need"), int) or goal["need"] < 1:
            out.append(f"{who}: a {kind} goal needs a whole number `need` of at least 1")
        if kind == "elite" and system:
            out.append(f"{who}: an elite goal is the guild's: the board picks the monster near its own town")
        if kind == "elite" and goal.get("band") not in ("near", "mid", "far"):
            out.append(f"{who}: an elite goal names the band it is hunted in (near, mid or far), not {goal.get('band')!r}")
        if kind == "elite" and goal.get("need") not in (None, 1):
            out.append(f"{who}: an elite goal is one monster (need: 1)")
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
    return out


def _fail_problems(who: str, fail, system: bool = False, bound: bool = False) -> list[str]:
    out = []
    fail = fail or {}
    conditions = SYSTEM_CONDITIONS if system else CONDITIONS
    for key in fail:
        if key not in ("deadline_beats", "condition"):
            out.append(f"{who}: fail has no {key!r}")
    if "deadline_beats" in fail and (not isinstance(fail["deadline_beats"], int) or fail["deadline_beats"] < 1):
        out.append(f"{who}: deadline_beats must be a whole number of beats")
    if "condition" in fail and fail["condition"] not in conditions:
        out.append(f"{who}: the failure condition {fail['condition']!r} must be one of {', '.join(conditions)}")
    elif fail.get("condition") == "lost_relic" and not bound:
        out.append(f"{who}: the failure condition lost_relic needs a trigger that binds the quest to a relic (holds_relic)")
    return out


def _words_problems(who: str, spec: dict) -> list[str]:
    if "blow" in f"{spec.get('name', '')} {spec.get('text', '')}".lower().replace("blows", "blow"):
        return [f"{who}: says \"blow\": the words are attack and hit"]
    return []


def problems(content) -> list[str]:
    """What is wrong with content/quests.yaml (the guild board's `quests:` and the System's `system:`) and config quests, as readable lines. Content with no quests.yaml asks nothing;
    a `system:` section may be empty."""
    quests = getattr(content, "quests", None)
    system = getattr(content, "system_quests", None)
    if quests is None and not system:
        return []
    out = []
    letters = ranks.letters(content)
    conf = cfg(content)
    for key in ("slots", "refresh_beats", "rank_window", "max_active"):
        if not isinstance(conf.get(key), int) or conf[key] < (0 if key == "rank_window" else 1):
            out.append(f"config quests.{key}: needs a whole number")
    for aid in ("quest_board", "quest_accept", "quest_abandon", "quest_turn_in", *SYSTEM_ACTIONS):
        if aid not in content.actions and (aid not in SYSTEM_ACTIONS or system):
            out.append(f"quests: the action {aid} is missing")
    markets = content.config.get("market", {}).get("base_prices", {})
    for qid, spec in sorted((quests or {}).items()):
        who = f"quest {qid}"
        if spec.get("rank") not in letters:
            out.append(f"{who}: rank {spec.get('rank')!r} is not a rank")
        for key in ("name", "text"):
            if not isinstance(spec.get(key), str) or not spec[key].strip():
                out.append(f"{who}: needs a {key}")
        out.extend(_words_problems(who, spec))
        out.extend(_goal_problems(content, who, spec.get("goals")))
        reward = spec.get("reward") or {}
        if not isinstance(reward.get("coin"), (int, float)) or reward["coin"] < 0:
            out.append(f"{who}: the reward needs a coin sum (0 or more)")
        if reward.get("payer", "guild") not in PAYERS:
            out.append(f"{who}: the payer {reward.get('payer')!r} must be one of {', '.join(PAYERS)}")
        for item in (reward.get("item") or {}):
            if item not in markets:
                out.append(f"{who}: the reward item {item!r} is not a material")
        out.extend(_fail_problems(who, spec.get("fail")))
        penalty = spec.get("penalty") or {}
        for key in penalty:
            if key not in ("deposit", "coin", "wild"):
                out.append(f"{who}: penalty has no {key!r}")
        if "wild" in penalty and (not isinstance(penalty["wild"], (int, float)) or isinstance(penalty["wild"], bool) or penalty["wild"] <= 0):
            out.append(f"{who}: the penalty wild needs a strength above 0 (stages the region's wild lines grow)")
    out.extend(system_problems(content, system or {}))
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
    goals = _goals_of(spec)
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


def mine(world, person, *statuses, source: str | None = "guild") -> list[Quest]:
    """The quests this character took, oldest first, with one of the given statuses (any, when none are given). Guild quests by default; `source="system"` or `None` (both) for the others."""
    found = [q for q in world.adv_quests.values() if q.taker == person.id and (source is None or q.source == source) and (not statuses or q.status in statuses)]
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
    if goal["kind"] == "elite":
        elite = p.get("elite")
        where = str(((content.config.get("wild") or {}).get("hunt") or {}).get("bands", {}).get(p.get("band"), "")) if getattr(content, "config", None) else ""
        if elite:
            return f"Defeat the {elite['name']}" + (f" (hunt {where})" if where else "")
        return "Defeat an elite monster" + (f" (hunt {where})" if where else "")
    if goal["kind"] == "trial":
        goddess = _goddess_name(world, p.get("goddess", ""))
        return f"Pass {goddess}'s trial" if goddess else "Pass her trial"
    if goal["kind"] == "perform":
        verb = (content.actions.get(p["action"]) or {}).get("verb") or _plain(p["action"]).capitalize()
        goddess = _goddess_name(world, p.get("goddess", ""))
        return f"{verb} at a temple of {goddess}" if goddess else f"{verb} at a temple"
    if p.get("region") == "away":
        return "Reach another region"
    kinds = (content.places or {}).get("kinds", {})
    label = str((kinds.get(p.get("place_kind")) or {}).get("label") or _plain(p.get("place_kind", "place"))).lower()
    return f"Reach {'an' if label[:1] in 'aeiou' else 'a'} {label}"


def _goddess_name(world, goddess_id: str) -> str:
    """A goddess as the quest calls her: her name without her title ("Halvetia", not "Halvetia, Goddess of Order"), or "" when there is none."""
    goddess = world.goddesses.get(goddess_id) if goddess_id else None
    return goddess.name.split(",")[0].strip() if goddess is not None else (goddess_id or "").title()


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

def _reward_words(content, reward: dict, quest: Quest | None = None) -> list[str]:
    """What a reward is made of, in words, in the order of the table of kinds (REWARDS). `quest` is the one it is the reward of, for a kind that names what the quest was bound to."""
    out = []
    for kind, entry in REWARDS.items():
        if reward.get(kind):
            out.extend(entry["words"](reward[kind], quest))
    return out


def _payer_label(world, content, quest: Quest) -> str:
    if quest.source == "system":
        return "the System"
    return "the guild" if quest.reward["payer"] == "guild" else "the realm's treasury"


def _spec(content, quest: Quest) -> dict:
    return (system_templates(content) if quest.source == "system" else templates(content)).get(quest.template) or {}


def row(world, content, person, quest: Quest) -> dict:
    """One quest as the page shows it: {"id", "name", "text", "status", "goals", "reward", "deadline", "deposit", "fine", "condition", "ready", "why_not", ...}. Reads only."""
    from .money import coins
    spec = _spec(content, quest)
    goals = []
    for g in quest.goals:
        have = have_of(world, content, person, quest, g)
        goals.append({"kind": g["kind"], "text": goal_text(world, content, g), "need": g["need"], "have": have, "done": have >= g["need"]})
    deposit, fine = float(quest.penalty.get("deposit", 0.0)), float(quest.penalty.get("coin", 0.0))
    out = {"id": quest.id, "name": quest.name, "text": (getattr(quest, "bound", None) or {}).get("text") or spec.get("text", ""), "status": quest.status, "rank": spec.get("rank", ""), "goals": goals,
           "source": quest.source, "mandatory": bool(spec.get("mandatory")), "seen": quest.seen,
           "reward": {"coin": quest.reward.get("coin", 0.0), "xp": quest.reward.get("xp", 0.0), "items": dict(quest.reward.get("item") or {}), "words": _reward_words(content, quest.reward, quest),
                      "payer": _payer_label(world, content, quest)},
           "deposit": deposit, "fine": fine, "condition": quest.fail.get("condition", ""),
           "condition_text": _condition_text(quest),
           "limit": span(quest.fail["deadline_beats"], content) if quest.fail.get("deadline_beats") else "",
           "penalty_text": _penalty_text(quest), "note": quest.note}
    if quest.status == "active":
        left = quest.deadline - world.cycle if quest.deadline >= 0 else None
        out["time_left"] = {"beats": left, "label": span(max(0, left), content) if left is not None else ""} if left is not None else None
        out["ready"] = all(g["done"] for g in goals)
        out["held"] = {"reward": round(quest.reward_held, 2), "deposit": round(quest.deposit_held, 2)}
    return out


def _condition_text(quest: Quest) -> str:
    condition = quest.fail.get("condition")
    if condition == "wiped":
        return "Fails if your party is wiped out in a dungeon."
    if condition == "lost_relic":
        return f"Fails if you no longer hold {(getattr(quest, 'bound', None) or {}).get('item') or 'the weapon'}."
    return ""


def _penalty_text(quest: Quest) -> str:
    from .money import coins
    bits = []
    if quest.source == "system":
        return f"Failing costs a fine of {coins(quest.penalty['coin'])} coin, at most what you carry." if quest.penalty.get("coin") else ""
    if quest.penalty.get("deposit"):
        bits.append(f"you put down a deposit of {coins(quest.penalty['deposit'])} coin, which you get back when you turn it in and lose if you fail or give up")
    if quest.penalty.get("coin"):
        bits.append(f"failing or giving up costs a fine of {coins(quest.penalty['coin'])} coin")
    if quest.penalty.get("wild"):
        bits.append("if you fail or give up, the wild monsters around the town grow stronger")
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
        if len(mine(world, person, "active")) >= cfg(content).get("max_active", 3):   # (guild quests only: a System quest does not count)
            return f"you already carry {cfg(content).get('max_active', 3)} quests"
        if any(q.template == quest.template for q in mine(world, person, "active")):
            return "you already have that quest"
        if not _can_pay(world, quest):
            return "the payer cannot cover that reward just now"
        deposit = float(quest.penalty.get("deposit", 0.0))
        if person.wealth + 1e-9 < deposit:
            return f"the deposit is {coins(deposit)} coin and you carry {coins(person.wealth)}"
        return ""
    if stored is None or stored.taker != person.id or stored.status != "active" or stored.source != "guild":
        return "that is not one of your active quests"
    if op == "turn_in":
        if person.region != stored.region:
            return "that board is in another region"
        short = [g for g in stored.goals if have_of(world, content, person, stored, g) < g["need"]]
        if short:
            return "not finished: " + "; ".join(_low(goal_text(world, content, g)) for g in short)
    return ""


def _event(world, person, text: str, quest: Quest | None = None) -> None:
    """A story line for the character: "quest" for a guild quest (the people group), "system_quest" for a System quest (the system group)."""
    kind = "system_quest" if quest is not None and quest.source == "system" else "quest"
    world.events.append(Event(cycle=world.cycle, kind=kind, text=text, actor=person.id if person is not None else None))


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
        mark_elite(world, content, person, quest)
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
    if quest.source == "system":
        return _close_system(world, content, person, quest, status, why)
    payer = _payer(world, quest.region, quest.reward["payer"])
    reward, deposit = quest.reward_held, quest.deposit_held
    _release(world, quest, payer, reward, deposit, f"{quest.name} {status}")
    fine = 0.0
    if quest.penalty.get("coin") and person is not None:
        fine = transfer(world, person_account(world, person), payer, float(quest.penalty["coin"]), f"{person.name} pays a fine for {quest.name}")
    quest.status, quest.closed, quest.note = status, world.cycle, why
    bits = []
    if quest.penalty.get("wild"):
        bits.append(_embolden(world, content, quest))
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
        _event(world, person, f"{quest.name}: done ({_low(text)}).", quest)
    else:
        _event(world, person, f"{quest.name}: {goal['have']} of {goal['need']} ({_low(text)}).", quest)
    if goal["have"] >= goal["need"] and all(have_of(world, content, person, quest, g) >= g["need"] for g in quest.goals):
        if quest.source == "system":
            _complete_system(world, content, person, quest)   # no turn-in: the System pays on the spot
        else:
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


def _elite_cfg(content) -> dict:
    return cfg(content).get("elite") or {}


def mark_elite(world, content, person, quest: Quest) -> None:
    """A quest to defeat an elite monster is taken: pick the monster now, once, and keep it on the goal (`params["elite"]`), so the board, the Journal and the hunt all name the same one.
    It is drawn from the kinds of the goal's band that the taker's party is ready for (wild.ready_kinds), by a stream of its own (the world's seed and the quest's id: the world's streams are
    never drawn from). It is the next stage of the kind's line at the party's level where there is one, else the same stage `over` levels higher (config quests.elite), and it stands alone."""
    from . import wild
    for goal in quest.goals:
        if goal["kind"] != "elite" or goal["params"].get("elite"):
            continue
        level = wild.party_level(world, person)
        _band, kinds = wild.ready_kinds(content, goal["params"]["band"], level)
        rng = random.Random(f"elite|{world.seed}|{quest.id}")
        kind = kinds[int(rng.random() * len(kinds)) % len(kinds)]
        up = wild.next_stage(content, kind)
        at = level if up is not None else level + int(_elite_cfg(content).get("over", 3))
        label = wild.stage_spec(content, kind, up)[2].get("label", up or kind)
        name = f"{_elite_cfg(content).get('title', 'Elite')} {str(label).lower()}"
        goal["params"]["elite"] = {"kind": kind, "stage": up or wild.stage_spec(content, kind)[2]["id"], "level": int(at), "name": name}


def elite_rep(world, content, person, band: str) -> dict | None:
    """The elite a hunt in this band finds instead of what it drew, or None: the first of the character's active elite goals not yet met whose band this is, while they hunt in the region of
    the guild that posted it. It comes as an elder does (the character is shown it first, and can turn back), alone, and marked with its quest (`elite`), so its fall counts (`on_elite`)."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return None
    from . import wild
    for quest in _active(world, person.id):
        if quest.source != "guild" or quest.region != person.region:
            continue
        for goal in quest.goals:
            elite = goal["params"].get("elite") if goal["kind"] == "elite" else None
            if elite and goal["have"] < goal["need"] and goal["params"].get("band") == band:
                rep = wild._member(content, elite["kind"], elite["stage"], elite["level"], elite["name"], surprise=True)
                rep.update({"band": band, "adds": [], "elite": quest.id,
                            "warning": str(_elite_cfg(content).get("warning") or "These are the tracks the guild spoke of.")})
                return rep
    return None


def on_elite(world, content, person, quest_id: str) -> None:
    """The elite of this quest was brought down by the character's party (encounters.settle)."""
    quest = world.adv_quests.get(quest_id)
    if quest is None or quest.status != "active" or quest.taker != person.id:
        return
    for goal in quest.goals:
        if goal["kind"] == "elite" and goal["have"] < goal["need"]:
            _progress(world, content, person, quest, goal, 1)


def _embolden(world, content, quest: Quest) -> str:
    """An elite quest is failed or given up: every wild line of the guild's region grows by the penalty's strength (wild.note, as a line that beats a player grows), so the hunts and the roads
    there are more dangerous for everyone. Returns the words for the failure line."""
    from . import wild
    amount = float(quest.penalty["wild"])
    for kind in sorted(content.wild or {}):
        wild.note(world, content, quest.region, kind, amount)
    elite = next((g["params"].get("elite") for g in quest.goals if g["kind"] == "elite" and g["params"].get("elite")), None)
    where = _region_name(world, quest.region)
    world.events.append(Event(cycle=world.cycle, kind="wild", text=(f"The {elite['name']} was never brought down. " if elite else "") + f"The wild monsters around {where} grow bolder."))
    return f"the wild monsters around {where} grow stronger"


def on_wiped(world, content, person) -> None:
    """A party the character was in was wiped out in a dungeon: a quest that fails on it is lost."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return
    for quest in _active(world, person.id):
        if quest.fail.get("condition") == "wiped":
            _fail(world, content, person, quest, "your party was wiped out")


def _perform_goals(world, person, action_id: str) -> list:
    """[(quest, goal)] of the character's active quests that still want this action done."""
    return [(q, g) for q in _active(world, person.id) for g in q.goals if g["kind"] == "perform" and g["params"].get("action") == action_id and g["have"] < g["need"]]


def _temples_here(world, person) -> list:
    return [t for t in world.temples.values() if t.place and t.place == person.place]


def _perform_here(world, person, goal: dict) -> bool:
    """Whether the character stands where a perform goal is done (PERFORM_AT: a temple of the goddess the quest is bound to)."""
    return any(t.goddess == goal["params"].get("goddess") for t in _temples_here(world, person))


def rite_wanted(world, person) -> bool:
    """Whether the character has a System quest that wants the Sacred Rite performed: the action is on a player's menu only then (agents.available_actions), so no one else ever weighs it."""
    return bool(getattr(person, "controlled_by", "")) and bool(world.adv_quests) and bool(_perform_goals(world, person, "sacred_rite"))


def rite_refusal(world, content, person) -> str:
    """Why the Sacred Rite cannot be performed now ("" when it can): a player's character, with a quest that asks for it, standing at a temple of the goddess the quest is bound to."""
    if not getattr(person, "controlled_by", ""):
        return "only a player's character can perform the Sacred Rite"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    wanted = _perform_goals(world, person, "sacred_rite")
    if not wanted:
        return "you have no Sacred Rite to perform"
    wait = cast_out_wait(world, content, person)
    if wait:
        return wait
    if any(_perform_here(world, person, g) for _, g in wanted):
        return ""
    here = _temples_here(world, person)
    names = " or ".join(dict.fromkeys(_goddess_name(world, g["params"].get("goddess", "")) for _, g in wanted))
    return f"this temple is not {names}'s: the rite is performed at a temple of {names}" if here else f"the rite is performed at a temple of {names}"


def cast_out_wait(world, content, person) -> str:
    """Why the rite is not heard yet ("" when it is): a goddess cast the character out of her trial and they may try again at the time she named (`bound["retry_beat"]`). Reads only."""
    from . import schedule
    for quest in _active(world, person.id):
        retry = int((quest.bound or {}).get("retry_beat", -1))
        if retry > world.cycle and any(g["kind"] == "perform" and g["params"].get("action") == "sacred_rite" and g["have"] < g["need"] for g in quest.goals):
            words = (content.config.get("trials") or {}).get("text") or {}
            return words.get("cast_out", "she has cast you out; she will hear the rite again at {when}").format(when=schedule.calendar_at(retry, content).label)
    return ""


def on_perform(world, content, person, action_id: str) -> None:
    """A player's character finished doing an action some quest wants done (the Sacred Rite): the goals of that action, at the kind of place they name, are met. The Sacred Rite then opens the
    goddess's trial, when the quest has one still to pass (trials.py): winning it meets the trial goal (on_trial)."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return
    for quest, goal in _perform_goals(world, person, action_id):
        if quest.status == "active" and _perform_here(world, person, goal) and not _relic_lost(world, person, quest):
            opens = action_id == "sacred_rite" and any(g["kind"] == "trial" and g["have"] < g["need"] for g in quest.goals)
            if opens:
                from . import trials
                if trials.refusal(world, content, person):   # something holds them (a fall waiting): the rite is not counted, and is done again
                    continue
            _progress(world, content, person, quest, goal, 1)
            if opens and quest.status == "active":
                trials.begin(world, content, person, "sacred_rite", goal["params"]["goddess"], world.cycle, quest=quest.id)
                return


def on_trial(world, content, person, purpose: str, goddess_id: str, passed: bool, beat: int) -> None:
    """A goddess's trial is over (trials.finish_run). Passing it meets the quest's trial goal (and the quest ends, paying its oath). Anything else casts the character out: the rite goal is undone,
    the quest waits for the day she names (`bound["retry_beat"]`), and the System tells them so (a notice, as a quest's end is told)."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return
    for quest in _active(world, person.id):
        goal = next((g for g in quest.goals if g["kind"] == "trial" and g["have"] < g["need"] and g["params"].get("goddess") == goddess_id), None)
        if goal is None or _relic_lost(world, person, quest):
            continue
        if passed:
            _progress(world, content, person, quest, goal, 1)
            return
        from . import trials
        for g in quest.goals:
            if g["kind"] == "perform" and g["params"].get("action") == "sacred_rite":
                g["have"] = 0
        quest.bound = {**(quest.bound or {}), "retry_beat": trials.retry_beat(world, content, beat), "cast_out_beat": beat}
        quest.seen = False   # the notice: she cast you out
        _event(world, person, f"{quest.name}: {_goddess_name(world, goddess_id)} casts you out of her trial.", quest)
        return


def _reached(world, content, person, goal: dict, quest: Quest) -> bool:
    p = goal["params"]
    if p.get("region") == "away":
        return bool(person.region) and person.region != quest.region and not person.away
    place = world.places.get(person.place)
    return place is not None and place.kind == p.get("place_kind")


def sweep(world, content, beat: int) -> None:
    """Once a beat while any quest is taken or the System has quests to give: the System's offers, reach goals, a System quest whose goals are met, deadlines, and a character who is gone.
    No randomness; reads and writes only the quest store, the escrow and the payer (and, for a System quest, the character's purse and pack)."""
    if system_templates(content):
        system_offers(world, content, beat)
    for quest in sorted((q for q in world.adv_quests.values() if q.status == "active"), key=lambda q: q.id):
        person = world.npcs.get(quest.taker)
        if person is None:
            _fail(world, content, None, quest, "their character has fallen")
            continue
        for goal in quest.goals:
            if goal["kind"] == "reach" and goal["have"] < goal["need"] and _reached(world, content, person, goal, quest):
                _progress(world, content, person, quest, goal, 1)
        if quest.status != "active":
            continue
        if _relic_lost(world, person, quest):
            _fail(world, content, person, quest, f"you no longer hold {quest.bound['item']}")
            continue
        if quest.source == "system" and goals_met(world, content, person, quest):
            _complete_system(world, content, person, quest)   # (a delivery is counted from the pack: it is met when the pack holds it)
            continue
        if quest.deadline >= 0 and beat >= quest.deadline:
            _fail(world, content, person, quest, "the time ran out")


def _relic_lost(world, person, quest: Quest) -> bool:
    """Whether a quest that fails when the relic it is bound to is gone has lost it: the piece is not the character's any more (sold, dropped on a fall, taken, destroyed). A piece held by a crafter
    for work is still theirs (its owner does not change), so handing it in is not a loss."""
    if quest.status != "active" or quest.fail.get("condition") != "lost_relic" or not getattr(quest, "bound", None):
        return False
    piece = world.gear.get(quest.bound["piece"])
    return piece is None or piece.owner != person.id


def after_action(world, content, person) -> list:
    """Called after a player's instant action (a sale at a counter, ...): a quest that fails the moment a relic leaves the character is failed now, not at the next beat, so the window is
    there when they look. Returns the events it made. Players only; reads and writes only the quest store (and, for a fine, the purse)."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return []
    start = len(world.events)
    for quest in _active(world, person.id):
        if _relic_lost(world, person, quest):
            _fail(world, content, person, quest, f"you no longer hold {quest.bound['item']}")
    return world.events[start:]


def sale_warning(world, content, person, item) -> str:
    """What selling this piece would cost the character in a System quest ("Selling Lumenveil fails Holy Champion"), or "" when nothing depends on it. Reads only."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return ""
    names = [q.name for q in _active(world, person.id) if q.fail.get("condition") == "lost_relic" and getattr(q, "bound", None) and q.bound.get("piece") == item.id]
    from .gear import label
    return f"Selling {label(item)} fails {' and '.join(names)}" if names else ""


def _fail(world, content, person, quest: Quest, why: str) -> None:
    detail = _close(world, content, person, quest, "failed", why)
    if person is not None:
        _event(world, person, f"{'System quest' if quest.source == 'system' else 'Quest'} failed: {quest.name}, because {why}{detail}.", quest)


# --- the journal and the goal line ---------------------------------------------------------------------------------------------------------------------

def journal_rows(world, content, person) -> list[dict]:
    """The Journal's Quests section: the active quests with their progress, then the last few that ended."""
    if not world.adv_quests:
        return []
    active = mine(world, person, "active", source=None)
    active.sort(key=lambda q: (q.source != "system", q.accepted, q.id))   # the System's first, then the guild's: the page keeps them apart
    ended = list(reversed(mine(world, person, "done", "failed", "abandoned", source=None)))[:RECENT]   # (a declined offer is not shown: it never began)
    return [row(world, content, person, q) for q in active] + [row(world, content, person, q) for q in ended]


def _rite_step(world, content, person, goal: dict) -> dict | None:
    """The next step toward a perform goal: do it here when the character stands at a temple of the goddess, else walk (or travel) to the nearest temple of hers. None when there is none to reach."""
    from . import refusals, travel
    action = goal["params"]["action"]
    verb = (content.actions.get(action) or {}).get("verb") or "Perform it"
    if not rite_refusal(world, content, person):
        info = costs.describe(world, content, person, action, None)
        return {"kind": "action", "action": action, "target": None, "time": info["time"], "cost": info["cost"], "label": verb}
    best = None
    for t in sorted(world.temples.values(), key=lambda t: t.id):
        place = world.places.get(t.place)
        if t.goddess != goal["params"].get("goddess") or place is None or place.id == person.place:
            continue
        if place.site == person.site:
            key, legs = (0, 0, place.id), None
        else:
            legs, _ = travel.plan(world, content, person, {"type": "place", "id": place.id})
            if not legs:
                continue
            key = (1, sum(leg[2] for leg in legs), place.id)
        if best is None or key < best[0]:
            best = (key, place, legs)
    if best is None:
        return None
    _, place, legs = best
    if legs is None:
        return refusals._go(world, content, person, place, verb)
    beats = sum(leg[2] for leg in legs)
    label = costs.duration_label(beats, content)
    return {"kind": "move", "label": f"{verb} at {place.name} in {world.sites[place.site].name} ({label})", "to": {"type": "place", "id": place.id}, "beats": beats,
            "open": travel.is_open(world, content, place.id), "time": {"kind": "timed", "beats": beats, "label": label}}


def goal_lines(world, content, person) -> list[dict]:
    """A goal for each active quest, pointing at its next step: [{"id", "text", "step"}]. Ready ones (turn in at the board) first, then by the nearest deadline."""
    from . import refusals
    if not world.adv_quests:
        return []
    out = []
    for quest in sorted(mine(world, person, "active", source=None), key=lambda q: (q.source != "system" and not goals_met(world, content, person, q), q.deadline if q.deadline >= 0 else 1 << 30, q.id)):
        done = goals_met(world, content, person, quest)
        tag = "System" if quest.source == "system" else ""
        if done and quest.source == "system":
            continue   # it completes on the next beat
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
        wait = cast_out_wait(world, content, person) if todo["kind"] == "perform" else ""   # a goddess cast them out: the journal says when she will hear the rite again
        text = f"{quest.name}: {_low(goal_text(world, content, todo))} ({have_of(world, content, person, quest, todo)} of {todo['need']})" + (f". {wait}" if wait else "")
        step = None
        if todo["kind"] == "deliver":
            step = None
        elif todo["kind"] == "perform":
            step = None if wait else _rite_step(world, content, person, todo)
        elif todo["kind"] == "reach" and todo["params"].get("place_kind"):
            step = refusals.step_to(world, content, person, {todo["params"]["place_kind"]}, f"Go to a {todo['params']['place_kind'].replace('_', ' ')}")
        out.append({"id": f"quest:{quest.id}", "text": text, "step": step, **({"tag": tag} if tag else {})})   # (a System quest's line carries its tag)
    return out


# --- System quests (T38) ------------------------------------------------------------------------------------------------------------------------------

def system_templates(content) -> dict:
    return getattr(content, "system_quests", None) or {}


def _count_check(minimum: int = 1):
    def check(content, arg) -> str:
        return "" if isinstance(arg, int) and not isinstance(arg, bool) and arg >= minimum else f"needs a whole number, {minimum} or more, not {arg!r}"
    return check


def _rank_check(content, arg) -> str:
    return "" if arg in ranks.letters(content) else f"{arg!r} is not a rank"


def _class_check(content, arg) -> str:
    return "" if arg in content.classes else f"{arg!r} is not a class"


def _flag_check(content, arg) -> str:
    return "" if isinstance(arg, bool) else f"needs true or false, not {arg!r}"


def _done_check(content, arg) -> str:
    return "" if arg in system_templates(content) else f"{arg!r} is not a System quest"


def _c_level(world, content, person, arg) -> bool:
    return person.level >= arg


def _c_rank(world, content, person, arg) -> bool:
    return ranks.index(content, person.rank) >= ranks.index(content, arg)


def _c_class(world, content, person, arg) -> bool:
    return person.cls == arg


def _c_signed_on(world, content, person, arg) -> bool:
    return counter.signed_on(person) == bool(arg)


def _c_day(world, content, person, arg) -> bool:
    return world.cycle // _beats_per_day(content) + 1 >= arg   # the page counts days from 1


def _c_quest_done(world, content, person, arg) -> bool:
    return any(q.source == "system" and q.taker == person.id and q.template == arg and q.status == "done" for q in world.adv_quests.values())


def _c_cleared(world, content, person, arg) -> bool:
    # `clears` is the count toward the next rank and starts again at each promotion, so the total is the ranks climbed times what each costs, and the clears since
    return ranks.index(content, person.rank) * content.config["ranks"]["clears_to_promote"] + person.clears >= arg


def _spell_lines_check(content, arg) -> str:
    lines = {s.get("line") for s in (getattr(content, "spells", None) or {}).values()}
    if not isinstance(arg, list) or not arg or any(a not in lines for a in arg):
        return f"needs a list of spell lines ({', '.join(sorted(l for l in lines if l))}), not {arg!r}"
    return ""


def _c_knows_spells(world, content, person, arg) -> bool:
    """The character knows every spell of these lines (spells.yaml `line`): learned from a book, a scroll or a level, from any class."""
    wanted = [sid for sid, s in content.spells.items() if s.get("line") in arg]
    known = set(person.known_spells or ())
    return bool(wanted) and all(sid in known for sid in wanted)


def _relic_check(content, arg) -> str:
    from .gear import relics
    return "" if arg is True or arg in relics(content) else f"needs true (any relic) or the id of a relic ({', '.join(sorted(relics(content))) or 'there are none'}), not {arg!r}"


def _owned_relics(world, person, arg) -> list:
    """The blessed weapons the character owns (worn, in the pack, or with a crafter), the named one or any (`arg` True), by relic id."""
    from .gear import by_owner
    return sorted((g for g in by_owner(world).get(person.id, ()) if getattr(g, "relic", "") and (arg is True or g.relic == arg)), key=lambda g: g.relic)


def _c_unsworn(world, content, person, arg) -> bool:
    return bool(getattr(person, "sworn", "")) != bool(arg)   # (true: no oath sworn yet)


def _c_holds_relic(world, content, person, arg) -> bool:
    return bool(_owned_relics(world, person, arg))


def _bind_relics(world, content, person, arg) -> list[dict]:
    """What this trigger binds a quest to: one binding for each relic the character owns that it names, whose goddess stands for a side (she can be sworn to: sacred.side_of). The quest is
    given for each, apart (T39)."""
    from .gear import relic_spec
    from .sacred import side_of
    return [{"relic": g.relic, "piece": g.id} for g in _owned_relics(world, person, arg) if side_of(world, relic_spec(content, g).get("goddess", ""))]


def _nearest_temple(world, content, person, goddess_id: str) -> str:
    """The name of the nearest temple of this goddess to where the character stands now ("The Quiet Chapel of Geandon in Capital"): by the beats of the road, then by id. A lone shrine is called by its own name."""
    from . import travel
    best = None
    for tid, t in sorted(world.temples.items()):
        if t.goddess != goddess_id:
            continue
        place = world.places.get(t.place)
        site = world.sites.get(place.site) if place is not None else None
        beats = travel.travel_beats(world, content, person.zone, site.zone) if site is not None and person.zone and person.zone in world.zones and site.zone in world.zones else 0
        name = (place.name if place.name == site.name else f"{place.name} in {site.name}") if site is not None else tid.replace("_", " ").title()
        if best is None or beats < best[0]:
            best = (beats, name)
    return best[1] if best else f"a temple of {_goddess_name(world, goddess_id)}"


def _fill_relic(world, content, person, binding: dict) -> dict:
    """The words a relic binding carries (what the text's {item}, {goddess} and {temple} are), stored with the quest so the text never changes."""
    from .gear import relic_spec
    piece = world.gear[binding["piece"]]
    spec = relic_spec(content, piece)
    goddess = spec.get("goddess", "")
    from . import sacred
    from .progression import class_label
    unlocks = class_label(sacred.CLASS_ID) if sacred.CLASS_ID in content.classes else ""   # the class the oath opens (sacred.swear unlocks sacred.CLASS_ID), named for the reward's words
    return {**binding, "goddess": goddess, "goddess_name": _goddess_name(world, goddess), "class_name": unlocks, "item": spec.get("name") or piece.name, "temple": _nearest_temple(world, content, person, goddess)}


# A trigger kind is one function (world, content, person, argument -> bool) and one validation (content, argument -> "" or what is wrong): add it here and it can be written in `when`.
CHECKS = {
    "level_at_least": (_c_level, _count_check(1)),
    "rank_at_least": (_c_rank, _rank_check),
    "class_is": (_c_class, _class_check),
    "signed_on": (_c_signed_on, _flag_check),
    "day_at_least": (_c_day, _count_check(1)),
    "quest_done": (_c_quest_done, _done_check),
    "dungeons_cleared_at_least": (_c_cleared, _count_check(1)),
    "holds_relic": (_c_holds_relic, _relic_check),
    "unsworn": (_c_unsworn, _flag_check),
    "knows_spells": (_c_knows_spells, _spell_lines_check),
}
# A trigger that names a thing the quest is about also BINDS it (T39): the System gives the quest once for each such thing, apart from the others, and the quest records which one it came for
# (Quest.bound), with the words that name it. One function (world, content, person, argument -> [binding]) and one to fill in the words. At most one binding trigger in a quest.
BINDERS = {"holds_relic": (_bind_relics, _fill_relic)}
BOUND_WORDS = ("item", "goddess", "temple")   # what a bound quest's text may name, in {braces}


def _w_coin(value, quest=None) -> list[str]:
    from .money import coins
    return [f"{coins(value)} coin"]


def _w_xp(value, quest=None) -> list[str]:
    return [f"{round(value)} experience"]


def _w_item(value, quest=None) -> list[str]:
    return [f"{n} {_plain(item)}" for item, n in sorted(value.items())]


def _p_coin(world, content, person, quest: Quest, value) -> None:
    """System coin is minted: the System has no purse. It is in the ledger as "system quest reward" and in `world.coin_minted`, so the books still balance."""
    from .money import mint, person_account
    mint(world, person_account(world, person), float(value), f"system quest reward: {quest.name}")


def _p_xp(world, content, person, quest: Quest, value) -> None:
    from .cycle import queue_xp
    queue_xp(world, content, person.id, float(value))


def _p_item(world, content, person, quest: Quest, value) -> None:
    for item, n in sorted(value.items()):
        person.inventory[item] = person.inventory.get(item, 0.0) + n   # (materials are not ledgered)


def _w_swear(value, quest=None) -> list[str]:
    bound = getattr(quest, "bound", None) or {}
    name, cls = bound.get("goddess_name"), bound.get("class_name")
    return [f"Sworn to {name}" if name else "Sworn to the goddess"] + ([f"{cls} opens in Reclass"] if cls else [])


def _p_swear(world, content, person, quest: Quest, value) -> None:
    """The character swears themselves to the goddess the quest is bound to (sacred.swear: it does it and returns what the completion window shows). One oath only: a character who is already
    sworn (a second quest that was waiting when the first was done) is not sworn again, and is told so; swearing anew is for later."""
    from . import sacred
    if getattr(person, "sworn", ""):
        goddess = world.goddesses.get(getattr(person, "sworn_to", ""))
        line = f"You are already sworn{' to ' + goddess.name if goddess is not None else ''}."
    else:
        line = sacred.swear(world, content, person, quest.bound["goddess"])
    if line:
        quest.reward.setdefault("lines", []).append(line)


def _w_unlock(value, quest=None) -> list[str]:
    from .progression import class_label
    return [f"{class_label(value)} opens in Reclass"]


def _p_unlock(world, content, person, quest: Quest, value) -> None:
    """The quest opens a special class to the character (sacred.unlock: it shows in their Reclass list, to take as any reclass)."""
    from . import sacred
    from .progression import class_label
    sacred.unlock(person, value)
    quest.reward.setdefault("lines", []).append(f"The {class_label(value)} is open to you in Reclass.")


def _v_unlock(content, value) -> str:
    spec = (getattr(content, "classes", None) or {}).get(value)
    if spec is None or not spec.get("special") or not spec.get("unlocked_by"):
        return f"needs the id of a special class a quest opens (special, unlocked_by), not {value!r}"
    return ""


def _v_swear(content, value) -> str:
    return "" if value is True else "needs true"


def _v_coin(content, value) -> str:
    return "" if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else "needs a coin sum above 0"


def _v_xp(content, value) -> str:
    return "" if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else "needs an experience sum above 0"


def _v_item(content, value) -> str:
    markets = content.config.get("market", {}).get("base_prices", {})
    if not isinstance(value, dict) or not value:
        return "needs {material: how many}"
    bad = [i for i, n in value.items() if i not in markets or not isinstance(n, int) or n < 1]
    return f"{', '.join(map(str, bad))} must be materials with a whole number" if bad else ""


# The kinds of reward, in the order they are told. A new kind (a skill, stat points, a title) is one entry: its words, how it is paid, and its validation.
REWARDS = {
    "coin": {"words": _w_coin, "pay": _p_coin, "check": _v_coin},
    "xp": {"words": _w_xp, "pay": _p_xp, "check": _v_xp},
    "item": {"words": _w_item, "pay": _p_item, "check": _v_item},
    "swear": {"words": _w_swear, "pay": _p_swear, "check": _v_swear},   # the quest's goddess (a bound quest only): the character swears themselves to her
    "unlock": {"words": _w_unlock, "pay": _p_unlock, "check": _v_unlock},   # a special class (its `unlocked_by` names this quest): it opens in the character's Reclass list
}
SYSTEM_KEYS = ("name", "text", "when", "goals", "reward", "fail", "penalty", "mandatory", "repeat_beats", "monster")


def _text_problems(who: str, spec: dict, bound: bool) -> list[str]:
    """The words {item}, {goddess} and {temple} may be written in a bound quest's text (they are filled in when it is offered); nothing else may be in braces, and an unbound quest has none."""
    import string
    text = spec.get("text")
    if not isinstance(text, str):
        return []
    try:
        names = [name for _, name, _, _ in string.Formatter().parse(text) if name is not None]
    except ValueError:
        return [f"{who}: the text has a stray brace"]
    out = [f"{who}: the text names {{{n}}}, which is not one of {', '.join('{' + w + '}' for w in BOUND_WORDS)}" for n in dict.fromkeys(names) if n not in BOUND_WORDS]
    if names and not bound:
        out.append(f"{who}: the text names {{{names[0]}}}, but nothing binds this quest to a relic (holds_relic)")
    return out


def _swear_problems(content, who: str, when: list) -> list[str]:
    """A quest that ends in an oath: every relic its trigger can bind it to belongs to a goddess of the world who stands for a side (sacred.swear refuses any other)."""
    from .gear import relics
    goddesses = (getattr(content, "world", None) or {}).get("goddesses") or {}
    arg = next((c["holds_relic"] for c in when if isinstance(c, dict) and "holds_relic" in c), True)
    out = []
    for rid, r in sorted(relics(content).items()):
        if arg is True or arg == rid:
            if (goddesses.get(r.get("goddess")) or {}).get("alignment") not in ("order", "chaos", "discord"):
                out.append(f"{who}: the reward swear: the relic {rid} belongs to {r.get('goddess')!r}, who is not a goddess that can be sworn to")
    return out


def system_problems(content, system: dict) -> list[str]:
    """What is wrong with the `system:` quests of content/quests.yaml. An empty section asks nothing."""
    out = []
    for qid, spec in sorted(system.items()):
        who = f"system quest {qid}"
        if not isinstance(qid, str) or not qid or ":" in qid:
            out.append(f"{who}: the id must be a word without a colon")
        if not isinstance(spec, dict):
            out.append(f"{who}: must be a mapping")
            continue
        for key in spec:
            if key not in SYSTEM_KEYS:
                out.append(f"{who}: has no {key!r} (it can have {', '.join(SYSTEM_KEYS)})")
        for key in ("name", "text"):
            if not isinstance(spec.get(key), str) or not spec[key].strip():
                out.append(f"{who}: needs a {key}")
        out.extend(_words_problems(who, spec))
        when = spec.get("when")
        if not isinstance(when, list) or not when:
            out.append(f"{who}: needs `when`, a list of triggers that must all hold ({', '.join(CHECKS)})")
            when = []
        bound = sum(1 for c in when if isinstance(c, dict) and len(c) == 1 and next(iter(c)) in BINDERS)
        if bound > 1:
            out.append(f"{who}: at most one trigger can bind it ({', '.join(BINDERS)})")
        out.extend(_text_problems(who, spec, bool(bound)))
        for cond in when:
            if not isinstance(cond, dict) or len(cond) != 1:
                out.append(f"{who}: each trigger is one name and its value, like `- level_at_least: 5`")
                continue
            (name, arg), = cond.items()
            if name not in CHECKS:
                out.append(f"{who}: the trigger {name!r} must be one of {', '.join(CHECKS)}")
                continue
            if name == "quest_done" and arg == qid:
                out.append(f"{who}: a quest cannot wait on itself")
            why = CHECKS[name][1](content, arg)
            if why:
                out.append(f"{who}: trigger {name} {why}")
        out.extend(_goal_problems(content, who, spec.get("goals"), system=True, bound=bool(bound)))
        reward = spec.get("reward")
        if not isinstance(reward, dict) or not reward:
            out.append(f"{who}: needs a reward ({', '.join(REWARDS)})")
            reward = {}
        for kind, value in reward.items():
            if kind not in REWARDS:
                out.append(f"{who}: the reward kind {kind!r} must be one of {', '.join(REWARDS)}")
                continue
            why = REWARDS[kind]["check"](content, value)
            if why:
                out.append(f"{who}: reward {kind} {why}")
            elif kind == "swear" and not bound:
                out.append(f"{who}: the reward swear needs a trigger that binds the quest to a goddess (holds_relic)")
            elif kind == "swear":
                out.extend(_swear_problems(content, who, when))
            elif kind == "unlock" and content.classes[value].get("unlocked_by") != qid:
                out.append(f"{who}: reward unlock opens {value}, whose unlocked_by is {content.classes[value].get('unlocked_by')!r}, not this quest")
        out.extend(_fail_problems(who, spec.get("fail"), system=True, bound=bool(bound)))
        penalty = spec.get("penalty") or {}
        if not isinstance(penalty, dict):
            out.append(f"{who}: penalty must be a mapping")
            penalty = {}
        for key, value in penalty.items():
            if key == "deposit":
                out.append(f"{who}: a System quest takes no deposit (the System has no purse to hold it): use a coin fine")
            elif key != "coin":
                out.append(f"{who}: penalty has no {key!r}")
            elif not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
                out.append(f"{who}: the penalty coin needs a sum above 0")
        for key in ("mandatory", "monster"):
            if key in spec and not isinstance(spec[key], bool):
                out.append(f"{who}: {key} needs true or false")
        if "repeat_beats" in spec and (not isinstance(spec["repeat_beats"], int) or isinstance(spec["repeat_beats"], bool) or spec["repeat_beats"] < 1):
            out.append(f"{who}: repeat_beats must be a whole number of beats")
    return out


def _goals_of(spec: dict) -> list[dict]:
    return [{"kind": g["kind"], "params": {k: v for k, v in g.items() if k not in ("kind", "need")}, "need": int(g["need"]), "have": 0} for g in spec["goals"]]


def _make_system(world, content, person, tid: str, n: int, beat: int, binding: dict | None = None) -> Quest:
    spec = system_templates(content)[tid]
    reward = {kind: (dict(value) if isinstance(value, dict) else float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else value) for kind, value in spec["reward"].items()}
    penalty = {"coin": float(spec["penalty"]["coin"])} if (spec.get("penalty") or {}).get("coin") else {}
    goals = _goals_of(spec)
    if binding is not None:   # what it was triggered by, and the words for it, fixed now: the text and the goals never change after
        binding = dict(binding)
        binding["text"] = spec["text"].format_map({w: binding[w] if w != "goddess" else binding["goddess_name"] for w in BOUND_WORDS})
        for g in goals:
            if (g["kind"] == "perform" and g["params"].get("at") == "temple_of_bound_goddess") or g["kind"] == "trial":
                g["params"]["goddess"] = binding["goddess"]
    return Quest(id=f"system:{tid}:{person.id}:{n}", name=spec["name"], template=tid, giver="system", region=person.region, goals=goals, reward=reward,
                 fail=dict(spec.get("fail") or {}), penalty=penalty, status="offered", taker=person.id, posted=beat, source="system", bound=binding)


def _activate(world, content, person, quest: Quest, beat: int) -> None:
    quest.status, quest.accepted, quest.region = "active", beat, person.region   # (a reach goal "away" is measured from where it began)
    if quest.fail.get("deadline_beats"):
        quest.deadline = beat + int(quest.fail["deadline_beats"])


def _binder(spec: dict):
    """The (trigger, argument) of a quest's binding trigger, or None when nothing binds it."""
    for cond in spec["when"]:
        (name, arg), = cond.items()
        if name in BINDERS:
            return name, arg
    return None


def _bindings(world, content, person, spec: dict) -> list:
    """The things this quest could be given for now: [None] for a quest that binds nothing (once), or one binding for each thing its binding trigger finds (none: not given)."""
    found = _binder(spec)
    if found is None:
        return [None]
    name, arg = found
    return [BINDERS[name][1](world, content, person, b) for b in BINDERS[name][0](world, content, person, arg)]


def _system_due(world, content, person, tid: str, spec: dict, beat: int, binding: dict | None = None) -> int | None:
    """The number of this quest's next record for this character (0 the first time), or None when the System does not give it now: it is already theirs or waiting, they turned it down,
    it was given once and does not repeat (or not yet), it is for a monster and they are not, or a trigger does not hold."""
    from . import monster_player
    if monster_player.is_monster(person) and not spec.get("monster"):
        return None
    every = [q for q in world.adv_quests.values() if q.source == "system" and q.taker == person.id and q.template == tid]
    history = every if binding is None else [q for q in every if (getattr(q, "bound", None) or {}).get("relic") == binding["relic"]]   # (a bound quest is its own for each relic)
    if any(q.status in ("offered", "active", "declined") for q in history):
        return None
    if history and (not spec.get("repeat_beats") or beat < max(q.closed for q in history) + int(spec["repeat_beats"])):
        return None
    for cond in spec["when"]:
        (name, arg), = cond.items()
        if name not in BINDERS and not CHECKS[name][0](world, content, person, arg):   # (a binding trigger holds when there is a binding)
            return None
    return len(every)


def offer_for(world, content, person, beat: int | None = None) -> int:
    """Give a player's character the System quests whose triggers hold now: an offer, or (mandatory) an assigned quest. Returns how many. Players only; no randomness."""
    if not getattr(person, "controlled_by", "") or person.id not in world.npcs:
        return 0
    beat = world.cycle if beat is None else beat
    given = 0
    for tid, spec in sorted(system_templates(content).items()):
        for binding in _bindings(world, content, person, spec):   # (one for a quest that binds nothing; one for each relic held, for a quest bound to one)
            n = _system_due(world, content, person, tid, spec, beat, binding)
            if n is None:
                continue
            quest = _make_system(world, content, person, tid, n, beat, binding)
            world.adv_quests[quest.id] = quest
            given += 1
            goals = "; ".join(_low(goal_text(world, content, g)) for g in quest.goals)
            if spec.get("mandatory"):
                _activate(world, content, person, quest, beat)
                quest.seen = False
                _event(world, person, f"The System gave {person.name} a quest: {quest.name}, {goals}.", quest)
            else:
                _event(world, person, f"The System offered {person.name} a quest: {quest.name}, {goals}.", quest)
    return given


def system_offers(world, content, beat: int) -> None:
    for person in sorted((p for p in world.npcs.values() if p.controlled_by), key=lambda p: p.id):
        offer_for(world, content, person, beat)


def _handed_over(content, quest: Quest) -> list[str]:
    """What a System quest took from the pack when it completed ("5 iron", "1 dagger"), for the completion notice."""
    from .gear import category_info
    out = []
    for g in quest.goals:
        if g["kind"] != "deliver":
            continue
        p = g["params"]
        out.append(f"{g['need']} {_plain(p['item'])}" if "item" in p else f"{g['need']} {_plain(category_info(content, p['gear']).get('label') or p['gear']).lower()}")
    return out


def _unread(q: Quest) -> bool:
    """A System quest the player has not yet been shown: an offer waiting for an answer, a quest assigned with no choice, or one that ended (done, failed) that they have not read."""
    return q.status == "offered" or (q.status in ("active", "done", "failed") and not q.seen)


def notice(world, content, person) -> dict | None:
    """The System notice the page shows the player now, or None: the oldest of what waits, in the order it happened (an offer, a quest assigned with no choice, a quest completed, a quest failed),
    with how many wait behind it. A completed or failed one carries what it paid or cost. Reads only."""
    if not world.adv_quests or not getattr(person, "controlled_by", ""):
        return None
    waiting = [q for q in mine(world, person, source="system") if _unread(q)]
    if not waiting:
        return None
    waiting.sort(key=lambda q: (q.closed if q.status in ("done", "failed") else q.accepted if q.status == "active" else q.posted, q.id))
    first = waiting[0]
    out = row(world, content, person, first)
    out["waiting"] = len(waiting)
    out["kind"] = {"offered": "offer", "active": "assigned", "done": "complete", "failed": "failed"}[first.status]
    if out["kind"] == "assigned" and (first.bound or {}).get("cast_out_beat") is not None:   # a goddess cast the character out of her trial (on_trial)
        from . import schedule
        words = (content.config.get("trials") or {}).get("text") or {}
        out["kind"] = "cast_out"
        out["when"] = schedule.calendar_at(int(first.bound["retry_beat"]), content).label
        out["goddess"] = _goddess_name(world, first.bound.get("goddess", ""))
        out["cast_out"] = words.get("cast_out", "").format(when=out["when"])
    out["limit_text"] = f"{out['limit']} to do it, from the moment you accept." if out["limit"] and out["kind"] == "offer" else (f"{out['limit']} to do it." if out["limit"] else "")
    if out["kind"] == "complete":
        out["handed"] = _handed_over(content, first)
        out["lines"] = list(first.reward.get("lines") or [])   # what a reward said when it was paid (the Sacred Rite: what the goddess does)
    if out["kind"] == "failed":
        out["why"] = first.note[:1].upper() + first.note[1:] if first.note else ""
        out["fine_paid"] = float(first.penalty.get("paid", 0.0))
    return out


def system_gate(world, content, person, op: str = "") -> str:
    """Why this person is given no System quests ("" when they are): only a player's own character. With `op`, also whether there is any quest for that answer at all: the menu's rows for the
    System's answers are eligible only while one waits (an offer to accept or decline, a quest to give up), so a character's menu, and what a computer-run one would weigh, does not carry them
    for nothing."""
    if not getattr(person, "controlled_by", ""):
        return "only a player's character is given System quests"
    if op:
        wanted = {"accept": lambda q: q.status == "offered" or (q.status == "active" and not q.seen), "decline": lambda q: q.status == "offered",
                  "abandon": lambda q: q.status == "active", "seen": lambda q: q.status in ("active", "done", "failed") and not q.seen}[op]
        if not any(q.source == "system" and q.taker == person.id and wanted(q) for q in world.adv_quests.values()):
            return "no System quest is waiting for that"
    return ""


def system_refusal(world, content, person, op: str, quest_id: str) -> str:
    """Why this answer to a System quest cannot be given now ("" when it can). The page, `session.interact` and the engine's requirements say the same words."""
    if op not in SYSTEM_OPS:
        return "that is not something the System does"
    why = system_gate(world, content, person)
    if why:
        return why
    stored = world.adv_quests.get(quest_id)
    if stored is None or stored.source != "system" or stored.taker != person.id:
        return "that is not a System quest of yours"
    mandatory = bool(_spec(content, stored).get("mandatory"))
    if op == "accept":
        if stored.status == "offered" or (stored.status == "active" and not stored.seen):
            return ""
        return "there is nothing there to accept"
    if op == "decline":
        if stored.status != "offered":
            return "that is not an offer waiting for you"
        return "the System does not let you decline that" if mandatory else ""
    if op == "seen":
        return "" if stored.status in ("active", "done", "failed") and not stored.seen else "there is nothing there to acknowledge"
    if stored.status != "active":
        return "that is not one of your active quests"
    return "the System does not let you give that up" if mandatory else ""


def system_apply(world, content, person, op: str, quest_id: str) -> str:
    """Answer a System quest (the engine's `system_quest` effect). Returns the sentence the log says, whole (the System is not tied to a place, so the action's own "in <place>" words are not used),
    or "" for an acknowledgement, which says nothing: the quest's own lines told the story already. The caller has already refused what cannot be done."""
    if system_refusal(world, content, person, op, quest_id):
        return ""
    quest = world.adv_quests[quest_id]
    if op == "seen" or (op == "accept" and quest.status != "offered"):   # a notice read (a quest assigned, completed or failed); `accept` on an assigned quest reads it too
        quest.seen = True
        return ""
    if op == "accept":
        _activate(world, content, person, quest, world.cycle)
        extra = f", {span(quest.fail['deadline_beats'], content)} to do it" if quest.fail.get("deadline_beats") else ""
        return f"{person.name} accepted a System quest: {quest.name}, {'; '.join(_low(goal_text(world, content, g)) for g in quest.goals)}{extra}."
    if op == "decline":
        quest.status, quest.closed, quest.note = "declined", world.cycle, "you turned it down"
        return f"{person.name} declined a System quest: {quest.name}."
    return f"{person.name} gave up a System quest: {quest.name}" + _close(world, content, person, quest, "abandoned", "you gave it up") + "."


def _consume(world, content, person, quest: Quest, goal: dict) -> None:
    """A System quest takes what it asked for. A material leaves the pack (materials are not ledgered, so they simply go); a piece of gear is removed from the world, not shelved
    anywhere: the System has no guild or market to hand it to."""
    p = goal["params"]
    if "item" in p:
        person.inventory[p["item"]] = person.inventory.get(p["item"], 0.0) - goal["need"]
        if person.inventory[p["item"]] < 1e-9:
            person.inventory.pop(p["item"], None)
        return
    for piece in _gear_pieces(world, person, p["gear"])[:goal["need"]]:
        del world.gear[piece.id]


def _complete_system(world, content, person, quest: Quest) -> None:
    """Every goal is met: the quest ends and the reward is paid on the spot."""
    for g in quest.goals:
        if g["kind"] == "deliver":
            _consume(world, content, person, quest, g)
        g["have"] = g["need"]
    quest.status, quest.closed, quest.seen = "done", world.cycle, False   # (not seen: the completion window waits for the player)
    words = []
    for kind, entry in REWARDS.items():
        if quest.reward.get(kind):
            entry["pay"](world, content, person, quest, quest.reward[kind])
            words.extend(entry["words"](quest.reward[kind], quest))
    told = " ".join(quest.reward.get("lines") or [])
    _event(world, person, f"System quest complete: {quest.name}. Reward: {', '.join(words) or 'none'}.{' ' + told if told else ''}", quest)


def _close_system(world, content, person, quest: Quest, status: str, why: str) -> str:
    """A System quest ends badly (failed, or given up): a fine is taken from the character's purse, at most what they carry, and it leaves the economy (no one is owed it)."""
    from .money import burn, coins, person_account
    fine = 0.0
    if quest.penalty.get("coin") and person is not None:
        fine = burn(world, person_account(world, person), float(quest.penalty["coin"]), f"system quest fine: {quest.name}")
    quest.status, quest.closed, quest.note = status, world.cycle, why
    if fine:
        quest.penalty["paid"] = fine   # (what was taken, for the failure window)
    if status == "failed" and person is not None:
        quest.seen = False   # the failure window waits for the player; a quest they gave up makes none (they chose it), nor does one whose character is gone
    return f", a fine of {coins(fine)} coin is paid" if fine else ""
