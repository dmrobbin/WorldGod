"""Wild monsters: creatures that roam outside the settlements and dungeons.

A wild creature is weak near a settlement and stronger further out. Its band comes from how many zone steps it is
from the nearest settlement: near (0 to 4 steps), mid (5 to 9) or far (10 or more). Wild creatures are not people:
they belong to no faction and are not counted as brood or Crown members. What kinds there are is content/wild.yaml, a spawn table: each entry is a
stage of a monster line (content/monsters.yaml), and a creature a player fights is built the way that line's monsters are (docs/WILD_FIGHTS.md, section 0).

Each cycle a region with room may gain one, and wild creatures are brought down by hunters in the same region: the
brood (who eat the meat) and the Crown's guards (who earn the experience). This is a simple resolution for now, not a
fight: a hunter who outmatches a creature has a chance to bring it down, and the kill is recorded.
"""
from __future__ import annotations

import random
import threading

from .model import NPC, Event

BANDS = ("near", "mid", "far")
RATING_POWER = {"F": 4.0, "E": 6.0, "D": 9.0, "C": 13.0, "B": 18.0, "A": 25.0}
RATINGS = tuple(RATING_POWER)


def band_for_steps(steps: int) -> str:
    """Near within four zone steps of a settlement, mid within nine, far beyond."""
    if steps <= 4:
        return "near"
    if steps <= 9:
        return "mid"
    return "far"


def steps_from_settlement(world, zone_id: str) -> int:
    """Zone steps (Manhattan) from a zone to the nearest settlement's zone. A world with no settlements is far everywhere."""
    zone = world.zones.get(zone_id)
    spots = [world.zones[s.zone] for s in world.settlements.values() if s.zone in world.zones]
    if zone is None or not spots:
        return 99
    return min(abs(zone.x - spot.x) + abs(zone.y - spot.y) for spot in spots)


def wild_in_zone(world, zone_id: str) -> list[NPC]:
    return [n for n in world.npcs.values() if "wild" in n.tags and n.zone == zone_id]


def spawn_wild(world, content, n: int) -> None:
    """Each region with room may gain a wild creature in a zone that holds no settlement."""
    cfg = content.config["wild"]
    rng = random.Random(f"{world.seed}:{n}:wild")
    for region in sorted(world.regions.values(), key=lambda r: r.id):
        if rng.random() >= cfg["spawn_chance"]:
            continue
        roaming = [w for w in world.npcs.values() if "wild" in w.tags and w.region == region.id]
        if len(roaming) >= cfg["cap_per_region"]:
            continue
        zones = sorted(z for z in region.zones if z in world.zones and not world.zones[z].settlement)
        if not zones:
            continue
        zone_id = rng.choice(zones)
        band = band_for_steps(steps_from_settlement(world, zone_id))
        kinds = sorted(k for k, spec in content.wild.items() if spec.get("band") == band)
        if not kinds:
            continue
        kind_id = rng.choice(kinds)
        dipped = (world.wild_record.get(region.id) or {}).get(kind_id, {}).get("dip_day") == _day(world, content)  # a player beat one today: fewer come
        if dipped and random.Random(f"{world.seed}:{n}:wilddip:{region.id}").random() < content.config["wild"]["record"]["dip_share"]:
            continue
        spec = content.wild[kind_id]
        pid = f"wild-{n}-{region.id}-{len(roaming)}"
        creature = NPC(id=pid, name=spec["label"], faction=None, region=region.id, archetype="wild",
                       protected=False, power=RATING_POWER[spec["rating"]], tags=["wild", spec["rating"]],
                       cls="brood_spawn")  # a wild creature's power is set by its rating; it does not level
        creature.zone = zone_id
        creature.wild_kind = kind_id  # which wild.yaml entry it is, so it can be fought on the road (encounters.py)
        world.npcs[pid] = creature
        world.events.append(Event(cycle=n, kind="wild", text=f"A {spec['label'].lower()} appears near {world.regions[region.id].name}."))


RATING_LEVEL = {"F": 1, "E": 3, "D": 6, "C": 10, "B": 15, "A": 22}  # the level a dungeon of each rank is shown at in a line-up (expedition.py)


# --- a creature is a monster line's stage, built the way a line monster is (docs/WILD_FIGHTS.md, section 0) --------------------------------

def stage_spec(content, kind: str, stage: str | None = None) -> tuple[str, int, dict]:
    """(the line's id, the stage's index in it, the stage) a spawn-table entry names: its own `line` and `stage`, or another stage of the same line (`stage`)."""
    spec = content.wild[kind]
    line = content.monsters[spec["line"]]
    wanted = stage or spec["stage"]
    for i, st in enumerate(line["stages"]):
        if st["id"] == wanted:
            return spec["line"], i, st
    raise KeyError(f"wild {kind}: the line {spec['line']} has no stage {wanted}")


def stage_level(content, kind: str, stage: str | None = None) -> int:
    """The level a line's stage asks of a monster that reaches it (its `requires.level`; the first stage of a line asks none: 1)."""
    return max(1, int(stage_spec(content, kind, stage)[2].get("requires", {}).get("level", 1)))


def next_stage(content, kind: str, stage: str | None = None) -> str | None:
    """The id of the stage after this one on the entry's line, or None at its end: where a line that has grown a whole stage goes when it steps up."""
    line_id, i, _ = stage_spec(content, kind, stage)
    stages = content.monsters[line_id]["stages"]
    return stages[i + 1]["id"] if i + 1 < len(stages) else None


_FOUNDRY_LOCK = threading.RLock()  # the scratch world is shared: a page read and a running beat may both build a template at once
_FOUNDRIES: dict = {}  # id(content) -> (weak reference to the content, {"world": scratch world, "built": {(line, stage index, level): template combatant}})


def _foundry(content) -> dict:
    """Where wild creatures are built: a scratch world made once per content (never the real world: `update_passives` walks every person in a world, and the
    growth rolls are seeded by the world's seed and the person's id, so a creature built in a real world would differ from one built in another) and the
    templates built in it so far."""
    import weakref
    held = _FOUNDRIES.get(id(content))
    if held is not None and held[0]() is content:
        return held[1]
    for key in [k for k, (ref, _) in _FOUNDRIES.items() if ref() is None]:
        del _FOUNDRIES[key]
    from .content import build_world
    world = build_world(content, "wild-foundry")
    world.npcs.clear()
    world.players.clear()
    foundry = {"world": world, "built": {}}
    _FOUNDRIES[id(content)] = (weakref.ref(content), foundry)
    return foundry


def _template(content, line_id: str, stage_index: int, level: int):
    """The fighter a line's stage is at a level: a person of the line's own class made at that level, put on the line, evolved through its stages (their growth,
    skills and armour), and read as a combatant, as a monster of the brood is. Built once for each (line, stage, level) and kept; the id it is made under
    (wild:line:stage:level) seeds its growth, so the same stage at the same level is the same creature in every world and every run."""
    from . import monsters
    from .character import initialise
    from .combat import combatant_of_person
    from .skills import update_passives
    with _FOUNDRY_LOCK:
        return _build_template(content, line_id, stage_index, level)


def _build_template(content, line_id: str, stage_index: int, level: int):
    """_template's body, run under _FOUNDRY_LOCK."""
    from . import monsters
    from .character import initialise
    from .combat import combatant_of_person
    from .skills import update_passives
    foundry = _foundry(content)
    key = (line_id, stage_index, level)
    made = foundry["built"].get(key)
    if made is not None:
        return made
    world = foundry["world"]
    pid = f"wild:{line_id}:{stage_index}:{level}"
    person = NPC(id=pid, name="wild", faction=None, region=sorted(world.regions)[0], archetype="brood_spawn", protected=False, cls="brood_spawn", order_affinity=5.0)
    world.npcs[pid] = person
    try:
        initialise(person, monsters.growth_class(content, content.classes["brood_spawn"], line_id, content.monsters[line_id]["stages"][stage_index]["id"]),
                   world, content, start_level=level)  # the stats of the stage's own category (a wild creature does not level: it is built at its level)
        monsters.start_line(content, person, line_id, 0)
        for stage in content.monsters[line_id]["stages"][1:stage_index + 1]:
            monsters.evolve(content, person, stage, 0)
            monsters.grow_mutation(world, content, person, 0, specimen=True)   # and its body parts, as a brood creature grows them: a wild creature of a line shows the parts of every stage it came through (G12 T7)
        monsters.learn_level_skills(content, person)   # the skills its stage grants at levels up to this one
        update_passives(world, content, 0)
        person.hp = -1.0
        made = combatant_of_person(world, person, side="foes")
    finally:
        del world.npcs[pid]
    made.level = level
    made.rank = content.monsters[line_id]["stages"][stage_index].get("rating", "")
    foundry["built"][key] = made
    return made


def line_label(content, line_id: str) -> str:
    """The name of a monster line as the page shows it beside a creature's own name ("Serpent", "Marrow brood"), from the line's `label`. A line whose
    label is only the name of one of its own stages, or holds it ("Ant larva", "Mean chick", "Blue slime", "Undead spirit" for the Spirit) would never show beside that stage (the name already holds it), so
    it is shown by its family instead ("Bug", "Bird", "Slime"): every creature of a line says what kind of creature it is."""
    line = content.monsters.get(line_id) or {}
    label = str(line.get("label") or "")
    own = [str(s.get("label") or "").lower() for s in line.get("stages", [])]
    if label and line.get("family") and any(s and (s in label.lower() or label.lower() in s) for s in own):
        return str(line['family']).replace('_', ' ').capitalize()
    return label


def line_tag(label: str, name: str) -> str:
    """The line's label to show next to a creature called `name`, or "" when the name already says it ("Blue slime" in the Blue slime line, "Zombie hunk" in the
    Zombie line, "Spirit" in the Undead spirit line: the one holds the other)."""
    n, l = (name or "").lower(), (label or "").lower()
    return "" if not l or not n or l in n or n in l else label


def combatant_of_wild(content, kind_id: str, key: str, name: str, side: str = "foes", level: int | None = None, pace: float | None = None, stage: str | None = None):
    """A wild creature as a fighter: its entry's line stage at `level` (the stage's own level when none is given), built as a line monster is (`_template`), with
    its hit points, blow and abilities times `pace` (config wild.hunt.pace, 1.0: in full). `stage` is another stage of the entry's line (an elder's
    next stage, a group's). A copy of the kept template, so what a fight does to it never reaches the next one."""
    import copy
    line_id, index, st = stage_spec(content, kind_id, stage)
    level = stage_level(content, kind_id, stage) if level is None else max(1, int(level))
    pace = hunt_cfg(content)["pace"] if pace is None else pace
    c = copy.deepcopy(_template(content, line_id, index, level))
    c.key, c.name, c.side = key, name, side
    c.line = line_label(content, line_id)
    c.max_hp *= pace
    c.hp = c.max_hp
    c.attack *= pace
    c.might *= pace
    return c


def combatant_of_stage(content, line_id: str, stage_id: str, key: str, name: str, side: str = "foes", level: int | None = None):
    """A creature of a line's stage as a fighter, as `combatant_of_wild` builds one, but named by the line and stage and not by a spawn-table entry: what a summoner of
    its own line calls (G12 T6). It is built at `level`, or the stage's own level."""
    import copy
    stages = content.monsters[line_id]["stages"]
    index = next(i for i, st in enumerate(stages) if st["id"] == stage_id)
    level = max(1, int((stages[index].get("requires") or {}).get("level", 1))) if level is None else max(1, int(level))
    c = copy.deepcopy(_template(content, line_id, index, level))
    c.key, c.name, c.side = key, name, side
    c.line = line_label(content, line_id)
    return c


def hunters_in(world, region_id: str, monsters_faction: str) -> list[NPC]:
    """The people who hunt wild creatures here: the brood, and the Crown's guards."""
    from .roster import CROWN_GUARD_CLASS
    realm = world.content.config["factions"]["roles"]["realm"]
    return [p for p in sorted(world.npcs.values(), key=lambda p: p.id)
            if p.region == region_id and "wild" not in p.tags
            and (p.faction == monsters_faction or (p.faction == realm and p.cls == CROWN_GUARD_CLASS))]


def resolve_wild(world, content, n: int) -> None:
    """Hunters in a region bring down the wild creatures there, if they outmatch them. The brood eat the meat; the
    killer earns experience."""
    cfg = content.config["wild"]
    rng = random.Random(f"{world.seed}:{n}:hunt")
    monsters = content.config["factions"]["roles"]["monsters"]
    for creature in sorted((w for w in world.npcs.values() if "wild" in w.tags), key=lambda w: w.id):
        hunters = [h for h in hunters_in(world, creature.region, monsters) if h.power > creature.power * 0.8]
        if not hunters or rng.random() >= cfg["kill_chance"]:
            continue
        killer = max(hunters, key=lambda h: (h.power, h.id))
        del world.npcs[creature.id]
        note(world, content, creature.region, creature.wild_kind, -content.config["wild"]["record"]["observed_kill"])  # the line remembers (a fall only where it has grown)
        region = world.regions[creature.region]
        if killer.faction == monsters:
            region.stock["meat"] = region.stock.get("meat", 0.0) + cfg["meat"]
        world.pending_xp.append((killer.id, cfg["xp"], None, 1.0))
        world.events.append(Event(cycle=n, kind="wild",
                                  text=f"{killer.name} brings down a {creature.name.lower()} in {region.name}.",
                                  actor=killer.id))


# --- how far each wild line has grown (docs/WILD_FIGHTS.md, 3) ---------------------------------------------------------------------------

def hunt_cfg(content) -> dict:
    return content.config["wild"]["hunt"]


def record_cfg(content) -> dict:
    return content.config["wild"]["record"]


def _day(world, content) -> int:
    from .schedule import day_beats
    return world.cycle // day_beats(content)


def _age_days(world, content, creature) -> int:
    """How many days a roaming wild creature has been alive: the cycle it appeared is in its id (wild-<cycle>-<region>-<n>)."""
    try:
        born = int(creature.id.split("-")[1])
    except (IndexError, ValueError):
        return 0
    from .schedule import day_beats
    return max(0, (world.cycle - born) // day_beats(content))


def stored_strength(world, content, region_id: str, kind: str) -> float:
    """What the record holds for a line in a region today: the number it was left at, less what has worn off since."""
    entry = (world.wild_record.get(region_id) or {}).get(kind)
    if entry is None:
        return 0.0
    return max(0.0, entry["strength"] - record_cfg(content)["decay_per_day"] * (_day(world, content) - entry["day"]))


def strength(world, content, region_id: str, kind: str) -> float:
    """How far this wild line has grown in this region, in stages above its band's own: what the record holds, plus a little for each day the
    oldest living creature of the kind there has gone unhunted (a creature that lives long grows). Reads only."""
    cfg = record_cfg(content)
    ages = [_age_days(world, content, c) for c in world.npcs.values() if c.wild_kind == kind and c.region == region_id and "wild" in c.tags]
    return stored_strength(world, content, region_id, kind) + min(cfg["age_cap"], cfg["age_per_day"] * max(ages, default=0))


def note(world, content, region_id: str, kind: str, delta: float, won: bool = False, lost: bool = False) -> None:
    """Move a line's strength. `won`: it beat a player; `lost`: a player (or a hunter) beat it. A fall with nothing on record to fall from is not
    written, so a world no player has touched keeps an empty record."""
    entry = (world.wild_record.get(region_id) or {}).get(kind)
    if entry is None:
        if delta <= 0 and not (won or lost):
            return
        entry = world.wild_record.setdefault(region_id, {})[kind] = {"strength": 0.0, "day": _day(world, content), "won": 0, "lost": 0}
    held = stored_strength(world, content, region_id, kind)
    entry["strength"] = min(record_cfg(content)["cap"], max(0.0, held + delta))
    entry["day"] = _day(world, content)
    entry["won"] += 1 if won else 0
    entry["lost"] += 1 if lost else 0
    if lost:
        entry["dip_day"] = entry["day"]  # the kind is thinner here for the rest of the day (spawn_wild)
    news_at = record_cfg(content)["news_at"]
    if held < news_at <= entry["strength"] and any(p.controlled_by for p in world.npcs.values()):  # a line that has grown bold is talked of (where there is anyone to hear)
        world.events.append(Event(cycle=world.cycle, kind="wild", text=f"A {content.wild[kind]['label'].lower()} grown larger than any seen before is spoken of near {world.regions[region_id].name}."))


# --- the representative a hunt fights (docs/WILD_FIGHTS.md, 4.2) -------------------------------------------------------------------------

def min_level(content, kind: str) -> int:
    """The level from which a character is thought ready for this entry: the level its stage asks of a monster that reaches it."""
    return stage_level(content, kind)


def ready_kinds(content, band: str, level: int) -> tuple[str, list[str]]:
    """The band a character of this level is actually drawn from, and its kinds: the band asked for, or the next one in when none of its kinds is
    one they are ready for (a level 2 on a far road meets what lives nearer the settlements)."""
    order = BANDS[::-1]  # far, mid, near
    for b in order[order.index(band):]:
        kinds = sorted(k for k, spec in content.wild.items() if spec.get("band") == b and min_level(content, k) <= level)
        if kinds:
            return b, kinds
    return "near", sorted(k for k, spec in content.wild.items() if spec.get("band") == "near")[:1]


def bands_for(content, level: int) -> list[str]:
    """The bands a character of this level has kinds they are ready for in (a hunt there is on offer)."""
    return [b for b in BANDS if any(spec.get("band") == b and min_level(content, k) <= level for k, spec in content.wild.items())]


def _member(content, kind: str, stage: str, level: int, name: str, surprise: bool = False) -> dict:
    """One creature of a representative, as the record a hunt keeps: {"kind", "line", "stage", "name", "label", "rating", "level", "pace", "surprise"}.
    `rating` is the stage's own (what is fought, not what the entry is filed as)."""
    line_id, _, st = stage_spec(content, kind, stage)
    label = st.get("label", st["id"])
    return {"kind": kind, "line": line_id, "stage": st["id"], "name": name or label, "label": label, "rating": st.get("rating") or content.wild[kind]["rating"],
            "level": int(level), "pace": hunt_cfg(content)["pace"], "surprise": surprise}


def representative(world, content, person, band: str, rng, level: int | None = None) -> dict:
    """The fighter a hunt (or a meeting on the road) sets against a character, drawn from the wild pool of this band: not any one creature, but
    one of the kind, as the pool holds it. {"kind", "line", "stage", "name", "label", "rating", "level", "pace", "surprise", "band", "warning", "adds"}.

    The kind is a weighted draw among those the character is ready for (a kind with more living creatures in the region comes up more). Its line's stage
    is built at the hunter's own level, in full (config wild.hunt.pace): a hunt is a fair fight and the party is how a player handles danger. When that
    kind's line has grown in this region (strength over config record.surprise_at) there is a chance of a surprise: an elder, the same stage built
    `elder_over` levels higher, or the next stage of the line when it has grown a whole stage. Two draws, both from `rng`."""
    hcfg, rcfg = hunt_cfg(content), record_cfg(content)
    level = person.level if level is None else level  # a party is met at its top level, not its sum: companions make it easier, which is what they are for
    newbie = level <= hcfg["newbie_levels"]
    used, kinds = ready_kinds(content, band, level)
    alive: dict = {}
    for c in world.npcs.values():
        if "wild" in c.tags and c.region == person.region and c.wild_kind in kinds:
            alive[c.wild_kind] = alive.get(c.wild_kind, 0) + 1
    weights = [1 + alive.get(k, 0) for k in kinds]
    pick = rng.random() * sum(weights)
    kind = kinds[-1]
    for k, w in zip(kinds, weights):
        if pick < w:
            kind = k
            break
        pick -= w
    grown = strength(world, content, person.region, kind)
    chance = min(rcfg["surprise_max"], max(0.0, grown - rcfg["surprise_at"])) * (rcfg["newbie_share"] if newbie else 1.0)
    surprise = rng.random() < chance
    stage, name, at = content.wild[kind]["stage"], "", level
    if surprise:
        up = next_stage(content, kind) if grown >= rcfg["promote_at"] else None
        if up is not None:
            stage = up
        else:
            at = level + hcfg["elder_over"]
            name = f"{hcfg['elder_title']} {stage_spec(content, kind)[2].get('label', stage).lower()}"
    rep = _member(content, kind, stage, at, name, surprise)
    rep.update({"band": used, "warning": hcfg["warning"] if surprise else ""})
    rep["adds"] = group_of(content, rep, newbie, rng)  # the rest of its group, drawn last so what is drawn before it is as it was
    return rep


def group_of(content, rep: dict, newbie: bool, rng) -> list[dict]:
    """The creatures that stand with the one a hunt drew, each of the same kind and stage as it (a record like `rep`, from `rng`: one draw for how many).
    How many comes from config wild.hunt.group by the band it is met in and the hunter's level (`newbie`). An elder (a surprise) stands alone. Empty for a lone
    creature."""
    cfg = hunt_cfg(content)["group"]
    low, high = cfg["adds"][rep["band"]]
    if newbie:
        high = min(high, cfg["newbie_max_adds"])
    count = low + int(rng.random() * (high - low + 1)) if high > low else low
    if rep["surprise"] or count <= 0:
        return []
    return [_member(content, rep["kind"], rep["stage"], rep["level"], "") for _ in range(count)]


def group_share(content, rep: dict) -> dict:
    """The foe_scale entry for the group this representative leads (hp, attack and reward shares): all of 1 for a lone creature."""
    n = 1 + len(rep.get("adds") or ())
    if n == 1:
        return {"hp": 1.0, "attack": 1.0, "reward": 1.0}
    table = hunt_cfg(content)["group"]["foe_scale"]
    return table[str(min(n, max(int(k) for k in table)))]


def _fighter(content, m: dict, key: str, name: str, side: str):
    """A member of a representative as a fighter. A record kept by an older build may lack `line`, `stage` or `pace`: the entry's own stage and the configured pace stand in."""
    return combatant_of_wild(content, m["kind"], key, name, side, level=m.get("level"), pace=m.get("pace"), stage=m.get("stage"))


def foes_of_rep(content, rep: dict, key: str, side: str = "foes") -> list:
    """The fighters a representative and its group are: the lead (key `key`) then each add (`key`-2, `key`-3 ...), each weaker than a lone creature by how many
    stand together (group_share). A group's names tell its members apart (a letter after a name two share: "Adder A", "Adder B"); a lone creature keeps the
    name the representative has (an elder is "Elder adder")."""
    from .dungeon import foe_names
    members = [rep, *(rep.get("adds") or ())]
    share = group_share(content, rep)
    names = foe_names([m["name"] for m in members]) if len(members) > 1 else [rep["name"]]
    out = []
    for n, (m, name) in enumerate(zip(members, names)):
        foe = _fighter(content, m, key if n == 0 else f"{key}-{n + 1}", name, side)
        foe.hp = foe.max_hp = foe.hp * share["hp"] * rep.get("hp_mult", 1.0)   # (hp_mult: a larger party meets a tougher creature, party_scaling.py)
        foe.attack *= share["attack"]
        foe.might *= share["attack"]  # its abilities hit as much weaker as its blow
        out.append(foe)
    return out


def reward_share(content, rep: dict) -> float:
    """The share of a lone creature's experience and drops each member of the group gives."""
    return group_share(content, rep)["reward"] * rep.get("reward_mult", 1.0)


def group_name(rep: dict) -> str:
    """What the representative is called after the fight: "the adder" for one creature, "the group" for several."""
    return "group" if rep.get("adds") else rep["name"].lower()


def group_text(rep: dict) -> str:
    """The group in words for the line that opens a meeting: "a group of 3: Adder A, Adder B and Cobra" for a group, and "a adder" (the name as it
    always read) for one creature."""
    if not rep.get("adds"):
        return "a " + rep["name"].lower()
    from .dungeon import foe_names
    names = foe_names([rep["name"], *(a["name"] for a in rep["adds"])])
    return f"a group of {len(names)}: " + (", ".join(names[:-1]) + " and " + names[-1])


def party_level(world, person) -> int:
    """The level a hunt is met at: the highest in the party that stands with the character (their companions, if they are here)."""
    return max([person.level, *(world.npcs[c].level for c in companions_here(world, person))])


def companions_here(world, person) -> list:
    """The ids of the companions who stand where the character does and are free to fight (party.py): they go on a hunt with them."""
    from .party import members
    return [c for c in members(world, person.id) if c in world.npcs and world.npcs[c].place == person.place and world.npcs[c].site == person.site
            and not world.npcs[c].shift and world.npcs[c].asleep_until < 0 and world.npcs[c].trip is None]


def foe_of(content, rep: dict, key: str, side: str = "foes"):
    """The fighter a representative is."""
    return _fighter(content, rep, key, rep["name"], side)


def kill_xp(content, person, rep: dict) -> float:
    """What beating a creature earns a hunter: a share of what its level costs to climb (config wild.hunt.xp_level_share), times the multiplier of the stage's
    rating (a higher stage, or a surprise, pays more), so a fight at full strength pays by how strong the creature really was; a quarter when the hunter is
    far above it (a hunt is not a grind)."""
    from .character import xp_cost
    from . import xp_rules
    if xp_rules.tier_rule_on(content):  # config xp.tier_rule: what it pays follows the foe's tier against the hunter's (total level), not the rating's multiplier
        return xp_rules.pay(content, person, xp_rules.foe_tier(content, rep["rating"], stage_level(content, rep["kind"], rep.get("stage"))))
    cfg = hunt_cfg(content)
    level = int(rep.get("level") or stage_level(content, rep["kind"], rep.get("stage")))
    xp = stage_xp(content, level, rep["rating"]) * (cfg["surprise_xp"] if rep["surprise"] else 1.0)
    if person.level - level >= cfg["xp_gap"]["levels"]:
        xp *= cfg["xp_gap"]["share"]
    return xp


def stage_xp(content, level: int, rating: str) -> float:
    """What one creature of this level and rating is worth before a hunter's gap or a surprise is counted: a share of what the level costs to climb, times the
    rating's multiplier (config wild.hunt). A labyrinth's room holds this as its experience (dungeon.py), so a floor pays what a hunt of the same foe does."""
    from .character import xp_cost
    cfg = hunt_cfg(content)
    return xp_cost(level, content.config["character"]) * cfg["xp_level_share"] * cfg["xp_by_rating"][rating]


def stage_drops(content, line_id: str, stage_id: str, rating: str) -> dict:
    """The materials a creature of this line's stage leaves: the drops of the first wild entry (by id) that is that stage, times the rating's multiplier (as
    `drops_of` has it for a hunt). Empty when no wild entry is that stage."""
    cfg = hunt_cfg(content)
    for kind in sorted(content.wild):
        spec = content.wild[kind]
        if spec.get("line") == line_id and spec.get("stage") == stage_id:
            return {item: max(1, round(qty * cfg["drops_by_rating"][rating])) for item, qty in (spec.get("drops") or {}).items()}
    return {}


def foe_level_of(content, rep: dict) -> int:
    """The level a creature is met at: the representative's own, else its stage's."""
    return int(rep.get("level") or stage_level(content, rep["kind"], rep.get("stage")))


def fight_xp_parts(content, person, members: list, share: float) -> tuple:
    """(what a won fight pays this hunter, what it would pay without the punch-up bonus). Each creature's kill_xp is multiplied by `xp_rules.punch_up_mult` for its own
    level against the hunter's own, after the group's reward share (and, by the caller, after the pool is divided among the party, so each member is compared by themselves).
    With the tier rule on, the fight pays at most `xp.tier_rule.cap_levels` levels in all, and the bonus rides on what the cap leaves."""
    from . import xp_rules
    kills = [(kill_xp(content, person, m), xp_rules.punch_up_mult(content, person, foe_level_of(content, m))) for m in members]
    base = sum(k for k, _ in kills) * share
    scale = min(1.0, xp_rules.cap(content, person) / base) if xp_rules.tier_rule_on(content) and base > 0 else 1.0
    return sum(k * m for k, m in kills) * share * scale, base * scale


def fight_xp(content, person, members: list, share: float) -> float:
    """What a won fight against these creatures (the lead and its adds) pays one hunter before it is shared: each one's kill_xp times the group's reward share, times the
    punch-up bonus for a foe above the hunter (players only: xp_rules.punch_up_mult). With the tier rule on, a fight pays at most `xp.tier_rule.cap_levels` levels in all."""
    return fight_xp_parts(content, person, members, share)[0]


def drops_of(content, rep: dict) -> dict:
    """The materials a beaten creature leaves, from its entry's `drops` times the multiplier of the stage's rating (rounded, at least one), doubled for an
    elder or a stage up, and for a stage B or A a chance of brood essence of its grade, which is the caller's roll."""
    cfg = hunt_cfg(content)
    mult = cfg["drops_by_rating"][rep["rating"]] * (2 if rep["surprise"] else 1)
    return {item: max(1, round(qty * mult)) for item, qty in (content.wild[rep["kind"]].get("drops") or {}).items()}


def clash(world, content, n: int) -> None:
    """Wild creatures of different kinds in a region meet now and then, and the stronger tends to win (by rating power): its line grows there and the
    other's falls. Only the record moves: no creature is removed and nothing is said, so nothing a world without a player can see changes. Each
    region has its own stream, random.Random(f"{seed}:{n}:wildclash:{region}")."""
    rec = record_cfg(content)
    by_region: dict = {}
    for c in sorted(world.npcs.values(), key=lambda c: c.id):
        if "wild" in c.tags and c.wild_kind in content.wild:
            by_region.setdefault(c.region, []).append(c)
    for region_id in sorted(by_region):
        rng = random.Random(f"{world.seed}:{n}:wildclash:{region_id}")
        roaming = by_region[region_id]
        if len(roaming) < 2 or rng.random() >= rec["clash_chance"]:
            continue
        a = roaming[int(rng.random() * len(roaming))]
        rest = [c for c in roaming if c.wild_kind != a.wild_kind]
        if not rest:
            continue
        b = rest[int(rng.random() * len(rest))]
        winner, loser = (a, b) if rng.random() < a.power / (a.power + b.power) else (b, a)
        note(world, content, region_id, winner.wild_kind, rec["clash"])
        note(world, content, region_id, loser.wild_kind, -rec["clash"])


def wild_problems(content) -> list[str]:
    """Everything wrong with the wild monster content. Empty means it is consistent."""
    out = []
    prices = (content.config.get("market") or {}).get("base_prices") or {}
    for wid, spec in (content.wild or {}).items():
        if spec.get("rating") not in RATINGS:
            out.append(f"wild {wid}: rating must be one of {', '.join(RATINGS)}")
        if spec.get("band") not in BANDS:
            out.append(f"wild {wid}: band must be near, mid or far")
        line = (content.monsters or {}).get(spec.get("line"))
        if line is None:
            out.append(f"wild {wid}: names a monster line that does not exist: {spec.get('line')}")
        elif spec.get("stage") not in [st.get("id") for st in line.get("stages", [])]:
            out.append(f"wild {wid}: the line {spec['line']} has no stage {spec.get('stage')}")
        else:
            stage = next(st for st in line["stages"] if st["id"] == spec["stage"])
            if spec.get("rating") != stage.get("rating"):
                out.append(f"wild {wid}: rated {spec.get('rating')}, but the stage {spec['stage']} is rated {stage.get('rating')}: an entry is the stage it names")
            if spec.get("label") != stage.get("label"):
                out.append(f"wild {wid}: called {spec.get('label')}, but the stage is called {stage.get('label')}")
        for stat in ("stats", "abilities", "essence"):
            if stat in spec:
                out.append(f"wild {wid}: {stat} belongs to the monster line, not the spawn table")
        for item in spec.get("drops") or {}:
            if item not in prices:
                out.append(f"wild {wid}: drops {item}, which has no price in market.base_prices (it could not be sold)")
    return out
