"""A live session: one world the studio holds in memory and advances a few cycles at a time.

After each advance, the studio shows what changed in that window: who gained or lost power, who took
land, who fell, how the population and stock moved, and what the people involved were doing.
"""
from __future__ import annotations

import threading
import time

from . import fall, instance, knowledge, levelup, locations, offers, placemap, playerview, retention, schedule, sleeping, story
from .names import upfirst, title_case
from .cycle import run_cycle
from .content import build_world, load_content
from .gear import KINDS, count
from .model import Event
from .scenarios import SCENARIOS
from .worldsync import WORLD

_state: dict = {"world": None, "content": None, "scenario": None, "seed": None, "history": [],
                "paused": False, "players": {}, "prompts": {}, "answers": [], "characters": {}, "queued": {},
                "picks": {}, "enters": {}, "moves": {}, "trimmed": False, "mode": "world", "seated": set()}
# One cycle at a time. Progress is read without the lock, so the page can still poll while a cycle runs.
# Two locks, always taken in this order: `_lock` serialises the requests that change the world (a beat, an interaction), and the world lock
# (worldsync.WORLD) is what a page read takes, so it never sees a beat half done. A fight that waits for the player parks the second one
# (seat.py), so reads are answered during the wait, while another change to the world still waits on `_lock`.
_lock = threading.RLock()
LOCK_WAIT = 30.0  # seconds a request waits for the beat that holds the world before it is told the world is busy (_held)
SEAT_PATIENCE = 1800.0  # seconds a fight or a dungeon room waits for a seated player before the seat answers for them (seat.py)


class WorldBusy(ValueError):
    """The world is held by another request's beat for longer than a request should wait: ask again in a moment. It is a ValueError, so
    the routes answer it as any refusal (a request never hangs on a beat that is stuck)."""


class _Held:
    """`with _held():` takes the world's lock, or gives up with WorldBusy after LOCK_WAIT seconds. The lock is always released on the way out."""

    def __enter__(self):
        began = time.monotonic()
        if not _lock.acquire(timeout=LOCK_WAIT):
            raise WorldBusy("the world is busy finishing another request: try again in a moment")
        if not WORLD.acquire(timeout=max(0.0, LOCK_WAIT - (time.monotonic() - began))):
            _lock.release()
            raise WorldBusy("the world is busy finishing another request: try again in a moment")
        return self

    def __exit__(self, *exc):
        WORLD.release()
        _lock.release()
        return False


def _held() -> _Held:
    return _Held()


class _Reading:
    """`with reading():` is what a page read does: it waits for the beat in hand (milliseconds) and then sees the world whole. Never taken inside
    `_held()` by another thread's request, and takes no part of `_lock`, so a read cannot wait on a request that is itself waiting for a read."""

    def __enter__(self):
        if not WORLD.acquire(timeout=LOCK_WAIT):
            raise WorldBusy("the world is busy finishing another request: try again in a moment")
        return self

    def __exit__(self, *exc):
        WORLD.release()
        return False


def reading() -> _Reading:
    return _Reading()
DEFAULT_PLAYER = "p1"  # the studio has one player for now; every choice is still keyed by player id
# What the page polls while a cycle runs: whether one is running, where it has got to, and a short log.
_progress: dict = {"busy": False, "state": "idle", "cycle": 0, "label": "", "fraction": 0.0, "log": []}

# Events the player should see by default. Anything unknown is major, so nothing is hidden by mistake.
MAJOR_KINDS = frozenset({
    "battle", "crime", "death", "famine", "defection", "level", "class", "rank", "goddess", "population", "brood",
    "raid", "echo", "turn", "dungeon", "expedition", "boss", "commission", "balance", "invariant",
})
MINOR_KINDS = frozenset({
    "action", "skill", "failed", "monster", "wild", "guild", "recruit", "deliver", "collect", "trap",
    "treasure", "encounter", "camp", "travel", "sleep", "stipend",
})


def category(kind: str) -> str:
    """'minor' for routine events, 'major' for everything else."""
    return "minor" if kind in MINOR_KINDS else "major"


def current():
    return _state["world"], _state["content"]


def _close_seats(world) -> None:
    """Whoever waits on a seat of this world is answered now (a beat of a world that is being left holds the lock until it is)."""
    for seat in ((world.settings.get("seats") if world is not None else None) or {}).values():
        seat.close()


def start(content_dir, seed: str, scenario: str):
    _close_seats(_state.get("world"))  # a fight still waiting on a page that has gone must not hold the next session's world
    content = load_content(content_dir)
    world = build_world(content, seed)
    _state.update(world=world, content=content, scenario=scenario, seed=seed, history=[],
                  characters={}, queued={}, prompts={}, answers=[], picks={}, enters={}, moves={}, trimmed=False,
                  mode="world", seated=set())  # a new session is in World mode: time runs when the designer or a script asks
    return world


def new_game(content_dir, seed: str | None = None) -> dict:
    """Begin a game for a player: a fresh world from the config's new_game section (the default seed, scenario none, adventure mode) and nobody
    made yet. The page then offers creation.starting_cards and calls create_character. `seed` is optional (a player who wants a different world)."""
    from . import creation
    from . import help as helptext
    settings = load_content(content_dir).config.get("new_game", {})
    seed = seed or str(settings.get("seed", "starter"))
    start(content_dir, seed, str(settings.get("scenario", "none")))
    set_mode(str(settings.get("mode", "adventure")))
    world, content = current()
    return {"seed": seed, "scenario": _state["scenario"], "mode": _state["mode"], "cycle": world.cycle, "time": _time_block(world),
            "intro": helptext.first_hour_line(content, "welcome"), "classes": creation.starting_cards(content)}


def _label(world, actor_id) -> str:
    """Name a person with their class and level, as the studio lists people."""
    person = world.person(actor_id) or world.players.get(actor_id)
    if person is None:
        return ""
    name = "A hidden presence" if getattr(person, "hidden", False) else person.name
    cls = getattr(person, "cls", "")
    return f"{name} ({cls}, level {person.level})" if cls else name


def snapshot(world) -> dict:
    return {
        "powers": {f.id: world.faction_power(f.id) for f in world.factions.values()},
        "owners": {r.id: r.owner for r in world.regions.values()},
        "leaders": {f.id: f.leader_id for f in world.factions.values()},
        "goddess": {g.id: g.power for g in world.goddesses.values()},
        "people": {r.id: sum(1 for n in world.npcs.values() if n.region == r.id) for r in world.regions.values()},
        "fallen": len(world.dead),
        "stock": {k: sum(r.stock.get(k, 0.0) for r in world.regions.values())
                  for k in ("grain", "fish", "livestock", "game", "iron", "coal", "mythril")},
        "gear": {kind: count(world, kind) for kind in KINDS},
    }


def changes(world, before: dict) -> list[str]:
    after = snapshot(world)
    lines: list[str] = []
    for fid, value in after["powers"].items():
        delta = value - before["powers"].get(fid, 0.0)
        if abs(delta) >= 1:
            lines.append(f"{world.factions[fid].name}: power {'+' if delta > 0 else ''}{delta:.0f} "
                         f"(now {value:.0f})")
    for rid, owner in after["owners"].items():
        if owner != before["owners"].get(rid):
            lines.append(f"{world.regions[rid].name} changed hands: now held by {world.factions[owner].name}.")
    for fid, leader in after["leaders"].items():
        if leader != before["leaders"].get(fid):
            lines.append(f"{world.factions[fid].name} has a new leader: {_label(world, leader)}.")
    for gid, value in after["goddess"].items():
        delta = value - before["goddess"].get(gid, 0.0)
        if abs(delta) >= 1:
            lines.append(f"{world.goddesses[gid].name}: power {'+' if delta > 0 else ''}{delta:.0f} "
                         f"(now {value:.0f})")
    for rid, count in after["people"].items():
        delta = count - before["people"].get(rid, 0)
        if delta:
            lines.append(f"{world.regions[rid].name}: {'+' if delta > 0 else ''}{delta} people "
                         f"(now {count})")
    fallen = after["fallen"] - before["fallen"]
    if fallen:
        lines.append(f"{fallen} {'person has' if fallen == 1 else 'people have'} fallen.")
    for key, value in after["stock"].items():
        delta = value - before["stock"].get(key, 0.0)
        if abs(delta) >= 5:
            lines.append(f"Realm {key}: {'+' if delta > 0 else ''}{delta:.0f} (now {value:.0f})")
    for kind, value in after["gear"].items():
        delta = value - before["gear"].get(kind, 0)
        if delta:
            lines.append(f"Realm {kind}s: {'+' if delta > 0 else ''}{delta} (now {value})")
    return lines


def _event_rows(world, events: list[Event]) -> list[dict]:
    return [
        {"cycle": e.cycle, "kind": e.kind, "category": category(e.kind), "actor": e.actor or "",
         "text": e.text, "who": _label(world, e.actor) if e.actor else "", "action": e.action or ""}
        for e in events if e.kind != "invariant"
    ]


def overview(world) -> dict:
    """The numbers the Overview shows: people, realm score, factions, goddesses, and the fallen."""
    return {
        "cycle": world.cycle,
        "people": len(world.npcs),
        "realm_score": round(world.pressure.score, 1),
        "fallen": len(world.dead),
        "factions": [{"id": f.id, "name": f.name, "power": round(world.faction_power(f.id), 1),
                      "treasury": round(f.treasury, 1)} for f in world.factions.values()],
        "goddesses": [{"id": g.id, "name": g.name, "power": round(g.power, 1)} for g in world.goddesses.values()],
        "map": _map(world),
    }


def _map(world) -> str:
    from .report import map_svg
    return map_svg(world)


def progress() -> dict:
    return {**_progress, "log": list(_progress["log"]), "paused": _state["paused"], "prompts": pending_prompts(), "mode": _state["mode"]}


MODES = ("adventure", "world")


class WorldWaits(ValueError):
    """Time was asked to pass by the clock's own hand while the world waits for the player (adventure mode)."""


def mode() -> str:
    """"adventure": the world waits for the player, and time moves only when they choose something timed (skip) or Wait. "world": the
    designer's and the scripts' mode, where advance() runs beats on request, as it always did (docs/TOWN_AND_TIME.md, T3c)."""
    return _state["mode"]


def set_mode(new_mode: str) -> dict:
    """Switch between the modes. Switching to adventure seats every character in play; either way no one is left looking idle."""
    if new_mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    _state["mode"] = new_mode
    _state["seated"] = set(_state["characters"]) if new_mode == "adventure" else set()
    for player_id in _state["characters"]:
        _touch(player_id)
    return {"mode": new_mode}


def leave_seat(player_id: str) -> None:
    """The player has gone (a dropped connection, a closed page): their character is no longer an active seat, so the idle rule applies to it."""
    _state["seated"].discard(player_id)
    seat = _seat_of(player_id)
    if seat is not None:
        seat.close()  # a fight or room that waits on them is answered for them, so the beat that runs it ends


def _seat_player(player_id: str) -> None:
    seat = _seat_of(player_id)
    if seat is not None and seat.closed:
        seat.reopen()
    if _state["mode"] == "adventure":
        _state["seated"].add(player_id)


def set_paused(paused: bool) -> None:
    """Pause or resume the clock. A paused session refuses cycles that are not asked for by hand."""
    _state["paused"] = bool(paused)


class WaitingForPlayer(Exception):
    """A cycle can't start until these prompts are answered."""

    def __init__(self, prompts: list[dict]):
        super().__init__("waiting for a choice")
        self.prompts = prompts


def ask(player_id: str, prompt_id: str, label: str, options: list[str]) -> None:
    """Ask a player to choose before the next cycle runs. The cycle waits until every prompt is answered."""
    if not options:
        raise ValueError("a prompt needs at least one option")
    _state["prompts"].setdefault(player_id, [])
    _state["prompts"][player_id] = [p for p in _state["prompts"][player_id] if p["id"] != prompt_id]
    _state["prompts"][player_id].append({"id": prompt_id, "label": label, "options": list(options)})


def _sync_pick_prompts() -> None:
    """Every pending pick a controlled character is offered becomes a prompt, once, before the cycle runs."""
    world = _state["world"]
    if world is None:
        return
    for player_id, person_id in _state["characters"].items():
        person = world.npcs.get(person_id)
        if person is None:
            continue
        open_ids = {p["id"] for p in _state["prompts"].get(player_id, [])}
        answered = {a["id"] for a in _state["picks"].get(player_id, [])}  # answered, applied by the next cycle
        for pick in person.pending_picks:
            if pick["id"] in open_ids or pick["id"] in answered:
                continue
            options = [o["id"] if isinstance(o, dict) else str(o) for o in pick["options"]]
            ask(player_id, pick["id"], pick["label"], options)
            _state["prompts"][player_id][-1]["kind"] = "pick"
            _state["prompts"][player_id][-1]["choices"] = _pick_choices(pick, _state["content"])


def _pick_choices(pick: dict, content) -> list[dict]:
    """What the page shows for each option of a pick: its name and what it does (a spell's or a skill's description), so a choice is made on more than an id."""
    table = content.spells if pick["kind"] == "spell" else content.skills
    out = []
    for o in pick["options"]:
        oid = o["id"] if isinstance(o, dict) else str(o)
        spec = table.get(oid) or {}
        out.append({"id": oid, "label": (o.get("label") if isinstance(o, dict) else None) or spec.get("label") or oid, "note": spec.get("description", "")})
    return out


def _falls_waiting() -> list[dict]:
    """A character who has fallen holds the world as a pick does (fall.py): their player answers first. Shaped as prompts, but not in the page's list of them."""
    world = _state["world"]
    if world is None:
        return []
    owners = {person_id: player_id for player_id, person_id in _state["characters"].items()}
    return [{"player": owners.get(p.id, p.controlled_by), "id": "fall", "kind": "fall", "label": "Your character has fallen", "options": ["continue", "fade"]}
            for p in fall.pending(world)]


def pending_prompts() -> list[dict]:
    return [{"player": pid, **p} for pid, items in _state["prompts"].items() for p in items]


def answer(player_id: str, prompt_id: str, option: str) -> dict:
    """Record a player's choice. It is kept with the cycle it was given for."""
    items = _state["prompts"].get(player_id, [])
    prompt = next((p for p in items if p["id"] == prompt_id), None)
    if prompt is None:
        raise ValueError(f"no open prompt {prompt_id!r} for {player_id!r}")
    if option not in prompt["options"]:
        raise ValueError(f"{option!r} is not one of the options")
    items.remove(prompt)
    world = _state["world"]
    if prompt.get("kind") == "pick":  # a pick is learnt now, between two beats, through cycle.apply_instant (and logged with the counter transactions)
        _answer_pick(player_id, prompt_id, option)
    record = {"cycle": (world.cycle + 1) if world else 0, "player": player_id, "prompt": prompt_id, "option": option}
    _state["answers"].append(record)
    return record


def _answer_pick(player_id: str, prompt_id: str, option: str) -> list:
    """Learn the skill or spell a player picked, at once: the same code a beat runs for a pick (skills.apply_pick), at the beat the world stands at,
    in the log of instants so a replay learns it at the same point. A refusal (they no longer qualify) is a logged failed event and the pick stays
    pending, so it is offered again at the next advance. Returns the events it made."""
    from . import inputlog
    from .cycle import Intent, apply_instant
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        return []
    intent = Intent(actor_id=person_id, kind="pick", timestamp=0.5, source="player", player_id=player_id,
                    payload={"choices": {"pick": {"id": prompt_id, "choice": option}}})
    with _held():
        seq = inputlog.record_instant(world, intent)
        made = apply_instant(world, content, intent, seq)
        rows = _event_rows(world, made)
        if _state["history"]:
            _state["history"][-1]["events"].extend(rows)
        _keep_story(world, rows)
    return made


def create_character(player_id: str, spec: dict, starting_only: bool = False) -> dict:
    """Make the player's character in the current world, in the capital (or the first region if there is none). With `starting_only` (the play page's
    create route) the class must be one a new player may begin as (creation.starting_classes); the studio's god view and the tests may make any."""
    from . import creation, monster_player
    world, content = current()
    if world is None:
        raise ValueError("start a session first")
    if spec.get("classes"):
        from .roster import canonical_class
        spec = {**spec, "classes": [canonical_class(c, content) for c in spec["classes"]]}   # an old class id still finds its class (the T5 alias table)
    monster = str(spec.get("monster") or "")   # a monster's spec names the line it begins as (monster_player.starting_lines) and no class
    if monster:
        spec = {**spec, "line": monster}
    elif starting_only and not set(spec.get("classes") or []) <= set(creation.starting_classes(content)):
        raise ValueError("a new character begins as one of: " + ", ".join(creation.starting_classes(content)))
    if player_id in _state["characters"] and _state["characters"][player_id] in world.npcs:
        raise ValueError("this player already has a character")
    spec = {"level": creation.START_LEVEL, **spec}  # level 1: power is the death threshold itself, which is not below it (succession.doomed)
    region = "capital" if "capital" in world.regions else sorted(world.regions)[0]
    person_id = creation.next_character_id(world, player_id)  # never an id a dead or scattered person holds
    # A character made with no gear named starts in the basic kit of their class, as every new adventurer does
    # (make_into only wears what the spec names, so without this a created character had nothing to wear or to commission against).
    if monster:   # a monster wears nothing and carries no purse: its body is what it has
        person, report = monster_player.make_monster(world, content, spec, person_id, region, player_id)
        from . import depths
        depths.begin(world, content, person)   # and it wakes in the rest area of the F floor of the Depths, not in the capital (the world sees nothing of it)
    else:
        if not spec.get("gear") and spec.get("classes") and spec["classes"][-1] in content.classes:
            spec["gear"] = creation.starting_kit(content, spec["classes"][-1])  # the class they end creation in, which is what they wear it as
        person, report = creation.make_into(world, content, spec, person_id=person_id, region=region, player_id=player_id)
    _state["characters"][player_id] = person.id
    if world.sites:  # everyone not yet placed gets a place now (the same pass that places anyone the actions just made), so a new character's guild roster is not empty until the first tick
        locations.settle(world, content, acted={})
        if not monster:   # the door of the Proving Halls is made with the first adventurer a player plays (a world with no player has none: halls.py)
            from . import halls
            halls.ensure_entrance(world, content, person)
    purse = content.config["economy"]["starting_coin"]  # the same start every CPU human gets, recorded in the ledger
    if person.wealth < purse and not monster:
        world.coin_minted += purse - person.wealth
        person.wealth = purse
    from .seat import Seat
    world.settings.setdefault("seats", {}).setdefault(player_id, Seat(patience=SEAT_PATIENCE))  # where this player's combat turns wait
    _seat_player(player_id)
    said = [] if monster else [t for t in (story.say_once(person, line, world.cycle, content) for line in ("begin", "midnight")) if t]  # the first-hour lines (empty until written)
    made = {"id": person.id, "name": person.name, "cls": person.cls, "region": person.region, "report": report, "first_hour": said}
    if monster:
        made["species"] = monster_player.summary(content, person)
    return made


class FallWaiting(ValueError):
    """The character has fallen and their player has not chosen yet (fall.py): nothing else can be done until they have."""


def _no_fall_waiting(player_id: str) -> None:
    world = _state["world"]
    person = world.npcs.get(_state["characters"].get(player_id, "")) if world is not None else None
    if person is not None and person.fall:
        raise FallWaiting("your character has fallen: choose whether to continue your legend or fade into history first")


def _unless_fallen(func):
    """A choice the player makes for their character is refused while the character's fall waits on them (fall.py): they answer it first."""
    import functools

    @functools.wraps(func)
    def guarded(player_id, *args, **kwargs):
        _no_fall_waiting(player_id)
        return func(player_id, *args, **kwargs)
    return guarded


@_unless_fallen
def queue_action(player_id: str, action_id: str, target_id) -> dict:
    """Choose the character's action for the next cycle. The choice is checked against the menu now, and it is
    applied when that cycle runs. Choosing again before then replaces it."""
    from .agents import player_menu
    from .cycle import Intent
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    _outside(world, person)
    entry = next((e for e in player_menu(world, content, person, adventure=_state["mode"] == "adventure")
                  if e["action"] == action_id and e["target"] == target_id), None)
    if entry is None:
        raise ValueError("that is not on the menu")
    if not entry["eligible"]:
        raise ValueError(entry["reason"] or "that cannot be done now")
    _touch(player_id)
    pending = _state["moves"].get(player_id)
    if pending is not None and pending.kind in ("sleep", "wake"):  # a new choice replaces a bed time that was never run: a person does one thing
        del _state["moves"][player_id]
    _state["queued"][player_id] = Intent(actor_id=person_id, kind="action", action_id=action_id,
                                         target_id=target_id, timestamp=0.5, source="player", player_id=player_id)
    return {"queued": action_id, "target": target_id}


def _outside(world, person) -> None:
    """A character inside a dungeon is away from the world (instance.py): nothing from outside is chosen for them until they come out."""
    if instance.inside(world, person.id):
        raise ValueError("you are inside a dungeon: you can choose again when you come out")


@_unless_fallen
def interact(player_id: str, action_id: str, target_id, choices: dict | None = None) -> dict:
    """A counter transaction (commission, collect, buy, sell: an action whose `time` is instant) happens now. No beat passes and nothing else
    in the world moves: the action resolves at the beat the world stands at, is logged under it with its place in the order (inputlog),
    and its events come back at once. `choices` are the town choices a commission carries (piece, option, essence), as for a queued action.

    Refused, with the reason, if it is not on the menu, is not instant (queue it instead), is not eligible, or the character is busy: on a
    shift, asleep, on a trip, logged off or standing in. Returns {"events": [rows], "beat": int, "seq": int}."""
    from . import inputlog
    from .agents import player_menu
    from .cycle import Intent, apply_instant
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    _outside(world, person)
    if person.held or person.stand_in:
        raise ValueError("a character who is logged off or standing in cannot do that")
    if person.shift or person.trip or person.asleep_until >= 0:
        raise ValueError("they are busy")
    if _fighting(player_id):  # the beat that is waiting on them holds the world: say so now rather than after a long wait
        raise ValueError("you are in the middle of a fight or a dungeon run: answer it first")
    entry = next((e for e in player_menu(world, content, person, adventure=_state["mode"] == "adventure") if e["action"] == action_id and e["target"] == target_id), None)
    if entry is None and action_id == "ask_along":   # the Recruit window asks anyone it lists, not only the few the menu lists by closeness (recruit.menu_entry)
        from . import recruit
        entry = recruit.menu_entry(world, content, person, target_id)
    if entry is None:
        raise ValueError("that is not on the menu")
    if entry["time"]["kind"] != "instant":
        raise ValueError("that takes time: choose it as an action instead")
    if not entry["eligible"]:
        raise ValueError(entry["reason"] or "that cannot be done now")
    if (content.actions[action_id].get("effects") or {}).get("trade"):   # a basket at a counter's Trade window: all of it can be done, or none of it is (trade.py)
        from . import trade
        reason = trade.refusal(world, content, person, action_id, target_id, (choices or {}).get("basket"))
        if reason:
            raise ValueError(reason)
    if (content.actions[action_id].get("effects") or {}).get("quest") in ("accept", "abandon", "turn_in"):   # a quest named at the Quest board window: the board's own rules say whether it can be done (quests.py)
        from . import quests
        reason = quests.refusal(world, content, person, content.actions[action_id]["effects"]["quest"], str((choices or {}).get("quest") or ""))
        if reason:
            raise ValueError(reason)
    if (content.actions[action_id].get("effects") or {}).get("system_quest"):   # an answer to a System quest: the System's own rules say whether it can be given (quests.py)
        from . import quests
        reason = quests.system_refusal(world, content, person, content.actions[action_id]["effects"]["system_quest"], str((choices or {}).get("quest") or ""))
        if reason:
            raise ValueError(reason)
    if action_id in ("commission_enhance", "commission_enchant") and (choices or {}).get("piece"):   # a piece named at a crafter's window: it must be one the service can work on, with the engine's own requirements (craft.py)
        from . import craft
        reason = craft.refusal(world, content, person, action_id, target_id, choices)
        if reason:
            raise ValueError(reason)
    if action_id == "equip_piece" and (choices or {}).get("slot"):   # the slot the player named must be one the piece fits (a ring or a bracelet: either ring slot)
        from .gear import slot_refusal
        reason = slot_refusal(world, person, world.gear.get(target_id), choices["slot"])
        if reason:
            raise ValueError(reason)
    _touch(player_id)
    intent = Intent(actor_id=person_id, kind="action", action_id=action_id, target_id=target_id, timestamp=0.5, source="player",
                    player_id=player_id, payload={"choices": dict(choices or {})})
    with _held():
        seq = inputlog.record_instant(world, intent)
        made = apply_instant(world, content, intent, seq)
        from . import quests
        made = list(made) + quests.after_action(world, content, person)   # a quest that fails the moment a relic is sold fails now, so its window is there when they look (quests.py, T39)
        rows = _event_rows(world, made)
        if _state["history"]:  # the log the page shows for the last beat gains what the counter did
            _state["history"][-1]["events"].extend(rows)
        _keep_story(world, rows)
    return {"events": rows if knowledge.god() else knowledge.players_story(rows, person), "beat": world.cycle, "seq": seq}


def _keep_story(world, rows: list) -> None:
    """Write what this beat (or counter transaction) said of each player's character to their kept log (story.py). Only controlled characters
    carry one, and nothing in the simulation reads it."""
    if not rows:
        return
    for person_id in _state["characters"].values():
        person = world.npcs.get(person_id)
        if person is not None:
            story.remember(person, rows, current()[1])


def log_view(player_id: str, params: dict) -> dict:
    """The Log window: the character's kept story by day, newest first (story.view). params: before, kind, q, limit."""
    world, content = current()
    person_id = _state["characters"].get(player_id)
    fallen = world is not None and person_id in world.dead and person_id not in world.npcs
    if world is None or (person_id not in world.npcs and not fallen):
        raise ValueError("this player has no character in play")
    def _int(name, default):
        try:
            return int(params[name]) if params.get(name) not in (None, "") else default
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be a whole number")
    out = story.view(world, content, world.dead[person_id] if fallen else world.npcs[person_id], before=_int("before", None),
                     kind=str(params.get("kind") or ""), q=str(params.get("q") or ""), limit=_int("limit", story.PAGE))
    if fallen:  # a fallen character's log is still theirs to read, with how it ended
        out["fallen"] = fallen_note(world, content, person_id)
    return out


def _last_cycle_for(person_id: str) -> dict:
    """What happened to this character in the last cycle played: their own events, in order."""
    if not _state["history"]:
        return {"cycle": None, "events": []}
    last = _state["history"][-1]
    return {"cycle": last["cycle"],
            "events": [e for e in last["events"] if e.get("actor") == person_id]}


def player_view(player_id: str) -> dict:
    """What a player sees: the character, its menu, and the choice waiting for the next cycle.

    Besides the keys below, "numbers" is the character's own numbers, "equipment" is each piece they wear with its bonus, "pending_levy" is coin they have set up that is not paid yet, and "location" is where they are and what they can do from
    there (None while the world has no places). Their shapes are written out in the docstring of worldgod.playerview, the one
    place the page binds to: hp, mp, xp, level, rank, the six stats, attack, armour, ward, speed, resistances and coin; and the
    time, region, zone, site, place, people here, exits, sleep and wait offers, trip and sleep state."""
    from .agents import player_menu
    from . import depths, halls, monster_player, quests
    world, content = current()
    if world is None:
        return {"started": False}
    person_id = _state["characters"].get(player_id)
    if person_id is None:
        return {"started": True, "character": None, "fallen": False}
    if person_id not in world.npcs:
        fell = person_id in world.dead
        return {"started": True, "character": None, "fallen": fell, "fallen_note": fallen_note(world, content, person_id) if fell else None,
                "goal": {"id": "create", "text": "Your character has fallen. Make a new one", "step": {"kind": "create", "label": "Make a new character"}} if fell else None}
    person = world.npcs[person_id]
    queued = _state["queued"].get(player_id)
    menu = player_menu(world, content, person, adventure=_state["mode"] == "adventure") + (sleeping.menu_rows(world, content, person, world.cycle) if locations.active(world, content) else [])
    here = world.places.get(person.place)
    kind = here.kind if here is not None else ("home" if "/home:" in (person.place or "") else "")
    for entry in menu:   # what each entry is to this room: its own service, a job here, or general (placemap.slot_of)
        entry["slot"] = placemap.slot_of(content, entry, kind)
    view = {
        "started": True, "fallen": False, "cycle": world.cycle, "time": _time_block(world), "mode": _state["mode"],
        "character": {"id": person.id, "name": person.name, "cls": person.cls, "level": person.level,
                      "region": person.region, "region_name": world.regions[person.region].name if person.region in world.regions else person.region,
                      "power": round(person.power, 1), "wealth": round(person.wealth, 1),
                      **({"kind": "monster", "species": monster_player.summary(content, person)} if monster_player.is_monster(person) else {"kind": "human"})},
        "numbers": playerview.numbers(world, content, person),
        "equipment": playerview.equipment(world, content, person),
        "pending_levy": playerview.pending_levy(world, content, person),
        "location": playerview.location(world, content, person, world.cycle) if world.sites else None,
        "menu": menu,
        "offers": offers.view(world, content, person),
        "goal": _goal_of(world, content, person, player_id),
        "queued": {"action": queued.action_id, "target": queued.target_id} if queued else None,
        "prompts": [p for p in pending_prompts() if p["player"] == player_id],
        "last_cycle": _last_cycle_for(person.id),
        "entering": (_state["enters"].get(player_id).payload if _state["enters"].get(player_id) else None),
        "fall": fall.view(world, content, person),   # a fall waiting on the player's choice: the fall screen's whole content (fall.py); the world is still until they answer
        "system_quest": quests.notice(world, content, person),   # the System quest waiting for an answer (an offer, or a mandatory one to acknowledge), with how many wait behind it; None when none (quests.py)
        "level_up": levelup.record(world, content, person.id),   # new levels the player has not seen yet: the Level Up screen's whole content (levelup.py)
        "instance": _instance_view(world, person.id),   # inside a dungeon: {"dungeon", "label", "room", "rooms"}; the world's clock does not run for them meanwhile
        "depths": depths.view(world, content, person),   # a player's monster of the Depths: the floor, its warden, the rest area's choices (depths.py); None for anyone else
        "halls": halls.view(world, content, person),   # a player's adventurer: the Proving Halls' floors, the door, the climb in hand and its rest area (halls.py); None for anyone else
        "clock": {"beats_per_day": schedule.day_beats(content), "minutes_per_beat": 24 * 60 / schedule.day_beats(content),
                  "custom_max_beats": (content.config.get("wait") or {}).get("custom_max_beats", 480)},   # the page's clock is worked out from these, never hard-coded
    }
    if knowledge.god():  # the god's view (studio --god): what the simulation holds about the world and this character, which they do not know
        view["god"] = {"seed": _state["seed"], "scenario": _state["scenario"], "archetype": person.archetype,
                       "drives": content.archetypes[person.archetype]["drives"], "overview": {k: v for k, v in overview(world).items() if k != "map"}}
    return view


def _instance_view(world, person_id: str) -> dict | None:
    """instance.view with the dungeon's name added ("Sunken Crypt"), for the header: while the party is inside it says so, and never shows a beat."""
    inside = instance.view(world, person_id)
    if inside is not None and str(inside["dungeon"]).startswith("halls-"):   # a floor of the Proving Halls, or a fight in them: not a dungeon of the world
        parts = str(inside["dungeon"]).split("-")
        inside["label"] = "a fight in the Halls" if parts[1] == "fight" else f"floor {int(parts[2]) + 1} of the Proving Halls"
        return inside
    if inside is not None and str(inside["dungeon"]).startswith("trial-"):   # a goddess's trial (trials.py): not a dungeon of the world
        inside["label"] = "her trial"
        return inside
    if inside is not None and str(inside["dungeon"]).startswith("depths-"):   # a floor of the Depths, or a warden's hall: not a dungeon of the world
        rank = str(inside["dungeon"]).split("-")[1]
        inside["label"] = f"the {rank} warden's hall" if str(inside["dungeon"]).endswith("-warden") else f"the {rank} floor"
        return inside
    if inside is not None:
        dungeon = world.dungeons.get(inside["dungeon"])
        site = world.sites.get(f"dungeon:{dungeon.id}") if dungeon is not None else None
        inside["label"] = site.name if site is not None else title_case(dungeon.theme) if dungeon is not None else "a dungeon"   # the name the board and the window use ("Spider Hollows"), not its kind
    return inside


def fallen_note(world, content, person_id: str) -> dict:
    """What a player is told when their character has fallen: {"name", "cls", "level", "where", "when", "cause", "carried": {"coin"}, "summary"}, read from
    the grave (world.graves) and the person kept in world.dead. Reads only."""
    person = world.dead.get(person_id)
    grave = world.graves.get(person_id) or {}
    if person is None:
        return {}
    from .locations import zone_names
    site = world.sites.get(grave.get("site") or "")
    zone = (zone_names(world) if world.sites else {}).get(grave.get("zone"), "")
    region = world.regions.get(grave.get("region") or person.region)
    where = site.name if site is not None else zone or (region.name if region is not None else "")
    cause = grave.get("cause") or person.cause_of_harm or ""
    cycle = grave.get("cycle", world.death_cycle.get(person_id, world.cycle))
    when = schedule.calendar_at(cycle, content).label
    return {"name": person.name, "cls": playerview.species_of(content, person) or person.cls, "level": person.level, "where": where, "when": when, "cause": cause,
            "carried": {"coin": round(grave.get("wealth", person.wealth), 1)},
            "summary": f"{person.name} fell{' in ' + where if where else ''}" + (f", {cause}" if cause else "") + f". {when}."}


def _goal_of(world, content, person, player_id: str):
    """The goal line: the first of the journal's goals ({"id", "text", "step"}), or None while the character is busy (the page says what they are doing)."""
    from . import journal
    if not world.sites:
        return None
    found = journal.goals(world, content, person, dungeon_options(player_id), offers.view(world, content, person))
    return found[0] if found else None


def journal_view(player_id: str) -> dict:
    """The journal window (journal.py): the goal and the next goals, what they have heard, the orders with a crafter. Reads only."""
    from . import journal
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is not None and person_id in world.dead and person_id not in world.npcs:  # fallen: the journal is what they were told, and how it ended
        note = fallen_note(world, content, person_id)
        goal = {"id": "create", "text": "Your character has fallen. Make a new one", "step": {"kind": "create", "label": "Make a new character"}}
        dead = world.dead[person_id]
        return {"goal": goal, "goals": [goal], "heard": [{"kind": "news", "text": line} for line in reversed(dead.news_heard or [])][:30], "orders": [],
                "fallen": note, "empty": {"heard": "Nothing was heard.", "orders": "No orders."}}
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    return journal.view(world, content, person, dungeon_options(player_id), offers.view(world, content, person))


# The G7 windows' engine views (docs/MENUS_G7.md): name -> a function (player_id, params) -> dict. One route serves them all
# (GET /api/player/<name>?player=p1&...), so the page binds to one shape per window. Each one reads and writes nothing.
MENU_VIEWS: dict = {}


def menu_view(name: str, player_id: str, params: dict | None = None) -> dict:
    if name not in MENU_VIEWS:
        raise KeyError(name)
    return MENU_VIEWS[name](player_id, params or {})


def _viewer(player_id: str):
    """(world, content, person) for a window that reads the character; ValueError, with the page's wording, when there is none."""
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    return world, content, world.npcs[person_id]


def _count(params: dict, name: str, default: int) -> int:
    try:
        return int(params[name]) if params.get(name) not in (None, "") else default
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a whole number")


def pack_view(player_id: str, params: dict) -> dict:
    """The Pack window (pack.py): what is carried, grouped, with the step to sell or use each. params: group, q, sort, limit."""
    from . import pack
    world, content, person = _viewer(player_id)
    return pack.view(world, content, person, group=str(params.get("group") or ""), q=str(params.get("q") or ""),
                     sort=str(params.get("sort") or "value"), limit=_count(params, "limit", pack.PAGE))


def party_view(player_id: str, params: dict) -> dict:
    """The Party window (people.py): who follows, who could be asked along from here, with the step for each."""
    from . import people
    world, content, person = _viewer(player_id)
    return people.party_view(world, content, person)


def monster_pack_view(player_id: str, params: dict) -> dict:
    """The Pack window of a monster (monster_pack.py): its pack, each member in full."""
    from . import monster_player, monster_pack as pack
    world, content, person = _viewer(player_id)
    if not monster_player.is_monster(person):
        raise ValueError("only a monster keeps a pack")
    return pack.view(world, content, person)


@_unless_fallen
def monster_pack_action(player_id: str, do: str, member: str, name: str = "") -> dict:
    """Let a member of the monster's pack go ("release"), or rename one ("rename"). It happens now, between two beats, and is logged with the counter transactions so a replay does the same at the
    same beat. Returns {"pack": the window, "events", "beat", "seq"}; ValueError, with the reason, if it is refused."""
    from . import inputlog, monster_pack as pack
    from .cycle import Intent, apply_instant
    world, content, person = _viewer(player_id)
    payload = {"do": str(do), "member": str(member), **({"name": str(name)} if do == "rename" else {})}
    why = pack.problem(world, content, person, payload)
    if not why and do == "rename":
        why = pack.rename_problem(content, person, str(member), str(name))
    if why:
        raise ValueError(why)
    _touch(player_id)
    intent = Intent(actor_id=person.id, kind="pack", timestamp=0.5, source="player", player_id=player_id, payload=payload)
    with _held():
        seq = inputlog.record_instant(world, intent)
        made = apply_instant(world, content, intent, seq)
        rows = _event_rows(world, made)
        if _state["history"]:
            _state["history"][-1]["events"].extend(rows)
        _keep_story(world, rows)
    return {"pack": pack.view(world, content, person), "events": rows if knowledge.god() else knowledge.players_story(rows, person), "beat": world.cycle, "seq": seq}


def admin_relics() -> list[dict]:
    """Admin (read-only): every blessed weapon of the content (gear.yaml relics) for the World mode panel's list: {id, name, type, goddess, in_world}, by name. `in_world` is whether a piece
    of it already exists (there is only one of each, so giving it again is refused). ValueError when no world is running."""
    from . import quests
    from .gear import relics
    world, content = current()
    if world is None:
        raise ValueError("no world is running")
    made = {getattr(g, "relic", "") for g in world.gear.values()}
    categories = world.content.config["gear"]["categories"]
    rows = []
    for rid, spec in relics(world.content).items():
        kind = spec.get("type", "")
        rows.append({"id": rid, "name": spec.get("name") or rid, "type": (categories.get(kind) or {}).get("label") or kind.replace("_", " ").capitalize(),
                     "goddess": quests._goddess_name(world, spec.get("goddess", "")), "in_world": rid in made})
    return sorted(rows, key=lambda r: r["name"])


def admin_give_relic(player_id: str, relic: str) -> dict:
    """Admin: put a blessed weapon (gear.yaml relics) in the character's pack, for testing before the angel line drops it. It happens now, between two beats, and is
    logged with the counter transactions so a replay does the same at the same beat. Returns {"item": its id, "events", "beat", "seq"}; ValueError if it cannot (an
    unknown relic, or one already in the world: there is only one of each)."""
    from . import inputlog
    from .cycle import Intent, apply_instant
    from .gear import relics
    world, content, person = _viewer(player_id)
    have = relics(world.content)
    if relic not in have:
        raise ValueError(f"no relic called {relic!r} (there are: {', '.join(sorted(have)) or 'none'})")
    held = next((g for g in world.gear.values() if getattr(g, "relic", "") == relic), None)
    if held is not None:
        raise ValueError(f"{have[relic]['name']} is already in the world")
    intent = Intent(actor_id=person.id, kind="relic", timestamp=0.5, source="player", player_id=player_id, payload={"relic": relic})
    with _held():
        seq = inputlog.record_instant(world, intent)
        made = apply_instant(world, world.content, intent, seq)
        rows = _event_rows(world, made)
        if _state["history"]:
            _state["history"][-1]["events"].extend(rows)
        _keep_story(world, rows)
    item = next(g for g in world.gear.values() if getattr(g, "relic", "") == relic)
    return {"item": item.id, "events": rows, "beat": world.cycle, "seq": seq}


def people_view(player_id: str, params: dict) -> dict:
    """The People book (people.py): everyone met, with where they were last seen. params: q, where (here|party|elsewhere), limit."""
    from . import people
    world, content, person = _viewer(player_id)
    return people.people_view(world, content, person, q=str(params.get("q") or ""), where=str(params.get("where") or ""),
                              limit=_count(params, "limit", people.PAGE))


def rest_view(player_id: str, params: dict) -> dict:
    """The Rest window (rest.py): every way to recover, from the player's own menu, with what each gives and what is missing."""
    from .agents import player_menu
    from . import rest
    world, content, person = _viewer(player_id)
    menu = player_menu(world, content, person, adventure=_state["mode"] == "adventure")
    if locations.active(world, content):
        menu += sleeping.menu_rows(world, content, person, world.cycle)
    return rest.view(world, content, person, menu)


def help_view(player_id: str, params: dict) -> dict:
    """The Help window (help.py): the glossary, keys and guides, searchable. params: q, term. It needs no character, only the content."""
    from . import help as helpwords
    world, content = current()
    if world is None:
        raise ValueError("no world is running")
    return helpwords.view(content, q=str(params.get("q") or ""), term=str(params.get("term") or ""))


def news_policy(content) -> dict:
    """The trim policy that keeps what the news reads: lore.news looks `knowledge.news.window_days` back, so the events are kept that long (and a
    beat more), not the 240 beats retention keeps by default. Fast-forward used the default, and so lost the minor rumours older than a day."""
    slow = content.config["time"]["clocks"]["slow_every"]
    return {"events_beats": content.config["knowledge"]["news"]["window_days"] * slow + 1}


LIVE_TRIM = True   # adventure play drops the logs nothing reads again once a day (_daily_trim); a test switches it off to compare


def _daily_trim(world, content) -> None:
    """At the day boundary (the slow tick) of an adventure-mode skip, trim the world's logs to the windows retention.py keeps. The ledger, the
    snapshots and the series are only read by reports; the decisions are read through the goddess check's own window; the events are the one the
    simulation reads further back, because lore.news looks `knowledge.news.window_days` back, so they are kept that long (and a beat more), not
    the 240 a fast-forward keeps. It runs between beats, after the skip has finished with the beat's events (they are read by position), and
    never in World mode, whose designer wants the logs. Without it a world grew about 200 MB a day (docs/MENUS_G7.md, the save numbers)."""
    slow = content.config["time"]["clocks"]["slow_every"]
    if not LIVE_TRIM or _state["mode"] != "adventure" or world.cycle % slow:
        return
    with _held():
        retention.trim(world, news_policy(content))
        _state["trimmed"] = True


AUTOSAVE = False   # the studio switches it on: a script or a test never writes into the player's saves folder


def _host_only(player_id: str) -> None:
    """With two players seated only the host (the first player) may save or load: a load rewinds everyone."""
    world = _state["world"]
    if world is not None and len(world.settings.get("seats") or {}) > 1 and player_id != DEFAULT_PLAYER:
        raise ValueError("Only the host can save or load while two players are in the world.")


def _autosave(player_id: str, reason: str) -> None:
    """Write the next autosave slot (slots.py) at a moment worth coming back to: before a dungeon, at bedtime. Never raises and never waits long: a
    save that fails says so in the Save and load window (`autosave.problem`) and the game goes on."""
    if not AUTOSAVE:
        return
    from . import slots
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        return
    try:
        with _held():
            slot = slots.next_auto()
            meta = slots.write(world, content, slot, world.npcs[person_id], reason)
        _state["autosave"] = {"slot": slot, "reason": reason, "saved_at": meta["saved_at"], "problem": None}
    except Exception as error:  # a full disk, a busy world: the player is told, the choice they made still goes ahead
        _state["autosave"] = {"slot": None, "reason": reason, "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                              "problem": f"The autosave {reason} did not work: {error}"}


def saves_view(player_id: str, params: dict) -> dict:
    """The Save and load window (slots.py): the three manual slots and the two autosaves as cards, whether this player may use them, and the last
    autosave. It needs no character: a player with none may still load."""
    from . import slots
    world, _content = current()
    out = slots.listing()
    why = ""
    try:
        _host_only(player_id)
        person_id = _state["characters"].get(player_id)
        if world is None or person_id not in world.npcs:
            why = "You have no character in play to save."
        elif _fighting(player_id):
            why = "A fight or a dungeon room is waiting on you: answer it first."
    except ValueError as error:
        why = str(error)
    load_why = ""
    try:
        _host_only(player_id)
    except ValueError as error:
        load_why = str(error)
    out.update({"can_save": not why, "why_not_save": why, "can_load": not load_why, "why_not_load": load_why, "warning": slots.WARNING,
                "autosave": {**{"slot": None, "reason": "", "saved_at": None, "problem": None}, **(_state.get("autosave") or {}),
                             "when": ["before you go into a dungeon", "when you go to bed"], "on": AUTOSAVE},
                "empty": "No saves yet. Save into a slot, or play on: the game saves for you before a dungeon and at bedtime."
                if all(c["empty"] for c in out["slots"] + out["auto"]) else ""})
    return out


def save_slot(player_id: str, slot: str) -> dict:
    """Save the world into a manual slot. Returns the slot's card."""
    from . import slots
    if slot not in slots.MANUAL:
        raise ValueError("Choose one of the three slots. The autosaves are written by the game." if slots.valid(slot) else "That is not a save slot.")
    world, content, person = _viewer(player_id)
    _host_only(player_id)
    if _fighting(player_id):
        raise ValueError("A fight or a dungeon room is waiting on you: answer it first.")
    with _held():
        slots.write(world, content, slot, person, "saved by you")
    return {"card": slots.card(slot)}


def load_slot(player_id: str, slot: str, confirm: bool = False) -> dict:
    """Replace the world with a save. Nothing is touched until the file has been read whole: a damaged save leaves the world as it was. It must
    be confirmed (the window asks first) because everything since the save is lost, for every player. The loader is seated; the others
    take their seats when they next act."""
    from . import saves, slots
    from .seat import Seat
    if not slots.valid(slot):
        raise ValueError("That is not a save slot.")
    _host_only(player_id)
    card = slots.card(slot)
    if card["empty"]:
        raise ValueError("That slot is empty.")
    if not card.get("ok", False):
        raise ValueError(card.get("problem") or "That save cannot be loaded.")
    if not confirm:
        raise ValueError(card["warning"])
    loaded = saves.load(slot, current()[1])  # may raise ValueError with the reason: the world in play is still untouched
    world = loaded.world
    with _held():
        _close_seats(_state.get("world"))
        characters = {n.controlled_by: n.id for n in sorted(world.npcs.values(), key=lambda n: n.id) if n.controlled_by}
        _state.update(world=world, content=world.content, seed=world.seed, history=[], characters=characters, queued={}, prompts={}, answers=[],
                      picks={}, enters={}, moves={}, trimmed=False, last_input={}, paused=False,
                      seated=set(characters) if _state["mode"] == "adventure" else set())
        for pid in characters:
            world.settings.setdefault("seats", {}).setdefault(pid, Seat(patience=SEAT_PATIENCE))
        _touch(player_id)
    return {"loaded": slot, "beat": world.cycle, "when": schedule.calendar_at(world.cycle, world.content).label, "migrated_from": loaded.migrated_from,
            "same_build": loaded.same_build, "has_character": player_id in characters}


def _fighting(player_id: str) -> bool:
    """True while a fight turn or a dungeon room waits on this player: the beat that asked holds the world until they answer."""
    seat = _seat_of(player_id)
    return seat is not None and seat.waiting_for is not None


def equipment_view(player_id: str, params: dict) -> dict:
    """The Equipment window (equipment.py): every slot with what is worn and what could replace it, the stowed pieces and those with a crafter."""
    from . import equipment
    world, content, person = _viewer(player_id)
    return equipment.view(world, content, person, fighting=_fighting(player_id))


def _seat_of(player_id: str):
    world = _state["world"]
    if world is None:
        return None
    return world.settings.get("seats", {}).get(player_id)


def _with_foe_lore(player_id: str, view: dict) -> dict:
    """A foe the character has fought before (or read of) carries what they know of it: `lore` {"look", "notes"} on its row in `fighters`."""
    world, _content = current()
    person = world.npcs.get(_state["characters"].get(player_id)) if world is not None else None
    if person is None or not person.bestiary or not view.get("fighters"):
        return view
    rows = []
    for f in view["fighters"]:
        entry = person.bestiary.get(f.get("name", "")) if f.get("side") != next((g["side"] for g in view["fighters"] if g["key"] == view.get("actor")), "party") else None
        rows.append({**f, "lore": {"look": entry["look"], "notes": list(entry.get("notes", []))}} if entry else f)
    return {**view, "fighters": rows}


def lore_view(player_id: str) -> dict:
    """What the character has learned: their bestiary (foes they have fought or read of, in words) and the readable things in their pack. Reads only."""
    from . import lore
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    return lore.lore_view(world, content, world.npcs[person_id])


def combat_view(player_id: str, since: int | None = None, fight: int | None = None) -> dict:
    """Whether a fight is waiting on this player's turn, and what they can choose.

    With `since` (the "seq" of the last event the page has shown, or -1 for none) the answer also carries the fight's structured events after
    it, in order: "events", the "cursor" to send next time, "fight" (which fight they are of) and "events_over" (the fight has ended and
    every event is in). `fight` is the fight number the page's cursor belongs to; if it is not the current one the events start from the
    beginning. The events outlive the turn: they are sent while the fight runs between the player's turns, and after it ends.
    A foe's numbers are not the player's to count: its hit points come as a condition and a bar, as in the turn itself (knowledge.combat_events_for_player)."""
    out = _combat_turn(player_id)
    world_now = _state["world"]
    person_now = _state["characters"].get(player_id)
    out["instance"] = _instance_view(world_now, person_now) if world_now is not None and person_now else None  # inside a dungeon: the page's header says so ("room 2 of 5") while the fights are played
    seat = _seat_of(player_id)
    if since is None or seat is None or seat.events is None:
        return out
    start = since + 1 if fight == seat.fight_no else 0
    events = seat.events[start:]
    world, content = current()
    own = _state["characters"].get(player_id)
    shown = events if knowledge.god() else knowledge.combat_events_for_player(content, events, own)
    last = seat.events[-1] if seat.events else None
    over = bool(last and last["type"] == "end")
    reply = {**out, "events": shown, "cursor": (events[-1]["seq"] if events else (since if fight == seat.fight_no else -1)), "fight": seat.fight_no,
             "events_over": over}
    if over:  # the conclusion, worked out here from the tape (combat.outro_of), so the page adds nothing up
        from . import combat
        reply["outro"] = combat.outro_of(content, seat.events, own, getattr(seat, "live", None))
    return reply


def _combat_turn(player_id: str) -> dict:
    seat = _seat_of(player_id)
    if seat is None or seat.waiting_for is None or seat.view is None:
        return {"waiting": False}
    out = {"waiting": True, **knowledge.combat_for_player(current()[1], seat.view)}  # a foe is a bar and a word, not hit points
    out = _with_foe_lore(player_id, out)
    if knowledge.god() and seat.view.get("fighters"):
        out["god"] = {"fighters": seat.view["fighters"]}
    return out


def combat_act(player_id: str, action: dict, wait: float = 4.0) -> dict:
    """Send the player's answer to whatever is waiting on them: a turn in a fight (a blow on a target in reach, a potion
    for someone in reach, brace, or retreat where the fight allows it), or a dungeon room's question (fight or retreat,
    the camp kit, the chests). Each answer is checked against what the page was offered. An ability is taken only when the
    turn lists it as usable and the target is in its reach: the fight looks an ability up by the id it is given, so an id
    the turn did not offer would fail inside the beat.

    The answer waits (up to `wait` seconds) until the fight comes back to this player with its next question, or the run moves on without
    them, and says what their turn did: {"sent": kind, "events": [{"text", "kind": "fight"}] (the fight's log lines since the answer: their
    own blow and everything that answered it), "combat": combat_view (the next turn or room, or {"waiting": False}), "waiting": bool,
    "fight_over": bool (nothing is waiting on them any more: the fight or the run has ended or the beat has finished)}."""
    seat = _seat_of(player_id)
    if seat is None or seat.waiting_for is None or seat.view is None:
        raise ValueError("it is not your turn")
    view = seat.view
    kind = action.get("kind")
    if view.get("kind") == "room":
        if kind != "room":
            raise ValueError("a dungeon room is asking a question, not a combat turn")
        if action.get("choice") not in view["prompt"].get("options", []):
            raise ValueError(f"{action.get('choice')!r} is not an answer to this room's question")
    else:
        if kind not in ("blow", "ability", "brace", "retreat", "potion", "scroll"):
            raise ValueError(f"{kind!r} is not a choice in combat")
        options = view.get("options", {})
        if kind == "blow" and action.get("target") not in {t["key"] for t in view["targets"]}:
            raise ValueError("that target is not in reach")
        if kind == "retreat" and not options.get("retreat"):
            raise ValueError("there is no way out of this fight for this character")
        if kind == "potion":
            if not options.get("potion"):
                raise ValueError("this character has no potion to drink")
            if action.get("target") not in options.get("potion_targets", []):
                raise ValueError("that person is not in reach of a potion")
        if kind == "scroll":
            scroll = next((a for a in view.get("scrolls", []) if a.get("id") == action.get("scroll")), None)
            if scroll is None:
                raise ValueError("this character has no such scroll")
            if not scroll.get("usable"):
                raise ValueError(f"this character cannot read {scroll.get('label', 'that scroll')} right now")
            if action.get("target") not in scroll.get("targets", []):
                raise ValueError("that target is not in reach of the scroll")
        if kind == "ability":
            ability = next((a for a in view.get("abilities", []) if a.get("id") == action.get("ability")), None)
            if ability is None:
                raise ValueError("that ability is not one this character has in this fight")
            if not ability.get("usable"):
                raise ValueError(f"this character cannot use {ability.get('label', 'that ability')} right now")
            if action.get("target") not in ability.get("targets", []):
                raise ValueError("that target is not in reach of the ability")
    # The answer is in. The page stops offering it now, so a second click is refused rather than answering the next turn.
    log = getattr(seat, "log", None)
    before = len(log) if log is not None else 0
    seat.view = None
    seat.act(dict(action))
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if seat.view is not None and seat.view is not view and seat.waiting_for is not None:
            break  # the fight is back at this player's turn, or the run asks its next question
        if not _progress.get("busy"):
            break  # the beat has finished: nothing more is coming
        time.sleep(0.005)
    new = list(log[before:]) if log is not None else []
    state = combat_view(player_id)
    return {"sent": kind, "events": [{"text": line, "kind": "fight"} for line in new], "combat": state,
            "waiting": state["waiting"], "fight_over": not state["waiting"]}


CASTE_LABELS = {"noble": "Noble", "laborer": "Labor", "combat": "Combat"}


def skill_browse(caste: str | None = None, tier: str | None = None, cls: str | None = None,
                 skill: str | None = None, player_id: str | None = None) -> dict:
    """The skill book, one step at a time: the castes; then a caste's tiers; then a tier's classes; then a class's
    skills (its family's shared spine and its own branch); then one skill's details. With a player (`player_id`) whose character is in play, a skill the
    character holds says so (`held`), and one greyed out by another line says why (`unmet`, G13)."""
    from . import skilltree
    from .content import load_content
    from pathlib import Path
    world, content = current()
    if content is None:
        content = load_content(Path(__file__).resolve().parents[2] / 'content')
    person = world.npcs.get(_state["characters"].get(player_id)) if world is not None and player_id else None

    def mark(node: dict) -> dict:
        if person is None or node["id"] not in person.skills:
            return node
        from .skills import in_tree, tree_line
        return {**node, "held": True, **({} if in_tree(content, person.cls, node["id"]) else {"unmet": tree_line(content, node["id"])})}
    if skill is not None:
        spec = content.skills.get(skill)
        if spec is None:
            raise ValueError(f"there is no skill called {skill}")
        return {"skill": mark(skilltree._node(content, skill, spec))}
    if cls is not None:
        from .roster import canonical_class
        cls = canonical_class(cls, content)
        if cls not in content.classes:
            raise ValueError(f"there is no class called {cls}")
        family = content.classes[cls].get("family", "")
        branch = skilltree.class_branch(content, cls)
        branch = {**branch, "clusters": [{**c, "nodes": [mark(n) for n in c["nodes"]]} for c in branch["clusters"]]}
        return {"class": {"id": cls, "label": branch["label"], "tier": branch["tier"], "family": family,
                          "spine": [mark(n) for n in skilltree.spine(content, family)], "branch": branch}}
    if caste is not None and tier is not None:
        classes = [{"id": cid, "label": title_case(cid), "family": c.get("family", "")}
                   for cid, c in sorted(content.classes.items())
                   if c.get("caste") == caste and c.get("tier", "basic") == tier]
        return {"classes": classes}
    if caste is not None:
        tiers = sorted({c.get("tier", "basic") for c in content.classes.values() if c.get("caste") == caste})
        return {"tiers": tiers}
    castes = sorted({c.get("caste", "") for c in content.classes.values() if c.get("caste")})
    return {"castes": [{"id": c, "label": CASTE_LABELS.get(c, c.title())} for c in castes]}


def run_view(player_id: str) -> dict:
    """The character's last dungeon run, room by room. A run the player entered has the character's id at the start
    of its party id (see dungeon_choices); None if the character has not been into a dungeon."""
    world, _ = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id is None:
        return {"run": None}
    runs = [r for r in world.expeditions if str(r.get("party", "")).startswith(person_id + "-party-") or str(r.get("party", "")).startswith(person_id + "-halls-")]   # (a dungeon the character led, or a floor of the Proving Halls)
    if not runs:
        return {"run": None}
    run = runs[-1]
    return {"run": {"dungeon": run.get("dungeon"), "theme": run.get("theme"), "cycle": run.get("cycle"),
                    "outcome": run.get("outcome"), "members": run.get("members", []),
                    "rooms": run.get("rooms", []), "summary": _run_summary(world, run, person_id)}}


def _run_summary(world, record: dict, person_id: str) -> dict | None:
    """The result card of a run the character led (runsummary.py), or None when the run was refused or the character is gone."""
    from . import runsummary
    person = world.npcs.get(person_id)
    if person is None or record.get("outcome") in ("", "refused", "closed"):
        return None
    return runsummary.summary(world, current()[1], person, record)


def tree_view(player_id: str) -> dict:
    """The skill screen's data for a player's character: the family's spine, the character's class branch, and what
    the character has learned. Empty if the player has no character in play."""
    from . import skilltree, spells as spells_mod
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        return {"tree": None}
    person = world.npcs[person_id]
    from . import monster_player
    if monster_player.is_monster(person):   # a monster's skills are its stages': the Skills window reads them as clusters
        return monster_player.skills_view(world, content, person)
    family = content.classes[person.cls].get("family", "")
    spine = [{**n, **skilltree._state_of(world, content, person, n, set(person.skills), {})}
             for n in skilltree.spine(content, family)]
    branch = skilltree.annotate(world, content, person, skilltree.class_branch(content, person.cls))
    return {"tree": {"family": family, "spine": spine, "branch": branch, "other": skilltree.other_lines(world, content, person),
                     "progress": skilltree.progress(person), "spells": skilltree.spell_book(world, content, person),
                     "has_spell_book": spells_mod.has_spell_book(content, person)}}


def class_view(player_id: str) -> dict:
    """The Class window's data for a player's adventurer: the class and the level reached in it, how it grows, what it is trained in, the classes it leads to with what
    each still needs, and the whole tree with the character's place in it. A monster has the Species window instead."""
    from . import monster_player, progression
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        return {"error": "There is no character in play."}
    person = world.npcs[person_id]
    if monster_player.is_monster(person):
        return {"error": "A monster has a species, not a class."}
    spec = content.classes[person.cls]
    card = progression.preview(world, content, person, person.cls)
    steps = []
    for cid in progression.class_children(content, person.cls):
        child = content.classes[cid]
        gaps = progression.prerequisite_gaps(world, person, cid)
        needs, _ = progression.class_needs(child)
        steps.append({"id": cid, "label": progression.class_label(cid), "tier": child.get("tier", "basic"), "description": child.get("description", ""), "ready": not gaps,
                      "needs": [{"text": f"{progression.class_label(c)} {lv}", "met": progression.reached_level(person, c) >= lv, "have": progression.reached_level(person, c)} for c, lv in needs.items()]
                               + [{"text": g["label"], "met": False} for g in gaps if g["what"] not in ("class", "class_any")],
                      "growth": card["tree"]["root"] and _find_growth(card["tree"]["root"], cid)})
    return {"cls": person.cls, "label": progression.class_label(person.cls), "tier": spec.get("tier", "basic"), "family": spec.get("family", ""), "families": list(spec.get("families") or []), "description": spec.get("description", ""),
            "level": person.level, "class_level": progression.reached_level(person, person.cls), "changes": card["changes"], "growth": card["growth"], "trained_in": card["trained_in"],
            "steps": steps, "tree": card["tree"], "oath": _oath(world, content, person)}


def _oath(world, content, person) -> dict | None:
    """The Sacred Rite's oath for the Class window: {"goddess", "side", "favour", "cap", "word"} (sacred.oath_view), or None for someone who has sworn none."""
    from .sacred import oath_view
    with reading():
        return oath_view(world, content, person)


def _find_growth(node: dict, cid: str):
    """The growth grades the class tree carries for a class id (None if it is not in the tree)."""
    if node["id"] == cid:
        return node.get("growth")
    for kid in node["children"]:
        found = _find_growth(kid, cid)
        if found:
            return found
    return None


DUNGEON_CHOICES = {"chests": ["open", "skip"], "camp": ["use", "skip"], "loot": ["carry", "sell"]}


class EnterRefused(ValueError):
    """A dungeon entry that cannot be queued, with what is missing and what to do about it (the same shapes as a menu refusal): the studio
    sends them with the error."""

    def __init__(self, message: str, missing: list, next_step: dict | None, alternative: dict | None = None):
        super().__init__(message)
        self.missing, self.next_step, self.alternative = missing, next_step, alternative


def dungeon_options(player_id: str) -> dict:
    """What the player can take into a dungeon now: the open dungeons known where the character is, the people in the
    same region who could go with them, the party size, and the three choices for the run.

    Each dungeon is {"id", "site" (its id in exits.sites: the place to travel to), "name", "where" (the zone's name), "theme", "feel" (how hard it is for
    them, in words: knowledge.difficulty; the strength itself is the god's view), "rank",
    "here": bool (standing at its mouth), "can_enter", "why_not", "missing", "next_step" (the trip to the mouth, shaped as in the menu's refusals),
    "time" (the trip there), "party": {"min", "max", "have" (the character and whoever of their party stands with them), "ok", "label", "missing",
    "next_step" (find companions: walk to the guild hall)}}. With no dungeon heard of, "missing" and "next_step" say where to hear of one (read the
    notice board at the guild hall, or ask at the inn: an action step to take, or the walk there). "followers" is the party that goes where the character goes ([{id, name, cls, here, coming, arrives_in, label}], see party.py) and each
    companion says whether it `follows`, is `here` (standing with the character) and is `coming` (on the way to them, `arrives_in` beats), and its
    guild `rank` and a `label` (what the page says of them: "at the guild hall · can join you", "with you", "on the way, about 12 min", "in Ashford · can be sent for"). "companions" are only people they know: those they have met, those with them, and the guild's roster while they stand in the hall
    (knowledge.known_people)."""
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        return {"dungeons": [], "companions": [], "followers": [], "party": None, "choices": DUNGEON_CHOICES}
    person = world.npcs[person_id]
    from . import depths as _depths
    if _depths.is_below(person) or (getattr(person, "halls", None) or {}).get("run"):   # the Depths (and the Halls) have no notice board and no guild: the rest area's own choices are the dungeon (depths.py, halls.py)
        return {"dungeons": [], "companions": [], "followers": [], "party": None, "choices": DUNGEON_CHOICES}
    from . import ranks, party, refusals, travel, costs
    from .dungeon_choices import known_to
    own_rank = ranks.party_rank(content, [person])
    from .locations import scope_for, zone_names

    from . import counter

    def why_not(d) -> str:
        if counter.sign_on_cfg(content)["required"] and not counter.signed_on(person):  # before the mouth: nobody is sent to a door they cannot open
            return "sign on at the guild hall first"
        mouth = world.sites.get(f"dungeon:{d.id}")
        if mouth is not None and scope_for(world, person, "venue") == "place" and person.site != mouth.id:
            return "you must be at the mouth of the dungeon to go in"
        return ""

    names = zone_names(world) if world.sites else {}
    follows = set(party.members(world, person.id))
    together = {o.id for o in world.npcs.values() if o.id in follows and (o.site, o.place) == (person.site, person.place)}
    size = {"min": content.config["guild"]["min_party"], "max": party.limit(world, content, person)}
    have = 1 + len(together)
    party_now = ranks.party_rank(content, [person] + [world.npcs[i] for i in together])  # the rank the party goes in at (the lowest member)
    dungeons = []
    for d in world.dungeons.values():
        if d.status != "open" or not known_to(person, d):
            continue
        busy = person.trip is not None or bool(person.shift) or person.asleep_until >= 0 or bool(person.away)
        why = "they are busy" if busy else ("another party is inside it right now" if d.occupied_by else why_not(d))  # on a trip, a shift or asleep: nothing to do about the mouth until that is over
        site = world.sites.get(f"dungeon:{d.id}")
        missing, step = refusals.enter_refusal(world, content, person, d, why) if why else ([], None)
        if why and "mouth" in why and have < size["min"] and step is not None and step["kind"] == "move":
            # signed on, short of a party and away from the door: companions first (a party is made where the guild gathers, and walks with them
            # to the mouth), so the way there is never a trip to a door they cannot go through
            party_missing, party_step = refusals.party_refusal(world, content, person, have)
            missing, step = missing + party_missing, party_step
        legs, _ = travel.plan(world, content, person, {"type": "site", "id": site.id}) if site is not None and person.site != site.id else (None, "")
        beats = sum(leg[2] for leg in legs) if legs else 0
        dungeons.append({"id": d.id, "site": site.id if site is not None else None, "theme": d.theme,
                         "name": f"{upfirst(site.name if site is not None else d.theme.replace('_', ' '))}, rank {d.rank}",
                         "where": names.get(d.zone, d.zone), "feel": knowledge.difficulty(content, d, own_rank), "rank": d.rank,
                         "here": site is not None and person.site == site.id,
                         "inside": {"beats": instance.duration(content, d), "label": costs.duration_label(instance.duration(content, d), content)},  # how long a run takes (the world goes on that long without them)
                         "can_enter": not why, "why_not": why, "warnings": refusals.entry_warnings(content, d.rank, party_now, have), "taken": bool(d.occupied_by),   # a party is inside it now: the board shows it as taken
                         "missing": missing, "next_step": step,
                         "time": {"kind": "timed", "beats": beats, "label": costs.duration_label(beats, content)} if beats else None})
        if knowledge.god():
            dungeons[-1]["god"] = {"strength": round(d.strength, 2), "id": d.id, "zone": d.zone, "known_regions": list(d.known), "spend": round(d.spend, 1)}
    miss, step = ([], None) if have >= size["min"] else refusals.party_refusal(world, content, person, have)
    need = {**size, "have": have, "ok": have >= size["min"], "label": f"A party of {size['min']} to {size['max']} goes in (you have {have})",
            "missing": miss, "next_step": step}
    for entry in dungeons:  # every dungeon asks the same of the party: what is missing and where to find it (companions named below also count)
        entry["party"] = need
    here_rule = scope_for(world, person, "companion") == "place"
    known_people = knowledge.known_people(world, content, person)
    from .playerview import growth_grades
    from . import monster_player
    companions = [{"id": o.id, "name": o.name, "cls": o.cls, "growth": growth_grades(content, o), "follows": o.id in follows,
                   "here": party.arrives_in(world, o.id) == 0 and ((o.site, o.place) == (person.site, person.place) if here_rule else True),
                   "coming": party.arrives_in(world, o.id) > 0, "arrives_in": party.arrives_in(world, o.id), **party.fit(content, person, o)}
                  for o in sorted(world.npcs.values(), key=lambda p: (p.id not in follows, party.closeness_key(person, p)))
                  if o.region == person.region and o.id != person.id and not o.hidden and o.id in known_people and o.zone in world.zones
                  and content.classes.get(o.cls, {}).get("caste") in party.companion_castes(content)]
    at_hall = world.places[person.place].kind == "guild_hall" if person.place in world.places else False
    reach: dict = {}
    for entry in companions:
        other = world.npcs[entry["id"]]
        entry["rank"] = monster_player.display_rank(content, other) if other.monster_line else ranks.party_rank(content, [other])  # the guild's roster: a name, a class and a rank, and nothing more
        if other.away:  # inside a dungeon: neither here nor coming, and not to be named
            entry["here"], entry["coming"], entry["away"] = False, False, True
            entry["label"] = instance.away_note(world, other)
            continue
        if entry["coming"]:
            entry["label"] = f"on the way, about {costs.duration_label(entry['arrives_in'], content)}"
        elif entry["here"]:
            entry["label"] = "with you" if entry["follows"] else ("at the guild hall · can join you" if at_hall else "here · can join you")
        else:  # somewhere else: where, and whether they could be sent for (the walk is worked out once for each spot in the world)
            where = world.sites[other.site].name if other.site in world.sites else "out on the road"
            key = (other.zone, other.site)
            if key not in reach:
                reach[key] = party.walk_beats(world, content, person, other)
            beats = reach[key][0]
            if beats is None:
                tail = "cannot get to you"
            elif beats > content.config["dungeons"].get("gather_max_beats", 60):
                tail = f"{costs.duration_label(beats, content)} away: too far to send for"
            else:
                tail = f"{costs.duration_label(beats, content)} away, can be sent for"
            entry["label"] = f"{'on the guild roster · ' if at_hall else ''}in {where} · {tail}"
    if at_hall and have < size["min"]:  # at the hall with the roster in front of them: the step is to take them along, not a line to read
        pick = [c for c in companions if c["here"] and not c["follows"] and not c["coming"]][:size["min"] - have]
        if pick:
            names = " and ".join(c["name"] for c in pick)
            take = {"kind": "party", "label": f"Take {names} along", "companions": sorted(follows) + [c["id"] for c in pick], "beats": 0,
                    "time": {"kind": "instant", "beats": 0, "label": costs.INSTANT_LABEL}}
            for holder in [need] + dungeons:
                if (holder.get("next_step") or {}).get("kind") == "info" and holder["next_step"]["label"].startswith("Find companions"):
                    holder["next_step"] = take
    out = {"dungeons": dungeons, "companions": companions, "followers": party.view(world, person.id, content), "party": size, "choices": DUNGEON_CHOICES}
    if not dungeons:  # nothing heard of yet: where to hear of one (the inn's talk, the guild's board)
        out["missing"], out["next_step"] = refusals.discovery_refusal(world, content, person)
    return out


@_unless_fallen
def queue_enter(player_id: str, dungeon_id: str, companion_ids: list | None, choices: dict) -> dict:
    """Choose the dungeon, the companions and the run's choices. The party goes in during the next cycle. With no companions named (None) the
    character's party (set_party) goes in with them; an empty list is a deliberate "alone"."""
    from .cycle import Intent
    from . import party
    options = dungeon_options(player_id)
    if dungeon_id not in {d["id"] for d in options["dungeons"]}:
        if not options["dungeons"]:
            raise EnterRefused("they have not heard of a dungeon", options["missing"], options["next_step"])
        raise ValueError("that dungeon is not open to this character")
    chosen = next(d for d in options["dungeons"] if d["id"] == dungeon_id)
    if not chosen["can_enter"]:
        raise ValueError(chosen["why_not"])
    world, content = current()
    person_id = _state["characters"][player_id]
    if companion_ids is None:
        companion_ids = party.members(world, person_id)
    known = {c["id"]: c for c in options["companions"]}
    for cid in companion_ids:
        if cid not in known:
            raise ValueError(f"{cid} is not in the region to go with them")
        if world.npcs[cid].away:
            raise ValueError(f"{world.npcs[cid].name} is {instance.away_note(world, world.npcs[cid])}")
    absent = [cid for cid in companion_ids if not known[cid]["here"]]  # location.rules.player.companion: place: they must stand with the character
    if absent:
        from . import refusals
        missing, step, alternative = refusals.companion_refusal(world, content, world.npcs[person_id], absent, [c for c in companion_ids if c not in absent])
        # one line per kind of absence: "X is on the way, about 12 min" for who was asked and walks, "Y is not here" for who was not
        said = [row["label"] for row in missing]
        raise EnterRefused("; ".join(said) if said else "a companion is not here", missing, step, alternative)
    size = 1 + len(companion_ids)
    if size > options["party"]["max"]:  # too many is a refusal; too few only warns
        from . import refusals
        missing, step = refusals.party_refusal(world, content, world.npcs[person_id], size)
        raise EnterRefused(f"a party takes at most {options['party']['max']} members", missing, step)
    from . import ranks, refusals
    members = [world.npcs[person_id]] + [world.npcs[cid] for cid in companion_ids]
    warnings = refusals.entry_warnings(content, chosen["rank"], ranks.party_rank(content, members), size)
    for key, value in (choices or {}).items():
        if key not in DUNGEON_CHOICES or value not in DUNGEON_CHOICES[key]:
            raise ValueError(f"{key}={value!r} is not a choice for the run")
    _autosave(player_id, "before you went into a dungeon")
    _state["enters"][player_id] = Intent(
        actor_id=person_id, kind="enter", timestamp=0.5, source="player", player_id=player_id,
        payload={"dungeon": dungeon_id, "companions": list(companion_ids), "choices": dict(choices or {})})
    return {"entering": dungeon_id, "companions": list(companion_ids), "choices": dict(choices or {}), "warnings": warnings}


@_unless_fallen
def queue_depths(player_id: str, what: str, to: str = "") -> dict:
    """A player's monster goes down: into today's floor ("floor") or to face its warden ("warden"), on the next beat (depths.py). The run then plays as a dungeon's does."""
    from .cycle import Intent
    from . import depths
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    if what not in ("floor", "warden", "hunt", "explore", "choose", "travel"):
        raise ValueError("go into the floor, face the warden, explore, answer what you found, or walk to a floor you have reached")
    why = depths.can_enter(world, content, person, what, to)
    if why:
        raise ValueError(why)
    _touch(player_id)
    _autosave(player_id, {"floor": "before you went down", "warden": "before the warden", "hunt": "before the hunt", "explore": "before you explored", "choose": "before you chose", "travel": "before you walked on"}[what])
    _state["queued"].pop(player_id, None)
    _state["enters"][player_id] = Intent(actor_id=person_id, kind="enter", timestamp=0.5, source="player", player_id=player_id, payload={"depths": what, **({"to": to} if what in ("travel", "choose") else {})})
    return {"entering": what}


def queue_halls(player_id: str, what: str, to: str = "", companions: list | None = None, hours: str = "1", floor: int | None = None) -> dict:
    """A player's adventurer does something in the Proving Halls on the next beat (halls.py): "start" (go in, with `companions`), "go" (on to the next floor), "rest" (`hours`: a number, or
    "healed"), "explore", "choose" (answer what Explore found: `to` is the choice) or "leave" (at a gate). The god's view may start at `floor`, for testing."""
    from .cycle import Intent
    from . import halls
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    payload = {"halls": what, **({"to": to} if what == "choose" else {}), **({"companions": list(companions or [])} if what == "start" else {}), **({"hours": str(hours)} if what == "rest" else {}),
               **({"floor": int(floor)} if what == "start" and floor is not None else {})}
    why = halls.can_enter(world, content, person, what, payload)
    if why:
        raise ValueError(why)
    _touch(player_id)
    _autosave(player_id, {"start": "before the Halls", "go": "before the next floor", "rest": "before you rested", "explore": "before you searched", "choose": "before you chose", "leave": "before you left the Halls"}[what])
    _state["queued"].pop(player_id, None)
    _state["enters"][player_id] = Intent(actor_id=person_id, kind="enter", timestamp=0.5, source="player", player_id=player_id, payload=payload)
    return {"entering": what}


def halls_told(player_id: str, what: str = "result") -> dict:
    """The card of a Halls result (or of how a climb ended) has been read."""
    from . import halls
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    halls.told(world, content, world.npcs[person_id], what)
    return {"told": True}


def depths_told(player_id: str, what: str = "emerge") -> dict:
    """The emergence screen has been read (the player pressed on): the monster is on the surface from here."""
    from . import depths
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    if what == "hunt":   # the result of a hunt has been read
        state = world.npcs[person_id].depths or {}
        if state.get("hunt_result"):
            state["hunt_result"]["told"] = True
        return {"told": True}
    depths.told(world, content, world.npcs[person_id])
    return {"told": True}


def evolve_plan(player_id: str, to: str, picks: list, want_extra: bool = False) -> dict:
    """Where a monster's evolution has got to, for the pick screens: the path, the picks made, the full list for the next pick, and what it would change (monster_player.evolution_plan).
    Nothing is changed. ValueError for a path or a pick that is not open."""
    from . import monster_player
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    if not monster_player.is_monster(person):
        raise ValueError("only a monster evolves")
    return monster_player.evolution_plan(world, content, person, str(to), [str(p) for p in picks or []], want_extra=bool(want_extra))


def evolve_told(player_id: str) -> dict:
    """The wake-up report has been read: it is not shown again."""
    world, _content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    state = getattr(world.npcs[person_id], "depths", None)
    if state and state.get("report"):
        state["report_told"] = True
    return {"told": True}


def _note_emergence(player_id: str) -> None:
    """A monster that has just beaten the C warden: the game is saved at the surface's door, once."""
    world, _content = current()
    person = world.npcs.get(_state["characters"].get(player_id, "")) if world is not None else None
    state = getattr(person, "depths", None) if person is not None else None
    if state and state.get("emerged") and not state.get("saved"):
        _autosave(player_id, "when you came out of the Depths")
        state["saved"] = True


def map_view(player_id: str, to: str | None = None, scale: str = "auto", embed: bool = False) -> dict:
    """The player's fogged map with their position, the places they can go and the way to `to` (a site id from exits.sites) drawn on it.
    The shape is written out in worldgod.playermap."""
    from . import playermap
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    return playermap.view(world, content, world.npcs[person_id], to=to or None, scale=scale, embed=embed)


@_unless_fallen
def set_party(player_id: str, companion_ids: list) -> dict:
    """Take these people along with the character (they must be standing with them), or with no ids go on alone. It happens now, between two
    beats, and is logged with the counter transactions so a replay forms the same party at the same beat. From then on, whenever the character
    travels the party goes too (party.py), and a dungeon entry with no companions named takes them in. Returns {"followers", "events", "beat", "seq"}."""
    from . import inputlog, party
    from .cycle import Intent, apply_instant
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    _outside(world, person)
    strangers = [cid for cid in companion_ids if cid in world.npcs and cid not in knowledge.known_people(world, content, person)]
    if strangers:
        raise ValueError("you do not know them: meet them first, or find them on the guild's roster at the hall")
    why = party.problem(world, content, person, list(companion_ids))
    if why:
        raise ValueError(why)
    _touch(player_id)
    intent = Intent(actor_id=person_id, kind="party", timestamp=0.5, source="player", player_id=player_id,
                    payload={"companions": list(companion_ids)})
    with _held():
        seq = inputlog.record_instant(world, intent)
        made = apply_instant(world, content, intent, seq)
        rows = _event_rows(world, made)
        if _state["history"]:
            _state["history"][-1]["events"].extend(rows)
        _keep_story(world, rows)
    return {"followers": party.view(world, person_id, content), "events": rows if knowledge.god() else knowledge.players_story(rows, person),
            "beat": world.cycle, "seq": seq}


@_unless_fallen
def answer_offer(player_id: str, offer_id: str, accept: bool) -> dict:
    """Accept or decline what has been offered the character (offers.py: a royal class, today). It happens now, between two beats, and is logged
    with the counter transactions so a replay answers the same way at the same beat. Returns {"offers" (what still waits), "events", "beat", "seq"}."""
    from . import inputlog
    from .cycle import Intent, apply_instant
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    why = offers.refusal(world, content, person, offer_id, bool(accept))
    if why:
        raise ValueError(why)
    _touch(player_id)
    intent = Intent(actor_id=person_id, kind="offer", timestamp=0.5, source="player", player_id=player_id,
                    payload={"offer": offer_id, "accept": bool(accept)})
    with _held():
        seq = inputlog.record_instant(world, intent)
        made = apply_instant(world, content, intent, seq)
        rows = _event_rows(world, made)
        if _state["history"]:
            _state["history"][-1]["events"].extend(rows)
        _keep_story(world, rows)
    return {"offers": offers.view(world, content, person), "events": rows if knowledge.god() else knowledge.players_story(rows, person),
            "beat": world.cycle, "seq": seq}


def answer_fall(player_id: str, choice: str) -> dict:
    """The player's answer to their fallen character's screen: "continue" (the wheel is spun, and lands where the fall's own draw says: it was drawn when
    they fell, so nothing here can change it) or "fade" (the character dies). It happens now, between two beats, and is logged with the counter
    transactions so a replay answers the same way at the same beat. Returns {"choice", "died", "roll", "chance", "odds", "events", "beat", "seq"}:
    where the wheel stopped (0 to 1; it kills below `chance`), and what happened."""
    from . import inputlog
    from .cycle import Intent, apply_instant
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    if choice not in ("continue", "fade"):
        raise ValueError("choose to continue your legend, or to fade into history")
    record = person.fall
    if not record:
        raise ValueError("your character has not fallen")
    _touch(player_id)
    intent = Intent(actor_id=person_id, kind="fall", timestamp=0.5, source="player", player_id=player_id,
                    payload={"fall": record["id"], "choice": choice})
    with _held():
        seq = inputlog.record_instant(world, intent)
        made = apply_instant(world, content, intent, seq)
        rows = _event_rows(world, made)
        if _state["history"]:
            _state["history"][-1]["events"].extend(rows)
        _keep_story(world, rows)
    last = person.last_fall or {}
    return {"choice": choice, "died": bool(last.get("died")), "roll": last.get("roll"), "chance": last.get("chance"), "odds": fall.odds_text(record["chance"]),
            "events": rows if knowledge.god() else knowledge.players_story(rows, person), "beat": world.cycle, "seq": seq}


def level_up_seen(player_id: str) -> dict:
    """The player has read the Level Up screen: it will not be shown again (levelup.py). Nothing in the simulation reads it, so it is not logged for a replay.
    Returns {"seen": bool} (False when nothing was waiting). It takes the world lock as a page read does, not `_lock`: a player's party is paid after each fight of a
    run (X1), so a level can be read while the run waits at a room's question, and `_lock` is held by the run until it ends (a request that waited on it was refused as busy)."""
    world, _ = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id is None:
        raise ValueError("this player has no character in play")
    with reading():
        return {"seen": levelup.acknowledge(world, person_id)}


@_unless_fallen
def queue_move(player_id: str, to: dict) -> dict:
    """Choose where the character goes: {"type": "place" | "home" | "site" | "zone" | "stop", "id": ...}. It is checked now against what
    the character can do from where they stand, and again when the beat runs. The destination is what is logged: the route follows
    from the world. A new move before the beat replaces this one."""
    from .cycle import Intent
    from . import travel
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    _outside(world, person)
    if person.held or person.stand_in:
        raise ValueError("a character who is logged off or standing in cannot move")
    if person.asleep_until >= world.cycle:
        raise ValueError("they are asleep")
    if person.shift:
        raise ValueError(f"they are on a shift until {schedule.calendar_at(person.shift['until'], content).clock}")
    if to.get("type") == "stop":
        if person.trip is None:
            raise ValueError("they are not on a trip")
    else:
        site = world.sites.get(to.get("id")) if to.get("type") == "site" else None
        if site is not None and site.kind == "dungeon" and site.id not in locations.known_sites(world, person):
            dungeon = world.dungeons.get(site.ref)
            if dungeon is None or not dungeon.known:  # a dungeon word of has spread (they may have heard it in another region on the way) is not refused
                raise ValueError("you do not know of that place")  # one nobody has been told of is not somewhere they can name
        elif site is not None and site.kind == "settlement" and site.id not in locations.known_sites(world, person):
            raise ValueError("you do not know of that place")  # a settlement of another country is learned of by going, or by being told
        legs, why = travel.plan(world, content, person, to)
        if legs is None:
            raise ValueError(why)
    _touch(player_id)
    _state["moves"][player_id] = Intent(actor_id=person_id, kind="move", timestamp=0.5, source="player", player_id=player_id,
                                        payload={"to": dict(to)})
    return {"moving": dict(to), "beats": 0 if to.get("type") == "stop" else sum(leg[2] for leg in legs)}


@_unless_fallen
def queue_sleep(player_id: str, at: str, evolve: dict | None = None, rest_until: str = "") -> dict:
    """Choose to go to bed, "inn" or "home", or {"at": "wake"} to wake early, for the next beat. A pending move is replaced: a person
    does one of them. The fee is taken when the beat runs. `evolve` ({"to", "picks"}) is a player's monster in the Depths sleeping on an evolution: refused now, before any time passes, if
    the path or a pick is not open (monster_player.evolution_refusal); made when the beat runs."""
    from .cycle import Intent
    from . import sleeping
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    _outside(world, person)
    if person.shift:
        raise ValueError(f"they are on a shift until {schedule.calendar_at(person.shift['until'], content).clock}")
    if at == "wake":
        if not sleeping.is_asleep(person):
            raise ValueError("they are not asleep")
        kind = "wake"
    else:
        why = sleeping.can_sleep(world, content, person, at, world.cycle + 1)
        if why:
            raise ValueError(why)
        if rest_until:   # a monster rests in the rest area until the floors refill: refused now if the floor is still fresh (depths.refill_rest_refusal)
            from . import depths
            if at != "depths" or rest_until != "refill" or evolve:
                raise ValueError("you can only rest until the floors refill in the Depths")
            why = depths.refill_rest_refusal(world, content, person, world.cycle + 1)
            if why:
                raise ValueError(why)
        if evolve:
            from . import monster_player
            if at != "depths":
                raise ValueError("a monster evolves in the Depths")
            why = monster_player.evolution_refusal(world, content, person, str(evolve.get("to", "")), list(evolve.get("picks") or []))
            if why:
                raise ValueError(why)
        kind = "sleep"
    _touch(player_id)
    if kind == "sleep":
        _autosave(player_id, "before you evolved" if evolve else "before you rested" if rest_until else "when you went to bed")
    _state["queued"].pop(player_id, None)  # going to bed replaces an action chosen for the same beat
    _state["moves"][player_id] = Intent(actor_id=person_id, kind=kind, timestamp=0.5, source="player", player_id=player_id, payload={"at": at, **({"rest_until": rest_until} if rest_until else {}), **({"evolve": {"to": str(evolve["to"]), "picks": [str(p) for p in evolve.get("picks") or []]}} if evolve else {})})
    return {"sleeping" if kind == "sleep" else "waking": at}


# A player who makes no choice for this many beats (20 minutes of real time) becomes a stand-in. One place to change.
STAND_IN_AFTER_BEATS = 240


def _touch(player_id: str) -> None:
    """Record that the player is here. Any choice counts as being present."""
    world = _state["world"]
    if world is not None:
        _state.setdefault("last_input", {})[player_id] = world.cycle


def claim_npc(player_id: str, npc_id: str) -> dict:
    """Take up an existing person as the player's character."""
    from . import playerchar
    world, content = current()
    if world is None:
        raise ValueError("start a session first")
    reason = playerchar.claim(world, content, player_id, npc_id)
    if reason:
        raise ValueError(reason)
    _state["characters"][player_id] = npc_id
    from .seat import Seat
    world.settings.setdefault("seats", {}).setdefault(player_id, Seat(patience=SEAT_PATIENCE))
    _touch(player_id)
    _seat_player(player_id)
    return {"id": npc_id, "name": world.npcs[npc_id].name}


@_unless_fallen
def abandon_character(player_id: str) -> dict:
    from . import playerchar
    world, _ = current()
    reason = playerchar.abandon(world, player_id)
    if reason:
        raise ValueError(reason)
    _state["characters"].pop(player_id, None)
    leave_seat(player_id)
    return {"abandoned": True}


@_unless_fallen
def log_off_character(player_id: str) -> dict:
    """Log off in a town: the character is held and saved, so it costs nothing until the player returns."""
    from . import playerchar, saves
    world, _ = current()
    before = len(world.events)
    reason = playerchar.log_off(world, player_id)
    if reason:
        raise ValueError(reason)
    told = _event_rows(world, world.events[before:])  # "You have stopped playing here...": the page shows it as the answer
    saved = saves.save(world, f"{player_id}-character")
    leave_seat(player_id)
    return {"held": True, "saved": str(saved), "events": told}


def log_on_character(player_id: str) -> dict:
    from . import playerchar
    world, _ = current()
    reason = playerchar.log_on(world, player_id)
    if reason:
        raise ValueError(reason)
    _touch(player_id)
    _seat_player(player_id)
    return {"held": False}


def _check_stand_ins() -> None:
    """A character whose player has not made a choice for STAND_IN_AFTER_BEATS becomes a stand-in."""
    from . import playerchar
    world = _state["world"]
    if world is None:
        return
    for player_id in list(_state["characters"]):
        last = _state.get("last_input", {}).get(player_id, world.cycle)
        person = character_of_player(world, player_id)
        if person is None or person.held or person.stand_in:
            continue
        if _state["mode"] == "adventure" and player_id in _state["seated"]:  # the world waits for a seated player: time cannot pass them by
            _state.setdefault("last_input", {})[player_id] = world.cycle
            continue
        if person.asleep_until >= 0:  # asleep is present: the night does not count against a player
            _state.setdefault("last_input", {})[player_id] = world.cycle
            continue
        if world.cycle - last >= STAND_IN_AFTER_BEATS:
            playerchar.mark_stand_in(world, player_id)


def character_of_player(world, player_id: str):
    person_id = _state["characters"].get(player_id)
    return world.npcs.get(person_id) if person_id else None


def claimable(limit: int = 30) -> list[dict]:
    """People the player could take up: unclaimed humans in the realm, by name."""
    from .rules import is_human
    from .playerview import growth_grades
    world, content = current()
    if world is None:
        return []
    out = []
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        if person.controlled_by or not is_human(world, person) or person.hidden:
            continue
        out.append({"id": person.id, "name": person.name, "cls": person.cls, "growth": growth_grades(content, person), "region": person.region,
                    "region_name": world.regions[person.region].name if person.region in world.regions else person.region})
        if len(out) >= limit:
            break
    return out


def add_player(player_id: str, name: str) -> dict:
    """Register a player in the session. Nothing in the engine reads a single 'the player'."""
    player = {"id": player_id, "name": name}
    _state["players"][player_id] = player
    return player


def _log(line: str) -> None:
    _progress["log"] = (_progress["log"] + [line])[-40:]


def _time_block(world) -> dict:
    """The calendar now, as the page reads it: the day, the time of day and its phase. The page never works these out."""
    from .schedule import calendar
    return calendar(world).as_dict()


def time_units(content=None) -> dict:
    """Each time scale as a number of beats, read from the config: a beat, a minute, a day, an hour of the strategic
    clock, and a year of days."""
    if content is None:
        _, content = current()
    if content is None:
        from .content import load_content
        from pathlib import Path
        content = load_content(Path(__file__).resolve().parents[2] / "content")
    t = content.config["time"]
    clocks = t["clocks"]
    from .schedule import day_beats
    day = day_beats(content)  # the one place a day's length in beats is worked out
    return {
        "beat": {"label": "beat (5 s)", "beats": 1},
        "minute": {"label": "minute", "beats": clocks["action_every"]},
        "day": {"label": "day (about 20 minutes)", "beats": day},
        "hour": {"label": "strategic hour", "beats": clocks["strategic_every"]},
        "year": {"label": "year (365 days)", "beats": 365 * day},
    }


def fast_forward(amount: int, unit: str) -> dict:
    """Run a span of time without keeping a record of each beat: the page gets the final state. Use it to grow a
    world before play. Each beat's changes and events are not kept, so the history stays small."""
    units = time_units()
    if unit not in units:
        raise ValueError(f"{unit!r} is not a time scale")
    beats = max(1, int(amount)) * units[unit]["beats"]
    return advance(beats, record=False)


def advance(cycles: int = 1, record: bool = True) -> dict:
    """World mode's clock: run beats on request. In adventure mode the world waits for the player and this is refused (WorldWaits, a
    ValueError): only skip and interact move it. See _advance for what a beat run does."""
    if _state["mode"] == "adventure":
        raise WorldWaits("the world waits for you: time passes only when you act (choose something timed, or wait)")
    return _advance(cycles, record)


def _advance(cycles: int = 1, record: bool = True) -> dict:
    """Run cycles one at a time. Each cycle is recorded in the history with its changes, its events and how long
    it took. The result describes the cycles just run; the page shows only the last one as the current cycle.
    While it runs, progress() says which stage the cycle has reached."""
    world, content = current()
    if world is None:
        raise ValueError("start a session first")
    _sync_pick_prompts()
    _check_stand_ins()
    if pending_prompts() or _falls_waiting():
        _progress.update(state="waiting")
        raise WaitingForPlayer(pending_prompts() + _falls_waiting())
    with _held():
        scripted = SCENARIOS[_state["scenario"]]()
        start_cycle = world.cycle
        records: list[dict] = []
        _progress.update(busy=True, state="running", label="", fraction=0.0, log=[])
        try:
            for step in range(cycles):
                records.append(_run_one(world, content, scripted, step, cycles, record))
                _state["queued"].clear()  # each player's choice is used by the cycle it was made for
        finally:
            _progress.update(busy=False, state="idle", label="Done", fraction=1.0)
    last = records[-1]
    return {
        "from_cycle": start_cycle + 1,
        "to_cycle": world.cycle,
        "cycles": records,
        "changes": [line for r in records for line in r["changes"]],
        "events": [e for r in records for e in r["events"]][-200:],
        "invariants": sum(r["invariants"] for r in records),
        "overview": overview(world),
        "last_seconds": last["seconds"],
    }


SKIP_LIMIT_DAYS = 2  # a skip never runs longer than this many in-game days, whatever it was asked for
HOSTILE_KINDS = frozenset({"raid", "crime", "encounter", "trap", "wild", "battle", "echo"})  # events that name the character as the one acted on


def _active(person) -> bool:
    """Whether the character is in the middle of something that takes time: a shift, a trip, a night's sleep or a run through a dungeon."""
    return bool(person.shift or person.trip or person.asleep_until >= 0 or person.away)


def _first_goal(world, person, options: dict) -> dict | None:
    """The first thing the journal would tell this character to do ({"id", "text", "step"}), for one who is free to do it; None while they are busy."""
    from . import journal
    if person.shift or person.trip is not None or person.asleep_until >= 0 or person.away:
        return None
    found = journal.goals(world, world.content, person, options, offers.view(world, world.content, person))
    return found[0] if found else None


def who_matters(world, content, person, other) -> str:
    """Why meeting `other` should stop a skip, or "" for an ordinary person (a guard or clerk on duty, a commoner): they are still written
    down in the people met, they just do not stop the clock. What matters (Daryl, 2026-12-18): someone with an offer for the character, an
    enemy (or anything that is not a person), a ruler, a noble, or the master of a guild or a trainers' hall, a companion, and an adventurer
    of a rank at or above the character's."""
    from . import party, ranks
    from .progression import class_label
    from .rules import is_enemy, is_human
    if any(o.get("from") == other.id for o in person.offers or []):
        return "has an offer for them"
    if not is_human(world, other) or is_enemy(world, person, other):
        return "an enemy"
    if other.role == "leader":
        return "a ruler"
    if (content.classes.get(other.cls) or {}).get("caste") == "noble":
        return f"a noble, {class_label(other.cls).lower()}"
    where = world.places.get(other.workplace)
    if where is not None and where.kind in ("guild_hall", "trainer_hall"):
        return "a master"
    if other.id in party.members(world, person.id) or person.id in party.members(world, other.id):
        return "a companion"
    if "adventurer" in other.tags and ranks.index(content, other.rank) >= ranks.index(content, person.rank):
        return "an adventurer of their rank or above"
    return ""


def _met_who_matters(world, content, person, count_before: int):
    """The first of the people the character has just met who matters (who_matters), as (person, why), or None."""
    for other_id in (person.met or [])[count_before:]:
        other = world.npcs.get(other_id)
        if other is not None:
            why = who_matters(world, content, person, other)
            if why:
                return other, why
    return None


def _watch(world, person, player_id: str, look_for_dungeons: bool = False) -> dict:
    """What a skip compares from one beat to the next to know that something has happened to the character. Dungeons open on the action
    tick or slower, so they are only looked for on those beats."""
    from . import party
    options = dungeon_options(player_id) if look_for_dungeons else None
    dungeons = {d["id"] for d in options["dungeons"]} if options is not None else None
    goal = _first_goal(world, person, options) if options is not None else None
    mates = party.members(world, person.id)
    from .healing import wounds   # the hit points they really have: person.hp is -1 until they are first hurt, which is not a wound
    hp, most = wounds(world, person)
    return {"hp": round(hp, 6), "wound": round(max(0.0, most - hp), 6), "harm": person.cause_of_harm, "met": len(person.met or []), "dungeons": dungeons, "level": person.level,
            "levies": sum(1 for d in world.levies_due if tuple(d["dst"]) == ("person", person.id)),   # set up by them, paid on the slow tick
            "offers": {o["id"]: o for o in person.offers or []},                                 # a class offer, or an elder in a hunt
            "hungry": person.id in world.unfed,                                                  # could not buy their food on the weekly tick
            "party": {"members": list(mates), "here": {m for m in mates if party.arrives_in(world, m) == 0 and world.npcs[m].place == person.place}},
            "goal": goal}


def _needs_them(world, person, before: dict, after: dict, goal_before: dict | None) -> tuple | None:
    """The stops of a skip that are not threats but need the player (docs/TIME_G9.md), as (reason, detail) or None: an offer has come (a class,
    or an elder in a hunt), they have gone hungry, a levy they set up has been paid, someone has joined or left their party or turned up, or
    what the journal would have them do next has changed (an order is ready, a companion has come: the goal moved on). A place opening or
    closing is not one of them: "wait until it opens" covers that. A sleeper is not woken by these."""
    new = [o for key, o in after["offers"].items() if key not in before["offers"] and o.get("kind") in ("class", "hunt")]
    if new:
        who = world.npcs.get(new[0].get("from") or "")
        return "offer", (f"{who.name} has an offer for you" if who is not None else "an elder has been found: press on or turn back" if new[0].get("kind") == "hunt" else "an offer is waiting for you")
    if after["hungry"] and not before["hungry"]:
        return "hungry", f"{person.name} could not buy food this week and is going hungry"
    if after["levies"] < before["levies"]:
        return "levy", "the levy you set up has come in"
    old, now = before["party"], after["party"]
    if now["members"] != old["members"]:
        joined = [world.npcs[m].name for m in now["members"] if m not in old["members"] and m in world.npcs]
        left = [m for m in old["members"] if m not in now["members"]]
        if joined:
            return "party", f"{' and '.join(joined)} joined you"
        return "party", ("a companion has left your party" if left else "your party changed")
    came = [world.npcs[m].name for m in now["here"] - old["here"] if m in world.npcs]
    if came:
        return "party", f"{' and '.join(came)} has caught up with you"
    if after["level"] > before["level"]:   # a new level: the Level Up screen is waiting (levelup.py)
        return "level", f"{person.name} reached level {after['level']}"
    if goal_before is not None and after["goal"] is not None and after["goal"]["id"] != goal_before["id"]:
        return "goal", after["goal"]["text"]
    return None


def _skip_seats(world, player_id: str) -> list:
    """The players whose characters the world waits for when `player_id` skips: the caller, and in adventure mode every other seated
    player whose character is up and about (not logged off, not standing in)."""
    ids = [player_id]
    if _state["mode"] == "adventure":
        for other in sorted(_state["seated"]):
            person = character_of_player(world, other)
            if other != player_id and person is not None and not person.held and not person.stand_in:
                ids.append(other)
    return ids


@_unless_fallen
def skip(player_id: str, until: dict | None = None, choose: dict | None = None) -> dict:
    """Let time pass for a player's character: a timed choice runs until it is over, or until something needs them (docs/TOWN_AND_TIME.md, T3b).
    The skip is the world's, not the player's (docs/GAME_PLAN.md, Multiplayer design): the world runs to the earliest moment any seated
    player has to decide, and everyone else's activity carries on. With one seat this is exactly the single-player skip.

    `choose` queues the timed thing first, as queue_action, queue_move and queue_sleep do (and refuses the same way, before any time passes):
        {"action": id, "target": id | None}   a shift, a lesson, a craft
        {"move": {"type": "place" | "home" | "site" | "zone" | "stop", "id": ...}}   a walk or a journey
        {"sleep": "inn" | "home" | "wake"}
    `until` says how long, for Wait: {"beats": N} or {"hour": H} (the next time the clock reads H). With neither, it runs until the
    activity the character is in has ended; with no activity and no `until` there is nothing to wait for, which is refused. With an activity
    under way, `until` is a chunk: {"beats": 40} again and again carries a long shift or journey on, stopping "elapsed" at each 40 and "done"
    when the activity ends.

    Another seated player with nothing under way (and nothing queued) holds the world still: the answer is at once "waiting", with
    `waiting_for` naming them, and no time passes until they choose. Instant actions still work meanwhile.

    It runs one beat at a time (_advance(1): the same beats, the same log) and stops with `stopped_because`, for the caller's own seat:
        "done"      the activity ended (shift paid, woke, or a one-beat action done; a trip only when the whole of it is over: `detail` says
                    "X arrives at Y" or why it ended short, "X could not go on: ...", "X flees back the way they came"; never at a leg)
        "elapsed"   the asked-for time has passed
        "attacked"  an event this beat names the character as the one acted on (a raid, an encounter, a theft attempt)
        "hurt"      their hit points or the harm done to them changed
        "met"       they met someone new who matters before the activity ended (not while asleep): an offer, an enemy, a ruler, noble or master, a
                    companion, an adventurer of their rank or above (who_matters); an ordinary face is only written down
        "dungeon"   a dungeon they could enter has opened
        "offer"     a class offer, or an elder found in a hunt, is waiting on an answer
        "hungry"    they could not buy their food on the weekly tick
        "levy"      a levy they set up has been paid
        "party"     a companion joined or left their party, or caught up with them
        "level"     experience has taken them up a level (the Level Up screen waits on the page)
        "goal"      what the journal would have them do next has changed (an order is ready, a companion has come)
                    (these six are for someone awake: a sleeper keeps the night. A place opening or closing is not one: wait until it opens)
        "prompt"    a choice is waiting for them (a pick); `prompts` lists them
        "seat"      a fight or a dungeon room is waiting on their turn: answer it with combat_act
        "fall"      the character has fallen and their player must choose: continue the legend (a wheel), or fade into history (fall.py)
        "fallen"    the character is gone
        "limit"     SKIP_LIMIT_DAYS passed
        "waiting"   their own activity carries on, but the world stopped for another seat: `waiting_for` says who and `detail` why
    Returns {"stopped_because", "detail", "beats", "from_beat", "to_beat", "time", "events", "prompts", "waiting_for", "seats"}: `events` is the
    caller's own story over the skip (their own actions and anything that names them), in order. `seats` has each seat's own answer,
    {player: {"stopped_because", "detail"}}, with "running" for a seat whose activity goes on. The stop is worked out from the world's state, so
    a replay of the logs (inputlog.replay) needs nothing more than the beats' own intents and the instants."""
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
    if choose:
        if sum(key in choose for key in ("action", "move", "sleep")) != 1 or set(choose) - {"action", "target", "move", "sleep"} \
                or ("target" in choose and "action" not in choose):
            raise ValueError("choose one of action (with its target), move or sleep")
        if "action" in choose:
            if (content.actions.get(choose["action"]) or {}).get("time", {}).get("kind") == "instant":
                raise ValueError("that is a counter transaction: it takes no time, use interact")
            queue_action(player_id, choose["action"], choose.get("target"))
        elif "move" in choose:
            queue_move(player_id, choose["move"])
        else:
            queue_sleep(player_id, choose["sleep"])
    elif not until and not _active(person) and player_id not in _state["enters"]:  # a queued dungeon entry is something under way
        raise ValueError("nothing is under way: choose something to do, or say how long to wait")
    stop_at = None
    if until:
        if "beats" in until:
            if not (isinstance(until["beats"], int) and until["beats"] >= 1):
                raise ValueError("beats must be a whole number, 1 or more")
            stop_at = world.cycle + until["beats"]
        elif "hour" in until:
            if not (isinstance(until["hour"], int) and 0 <= until["hour"] <= 23):
                raise ValueError("hour must be 0 to 23")
            stop_at = world.cycle + schedule.beats_until(world.cycle, content, until["hour"])
        else:
            raise ValueError("until is {\"beats\": N} or {\"hour\": H}")
    seats = {pid: {"person": _state["characters"][pid], "reason": "", "detail": "",
                   "had": (pid == player_id and bool(choose)) or _active(world.npcs[_state["characters"][pid]])
                   or pid in _state["queued"] or pid in _state["moves"] or pid in _state["enters"]}
             for pid in _skip_seats(world, player_id)}
    seats[player_id]["had"] = seats[player_id]["had"] or bool(choose) or _active(person) or player_id in _state["enters"]
    limit = world.cycle + SKIP_LIMIT_DAYS * schedule.day_beats(content)
    started, mine, prompts = world.cycle, [], []
    idle = [pid for pid, st in seats.items() if pid != player_id and not st["had"]]  # seated players with nothing under way hold the world still
    if idle:
        names = [world.npcs[seats[pid]["person"]].name for pid in idle]
        return _skip_answer(world, seats, player_id, started, mine, prompts,
                            f"waiting for {' and '.join(names)} to choose", [{"player": pid, "name": n} for pid, n in zip(idle, names)])
    for pid, st in seats.items():
        options = dungeon_options(pid)
        st["dungeons"] = {d["id"] for d in options["dungeons"]}  # the ones they could enter now; a new one stops the skip
        st["goal"] = _first_goal(world, world.npcs[st["person"]], options)  # and the goal they start with: a change of it stops a wait
    action_every = content.config["time"]["clocks"]["action_every"]
    while True:
        for pid, st in seats.items():
            if st["person"] not in world.npcs:
                st["reason"], st["detail"] = "fallen", "the character is gone"
            elif combat_view(pid)["waiting"]:
                st["reason"], st["detail"] = "seat", "a fight or a room is waiting on you"
        if any(st["reason"] for st in seats.values()):
            break
        before = {}
        for pid, st in seats.items():
            _touch(pid)  # a player who chose to wait is present
            before[pid] = _watch(world, world.npcs[st["person"]], pid)
            queued_bed = _state["moves"].get(pid)
            before[pid]["bed"] = world.npcs[st["person"]].asleep_until >= 0 or (queued_bed is not None and queued_bed.kind == "sleep")  # asleep, or going to bed this beat
            before[pid]["inside"] = bool(world.npcs[st["person"]].away) or pid in _state["enters"]  # in a dungeon, or going in on this beat
        ran_from = len(world.events)
        try:
            result = _advance(1)
        except WaitingForPlayer as waiting:
            owners = {prompt["player"] for prompt in waiting.prompts} & set(seats) or {player_id}
            for pid in owners:
                seats[pid]["reason"], seats[pid]["detail"] = "prompt", "a choice is waiting for you"
            prompts = waiting.prompts
            break
        beat_events = world.events[ran_from:]
        for pid, st in seats.items():
            person = world.npcs.get(st["person"])
            if pid == player_id:
                mine.extend(row for row in result["events"] if row["actor"] == st["person"] or (person is not None and person.name in row["text"]))
            if person is None:
                st["reason"], st["detail"] = "fallen", "the character is gone"
                continue
            if person.away:  # inside a dungeon: the world goes on without them and nothing of it reaches them; the beats go by until they come out (instance.py)
                continue
            after = _watch(world, person, pid, look_for_dungeons=world.cycle % action_every == 0)
            opened = after["dungeons"] - st["dungeons"] if after["dungeons"] is not None else set()
            goal_before = st["goal"]
            if after["dungeons"] is not None:
                st["dungeons"] = after["dungeons"]
                st["goal"] = after["goal"]
            hostile = next((e for e in beat_events if e.kind in HOSTILE_KINDS and e.actor != person.id and person.name in e.text), None)
            came_out = before[pid]["inside"] and not person.away and any(r.get("entered_by") == person.id and r.get("cycle") == world.cycle for r in world.expeditions[-3:])
            finished = st["had"] and not _active(person)  # a chunk of an activity (until: beats) also stops when the activity ends
            b = before[pid]
            asleep = person.asleep_until >= 0 or b["bed"]  # a sleeper, or one going to bed: only a real threat stops a night (below)
            if person.fall:  # they have fallen: the fall screen waits on them, and the world with it (fall.py)
                st["reason"], st["detail"] = "fall", "your character has fallen"
            elif came_out:  # out of the dungeon: the run's card says how it went (and how long they were away), so that is what the skip ends on
                st["reason"], st["detail"] = "done", "You are out of the dungeon."
            elif hostile is not None:
                st["reason"], st["detail"] = "attacked", hostile.text
            elif after["hp"] != b["hp"] and (after["hp"] >= 0 and (b["hp"] < 0 or after["wound"] > b["wound"] + 1e-6)) or after["harm"] != b["harm"]:  # hurt is more of them missing, not fewer hit points: a class change moves the most they can have
                st["reason"], st["detail"] = "hurt", person.cause_of_harm or "they were hurt"
            elif opened:
                st["reason"], st["detail"] = "dungeon", "a dungeon has opened"
            elif not asleep and (needs := _needs_them(world, person, b, after, goal_before)):
                st["reason"], st["detail"] = needs
            elif (after["met"] > b["met"] and not finished and person.asleep_until < 0 and not b["bed"]  # a sleeper, or one going to bed, is not stopped by a name: only a real threat stops a night
                  and (important := _met_who_matters(world, content, person, b["met"])) is not None):  # an ordinary face is written down but does not stop the clock
                st["reason"], st["detail"] = "met", f"they met {important[0].name}, {important[1]}"
            elif finished:  # the whole activity is over (a trip is one activity, however many legs): for the caller, how a trip ended
                st["reason"] = "done"
                st["detail"] = next((e.text for e in reversed(beat_events) if e.actor == person.id and e.action == "move"), "") if pid == player_id else ""
            elif pid == player_id and stop_at is not None and world.cycle >= stop_at:
                st["reason"], st["detail"] = "elapsed", ""
        _daily_trim(world, content)  # (after the beat's events were read by position: trimming moves them)
        if any(st["reason"] for st in seats.values()):
            break
        if world.cycle >= limit:
            for st in seats.values():
                st["reason"], st["detail"] = "limit", "that is as long as one skip runs"
            break
    _note_emergence(player_id)
    waiting_for = []
    stopped = [pid for pid, st in seats.items() if st["reason"] and pid != player_id]
    if not seats[player_id]["reason"] and stopped:  # the caller's own activity goes on; the world stopped for someone else
        names = [(pid, world.npcs[seats[pid]["person"]].name if seats[pid]["person"] in world.npcs else pid) for pid in stopped]
        waiting_for = [{"player": pid, "name": n} for pid, n in names]
        note = "; ".join(f"{n}: {seats[pid]['detail']}" if seats[pid]["detail"] else n for pid, n in names)
        seats[player_id]["reason"], seats[player_id]["detail"] = "waiting", f"waiting for {note} to choose" if all(
            seats[pid]["reason"] == "done" for pid in stopped) else f"waiting for {note}"
    return _skip_answer(world, seats, player_id, started, mine, prompts, None, waiting_for)


def _skip_answer(world, seats: dict, player_id: str, started: int, mine: list, prompts: list, blocked: str | None, waiting_for: list) -> dict:
    """The answer to a skip: the caller's own seat at the top, every seat under "seats"."""
    me = seats[player_id]
    if blocked is not None:  # nothing ran: someone else has to choose first
        me["reason"], me["detail"] = "waiting", blocked
    person_id = seats[player_id]["person"]
    led = next((r for r in reversed(world.expeditions) if r.get("entered_by") == person_id and r.get("cycle", -1) > started), None)  # a run this character led during the skip (newest first)
    return {"run_summary": _run_summary(world, led, person_id) if led else None, "stopped_because": me["reason"], "detail": me["detail"], "beats": world.cycle - started, "from_beat": started, "to_beat": world.cycle,
            "time": _time_block(world), "events": mine[-100:], "prompts": prompts, "waiting_for": waiting_for,
            "seats": {pid: {"stopped_because": st["reason"] or "running", "detail": st["detail"]} for pid, st in seats.items()}}


def _pick_intents() -> list:
    """Each answered pick, as its own intent for the cycle it was answered for."""
    from .cycle import Intent
    world = _state["world"]
    intents = []
    for player_id, answers in _state["picks"].items():
        person_id = _state["characters"].get(player_id)
        for answer_ in answers:
            intents.append(Intent(actor_id=person_id, kind="pick", timestamp=0.5, source="player", player_id=player_id,
                                  payload={"choices": {"pick": {"id": answer_["id"], "choice": answer_["choice"]}}}))
    return intents


def _run_one(world, content, scripted, step: int, cycles: int, record: bool = True) -> dict:
    """Play one cycle, record it in the history, and report its progress as it goes."""
    def report(label: str, fraction: float) -> None:
        if label != _progress["label"]:
            _log(f"cycle {world.cycle}: {label}")  # during a beat the counter already points at it
        _progress.update(cycle=world.cycle, label=label, fraction=(step + fraction) / cycles)

    if not record:  # fast-forward: no per-beat record, so the history stays small
        began = time.perf_counter()
        run_cycle(world, content, scripted.get(world.cycle + 1, []) + list(_state["queued"].values())
                  + _pick_intents() + list(_state["enters"].values()) + list(_state["moves"].values()), progress=report)
        _state["picks"].clear()
        _state["enters"].clear()
        _state["moves"].clear()
        retention.trim(world, news_policy(content))  # a fast-forward keeps only windows of the logs (retention.py), the events as far back as the news reads
        _state["trimmed"] = True
        return {"cycle": world.cycle, "seconds": round(time.perf_counter() - began, 3), "changes": [],
                "events": [], "invariants": 0}
    _log(f"cycle {world.cycle + 1} started")
    before = snapshot(world)
    began = time.perf_counter()
    new_events = run_cycle(world, content, scripted.get(world.cycle + 1, []) + list(_state["queued"].values())
                           + _pick_intents() + list(_state["enters"].values()) + list(_state["moves"].values()), progress=report)
    _state["picks"].clear()
    _state["enters"].clear()
    _state["moves"].clear()
    seconds = time.perf_counter() - began
    _log(f"cycle {world.cycle} finished in {seconds:.2f} s")
    record = {
        "cycle": world.cycle,
        "seconds": round(seconds, 3),
        "changes": changes(world, before),
        "events": _event_rows(world, new_events),
        "invariants": sum(1 for e in new_events if e.kind == "invariant"),
    }
    _state["history"].append(record)
    _keep_story(world, record["events"])
    return record


def state() -> dict:
    """Everything the page needs to show after a reload: the current cycle, the overview and the history."""
    world, _ = current()
    if world is None:
        return {"started": False, "history": []}
    return {
        "started": True,
        "seed": _state["seed"],
        "scenario": _state["scenario"],
        "mode": _state["mode"],  # "adventure" (the world waits for the player) | "world" (advance runs beats on request)
        "cycle": world.cycle,
        "time": _time_block(world),
        "overview": overview(world),
        "history": list(_state["history"]),
        "trimmed": _state["trimmed"],  # True once a fast-forward has trimmed the logs: reports then cover a window
    }


MENU_VIEWS["journal"] = lambda player_id, params: journal_view(player_id)
MENU_VIEWS["log"] = log_view
MENU_VIEWS["pack"] = pack_view
MENU_VIEWS["equipment"] = equipment_view
MENU_VIEWS["party"] = party_view
MENU_VIEWS["pack_members"] = monster_pack_view
MENU_VIEWS["people"] = people_view
MENU_VIEWS["rest"] = rest_view
MENU_VIEWS["help"] = help_view
MENU_VIEWS["saves"] = saves_view


def species_view(player_id: str, params: dict) -> dict:
    """The Species window of a monster (monster_player.species_view): its line and stage, the evolution tree with what each step needs, and the skills of the stage."""
    from . import monster_player
    world, content, person = _viewer(player_id)
    if not monster_player.is_monster(person):
        raise ValueError("only a monster has a species")
    return monster_player.species_view(world, content, person)


def mutations_view(player_id: str, params: dict) -> dict:
    """The Mutations window of a monster (monster_player.mutations_view): its body's slots with the part in each, and its grafts."""
    from . import monster_player
    world, content, person = _viewer(player_id)
    if not monster_player.is_monster(person):
        raise ValueError("only a monster has mutations")
    return monster_player.mutations_view(world, content, person)


MENU_VIEWS["species"] = species_view
MENU_VIEWS["mutations"] = mutations_view


def trade_view(player_id: str, params: dict) -> dict:
    """The Trade window of a counter (trade.view): what it sells, what it buys of the pack, the purse. params: action (the counter's `trade_*` action), target (the healer), and with
    `detail` a line's key, what that line would be or change (trade.detail). Reads only."""
    from . import trade
    world, content, person = _viewer(player_id)
    action_id, target_id = str(params.get("action") or ""), params.get("target") or None
    if action_id not in trade.vendor_specs(content):
        raise ValueError("that is not a counter that trades")
    if params.get("detail"):
        return trade.detail(world, content, person, action_id, target_id, str(params["detail"]))
    return trade.view(world, content, person, action_id, target_id)


MENU_VIEWS["trade"] = trade_view


def recruit_view(player_id: str, params: dict) -> dict:
    """The Recruit window (recruit.view): everyone the character could ask along from where they stand, with their class, rank, level, gear and numbers, and the party's size and limit. Reads only."""
    from . import monster_player, recruit
    world, content, person = _viewer(player_id)
    if monster_player.is_monster(person):
        raise ValueError("a monster has no one to recruit")
    return recruit.view(world, content, person)


MENU_VIEWS["recruit"] = recruit_view


def craft_view(player_id: str, params: dict) -> dict:
    """The Enhance or Enchant window of a crafter (craft.view): the pieces the service can work on, and with `detail` a piece's id, what leaving it would cost, how likely it is to work
    and what it would become (craft.detail; `option` and `essence` choose an enchantment, `crafter` another of the people who offer it). params: action, target. Reads only."""
    from . import craft
    world, content, person = _viewer(player_id)
    action_id, target_id = str(params.get("action") or ""), params.get("target") or None
    if action_id not in craft.SERVICES:
        raise ValueError("that is not something a crafter does")
    if params.get("detail"):
        return craft.detail(world, content, person, action_id, params.get("crafter") or target_id, str(params["detail"]), str(params.get("option") or ""), str(params.get("essence") or ""))
    return craft.view(world, content, person, action_id, target_id)


MENU_VIEWS["craft"] = craft_view


def make_view(player_id: str, params: dict) -> dict:
    """The Make window (making.view): the recipes the character's class works, with what each needs from the pack and the market. With `detail` a recipe's id, that recipe in full (making.detail).
    Reads only."""
    from . import making
    world, content, person = _viewer(player_id)
    if params.get("detail"):
        return making.detail(world, content, person, str(params["detail"]))
    return making.view(world, content, person)


MENU_VIEWS["make"] = make_view


def quests_view(player_id: str, params: dict) -> dict:
    """The Quest board window (quests.view): the quests the guild posts for the character's rank, the ones they have taken with their progress, and the last few that ended. Reads only."""
    from . import monster_player, quests
    world, content, person = _viewer(player_id)
    if monster_player.is_monster(person):
        raise ValueError("a monster takes no jobs from the guild")
    return quests.view(world, content, person)


MENU_VIEWS["quests"] = quests_view


def reclass_view(player_id: str, cls: str = "") -> dict:
    """The Reclass menu of the guild desk (reclass.desk_rows): {"rows", "open" (how many can be taken now), "purse"}. With `cls`, also that class's card ({"preview"}) for a row that
    cannot be taken now, which the page shows read-only. Reads only; a monster has no desk."""
    from . import monster_player, progression, reclass
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        return {"error": "There is no character in play."}
    person = world.npcs[person_id]
    if monster_player.is_monster(person):
        return {"error": "A monster has no guild desk."}
    rows = reclass.desk_rows(world, content, person)
    out = {"rows": rows, "open": sum(1 for r in rows if r["eligible"]), "purse": round(person.wealth, 1), "caste": (content.classes.get(person.cls) or {}).get("caste", ""),
           "intro": next((a.get("help", "") for a in content.actions.values() if a.get("target") == "class_to_take" and a.get("effects", {}).get("lesson")), "")}
    if cls:
        if cls not in {r["id"] for r in rows}:
            return {"error": "That class is not on the desk's list."}
        out["preview"] = progression.preview(world, content, person, cls)
    return out
