"""What the player page is told about the player's own character (docs/LOCATION_MODEL.md, 8.4; Daryl's rule: a player always sees
their own numbers). Two blocks, both plain JSON-able dicts, built from the world and never changing it:

numbers(world, content, person) -> {
    "level": int, "class": str, "rank": "F".."A", "power": float, "coin": float,
    "pack": [{"id": "iron", "label": "Iron", "count": 3.0, "unit": 2.0, "value": 6.0}],   # materials carried, with what the market pays for one
    "consumables": [{"id": "healing_potion", "label": "Healing potion", "count": int, "use": "fight", "heals": 15}, {"id": "camp_kit", "label": "Camp kit", "count": int, "use": "camp"}],
    "hp":  {"now": float, "max": float},
    "mp":  {"now": float, "max": float, "reserved": float},       # max is the whole pool; what the passives hold back is "reserved"
    "xp":  {"now": float, "level_start": float, "next": float | None, "to_next": float | None, "share": float | None},
                                                                  # next is the total needed for level + 1; None at the top level
    "stats": {"STR": {"base": float, "effective": float}, ... DEX, CON, INT, WIS, CHA},   # effective adds gear, skills, a blessing
    "combat": {"attack": float, "armour": float, "ward": float, "speed": float, "might": float,
               "dodge": float, "crit_chance": float, "crit_damage": float,
               "resist": {"fire": 0.1, ...}}                      # only the damage types the character resists, as a share 0..1
}

equipment(world, content, person) -> [                              # session.player_view puts it under "equipment"; one entry per worn piece, by slot
    {"id": str, "slot": "right_hand" | "torso" | ..., "name": str, "category": str, "kind": "weapon" | "armor" | "focus" | "trinket",
     "material": str, "grade": "F".."A", "enhancement": int, "enchantment": str,
     "condition": "sound" | "with the smith" | "ready to collect",   # gear has no wear yet; this is where the piece is
     "proficiency": 0..1,                                            # 1 when the class is proficient, less if unskilled, 0 if forbidden
     "bonus": {"type": "attack" | "armour" | "stat" | "focus", "amount": float, "stat": "INT"?}}   # what it adds, before skills multiply it
]

location(world, content, person, beat) -> {
    "time":   the calendar (schedule.Calendar.as_dict: beat, day, days_passed, hour, minute, phase, season, clock, label, ...),
    "region": {"id", "name"},
    "zone":   {"id", "name", "x", "y", "terrain", "features": [{"id", "title", "kind"}]},   # the named land the zone is part of; `name` is what a
                                                                                   # player calls it (locations.zone_name: the town's name, the named land
                                                                                   # it is part of, or "Forest east of Ashford"). Names are unique in a world:
                                                                                   # alike ones get Upper / Lower, "reach 7", a side, "near <town>" or a number
    "site":   {"id", "kind", "size", "name"} | None,                               # None in open country or on the road
    "place":  {"id", "kind", "name", "label", "description", "open": bool, "opens": hour, "closes": hour,
               "home": bool, "owner": {"id", "name"}?} | None,                     # a home is drawn here, not stored
    "here":   [{"id", "name", "role", "known": bool, "look": str (what they look like next to you, in words), "services": [{"id", "label", "action": str | None, "provider_kind": str | None, "price": cost block | None, "time": time block | None}]}],
                                                                                   # people at the same place, staff and people met; a service
                                                                                   # runs the menu action `action` (None: an intent, not an action)
    "crowd":  int,                                                                 # others there that are neither (a crowd of about N)
    "trail":  [{"kind": "region"|"zone"|"town"|"site"|"place", "name", "here": bool, "go": {"to", "beats", "time"} | None}],   # outermost first; `go` is
                                                                                   # the walk out to that level (the town: to its square; the zone: out through
                                                                                   # the gate), None where there is none. The page's trail and Back.
    "map":    {"kind": "town"|"wild"|"interior", ...} | None,                      # placemap.build: the layout the page draws (slot grids, roads, edge routes,
                                                                                   # interior plans); None on a trip or in a dungeon. Deterministic, read-only.
    "exits":  {"places": [...], "homes": [...], "zones": [...], "sites": [...]},   # travel.exits; sites limited to ones the character knows.
                                                                                   # Every entry also has "time": {"kind": "timed", "beats", "label": "12 min"}: the walk in real minutes.
                                                                                   # exits.zones[i] also has "name" (as zone.name) and "dir" ("north" ... "west": which
                                                                                   # way it lies from here), so "Further afield" reads "Derkum Hills, north".
                                                                                   # Each exits.places[i] also has "services": [{"id", "label", "action", "provider_kind",
                                                                                   # "price", "time" (as in here[].services), "provider": {"id", "name"}, "present": bool
                                                                                   # (the provider is there now, awake), "open": bool (the place is open now)}]: what that
                                                                                   # place offers, so the town list can be searched; [] where it offers nothing
    "actions": {"sleep": {"available", "at": ["inn", "home"], "fee", "wakes", "why_not", "time", "missing", "next_step"},
                "wait": {"until": [{"hour": int | None, "label": str, "beats": int, "time": time block, "places": [place id], "group": "length" | "clock" | "place" | "person",
                                           "id"?: "hour" | "three_hours" | "morning" | "noon" | "evening", "arrives"?: {"id", "name", "clock"}}]}},   # config wait.presets; a length has hour None
                                                                                   # wait is a pacing control: the session runs the beats. The label
                                                                                   # names what opens then ("until the smithy opens"); `about` (a place id,
                                                                                   # optional) puts the place asked about first
    "trip":   {"dest": {...}, "beats_left": int, "time_left": "12 min", "legs_left": int} | None,
    "asleep": {"until": "06:00", "beats_left": int} | None,
    "party":  [{"id", "name", "cls", "here": bool, "coming": bool, "arrives_in": beats, "label"}],  # the companions who go where the character goes (party.py); [] alone; "on the way, about 18 min" while they walk to you
    "shift":  {"employer": {"id", "name"}, "wage": float, "until": "12:00", "beats_left": int} | None,   # odd jobs in progress (work.py)
}

pending_levy(world, content, person) -> {"count": int, "estimate": float, "arrives_in": beats, "arrives": "00:00", "what": [str]} | None
                                  # session.player_view puts it under "pending_levy": coin the character has set up (extort, plunder) that
                                  # lands on the slow clock; when it lands the log says "Levy collected: +X coin (...)"

The menu (agents.player_menu, in session.player_view["menu"]) also says on every entry `where` (the kind of place the verb is done at, "here" for
with a person or thing where you stand, or "anywhere") and `group` (service, work, craft, pack, realm, crime, scholar, fight, other); in adventure
mode the realm, crime, scholar and fight groups are not listed (config menu.adventure_hides). The page adds `slot` (placemap.slot_of): what the entry is
in the room the character stands in, "service" (the place's own), "job" (odd jobs here) or "general" (anywhere, or with anyone). It gains these keys on every entry
(docs/TOWN_AND_TIME.md, T1; the old keys stay):

    "verb":      str   # the button's words, an imperative with the target filled in: "Take odd jobs for Brannoc", "Improve gear (+0 → +1)",
                       # "Drill new recruits". `label` stays the log's past tense ("took odd jobs for {target}"); the page shows `verb`.
                       # Every action has one (actions.yaml `verb:`, recipes.yaml `verb:`, or "Use X on {target}" for an ability's "used X").
    "time":      {"kind": "instant" | "timed", "beats": int, "label": "No time passes" | "4 h" | "6 min"}
                 # costs.time_of: from the action's `time:` in actions.yaml (default timed, one beat). "instant" is a counter
                 # transaction (commission, collect, buy, sell): it will resolve at once when the world waits for the player (T3);
                 # until then it is still applied on the next beat, and the label is the promise.
    "cost":      {"coin": float, "earns": float, "ready_in_beats": int | None, "paid": "now" | "on_ready", "label": str}
                 # coin the character pays (a commission's price), coin they can expect to be paid (a shift's wage), and how long a
                 # commissioned piece takes. "on_ready": the coin is taken when the crafter does the work, not at the counter (the refusal
                 # still asks for it up front: it is what you will need then). ready_in_beats is counted from the beat the piece is handed
                 # in to the beat it is done, the way the smith works (costs.ready_in): only on the smith's action tick, while the
                 # smithy is open and the smith is on shift, one piece a tick, so it is 30 beats plus up to 11 for the tick, and the next
                 # morning if it would fall after closing. The label is ready to show: "100 coin, paid when it's ready · ready in about
                 # 3 h 54 min", "about 20 coin", or "".
    "missing":   [{"what": "coin" | "place" | "here" | "hiring" | "open" | "early" | "late" | "busy" | "fund" | "land" | "role" | "other",
                   "label": str, "need"?: x, "have"?: x}]
                 # empty when eligible. "coin" carries need and have and the label "You have 50 of 100 coin"; "place" the kind of place
                 # needed and the one they are in; "other" is a refusal with no structure yet (the label is the old `reason`).
    "next_step": None | {"kind": "action" | "move" | "wait" | "info", "label": str, ...}   # a wait for a provider or employer who has not turned up
                                  # also has "arrives": {"id", "name", "clock"} (a missing "here"/"hiring" carries the same), "beats" to wait
                 # None when eligible or when nothing can be done about it. "action": {"action", "target", "time", "cost"} to pass to
                 # queue_action ("Earn it here: take odd jobs (4 h, about 20 coin)"). "move": {"to": {"type", "id"}, "beats", "open",
                 # "opens"?} to pass to queue_move. "wait": {"hour", "beats"}, a Wait until that hour. "info": words only.

An entry whose "time"."kind" is "instant" is done with session.interact (POST /api/player/interact {player, action, target, choices}) rather
than queue_action: it resolves at once, no beat passes, and the answer is {"events": [event rows], "beat": int, "seq": int}. It is refused (400,
with the reason) when it is not eligible, is not instant, or the character is busy (on a shift, asleep, on a trip). The menu and the
shapes above do not change; after an interaction the page asks for player_view again.

A timed choice (a walk, a shift, a night's sleep, a wait) is made with session.skip (POST /api/player/skip), which queues it and runs the
beats until it is over or something needs the character:
    request  {"player": "p1", "choose": {"action": id, "target": id} | {"move": {"type": "place", "id": ...}} | {"sleep": "inn" | "home" | "wake"},
              "until": {"beats": N} | {"hour": H}}      (choose and until are each optional; a bare Wait is {"until": {...}})
    answer   {"ok": true, "stopped_because": "done" | "elapsed" | "attacked" | "hurt" | "met" | "dungeon" | "prompt" | "seat" | "fallen" | "limit",
              "detail": str, "beats": int, "from_beat": int, "to_beat": int, "time": <calendar>, "events": [event rows: the character's own story],
              "prompts": [...]}   (409 is never used: a prompt is a normal stop)
It refuses (400, with the reason) what queue_action, queue_move and queue_sleep refuse, a counter transaction (use interact), and a skip with
nothing under way and no `until`. After a stop the page asks for player_view again.

Each service on a person in location["here"] gains "price" (a cost block as above, or None) and "time" (a time block, or None): the
price of that service for this character with that provider ("Improve gear": {"coin": 100, "ready_in_beats": 30, "paid": "on_ready", "label": "100 coin, paid when it's ready · ready in about 3 h"}).

G7 additions (docs/MENUS_G7.md). player_view gains "goal" ({"id", "text", "step"}: the character's next sensible step, a step as above, or None while they are
busy), numbers gains "rank_next" ({"rank", "needs": [str]}, None at the top rank) and "conditions" ([{"id", "label", "blurb"}]), every menu entry gains
"help" (a sentence on what it does, from actions.yaml `help:` or help.yaml), and each party row gains "rank", "level" and "condition". The windows are read
with GET /api/player/<name>?player=p1 (session.MENU_VIEWS): journal, log, pack, equipment, party, people, rest, help and saves; their shapes are in the
docstrings of journal.py, story.py, pack.py, equipment.py, people.py, rest.py, help.py and slots.py. POST /api/player/save {"slot"} and /api/player/load
{"slot", "confirm": true} write and replace.

G8 additions (docs/GUIDANCE_G8.md). POST /api/session/newgame {"seed"?} starts a game on config new_game (default seed, scenario none, adventure mode) and answers
{"seed", "scenario", "mode", "cycle", "time", "intro", "classes": creation.starting_cards}. GET /api/player/options is the same cards: {"default": "fighter",
"classes": [{id, label, description, tier, family, role, wears, avoids, strengths, kit, abilities: [{id, label, kind, level, description}], default}]}.
POST /api/player/create refuses a class that is not one of them (the god view may make any). A goal step may be of kind action, move, wait, info, party
({"companions": [ids]}: ask them along, as POST /api/player/party), enter ({"dungeon", "companions"}) or create (a fallen character: make a new one). The fallen
view carries "fallen_note" and the log and journal views a "fallen" note ({name, cls, level, where, when, cause, carried: {coin}, summary}). A party candidate and a
dungeon companion carry "fit" (weaker | suits | stronger | far_beyond), "fit_label" and "look", and are ordered by closeness to the player's level. A skip that
ends a run the character led answers "run_summary" ({dungeon, rank, outcome, title, rooms, coin, xp, loot, kept, chests, fell, died, hurt, rank_progress, lines, beat}; no
hit points or power numbers), and GET /api/player/rooms has the same under run.summary. GET /api/player/help gains "commands" ([{id, kind, verb, group, where, help,
written}]: every command a player has) and "commands_total". The combat view's abilities carry "description" (empty until written).

The work action (menu): {"action": "work", "label": "took odd jobs for {target}", "target": <employer person id>, ...}. It is eligible
only where someone who runs the place is hiring; the reason says why not. A shift pays its wage when it ends, and the log says who paid.
"""
from __future__ import annotations

from . import costs, knowledge, locations, party, placemap, schedule, sleeping, travel, work
from .character import xp_to_reach
from .combat import STATS, combatant_of_person
from .gear import effective_stat
from .mana import max_mana, reserved


def consumables(content, person) -> list:
    """What the character carries to use up: [{"id", "label", "count", "use"}] for the healing potion (drunk in a fight, on themselves or an ally in
    reach: `heals` hit points) and the camp kit (used in a safe room of a dungeon). Always listed, with a count of 0 when there are none, so the
    page can say "Healing potion x0" rather than guess."""
    combat = content.config["combat"]
    out = []
    for item, label, use in ((combat["potion_item"], "Healing potion", "fight"), (combat["camp_item"], "Camp kit", "camp")):
        row = {"id": item, "label": label, "count": int((person.inventory or {}).get(item, 0)), "use": use}
        if use == "fight":
            row["heals"] = combat["potion_heal"]
        out.append(row)
    return out


def pack(world, content, person) -> list:
    """The materials the character carries (the loot of the dungeons), each with what the market would pay for one now: [{"id", "label", "count",
    "unit", "value"}], most valuable first. The sale itself is a menu entry (sell_at_market, sell_at_guild)."""
    from . import counter
    from .money import price
    out = []
    from . import spellbooks
    for item in counter.sellable(world, content, person):
        if spellbooks.parse(content, item) is not None:   # books and scrolls are listed by the pack screen (pack.py)
            continue
        count = round(float(person.inventory[item]), 2)
        unit = round(price(world, person.region, item), 2) if person.region in world.regions else 0.0
        out.append({"id": item, "label": counter.label(item), "count": count, "unit": unit, "value": round(count * unit, 1)})
    return sorted(out, key=lambda r: (-r["value"], r["id"]))


def species_of(content, person) -> str | None:
    """What a monster is called where a human's class stands: its stage ("Blue Slime"); None for a person who is not a monster."""
    from . import monster_player
    return monster_player.species_name(content, person) if monster_player.is_monster(person) else None


def growth_grades(content, person) -> dict:
    """How fast each stat grows a level, as the F to A grade a class sheet uses: {stat: {"grade", "rate"}}. Read from what a level-up actually grows on
    (monsters.person_growth_class: a human's class, a monster's category times its stage's scale). A monster's rate often falls between two letters
    (B times 0.812 is 0.81 a level); it shows as the nearest letter on a ratio scale, and "rate" carries the exact number."""
    from .monsters import person_growth_class
    return grade_rows(content, person_growth_class(content, person).get("grades") or {})


def class_growth(content, cid: str) -> dict:
    """growth_grades for a class someone might take (the creation cards, the class tree, a lesson's preview)."""
    return grade_rows(content, (content.classes.get(cid) or {}).get("grades") or {})


def stage_growth(content, line_id: str, stage_id: str) -> dict:
    """growth_grades for a monster stage (the create cards, the evolution tree, the evolve screen): its category's letters times the stage's scale."""
    from .monsters import growth_class
    return grade_rows(content, growth_class(content, content.classes["brood_spawn"], line_id, stage_id).get("grades") or {})


def grade_rows(content, grades: dict) -> dict:
    """{stat: {"grade", "rate"}} from a grade table whose values are letters or rates (see growth_grades)."""
    import math
    rates = content.config["character"]["grade_rate"]
    out = {}
    for stat in STATS:
        g = grades.get(stat)
        if g is None:
            continue
        rate = float(rates[g]) if isinstance(g, str) else float(g)
        letter = g if isinstance(g, str) else min(rates, key=lambda k: abs(math.log(max(rate, 1e-6) / rates[k])))
        out[stat] = {"grade": letter, "rate": round(rate, 2)}
    return out


def numbers(world, content, person) -> dict:
    from . import journal, monster_player
    fighter = combatant_of_person(world, person)
    cfg = content.config["character"]
    top = person.level >= cfg["max_level"]
    start, nxt = xp_to_reach(person.level, cfg), (None if top else xp_to_reach(person.level + 1, cfg))
    pool = max_mana(content, person, world)
    held = reserved(world, person)
    growth = growth_grades(content, person)
    return {
        "level": person.level, "class": person.cls, "rank": monster_player.display_rank(content, person), "species": species_of(content, person), "power": round(person.power, 1),
        "coin": round(person.wealth, 1), "consumables": consumables(content, person), "pack": pack(world, content, person),
        "rank_next": journal.rank_next(world, content, person), "conditions": journal.conditions(world, content, person),
        "hp": {"now": round(fighter.hp, 1), "max": round(fighter.max_hp, 1)},
        "mp": {"now": round(fighter.mp, 1), "max": round(pool, 1), "reserved": round(held, 1)},
        "xp": {"now": round(person.xp, 1), "level_start": round(start, 1), "next": None if nxt is None else round(nxt, 1),
               "to_next": None if nxt is None else round(max(0.0, nxt - person.xp), 1),
               "share": None if nxt is None else round(min(1.0, max(0.0, (person.xp - start) / (nxt - start))), 3)},
        "stats": {s: {"base": round(person.stats.get(s, 0.0), 1), "effective": round(effective_stat(world, person, s), 1), **growth.get(s, {})} for s in STATS},
        "combat": {"attack": round(fighter.attack, 1), "armour": round(fighter.armour, 1), "ward": round(fighter.ward, 1),
                   "speed": round(fighter.speed, 1), "might": round(fighter.might, 2), "dodge": round(fighter.dodge, 3),
                   "crit_chance": round(fighter.crit_chance, 3), "crit_damage": round(fighter.crit_damage, 2),
                   "resist": {t: round(v, 3) for t, v in sorted({**fighter.resist, "poison": fighter.resist.get("poison", 0.0) + fighter.poison_resist, "fire": fighter.resist.get("fire", 0.0) + fighter.fire_resist}.items()) if v}},
    }


def equipment(world, content, person) -> list:
    """Every piece the character wears, in slot order, with what each adds: a weapon its attack, armour its armour value,
    a ring or bracelet a small bonus to a stat. Read straight from the gear and the same sums the fighter's numbers use."""
    from .equipment import piece
    from .gear import worn_items
    return [{k: v for k, v in piece(world, content, person, item).items() if k not in ("usable", "note")}
            for item in sorted(worn_items(world, person.id), key=lambda g: (g.slot, g.id))]


def pending_levy(world, content, person) -> dict | None:
    """What the character has set up that is not paid yet: levies (extortion, plunder) are taken on the slow clock, not when the
    action runs. `estimate` is the most it can bring, from what the people of the region hold now."""
    from .money import humans_with_coin
    due = [d for d in world.levies_due if d["dst"] == ("person", person.id)]
    if not due:
        return None
    slow = content.config["time"]["clocks"]["slow_every"]
    wait = (-world.cycle) % slow or slow
    estimate = sum(min(d["per_person"], p.wealth) for d in due for p in humans_with_coin(world, d["region"], exclude=person.id))
    return {"count": len(due), "estimate": round(estimate, 1), "arrives_in": wait,
            "arrives": schedule.calendar_at(world.cycle + wait, content).clock, "what": sorted({d["reason"].split(": ", 1)[-1] for d in due})}


def _place(world, content, person) -> dict | None:
    if not person.place:
        return None
    if "/home:" in person.place:
        home = locations.home_view(world, locations.home_owner_id(person.place))
        return None if home is None else {**home, "home": True, "opens": 0, "closes": 24}
    place = world.places.get(person.place)
    if place is None:
        return None
    spec = content.places["kinds"][place.kind]
    lo, hi = spec["hours"]
    return {"id": place.id, "kind": place.kind, "name": place.name, "label": spec["label"], "description": spec.get("description", ""),
            "open": travel.is_open(world, content, place.id), "opens": lo, "closes": hi, "home": False}


def _services(world, content, other, place_id: str, person=None) -> list:
    """What a person offers where they stand: the services of the kind of place they work at, if it is this one. Seen by `person`, each
    carries its price and its time (costs.describe, for that person taking the action with this provider)."""
    place = world.places.get(other.workplace)
    if place is None or place.id != place_id:
        return []
    services = content.places.get("services") or {}
    out = []
    for sid in content.places["kinds"][place.kind].get("services") or []:
        if sid not in services:
            continue
        spec = services[sid]
        row = {"id": sid, "label": spec.get("label", sid), "action": spec.get("action"), "provider_kind": spec.get("provider_kind"),
               "price": None, "time": None}
        if person is not None and spec.get("action") in content.actions:
            info = costs.describe(world, content, person, spec["action"], other.id)
            row["price"], row["time"] = info["cost"], info["time"]
        elif person is not None and sid == "sleep_at_inn":  # an intent, not an action: a room costs the inn's fee, and the night is the time
            row["price"] = costs.cost_block(content, coin=sleeping.fee(content))
        out.append(row)
    return out


def _place_services(world, content, person, exits: dict) -> None:
    """Give each place the character could walk to in this settlement the services it offers, so the town list can be searched ("gear" finds
    the smithy) without the character standing there. Each service names who provides it: the staff member who works at the place, one who is
    there now first. Only the places in `exits` are listed, and those are the ones in the settlement the character is in."""
    wanted = {p["id"] for p in exits.get("places", [])}
    staff: dict = {}
    for other in sorted(world.npcs.values(), key=lambda n: n.id):
        if other.workplace in wanted and not other.hidden and "wild" not in other.tags and not other.controlled_by:
            staff.setdefault(other.workplace, []).append(other)
    for entry in exits.get("places", []):
        pid, rows, seen = entry["id"], [], set()
        open_now = travel.is_open(world, content, pid)
        for other in sorted(staff.get(pid, []), key=lambda n: (n.place != pid or n.asleep_until >= 0, n.id)):  # whoever is there and awake first
            for row in _services(world, content, other, pid, person):
                if row["id"] in seen:
                    continue
                seen.add(row["id"])
                row.update({"provider": {"id": other.id, "name": other.name}, "present": other.place == pid and other.asleep_until < 0,
                            "open": open_now})
                rows.append(row)
        entry["services"] = rows


def _here(world, content, person) -> tuple[list, int]:
    """The people with the character: staff of the place and people they have met are named, the rest are a crowd."""
    named, crowd = [], 0
    met = set(person.met or [])
    for other_id in locations.people_at(world, person.place) if person.place else []:
        other = world.npcs[other_id]
        if other_id == person.id or other.hidden or "wild" in other.tags:
            continue
        services = _services(world, content, other, person.place, person)
        if services or other_id in met or other.controlled_by:
            named.append({"id": other.id, "name": other.name, "role": other.cls.replace("_", " "), "known": other_id in met,
                          "look": knowledge.look(content, person.power, other.power), "services": services})
        else:
            crowd += 1
    return named, crowd


def _opening_names(kinds: list, limit: int = 3) -> str:
    """'smithy', 'smithy and market', 'smithy, market and inn', 'smithy, market, inn and 2 more': what a list of place kinds opening together is called."""
    if len(kinds) <= limit:
        return " and ".join(kinds) if len(kinds) < 3 else ", ".join(kinds[:-1]) + " and " + kinds[-1]
    return ", ".join(kinds[:limit]) + f" and {len(kinds) - limit} more"


def _presets(content, beat: int, taken_hours: set) -> list:
    """The fixed waits (config wait.presets): a length, or a time of day when it is near enough (wait.max_beats). A time of day another
    wait already names (the morning, a place's opening hour) is not offered twice."""
    cfg = content.config.get("wait") or {}
    out = []
    for spec in cfg.get("presets") or []:
        if "beats" in spec:
            beats, hour = int(spec["beats"]), None
        else:
            hour = int(spec["hour"])
            beats = schedule.beats_until(beat, content, hour)
            if hour in taken_hours or beats > cfg.get("max_beats", 120):
                continue
        out.append({"id": spec["id"], "hour": hour, "label": spec["label"], "beats": beats, "places": [],
                    "group": "length" if hour is None else "clock",
                    "time": {"kind": "timed", "beats": beats, "label": costs.duration_label(beats, content)}})
    return out


def _waits(world, content, person, beat: int, about: str | None = None) -> list:
    """Hours the character might wait until: the morning, and when the shut places of this site will open. Each hour is
    named for the places that actually open then, the ones that matter first: the place they asked about (`about`, a place
    id), the one they stand in, then the kinds of place where a service runs an action (a smithy, a workshop, a trainers' hall), then the rest. Asking about a shut place names
    only that place at its hour. Each offer lists the place ids it opens."""
    hours = {sleeping.wake_hour(content): {"label": "until morning", "places": []}}
    site = world.sites.get(person.site)
    opening: dict = {}  # opening hour -> the shut places that open then
    for pid in site.places if site else []:
        if not travel.is_open(world, content, pid):
            opening.setdefault(content.places["kinds"][world.places[pid].kind]["hours"][0], []).append(pid)
    services = content.places.get("services") or {}
    useful = {k for k, spec in content.places["kinds"].items()  # kinds where a person offers a service that runs a menu action
              if any((services.get(sid) or {}).get("action") for sid in spec.get("services") or [])}
    for hour, pids in opening.items():
        pids.sort(key=lambda pid: (pid != about, pid != person.place, world.places[pid].kind not in useful, pid))  # False sorts first
        kinds = []
        for pid in pids if about not in pids else [about]:
            label = content.places["kinds"][world.places[pid].kind]["label"].lower()
            if label not in kinds:
                kinds.append(label)
        names = _opening_names(kinds)
        verb = "opens" if len(kinds) == 1 else "open"
        entry = hours.setdefault(hour, {"label": f"until the {names} {verb}", "places": []})
        entry["places"] = pids
    waits = [{"hour": h, "label": e["label"], "beats": schedule.beats_until(beat, content, h), "places": e["places"], "group": "place",
              "time": {"kind": "timed", "beats": schedule.beats_until(beat, content, h),
                       "label": costs.duration_label(schedule.beats_until(beat, content, h), content)}}
             for h, e in hours.items()]
    for w in waits:  # the morning is a time of day, not a place's opening
        if w["hour"] == sleeping.wake_hour(content) and w["label"] == "until morning":
            w["group"], w["id"] = "clock", "morning"
    waits.extend(_presets(content, beat, {w["hour"] for w in waits}))
    from . import gear, refusals
    offer = refusals.arrival_offer(world, content, person, lambda n: gear.can_enhance(content, n) or gear.can_enchant(content, n))
    if offer is not None:  # the place is open but its staff have not turned up: the hour they do is not the hour it opens ("08:24", not "08:00")
        waits.append({"hour": int(offer["clock"][:2]), "label": f"until {offer['name']} arrives ({offer['clock']})", "beats": offer["beats"],
                      "places": [person.place], "arrives": {"id": offer["id"], "name": offer["name"], "clock": offer["clock"]}, "group": "person",
                      "time": {"kind": "timed", "beats": offer["beats"], "label": costs.duration_label(offer["beats"], content)}})
    return sorted(waits, key=lambda w: (w["beats"], -1 if w["hour"] is None else w["hour"]))


def _trail(world, content, person, zone_names: dict) -> list:
    """Where the character stands as a path, outermost first: [{"kind": "region" | "zone" | "town" | "site" | "place", "name", "here": bool,
    "go": {"to": {...}, "beats", "time": {"kind": "timed", "beats", "label"}} | None}]. `go` is the walk that takes them out to that level
    (the engine's own plan, so its time is the real one); None where there is nothing to walk (the level they are at, or one with no walk
    out to it). Nothing is changed and no time passes: the page runs a `go` the way it runs any walk."""
    region = world.regions.get(person.region)
    zone = world.zones.get(person.zone)
    site = world.sites.get(person.site)
    place = world.places.get(person.place) if person.place and "/home:" not in person.place else None
    walking = person.trip is not None

    def go(to):
        legs, _ = travel.plan(world, content, person, to) if not walking and zone is not None else (None, "")
        if not legs:
            return None
        beats = sum(leg[2] for leg in legs)
        return {"to": to, "beats": beats, "time": {"kind": "timed", "beats": beats, "label": costs.duration_label(beats, content)}}

    out = []
    if region is not None:
        out.append({"kind": "region", "name": region.name, "here": False, "go": None})
    if zone is not None:
        out.append({"kind": "zone", "name": zone_names.get(zone.id, zone.id), "here": site is None,
                    "go": go({"type": "zone", "id": zone.id}) if site is not None else None})
    if site is not None:
        square = next((pid for pid in site.places if world.places[pid].kind == "square"), None) if site.kind == travel.SETTLEMENT else None
        at_square = square is None or person.place == square
        out.append({"kind": "town" if site.kind == travel.SETTLEMENT else "site", "name": site.name, "here": place is None,
                    "go": None if at_square else go({"type": "place", "id": square})})
    if place is not None:
        out.append({"kind": "place", "name": place.name, "here": True, "go": None})
    return out


def location(world, content, person, beat: int, about: str | None = None) -> dict:
    cal = schedule.calendar_at(beat, content)
    zone = world.zones[person.zone] if person.zone in world.zones else None
    region = world.regions.get(person.region)
    site = world.sites.get(person.site)
    named_land = [{"id": f.id, "title": f.title, "kind": f.kind} for f in world.features.values()
                  if zone is not None and (zone.id in f.zones or zone.id in f.course)]
    here, crowd = _here(world, content, person)
    zone_names = locations.zone_names(world)  # the whole map is named together so that no two zones share a name
    exits = travel.exits(world, content, person, known=locations.known_sites(world, person)) if person.zone and not person.trip else {}
    if exits:
        _place_services(world, content, person, exits)
        here_zone = world.zones.get(person.zone)
        for entry in exits.get("zones", []):  # a zone has a name a player can read, and a way to point at it
            entry["name"] = zone_names.get(entry["id"], entry["id"])
            entry["dir"] = locations.direction(here_zone, world.zones[entry["id"]]) if here_zone is not None else ""
        for group in ("places", "homes", "zones", "sites"):  # the walk or journey in real minutes, not beats
            for entry in exits.get(group, []):
                entry["time"] = {"kind": "timed", "beats": entry["beats"], "label": costs.duration_label(entry["beats"], content)}
    trip = person.trip
    return {
        "time": cal.as_dict(),
        "region": {"id": person.region, "name": region.name if region else person.region},
        "zone": None if zone is None else {"id": zone.id, "name": zone_names.get(zone.id, zone.id), "x": zone.x, "y": zone.y,
                                           "terrain": zone.terrain, "features": named_land},
        "site": None if site is None else {"id": site.id, "kind": site.kind, "size": site.size, "name": site.name},
        "place": _place(world, content, person),
        "trail": _trail(world, content, person, zone_names),
        "map": placemap.build(world, content, person, exits, zone_names),
        "here": here, "crowd": crowd, "exits": exits,
        "actions": {"sleep": sleeping.options(world, content, person, beat), "wait": {"until": _waits(world, content, person, beat, about)}},
        "trip": None if trip is None else {"dest": trip.dest, "beats_left": max(0, trip.ready - beat) + sum(l[2] for l in trip.legs[1:]),
                                           "time_left": costs.duration_label(max(0, trip.ready - beat) + sum(l[2] for l in trip.legs[1:]), content),
                                           "legs_left": len(trip.legs)},
        "shift": work.view(world, content, person),
        "party": party.view(world, person.id, content),
        "asleep": None if person.asleep_until < 0 else {"until": schedule.calendar_at(person.asleep_until, content).clock,
                                                         "beats_left": max(0, person.asleep_until - beat)},
    }
