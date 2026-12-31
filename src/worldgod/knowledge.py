"""G6: what the character is told, which is less than what the simulation holds (docs/KNOWLEDGE_G6.md).

Everything here is a view. Nothing draws from the world's random numbers or changes the world, so the digests cannot move. The
words and the cut points between them are in `content/config.yaml` under `knowledge:`, where a designer tunes them.

The god's view is a switch on the server (`--god` on the studio, or WORLDGOD_GOD=1), off by default. With it on, an answer to the
play page carries the numbers it would otherwise hold back, under a `god` key; with it off the key is not there at all.
"""
from __future__ import annotations

import os

_god = os.environ.get("WORLDGOD_GOD", "") not in ("", "0", "false", "no")


def god() -> bool:
    """Whether the god's view is on: the raw numbers ride along under a `god` key in what the play page is sent."""
    return _god


def set_god(on: bool) -> None:
    global _god
    _god = bool(on)


def _cfg(content) -> dict:
    return content.config["knowledge"]


# --- the words for the numbers ---------------------------------------------------------------------------------------------------------

def difficulty(content, dungeon, own_rank: str) -> str:
    """How hard a dungeon is for the one looking, in words. Its rank letter is posted by the guild; this is where its strength sits in that
    rank's band (the bands the ranks are built on: ranks.strength_floor), against the looker's own rank."""
    from . import ranks
    cfg = _cfg(content)["difficulty"]
    gap = ranks.index(content, dungeon.rank) - ranks.index(content, own_rank)
    if gap <= -2:
        return cfg["far_below"]
    if gap == -1:
        return cfg["below"]
    if gap == 1:
        return cfg["above"]
    if gap >= 2:
        return cfg["far_above"]
    letters = ranks.letters(content)
    low = ranks.floor_of(content, dungeon.rank)
    i = letters.index(dungeon.rank)
    high = ranks.floor_of(content, letters[i + 1]) if i + 1 < len(letters) else low + (low - ranks.floor_of(content, letters[i - 1]))  # the top rank's band is as wide as the one below
    place = (dungeon.strength - low) / (high - low) if high > low else 0.0
    first, second = cfg["thirds"]
    return cfg["easy"] if place < first else cfg["fair"] if place < second else cfg["hard"]


def look(content, own_power: float, other_power: float) -> str:
    """What someone looks like next to you, from their power over yours. Never a number."""
    ratio = other_power / own_power if own_power > 0 else float("inf")
    for under, words in _cfg(content)["look"]:
        if ratio < under:
            return words
    return _cfg(content)["look"][-1][1]


def far_beyond(content, own_power: float, other_power: float) -> bool:
    """Whether someone is in the look's last bracket, "far beyond you": the same ratio of power that party.fit calls `far_beyond` (4 times yours)."""
    ratio = other_power / own_power if own_power > 0 else float("inf")
    return ratio >= _cfg(content)["look"][-2][0]


def condition(content, hp: float, max_hp: float) -> dict:
    """A foe's health as a bar's length (0 to 1) and a word."""
    if hp <= 0:
        return {"fraction": 0.0, "condition": "down"}
    fraction = min(1.0, hp / max_hp) if max_hp > 0 else 0.0
    for least, word in _cfg(content)["condition"]:
        if fraction >= least:
            return {"fraction": round(fraction, 2), "condition": word}
    return {"fraction": round(fraction, 2), "condition": _cfg(content)["condition"][-1][1]}


def realm_words(content, score: float) -> str:
    """The state of the realm as the talk at an inn has it."""
    for under, line in _cfg(content)["realm"]:
        if score < under:
            return line
    return _cfg(content)["realm"][-1][1]


# --- the fight ---------------------------------------------------------------------------------------------------------------------------

def combat_for_player(content, view: dict) -> dict:
    """The seat's view of a turn as the page is sent it. You see your own side's numbers; a foe is a bar and a word, and what it carries is not
    yours to count. (The seat keeps the numbers: the fight needs them, and the god's view shows them.)"""
    fighters = view.get("fighters")
    if not fighters:
        return dict(view)
    mine = next((f["side"] for f in fighters if f["key"] == view.get("actor")), "party")
    shown = []
    for f in fighters:
        if f["side"] == mine:
            shown.append(dict(f))
        else:
            shown.append({"key": f["key"], "name": f["name"], "side": f["side"], **condition(content, f["hp"], f["max_hp"])})
    return {**view, "fighters": shown}


def combat_events_for_player(content, events: list, own_key: str | None) -> list:
    """The fight's structured events (combat._Tape) as the page is sent them. As in a turn's view, a foe is a bar and a word: its hit points,
    mana and power are not sent, but how hurt it looks (condition and fraction), and in the line-up how it looks next to the player's own
    fighter (`look`, never a number). A foe's level is sent in the line-up, unless the foe is far beyond the player (see far_beyond): then the row
    says `far_above: true` and neither the number nor its rank is in it at all. Your own side's numbers are sent. The events themselves are not changed."""
    def foe_fields(row: dict, hp_key: str, max_key: str) -> dict:
        out = {k: v for k, v in row.items() if k not in (hp_key, max_key, "mp", "mp_max", "level", "power", "mp_after", "actor_after")}
        out.update(condition(content, row[hp_key], row[max_key]))
        return out
    shown = []
    for e in events:
        if e["type"] == "lineup":
            own = next((f for f in e["fighters"] if f["key"] == own_key), None)
            rows = []
            for f in e["fighters"]:
                if f["side"] == "party":
                    rows.append({k: v for k, v in f.items() if k != "power"})
                else:
                    row = foe_fields(f, "hp", "max_hp")
                    if own is not None:
                        row["look"] = look(content, own["power"], f["power"])
                        if far_beyond(content, own["power"], f["power"]):
                            row["far_above"] = True  # a skull on the page, in place of the level
                            row.pop("rank", None)    # and its rank is as hidden as its level
                        elif f.get("level"):
                            row["level"] = f["level"]
                    rows.append(row)
            shown.append({**e, "fighters": rows})
        elif e["type"] == "turn":
            row = dict(e)
            if e["side"] != "party":
                row.pop("mp_after")
                row["actor_after"] = foe_fields(e["actor_after"], "hp", "max_hp")
            row["targets"] = [foe_fields(t, "hp_after", "max_hp") if t["side"] != "party" else dict(t) for t in e["targets"]]
            shown.append(row)
        elif e["type"] == "tick" and e["side"] != "party":
            shown.append(foe_fields(e, "hp_after", "max_hp"))
        else:
            shown.append(e)
    return shown


# --- what a story is ---------------------------------------------------------------------------------------------------------------------

def players_story(rows: list, person) -> list:
    """The rows of an event list that are this character's own story: what they did, and what names them. The rest (the world's own
    lines, a god's spend on a dungeon) is not told to them."""
    return [r for r in rows if r["actor"] == person.id or person.name in r["text"]]


# --- who they know ---------------------------------------------------------------------------------------------------------------------

def known_people(world, content, person) -> set:
    """The ids of the people a character could name as a companion: those they have met, those already with them, whoever stands where they stand,
    and everyone on the guild's
    roster (its fighters) while they stand in a guild hall (the roster says a name, a class and a rank, and nothing more)."""
    from . import party
    known = set(person.met or []) | set(party.members(world, person.id))
    if person.place:  # whoever stands with them: they can be spoken to, and asked
        known |= {o.id for o in world.npcs.values() if o.place == person.place and o.site == person.site and not o.hidden and not o.away}
    place = world.places.get(person.place) if person.place else None
    if place is not None and place.kind == "guild_hall":
        known |= {o.id for o in world.npcs.values() if o.region == person.region and o.zone in world.zones and not o.away   # the placed: a newcomer is on the roster at the next action tick
                  and content.classes.get(o.cls, {}).get("caste") == "combat"}   # the guild's roster lists fighters: a worker or a noble is asked once met or standing here
    return known
