"""A player's party: the companions who go where the player goes (docs/LOCATION_MODEL.md, section 13: "Do companions travel?").

A party is a leader (a player's character) and up to `limit` - 1 followers (CPU adventurers standing in the same place when they join). The limit is the leader's: `party.base_size` plus their leadership
(leadership.py), never more than `party.max_size`. Only the leader invites; a party over its limit keeps its people and takes no one new.
It is kept in `world.settings["parties"]`, {leader person id: [follower ids]}, and nothing else knows about it but three places:

  - travel.advance_trips calls `follow` at the end of every beat, so a follower stands wherever the leader does: on the road in the same
    zone, at the same site and place on arrival. A follower walks no legs of their own, so a trip needs no extra beats and a replay draws the
    same;
  - locations.settle leaves a follower where the leader put them (the clock no longer sends them to work or to the square);
  - the player's dungeon entry takes the party along unless the player names other companions (session.queue_enter).

Gathering: a companion who is not standing with the leader when the party forms comes to them on their own. The way is planned like any
trip (travel.plan) and, as with a follower on a trip, they walk no legs: they stay where they were for as long as the walk takes
(`world.settings["gathering"]`, {follower id: the beat they arrive}) and then stand where the leader stands. The page shows them "on the way,
about 18 min". A companion more than `dungeons.gather_max_beats` away is refused, with the reason.

Joining is a player's choice and goes through the instant log (`Intent(kind="party")`, cycle.apply_instant), so a replay forms the same
party at the same beat. The party is dropped when the leader is gone, and a follower who is gone (fallen, scattered) leaves it on the next
beat. Nothing here draws a random number, and a world with no party never touches any of it (the non-player digests cannot move).
"""
from __future__ import annotations

import math

from . import locations, monster_player
from .model import Event


def _table(world) -> dict:
    return world.settings.get("parties") or {}


def followers(world) -> set:
    """Every person who is following someone, for the positions pass to leave alone."""
    return {fid for ids in _table(world).values() for fid in ids}


def members(world, leader_id: str) -> list:
    """The followers of a leader who are still in the world, in the order they joined."""
    return [fid for fid in _table(world).get(leader_id, []) if fid in world.npcs]


def in_player_party(world, person_id: str) -> bool:
    """True when this person follows a leader who is a player's character (a leader with `controlled_by` set)."""
    for leader_id, ids in _table(world).items():
        if person_id in ids:
            leader = world.npcs.get(leader_id)
            return leader is not None and bool(getattr(leader, "controlled_by", ""))
    return False


def limit(world, content, leader) -> int:
    """The most people a party of this leader holds, the leader counted: `party.base_size` plus their leadership, and never more than `party.max_size`."""
    from .leadership import leadership
    cfg = content.config["party"]
    return min(cfg["base_size"] + leadership(world, content, leader), cfg["max_size"])


def _full_text(content, most: int) -> str:
    return "The party is full. " + ("It is the largest a party can be." if most >= content.config["party"]["max_size"] else "A leader with more leadership can lead more people.")


def size(world, leader_id: str) -> int:
    """The people in a leader's party now: the leader and the followers who are still in the world."""
    return 1 + len(members(world, leader_id))


def standing(world, content, leader) -> dict:
    """{size, limit, base, leadership, full, over, why} for the party screens: how many of how many, the leadership behind the limit, and why no one more can join ("" if someone can)."""
    from .leadership import leadership
    held, most, lead = size(world, leader.id), limit(world, content, leader), leadership(world, content, leader)
    why = ""
    if held > most:
        why = f"The party is over its limit of {most} ({held} now) and takes no one new until it is under."
    elif held == most:
        why = _full_text(content, most)
    return {"size": held, "limit": most, "base": content.config["party"]["base_size"], "leadership": lead, "full": held >= most, "over": held > most, "why": why}


def companion_castes(content) -> list:
    """The castes a leader may ask along (config companions.castes)."""
    return list((content.config.get("companions") or {}).get("castes") or ["combat"])


CASTE_LABELS = {"combat": "Fighter", "laborer": "Labourer", "noble": "Noble"}


def caste_of(content, person) -> str:
    return content.classes.get(getattr(person, "cls", ""), {}).get("caste") or ""


def caste_label(content, person) -> str:
    """What the lists call a person's caste: Fighter, Labourer or Noble."""
    return CASTE_LABELS.get(caste_of(content, person), "")


def _gathering(world) -> dict:
    return world.settings.get("gathering") or {}


def arrives_in(world, follower_id: str) -> int:
    """Beats until a follower who is still on the way stands with the leader; 0 if they are not on the way."""
    return max(0, _gathering(world).get(follower_id, 0) - world.cycle)


def view(world, leader_id: str, content=None) -> list:
    """[{id, name, cls, here, coming, arrives_in, label}] for the page: who is in the party, whether they stand with the leader now and,
    if not, that they are on the way and in how many beats. `label` is "here" or "on the way, about 18 min" (the clock needs `content`)."""
    from . import costs
    from .combat import combatant_of_person
    from .healing import wounds
    from .mana import pool
    from .recruit import STATS, _slots   # recruit imports this module, so the import waits until the call
    leader = world.npcs.get(leader_id)
    rows = []
    for fid in members(world, leader_id):
        other = world.npcs[fid]
        left = arrives_in(world, fid)
        here = left == 0 and leader is not None and other.place == leader.place and other.site == leader.site
        label = "here" if here else (f"on the way, about {costs.duration_label(left, content)}" if content is not None and left else "not here")
        hp, most = wounds(world, other)
        fighter = combatant_of_person(world, other)
        rows.append({"id": fid, "name": other.name, "cls": other.cls, "cls_label": other.cls.replace("_", " ").capitalize(), "caste": caste_of(content, other), "caste_label": caste_label(content, other),
                     "rank": monster_player.display_rank(content, other), "level": other.level, "here": here, "coming": left > 0,
                     "arrives_in": left, "label": label,
                     "condition": {"hp": round(hp, 1), "max": round(most, 1), "label": "Badly hurt" if most > 0 and hp < most * 0.6 else "Wounded" if most > 0 and hp < most - 1e-6 else "Unhurt"},
                     "mp": round(fighter.mp, 1), "max_mp": round(pool(world, other), 1),
                     "slots": _slots(world, content, other) if content is not None else [],
                     "stats": {key: round(getattr(fighter, key) * scale, 1 if key != "dodge" else 0) for key, _l, scale, _u in STATS}})
    return rows


def _goal(world, leader) -> dict:
    """Where a companion has to go to stand with the leader."""
    if leader.place and leader.place in world.places:
        return {"type": "place", "id": leader.place}
    if leader.site and leader.site in world.sites:
        return {"type": "site", "id": leader.site}
    return {"type": "zone", "id": leader.zone}


def walk_beats(world, content, leader, other) -> tuple[int | None, str]:
    """(beats the companion needs to reach the leader, "") or (None, why they cannot)."""
    from . import travel
    legs, why = travel.plan(world, content, other, _goal(world, leader))
    if legs is None:
        return None, why
    return sum(leg[2] for leg in legs), ""


def problem(world, content, leader, companion_ids: list, room: bool = True) -> str:
    """Why this party cannot be made ("" if it can): who may follow, and how many. `room=False` leaves the party's size out (the Recruit list asks who could be taken if there were room)."""
    from .playerchar import untouchable
    if not leader.controlled_by:
        return "only a player's character leads a party"
    if untouchable(leader):
        return "a character who is logged off, standing in or asleep cannot form a party"
    if leader.trip is not None or leader.shift:
        return "they are busy"
    if len(set(companion_ids)) != len(companion_ids):
        return "someone is named twice"
    if leader.id in followers(world):
        return "someone who follows another cannot lead a party"
    most = limit(world, content, leader)
    already = set(_table(world).get(leader.id, []))
    if room and set(companion_ids) - already:   # someone new: a party over its limit keeps its people and takes no one new, and no party takes more than its limit
        if size(world, leader.id) > most:
            return f"the party is over its limit of {most} and takes no one new until it is under"
        if 1 + len(companion_ids) > most:
            return _full_text(content, most)
    taken = {fid: lid for lid, ids in _table(world).items() if lid != leader.id for fid in ids}
    for cid in companion_ids:
        other = world.npcs.get(cid)
        if other is None or other.id == leader.id:
            return f"there is no companion called {cid}"
        if other.controlled_by or other.hidden or "wild" in other.tags:
            return f"{other.name} cannot join a party"
        if "retired" in other.tags:   # the retired masters and guards (T33): they teach and keep watch, they do not go adventuring
            return f"{other.name} has retired"
        if content.classes.get(other.cls, {}).get("caste") not in companion_castes(content):
            return f"{other.name} cannot be asked along"
        if other.away:
            from .instance import away_note
            return f"{other.name} is {away_note(world, other)}"
        if other.held or other.stand_in or other.trip is not None:
            return f"{other.name} is not free to join"
        if cid in taken:
            return f"{other.name} already follows someone"
        if cid not in already and (other.place != leader.place or other.site != leader.site):
            beats, why = walk_beats(world, content, leader, other)
            if beats is None:
                return f"{other.name} cannot get to you ({why})"
            most = content.config["dungeons"].get("gather_max_beats", 60)
            if beats > most:
                from . import costs
                return f"{other.name} is {costs.duration_label(beats, content)} away: ask someone nearer"
    return ""


def apply(world, content, leader_id: str, companion_ids: list) -> list:
    """Make (or, with no ids, break up) the leader's party now. Returns the events it made (the reason, as a "failed" event, if it cannot be
    done). A follower who is already in this party stays; one who joins must be standing with the leader."""
    leader = world.npcs.get(leader_id)
    if leader is None:
        return []
    start = len(world.events)
    why = problem(world, content, leader, list(companion_ids))
    if why:
        world.events.append(Event(cycle=world.cycle, kind="failed", text=f"{leader.name} could not form a party: {why.rstrip('.')}.", actor=leader_id, action="party"))
        return world.events[start:]
    table = world.settings.setdefault("parties", {})
    if companion_ids:
        coming = {}
        for cid in companion_ids:
            other = world.npcs[cid]
            if cid in _table(world).get(leader_id, []):
                if arrives_in(world, cid):
                    coming[cid] = _gathering(world)[cid]  # already on the way
            elif (other.place, other.site) != (leader.place, leader.site):
                coming[cid] = world.cycle + walk_beats(world, content, leader, other)[0]
        table[leader_id] = list(companion_ids)
        from .commitments import interrupt
        for cid in companion_ids:  # a player's asking them along is an offer: they stop what they were committed to
            interrupt(world.npcs[cid], "offer")
        names = ", ".join(world.npcs[c].name for c in companion_ids)
        text = f"{leader.name} takes {names} along."
        if coming:
            from . import costs
            text += " " + "; ".join(f"{world.npcs[c].name} is on the way, about {costs.duration_label(due - world.cycle, content)}" for c, due in coming.items()) + "."
        world.events.append(Event(cycle=world.cycle, kind="party", text=text, actor=leader_id, action="party"))
    elif table.pop(leader_id, None):
        coming = {}
        world.events.append(Event(cycle=world.cycle, kind="party", text=f"{leader.name} goes on alone.", actor=leader_id, action="party"))
    else:
        coming = {}
    _set_gathering(world, leader_id, coming)
    if not table:
        world.settings.pop("parties", None)  # a world nobody has formed a party in carries no trace of the table
    locations.invalidate(world)
    return world.events[start:]


def _set_gathering(world, leader_id: str, coming: dict) -> None:
    """Replace what this leader's followers are still walking to with `coming`; other leaders' followers keep theirs, and anyone who follows
    no one has nothing to walk to."""
    keep = {fid: due for fid, due in _gathering(world).items() if fid in followers(world) and fid not in _table(world).get(leader_id, [])}
    keep.update(coming)
    if keep:
        world.settings["gathering"] = keep
    else:
        world.settings.pop("gathering", None)


def follow(world, content, beat: int | None = None) -> None:
    """Stand every follower where their leader stands. A follower still on the way to the leader (gathering) stays put until their beat;
    parties whose leader is gone are dissolved, and followers who are gone are dropped."""
    table = world.settings.get("parties")
    if not table:
        return
    beat = world.cycle if beat is None else beat
    gathering = world.settings.get("gathering") or {}
    for leader_id in sorted(table):
        leader = world.npcs.get(leader_id)
        if leader is None:
            del table[leader_id]
            continue
        table[leader_id] = [fid for fid in table[leader_id] if fid in world.npcs]
        for fid in table[leader_id]:
            other = world.npcs[fid]
            if fid in gathering:
                if beat < gathering[fid]:
                    continue  # still walking to them
                del gathering[fid]
                world.events.append(Event(cycle=world.cycle, kind="party", text=f"{other.name} catches up with {leader.name}.", actor=fid, action="party"))
            if (other.zone, other.site, other.place, other.region) == (leader.zone, leader.site, leader.place, leader.region):
                continue
            if leader.site and leader.site in world.sites:
                locations.put(world, other, leader.site, leader.place)
            elif leader.zone in world.zones:
                locations.set_zone(world, other, leader.zone)
    for leader_id in [k for k, v in table.items() if not v]:
        del table[leader_id]
    if not table:
        world.settings.pop("parties", None)
    for fid in [f for f in gathering if f not in followers(world)]:
        del gathering[fid]
    if gathering:
        world.settings["gathering"] = gathering
    else:
        world.settings.pop("gathering", None)
    locations.invalidate(world)


def asking_place(world, content, leader) -> bool:
    """Whether the leader stands at a place where companions are asked (config companions.places: the guild hall and the inn)."""
    place = world.places.get(leader.place) if leader.place else None
    return place is not None and place.kind in (content.config.get("companions") or {}).get("places", ["guild_hall", "inn"])


def candidates(world, content, leader) -> list:
    """Whom a player's character could ask to come along from where they stand: fighters they know (those met, whoever stands with them, the guild's
    roster at the hall) who are free and not already following, those standing here first, then by level, as many as config companions.menu_max."""
    from . import knowledge
    if not asking_place(world, content, leader) or leader.shift or leader.trip is not None:
        return []
    cfg = content.config.get("companions") or {}
    follows = set(members(world, leader.id))
    out = []
    for oid in sorted(knowledge.known_people(world, content, leader)):
        other = world.npcs.get(oid)
        if other is None or oid in follows or oid == leader.id or other.controlled_by:
            continue
        if problem(world, content, leader, members(world, leader.id) + [oid]):
            continue
        out.append(other)
    out.sort(key=lambda o: closeness_key(leader, o))
    return [o.id for o in out[:cfg.get("menu_max", 8)]]


def closeness_key(leader, other) -> tuple:
    """Who to offer first: the people nearest the leader's own level (then in strength), those standing with them before the rest, then by id.
    A newcomer is shown fighters like themselves, not the strongest captain of the hall."""
    own = leader.power if leader.power > 0 else 1.0
    return (abs(other.level - leader.level), abs(math.log(max(other.power, 1e-6) / own)),
            not (other.place == leader.place and other.site == leader.site), other.id)


def fit(content, leader, other) -> dict:
    """How someone stands against the leader, for the list: {"fit": "weaker" | "suits" | "stronger" | "far_beyond", "fit_label", "look"}. It is the same
    ratio of power that `knowledge.look` words, so the label never says more than the look does."""
    from . import knowledge
    ratio = other.power / leader.power if leader.power > 0 else float("inf")
    if ratio < 0.5:
        kind, label = "weaker", "weaker than you"
    elif ratio < 2.0:
        kind, label = "suits", "suits you"
    elif ratio < 4.0:
        kind, label = "stronger", "stronger than you"
    else:
        kind, label = "far_beyond", "far beyond you"
    return {"fit": kind, "fit_label": label, "look": knowledge.look(content, leader.power, other.power)}
