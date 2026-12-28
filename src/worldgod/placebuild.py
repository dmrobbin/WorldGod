"""Building the sites and places of a world (docs/LOCATION_MODEL.md, 4.3), and who lives and works where.

Called at the end of content.build_world, and by the format 1 to 2 save migration. It is a pure function of the world, the seed
and places.yaml: the same inputs always give the same sites, places, names and homes. It draws from no shared stream. Each draw
has a stream of its own, keyed by what it is for:
    random.Random(f"{seed}:home:{person id}")     which settlement a person lives in
    random.Random(f"{seed}:places:{site id}")     the names of a site's places

What it makes:
  - a Site for every settlement, every open dungeon and every temple that stands alone in country with no settlement;
  - the places each site's plan gives it, and more of a kind where the people who work in that kind need them;
  - for each person: `home` (a settlement site, never a place), `home_kind` (hovel, cottage, townhouse or manor, by social class)
    and `workplace` (a place id, or "");
  - Guild.place and Temple.place.
It does not stand anyone anywhere: zone, site and place on a person are set by the positions pass (T6).
"""
from __future__ import annotations

import math
import random
import string

from .features import ranked_features
from .model import Place, Site

SETTLEMENT, DUNGEON, LANDMARK = "settlement", "dungeon", "landmark"
HALL = "hall"            # a settlement's governor works at its hall, whatever their class
TRAINER_TAG = "trainer"  # the retired masters live in the region's chief settlement, where the trainers' hall is
REACH_DEFAULT = 4
SECOND_FEATURE_SHARE = 0.3   # about one place in three is named for a second feature nearby, so a town's names are not all one word


def enabled(content) -> bool:
    """Sites and places are built when places.yaml is present and the location model is on."""
    places = getattr(content, "places", None)
    return bool(places and all(places.get(k) for k in ("kinds", "plans", "homes", "weights"))) and bool((content.config.get("location") or {"enabled": True}).get("enabled", True))


def site_id(kind: str, ref: str) -> str:
    return f"{kind}:{ref}"


def place_id(site: str, kind: str, n: int) -> str:
    return f"{site}/{kind}-{n}"


def roman(n: int) -> str:
    out = ""
    for value, text in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + text, n - value
    return out


# --- who works where, and what home they live in ---------------------------------------------------------------------

def _config_path(config: dict, dotted: str):
    node = config
    for part in dotted.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    return node


def matches_staff(person, spec: dict, content) -> bool:
    """Whether a person is staff of a kind: they match any entry of its selector, and carry none of its `exclude_tags`."""
    staff = spec.get("staff") or {}
    if not staff:
        return False
    tags = set(getattr(person, "tags", ()))
    if tags & set(staff.get("exclude_tags") or ()):
        return False
    if person.cls in (staff.get("classes") or ()):
        return True
    if staff.get("classes_from") and person.cls in (_config_path(content.config, staff["classes_from"]) or ()):
        return True
    if person.archetype in (staff.get("archetypes") or ()):
        return True
    if tags & set(staff.get("tags") or ()):
        return True
    role = staff.get("faction_role")
    return bool(role and person.faction and person.faction == (content.config.get("factions", {}).get("roles") or {}).get(role))


def workplace_kind_of(person, content) -> str:
    """The kind of place a person works at: the first kind, in file order, whose staff selector matches. "" for no one's."""
    for kind, spec in content.places["kinds"].items():
        if matches_staff(person, spec, content):
            return kind
    return ""


def home_kind_of(person, content) -> str:
    """The kind of home a person lives in, from their class and, to lift it one step, their base wealth. It uses only what is
    stable (class, caste, tier, base_wealth), so a home does not change as a purse rises and falls."""
    homes = content.places["homes"]
    cls = content.classes.get(person.cls, {})
    caste, tier = cls.get("caste"), cls.get("tier", "basic")
    chosen = ""
    for rule in homes["by_class"]:
        if rule.get("caste") not in (None, caste):
            continue
        if rule.get("family") not in (None, cls.get("family")):
            continue
        if rule.get("tier") is not None and tier not in rule["tier"]:
            continue
        chosen = rule["kind"]
        break
    ladder = sorted(homes["kinds"], key=lambda k: homes["kinds"][k]["rank"])
    if chosen and person.base_wealth >= homes.get("rich_base_wealth", float("inf")):
        chosen = ladder[min(ladder.index(chosen) + 1, len(ladder) - 1)]
    return chosen


# --- the sites -------------------------------------------------------------------------------------------------------

def _seat_zone(world, region_id: str) -> str:
    """Where people stand in a region with no settlement: the zone at its centre, or its first zone."""
    region = world.regions[region_id]
    centre = f"z{region.centre[0]}-{region.centre[1]}"
    if centre in world.zones and world.zones[centre].region == region_id:
        return centre
    return sorted(region.zones)[0]


def primary_settlement(world, region_id: str):
    """The region's chief settlement: the biggest (a city, then a town, then a village), the first by id among equals. None if it
    has none. Where its guild hall, its trainers and its temple stand."""
    rank = {"city": 0, "town": 1, "village": 2}
    spots = sorted((s for s in world.settlements.values() if s.region == region_id), key=lambda s: (rank.get(s.kind, 3), s.id))
    return spots[0] if spots else None


def _make_sites(world, content, reach: int) -> list[Site]:
    sites = []
    for sid in sorted(world.settlements):
        s = world.settlements[sid]
        sites.append(Site(id=site_id(SETTLEMENT, sid), kind=SETTLEMENT, name=s.name, zone=s.zone, ref=sid, size=s.kind))
    themes = (content.dungeons or {}).get("themes", {})
    for did in sorted(world.dungeons):
        d = world.dungeons[did]
        if d.status == "open" and d.zone:
            sites.append(Site(id=site_id(DUNGEON, did), kind=DUNGEON, name=string.capwords(themes.get(d.theme, {}).get("label", did)),
                              zone=d.zone, ref=did))
    settled = {s.region for s in world.settlements.values()}
    for tid in sorted(world.temples):
        t = world.temples[tid]
        if t.region not in settled:  # a lone shrine in country with no settlement is a site of its own
            sites.append(Site(id=site_id(LANDMARK, tid), kind=LANDMARK, name=tid, zone=_seat_zone(world, t.region), ref=tid))
    if world.features:  # one feature names at most one site where another is in reach: settlements first, in zone order, then the rest
        from .features import assign_features
        claimed = assign_features(world, reach, [sorted(s.zone for s in sites if s.kind == kind)
                                                  for kind in (SETTLEMENT, DUNGEON, LANDMARK)])
        for site in sites:
            site.feature = claimed[site.zone]
    return sites


# --- homes and workplaces --------------------------------------------------------------------------------------------

def _resolve_site(world, wanted: str, sites_by_id: dict):
    """A `site:` in world.yaml is a settlement id ("ashford-ashford"); the full site id is accepted too."""
    return sites_by_id.get(wanted) or sites_by_id.get(site_id(SETTLEMENT, wanted))


def pick_home(world, content, person, kind, options, by_id, plans, weights, governs):
    """The settlement site a person lives in, chosen from `options` (the settlement sites of their region). Order of claims: a
    `site:` in world.yaml, the settlement they govern, the region's chief settlement for a trainer, and then a weighted draw from a
    stream of their own among the settlements whose plan starts with their kind of work (or all of them, if none does)."""
    explicit = (((content.world or {}).get("npcs") or {}).get(person.id) or {}).get("site") or next((t[3:] for t in person.tags if t.startswith("at:")), None)  # (`at:<site>`: made to live there, retirees.seed_services)
    chosen = _resolve_site(world, explicit, by_id) if explicit else None
    if chosen not in options:  # a `site:` or a governorship counts only in the region the person is in now
        chosen = None
    if chosen is None and governs.get(person.id) in {s.id for s in options}:
        chosen = by_id[governs[person.id]]
    if chosen is None and TRAINER_TAG in person.tags:
        chosen = by_id[site_id(SETTLEMENT, primary_settlement(world, person.region).id)]
    if chosen is None:
        rng = random.Random(f"{world.seed}:home:{person.id}")
        wanted = [s for s in options if plans.get(s.size, {}).get(kind, 0) > 0] if kind else []
        pool = wanted or options  # people with a trade live where that trade has a place to start with
        pick = rng.random() * sum(weights[s.size] for s in pool)
        for chosen in pool:
            pick -= weights[chosen.size]
            if pick < 0:
                break
    return chosen


def governors(world) -> dict:
    """{governor's person id: the site id of the first settlement they govern}, settlements in id order."""
    out: dict[str, str] = {}
    for sid in sorted(world.settlements):
        out.setdefault(world.settlements[sid].governor, site_id(SETTLEMENT, sid))
    return out


def _assign_homes(world, content, sites: list[Site], plans: dict, weights: dict) -> dict:
    """Give every person who lives somewhere a home site and a home kind, and work out their workplace kind. Returns
    {site id: {kind: [person ids]}}, the staff of each site by kind, in id order."""
    from .rules import is_human
    by_id = {s.id: s for s in sites}
    in_region: dict[str, list[Site]] = {}
    for s in sites:
        if s.kind == SETTLEMENT:
            in_region.setdefault(world.zones[s.zone].region, []).append(s)
    governs = governors(world)
    staff: dict[str, dict[str, list]] = {}
    for person in sorted(world.npcs.values(), key=lambda p: p.id):
        person.home = person.home_kind = person.workplace = ""
        options = in_region.get(person.region)
        if not options or not is_human(world, person):
            continue
        kind = HALL if person.id in governs else workplace_kind_of(person, content)  # a governor works at the hall
        chosen = pick_home(world, content, person, kind, options, by_id, plans, weights, governs)
        person.home = chosen.id
        person.home_kind = home_kind_of(person, content)
        if kind and not person.controlled_by:  # a player's character is nobody's employee
            staff.setdefault(chosen.id, {}).setdefault(kind, []).append(person.id)
    return staff


# --- the places ------------------------------------------------------------------------------------------------------

def _counts(site: Site, plan: dict, kinds: dict, staff: dict, temples: int) -> dict:
    """How many places of each kind a site gets: its plan, and more where the staff of a kind need them."""
    counts = dict(plan)
    for kind, people in staff.items():
        spec = kinds[kind]
        need = math.ceil(len(people) / spec["per_staff"]) if spec.get("per_staff") else 1
        counts[kind] = max(counts.get(kind, 0), need)
    if temples:
        counts["temple"] = max(counts.get("temple", 0), temples)
    return counts


def _key(name: str) -> str:
    """A name as it is compared for clashes: "The Hoxum Bazaar" and "Hoxum Bazaar" are the same name."""
    low = name.lower()
    return low[4:] if low.startswith("the ") else low


def _draw_name(rng, spec: dict, feature_name: str, taken: set, label: str) -> str:
    """A name for a place from its kind's patterns: with the site's feature if it has one, plain otherwise. A kind with no
    names is called by its label. Unique inside the site: a clash is redrawn, and after 20 tries gets a numeral."""
    names = spec.get("names")
    if not names:
        return _unique(label, taken)
    patterns = names["with_feature"] if feature_name and names.get("with_feature") else names["plain"]
    text = ""
    for _ in range(20):
        pattern, adjective, noun = rng.choice(patterns), rng.choice(names.get("adjective") or [""]), rng.choice(names.get("noun") or [""])
        text = pattern.format(feature=feature_name, adjective=adjective, noun=noun)
        if _key(text) not in taken:
            return text
    return _unique(text, taken)


def _unique(text: str, taken: set) -> str:
    candidate, n = text, 1
    while _key(candidate) in taken:
        n += 1
        candidate = f"{text} {roman(n)}"
    return candidate


def build_places(world, content) -> None:
    """Build every site and place of the world, and give every person a home and a workplace. Does nothing when the model is
    off. Running it again rebuilds from nothing, and gives the same result."""
    if not enabled(content):
        return
    p = content.places
    plans, kinds, weights = p["plans"], p["kinds"], p["weights"]
    reach = (p.get("features") or {}).get("reach", REACH_DEFAULT)
    world.sites, world.places = {}, {}
    sites = _make_sites(world, content, reach)
    staff = _assign_homes(world, content, sites, plans, weights)

    # temples stand in their region's chief settlement; a temple in a region with no settlement is a landmark of its own
    temples: dict[str, list] = {}
    for tid in sorted(world.temples):
        t = world.temples[tid]
        home = primary_settlement(world, t.region)
        temples.setdefault(site_id(SETTLEMENT, home.id) if home else site_id(LANDMARK, tid), []).append(tid)

    order = list(kinds)
    for site in sites:
        plan_name = site.size if site.kind == SETTLEMENT else site.kind
        plan = plans.get(plan_name, {})
        counts = _counts(site, plan, kinds, staff.get(site.id, {}), len(temples.get(site.id, [])) if site.kind == SETTLEMENT else 0)
        kind_order = [k for k in plan if k in counts] + [k for k in order if k in counts and k not in plan]
        rng = random.Random(f"{world.seed}:places:{site.id}")
        nearby = [f for f in ranked_features(world, site.zone, reach) if f != site.feature][:1] if site.feature else []
        names_from = [world.features[f].name for f in [site.feature, *nearby] if f]  # its own feature, and a second one nearby
        taken: set[str] = set()
        for kind in kind_order:
            for n in range(1, counts[kind] + 1):
                feature = names_from[1] if len(names_from) > 1 and rng.random() < SECOND_FEATURE_SHARE else (names_from[0] if names_from else "")
                name = _draw_name(rng, kinds[kind], feature, taken, kinds[kind]["label"])
                taken.add(_key(name))
                pid = place_id(site.id, kind, n)
                world.places[pid] = Place(id=pid, site=site.id, kind=kind, name=name)
                site.places.append(pid)
        if site.kind == LANDMARK:  # a lone shrine takes the name of its one place
            site.name = world.places[site.places[0]].name if site.places else site.name
        world.sites[site.id] = site

    # workplaces: staff are taken in id order, each to the place of their kind with the fewest staff so far
    for sid in sorted(staff):
        for kind in sorted(staff[sid]):
            mine = [pid for pid in world.sites[sid].places if world.places[pid].kind == kind]
            load = {pid: 0 for pid in mine}
            for person_id in staff[sid][kind]:
                pid = min(mine, key=lambda x: (load[x], x))
                load[pid] += 1
                world.npcs[person_id].workplace = pid

    # the guild's hall and each temple's place
    for gid in sorted(world.guilds):
        g = world.guilds[gid]
        home = primary_settlement(world, g.region)
        halls = [pid for pid in world.sites[site_id(SETTLEMENT, home.id)].places if world.places[pid].kind == "guild_hall"] if home else []
        g.place = halls[0] if halls else ""
    for sid, tids in temples.items():
        site = world.sites[sid]
        mine = [pid for pid in site.places if world.places[pid].kind in ("temple", "shrine")]
        for i, tid in enumerate(tids):
            world.temples[tid].place = mine[i % len(mine)] if mine else ""
