"""Place content: the checks on content/places.yaml and on the `location:` section of config.yaml.

The design is docs/LOCATION_MODEL.md. Section 4.6 lists the rules; each message below says which file and record it is about,
then what is wrong, in the style of the other content checks (`wild_problems`, `spell_problems`). They are collected together,
so one run shows everything that is broken.

The model is dormant when there is nothing to check: a content folder with no `places.yaml` and no `location:` section is fine,
and so is small hand-made content in a test. Everything here reads `content.places` (the parsed `places.yaml`, or None).
"""
from __future__ import annotations

import itertools
import string

SCOPES = ("region", "zone", "site", "place")
VENUE_WORDS = ("target", "work", "away", "desk")   # an action's `venue` is a place kind or one of these (docs 6.3)

# Target kinds that name a person who provides something. Each needs a service, and some kind of place that offers it.
# A new provider kind must be added here on purpose; a test fails if a target kind is in neither list.
PROVIDER_TARGET_KINDS = ("smith_in_region", "enchanter_in_region", "healer_in_region")
NOT_PROVIDER_TARGET_KINDS = ("npc_in_region", "adjacent_enemy_region", "human_in_region", "hostile_in_region",
                             "rival_temple", "commoner_in_region", "adjacent_region", "noble_in_region", "class_to_take",
                             "gear_in_region", "gear_in_custody", "own_gear", "ready_gear", "stowed_gear", "worn_gear", "employer_here", "talker_here", "readable_in_pack", "sellable_in_pack", "companion_here", "follower_here", "hunt_band")
# Where the game keeps the classes that may provide: gear.can_enhance and gear.can_enchant read these lists. The classes
# of the place kinds that offer the service must equal the list, so there is one list of smiths, not two that drift.
PROVIDER_CLASS_PATHS = {"smith_in_region": "gear.enhancement.crafters",
                        "enchanter_in_region": "gear.enchantment.enchanters",
                        "healer_in_region": "combat.potion_sellers"}

# Tags the engine puts on people (retirees.py, recruitment.py, adventuring.py, builder.py). Tags in world.yaml are known too.
ENGINE_TAGS = ("retired", "trainer", "adventurer", "noble")

TOP_KEYS = ("kinds", "homes", "services", "plans", "weights", "features")
KIND_KEYS = ("label", "description", "staff", "hours", "shift", "services", "per_staff", "names", "lodging", "outside_plan")   # outside_plan: a sentence saying which code builds a kind that no plan lists (the Proving Halls' door)
STAFF_KEYS = ("classes", "classes_from", "archetypes", "tags", "faction_role", "exclude_tags")
NAME_KEYS = ("with_feature", "plain", "adjective", "noun")
SERVICE_KEYS = ("label", "action", "provider_kind", "fee_to")
FEE_TO = ("keeper",)
HOME_KEYS = ("kinds", "by_class", "rich_base_wealth")
HOME_KIND_KEYS = ("rank", "label", "description")
BY_CLASS_KEYS = ("caste", "family", "tier", "kind")
FEATURES_KEYS = ("reach", "link_gap", "kinds", "syllables", "avoid", "settlement_names")
FEATURE_KIND_KEYS = ("terrain", "min", "titles")
SYLLABLE_KEYS = ("onset", "nucleus", "coda", "ending")
LOCATION_KEYS = ("enabled", "strict", "arrival", "sleep", "wake_hour", "rest", "rest_hour", "rest_open", "inn", "visit", "travel", "encounter", "rules", "work", "player_upkeep")
# The plans are one per settlement size (config `settlements`), and one each for a dungeon and a lone landmark.
EXTRA_PLANS = ("dungeon", "landmark")
NAME_TOKENS = ("feature", "adjective", "noun")   # in a place name pattern
TITLE_TOKENS = ("name",)                          # in a feature title or a settlement name pattern
MIN_DISTINCT_NAMES = 20       # a kind that repeats in a settlement needs this many distinct names (4.6 rule 11)
MIN_FEATURE_NAMES = 500       # the syllable lists must make this many names (4.6 rule 18)
BAD_KIND_NAMES = ("home", "homes")   # homes are virtual: they are never a place kind (4.6 rule 2)


def places_problems(content) -> list[str]:
    """Everything wrong with places.yaml and the location settings. Empty means they are consistent."""
    places = getattr(content, "places", None)
    config = content.config or {}
    location = config.get("location")
    if places is None and location is None:
        return []   # the model is dormant: nothing to check
    out: list[str] = []
    known = _Known(content, places)
    if location is not None:
        _location(content, location, places, known, out)
    if places is not None:
        _places_file(content, places, known, out)
    _clocks(config, out)
    _lod(config.get("lod"), content, out)
    _world(content, places, out)
    return out


class _Known:
    """The ids the checks compare names against, read once from the content."""

    def __init__(self, content, places):
        self.classes = set(content.classes or {})
        self.archetypes = set(content.archetypes or {})
        self.castes = {c.get("caste") for c in (content.classes or {}).values() if c.get("caste")}
        self.tiers = {c.get("tier", "basic") for c in (content.classes or {}).values()}
        self.families = {c.get("family") for c in (content.classes or {}).values() if c.get("family")}
        self.terrains = set((content.config or {}).get("terrain") or {})
        self.settlement_kinds = set((content.config or {}).get("settlements") or {})
        self.roles = set(((content.config or {}).get("factions") or {}).get("roles") or {})
        self.actions = content.actions or {}
        tags = set(ENGINE_TAGS)
        for npc in ((content.world or {}).get("npcs") or {}).values():
            tags.update(npc.get("tags") or [])
        self.tags = tags
        places = places if isinstance(places, dict) else {}
        kinds = places.get("kinds")
        self.kinds = set(kinds) if isinstance(kinds, dict) else set()
        services = places.get("services")
        self.services = services if isinstance(services, dict) else {}


# --- small helpers --------------------------------------------------------------------------------------------------

def _int(value) -> bool:
    return type(value) is int


def _number(value) -> bool:
    return type(value) in (int, float)


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _keys(where: str, mapping, allowed, out: list[str]) -> bool:
    """False if it is not a mapping. An unknown key is an error, so a typo cannot pass silently (rule 1)."""
    if not isinstance(mapping, dict):
        out.append(f"{where}: must be a mapping")
        return False
    for key in mapping:
        if key not in allowed:
            out.append(f"{where}: unknown key {key!r} (known keys: {', '.join(allowed)})")
    return True


def _hours(value) -> bool:
    return (isinstance(value, list) and len(value) == 2 and all(_int(v) for v in value)
            and 0 <= value[0] < value[1] <= 24)


def _fields(pattern: str) -> tuple[set, str]:
    """The {names} a pattern uses, and a problem ("" if none)."""
    found: set = set()
    try:
        for _literal, field, spec, conversion in string.Formatter().parse(pattern):
            if field is None:
                continue
            if spec or conversion or not field.isidentifier():
                return found, f"{pattern!r} has a field that is not a plain {{name}}"
            found.add(field)
    except ValueError as error:
        return found, f"{pattern!r} is not a valid pattern ({error})"
    return found, ""


def _path(config: dict, dotted: str):
    node = config
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _patterns(where: str, patterns, allowed: tuple, require: str | None, out: list[str]) -> list[str]:
    """Check a list of name patterns: strings, only known {tokens}, and the one token the pattern must hold."""
    if not isinstance(patterns, list) or not patterns or not _strings(patterns) or not all(_text(p) for p in patterns):
        out.append(f"{where}: needs a non-empty list of patterns")
        return []
    good = []
    for pattern in patterns:
        fields, problem = _fields(pattern)
        if problem:
            out.append(f"{where}: {problem}")
            continue
        for field in sorted(fields - set(allowed)):
            out.append(f"{where}: {pattern!r} uses {{{field}}}, which is not known here (use {', '.join('{' + t + '}' for t in allowed)})")
        if require and require not in fields:
            out.append(f"{where}: {pattern!r} must use {{{require}}}")
        good.append(pattern)
    return good


def _distinct(patterns: list[str], adjectives: list, nouns: list, feature: str) -> int:
    """How many different names these patterns can make."""
    names = set()
    for pattern in patterns:
        fields, problem = _fields(pattern)
        if problem:
            continue
        options = [adjectives if f == "adjective" else nouns if f == "noun" else [feature] for f in sorted(fields)]
        if any(not o for o in options):
            continue
        for combo in itertools.product(*options):
            names.add(pattern.format(**dict(zip(sorted(fields), combo))))
    return len(names)


# --- places.yaml ----------------------------------------------------------------------------------------------------

def _places_file(content, places, known: _Known, out: list[str]) -> None:
    if not _keys("places.yaml", places, TOP_KEYS, out):
        return
    for key in TOP_KEYS:
        if key not in places:
            out.append(f"places.yaml: missing {key!r}")
    kinds = places.get("kinds")
    if isinstance(kinds, dict):
        for name, spec in kinds.items():
            _kind(content, name, spec, known, out)
    elif "kinds" in places:
        out.append("places.yaml kinds: must be a mapping of kind to its settings")
        return
    _required_kinds(places, known, out)
    _services(content, places, known, out)
    _plans(content, places, known, out)
    _weights(places, known, out)
    _repeats(places, known, out)
    _homes(places, known, out)
    _features(content, places, known, out)
    _coverage(content, places, known, out)
    _drift(content, places, known, out)
    _venues(content, known, out)


def _kind(content, name, spec, known: _Known, out: list[str]) -> None:
    where = f"places.yaml kind {name}"
    if name in BAD_KIND_NAMES:
        out.append(f"{where}: homes are not places (a home is drawn on a visit); remove this kind")
    if not _keys(where, spec, KIND_KEYS, out):
        return
    if not _text(spec.get("label")):
        out.append(f"{where}: needs a label")
    if not _text(spec.get("description")):
        out.append(f"{where}: needs a description for players")
    if not _hours(spec.get("hours")):
        out.append(f"{where}: hours must be [from, to] whole hours with 0 <= from < to <= 24, not {spec.get('hours')!r}")
    if "shift" in spec and not _hours(spec["shift"]):
        out.append(f"{where}: shift must be [from, to] whole hours with 0 <= from < to <= 24, not {spec['shift']!r}")
    if "staff" not in spec:
        out.append(f"{where}: needs staff (use {{}} for a place nobody works at)")
    else:
        _staff(content, where, spec["staff"], known, out)
    if "per_staff" in spec and (not _int(spec["per_staff"]) or spec["per_staff"] < 1):
        out.append(f"{where}: per_staff must be a whole number of 1 or more")
    if "outside_plan" in spec and not (isinstance(spec["outside_plan"], str) and spec["outside_plan"].strip()):
        out.append(f"{where}: outside_plan must say what builds the kind")
    if "lodging" in spec and not isinstance(spec["lodging"], bool):
        out.append(f"{where}: lodging must be true or false")
    offered = spec.get("services", [])
    if not _strings(offered):
        out.append(f"{where}: services must be a list of service ids")
    else:
        for sid in offered:
            if sid not in known.services:
                out.append(f"{where}: offers unknown service {sid!r}")
            elif isinstance(known.services[sid], dict) and known.services[sid].get("fee_to") and not _has_staff(spec.get("staff")):
                out.append(f"{where}: offers {sid}, which pays a keeper, but nobody works here (add staff)")
    if "names" in spec:
        _names(where, spec["names"], out)


def _has_staff(staff) -> bool:
    return isinstance(staff, dict) and any(staff.get(k) for k in ("classes", "classes_from", "archetypes", "tags", "faction_role"))


def _staff(content, where: str, staff, known: _Known, out: list[str]) -> None:
    where = f"{where} staff"
    if not _keys(where, staff, STAFF_KEYS, out):
        return
    for key, universe, label in (("classes", known.classes, "class"), ("archetypes", known.archetypes, "archetype"),
                                 ("tags", known.tags, "tag"), ("exclude_tags", known.tags, "tag")):
        if key not in staff:
            continue
        if not _strings(staff[key]) or not staff[key]:
            out.append(f"{where}: {key} must be a non-empty list")
            continue
        for item in staff[key]:
            if item not in universe:
                out.append(f"{where}: {key} names a {label} that does not exist: {item}")
    if "classes_from" in staff:
        listed = _path(content.config or {}, staff["classes_from"]) if isinstance(staff["classes_from"], str) else None
        if not _strings(listed) or not listed:
            out.append(f"{where}: classes_from {staff['classes_from']!r} is not a list in config.yaml")
        else:
            for item in listed:
                if item not in known.classes:
                    out.append(f"{where}: classes_from {staff['classes_from']} names a class that does not exist: {item}")
    if "faction_role" in staff and staff["faction_role"] not in known.roles:
        out.append(f"{where}: faction_role {staff['faction_role']!r} is not a factions.roles entry in config.yaml")


def _names(where: str, names, out: list[str]) -> None:
    where = f"{where} names"
    if not _keys(where, names, NAME_KEYS, out):
        return
    for key in ("adjective", "noun"):
        if key in names and (not _strings(names[key]) or not names[key]):
            out.append(f"{where}: {key} must be a non-empty list of words")
    if "with_feature" not in names:
        out.append(f"{where}: needs with_feature patterns (used when the settlement has a nearby feature)")
    else:
        got = _patterns(f"{where} with_feature", names["with_feature"], NAME_TOKENS, "feature", out)
        _uses(where, got, names, out)
    if "plain" not in names:
        out.append(f"{where}: needs plain patterns (used when it has none)")
    else:
        got = _patterns(f"{where} plain", names["plain"], ("adjective", "noun"), None, out)
        _uses(where, got, names, out)


def _uses(where: str, patterns: list[str], names: dict, out: list[str]) -> None:
    for token in ("adjective", "noun"):
        if any(token in _fields(p)[0] for p in patterns) and not (isinstance(names.get(token), list) and names.get(token)):
            out.append(f"{where}: a pattern uses {{{token}}} but there is no {token} list")


def _required_kinds(places: dict, known: _Known, out: list[str]) -> None:
    for needed in ("gate", "square", "mouth"):
        if needed not in known.kinds:
            out.append(f"places.yaml kinds: needs a {needed!r} kind")


def _services(content, places: dict, known: _Known, out: list[str]) -> None:
    services = places.get("services")
    if not isinstance(services, dict):
        if "services" in places:
            out.append("places.yaml services: must be a mapping of service to its settings")
        return
    from .content import TARGET_KINDS
    offered = {sid for spec in (places.get("kinds") or {}).values() if isinstance(spec, dict)
               for sid in (spec.get("services") or []) if isinstance(sid, str)}
    for sid, spec in services.items():
        where = f"places.yaml service {sid}"
        if not _keys(where, spec, SERVICE_KEYS, out):
            continue
        if not _text(spec.get("label")):
            out.append(f"{where}: needs a label")
        if "action" not in spec:
            out.append(f"{where}: needs an action (use null for a service that is not an action)")
        action = spec.get("action")
        if action is not None and action not in known.actions:
            out.append(f"{where}: names an action that does not exist: {action}")
        provider = spec.get("provider_kind")
        if "provider_kind" in spec:
            if provider not in TARGET_KINDS:
                out.append(f"{where}: provider_kind {provider!r} is not a target kind")
            elif provider not in PROVIDER_TARGET_KINDS:
                out.append(f"{where}: provider_kind {provider!r} is not a person who provides a service "
                           f"(known: {', '.join(PROVIDER_TARGET_KINDS)})")
            elif action in known.actions and known.actions[action].get("target") != provider:
                out.append(f"{where}: action {action} targets {known.actions[action].get('target')!r}, not {provider!r}")
        if "fee_to" in spec and spec["fee_to"] not in FEE_TO:
            out.append(f"{where}: fee_to must be {' or '.join(FEE_TO)}")
        if sid not in offered:
            out.append(f"{where}: no place kind offers it")


def _plans(content, places: dict, known: _Known, out: list[str]) -> None:
    plans = places.get("plans")
    if not isinstance(plans, dict):
        if "plans" in places:
            out.append("places.yaml plans: must be a mapping of settlement size to place counts")
        return
    expected = known.settlement_kinds | set(EXTRA_PLANS)
    for key in sorted(expected - set(plans)):
        out.append(f"places.yaml plans: missing a plan for {key!r}")
    for key in plans:
        if key not in expected:
            out.append(f"places.yaml plans: unknown plan {key!r} (plans are the settlement sizes, {', '.join(EXTRA_PLANS)})")
    for key, plan in plans.items():
        where = f"places.yaml plan {key}"
        if not isinstance(plan, dict):
            out.append(f"{where}: must be a mapping of place kind to a count")
            continue
        for kind, count in plan.items():
            if kind in BAD_KIND_NAMES:
                out.append(f"{where}: homes are not places; remove {kind!r}")
            elif kind not in known.kinds:
                out.append(f"{where}: names a place kind that does not exist: {kind}")
            if not _int(count) or count < 0:
                out.append(f"{where}: {kind} must be a whole number, 0 or more, not {count!r}")
        if key in known.settlement_kinds:
            for needed in ("gate", "square"):
                if not (_int(plan.get(needed)) and plan[needed] >= 1):
                    out.append(f"{where}: needs at least one {needed}")
        elif key == "dungeon":
            if not (_int(plan.get("mouth")) and plan["mouth"] >= 1):
                out.append(f"{where}: needs at least one mouth")
        elif key == "landmark" and not any(_int(n) and n >= 1 for n in plan.values()):
            out.append(f"{where}: needs at least one place")


def _weights(places: dict, known: _Known, out: list[str]) -> None:
    weights = places.get("weights")
    if not isinstance(weights, dict):
        if "weights" in places:
            out.append("places.yaml weights: must be a mapping of settlement size to a weight")
        return
    for kind in sorted(known.settlement_kinds - set(weights)):
        out.append(f"places.yaml weights: needs a weight for settlement kind {kind!r}")
    for kind, weight in weights.items():
        if kind not in known.settlement_kinds:
            out.append(f"places.yaml weights: {kind!r} is not a settlement kind in config.yaml")
        elif not _number(weight) or weight <= 0:
            out.append(f"places.yaml weights: {kind} must be a number above 0, not {weight!r}")


def _repeats(places: dict, known: _Known, out: list[str]) -> None:
    """A kind that can have two places in one settlement needs names enough to tell them apart (rule 11)."""
    kinds, plans = places.get("kinds"), places.get("plans")
    if not isinstance(kinds, dict) or not isinstance(plans, dict):
        return
    for name, spec in kinds.items():
        if not isinstance(spec, dict):
            continue
        counts = [p.get(name, 0) for p in plans.values() if isinstance(p, dict) and _int(p.get(name, 0))]
        if not (max(counts, default=0) >= 2 or "per_staff" in spec):
            continue
        where = f"places.yaml kind {name}"
        names = spec.get("names")
        if not isinstance(names, dict):
            out.append(f"{where}: can have more than one place in a settlement, so it needs names")
            continue
        adjectives = names.get("adjective") if isinstance(names.get("adjective"), list) else []
        nouns = names.get("noun") if isinstance(names.get("noun"), list) else []
        for key, feature in (("with_feature", "Axis"), ("plain", "")):
            patterns = [p for p in names.get(key) or [] if isinstance(p, str)] if isinstance(names.get(key), list) else []
            if patterns:
                have = _distinct(patterns, adjectives, nouns, feature)
                if have < MIN_DISTINCT_NAMES:
                    out.append(f"{where}: {key} names can make only {have} different names; "
                               f"a kind that repeats needs at least {MIN_DISTINCT_NAMES}")


def _homes(places: dict, known: _Known, out: list[str]) -> None:
    homes = places.get("homes")
    if homes is None:
        return
    if not _keys("places.yaml homes", homes, HOME_KEYS, out):
        return
    kinds = homes.get("kinds")
    if not isinstance(kinds, dict) or not kinds:
        out.append("places.yaml homes: needs kinds (hovel, cottage and so on)")
        kinds = {}
    ranks = []
    for name, spec in kinds.items():
        where = f"places.yaml home kind {name}"
        if not _keys(where, spec, HOME_KIND_KEYS, out):
            continue
        if not _int(spec.get("rank")):
            out.append(f"{where}: needs a whole-number rank")
        else:
            ranks.append(spec["rank"])
        if not _text(spec.get("label")):
            out.append(f"{where}: needs a label")
        if not _text(spec.get("description")):
            out.append(f"{where}: needs a description")
    if kinds and sorted(ranks) != list(range(len(ranks))) and len(ranks) == len(kinds):
        out.append(f"places.yaml homes: ranks must be 0, 1, 2, ... with no gap or repeat, not {sorted(ranks)}")
    rules = homes.get("by_class")
    if not isinstance(rules, list) or not rules:
        out.append("places.yaml homes: by_class needs a list of rules")
    else:
        for index, rule in enumerate(rules):
            where = f"places.yaml homes by_class rule {index + 1}"
            if not _keys(where, rule, BY_CLASS_KEYS, out):
                continue
            if rule.get("kind") not in kinds:
                out.append(f"{where}: names a home kind that does not exist: {rule.get('kind')}")
            if "caste" in rule and rule["caste"] not in known.castes:
                out.append(f"{where}: names a caste that does not exist in classes.yaml: {rule['caste']}")
            if "family" in rule and rule["family"] not in known.families:
                out.append(f"{where}: names a family that does not exist in classes.yaml: {rule['family']}")
            if "tier" in rule:
                if not _strings(rule["tier"]) or not rule["tier"]:
                    out.append(f"{where}: tier must be a non-empty list")
                else:
                    for tier in rule["tier"]:
                        if tier not in known.tiers:
                            out.append(f"{where}: names a tier that does not exist in classes.yaml: {tier}")
        last = rules[-1] if isinstance(rules[-1], dict) else {}
        if "caste" in last or "family" in last or "tier" in last:
            out.append("places.yaml homes: the last by_class rule must have no condition, so everyone gets a home kind")
    if "rich_base_wealth" in homes and (not _number(homes["rich_base_wealth"]) or homes["rich_base_wealth"] < 0):
        out.append("places.yaml homes: rich_base_wealth must be a number of 0 or more")


def _features(content, places: dict, known: _Known, out: list[str]) -> None:
    features = places.get("features")
    if features is None:
        return
    if not _keys("places.yaml features", features, FEATURES_KEYS, out):
        return
    for key in ("reach", "link_gap"):
        if not _int(features.get(key)) or features[key] < 0:
            out.append(f"places.yaml features: {key} must be a whole number, 0 or more, not {features.get(key)!r}")
    kinds = features.get("kinds")
    if not isinstance(kinds, dict) or not kinds:
        out.append("places.yaml features: needs kinds (river, hills and so on)")
        kinds = {}
    for name, spec in kinds.items():
        where = f"places.yaml feature kind {name}"
        if not _keys(where, spec, FEATURE_KIND_KEYS, out):
            continue
        if spec.get("terrain") not in known.terrains:
            out.append(f"{where}: terrain {spec.get('terrain')!r} is not a terrain in config.yaml")
        if not _int(spec.get("min")) or spec["min"] < 1:
            out.append(f"{where}: min must be a whole number of 1 or more")
        _patterns(f"{where} titles", spec.get("titles"), TITLE_TOKENS, "name", out)
    _syllables(features, out)
    for name in features.get("avoid") if isinstance(features.get("avoid"), list) else []:
        if not _text(name):
            out.append(f"places.yaml features: avoid must be a list of names, not {name!r}")
    if "avoid" in features and not isinstance(features["avoid"], list):
        out.append("places.yaml features: avoid must be a list of names")
    _settlement_names(content, features, kinds, out)


def _syllables(features: dict, out: list[str]) -> None:
    syllables = features.get("syllables")
    if not _keys("places.yaml features syllables", syllables, SYLLABLE_KEYS, out):
        return
    ok = True
    for key in SYLLABLE_KEYS:
        value = syllables.get(key)
        if not _strings(value) or not value or not all(v and v.isalpha() and v.islower() for v in value):
            hint = " (quote words YAML reads as true or false, like on, off, yes and no)" if isinstance(value, list) and any(isinstance(v, bool) for v in value) else ""
            out.append(f"places.yaml features syllables: {key} must be a non-empty list of lower-case letters{hint}")
            ok = False
    if not ok:
        return
    avoid = {str(a).lower() for a in features.get("avoid") or [] if isinstance(a, str)}
    reachable = len(syllables["onset"]) * len(syllables["nucleus"]) * (len(syllables["coda"]) + 1) * len(syllables["ending"])
    if reachable < MIN_FEATURE_NAMES:
        out.append(f"places.yaml features syllables: the lists can make at most {reachable} names; "
                   f"at least {MIN_FEATURE_NAMES} are needed so 40 features never run out")
        return
    found = 0
    for onset, nucleus, coda, ending in itertools.product(syllables["onset"], syllables["nucleus"],
                                                          [""] + syllables["coda"], syllables["ending"]):
        word = onset + nucleus + coda + ending
        if 4 <= len(word) <= 9 and word not in avoid and not any(a == b == c for a, b, c in zip(word, word[1:], word[2:])):
            found += 1
            if found >= MIN_FEATURE_NAMES:
                return
    out.append(f"places.yaml features syllables: the lists make only {found} usable names (4 to 9 letters, no letter three times, "
               f"none in avoid); at least {MIN_FEATURE_NAMES} are needed")


def _settlement_names(content, features: dict, feature_kinds: dict, out: list[str]) -> None:
    names = features.get("settlement_names")
    where = "places.yaml features settlement_names"
    allowed = tuple(feature_kinds) + ("plain",)
    auto = [spot.get("name") for r in ((content.world or {}).get("regions") or {}).values()
            for spot in r.get("settlements") or [] if spot.get("name") == "auto"]
    if names is None:
        if auto:
            out.append(f"{where}: missing, but {len(auto)} settlement(s) in world.yaml are set to name: auto")
        return
    if not _keys(where, names, allowed, out):
        return
    for key, patterns in names.items():
        _patterns(f"{where} {key}", patterns, TITLE_TOKENS, "name", out)
    if auto:
        for key in allowed:
            if key not in names:
                out.append(f"{where}: needs patterns for {key!r}, because a settlement is set to name: auto")


# --- the services against the rest of the game -----------------------------------------------------------------------

def _offering(places: dict, service: str) -> list[dict]:
    return [spec for spec in (places.get("kinds") or {}).values()
            if isinstance(spec, dict) and isinstance(spec.get("services"), list) and service in spec["services"]]


def _coverage(content, places: dict, known: _Known, out: list[str]) -> None:
    """Every person-provider target kind an action uses has a service, and some kind of place offers it (rule 7)."""
    used: dict = {}
    for aid, action in known.actions.items():
        if action.get("target") in PROVIDER_TARGET_KINDS:
            used.setdefault(action["target"], []).append(aid)
    for target, actions in sorted(used.items()):
        services = [sid for sid, spec in known.services.items()
                    if isinstance(spec, dict) and spec.get("provider_kind") == target]
        if not services:
            out.append(f"places.yaml: target kind {target} (used by {', '.join(sorted(actions))}) has no service; "
                       f"add one with provider_kind: {target}")
        elif not any(_offering(places, sid) for sid in services):
            out.append(f"places.yaml: target kind {target} (used by {', '.join(sorted(actions))}) has no place: "
                       f"no kind of place offers {', '.join(sorted(services))}")


def _kind_classes(content, spec: dict) -> set:
    """The classes a kind of place names for its staff, directly or through a config list."""
    staff = spec.get("staff") if isinstance(spec.get("staff"), dict) else {}
    classes = set(staff.get("classes") or []) if _strings(staff.get("classes")) else set()
    if isinstance(staff.get("classes_from"), str):
        listed = _path(content.config or {}, staff["classes_from"])
        if _strings(listed):
            classes |= set(listed)
    return classes


def _drift(content, places: dict, known: _Known, out: list[str]) -> None:
    """The classes of the places that offer a service equal the classes the game lets provide it (rule 8)."""
    for target, dotted in PROVIDER_CLASS_PATHS.items():
        listed = _path(content.config or {}, dotted)
        if not _strings(listed):
            continue
        for sid, service in known.services.items():
            if not isinstance(service, dict) or service.get("provider_kind") != target:
                continue
            classes: set = set()
            for spec in _offering(places, sid):
                classes |= _kind_classes(content, spec)
            if classes != set(listed):
                missing, extra = sorted(set(listed) - classes), sorted(classes - set(listed))
                out.append(f"places.yaml service {sid}: the classes of the places that offer it differ from {dotted} "
                           f"(missing {', '.join(missing) or 'none'}; extra {', '.join(extra) or 'none'}); they must match")


def _venues(content, known: _Known, out: list[str]) -> None:
    """An action's venue is a kind of place, or target, work or away (rule 9)."""
    for aid, action in known.actions.items():
        if "venue" in action and action["venue"] not in known.kinds and action["venue"] not in VENUE_WORDS:
            out.append(f"action {aid}: venue {action['venue']!r} is not a place kind in places.yaml "
                       f"or one of {', '.join(VENUE_WORDS)}")


# --- config.yaml `location:` ------------------------------------------------------------------------------------------

def _location(content, location, places, known: _Known, out: list[str]) -> None:
    where = "config.yaml location"
    if not _keys(where, location, LOCATION_KEYS, out):
        return
    for key in ("enabled", "strict"):
        if key in location and not isinstance(location[key], bool):
            out.append(f"{where}.{key}: must be true or false")
    arrival = location.get("arrival")
    if "arrival" in location and not isinstance(arrival, str):
        out.append(f"{where}.arrival: must be a kind of place")
    elif isinstance(places, dict) and arrival is not None:
        if arrival not in known.kinds:
            out.append(f"{where}.arrival: {arrival!r} is not a place kind in places.yaml")
        else:
            plans = places.get("plans") if isinstance(places.get("plans"), dict) else {}
            for size, plan in plans.items():
                if size in known.settlement_kinds and isinstance(plan, dict) and not (_int(plan.get(arrival)) and plan[arrival] >= 1):
                    out.append(f"{where}.arrival: the {size} plan has no {arrival}, so a new character would have nowhere to appear")
    sleep = location.get("sleep")
    if "sleep" in location and not (isinstance(sleep, list) and len(sleep) == 2 and all(_int(h) and 0 <= h <= 23 for h in sleep)
                                    and sleep[0] != sleep[1]):
        out.append(f"{where}.sleep: must be [from, to] hours, 0 to 23, and different (it wraps past midnight)")
    if "rest" in location:
        rest = location["rest"]
        ok = isinstance(rest, dict) and set(rest) == {"hours", "min_hours", "max_hours"} and all(_int(v) for v in rest.values())
        if not ok or not (0 < rest["min_hours"] <= rest["hours"] <= rest["max_hours"] <= 24):
            out.append(f"{where}.rest: must be {{hours, min_hours, max_hours}}, whole hours with 0 < min_hours <= hours <= max_hours <= 24")
    if "wake_hour" in location and not (_int(location["wake_hour"]) and 0 <= location["wake_hour"] <= 23):
        out.append(f"{where}.wake_hour: must be an hour from 0 to 23")
    if "inn" in location and _keys(f"{where}.inn", location["inn"], ("fee",), out):
        fee = location["inn"].get("fee")
        if not _number(fee) or fee < 0:
            out.append(f"{where}.inn.fee: must be a number of 0 or more")
    if "rest_open" in location and _keys(f"{where}.rest_open", location["rest_open"], ("share",), out):
        share = location["rest_open"].get("share")
        if not _number(share) or not 0 < share <= 1:
            out.append(f"{where}.rest_open.share: must be a share above 0, up to 1 (of what the inn's hour gives)")
    if "rest_hour" in location and _keys(f"{where}.rest_hour", location["rest_hour"], ("fee", "heal", "mana"), out):
        hour = location["rest_hour"]
        if "fee" in hour and (not _number(hour["fee"]) or hour["fee"] < 0):
            out.append(f"{where}.rest_hour.fee: must be a number of 0 or more")
        for share in ("heal", "mana"):
            if share in hour and (not _number(hour[share]) or not 0 <= hour[share] <= 1):
                out.append(f"{where}.rest_hour.{share}: must be a share from 0 to 1")
    if "visit" in location and _keys(f"{where}.visit", location["visit"], ("extra_walk_beats",), out):
        extra = location["visit"].get("extra_walk_beats")
        if not _int(extra) or extra < 0:
            out.append(f"{where}.visit.extra_walk_beats: must be a whole number, 0 or more")
    if "travel" in location:
        _travel(where, location["travel"], known, out)
    if "encounter" in location:
        _encounter(where, location["encounter"], out)
    if "rules" in location:
        _rules(where, location["rules"], out)
    if "work" in location:
        _work(where, location["work"], isinstance(places, dict), known, out)
    if "player_upkeep" in location and _keys(f"{where}.player_upkeep", location["player_upkeep"], ("rent", "tax"), out):
        for key, value in location["player_upkeep"].items():
            if not isinstance(value, bool):
                out.append(f"{where}.player_upkeep.{key}: must be true or false")


def _travel(where: str, travel, known: _Known, out: list[str]) -> None:
    where = f"{where}.travel"
    if not _keys(where, travel, ("beats_per_zone", "walk_beats"), out):
        return
    for key, expected, label in (("beats_per_zone", known.terrains, "terrain"), ("walk_beats", known.settlement_kinds, "settlement kind")):
        table = travel.get(key)
        if not isinstance(table, dict):
            out.append(f"{where}.{key}: needs a number of beats for every {label}")
            continue
        for name in sorted(expected - set(table)):
            out.append(f"{where}.{key}: missing {label} {name!r}")
        for name, beats in table.items():
            if name not in expected:
                out.append(f"{where}.{key}: {name!r} is not a {label} in config.yaml")
            elif not _int(beats) or beats < 1:
                out.append(f"{where}.{key}.{name}: must be a whole number of beats, 1 or more, not {beats!r}")


def _encounter(where: str, encounter, out: list[str]) -> None:
    from .wild import BANDS
    where = f"{where}.encounter"
    if not _keys(where, encounter, ("chance",), out):
        return
    chance = encounter.get("chance")
    if not isinstance(chance, dict):
        out.append(f"{where}.chance: needs a chance for each band ({', '.join(BANDS)})")
        return
    for band in BANDS:
        if band not in chance:
            out.append(f"{where}.chance: missing band {band!r}")
    for band, value in chance.items():
        if band not in BANDS:
            out.append(f"{where}.chance: {band!r} is not a band ({', '.join(BANDS)})")
        elif not _number(value) or not 0 <= value <= 1:
            out.append(f"{where}.chance.{band}: must be a chance from 0 to 1, not {value!r}")


def _work(where: str, work, has_places: bool, known: _Known, out: list[str]) -> None:
    where = f"{where}.work"
    if not _keys(where, work, ("hours", "wage", "fit", "fund", "kinds"), out):
        return
    hours = work.get("hours")
    if not (_hours(hours) and hours[0] < hours[1]):
        out.append(f"{where}.hours: must be [from, to] hours, the start before the end")
    if not (_number(work.get("wage")) and work["wage"] > 0):
        out.append(f"{where}.wage: must be a number above 0")
    fit = work.get("fit")
    if _keys(f"{where}.fit", fit, ("base", "per_point", "cap"), out):
        for key in ("base", "per_point", "cap"):
            if not _number(fit.get(key)) or fit[key] < 0:
                out.append(f"{where}.fit.{key}: must be a number of 0 or more")
    fund = work.get("fund")
    if _keys(f"{where}.fund", fund, ("floor", "share"), out):
        if not (_number(fund.get("floor")) and fund["floor"] >= 0):
            out.append(f"{where}.fund.floor: must be a number of 0 or more")
        if not (_number(fund.get("share")) and 0 < fund["share"] <= 1):
            out.append(f"{where}.fund.share: must be a share above 0 and up to 1")
    kinds = work.get("kinds")
    if not isinstance(kinds, dict):
        out.append(f"{where}.kinds: must map a kind of place to the stat that suits the work there")
        return
    for kind, stat in kinds.items():
        if has_places and kind not in known.kinds:  # without places.yaml there are no kinds to check against
            out.append(f"{where}.kinds: {kind!r} is not a place kind in places.yaml")
        if stat not in ("STR", "DEX", "CON", "INT", "WIS", "CHA"):
            out.append(f"{where}.kinds.{kind}: {stat!r} is not a stat")


def _rules(where: str, rules, out: list[str]) -> None:
    from .content import TARGET_KINDS
    where = f"{where}.rules"
    if not _keys(where, rules, ("player", "cpu"), out):
        return
    for audience, table in rules.items():
        if table is None:
            continue
        if not isinstance(table, dict):
            out.append(f"{where}.{audience}: must be a mapping of target kind to a scope")
            continue
        for kind, scope in table.items():
            if kind not in TARGET_KINDS and kind not in ("venue", "companion"):
                out.append(f"{where}.{audience}: {kind!r} is not a target kind (or venue)")
            if scope not in SCOPES:
                out.append(f"{where}.{audience}.{kind}: scope must be one of {', '.join(SCOPES)}, not {scope!r}")
            elif audience == "cpu" and scope == "place":
                out.append(f"{where}.cpu.{kind}: a CPU person goes to the place for the action, so its scope is region, zone or site, not place")


def _lod(lod, content, out: list[str]) -> None:
    """Config `lod` (lod.py): the keys it knows, a focus mode that exists, regions that exist, and whole numbers where whole numbers go."""
    if lod is None:
        return
    allowed = ("enabled", "focus", "focus_regions", "near_steps", "far_every", "demote_after", "lumpable")
    if not _keys("config.yaml lod", lod, allowed, out):
        return
    if "enabled" in lod and not isinstance(lod["enabled"], bool):
        out.append("config.yaml lod.enabled: must be true or false")
    if lod.get("focus", "players") not in ("players", "regions", "none"):
        out.append(f"config.yaml lod.focus: must be players, regions or none, not {lod['focus']!r}")
    regions = lod.get("focus_regions", [])
    if not isinstance(regions, list):
        out.append("config.yaml lod.focus_regions: must be a list of region ids")
    else:
        known = set(((content.world or {}).get("regions")) or {})
        for region in regions:
            if known and region not in known:
                out.append(f"config.yaml lod.focus_regions: {region!r} is not a region in world.yaml")
    for key, floor in (("near_steps", 0), ("far_every", 1), ("demote_after", 0)):
        if key in lod and (not _int(lod[key]) or lod[key] < floor):
            out.append(f"config.yaml lod.{key}: must be a whole number of at least {floor}")
    lumpable = lod.get("lumpable", [])
    if not isinstance(lumpable, list):
        out.append("config.yaml lod.lumpable: must be a list of action ids")
    else:
        from .lod import LUMP_EFFECTS
        for action_id in lumpable:
            spec = (content.actions or {}).get(action_id)
            if spec is None:
                out.append(f"config.yaml lod.lumpable: {action_id!r} is not an action")
                continue
            extra = sorted(set(spec.get("effects") or {}) - set(LUMP_EFFECTS) - {"gather"})   # (`gather` is only a player's, and a lump is a computer person's)
            if spec.get("target") or extra or (spec.get("time") or {}).get("kind") == "instant":
                out.append(f"config.yaml lod.lumpable: {action_id!r} cannot be lumped: only an action with no target, no instant time and effects from "
                           f"{', '.join(LUMP_EFFECTS)} is the same amount again for each repeat" + (f" (it also has {', '.join(extra)})" if extra else ""))
    clocks = ((content.config or {}).get("time") or {}).get("clocks") or {}
    action = clocks.get("action_every")
    if _int(lod.get("far_every")) and _int(action) and action > 0 and lod["far_every"] % action:
        out.append(f"config.yaml lod.far_every ({lod['far_every']}) must be a multiple of time.clocks.action_every ({action}): a far person is looked at on a window's first beat")


def _clocks(config: dict, out: list[str]) -> None:
    """The slow clock is a multiple of the action clock, and the strategic of the slow (rule 15)."""
    clocks = (config.get("time") or {}).get("clocks")
    if not isinstance(clocks, dict):
        return
    action, slow, strategic = (clocks.get(k) for k in ("action_every", "slow_every", "strategic_every"))
    if not all(_int(v) and v > 0 for v in (action, slow, strategic)):
        out.append("config.yaml time.clocks: action_every, slow_every and strategic_every must be whole numbers above 0")
        return
    if slow % action:
        out.append(f"config.yaml time.clocks: slow_every ({slow}) must be a multiple of action_every ({action})")
    if strategic % slow:
        out.append(f"config.yaml time.clocks: strategic_every ({strategic}) must be a multiple of slow_every ({slow})")
    weekly = clocks.get("weekly_every", slow)
    if not _int(weekly) or weekly <= 0 or weekly % slow:
        out.append(f"config.yaml time.clocks: weekly_every ({weekly}) must be a whole multiple of slow_every ({slow})")


# --- world.yaml -------------------------------------------------------------------------------------------------------

def _world(content, places, out: list[str]) -> None:
    """A person's `site:` is a settlement in their own region; every region's seat zone is its own (rule 12)."""
    world = content.world or {}
    regions = world.get("regions") or {}
    settlements = {rid: {f"{rid}-{str(s.get('name', '')).lower().replace(' ', '-')}" for s in r.get("settlements") or []
                         if s.get("name") != "auto"} for rid, r in regions.items()}
    for nid, npc in (world.get("npcs") or {}).items():
        if "site" in npc and npc["site"] not in settlements.get(npc.get("region"), set()):
            out.append(f"npc {nid}: site {npc['site']!r} is not a settlement in region {npc.get('region')!r}")
    if places is None:
        return
    map_cfg = (content.config or {}).get("map") or {}
    width, height = map_cfg.get("width"), map_cfg.get("height")
    centres = {rid: r["centre"] for rid, r in regions.items() if "centre" in r}
    for rid, region in regions.items():
        centre = region.get("centre")
        if centre is None:
            out.append(f"region {rid}: needs a centre, the seat zone where people are placed when it has no settlement")
        elif not (isinstance(centre, list) and len(centre) == 2 and all(_int(v) for v in centre)):
            out.append(f"region {rid}: centre needs [x, y]")
        elif _int(width) and _int(height):
            x, y = centre
            if not (0 <= x < width and 0 <= y < height):
                out.append(f"region {rid}: centre {centre} is off the {width} by {height} map")
            else:
                owner = min((r for r, c in centres.items() if isinstance(c, list) and len(c) == 2 and all(_int(v) for v in c)),
                            key=lambda r: ((x - centres[r][0]) ** 2 + (y - centres[r][1]) ** 2, r))
                if owner != rid:
                    out.append(f"region {rid}: its seat zone z{x}-{y} belongs to region {owner}, not to it")
