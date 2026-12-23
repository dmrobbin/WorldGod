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
     "deepest": 0..3,          the furthest floor it has reached (it may walk back to any floor up to this one; a record without it is on its deepest)
     "stash": {rank: {"day", "cleared", "floor_cleared"}},   what it had cleared on the floors it left today (the top-level three are the floor it is on)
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


def deepest_of(state: dict) -> int:
    """The furthest floor a monster has reached (an index). A record from before floors could be walked back to has no `deepest`: it is on its deepest."""
    return max(int(state.get("deepest", 0)), int(state.get("floor", 0)))


def _cfg(content) -> dict:
    return content.config.get("depths") or {}


def walk_beats(content) -> int:
    """How long one floor's walk takes (config depths.walk_minutes, 30 when the content has none): in beats, at least one."""
    from . import costs
    return max(1, round(float(_cfg(content).get("walk_minutes", 30)) / costs.minutes_per_beat(content)))


def begin(world, content, person) -> None:
    """A monster that begins in the Depths wakes in the F floor's rest area."""
    person.depths = {"floor": 0, "deepest": 0, "day": today(world, content), "cleared": [], "floor_cleared": False, "wardens": [], "emerged": False, "told": False}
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


# --- walking between the floors already reached (L5b) ----------------------------------------------------------------------------------------------

def _busy(world, person) -> str:
    if person.fall:
        return "your fall waits on you"
    if person.away or person.trip is not None or person.shift:
        return "you are busy"
    if person.asleep_until >= 0:
        return "you are asleep"
    return ""


def travel_refusal(world, content, person, to: str) -> str:
    """"" if the monster may walk to the rest area of floor `to` (a rank) now, else why not: only a floor it has reached, and not the one it is on."""
    if not is_below(person):
        return "you are not in the Depths"
    order = ranks(content)
    if to not in order:
        return f"{to!r} is not a floor"
    why = _busy(world, person)
    if why:
        return why
    state = person.depths
    if order.index(to) > deepest_of(state):
        return f"you have not reached the {to} floor"
    if order.index(to) == int(state["floor"]):
        return f"you are on the {to} floor"
    return ""


def travel_beats(content, person, to: str) -> int:
    """The walk to floor `to` from the floor the monster is on: config depths.walk_minutes for each floor between."""
    order = ranks(content)
    return walk_beats(content) * max(1, abs(order.index(to) - int(person.depths["floor"])))


def start_walk(world, content, person, to: str, beat: int) -> dict:
    """Set out for the rest area of a floor already reached. The monster is held for the walk (an activity), and arrives at its end: `arrive`."""
    from . import activities
    order = ranks(content)
    beats = travel_beats(content, person, to)
    out = activities.begin(world, content, person, "depths_walk", beats, f"Walking to the {to} rest area", "", to=order.index(to))
    world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="walk", text=f"{person.name} sets out for the {to} rest area, and will be there at {out['until']}."))
    return {"outcome": "away", "what": "travel", "to": to, "return_at": beat + beats}


def _stash(state: dict, content) -> None:
    """Keep what the monster has cleared on the floor it is leaving, for today."""
    order = ranks(content)
    stash = state.setdefault("stash", {})
    stash[order[min(int(state["floor"]), len(order) - 1)]] = {"day": state["day"], "cleared": list(state.get("cleared", [])), "floor_cleared": bool(state.get("floor_cleared"))}


def switch_floor(world, content, person, index: int) -> None:
    """The monster is on floor `index` now: the floor it left keeps its cleared rooms for today, and the one it comes to has what it had cleared there today (or is fresh)."""
    state = person.depths
    order = ranks(content)
    _stash(state, content)
    state["deepest"] = max(deepest_of(state), index)   # before the floor changes: a record without `deepest` is on its deepest
    state["floor"] = index
    day = today(world, content)
    saved = (state.get("stash") or {}).get(order[index])
    if saved and saved.get("day") == day:
        state["day"], state["cleared"], state["floor_cleared"] = day, list(saved["cleared"]), bool(saved["floor_cleared"])
    else:
        state["day"], state["cleared"], state["floor_cleared"] = day, [], False
    state["stash"] = {r: v for r, v in state.get("stash", {}).items() if v.get("day") == day}
    from . import locations
    locations.invalidate(world)


def arrive(world, content, person, shift: dict, beat: int) -> None:
    """The walk is over (activities.finish): the monster stands in the rest area it set out for, with that floor's day as it left it."""
    if not is_below(person):
        return
    index = int(shift["to"])
    order = ranks(content)
    if index > deepest_of(person.depths) or index >= len(order):
        return
    switch_floor(world, content, person, index)
    world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="walk", text=f"{person.name} comes to the {order[index]} rest area."))


# --- hunting one foe from a rest area (L5b) -----------------------------------------------------------------------------------------------------

def hunt_pace(content, rank: str) -> float:
    """The foe's hit points and blows as a share of what its stage has at its level (config depths.hunt.pace by rank; the floor's own pace when none is named)."""
    named = (_cfg(content).get("hunt") or {}).get("pace") or {}
    return float(named.get(rank, floor_cfg(content, rank).get("pace", 1.0)))


def hunt_pool(content, rank: str) -> list[tuple[str, str]]:
    """The (line, stage) a hunt on this floor may find: the stages of the floor's rank that its labyrinth themes hold in their rooms (the boss is not a hunt's), that the wild table
    knows a creature of."""
    seen: dict = {}
    for tid in themes_of(content, rank):
        for mid in content.dungeons["labyrinth_themes"][tid].get("room_monsters") or []:
            if not dungeon.is_line_entry(mid):
                continue
            line_id, stage_id, _level = dungeon.line_entry(content, mid)
            stage = next(st for st in content.monsters[line_id]["stages"] if st["id"] == stage_id)
            if stage.get("rating") == rank and any(spec.get("line") == line_id for spec in content.wild.values()):
                seen[(line_id, stage_id)] = True
    return sorted(seen)


def wild_kind_of(content, line_id: str, stage_id: str) -> str:
    """The wild entry (config wild table) that stands for a line's stage: the one that names the stage, else the line's first."""
    return next((k for k in sorted(content.wild) if content.wild[k].get("line") == line_id and content.wild[k].get("stage") == stage_id),
                next(k for k in sorted(content.wild) if content.wild[k].get("line") == line_id))


def hunt_rep(world, content, person, tag=None) -> dict:
    """The one foe a hunt on this floor finds (drawn from the world's seed, the monster and the beat, or `tag` where a caller has its own beat): a representative as a roadside hunt's, a lone creature at the floor's foe level,
    at the floor's hunt pace, never an elder, never with a group."""
    import random as _random
    from . import wild
    rank = rank_of(content, person)
    cfg = floor_cfg(content, rank)
    rng = _random.Random(f"{world.seed}:depths-hunt:{person.id}:{world.cycle if tag is None else tag}")
    line_id, stage_id = rng.choice(hunt_pool(content, rank))
    kind = wild_kind_of(content, line_id, stage_id)
    rep = wild._member(content, kind, stage_id, int(cfg["foe_level"]), "")
    rep.update({"pace": hunt_pace(content, rank), "band": "near", "warning": "", "adds": [], "surprise": False})
    return rep


def hunt_refusal(world, content, person) -> str:
    if not is_below(person):
        return "you are not in the Depths"
    why = _busy(world, person)
    if why:
        return why
    from .healing import wounds
    hp, most = wounds(world, person)
    if hp < most * content.config["wild"]["hunt"]["hurt_share"]:
        return "you are too hurt to hunt: rest first"
    return ""


def hunt_preview(world, content, person) -> dict:
    """What a hunt here is, before the monster commits: the rank and level of the one foe, how long the search takes, and that the fight can be broken off."""
    from . import costs
    rank = rank_of(content, person)
    cfg = floor_cfg(content, rank)
    beats = costs.beats_of(content, "hunt_wild")
    from . import xp_rules
    level = int(cfg["foe_level"])
    return {"rank": rank, "level": level, "foes": 1, "pace": hunt_pace(content, rank), "search": costs.duration_label(beats, content), "beats": beats,
            "biomass": round(float(content.config["depths"]["biomass_per_kill"].get(rank, 0.0)) * xp_rules.punch_up_biomass(content, person, level), 2),   # what a win pays this monster, the punch-up bonus counted
            "bonus_text": xp_rules.punch_up_text(xp_rules.punch_up_mult(content, person, level)),   # "x1.3 for beating a stronger foe" when the foe is above the monster
            "text": (_cfg(content).get("text") or {}).get("hunt") or "",
            "flee": "You can break off the fight on your turn, and nothing is lost."}


def start_hunt(world, content, person, beat: int) -> dict:
    """Go looking from the rest area: the foe is drawn now and the monster is held for the search (the roadside hunt's own time, config time.durations.hunt_wild); the fight is at its end."""
    from . import activities, costs
    rep = hunt_rep(world, content, person)
    rank = rank_of(content, person)
    beats = costs.beats_of(content, "hunt_wild")
    woke(person)
    person.depths.pop("hunt_result", None)
    out = activities.begin(world, content, person, "hunt", beats, f"Hunting on the {rank} floor", "", rep=rep, began=world.cycle, depths=True)
    world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="hunt", text=f"{person.name} goes hunting on the {rank} floor, and will find something by {out['until']}."))
    return {"outcome": "away", "what": "hunt", "return_at": beat + beats}


def finish_hunt(world, content, person, shift: dict, beat: int) -> None:
    """The search is over: fight the one foe it found, as a roadside hunt does (encounters.settle: the seat, the flight, the experience with the over-level reduction), take the bio-mass
    for it, and keep a short result for the rest area. A loss is a fall."""
    import random as _random
    from . import encounters, fall, wild
    rep, began = shift["rep"], shift["began"]
    rank = rank_of(content, person)
    expected, _plain = wild.fight_xp_parts(content, person, [rep], 1.0)   # what the fight would pay a monster alone (with a pack the fight's own count is used), before it changes the monster's level
    from . import xp_rules
    biomass_mult = xp_rules.punch_up_biomass(content, person, rep["level"])   # the same multiplier on the bio-mass, for a foe above the monster
    rng = _random.Random(f"{world.seed}:depths-hunt:{person.id}:{began}:fight")
    from . import monster_pack as _pack
    crew, kept_levels, shared = _pack.ids_of(person), _pack.levels(person), {}   # the pack fights beside it (monster_pack.py): what is won is shared among those standing
    from . import explore
    carried = explore.take_effects(person, {"fight"})   # what Explore left on the monster lands on it as the fight begins
    arena = {"setup": lambda own, party, foes: [explore.apply_effect(own, e) for e in carried]} if carried else None
    winner = encounters.settle(world, content, person, rep, rng, "{name} finds {foe}.", underground=True, out=shared, arena=arena)
    result = {"foe": rep["label"], "line_label": wild.line_tag(wild.line_label(content, rep.get("line") or ""), rep["label"]), "rank": rep["rating"], "level": rep["level"], "beat": beat, "told": False, "xp": 0.0, "biomass": 0.0}
    if winner == "party":
        gained = _pack.share_biomass(person, [(float(content.config["depths"]["biomass_per_kill"].get(rep["rating"], 0.0)), shared.get("earners") or [person.id], biomass_mult)])
        if gained and person.power > 0:
            person.biomass += gained
        expected = shared.get("gained", {}).get(person.id, expected)   # the player's own share of what the fight paid
        result.update(outcome="won", xp=round(expected, 2), biomass=round(gained, 2))
        if shared.get("bonus", {}).get(person.id, 1.0) > 1.0 + 1e-9:
            result.update(bonus=round(shared["bonus"][person.id], 2), bonus_text=xp_rules.punch_up_text(shared["bonus"][person.id]))
        if crew:
            result["pack"] = [{"id": m.id, "name": m.name, "xp": round(shared.get("gained", {}).get(m.id, 0.0), 2), "died": m.power <= 0} for m in _pack.members(person) if m.id in crew]
        world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="hunt", text=f"{person.name} goes back to the rest area."))
    elif winner == "fled":
        result.update(outcome="fled")
        world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="hunt", text=f"{person.name} breaks off and goes back to the rest area."))
    else:
        result.update(outcome="fell")
        foe = rep["label"].lower()
        if fall.begin(world, content, person, "dungeon", f"beaten by the {foe} on a hunt in the Depths", f"You were beaten by the {foe} on the hunt."):
            world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="hunt", text=f"{person.name} is beaten by the {foe}."))
        else:
            person.hp = 1.0
    if crew and winner != "party":   # a loss or a flight still costs the pack its fallen
        result["pack"] = [{"id": m.id, "name": m.name, "xp": 0.0, "died": m.power <= 0} for m in _pack.members(person) if m.id in crew]
    _pack.bury(world, content, person)
    person.depths["hunt_result"] = result
    from .cycle import _grant_xp
    _grant_xp(world, content, beat, only={person.id, *_pack.ids_of(person)})   # a level it earns shows at once; the pack's members are paid with it
    if crew:
        _pack.level_lines(person, kept_levels)
        _pack.grow(world, content, person, beat)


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


def can_enter(world, content, person, what: str, to: str = "") -> str:
    """"" if the monster may go down a floor now (what is "floor", "warden", "hunt" or "travel" to the floor `to`), else why not, in words."""
    from . import explore
    if what == "choose":
        return explore.choose_refusal(world, content, person, to)
    if what in ("travel", "hunt", "floor", "warden") and is_below(person) and explore.pending(person):
        return "decide what you found first"
    if what == "travel":
        return travel_refusal(world, content, person, to)
    if what == "explore":
        return explore.refusal(world, content, person)
    if what == "hunt":
        return hunt_refusal(world, content, person)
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
        if rank_of(content, person) in person.depths.get("wardens", []):
            return "you have beaten this warden: the way down is open"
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
    from . import wild
    why_refill = refill_rest_refusal(world, content, person, world.cycle)
    deep = deepest_of(state)
    floors = []
    for i, r in enumerate(order):
        why = "" if i == state["floor"] else (travel_refusal(world, content, person, r) if i <= deep else f"you have not reached the {r} floor")
        beats = travel_beats(content, person, r) if i != state["floor"] else 0
        floors.append({"rank": r, "state": "here" if i == state["floor"] else "reached" if i <= deep else "locked", "beaten": r in state["wardens"], "eligible": i != state["floor"] and not why,
                       "reason": why, "walk": costs.duration_label(beats, content) if beats else "",
                       "label": f"Walk to the {r} rest area ({costs.duration_label(beats, content)})" if beats else ""})
    hunt = hunt_preview(world, content, person)
    why_hunt = hunt_refusal(world, content, person)
    from . import explore
    explored = explore.view(world, content, person)
    result = state.get("hunt_result")
    from . import monster_pack as pack
    return {
        "pack": pack.card(world, content, person),
        "emerged": False, "floor": state["floor"] + 1, "deepest": deep + 1, "floors": floors,
        "rank": rank, "name": f"The {rank} floor", "rest": {"name": f"The {rank} rest area", "text": _text(content, rank, "rest")},
        "wake": wake_text(content) if not state.get("woke_told") else "",
        "today": {"theme": theme.get("label", floor.theme), "rooms": total, "left": left, "cleared": max(0, total - left), "fights": len(fights), "done": bool(state.get("floor_cleared")) or not left,
                  "foe_level": int(cfg["foe_level"]), "refills": schedule.calendar_at(next_day, content).clock,
                  "run": costs.duration_label(max(1, instance_beats(content, left)), content)},
        "warden": {**warden, "stage_label": warden["label"], "line_label": wild.line_tag(wild.line_label(content, warden["line"]), warden["label"]), "preview": f"{warden['label']}, rank {warden['rank']}, level {warden['level']}",
                   "leads_to": f"The {nxt} floor" if nxt else "The surface", "run": costs.duration_label(instance_beats(content, 1), content),
                   "beaten": rank in state["wardens"], "next_rank": nxt or ""},
        "hunt": {**hunt, "eligible": not why_hunt, "reason": why_hunt},
        "explore": explored,
        "hunt_result": result if result and not result.get("told") and person.asleep_until < 0 and not person.shift and not person.fall else None,
        "actions": {"rest_refill": {"eligible": not why_refill, "reason": why_refill[:1].upper() + why_refill[1:], "beats": refill_beats, "wait": costs.duration_label(refill_beats, content),
                                    "label": f"Rest {costs.duration_label(refill_beats, content)} until the floors refill ({schedule.calendar_at(next_day, content).clock})"},
                    "floor": {"eligible": not why_floor, "reason": why_floor},
                    "warden": {"eligible": not why_warden, "reason": why_warden},
                    "hunt": {"eligible": not why_hunt, "reason": why_hunt},
                    "explore": {"eligible": explored["eligible"], "reason": explored["reason"]},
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

def enter(world, content, person, what: str, n: int, payload: dict | None = None) -> dict:
    """The monster goes into the floor or the warden's hall at beat `n` (cycle._enter): it is away while the run takes its time, then the run is played out (finish_run). A walk to another
    floor already reached and a hunt (one foe) are shifts instead (start_walk, start_hunt). Returns {"outcome": "away", ...} or {"outcome": "refused", "reason": ...}."""
    to = str((payload or {}).get("to") or "")
    why = can_enter(world, content, person, what, to)
    if why:
        return {"outcome": "refused", "reason": why}
    if what == "travel":
        return start_walk(world, content, person, to, n)
    if what == "hunt":
        return start_hunt(world, content, person, n)
    if what == "explore":
        from . import explore
        return explore.start(world, content, person, n)
    if what == "choose":
        from . import explore
        return explore.choose(world, content, person, to, n)
    state = person.depths
    woke(person)   # the waking words were read; they are not shown again once the first descent is made
    rank = rank_of(content, person)
    if what == "floor":
        floor = floor_dungeon(world, content, rank, state["day"])
        beats = instance_beats(content, _rooms_left(floor, state["cleared"]))
    else:
        floor = warden_dungeon(world, content, rank)
        beats = instance_beats(content, 1)
    from . import monster_pack as _pack
    crew = [m.id for m in _pack.members(person) if m.power > 0]   # a monster's pack goes down with it and fights beside it (monster_pack.py); a warden has no allies of its own, but the pack may join the player
    party = Party(id=f"{person.id}-depths-{n}", members=[person.id, *crew], region=person.region)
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
    lab = {"cleared": cleared, "cause": cause, "where": where, "what": what}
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
    from . import monster_pack as _pack, xp_rules
    crew = [pid for pid in party.members if pid != person.id]   # the pack that went down with it
    levels = record.get("kill_levels") or []
    sharers = record.get("kill_sharers")
    owed = [(float(content.config["depths"]["biomass_per_kill"].get(r, 0.0)), sharers[i] if sharers is not None and i < len(sharers) else [person.id],
             xp_rules.punch_up_biomass(content, person, levels[i]) if i < len(levels) else 1.0) for i, r in enumerate(record.get("kills", []))]   # each foe beaten pays its rating's bio-mass, shared by those standing, the player's part times the punch-up bonus for a foe above the monster
    gained = _pack.share_biomass(person, owed) if sharers is not None else sum(amount * mult for amount, _, mult in owed)
    if gained and person.power > 0:
        person.biomass += gained
    record["biomass"] = round(gained, 2)
    if crew:   # who went with it, for the run card: what each earned, and who did not come back
        by = record.get("xp_by") or {}
        record["pack"] = [{"id": m.id, "name": m.name, "xp": by.get(m.id, 0.0), "died": m.power <= 0} for m in _pack.members(person) if m.id in crew]
    kept_levels = _pack.levels(person)
    outcome = record.get("outcome")
    order = ranks(content)
    if what == "floor":
        state["day"], state["cleared"] = payload["day"], sorted(lab["cleared"])
        if outcome == "cleared":
            state["floor_cleared"] = True
    elif outcome == "cleared" and person.power > 0 and rank not in state.setdefault("wardens", []):
        state["wardens"].append(rank)
        if state["floor"] + 1 < len(order):
            switch_floor(world, content, person, state["floor"] + 1)
            record["opened"] = order[state["floor"]]
            world.events.append(Event(cycle=n, kind="depths", actor=person.id, text=f"{person.name} beats the {warden['label']} warden and goes down to the {order[state['floor']]} floor."))
        else:
            state["emerged"], state["told"] = True, False
            record["emerged"] = True
            world.events.append(Event(cycle=n, kind="depths", actor=person.id, text=f"{person.name} beats the {warden['label']} warden and comes out into the light."))
            from . import locations
            locations.invalidate(world)
    _pack.bury(world, content, person)
    from .cycle import _grant_xp
    _grant_xp(world, content, n, only={person.id, *_pack.ids_of(person)})   # a level it earns shows at once (levelup.py); the pack's members are paid with it
    if crew:
        _pack.level_lines(person, kept_levels)
        _pack.grow(world, content, person, n)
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
    from . import explore
    card = explore.pending(person)
    if card:   # what Explore found waits on a choice, and nothing else may be done first (explore.py)
        return out + [{"id": "decide", "text": f"Decide what you found: {card['title'].lower()}", "step": {"kind": "depths", "what": "look", "label": "Look"}}]
    if not can_enter(world, content, person, "floor"):
        out.append({"id": "floor", "text": f"Clear the {rank} floor: each foe you beat feeds you and teaches you", "step": {"kind": "depths", "what": "floor", "label": f"Go down into the {rank} floor"}})
    hunt = None
    if not hunt_refusal(world, content, person):   # (the goal keeps its id: it is Explore now)
        hunt = {"id": "hunt", "text": f"Explore the {rank} floor for experience and bio-mass: it is less than a floor, and anything may find you", "step": {"kind": "depths", "what": "explore", "label": "Explore"}}
    order = ranks(content)
    deep = deepest_of(person.depths)
    if rank in person.depths.get("wardens", []):
        if int(person.depths["floor"]) < deep:   # a floor above the deepest: the warden here is beaten, the way back down is open
            to = order[deep]
            out.append({"id": "descend", "text": f"Go back down to the {to} rest area when you are stronger", "step": {"kind": "depths", "what": f"travel:{to}", "label": f"Walk to the {to} rest area"}})
        return out + ([hunt] if hunt else [])
    warden = warden_of(content, rank)
    out.append({"id": "warden", "text": f"Face the {warden['label']} warden when you are ready to go deeper", "step": {"kind": "depths", "what": "warden", "label": f"Face the {warden['label']} warden"}})
    return out + ([hunt] if hunt else [])
