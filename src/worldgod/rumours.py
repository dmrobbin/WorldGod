"""How a new player hears of a dungeon: the talk at the inn, and the notice board at the adventurers' guild.

Both are instant actions a player's character takes where they are done (`ask_rumours` at an inn, `read_notice_board` at a guild hall;
actions.yaml, effect `hear_rumours`). What they hear is the open dungeons nearest to where they stand: the inn tells of the nearest two and
where they lie, the board lists up to five with the rank and the party each asks for. The dungeons they learn of go into their own list of
known sites (person.known_sites), so they are in `exits.sites`, on the map, and can be entered (dungeon_choices.known_to), whether or not
word of them has reached the region by rumour. The dungeon the character could take that lies nearest is also held for them (reservations.py).
"""
from __future__ import annotations

from . import costs, knowledge, lore, ranks, reservations, travel
from .names import upfirst

INN_LIMIT, BOARD_LIMIT = 2, 5


def _candidates(world, person) -> list:
    here = world.zones[person.zone]
    found = []
    for d in world.dungeons.values():
        site = world.sites.get(f"dungeon:{d.id}")
        if d.status == "open" and site is not None:  # (a starter dungeon is known to no region yet: starter.py)
            there = world.zones[site.zone]
            found.append((abs(there.x - here.x) + abs(there.y - here.y), d.id, d, site))
    return sorted(found, key=lambda c: (c[0], c[1]))


def hear(world, content, person, mode: str) -> str:
    """What the character is told (a sentence for the log), and what they now know. `mode` is "inn" or "board"."""
    if not person.zone:
        return ""
    from . import starter
    starter.ensure_for(world, content, person)  # a newcomer at the lowest rank is never told there is nothing within reach
    found = _candidates(world, person)[:BOARD_LIMIT if mode == "board" else INN_LIMIT]
    roads = " " + knowledge.realm_words(content, world.pressure.score) if mode == "inn" else ""  # the talk at an inn is also how things stand in the realm, in words
    cfg = content.config["knowledge"]["news"]
    word = lore.news(world, content, person, cfg["inn_lines"] if mode == "inn" else cfg["board_lines"])  # what has happened elsewhere, a day or more ago (S6)
    if word:
        roads += (" Word from elsewhere: " if mode == "inn" else ". Word brought in: ") + " ".join(word)
    if not found:
        return ("no dungeon is posted" if mode == "board" else "no one has news of a dungeon.") + roads
    own = ranks.index(content, ranks.party_rank(content, [person]))
    from . import party
    need, most = content.config["guild"]["min_party"], party.limit(world, content, person)
    told, claimed = [], False
    for _, _, d, site in found:
        if person.known_sites is None:
            person.known_sites = []
        if site.id not in person.known_sites:
            person.known_sites.append(site.id)
        legs, _why = travel.plan(world, content, person, {"type": "site", "id": site.id}) if person.site else (None, "")
        away = f", about {costs.duration_label(sum(leg[2] for leg in legs), content)} away" if legs else ""
        name = upfirst(site.name)
        told.append(f"{name} (rank {d.rank}, a party of {need} to {most}){away}" if mode == "board" else f"{name}, rank {d.rank}{away}")
        if not claimed and ranks.index(content, d.rank) <= own:
            reservations.reserve(world, content, person, d.id, sum(leg[2] for leg in legs) if legs else 0)
            claimed = True
    from . import counter
    sign = ". Sign on with the guild first: the counter here takes you on" if mode == "board" and counter.sign_on_cfg(content)["required"] and not counter.signed_on(person) else ""
    return ("posted: " if mode == "board" else "the talk is of ") + "; ".join(told) + ("." + roads if mode == "inn" else sign + roads)
