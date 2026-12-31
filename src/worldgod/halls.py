"""The Proving Halls: twelve floors for a player's adventurer (docs/PROVING_HALLS.md).

A climb through the Halls is a chain of floors, two to a rank, F, F, E, E, D, D, C, C, B, B, A, A. Each floor is a labyrinth floor (labyrinth.py: a dungeon of line monsters of its rank, at the
floor's level, with no coin or treasure in it) made fresh each time it is entered, from the theme the floor rolled this week (every floor rolls one theme of its rank each week, the same for
everyone in the world). A floor's boss guards a chest, the prize: it holds only its tier until it is opened, and the piece is drawn then (`prize_item`).

Between every two floors is a rest area, as the Depths' is: the adventurer may rest there (an hour's rest, or until healed), search the side passages (Explore: halls_explore.py), and go on. The
rest area between the two floors of one rank has no way out. Only after the second floor of a rank is there a gate, where the climb may be left. A fall, or a retreat, sends the adventurer back to the
first floor the next time they go in. A person may go in once a day (config halls.entries_per_day), and a floor pays less experience and coin to a person who has cleared it again this week
(halls.reward_by_clear); the prize is not cut. A clear pays a little new coin, from a named source with a weekly cap (`pay_coin`).

Nothing here is in the world's own life: a world with no player's adventurer never reaches this file (the digests hold), and no computer party ever goes in. All of an adventurer's state is on the
person (`person.halls`): the climb in hand (`run`), the clears and the coin paid this week, the entries today, what Explore left for the next floor, the card of a result that waits on a choice, and
the last result told. A floor's run is an instance (instance.py, kind "halls"): the adventurer and their companions are away while it plays, and come out at the next rest area.

    view(world, content, person)                 what the page shows
    can_enter(world, content, person, what, payload)   "" or why not; enter(...) does it (cycle._enter)
    finish_run(world, content, rec)              a floor's time is up (instance.come_back)
    prize_item(world, content, rank, rng, standing)    the piece a prize chest holds when it is opened
"""
from __future__ import annotations

import math
import random

from . import dungeon, gear, instance, labyrinth, schedule
from .model import Dungeon, Event, Party
from .names import title_case


# --- config -----------------------------------------------------------------------------------------------------------------------------------

def cfg(content) -> dict:
    return content.config.get("halls") or {}


def floors(content) -> list:
    return list(cfg(content).get("floors") or [])


def rank_of_floor(content, k: int) -> str:
    return floors(content)[k]["rank"]


def is_gate(content, k: int) -> bool:
    """Whether the rest area after floor `k` (an index) is a gate: the second floor of its rank, where the climb may be left."""
    rows = floors(content)
    return k + 1 >= len(rows) or rows[k + 1]["rank"] != rows[k]["rank"]


def today(world, content) -> int:
    return world.cycle // schedule.day_beats(content)


def week_of(world, content) -> int:
    return today(world, content) // max(1, int(cfg(content).get("week_days", 7)))


def themes_of(content, rank: str) -> list:
    return sorted(tid for tid, theme in (content.dungeons.get("labyrinth_themes") or {}).items() if theme.get("rank") == rank)


def theme_for(world, content, week: int, k: int) -> str:
    """The theme floor `k` has in a week: one of its rank's labyrinth themes, drawn from the world's seed, the week and the floor (the same for everyone in the world)."""
    rank = rank_of_floor(content, k)
    return random.Random(f"{world.seed}:halls:{week}:{k}").choice(themes_of(content, rank))


def floor_dungeon(world, content, k: int, week: int) -> Dungeon:
    """Floor `k` as it is this week: a dungeon of its theme at the floor's strength and level, with the prize chest in the boss's room. Made fresh each time it is entered (nothing in it
    is kept between runs), and the same each time within a week."""
    row = floors(content)[k]
    floor = labyrinth.build_floor(world, content, theme_for(world, content, week, k), float(row["strength"]), int(row["foe_level"]), float(row.get("pace", 1.0)), f"halls-{week}-{k}")
    for room in floor.rooms:
        if room.kind == "boss":
            room.chests = [{"kind": "item", "prize": True, "rank": row["rank"], "floor": k, "value": 0.0}]   # the chest holds only its tier: the piece is drawn when it is opened (loot.resolve)
    return floor


def fight_dungeon(world, content, spec: dict) -> Dungeon:
    """The place a single fight from Explore is fought in: one sealed room with the foe in it, at the foe's level and the floor's pace (a hurt foe has part of its hit points)."""
    room = dungeon._line_room(content, {"line": spec["line"], "stage": spec["stage"], "level": spec["level"], "label": spec["label"]}, "encounter")
    room.label, room.locked, room.coin, room.hoard = spec["label"], True, 0.0, False
    room.hp, room.attack = room.hp * float(spec["pace"]) * float(spec.get("hp", 1.0)), room.attack * float(spec["pace"])
    return Dungeon(id=f"halls-fight-{spec['id']}", theme="halls_fight", god="", spend=0.0, strength=1.0, seed=world.seed, rooms=[room], rank=spec["rank"], created=world.cycle)


# --- the prize ---------------------------------------------------------------------------------------------------------------------------------

def prize_pool(content, rank: str) -> list:
    """Every (type, material) a piece of this tier can be: a material of the tier (what a hunt leaves counts too) that can be worked into a type that fits a slot."""
    gcfg = content.config["gear"]
    out = []
    for material, bases in gcfg["materials"].items():
        if bases.get("tier") != rank or bases.get("relic"):   # a goddess's material is only her relics'
            continue
        for category, spec in gcfg["categories"].items():
            if bases.get(spec["kind"], 0) > 0 and gear.can_make(content, material, category) and spec["slot"] in gcfg["slots"]:
                out.append((category, material))
    return sorted(out)


def find_grade(content, rank: str) -> str:
    """The grade of a find from Explore: below the prize's by config halls.prize.find_steps_below, never above it, never below the lowest grade."""
    step = int(((cfg(content).get("prize") or {}).get("find_steps_below", 1)))
    return gear.GRADES[max(0, gear.GRADES.index(rank) - max(0, step))]


def prize_item(world, content, rank: str, rng, standing: list | None = None, grade: str | None = None) -> dict:
    """The piece a chest of this tier holds, drawn when it is opened: {"category", "material", "grade", "enhancement"}. A type is drawn from those the tier can make (preferring those
    someone standing may use, so the party's roll is for something), a material of the tier that makes it, and the grade is the tier's letter (a find passes a lower one)."""
    pool = prize_pool(content, rank)
    if not pool:
        raise ValueError(f"no piece of tier {rank} can be made")
    usable = [p for p in pool if any(not gear.forbidden(content, m, p[0]) for m in (standing or []))] or pool
    category, material = usable[rng.randrange(len(usable))]
    return {"category": category, "material": material, "grade": grade or rank, "enhancement": 0}


# --- a person's own record ---------------------------------------------------------------------------------------------------------------------

def is_halls_person(world, person) -> bool:
    from . import monster_player
    return bool(person is not None and getattr(person, "controlled_by", "") and not monster_player.is_monster(person))


def state_of(person) -> dict:
    if not isinstance(getattr(person, "halls", None), dict):
        person.halls = {}
    return person.halls


def run_of(person) -> dict | None:
    return (getattr(person, "halls", None) or {}).get("run") or None


def in_run(person) -> bool:
    """Whether the adventurer has a climb in hand (between floors or on one): they stand in no place of the world meanwhile (locations._below)."""
    return bool(run_of(person))


def _clears(world, content, person, write: bool = False) -> dict:
    """{floor index: clears this week}. A read (the default) never touches the person: a record of an old week reads as empty. A write (`write=True`) starts the week's record, which
    the caller then adds to."""
    state = state_of(person) if write else (getattr(person, "halls", None) or {})
    week = week_of(world, content)
    if state.get("clears", {}).get("week") != week:
        if not write:
            return {}
        state["clears"] = {"week": week, "n": {}}
    return state["clears"]["n"]


def reward_share(world, content, person, k: int) -> float:
    """What share of its experience and coin floor `k` pays this person now: by how many times they have cleared it this week (config halls.reward_by_clear)."""
    table = [float(x) for x in cfg(content).get("reward_by_clear") or [1.0]]
    return table[min(int(_clears(world, content, person).get(str(k), 0)), len(table) - 1)]


def coin_left(world, content, person) -> float:
    """What the Halls may still pay this person this week (config halls.coin.per_week)."""
    coin = (getattr(person, "halls", None) or {}).get("coin") or {}   # a read: it never starts the record (pay_coin does)
    paid = float(coin.get("paid", 0.0)) if coin.get("week") == week_of(world, content) else 0.0
    return max(0.0, float(cfg(content)["coin"]["per_week"]) - paid)


def pay_coin(world, content, person, amount: float, reason: str = "Proving Halls") -> float:
    """Pay new coin to a person, no more than the week's cap leaves: the Halls' one named source of minted coin (it is in the ledger as minted). Returns what was paid."""
    from .money import mint
    paid = round(min(max(0.0, amount), coin_left(world, content, person)), 2)
    if paid <= 0:
        return 0.0
    mint(world, ("person", person.id), paid, reason)
    state = state_of(person)
    week = week_of(world, content)
    if state.get("coin", {}).get("week") != week:
        state["coin"] = {"week": week, "paid": 0.0}
    state["coin"]["paid"] = round(float(state["coin"]["paid"]) + paid, 2)
    return paid


def entries_today(world, content, person) -> int:
    entry = (getattr(person, "halls", None) or {}).get("entry") or {}
    return int(entry.get("n", 0)) if entry.get("day") == today(world, content) else 0


# --- the entrance ------------------------------------------------------------------------------------------------------------------------------

def ensure_entrance(world, content, person=None) -> str:
    """Make the Halls' door in the capital, once, when the first player's adventurer is made (so a world with no player is as it was). Returns the place's id, or '' when the world has no places."""
    from . import sitelife
    if not world.sites or "proving_halls" not in content.places.get("kinds", {}):
        return ""
    for place in world.places.values():
        if place.kind == "proving_halls":
            return place.id
    site = None
    if person is not None and person.site in world.sites and world.sites[person.site].kind == "settlement":
        site = world.sites[person.site]
    if site is None:
        capital = world.regions.get("capital")
        settlements = [world.sites[s] for s in sorted(world.sites) if world.sites[s].kind == "settlement" and world.zones.get(world.sites[s].zone) is not None
                       and (capital is None or world.zones[world.sites[s].zone].region == "capital")]
        site = settlements[0] if settlements else next((world.sites[s] for s in sorted(world.sites) if world.sites[s].kind == "settlement"), None)
    if site is None:
        return ""
    place = sitelife._add_place(world, site, "proving_halls")
    world.place_index = None
    return place.id


def at_entrance(world, content, person) -> bool:
    """Whether the person stands at the Halls' door (or the world has no places, and so no door to stand at)."""
    if not world.sites:
        return True
    place = world.places.get(person.place or "")
    return place is not None and place.kind == "proving_halls"


def entrance_place(world) -> str:
    return next((p.id for p in sorted(world.places.values(), key=lambda p: p.id) if p.kind == "proving_halls"), "")


# --- what may be done --------------------------------------------------------------------------------------------------------------------------

WHATS = ("start", "go", "rest", "explore", "choose", "leave")


def _companions(world, run: dict) -> list:
    return [world.npcs[pid] for pid in run.get("party", []) if pid in world.npcs]


def can_enter(world, content, person, what: str, payload: dict | None = None) -> str:
    """"" if the adventurer may do this now, else why not, in words. `what` is one of WHATS."""
    from . import halls_explore
    payload = payload or {}
    if what not in WHATS:
        return f"{what!r} is not something to do in the Halls"
    if not is_halls_person(world, person):
        return "only a player's adventurer goes into the Halls"
    if person.fall:
        return "your fall waits on you"
    run = run_of(person)
    if what == "start":
        if run:
            return "you are already in the Halls"
        if not floors(content):
            return "the Halls are shut"
        why = labyrinth.busy(world, person)
        if why:
            return why
        god = _god_start(payload)
        if not god and not at_entrance(world, content, person):
            return "you must be at the door of the Proving Halls"
        limit = int(cfg(content).get("entries_per_day", 1))
        if not god and limit > 0 and entries_today(world, content, person) >= limit:
            return "you have been in the Halls today: the door opens again tomorrow"
        return _party_refusal(world, content, person, payload.get("companions") or [])
    if not run:
        return "you are not in the Halls"
    if person.away or person.trip is not None or person.shift:
        return "you are busy"
    if person.asleep_until >= 0:
        return "you are asleep"
    if run["at"] != "rest":
        return "you are on a floor"
    card = halls_explore.pending(person)
    if what == "choose":
        return halls_explore.choose_refusal(world, content, person, str(payload.get("to") or ""))
    if card:
        return "decide what you found first"
    if what == "go":
        return ""
    if what == "rest":
        from . import sleeping
        return sleeping.open_rest_refusal(world, content, person, allow_rested=True)
    if what == "explore":
        return halls_explore.refusal(world, content, person)
    if what == "leave":
        return "" if is_gate(content, run["next"] - 1) else str(cfg(content)["text"]["held"])
    return ""


def _god_start(payload: dict) -> bool:
    """The god's view may start the climb at any floor, for testing (payload "floor")."""
    from . import knowledge
    return bool(knowledge.god() and payload.get("floor") is not None)


def _party_refusal(world, content, person, companion_ids: list) -> str:
    from .playerchar import untouchable
    if untouchable(person):
        return f"{person.name} is logged off or standing in"
    seen = {person.id}
    for cid in companion_ids:
        other = world.npcs.get(cid)
        if other is None or cid in seen:
            return f"there is no companion called {cid}"
        seen.add(cid)
        if other.away:
            return f"{other.name} is {instance.away_note(world, other)}"
        if untouchable(other) or other.trip is not None or other.shift:
            return f"{other.name} is busy"
        if other.region != person.region:
            return f"{other.name} is not in the same region"
        if getattr(other, "controlled_by", ""):
            return f"{other.name} is another player's adventurer"
        if (getattr(other, "halls", None) or {}).get("run"):
            return f"{other.name} is already in the Halls"
    from . import party as party_rules
    if len(seen) > party_rules.limit(world, content, person):
        return f"a party led by {person.name} is at most {party_rules.limit(world, content, person)}"
    return ""


# --- going in, resting, going on --------------------------------------------------------------------------------------------------------------

def enter(world, content, person, what: str, n: int, payload: dict | None = None) -> dict:
    """The adventurer does `what` at beat `n` (cycle._enter). Returns {"outcome": "away", ...} while a floor or a fight runs, {"outcome": "done", ...} for what is over at once, or
    {"outcome": "refused", "reason": ...}."""
    payload = payload or {}
    why = can_enter(world, content, person, what, payload)
    if why:
        return {"outcome": "refused", "reason": why}
    state = state_of(person)
    if what == "start":
        return _start(world, content, person, n, payload)
    run = state["run"]
    if what == "go":
        return _send_floor(world, content, person, run["next"], n)
    if what == "rest":
        return start_rest(world, content, person, n, str(payload.get("hours") or "1"))
    if what == "explore":
        from . import halls_explore
        return halls_explore.start(world, content, person, n)
    if what == "choose":
        from . import halls_explore
        return halls_explore.choose(world, content, person, str(payload.get("to") or ""), n)
    if what == "leave":
        return end_run(world, content, person, n, "left")
    return {"outcome": "refused", "reason": f"{what!r} is not something to do in the Halls"}


def _start(world, content, person, n: int, payload: dict) -> dict:
    state = state_of(person)
    god = _god_start(payload)
    first = int(payload["floor"]) if god else 0
    first = max(0, min(first, len(floors(content)) - 1))
    companions = [str(c) for c in (payload.get("companions") or [])]
    day = today(world, content)
    if not god:
        entry = state.get("entry") or {}
        state["entry"] = {"day": day, "n": (int(entry.get("n", 0)) + 1) if entry.get("day") == day else 1}
    state["runs"] = int(state.get("runs", 0)) + 1
    state["run"] = {"id": state["runs"], "next": first, "at": "rest", "party": companions, "start": first, "test": god, "searches": 0, "began": n,
                    "earned": {"xp": 0.0, "coin": 0.0, "items": []}}
    state.pop("card", None)
    state.pop("result", None)
    state["effects"] = []
    from . import locations
    locations.invalidate(world)   # they stand in no place of the world from here
    world.events.append(Event(cycle=n, kind="halls", actor=person.id, action="enter", text=f"{person.name} goes in at the door of the Proving Halls."))
    return _send_floor(world, content, person, first, n)


def _members(world, person) -> list:
    return [person, *_companions(world, run_of(person) or {})]


def _send_floor(world, content, person, k: int, n: int, fight: dict | None = None) -> dict:
    """The party goes onto floor `k` (or into the fight `fight`): they are away while the run takes its time, and it is played out when it is up (finish_run)."""
    run = run_of(person)
    members = [m for m in _members(world, person) if m.power > 0]
    for m in members:
        m.away = ""   # (a companion was held between floors)
    week = week_of(world, content)
    floor = floor_dungeon(world, content, k, week) if fight is None else fight_dungeon(world, content, fight)
    rooms = len([r for r in floor.rooms if r.kind not in ("start", "camp", "treasure")]) if fight is None else 1
    beats = labyrinth.instance_beats(content, rooms)
    party = Party(id=f"{person.id}-halls-{n}", members=[m.id for m in members], region=person.region)
    world.parties[party.id] = party
    payload = {"person": person.id, "n": n, "what": "floor" if fight is None else "fight", "k": k, "week": week, "run": run["id"]}
    if fight is not None:
        payload["fight"] = fight
    instance.send(world, content, party, members, floor, n, "halls", payload, beats=beats)
    run["at"] = "floor"
    run["floor"] = k
    row = floors(content)[min(k, len(floors(content)) - 1)]
    world.events.append(Event(cycle=n, kind="halls", actor=person.id, action="floor",
                              text=f"{person.name} goes onto floor {k + 1} of the Proving Halls (rank {row['rank']})." if fight is None else f"{person.name} fights {fight['label']} in the Proving Halls."))
    return {"outcome": "away", "what": "floor" if fight is None else "fight", "party": party.id, "return_at": n + beats}


def send_fight(world, content, person, spec: dict, n: int) -> dict:
    """A fight from Explore starts as a floor does, one beat of its own: the one room of the fight, with the foe in it."""
    return _send_floor(world, content, person, run_of(person)["next"] - 1, n, fight=spec)


def start_rest(world, content, person, n: int, hours: str) -> dict:
    """Rest in the rest area: an hour (what the Depths' rest area gives, config location.rest_hour, for the time time.durations.rest_open takes), or until healed."""
    from . import activities, costs, sleeping
    from .healing import wounds
    from .mana import pool
    rest = sleeping.rest_hour(content)
    if hours == "healed":
        hp, most = wounds(world, person)
        full = pool(world, person)
        want = max((most - hp) / max(1e-9, most * rest["heal"]) if most > 0 else 0.0, (full - person.mp) / max(1e-9, full * rest["mana"]) if full > 0 else 0.0)
        count = max(1, min(int(cfg(content).get("rest", {}).get("max_hours", 12)), math.ceil(want - 1e-9)))
    else:
        count = max(1, min(int(cfg(content).get("rest", {}).get("max_hours", 12)), int(hours) if str(hours).isdigit() else 1))
    beats = costs.beats_of(content, "rest_open") * count
    out = activities.begin(world, content, person, "rest", beats, "Resting in the rest area", "", paid=0.0, heal=rest["heal"] * count, mana=rest["mana"] * count,
                           said="gets up from the rest area.", halls=True, hours=count)
    world.events.append(Event(cycle=n, kind="sleep", actor=person.id, action="rest", text=f"{person.name} settles in the rest area, until {out['until']}."))
    return {"outcome": "away", "what": "rest", "rest_until": out["until"], "hours": count, "return_at": n + beats}


def rested(world, content, person, shift: dict) -> None:
    """A rest in a rest area is over (activities.finish): the companions rest with the adventurer."""
    from . import sleeping
    from .healing import heal, wounds
    from .mana import pool
    rest = sleeping.rest_hour(content)
    for m in _companions(world, run_of(person) or {}):
        if m.power > 0:
            _, most = wounds(world, m)
            heal(world, m, shift.get("heal", rest["heal"]) * most)
            full = pool(world, m)
            m.mp = min(full, m.mp + shift.get("mana", rest["mana"]) * full)


# --- a floor's time is up ---------------------------------------------------------------------------------------------------------------------

def finish_run(world, content, rec: dict) -> dict:
    """A floor's (or a fight's) time is up (instance.come_back): play it out now and settle it as a dungeon's run is (dungeon_choices.finish_run): the experience was paid after each fight, the
    boss's prize was shared as it was opened, the coin a clear pays is minted (capped), and the climb goes on to the next rest area, or ends at a fall."""
    payload = rec["payload"]
    person = world.npcs.get(payload["person"])
    party = world.parties[rec["party"]]
    n = world.cycle
    k, what = int(payload["k"]), payload["what"]
    members = [world.npcs[m] for m in rec["members"] if m in world.npcs]
    state = state_of(person) if person is not None else {}
    run = state.get("run") if person is not None else None
    if what == "floor":
        floor = floor_dungeon(world, content, k, int(payload["week"]))
        number = k + 1
        cause, where = f"from wounds taken on floor {number} of the Proving Halls", f"You fell on floor {number} of the Proving Halls."
        room_where = f"the Proving Halls · floor {number} ({content.dungeons['labyrinth_themes'][theme_for(world, content, int(payload['week']), k)]['label']})"
    else:
        floor = fight_dungeon(world, content, payload["fight"])
        cause, where = f"from wounds taken in the Proving Halls, from {payload['fight']['label']}", f"You fell to {payload['fight']['label']}."
        room_where = f"the Proving Halls · {payload['fight']['label']}"
    scale = {m.id: reward_share(world, content, m, k) for m in members} if what == "floor" else {}
    carry = {}
    if person is not None:
        carried = _take_effects(state, what, payload)
        if carried:
            carry[person.id] = carried
    lab = {"cleared": set(), "cause": cause, "where": where, "room_where": room_where, "no_retreat": True, "fall": str(cfg(content).get("fall", "wheel")), "xp_scale": scale, "carry": carry}
    rng = random.Random(f"{world.seed}:halls:{payload['person']}:{payload['n']}")
    purses = {m.id: m.wealth for m in members}
    record = labyrinth.play(world, content, floor, party, rng, n, rec, lab, {"chests": "open", "camp": "use"})
    record["halls"] = {"what": what, "floor": k, "rank": floors(content)[min(k, len(floors(content)) - 1)]["rank"], "number": k + 1}
    record["coin_by"] = {m.id: round(m.wealth - purses[m.id], 2) for m in members}
    if person is None or record.get("outcome") in ("refused", "closed"):
        record["reason"] = "; ".join(record.get("log", [])) or "the floor is closed"
        for m in members:
            _release(world, m)
        return record
    if person.inventory is None:
        person.inventory = {}
    for item, qty in party.stash.items():   # what the party carries out of the floor goes into the adventurer's pack
        person.inventory[item] = person.inventory.get(item, 0.0) + qty
    party.stash.clear()
    from .cycle import _grant_xp
    _grant_xp(world, content, n, only={m.id for m in members})
    outcome = record.get("outcome")
    earned = run["earned"] if run else {"xp": 0.0, "coin": 0.0, "items": []}
    earned["xp"] = round(earned["xp"] + float((record.get("xp_by") or {}).get(person.id, 0.0)), 2)
    for piece in record.get("won", []):
        if piece.get("winner") == person.id:
            earned["items"].append({"label": piece["label"], "grade": piece["grade"], "prize": True})
    alive = [m for m in members if m.power > 0]
    cleared = outcome == "cleared" and person.power > 0 and not person.fall
    if what == "floor" and cleared:
        for m in alive:   # a clear: the week's count is up, and the floor pays its coin (cut by the same share as the experience)
            share = scale.get(m.id, 1.0)
            counts = _clears(world, content, m, write=True)
            counts[str(k)] = int(counts.get(str(k), 0)) + 1
            paid = pay_coin(world, content, m, float(cfg(content)["coin"]["per_floor"].get(floors(content)[k]["rank"], 0.0)) * share)
            record["coin_by"][m.id] = round(record["coin_by"].get(m.id, 0.0) + paid, 2)
            if m.id == person.id:
                earned["coin"] = round(earned["coin"] + paid, 2)
                record["coin_paid"] = paid
        record["halls"]["share"] = scale.get(person.id, 1.0)
        record["halls"]["prize"] = [p for p in record.get("won", []) if p.get("winner") == person.id]
    if what == "fight" and cleared:
        record["halls"]["share"] = 1.0
    record["halls"]["earned"] = dict(earned)
    if run is not None and cleared:
        for m in alive:
            m.away = "" if m.id == person.id else "halls"   # the companions wait in the rest area with the adventurer
        for m in members:
            if m.power <= 0:
                _release(world, m)
        if what == "floor":
            run["next"] = k + 1
            run["searches"] = 0
        run["at"] = "rest"
        run["party"] = [m.id for m in alive if m.id != person.id]
        if what == "floor" and k + 1 >= len(floors(content)):   # the last floor: the climb is done
            record["halls"]["complete"] = True
            end_run(world, content, person, n, "complete")
        else:
            record["halls"]["gate"] = is_gate(content, run["next"] - 1)
        world.events.append(Event(cycle=n, kind="halls", actor=person.id, action="cleared",
                                  text=f"{person.name} comes out of floor {k + 1} of the Proving Halls." if what == "floor" else f"{person.name} wins the fight in the Proving Halls."))
    else:   # a fall, a wipe, a death, a flight: the climb is over
        record["halls"]["ended"] = "fell" if person.fall or person.power <= 0 or outcome == "wiped" else (outcome or "ended")
        for m in members:
            _release(world, m)
        if run is not None:
            end_run(world, content, person, n, record["halls"]["ended"], release=False)
        world.events.append(Event(cycle=n, kind="halls", actor=person.id, action="fell", text=f"{person.name} falls in the Proving Halls."))
    return record


def _take_effects(state: dict, what: str, payload: dict) -> list:
    from . import explore_core
    effects = explore_core.take_effects(state, {"fight"})
    if what == "fight":
        effects = effects + list((payload.get("fight") or {}).get("carry") or [])
    return effects


def _release(world, person) -> None:
    if person is not None:
        person.away = ""


def end_run(world, content, person, n: int, why: str, release: bool = True) -> dict:
    """The climb is over: the party stands back in the world, at the door. `why` is "left" (at a gate), "complete" (the last floor), or how it ended (a fall)."""
    state = state_of(person)
    run = state.get("run") or {}
    if release:
        for m in _companions(world, run):
            _release(world, m)
    state["run"] = None
    state.pop("card", None)
    state["effects"] = []
    state["last"] = {"why": why, "earned": dict(run.get("earned") or {}), "reached": int(run.get("next", 0)), "start": int(run.get("start", 0)), "beat": n, "told": False}
    from . import locations
    locations.invalidate(world)
    world.events.append(Event(cycle=n, kind="halls", actor=person.id, action="leave",
                              text=f"{person.name} leaves the Proving Halls." if why == "left" else f"{person.name} comes out of the Proving Halls, having cleared them." if why == "complete"
                              else f"{person.name} is out of the Proving Halls."))
    return {"outcome": "done", "what": "leave", "why": why}


def told(world, content, person, what: str = "result") -> None:
    """The card of a result (or of how a climb ended) has been read."""
    state = state_of(person)
    if what == "last":
        if state.get("last"):
            state["last"]["told"] = True
    elif state.get("result"):
        state["result"]["told"] = True


# --- what the page is told ---------------------------------------------------------------------------------------------------------------------

def _floor_row(world, content, person, k: int, week: int) -> dict:
    row = floors(content)[k]
    theme = theme_for(world, content, week, k)
    return {"k": k, "number": k + 1, "rank": row["rank"], "level": int(row["foe_level"]), "theme": theme, "label": content.dungeons["labyrinth_themes"][theme]["label"],
            "boss": content.dungeons["labyrinth_themes"][theme]["boss"]["label"], "clears": int(_clears(world, content, person).get(str(k), 0)),
            "share": reward_share(world, content, person, k), "gate": is_gate(content, k)}


def view(world, content, person) -> dict | None:
    """What the page shows of the Halls: the floors this week, the entrance (when the adventurer stands at the door), and the climb in hand, with its rest area, its card, and what it has earned.
    None for anyone who is not a player's adventurer."""
    from . import halls_explore
    if not is_halls_person(world, person) or not floors(content):
        return None
    state = getattr(person, "halls", None) or {}   # (a read: the view makes no state)
    week = week_of(world, content)
    rows = [_floor_row(world, content, person, k, week) for k in range(len(floors(content)))]
    run = run_of(person)
    limit = int(cfg(content).get("entries_per_day", 1))
    out = {"floors": rows, "week": week, "text": {"gate": cfg(content)["text"]["gate"], "held": cfg(content)["text"]["held"], "done": cfg(content)["text"]["done"]},
           "entries": {"today": entries_today(world, content, person), "limit": limit},
           "coin": {"left": round(coin_left(world, content, person), 2), "cap": float(cfg(content)["coin"]["per_week"])},
           "entrance": {"here": at_entrance(world, content, person), "place": entrance_place(world), "can": not can_enter(world, content, person, "start", {}), "why": can_enter(world, content, person, "start", {})},
           "run": None, "last": state.get("last"), "god": None}
    if run:
        nxt = int(run["next"])
        done = nxt >= len(floors(content))
        cleared_row = rows[nxt - 1] if nxt > 0 else None
        gate = bool(nxt > 0 and is_gate(content, nxt - 1))
        out["run"] = {"id": run["id"], "at": run["at"], "next": nxt, "floor": rows[min(nxt, len(rows) - 1)], "cleared": cleared_row, "gate": gate,
                      "can_leave": gate, "leave_why": "" if gate else cfg(content)["text"]["held"], "test": bool(run.get("test")),
                      "rest_text": cfg(content)["text"]["rest"].get(rows[nxt]["rank"] if not done else cleared_row["rank"], ""),   # the area before the next floor is told in that floor's rank
                      "earned": dict(run["earned"]), "party": [{"id": m.id, "name": m.name, "hp": round(m.hp, 1)} for m in _companions(world, run)],
                      "explore": halls_explore.preview(world, content, person), "card": halls_explore.pending(person), "result": state.get("result"),
                      "effects": [{"label": e.get("label") or e.get("status", ""), "when": e.get("when", "fight")} for e in (state.get("effects") or [])],
                      "can": {w: not can_enter(world, content, person, w, {"to": ""}) for w in ("go", "rest", "explore", "leave")},
                      "why": {w: can_enter(world, content, person, w, {"to": ""}) for w in ("go", "rest", "explore", "leave")}, "done": done}
    return out


def goals(world, content, person) -> list:
    """The next sensible steps for an adventurer in the Halls, the most pressing first: [{"id", "text", "step"}]."""
    from .healing import wounds
    run = run_of(person)
    if not run or run["at"] != "rest":
        return []
    from . import halls_explore
    card = halls_explore.pending(person)
    if card:
        return [{"id": "decide", "text": f"Decide what you found: {card['title'].lower()}", "step": {"kind": "halls", "what": "look", "label": "Look"}}]
    out = []
    hp, most = wounds(world, person)
    if most > 0 and hp < most * 0.6:
        out.append({"id": "rest", "text": "You are hurt. Rest before you go on", "step": {"kind": "halls", "what": "rest", "label": "Rest"}})
    out.append({"id": "go", "text": f"Go on to floor {run['next'] + 1}", "step": {"kind": "halls", "what": "go", "label": f"Go on to floor {run['next'] + 1}"}})
    return out
