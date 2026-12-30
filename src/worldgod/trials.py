"""A goddess's trial: a short solo run for a player's character (docs/TRIALS.md).

The Sacred Rite (quests.py) opens one. A trial is a single linear labyrinth (labyrinth.py: the same instance, the same `expedition.run`, the same labyrinth policy as a floor of the Depths or
the Proving Halls) of rooms taken from a spec: `legs`, a list of "fight", "rest" and "warden" (config trials.<kind>.legs). The Sacred Rite's is two fights, her rest area, her warden.

    begin(world, content, person, purpose, goddess_id, beat, kind="goddess", **extra)   the character goes in (an instance of kind "trial"); {"outcome": "away", ...} or {"outcome": "refused", "reason": ...}
    finish_run(world, content, rec)                                    the time is up (instance.come_back): play it out, tell the quest what came of it
    spec_for(world, content, person, kind, goddess_id)                  what the run is made of, for a look before it starts

Who stands in it. Each side of the goddesses has a host (a monster line with `trial_only: true` and a `side`, config trials.hosts). A goddess's warden is her own side's host, and the two fights are
the other side's host. Both scale with the character's LEVEL, not their rank: the warden is the host's stage at the character's ladder rating (F at levels 1 to 4, E from 5, D from 12, C from 22,
B from 35, A from 50), built at the character's level and a share of its strength, alone. (A top-rated stage met by a level 10 would be a wall: its skills and parts are made for level 50.) The foes are
the other host's stages one and two ratings below the warden's (never below F), each met at ITS OWN level (config `foe_level: stage`), not the character's: a stage's strength is tuned for that level, and a
stage built far above it is not a weaker foe (an E stage at level 30 outgrew a fixed-gear fighter's damage, which sank every win rate as the character levelled). The shares of strength are config
(`foe_pace`, `warden_pace`, `foe_hp`, `warden_hp`, and `foe_tuning` / `warden_tuning` by stage), fitted with tests/balance/trial_sim.py. The warden is of the goddess's own host, so
her side's Chosen Foe edge (skills.py `her_foes`) does not apply to it, and it does to the foes once the character is sworn. Before the oath it applies to neither: it is the oath's.

What it pays: nothing but the quest. The foes give no experience or loot (so a trial cannot be farmed), and a loss costs no life: the character is carried out at one hit point (the labyrinth
policy `fall: safe`). A retreat, a flight or a loss casts them out; winning passes the trial. Nothing here is in the world's own life: no computer character ever goes in, so the world's digests
hold. The run is not in `world.dungeons`; its record is in `world.expeditions`, but it has no run card (the fight screens and the System's notice tell the player what happened).
"""
from __future__ import annotations

import random

from . import dungeon, instance, labyrinth, schedule
from .model import Dungeon, Event, Party, Room

KIND = "goddess"   # the kind of trial (config trials.<kind>): the rooms it is made of. A trial is also begun for a `purpose`, the hook that hears how it went (quests.on_trial: "sacred_rite")


def cfg(content) -> dict:
    return content.config.get("trials") or {}


def text(content) -> dict:
    return cfg(content).get("text") or {}


def ratings(content) -> list:
    """The ratings, lowest first (F to A): the ladder of config monsters.ladder."""
    ladder = content.config["monsters"]["ladder"]
    return sorted(ladder, key=lambda r: ladder[r])


def rating_for_level(content, level: int) -> str:
    """The highest rating whose rung of the ladder the level has reached."""
    ladder = content.config["monsters"]["ladder"]
    best = ratings(content)[0]
    for r in ratings(content):
        if level >= ladder[r]:
            best = r
    return best


def other_side(side: str) -> str:
    return "chaos" if side == "order" else "order"


def host_stage(content, side: str, rating: str) -> dict:
    """The host of a side's stage of this rating (or the nearest below it): {"line", "stage", "label", "rating"}."""
    line_id = cfg(content)["hosts"][side]
    stages = content.monsters[line_id]["stages"]
    order = ratings(content)
    for r in reversed(order[: order.index(rating) + 1]):
        for st in stages:
            if st.get("rating") == r:
                return {"line": line_id, "stage": st["id"], "label": str(st.get("label", st["id"])), "rating": r, "own_level": max(1, int((st.get("requires") or {}).get("level", 1)))}
    raise ValueError(f"the {side} host has no stage rated {rating} or below")


def spec_for(world, content, person, kind: str, goddess_id: str) -> dict:
    """What a trial of this kind is made of for this character now: {"kind", "goddess", "side", "level", "rooms": [{"leg", "line", "stage", "label", "rating", "level", "pace"}]}. ValueError for a goddess
    who stands for neither side (sacred.side_of)."""
    from . import sacred
    side = sacred.side_of(world, goddess_id)
    if not side:
        raise ValueError(f"{goddess_id!r} is not a goddess of order or chaos")
    conf = cfg(content)[kind]
    level = max(1, int(person.level))
    order = ratings(content)
    warden_rating = rating_for_level(content, level)
    i = order.index(warden_rating)
    fights = [n for n, leg in enumerate(conf["legs"]) if leg == "fight"]
    rooms = []
    for n, leg in enumerate(conf["legs"]):
        if leg == "fight":   # the other side's host, a rating lower for each fight still to come (the last fight is one below the warden's)
            behind = len(fights) - fights.index(n)
            foe = host_stage(content, other_side(side), order[max(0, i - behind)])
            at = foe["own_level"] if conf.get("foe_level", "character") == "stage" else level   # (see the module's words: a weaker stage is met at its own level)
            tune = (conf.get("foe_tuning") or {}).get(foe["stage"]) or {}
            rooms.append({"leg": leg, **foe, "level": at, "pace": float(tune.get("pace", conf["foe_pace"])), "hp": float(tune.get("hp", conf.get("foe_hp", 1.0)))})
        elif leg == "warden":
            warden = host_stage(content, side, warden_rating)
            tune = (conf.get("warden_tuning") or {}).get(warden["stage"]) or {}
            rooms.append({"leg": leg, **warden, "level": level, "pace": float(tune.get("pace", conf["warden_pace"])), "hp": float(tune.get("hp", conf.get("warden_hp", 1.0)))})
        else:
            rooms.append({"leg": leg})
    return {"kind": kind, "goddess": goddess_id, "side": side, "level": level, "rooms": rooms}


def _room_label(content, spec: dict, index: int) -> str:
    """The name of the room at this position of the run: "Her trial: the first test", "Her rest", "Her warden"."""
    words = text(content)
    leg = spec["rooms"][index]["leg"]
    if leg == "fight":
        n = len([r for r in spec["rooms"][: index + 1] if r["leg"] == "fight"])
        return words.get("first" if n == 1 else "second", f"Her trial: test {n}")
    return words.get(leg, leg)


def dungeon_of(world, content, spec: dict, key: str) -> Dungeon:
    """The run as a dungeon: a start, then a room for each leg, in order. No coin, no loot, no experience in any of it. The warden's room is sealed (locked: no retreat once in)."""
    rooms = [Room(kind="start", label="her door")]
    for index, leg in enumerate(spec["rooms"]):
        label = _room_label(content, spec, index)
        if leg["leg"] == "rest":
            rooms.append(Room(kind="camp", label=label))
            continue
        room = dungeon._line_room(content, {"line": leg["line"], "stage": leg["stage"], "level": leg["level"]}, "boss" if leg["leg"] == "warden" else "encounter")
        room.locked, room.coin, room.hoard, room.xp, room.loot = leg["leg"] == "warden", 0.0, False, 0.0, {}
        room.hp, room.attack = room.hp * leg["pace"] * leg.get("hp", 1.0), room.attack * leg["pace"]
        rooms.append(room)
    return Dungeon(id=f"trial-{key}", theme="goddess_trial", god="", spend=0.0, strength=1.0, seed=world.seed, rooms=rooms, rank=spec["rooms"][-1].get("rating", "F"), created=world.cycle)


# --- going in --------------------------------------------------------------------------------------------------------------------------------

def refusal(world, content, person) -> str:
    from .playerchar import untouchable
    if not getattr(person, "controlled_by", ""):
        return "only a player's character faces a goddess's trial"
    if untouchable(person):
        return f"{person.name} is logged off or standing in"
    return labyrinth.busy(world, person)


def begin(world, content, person, purpose: str, goddess_id: str, n: int, kind: str = KIND, **extra) -> dict:
    """The character goes into the goddess's trial at beat `n`: they are away while the run takes its time, then it is played out (finish_run) and `purpose` hears how it went (quests.on_trial)."""
    why = refusal(world, content, person)
    if why:
        return {"outcome": "refused", "reason": why}
    spec = spec_for(world, content, person, kind, goddess_id)
    key = f"{person.id}-{n}"
    floor = dungeon_of(world, content, spec, key)
    party = Party(id=f"{person.id}-trial-{n}", members=[person.id], region=person.region)
    world.parties[party.id] = party
    beats = labyrinth.instance_beats(content, len(floor.rooms) - 1)
    instance.send(world, content, party, [person], floor, n, "trial", {"person": person.id, "n": n, "purpose": purpose, "goddess": goddess_id, "spec": spec, **extra}, beats=beats)
    goddess = world.goddesses.get(goddess_id)
    world.events.append(Event(cycle=n, kind="sacred", actor=person.id, action="trial", text=f"{person.name} goes into {goddess.name.split(',')[0] if goddess is not None else 'the goddess'}'s trial."))
    return {"outcome": "away", "what": "trial", "party": party.id, "return_at": n + beats}


# --- the run ----------------------------------------------------------------------------------------------------------------------------------

def _prompts(world, content, spec: dict, retry_when: str) -> dict:
    """What the page is told at each room's question beyond the foes (screen_combat.js drawRoom): a title, a note, and the words of each answer. The retreat of a fight says it ends the trial and
    when the character may return; the warden's door says it seals. Room 0 is the start."""
    words = text(content)
    out = {}
    for index, leg in enumerate(spec["rooms"], 1):
        title = _room_label(content, spec, index - 1)
        if leg["leg"] == "fight":
            out[index] = {"title": title, "note": "", "option_text": {"fight": [words.get("fight", "Fight"), ""], "retreat": ["Retreat", words["retreat"].format(when=retry_when)]}}
        elif leg["leg"] == "rest":   # her rest area asks nothing but a click, so the player is told where they are (a party that is fresh is not asked: expedition.run)
            out[index] = {"title": title, "message": words.get("rested", ""), "option_text": {"use": [words.get("rest_do", "Rest"), ""]}}
        elif leg["leg"] == "warden":
            out[index] = {"title": title, "sealed": True, "message": words.get("warden_wait", "").format(name=leg.get("label", "")), "option_text": {"fight": [words.get("enter", "Fight"), ""]}}
    return out


def retry_beat(world, content, beat: int, kind: str = KIND) -> int:
    return beat + int(cfg(content)[kind].get("retry_days", 1)) * schedule.day_beats(content)


def finish_run(world, content, rec: dict) -> dict:
    """The trial's time is up (instance.come_back): play it out and tell the purpose what came of it: a win passes it, anything else (a loss, a retreat, a flight) casts the character out."""
    payload = rec["payload"]
    person = world.npcs.get(payload["person"])
    party = world.parties[rec["party"]]
    n = world.cycle
    spec = payload["spec"]
    floor = dungeon_of(world, content, spec, f"{payload['person']}-{payload['n']}")
    when = schedule.calendar_at(retry_beat(world, content, n, spec["kind"]), content).label
    wheres = {i: _room_label(content, spec, i - 1) for i in range(1, len(floor.rooms))}
    members = [world.npcs[m] for m in rec["members"] if m in world.npcs]
    lab = {"cleared": set(), "cause": "from wounds taken in a goddess's trial", "where": "You fell in her trial.", "room_where": "Her trial", "room_wheres": wheres,
           "prompts": _prompts(world, content, spec, when), "fall": "safe", "xp_scale": {m.id: 0.0 for m in members}}
    rng = random.Random(f"{world.seed}:trial:{payload['person']}:{payload['n']}")
    record = labyrinth.play(world, content, floor, party, rng, n, rec, lab, {"chests": "skip", "camp": "use"})
    record["trial"] = {"purpose": payload["purpose"], "goddess": payload["goddess"], "level": spec["level"], "rating": spec["rooms"][-1].get("rating", "")}
    party.stash.clear()
    if person is None or record.get("outcome") in ("refused", "closed"):
        record["reason"] = "; ".join(record.get("log", [])) or "the trial is closed"
        return record
    passed = record.get("outcome") == "cleared" and person.power > 0 and not person.fall
    record["trial"]["passed"] = passed
    from . import quests
    quests.on_trial(world, content, person, payload["purpose"], payload["goddess"], passed, n)
    goddess = world.goddesses.get(payload["goddess"])
    name = goddess.name.split(",")[0] if goddess is not None else "the goddess"
    world.events.append(Event(cycle=n, kind="sacred", actor=person.id, action="trial", text=f"{person.name} passes {name}'s trial." if passed else f"{name} casts {person.name} out of her trial."))
    return record
