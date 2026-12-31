"""What a player's choice takes and costs, said before it is made (docs/TOWN_AND_TIME.md, T1b).

Everything here only reads. An action declares how long it takes in actions.yaml, only when it differs from the default:

    time: {kind: instant}                        # a transaction at a counter: no time passes (the engine runs it at once in T3)
    time: {kind: timed, beats: 40}               # a fixed number of beats
    time: {kind: timed, beats_from: location.work.shift_beats}   # the beats come from a config value
    cost: {coin: 5, earns: 0, ready_in_beats: 0} # optional flat figures, for an action no other source prices

How long a timed action takes is in config.yaml, time.durations (one table: an action's id, then `default`); an action with no entry takes the
default. A `time:` of its own with `beats` or `beats_from` still wins, for an action that wants something special. Prices are not repeated in yaml: they come from where the game already keeps
them (the enhancement and enchantment tables, the market price, the wage), and `cost:` only fills in for an action with no such source.
describe() puts both answers in the shapes the page binds to (documented in worldgod.playerview).
"""
from __future__ import annotations

from . import schedule

DEFAULT_BEATS = 1          # the fallback for an action with no entry in config time.durations: one beat (6 in-game minutes)
TIME_KINDS = ("instant", "timed")
INSTANT_LABEL = "No time passes"


def _num(x: float) -> str:
    """A sum of coin in words: a whole number (the engine keeps the exact value)."""
    return f"{round(x)}"


def coin_text(x: float) -> str:
    """'100 coin', '12.5 coin'."""
    return f"{_num(x)} coin"


def minutes_per_beat(content) -> float:
    return 24 * 60 / schedule.day_beats(content)


def duration_label(beats: int, content) -> str:
    """'6 min', '4 h', '1 h 30 min': how long a number of beats is in game time."""
    minutes = max(1, round(beats * minutes_per_beat(content)))
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours} h" + (f" {rest} min" if rest else "")


def _config_path(content, dotted: str):
    node = content.config
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def durations(content) -> dict:
    """Config time.durations: beats by action id, and `default`."""
    return ((getattr(content, "config", None) or {}).get("time") or {}).get("durations") or {}


def beats_of(content, action_id: str) -> int:
    """How many beats a timed action takes, from the one table (time.durations)."""
    table = durations(content)
    beats = table.get(action_id, table.get("default", DEFAULT_BEATS))
    return int(beats) if isinstance(beats, (int, float)) and not isinstance(beats, bool) and beats > 0 else DEFAULT_BEATS


def time_of(content, action: dict, action_id: str = "") -> dict:
    """{"kind": "instant" | "timed", "beats": int, "label": str} for an action, from its `time:` and the durations table (default: timed, one beat)."""
    spec = action.get("time") or {}
    if spec.get("kind") == "instant":
        return {"kind": "instant", "beats": 0, "label": INSTANT_LABEL}
    beats = spec.get("beats")
    if beats is None and spec.get("beats_from"):
        beats = _config_path(content, spec["beats_from"])
    if isinstance(beats, (int, float)) and beats > 0:
        beats = int(beats)
    else:
        beats = beats_of(content, action_id)
    effects = action.get("effects") or {}
    if "beats" not in spec and "beats_from" not in spec and action_id not in durations(content) and ("forge" in effects or "brew" in effects):   # a player's piece or brew takes the bench's time
        beats = int((content.config.get("make") or {}).get("beats", beats))
    if "beats" not in spec and "beats_from" not in spec and action_id not in durations(content) and "gather" in effects:   # a player's shift of gathering (work.shift_beats; not time.durations, which a computer person's commitment reads)
        beats = int((content.config.get("work") or {}).get("shift_beats", beats))
    return {"kind": "timed", "beats": beats, "label": duration_label(beats, content)}


def hold_beats(content, action: dict, action_id: str) -> int:
    """How long a player is held while they gather or make (T47): the action's time, for the actions that put something in their pack or stash. 0 for any other action, which takes one beat."""
    effects = action.get("effects") or {}
    if "gather" not in effects and "forge" not in effects and "brew" not in effects:
        return 0
    return time_of(content, action, action_id)["beats"]


def _label(coin: float, earns: float, ready: int | None, content, paid: str = "now") -> str:
    parts = []
    if coin > 0:
        parts.append(coin_text(coin) + (", paid when it's ready" if paid == "on_ready" else ""))
    if ready:
        parts.append(f"ready in about {duration_label(ready, content)}")
    if earns > 0:
        parts.append(f"about {round(earns)} coin")
    return " · ".join(parts)


def cost_block(content, coin: float = 0.0, earns: float = 0.0, ready: int | None = None, paid: str = "now") -> dict:
    """`paid` says when the coin leaves the purse: "now", or "on_ready" for a commission (the crafter takes it when the work is done)."""
    return {"coin": round(coin, 2), "earns": round(earns, 2), "ready_in_beats": ready, "paid": paid,
            "label": _label(coin, earns, ready, content, paid)}


def _hours_hold(content, kind: str, hour: int, key: str) -> bool:
    lo, hi = content.places["kinds"][kind].get(key) or content.places["kinds"][kind]["hours"]
    return hour >= lo or hour < hi if lo > hi else lo <= hour < hi


def ready_in(world, content, smith, item, commissioned: int, turnaround: int | None = None) -> int | None:
    """Beats from `commissioned` until a smith finishes a commissioned piece, found by running the rule work.crafter_intents applies, on the
    clock it runs by: a smith looks at pieces on the action tick (every action_every beats), takes one a tick, only those handed in at least
    turnaround_beats ago, and only while they are at the smithy it is open and they are on shift. The pieces the smith already holds go first by
    id, each a tick. None if the smith has no smithy, or it is not done within three days (the coin may be gone by then, too: it is not asked)."""
    if turnaround is None:
        turnaround = content.config["gear"]["enhancement"].get("turnaround_beats", 0)
        if item is not None and item.job == "make":   # an order for a new piece waits as long as the shop says (shop.py)
            from .shop import cfg
            turnaround = cfg(content)["commission_turnaround"]
    place = world.places.get(smith.workplace) if smith is not None and smith.workplace else None
    if place is None:
        return None
    every = content.config["time"]["clocks"]["action_every"]
    ours = item.id if item is not None else "￿"
    queue = [(g.id, g.commissioned) for g in world.gear.values() if g.custody == smith.id and not g.ready and g.id != ours]
    queue.append((ours, commissioned))
    tick = (commissioned // every + 1) * every
    while tick <= commissioned + 3 * schedule.day_beats(content):
        hour = schedule.calendar_at(tick, content).hour
        if _hours_hold(content, place.kind, hour, "hours") and _hours_hold(content, place.kind, hour, "shift"):
            due = sorted(p for p in queue if tick - p[1] >= turnaround)
            if due:
                if due[0][0] == ours:
                    return tick - commissioned
                queue.remove(due[0])
        tick += every
    return None


def _priced(world, content, person, action: dict, target_id) -> tuple[float, float, int | None]:
    """(coin the person pays, coin they can expect to earn, beats until the work is ready), from the game's own tables."""
    from . import gear
    effects = action.get("effects", {})
    coin = earns = 0.0
    ready = None
    if effects.get("hand_over_gear") == "enchant":
        item = gear.commission_enchant_item(world, person)
        options = gear.enchant_options_for(content, item) if item is not None else list(content.config["gear"]["enchantment"]["options"])
        coin = min((gear.enchant_cost(content, o) for o in options), default=0.0)
    elif effects.get("hand_over_gear"):
        item = gear.commission_item(world, person)
        smith = world.npcs.get(target_id)
        coin = gear.enhance_cost(content, item.enhancement if item is not None else 0, world, smith)
        handed_in = world.cycle + (0 if action.get("time", {}).get("kind") == "instant" else time_of(content, action)["beats"])
        ready = ready_in(world, content, smith, item, handed_in)
    if effects.get("buy_potion"):
        from . import potions
        coin += potions.price(content)
    if effects.get("lesson") and target_id in content.classes:  # a lesson's fee is the class's, paid at the guild desk
        from .progression import training_cost
        coin += training_cost(content, target_id)
    if effects.get("sell_goods") and target_id in (person.inventory or {}):
        from . import counter
        earns = counter.quote(world, world.content, person, target_id, effects["sell_goods"])[1]
    if effects.get("sign_on"):
        from . import counter
        coin += counter.sign_on_cfg(content)["fee"]
    if effects.get("guild_rest"):
        coin += content.config["guild"]["inn_cost"]
    if effects.get("buy_camp_kit"):
        from . import counter
        coin += counter.camp_kit_price(content)
    if effects.get("rest"):
        from . import sleeping
        coin += sleeping.rest_hour(content)["fee"]
    if effects.get("treat_wounds"):
        from . import healing
        coin += healing.treat_price(world, content, person)
    if effects.get("buy_lore"):
        from . import lore
        coin += lore.price(content, effects["buy_lore"])
    if effects.get("work"):
        place = world.places.get(person.place)
        from . import work
        if place is not None and work.stat_at(content, place.kind) is not None:
            earns = work.wage_for(world, content, person, place)
    if effects.get("wealth", 0) < 0:
        coin += -effects["wealth"]
    if "trade_buy" in effects:
        from .money import price
        spec = effects["trade_buy"]
        coin += price(world, person.region, spec["item"]) * spec["qty"]
    if effects.get("buy_essence") and person.region in world.regions:
        stocked = [g for g in "FEDCBA" if world.regions[person.region].stock.get(f"brood_essence_{g}", 0.0) >= 1.0]
        if stocked:
            coin += gear.essence_price(content, gear.enchant_essence_region(world, person.region))
    flat = action.get("cost") or {}
    if flat:  # figures written in yaml win: they are for the actions nothing else prices
        coin, earns = flat.get("coin", coin), flat.get("earns", earns)
        ready = flat.get("ready_in_beats", ready) or None
    return coin, earns, ready


HERE_TARGETS = ("employer_here", "talker_here", "ready_gear", "gear_in_custody", "companion_here", "follower_here")   # verbs that need a person or a thing where you stand, whatever the place


def group_of(content, action_id: str) -> str:
    """The menu group of an action (actions.yaml `group`): service, work, craft, pack, realm, crime, scholar, fight or other. A skill's fight verb
    (it targets a hostile) is a fight whatever the file says."""
    action = content.actions[action_id]
    if action.get("group"):
        return action["group"]
    return "fight" if action.get("target") == "hostile_in_region" else "other"


def where_of(content, action_id: str) -> str:
    """Where a player does an action: the kind of place ("smithy"), "here" (with a person or thing where they stand), or "anywhere". The page lists
    a verb in the place it names and keeps nothing of its own (it used to hold a list of ids)."""
    action = content.actions[action_id]
    kinds = (getattr(content, "places", None) or {}).get("kinds", {})
    venue = action.get("player_venue") or action.get("venue")
    if isinstance(venue, list):   # a player's venue may be any of several kinds of place (the Sacred Rite: a temple or a lone shrine): the first is the one the page files it under
        venue = venue[0]
    if venue == "desk":  # the guild desk (reclass.py): the page places the row by the player's own settlement (agents.player_menu); this is the best kind
        from .reclass import DESKS
        return next((k for k in DESKS if k in kinds), "here")
    if venue in kinds:
        return venue
    target = action.get("target")
    if venue == "target" or target in ("smith_in_region", "enchanter_in_region", "healer_in_region"):
        from .refusals import provider_place_kinds
        found = sorted(provider_place_kinds(content, target)) if target else []
        return found[0] if found else "here"
    return "here" if target in HERE_TARGETS or venue == "work" else "anywhere"


def target_name(world, target_id) -> str | None:
    """What to call a target on a button: a person's name, a region's name, a piece of gear as the game labels it."""
    if target_id in world.npcs:
        return world.npcs[target_id].name
    if target_id in world.regions:
        return world.regions[target_id].name
    if target_id in world.gear:
        from .gear import label
        return label(world.gear[target_id])
    if target_id in ((getattr(world.content, "config", None) or {}).get("market") or {}).get("base_prices", {}):  # a material to sell (counter.py)
        from .counter import label as item_label
        return item_label(target_id)
    bands = (((getattr(world.content, "config", None) or {}).get("wild") or {}).get("hunt") or {}).get("bands") or {}
    if target_id in bands:  # a hunt's band (activities.py)
        return bands[target_id]
    items = ((getattr(world.content, "config", None) or {}).get("knowledge") or {}).get("items") or {}
    if target_id in items:  # something carried to read (lore.py)
        return items[target_id]["label"]
    if target_id in (getattr(world.content, "classes", None) or {}):  # a class the guild desk offers (reclass.py)
        from .progression import class_label
        return class_label(target_id)
    return None


def verb_for(world, content, person, action_id: str, target_id=None) -> str:
    """The words on the action's button: its `verb` (an imperative, "Take odd jobs for {target}") with the target filled in. The log keeps the
    past-tense `label`. {from} and {to} (an enhancement's levels) come from the piece the commission would work on; with no piece the
    brackets go. With no target to name (no one here offers it, or they have not arrived) "for/with/from {target}" reads "at <the place they
    stand in>", and any other {target} reads "someone"."""
    import re
    text = content.actions[action_id].get("verb") or content.actions[action_id].get("label", action_id)
    if "{from}" in text:
        from . import gear
        item = gear.commission_item(world, person)
        if item is None:
            text = re.sub(r"\s*\([^()]*\{from\}[^()]*\)", "", text)
        else:
            text = text.replace("{from}", str(item.enhancement)).replace("{to}", str(item.enhancement + 1))
    name = target_name(world, target_id)
    if name is None and "{target}" in text and "{class}" not in text:  # no one here to name: say the place instead ("Take odd jobs at The Stearkel Tongs")
        here = world.places.get(person.place)
        if here is not None:
            text = re.sub(r"(for|with|from) \{target\}", f"at {here.name}", text)
    if "{qty}" in text:  # a sale says how much of it there is, and how much of that the buyer can pay for
        from . import counter
        where = content.actions[action_id].get("effects", {}).get("sell_goods", "market")
        everything, how_much, _ = counter.sale_words(world, content, person, target_id, where)
        text = text.replace("{all}", everything).replace("{qty}", how_much)
    if "{class}" in text:  # a lesson names the class it teaches (with none picked it reads "Learn a class")
        text = text.replace("{class}", name if name and target_id in content.classes else "a class")
    return text.replace("{target}", name or "someone")


def plain_verb(content, action_id: str) -> str:
    """An action's button words with no target in them, for a list of what a character can do: "Take odd jobs for {target}" reads "Take odd jobs"."""
    import re
    text = content.actions[action_id].get("verb") or content.actions[action_id].get("label", action_id)
    text = re.sub(r"\s*\([^()]*\)", "", text)  # (+{from} -> +{to})
    text = re.sub(r"\s+(for|with|from|to|on|at|by)\s+\{[^}]*\}", "", text)
    text = re.sub(r"\s*\{[^}]*\}", "", text)
    return text.strip()


def describe(world, content, person, action_id: str, target_id=None) -> dict:
    """{"time": time_of(...), "cost": {"coin", "earns", "ready_in_beats", "label"}} for this person taking this action on this target now."""
    action = content.actions[action_id]
    coin, earns, ready = _priced(world, content, person, action, target_id)
    paid = "on_ready" if action.get("effects", {}).get("hand_over_gear") else "now"  # a commission is paid by the attempt, when the crafter does the work
    return {"time": time_of(content, action, action_id), "cost": cost_block(content, coin, earns, ready, paid)}


def time_problems(content) -> list[str]:
    """Content check (validation): config time.durations, and every action's `time:` and `cost:`, are well formed."""
    out = []
    table = durations(content)
    if not isinstance(table, dict) or not isinstance(table.get("default"), int):
        out.append("config.yaml time.durations: needs a `default` (whole beats)")
    else:
        for key, value in table.items():
            if key != "default" and key not in content.actions:
                out.append(f"config.yaml time.durations.{key}: is not an action")
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                out.append(f"config.yaml time.durations.{key}: must be a whole number of beats, 1 or more")
            elif key in content.actions and (content.actions[key].get("time") or {}).get("kind") == "instant":
                out.append(f"config.yaml time.durations.{key}: that action is instant (actions.yaml), it has no duration")
    for aid, action in content.actions.items():
        spec = action.get("time")
        if spec is not None:
            if not isinstance(spec, dict) or set(spec) - {"kind", "beats", "beats_from"}:
                out.append(f"action {aid}: time must be a mapping with only kind, beats and beats_from")
            else:
                kind = spec.get("kind", "timed")
                if kind not in TIME_KINDS:
                    out.append(f"action {aid}: time.kind must be one of {', '.join(TIME_KINDS)}")
                elif kind == "instant" and ("beats" in spec or "beats_from" in spec):
                    out.append(f"action {aid}: an instant action has no beats")
                if "beats" in spec and "beats_from" in spec:
                    out.append(f"action {aid}: time takes beats or beats_from, not both")
                if "beats" in spec and not (isinstance(spec["beats"], int) and not isinstance(spec["beats"], bool) and spec["beats"] > 0):
                    out.append(f"action {aid}: time.beats must be a whole number above 0")
                if "beats_from" in spec:
                    value = _config_path(content, spec["beats_from"]) if isinstance(spec["beats_from"], str) else None
                    if not (isinstance(value, int) and not isinstance(value, bool) and value > 0):
                        out.append(f"action {aid}: time.beats_from {spec['beats_from']!r} is not a whole number above 0 in config.yaml")
        flat = action.get("cost")
        if flat is not None:
            if not isinstance(flat, dict) or set(flat) - {"coin", "earns", "ready_in_beats"}:
                out.append(f"action {aid}: cost must be a mapping with only coin, earns and ready_in_beats")
            else:
                for key, value in flat.items():
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                        out.append(f"action {aid}: cost.{key} must be a number, 0 or more")
    return out
