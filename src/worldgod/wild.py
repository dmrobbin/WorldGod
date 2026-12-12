"""Wild monsters: creatures that roam outside the settlements and dungeons.

A wild creature is weak near a settlement and stronger further out. Its band comes from how many zone steps it is
from the nearest settlement: near (0 to 4 steps), mid (5 to 9) or far (10 or more). Wild creatures are not people:
they belong to no faction and are not counted as brood or Crown members.

Each cycle a region with room may gain one, and wild creatures are brought down by hunters in the same region: the
brood (who eat the meat) and the Crown's guards (who earn the experience). This is a simple resolution for now, not a
fight: a hunter who outmatches a creature has a chance to bring it down, and the kill is recorded.
"""
from __future__ import annotations

import random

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


RATING_LEVEL = {"F": 1, "E": 3, "D": 6, "C": 10, "B": 15, "A": 22}  # the level a wild creature fights at, by its rating


def combatant_of_wild(content, kind_id: str, key: str, name: str, side: str = "foes", level: int | None = None, scale: float = 1.0):
    """A wild creature as a fighter, from its wild.yaml entry: hit points from its constitution and the level its rating gives,
    a blow from its strength, speed from the same blend of stats people use, the abilities it lists, and a ward from its wisdom.
    It carries no gear, so no armour. Its mana is a plain 20, enough for what a wild creature does. `level` and `scale` (all its stats times
    this) let a hunt's representative stand weaker than its kind (docs/WILD_FIGHTS.md, 4.2); the road's creatures use the kind as written."""
    from .combat import Combatant, STATS, max_hp_of
    spec = content.wild[kind_id]
    cfg = content.config["combat"]
    stats = {s: float(spec["stats"].get(s, 0)) * scale for s in STATS}  # a hunt's representative may be scaled down for a young character (representative)
    level = RATING_LEVEL[spec["rating"]] if level is None else level
    hp = max_hp_of(cfg, stats["CON"], level)
    return Combatant(key=key, name=name, side=side, hp=hp, max_hp=hp, attack=cfg["base_attack"] + cfg["attack_per_str"] * stats["STR"],
                     armour=0.0, speed=sum(share * stats[s] for s, share in cfg["speed_stats"].items()), stats=stats,
                     ward=cfg["ward_base"] + cfg["ward_per_wis"] * stats["WIS"], mp=20.0, mp_max=20.0,
                     abilities=[a for a in spec.get("abilities", []) if a in content.abilities], level=int(level), rank=spec["rating"])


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
    """The level from which a character is thought ready for this kind (by its rating)."""
    return hunt_cfg(content)["min_level"][content.wild[kind]["rating"]]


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


def family_next(content, kind: str) -> str | None:
    """The next kind up the same family (undead, serpent, cat ...) by rating, or None: where a line that has grown goes when it steps up."""
    spec = content.wild[kind]
    higher = sorted((k for k, o in content.wild.items() if o.get("family") == spec.get("family") and RATINGS.index(o["rating"]) > RATINGS.index(spec["rating"])),
                    key=lambda k: (RATINGS.index(content.wild[k]["rating"]), k))
    return higher[0] if higher else None


def fair_stand(content, kind: str, hunter_level: int, over: int) -> tuple[int, float]:
    """The level a representative of this kind stands at for this hunter, and the scale on its stats: the kind's own level and full stats when
    that is within `over` levels of the hunter, otherwise stood down to that level with its stats scaled by (cap / its level) to the power in
    config wild.hunt.scale (never below its floor). Measured in tests/playtest/wild_calibration.py."""
    cfg = hunt_cfg(content)["scale"]
    own = RATING_LEVEL[content.wild[kind]["rating"]]
    cap = max(1, hunter_level + over)
    if own <= cap:
        return own, 1.0
    return cap, max(cfg["floor"], (cap / own) ** cfg["exponent"])


def representative(world, content, person, band: str, rng, level: int | None = None) -> dict:
    """The fighter a hunt (or a meeting on the road) sets against a character, drawn from the wild pool of this band: not any one creature, but
    one of the kind, as the pool holds it. {"kind", "name", "label", "rating", "level", "scale", "surprise", "warning"}.

    The kind is a weighted draw among those the character is ready for (a kind with more living creatures in the region comes up more). Its
    stage then stands down to the hunter's own level (newbies: no higher; later: a level over), so the common fight is easy. When that kind's line has
    grown in this region (strength over config record.surprise_at) there is a chance of a surprise: an elder of the kind, stood at a good
    deal over the hunter, or the next kind up its family when the line has grown a whole stage. Two draws, both from `rng`."""
    hcfg, rcfg = hunt_cfg(content), record_cfg(content)
    level = person.level if level is None else level  # a party is met at its top level, not its sum: companions are a safety net, not a way to farm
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
    label = content.wild[kind]["label"]
    name = label
    over = hcfg["cap_over"]["newbie" if newbie else "after"]
    if surprise:
        over = hcfg["surprise_over"]
        up = family_next(content, kind) if grown >= rcfg["promote_at"] else None
        if up is not None:
            kind, label = up, content.wild[up]["label"]
            name = label
        else:
            name = f"{hcfg['elder_title']} {label.lower()}"
    stood, scale = fair_stand(content, kind, level, over)
    rep = {"kind": kind, "name": name, "label": label, "rating": content.wild[kind]["rating"], "level": stood, "scale": round(scale, 4),
           "surprise": surprise, "band": used, "warning": hcfg["warning"] if surprise else ""}
    rep["adds"] = group_of(content, rep, kinds, level, newbie, rng)  # the rest of its group, drawn last so what is drawn before it is as it was
    return rep


def group_of(content, rep: dict, kinds: list[str], level: int, newbie: bool, rng) -> list[dict]:
    """The creatures that stand with the one a hunt drew, each a representative of its own ({"kind", "name", "label", "rating", "level", "scale",
    "surprise"}), from `rng` (one draw for how many, then one or two for each: another kind of the family, and which). How many comes from config
    wild.hunt.group by the band it is met in and the hunter's level (`newbie`); they are all of the lead's family, from the kinds the hunter is ready
    for (`kinds`). An elder (a surprise) stands alone. Empty for a lone creature."""
    hunt = hunt_cfg(content)
    cfg = hunt["group"]
    low, high = cfg["adds"][rep["band"]]
    if newbie:
        high = min(high, cfg["newbie_max_adds"])
    count = low + int(rng.random() * (high - low + 1)) if high > low else low
    if rep["surprise"] or count <= 0:
        return []
    family = content.wild[rep["kind"]].get("family")
    kin = [k for k in kinds if k != rep["kind"] and family and content.wild[k].get("family") == family]
    over = hunt["cap_over"]["newbie" if newbie else "after"]
    adds = []
    for _ in range(count):
        kind = rep["kind"]
        if kin and rng.random() < cfg["mixed_chance"]:
            kind = kin[int(rng.random() * len(kin))]
        stood, scale = fair_stand(content, kind, level, over)
        label = content.wild[kind]["label"]
        adds.append({"kind": kind, "name": label, "label": label, "rating": content.wild[kind]["rating"], "level": stood, "scale": round(scale, 4), "surprise": False})
    return adds


def group_share(content, rep: dict) -> dict:
    """The foe_scale entry for the group this representative leads (hp, attack and reward shares): all of 1 for a lone creature."""
    n = 1 + len(rep.get("adds") or ())
    if n == 1:
        return {"hp": 1.0, "attack": 1.0, "reward": 1.0}
    table = hunt_cfg(content)["group"]["foe_scale"]
    return table[str(min(n, max(int(k) for k in table)))]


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
        foe = combatant_of_wild(content, m["kind"], key if n == 0 else f"{key}-{n + 1}", name, side, level=m["level"], scale=m["scale"])
        foe.hp = foe.max_hp = foe.hp * share["hp"]
        foe.attack *= share["attack"]
        foe.might *= share["attack"]  # its abilities hit as much weaker as its blow
        out.append(foe)
    return out


def reward_share(content, rep: dict) -> float:
    """The share of a lone creature's experience and drops each member of the group gives."""
    return group_share(content, rep)["reward"]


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
    return combatant_of_wild(content, rep["kind"], key, rep["name"], side, level=rep["level"], scale=rep["scale"])


def kill_xp(content, person, rep: dict) -> float:
    """What beating a representative earns: the wild kill's experience by the rating of the stage, more for an elder, and a quarter when the
    hunter is far above it (so a hunt is not a grind)."""
    cfg = hunt_cfg(content)
    xp = content.config["wild"]["xp"] * cfg["xp_by_rating"][rep["rating"]] * (cfg["surprise_xp"] if rep["surprise"] else 1.0)
    if person.level - rep["level"] >= cfg["xp_gap"]["levels"]:
        xp *= cfg["xp_gap"]["share"]
    return xp


def drops_of(content, rep: dict) -> dict:
    """The materials a beaten representative leaves, from its kind's `drops` in wild.yaml (doubled for an elder), and for a stage B or A a chance
    of brood essence of its grade, which is the caller's roll."""
    mult = 2 if rep["surprise"] else 1
    return {item: qty * mult for item, qty in (content.wild[rep["kind"]].get("drops") or {}).items()}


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
    for wid, spec in (content.wild or {}).items():
        if spec.get("rating") not in RATINGS:
            out.append(f"wild {wid}: rating must be one of {', '.join(RATINGS)}")
        if spec.get("band") not in BANDS:
            out.append(f"wild {wid}: band must be near, mid or far")
        for ab in spec.get("abilities", []):
            if ab not in content.abilities:
                out.append(f"wild {wid}: names an ability that does not exist: {ab}")
        prices = (content.config.get("market") or {}).get("base_prices") or {}
        for item in spec.get("drops") or {}:
            if item not in prices:
                out.append(f"wild {wid}: drops {item}, which has no price in market.base_prices (it could not be sold)")
    return out
