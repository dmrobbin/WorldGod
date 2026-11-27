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
    desired_gap: float   # where the faction wants Order minus Chaos to sit
    tolerance: float     # how far from that it will tolerate before acting
    can_ally: bool
    leader_id: str
    order_name: str = ""
    order_tags: list[str] = field(default_factory=list)


@dataclass
class Region:
    id: str
    name: str
    owner: str  # faction id
    stability: float
    defense: float
    neighbors: list[str]


@dataclass
class OrderRecord:
    """A collective order a faction's leader issued in a cycle."""
    cycle: int
    faction: str
    name: str
    tags: list[str]
    text: str


@dataclass
class NPC:
    id: str
    name: str
    faction: str | None  # None means independent: a person, not part of any faction
    region: str
    archetype: str
    protected: bool  # protected NPCs can't be harmed by players, only by the system
    role: str = "member"  # "leader" | "member"
    power: float = 1.0
    base_power: float = 1.0  # power drifts back toward this, so people can't snowball forever
    wealth: float = 0.0
    knowledge: float = 0.0
    tags: list[str] = field(default_factory=list)
    inventory: dict[str, float] = field(default_factory=dict)


@dataclass
class Player:
    id: str
    name: str
    region: str
    power: float
    wealth: float = 0.0
    knowledge: float = 0.0
    inventory: dict[str, float] = field(default_factory=dict)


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
class Pressure:
    order: float = 50.0
    chaos: float = 50.0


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
    score: float = 0.0


@dataclass
class Decision:
    cycle: int
    npc_id: str
    threshold: float
    candidates: list[Candidate]
    chosen: Candidate | None  # None means the NPC did nothing this cycle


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
class Snapshot:
    """World state at the end of a cycle, for charts over time."""
    cycle: int
    order: float
    chaos: float
    faction_power: dict[str, float]
    region_owner: dict[str, str]
    relations: dict[str, float] = field(default_factory=dict)  # keyed "a|b", -100..100


@dataclass
class BalanceRecord:
    """What the balance system did in one cycle."""
    cycle: int
    order_before: float
    chaos_before: float
    order_after: float
    chaos_after: float
    counter: str | None  # "rebellion" | "crackdown" | None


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
    snapshots: list[Snapshot] = field(default_factory=list)
    balance_log: list[BalanceRecord] = field(default_factory=list)
    relations: dict[str, float] = field(default_factory=dict)  # keyed "a|b", -100..100
    relation_log: list[RelationChange] = field(default_factory=list)
    orders: list[OrderRecord] = field(default_factory=list)
    settings: dict = field(default_factory=dict)  # the run's config, so rules can read tunables

    def members(self, faction_id: str) -> list[NPC]:
        return [n for n in sorted(self.npcs.values(), key=lambda n: n.id) if n.faction == faction_id]

    def faction_power(self, faction_id: str) -> float:
        return sum(n.power for n in self.npcs.values() if n.faction == faction_id)
