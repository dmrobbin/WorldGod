"""The Depths: four floors where a player's monster begins (docs/LABYRINTHS.md, step L3).

A new monster wakes in the rest area of the F floor. Below it lie four floors, F, E, D and C. Each floor is a dungeon of line monsters of its rank (a labyrinth theme,
content/dungeons.yaml `labyrinth_themes`), with no chests and no treasure, made fresh every day; each has a rest area (a small place of its own) and a warden, the
strongest stage of the floor's rank at the top level of the rank, who keeps the way down. A monster may go into the floor as often as it likes, and leave it at any room that
is not sealed: the rooms it cleared stay cleared until the day turns, then the floor refills with a new layout. It may challenge the warden as often as it likes too: a
loss is a fall, as in any fight. Beating the warden opens the next floor's rest area; beating the C warden is the way out to the surface (a screen that says so, for now).

Nothing here is in the world. A floor is made from (the world's seed, the day, the rank) and is never kept: only the monster's own small record is (`person.depths`):

    {"floor": 0..3,            the floor it is on (an index into the config's floors)
     "day": int,               the day its cleared rooms are for
     "cleared": [room numbers], the rooms of today's floor that it has cleared
     "floor_cleared": bool,    today's floor boss has fallen
     "wardens": ["F", ...],    the wardens it has beaten
     "emerged": bool,          it beat the C warden and is on the surface
     "told": bool}             the emergence screen has been seen

A monster with that record is in no place of the world (`locations.place_index` leaves it out), and no CPU ever hears of it: the run is an instance (instance.py, kind
"depths"), settled through `expedition.run` with a labyrinth policy. A world with no monster player never touches any of this, so its runs do not move.
"""
from __future__ import annotations

import random

from . import dungeon, expedition, instance, schedule
from .model import Dungeon, Event, Party, Room
from .names import title_case

_FLOORS: dict = {}   # (id(content), seed, day, rank) -> the floor's Dungeon (made from those and nothing else, so it may be kept)


# --- who is below, and which floor -------------------------------------------------------------------------------------------------------

def is_below(person) -> bool:
    """Whether a player's monster is in the Depths now (it has a record and has not come out)."""
    state = getattr(person, "depths", None)
    return bool(state) and not state.get("emerged")


def has_depths(person) -> bool:
    return bool(getattr(person, "depths", None))


def ranks(content) -> list[str]:
    """The floors' ranks, top to bottom (config depths.floors, in order)."""
    return list(content.config["depths"]["floors"])


def floor_cfg(content, rank: str) -> dict:
    return content.config["depths"]["floors"][rank]


def rank_of(content, person) -> str:
    return ranks(content)[min(int(person.depths.get("floor", 0)), len(ranks(content)) - 1)]


def today(world, content) -> int:
    return world.cycle // schedule.day_beats(content)


def begin(world, content, person) -> None:
    """A monster that begins in the Depths wakes in the F floor's rest area."""
    person.depths = {"floor": 0, "day": today(world, content), "cleared": [], "floor_cleared": False, "wardens": [], "emerged": False, "told": False}
    from . import locations
    locations.invalidate(world)


def refill(world, content, person) -> None:
    """A new day: the floor the monster is on has refilled (its rooms are no longer cleared). Nothing happens on the same day."""
    state = person.depths
    day = today(world, content)
    if state.get("day") != day:
        state["day"], state["cleared"], state["floor_cleared"] = day, [], False


def next_refill(world, content, beat: int) -> int:
    """The beat the floors refill: the next day boundary (00:00) after `beat`."""
    day = schedule.day_beats(content)
    return (beat // day + 1) * day


def refill_rest_refusal(world, content, person, beat: int) -> str:
    """"" if a monster in the Depths may rest until the floors refill, else why not. The rule: there has to be something to wait for, which is a floor with a room cleared
    (or finished) today. A floor nothing has touched is still fresh, and a new day has refilled it already (so exactly at refill time it is fresh too)."""
    if not is_below(person):
        return "you are not in the Depths"
    if person.fall:
        return "your fall waits on you"
    if person.away or person.trip is not None or person.shift:
        return "you are busy"
    if person.asleep_until >= 0:
        return "you are asleep"
    state = person.depths
    if state.get("day") != beat // schedule.day_beats(content) or (not state.get("cleared") and not state.get("floor_cleared")):
        return "today's floor is still fresh"
    return ""


def rest_until_refill(world, content, person, beat: int) -> dict:
    """Rest in the rest area until the floors refill: a rest (a held hour-share, as `rest_open` gives in the rest area) for every hour left to the boundary, so hit points and mana come back
    by the rest rules over the span (a quarter an hour, never more than full), and the person gets up at 00:00 on the new day. Returns {"rest_until": clock}."""
    from . import activities, costs, sleeping
    beats = next_refill(world, content, beat) - beat
    cfg = sleeping.rest_hour(content)
    hours = beats / max(1, costs.beats_of(content, "rest_open"))
    out = activities.begin(world, content, person, "rest", beats, "Resting until the floors refill", "", paid=0.0, heal=cfg["heal"] * hours, mana=cfg["mana"] * hours,
                           said="gets up as the floors refill.")
    world.events.append(Event(cycle=beat, kind="sleep", actor=person.id, action="rest",
                              text=f"{person.name} settles in the rest area, until the floors refill at {out['until']}."))
    return {"rest_until": out["until"], "beats": beats}


# --- the floors and the wardens -----------------------------------------------------------------------------------------------------------

def themes_of(content, rank: str) -> list[str]:
    return sorted(tid for tid, theme in (content.dungeons.get("labyrinth_themes") or {}).items() if theme.get("rank") == rank)


def theme_for(world, content, rank: str, day: int) -> str:
    """The theme a floor has on a day: one of its rank's labyrinth themes, drawn from the world's seed, the day and the rank (the same for everyone in the world)."""
    return random.Random(f"{world.seed}:depths:{day}:{rank}").choice(themes_of(content, rank))


def floor_dungeon(world, content, rank: str, day: int) -> Dungeon:
    """The floor of a rank on a day: a dungeon of its theme at the floor's strength, its monsters at the floor's level, and no coin or treasure anywhere in it."""
    key = (id(content), world.seed, day, rank)
    made = _FLOORS.get(key)
    if made is not None:
        return made
    cfg = floor_cfg(content, rank)
    theme = theme_for(world, content, rank, day)
    spend = dungeon.spend_for(content.config["dungeons"], float(cfg["strength"]))
    floor = dungeon.generate(content, theme, spend, world.seed, f"depths-{rank}-{day}", foe_level=int(cfg["foe_level"]))
    floor.treasury = 0.0
    pace = float(cfg.get("pace", 1.0))   # config depths.floors.<rank>.pace: the foes' hit points and blows as a share of what the stage has at its level (a hunt's `pace`)
    for room in floor.rooms:
        for foe in (room, *getattr(room, "adds", ())):
            foe.coin, foe.hoard = 0.0, False
            foe.hp, foe.attack = foe.hp * pace, foe.attack * pace
        if room.kind == "treasure":
            room.label = "an empty vault" if room.locked else "an empty chamber"
    if len(_FLOORS) > 64:
        _FLOORS.clear()
    _FLOORS[key] = floor
    return floor


def _power(content, line_id: str, index: int, level: int) -> float:
    from . import wild
    made = wild._template(content, line_id, index, level)
    return float(made.max_hp * made.attack)


def warden_of(content, rank: str) -> dict:
    """The stage that keeps a floor's way down: config depths.floors.<rank>.warden ("line/stage"), or the strongest stage of the rank by hit points times blow at the warden's level.
    {"line", "stage", "label", "level", "rank"}."""
    cfg = floor_cfg(content, rank)
    level = int(cfg["warden_level"])
    named = str(cfg.get("warden") or "")
    if named:
        line_id, _, stage_id = named.partition("/")
    else:
        best = None
        for lid in sorted(content.monsters):
            for index, stage in enumerate(content.monsters[lid]["stages"]):
                if stage.get("rating") == rank:
                    power = _power(content, lid, index, level)
                    if best is None or power > best[0]:
                        best = (power, lid, stage["id"])
        if best is None:
            raise ValueError(f"no monster stage is rated {rank}")
        line_id, stage_id = best[1], best[2]
    stage = next(st for st in content.monsters[line_id]["stages"] if st["id"] == stage_id)
    return {"line": line_id, "stage": stage_id, "label": title_case(str(stage.get("label", stage_id)).replace("_", " ")), "level": level, "rank": stage.get("rating", rank)}


def warden_dungeon(world, content, rank: str) -> Dungeon:
    """The warden's hall: one sealed room, with the warden alone in it (no retreat, and no one to stand with it). It exists only for the fight."""
    warden = warden_of(content, rank)
    room = dungeon._line_room(content, {"line": warden["line"], "stage": warden["stage"], "level": warden["level"], "label": f"the {warden['label']} warden"}, "boss")
    room.label, room.locked, room.coin, room.hoard = f"the {warden['label']} warden", True, 0.0, False
    return Dungeon(id=f"depths-{rank}-warden", theme=f"depths_{rank.lower()}_warden", god="", spend=0.0, strength=1.0, seed=world.seed, rooms=[room], rank=rank, created=world.cycle)


def _rooms_left(floor: Dungeon, cleared) -> int:
    return len([i for i, room in enumerate(floor.rooms) if room.kind not in ("start", "camp", "treasure") and i not in set(cleared)])


# --- what the page is told ------------------------------------------------------------------------------------------------------------------

def _text(content, rank: str, key: str) -> str:
    value = (content.config["depths"].get("text") or {}).get(key) or ""
    if isinstance(value, dict):
        value = value.get(rank, "")
    return str(value).replace("{rank}", rank)


def wake_text(content) -> str:
    return _text(content, "F", "wake")


def can_enter(world, content, person, what: str) -> str:
    """"" if the monster may go down a floor now (what is "floor" or "warden"), else why not, in words."""
    if not is_below(person):
        return "you are not in the Depths"
    if person.fall:
        return "your fall waits on you"
    if person.away or person.trip is not None or person.shift:
        return "you are busy"
    if person.asleep_until >= 0:
        return "you are asleep"
    refill(world, content, person)
    if what == "floor":
        floor = floor_dungeon(world, content, rank_of(content, person), person.depths["day"])
        if person.depths.get("floor_cleared") or not _rooms_left(floor, person.depths["cleared"]):
            return "this floor is cleared for today: it refills tomorrow"
        return ""
    if what == "warden":
        return ""
    return f"{what!r} is not somewhere to go"


def view(world, content, person) -> dict | None:
    """What the page shows of the Depths: where the monster is, today's floor, the warden (shown before it is faced), the choices the rest area gives, and the way out when it has come."""
    state = getattr(person, "depths", None)
    if not state:
        return None
    from . import costs, monster_player, sleeping
    order = ranks(content)
    if state.get("emerged"):
        return {"emerged": True, "told": bool(state.get("told")), "floors": [{"rank": r, "state": "beaten"} for r in order],
                "text": _text(content, "C", "emerge"), "title": "You come out into the light"}
    refill(world, content, person)
    rank = rank_of(content, person)
    cfg = floor_cfg(content, rank)
    floor = floor_dungeon(world, content, rank, state["day"])
    theme = dungeon.theme_of(content, floor.theme)
    fights = [r for r in floor.rooms if r.kind in ("encounter", "boss")]
    cleared = set(state["cleared"])
    left = _rooms_left(floor, cleared)
    total = len([r for r in floor.rooms if r.kind not in ("start", "camp", "treasure")])
    warden = warden_of(content, rank)
    nxt = order[state["floor"] + 1] if state["floor"] + 1 < len(order) else None
    why_floor, why_warden = can_enter(world, content, person, "floor"), can_enter(world, content, person, "warden")
    species = monster_player.species_view(world, content, person)
    ready = [c for c in species["choices"] if c["ready"]]
    why_evolve = sleeping.can_sleep(world, content, person, "depths", world.cycle + 1) if ready else ""
    next_day = next_refill(world, content, world.cycle)
    refill_beats = max(1, next_day - world.cycle)
    why_refill = refill_rest_refusal(world, content, person, world.cycle)
    return {
        "emerged": False, "floor": state["floor"] + 1, "floors": [{"rank": r, "state": ("beaten" if r in state["wardens"] else "here" if r == rank else "ahead")} for r in order],
        "rank": rank, "name": f"The {rank} floor", "rest": {"name": f"The {rank} rest area", "text": _text(content, rank, "rest")},
        "wake": wake_text(content) if not state.get("woke_told") else "",
        "today": {"theme": theme.get("label", floor.theme), "rooms": total, "left": left, "cleared": max(0, total - left), "fights": len(fights), "done": bool(state.get("floor_cleared")) or not left,
                  "foe_level": int(cfg["foe_level"]), "refills": schedule.calendar_at(next_day, content).clock,
                  "run": costs.duration_label(max(1, instance_beats(content, left)), content)},
        "warden": {**warden, "stage_label": warden["label"], "preview": f"{warden['label']}, rank {warden['rank']}, level {warden['level']}",
                   "leads_to": f"The {nxt} floor" if nxt else "The surface", "run": costs.duration_label(instance_beats(content, 1), content)},
        "actions": {"rest_refill": {"eligible": not why_refill, "reason": why_refill[:1].upper() + why_refill[1:], "beats": refill_beats, "wait": costs.duration_label(refill_beats, content),
                                    "label": f"Rest {costs.duration_label(refill_beats, content)} until the floors refill ({schedule.calendar_at(next_day, content).clock})"},
                    "floor": {"eligible": not why_floor, "reason": why_floor},
                    "warden": {"eligible": not why_warden, "reason": why_warden},
                    "rest": {"eligible": not (person.asleep_until >= 0), "reason": "you are asleep" if person.asleep_until >= 0 else ""}},
        "evolve": {"ready": bool(ready), "available": bool(ready) and not why_evolve, "reason": why_evolve if ready else "",
                   "choices": [{**{k: c[k] for k in ("to", "label", "rating", "branch", "description", "growth", "grants")}, "body": _body_change(world, content, person, c["to"])} for c in ready],
                   "count": int(content.config.get("monsters", {}).get("mutations_per_evolution", 1)),
                   "evolving": person.asleep_until >= 0 and state.get("evolving_until", -1) > world.cycle,
                   "report": state["report"] if state.get("report") and not state.get("report_told") and person.asleep_until < 0 else None,
                   "text": (f"You are ready to evolve into {', '.join(c['label'] for c in ready)}." if ready else
                            (f"To evolve: {'; '.join(species['choices'][0]['missing'])}." if species["choices"] and species["choices"][0]["missing"] else
                             ("You are at the end of your line." if species["top"] else "Nothing to evolve into yet."))),
                   "to": [c["to"] for c in ready]},
    }


def _body_change(world, content, person, to: str) -> dict:
    """What taking a path does to the body, for the path screen: the slots it opens and closes, and the parts it would leave without a slot."""
    from . import monster_player
    sim, _made, _options, _done = monster_player._try(world, content, person, to, [])
    c = monster_player._changes(world, content, person, sim, [])
    return {"opened": c["slots_opened"], "closed": c["slots_closed"], "moved": c["parts_moved"], "stray": c["parts_stray"]}


def instance_beats(content, rooms: int) -> int:
    """How long a run through `rooms` rooms takes: config dungeons.time, as a dungeon's own does."""
    cfg = (content.config.get("dungeons") or {}).get("time") or {}
    return max(int(cfg.get("min_beats", 6)), int(cfg.get("beats_per_room", 3)) * max(1, rooms))


# --- going down ------------------------------------------------------------------------------------------------------------------------

def enter(world, content, person, what: str, n: int) -> dict:
    """The monster goes into the floor or the warden's hall at beat `n` (cycle._enter): it is away while the run takes its time, then the run is played out (finish_run). Returns
    {"outcome": "away", ...} or {"outcome": "refused", "reason": ...}."""
    why = can_enter(world, content, person, what)
    if why:
        return {"outcome": "refused", "reason": why}
    state = person.depths
    woke(person)   # the waking words were read; they are not shown again once the first descent is made
    rank = rank_of(content, person)
    if what == "floor":
        floor = floor_dungeon(world, content, rank, state["day"])
        beats = instance_beats(content, _rooms_left(floor, state["cleared"]))
    else:
        floor = warden_dungeon(world, content, rank)
        beats = instance_beats(content, 1)
    party = Party(id=f"{person.id}-depths-{n}", members=[person.id], region=person.region)
    world.parties[party.id] = party
    instance.send(world, content, party, [person], floor, n, "depths", {"person": person.id, "n": n, "what": what, "rank": rank, "day": state["day"]}, beats=beats)
    world.events.append(Event(cycle=n, kind="depths", actor=person.id, action="enter",
                              text=f"{person.name} goes down into the {rank} floor." if what == "floor" else f"{person.name} goes to face the {warden_of(content, rank)['label']} warden."))
    return {"outcome": "away", "what": what, "party": party.id, "return_at": n + beats}


def finish_run(world, content, rec: dict) -> dict:
    """The monster's time below is up (instance.come_back): play the run out now and settle it, as a dungeon's is (dungeon_choices.finish_run), for the labyrinth: the cleared rooms
    are kept for the day, bio-mass is taken from the foes beaten, the experience is paid, and a warden's fall opens the way down."""
    import random as _random
    payload = rec["payload"]
    person = world.npcs.get(payload["person"])
    party = world.parties[rec["party"]]
    n = world.cycle
    what, rank = payload["what"], payload["rank"]
    state = person.depths if person is not None else {}
    if what == "floor":
        floor = floor_dungeon(world, content, rank, payload["day"])
        cleared = set(state.get("cleared", [])) if state.get("day") == payload["day"] else set()
        cause, where = f"from wounds taken on the {rank} floor of the Depths", f"You fell on the {rank} floor of the Depths."
    else:
        floor = warden_dungeon(world, content, rank)
        cleared = set()
        warden = warden_of(content, rank)
        cause, where = f"from the {warden['label']} warden of the Depths", f"You fell to the {warden['label']} warden."
    lab = {"cleared": cleared, "cause": cause, "where": where}
    rng = _random.Random(f"{world.seed}:depths:{payload['person']}:{payload['n']}")
    try:
        record = expedition.run(world, content, floor, party, rng, cycle=n, policy={"labyrinth": lab, "chests": "skip", "camp": "use"})
    finally:
        instance.leave(world, party.id)
        world.parties.pop(party.id, None)
    record["away"] = {"entered": rec["entered"], "returned": n, "beats": n - rec["entered"]}
    record["entered_by"] = payload["person"]
    record["theme"] = floor.theme
    record["depths"] = {"what": what, "rank": rank}
    record["loot"] = {}   # nothing is carried out of the Depths (a monster has no pack); the foes' bio-mass and experience are the reward
    party.stash.clear()
    if person is None or record.get("outcome") in ("refused", "closed"):
        record["reason"] = "; ".join(record.get("log", [])) or "the floor is closed"
        return record
    gained = sum(float(content.config["depths"]["biomass_per_kill"].get(r, 0.0)) for r in record.get("kills", []))
    if gained and person.power > 0:
        person.biomass += gained
    record["biomass"] = round(gained, 2)
    outcome = record.get("outcome")
    order = ranks(content)
    if what == "floor":
        state["day"], state["cleared"] = payload["day"], sorted(lab["cleared"])
        if outcome == "cleared":
            state["floor_cleared"] = True
    elif outcome == "cleared" and person.power > 0:
        state.setdefault("wardens", []).append(rank)
        if state["floor"] + 1 < len(order):
            state["floor"] += 1
            state["day"], state["cleared"], state["floor_cleared"] = today(world, content), [], False
            record["opened"] = order[state["floor"]]
            world.events.append(Event(cycle=n, kind="depths", actor=person.id, text=f"{person.name} beats the {warden['label']} warden and goes down to the {order[state['floor']]} floor."))
        else:
            state["emerged"], state["told"] = True, False
            record["emerged"] = True
            world.events.append(Event(cycle=n, kind="depths", actor=person.id, text=f"{person.name} beats the {warden['label']} warden and comes out into the light."))
            from . import locations
            locations.invalidate(world)
    from .cycle import _grant_xp
    _grant_xp(world, content, n, only={person.id})   # a level it earns shows at once (levelup.py)
    return record


def told(world, content, person) -> None:
    """The emergence screen has been read."""
    if has_depths(person):
        person.depths["told"] = True


def woke(person) -> None:
    """The waking words have been shown once."""
    if has_depths(person):
        person.depths["woke_told"] = True


def goals(world, content, person) -> list:
    """The next sensible steps for a monster in the Depths, the most pressing first: [{"id", "text", "step"}]. Hurt, it rests; else it clears the floor; a cleared floor leaves the warden."""
    from .healing import wounds
    rank = rank_of(content, person)
    hp, most = wounds(world, person)
    out = []
    from . import monster_player, sleeping
    ready = [c for c in monster_player.species_view(world, content, person)["choices"] if c["ready"]]
    if ready and not sleeping.can_sleep(world, content, person, "depths", world.cycle + 1):
        out.append({"id": "evolve", "text": f"You are ready to evolve into {' or '.join(c['label'] for c in ready)}", "step": {"kind": "depths", "what": "evolve", "label": "Evolve"}})
    if most > 0 and hp < most * 0.6:
        out.append({"id": "rest", "text": "You are hurt. Rest before you go on", "step": {"kind": "depths", "what": "sleep", "label": "Sleep here"}})
    if not can_enter(world, content, person, "floor"):
        out.append({"id": "floor", "text": f"Clear the {rank} floor: each foe you beat feeds you and teaches you", "step": {"kind": "depths", "what": "floor", "label": f"Go down into the {rank} floor"}})
    warden = warden_of(content, rank)
    out.append({"id": "warden", "text": f"Face the {warden['label']} warden when you are ready to go deeper", "step": {"kind": "depths", "what": "warden", "label": f"Face the {warden['label']} warden"}})
    return out
