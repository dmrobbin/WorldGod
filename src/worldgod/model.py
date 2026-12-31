"""Plain data for the world. No rules live here."""
from __future__ import annotations

from dataclasses import dataclass, field


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


@dataclass
class Faction:
    """A group of NPCs with a leader who sets the collective order.

    Power is not stored here. It is the sum of the members' power.
    """
    id: str
    name: str
    desired_score: float  # where the faction wants the order/chaos score (-100 full chaos, +100 full order)
    tolerance: float      # how far from that it tolerates before its leader acts
    can_ally: bool
    leader_id: str
    order_name: str = ""
    order_tags: list[str] = field(default_factory=list)
    isolated: bool = False  # True while the faction has no one willing to ally with it
    actions: list[str] = field(default_factory=list)  # actions only this faction's members can take
    dormant_cycles: int = 0  # its own actions are held back until this cycle (it lies low at the start of the world)
    extinct: bool = False  # no one is left to lead it; its regions have passed to its neighbours
    order_secondary: list[str] = field(default_factory=list)  # tags that get half the directive bonus
    human: bool = True          # humans ally only with humans; monsters never ally
    reluctant: bool = False     # only seeks allies when facing a dire threat
    treasury: float = 0.0          # the faction's coin: it pays wages, and receives taxes, rent and food sales


@dataclass
class Zone:
    """One square of the map. Its terrain decides what it yields each cycle."""
    id: str
    x: int
    y: int
    terrain: str
    yields: dict[str, float]
    region: str           # the region that holds this zone
    settlement: str = ""  # "city" or "village" if a settlement stands here, otherwise ""
    dungeon: str = ""     # the dungeon lying here, if any


@dataclass
class Settlement:
    """A town or village: people live here, and it gives its region something to defend."""
    id: str
    name: str
    region: str
    kind: str        # "city" | "village"
    zone: str        # the zone it stands on
    capacity: int    # people it houses, on top of the countryside
    defence: float   # what it adds to its region's defence when attacked
    purse: float = 0.0          # coin the settlement collects: rent and tax, to be spent on improvements
    governor: str = ""          # the noble who governs it, answerable to the faction's leader


@dataclass
class Region:
    id: str
    name: str
    owner: str  # faction id
    stability: float
    defense: float
    neighbors: list[str]
    capacity: int = 0  # how many people the land can hold
    zones: list[str] = field(default_factory=list)
    centre: tuple = (0, 0)
    stock: dict[str, float] = field(default_factory=dict)  # food, materials, goods, equipment


@dataclass
class OrderRecord:
    """A collective order a faction's leader issued in a cycle."""
    cycle: int
    faction: str
    name: str
    tags: list[str]
    text: str


def public_name(person) -> str:
    """How a person is named in news: hidden people are only "a hidden presence"."""
    return "A hidden presence" if getattr(person, "hidden", False) else person.name


@dataclass
class NPC:
    id: str
    name: str
    faction: str | None  # None means independent: a person, not part of any faction
    region: str
    archetype: str
    protected: bool  # protected NPCs can't be harmed by players, only by the system
    role: str = "member"  # "leader" | "member"
    heir: str = ""  # who takes over if this person leads and dies
    hidden: bool = False  # hidden people appear in public news as "a hidden presence"
    cls: str = "villager"          # class: decides how they grow when they level
    temporary: bool = False        # raiders and other passers-through leave at expires_cycle
    expires_cycle: int = -1
    level: int = 1
    xp: float = 0.0
    stats: dict[str, float] = field(default_factory=dict)  # STR, DEX, CON, INT, WIS, CHA
    faith: str = ""                # the goddess they follow: "order", "chaos", "discord", or "" for none
    power: float = 1.0
    base_power: float = 1.0  # derived from level and stats; power drifts back toward this
    order_affinity: float = 50.0  # 0 = all chaos, 100 = all order; goddesses bless at 50% or more of their side
    wealth: float = 0.0
    base_wealth: float = 0.0  # wealth drifts back toward this, so coin has to be spent or it fades
    knowledge: float = 0.0
    tags: list[str] = field(default_factory=list)
    controlled_by: str = ""  # the player id who controls this person; empty means the CPU decides for them
    pending_picks: list = field(default_factory=list)  # picks a level-up offered a controlled person, awaiting an answer
    held: bool = False      # a controlled person who logged off in a town: costs nothing while held (see playerchar.py)
    stand_in: bool = False  # a controlled person absent too long: upkeep still applies, but nothing can affect them
    away: str = ""           # the dungeon this person is inside right now (instance.py): out of the world's sim until they come out; empty when in the world
    inventory: dict[str, float] = field(default_factory=dict)
    mp: float = 0.0                                          # current mana
    skills: list[str] = field(default_factory=list)          # skills learned
    known_spells: list[str] = field(default_factory=list)    # spells learned from the spell book
    spell_picks: int = 0                                     # spell book picks not yet spent on a spell
    focus_picks: int = 0                                     # spell focus picks not yet spent
    focus: dict[str, int] = field(default_factory=dict)      # spell id -> tiers of focus it has
    skill_levels: dict[str, int] = field(default_factory=dict)  # skill id -> the level they were at when they learned it
    active_skills: list[str] = field(default_factory=list)   # passives switched on, reserving their mana
    class_log: list = field(default_factory=list)            # (class, first level in it), oldest first; trimmed on a change
    cause_of_harm: str = ""                                  # what last hurt them, for the death record (succession._die)
    class_history: dict[str, int] = field(default_factory=dict)  # class -> highest level reached in it, never trimmed
    kills: dict[str, int] = field(default_factory=dict)      # kills by weapon category, for class prerequisites
    unpaid_cycles: int = 0                                   # wages missed in a row (an employee who misses too many defects)
    hp: float = -1.0                                         # hit points carried between fights; -1 means unhurt (full)
    rank: str = "F"                                           # adventurer rank, F (rookie) to A
    clears: int = 0                                          # dungeons cleared at their current rank, toward the next
    legacy: dict = field(default_factory=dict)               # reclasses into each class family: family -> count
    reclasses: int = 0                                       # how many times this person has changed class
    sworn: str = ""                # the side a character swore to at the Sacred Rite (sacred.py): "order", "chaos", or "" for none
    sworn_to: str = ""             # the goddess they swore to (an id of world.goddesses), or ""
    favour: float = 0.0            # her favour, -20..20 (sacred.py): her side's acts raise it, the other side's lower it, and it drifts back toward 0 a day at a time
    favour_day: int = 0            # the day the favour was last brought up to date (its drift is worked out from here)
    unlocked_classes: tuple = ()   # special classes a quest opened to this person (sacred.swear: the Sacred Armsman); a tuple, so a save from before reads the class default
    class_since: int = 0                                     # the beat they took up their current class (0 from the start)
    monster_line: str = ""                                   # the monster line it belongs to, if any
    stage: str = ""                                          # its stage on that line
    biomass: float = 0.0                                     # stored bio-mass, spent to evolve
    stage_cycle: int = 0                                     # the cycle it reached its current stage
    mutations: dict = field(default_factory=dict)  # slot -> mutation id: body parts a monster grew, permanent
    mutation_order: list = field(default_factory=list)  # the mutation ids in the order they were grown (names follow it)
    rebirths: int = 0                                    # how many times this monster has returned to its base form and grown again
    evolutions: int = 0                                  # total evolutions it has made, across rebirths
    zone: str = ""              # the zone a person stands on (wild creatures have always set it; everyone does once placed)
    # --- where a person is (docs/LOCATION_MODEL.md, 3.3). Plain defaults only: a person unpickled from an older save
    # still reads them as class attributes. Nothing sets these until the positions pass (T6). ---
    site: str = ""              # the site they are inside, or "" in open country or on the road
    place: str = ""             # the place inside that site, or a virtual home id "<site>/home:<person id>"; "" when site is ""
    home: str = ""              # the settlement site they live in, or "" for people who live nowhere (not a place)
    home_kind: str = ""         # hovel, cottage, townhouse or manor, from social class
    workplace: str = ""         # the place id where they work, or ""
    trip: Trip | None = None    # a journey in progress (controlled people only, before G10)
    asleep_until: int = -1      # the beat a sleeping person wakes; -1 is awake
    shift: dict | None = None   # a shift of odd jobs in progress (controlled people only): employer, place, wage, until (work.py)
    met: list | None = None     # controlled people only: ids of people they have shared a place with, in order met
    known_sites: list | None = None  # controlled people only: ids of sites they have stood in, in order (the seam W3 builds on)
    masterwork: int = -100000   # the beat of the last Masterwork this person worked (a Rune Master's weekly raise of a piece's grade: G14 T15)
    commit: dict | None = None  # a CPU person's commitment (commitments.py): {"action", "target", "until"}: what they chose, and the beat it holds to
    decide_offset: int = -1     # the beat of the action window a CPU person acts on (commitments.offset), worked out from the seed and their id the first time it is asked
    prayed_day: int = -1          # controlled people only: the last day a prayer earned them experience (activities.py)
    prayed_count: int = 0         # prayers that earned experience on that day
    guild_card: str = ""          # controlled people only: the guild they have signed on with (counter.py); "" until they do
    offers: list | None = None   # controlled people only: what has been offered them to accept or decline (offers.py): a royal class named by the monarch
    home_region: str = ""       # controlled people only: the country they began in, whose settlements they know from the start (lore.py, locations.known_sites)
    known_zones: list | None = None  # controlled people only: ids of the zones they have stood in or seen from a step away (lore.visit; the map's fog)
    bestiary: dict | None = None     # controlled people only: what they know of the foes they have fought, by the foe's name (lore.learn_foe)
    news_heard: list | None = None   # controlled people only: the lines of news from elsewhere they have been told, so none is told twice (lore.news)
    story: list | None = None   # controlled people only: their own lines of the log, [{"beat", "kind", "text"}], newest last, capped (story.py); never read by the simulation
    seen: dict | None = None    # controlled people only: where they last saw each person they have met, {id: {"site", "place", "beat"}} (people book; never read by the simulation)
    wild_kind: str = ""         # the wild.yaml id of a wild creature
    depths: dict = field(default_factory=dict)  # a player's monster that began in the Depths (depths.py): {"floor": 0 to 3, "day", "cleared": [rooms], "emerged": bool, ...}; empty for everyone else, and for the world's own monsters
    halls: dict = field(default_factory=dict)  # a player's adventurer in the Proving Halls (halls.py): {"run": the climb in hand or None, "clears", "entries", "effects", "card", "result", ...}; empty for everyone else
    last_fall: dict | None = None  # controlled people only: how their last fall was answered, {"id", "choice", "died", "roll", "chance"} (fall.py); never read by the simulation
    fall: dict | None = None    # controlled people only: a fall waiting on its player (fall.py): the world stands still until they choose; nothing can touch the character meanwhile


@dataclass
class Site:
    """Something on a zone you can enter: a settlement, a dungeon mouth or a landmark (docs/LOCATION_MODEL.md, 3.2)."""
    id: str            # "settlement:capital-capital", "dungeon:lair-brood", "landmark:marrow_shrine"
    kind: str          # "settlement" | "dungeon" | "landmark"
    name: str
    zone: str          # the zone it stands on
    ref: str = ""      # the settlement id, the dungeon id, or the temple id it stands for
    size: str = ""     # settlements only: "city" | "town" | "village" (the plan key)
    feature: str = ""  # the id of the nearest named land feature within reach, or ""
    places: list = field(default_factory=list)   # place ids, in a fixed order that is never renumbered


@dataclass
class Place:
    """A spot inside a site: a smithy, an inn, a guild hall. Homes are never places: they are drawn on a visit."""
    id: str            # "settlement:capital-capital/smithy-1"
    site: str          # the site id
    kind: str          # a key of places.yaml kinds
    name: str          # generated at build, never changed


@dataclass
class Feature:
    """A named piece of land: a river, a lake, hills, mountains, a wood or a marsh. It names things and is drawn on the
    map. It is not somewhere a person stands. Derived from zone terrain at world build; terrain itself is not changed."""
    id: str            # "river:1": its kind and a number in canonical order
    kind: str          # "river" | "lake" | "hills" | "mountains" | "wood" | "marsh"
    name: str          # the bare proper name: "Axis"
    title: str         # how it is shown: "Axis River"
    zones: list        # zone ids it covers, sorted
    course: list       # rivers only: zone ids in order along the river; otherwise []
    anchor: str        # the zone where its label goes
    terrain: str       # the zone terrain it was made from


@dataclass
class Trip:
    """A journey in progress: the legs still to walk, and the beat the first one finishes."""
    legs: list         # [["walk", place_id, beats], ["exit", "", 0], ["road", zone_id, beats], ["enter", site_id, 0], ...]
    ready: int         # the beat on which legs[0] completes
    dest: dict         # what the player asked for, e.g. {"type": "place", "id": "..."}
    started: int       # the beat it began


@dataclass
class Player:
    id: str
    name: str
    region: str
    power: float
    wealth: float = 0.0
    knowledge: float = 0.0
    inventory: dict[str, float] = field(default_factory=dict)
    cls: str = "fighter"  # the default class (roster.DEFAULT_CLASS)
    level: int = 1
    xp: float = 0.0
    stats: dict[str, float] = field(default_factory=dict)
    faith: str = ""
    base_power: float = 1.0
    mp: float = 0.0
    skills: list[str] = field(default_factory=list)
    active_skills: list[str] = field(default_factory=list)
    known_spells: list[str] = field(default_factory=list)  # spells learned from the spell book (see spells.py)
    spell_picks: int = 0
    focus_picks: int = 0
    focus: dict[str, int] = field(default_factory=dict)
    skill_levels: dict[str, int] = field(default_factory=dict)  # skill id -> the level they were at when they learned it
    hp: float = -1.0  # hit points carried between fights; -1 means unhurt (full)
    rank: str = "F"
    clears: int = 0


@dataclass
class Commission:
    """A promise an NPC made to a player. Checked when the player comes back to collect."""
    id: str
    player_id: str
    npc_id: str
    reward: str
    requires: dict[str, float]
    created_cycle: int
    status: str = "open"  # open | fulfilled | robbed


@dataclass
class Echo:
    """A generated monster modelled on a player who committed a crime.

    Destroying an echo has no effect on the player it was modelled on.
    """
    id: str
    name: str
    region: str
    power: float
    loot: dict[str, float]
    created_cycle: int
    expires_cycle: int
    clue: str
    source_player: str  # internal bookkeeping only; never shown to players


@dataclass
class Theft:
    cycle: int
    victim: str
    thief: str  # internal
    echo_id: str


@dataclass
class LedgerEntry:
    """One recorded change to the order/chaos score or a faction's power, and what caused it."""
    cycle: int
    metric: str    # "score" | "power"
    subject: str   # faction id for power; "" for the realm
    source: str    # human-readable cause, e.g. "The Crown: patrol"
    delta: float


@dataclass
class Pressure:
    """The realm's order/chaos balance as one score: -100 is full chaos, +100 is full order."""
    score: float = 0.0

    def shift(self, delta: float) -> float:
        """Move the score by delta (positive is toward order). Returns how far it actually moved."""
        before = self.score
        self.score = clamp(self.score + delta, -100, 100)
        return self.score - before


@dataclass
class Event:
    cycle: int
    kind: str
    text: str
    actor: str | None = None   # entity id, for per-person reports
    action: str | None = None  # action id, for per-action reports


@dataclass
class Candidate:
    """One option an NPC considered, and how it scored (or why it was ruled out)."""
    action_id: str
    target_id: str | None
    eligible: bool
    reason: str = ""
    gain: float = 0.0
    risk_penalty: float = 0.0
    noise: float = 0.0
    directive: float = 0.0  # bonus for matching the faction's current collective order
    blessing: float = 0.0   # the part of the directive that comes from a goddess's blessing
    score: float = 0.0


@dataclass
class Decision:
    cycle: int
    npc_id: str
    threshold: float
    candidates: list[Candidate]
    chosen: Candidate | None  # None means the NPC did nothing this cycle
    blessing_changed: bool = False  # would they have chosen differently without a goddess's blessing?
    blessed_by: str = ""  # the goddess who blessed them at the time, if any
    chosen_tags: list[str] = field(default_factory=list)  # the tags of what they chose, for cooperation


@dataclass
class RelationChange:
    """One deliberate change to how two factions feel about each other, and why."""
    cycle: int
    a: str
    b: str
    delta: float
    value: float  # the new relation after the change
    cause: str


@dataclass
class Temple:
    """A shrine that feeds a goddess's power while it stands. Desecration wears it down."""
    id: str
    region: str
    goddess: str
    condition: float = 100.0  # 0..100; the goddess's income from it is scaled by this
    place: str = ""           # the temple place that stands for it (docs/LOCATION_MODEL.md); "" until places are built


@dataclass
class Goddess:
    """A divine power. She cannot change the world directly; she can only empower people."""
    id: str
    name: str
    alignment: str  # "order" | "chaos" | "discord"
    power: float
    level: int = 100  # goddesses start at the highest level
    side: str = ""     # discord only: the side she is currently pushing for
    favoured: list = field(default_factory=list)  # factions she favours: a small passive boost to each
    phase: str = "push"  # discord only: "push" toward her side's extreme, or "relent" after reaching it


@dataclass
class God:
    """A god: finite power, spent on making things in the world, never on people. Gods don't act on people
    directly, so they have no class, gear, purse or faith. Their power is kept in a ledger (power.py)."""
    id: str
    name: str
    domain: str        # what they make, e.g. "dungeons"
    power: float       # power they can spend now
    income: float      # power they gain each cycle
    level: int = 100   # a label only: gods are the highest level, and nothing reads it yet


@dataclass
class Room:
    """One room of a dungeon. Kinds: start (the entrance: nothing in it), encounter (monsters), treasure (coin), trap (damage to the party),
    camp (a safe place to rest with camp gear), boss (the end zone). A room can hold a mix: an encounter room may also have a trap
    (`damage`) and treasure (`hoard`), a trap room treasure, a treasure room a trap; they are met in that order, trap first (dungeon.py)."""
    kind: str
    label: str = ""
    hp: float = 0.0
    attack: float = 0.0
    armour: float = 0.0
    speed: float = 0.0
    loot: dict = field(default_factory=dict)  # materials dropped when the monster here is killed
    coin: float = 0.0     # treasure rooms: the coin on the floor
    damage: float = 0.0  # trap rooms: damage to each member of the party
    xp: float = 0.0      # experience for defeating the monster here (the boss too)
    locked: bool = False  # a castle room: once a party enters, it cannot retreat
    chests: list = field(default_factory=list)  # treasure chests in this room (see chests.py); opened once the room is cleared
    row: str = "front"    # "front" or "back": a monster that stands behind the others (combat.rows). A save made before rows existed reads as front
    mutations: list = field(default_factory=list)  # a boss: the ids of the body-part mutations it grew (content/mutations.yaml), drawn when the dungeon is made. A save made before they existed has none
    hoard: bool = False   # a room that is not a treasure room but also holds treasure (its `coin`, paid after the trap and the foes)
    adds: list = field(default_factory=list)  # Rooms of kind encounter: the other foes that stand with this room's monster (dungeon.py `foes`). A save made before they existed has no `adds`: read it through dungeon.foes_of
    line: str = ""        # a labyrinth's room (docs/LABYRINTHS.md): the monster line its foe is, and the stage and level it is built at (`wild._template`), as a hunt builds a creature. "" is a flat-number monster. A save made before them reads as ""
    stage: str = ""
    level: int = 0


@dataclass
class Dungeon:
    """A generated labyrinth made by a god. Its layout is fixed at creation (from its seed), so it replays the same."""
    id: str
    theme: str
    god: str            # the god who made it
    spend: float        # the power the god spent on it
    strength: float     # 1.0 is a standard dungeon; more power, stronger
    seed: str
    rooms: list = field(default_factory=list)  # Room, in order; the last is the boss room
    treasury: float = 0.0  # coin the dungeon holds for its loot
    created: int = 0
    expires: int = 0       # the cycle it collapses if no one has cleared it
    status: str = "open"   # "open" | "cleared" | "collapsed"
    zone: str = ""         # where it lies on the map, once placed
    rank: str = ""         # F to A, from its strength (or its theme)
    permanent: bool = False  # a lair does not collapse on its own; it is only cleared
    known: list = field(default_factory=list)  # regions that have heard of it (rumour spreads one region a cycle)
    treasure_cap: float = 0.0   # the coin it was made to hold; regrowth refills toward this
    last_entered: int = -1      # the last cycle a party went in (-1: never)
    chest_budget: float = 0.0   # the extra gold its chests are rolled from (see chests.py)
    chests_rolled: bool = False  # the chests are due when a party first goes in; once rolled they stay
    layout: dict = field(default_factory=dict)  # the map (maps.py): {"cells": [[x, y], ...] one for each room, "links": [[a, b], ...] the doors between rooms}. Empty on a save made before maps: its rooms are a line
    occupied_by: str = ""        # the party inside it now (instance.py): no other party may go in, and it neither collapses nor refills meanwhile


@dataclass
class Party:
    """A group of adventurers who go into dungeons together. They share the loot they carry out."""
    id: str
    members: list          # person ids, the leader first
    region: str            # where they formed
    stash: dict = field(default_factory=dict)  # materials carried out of dungeons, not yet sold
    items: list = field(default_factory=list)  # chest items carried out of dungeons, sellable through the market


@dataclass
class Guild:
    """The adventurers' guild of a city. It enlists adventurers, rests them for a fee, and buys the loot they carry out."""
    id: str
    name: str
    region: str
    purse: float = 0.0          # coin it has to pay adventurers, and to buy loot
    stock: dict = field(default_factory=dict)  # loot it has bought or been given, not yet sold
    place: str = ""             # its guild hall (docs/LOCATION_MODEL.md); "" until places are built


@dataclass
class Champion:
    """A person a goddess has empowered. The blessing fades at expires_cycle."""
    npc_id: str
    goddess_id: str
    cycle: int
    expires_cycle: int   # -1 means the blessing lasts until the champion dies
    boost: float
    side: str = ""  # the side of the realm this blessing works for: "order" or "chaos"
    tier: str = "minor"
    cost: float = 0.0   # the power the goddess spent; part of it returns when the champion dies
    ordeal_end: int = -1  # while a trial is running, the cycle it ends; -1 when none is running


@dataclass
class GoddessRecord:
    """What a goddess did in one cycle, and why."""
    cycle: int
    goddess: str
    share: float      # how much of the realm is on her side, 0..100
    dire: bool
    gained: float
    power: float      # her power after this cycle's gain and any spending
    action: str       # "waits" | "empowers"
    detail: str


@dataclass
class Snapshot:
    """World state at the end of a cycle, for charts over time."""
    cycle: int
    score: float
    faction_power: dict[str, float]
    region_owner: dict[str, str]
    relations: dict[str, float] = field(default_factory=dict)  # keyed "a|b", -100..100
    goddess_power: dict[str, float] = field(default_factory=dict)
    crown_members: int = 0
    region_population: dict = field(default_factory=dict)
    crown_guards: int = 0


@dataclass
class BalanceRecord:
    """What the balance system did in one cycle."""
    cycle: int
    score_before: float
    score_after: float
    counter: str | None  # "rebellion" | "crackdown" | None


GEAR_EPOCH = [0]   # counts every change of who owns a piece of gear, in any world: gear.by_owner is rebuilt when it moves


@dataclass
class Gear:
    """One weapon or piece of armour. Its material sets the base value; its quality grade (F to A) scales it."""
    id: str
    kind: str                  # "weapon" | "armor" | "focus" | "trinket": what it counts as in battle and magic
    category: str              # its kind of gear: "martial_weapon", "heavy_armour", "staff", ...
    slot: str                  # where it is worn: "right_hand", "torso", ...
    material: str              # "iron", "mythril", ...
    quality: str               # workmanship grade, F (poor) to A (masterwork)
    region: str                # where it lies, or where its carrier stood when it was dropped
    owner: str | None = None   # the person it belongs to; None means it lies on the ground
    made_cycle: int = 0
    stowed: bool = False       # owned but not worn: kept in the owner's stash
    enhancement: int = 0       # +0 to +9: gold-funded upgrades, each multiplying the item's value
    custody: str | None = None  # the smith holding it for an enhancement; it returns to its owner when the work is done
    commissioned: int = -1      # the beat a player handed it to a crafter (custody), or -1
    job: str = ""               # what the crafter was asked: "enhance" (or empty, as before) or "enchant" (a player's commission)
    wish: dict | None = None    # the player's choices for an enchantment (option, essence), kept with the piece until the enchanter does the work
    ready: bool = False         # the work is done and a player's piece waits at the crafter to be collected (collect_gear)
    enchantment: str = ""       # the brood buff imbued into it, permanently, or empty
    enchant_tier: str = ""      # the grade of brood essence the buff was made from
    enchant_name: str = ""      # the buff's name, as shown on the gear
    enchant_boost: float = 0.0  # the share stronger the enchantment is, from the Deep Enchant of the one who made it (G14 T15)
    worked: float = 0.0         # the share its worth is raised by the Master's Mark of the one who worked it (G14 T15)
    name: str = ""              # what the recipe called it (a dagger, a carapace shield), or empty for the category
    maker: str = ""             # the smith who made it, for the price a sale pays (shop.py); empty for gear nobody made (a chest's, a starting kit's)
    listed: str = ""            # where a piece lying on the ground is offered: "smithy", "workshop" or "market" (shop.py), or empty: not for sale
    relic: str = ""             # the id of the blessed weapon it is (gear.yaml `relics`): its effect, trait and damage types are the relic's, not its type's; empty for ordinary gear

    def __setattr__(self, name, value):
        if name == "owner":   # who holds a piece is what gear.by_owner is made from; the count tells it to look again, whoever changed the owner
            GEAR_EPOCH[0] += 1
        object.__setattr__(self, name, value)


@dataclass
class Quest:
    """A job a player took from an adventurers' guild board (quests.py, docs/CLASS_TREES_G14.md T37). It lives in `World.adv_quests` (the world-mode commission in `World.quests` is a different thing).
    `goals` are {"kind": "kill"|"clear"|"deliver"|"reach", "params": {...}, "need": n, "have": n}. `reward` is {"coin", "payer" ("guild" or "region"), "item"?, "xp"?}; `fail` is
    {"deadline_beats"?, "condition"?}; `penalty` is {"deposit"?, "coin"?}. `status`: offered, active, done, failed or abandoned. The coin of the reward and the deposit is held in the
    quest's own escrow account from the beat it is accepted until it is turned in or lost, so the books always balance and the guild can always pay what it posted."""
    id: str
    name: str
    template: str              # the id in content/quests.yaml
    giver: str                 # the guild that posted it
    region: str                # the region of that guild
    goals: list = field(default_factory=list)
    reward: dict = field(default_factory=dict)
    fail: dict = field(default_factory=dict)
    penalty: dict = field(default_factory=dict)
    status: str = "offered"    # offered, active, done, failed, abandoned, or declined (a System offer the player turned down)
    taker: str = ""            # the character who took it (for a System quest, the one it was given to, from the beat it is offered)
    posted: int = 0            # the beat the offer was posted (the start of its board period)
    accepted: int = -1
    deadline: int = -1         # the beat it fails if it is not turned in (accepted + deadline_beats), or -1
    closed: int = -1           # the beat it was turned in, failed or given up
    reward_held: float = 0.0   # coin held in escrow for the reward (paid out on turning in, back to the payer on failing)
    deposit_held: float = 0.0  # coin the taker put down (back to them on turning in, to the payer on failing)
    note: str = ""             # why it failed or was given up, in words
    source: str = "guild"      # "guild" (posted on a guild board) or "system" (given by the System straight to a player: quests.py, G14 T38). Plain defaults only: an older save's quest reads them as class attributes
    seen: bool = True          # a System quest assigned with no choice (`mandatory`) is shown to the player until they acknowledge it; a guild quest is always seen
    bound: dict | None = None  # a System quest whose trigger names a thing (a relic the character holds: quests.BINDERS) records it when it is offered, and the words that name it: {"relic", "piece", "goddess", "goddess_name", "item", "temple", "text"}. None for any other quest (a plain default: an older save's quest reads it as the class's)


@dataclass
class World:
    seed: str
    factions: dict[str, Faction]
    regions: dict[str, Region]
    npcs: dict[str, NPC]
    players: dict[str, Player]
    cycle: int = 0
    commissions: dict[str, Commission] = field(default_factory=dict)
    echoes: dict[str, Echo] = field(default_factory=dict)
    thefts: list[Theft] = field(default_factory=list)
    quests: list[dict] = field(default_factory=list)
    pressure: Pressure = field(default_factory=Pressure)
    events: list[Event] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    input_log: dict = field(default_factory=dict)  # cycle -> player id -> the player intents that went into that cycle
    instant_log: dict = field(default_factory=dict)  # beat -> [{"seq", "player_id", "intent"}]: counter transactions made while the world stood
                                                     # at that beat (after it ran, before the next), in seq order (inputlog.record_instant)
    instant_seq: int = 0                             # the next instant's number: one count for the whole world, so the order is total
    choices: dict = field(default_factory=dict)  # the choices the intent being applied carries (T10); empty otherwise
    levies_due: list = field(default_factory=list)  # levies set up by actions, collected on the slow tick (see money.collect_levies)
    released_players: list = field(default_factory=list)  # player ids whose character died: each returns to creation (playerchar.py)
    snapshots: list[Snapshot] = field(default_factory=list)
    balance_log: list[BalanceRecord] = field(default_factory=list)
    relations: dict[str, float] = field(default_factory=dict)  # keyed "a|b", -100..100
    relation_log: list[RelationChange] = field(default_factory=list)
    orders: list[OrderRecord] = field(default_factory=list)
    settings: dict = field(default_factory=dict)  # the run's config, so rules can read tunables
    contested_this_cycle: set[str] = field(default_factory=set)  # a region is attacked at most once a cycle
    drained_this_cycle: set[str] = field(default_factory=set)    # a person takes one blow of power a cycle
    contested_window: set[str] = field(default_factory=set)  # the same two caps for CPU people, over the whole 12-beat window (they act on staggered beats): reset on the window's first beat
    drained_window: set[str] = field(default_factory=set)
    pending_xp: list[tuple] = field(default_factory=list)  # (person, xp, goddess id, goddess multiplier)
    goddesses: dict[str, Goddess] = field(default_factory=dict)
    champions: list[Champion] = field(default_factory=list)
    goddess_log: list[GoddessRecord] = field(default_factory=list)
    ledger: list[LedgerEntry] = field(default_factory=list)
    dead: dict[str, NPC] = field(default_factory=dict)       # the fallen, kept for the record
    temples: dict[str, Temple] = field(default_factory=dict)
    zones: dict[str, Zone] = field(default_factory=dict)
    settlements: dict[str, Settlement] = field(default_factory=dict)
    # --- the location model (docs/LOCATION_MODEL.md). Empty until the build tasks fill them. A save made before it has
    # none of these, so saves.load adds them (the format 1 to 2 migration). ---
    sites: dict[str, Site] = field(default_factory=dict)        # site id -> Site
    places: dict[str, Place] = field(default_factory=dict)      # place id -> Place (homes are never here: they are virtual)
    features: dict[str, Feature] = field(default_factory=dict)  # feature id -> Feature
    graves: dict = field(default_factory=dict)                  # id of a dead player character -> the record of its death
    next_character: int = 0     # counts the characters players have made, so a new character's id is never reused
    place_index: dict | None = field(default=None, repr=False, compare=False)  # derived (a cache, not world state): place id -> the ids of the people there. Never saved. Rebuilt on demand.
    lod: dict | None = None          # level of detail (lod.py): per site, zone and near region, the last beat it was in focus; saved so a load resumes the same tiers. None: no tiers
    gear_index: tuple | None = field(default=None, repr=False, compare=False)  # derived (a cache, so it is not part of the world's state, repr or equality): (the state it was read at, owner id -> that person's gear in world.gear order), gear.by_owner. Never saved. Rebuilt when it is out of date
    site_index: dict | None = field(default=None, repr=False, compare=False)   # derived (a cache, not world state): site id -> the ids of the people there (at a place of it or in its open ground). Never saved. Rebuilt with the place index.
    laid_low: set = field(default_factory=set)  # factions keeping out of sight this cycle
    wage_bills: dict | None = None  # faction -> wage bill, held only while NPCs choose (see cycle._npc_intents)
    region_npcs: dict | None = None  # region -> its people, sorted by id, held only while NPCs choose (see cycle._npc_intents)
    decision_memo: dict | None = None  # lookups reused while NPCs choose; nothing changes in that phase (see cycle._npc_intents)
    content: object = None  # the loaded content, so rules can reach classes and settings
    scattered: dict[str, NPC] = field(default_factory=dict)  # raiders and others who have left the realm
    blessing_history: list[tuple] = field(default_factory=list)  # (cycle, goddess, person, tier, cost)
    xp_log: list[tuple] = field(default_factory=list)  # (cycle, person, goddess, xp gained, xp without her)
    death_cycle: dict[str, int] = field(default_factory=dict)
    gear: dict[str, Gear] = field(default_factory=dict)
    next_gear: int = 0  # counter for naming gear as it is made
    refusing: set = field(default_factory=set)  # employees who will not work this cycle, for want of wages
    unfed: set = field(default_factory=set)     # people who could not buy their food at the last weekly tick
    larder: dict = field(default_factory=dict)  # person id -> coin they set aside each day for the week's food and rent (treasury.set_aside), taken back out at the weekly tick
    hungry_days: dict = field(default_factory=dict)  # of those, how many days of the week's food each went without (treasury.buy_food); famine takes that many days' damage
    work_fund: dict = field(default_factory=dict)       # odd jobs: {"day": n, faction id: coin its wage fund has left today} (work.fund_left)
    subsidy_budget: dict = field(default_factory=dict)  # faction id -> coin its treasury may still subsidise this cycle
    gods: dict = field(default_factory=dict)            # god id -> God
    power_reserves: dict = field(default_factory=dict)  # holder id (e.g. a dungeon) -> power it holds
    dungeons: dict = field(default_factory=dict)        # dungeon id -> Dungeon
    parties: dict = field(default_factory=dict)         # party id -> Party
    guilds: dict = field(default_factory=dict)          # guild id -> Guild
    expeditions: list = field(default_factory=list)     # record of each run into a dungeon, oldest first
    battles: list = field(default_factory=list)         # record of each war, as a bracket of rounds, oldest first
    power_minted: float = 0.0    # all the power that has ever come into the world (starting power and income)
    power_burned: float = 0.0    # power that has left the world
    coin_minted: float = 0.0   # all coin the world started with (the only coin ever created)
    coin_burned: float = 0.0   # coin spent on the realm's costs, which left the economy
    adv_quests: dict = field(default_factory=dict)   # quest id -> Quest: the jobs players have taken from a guild board (quests.py). Empty unless a player took one; a different store from `quests` (the world-mode commission)
    rank_built: dict = field(default_factory=dict)   # rank letter -> the beat the dungeon god last built a dungeon of that rank (gods.py, T48b): the 15-day guarantee reads it. Empty until the god first acts
    wild_record: dict = field(default_factory=dict)  # region id -> wild kind id -> how far that line has grown there ({"strength", "day", "won", "lost"}); written only
                                                     # by hunts and fights with a player and by the hunters' kills it watches, so a world with no player leaves it empty (wild.py)

    def memo(self, key, compute):
        """Reuse a lookup during the decision phase. Outside it, compute every time, as before."""
        if self.decision_memo is None:
            return compute()
        if key not in self.decision_memo:
            self.decision_memo[key] = compute()
        return self.decision_memo[key]

    def people_in(self, region_id: str) -> list:
        """Everyone in a region, sorted by id. During a decision phase this is read from the region index."""
        if self.region_npcs is not None:
            return self.region_npcs.get(region_id, [])
        return sorted((n for n in self.npcs.values() if n.region == region_id and not n.away), key=lambda n: n.id)

    def person(self, npc_id: str | None) -> NPC | None:
        """A living or fallen person by id, or None."""
        if npc_id is None:
            return None
        return self.npcs.get(npc_id) or self.dead.get(npc_id) or self.scattered.get(npc_id)
    fixed_relations: set[str] = field(default_factory=set)  # feuds that do not fade with time
    ledger_index: dict = field(default_factory=dict)  # (beat, metric, subject, source) -> its entry, for summing

    def record(self, metric: str, subject: str, source: str, delta: float) -> None:
        """Log a change. Changes with the same metric, subject and source in one beat are summed into one entry, so a
        beat with thousands of small transfers keeps a handful of entries."""
        if abs(delta) <= 1e-9:
            return
        key = (self.cycle, metric, subject, source)
        entry = self.ledger_index.get(key)
        if entry is not None:
            entry.delta += delta
            return
        entry = LedgerEntry(self.cycle, metric, subject, source, delta)
        self.ledger.append(entry)
        self.ledger_index[key] = entry

    def members(self, faction_id: str) -> list[NPC]:
        return [n for n in sorted(self.npcs.values(), key=lambda n: n.id) if n.faction == faction_id]

    def faction_power(self, faction_id: str) -> float:
        return sum(n.power for n in self.npcs.values() if n.faction == faction_id)
