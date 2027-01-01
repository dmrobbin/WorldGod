"""Saving and loading a world to a file under the project's saves folder.

A save holds the whole world, history included, so a loaded world carries on exactly as the saved one would have.
It also records a format version and a fingerprint of the code and content that made it. A save from a different
build still loads, but the result says so, because the same cycles may no longer give the same age.

An older format loads too, through a chain of migrations (MIGRATIONS below). A pickled world carries its own Content and
settings, so a migration does not rebind them to the current content (that would change the rules of an old save): it adds
only the new sections the new code needs, and only from the content it is given.

Saves are pickled. Only load files this machine wrote: a pickle from anyone else can run code.
"""
from __future__ import annotations

import copy
import hashlib
import pickle
import re
import zlib
from dataclasses import dataclass
from pathlib import Path

from .model import World

ROOT = Path(__file__).resolve().parents[2]
SAVES_DIR = ROOT / "saves"
FORMAT_VERSION = 26   # 26: the Depths' B and A floors (the carried config `depths` takes the B and A floors and the B and A rows of every table under it; a monster past the C warden goes on to B, one that emerged stays out); 25: the late parts (T55: the carried content gets the tier-3 improvements, the elemental aura chains, the general tier-3 parts and the specials of the 13 stages that had none, a second core on the elemental line and a second body segment ("Coils") on the serpent line; held parts are unchanged); 24: the bird and serpent lines (T54: the Chimera moves from the evil chicken line to the new manticore line, the Gorgon and the Medusa join the evil chicken line, and the carried content gets the two lines, their skills, abilities, actions and parts, the Abomination's category, the wild entries and the labyrinth themes; a Chimera player or pack monster is moved to the manticore line); 23: first steps for non-fighters (T50: the carried content gets config `first_steps`, which a labourer's and a faith noble's first goal reads, and the start line of the Help no longer names the guild hall); 22: the rank spread (T48b: the world has `rank_built`, the beat each rank of dungeon was last made, read from the dungeons it holds; the carried content gets config `dungeons.rank_weights` and `rank_every_days`, and the dungeon god's income and power are raised to the current world file's again); 21: the dungeon supply (T48: the carried content gets config `dungeons.builds_per_tick` and a `max_open` that does not hold it back, and the dungeon god's income and power are raised to the current world file's, the power added counted as minted); 20: the worker pipeline (T47: the carried content gets config `work` and `make`, the `gather` effect of the four gathering actions and the workbench action); 19: workers and nobles as companions (T46: the carried content gets config `companions.castes` and `new_game.start_castes`); 18: leadership (T45: the carried content gets config `party` (the base and largest party size, the guild's group size) and `dungeons.party_scaling`, and the Help texts of the dungeon and the party; `dungeons.max_party` is no longer read); 17: the goddess's trial (T42: the carried content gets the two hosts, their skills, abilities, actions and parts, config trials and the divine scale, and the Holy Champion quest with its trial goal; a Holy Champion quest already taken gets the goal); 16: the Holy Champion quest (T39: the carried content gets the Sacred Rite action and any System quest of the current content it lacks; a quest may carry `bound`, read as None from an older save); 15: System quests (T38: the carried content gets config quests max_active, the System quest actions and the System quests of the current content; a quest has a `source` and `seen`, read as class defaults from an older save); 14: the guild board's quests (T37: the world has an empty `adv_quests` store, and the carried content gets config quests and the quest list); 13: the class trees (G14: the carried content gets the new classes, skills, spells, abilities, actions and monster lines, and every person is moved to them; docs/CLASS_TREES_G14.md section 7); 12: the Proving Halls (the carried content gets config halls, the B and A labyrinth themes and the Halls' door as a kind of place; every person has a `halls` record, empty unless an adventurer went in); 11: the Depths and Evolve (the carried content gets config depths, the labyrinth themes and the player-monster section; every person has a `depths` record, empty unless a monster began below); 10: the shop (the carried content gets the shop's numbers and its actions, so a counter can sell and take orders); 9: gear families and types (the carried content gets gear.yaml and its types, so a recipe for a family can be made); 8: frost is ice (every id and word of the element, in the world and in the content it carries); 7: the weekly clock and CPU commitments (the larder, the hunger record, the once-a-window caps); 6: wild creatures are named for the monster line stages they are (wild.yaml ids and labels; the great worm is gone); 5: the character's kept log and where they last saw each person (story, seen); 4: the wild record (how far each wild line has grown); 2: the location model (sites, places, features, graves, the new fields on people); 3: what a character knows (known zones, bestiary, news heard)
OLDEST_FORMAT = 1

# Config sections a format 2 world reads. A migration copies one into an old world's settings only if the content it was
# given has it and the world does not. A world with no `calendar` section still works: schedule.calendar_config has defaults.
NEW_CONFIG_SECTIONS = ("calendar", "location")


MAGIC = b"WGZ1"   # a compressed save starts with this, then a zlib stream of the pickle; an older save is the bare pickle (it starts with 0x80)
COMPRESS_LEVEL = 6


@dataclass
class Loaded:
    world: World
    same_build: bool  # False if the save was made by different code or content
    migrated_from: int = FORMAT_VERSION  # the format the file was in; below FORMAT_VERSION means it was migrated


def build_fingerprint(root: Path = ROOT) -> str:
    """A hash of the source and the content. Two saves with the same fingerprint came from the same build."""
    digest = hashlib.sha256()
    for path in sorted([*(root / "src" / "worldgod").glob("*.py"), *(root / "content").glob("*.yaml")]):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:20]


def save_path(name: str) -> Path:
    if not name or any(ch in name for ch in '\\/:*?"<>|') or name.startswith("."):
        raise ValueError(f"not a usable save name: {name!r}")
    return SAVES_DIR / f"{name}.save"


def lean(world: World) -> World:
    """A copy of the world to save when the logs the simulation never reads again are not worth their size: the same trim retention.py gives a
    fast-forward (it never changes what the simulation does next), and each kept decision keeps only the choice it made, not every option it
    weighed (the goddess check reads who chose what, never the others). The copy shares everything else with the world, so the world itself is
    not touched. After one in-game day the logs were 200 of a world's 276 MB."""
    from . import retention
    import dataclasses
    copy_ = copy.copy(world)
    for name in ("ledger", "events", "decisions", "snapshots", "balance_log", "xp_log", "relation_log"):
        setattr(copy_, name, list(getattr(world, name)))  # retention trims these lists in place: give it ones of its own
    retention.trim(copy_)
    copy_.decisions = [dataclasses.replace(d, candidates=[d.chosen] if d.chosen is not None else []) for d in copy_.decisions]
    return copy_


def save(world: World, name: str, *, trim: bool = False, compress: bool = False) -> Path:
    """Write the world to saves/<name>.save, replacing any save with that name. `trim` drops the logs nothing reads again (lean); `compress` writes a
    zlib stream behind a short marker. Both are for the slots a player sees; a save written without them is the whole world, byte for byte."""
    path = save_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    target = lean(world) if trim else world
    payload = {"format": FORMAT_VERSION, "build": build_fingerprint(), "world": target}
    seats = target.settings.pop("seats", None) if not trim else None  # seats hold a queue and a lock, which can't be saved; the session puts them back
    if trim:  # (the world's settings and its content's config are one dict, and the seats are in it: the copy gets its own of both, without them)
        target.settings = {k: v for k, v in world.settings.items() if k != "seats"}
        target.content = copy.copy(world.content)
        target.content.config = target.settings
    index, target.place_index = target.place_index, None  # derived from positions and rebuilt on demand, so never saved
    by_site, target.site_index = target.site_index, None
    held_gear, target.gear_index = target.gear_index, None
    try:
        data = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
    finally:
        target.place_index = index
        target.site_index = by_site
        target.gear_index = held_gear
        if seats is not None:
            target.settings["seats"] = seats
    if compress:
        data = MAGIC + zlib.compress(data, COMPRESS_LEVEL)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)  # written to a temporary file first, so a crash never leaves a half-written save
    return path


# --- migrations -------------------------------------------------------------------------------------------------
# MIGRATIONS[n] is the list of steps that bring a world from format n to n + 1, run in order. A step is
# step(world, content) -> None, where content is the current content or None. Later tasks add steps to the end of a list.

MIGRATIONS: dict[int, list] = {1: [], 2: [], 3: [], 4: [], 5: [], 6: [], 7: [], 8: [], 9: [], 10: [], 11: [], 12: [], 13: [], 14: [], 15: [], 16: [], 17: [], 18: [], 19: [], 20: [], 21: [], 22: [], 23: [], 24: [], 25: []}


def _step(from_format: int):
    def register(fn):
        MIGRATIONS[from_format].append(fn)
        return fn
    return register


@_step(1)
def _add_containers(world: World, content) -> None:
    """A format 1 world has no sites, places, features or graves, and no counter for character ids."""
    for name in ("sites", "places", "features", "graves"):
        if not isinstance(world.__dict__.get(name), dict):
            setattr(world, name, {})
    world.place_index = None
    if "next_character" not in world.__dict__:
        world.next_character = 0


@_step(1)
def _adopt_new_sections(world: World, content) -> None:
    """Give the carried content the new sections, from the current content, without touching anything it already has."""
    if content is None:
        return
    for key in NEW_CONFIG_SECTIONS:
        if key not in world.settings and key in content.config:
            world.settings[key] = copy.deepcopy(content.config[key])
    places = getattr(content, "places", None)
    if places and not getattr(world.content, "places", None):
        world.content.places = copy.deepcopy(places)


@_step(1)
def _build_features(world: World, content) -> None:
    """Name the land. The features come from the zones and the seed, so a migrated world gets the same ones as a fresh build
    of its seed. Settlement names in the save are not touched. Nothing is built if the carried content has no places.yaml."""
    from . import features
    if not world.features:
        world.features = features.build_features(world, world.content)


@_step(1)
def _build_places(world: World, content) -> None:
    """Build the sites and places from the seed, and give everyone a home and a workplace. The same seed gives the same places
    as a fresh build. Nothing is built if the carried content has no places.yaml."""
    from .placebuild import build_places
    if not world.sites:
        build_places(world, world.content)


@_step(1)
def _graves_from_dead(world: World, content) -> None:
    """A dead player character in an old save gets a grave record, from what the file still holds. The gear it dropped was not
    recorded in format 1, so the list is empty; the position and cause are whatever the dead person kept."""
    for pid in sorted(world.dead):
        person = world.dead[pid]
        if getattr(person, "controlled_by", "") and pid not in world.graves:
            world.graves[pid] = {"player": person.controlled_by, "name": person.name,
                                 "cycle": world.death_cycle.get(pid, world.cycle), "region": person.region,
                                 "zone": person.zone, "site": person.site, "place": person.place,
                                 "cause": person.cause_of_harm, "cls": person.cls, "level": person.level,
                                 "wealth": person.wealth, "inventory": dict(person.inventory), "gear": []}


@_step(2)
def _what_they_know(world: World, content) -> None:
    """A format 2 character knew the whole of their home region (the map had no other fog), so they keep that picture: their known zones are
    their region's, and they start with an empty bestiary and no news heard."""
    for person in world.npcs.values():
        if getattr(person, "controlled_by", ""):
            if not person.home_region:
                person.home_region = person.region
            if person.known_zones is None:
                person.known_zones = sorted(z.id for z in world.zones.values() if z.region == person.region)
            if person.bestiary is None:
                person.bestiary = {}
            if person.news_heard is None:
                person.news_heard = []


@_step(3)
def _wild_record(world: World, content) -> None:
    """A format 3 world has no record of how far each wild line has grown: it starts empty, as in a new world."""
    if not hasattr(world, "wild_record"):
        world.wild_record = {}


@_step(4)
def _kept_story(world: World, content) -> None:
    """A format 4 character has no kept log and no record of where they saw people: both start empty, as for a new character."""
    for person in world.npcs.values():
        if getattr(person, "controlled_by", ""):
            if getattr(person, "story", None) is None:
                person.story = []
            if getattr(person, "seen", None) is None:
                person.seen = {}


WILD_RENAMED = {"wandering_spirit": "spirit", "feral_slime": "red_slime", "giant_mantis": "lurker", "feral_cockatrice": "cockatrice", "bog_warden": "skeleton_lord",
                "great_worm": None}  # wild.yaml ids before format 6: the entry that is now each (None: retired)


def _rep_renamed(rep: dict, content) -> None:
    """A hunt's representative kept by an older build, and its group, named for the entries there are now: the new id, the line and stage that entry names,
    its label, rating and the configured pace (an older record had a `scale`, which meant a creature stood down; it is gone)."""
    for member in [rep, *(rep.get("adds") or [])]:
        kind = member.get("kind")
        kind = WILD_RENAMED[kind] or "storm_elemental" if kind in WILD_RENAMED else kind  # a retired great worm was the far band's strongest: its nearest is the storm elemental
        member["kind"] = kind
        member.pop("scale", None)
        if content is not None and kind in (content.wild or {}):
            spec = content.wild[kind]
            member["line"], member["stage"] = spec["line"], spec["stage"]
            member["label"], member["rating"] = spec["label"], spec["rating"]
            if not member.get("name") or member["name"] in ("Wandering spirit", "Feral slime", "Giant mantis", "Feral cockatrice", "Bog warden", "Great worm"):
                member["name"] = spec["label"]
            member["pace"] = content.config["wild"]["hunt"]["pace"]


@_step(5)
def _wild_by_stage(world: World, content) -> None:
    """A format 5 world names its wild creatures for the old kinds: they take the new ids (a feral slime is a red slime, a wandering spirit a spirit ...), the
    record of each line moves to the new id (the stronger of two when both exist), the great worm is no more (its creatures are gone, its record dropped),
    and a hunt in the middle of a search or an offer to an elder keeps a representative that now means the same thing in the new terms."""
    for npc in list(world.npcs.values()):
        kind = getattr(npc, "wild_kind", "")
        if kind in WILD_RENAMED:
            new = WILD_RENAMED[kind]
            if new is None:
                del world.npcs[npc.id]
                continue
            npc.wild_kind = new
            if content is not None and new in (content.wild or {}):
                npc.name = content.wild[new]["label"]
        for held in (getattr(npc, "shift", None), *(getattr(npc, "offers", None) or [])):
            if isinstance(held, dict) and isinstance(held.get("rep"), dict):
                _rep_renamed(held["rep"], content)
    for region_id, record in list((getattr(world, "wild_record", None) or {}).items()):
        for old, new in WILD_RENAMED.items():
            entry = record.pop(old, None)
            if entry is None or new is None:
                continue
            kept = record.get(new)
            if kept is None or entry.get("strength", 0.0) > kept.get("strength", 0.0):
                record[new] = entry


# --- format 14: the guild board's quests (T37) ------------------------------------------------------------------------------------------------------------

@_step(13)
def _adopt_quests(world: World, content) -> None:
    """The quest system (quests.py): a world from before has no quests taken, so it gets the empty store, and the carried content gets config quests and the list of quests from the
    current content where it has none of its own. A world with no current content keeps to what it has (the board then posts nothing)."""
    if not isinstance(world.__dict__.get("adv_quests"), dict):
        world.adv_quests = {}
    if content is None:
        return
    mine = world.content
    config = getattr(content, "config", None) or {}
    if isinstance(config.get("quests"), dict) and isinstance(getattr(mine, "config", None), dict):
        mine.config.setdefault("quests", {})
        _fill_missing(mine.config["quests"], config["quests"])
    if getattr(content, "quests", None) and not getattr(mine, "quests", None):
        mine.quests = copy.deepcopy(content.quests)
    for aid in ("quest_board", "quest_accept", "quest_abandon", "quest_turn_in"):
        if aid in getattr(content, "actions", {}) and aid not in mine.actions:
            mine.actions[aid] = copy.deepcopy(content.actions[aid])


# --- format 15: System quests (T38) -------------------------------------------------------------------------------------------------------------------------

@_step(14)
def _adopt_system_quests(world: World, content) -> None:
    """System quests (quests.py): a quest taken before is a guild quest (`source` and `seen` read as the class's defaults), so nothing in the world changes. The carried content gets config quests
    `max_active`, the System quest actions and, where it has none of its own, the System quests of the current content. A world with no current content keeps to what it has (the System gives nothing)."""
    if content is None:
        return
    mine = world.content
    config = getattr(content, "config", None) or {}
    if isinstance(config.get("quests"), dict) and isinstance(getattr(mine, "config", None), dict):
        mine.config.setdefault("quests", {})
        _fill_missing(mine.config["quests"], config["quests"])
    if getattr(content, "system_quests", None) and not getattr(mine, "system_quests", None):
        mine.system_quests = copy.deepcopy(content.system_quests)
    for aid in ("system_quest_accept", "system_quest_decline", "system_quest_abandon", "system_quest_seen"):
        if aid in getattr(content, "actions", {}) and aid not in mine.actions:
            mine.actions[aid] = copy.deepcopy(content.actions[aid])


# --- format 16: the Holy Champion quest (T39) ---------------------------------------------------------------------------------------------------------------------

@_step(15)
def _adopt_holy_champion(world: World, content) -> None:
    """The Sacred Rite (quests.py): the carried content gets the action and every System quest of the current content it does not have yet (by id; its own are not touched). A quest taken before is
    not bound to anything (`bound` reads as None). A world with no current content keeps to what it has."""
    if content is None:
        return
    mine = world.content
    if "sacred_rite" in getattr(content, "actions", {}) and "sacred_rite" not in mine.actions:
        mine.actions["sacred_rite"] = copy.deepcopy(content.actions["sacred_rite"])
    if getattr(content, "system_quests", None):
        if getattr(mine, "system_quests", None) is None:
            mine.system_quests = {}
        for qid, spec in content.system_quests.items():
            mine.system_quests.setdefault(qid, copy.deepcopy(spec))


# --- format 17: the goddess's trial (T42) ---------------------------------------------------------------------------------------------------------------------

@_step(16)
def _adopt_trials(world: World, content) -> None:
    """A goddess's trial (trials.py): the carried content gets the two hosts (monster lines `trial_only`) with their skills, the abilities, actions and exclusive parts they use, config `trials`
    and the divine category as it is now, and the Holy Champion quest as it is now (its text and its trial goal). A Holy Champion quest already taken, and not yet done, gets the trial goal
    (bound to its goddess); one whose rite was done is not touched (the rite finishes a quest that had no trial). A world with no current content keeps to what it has."""
    if content is None:
        return
    mine = world.content
    cfg = getattr(content, "config", None) or {}
    if isinstance(cfg.get("trials"), dict) and isinstance(getattr(mine, "config", None), dict):
        mine.config.setdefault("trials", {})
        _fill_missing(mine.config["trials"], cfg["trials"])
    divine = ((cfg.get("monsters") or {}).get("categories") or {}).get("divine")
    if divine and isinstance((((getattr(mine, "config", None) or {}).get("monsters") or {}).get("categories") or {}).get("divine"), dict):
        mine.config["monsters"]["categories"]["divine"].update(copy.deepcopy(divine))
    hosts = {lid: line for lid, line in (getattr(content, "monsters", None) or {}).items() if line.get("trial_only")}
    if hosts and isinstance(getattr(mine, "monsters", None), dict):
        from .monsters import merge_into_skills
        for lid, line in hosts.items():
            mine.monsters.setdefault(lid, copy.deepcopy(line))
        merge_into_skills({lid: mine.monsters[lid] for lid in hosts}, mine.skills)
        used = {sk["ability"] for line in hosts.values() for st in line["stages"] for sk in st["skills"] if sk.get("ability")}
        for aid in used:
            if aid in content.abilities and aid not in mine.abilities:
                mine.abilities[aid] = copy.deepcopy(content.abilities[aid])
        for aid in {sk["action"] for line in hosts.values() for st in line["stages"] for sk in st["skills"] if sk.get("action")}:
            if aid in content.actions and aid not in mine.actions:
                mine.actions[aid] = copy.deepcopy(content.actions[aid])
        for mid, spec in (getattr(content, "mutations", None) or {}).items():
            if spec.get("pool") == "exclusive" and str(spec.get("exclusive", "")).partition("/")[0] in hosts and mid not in mine.mutations:
                mine.mutations[mid] = copy.deepcopy(spec)
    new = (getattr(content, "system_quests", None) or {}).get("holy_champion")
    if new is not None and getattr(mine, "system_quests", None) is not None:
        mine.system_quests["holy_champion"] = copy.deepcopy(new)
    for quest in (getattr(world, "adv_quests", None) or {}).values():
        if quest.template == "holy_champion" and quest.status in ("offered", "active") and not any(g["kind"] == "trial" for g in quest.goals):
            quest.goals.append({"kind": "trial", "params": {"goddess": (quest.bound or {}).get("goddess", "")}, "need": 1, "have": 0})


# --- format 18: leadership (T45) ---------------------------------------------------------------------------------------------------------------------

@_step(17)
def _adopt_leadership(world: World, content) -> None:
    """Leadership (leadership.py, party.py): a party's limit is `party.base_size` plus its leader's leadership, and foes scale above `dungeons.party_scaling.reference_size`. The carried content
    gets config `party` and `dungeons.party_scaling` as they are now (a key it already has is left alone) and the Help texts of the dungeon and the party, which quote the sizes. A world with
    no current content gets a party limit of 4 (up to 10) and a guild group of 6, as before, and no scaling."""
    mine = world.content
    cfg = getattr(mine, "config", None)
    if not isinstance(cfg, dict):
        return
    want = (getattr(content, "config", None) or {}) if content is not None else {"party": {"base_size": 4, "max_size": 10, "cpu_follows_limit": False, "cpu_group_size": 6}}
    if isinstance(want.get("party"), dict):
        cfg.setdefault("party", {})
        _fill_missing(cfg["party"], want["party"])
    scaling = (want.get("dungeons") or {}).get("party_scaling")
    if isinstance(scaling, dict) and isinstance(cfg.get("dungeons"), dict):
        cfg["dungeons"].setdefault("party_scaling", {})
        _fill_missing(cfg["dungeons"]["party_scaling"], scaling)
    new = {t.get("id"): t for t in ((getattr(content, "help", None) or {}).get("terms") or [])}
    for term in ((getattr(mine, "help", None) or {}).get("terms") or []):
        if term.get("id") in ("dungeon", "party") and term["id"] in new:
            term["text"] = new[term["id"]]["text"]


# --- format 19: workers and nobles as companions (T46) -----------------------------------------------------------------------------------------------------------

@_step(18)
def _adopt_castes(world: World, content) -> None:
    """Who can be asked along and who can begin (party.py, creation.py): the carried content gets config `companions.castes` and `new_game.start_castes` as they are now (a world with no
    current content keeps the combat caste for both, as the game was before)."""
    cfg = getattr(world.content, "config", None)
    if not isinstance(cfg, dict):
        return
    now = (getattr(content, "config", None) or {}) if content is not None else {}
    for block, key, fallback in (("companions", "castes", ["combat"]), ("new_game", "start_castes", ["combat"])):
        want = (now.get(block) or {}).get(key, fallback)
        if isinstance(cfg.get(block), dict):
            cfg[block].setdefault(key, list(want))
    new = {t.get("id"): t for t in ((getattr(content, "help", None) or {}).get("terms") or [])}
    for term in ((getattr(world.content, "help", None) or {}).get("terms") or []):
        if term.get("id") == "party" and "party" in new:
            term["text"] = new["party"]["text"]
    mine_ask = ((getattr(world.content, "actions", None) or {}).get("ask_along"))
    now_ask = ((getattr(content, "actions", None) or {}).get("ask_along")) if content is not None else None
    if isinstance(mine_ask, dict) and isinstance(now_ask, dict) and now_ask.get("help"):
        mine_ask["help"] = now_ask["help"]


# --- format 20: the worker pipeline (T47) ---------------------------------------------------------------------------------------------------------------------------

@_step(19)
def _adopt_workers(world: World, content) -> None:
    """A player's gathering and making (gathering.py, making.py): the carried content gets config `work` and `make`, the `gather` effect of the four
    gathering actions and the workbench action, as the current content has them. With no current content the amounts are the shipped ones."""
    mine = world.content
    cfg = getattr(mine, "config", None)
    if not isinstance(cfg, dict):
        return
    now = (getattr(content, "config", None) or {}) if content is not None else {}
    for block in ("work", "make"):   # `work`, not `gathering`: world.settings is the config, and party.py keeps its live `gathering` (who is still walking) there
        if isinstance(now.get(block), dict):
            cfg.setdefault(block, {})
            _fill_missing(cfg[block], now[block])
    theirs = getattr(content, "actions", None) or {}
    actions = getattr(mine, "actions", None)
    if isinstance(actions, dict):
        for key in ("farm_fields", "mine_ore", "hunt_game", "fish_river"):
            gather = ((theirs.get(key) or {}).get("effects") or {}).get("gather")
            if gather and key in actions and "gather" not in (actions[key].get("effects") or {}):
                actions[key].setdefault("effects", {})["gather"] = copy.deepcopy(gather)
        if "workbench" in theirs and "workbench" not in actions:
            actions["workbench"] = copy.deepcopy(theirs["workbench"])


# --- format 21: the dungeon supply (T48) ----------------------------------------------------------------------------------------------------------------------------

@_step(20)
def _adopt_dungeon_supply(world: World, content) -> None:
    """The dungeon god makes `dungeons.builds_per_tick` dungeons on each strategic tick and can afford them: the carried content gets the key and a `max_open` at least the current one,
    and the god's income and power are raised to the current world file's (never lowered). The power added is counted as minted, so the ledger still balances."""
    cfg = (getattr(world.content, "config", None) or {}).get("dungeons")
    now = ((getattr(content, "config", None) or {}).get("dungeons") or {}) if content is not None else {}
    if isinstance(cfg, dict):
        if "builds_per_tick" in now:
            cfg.setdefault("builds_per_tick", now["builds_per_tick"])
        if isinstance(now.get("max_open"), int) and isinstance(cfg.get("max_open"), int):
            cfg["max_open"] = max(cfg["max_open"], now["max_open"])
    theirs = (((getattr(content, "world", None) or {}).get("gods")) or {}) if content is not None else {}
    for gid, god in world.gods.items():
        spec = theirs.get(gid) or {}
        if isinstance(spec.get("income"), (int, float)) and spec["income"] > god.income:
            god.income = float(spec["income"])
        if isinstance(spec.get("power"), (int, float)) and spec["power"] > god.power:
            world.power_minted += float(spec["power"]) - god.power
            god.power = float(spec["power"])


# --- format 22: the rank spread (T48b) ------------------------------------------------------------------------------------------------------------------------------

@_step(21)
def _adopt_rank_spread(world: World, content) -> None:
    """The dungeon god draws each dungeon's rank from `dungeons.rank_weights` and builds every rank at least once in `rank_every_days`: the carried content gets those keys, the world gets
    `rank_built` (the latest beat a dungeon of each rank was made, read from the dungeons it holds; a rank never seen counts from now, so a loaded world does not get a burst), and the god's
    income and power are raised to the current world file's (never lowered; the power added is counted as minted)."""
    cfg = (getattr(world.content, "config", None) or {}).get("dungeons")
    now = ((getattr(content, "config", None) or {}).get("dungeons") or {}) if content is not None else {}
    if isinstance(cfg, dict):
        for key in ("rank_weights", "rank_every_days"):
            if key in now:
                cfg.setdefault(key, copy.deepcopy(now[key]))
    built = dict(getattr(world, "rank_built", None) or {})
    for dungeon in getattr(world, "dungeons", {}).values():
        if getattr(dungeon, "rank", "") and not getattr(dungeon, "permanent", False):
            built[dungeon.rank] = max(built.get(dungeon.rank, 0), int(getattr(dungeon, "created", 0)))
    world.rank_built = built
    _adopt_dungeon_supply(world, content)


# --- format 23: first steps for non-fighters (T50) ---------------------------------------------------------------------------------------------------------------------

@_step(22)
def _adopt_first_steps(world: World, content) -> None:
    """A labourer's first goal is their trade's and a faith noble's is to pray (journal.py): the carried content gets config `first_steps` as the current content has it. Without current content a
    world with none simply gives them the guild's first goal, as before."""
    cfg = getattr(getattr(world, "content", None), "config", None)
    now = (getattr(content, "config", None) or {}) if content is not None else {}
    if isinstance(cfg, dict) and isinstance(now.get("first_steps"), dict):
        cfg.setdefault("first_steps", copy.deepcopy(now["first_steps"]))
    new = {r.get("id"): r for r in (((getattr(content, "help", None) or {}).get("first_hour")) or [])}   # the line said at the start no longer names the guild hall (the banner names the first stop)
    for row in (((getattr(getattr(world, "content", None), "help", None) or {}).get("first_hour")) or []):
        if row.get("id") == "begin" and "fine first stop" in row.get("text", "") and "begin" in new:
            row["text"] = new["begin"]["text"]


# --- format 24: the bird and serpent lines (T54) ------------------------------------------------------------------------------------------------------------------------

@_step(23)
def _adopt_bird_serpent(world: World, content) -> None:
    """The Chimera is a stage of the new manticore line (docs/BIRD_SERPENT_DRAFT.md): every person on the evil chicken line's Chimera stage, and every room that holds one, moves to it. The carried content
    takes the evil chicken and manticore lines as they are now, the skills, abilities and actions they use (the Basilisk's Stoning Gaze is a single-target petrify now), the parts of their two families,
    the abomination category and the midlimbs label, the Manticore and Gorgon wild entries, the cockatrice roost's Chimera boss and the labyrinth themes that hold the new lines' monsters. A world
    with no current content keeps to what it has (it has no Chimera line to move to)."""
    mine = getattr(world, "content", None)
    if content is None or mine is None or not isinstance(getattr(mine, "monsters", None), dict) or not isinstance(getattr(content, "monsters", None), dict):
        return
    from .monsters import merge_into_skills
    lines = {lid: copy.deepcopy(content.monsters[lid]) for lid in ("evil_chicken", "manticore") if lid in content.monsters}
    for lid, line in lines.items():
        mine.monsters[lid] = line
    merge_into_skills(lines, mine.skills)
    for table in ("abilities", "actions"):
        have, now = getattr(mine, table, None), getattr(content, table, None)
        if isinstance(have, dict) and isinstance(now, dict):
            for line in lines.values():
                for stage in line["stages"]:
                    for sk in stage["skills"]:
                        key = sk.get("ability" if table == "abilities" else "action")
                        if key and key in now:
                            have[key] = copy.deepcopy(now[key])
    if isinstance(getattr(mine, "mutations", None), dict) and isinstance(getattr(content, "mutations", None), dict):
        fams = {line.get("family") for line in lines.values()} | {"serpent", "abomination"}
        for mid, spec in content.mutations.items():
            if spec.get("family") in fams or spec.get("category") == "abomination" or str(spec.get("exclusive", "")).partition("/")[0] in lines:
                mine.mutations[mid] = copy.deepcopy(spec)
    cfg, now = getattr(mine, "config", None), (getattr(content, "config", None) or {})
    mcats = ((now.get("monsters") or {}).get("categories") or {})
    if isinstance(cfg, dict) and isinstance(cfg.get("monsters"), dict):
        if "abomination" in mcats:
            cfg["monsters"].setdefault("categories", {})["abomination"] = copy.deepcopy(mcats["abomination"])
        labels = (now.get("monsters") or {}).get("slot_labels") or {}
        for slot in ("midlimbs", "forelimbs_2", "hindlimbs_2"):   # the Abomination's midlimbs; the Medusa's second pairs of fore and hind limbs, named Arms and Legs (T54b)
            if slot in labels:
                cfg["monsters"].setdefault("slot_labels", {}).setdefault(slot, labels[slot])
    wild = getattr(mine, "wild", None)
    if isinstance(wild, dict) and isinstance(getattr(content, "wild", None), dict):
        for key in ("manticore", "gorgon"):
            if key in content.wild:
                wild.setdefault(key, copy.deepcopy(content.wild[key]))
    data, new = getattr(mine, "dungeons", None), (getattr(content, "dungeons", None) or {})
    if isinstance(data, dict):
        if isinstance(data.get("themes"), dict) and "cockatrice_roost" in (new.get("themes") or {}):
            data["themes"]["cockatrice_roost"] = copy.deepcopy(new["themes"]["cockatrice_roost"])
        if isinstance(data.get("labyrinth_themes"), dict):
            for tid in ("manticore_den", "gorgon_hold", "the_hatchery", "halls_b_aviary"):
                if tid in (new.get("labyrinth_themes") or {}):
                    data["labyrinth_themes"][tid] = copy.deepcopy(new["labyrinth_themes"][tid])
    for person in list(world.npcs.values()) + list(world.dead.values()) + list(world.scattered.values()):
        if getattr(person, "monster_line", "") == "evil_chicken" and getattr(person, "stage", "") == "chimera":
            person.monster_line = "manticore"
    for dungeon in (getattr(world, "dungeons", None) or {}).values():
        for room in getattr(dungeon, "rooms", ()):
            for foe in (room, *getattr(room, "adds", ())):
                if getattr(foe, "line", "") == "evil_chicken" and getattr(foe, "stage", "") == "chimera":
                    foe.line = "manticore"


# --- format 25: the late parts (T55) ----------------------------------------------------------------------------------------------------------------------------------

@_step(24)
def _adopt_late_parts(world: World, content) -> None:
    """Every B and A stage can fill its body (docs/LATE_PARTS_DRAFT.md): the carried content takes every part of the current content it lacks (the tier-3 improvements, the elemental aura chains, the
    general tier-3 parts and the new specials), the body slots of the elemental line (a second core) and the serpent line (a second body segment) and the label of the serpent's. What a creature
    already holds is unchanged (part ids do not move). A world with no current content keeps to what it has."""
    mine = getattr(world, "content", None)
    if content is None or mine is None:
        return
    if isinstance(getattr(mine, "mutations", None), dict) and isinstance(getattr(content, "mutations", None), dict):
        for mid, spec in content.mutations.items():
            mine.mutations.setdefault(mid, copy.deepcopy(spec))
    if isinstance(getattr(mine, "monsters", None), dict) and isinstance(getattr(content, "monsters", None), dict):
        for lid in ("elemental_line", "serpent_line"):
            if lid in mine.monsters and lid in content.monsters and content.monsters[lid].get("slots"):
                mine.monsters[lid]["slots"] = list(content.monsters[lid]["slots"])
    cfg = getattr(mine, "config", None)
    labels = (((getattr(content, "config", None) or {}).get("monsters") or {}).get("slot_labels")) or {}
    if isinstance(cfg, dict) and isinstance(cfg.get("monsters"), dict) and "body_2" in labels:
        cfg["monsters"].setdefault("slot_labels", {}).setdefault("body_2", labels["body_2"])


# --- format 26: the Depths' B and A floors ----------------------------------------------------------------------------------------------------------------------------

RANKS = ("F", "E", "D", "C", "B", "A")


def _fill_ranks(mine: dict, theirs: dict) -> None:
    """Give every table of `mine` that is keyed by rank (all its keys are ranks) the ranks of the same table in `theirs` it lacks, in `theirs`'s order (so B and A come after C);
    walk on into the other tables. A rank already there is not touched."""
    for key, value in theirs.items():
        if key not in mine or not isinstance(value, dict) or not isinstance(mine[key], dict):
            continue
        if value and mine[key] and all(k in RANKS for k in value) and all(k in RANKS for k in mine[key]):
            for rank, entry in value.items():
                mine[key].setdefault(rank, copy.deepcopy(entry))
        else:
            _fill_ranks(mine[key], value)


@_step(25)
def _adopt_depths_b_a(world: World, content) -> None:
    """The Depths climb past C (docs/LABYRINTHS.md, 2026-12-31): the carried config `depths` takes the B and A floors and the B and A rows of every table under it (bio-mass,
    Explore's odds and tables, the floor texts), from the current content. A monster below goes on from where it is: past the C warden the B floor opens; one that has
    already emerged stays on the surface. A world with no current content keeps its four floors."""
    mine = getattr(world, "content", None)
    if content is None or mine is None:
        return
    theirs_cfg = getattr(content, "config", None) or {}
    mine_cfg = getattr(mine, "config", None)
    if not isinstance(mine_cfg, dict) or not isinstance(theirs_cfg.get("depths"), dict) or not isinstance(mine_cfg.get("depths"), dict):
        return
    _fill_ranks({"depths": mine_cfg["depths"]}, {"depths": theirs_cfg["depths"]})


def migrate(world: World, from_format: int, content=None) -> World:
    """Bring a world read from format `from_format` up to FORMAT_VERSION, in place. Returns it."""
    for n in range(from_format, FORMAT_VERSION):
        for step in MIGRATIONS.get(n, []):
            step(world, content)
    return world


def load(name: str, content=None) -> Loaded:
    """Read a save. An older format is migrated. `content` is the current content, if the caller has it: a migration
    uses it to add the sections a new format needs. Without it the world still loads and runs, on its own saved rules."""
    path = save_path(name)
    if not path.exists():
        raise FileNotFoundError(f"no save called {name!r}")
    blob = path.read_bytes()
    try:
        if blob.startswith(MAGIC):
            blob = zlib.decompress(blob[len(MAGIC):])
        payload = pickle.loads(blob)
    except (zlib.error, pickle.UnpicklingError, EOFError, AttributeError, ImportError, IndexError, ValueError, TypeError) as error:
        raise ValueError(f"save {name!r} cannot be read ({type(error).__name__}): it may be damaged, or written by a different version") from error
    if not isinstance(payload, dict):
        raise ValueError(f"save {name!r} is not a save file")
    found = payload.get("format")
    if not isinstance(found, int) or not OLDEST_FORMAT <= found <= FORMAT_VERSION:
        raise ValueError(f"save {name!r} is format {found}, this build reads {OLDEST_FORMAT} to {FORMAT_VERSION}")
    world = payload["world"]
    if found < FORMAT_VERSION:
        migrate(world, found, content)
    if content is not None and getattr(world, "g14_pending", False):   # a format 13 step that had no content to take the trees from tries again now
        from .g14_save import adopt
        adopt(world, content)
    if content is not None:
        from .gear import adopt_names, adopt_relics   # a world saved before the armour and accessory names takes them (E7); one that has them is not touched
        adopt_names(world, content)
        adopt_relics(world, content)   # and the blessed weapons, the same way
        from .sacred import adopt as adopt_sacred
        adopt_sacred(world, content)   # and the Sacred Armsman, the class the Holy Champion quest opens
    world.place_index = None
    return Loaded(world=world, same_build=payload.get("build") == build_fingerprint(), migrated_from=found)


def list_saves() -> list[str]:
    if not SAVES_DIR.exists():
        return []
    return sorted(p.stem for p in SAVES_DIR.glob("*.save"))


@_step(6)
def _weekly_fields(world: World, content) -> None:
    """The weekly clock's new world fields: the larder (coin set aside each day for the week's food and rent), the days each hungry person went without,
    and the once-a-window caps for CPU people. A world from before has none. It also carries its own config, with no weekly clock and no commitments, so
    it keeps its own pace (schedule.due_clocks reads a missing weekly_every as the slow clock; commitments.enabled reads a missing npc.commit as off)."""
    for name, kind in (("larder", dict), ("hungry_days", dict), ("contested_window", set), ("drained_window", set)):
        if name not in world.__dict__:
            setattr(world, name, kind())


# --- format 8: frost is ice ------------------------------------------------------------------------------------------------

_FROST = re.compile(r"(?<![A-Za-z])(frost)(proof)?(?![a-z])", re.IGNORECASE)


def ice_for_frost(text: str) -> str:
    """The same words with the element called ice: ids ("elem_frost_bolt" is "elem_ice_bolt"), labels ("Frost Lance" is "Ice Lance"), prose ("a frost
    shard" is "an ice shard"). Only the whole word, so a name that merely contains it is left alone. The source tree was renamed with the same rule."""
    if "rost" not in text and "ROST" not in text:
        return text
    def word(m):
        found = m.group(1)
        new = "ICE" if found.isupper() else "Ice" if found[0].isupper() else "ice"
        return new + (m.group(2) or "")
    out = _FROST.sub(word, text)
    return re.sub(r"\b([Aa]) (?=[Ii]ce)", lambda m: m.group(1) + "n ", out) if out != text else out


def rewrite_strings(world: World, change) -> None:
    """Replace every string the world holds, dict keys included, with `change(string)`: in place, in the order things were in, through lists, dicts,
    sets, tuples and the world's own records (the content it carries too). A tool for a migration that renames an id or a word."""
    seen: set = set()
    stack: list = [world]

    def conv(value):
        if isinstance(value, str):
            return change(value)
        if isinstance(value, (dict, list, set)) or (hasattr(value, "__dict__") and type(value).__module__.startswith("worldgod")):
            if id(value) not in seen:
                seen.add(id(value))
                stack.append(value)
            return value
        if isinstance(value, tuple):
            new = tuple(conv(item) for item in value)
            if all(a is b for a, b in zip(new, value)):
                return value
            return type(value)(*new) if hasattr(value, "_fields") else new
        if isinstance(value, frozenset):
            new = frozenset(conv(item) for item in value)
            return value if new == value else new
        return value

    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            items = list(node.items())
            pairs = [(conv(k), conv(v)) for k, v in items]
            if any(nk is not k or nv is not v for (nk, nv), (k, v) in zip(pairs, items)):
                node.clear()
                node.update(pairs)
        elif isinstance(node, list):
            for i, item in enumerate(node):
                new = conv(item)
                if new is not item:
                    node[i] = new
        elif isinstance(node, set):
            pairs = [(item, conv(item)) for item in node]
            if any(a is not b for a, b in pairs):
                node.clear()
                node.update(b for _, b in pairs)
        else:
            fields = vars(node)
            for key, item in list(fields.items()):
                new = conv(item)
                if new is not item:
                    fields[key] = new
    world.decision_memo = None


@_step(7)
def _frost_is_ice(world: World, content) -> None:
    """A format 7 world calls the element frost: in the ids and keys of the content it carries (abilities, spells, skills, monsters, the config's gear
    options), in what its people know and have (skills, spells, focus), in its history and its words. Every one becomes ice, in place and in the
    order it was in, so the world carries on on its own rules with the element's new name. (It does not adopt the current content.)"""
    rewrite_strings(world, ice_for_frost)


# --- format 9: gear families and types ---------------------------------------------------------------------------------------

@_step(8)
def _adopt_gear_types(world: World, content) -> None:
    """The recipes of the current content make a family's types, so the world needs them: it gets gear.yaml from the current content and the types are
    added to the gear categories it carries (the categories it already has are not touched, and its classes keep their own proficiency lists). A world
    with no current content to take them from keeps its own kinds of gear, and its people keep the items they have."""
    if content is None or not getattr(content, "gear", None) or getattr(world.content, "gear", None):
        return
    from .gear import merge_types
    world.content.gear = copy.deepcopy(content.gear)
    world.content.gear.pop("core", None)
    merge_types(world.settings, world.content.gear)


# --- format 10: the shop -----------------------------------------------------------------------------------------------------------------------

SHOP_ACTIONS = ("buy_gear", "buy_gear_workshop", "buy_gear_market", "commission_gear", "commission_gear_workshop", "finish_commission")


@_step(9)
def _adopt_shop(world: World, content) -> None:
    """The counters sell and take orders (docs/EQUIPMENT_G11.md, section 10): the carried content gets the shop's numbers and the actions from the current
    content, if it has none of its own. Pieces already lying about were made by no one in particular and are not for sale; the starting material is for
    a new world only. A world with no current content keeps to what it has, and has no shop."""
    if content is None or "shop" not in content.config:
        return
    if "shop" not in world.content.config:
        world.content.config["shop"] = copy.deepcopy(content.config["shop"])
    if "shop" not in world.settings:
        world.settings["shop"] = world.content.config["shop"]
    for key in SHOP_ACTIONS:
        if key in content.actions and key not in world.content.actions:
            world.content.actions[key] = copy.deepcopy(content.actions[key])


# --- format 11: the Depths and Evolve ------------------------------------------------------------------------------------------------------------

def _fill_missing(have: dict, want: dict) -> None:
    """Add what `want` has and `have` lacks, at every depth of the mappings; what `have` already says is left alone."""
    for key, value in want.items():
        if key not in have:
            have[key] = copy.deepcopy(value)
        elif isinstance(have[key], dict) and isinstance(value, dict):
            _fill_missing(have[key], value)


@_step(10)
def _adopt_depths(world: World, content) -> None:
    """The Depths and the evolution of a player's monster (docs/LABYRINTHS.md, L3 and L4): the carried content gets the floors, the labyrinth themes and the player-monster section
    from the current content where it has none of its own (and the words the evolve screens use), and every person gets the empty record of a monster that began below. A save
    from before has no monster below, so nothing in it changes; a monster that already stood in the Depths keeps its record, and gains the rest. A world with no current
    content keeps to what it has."""
    for person in list(world.npcs.values()) + list(world.dead.values()) + list(world.scattered.values()):
        if "depths" not in person.__dict__:
            person.depths = {}
    rewrite_strings(world, ice_for_frost)   # the one part named for frost (the aura "Frost mist" of the ooze/elemental pools) is ice, as everything else is
    if content is None:
        return
    mine = world.content
    config = getattr(content, "config", None) or {}
    if isinstance(config.get("depths"), dict):
        mine.config.setdefault("depths", {})
        _fill_missing(mine.config["depths"], config["depths"])
    player = (config.get("monsters") or {}).get("player")
    if isinstance(player, dict) and isinstance(mine.config.get("monsters"), dict):
        mine.config["monsters"].setdefault("player", {})
        _fill_missing(mine.config["monsters"]["player"], player)
    themes = (getattr(content, "dungeons", None) or {}).get("labyrinth_themes")
    if themes and isinstance(mine.dungeons, dict):
        mine.dungeons.setdefault("labyrinth_themes", {})
        _fill_missing(mine.dungeons["labyrinth_themes"], themes)


# --- format 12: the Proving Halls ----------------------------------------------------------------------------------------------------------------

@_step(11)
def _adopt_halls(world: World, content) -> None:
    """The Proving Halls (docs/PROVING_HALLS.md): every person gets the empty record of an adventurer who has never gone in, and the carried content gets config halls, the labyrinth themes
    of the B and A floors, and the Halls' door as a kind of place from the current content where it has none of its own. A world from before has no one in the Halls, so nothing in it changes;
    a door is made when a player's adventurer is next made. A world with no current content keeps to what it has."""
    for person in list(world.npcs.values()) + list(world.dead.values()) + list(world.scattered.values()):
        if "halls" not in person.__dict__:
            person.halls = {}
    if content is None:
        return
    mine = world.content
    config = getattr(content, "config", None) or {}
    if isinstance(config.get("halls"), dict):
        mine.config.setdefault("halls", {})
        _fill_missing(mine.config["halls"], config["halls"])
    themes = (getattr(content, "dungeons", None) or {}).get("labyrinth_themes")
    if themes and isinstance(mine.dungeons, dict):
        mine.dungeons.setdefault("labyrinth_themes", {})
        _fill_missing(mine.dungeons["labyrinth_themes"], themes)
    kinds = (getattr(content, "places", None) or {}).get("kinds") or {}
    if "proving_halls" in kinds and isinstance(getattr(mine, "places", None), dict):
        mine.places.setdefault("kinds", {})
        mine.places["kinds"].setdefault("proving_halls", copy.deepcopy(kinds["proving_halls"]))


# --- format 13: the class trees (G14) ---------------------------------------------------------------------------------------------------------------------

@_step(12)
def _adopt_class_trees(world: World, content) -> None:
    """The class trees of G14 (docs/CLASS_TREES_G14.md, section 7): the carried content takes the current classes, skills, abilities, spells, actions and monster lines, every
    person's class, skills and spells are moved to the new ids (a removed spell is refunded as a pick), and each living person learns what their class and level now give. A world
    with no current content to take them from stays on its own consistent old content and is marked `g14_pending`; a later load that has the content runs this then."""
    from .g14_save import adopt
    adopt(world, content)
