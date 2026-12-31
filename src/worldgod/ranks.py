"""Ranks: dungeons and adventurers are graded from F (rookie) to A (the strongest).

A dungeon's rank comes from its strength (see config `ranks.strength_floor`), unless its theme sets one.
An adventurer's rank starts at F. They move up one rank after clearing dungeons of their own rank
`clears_to_promote` times. A party's rank is the lowest rank among its members.

Adventurers only enter dungeons of exactly their party's rank (adventuring.py), so rookies are never crowded out
by stronger parties, and strong parties never waste themselves on lower dungeons.
"""
from __future__ import annotations


def letters(content) -> list[str]:
    return list(content.config["ranks"]["letters"])


def index(content, rank: str) -> int:
    return letters(content).index(rank)


def rank_for_strength(content, strength: float) -> str:
    """The highest rank whose strength floor the strength reaches."""
    floors = content.config["ranks"]["strength_floor"]
    best = letters(content)[0]
    for rank in letters(content):
        if strength >= floors[rank]:
            best = rank
    return best


def floor_of(content, rank: str) -> float:
    return content.config["ranks"]["strength_floor"][rank]


def mid_strength(content, rank: str) -> float:
    """A strength in the middle of this rank's band, so a dungeon made to this rank sits safely inside it."""
    order = letters(content)
    lo = floor_of(content, rank)
    i = order.index(rank)
    if i + 1 < len(order):
        return (lo + floor_of(content, order[i + 1])) / 2
    return lo + 0.6  # the top band has no ceiling; give it a little room above its floor


def party_rank(content, members) -> str:
    """The lowest rank in the party, among its fighters: a labourer or a noble in it does not set the rank (they hold none that counts), unless no one in it fights, and then the first member's (the
    leader's) is the party's. A party with no one in it has the lowest rank."""
    members = list(members)
    fighters = [m for m in members if content.classes.get(getattr(m, "cls", ""), {}).get("caste") not in ("laborer", "noble")]
    ranks = [getattr(m, "rank", "F") for m in (fighters or members[:1])] or [letters(content)[0]]
    return min(ranks, key=lambda r: index(content, r))


def promote_if_due(content, person) -> bool:
    """Move a person up one rank once they have cleared enough dungeons of their own rank. True if they moved."""
    need = content.config["ranks"]["clears_to_promote"]
    order = letters(content)
    i = order.index(person.rank)
    if person.clears < need or i + 1 >= len(order):
        return False
    person.rank = order[i + 1]
    person.clears = 0
    return True
