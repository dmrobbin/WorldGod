"""A live session: one world the studio holds in memory and advances a few cycles at a time.

After each advance, the studio shows what changed in that window: who gained or lost power, who took
land, who fell, how the population and stock moved, and what the people involved were doing.
"""
from __future__ import annotations

import threading
import time

from . import playerview, retention, schedule
from .cycle import run_cycle
from .content import build_world, load_content
from .gear import KINDS, count
from .model import Event
from .scenarios import SCENARIOS

_state: dict = {"world": None, "content": None, "scenario": None, "seed": None, "history": [],
                "paused": False, "players": {}, "prompts": {}, "answers": [], "characters": {}, "queued": {},
                "picks": {}, "enters": {}, "moves": {}, "trimmed": False}
# One cycle at a time. Progress is read without the lock, so the page can still poll while a cycle runs.
_lock = threading.RLock()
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
    "treasure", "encounter", "camp", "travel", "sleep",
})


def category(kind: str) -> str:
    """'minor' for routine events, 'major' for everything else."""
    return "minor" if kind in MINOR_KINDS else "major"


def current():
    return _state["world"], _state["content"]


def start(content_dir, seed: str, scenario: str):
    content = load_content(content_dir)
    world = build_world(content, seed)
    _state.update(world=world, content=content, scenario=scenario, seed=seed, history=[],
                  characters={}, queued={}, prompts={}, answers=[], picks={}, enters={}, moves={}, trimmed=False)
    return world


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
         "text": e.text, "who": _label(world, e.actor) if e.actor else ""}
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
    return {**_progress, "log": list(_progress["log"]), "paused": _state["paused"], "prompts": pending_prompts()}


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
    if prompt.get("kind") == "pick":  # the answer goes to the cycle as a pick intent
        _state["picks"].setdefault(player_id, []).append({"id": prompt_id, "choice": option})
    world = _state["world"]
    record = {"cycle": (world.cycle + 1) if world else 0, "player": player_id, "prompt": prompt_id, "option": option}
    _state["answers"].append(record)
    return record


def create_character(player_id: str, spec: dict) -> dict:
    """Make the player's character in the current world, in the capital (or the first region if there is none)."""
    from . import creation
    world, content = current()
    if world is None:
        raise ValueError("start a session first")
    if player_id in _state["characters"] and _state["characters"][player_id] in world.npcs:
        raise ValueError("this player already has a character")
    spec = {"level": 3, **spec}  # level 1 has power exactly at the death threshold; adventurers start at 3 to 5
    region = "capital" if "capital" in world.regions else sorted(world.regions)[0]
    person_id = creation.next_character_id(world, player_id)  # never an id a dead or scattered person holds
    # A character made with no gear named starts in the basic kit of their class, as every new adventurer does
    # (make_into only wears what the spec names, so without this a created character had nothing to wear or to commission against).
    if not spec.get("gear") and spec.get("classes") and spec["classes"][-1] in content.classes:
        spec["gear"] = creation.starting_kit(content, spec["classes"][-1])  # the class they end creation in, which is what they wear it as
    person, report = creation.make_into(world, content, spec, person_id=person_id, region=region, player_id=player_id)
    _state["characters"][player_id] = person.id
    purse = content.config["economy"]["starting_coin"]  # the same start every CPU human gets, recorded in the ledger
    if person.wealth < purse:
        world.coin_minted += purse - person.wealth
        person.wealth = purse
    from .seat import Seat
    world.settings.setdefault("seats", {}).setdefault(player_id, Seat())  # where this player's combat turns wait
    return {"id": person.id, "name": person.name, "cls": person.cls, "region": person.region, "report": report}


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
    entry = next((e for e in player_menu(world, content, person)
                  if e["action"] == action_id and e["target"] == target_id), None)
    if entry is None:
        raise ValueError("that is not on the menu")
    if not entry["eligible"]:
        raise ValueError(entry["reason"] or "that cannot be done now")
    _touch(player_id)
    _state["queued"][player_id] = Intent(actor_id=person_id, kind="action", action_id=action_id,
                                         target_id=target_id, timestamp=0.5, source="player", player_id=player_id)
    return {"queued": action_id, "target": target_id}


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
    if person.held or person.stand_in:
        raise ValueError("a character who is logged off or standing in cannot do that")
    if person.shift or person.trip or person.asleep_until >= 0:
        raise ValueError("they are busy")
    entry = next((e for e in player_menu(world, content, person) if e["action"] == action_id and e["target"] == target_id), None)
    if entry is None:
        raise ValueError("that is not on the menu")
    if entry["time"]["kind"] != "instant":
        raise ValueError("that takes time: choose it as an action instead")
    if not entry["eligible"]:
        raise ValueError(entry["reason"] or "that cannot be done now")
    _touch(player_id)
    intent = Intent(actor_id=person_id, kind="action", action_id=action_id, target_id=target_id, timestamp=0.5, source="player",
                    player_id=player_id, payload={"choices": dict(choices or {})})
    with _lock:
        seq = inputlog.record_instant(world, intent)
        made = apply_instant(world, content, intent, seq)
        rows = _event_rows(world, made)
        if _state["history"]:  # the log the page shows for the last beat gains what the counter did
            _state["history"][-1]["events"].extend(rows)
    return {"events": rows, "beat": world.cycle, "seq": seq}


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
    world, content = current()
    if world is None:
        return {"started": False}
    person_id = _state["characters"].get(player_id)
    if person_id is None:
        return {"started": True, "character": None, "fallen": False}
    if person_id not in world.npcs:
        return {"started": True, "character": None, "fallen": person_id in world.dead}
    person = world.npcs[person_id]
    queued = _state["queued"].get(player_id)
    return {
        "started": True, "fallen": False, "cycle": world.cycle, "time": _time_block(world),
        "character": {"id": person.id, "name": person.name, "cls": person.cls, "level": person.level,
                      "region": person.region, "power": round(person.power, 1), "wealth": round(person.wealth, 1)},
        "numbers": playerview.numbers(world, content, person),
        "equipment": playerview.equipment(world, content, person),
        "pending_levy": playerview.pending_levy(world, content, person),
        "location": playerview.location(world, content, person, world.cycle) if world.sites else None,
        "menu": player_menu(world, content, person),
        "queued": {"action": queued.action_id, "target": queued.target_id} if queued else None,
        "prompts": [p for p in pending_prompts() if p["player"] == player_id],
        "last_cycle": _last_cycle_for(person.id),
        "entering": (_state["enters"].get(player_id).payload if _state["enters"].get(player_id) else None),
    }


def _seat_of(player_id: str):
    world = _state["world"]
    if world is None:
        return None
    return world.settings.get("seats", {}).get(player_id)


def combat_view(player_id: str) -> dict:
    """Whether a fight is waiting on this player's turn, and what they can choose."""
    seat = _seat_of(player_id)
    if seat is None or seat.waiting_for is None or seat.view is None:
        return {"waiting": False}
    return {"waiting": True, **seat.view}


def combat_act(player_id: str, action: dict) -> dict:
    """Send the player's answer to whatever is waiting on them: a turn in a fight (a blow on a target in reach, a potion
    for someone in reach, brace, or retreat where the fight allows it), or a dungeon room's question (fight or retreat,
    the camp kit, the chests). Each answer is checked against what the page was offered. An ability is taken only when the
    turn lists it as usable and the target is in its reach: the fight looks an ability up by the id it is given, so an id
    the turn did not offer would fail inside the beat."""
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
        if kind not in ("blow", "ability", "brace", "retreat", "potion"):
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
        if kind == "ability":
            ability = next((a for a in view.get("abilities", []) if a.get("id") == action.get("ability")), None)
            if ability is None:
                raise ValueError("that ability is not one this character has in this fight")
            if not ability.get("usable"):
                raise ValueError(f"this character cannot use {ability.get('label', 'that ability')} right now")
            if action.get("target") not in ability.get("targets", []):
                raise ValueError("that target is not in reach of the ability")
    # The answer is in. The page stops offering it now, so a second click is refused rather than answering the next turn.
    seat.view = None
    seat.act(dict(action))
    return {"sent": kind}


CASTE_LABELS = {"noble": "Noble", "laborer": "Labor", "combat": "Combat"}


def skill_browse(caste: str | None = None, tier: str | None = None, cls: str | None = None,
                 skill: str | None = None) -> dict:
    """The skill book, one step at a time: the castes; then a caste's tiers; then a tier's classes; then a class's
    skills (its family's shared spine and its own branch); then one skill's details."""
    from . import skilltree
    from .content import load_content
    from pathlib import Path
    world, content = current()
    if content is None:
        content = load_content(Path(__file__).resolve().parents[2] / 'content')
    if skill is not None:
        spec = content.skills.get(skill)
        if spec is None:
            raise ValueError(f"there is no skill called {skill}")
        return {"skill": skilltree._node(content, skill, spec)}
    if cls is not None:
        if cls not in content.classes:
            raise ValueError(f"there is no class called {cls}")
        family = content.classes[cls].get("family", "")
        branch = skilltree.class_branch(content, cls)
        return {"class": {"id": cls, "label": branch["label"], "tier": branch["tier"], "family": family,
                          "spine": skilltree.spine(content, family), "branch": branch}}
    if caste is not None and tier is not None:
        classes = [{"id": cid, "label": cid.replace("_", " ").title(), "family": c.get("family", "")}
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
    runs = [r for r in world.expeditions if str(r.get("party", "")).startswith(person_id + "-party-")]
    if not runs:
        return {"run": None}
    run = runs[-1]
    return {"run": {"dungeon": run.get("dungeon"), "theme": run.get("theme"), "cycle": run.get("cycle"),
                    "outcome": run.get("outcome"), "members": run.get("members", []),
                    "rooms": run.get("rooms", [])}}


def tree_view(player_id: str) -> dict:
    """The skill screen's data for a player's character: the family's spine, the character's class branch, and what
    the character has learned. Empty if the player has no character in play."""
    from . import skilltree
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        return {"tree": None}
    person = world.npcs[person_id]
    family = content.classes[person.cls].get("family", "")
    spine = [{**n, **skilltree._state_of(world, content, person, n, set(person.skills), {})}
             for n in skilltree.spine(content, family)]
    branch = skilltree.annotate(world, content, person, skilltree.class_branch(content, person.cls))
    return {"tree": {"family": family, "spine": spine, "branch": branch,
                     "progress": skilltree.progress(person)}}


DUNGEON_CHOICES = {"chests": ["open", "skip"], "camp": ["use", "skip"], "loot": ["sell", "keep"]}


def dungeon_options(player_id: str) -> dict:
    """What the player can take into a dungeon now: the open dungeons known where the character is, the people in the
    same region who could go with them, the party size, and the three choices for the run."""
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        return {"dungeons": [], "companions": [], "party": None, "choices": DUNGEON_CHOICES}
    person = world.npcs[person_id]
    from . import ranks
    own_rank = ranks.party_rank(content, [person])
    allowed = ranks.index(content, own_rank)
    from .locations import scope_for

    def why_not(d) -> str:
        if ranks.index(content, d.rank) > allowed:
            return f"rank {d.rank} is above your rank {own_rank}"
        mouth = world.sites.get(f"dungeon:{d.id}")
        if mouth is not None and scope_for(world, person, "venue") == "place" and person.site != mouth.id:
            return "you must be at the mouth of the dungeon to go in"
        return ""

    dungeons = [{"id": d.id, "theme": d.theme, "strength": round(d.strength, 2), "rank": d.rank,
                 "can_enter": not why_not(d), "why_not": why_not(d)}
                for d in world.dungeons.values() if d.status == "open" and person.region in d.known]
    companions = [{"id": o.id, "name": o.name, "cls": o.cls} for o in sorted(world.npcs.values(), key=lambda p: p.id)
                  if o.region == person.region and o.id != person.id and not o.hidden
                  and content.classes.get(o.cls, {}).get("caste") == "combat"]
    party = {"min": content.config["guild"]["min_party"], "max": content.config["dungeons"]["max_party"]}
    return {"dungeons": dungeons, "companions": companions, "party": party, "choices": DUNGEON_CHOICES}


def queue_enter(player_id: str, dungeon_id: str, companion_ids: list, choices: dict) -> dict:
    """Choose the dungeon, the companions and the run's choices. The party goes in during the next cycle."""
    from .cycle import Intent
    options = dungeon_options(player_id)
    if dungeon_id not in {d["id"] for d in options["dungeons"]}:
        raise ValueError("that dungeon is not open to this character")
    chosen = next(d for d in options["dungeons"] if d["id"] == dungeon_id)
    if not chosen["can_enter"]:
        raise ValueError(chosen["why_not"])
    known = {c["id"] for c in options["companions"]}
    for cid in companion_ids:
        if cid not in known:
            raise ValueError(f"{cid} is not in the region to go with them")
    size = 1 + len(companion_ids)
    if not options["party"]["min"] <= size <= options["party"]["max"]:
        raise ValueError(f"a party needs {options['party']['min']} to {options['party']['max']} members")
    for key, value in (choices or {}).items():
        if key not in DUNGEON_CHOICES or value not in DUNGEON_CHOICES[key]:
            raise ValueError(f"{key}={value!r} is not a choice for the run")
    person_id = _state["characters"][player_id]
    _state["enters"][player_id] = Intent(
        actor_id=person_id, kind="enter", timestamp=0.5, source="player", player_id=player_id,
        payload={"dungeon": dungeon_id, "companions": list(companion_ids), "choices": dict(choices or {})})
    return {"entering": dungeon_id, "companions": list(companion_ids), "choices": dict(choices or {})}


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
        legs, why = travel.plan(world, content, person, to)
        if legs is None:
            raise ValueError(why)
    _touch(player_id)
    _state["moves"][player_id] = Intent(actor_id=person_id, kind="move", timestamp=0.5, source="player", player_id=player_id,
                                        payload={"to": dict(to)})
    return {"moving": dict(to), "beats": 0 if to.get("type") == "stop" else sum(leg[2] for leg in legs)}


def queue_sleep(player_id: str, at: str) -> dict:
    """Choose to go to bed, "inn" or "home", or {"at": "wake"} to wake early, for the next beat. A pending move is replaced: a person
    does one of them. The fee is taken when the beat runs."""
    from .cycle import Intent
    from . import sleeping
    world, content = current()
    person_id = _state["characters"].get(player_id)
    if world is None or person_id not in world.npcs:
        raise ValueError("this player has no character in play")
    person = world.npcs[person_id]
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
        kind = "sleep"
    _touch(player_id)
    _state["moves"][player_id] = Intent(actor_id=person_id, kind=kind, timestamp=0.5, source="player", player_id=player_id, payload={"at": at})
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
    world.settings.setdefault("seats", {}).setdefault(player_id, Seat())
    _touch(player_id)
    return {"id": npc_id, "name": world.npcs[npc_id].name}


def abandon_character(player_id: str) -> dict:
    from . import playerchar
    world, _ = current()
    reason = playerchar.abandon(world, player_id)
    if reason:
        raise ValueError(reason)
    _state["characters"].pop(player_id, None)
    return {"abandoned": True}


def log_off_character(player_id: str) -> dict:
    """Log off in a town: the character is held and saved, so it costs nothing until the player returns."""
    from . import playerchar, saves
    world, _ = current()
    reason = playerchar.log_off(world, player_id)
    if reason:
        raise ValueError(reason)
    saved = saves.save(world, f"{player_id}-character")
    return {"held": True, "saved": str(saved)}


def log_on_character(player_id: str) -> dict:
    from . import playerchar
    world, _ = current()
    reason = playerchar.log_on(world, player_id)
    if reason:
        raise ValueError(reason)
    _touch(player_id)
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
    world, content = current()
    if world is None:
        return []
    out = []
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        if person.controlled_by or not is_human(world, person) or person.hidden:
            continue
        out.append({"id": person.id, "name": person.name, "cls": person.cls, "region": person.region})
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
    """Run cycles one at a time. Each cycle is recorded in the history with its changes, its events and how long
    it took. The result describes the cycles just run; the page shows only the last one as the current cycle.
    While it runs, progress() says which stage the cycle has reached."""
    world, content = current()
    if world is None:
        raise ValueError("start a session first")
    _sync_pick_prompts()
    _check_stand_ins()
    if pending_prompts():
        _progress.update(state="waiting")
        raise WaitingForPlayer(pending_prompts())
    with _lock:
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
        retention.trim(world)  # a fast-forward keeps only windows of the logs; see retention.py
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
        "cycle": world.cycle,
        "time": _time_block(world),
        "overview": overview(world),
        "history": list(_state["history"]),
        "trimmed": _state["trimmed"],  # True once a fast-forward has trimmed the logs: reports then cover a window
    }
