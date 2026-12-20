"""What a character has learned: the places they have been, the foes they have fought, what they were told, what they read, and what they
heard from elsewhere (docs/KNOWLEDGE_G6.md, slices S5 and S6).

Everything here writes only for a controlled person, and only into their own knowledge fields (`known_zones`, `known_sites`, `bestiary`,
`news_heard`, and the pack), so a world with no player never touches it and the simulation's digests do not move. Nothing here draws a random
number: what a teller says, what a map shows and which news is heard are all worked out from the world as it stands.

  visit(...)        called whenever a controlled person is put somewhere: the zone and the ones beside it join their map, and the settlements
                    and open dungeons that stand on the zone they are in become known.
  learn_foe(...)    after a fight in a dungeon: the foe's entry in their bestiary, sharper the more of them they have fought.
  ask(...)          what a person tells one who asks: the nearest place of their own country that the asker does not know of yet.
  buy / read        a traveller's map and a field guide: sold at a counter, kept in the pack, used up when read.
  news(...)         a line or two of what happened elsewhere, a day or more ago, in words with no numbers (S6).
  bestiary_view, pack_view, lore_view   what the page shows.
"""
from __future__ import annotations

import re

from . import costs, knowledge, locations, schedule, spellbooks, travel
from .dungeon import foes_of
from .money import burn, coins, person_account, transfer, treasury_of
from .names import upfirst
from .rules import coin_of


def _controlled(person) -> bool:
    return bool(getattr(person, "controlled_by", ""))


def _cfg(content) -> dict:
    return content.config["knowledge"]


# --- zones: where they have been ------------------------------------------------------------------------------------------------------

def _learn_zone(world, person, zone_id: str) -> None:
    if zone_id not in world.zones:
        return
    if person.known_zones is None:
        person.known_zones = []
    if zone_id not in person.known_zones:
        person.known_zones.append(zone_id)


def _learn_site(person, site_id: str) -> None:
    if person.known_sites is None:
        person.known_sites = []
    if site_id not in person.known_sites:
        person.known_sites.append(site_id)


def visit(world, person) -> None:
    """A controlled person has been put on a zone: it and the zones beside it are on their map now, and so is whatever stands on the zone itself,
    a village they pass through or the mouth of a dungeon they come upon."""
    if not _controlled(person) or person.zone not in world.zones:
        return
    _learn_zone(world, person, person.zone)
    for other in travel.neighbours(world, person.zone):
        _learn_zone(world, person, other)
    for site in world.sites.values():
        if site.zone != person.zone:
            continue
        if site.kind == "settlement":
            _learn_site(person, site.id)
        elif site.kind == "dungeon":
            dungeon = world.dungeons.get(site.ref)
            if dungeon is not None and dungeon.status == "open":
                _learn_site(person, site.id)


# --- the bestiary: what they have fought ---------------------------------------------------------------------------------------------

def _foe_notes(content, room, fought: int) -> list:
    """What a second and a third fight teach about a foe, in words: how fast it is, then what it wears."""
    words = _cfg(content)["foe_notes"]
    notes = []
    if fought >= 2:
        notes.append(words["quick"] if room.speed >= words["quick_from"] else words["slow"] if room.speed <= words["slow_to"] else words["steady"])
    if fought >= 3:
        notes.append(words["armoured"] if room.armour >= words["armoured_from"] else words["bare"])
    return notes


def learn_foe(world, content, members: dict, fighters: dict, room, slain: bool) -> None:
    """After a fight: each controlled member's bestiary gains the foe (or learns more of it). `members` is {key: person}, `fighters` {key:
    Combatant} (so the foe is judged against the one who fought it). The look is the foe's power over theirs, in words (knowledge.look)."""
    foe_power = room.hp * max(room.attack, 0.0)
    for key, person in members.items():
        if not _controlled(person) or key not in fighters:
            continue
        own = fighters[key]
        if person.bestiary is None:
            person.bestiary = {}
        entry = person.bestiary.setdefault(room.label, {"fought": 0, "slain": 0, "look": "", "notes": []})
        entry["fought"] += 1
        entry["slain"] += 1 if slain else 0
        entry["look"] = knowledge.look(content, own.max_hp * max(own.attack, 0.1), foe_power)
        entry["notes"] = _foe_notes(content, room, entry["fought"])


def learn_wild(world, content, person, name: str, own, foe, slain: bool) -> None:
    """After a hunt or a meeting on the road: a controlled person's bestiary gains the wild foe (or learns more of it), by the name the fight showed
    (an elder is its own entry). `own` and `foe` are the two Combatants. The look is the foe's power over theirs, in words; a second fight teaches
    its speed, a third what it wears, as in a dungeon."""
    if not _controlled(person):
        return
    if person.bestiary is None:
        person.bestiary = {}
    entry = person.bestiary.setdefault(name, {"fought": 0, "slain": 0, "look": "", "notes": []})
    entry["fought"] += 1
    entry["slain"] += 1 if slain else 0
    entry["look"] = knowledge.look(content, own.max_hp * max(own.attack, 0.1), foe.max_hp * max(foe.attack, 0.0))
    entry["notes"] = _foe_notes(content, foe, entry["fought"])


def _guide_foes(world, content, person) -> list:
    """The foes of the dungeons this person knows of, as [(label, room)] with one room for each kind: what a field guide writes up."""
    from .dungeon_choices import known_to
    found: dict = {}
    for dungeon in sorted(world.dungeons.values(), key=lambda d: d.id):
        if dungeon.status == "open" and known_to(person, dungeon):
            for room in dungeon.rooms:
                for foe in foes_of(room):  # a room's own monster and the foes that stand with it
                    if foe.label and foe.label not in found:
                        found[foe.label] = foe
    return sorted(found.items())


# --- told: ask a person --------------------------------------------------------------------------------------------------------------

def _tellable(world, teller) -> list:
    """The sites a person of this country can tell of: its settlements, and the open dungeons word of which has reached it."""
    out = []
    for sid, site in world.sites.items():
        if site.zone not in world.zones:
            continue
        if site.kind == "settlement" and world.zones[site.zone].region == teller.region:
            out.append(sid)
        elif site.kind == "dungeon":
            dungeon = world.dungeons.get(site.ref)
            if dungeon is not None and dungeon.status == "open" and teller.region in dungeon.known:
                out.append(sid)
    return out


def _unknown_to(world, asker, teller) -> list:
    """What the teller could tell the asker, the nearest first."""
    known = locations.known_sites(world, asker) | set(asker.known_sites or [])
    here = world.zones[asker.zone]
    options = [sid for sid in _tellable(world, teller) if sid not in known]
    return sorted(options, key=lambda s: (abs(world.zones[world.sites[s].zone].x - here.x) + abs(world.zones[world.sites[s].zone].y - here.y), s))


def _asked_key(world, content, teller) -> str:
    return f"ask:{teller.id}:{world.cycle // schedule.day_beats(content)}"


def can_ask(world, content, asker, teller) -> bool:
    """Whether this person has something new to tell this one, and has not been asked already today."""
    if not asker.zone or asker.zone not in world.zones or teller is None or teller.id == asker.id:
        return False
    if _asked_key(world, content, teller) in (asker.news_heard or []):
        return False
    return bool(_unknown_to(world, asker, teller))


def ask_refusal(world, content, asker, teller) -> str:
    if teller is None:
        return "they are not here"
    if _asked_key(world, content, teller) in (asker.news_heard or []):
        return "they have told you what they know for today"
    if not _unknown_to(world, asker, teller):
        return "they have nothing new to tell you"
    return ""


def ask(world, content, asker, teller) -> str:
    """The teller names the nearest place of their country the asker does not know of: where it lies and how far. The asker knows it from now
    on (their list of known sites, and the zone on their map). Returns the line for the log."""
    options = _unknown_to(world, asker, teller)
    if not options:
        return f"{teller.name} has nothing new to tell you"
    if asker.news_heard is None:
        asker.news_heard = []
    asker.news_heard.append(_asked_key(world, content, teller))
    sid = options[0]
    site = world.sites[sid]
    _learn_site(asker, sid)
    _learn_zone(world, asker, site.zone)
    legs, _why = travel.plan(world, content, asker, {"type": "site", "id": sid}) if asker.site or asker.zone else (None, "")
    where = locations.direction(world.zones[asker.zone], world.zones[site.zone])
    away = f", about {costs.duration_label(sum(leg[2] for leg in legs), content)} away" if legs else ""
    kind = f"rank {world.dungeons[site.ref].rank} dungeon" if site.kind == "dungeon" and site.ref in world.dungeons else "settlement"
    return f"{teller.name} tells of {upfirst(site.name)}, a {kind} to the {where}{away}"


# --- read: items kept in the pack ----------------------------------------------------------------------------------------------------

def items(content) -> dict:
    return _cfg(content)["items"]


def item_label(content, item_id: str) -> str | None:
    spec = items(content).get(item_id)
    return spec["label"] if spec else spellbooks.label(content, item_id)


def carried(content, person) -> list:
    """The readable items in the pack, sorted: [item id]. The map and the guide, and the spell books (a scroll is cast in a fight, not read)."""
    pack = person.inventory or {}
    return sorted([i for i in items(content) if pack.get(i, 0) >= 1] + spellbooks.carried(content, person, "book"))


def price(content, item_id: str) -> float:
    return float(items(content)[item_id]["price"])


def buy_refusal(world, content, buyer, item_id: str) -> str:
    if item_id not in items(content):
        return "that is not sold here"
    if (buyer.inventory or {}).get(item_id, 0) >= 1:
        return "you already carry one"
    if coin_of(world, buyer) + 1e-9 < price(content, item_id):
        return "cannot afford it"
    return ""


def buy(world, content, buyer, item_id: str) -> str:
    """Take the coin (it goes to the realm that owns the land) and put the item in the pack. Returns what the log says."""
    cost = price(content, item_id)
    label = item_label(content, item_id)
    dst = treasury_of(world, buyer.region) if buyer.region in world.regions else None
    if dst is not None:
        transfer(world, person_account(world, buyer), dst, cost, f"{buyer.name} buys {label.lower()}")
    else:
        burn(world, person_account(world, buyer), cost, f"{buyer.name} buys {label.lower()}")
    buyer.inventory[item_id] = buyer.inventory.get(item_id, 0) + 1
    return f"{label}, for {coins(cost)} coin"


def _map_region(world, person):
    """The neighbouring country a traveller's map shows: the nearest one (by name order) with a settlement the reader does not yet know."""
    known = locations.known_sites(world, person) | set(person.known_sites or [])
    for rid in sorted(world.regions[person.region].neighbors if person.region in world.regions else []):
        unknown = [s for s in world.sites.values() if s.kind == "settlement" and s.zone in world.zones and world.zones[s.zone].region == rid and s.id not in known]
        if unknown:
            return rid, sorted(unknown, key=lambda s: s.id)
    return None, []


def read_refusal(world, content, reader, item_id: str) -> str:
    if spellbooks.parse(content, item_id) is not None:
        return spellbooks.read_refusal(content, reader, item_id)
    if item_id not in items(content) or (reader.inventory or {}).get(item_id, 0) < 1:
        return "you do not carry that"
    if item_id == "traveller_map" and _map_region(world, reader)[0] is None:
        return "the map shows nothing you do not know"
    if item_id == "field_guide" and not _guide_foes(world, content, reader):
        return "you know of no dungeon it could tell you of"
    return ""


def read(world, content, reader, item_id: str) -> str:
    """Use the item up and learn what it holds. A traveller's map shows the zones and settlements of one country next door; a field guide opens
    an entry in the bestiary for every foe of the dungeons the reader knows of; a spell book teaches its spell."""
    if spellbooks.parse(content, item_id) is not None:
        return spellbooks.read(content, reader, item_id)
    reader.inventory[item_id] -= 1
    label = item_label(content, item_id)
    if item_id == "traveller_map":
        rid, settlements = _map_region(world, reader)
        for zid in sorted(z.id for z in world.zones.values() if z.region == rid):
            _learn_zone(world, reader, zid)
        for site in settlements:
            _learn_site(reader, site.id)
        names = ", ".join(upfirst(s.name) for s in settlements)
        return f"it shows the lands of {world.regions[rid].name}: {names}"
    if item_id == "field_guide":
        if reader.bestiary is None:
            reader.bestiary = {}
        opened = []
        own = combatant_power(world, reader)
        for foe, room in _guide_foes(world, content, reader):
            if foe not in reader.bestiary:
                reader.bestiary[foe] = {"fought": 0, "slain": 0, "look": knowledge.look(content, own, room.hp * max(room.attack, 0.0)),
                                        "notes": [], "guide": True}
                opened.append(foe)
        return "it tells of " + (", ".join(opened) if opened else "nothing you did not know")
    return f"read the {label.lower()}"


def combatant_power(world, person) -> float:
    from .combat import combatant_of_person
    me = combatant_of_person(world, person)
    return me.max_hp * max(me.attack, 0.1)


# --- news from elsewhere (S6) ------------------------------------------------------------------------------------------------------

_KINDS = ("famine", "death", "crime", "brood", "wild", "balance", "dungeon")


def _news_line(world, event, here_name: str) -> str | None:
    """One line of rumour for an event, with the numbers and names of the powerful taken out, or None if it is not the sort of thing that is
    passed on (or is about the country the hearer stands in)."""
    text = event.text
    region_of_text = next((r.name for r in sorted(world.regions.values(), key=lambda r: -len(r.name)) if r.name in text), "")
    if event.kind == "famine":
        if not region_of_text:
            return None
        line = f"Famine has gripped {region_of_text}."
    elif event.kind == "death":
        if "starved" in text or not region_of_text:
            return None
        who = text.split(" has fallen")[0]
        if event.actor in world.npcs and world.npcs[event.actor].role in ("leader", "captain"):
            line = f"{who} has fallen in {region_of_text}."
        else:
            line = f"Someone of note has fallen in {region_of_text}."
    elif event.kind == "crime":
        actor = world.npcs.get(event.actor) if event.actor else None
        region_of_text = world.regions[actor.region].name if actor is not None and actor.region in world.regions else ""
        if not region_of_text:
            return None
        line = f"A thief has been at work in {region_of_text}."
    elif event.kind == "brood":
        if not region_of_text:
            return None
        line = f"Creatures of the brood have been seen crossing into {region_of_text}."
    elif event.kind == "wild" and "grown larger" in text:  # a line that has grown bold (wild.note)
        match = re.match(r"(?:[Aa]n?) ([a-z' -]+?) grown larger than any seen before is spoken of near ([A-Z][\w' -]+?)\.?$", text)
        if not match:
            return None
        region_of_text = match.group(2)
        line = f"Travellers speak of a {match.group(1)} grown bolder near {region_of_text}."
    elif event.kind == "wild":
        match = re.match(r"(?:[Aa]n?|[Tt]he) ([a-z' -]+?) appears near ([A-Z][\w' -]+?)\.?$", text)
        if not match:
            return None
        region_of_text = match.group(2)
        line = f"A {match.group(1)} has been seen near {region_of_text}."
    elif event.kind == "balance":
        line = text if text.endswith(".") else text + "."
        region_of_text = ""
    elif event.kind == "dungeon":
        if " makes a " not in text:
            return None
        match = re.search(r" makes an? (.+?) at ([A-Z][\w' -]+?) \(", text)
        if not match:
            return None
        region_of_text = match.group(2)
        line = f"A {match.group(1)} has opened near {region_of_text}."
    else:
        return None
    if region_of_text and region_of_text == here_name:
        return None  # what happens here is not news: the one hearing it is standing in it
    return line


def news(world, content, person, limit: int) -> list:
    """Up to `limit` lines of what has happened elsewhere, none newer than a day (word is slow) nor older than the window, none the person has
    heard already. The ones they hear are noted in `news_heard` so they are not told twice."""
    cfg = _cfg(content)["news"]
    day = schedule.day_beats(content)
    newest, oldest = world.cycle - cfg["delay_days"] * day, world.cycle - cfg["window_days"] * day
    here_name = world.regions[person.region].name if person.region in world.regions else ""
    heard = set(person.news_heard or [])
    lines = []
    for event in reversed(world.events):
        if event.cycle < oldest:
            break
        if event.cycle > newest or event.kind not in _KINDS:
            continue
        line = _news_line(world, event, here_name)
        if line is None or line in heard or line in lines:
            continue
        lines.append(line)
        if len(lines) >= limit:
            break
    if lines:
        person.news_heard = [*(person.news_heard or []), *lines][-cfg["remember"]:]
    return lines


# --- views -----------------------------------------------------------------------------------------------------------------------------

def bestiary_view(world, content, person) -> list:
    """[{"name", "look", "fought", "slain", "notes", "guide"}], by name. Words, and the number of times they have fought it (they were there)."""
    out = []
    for name, entry in sorted((person.bestiary or {}).items()):
        row = {"name": upfirst(name), "look": entry.get("look", ""), "notes": list(entry.get("notes", [])), "fought": entry.get("fought", 0),
               "slain": entry.get("slain", 0), "from_guide": bool(entry.get("guide")) and not entry.get("fought", 0)}
        out.append(row)
    return out


def pack_view(world, content, person) -> list:
    """The readable things carried: [{"id", "label", "blurb", "count", "can_read", "reason"}]."""
    out = []
    for item_id in carried(content, person):
        reason = read_refusal(world, content, person, item_id)
        found = spellbooks.parse(content, item_id)
        blurb = f"Teaches {content.spells[found[1]]['label']} to whoever reads it. Casting it needs a Spell book skill." if found else items(content)[item_id].get("blurb", "")
        out.append({"id": item_id, "label": item_label(content, item_id), "blurb": blurb,
                    "count": int(person.inventory.get(item_id, 0)), "can_read": not reason, "reason": reason})
    for item_id in spellbooks.carried(content, person, "scroll"):   # a scroll is kept in the pack and cast from the Items group in a fight
        out.append({"id": item_id, "label": item_label(content, item_id), "blurb": f"Casts {content.spells[spellbooks.parse(content, item_id)[1]]['label']} once, in a fight, at no mana. It needs no Spell book skill.",
                    "count": int(person.inventory.get(item_id, 0)), "can_read": False, "reason": ""})   # nothing to refuse: the blurb says it is cast in a fight
    return out


def lore_view(world, content, person) -> dict:
    """What the character has learned, for one screen: {"bestiary": [...], "pack": [...]}."""
    return {"bestiary": bestiary_view(world, content, person), "pack": pack_view(world, content, person)}
