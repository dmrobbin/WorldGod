"""Turn-based combat for small encounters: a party against foes, one action per turn.

Each fighter has hit points, armour, a ward (against magic), speed, a stat block, mana, and the abilities their active
skills give them. Each turn, in order of speed (haste and slow change it), a fighter takes one action: a basic blow, an
ability (it costs mana), a potion, a brace, or a retreat. Their status effects tick at the start of their turn.

Damage depends on the type of the blow. Physical types (slashing, piercing, bludgeoning) are reduced by armour; every
other type is reduced by the target's ward. A basic blow scales with the weapon's stat: strength for martial weapons,
and the higher of strength or dexterity for light weapons ("versatile"). See docs/COMBAT_DESIGN.md.

Everything random is drawn from the rng given to `fight`, so a fight replays. `fight` does not change the world. It
returns what happened, and the caller applies hit points, mana, loot and potions. A camp kit restores hit points in a
dungeon's safe room (camp_gain). Wars run many of these fights in a bracket (see battle.py).
"""
from __future__ import annotations

import random
import zlib
import time
from dataclasses import dataclass, field

from .art import art_of
from .gear import effective_stat, needs_line, proficiency, trait_totals, value, weight_penalty, worn, worn_items
from .spells import split_effects

PHYSICAL = ("slashing", "piercing", "bludgeoning")
# Every damage type. A passive can name one of these to make that type's abilities hit harder (e.g. fire: 0.05).
DAMAGE_TYPES = PHYSICAL + ("fire", "ice", "lightning", "poison", "arcane", "void", "force", "radiant", "necrotic",
                           "psychic")
STATS =("STR", "DEX", "CON", "INT", "WIS", "CHA")


@dataclass
class Combatant:
    key: str                 # the person's id, or a monster's id within its room
    name: str
    side: str                # "party" or "foes"
    hp: float
    max_hp: float
    attack: float            # a basic blow's damage before the roll (the weapon and the stat already counted)
    armour: float
    speed: float
    alignment: str = ""      # "order", "chaos" or "": the side the fighter stands on for the goddesses (a class's side, a monster line's), read by a scoped `foe_side` (Her Chosen Foe)
    potions: int = 0
    loot: dict = field(default_factory=dict)  # materials dropped when a foe falls
    defending: bool = False
    attack_type: str = "bludgeoning"          # the damage type of a basic blow
    hit_bonus: float = 0.0                    # added to the chance to hit (gear trait `hit`)
    armour_pierce: float = 0.0                # the share of a target's armour its physical blows ignore (gear trait)
    first_strike: bool = False                # acts before everyone in round 1 (gear trait)
    opening: bool = False                     # (in a fight) still in the round it strikes first in
    double_strike: float = 0.0                # a basic blow strikes twice, the second for this share (gear trait)
    cleave: float = 0.0                       # a landed basic blow also hits a second foe for this share (gear trait)
    ignore_guard: bool = False                # its blows go past a guard's cover and a taunt (gear trait)
    ignore_block: bool = False                # its blows ignore a shield's block (gear trait)
    disarm_on_hit: float = 0.0                # chance a landed blow weakens the target for a turn (gear trait)
    block: float = 0.0                        # chance to stop outright a physical blow that would land (a shield: gear `block`, and skills)
    counters: dict = field(default_factory=dict)  # passive counters: "hit" and "dodge" -> the share of its blow it strikes back with (once a round; gear `counter_hit`, `counter_dodge`)
    reach: bool = False                       # its blows ignore the back-row penalty (the Reach passive: a polearm, a whip)
    row: str = "front"                        # "front" or "back" (soft rows: docs/EQUIPMENT_G11.md, D3). A fighter with a ranged weapon or a focus stands back
    blow_delivery: str = "melee"              # how a basic blow reaches the target: "melee" or "ranged" (the weapon's: a bow, a wand or a staff is ranged)
    stats: dict = field(default_factory=dict)  # STR, DEX, ... (what abilities scale with)
    might: float = 1.0       # the multiplier on abilities (legacy and passive strength)
    boost: dict = field(default_factory=dict)  # damage type -> bonus to that type's abilities (from passives)
    dodge: float = 0.0           # chance to avoid a blow that would have landed (from passives)
    crit_chance: float = 0.0     # chance a blow it lands is critical (base plus passives)
    crit_damage: float = 0.0     # extra damage share on a critical blow (base plus passives)
    ward: float = 0.0        # resists the magic types
    poison_on_hit: float = 0.0       # chance a blow it lands poisons the target (venomous)
    poison_retaliation: float = 0.0  # chance a blow that hits it poisons the attacker (poisonous)
    poison_resist: float = 0.0       # share of poison damage it shrugs off (venom coated)
    weapon_bonus: dict = field(default_factory=dict)  # damage type -> what the weapon in hand adds to skills of that type
    resist: dict = field(default_factory=dict)      # damage type -> share of that damage it shrugs off (gear: <type>_resist)
    lifesteal: float = 0.0           # share of the damage it lands that it takes back as hit points (gear: lifesteal)
    on_hit: dict = field(default_factory=dict)      # status -> chance a blow it lands applies it to the target (gear: <status>_on_hit)
    on_struck: dict = field(default_factory=dict)   # status -> chance a blow that strikes it applies it to the attacker (gear: <status>_on_struck)
    when_struck: dict = field(default_factory=dict) # status -> chance that a blow striking it gives it the status (gear: <status>_when_struck)
    fire_resist: float = 0.0         # share of fire damage it shrugs off (insulating blubber)
    cold_resist: float = 0.0         # share of ice damage it shrugs off (insulating blubber)
    blind_resist: float = 0.0        # share of the blind penalty it shrugs off (compound eyes)
    status_resist: dict = field(default_factory=dict)  # status -> chance it shrugs off that status when it lands (gear: <status>_resist: stagger, bleed, slow and the like)
    resist_rolls: int = 0            # how many times a resisted status has been rolled for it (the pseudo-roll's salt)
    mutations: list = field(default_factory=list)  # its body-part mutations: the triggers it carries
    triggered: set = field(default_factory=set)     # once-per-battle triggers that have fired
    mp: float = 0.0          # mana now
    mp_max: float = 0.0      # the pool, less what passives reserve
    abilities: list = field(default_factory=list)  # ability ids the fighter can use
    locked: dict = field(default_factory=dict)     # ability id -> why it cannot be used now (the weapon it asks for is not in hand): shown greyed, never chosen
    ability_names: dict = field(default_factory=dict)  # ability id -> the name of the skill that gives the move, the one learned last when several share it (K1): what combat calls the move; a spell, a phase move or a scroll keeps its ability's label
    focus: dict = field(default_factory=dict)      # spell id -> power multiplier from its focus
    scrolls: dict = field(default_factory=dict)    # spell id -> scrolls carried (each is cast once at no mana from the Items group; a computer never reads one)
    status: dict = field(default_factory=dict)     # status name -> {"turns": n, "amount": x}
    scoped: list = field(default_factory=list)     # scoped passive bonuses (G14 E1): [{"key", "amount", "applies_to", "delivery"}], read by `stat_mod` for the blow being struck or taken. An entry with a "stack" counts once for each stack held
    stack_rules: dict = field(default_factory=dict)  # the stacks it can build (G14 E3): name -> {"max": n, "hit": n, "kill": n, "heal": n}, the gain for a landed blow, a kill and a heal (from its passives)
    ally_block: float = 0.0   # the share of its own block chance it also gives each ally it stands beside against a physical blow (passive `block_ally`; G14 E7)
    stacks: dict = field(default_factory=dict)       # (in a fight) name -> how many it holds now. Cleared when the fight ends: nothing is carried out of a fight
    longer: dict = field(default_factory=dict)       # status -> turns more that the statuses it inflicts last (G14 T12: Spreading Fire, Permafrost; passive `burn_longer`, `freeze_longer`)
    shock_stun: float = 0.0                          # added to the chance a shock it inflicts costs the turn (passive `shock_stun`: Overcharge)
    freeze_slowed: float = 0.0                       # the chance an ice blow at a slowed foe freezes it (passive `freeze_slowed`: Deep Chill)
    burn_spread: bool = False                        # a foe that falls to it while burning sets the others burning (passive `burn_spread`: Wildfire)
    convergence: float = 0.0                         # the share more a foe takes once fire, ice and lightning have all struck it within 3 rounds (passive `convergence`)
    cycle_cost: float = 0.0                          # the share a spell costs less when its element is not the last spell's (passive `cycle_cost`: Elemental Cycle)
    pierce: dict = field(default_factory=dict)       # damage type -> the share of the target's resistance to it that its blows ignore (passive `<type>_pierce`)
    last_type: str = ""                              # (in a fight) the element of the last spell it cast
    twin_cast: float = 0.0                           # the share a skill costs less right after a spell (G14 T13, passive `twin_cast`: the Spellblade's Twin Cast)
    imbue_bonus: float = 0.0                         # the share more an imbued blow does (passive `imbue_bonus`: the Runeblade's Elemental Edge)
    spellstrike: float = 0.0                         # the chance a skill also casts the last spell at no cost (passive `spellstrike`: the Runeblade)
    misery: float = 0.0                              # the share more a spell does for each debuff its target carries (G14 T14, passive `misery`: the Warlock's Feast of Misery)
    ward_pierce: float = 0.0                         # the share of the target's ward a void spell ignores (passive `ward_pierce`: the Voidweaver's Entropy)
    shield_bonus: float = 0.0                        # the share more a shield it gives absorbs (G14 T15, passive `shield_bonus`: the Warder's Steady Hands)
    interpose: bool = False                          # once a fight it takes a killing blow aimed at an ally (passive `interpose`: the Warder's Interpose)
    auras: list = field(default_factory=list)        # [(share, scope)]: allies take that share less damage ("row": the others in its row; "party": every ally, itself too) (passives `circle`, `aegis_aura`)
    ward_reflect: float = 0.0                        # the share of the damage its ward took off a spell that is sent back at the caster (passive `ward_reflect`: the Ward Knight's Retribution Ward)
    bastion: float = 0.0                             # the share less damage a taunted foe deals (passive `bastion`: the Ward Knight's Bastion)
    retribution: float = 0.0                         # the share more damage a foe that strikes it takes (passive `retribution`: the Ward Sovereign's Retribution)
    last_bastion: float = 0.0                        # the share less damage it takes below a quarter of its hit points (passive `last_bastion`)
    enchants: int = 0                                # how many enchantments its worn gear carries (for `per_enchant`: Runic Overload)
    buff_turns: int = 0                              # the turns more the buffs it gives last (passive `buff_longer`: the Enchanter's Lingering Song)
    encore: float = 0.0                              # the chance a spell that buffs the whole party costs no mana (passive `encore`)
    unnoticed: bool = False                          # foes choose it last while another ally stands (passive `unnoticed`: the Illusionist's Unnoticed)
    confuse_on_miss: bool = False                    # a foe that misses it is confused for a turn (passive `confuse_on_miss`: Misdirection)
    miss_blind: float = 0.0                          # the chance a blow that misses it or any ally of its blinds the attacker (passive `miss_blind`: Shifting Shadows)
    exposes: list = field(default_factory=list)      # [(statuses, share)]: a foe that holds one of them takes that share more damage from anyone (passives `fear_exposed`, `root_exposed`, `control_exposed`)
    mirror_copies: int = 0                           # the copies more a Mirror Image makes (passive `mirror_copies`: Hall of Mirrors)
    charm_hold: float = 0.0                          # the chance a charmed foe it hurts stays charmed (passive `charm_hold`: Shackled Mind)
    control_land: float = 0.0                        # the share more likely its control spells are to land (passive `control_land`: Master Binding)
    weaving: int = 0                                 # every this-many-th spell costs no mana (passive `weaving`: the Archmage's Spell Weaving)
    echo: float = 0.0                                # a single-target skill strikes once more at this share of its power (passive `echo`: the Sword Saint's Saint's Grace)
    unstoppable: bool = False                        # its skills ignore a shield's block and cannot be countered (passive `unstoppable`: the Warbreaker's Unstoppable)
    skill_pierce: float = 0.0                        # the share of a target's armour its skills ignore (passive `skill_pierce`: the Dreadnought's Armour Breaker)
    refund_miss: bool = False                        # a skill that lands on no one gives back its mana (passive `refund_miss`: the Dreadnought's Relentless)
    buff_power: float = 0.0                          # the share more the stat buffs it gives allies are worth (passive `buff_power`: the Warlord's Battle Commander)
    rally: float = 0.0                               # the share of skill attack every ally gets while it stands (passive `rally_attack`: the Warlord's Presence)
    aura_scoped: list = field(default_factory=list)  # (in a fight) the scoped bonuses its allies' auras give it: [{key, amount, applies_to, delivery, src}]
    skill_dodge: float = 0.0                         # the dodge it has after a skill, until its next turn but one (passive `skill_dodge`: the Rogue's Hit and Run)
    kill_hide: bool = False                          # a foe felled by its skill hides it again (passive `kill_hide`: the Shadow Lord's Vanishing Lord)
    start_hidden: bool = False                       # it starts every fight hidden (passive `start_hidden`: the Shadow Lord's Veil)
    focus_last: float = 0.0                          # its skills do this much more to the foe it last hit (passive `focus_last`: the Ranger's Hunter's Mark)
    chain_free: bool = False                         # a ranged skill right after a melee skill costs no mana (passive `chain_free`: the Ranger's Skirmish Shot)
    read_blade: float = 0.0                          # its next skill on a foe that has attacked it does this much more (passive `read_blade`: the Blade Virtuoso's Read the Blade)
    patient: float = 0.0                             # its ranged skill after a turn with no attack does this much more (passive `patient_hunter`: the Deadeye's Patient Hunter)
    ranged_pierce: float = 0.0                       # the share of armour and ward its ranged skills ignore (passive `ranged_pierce`: the Deadeye's Long Shot)
    counter_floor: float = 0.0                       # its counters deal at least this share of its blow, and may crit (passive `counter_floor`: the Blade Virtuoso's Riposte Perfected)
    ak: dict = field(default_factory=dict)           # the flat passive keys of the element trees as the person holds them (G14 T19: area_cost, third_free, focus_shot, finisher_pierce, earthshaker, immovable, patient_aim, ranged_armour_pierce)
    team: list = field(default_factory=list)         # (in a fight) the fighters on its side, itself included
    skills_used: int = 0                             # (in a fight) the skills it has used (Way of the Fist: every third is free)
    built: set = field(default_factory=set)          # (in a fight) the stacks it built since its turn began (a stack that fades is kept by building)
    idle: dict = field(default_factory=dict)         # (in a fight) stack -> the turns in a row it built none
    focus_n: int = 0                                 # (in a fight) the blows in a row it has landed on the foe it last hit (Focus)
    acted_in: int = 0                                # (in a fight) the round it last took an action in (Halberd Mastery: a foe that has already acted this round)
    now: int = 0                                     # (in a fight) the round under way
    skill_seen: bool = False                         # (in a fight) it has used a skill (Spearhead: the first one does more)
    turns: int = 0                                   # (in a fight) the turns it has taken
    last_attack_turn: int = -9                       # (in a fight) the last turn it attacked on
    last_hit: str = ""                               # (in a fight) the key of the foe it last hit
    last_aim: str = ""                               # (in a fight) the key of the fighter its last blow was aimed at
    last_skill_delivery: str = ""                    # (in a fight) the delivery of the last skill it used
    read: set = field(default_factory=set)           # (in a fight) the keys of the foes that have attacked it since its last skill on them
    act: dict = field(default_factory=dict)          # (in a fight) what the action under way carries: crit, sure, hidden, unstop, pierce, quiet
    after_spell: bool = False                        # (in a fight) its last action was a spell
    last_spell: str = ""                             # (in a fight) the last spell it cast (the id of the ability)
    spells_cast: int = 0                             # (in a fight) how many spells it has cast
    seen: dict = field(default_factory=dict)         # (in a fight) foe key -> {element: the round it last struck that foe with it}, for `convergence`
    spent: set = field(default_factory=set)          # (in a fight) the once-a-fight abilities it has used (G14 E10: a revive with `once`). Cleared when the fight ends
    level: int = 0           # the fighter's level (0 when the source has none, as a dungeon's monsters); shown in the line-up, never used by the rules
    boss: bool = False       # a dungeon's boss: its next move is telegraphed (docs/COMBAT_FEEL.md, step 5)
    marks: list = field(default_factory=list)  # a boss's mutations, in words, for the VS screen and the hover: [{"id", "label", "text"}, and "slot" (its label), "exclusive": True where they apply] (the rules never read it)
    rank: str = ""           # F to A, for the VS screen: an adventurer's own rank, a dungeon monster's dungeon rank, a wild creature's rating ("" when the source has none)
    phases: list = field(default_factory=list)  # a monster's phases (docs/MONSTERS_G12.md 3.2): once its hit points fall to `below` of its best it gains a status and/or an ability, once a fight
    summoned_by: str = ""    # the key of the fighter that called this one into the fight ("" for anyone who was there at the start): a summoned fighter cannot summon
    summons_made: int = 0    # how many it has called this fight
    line: str = ""           # the label of the monster line it belongs to ("Serpent line"), for the page to show beside its name (wild.line_label); "" for anyone else
    kind: str = ""           # what a person is, for the page to show beside their name on your side: a human's class ("Pikeman"), a player's or pack monster's species ("Mean Chick"); "" for anyone else
    art: str = ""            # the address of its stage's image (art.monster_art), for the page; "" when none is drawn. The rules never read it


def _art_field(f) -> dict:
    """{"art": "/art/monsters/chick/chick.png"} for a fighter whose stage has an image, else nothing."""
    return {"art": f.art} if f.art else {}

def _stacks_field(f) -> dict:
    """{"stacks": [{"name", "n", "max"}]} for a fighter that can build stacks (G14 E3), else nothing: the page shows them on the fighter's card."""
    return {"stacks": stacks_view(f)} if f.stack_rules else {}


def _kind_field(f) -> dict:
    """{"kind": "Pikeman"} for a fighter that is a person (a class or a species), else nothing: the page shows it small beside the name on your side."""
    return {"kind": f.kind} if f.kind else {}


def _line_field(f) -> dict:
    """{"line": "Serpent line"} for a creature of a monster line whose own name does not already say it (wild.line_tag), else nothing: the page shows it small beside the name."""
    from .wild import line_tag
    tag = line_tag(f.line, f.name)
    return {"line": tag} if tag else {}


@dataclass
class Result:
    winner: str                                  # "party", "foes", "fled" or "draw"
    rounds: int
    log: list[str]
    hp: dict[str, float]                          # hit points left, by key
    potions_used: dict[str, int]                  # potions drunk, by key
    fallen: list[str]                             # keys of fighters who fell
    loot: dict[str, float]                        # materials taken from the foes that fell
    mp: dict[str, float] = field(default_factory=dict)            # mana left, by key
    abilities_used: dict[str, int] = field(default_factory=dict)  # ability uses, by key
    scrolls_used: dict[str, dict[str, int]] = field(default_factory=dict)  # scrolls read, by key and spell id
    killers: dict[str, str] = field(default_factory=dict)         # fallen key -> the key of who landed the killing blow


def _cfg(content) -> dict:
    return content.config["combat"]


def _floor_hp(cfg: dict, hp: float) -> float:
    """Hit points after a blow or a tick: whole hit points are what is shown, so less than `down_below` of one counts as none, and the fighter is down
    at once (without it a hero left with 0.04 read "0 / 40" and still took a turn). Saves made before the setting existed keep the old zero."""
    return 0.0 if hp < cfg.get("down_below", 0.0) else hp


def max_hp_of(cfg: dict, con: float, level: int) -> float:
    return cfg["base_hp"] + cfg["hp_per_con"] * con + cfg["hp_per_level"] * level


def speed_of(world, person) -> float:
    """Who acts first: a blend of stats (config `combat.speed_stats`). A class may use other stats later."""
    weights = _cfg(world.content)["speed_stats"]
    speed = sum(share * effective_stat(world, person, stat) for stat, share in weights.items())
    speed += trait_totals(world, person).get("speed", 0.0)   # a quick weapon (gear trait `speed`)
    from .skills import passive_total
    speed += passive_total(world, person, "speed")   # (Heavy Hands: a little slower)
    return speed + weight_penalty(world, person)[1] if getattr(world.content, "gear", None) else speed   # heavy armour slows (gear.yaml weights)


def category_delivery(info: dict) -> str:
    """How a blow of this kind of gear reaches its target: its own `delivery` in the config, else a focus is ranged (a bolt) and anything else melee. A save
    from before the setting existed carries content with none, so the kind decides."""
    return info.get("delivery") or ("ranged" if info.get("kind") == "focus" else "melee")


def blow_delivery_of(world, person) -> str:
    """The delivery of the basic blow of the weapon in hand (a bare hand is melee). Nothing reads it before rows and counters (docs/EQUIPMENT_G11.md, T3 and T4)."""
    item = worn(world, person.id, "right_hand")
    if item is None:
        return "melee"
    return category_delivery(world.content.config["gear"]["categories"].get(item.category, {"kind": item.kind}))


def row_of(world, person) -> str:
    """The row a person stands in: back with a ranged weapon in the main hand, or with an empty main hand and a focus in the other (a wand-less caster);
    front otherwise. It comes from the gear alone, so changing weapon changes the row."""
    if getattr(person, "monster_line", ""):   # a monster's row is its stage's (docs/MONSTERS_G12.md 3.6), not what it wears
        from .monsters import current_stage, line_of, stage_row
        stage = current_stage(world.content, person)
        if stage is not None:
            return stage_row(world.content, line_of(world.content, person), stage)
    main, off = worn(world, person.id, "right_hand"), worn(world, person.id, "left_hand")
    cats = world.content.config["gear"]["categories"]
    if main is not None:
        return "back" if category_delivery(cats.get(main.category, {"kind": main.kind})) == "ranged" else "front"
    if off is not None and cats.get(off.category, {}).get("kind", off.kind) == "focus":
        return "back"
    return "front"


def row_mod(cfg: dict, attacker: Combatant, target: Combatant, pool, delivery: str, reach: bool = False) -> float:
    """The change to the chance to hit from the rows (config `combat.rows`; `pool` is every fighter in the fight). A melee blow at a back-row target loses
    `back_penalty` while that target's front row still stands, and gains `front_fallen_bonus` once it has fallen. Ranged blows and spells ignore rows, and
    so does a melee blow with Reach. A back-row attacker pays nothing."""
    rows = cfg.get("rows")
    if not rows or not rows.get("enabled") or delivery == "ranged" or reach or target.row != "back":
        return 0.0
    front_up = any(f.side == target.side and f.row != "back" and f.hp > 0 for f in pool)
    return -rows["back_penalty"] if front_up else rows["front_fallen_bonus"]


def ability_delivery(spec: dict) -> str:
    """How an ability reaches its target: its own `delivery`, else a spell and any magic damage type is ranged, and a physical skill is melee."""
    if spec.get("delivery"):
        return spec["delivery"]
    if spec.get("spell") or (spec.get("kind") == "damage" and spec.get("type") not in PHYSICAL):
        return "ranged"
    return "melee"


def ability_source(spec: dict) -> str:
    """What an ability is: "spell" (from spells.yaml) or "skill" (any other active). A basic blow has the source "blow"."""
    return "spell" if spec.get("spell") else "skill"


def weapon_stat_value(world, person) -> tuple[float, str]:
    """The value of the stat that scales the weapon in hand, and the damage type of its blow. A light weapon is
    versatile: it uses whichever of strength or dexterity is higher. With no weapon, a blow is strength."""
    gear = world.content.config["gear"]
    item = worn(world, person.id, "right_hand")
    if item is None:
        return effective_stat(world, person, "STR"), "bludgeoning"
    stats = gear["weapon_stats"].get(item.category, ["STR"])
    best = max(effective_stat(world, person, s) for s in stats)
    return best, gear["weapon_damage"].get(item.category, "bludgeoning")


def alignment_of(content, person) -> str:
    """The side a fighter stands on for the goddesses: a monster's line's `side` (monsters.yaml), else its class's `side`; "" for a beast or a class of neither."""
    line = getattr(person, "monster_line", "")
    if line:
        side = (getattr(content, "monsters", None) or {}).get(line, {}).get("side", "")
    else:
        side = content.classes.get(getattr(person, "cls", ""), {}).get("side", "")
    return side if side in ("order", "chaos") else ""


# The keys a piece of gear's `effect` can carry and a fight reads: the literal keys combatant_of_person asks of gear_effect and fx (below, in it), the families it builds
# from the damage types and statuses (`<type>_bonus`, `<type>_resist`, `<status>_resist`, `_on_hit`, `_on_struck`, `_when_struck`), and gear.TRAIT_KEYS (trait_totals).
# gear.relic_problems checks a relic's effect against it; a test runs every shipped type's effect through it, so a reader added above and not here is caught.
GEAR_EFFECT_KEYS = ("attack", "armour", "dodge", "crit_chance", "crit_damage", "ward", "block", "lifesteal", "counter_hit", "counter_dodge",
                    "poison_on_hit", "poison_retaliation", "poison_resist", "fire_resist", "cold_resist", "blind_resist", "leadership")   # (leadership: the party limit, leadership.py)


def gear_effect_keys() -> set:
    """Every key of a gear `effect` that some fight reads (see GEAR_EFFECT_KEYS)."""
    from .gear import TRAIT_KEYS
    keys = set(GEAR_EFFECT_KEYS) | set(TRAIT_KEYS)
    keys |= {f"{t}_{what}" for t in DAMAGE_TYPES for what in ("bonus", "resist")}
    keys |= {f"{s}_{what}" for s in STATUSES for what in ("resist", "on_hit", "on_struck", "when_struck")}
    return keys


def gear_effect(world, person, key: str) -> float:
    """The fight effect a fighter's worn gear adds: each worn item's category may name one (a share), and so may
    the enchantment it carries."""
    from .gear import enchant_effects, lore_factor, mutation_effects, type_effect, worn_items
    return sum(type_effect(world.content, g).get(key, 0.0) * lore_factor(world, person, g) + enchant_effects(world, g).get(key, 0.0)
               for g in worn_items(world, person.id)) + mutation_effects(world, person).get(key, 0.0)


def _weapon_bonus(world, person) -> dict:
    """What the weapon and focus a person holds add to each damage type. A weapon's value counts toward every type it
    shares with a skill: a flaming sword is slashing and fire, a versatile light weapon is every non-magical type, and
    a staff or orb is every magical type."""
    from .gear import value, worn_items, proficiency, type_ability_types
    cfg = world.content.config
    bonus: dict = {}
    for item in worn_items(world, person.id):
        if item.kind not in ("weapon", "focus"):
            continue
        share = cfg["combat"]["weapon_scale"] * value(world, item) * proficiency(world.content, person, item)
        for dtype in type_ability_types(world.content, item):   # a relic's own (a blessed blade is slashing and radiant), else its type's
            bonus[dtype] = bonus.get(dtype, 0.0) + share
    return bonus


def fx(world, person, key: str) -> float:
    """One fight effect as a person has it: what their worn gear adds and what their switched-on passives add."""
    from .skills import passive_total
    return gear_effect(world, person, key) + passive_total(world, person, key)


def combatant_of_person(world, person, side: str = "party") -> Combatant:
    """A person as a fighter: hit points, a basic blow from their weapon's stat, armour from what they wear (shields
    included), speed from their stats, a ward from their wisdom, and mana, potions and abilities."""
    from .legacy import bonus as legacy_bonus
    from .mana import max_mana, reserved
    from .skills import arcane_effects, passive_total, replaced, scoped_effects, stack_rules
    from .gear import mutation_effects
    content = world.content
    cfg = _cfg(content)
    con = effective_stat(world, person, "CON")
    max_hp = max_hp_of(cfg, con, person.level) * (1 + arcane_effects(world, person).get("max_hp", 0.0))   # (the Ward Sovereign's Unbreakable: more hit points)
    hp = max_hp if person.hp < 0 else min(person.hp, max_hp)
    stat_value, attack_type = weapon_stat_value(world, person)
    attack = cfg["base_attack"] + cfg["attack_per_str"] * stat_value
    armour = 0.0
    for item in worn_items(world, person.id):
        prof = proficiency(content, person, item)
        if item.kind == "weapon" and item.slot == "right_hand":
            attack += cfg["weapon_scale"] * value(world, item) * prof
        elif item.kind == "weapon" and item.slot == "left_hand":   # an off-hand weapon may add a share of its value to the blow (gear trait `offhand_share`)
            share = (content.config["gear"]["categories"][item.category].get("effect") or {}).get("offhand_share", 0.0)
            if share:
                attack += cfg["weapon_scale"] * value(world, item) * prof * share
        elif item.kind == "armor":  # shields count as armour too
            armour += cfg["armour_scale"] * value(world, item) * prof
    is_combat = content.classes.get(person.cls, {}).get("caste") == "combat"
    rank = content.config["battle"]["rank_bonus"].get(getattr(person, "rank", "F"), 0.0) if is_combat else 0.0
    might = 1 + legacy_bonus(world, person) + rank + passive_total(world, person, "strength")
    attack *= 1 + legacy_bonus(world, person) + rank + passive_total(world, person, "attack") + passive_total(world, person, "strength") + gear_effect(world, person, "attack")
    defence = passive_total(world, person, "defence") + mutation_effects(world, person).get("defence", 0.0)  # a body part can harden too
    armour = armour * (1 + defence + gear_effect(world, person, "armour") + passive_total(world, person, "armour")) + defence * cfg["defence_base"]  # a skill protects even unarmoured (G14 T15: `armour` is the share more a passive gives, as Warden's Oath and Rune Guard say)
    gone = replaced(content, person)
    from .skills import GEAR_REASONS, in_tree, required_weapons, usable_now, wearing
    abilities, locked, names, locked_names = [], {}, {}, {}
    for sid in person.skills:   # in the order the skills were learned (each is appended as it is taught)
        spec = content.skills[sid]
        if not spec.get("ability") or sid in gone:
            continue
        if not in_tree(content, person.cls, sid):   # a skill of another line (G13) is off: left out of the fight list (the seat says how many, seat.off_line); the Skills window lists it
            continue
        if usable_now(world, person, sid):   # a shield bash needs a shield, a skill that asks for a weapon needs it in hand
            if spec["ability"] not in abilities:   # two skills on one move are one entry (K1), in the place the first holds
                abilities.append(spec["ability"])
            names[spec["ability"]] = spec.get("label") or spec["ability"]   # named after the skill learned last
        elif wearing(world, person, spec.get("gear", "any")):
            locked[spec["ability"]] = needs_line(content, required_weapons(content, sid))  # shown greyed with the reason, never chosen
            locked_names[spec["ability"]] = spec.get("label") or spec["ability"]   # the same rule: the skill learned last names it
        elif spec.get("gear", "any") in GEAR_REASONS:   # the gear it asks for is not worn (a shield bash with no shield): listed greyed with the reason, never chosen
            locked[spec["ability"]] = GEAR_REASONS[spec["gear"]]
            locked_names[spec["ability"]] = spec.get("label") or spec["ability"]
    for ability in abilities:   # a move one skill can use now is not also shown greyed because another skill on it asks for a weapon not in hand
        locked.pop(ability, None)
    names.update({a: n for a, n in locked_names.items() if a in locked})

    from .spells import castable, focus_multiplier
    from .spellbooks import scrolls_of
    abilities += [s for s in castable(content, person) if s not in abilities]  # known spells the level allows, to someone with a Spell book skill
    from .spells import uncastable
    for spell, why in uncastable(content, person).items():   # a known spell that cannot be cast now is in the list, greyed, with the reason
        locked.setdefault(spell, why)
    focus = {s: focus_multiplier(content, n) for s, n in person.focus.items() if s in abilities}
    from .monsters import armour_from_growth, part_marks
    armour += mutation_effects(world, person).get("armour_flat", 0.0) + armour_from_growth(content, person)  # monsters: flat armour
    mp_max = max(0.0, max_mana(content, person, world) - reserved(world, person))
    traits = trait_totals(world, person)   # what the gear's types add beyond the older keys: hit, pierce, first strike, double strike, cleave, guard and block
    phases = [{"id": sid, **content.skills[sid]["phase"]} for sid in person.skills if content.skills.get(sid, {}).get("phase") and sid not in gone]   # a monster's phases
    arcane = arcane_effects(world, person)   # the flat keys of the element trees: empty for anyone who holds none of those passives
    return Combatant(
        key=person.id, name=person.name, side=side, hp=hp, max_hp=max_hp, attack=attack, armour=armour,
        speed=speed_of(world, person), alignment=alignment_of(content, person),
        potions=int(person.inventory.get(cfg["potion_item"], 0)),
        attack_type=attack_type,
        blow_delivery=blow_delivery_of(world, person),
        row=row_of(world, person),
        reach=passive_total(world, person, "reach") > 0,
        hit_bonus=traits.get("hit", 0.0), armour_pierce=traits.get("armour_pierce", 0.0), first_strike=bool(traits.get("first_strike")),
        double_strike=traits.get("double_strike", 0.0), cleave=traits.get("cleave", 0.0), ignore_guard=bool(traits.get("ignore_guard")),
        ignore_block=bool(traits.get("ignore_block")), disarm_on_hit=traits.get("disarm_on_hit", 0.0),
        block=fx(world, person, "block"),
        counters={how: fx(world, person, f"counter_{how}") for how in ("hit", "dodge") if fx(world, person, f"counter_{how}") > 0},
        stats={s: effective_stat(world, person, s) for s in STATS},
        might=might,
        boost={t: passive_total(world, person, t) + fx(world, person, f"{t}_bonus") for t in DAMAGE_TYPES},
        resist={t: fx(world, person, f"{t}_resist") if t not in ("poison", "fire") else passive_total(world, person, f"{t}_resist") for t in DAMAGE_TYPES},   # poison and fire: worn gear counts once, by the fields below, so only the skills' share is here
        status_resist={**{s: fx(world, person, f"{s}_resist") for s in STATUSES if s not in ("poison", "blind") and fx(world, person, f"{s}_resist") > 0},
                       **({"stagger": 1.0, "act_later": 1.0} if arcane_effects(world, person).get("steadfast") else {"act_later": 1.0} if arcane_effects(world, person).get("no_delay") else {}), **({"fear": 1.0} if arcane_effects(world, person).get("no_fear") else {})},   # Steadfast: it cannot be staggered or made to act later (the Dreadnought's Iron Colossus: only the latter)
        lifesteal=fx(world, person, "lifesteal"),
        on_hit={s: fx(world, person, f"{s}_on_hit") for s in STATUSES if s != "poison" and fx(world, person, f"{s}_on_hit") > 0},   # poison: its own venom roll below, so it is rolled once
        on_struck={s: fx(world, person, f"{s}_on_struck") for s in STATUSES if fx(world, person, f"{s}_on_struck") > 0},
        when_struck={s: fx(world, person, f"{s}_when_struck") for s in STATUSES if fx(world, person, f"{s}_when_struck") > 0},
        dodge=passive_total(world, person, "dodge") + gear_effect(world, person, "dodge") + weight_penalty(world, person)[0],
        crit_chance=cfg["crit_base_chance"] + passive_total(world, person, "crit_chance") + gear_effect(world, person, "crit_chance"),
        weapon_bonus=_weapon_bonus(world, person),
        scoped=scoped_effects(world, person),
        stack_rules=stack_rules(world, person),
        longer=_longer_of(arcane),
        shock_stun=arcane.get("shock_stun", 0.0), freeze_slowed=arcane.get("freeze_slowed", 0.0), burn_spread=bool(arcane.get("burn_spread")),
        convergence=arcane.get("convergence", 0.0), cycle_cost=arcane.get("cycle_cost", 0.0),
        misery=arcane.get("misery", 0.0), ward_pierce=arcane.get("ward_pierce", 0.0),
        shield_bonus=arcane.get("shield_bonus", 0.0), interpose=bool(arcane.get("interpose")), ward_reflect=arcane.get("ward_reflect", 0.0), bastion=arcane.get("bastion", 0.0),
        retribution=arcane.get("retribution", 0.0), last_bastion=arcane.get("last_bastion", 0.0),
        auras=[(arcane[k], scope) for k, scope in (("circle", "row"), ("aegis_aura", "party")) if arcane.get(k)],
        enchants=sum(1 for g in worn_items(world, person.id) if g.enchantment),
        buff_turns=int(arcane.get("buff_longer", 0)), encore=arcane.get("encore", 0.0), unnoticed=bool(arcane.get("unnoticed")), confuse_on_miss=bool(arcane.get("confuse_on_miss")),
        miss_blind=arcane.get("miss_blind", 0.0), mirror_copies=int(arcane.get("mirror_copies", 0)), charm_hold=arcane.get("charm_hold", 0.0), control_land=arcane.get("control_land", 0.0),
        exposes=[(statuses, arcane[k]) for k, statuses in (("fear_exposed", ("fear",)), ("root_exposed", ("root",)), ("control_exposed", CONTROL)) if arcane.get(k)],
        skill_dodge=arcane.get("skill_dodge", 0.0), kill_hide=bool(arcane.get("kill_hide")), start_hidden=bool(arcane.get("start_hidden")), focus_last=arcane.get("focus_last", 0.0),
        chain_free=bool(arcane.get("chain_free")), read_blade=arcane.get("read_blade", 0.0), patient=arcane.get("patient_hunter", 0.0), ranged_pierce=arcane.get("ranged_pierce", 0.0),
        counter_floor=arcane.get("counter_floor", 0.0), ak=arcane,
        echo=arcane.get("echo", 0.0), unstoppable=bool(arcane.get("unstoppable")), skill_pierce=arcane.get("skill_pierce", 0.0), refund_miss=bool(arcane.get("refund_miss")),
        buff_power=arcane.get("buff_power", 0.0), rally=arcane.get("rally_attack", 0.0),
        twin_cast=arcane.get("twin_cast", 0.0), imbue_bonus=arcane.get("imbue_bonus", 0.0), spellstrike=arcane.get("spellstrike", 0.0), weaving=int(arcane.get("weaving", 0)),
        pierce={t: arcane[f"{t}_pierce"] for t in DAMAGE_TYPES if arcane.get(f"{t}_pierce")},
        ally_block=passive_total(world, person, "block_ally"),
        poison_on_hit=fx(world, person, "poison_on_hit"),   # worn gear and switched-on passives, once (not also in on_hit above)
        poison_retaliation=gear_effect(world, person, "poison_retaliation"),
        poison_resist=gear_effect(world, person, "poison_resist"),
        fire_resist=gear_effect(world, person, "fire_resist"),
        cold_resist=gear_effect(world, person, "cold_resist"),
        blind_resist=gear_effect(world, person, "blind_resist"),
        phases=phases,
        mutations=[content.mutations[m] for m in person.mutations.values() if m in content.mutations
                   and content.mutations[m].get("trigger", "passive") != "passive"],
        crit_damage=cfg["crit_base_damage"] + passive_total(world, person, "crit_damage") + gear_effect(world, person, "crit_damage"),
        ward=(cfg["ward_base"] + cfg["ward_per_wis"] * effective_stat(world, person, "WIS"))
            * (1 + passive_total(world, person, "ward") + gear_effect(world, person, "ward")),  # faith, warding skills, gear, enchantments and body parts each add a share ("+5% ward"), as their words say
        mp=min(person.mp, mp_max) if person.mp >= 0 else mp_max,
        mp_max=mp_max,
        abilities=abilities,
        locked=locked,
        ability_names=names,
        scrolls=scrolls_of(content, person),
        focus=focus,
        level=int(person.level),
        rank=_display_rank(content, person),
        marks=part_marks(content, person) if getattr(person, "mutations", None) else [],   # a monster's body parts, in words, for the VS screen (G12 T7)
        kind=_kind_of(content, person),
        art=art_of(person),
    )


def _display_rank(content, person) -> str:
    """The rank the page shows for a person: a monster's rating, else the adventurer rank (monster_player.display_rank)."""
    from .monster_player import display_rank
    return display_rank(content, person)


def _kind_of(content, person) -> str:
    """A person's class as the page writes it ("Pikeman"), or a monster's species ("Mean Chick")."""
    from .monster_player import is_monster, species_name
    if is_monster(person):
        return species_name(content, person)
    from .progression import class_label
    return class_label(person.cls) if person.cls else ""


def combatant_of_monster(room, key: str, name: str, side: str = "foes", level: int = 0, rank: str = "", content=None) -> Combatant:
    """A monster from a dungeon room, with the stats the room gave it. `level` and `rank` are for the line-up only (the dungeon's rank, as a level, and as itself).
    A boss that grew mutations (`room.mutations`) carries them when `content` is given: see mutate.
    A labyrinth's room (`room.line`) is a creature of a monster line's stage, built as a hunt builds one (wild.combatant_of_stage: its skills, passives, armour
    and body parts as well as its stats), then made as strong as the room says (a room of several foes makes each weaker: its hit points, blow and abilities by the
    share the room's numbers are of a lone creature's)."""
    if getattr(room, "line", "") and content is not None:
        from .wild import combatant_of_stage
        c = combatant_of_stage(content, room.line, room.stage, key, name, side, level=room.level or None)
        hp_share = room.hp / c.max_hp if c.max_hp else 1.0
        blow = room.attack / c.attack if c.attack else 1.0
        c.max_hp = c.hp = c.max_hp * hp_share
        c.attack *= blow
        c.might *= blow  # its abilities hit as much weaker as its blow
        c.boss = getattr(room, "kind", "") == "boss"
        c.row = getattr(room, "row", c.row) or c.row
        c.loot = dict(room.loot)
        return c
    c = Combatant(key=key, name=name, side=side, hp=room.hp, max_hp=room.hp, attack=room.attack,
                  armour=room.armour, speed=room.speed, loot=dict(room.loot), attack_type="bludgeoning", level=level,
                  boss=getattr(room, "kind", "") == "boss", rank=rank, row=getattr(room, "row", "front") or "front")
    if content is not None and getattr(room, "mutations", None):
        mutate(content, c, room.mutations)
    return c


def mutate(content, c: Combatant, ids: list) -> None:
    """Give a monster the body-part mutations `ids` (content/mutations.yaml), as a person who grew them would have them (combatant_of_person): a passive part
    adds to its armour, dodge, critical chance, attack and so on; a triggered one (a venomous blow, a rage at half health) is carried as a trigger. A monster
    has no stats of its own, so a stat a part adds goes where the stat does for a person: strength to its attack, constitution to its hit points, dexterity and
    intelligence to its speed and ward by the same weights. Its words (`marks`) are for the page."""
    from .monsters import mark_of
    cfg = _cfg(content)
    total: dict = {}
    for mid in ids:
        spec = content.mutations.get(mid)
        if spec is None:
            continue
        c.marks.append(mark_of(content, mid))
        if spec.get("trigger", "passive") == "passive":
            for key, amount in spec.get("effect", {}).items():
                total[key] = total.get(key, 0.0) + amount
        else:
            c.mutations.append(spec)
    defence = total.get("defence", 0.0)
    c.armour = c.armour * (1 + defence) + defence * cfg["defence_base"] + total.get("armour_flat", 0.0)
    c.attack = (c.attack + cfg["attack_per_str"] * total.get("stat_STR", 0.0)) * (1 + total.get("attack", 0.0))
    extra_hp = cfg["hp_per_con"] * total.get("stat_CON", 0.0)
    c.hp += extra_hp
    c.max_hp += extra_hp
    c.speed += sum(share * total.get(f"stat_{stat}", 0.0) for stat, share in cfg["speed_stats"].items())
    c.ward += cfg["ward_per_wis"] * total.get("stat_WIS", 0.0)
    c.dodge += total.get("dodge", 0.0)
    c.crit_chance += total.get("crit_chance", 0.0)
    c.crit_damage += total.get("crit_damage", 0.0)
    c.poison_on_hit += total.get("poison_on_hit", 0.0)
    c.fire_resist += total.get("fire_resist", 0.0)
    c.cold_resist += total.get("cold_resist", 0.0)
    c.blind_resist += total.get("blind_resist", 0.0)


def move_label(c: Combatant, ability_id: str, spec: dict) -> str:
    """What combat calls a move a fighter makes: the skill that gives it (`Combatant.ability_names`), else the ability's own label (a spell, a boss's phase move, anything no skill names)."""
    return c.ability_names.get(ability_id) or spec.get("label", ability_id)


def ability_power(c: Combatant, spec: dict) -> float:
    """What an ability hits for before armour or ward: its stat times its scale, times the fighter's might and the
    bonus its element's passives give; or, for an ability with `power`, that share of the fighter's basic blow (its `attack`: the weapon, strength and passives are in it)."""
    if "heal_share" in spec:   # Second Wind: a heal of a share of the caster's best hit points
        return c.max_hp * float(spec["heal_share"])
    if "power" in spec:   # a share of the fighter's own basic blow (G14 E15): "Spear Wall Thrust 140%" is 1.4, and it hits for 140% of what a plain blow would
        return c.attack * float(spec["power"])
    power = (c.stats.get(spec["stat"], 0.0) or 0.0) * spec["scale"] * c.might
    if spec.get("kind") == "heal" and c.ak.get("heal_power"):   # Radiance, Blessed Hands: the holder's heals are stronger
        power *= 1 + c.ak["heal_power"]
    power = power * (1 + c.boost.get(spec.get("type"), 0.0)) * c.focus.get(spec.get("id"), 1.0)  # a spell's focus
    return power + c.weapon_bonus.get(spec.get("type"), 0.0)  # the weapon in hand adds to a skill of a type it shares


def ability_hit(world, actor: NPC, target: NPC, ability_id: str) -> float:
    """An ability used outside a fight: it wounds the target's hit points, using the same damage as a fight. At zero
    hit points the target is down, and rolls for death as a fallen fighter does. Returns the damage dealt."""
    spec = world.content.abilities[ability_id]
    attacker = combatant_of_person(world, actor)
    victim = combatant_of_person(world, target)
    raw = ability_power(attacker, spec)
    reduction = victim.armour if spec["type"] in PHYSICAL else victim.ward
    damage = max(1.0, raw - reduction)
    new_hp = _floor_hp(_cfg(world.content), victim.hp - damage)
    if new_hp > 0:
        target.hp = new_hp
        return damage
    # Down to zero or below: the same death roll as a fight's fallen fighter (expedition.death_chance).
    from .expedition import death_chance
    target.hp = 0.0
    rng = random.Random(f"{world.seed}:fall:{world.cycle}:{actor.id}:{target.id}")
    dies = rng.random() < death_chance(world.content, target)
    from . import fall
    if fall.begin(world, world.content, target, "struck", f"struck down by {actor.name} in combat", f"You were struck down by {actor.name}."):
        pass  # a player's character: their player chooses, and the wheel decides (fall.py)
    elif dies:
        target.cause_of_harm = f"struck down by {actor.name} in combat"
        target.power = 0.0  # the death step in the cycle records it
    return damage


def recover_wounds(world) -> None:
    """Each cycle, hit points recover a share of the maximum, as mana does. Downed people recover too."""
    share = world.content.config["combat"]["recover_share"]
    for person in list(world.npcs.values()) + list(world.players.values()):
        if (getattr(person, "depths", None) or {}).get("pack") and not getattr(person, "away", ""):   # a monster's pack mends as it does (monster_pack.py)
            from .monster_pack import recover
            recover(world, person, share)
        if person.hp < 0 or getattr(person, "away", ""):  # below zero means never hurt: full hit points; a party inside a dungeon does not mend meanwhile (instance.py)
            continue
        full = combatant_of_person(world, person).max_hp
        if person.hp < full:
            person.hp = min(full, person.hp + share * full)


def _alive(fighters) -> list[Combatant]:
    return [f for f in fighters if f.hp > 0]


def _has(c: Combatant, status: str) -> bool:
    return c.status.get(status, {}).get("turns", 0) > 0


def _amount(c: Combatant, status: str, default: float) -> float:
    return c.status[status].get("amount", default) if _has(c, status) else 0.0


# every status a fighter can carry. Gear and content may use any of these; enchant_keys reads this list, so a new
# status added here gets its enchantment keys automatically. root: the fighter cannot retreat and cannot dodge.
STATUSES = ("stagger", "petrify", "bleed", "burn", "poison", "slow", "haste", "weaken", "vulnerable", "shield", "regenerate",
            "fear", "charm", "silence", "blind", "taunt", "mark", "guard", "root")
# The stat-buff statuses (G14 E2): a buff and its mirror for seven stats. They are kept apart from STATUSES on purpose: STATUSES also makes the enchantment keys
# (`<status>_resist`, `_on_hit`, ...), and "a chance to be made stronger on a hit" is not a thing gear says. `amount` is a share for attack, armour and ward
# (0.2 is 20% more or less) and points of chance for crit, dodge, hit and block (0.1 is ten more points). A buff may carry `applies_to` (blow, skill, spell) and
# `delivery` (melee, ranged): it then counts only for a blow of that kind (for a defence, only against one).
STAT_OF = {"attack_up": ("attack", 1), "attack_down": ("attack", -1), "crit_up": ("crit_chance", 1), "crit_down": ("crit_chance", -1),
           "dodge_up": ("dodge", 1), "dodge_down": ("dodge", -1), "hit_up": ("hit", 1), "hit_down": ("hit", -1),
           "armour_up": ("armour", 1), "armour_down": ("armour", -1), "ward_up": ("ward", 1), "ward_down": ("ward", -1),
           "block_up": ("block", 1), "block_down": ("block", -1),
           "thrift_up": ("thrift", 1), "thrift_down": ("thrift", -1),   # thrift (G14 T12): the share less mana the holder's spells cost (up), or more (down)
           "resist_up": ("resist", 1), "resist_down": ("resist", -1)}   # resist: the share of damage it shrugs off (scoped by `types`: "10% resistance to fire"); the damage-type resistances of gear and skills (`<type>_resist`) are separate and multiply with it
STAT_BUFFS = tuple(s for s in STAT_OF if s.endswith("_up"))
STAT_STATUSES = tuple(STAT_OF)
SCOPABLE = ("attack", "crit_chance", "crit_damage", "hit", "dodge", "block", "armour", "ward", "lifesteal", "thrift", "resist")  # the passive keys a skill may scope with `applies_to` / `delivery` / `types` / `foe_has`
SCOPE_PARAMS = ("applies_to", "delivery", "types", "foe_has")   # types: only a blow of one of these damage types; foe_has: only against a foe that holds one of these statuses (G14 T12)
ELEMENTS = ("fire", "ice", "lightning")
# The element statuses (G14 T12), kept out of STATUSES for the reason the stat statuses are. freeze: the holder loses its turns, like a petrify, and a foe frozen takes more from
# the blows that ask for it (`foe_has`); shock: each turn the holder may lose its action, with the chance its `amount` gives (config combat.shock_stun, and what a caster's
# `shock_stun` adds).
ELEMENT_STATUSES = ("freeze", "shock")
# What a status the holder was given does when it strikes (ON_HIT: its blow may give the status, with the chance `amount`) or is struck (ON_STRUCK: the one who struck it
# gets the status; `uses` ends it after that many times).
ON_HIT = {"burn_on_hit": "burn", "shock_on_hit": "shock"}
ON_STRUCK = {"burn_on_struck": "burn", "shock_on_struck": "shock", "slow_on_struck": "slow"}
# The passive keys of the element trees that are not scopable (read into the Combatant by `skills.arcane_effects`).
SHOWN_AMOUNT = ("infuse", "spell_dear", "next_hit_less", "thorns", "shock", *ON_HIT, *ON_STRUCK)   # the statuses whose tape entry carries their amount (and `type`, `uses`)
ELEMENT_KEYS = ("echo", "unstoppable", "skill_pierce", "refund_miss", "buff_power", "rally_attack", "no_delay",   # G14 T17: the Fighter tree
                "skill_dodge", "kill_hide", "start_hidden", "focus_last", "chain_free", "read_blade", "patient_hunter", "ranged_pierce", "counter_floor",   # G14 T18: the Rogue tree
                "ranged_armour_pierce", "area_cost", "patient_aim", "focus_shot", "finisher_pierce", "earthshaker", "immovable", "third_free",   # G14 T19: the Archer and Brawler trees
                "keep_back", "strip_guard", "set_power", "set_stagger", "aerial", "blood_spray", "kill_refund", "feast_double", "block_heal", "cover_chance", "block_low", "rally_stagger",   # G14 T20: the Pikeman, Reaver and Sentinel trees
                "block_to_hit", "skill_block", "frenzy", "beside_armour", "no_fear",
                "beside_block", "back_cover", "set_every",   # G14 T26: the Phalanx Spear and Phalanx Marshal
                "heal_power", "heal_ward", "ally_regen", "shepherd", "halo",   # G14 T21: the Cleric trees
                "buff_longer", "blind_longer", "fear_longer", "silence_longer", "root_longer", "charm_longer", "encore", "unnoticed", "confuse_on_miss", "miss_blind", "fear_exposed", "root_exposed",
                "control_exposed", "mirror_copies", "charm_hold", "control_land",   # G14 T16: the Enchanter family
                "shield_bonus", "interpose", "circle", "aegis_aura", "ward_reflect", "bastion", "retribution", "last_bastion", "steadfast", "max_hp",   # G14 T15: the Warder family
                "burn_longer", "freeze_longer", "shock_stun", "freeze_slowed", "burn_spread", "convergence", "cycle_cost", "twin_cast", "imbue_bonus", "spellstrike", "weaving", "mana_bonus", "debuff_longer", "misery", "ward_pierce", "mana_tide", *(f"{t}_pierce" for t in DAMAGE_TYPES))
EXTRA_PARAMS = ("uses", "type", "grow", "cap", "burst", "fear_on_break", "by", "to", "once")   # the optional fields of the arcane statuses (infuse: its element; grow and cap: a buff that rises each turn; burst: a shield that strikes when it breaks)
SOURCES = ("blow", "skill", "spell")
DELIVERIES = ("melee", "ranged")
# The turn-loop statuses (G14 T8), kept out of STATUSES for the reason the stat statuses are (it makes the enchantment keys). hidden: not a legal target of a
# single-target blow until it attacks (the blow it opens with does `amount` more; any attack from hiding ends it; an area blow still reaches it); last_stand: hit points
# cannot fall below 1 while it lasts; act_twice: acts twice in each round it is held at the round's start (the second action is the same turn: no second tick of damage
# over time, no second count-down); act_first / act_last: acts before everyone / after everyone (the next round on, from when it is gained); act_sooner / act_later:
# `amount` speed points more / fewer for the turn order only; rise (G14 E10, Phoenix): if the holder would fall, it does not: it rises once at `amount` of its best hit points
# (a share, 0 to 1) with its statuses cleared, and the status is gone.
# G14 T12: spell_free (the next spell costs no mana and cannot miss), spell_dear (the next spell costs `amount` more), spell_swift (the next spell takes no turn: its caster acts
# again at once); infuse (its blows and skills, not its spells, deal the element in `type` and `amount` more: fire, ice, lightning, or `weakest`: the one the foe resists least);
# evasive (the first blow aimed at the holder each round misses); next_hit_less (the next blow it takes does `amount` less); thorns (a melee blow at the holder costs the
# attacker `amount` times the holder's basic blow, in the element `type`, default fire); and the ON_HIT and ON_STRUCK statuses.
TURN_STATUSES = ("discord", "puppet", "decoy", "immune", "counter", "burden", "spell_wall", "invulnerable", "hidden", "last_stand", "act_twice", "act_first", "act_last", "act_sooner", "act_later", "rise", "steady", "asleep",
                 "spell_free", "spell_dear", "spell_swift", "infuse", "evasive", "next_hit_less", "thorns", "spells_free", "weaken_on_miss", "skills_free", "envenom", "feint", "crit_sure", "duel", "cover", "hail", "bullseye", "penance", "spears", "block_double", *ON_HIT, *ON_STRUCK)
# G14 T18: envenom (its skills poison what they land on), feint (its next skill cannot miss and is a critical blow; one use), crit_sure (its ranged skills are critical blows),
# duel (it and the foe named in `partner` can strike no one else, and no one else can strike either).
# G14 T14: spells_free (every spell costs no mana while it lasts: Abyssal Pact), weaken_on_miss (a blow that misses the holder, or is dodged, leaves its attacker weakened by `amount`
# for 2 turns: Shadow Mantle). The debuffs a Warlock counts (Feast of Misery, Hex Luck) and lengthens (Lingering Curse):
HARMFUL = ("weaken", "vulnerable", "slow", "blind", "root", "fear", "silence", "charm", "mark", "poison", "bleed", "burn")
DEBUFFS = (*HARMFUL, "stagger", "petrify", "freeze", "shock", "attack_down", "armour_down", "ward_down", "dodge_down", "hit_down", "crit_down", "block_down", "thrift_down", "resist_down")


def debuffs_on(c: "Combatant") -> int:
    """How many different debuffs a fighter carries (for Feast of Misery and Soul Rend)."""
    return sum(1 for k, v in c.status.items() if v["turns"] > 0 and status_name(k) in DEBUFFS) if c.status else 0


def _longer_of(arcane: dict) -> dict:
    """The turns more each status a fighter inflicts lasts (T12: burns and freezes; T14: every harmful status, Lingering Curse)."""
    out = {s: int(arcane[f"{s}_longer"]) for s in ("burn", "freeze", "blind", "fear", "silence", "root", "charm") if arcane.get(f"{s}_longer")}   # (T16: the Enchanter family's own: Phantasm, Tightened Bonds, Domination)
    if arcane.get("debuff_longer"):
        for s in HARMFUL:
            out[s] = out.get(s, 0) + int(arcane["debuff_longer"])
    return out
# The two stances (G14 T9), also kept out of STATUSES. They are made by an ability's `jump` and `set` keys, not by an effect, and they count down on their own rules, not
# at the end of the holder's turn. airborne: out of the fight and out of reach (no foe may pick it, an area blow misses it, no guard of its own steps in) until it lands on
# its own turn; `turns` is the holder's own turns left before it lands. set: the holder strikes the foe about to act (`every`: each foe, once a round; else the first, once);
# `turns` is the holder's turns it stands for, counted when the holder's turn begins.
# storm (G14 T12) is the third: a caster whose spell keeps striking (Ball Lightning, Storm Lord) holds it for the strikes still to come, one at the start of each of its turns.
STANCES = ("airborne", "set", "storm")
SELF_STATUSES = ("haste", "shield", "regenerate", *STAT_BUFFS, *TURN_STATUSES)  # a body part that gives one of these gives it to its holder, even when the trigger is a blow taken (not to whoever struck)
STACKING = ("burn", "poison")  # damage over time that builds up: each new application adds to the damage per turn


GUARD_PARAMS = ("for", "chance", "of")   # `of: target` in an ability's effect makes the caster the guard of whoever it targets (Guard Ally)
# G14 T16: the statuses that take a fighter's turn or its aim away. Immunity (`immune`, `to`: a list of them) turns them back; a foe that holds one is "controlled" (Will Breaker).
CONTROL = ("stagger", "petrify", "freeze", "shock", "charm", "fear", "root", "silence", "blind", "discord", "puppet", "act_later")
# T53, the control rework (docs/CONTROL_REWORK.md). stagger: the holder keeps its turn but acts last in the round and deals `combat.stagger_damage` less; fear: it keeps its turn but
# may only attack or defend (no skill, spell or scroll) and deals `combat.fear_damage` less; petrify: the one status that still takes the turn (and the holder takes `combat.petrify_taken`
# less damage, being stone). Freeze, shock (by its chance) and charm also take the turn. TURN_LOSERS are the four the safety net covers: a fighter that has lost its turn to one of
# them, with none of them left on it, is `steady` for its next turn and none of the four can land on it, so it is never robbed of two turns in a row. `asleep` (the den's sleepers) takes
# the turn like a petrify but is not under the net.
TURN_LOSERS = ("petrify", "freeze", "shock", "charm")
STATUS_WORDS = {"stagger": "staggered", "petrify": "petrified", "fear": "afraid", "freeze": "frozen", "shock": "shocked", "charm": "charmed", "silence": "silenced", "blind": "blinded", "root": "rooted",
                "slow": "slowed", "weaken": "weakened", "vulnerable": "exposed", "mark": "marked", "bleed": "bleeding", "burn": "burning", "poison": "poisoned", "steady": "steady", "asleep": "asleep"}
COUNTER_PARAMS = ("on", "uses", "crit")  # the optional parameters of the `counter` status (docs/EQUIPMENT_G11.md, 3.8)


def _apply_status(target: Combatant, status: str, turns: int, amount: float, **params) -> None:
    """A status lands. Landing it again refreshes its turns. Burn and poison stack their damage; the others keep the larger amount.
    `params` are the extra fields a status may carry (a counter's `on`, `uses` and `crit`); a fresh landing starts them afresh."""
    if status == "stagger" and target.ak.get("immovable") and target.stacks.get("combo", 0) >= int(target.ak["immovable"]):   # Immovable: with enough Combo it cannot be staggered
        return
    if status in TURN_LOSERS and target.status and _has(target, "steady"):   # the safety net: a fighter that has just lost a turn cannot lose the next
        return
    if target.status and status != "immune":   # an immunity the holder was given (Song of Courage, Oathbound, Iron Will): the status does not land
        for held, record in target.status.items():
            if record["turns"] > 0 and held.startswith("immune") and status in record.get("to", ()):
                return
    share = target.status_resist.get(status, 0.0)
    if share > 0:   # a worn piece may shrug the status off. The roll is drawn from the fight's own numbers (it takes nothing from the shared stream)
        target.resist_rolls += 1
        if (zlib.crc32(f"{target.key}:{status}:{target.resist_rolls}:{target.hp:.3f}".encode()) % 10000) / 10000 < share:
            return
    if status in STAT_OF:   # one record for each status and scope: in the same scope the stronger landing replaces and a weaker one only refreshes the turns
        key = status_key(status, params)
        current = target.status.get(key, {"turns": 0, "amount": 0.0})
        if current["turns"] > 0 and amount < current["amount"]:
            target.status[key] = {**current, "turns": max(current["turns"], turns)}
        else:
            target.status[key] = {"turns": max(current["turns"], turns), "amount": amount, **params}
        return
    key = status_key(status, params)
    current = target.status.get(key, {"turns": 0, "amount": 0.0})
    if status in STACKING:
        amount = current["amount"] + amount
    else:
        amount = max(current["amount"], amount)
    target.status[key] = {"turns": max(current["turns"], turns), "amount": amount, **params}


def status_key(status: str, params: dict | None = None) -> str:
    """The key a status is held under in `Combatant.status`: its name, and for a scoped stat status also its scope ("attack_up@spell", "crit_up@skill,spell/melee"),
    so two scopes of one stat are two records that hold at once. A status with no scope (every other status) is held under its name, as it always was."""
    params = params or {}
    if status in STAT_OF and (params.get("applies_to") or params.get("delivery") or params.get("types") or params.get("foe_has")):
        key = f"{status}@{','.join(sorted(params.get('applies_to') or ()))}/{','.join(sorted(params.get('delivery') or ()))}"
        if params.get("types") or params.get("foe_has"):   # a buff for one damage type, or against a foe that holds a status, is a record of its own (G14 T12)
            key += f"/{','.join(sorted(params.get('types') or ()))}/{','.join(sorted(params.get('foe_has') or ()))}"
        return key
    if status == "immune" and params.get("to"):   # one record for each set of statuses it covers
        return f"immune@{','.join(sorted(params['to']))}"
    if status == "guard" and params.get("for"):   # a guard of one ally (Guard Ally) is its own record, beside a guard of everyone
        return f"guard@{params['for']}"
    return status


def status_name(key: str) -> str:
    """The status a held-under key stands for ("attack_up@spell/" is attack_up)."""
    return key.partition("@")[0]


def holds_status(c: Combatant, eff: dict) -> bool:
    """Whether a fighter already holds the status an effect gives, in that effect's own scope."""
    return c.status.get(status_key(eff["status"], _params(eff)), {}).get("turns", 0) > 0


def guard_record(guard: Combatant, ally: Combatant) -> dict | None:
    """The record by which `guard` covers `ally`, or None: a guard of that ally in particular (Guard Ally) first, else a guard of everyone."""
    for key in (f"guard@{ally.key}", "guard"):
        record = guard.status.get(key)
        if record is not None and record["turns"] > 0:
            return record
    return None


def cover_record(guard: Combatant, ally: Combatant) -> dict | None:
    """What `guard_record` says, and for a fighter that holds the passive Cover, a standing guard of everyone that steps in with its own chance."""
    record = guard_record(guard, ally)
    if record is None and guard.ak.get("cover_chance"):
        return {"turns": 99, "chance": float(guard.ak["cover_chance"])}
    return record


def is_guard(c: Combatant) -> bool:
    """Whether a fighter guards anyone at all (a guard is not itself guarded)."""
    return any(record["turns"] > 0 and status_name(key) == "guard" for key, record in c.status.items())


def _keep_one(c: Combatant, before: float) -> None:
    """Last Stand: while the fighter holds `last_stand`, a blow or a tick that would take it below 1 hit point leaves it at 1 (it never rises, and one already below stays)."""
    if c.hp < 1.0 and _has(c, "last_stand"):
        c.hp = min(before, 1.0)


def clear_status(c: Combatant, status: str) -> bool:
    """A cleanse: the status goes, in every scope it is held in. Whether it was held."""
    keys = [k for k in c.status if status_name(k) == status]
    for k in keys:
        c.status.pop(k)
    return bool(keys)


def _params(eff: dict) -> dict:
    """The extra fields of a status effect as written in content: a counter's `on`, `uses` and `crit`, and a stat status's `applies_to` and `delivery`."""
    if eff.get("status") == "counter":
        return {k: eff[k] for k in COUNTER_PARAMS if k in eff}
    if eff.get("status") in STAT_OF:   # (a buff that rises each turn says `grow` and the `cap` it stops at)
        return {**{k: list(eff[k]) for k in SCOPE_PARAMS if eff.get(k)}, **{k: eff[k] for k in ("grow", "cap") if k in eff}}
    if eff.get("status") == "guard":   # who a guard covers (`for`: an ally's key; none is every ally) and how often it steps in (`chance`, 0 to 1; none is always)
        return {k: eff[k] for k in GUARD_PARAMS if k in eff and k != "of"}
    return {k: eff[k] for k in EXTRA_PARAMS if k in eff}


def _in_scope(scope: dict, source: str | None, delivery: str | None, dtype: str | None = None, foe: Combatant | None = None) -> bool:
    """Whether a scope (a scoped passive or a stat status: `applies_to`, `delivery`, `types` and `foe_has`, each empty or missing for any) covers a blow of this source, delivery
    and damage type, struck at (or by) this foe. `foe_has` asks that the foe hold one of the statuses; a read that names no foe is not covered by a scope that asks for one."""
    kinds, ways = scope.get("applies_to"), scope.get("delivery")
    if (kinds and source not in kinds) or (ways and delivery not in ways):
        return False
    kinds = scope.get("types")
    if kinds and dtype not in kinds:
        return False
    kinds = scope.get("foe_has")
    return not kinds or (foe is not None and any(_has(foe, s) for s in kinds))


def stat_mod(c: Combatant, key: str, source: str | None = "blow", delivery: str | None = None, dtype: str | None = None, foe: Combatant | None = None) -> float:
    """What the scoped passives and the stat statuses add to one stat (G14 E1 and E2) for a blow of this `source` (blow, skill, spell) and `delivery` (melee, ranged):
    the sum of the scoped passives that cover it, plus each buff and minus each mirror in force that covers it. Zero when the fighter holds none, and then the
    stat is read exactly as it always was. For an attacker the blow is its own; for a defender it is the blow it takes."""
    total = 0.0
    for entry in c.scoped:
        if entry["key"] == key and _in_scope(entry, source, delivery, dtype, foe):
            if entry.get("self_has") and not (any(_has(c, s) for s in entry["self_has"]) or (c.act.get("hidden") and "hidden" in entry["self_has"])):   # "while hidden" (Twilight): the holder holds the status, or the action counts as from hiding
                continue
            if entry.get("aimed_at_me") and (foe is None or foe.last_aim != c.key):   # against a foe whose last blow was aimed at the holder (Measure)
                continue
            if entry.get("area") and not c.act.get("area"):   # area skills only (Broad Arrows, Wide Spread, Saturation): the action under way reaches every foe
                continue
            if entry.get("ally_front") and not any(a is not c and a.hp > 0 and a.row == "front" for a in c.team):   # while an ally stands in the front row (Keep Distance)
                continue
            if entry.get("hp_below") and c.hp >= entry["hp_below"] * c.max_hp:   # while the holder is below a share of its hit points (Brawler's Grit)
                continue
            if entry.get("ally_beside") and not any(a is not c and a.hp > 0 and a.row == c.row for a in c.team):   # while an ally stands in the holder's row (Hold the Line)
                continue
            if entry.get("foe_acted") and (foe is None or foe.acted_in != c.now):   # against a foe that has already acted this round (Halberd Mastery)
                continue
            if entry.get("vs_row") and (foe is None or foe.row != entry["vs_row"]):   # against a foe in that row (Dragon's Reach: the back row)
                continue
            if entry.get("first_skill") and not c.act.get("first"):   # the first skill of the fight (Spearhead)
                continue
            if entry.get("foe_hp_below") and (foe is None or foe.hp >= entry["foe_hp_below"] * foe.max_hp):   # against a foe below a share of its hit points (Sentence)
                continue
            if entry.get("with_stack") and not c.stacks.get(entry["with_stack"]):   # while the holder holds any of a stack (Zeal: Devotion)
                continue
            if entry.get("foe_side") and (foe is None or foe.alignment != entry["foe_side"]):   # against a foe of that side (Her Chosen Foe: the side opposed to the holder's oath)
                continue
            total += entry["amount"] * c.stacks.get(entry["stack"], 0) if "stack" in entry else entry["amount"]
    for entry in c.aura_scoped:   # an ally's aura (Warlord's Presence), for as long as the ally stands
        if entry["key"] == key and entry["src"].hp > 0 and _in_scope(entry, source, delivery, dtype, foe):
            if entry.get("beside") and entry["src"].row != c.row:   # Phalanx: only the allies in the holder's row
                continue
            if entry.get("back") and c.row != "back":   # Unbroken Line: only the allies in the back row
                continue
            total += entry["amount"]
    if c.status:
        for held, record in c.status.items():   # every record of the stat's statuses, in each scope it is held in
            info = STAT_OF.get(held.partition("@")[0])
            if info is not None and info[0] == key and record["turns"] > 0 and _in_scope(record, source, delivery, dtype, foe):
                total += info[1] * record.get("amount", 0.0)
    return total


def _stat_entry(status: str, record: dict) -> dict:
    """One status as the tape writes it: its name and turns, and for a stat status its amount and scope."""
    status = status_name(status)
    entry = {"status": status, "turns": record["turns"]}
    if status == "guard":
        for k in ("for", "chance"):
            if k in record:
                entry[k] = record[k]
    if status == "set":
        entry["every"] = bool(record.get("every"))
    if status in SHOWN_AMOUNT:   # the arcane statuses say how much (the page's hover): a chance, a share, or the element
        entry["amount"] = round(record.get("amount", 0.0), 3)
        for k in ("type", "uses"):
            if k in record:
                entry[k] = record[k]
    if status in STAT_OF:
        entry["amount"] = round(record.get("amount", 0.0), 3)
        for k in SCOPE_PARAMS:
            if record.get(k):
                entry[k] = list(record[k])
    return entry


def stat_status_words(status: str, amount: float, scope: dict | None = None) -> str:
    """A stat status in words for the log: "attack up 20% (spells only)"."""
    key, sign = STAT_OF[status]
    shown = f"{amount * 100:.0f}%" if key in ("attack", "armour", "ward", "thrift", "resist") else f"{amount * 100:.0f} points"
    kinds = [{"blow": "basic attacks", "skill": "skills", "spell": "spells"}[k] for k in (scope or {}).get("applies_to", [])]
    ways = list((scope or {}).get("delivery", [])) + [f"{t} damage" for t in (scope or {}).get("types", [])]
    limit = " and ".join(kinds + ways)
    name = {"crit_chance": "critical chance", "hit": "chance to hit", "thrift": "spell cost", "resist": "resistance"}.get(key, key)
    return f"{name} {'up' if sign > 0 else 'down'} {shown}" + (f" ({limit} only)" if limit else "")


def gain_stacks(c: Combatant, name: str, n: int) -> None:
    """A fighter gains `n` of a stack (G14 E3), up to the most its passives allow. A stack it has no rule for is not built: a skill that gives one works only
    for someone whose tree has the passive that makes it. Nothing here draws a random number."""
    rule = c.stack_rules.get(name)
    if rule is not None and n > 0:
        c.stacks[name] = min(int(rule["max"]), c.stacks.get(name, 0) + n)
        c.built.add(name)   # (a stack that fades is kept by building: Inner Focus)


def gain_for(c: Combatant, event: str, source: str | None = None, dtype: str | None = None) -> None:
    """Every stack the fighter builds on this event ("hit": one of its blows, skills or spells landed; "kill": a foe fell to it; "heal": it mended an ally). A rule that names
    `applies_to` or `types` (Storm Surge: lightning spells) builds only from a blow of that source and damage type."""
    for name, rule in c.stack_rules.items():
        if rule.get(event, 0) > 0 and not isinstance(rule.get(event), str):
            if event == "hit" and ((rule.get("applies_to") and source not in rule["applies_to"]) or (rule.get("types") and dtype not in rule["types"])):
                continue
            gain_stacks(c, name, int(rule[event]))


def clear_for(c: Combatant, event: str) -> None:
    """Every stack whose rule ends on this event ("blow": the fighter made a basic blow, Momentum; "skill": it used a skill, Untouchable) goes back to nothing."""
    for name, rule in c.stack_rules.items():
        if rule.get("clear") == event and c.stacks.get(name):
            c.stacks[name] = 0


def stacks_view(c: Combatant) -> list:
    """The stacks a fighter can build, for the fighter card and the tape: [{"name", "n", "max"}], in name order. Empty for one that builds none."""
    return [{"name": name, "n": c.stacks.get(name, 0), "max": int(rule["max"])} for name, rule in sorted(c.stack_rules.items())]


def _spending(c: Combatant, spec: dict) -> int:
    """How many stacks a finisher (an ability with `stack_spend`: {"stack", "per_stack", "count": "all" or a number}) would spend now."""
    spend = spec.get("stack_spend")
    if not spend:
        return 0
    held = c.stacks.get(spend["stack"], 0)
    return held if spend.get("count", "all") == "all" else min(held, int(spend["count"]))


def spend_share(c: Combatant, spec: dict) -> float:
    """What a finisher would add to its power if it were used now: `per_stack` for each stack it would spend, so 0.35 and 4 held is 1.4. Changes nothing (the
    player's estimate and a foe's forecast read it)."""
    spent = _spending(c, spec)
    return float(spec["stack_spend"]["per_stack"]) * spent if spent else 0.0


def spend_stacks(c: Combatant, spec: dict) -> float:
    """A finisher spends its stacks and returns the share it adds to its power (`spend_share`). One that holds none spends none and adds nothing."""
    spent = _spending(c, spec)
    if not spent:
        return 0.0
    c.stacks[spec["stack_spend"]["stack"]] -= spent
    return float(spec["stack_spend"]["per_stack"]) * spent


def _armour_of(target: Combatant, source: str = "blow", delivery: str | None = None) -> float:
    """The armour a blow of this kind meets: its own, and what scoped passives and stat statuses add or take."""
    armour = target.armour
    mod = stat_mod(target, "armour", source, delivery)
    return max(0.0, armour * (1 + mod)) if mod else armour


def _ward_of(target: Combatant, source: str = "blow", delivery: str | None = None) -> float:
    ward = target.ward
    mod = stat_mod(target, "ward", source, delivery)
    return max(0.0, ward * (1 + mod)) if mod else ward


def _attack_scale(attacker: Combatant, source: str, delivery: str | None, dtype: str | None = None, foe: Combatant | None = None) -> float:
    """What the attacker's statuses and scoped passives make of its power: weakened, attack up or down, the opener from hiding."""
    scale = max(0.0, 1 - _amount(attacker, "weaken", 0.0))
    power = stat_mod(attacker, "attack", source, delivery, dtype, foe)   # a scoped passive or attack_up / attack_down
    if power:
        scale *= max(0.0, 1 + power)
    if attacker.status and _has(attacker, "hidden"):
        scale *= 1 + _amount(attacker, "hidden", 0.0)   # the opener from hiding
    return scale


def _control_cut(cfg: dict, attacker: Combatant) -> float:
    """What a staggered or frightened attacker's power is worth (T53): `combat.stagger_damage` and `combat.fear_damage` less, each while the status lasts. Basic attacks, skills and spells alike."""
    if not attacker.status:
        return 1.0
    scale = 1.0
    if _has(attacker, "stagger"):
        scale *= 1 - float(cfg.get("stagger_damage", 0.25))
    if _has(attacker, "fear"):
        scale *= 1 - float(cfg.get("fear_damage", 0.15))
    return scale


def _stone(cfg: dict, target: Combatant) -> float:
    """What a petrified fighter takes of a blow (T53): it is stone, so `combat.petrify_taken` less."""
    return 1 - float(cfg.get("petrify_taken", 0.30)) if target.status and _has(target, "petrify") else 1.0


def _after_defence(target: Combatant, raw: float, dtype: str, pierce: float = 0.0, source: str = "blow", delivery: str | None = None, ignore: float = 0.0, ward_ignore: float = 0.0) -> float:
    """What a blow of `raw` strength does to a target once armour (or ward) and resistances have had their say, before guards, shields and statuses.
    `pierce` is the share of the target's armour a physical blow ignores; `ignore` the share of the target's resistance to this damage type that the blow ignores (G14 T12: a spell, with the caster's `<type>_pierce`).
    `source` and `delivery` say what kind of blow it is, for a scoped armour or ward."""
    if dtype in PHYSICAL:
        armour = _armour_of(target, source, delivery)
        damage = max(1.0, raw - (armour * max(0.0, 1 - pierce) if pierce else armour))
    else:
        ward = _ward_of(target, source, delivery)
        damage = max(1.0, raw - ward * max(0.0, 1 - ward_ignore) if ward_ignore else raw - ward)
    keep = 1 - ignore   # what is left of a resistance after a blow that ignores part of it
    if target.status or target.scoped or target.aura_scoped:   # a resistance that is a buff, a scoped passive (Elemental Harmony: 10% resistance to the three elements) or an ally's aura (Halo)
        shrug = stat_mod(target, "resist", source, delivery, dtype)
        if shrug:
            damage *= max(0.0, 1 - shrug)
    damage *= max(0.0, 1 - target.resist.get(dtype, 0.0) * keep)  # gear that shrugs off a damage type
    if dtype == "poison":
        damage *= max(0.0, 1 - target.poison_resist)  # venom coated gear shrugs off part of a poison blow
    if dtype == "fire":
        damage *= max(0.0, 1 - target.fire_resist * keep)
    if dtype == "ice":
        damage *= max(0.0, 1 - target.cold_resist * keep)
    return damage


def hp_short(c: "Combatant", spec: dict) -> bool:
    """Whether an ability that is paid for in hit points (`hp_cost`, a share of the caster's best: a pact) is more than the caster can pay and stay standing."""
    return bool(spec.get("hp_cost")) and c.hp <= float(spec["hp_cost"]) * c.max_hp


def heal_score(c: "Combatant", spec: dict, allies: list, patient: "Combatant", below: float) -> float:
    """What a computer-played heal is worth, on the scale a damage ability is scored on (the damage it would do): the hit points it would really restore, and for
    an all-allies heal the total over everyone it reaches (each only up to what they are missing), times how hurt the most hurt ally is: 1 just under the share
    `below` where the CPU begins to mend, up to 3 for an ally at death's door. A full party is never a target (the caller offers a heal only when someone is below `below`)."""
    gift = ability_power(c, spec)
    reached = allies if spec["target"] == "all_allies" else [patient]
    restored = sum(min(gift, max(0.0, a.max_hp - a.hp)) for a in reached)
    share = max(0.0, patient.hp) / max(patient.max_hp, 1.0)
    return restored * (1.0 + 2.0 * max(0.0, min(1.0, (below - share) / below)))


def opener_ok(c: "Combatant", spec: dict) -> bool:
    """Whether an ability that asks for an opening (`opener`: the Rogue's Ambush) may be used now: on the fighter's first turn, or while it is hidden."""
    return not spec.get("opener") or c.turns <= 1 or _has(c, "hidden")


def spell_cost(c: Combatant, spec: dict) -> float:
    """The mana a fighter pays for an ability now (G14 T12). A spell costs its `mp`, less what its passives and statuses take off for its element (`thrift` scoped by
    `types`: 0.1 is a tenth less), less the share Elemental Cycle takes off a spell of another element than the last, more what Mana Tap adds (`spell_dear`), and nothing at all under
    `spell_free`. Anything that is not a spell costs its `mp`, and a fighter that holds none of these pays exactly the `mp`."""
    mp = spec["mp"]
    if spec.get("mp_all"):   # Final Genesis: the whole pool, and only from a full one (nothing makes it cheaper or free)
        return max(float(mp), c.mp_max)
    if not (c.scoped or c.status or c.cycle_cost or c.twin_cast or c.weaving or c.chain_free or c.ak.get("area_cost") or c.ak.get("third_free")):
        return mp
    if spec.get("spell") and c.status and _has(c, "spells_free"):   # Abyssal Pact: every spell is free while it lasts
        return 0.0
    if not spec.get("spell"):   # Blade Harmony: every skill is free while it lasts; Twin Cast: a skill right after a spell costs less
        if c.status and _has(c, "skills_free"):
            return 0.0
        if c.chain_free and c.last_skill_delivery == "melee" and ability_delivery(spec) == "ranged":   # Skirmish Shot: a ranged skill right after a melee skill costs nothing
            return 0.0
        if c.ak.get("third_free") and c.skills_used % 3 == 2:   # Way of the Fist: every third skill costs nothing
            return 0.0
        cost = round(mp * max(0.0, 1 - c.twin_cast), 2) if c.twin_cast and c.after_spell else mp
        if c.ak.get("area_cost") and spec.get("target") == "all_enemies":   # Barrage, Endless Quiver: an area skill costs less
            cost = round(cost * max(0.0, 1 - c.ak["area_cost"]), 2)
        return cost
    dtype = spec.get("type")
    if c.weaving and (c.spells_cast + 1) % c.weaving == 0:   # Spell Weaving: every third spell is free
        return 0.0
    mod = -stat_mod(c, "thrift", "spell", None, dtype)
    if c.cycle_cost and c.last_type and dtype in ELEMENTS and dtype != c.last_type:
        mod -= c.cycle_cost
    if c.status:
        if _has(c, "spell_free"):
            return 0.0
        if _has(c, "spell_dear"):
            mod += _amount(c, "spell_dear", 0.0)
    return round(mp * max(0.0, 1 + mod), 2) if mod else mp


def strike_estimate(cfg: dict, attacker: Combatant, target: Combatant, base: float, dtype: str, braced: bool | None = None, mod: float = 0.0,
                    source: str = "blow", delivery: str | None = None) -> dict:
    """What one blow is likely to do, for the player's turn (docs/COMBAT_FEEL.md): the chance to land it in percent (speed and dodge both count), the
    least and most it does when it lands (the blow's own spread, then armour, resistances, and the target's vulnerable, mark or bracing), and the
    chance of a critical. It draws no random number and changes nothing. A guard that may step in and a shield that may soak are not counted.
    `braced` (True or False) overrides whether the target is bracing, to ask both ways. `mod` is the change to the chance to hit from the rows (row_mod).
    `source` and `delivery` say what kind of blow it is (a basic blow's delivery is the attacker's), for the scoped buffs."""
    delivery = delivery or attacker.blow_delivery
    dtype, base = _infused(attacker, target, dtype, base, source)
    hit = _hit_chance(cfg, attacker, target, mod, source, delivery, dtype)
    dodge = _dodge_of(target, source, delivery)
    if dodge > 0 and not _has(target, "root"):
        hit *= 1 - dodge
    scale = _attack_scale(attacker, source, delivery, dtype, target) * _control_cut(cfg, attacker)

    def after(raw: float) -> float:
        damage = _after_defence(target, raw * scale, dtype, attacker.armour_pierce + (attacker.skill_pierce if source == "skill" else 0.0), source, delivery, attacker.pierce.get(dtype, 0.0) if attacker.pierce and source == "spell" else 0.0,
                           attacker.ward_pierce if attacker.ward_pierce and dtype == "void" and source == "spell" else 0.0)
        if _has(target, "vulnerable"):
            damage *= 1 + _amount(target, "vulnerable", cfg["vulnerable_share"])
        if _has(target, "penance"):   # Penance: the more the holder has attacked since, the more it takes
            record = target.status["penance"]
            damage *= 1 + record["amount"] * record.get("n", 0)
        if _has(target, "mark"):
            damage *= 1 + _amount(target, "mark", cfg["mark_share"])
        if target.defending if braced is None else braced:  # `braced` asks "and if the target braced (or did not)?"
            damage *= cfg["defend_share"]
        return damage * _stone(cfg, target)

    low, high = after(base * (1 - cfg["variance"])), after(base * (1 + cfg["variance"]))
    return {"hit": int(round(hit * 100)), "lo": max(1, int(round(low))), "hi": max(1, int(round(high))), "crit": int(round(_crit_of(attacker, source, delivery, dtype, target) * 100))}


def calc_view(cfg: dict, c: Combatant, foes: list) -> dict:
    """The numbers on an ally's card in the fight (T30), as they stand now, buffs and debuffs in: the basic attack's power, armour, ward, dodge, critical chance,
    speed, and the chance to hit a foe that stands (the mean over them, as the player's own estimate reads it). Each is read by the same functions the fight and the
    estimate use; none is a new formula."""
    delivery = c.blow_delivery
    hits = [strike_estimate(cfg, c, f, c.attack, c.attack_type)["hit"] for f in foes if f.hp > 0]
    return {"attack": round(c.attack * _attack_scale(c, "blow", delivery, c.attack_type) * _control_cut(cfg, c), 1), "armour": round(_armour_of(c, "blow", None), 1),
            "ward": round(_ward_of(c, "blow", None), 1), "dodge": int(round(_dodge_of(c, "blow", None) * 100)),
            "crit": int(round(_crit_of(c, "blow", delivery, c.attack_type) * 100)), "speed": round(_speed(c, cfg), 1),
            "hit": int(round(sum(hits) / len(hits))) if hits else None}


def _dodge_of(target: Combatant, source: str, delivery: str | None) -> float:
    """The chance a target dodges a blow of this kind: its own, and what scoped passives and stat statuses add or take (never below nothing)."""
    mod = stat_mod(target, "dodge", source, delivery)
    return max(0.0, target.dodge + mod) if mod else target.dodge


def _block_of(target: Combatant, source: str, delivery: str | None) -> float:
    mod = stat_mod(target, "block", source, delivery)
    chance = max(0.0, target.block + mod) if mod else target.block
    if chance and target.ak.get("block_low") and target.hp < target.ak["block_low"] * target.max_hp:   # Last Stand: nearly down, the shield stops twice as often
        chance *= 2
    if chance and target.status and _has(target, "block_double"):   # Unbreakable Wall: the shield stops twice as often
        chance *= 2
    return min(1.0, chance)


def _infused(attacker: Combatant, target: Combatant, dtype: str, base: float, source: str) -> tuple:
    """A fighter that holds `infuse` strikes with the element the status names, for `amount` more, with its blows and skills (not its spells): (damage type, base power).
    `weakest` is the element (fire, ice or lightning) the target resists least. Anyone else's blow comes back as it was."""
    if not attacker.status or source == "spell" or not _has(attacker, "infuse"):
        return dtype, base
    record = attacker.status["infuse"]
    kind = record.get("type", "fire")
    if kind == "weakest":
        kind = min(ELEMENTS, key=lambda e: (target.resist.get(e, 0.0) + (target.fire_resist if e == "fire" else target.cold_resist if e == "ice" else 0.0), ELEMENTS.index(e)))
    return kind, base * (1 + record.get("amount", 0.0) + attacker.imbue_bonus)


def _crit_of(attacker: Combatant, source: str, delivery: str | None, dtype: str | None = None, foe: Combatant | None = None) -> float:
    """The chance a blow of this kind is a critical."""
    mod = stat_mod(attacker, "crit_chance", source, delivery, dtype, foe)
    return max(0.0, attacker.crit_chance + mod) if mod else attacker.crit_chance


def _rank(c: Combatant, cfg: dict) -> tuple:
    """Where a fighter stands in the turn order: those with an opening strike (gear trait `first_strike`, round 1 only) or `act_first` first, those with `act_last` last,
    and in between the fastest (`act_sooner` and `act_later` shift the speed for this alone), then by key."""
    frenzy = 10.0 if c.ak.get("frenzy") and c.stacks.get("bloodlust", 0) >= c.ak["frenzy"] else 0.0   # Frenzy: with enough Bloodlust it acts sooner
    if not c.status:
        return (not c.opening, -(_speed(c, cfg) + frenzy), c.key)
    tier = 2 if _has(c, "stagger") else 0 if c.opening or _has(c, "act_first") else 2 if _has(c, "act_last") else 1   # staggered: last of all (T53). Act first / last: before / after everyone (opening and act_first share the first tier)
    return (tier, -(_speed(c, cfg) + frenzy + _amount(c, "act_sooner", 0.0) - _amount(c, "act_later", 0.0)), c.key)


def _speed(c: Combatant, cfg: dict) -> float:
    speed = c.speed
    if _has(c, "haste"):
        speed *= 1 + cfg["haste_share"]
    if _has(c, "slow"):
        speed *= 1 - cfg["slow_share"]
    return speed


def flee_chance(cfg: dict, actor: Combatant, enemies: list[Combatant]) -> float:
    """The chance that a controlled fighter's call to retreat gets the party away: config combat.flee `base`, plus `per_speed_point` for each point of the fighter's own
    speed above the fastest foe still standing (below it, minus), kept between `min` and `max`. A computer party's retreat is its own rule (flee_base) and does not roll this."""
    k = cfg.get("flee") or {"base": 1.0, "per_speed_point": 0.0, "min": 1.0, "max": 1.0}
    fastest = max((_speed(f, cfg) for f in enemies if f.hp > 0), default=0.0)
    chance = float(k["base"]) + float(k["per_speed_point"]) * (_speed(actor, cfg) - fastest)
    return max(float(k["min"]), min(float(k["max"]), chance))


def _hit_chance(cfg: dict, attacker: Combatant, target: Combatant, mod: float = 0.0, source: str = "blow", delivery: str | None = None, dtype: str | None = None) -> float:
    chance = cfg["hit_base"] + cfg["hit_per_speed"] * (_speed(attacker, cfg) - _speed(target, cfg))
    if _has(attacker, "blind"):
        chance -= cfg["blind_penalty"] * (1 - attacker.blind_resist)
    chance += attacker.hit_bonus  # a weapon that finds its mark (gear trait `hit`)
    if attacker.ak.get("block_to_hit"):   # Iron Advance: the shield's chance to stop a blow is added to the chance to land one
        chance += _block_of(attacker, source, delivery or attacker.blow_delivery)
    scoped = stat_mod(attacker, "hit", source, delivery or attacker.blow_delivery, dtype, target)  # scoped passives and hit_up / hit_down
    if scoped:
        chance += scoped
    chance += mod  # the rows (row_mod): a back-row target is harder to hit while the front row stands
    return max(cfg["hit_min"], min(cfg["hit_max"], chance))


def fire_mutation_triggers(attacker: Combatant, target: Combatant, landed: float, rng) -> None:
        """Mutation triggers from one blow: what the blow does to whoever lands it and whoever takes it."""
        for spec in attacker.mutations:
            trig = spec.get("trigger")
            if trig == "on_hit_landed" and rng.random() < spec.get("chance", 1.0):
                _apply_status(target, spec["status"], int(spec.get("turns", 3)), float(spec.get("amount", 1.0)))
            if trig == "first_hit_landed" and "first_hit_landed" not in attacker.triggered and rng.random() < spec.get("chance", 1.0):
                attacker.triggered.add("first_hit_landed")
                _apply_status(target, spec["status"], int(spec.get("turns", 1)), float(spec.get("amount", 1.0)))
        for spec in target.mutations:
            trig = spec.get("trigger")
            if trig == "on_hit_taken" and rng.random() < spec.get("chance", 1.0):
                _apply_status(target if spec["status"] in SELF_STATUSES else attacker, spec["status"], int(spec.get("turns", 3)), float(spec.get("amount", 1.0)))
            if trig == "half_health" and "half_health" not in target.triggered and target.hp <= target.max_hp / 2:
                target.triggered.add("half_health")
                _apply_status(target, spec["status"], int(spec.get("turns", 3)), float(spec.get("amount", 1.0)))


def _publish_order(live: dict, fighters: list[Combatant], cfg: dict, acting_key: str) -> None:
    """The whole fight's turn order for the page's timeline: who is acting, who acts after them this round, and the order
    the next round will run in (speed decides it, so the same ranking holds until someone falls or is hasted or slowed)."""
    ranked = sorted((f for f in fighters if f.hp > 0), key=lambda f: _rank(f, cfg))
    keys = [f.key for f in ranked]
    live["acting"] = acting_key
    live["order"] = [{"key": f.key, "name": f.name, "side": f.side} for f in ranked]
    live["after_acting"] = keys[keys.index(acting_key) + 1:] if acting_key in keys else []
    live["next_round"] = keys


class _Tape:
    """A fight written down as structured events, next to the text log (docs/COMBAT_FEEL.md). It only reads the fight: it draws no random number
    and changes no fighter, so a fight that is recorded plays out exactly as one that is not. With events None (no live dict) every call is a no-op.

    Events go in `live["events"]`, each a dict with a "seq" (its place in the list) and a "round" (0 before the first):
      lineup       {rules: {stagger_damage, fear_damage, petrify_taken}, fighters: [{key, name, side, level, rank, hp, max_hp, mp, mp_max, order, power, status}], kind?, where?, scene?}   everyone, before anyone moves.
                   When the caller says so (live["kind"], live["where"], live["scene"]): "wild" or "room", a place line, and the lines that announced the fight
      round_start  {order: [keys]}                       the order the round will run in
      turn         {actor, name, side, action, id, label, targets: [{key, name, side, result, amount, crit, guarded_for, fell, healed,
                    statuses, hp_after, max_hp, status_after}], mp_after, actor_after}   one action. action: blow, ability, brace, potion,
                    retreat, retreat_failed (rooted), flee_failed (the foe named in id/label cut off the retreat; the turn is used), petrified, frozen, shocked, charmed, asleep (the turn is lost; afraid is a status, the turn is a blow or a brace). result: hit, crit, miss, dodge, block, heal, status, counter; fell: the target went down.
                    A fighter who struck the actor back (a counter) is not a target of the action: the actor's own entry carries it, with `countered`
                    (the damage the actor took from counters) and `countered_by` (the keys); its result is "counter" unless the actor was also a target
      tick         {actor, status, amount, heal, hp_after, max_hp, fell}   damage over time, or regeneration (heal true), at the start of a turn
      intent       {actor, name, side, action, id, label, targets: [keys], why, estimates: [{key, hit, lo, hi, braced_lo, braced_hi}]}   a foe's next move, said
                   aloud: written when it is decided (before the first round, then at the end of that foe's last turn) and carried out on its next turn unless it
                   has lost the turn (petrified, frozen, shocked, charmed, asleep) or the target has fallen. An afraid foe's plan is rewritten to a basic attack or a brace. why: boss, far_above or big_ability. estimates: what it would do to each target, braced or not
      round_end    {damage: {party, foes}}               what each side's blows did this round
      end          {winner, rounds, loot?}               loot: what the foes that fell left, by item
    A target is written once per action, with the hit points and statuses it has after the whole action."""

    def __init__(self, events, fighters, fallen, live: dict | None = None):
        self.events = events
        self.about = {k: live[k] for k in ("kind", "where", "scene") if live and live.get(k)}
        self.fighters = {f.key: f for f in fighters}
        self.fallen = fallen
        self.cur = None
        self.round = 0
        self.dealt = {"party": 0.0, "foes": 0.0}
        self.cfg = None          # (set at the line-up) the combat config, for the cards' numbers
        self.calc_seen: dict = {}   # each ally's last written numbers: an event carries only those that changed

    def _calc(self, f) -> dict:
        return calc_view(self.cfg, f, [x for x in self.fighters.values() if x.side != f.side and x.hp > 0])

    def _calc_delta(self) -> dict:
        """The numbers on the cards of the allies whose numbers are not what the last event said (a buff, a debuff, a foe that fell)."""
        out = {}
        for k, f in self.fighters.items():
            if f.side == "party":
                now = self._calc(f)
                if self.calc_seen.get(k) != now:
                    out[k] = self.calc_seen[k] = now
        return out

    def _add(self, event: dict) -> None:
        if self.cfg is not None and event.get("type") in ("turn", "tick", "summon", "round_end"):
            delta = self._calc_delta()
            if delta:
                event["calc"] = delta
        event["seq"] = len(self.events)
        event["round"] = self.round
        self.events.append(event)  # complete before it is added: a reader on another thread never sees half of one

    @staticmethod
    def _status(f) -> list:
        return [_stat_entry(s, v) for s, v in f.status.items() if v["turns"] > 0]

    def lineup(self, cfg: dict) -> None:
        if self.events is None:
            return
        order = sorted((f for f in self.fighters.values() if f.hp > 0), key=lambda f: _rank(f, cfg))
        self.cfg = cfg
        for f in order:
            if f.side == "party":
                self.calc_seen[f.key] = self._calc(f)
        self._add({**{k: (list(v) if isinstance(v, (list, tuple)) else v) for k, v in self.about.items()}, "type": "lineup", "rules": {"stagger_damage": float(cfg.get("stagger_damage", 0.25)), "fear_damage": float(cfg.get("fear_damage", 0.15)), "petrify_taken": float(cfg.get("petrify_taken", 0.30))}, "fighters": [
            {"key": f.key, "name": f.name, "side": f.side, "level": f.level, "rank": f.rank, "hp": round(f.hp, 1), "max_hp": round(f.max_hp, 1),
             "mp": round(f.mp, 1), "mp_max": round(f.mp_max, 1), "order": i + 1, "power": round(f.max_hp * max(f.attack, 0.1), 2),
             "status": self._status(f), **({"marks": [dict(m) for m in f.marks]} if f.marks else {}), **_line_field(f), **_kind_field(f), **_art_field(f), **_stacks_field(f),
             **({"row": "back"} if f.row == "back" else {}), **({"calc": self.calc_seen[f.key]} if f.side == "party" else {})} for i, f in enumerate(order)]})

    def summoned(self, caller, made: list) -> None:
        """Creatures called into the fight: {type summon, actor, fighters: [the same record a lineup gives]}. (The page draws them from this: T12.)"""
        for f in made:   # they are fighters of this tape from now on, and nothing the action did before they came is theirs to settle
            self.fighters[f.key] = f
            if self.cur is not None:
                self.cur["hp"][f.key] = f.hp
                self.cur["status"][f.key] = {}
        if self.events is None:
            return
        self._add({"type": "summon", "actor": caller.key, "name": caller.name, "side": caller.side, "fighters": [
            {"key": f.key, "name": f.name, "side": f.side, "level": f.level, "rank": f.rank, "hp": round(f.hp, 1), "max_hp": round(f.max_hp, 1),
             "mp": round(f.mp, 1), "mp_max": round(f.mp_max, 1), "status": self._status(f), **_line_field(f), **_kind_field(f), **_art_field(f), **_stacks_field(f), **({"row": "back"} if f.row == "back" else {})} for f in made]})

    def round_start(self, n: int, cfg: dict) -> None:
        if self.events is None:
            return
        self.round = n
        order = sorted((f for f in self.fighters.values() if f.hp > 0), key=lambda f: _rank(f, cfg))
        self.dealt = {"party": 0.0, "foes": 0.0}
        self._add({"type": "round_start", "order": [f.key for f in order]})

    def round_end(self) -> None:
        if self.events is None:
            return
        self._add({"type": "round_end", "damage": {s: round(v, 1) for s, v in self.dealt.items()}})

    def end(self, winner: str, rounds: int, loot: dict | None = None) -> None:
        if self.events is None:
            return
        event = {"type": "end", "winner": winner, "rounds": rounds}
        if loot:
            event["loot"] = {item: round(qty, 2) for item, qty in loot.items()}
        self._add(event)

    def begin(self, actor, action: str, ident: str | None = None, label: str | None = None, **extra) -> None:
        """An action starts: what everyone's hit points and statuses are now, to tell what it changed. `extra` goes on the written event (`landing`: a Jump's landing;
        `reaction`: a Set strike, made before a foe acts)."""
        if self.events is None:
            return
        self.cur = {"actor": actor, "action": action, "id": ident, "label": label or action, "extra": extra, "targets": {},
                    "hp": {k: f.hp for k, f in self.fighters.items()},
                    "status": {k: {s: v["turns"] for s, v in f.status.items()} for k, f in self.fighters.items()},
                    "fallen": len(self.fallen)}

    def _target(self, f) -> dict:
        t = self.cur["targets"]
        if f.key not in t:
            t[f.key] = {"key": f.key, "name": f.name, "side": f.side, "result": "hit"}
        return t[f.key]

    def hit(self, target, result: str, amount: float = 0.0, guarded_for=None) -> None:
        """A blow at a target: how it went (hit, crit, miss, dodge), and what it did."""
        if self.events is None or self.cur is None:
            return
        t = self._target(target)
        t["result"] = result
        if amount:
            t["amount"] = round(amount, 1)
        if guarded_for is not None:
            t["guarded_for"] = guarded_for.key

    def revived(self, target) -> None:
        """A fighter that had fallen, or was about to, is on its feet (G14 E10): its entry says `revived`, and a page that showed it down shows it up."""
        if self.events is None or self.cur is None:
            return
        self._target(target)["revived"] = True

    def counter(self, holder, victim, amount: float) -> None:
        """A counter: `holder` struck back at `victim` (the one whose action it is) for `amount`. The victim's entry says how much (`countered`) and by whom."""
        if self.events is None or self.cur is None:
            return
        new = victim.key not in self.cur["targets"]
        t = self._target(victim)
        if new:
            t["result"] = "counter"
        t["countered"] = round(t.get("countered", 0.0) + amount, 1)
        t.setdefault("countered_by", []).append(holder.key)
        self.dealt[holder.side] += amount

    def settle(self) -> None:
        """The action is done: what it left on each fighter (a heal, a status, a fall), before the turn's statuses count down."""
        cur = self.cur
        if self.events is None or cur is None:
            return
        for key, f in self.fighters.items():
            before = cur["status"][key]
            gained = [_stat_entry(s, v) for s, v in f.status.items() if v["turns"] > before.get(s, 0)]
            healed = f.hp - cur["hp"][key]
            fell = key in self.fallen[cur["fallen"]:]
            if not (gained or healed > 1e-9 or fell or key in cur["targets"]):
                continue
            new = key not in cur["targets"]
            t = self._target(f)
            if new:
                t["result"] = "heal" if healed > 1e-9 else "status"
            if gained:
                t["statuses"] = gained
            if healed > 1e-9:
                t["healed"] = round(healed, 1)
            if fell:
                t["fell"] = True

    def seal(self) -> None:
        """The turn is over (its statuses have counted down): write the action with each target's state after it."""
        cur = self.cur
        if self.events is None or cur is None:
            return
        self.cur = None
        actor = cur["actor"]
        targets = []
        for t in cur["targets"].values():
            f = self.fighters[t["key"]]
            t["hp_after"], t["max_hp"], t["status_after"] = round(f.hp, 1), round(f.max_hp, 1), self._status(f)
            if f.stack_rules:
                t["stacks_after"] = stacks_view(f)
            if t["result"] in ("hit", "crit"):
                self.dealt[actor.side] += t.get("amount", 0.0)
            targets.append(t)
        self._add({"type": "turn", "actor": actor.key, "name": actor.name, "side": actor.side, "action": cur["action"], "id": cur["id"],
                   "label": cur["label"], **cur["extra"], "targets": targets, "mp_after": round(actor.mp, 1),
                   "actor_after": {"hp": round(actor.hp, 1), "max_hp": round(actor.max_hp, 1), "mp": round(actor.mp, 1),
                                   "mp_max": round(actor.mp_max, 1), "status": self._status(actor), **_stacks_field(actor)}})

    def intent(self, c, plan: dict, label: str, why: str, targets: list, estimates: list) -> None:
        if self.events is None:
            return
        self._add({"type": "intent", "actor": c.key, "name": c.name, "side": c.side, "action": plan["kind"], "id": plan["id"], "label": label,
                   "targets": [t.key for t in targets], "why": why, "estimates": estimates})

    def tick(self, c, status: str, amount: float, heal: bool = False) -> None:
        if self.events is None:
            return
        self._add({"type": "tick", "actor": c.key, "name": c.name, "side": c.side, "status": status, "amount": round(amount, 1), "heal": heal,
                   "hp_after": round(c.hp, 1), "max_hp": round(c.max_hp, 1), "fell": c.hp <= 0})


def fight(content, rng, party: list[Combatant], foes: list[Combatant], can_flee: bool = True,
          controllers: dict | None = None, live: dict | None = None) -> Result:
    """Run a fight to the end. Returns what happened; changes nothing in the world.

    controllers maps a fighter's key to a function that chooses that fighter's action on their turn (the player layer).
    It is called as controller(actor, allies, enemies) and returns ("ability", ability_id, target), ("blow", target),
    ("brace",) or ("retreat",). A fighter without a controller is run by the CPU, as before. live, if given, is a dict
    with a "log" list and a "round" that the fight keeps up to date, so a viewer can follow it while it runs."""
    controllers = controllers or {}
    cfg = _cfg(content)
    fighters = party + foes
    summoned_keys: set = set()   # fighters called in mid-fight (summon): they fight but are not in the result
    for f in fighters:
        f.opening = f.first_strike   # a fighter with an opening strike acts before the others in round 1
    log: list[str] = live["log"] if live is not None else []  # a live fight writes its log as it goes
    fallen: list[str] = []
    potions_used: dict[str, int] = {}
    abilities_used: dict[str, int] = {}
    scrolls_used: dict[str, dict[str, int]] = {}
    killers: dict[str, str] = {}
    loot: dict[str, float] = {}
    rounds = 0
    fled = False
    tape = _Tape(live.setdefault("events", []) if live is not None else None, fighters, fallen, live)  # the structured events, beside the log
    for fighter in fighters:  # battle-start mutations take hold before anyone acts
        for spec in fighter.mutations:
            if spec.get("trigger") == "battle_start" and rng.random() < spec.get("chance", 1.0):
                _apply_status(fighter, spec["status"], int(spec.get("turns", 3)), float(spec.get("amount", 1.0)))
                log.append(f"{fighter.name} starts the battle {spec['status']}.")
    for fighter in fighters:   # an ally's aura of skill attack (Warlord's Presence) reaches every one of its side, itself too, while it stands
        fighter.aura_scoped = [{"key": "attack", "amount": source.rally, "applies_to": ("skill",), "delivery": (), "src": source}
                               for source in fighters if source.rally and source.side == fighter.side]
    for fighter in fighters:   # who stands beside each fighter (Keep Distance reads the front row)
        fighter.team = [f for f in fighters if f.side == fighter.side]
    for fighter in fighters:   # Phalanx: the allies beside the holder (in its row) have more armour while it stands
        fighter.aura_scoped += [{"key": "armour", "amount": source.ak["beside_armour"], "applies_to": (), "delivery": (), "src": source, "beside": True}
                                for source in fighters if source.ak.get("beside_armour") and source.side == fighter.side and source is not fighter]
    for fighter in fighters:   # Marshal's Line: the allies beside the holder (in its row) also block more often while it stands
        fighter.aura_scoped += [{"key": "block", "amount": source.ak["beside_block"], "applies_to": (), "delivery": (), "src": source, "beside": True}
                                for source in fighters if source.ak.get("beside_block") and source.side == fighter.side and source is not fighter]
    for fighter in fighters:   # Unbroken Line: the holder's allies in the back row take less damage from melee blows while it stands
        fighter.aura_scoped += [{"key": "resist", "amount": source.ak["back_cover"], "applies_to": (), "delivery": ("melee",), "src": source, "back": True}
                                for source in fighters if source.ak.get("back_cover") and source.side == fighter.side and source is not fighter]
    for fighter in fighters:   # Halo: every ally of the holder, itself too, takes less damage while it stands
        fighter.aura_scoped += [{"key": "resist", "amount": source.ak["halo"], "applies_to": (), "delivery": (), "src": source}
                                for source in fighters if source.ak.get("halo") and source.side == fighter.side]
    for fighter in fighters:   # the Shadow Lord's Veil: the fight begins with the holder hidden, until it acts
        if fighter.start_hidden:
            _apply_status(fighter, "hidden", 1, 0.0)
            log.append(f"{fighter.name} begins the fight in hiding.")
    tape.lineup(cfg)
    def seated() -> bool:
        """A player is on their feet in this fight: the retreat is theirs to call, and the computer members of the party follow. (One who is down cannot call it.)"""
        return any(f.key in controllers and f.hp > 0 for f in party)

    covering: set = set()   # archers whose covering shot is in the air (a shot answers no shot)
    revealed: set = set()   # fighters that have attacked from hiding this action: their `hidden` ends when the action does
    bonus_now: set = set()  # fighters on the second action of an act-twice round: the same turn, so nothing counts down again
    swift_pending: set = set()   # fighters whose last spell took no turn (spell_swift): they act again as the action ends
    queue: list = []             # the turns still to run this round, as (fighter, is the second action) pairs
    took_turn: set = set()  # fighters that have taken their first action this round (a second one comes only after that)
    deferred: set = set()   # staggered fighters already moved to the back of this round's queue (T53)
    begun: set = set()      # fighters whose turn has begun this round (its tick of damage over time is done), for one put back by a stagger
    relay: dict = {}        # side -> (share, key of the one who called it): Press the Attack, the next ally to act deals that share more
    struck: dict = {}  # the last blow's target once a guard has stepped in, and who it was aimed at (read by the tape)

    def sides(c: Combatant):
        """Allies and enemies of a fighter (a charmed fighter stays on its own side: it loses its turns)."""
        return (party, foes) if c.side == "party" else (foes, party)   # (G14 T16: a charmed fighter no longer fights for the other side; it loses its turns, `charm` below)

    def duel_partner(c: Combatant) -> str | None:
        """The key of the fighter `c` is in a duel with (Perfect Duel), or None. The duel ends when the pair has fallen or has run its turns."""
        record = c.status.get("duel") if c.status else None
        if record is None or record["turns"] <= 0:
            return None
        other = next((f for f in fighters if f.key == record.get("partner")), None)
        if other is None or other.hp <= 0:
            c.status.pop("duel", None)
            return None
        return record["partner"]

    def duel_blocked(a: Combatant, t: Combatant) -> bool:
        """Whether a duel forbids `a` to strike `t`: either is in a duel with another."""
        if not (a.status or t.status):
            return False
        pa, pt = duel_partner(a), duel_partner(t)
        return (pa is not None and t.key != pa) or (pt is not None and a.key != pt)

    def taunted(enemies: list[Combatant], by: Combatant | None = None) -> list[Combatant]:
        """The enemies a fighter may attack: if any of them taunts, only the taunters (a blow that ignores guards may pick anyone)."""
        pool = _alive(enemies)
        if any(e.status for e in pool):   # a fighter in the air is no legal target at all; a hidden one no legal target of a single-target blow (unless nothing else stands)
            pool = [e for e in pool if not _has(e, "airborne")]
            pool = [e for e in pool if not _has(e, "hidden")] or pool
        if by is not None and (by.status or any(e.status for e in pool)):   # in a duel a fighter may strike only its pair (the blow of anyone else is turned aside in `strike`)
            held = [e for e in pool if not duel_blocked(by, e)]
            if len(held) != len(pool):
                return held
        if by is not None and by.ignore_guard:
            return pool
        taunting = [e for e in pool if _has(e, "taunt")]
        if taunting:
            return taunting
        return [e for e in pool if not e.unnoticed] or pool   # Unnoticed: chosen last while another stands

    def effect_numbers(attacker: Combatant, eff: dict) -> tuple:
        """The turns and amount an effect lands with when `attacker` inflicts it: its own, and what the attacker's passives add (burns and freezes that last longer, a shock
        that costs the turn more often). An attacker with none of them gives the numbers as written."""
        turns, amount = int(eff["turns"]), float(eff.get("amount", 0.0))
        if attacker.longer:
            turns += attacker.longer.get(eff["status"], 0)
        if eff["status"] == "shock":
            amount = (amount or float(cfg.get("shock_stun", 0.25))) + attacker.shock_stun
        return turns, amount

    def inflict(attacker: Combatant, target: Combatant, status: str, turns: int, amount: float | None) -> None:
        """A status an attacker's blessing or ward gives (on a hit, or to whoever struck): a burn is a quarter of the attacker's own blow a turn, a shock costs the turn by the config share
        (and what the attacker's passives add), a slow is the usual 20%, a freeze has no amount. The attacker's longer statuses count."""
        if amount is None:
            amount = {"burn": max(1.0, 0.25 * attacker.attack), "shock": float(cfg.get("shock_stun", 0.25)), "slow": 0.2}.get(status, 0.0)
        eff = {"status": status, "turns": turns, "amount": amount}
        turns, amount = effect_numbers(attacker, eff)
        _apply_status(target, status, turns, amount)

    def take_hit(target: Combatant, amount: float, attacker: Combatant | None = None, redirect: bool = True) -> float:
        """Damage lands. A guard on the same side takes it instead. Vulnerable and mark add to it. A shield absorbs
        first, then the rest lands on hit points. A bracing fighter takes less. A counter (`redirect` False) is not taken by a guard."""
        allies = party if target.side == "party" else foes
        guards = [a for a in _alive(allies) if a is not target and not _has(a, "airborne") and cover_record(a, target) is not None] if redirect and not (attacker is not None and attacker.ignore_guard) else []
        aimed = target
        if guards and not is_guard(target):
            guard = None
            for candidate in guards:   # the first guard that covers this ally and steps in (a `chance` below 1 is rolled; a guard with none draws nothing)
                chance = cover_record(candidate, target).get("chance", 1.0)
                if chance >= 1.0 or rng.random() < chance:
                    guard = candidate
                    break
            if guard is not None:
                log.append(f"{guard.name} takes the attack aimed at {target.name}.")
                target = guard
        if redirect and target is aimed and amount > 0 and not (attacker is not None and attacker.ignore_guard):   # Interpose: once a fight, an ally takes the blow that would fell this one
            mates = sorted((a for a in _alive(allies) if a is not target and a.interpose and "interpose" not in a.triggered and not _has(a, "airborne")), key=lambda a: a.key)
            if mates and target.hp > 0:
                est = amount * (1 + _amount(target, "vulnerable", cfg["vulnerable_share"])) * (1 + _amount(target, "mark", cfg["mark_share"])) * (cfg["defend_share"] if target.defending else 1.0) * _stone(cfg, target)
                if _has(target, "shield"):
                    est -= _amount(target, "shield", 0.0)
                if est >= target.hp:
                    mates[0].triggered.add("interpose")
                    log.append(f"{mates[0].name} steps in front of {target.name} and takes the fatal attack.")
                    target = mates[0]
        struck["to"], struck["aimed"] = target, aimed
        if target.status and _has(target, "invulnerable"):   # Eternal Aegis: nothing harms the holder while it lasts
            amount = 0.0
        if _has(target, "vulnerable"):
            amount *= 1 + _amount(target, "vulnerable", cfg["vulnerable_share"])
        if target.status and _has(target, "penance"):   # Penance: the more the holder has struck since, the more it takes
            amount *= 1 + target.status["penance"]["amount"] * target.status["penance"].get("n", 0)
        if _has(target, "mark"):
            amount *= 1 + _amount(target, "mark", cfg["mark_share"])
            target.status.pop("mark", None)
        if target.status and _has(target, "next_hit_less"):   # Rime Shell: the next blow taken does less
            amount *= max(0.0, 1 - _amount(target, "next_hit_less", 0.0))
            target.status.pop("next_hit_less", None)
        for holder in allies:   # an aura of an ally standing (Warding Circle: the others in its row; Aegis Aura: the party)
            if holder.auras and holder.hp > 0:
                for share, scope in holder.auras:
                    if scope == "party" or (holder is not target and holder.row == target.row):
                        amount *= 1 - share
        if target.status:   # a foe held by fear, root or any control takes more from anyone (Nightmare, Rending Chains, Will Breaker): the opposing side's passives
            for holder in (foes if target.side == "party" else party):
                if holder.exposes and holder.hp > 0:
                    for held, share in holder.exposes:
                        if any(_has(target, s) for s in held):
                            amount *= 1 + share
        if target.last_bastion and target.hp < 0.25 * target.max_hp:   # Last Bastion: hard to fell once it is nearly down
            amount *= 1 - target.last_bastion
        if target.status and _has(target, "burden") and amount > 0:   # Shared Burden: part of the blow goes to the one who took the burden on
            record = target.status["burden"]
            bearer = next((a for a in _alive(allies) if a.key == record.get("by") and a is not target), None)
            if bearer is not None:
                half = amount * (record.get("amount") or 0.5)
                amount -= half
                aimed_to, took_to = struck.get("aimed"), struck.get("to")
                borne = take_hit(bearer, half, attacker, redirect=False)
                struck["aimed"], struck["to"] = aimed_to, took_to
                log.append(f"{bearer.name} bears {borne:.1f} of the attack aimed at {target.name}.")
        if _has(target, "shield"):
            left = _amount(target, "shield", 0.0)
            absorbed = min(amount, left)
            amount -= absorbed
            if left - absorbed <= 0:
                broken = target.status.pop("shield", None)
                if broken is not None and broken.get("burst"):   # Prismatic Shield: broken, it strikes every foe with all three elements
                    shield_burst(target, float(broken["burst"]))
                if broken is not None and broken.get("fear_on_break"):   # Hollow Armour: broken, it frightens every foe
                    log.append(f"{target.name}'s armour breaks and the foes recoil.")
                    for foe in sorted(_alive(foes if target.side == "party" else party), key=lambda f: f.key):
                        _apply_status(foe, "fear", int(broken["fear_on_break"]), 1.0)
            else:
                target.status["shield"]["amount"] = left - absorbed
        if target.defending:
            amount *= cfg["defend_share"]
        amount *= _stone(cfg, target)   # a petrified fighter is stone: it takes less
        before = target.hp
        target.hp = _floor_hp(cfg, max(0.0, target.hp - amount))
        if target.status:
            _keep_one(target, before)
            if amount > 0 and target.hp > 0 and _has(target, "charm"):   # a blow that hurts a charmed fighter ends the charm, unless the attacker's Shackled Mind holds it
                held = False
                if attacker is not None and attacker.charm_hold:
                    target.resist_rolls += 1
                    held = (zlib.crc32(f"{target.key}:charm:{target.resist_rolls}:{target.hp:.3f}".encode()) % 10000) / 10000 < attacker.charm_hold
                if not held:
                    clear_status(target, "charm")
                    log.append(f"The attack breaks the charm on {target.name}.")
        if target.hp > 0 and target.phases:
            fire_phases(target)
        if target.hp <= 0 and target.key not in fallen and target.status and _has(target, "rise"):
            rise_up(target)   # it would have fallen: it rises instead, once
        elif target.hp <= 0 and target.key not in fallen:
            log.append(f"{target.name} falls.")
            fallen.append(target.key)
            if attacker is not None:
                killers[target.key] = attacker.key
                gain_for(attacker, "kill")
            if target.side == "foes":
                for material, qty in target.loot.items():
                    loot[material] = loot.get(material, 0.0) + qty
        return amount

    def shield_burst(holder: Combatant, power: float) -> None:
        """A shield that was made to burst (`burst`: the strength it had) breaks: every foe of its holder takes a third of that strength as fire, as ice and as lightning."""
        log.append(f"{holder.name}'s shield breaks in a burst of fire, ice and lightning.")
        for foe in sorted(_alive(foes if holder.side == "party" else party), key=lambda f: f.key):
            for kind in ELEMENTS:
                if foe.hp > 0:
                    take_hit(foe, _after_defence(foe, power / len(ELEMENTS), kind), holder, redirect=False)

    def fire_phases(c: Combatant) -> None:
        """A monster's phase: the first time its hit points are at or under `below` of its best, it gains the phase's status and ability and says so. Once a fight."""
        for phase in c.phases:
            mark = f"phase:{phase['id']}"
            if mark in c.triggered or c.hp > phase["below"] * c.max_hp:
                continue
            c.triggered.add(mark)
            if phase.get("status"):
                _apply_status(c, phase["status"], int(phase.get("turns", 3)), float(phase.get("amount", 1.0)))
            if phase.get("ability") and phase["ability"] not in c.abilities:
                c.abilities.append(phase["ability"])
            log.append(f"{c.name} {phase.get('text') or 'changes'}.")

    def summon(c: Combatant, spec: dict) -> None:
        """A summoning ability: the caller's side gains up to `count` creatures of the named wild kind, at the caller's level times `level_share`, as long as the
        caller has fewer than `per_summoner` of them standing and the side fewer than `side_max` fighters (config combat.summon). A summoned creature cannot summon
        and, when the fight is over, is not part of the result (nobody outside the fight knows its key)."""
        from . import wild
        limits = cfg.get("summon") or {}
        side = party if c.side == "party" else foes
        mine = sum(1 for a in side if a.summoned_by == c.key and a.hp > 0)
        room = min(int(spec["summon"].get("count", 1)), int(limits.get("per_summoner", 2)) - mine, int(limits.get("side_max", 6)) - len(_alive(side)))
        if c.summoned_by or room <= 0:
            log.append(f"{c.name} calls out, and no one answers.")
            return
        made = []
        for _ in range(room):
            c.summons_made += 1
            level = max(1, int(c.level * float(spec["summon"].get("level_share", 0.7)))) if c.level else None
            if "line" in spec["summon"]:   # a stage of a monster line (a queen's own drones)
                kid = wild.combatant_of_stage(content, spec["summon"]["line"], spec["summon"]["stage"], f"{c.key}~{c.summons_made}", spec["summon"].get("name") or "", c.side, level=level)
            else:
                kid = wild.combatant_of_wild(content, spec["summon"]["kind"], f"{c.key}~{c.summons_made}", spec["summon"].get("name") or "", c.side, level=level)
            if not kid.name:
                kid.name = content.wild[spec["summon"]["kind"]]["label"] if "kind" in spec["summon"] else next(
                    s.get("label", s["id"]) for s in content.monsters[spec["summon"]["line"]]["stages"] if s["id"] == spec["summon"]["stage"])
            kid.summoned_by = c.key
            kid.abilities = [a for a in kid.abilities if content.abilities[a]["kind"] != "summon"]
            kid.opening = False
            side.append(kid)
            fighters.append(kid)
            summoned_keys.add(kid.key)
            made.append(kid)
            log.append(f"{kid.name} answers {c.name}'s call.")
        tape.summoned(c, made)

    def restore(target: Combatant, share: float) -> None:
        """A fighter comes back on its feet at `share` of its best hit points (at least 1), its statuses and stacks gone (G14 E10)."""
        target.status.clear()
        target.stacks.clear()
        target.hp = min(target.max_hp, max(1.0, share * target.max_hp))
        tape.hit(target, "heal")
        tape.revived(target)

    def rise_up(target: Combatant) -> None:
        """A fighter holding `rise` would fall and does not: it rises, once, at the share the status carries (Phoenix)."""
        log.append(f"{target.name} would fall, and rises.")
        restore(target, float(target.status["rise"].get("amount", 0.5)))

    def raise_up(target: Combatant, share: float) -> bool:
        """A fallen ally is raised (Resurrection): it comes off the list of those who fell, any kill credit and loot its fall gave are taken back, and it stands at `share` of its
        best hit points with its statuses cleared. A fall counts only when the fight ends (Daryl, 2026-12-26), so one raised here is never in the result's `fallen`.
        False when it is not a fallen fighter of this fight (a summoned creature is gone for good)."""
        if target.hp > 0 or target.key not in fallen or target.key in summoned_keys:
            return False
        fallen.remove(target.key)
        killers.pop(target.key, None)
        if target.side == "foes":
            for material, qty in target.loot.items():
                loot[material] = loot.get(material, 0.0) - qty
                if loot[material] <= 1e-9:
                    loot.pop(material)
        restore(target, share)
        return True

    counted: dict = {}   # a fighter's key -> the round it last countered (a passive counter answers once a round)

    def counter_of(holder: Combatant, outcome: str):
        """`_counter_of`, with the floor Riposte Perfected sets: a counter deals at least that share, and may crit."""
        answer = _counter_of(holder, outcome)
        if answer is not None and holder.counter_floor:
            share, _crit, record = answer
            answer = (max(share, holder.counter_floor), True, record)
        return answer

    def _counter_of(holder: Combatant, outcome: str):
        """The counter that answers a blow, or None: (share of its blow, may crit, the status record that pays for it or None). A `counter` status says
        when it answers (`on`: dodge, hit or both) and how often (`uses`: a number, `turn` for once a round, or unlimited). A passive counter answers once a round."""
        record = holder.status.get("counter")
        if record is not None and record["turns"] > 0 and record.get("on", "both") in (outcome, "both"):
            uses = record.get("uses", "unlimited")
            if uses == "turn":
                if counted.get(holder.key) != rounds:
                    return record["amount"], bool(record.get("crit")), None
            elif uses == "unlimited" or record.get("used", 0) < uses:
                return record["amount"], bool(record.get("crit")), record
        share = holder.counters.get(outcome, 0.0)
        if share > 0 and counted.get(holder.key) != rounds:
            return share, False, None
        return None

    def counter(attacker: Combatant, holder: Combatant, outcome: str, delivery: str) -> None:
        """A melee blow at `holder` was dodged or landed: if it holds a counter that answers, it strikes back at once with its own blow. No turn is spent, no
        mana paid, no roll to hit, no dodge; a counter never answers a spell or a ranged blow and never sets off another counter. Nothing is drawn when
        the holder has no counter, so a fight without counters is the fight it was."""
        if delivery != "melee" or holder.hp <= 0 or attacker.hp <= 0 or holder.side == attacker.side:
            return
        answer = counter_of(holder, outcome)
        if answer is None:
            return
        share, may_crit, record = answer
        if record is not None:
            record["used"] = record.get("used", 0) + 1
        counted[holder.key] = rounds
        raw = holder.attack * share * (1 + cfg["variance"] * (2 * rng.random() - 1))
        power = stat_mod(holder, "attack", "blow", "melee")
        if power:
            raw *= max(0.0, 1 + power)
        chance = _crit_of(holder, "blow", "melee")
        crit = may_crit and chance > 0 and rng.random() < chance
        if crit:
            raw *= 1 + holder.crit_damage + stat_mod(holder, "crit_damage", "blow", "melee")
        aimed, took = struck.get("aimed"), struck.get("to")
        landed = take_hit(attacker, _after_defence(attacker, raw, holder.attack_type, 0.0, "blow", "melee"), holder, redirect=False)
        struck["aimed"], struck["to"] = aimed, took
        tape.counter(holder, attacker, landed)
        log.append(f"{holder.name} strikes back at {attacker.name} for {landed:.1f}" + (" (a critical attack)." if crit else "."))

    def missed(attacker: Combatant, target: Combatant) -> None:
        """A blow that missed or was dodged: a holder of Shadow Mantle (`weaken_on_miss`) leaves the attacker weakened."""
        if target.status and attacker.side != target.side and _has(target, "weaken_on_miss"):
            record = target.status["weaken_on_miss"]
            _apply_status(attacker, "weaken", 2, float(record["amount"]))
            log.append(f"{attacker.name} is weakened by {target.name}'s mantle.")
        if attacker.side != target.side and attacker.hp > 0:
            if target.confuse_on_miss:   # Misdirection: the foe that missed is confused for a turn
                _apply_status(attacker, "discord", 2, 1.0)
                log.append(f"{attacker.name} loses the thread and is confused.")
            for holder in (party if target.side == "party" else foes):   # Shifting Shadows: a miss on the party may blind the attacker
                if holder.miss_blind and holder.hp > 0:
                    holder.resist_rolls += 1
                    if (zlib.crc32(f"{holder.key}:blind:{holder.resist_rolls}:{attacker.key}".encode()) % 10000) / 10000 < holder.miss_blind:
                        _apply_status(attacker, "blind", 2, 0.3)
                        log.append(f"The shadows blind {attacker.name}.")

    def strike(attacker: Combatant, target: Combatant, base: float, dtype: str, label: str, effects: list, delivery: str | None = None, source: str = "blow",
               reach: bool = False, lifesteal: float = 0.0, stack_gain: dict | None = None, no_counter: bool = False, sure: bool = False, accuracy: float = 0.0,
               resistless: bool = False) -> None:
        """One blow of an attack or an ability at a target. `no_counter`: no counter answers it (a Jump's landing). `sure`: it cannot miss or be dodged (Arcane Focus, Eternal
        Winter, the second and third element of a Tri-Bolt). It may miss. If it lands, it applies its effects. `delivery` ("melee" or "ranged"; a basic blow's is
        the weapon's) and `source` ("blow", "skill" or "spell") say what kind of blow it is, for the rules that ask (rows, counters, block, scoped buffs)."""
        delivery = delivery or attacker.blow_delivery
        struck["delivery"], struck["source"] = delivery, source
        if attacker.status and attacker.side != target.side and _has(attacker, "penance"):   # Penance: each blow it strikes marks it for more
            attacker.status["penance"]["n"] = attacker.status["penance"].get("n", 0) + 1
        if (attacker.status or target.status) and duel_blocked(attacker, target):   # Perfect Duel: the pair strikes only each other
            log.append(f"{attacker.name}'s {label} cannot reach {target.name}.")
            return None
        if attacker.side != target.side:
            attacker.last_aim = target.key   # (Measure reads whom a foe's last blow was aimed at)
            if target.read_blade:
                target.read.add(attacker.key)   # (Read the Blade: a foe that has attacked the holder)
        unstoppable = (attacker.unstoppable or bool(attacker.act.get("unstop"))) and source == "skill"   # Unstoppable: a skill goes past a shield's block and no counter answers it
        if unstoppable:
            no_counter = True
        dtype, base = _infused(attacker, target, dtype, base, source)   # an infused fighter's blows and skills (not its spells) strike with the element
        if attacker.status and _has(attacker, "hidden"):
            revealed.add(attacker.key)   # it attacked: its cover ends with this action (and every blow of the action has the opener's bonus)
        if target.status and _has(target, "evasive"):   # Lightning Reflexes: the first blow aimed at the holder each round misses
            record = target.status["evasive"]
            if record.get("round") != rounds:
                record["round"] = rounds
                if record.get("once"):   # Mass Invisibility: the first blow only
                    target.status.pop("evasive", None)
                log.append(f"{attacker.name}'s {label} cannot catch {target.name}.")
                tape.hit(target, "miss")
                missed(attacker, target)
                return
        if target.status and _has(target, "decoy"):   # Mirror Image, Doppelganger: a copy takes the blow, one for each use it has
            record = target.status["decoy"]
            record["uses"] = int(record.get("uses", 1)) - 1
            if record["uses"] <= 0:
                target.status.pop("decoy", None)
            log.append(f"A decoy takes {attacker.name}'s {label} aimed at {target.name}.")
            tape.hit(target, "block")
            return
        if target.status and source == "spell" and _has(target, "spell_wall"):   # Spell Wall: the next spell aimed at the holder is absorbed, with what it carried
            target.status.pop("spell_wall", None)
            log.append(f"{target.name}'s wall absorbs {attacker.name}'s {label}.")
            tape.hit(target, "block")
            return
        if not sure and rng.random() > _hit_chance(cfg, attacker, target, row_mod(cfg, attacker, target, fighters, delivery, reach or attacker.reach) + accuracy, source, delivery, dtype):
            log.append(f"{attacker.name}'s {label} misses {target.name}.")
            tape.hit(target, "miss")
            missed(attacker, target)
            return
        dodge = _dodge_of(target, source, delivery)
        if dodge > 0 and not sure and not _has(target, "root") and rng.random() < dodge:  # a dodge draws only when the target can dodge
            log.append(f"{target.name} dodges {attacker.name}'s {label}.")
            tape.hit(target, "dodge")
            gain_for(target, "dodge")   # (Untouchable: each dodge is stored for the next skill)
            missed(attacker, target)
            if not no_counter:
                counter(attacker, target, "dodge", delivery)
            return
        block = _block_of(target, source, delivery)
        if block > 0 and dtype in PHYSICAL and source != "spell" and not attacker.ignore_block and not unstoppable and rng.random() < block:  # a block draws only when the target can block
            log.append(f"{target.name} blocks {attacker.name}'s {label}.")
            tape.hit(target, "block")
            if target.ak.get("block_heal") and target.hp > 0:   # Iron Wall: a blocked blow gives hit points back
                gift = target.ak["block_heal"] * target.max_hp
                target.hp = min(target.max_hp, target.hp + gift)
                log.append(f"{target.name} takes back {gift:.1f} hit points.")
            return
        if dtype in PHYSICAL and source != "spell" and not attacker.ignore_block and not unstoppable:   # an ally's shield covers this one too (passive `block_ally`): a die only when an ally has one
            for cover in sorted((a for a in _alive(party if target.side == "party" else foes) if a is not target and a.ally_block > 0 and a.block > 0), key=lambda a: a.key):
                if rng.random() < _block_of(cover, source, delivery) * cover.ally_block:
                    log.append(f"{cover.name}'s shield stops {attacker.name}'s {label} aimed at {target.name}.")
                    tape.hit(target, "block")
                    return
        crit = False
        raw = base * (1 + cfg["variance"] * (2 * rng.random() - 1))
        raw *= max(0.0, 1 - _amount(attacker, "weaken", 0.0))
        raw *= _control_cut(cfg, attacker)   # staggered or afraid: it deals less (T53)
        held = max((e.bastion for e in _alive(party if attacker.side == "foes" else foes) if e.bastion and _has(e, "taunt")), default=0.0)   # Bastion: while its holder holds a taunt, the foes it has drawn deal less
        if held:
            raw *= 1 - held
        power = stat_mod(attacker, "attack", source, delivery, dtype, target)   # a scoped passive or attack_up / attack_down
        if power:
            raw *= max(0.0, 1 + power)
        if attacker.misery and source == "spell" and target.status:   # Feast of Misery: a spell does more for each debuff its target carries
            raw *= 1 + attacker.misery * debuffs_on(target)
        if attacker.key in revealed:
            raw *= 1 + _amount(attacker, "hidden", 0.0)   # the opener from hiding
        if source == "skill" and (attacker.focus_last or attacker.read_blade or attacker.patient):
            if attacker.focus_last and attacker.last_hit == target.key:   # Hunter's Mark: the foe it last hit takes more
                raw *= 1 + attacker.focus_last
            if attacker.read_blade and target.key in attacker.read:   # Read the Blade: after a foe has attacked it, its next skill on that foe does more
                raw *= 1 + attacker.read_blade
                attacker.read.discard(target.key)
            if attacker.patient and delivery == "ranged" and attacker.act.get("quiet"):   # Patient Hunter: a ranged skill after a turn with no attack
                raw *= 1 + attacker.patient
        if source == "skill" and delivery == "ranged" and attacker.focus_n and attacker.last_hit == target.key and attacker.ak.get("focus_shot"):   # Focus: each blow in a row on one foe sharpens the next shot at it
            raw *= 1 + attacker.ak["focus_shot"] * min(3, attacker.focus_n)
        if attacker.convergence:   # Convergence: a foe struck by fire, ice and lightning within three rounds takes more from this fighter
            if dtype in ELEMENTS:
                attacker.seen.setdefault(target.key, {})[dtype] = rounds
            seen = attacker.seen.get(target.key)
            if seen and all(rounds - seen.get(e, -9) <= 2 for e in ELEMENTS):
                raw *= 1 + attacker.convergence
        chance = _crit_of(attacker, source, delivery, dtype, target)
        if attacker.act.get("crit") or (chance > 0 and rng.random() < chance):  # a crit draws only when one is possible (Ambush, Feint and Steady Breath need none)
            raw *= 1 + attacker.crit_damage + stat_mod(attacker, "crit_damage", source, delivery, dtype, target)
            crit = True
            log.append(f"{attacker.name}'s {label} is a critical attack.")
        ranged_skill = source == "skill" and delivery == "ranged"
        damage = _after_defence(target, raw, dtype, attacker.armour_pierce + (attacker.skill_pierce if source == "skill" else 0.0) + attacker.act.get("pierce", 0.0) + (attacker.ranged_pierce + attacker.ak.get("ranged_armour_pierce", 0.0) if ranged_skill else 0.0), source, delivery, 1.0 if resistless else attacker.pierce.get(dtype, 0.0) if attacker.pierce and source == "spell" else 0.0,   # Unmaking ignores every resistance
                               (attacker.ward_pierce if attacker.ward_pierce and dtype == "void" and source == "spell" else 0.0) + (attacker.ranged_pierce if ranged_skill else 0.0))   # Entropy: a void spell ignores part of the ward; Long Shot: a ranged skill ignores part of it
        landed = take_hit(target, damage, attacker)
        tape.hit(struck["to"], "crit" if crit else "hit", landed, struck["aimed"] if struck["to"] is not struck["aimed"] else None)
        if target.ward_reflect and dtype not in PHYSICAL and attacker.hp > 0:   # Retribution Ward: part of what the ward took off the spell is sent back
            ward_now = max(0.0, target.ward * (1 + stat_mod(target, "ward", source, delivery)))
            taken_off = min(ward_now, max(0.0, raw - 1.0))
            if taken_off > 0:
                aimed_to, took_to = struck.get("aimed"), struck.get("to")
                sent = take_hit(attacker, taken_off * target.ward_reflect, target, redirect=False)
                struck["aimed"], struck["to"] = aimed_to, took_to
                log.append(f"{target.name}'s ward sends {sent:.1f} back at {attacker.name}.")
        log.append(f"{attacker.name}'s {label} hits {target.name} for {landed:.1f} ({dtype}).")
        scoped_steal = stat_mod(attacker, "lifesteal", source, delivery, dtype)
        if scoped_steal > 0 and attacker.ak.get("feast_double") and attacker.hp < attacker.ak["feast_double"] * attacker.max_hp:   # Death Wish: nearly down, Feast heals twice as much
            scoped_steal *= 2
        steal = attacker.lifesteal + lifesteal + scoped_steal  # gear that drinks some of what it lands, an ability that does, and a scoped passive ("skills heal for 5%")
        if steal > 0 and landed > 0:
            attacker.hp = min(attacker.max_hp, attacker.hp + steal * landed)
            log.append(f"{attacker.name} takes back {steal * landed:.1f} hit points.")
        for status, chance in attacker.on_hit.items():  # gear that inflicts a status on what it lands
            if rng.random() < chance:
                _apply_status(target, status, 2, 1.0)
                log.append(f"{target.name} is {status} from {attacker.name}'s gear.")
        for status, chance in target.on_struck.items():  # gear that inflicts a status on whoever strikes it
            if rng.random() < chance:
                _apply_status(attacker, status, 2, 1.0)
                log.append(f"{attacker.name} is {status} from {target.name}'s gear.")
        for status, chance in target.when_struck.items():  # gear that gives its wearer a status when struck
            if rng.random() < chance:
                _apply_status(target, status, 2, 1.0)
                log.append(f"{target.name} gains {status} from its gear.")
        if attacker.poison_on_hit > 0 and rng.random() < attacker.poison_on_hit:  # venomous: the blow poisons
            _apply_status(target, "poison", 3, 1.0)
            log.append(f"{target.name} is poisoned by {attacker.name}'s venom.")
        if target.poison_retaliation > 0 and rng.random() < target.poison_retaliation:  # poisonous: striking it poisons you
            _apply_status(attacker, "poison", 3, 1.0)
            log.append(f"{attacker.name} is poisoned by {target.name}'s barbs.")
        if attacker.disarm_on_hit and rng.random() < attacker.disarm_on_hit:  # a blow that knocks the weapon loose: the target hits softer for a turn
            _apply_status(target, "weaken", 1, 0.5)
            log.append(f"{target.name} is disarmed by {attacker.name}'s {label}.")
        fire_mutation_triggers(attacker, target, landed, rng)
        if attacker.status:   # a blessing on the attacker: its blows may burn or shock (Burning Blood, Charged Air)
            for held, status in ON_HIT.items():
                record = attacker.status.get(held)
                if record is not None and record["turns"] > 0 and rng.random() < record["amount"]:
                    inflict(attacker, target, status, 2, None)
                    log.append(f"{target.name} is {status} from {attacker.name}'s {label}.")
        victim = struck["to"]   # whoever the blow landed on (a guard may have taken it)
        if attacker.side != victim.side and victim.hp > 0:
            if attacker.ak.get("keep_back"):   # Keep Them Back: a foe it hits acts later
                _apply_status(victim, "act_later", 1, float(attacker.ak["keep_back"]))
                if _has(victim, "act_later"):
                    log.append(f"{victim.name} is held back by {attacker.name}'s reach.")
            if attacker.ak.get("strip_guard") and victim.status:   # Hook and Pull: the hit pulls away a foe's shield and guard
                for stripped in ("shield", "guard"):
                    if clear_status(victim, stripped):
                        log.append(f"{attacker.name}'s {label} pulls the {stripped} from {victim.name}.")
        if victim.retribution and attacker.side != victim.side and attacker.hp > 0:   # Retribution: a foe that strikes the holder takes more from the holder's party
            _apply_status(attacker, "vulnerable", 2, victim.retribution)
            log.append(f"{attacker.name} is marked for the holder's party by {victim.name}.")
        if victim.status:   # a ward on the one struck: the attacker gets the status (Flame Ward, Static Charge, Rime Shell)
            for held, status in ON_STRUCK.items():
                record = victim.status.get(held)
                if record is not None and record["turns"] > 0 and (record["amount"] >= 1.0 or rng.random() < record["amount"]):
                    inflict(victim, attacker, status, 2, None)
                    log.append(f"{attacker.name} is {status} from {victim.name}'s ward.")
                    if "uses" in record:
                        record["uses"] -= 1
                        if record["uses"] <= 0:
                            victim.status.pop(held, None)
            if delivery == "melee" and attacker.hp > 0 and _has(victim, "thorns"):   # Fire Aura: the one who strikes in melee is burned by the aura
                record = victim.status["thorns"]
                kind = record.get("type", "fire")
                aimed, took = struck.get("aimed"), struck.get("to")
                hurt = take_hit(attacker, _after_defence(attacker, victim.attack * record["amount"], kind), victim, redirect=False)
                struck["aimed"], struck["to"] = aimed, took
                log.append(f"{attacker.name} takes {hurt:.1f} ({kind}) from {victim.name}'s aura.")
        gain_for(attacker, "hit", source, dtype)   # stacks: a landed blow builds them, and so does a skill that is marked to (`stack_gain`)
        for name, n in (stack_gain or {}).items():
            gain_stacks(attacker, name, int(n))
        slowed = bool(target.status) and _has(target, "slow")   # held before this blow's own effects (Deep Chill asks for a foe already slowed)
        if source == "skill" and attacker.status and _has(attacker, "envenom") and target.hp > 0:   # Envenom: its skills poison what they land on
            _apply_status(target, "poison", 3, 1.0)
            log.append(f"{target.name} is poisoned by {attacker.name}'s {label}.")
        for eff in effects:
            if eff.get("if_hidden") and not (attacker.act.get("hidden") or (attacker.status and _has(attacker, "hidden"))):   # Shadow Strike: it bleeds only a foe struck from hiding
                continue
            if eff.get("if_crit") and not crit:   # Headshot: it staggers only on a critical blow
                continue
            if eff.get("if_spent") and attacker.act.get("spent", 0) < eff["if_spent"]:   # Titan's Crush: it staggers only when the finisher spent enough stacks
                continue
            if eff.get("chance") and eff["status"] != "guard" and rng.random() >= eff["chance"]:   # Earthsplitter: it may stagger
                continue
            turns, amount = effect_numbers(attacker, eff)
            _apply_status(target, eff["status"], turns, amount, **_params(eff))
            if eff["status"] == "stagger" and attacker.ak.get("rally_stagger") and attacker.side != target.side and _has(target, "stagger"):   # Rally Point: each foe it staggers rallies its side, up to three times over
                step = float(attacker.ak["rally_stagger"])
                for ally in _alive(party if attacker.side == "party" else foes):
                    held = ally.status.get("attack_up")
                    now_up = held["amount"] if held is not None and held["turns"] > 0 else 0.0
                    _apply_status(ally, "attack_up", 3, min(3 * step, now_up + step))
                log.append(f"{attacker.name}'s stagger rallies the party.")
            if eff["status"] in STAT_OF:
                log.append(f"{target.name}: {stat_status_words(eff['status'], amount, eff)} for {turns} turns.")
            elif holds_status(target, eff):   # (a status that did not land, an immunity or the safety net, says nothing)
                if eff["status"] in ("stagger", "petrify", "fear"):
                    log.append(f"{target.name} is {STATUS_WORDS[eff['status']]} for {turns} turn{'s' if turns != 1 else ''}.")
                else:
                    log.append(f"{target.name} is {eff['status']} for {turns} turns.")
        if attacker.freeze_slowed and dtype == "ice" and slowed and rng.random() < attacker.freeze_slowed:   # Deep Chill: ice on a slowed foe may freeze it
            inflict(attacker, target, "freeze", 1, None)
            if _has(target, "freeze"):
                log.append(f"{target.name} is frozen by {attacker.name}'s {label}.")
        if attacker.burn_spread and struck["to"].hp <= 0 and _has(struck["to"], "burn"):   # Wildfire: a burning foe that falls sets the others burning
            record = struck["to"].status["burn"]
            for other in _alive(party if struck["to"].side == "party" else foes):
                _apply_status(other, "burn", record["turns"], record["amount"])
            log.append(f"The fire of {struck['to'].name} spreads.")
        if attacker.ak.get("focus_shot"):
            attacker.focus_n = attacker.focus_n + 1 if attacker.last_hit == target.key else 1
        attacker.last_hit = target.key
        if attacker.side != victim.side and attacker.hp > 0 and victim.row == "front":   # Covering Fire, Shield of Spears: a foe that strikes the front row takes an arrow, or a spear, from each fighter covering it
            for guard in sorted(_alive(party if victim.side == "party" else foes), key=lambda g: g.key):
                for held, words, sure_hit in (("cover", "covering shot", True), ("spears", "spear wall", False)):
                    if attacker.hp > 0 and guard.status and _has(guard, held) and f"{held}:{guard.key}" not in covering:
                        covering.add(f"{held}:{guard.key}")
                        aimed_to, took_to = struck.get("aimed"), struck.get("to")
                        log.append(f"{guard.name} covers {victim.name} with a {'shot' if sure_hit else 'thrust'} at {attacker.name}.")
                        strike(guard, attacker, guard.attack * guard.status[held]["amount"], guard.attack_type, words, [], guard.blow_delivery if sure_hit else "melee", "blow", False, 0.0, None, True, sure_hit)
                        struck["aimed"], struck["to"] = aimed_to, took_to
                        covering.discard(f"{held}:{guard.key}")
        if attacker.ak.get("blood_spray") and attacker.side != victim.side and victim.hp <= 0 and landed > 0 and attacker.hp > 0:   # Blood Spray: a foe it fells sprays the foes beside it (in its row) for a share of the blow
            aimed_to, took_to = struck.get("aimed"), struck.get("to")
            for other in sorted((f for f in _alive(party if victim.side == "party" else foes) if f is not victim and f.row == victim.row), key=lambda f: f.key):
                sprayed = take_hit(other, landed * attacker.ak["blood_spray"], attacker, redirect=False)
                log.append(f"{other.name} takes {sprayed:.1f} from the spray of {victim.name}'s fall.")
            struck["aimed"], struck["to"] = aimed_to, took_to
        if attacker.kill_hide and source == "skill" and struck["to"].hp <= 0 and attacker.hp > 0:   # Vanishing Lord: a foe felled by its skill hides it again
            _apply_status(attacker, "hidden", 2, 0.0)
            revealed.discard(attacker.key)
            log.append(f"{attacker.name} slips back into the shadows.")
        if not no_counter:
            counter(attacker, struck["to"], "hit", delivery)  # last: the blow has done all it does before the answer comes
        return landed

    def blow(actor: Combatant, target: Combatant) -> None:
        """A basic blow. With gear that strikes twice (`double_strike`) it is two strikes at that share each; a landed blow with `cleave` also strikes a second
        foe for that share. A fighter with neither makes one strike, drawing exactly what it always drew."""
        actor.last_attack_turn = actor.turns
        if actor.stack_rules:
            clear_for(actor, "blow")   # (Momentum: a plain blow breaks the run of skills)
        if actor.double_strike:
            landed = strike(actor, target, actor.attack * actor.double_strike, actor.attack_type, "attack", [])
            if actor.hp > 0 and target.hp > 0:
                landed = strike(actor, target, actor.attack * actor.double_strike, actor.attack_type, "second attack", []) or landed
        else:
            landed = strike(actor, target, actor.attack, actor.attack_type, "attack", [])
        actor.after_spell = False
        if actor.cleave and landed and actor.hp > 0:
            others = sorted((e for e in _alive(sides(actor)[1]) if e is not target), key=lambda f: f.key)
            if others:
                strike(actor, others[0], actor.attack * actor.cleave, actor.attack_type, "cleaving attack", [])

    def tick(c: Combatant) -> None:
        """At the start of a fighter's turn: a buff that rises each turn (Rising Heat) rises, then damage over time, then regeneration."""
        if c.status:
            for held, record in c.status.items():
                if record["turns"] > 0 and "grow" in record:
                    record["amount"] = min(float(record.get("cap", 9.0)), record["amount"] + float(record["grow"]))
        for status in ("bleed", "burn", "poison"):
            if _has(c, status) and c.hp > 0:
                dmg = _amount(c, status, 1.0)
                before = c.hp
                c.hp = _floor_hp(cfg, max(0.0, c.hp - dmg))
                _keep_one(c, before)
                log.append(f"{c.name} takes {dmg:.1f} from {status}.")
                if c.hp <= 0 and c.key not in fallen and _has(c, "rise"):
                    rise_up(c)
                elif c.hp <= 0 and c.key not in fallen:
                    log.append(f"{c.name} falls.")
                    fallen.append(c.key)
                tape.tick(c, status, dmg)
        if _has(c, "regenerate") and c.hp > 0:
            was = c.hp
            c.hp = min(c.max_hp, c.hp + _amount(c, "regenerate", 1.0))
            if c.hp > was:
                tape.tick(c, "regenerate", c.hp - was, heal=True)
        if c.hp > 0 and c.team:   # Blessed Ground: the holder's allies, itself too, mend a little at the start of each of their turns
            share = sum(s.ak["ally_regen"] for s in c.team if s.hp > 0 and s.ak.get("ally_regen"))
            if share and c.hp < c.max_hp:
                was = c.hp
                c.hp = min(c.max_hp, c.hp + share * c.max_hp)
                log.append(f"{c.name} mends {c.hp - was:.1f} from the blessed ground.")
                tape.tick(c, "regenerate", c.hp - was, heal=True)
        if c.hp > 0 and c.ak.get("mana_tide") and c.turns % 2 == 1 and c.mp < c.mp_max:   # Elemental Tide: every other turn (its second, fourth ...) the holder draws back a share of its mana pool
            was = c.mp
            c.mp = min(c.mp_max, c.mp + float(c.ak["mana_tide"]) * c.mp_max)
            log.append(f"{c.name} draws back {c.mp - was:.1f} mana.")

    def end_turn(c: Combatant, net=None) -> None:
        """The turn is over: its statuses count down. `net` is the safety net's grant (T53), made once they have, so the page's record of the turn shows it."""
        tape.settle()  # what the action left, before the statuses count down
        if c.key in revealed:   # it attacked from hiding: seen now
            revealed.discard(c.key)
            clear_status(c, "hidden")
        if c.key in swift_pending:   # a spell that took no turn (Quickened Mind): the same fighter acts again, as the second action of a turn
            swift_pending.discard(c.key)
            if c.hp > 0:
                queue.insert(0, (c, True))
        if c.key in bonus_now:   # the second action of an act-twice round is the same turn: nothing counts down twice
            bonus_now.discard(c.key)
            if net is not None:
                net()
            tape.seal()
            return
        if c.stack_rules and c.hp > 0:   # a stack that fades (Combo) goes when the holder's turn passes with none built, after the turns Inner Focus allows
            for name, rule in c.stack_rules.items():
                if rule.get("fade_step") and c.stacks.get(name) and name not in c.built:   # Bloodlust: one stack goes at the end of each turn with none built
                    c.stacks[name] = max(0, c.stacks[name] - int(rule["fade_step"]))
                    log.append(f"{c.name}'s {name} ebbs.")
                if rule.get("fade") and c.stacks.get(name):
                    if name in c.built:
                        c.idle[name] = 0
                    else:
                        c.idle[name] = c.idle.get(name, 0) + 1
                        if c.idle[name] > int(rule.get("hold", 0)):
                            c.stacks[name] = 0
                            c.idle[name] = 0
                            log.append(f"{c.name}'s {name} fades.")
            c.built.clear()
        for status in list(c.status):
            if status in STANCES:   # a stance counts down on its own rule: Set when its holder's turn begins, a jump at each turn spent in the air
                continue
            c.status[status]["turns"] -= 1
            if c.status[status]["turns"] <= 0:
                c.status.pop(status)
        if net is not None:
            net()
        tape.seal()

    def can_summon(c: Combatant) -> bool:
        """Whether a fighter may call creatures now: it is not itself summoned, has fewer than `per_summoner` of its own standing, and its side has room."""
        limits = cfg.get("summon") or {}
        side = party if c.side == "party" else foes
        return (not c.summoned_by and sum(1 for a in side if a.summoned_by == c.key and a.hp > 0) < int(limits.get("per_summoner", 2))
                and len(_alive(side)) < int(limits.get("side_max", 6)))

    def pick_ability(c: Combatant, allies, enemies):
        """The CPU's choice: mend the most hurt ally when someone is low; otherwise the strongest ability it can pay for.
        Returns (ability id, target), or None to make a basic blow."""
        options = []
        for ability_id in c.abilities:
            spec = content.abilities[ability_id]
            if c.mp < spell_cost(c, spec) or hp_short(c, spec) or _has(c, "silence") or (spec.get("set") and _has(c, "set")) or (spec.get("once") and ability_id in c.spent) or not opener_ok(c, spec):   # (a stance already held is not taken again; nor is a once-a-fight move used)
                continue
            if spec["kind"] == "summon":   # worth its creatures' blows while it may still call (it is not asked to call again while two are standing)
                if can_summon(c):   # a summon with a `scale` is worth that much (a queen who calls first); one without is worth its creatures' blows
                    options.append((ability_power(c, spec) if spec.get("scale") else c.attack * 0.5 * int(spec["summon"].get("count", 1)), ability_id, c))
                continue
            if spec.get("revive"):   # a fallen ally is worth raising before anything else (the most powerful first); once a fight if the ability says so
                down = [a for a in allies if a.hp <= 0 and a.key in fallen and a.key not in summoned_keys]
                if down and ability_id not in c.spent:
                    options.append((c.attack * 3.0, ability_id, max(down, key=lambda a: (a.max_hp * max(a.attack, 0.1), a.key))))
                continue
            if spec["kind"] == "heal":
                hurt = [a for a in _alive(allies) if a.hp < cfg["heal_below"] * a.max_hp]
                if hurt:
                    patient = min(hurt, key=lambda a: (a.hp / a.max_hp, a.key))
                    options.append((heal_score(c, spec, _alive(allies), patient, cfg["heal_below"]), ability_id, patient))
                continue
            if spec["target"] in ("one_enemy", "all_enemies"):
                pool = taunted(enemies, c)
            elif spec["target"] in ("one_ally", "all_allies"):
                pool = [a for a in _alive(allies) if not spec.get("ally_row") or a.row == spec["ally_row"]]   # (`ally_row`: only the allies in that row: Locked Shields)
            else:  # self
                pool = [c]
            cleanse, applied = split_effects(spec.get("effects", []))
            if spec["kind"] == "cleanse":  # only someone carrying one of the statuses it removes
                pool = [t for t in pool if any(_has(t, s) for s in cleanse)]
            elif spec["kind"] in ("buff", "debuff"):  # not on someone who already has all it gives (a guard of an ally is never of oneself)
                if any(e.get("of") == "target" for e in applied):
                    pool = [t for t in pool if t is not c]
                pool = [t for t in pool if not all((guard_record(c, t) is not None) if e.get("of") == "target" else holds_status(t, e) for e in applied)]
            if pool:
                # the score is what the ability is worth: its power, times the number of foes or allies it reaches
                # (an all-enemies ability hits every one of them, so it outscores a single-target one of equal power)
                hits = len(pool) if spec["target"] in ("all_enemies", "all_allies") else 1
                if spec.get("targets"):
                    hits = min(hits, int(spec["targets"]))   # (`targets: N` reaches no more than N)
                score = ability_power(c, spec) * hits
                target = min(pool, key=lambda t: (t.hp, t.key))
                options.append((score, ability_id, target))
        if not options:
            return None
        _, ability_id, target = max(options, key=lambda o: (o[0], o[1]))
        return ability_id, target

    def group_of(c: Combatant, target_kind: str, target: Combatant, allies, enemies, row: str | None = None, count: int | None = None) -> list[Combatant]:
        """Who an ability reaches: the one it was aimed at, or everyone on that side that is still standing (`row`: of the allies, only those in that row). `count` (an ability's
        `targets: N`, on an all-enemies ability): N different foes drawn at random from those standing, fewer if fewer stand (a count draws from the fight's stream; leave it out to ask
        who could be reached)."""
        if target_kind == "self":
            return [c]
        if target_kind == "all_enemies":
            pool = [e for e in _alive(enemies) if not _has(e, "airborne") and not duel_blocked(c, e)]   # (one in the air is out of reach; nor is one in a duel with another)
            if count is not None and len(pool) > count:
                pool = sorted(rng.sample(sorted(pool, key=lambda e: e.key), count), key=lambda e: e.key)
            return pool
        if target_kind == "all_allies":
            return [a for a in _alive(allies) if not row or a.row == row]
        if target_kind == "one_enemy" and _has(target, "airborne"):
            return []
        return [target]

    def self_effects(c: Combatant, spec: dict) -> None:
        """The statuses an ability gives its own user besides what it does (`self_effects`: Phoenix gives `rise`)."""
        for eff in spec.get("self_effects") or ():
            _apply_status(c, eff["status"], int(eff["turns"]), float(eff.get("amount", 0.0)), **_params(eff))
            log.append(f"{c.name} gains {eff['status']} for {eff['turns']} turns.")

    def volley(c: Combatant, t: Combatant, base: float, spec: dict, label: str, quiet: bool, sure: bool) -> None:
        """A damage ability of several elements (`elements: {types, share, pick}`; the effects are listed in the same order as the types). `pick: one` strikes with one of them at
        random (Elemental Storm); otherwise every element strikes in turn at `share` of the power, and only the first can miss (Tri-Bolt, Prismatic Ray)."""
        el, effects = spec["elements"], spec.get("effects", [])
        kinds = [rng.randrange(len(el["types"]))] if el.get("pick") == "one" else list(range(len(el["types"])))
        landed = None
        for n, i in enumerate(kinds):
            landed = strike(c, t, base * float(el.get("share", 1.0 / len(el["types"]))), el["types"][i], label, [effects[i]] if i < len(effects) else [],
                            ability_delivery(spec), ability_source(spec), bool(spec.get("reach")), float(spec.get("lifesteal", 0.0)), spec.get("stack_gain"), quiet, sure or n > 0)
            if landed is None or t.hp <= 0 or c.hp <= 0:   # a miss spoils the rest; a foe that has fallen takes no more
                break

    def fire_storm(c: Combatant, enemies) -> None:
        """A caster's storm (Ball Lightning, Storm Lord) strikes a foe at random as its turn begins, until its strikes are spent."""
        record = c.status["storm"]
        spec = content.abilities[record["ability"]]
        record["turns"] -= 1
        if record["turns"] <= 0:
            c.status.pop("storm")
        pool = sorted((e for e in _alive(enemies) if not _has(e, "airborne")), key=lambda e: e.key)
        if not pool:
            return
        label = move_label(c, record["ability"], spec)
        tape.begin(c, "ability", record["ability"], label, reaction="storm")
        log.append(f"{c.name}'s {label} strikes again.")
        if spec["storm"].get("all"):   # Blot Out the Sun: every foe, each turn
            for t in pool:
                if c.hp <= 0:
                    break
                strike(c, t, ability_power(c, spec) * float(spec["storm"].get("share", 1.0)), spec["type"], label, spec.get("effects", []), ability_delivery(spec), ability_source(spec),
                       bool(spec.get("reach")), 0.0, None, True, bool(spec.get("sure")))
        else:
            strike(c, rng.choice(pool), ability_power(c, spec) * float(spec["storm"].get("share", 1.0)), spec["type"], label, spec.get("effects", []), ability_delivery(spec), ability_source(spec),
                   bool(spec.get("reach")), 0.0, None, True)
        tape.settle()
        tape.seal()

    def use(c: Combatant, ability_id: str, target: Combatant, allies, enemies, free: bool = False, land: bool = False, gratis: bool = False) -> None:
        """One ability, and what a run of skills does to the stacks around it: a skill ends the stacks that end on a skill (Untouchable's stored dodges) and builds the ones a skill
        builds (Momentum), once its blows are done."""
        spec = content.abilities[ability_id]
        skill = ability_source(spec) == "skill" and not land and not free
        if not land and not opener_ok(c, spec):
            log.append(f"{c.name} cannot use {spec.get('label', ability_id)} now: it needs a first turn or cover.")
            return
        c.act = {}
        if not land:
            if spec.get("crit_sure"):
                c.act["crit"] = True
            if spec.get("from_hiding"):
                c.act["hidden"] = True
            if spec.get("unstoppable"):
                c.act["unstop"] = True
            if spec.get("pierce"):
                c.act["pierce"] = float(spec["pierce"])
            if skill and c.status:
                if _has(c, "feint"):   # Feint: this skill cannot miss and is a critical blow
                    c.act["crit"] = c.act["sure"] = c.act["feint"] = True
                if _has(c, "crit_sure") and ability_delivery(spec) == "ranged":   # Steady Breath
                    c.act["crit"] = True
                if _has(c, "bullseye") and ability_delivery(spec) == "ranged":   # Bullseye: a ranged skill cannot miss
                    c.act["sure"] = True
            if c.patient or c.ak.get("patient_aim"):
                c.act["quiet"] = c.turns >= 2 and c.last_attack_turn < c.turns - 1
                if c.act["quiet"] and c.ak.get("patient_aim") and skill and ability_delivery(spec) == "ranged":   # Patient Aim: after a turn with no attack, the next ranged skill is a critical blow
                    c.act["crit"] = True
            if skill and spec.get("target") == "all_enemies":   # an area skill (Broad Arrows, Wide Spread, Saturation read it)
                c.act["area"] = True
            if skill and not c.skill_seen:   # Spearhead: the first skill of the fight
                c.act["first"] = True
            if spec.get("stack_spend") and c.ak.get("finisher_pierce"):   # Colossal Strength: a finisher ignores part of the armour
                c.act["pierce"] = c.act.get("pierce", 0.0) + c.ak["finisher_pierce"]
        if land and c.ak.get("aerial") and spec.get("jump"):   # Aerial Mastery: the landing ignores part of the armour (and no counter answers it)
            c.act["pierce"] = c.act.get("pierce", 0.0) + c.ak["aerial"]
        try:
            _use(c, ability_id, target, allies, enemies, free, land, gratis)
        finally:
            used_feint = bool(c.act.get("feint"))
            c.act = {}
        if used_feint:
            c.status.pop("feint", None)
        if spec["kind"] == "damage" and not land:
            c.last_attack_turn = c.turns
        if skill:
            c.last_skill_delivery = ability_delivery(spec)
            if c.skill_dodge and c.hp > 0:   # Hit and Run: it is harder to hit until its next turn
                _apply_status(c, "dodge_up", 2, c.skill_dodge)
        if c.stack_rules and not land and not free and ability_source(spec) == "skill":
            clear_for(c, "skill")
            gain_for(c, "skill")
        if skill:
            c.skill_seen = True
            if c.ak.get("skill_block") and c.hp > 0:   # Momentum Guard: after a skill the shield stops more blows until the next turn
                _apply_status(c, "block_up", 2, c.ak["skill_block"])
        if skill and c.ak.get("third_free"):   # Way of the Fist: every third skill is free, and builds one more Combo
            c.skills_used += 1
            if c.skills_used % 3 == 0 and c.hp > 0:
                gain_stacks(c, "combo", 1)

    def _use(c: Combatant, ability_id: str, target: Combatant, allies, enemies, free: bool = False, land: bool = False, gratis: bool = False) -> None:
        """One ability. `land`: the second half of a Jump, the landing (the cost was paid and the use counted when it took off). `gratis`: it costs no mana (a Spellstrike's recast)."""
        spec = content.abilities[ability_id]
        label = spec.get("label", ability_id) if free else move_label(c, ability_id, spec)   # a scroll keeps the spell's name
        tape.begin(c, "ability", ability_id, ("Scroll of " if free else "") + label, **({"landing": True} if land else {}))   # free: read from a scroll
        sure = bool(spec.get("sure")) or bool(c.act.get("sure"))   # a blow that cannot miss or be dodged
        paid = 0.0   # the mana this use cost (Relentless gives it back for a skill that lands on no one)
        if not free and not land and not gratis:   # a scroll costs no mana
            cost = spell_cost(c, spec)
            if c.encore and spec.get("spell") and spec["kind"] == "buff" and spec["target"] == "all_allies" and cost > 0 and rng.random() < c.encore:   # Encore: the song is free
                cost = 0.0
                log.append(f"{c.name}'s encore costs no mana.")
            c.mp -= cost
            paid = cost
            if spec.get("hp_cost"):   # a pact is paid in hit points, a share of the caster's best (it is never paid down to nothing: `hp_short` refuses it first)
                pay = float(spec["hp_cost"]) * c.max_hp
                c.hp = max(1.0, c.hp - pay)
                log.append(f"{c.name} pays {pay:.1f} hit points.")
        if not free and not land:   # what the next skill's cost (Twin Cast), the third spell (Spell Weaving) and a Spellstrike remember
            c.after_spell = bool(spec.get("spell"))
            if c.after_spell and not gratis:
                c.spells_cast += 1
                c.last_spell = ability_id
        if spec.get("spell") and not land:
            if c.status:   # the statuses that wait for the next spell (Arcane Focus, Mana Tap, Quickened Mind) end with it
                sure = sure or _has(c, "spell_free")
                if _has(c, "spell_swift"):
                    swift_pending.add(c.key)
                for held in ("spell_free", "spell_dear", "spell_swift"):
                    c.status.pop(held, None)
            if spec.get("type") in ELEMENTS:
                c.last_type = spec["type"]
        if not land:
            abilities_used[c.key] = abilities_used.get(c.key, 0) + 1
        power = ability_power(c, spec)
        kind = spec["kind"]
        if kind == "summon":
            summon(c, spec)
            return
        if spec.get("set") and not land:   # a stance: nothing is struck now, the holder strikes the foe about to act
            every, share = bool(spec["set"].get("every")), 1.0
            if not every and c.ak.get("set_every"):   # Hedge of Spears: a Set that would strike one foe strikes every foe that acts before the holder, each blow at a share of its power
                every, share = True, float(c.ak["set_every"])
            c.status["set"] = {"turns": int(spec["set"]["turns"]), "amount": 0.0, "ability": ability_id, "every": every, "share": share,
                               "round": rounds, "acted": sorted(took_turn), "hit": {}}   # (a foe that has already acted this round is not struck by it)
            log.append(f"{c.name} takes a stand with {label}" + (" against every foe." if every else "."))
            return
        if spec.get("jump") and not land:   # leaves the fight, out of reach, and lands on its own turn (`land_turn`)
            c.status["airborne"] = {"turns": int(spec["jump"]["turns"]), "amount": 0.0, "ability": ability_id, "target": target.key}
            log.append(f"{c.name} leaps out of reach.")
            return
        reach = group_of(c, spec["target"], target, allies, enemies, spec.get("ally_row"), spec.get("targets"))
        if spec.get("only_below"):   # Absolute Command: only the foes below a share of their hit points
            reach = [t for t in reach if t.hp < float(spec["only_below"]) * t.max_hp]
            if not reach:
                log.append(f"{label} finds no one weak enough.")
        accuracy_more = c.control_land if (c.control_land and spec.get("spell") and any(isinstance(e, dict) and e.get("status") in CONTROL for e in (spec.get("effects") if isinstance(spec.get("effects"), list) else ()))) else 0.0   # Master Binding
        count = _spending(c, spec)
        spent = spend_stacks(c, spec)   # a finisher spends its stacks first and hits harder for each
        c.act["spent"] = count   # (Titan's Crush staggers when it spent enough)
        if spec.get("stack_power"):   # Ravaging Strike: more for each stack held, none spent
            power *= 1 + float(spec["stack_power"]["per_stack"]) * c.stacks.get(spec["stack_power"]["stack"], 0)
        if spent:
            power *= 1 + spent
            log.append(f"{c.name} spends its {spec['stack_spend']['stack']} stacks for {spent * 100:.0f}% more.")
        if kind == "heal":
            revive = spec.get("revive")
            if (revive or spec.get("once")) and ability_id in c.spent:
                log.append(f"{c.name} has no more of {label} this fight.")
                return
            cleansed = split_effects(spec.get("effects"))[0]   # Cauterise: a heal that also clears the statuses it names
            if spec.get("heal_jump") and not revive:   # Prayer of Mending: the heal jumps on to the most hurt of the other allies
                others = sorted((a for a in _alive(allies) if a not in reach), key=lambda a: (a.hp / a.max_hp, a.key))[:int(spec["heal_jump"])]
                reach = list(reach) + others
            for t in reach if not (revive and spec["target"] == "one_ally") else ():   # (a raise aimed at one ally is the whole of it)
                tape.hit(t, "heal")
                gift = power
                if c.ak.get("shepherd") and t.hp < 0.3 * t.max_hp:   # Shepherd: an ally below 30% of its hit points gets more
                    gift *= 1 + c.ak["shepherd"]
                if spec.get("heal_full"):   # Ascension: every ally is made whole
                    gift = t.max_hp
                was = t.hp
                t.hp = min(t.max_hp, t.hp + gift)
                log.append(f"{c.name} mends {t.name} for {(t.hp - was) if spec.get('heal_full') else gift:.1f}.")
                if c.ak.get("heal_ward") and t.hp > was:   # Faithful Shield: a heal leaves a small ward on the one healed
                    _apply_status(t, "shield", 3, (t.hp - was) * c.ak["heal_ward"])
                    log.append(f"{t.name} is warded by {c.name}'s faith.")
                for status in cleansed:
                    if clear_status(t, status):
                        log.append(f"{label} clears {status} from {t.name}.")
            if revive:   # a fallen ally returns: the one it was aimed at, or every one for an ability that reaches all allies
                down = [target] if spec["target"] == "one_ally" else [a for a in allies if a.hp <= 0]
                raised = [t for t in down if raise_up(t, float(revive["share"]))]
                for t in raised:
                    log.append(f"{c.name} raises {t.name}.")
                if not raised:
                    log.append(f"{c.name} finds no one to raise.")
                elif revive.get("once"):
                    c.spent.add(ability_id)
                if spec["target"] == "one_ally" and not raised:
                    return
            gain_for(c, "heal")
            for name, n in (spec.get("stack_gain") or {}).items():
                gain_stacks(c, name, int(n))
            if spec.get("once"):   # Second Wind: once a fight
                c.spent.add(ability_id)
            return
        if kind == "damage":
            jump = spec.get("jump") or {}
            quiet = bool(jump.get("no_counter")) or bool(land and c.ak.get("aerial"))   # the landing of an upgraded Jump cannot be answered (Aerial Mastery)
            dead_before = sum(1 for e in enemies if e.hp <= 0)   # (Killing Spree reads whether a foe fell)
            if (spec.get("storm") or {}).get("random") and not land:   # Ball Lightning, Storm Lord: the bolt finds one foe at random
                pool = sorted((e for e in _alive(enemies) if not _has(e, "airborne")), key=lambda e: e.key)
                reach = [rng.choice(pool)] if pool else []
            consume = spec.get("consume")
            landed_any = False   # Relentless: a skill that lands on no one gives its mana back
            landed_n = 0   # the foes it landed on (Earthshaker)
            stack_marks = None if spec.get("stack_cast") else spec.get("stack_gain")   # a skill marked to build once for the whole cast (Ground Shaker) does so after its blows, not on each
            if spec.get("scatter") and not land:   # Dancing Blades, Petal Storm: each blow finds a foe at random
                for _hit in range(int(spec.get("hits", 1))):
                    pool = sorted((e for e in _alive(enemies) if not _has(e, "airborne")), key=lambda e: e.key)
                    if not pool or c.hp <= 0:
                        break
                    got = strike(c, rng.choice(pool), power, spec["type"], label, spec.get("effects", []), ability_delivery(spec), ability_source(spec), bool(spec.get("reach")), float(spec.get("lifesteal", 0.0)),
                                 stack_marks, quiet, sure, float(spec.get("hit", 0.0)) + accuracy_more, bool(spec.get("resistless")))
                    landed_any = landed_any or got is not None
                reach = []
            for t in reach:
                base = power
                spent_status = None
                slain = False
                if spec.get("slay") and t.hp < float(spec["slay"]) * t.max_hp:   # Death Mark: a foe below a share of its hit points is killed outright
                    slain = True
                    base = (t.hp + t.armour + t.ward + 10.0) * 20.0
                    log.append(f"{label} finds {t.name} nearly spent.")
                if spec.get("per_debuff"):   # Soul Rend: more for each debuff the target carries
                    base *= 1 + float(spec["per_debuff"]) * debuffs_on(t)
                if spec.get("per_enchant"):   # Runic Overload: more for each enchantment the target's gear carries
                    base *= 1 + float(spec["per_enchant"]) * t.enchants
                if spec.get("execute") and t.hp < t.max_hp * float(spec["execute"]["below"]):   # Executioner's Cut: a foe that is nearly down takes more
                    base *= 1 + float(spec["execute"]["bonus"])
                if consume and _has(t, consume["status"]):   # Combust: the burn's remaining damage goes into the blow; Shatter Point: a frozen foe takes more. Either ends the status
                    held = t.status[consume["status"]]
                    base = (base + held.get("amount", 0.0) * held["turns"] * float(consume.get("damage", 0.0))) * (1 + float(consume.get("bonus", 0.0)))
                    spent_status = consume["status"]
                for held in spec.get("strip") or ():   # Event Horizon: the foe's blessings are torn off before the blow, so a shield does not soak it
                    if clear_status(t, held):
                        log.append(f"{label} strips {held} from {t.name}.")
                if spec.get("elements"):
                    volley(c, t, base, spec, label, quiet, sure)
                else:
                    dealt = 0.0
                    hit_t = False
                    for _hit in range(int(spec.get("hits", 1))):   # Bladestorm, Thousand Blades, Arcane Missiles: the blow is struck again and again
                        if _hit and (t.hp <= 0 or c.hp <= 0):
                            break
                        got = strike(c, t, base, spec["type"], label, spec.get("effects", []), ability_delivery(spec), ability_source(spec), bool(spec.get("reach")), float(spec.get("lifesteal", 0.0)), stack_marks, quiet, sure or slain,
                                     float(spec.get("hit", 0.0)) + accuracy_more, bool(spec.get("resistless")) or slain)
                        landed_any = landed_any or got is not None
                        hit_t = hit_t or got is not None
                        dealt += got or 0.0
                    if hit_t:
                        landed_n += 1
                    if c.echo and spec["target"] == "one_enemy" and not spec.get("spell") and t.hp > 0 and c.hp > 0:   # Saint's Grace: a single-target skill strikes once more, for less
                        log.append(f"{c.name}'s {label} strikes again.")
                        dealt += strike(c, t, base * c.echo, spec["type"], label, [], ability_delivery(spec), ability_source(spec), bool(spec.get("reach")), 0.0, None, quiet, sure) or 0.0
                    if spec.get("siphon") and dealt > 0 and c.hp > 0:   # Void Siphon: what it takes from the foe goes to the ally in most need
                        mates = _alive(allies)
                        friend = min(mates, key=lambda a: (a.hp / a.max_hp, a.key)) if mates else c
                        gift = float(spec["siphon"]) * dealt
                        friend.hp = min(friend.max_hp, friend.hp + gift)
                        log.append(f"{c.name} gives {gift:.1f} hit points to {friend.name}.")
                if spent_status:
                    clear_status(t, spent_status)
                if c.hp <= 0:   # a counter can fell the one who struck
                    break
            if spec.get("beside") and spec["target"] == "one_enemy" and c.hp > 0:   # Cleave: the foe beside the target takes the blow too (the first other foe, as a cleaving weapon's)
                for t in sorted((e for e in _alive(enemies) if e not in reach and not _has(e, "airborne")), key=lambda e: e.key)[:int(spec["beside"])]:
                    got = strike(c, t, power, spec["type"], label, spec.get("effects", []), ability_delivery(spec), ability_source(spec), bool(spec.get("reach")), 0.0, None, quiet, sure)
                    landed_any = landed_any or got is not None
                    if c.hp <= 0:
                        break
            if spec.get("chain") and spec["target"] == "one_enemy" and c.hp > 0:   # Heaven's Wrath: the bolt chains on to every other foe for a share
                for t in sorted((e for e in _alive(enemies) if e not in reach and not _has(e, "airborne")), key=lambda e: e.key):
                    strike(c, t, power * float(spec["chain"]), spec["type"], label, spec.get("effects", []), ability_delivery(spec), ability_source(spec), bool(spec.get("reach")), 0.0, None, quiet, sure)
                    if c.hp <= 0:
                        break
            if spec.get("storm") and not land and int(spec["storm"]["turns"]) > 1:   # the strikes still to come, one at the start of each of the caster's turns
                c.status["storm"] = {"turns": int(spec["storm"]["turns"]) - 1, "amount": 0.0, "ability": ability_id}
            if land and jump.get("rest") and spec["target"] == "one_enemy" and c.hp > 0:   # the rest of the foes take a share of the landing (Dragonfall)
                for t in sorted((e for e in _alive(enemies) if e not in reach and not _has(e, "airborne")), key=lambda e: e.key):
                    strike(c, t, power * float(jump["rest"]), spec["type"], label, spec.get("effects", []), ability_delivery(spec), ability_source(spec), bool(spec.get("reach")), 0.0, None, quiet)
                    if c.hp <= 0:
                        break
            area_skill = spec["target"] == "all_enemies" and ability_source(spec) == "skill" and not land
            if not land and landed_n and c.hp > 0 and (spec.get("stack_cast") or (area_skill and c.ak.get("earthshaker"))):   # Ground Shaker builds once for the cast; Earthshaker builds one for each foe it landed on, up to its limit
                marks = dict(spec.get("stack_gain") or {})
                if area_skill and c.ak.get("earthshaker"):
                    marks["combo"] = max(int(marks.get("combo", 0)), min(int(c.ak["earthshaker"]), landed_n))
                for name, n in marks.items():
                    gain_stacks(c, name, int(n))
            if c.status and c.hp > 0 and not land and spec["target"] == "one_enemy" and ability_source(spec) == "skill" and _has(c, "hail"):   # Hail of Steel: a single-target skill also hits every other foe
                for t in sorted((e for e in _alive(enemies) if e not in reach and not _has(e, "airborne")), key=lambda e: e.key):
                    strike(c, t, power * c.status["hail"]["amount"], spec["type"], label, [], ability_delivery(spec), ability_source(spec), bool(spec.get("reach")), 0.0, None, quiet, sure)
                    if c.hp <= 0:
                        break
            if paid > 0 and c.ak.get("kill_refund") and c.hp > 0 and not land and ability_source(spec) == "skill" and sum(1 for e in enemies if e.hp <= 0) > dead_before:   # Killing Spree: a skill that fells a foe gives its mana back
                c.mp = min(c.mp_max, c.mp + paid)
                log.append(f"{c.name}'s kill gives the mana of {label} back.")
            self_effects(c, spec)
            if spec.get("ally_effects"):   # Warlord's Storm: the party is rallied too
                for ally in _alive(allies):
                    for eff in spec["ally_effects"]:
                        amount = float(eff.get("amount", 0.0))
                        if c.buff_power and STAT_OF.get(eff["status"], ("", 0))[1] > 0:
                            amount *= 1 + c.buff_power
                        _apply_status(ally, eff["status"], int(eff["turns"]) + c.buff_turns, amount, **_params(eff))
                log.append(f"{c.name}'s {label} rallies the party.")
            if spec.get("relay") and c.hp > 0:   # Press the Attack: the next ally to act deals more
                relay[c.side] = (float(spec["relay"]), c.key)
            if c.refund_miss and paid > 0 and reach and not landed_any and not land and not gratis:   # Relentless
                c.mp = min(c.mp_max, c.mp + paid)
                log.append(f"{c.name}'s {label} found no mark, and the mana comes back.")
            if c.spellstrike and not spec.get("spell") and not gratis and not land and c.last_spell and c.hp > 0 and rng.random() < c.spellstrike:   # Spellstrike: the last spell is cast again at no cost
                last = content.abilities[c.last_spell]
                aim = target if target.hp > 0 and target.side != c.side else next(iter(sorted(_alive(enemies), key=lambda e: e.key)), None)
                if aim is not None and last["target"] in ("one_enemy", "all_enemies"):
                    log.append(f"{c.name}'s {label} carries the last spell with it.")
                    use(c, c.last_spell, aim, allies, enemies, gratis=True)
            return
        # buff, debuff and cleanse do no damage. A cleanse removes its statuses first, then its own statuses land.
        cleanse, applied = split_effects(spec.get("effects", []))
        for t in reach:
            if kind == "debuff" and not sure and rng.random() > _hit_chance(cfg, c, t, row_mod(cfg, c, t, fighters, ability_delivery(spec), bool(spec.get("reach")) or c.reach) + accuracy_more, ability_source(spec), ability_delivery(spec), spec.get("type")):
                log.append(f"{c.name}'s {label} misses {t.name}.")
                tape.hit(t, "miss")
                missed(c, t)
                continue
            tape.hit(t, "status")
            for status in cleanse:
                if clear_status(t, status):
                    log.append(f"{label} clears {status} from {t.name}.")
            for eff in applied:
                if eff.get("of") == "target":   # Guard Ally: the caster takes the blows aimed at the one it targeted
                    if t is not c:
                        _apply_status(c, eff["status"], int(eff["turns"]), float(eff.get("amount", 0.0)), **{**_params(eff), "for": t.key})
                        log.append(f"{label}: {c.name} guards {t.name} for {eff['turns']} turns.")
                    continue
                turns, amount = effect_numbers(c, eff) if t.side != c.side else (int(eff["turns"]) + c.buff_turns, float(eff.get("amount", 0.0)))   # (Lingering Song: the buffs it gives last longer)
                if c.buff_power and t.side == c.side and STAT_OF.get(eff["status"], ("", 0))[1] > 0:   # Battle Commander: the stat buffs it gives are worth more
                    amount *= 1 + c.buff_power
                if "max_hp_share" in eff:   # a shield worth a share of the target's best hit points (Prismatic Shield)
                    amount = float(eff["max_hp_share"]) * t.max_hp
                if "caster_hp_share" in eff:   # a shield worth a share of the caster's best hit points (Ward)
                    amount = float(eff["caster_hp_share"]) * c.max_hp
                if eff["status"] == "shield" and c.shield_bonus:   # Steady Hands: the shields it gives absorb more
                    amount *= 1 + c.shield_bonus
                params = _params(eff)
                if eff.get("copies") and c.mirror_copies:   # Hall of Mirrors: a Mirror Image makes more copies
                    params["uses"] = int(params.get("uses", 1)) + c.mirror_copies
                if params.get("by") == "caster":   # Shared Burden: the ally holds the burden, and it is this caster who bears half of it
                    params["by"] = c.key
                if params.get("type") == "last":   # Elemental Weapon: the element of the last spell cast
                    params["type"] = c.last_type or "fire"
                if eff.get("burst"):
                    params["burst"] = amount
                _apply_status(t, eff["status"], turns, amount, **params)
                if eff["status"] in STAT_OF:
                    log.append(f"{label} leaves {t.name} with {stat_status_words(eff['status'], amount, eff)} for {turns} turns.")
                else:
                    log.append(f"{label} leaves {t.name} {eff['status']} for {turns} turns.")
        if spec.get("duel") and reach and c.hp > 0 and reach[0].hp > 0:   # Perfect Duel: the caster and the foe strike no one else, and no one else strikes either
            foe = reach[0]
            turns = int(spec["duel"]["turns"])
            _apply_status(c, "duel", turns + 1, 0.0, partner=foe.key)
            _apply_status(foe, "duel", turns, 0.0, partner=c.key)
            log.append(f"{c.name} and {foe.name} are bound in a duel for {turns} turns.")
        if spec.get("restore_mp"):   # Mana Tap
            c.mp = min(c.mp_max, c.mp + float(spec["restore_mp"]) * c.mp_max)
            log.append(f"{c.name} draws mana back.")
        self_effects(c, spec)

    # --- a foe's intent ------------------------------------------------------------------------------------------------------------
    # A foe chooses its next action when its last turn ends (and before the first round), not on the turn itself, and carries that choice out when its
    # turn comes. The draws for its target are made here, in that one place, so a fight is as deterministic as it was. Some foes say what they chose
    # (a boss, a foe far beyond the party, a big ability): the tape writes an `intent` event, and the page shows it before the player decides.
    plans: dict = {}   # a foe's key -> {"kind": "ability" | "blow", "id", "target"}

    def decide(c: Combatant, allies, enemies):
        if not _alive(enemies):
            return None
        choice = pick_ability(c, allies, enemies) if c.abilities else None
        if choice is not None:
            return {"kind": "ability", "id": choice[0], "target": choice[1]}
        pool = sorted(taunted(enemies, c), key=lambda f: f.key)
        if not pool:   # every foe is out of reach (in the air)
            return None
        target = min(pool, key=lambda f: (f.hp, f.key)) if rng.random() < 0.5 else rng.choice(pool)
        return {"kind": "blow", "id": "blow", "target": target}

    def holds(c: Combatant, plan: dict, allies, enemies) -> bool:
        """Whether a plan still stands on the foe's turn: its target is still there, and it can still pay for it."""
        target = plan["target"]
        if target.hp <= 0:
            return False
        if plan["kind"] == "blow":
            return target in taunted(enemies, c)
        spec = content.abilities[plan["id"]]
        if c.mp < spell_cost(c, spec) or hp_short(c, spec) or _has(c, "silence") or not opener_ok(c, spec):
            return False
        if spec["kind"] == "heal":
            return target in _alive(allies) and target.hp < cfg["heal_below"] * target.max_hp
        if spec["kind"] == "summon":
            return can_summon(c)
        if spec["target"] in ("one_enemy", "all_enemies"):
            return target in taunted(enemies, c)
        if spec["target"] in ("one_ally", "all_allies"):
            return target in _alive(allies)
        return target is c

    def why_said(c: Combatant, plan: dict, enemies) -> str:
        """Why this foe says what it will do ("" when it does not): a boss; a big ability (its power, against the foe's own blow); a foe far beyond the party."""
        if c.boss:
            return "boss"
        if plan["kind"] == "ability":
            spec = content.abilities[plan["id"]]
            if spec["kind"] == "damage" and ability_power(c, spec) >= (cfg.get("intent") or {}).get("big_ability", 1.5) * max(c.attack, 0.1):
                return "big_ability"
        from .knowledge import far_beyond
        strongest = max((f.max_hp * max(f.attack, 0.1) for f in _alive(enemies)), default=0.0)
        return "far_above" if strongest > 0 and far_beyond(content, strongest, c.max_hp * max(c.attack, 0.1)) else ""

    def replan(c: Combatant) -> None:
        """The foe's last turn is over: choose the next one, and say it if it is the kind that says it."""
        if c.hp <= 0 or c.key in controllers or c.side != "foes":
            return
        allies, enemies = sides(c)
        plan = decide(c, allies, enemies)
        plans[c.key] = plan
        if plan is None or tape.events is None:
            return
        why = why_said(c, plan, enemies)
        if not why:
            return
        if plan["kind"] == "ability":
            spec = content.abilities[plan["id"]]
            label, dtype, base = move_label(c, plan["id"], spec), spec.get("type"), ability_power(c, spec) * (1 + spend_share(c, spec))
            reach = group_of(c, spec["target"], plan["target"], allies, enemies, spec.get("ally_row"))
            hurts = spec["kind"] == "damage"
            how, reaches, src = ability_delivery(spec), bool(spec.get("reach")) or c.reach, ability_source(spec)
        else:
            label, dtype, base, reach, hurts = "attack", c.attack_type, c.attack, [plan["target"]], True
            how, reaches, src = c.blow_delivery, c.reach, "blow"
        rows = []
        if hurts:
            for t in reach:
                if t.side == c.side:
                    continue
                mod = row_mod(cfg, c, t, fighters, how, reaches)
                one, braced = (strike_estimate(cfg, c, t, base, dtype, braced=False, mod=mod, source=src, delivery=how),
                               strike_estimate(cfg, c, t, base, dtype, braced=True, mod=mod, source=src, delivery=how))
                rows.append({"key": t.key, "hit": one["hit"], "lo": one["lo"], "hi": one["hi"], "braced_lo": braced["lo"], "braced_hi": braced["hi"]})
        tape.intent(c, plan, label, why, reach, rows)

    def land_turn(c: Combatant, allies, enemies) -> None:
        """A turn of a fighter in the air: it stays up (a jump of 2 turns spends one so), or it lands. The landing is its action: the ability's own blow, at the target it
        took off at (or the weakest foe in reach when that one has fallen), on every foe for an ability that hits all of them."""
        record = c.status["airborne"]
        record["turns"] -= 1
        if record["turns"] > 0:
            tape.begin(c, "airborne")
            log.append(f"{c.name} is still in the air.")
        else:
            c.status.pop("airborne")
            spec = content.abilities[record["ability"]] if record.get("ability") else {"target": "self"}   # (Frozen Time has no blow to land with)
            pool = taunted(enemies, c) if spec["target"] == "one_enemy" else _alive(enemies)
            aimed = next((e for e in pool if e.key == record.get("target")), None) or (min(pool, key=lambda e: (e.hp, e.key)) if pool else None)
            if not record.get("ability"):
                tape.begin(c, "airborne")
                log.append(f"{c.name} steps back into time.")
            elif aimed is None:
                tape.begin(c, "airborne")
                log.append(f"{c.name} lands, and no one is there.")
            else:
                log.append(f"{c.name} comes down on {aimed.name}." if spec["target"] == "one_enemy" else f"{c.name} comes down on the foes.")
                use(c, record["ability"], aimed, allies, enemies, land=True)
        end_turn(c)
        replan(c)

    def lost_turn(actor: Combatant, action: str, text: str, net: bool = True, net_now: bool = False) -> None:
        """A turn taken away (petrified, frozen, shocked, charmed, asleep): it is written down, what the fighter meant to do comes to nothing, and the turn ends. The safety net
        (T53): a fighter that has lost its turn to a petrify, freeze, shock or charm is `steady` for its next turn, so none of the four can land on it and it cannot lose that turn
        too. A hold that still has turns on it (a freeze of two turns) runs its course first and the net follows it; a shock is a chance, not a hold, so its loss ends it at once
        (`net_now`). `net` False (the sleepers) is no net at all."""
        tape.begin(actor, action)
        log.append(text)
        plans.pop(actor.key, None)   # what it meant to do comes to nothing
        def steady() -> None:
            if net and actor.hp > 0 and (net_now or not any(_has(actor, s) for s in TURN_LOSERS if s != "shock")):
                actor.status["steady"] = {"turns": int(cfg.get("steady_turns", 1)), "amount": 0.0}
                log.append(f"{actor.name} steadies.")
        end_turn(actor, steady)
        replan(actor)

    def defer(actor: Combatant) -> bool:
        """A fighter staggered after the round's order was set acts after everyone who is not (T53): its place in the queue goes to the back, with its second action behind its
        first. Once a round; False when it is not staggered, has been moved, or no one who is not staggered is left to act."""
        if not (actor.status and _has(actor, "stagger")) or actor.key in deferred or not any(q[0].hp > 0 and not (q[0].status and _has(q[0], "stagger")) for q in queue):
            return False
        deferred.add(actor.key)
        mine = [q for q in queue if q[0] is actor]
        queue[:] = [q for q in queue if q[0] is not actor] + [(actor, False)] + mine
        return True

    def fear_aim(actor: Combatant, enemies, wanted) -> Combatant | None:
        """Whom a frightened fighter's attack goes to: the one it meant to strike if that is a foe it can reach, else the weakest foe it can (None: no one)."""
        pool = sorted(taunted(enemies, actor), key=lambda f: (f.hp, f.key))
        if wanted is not None and wanted in pool:
            return wanted
        return pool[0] if pool else None

    def fire_sets(actor: Combatant, enemies) -> None:
        """Before a fighter acts, each enemy of it that holds a Set strikes it, with that ability's blow. A Set made after this fighter had acted this round does not
        strike it (until the next round); a Set that is not `every` strikes once, the first foe to act; one that is strikes each foe, once a round. A fighter that is petrified, asleep
        or charmed is not struck: it is not acting, and a holder who is petrified, asleep or afraid does not strike (a Set is a skill, and fear forbids those). A fighter that is hidden is not struck (the one in the air never
        reaches here: it lands instead)."""
        if actor.status and _has(actor, "hidden"):
            return
        for holder in sorted(_alive(enemies), key=lambda h: h.key):
            record = holder.status.get("set") if holder.status else None
            if record is None or record["turns"] <= 0 or any(_has(holder, s) for s in ("petrify", "asleep", "fear", "airborne")):
                continue
            if (record["round"] == rounds and actor.key in record["acted"]) or record["hit"].get(actor.key) == rounds:
                continue
            record["hit"][actor.key] = rounds
            if not record["every"]:
                holder.status.pop("set")
            spec = content.abilities[record["ability"]]
            label = move_label(holder, record["ability"], spec)
            tape.begin(holder, "ability", record["ability"], label, reaction="set")
            log.append(f"{holder.name}'s {label} catches {actor.name} before it acts.")
            strike(holder, actor, ability_power(holder, spec) * (1 + holder.ak.get("set_power", 0.0)) * record.get("share", 1.0), spec["type"], label, spec.get("effects", []), ability_delivery(spec), ability_source(spec), bool(spec.get("reach")),
                   float(spec.get("lifesteal", 0.0)), spec.get("stack_gain"))
            if holder.ak.get("set_stagger") and actor.hp > 0 and rng.random() < holder.ak["set_stagger"]:   # Bulwark of Steel: the Set blow can stagger the foe it catches
                _apply_status(actor, "stagger", 1, 1.0)
                if _has(actor, "stagger"):
                    log.append(f"{actor.name} is staggered by {holder.name}'s {label}.")
            tape.settle()
            tape.seal()
            if actor.hp <= 0:
                return

    for foe in foes:   # before the first round: what each foe means to do first
        replan(foe)

    while rounds < cfg["max_rounds"] and _alive(party) and _alive(foes) and not fled:
        rounds += 1
        if live is not None:
            live["round"] = rounds
        tape.round_start(rounds, cfg)
        took_turn.clear()
        deferred.clear()
        begun.clear()
        for each in fighters:
            each.now = rounds
        turns = []
        for first in sorted(_alive(fighters), key=lambda f: _rank(f, cfg)):
            turns.append((first, False))
            if first.status and _has(first, "act_twice"):
                turns.append((first, True))   # holds `act_twice` as the round begins: a second action straight after the first
        queue[:] = turns
        while queue:
            actor, bonus = queue.pop(0)
            if actor.hp <= 0 or not _alive(party) or not _alive(foes):
                continue
            if not bonus and defer(actor):
                continue
            if bonus:
                if actor.key not in took_turn:   # the first action never came (it lost the turn): no second one
                    continue
                bonus_now.add(actor.key)
            if live is not None:
                _publish_order(live, fighters, cfg, actor.key)  # the whole fight's order, for the page's timeline
            fresh = not bonus and actor.key not in begun   # (a fighter put back by a stagger has begun its turn already: no second tick)
            if fresh:
                begun.add(actor.key)
                tick(actor)
            if actor.hp <= 0:
                bonus_now.discard(actor.key)
                continue
            if fresh:
                actor.defending = False
            allies, enemies = sides(actor)
            if fresh and actor.status and _has(actor, "set"):   # a Set stands for the holder's turns, counted as its turn begins
                actor.status["set"]["turns"] -= 1
                if actor.status["set"]["turns"] <= 0:
                    actor.status.pop("set")
                    log.append(f"{actor.name}'s stand ends.")
            if fresh and actor.status and _has(actor, "storm"):   # a storm cast earlier strikes as this turn begins
                fire_storm(actor, enemies)
                if not _alive(foes):
                    continue
            if not bonus and not _has(actor, "petrify") and not _has(actor, "asleep") and not _has(actor, "charm") and not _has(actor, "airborne") and any(e.status and "set" in e.status for e in enemies):
                fire_sets(actor, enemies)   # a reaction before this fighter acts
                if actor.hp <= 0:
                    continue
                if defer(actor):   # (staggered by it: it acts after the others)
                    continue
            if actor.status and (_has(actor, "freeze") or (_has(actor, "shock") and not _has(actor, "steady"))):   # frozen: no turn; shocked: no turn with the chance the shock carries (not the turn after one was lost)
                cause = "freeze" if _has(actor, "freeze") else ("shock" if rng.random() < _amount(actor, "shock", 0.0) else "")
                if cause:
                    lost_turn(actor, "frozen" if cause == "freeze" else "shocked", f"{actor.name} is {'frozen solid' if cause == 'freeze' else 'shocked'} and loses the turn.", net_now=cause == "shock")
                    continue
            if actor.status and _has(actor, "petrify"):   # stone: the turn is lost
                lost_turn(actor, "petrified", f"{actor.name} is turned to stone and loses the turn.")
                continue
            if actor.status and _has(actor, "asleep"):   # the den's sleepers: the turn is lost, and the safety net does not cover it
                lost_turn(actor, "asleep", f"{actor.name} is asleep and loses the turn.", net=False)
                continue
            if actor.status and _has(actor, "charm"):   # charmed: a stop, the turn is lost (until a blow breaks it)
                lost_turn(actor, "charmed", f"{actor.name} is charmed and loses the turn.")
                continue
            if actor.status and (_has(actor, "discord") or _has(actor, "puppet")):   # confused: the next action is a basic blow at a fighter picked at random, its own side included (Discord); or at itself (Puppet Strings)
                mode = "puppet" if _has(actor, "puppet") else "discord"
                clear_status(actor, mode)
                pool = [actor] if mode == "puppet" else sorted((f for f in _alive(fighters) if f is not actor and not _has(f, "airborne")), key=lambda f: f.key)
                if pool:
                    victim = pool[0] if mode == "puppet" else rng.choice(pool)
                    plans.pop(actor.key, None)
                    tape.begin(actor, "blow", "blow", "attack")
                    log.append(f"{actor.name}, " + ("pulled by strings," if mode == "puppet" else "confused,") + f" strikes {'itself' if victim is actor else victim.name}.")
                    blow(actor, victim)
                    end_turn(actor)
                    replan(actor)
                    continue
            afraid = bool(actor.status) and _has(actor, "fear")   # afraid: the turn is taken, but only as an attack or a brace (T53)
            if afraid:
                log.append(f"{actor.name} is afraid and can only attack or defend.")
            took_turn.add(actor.key)
            actor.acted_in = rounds
            if not bonus:
                actor.turns += 1
            if relay and actor.side in relay and relay[actor.side][1] != actor.key and not bonus:   # Press the Attack: the next ally to act deals more
                share, _caller = relay.pop(actor.side)
                _apply_status(actor, "attack_up", 1, share)
                log.append(f"{actor.name} presses the attack ({share * 100:.0f}% more damage).")
            if actor.status and _has(actor, "airborne"):   # in the air: the turn is spent staying there, or landing (the second action of an act-twice round is not)
                if bonus:
                    bonus_now.discard(actor.key)
                else:
                    land_turn(actor, allies, enemies)
                continue
            if actor.side == "party" and actor.key not in controllers:  # a controlled fighter chooses their own potion and retreat
                hurt = [a for a in _alive(allies) if a.hp < cfg["potion_below"] * a.max_hp]
                if actor.potions > 0 and hurt:
                    tape.begin(actor, "potion", "healing_potion", "healing potion")
                    patient = min(hurt, key=lambda a: (a.hp / a.max_hp, a.key))
                    patient.hp = min(patient.max_hp, patient.hp + cfg["potion_heal"])
                    actor.potions -= 1
                    potions_used[actor.key] = potions_used.get(actor.key, 0) + 1
                    log.append(f"{actor.name} drinks a healing potion." if patient is actor else f"{actor.name} gives {patient.name} a healing potion.")
                    end_turn(actor)
                    continue
                losing = sum(a.hp for a in _alive(allies)) < 0.25 * sum(a.max_hp for a in allies)
                if can_flee and losing and not seated() and not _has(actor, "root") and rng.random() < cfg["flee_base"]:   # (only a side with no player in it decides for itself)
                    tape.begin(actor, "retreat")
                    fled = True
                    log.append(f"{actor.name} calls the retreat.")
                    break
            # a controller is asked once; None hands the turn to the CPU
            action = controllers[actor.key](actor, allies, enemies) if actor.key in controllers else None
            if afraid and action is not None and action[0] in ("ability", "scroll"):   # afraid: no skill, spell or scroll; the turn is an attack, or a brace with no one to strike
                aim = fear_aim(actor, enemies, action[-1] if action[-1] in enemies else None)
                action = ("blow", aim) if aim is not None else ("brace",)
            if action is not None and action[0] in ("blow", "ability", "scroll") and len(action) > 1 and _alive(enemies):   # a single-target blow at a hidden foe goes to one that can be seen
                aimed_at = action[-1]
                single = action[0] == "blow" or content.abilities.get(action[1], {}).get("target") == "one_enemy"
                if single and aimed_at in enemies and (_has(aimed_at, "airborne") or (_has(aimed_at, "hidden") and not actor.ignore_guard)):
                    legal = sorted(taunted(enemies, actor), key=lambda f: (f.hp, f.key))
                    if legal and aimed_at not in legal:
                        action = (*action[:-1], legal[0])
            if action is not None:
                if action[0] == "ability" and actor.mp >= spell_cost(actor, content.abilities[action[1]]):
                    use(actor, action[1], action[2], allies, enemies)
                elif action[0] == "scroll" and actor.scrolls.get(action[1], 0) > 0 and action[1] in content.spells and not _has(actor, "silence"):
                    actor.scrolls[action[1]] -= 1
                    scrolls_used.setdefault(actor.key, {})
                    scrolls_used[actor.key][action[1]] = scrolls_used[actor.key].get(action[1], 0) + 1
                    log.append(f"{actor.name} reads a scroll of {content.spells[action[1]]['label']}.")
                    use(actor, action[1], action[2], allies, enemies, free=True)
                elif action[0] == "blow" and taunted(enemies, actor) and not _has(action[1], "airborne"):
                    tape.begin(actor, "blow", "blow", "attack")
                    blow(actor, action[1])
                elif action[0] == "brace":
                    tape.begin(actor, "brace")
                    actor.defending = True
                    log.append(f"{actor.name} braces behind their guard.")
                elif action[0] == "potion" and actor.potions > 0 and action[1].hp > 0:
                    tape.begin(actor, "potion", "healing_potion", "healing potion")
                    patient = action[1]
                    patient.hp = min(patient.max_hp, patient.hp + cfg["potion_heal"])
                    actor.potions -= 1
                    potions_used[actor.key] = potions_used.get(actor.key, 0) + 1
                    log.append(f"{actor.name} drinks a healing potion." if patient is actor else f"{actor.name} gives {patient.name} a healing potion.")
                elif action[0] == "retreat" and _has(actor, "root"):
                    tape.begin(actor, "retreat_failed")
                    log.append(f"{actor.name} is rooted and cannot retreat.")
                elif action[0] == "retreat" and can_flee:
                    chasers = [f for f in enemies if f.hp > 0]
                    if chasers and rng.random() >= flee_chance(cfg, actor, chasers):   # the foes are on them: the attempt uses the turn
                        cutter = max(chasers, key=lambda f: (_speed(f, cfg), f.key))
                        tape.begin(actor, "flee_failed", cutter.key, cutter.name)
                        log.append(f"{actor.name} tries to break away, but {cutter.name} cuts off the retreat.")
                    else:
                        tape.begin(actor, "retreat")
                        fled = True
                        log.append(f"{actor.name} calls the retreat.")
                        break
                end_turn(actor)
                continue
            if actor.side == "foes":   # a foe carries out what it chose at the end of its last turn (or chooses again if that no longer holds)
                plan = plans.pop(actor.key, None)
                if plan is None or not holds(actor, plan, allies, enemies):
                    plan = decide(actor, allies, enemies)
                if afraid and plan is not None:   # afraid: a basic attack (on the one it meant to strike if that is a foe), or a brace when badly hurt
                    aim = fear_aim(actor, enemies, plan["target"] if plan["target"] in enemies else None)
                    plan = {"kind": "brace"} if aim is None or actor.hp < cfg["defend_below"] * actor.max_hp else {"kind": "blow", "target": aim}
                if plan is None:
                    pass
                elif plan["kind"] == "brace":
                    tape.begin(actor, "brace")
                    actor.defending = True
                    log.append(f"{actor.name} braces behind their guard.")
                elif plan["kind"] == "ability":
                    use(actor, plan["id"], plan["target"], allies, enemies)
                else:
                    tape.begin(actor, "blow", "blow", "attack")
                    blow(actor, plan["target"])
                end_turn(actor)
                replan(actor)
                if live is not None and live.get("pace") and controllers:
                    time.sleep(live["pace"])
                continue
            choice = pick_ability(actor, allies, enemies) if actor.abilities and not afraid else None
            if choice is not None:
                use(actor, choice[0], choice[1], allies, enemies)
            elif not taunted(enemies, actor):   # no one left, or every foe is out of reach
                pass
            elif afraid and actor.hp < cfg["defend_below"] * actor.max_hp:   # afraid and badly hurt: it defends (no die)
                tape.begin(actor, "brace")
                actor.defending = True
                log.append(f"{actor.name} braces behind their guard.")
            elif actor.side == "party" and actor.hp < cfg["brace_below"] * actor.max_hp and rng.random() < 0.5:
                tape.begin(actor, "brace")
                actor.defending = True  # braces: the next blow against them is softened
                log.append(f"{actor.name} braces behind their guard.")
            else:
                pool = sorted(taunted(enemies, actor), key=lambda f: f.key)
                target = min(pool, key=lambda f: (f.hp, f.key)) if actor.side == "foes" and rng.random() < 0.5 \
                    else rng.choice(pool)
                tape.begin(actor, "blow", "blow", "attack")
                blow(actor, target)
            end_turn(actor)
            if live is not None and live.get("pace") and controllers and actor.key not in controllers:
                time.sleep(live["pace"])  # a viewer with a player present can follow each CPU action as it happens
        tape.settle()   # a retreat ends the round without a count-down: the action is still written down
        tape.seal()
        tape.round_end()
        for f in fighters:
            f.opening = False   # the opening strike is for round 1 only

    if fled:
        winner = "fled"
    elif _alive(party) and not _alive(foes):
        winner = "party"
    elif _alive(foes) and not _alive(party):
        winner = "foes"
    else:
        winner = "draw"
    tape.end(winner, rounds, loot)
    for f in fighters:   # stacks and stances last as long as the fight: nobody carries one out of it
        f.stacks.clear()
        f.spent.clear()
        f.aura_scoped = []
        f.seen.clear()
        f.last_type = ""
        f.after_spell, f.last_spell, f.spells_cast = False, "", 0
        f.turns, f.last_attack_turn, f.last_hit, f.last_aim, f.last_skill_delivery = 0, -9, "", "", ""
        f.skills_used, f.focus_n = 0, 0
        f.acted_in, f.now, f.skill_seen = 0, 0, False
        f.built.clear()
        f.idle.clear()
        f.team = []
        f.read.clear()
        f.act = {}
        for stance in STANCES:
            f.status.pop(stance, None)
    if summoned_keys:   # a summoned creature is gone when the fight is: nothing outside it knows its key
        fighters = [f for f in fighters if f.key not in summoned_keys]
        fallen[:] = [k for k in fallen if k not in summoned_keys]
        killers = {k: v for k, v in killers.items() if k not in summoned_keys}
    return Result(
        winner=winner, rounds=rounds, log=log,
        hp={f.key: f.hp for f in fighters}, potions_used=potions_used, fallen=fallen, loot=loot,
        mp={f.key: f.mp for f in fighters}, abilities_used=abilities_used, scrolls_used=scrolls_used, killers=killers,
    )


# --- recovery --------------------------------------------------------------------

def camp_gain(cfg: dict, fighter: Combatant, has_kit: bool) -> float:
    """Hit points a fighter recovers from a safe room. Only a party with a camp kit recovers anything."""
    if not has_kit:
        return 0.0
    return max(0.0, min(fighter.max_hp - fighter.hp, cfg["camp_rest"] * fighter.max_hp))


def seated_controllers(world, party: list[Combatant], foes: list[Combatant], can_flee: bool = True,
                       live: dict | None = None) -> dict:
    """A controller for each controlled person in the party whose player has a seat (world.settings["seats"], player id to
    Seat). Their turn waits on the seat, which pauses the cycle until the player's choice comes in (docs/PLAYABLE_PLAN.md,
    T13). A CPU fighter, or a player with no seat, gets no controller, so the CPU plays them as before. live is the dict
    the fight is run with, so the seat can show the round it is in."""
    seats = world.settings.get("seats") or {}
    everyone = party + foes
    controllers = {}
    taped = set()
    for fighter in party:
        person = world.npcs.get(fighter.key)
        seat = seats.get(getattr(person, "controlled_by", "")) if person is not None else None
        if seat is not None:
            if live is not None and id(seat) not in taped:  # this fight's events are the seat's from now on (a new fight, a new number)
                taped.add(id(seat))
                seat.events = live.setdefault("events", [])
                seat.live = live  # what the fight paid is written here once it is settled (set_rewards)
                seat.fight_no = getattr(seat, "fight_no", 0) + 1  # (a stand-in seat in a test may not have the counter yet)
            controllers[fighter.key] = _seat_turn(seat, everyone, _cfg(world.content), can_flee, live,
                                                  abilities=world.content.abilities, world=world, person=person)
    return controllers


RESULT_WORDS = {"party": "victory", "foes": "defeat", "fled": "fled"}


def set_rewards(live: dict | None, content, people: dict, gained: dict, items: dict | None = None, coin: dict | None = None,
                owed: dict | None = None, when: str = "now", bonus: dict | None = None, levels: dict | None = None) -> None:
    """Write down what a fight paid, for the page's conclusion screen (outro_of). `people` is {id: person}; `gained` is {id: experience this fight earned them}.
    `items` is what was found if the fight's own loot is not all of it (a hunt's drops), `coin` {id: coin}. `when` says when the experience is paid: "now"
    (a hunt, at the end of the beat; a player's party in a dungeon run, right after each fight, X1) or "run_end" (a computer's party pays it when it comes out), and `owed` is then what the run has earned so far,
    which is what the level-ups are worked out from. `levels` is {id: the levels reached}, when the caller knows them better than they can be worked out from `gained` (a hunt pays a player
    at once, so their experience already includes it). `bonus` is {id: multiplier} for those whose experience the punch-up rule multiplied (xp_rules.punch_up_mult).
    Nothing here is read by the simulation."""
    if live is None:
        return
    from .character import levels_after
    total = owed if owed is not None else gained
    live["rewards"] = {
        "xp": {k: round(v, 2) for k, v in gained.items()}, "coin": {k: round(v, 2) for k, v in (coin or {}).items()},
        "items": ({k: round(v, 2) for k, v in items.items()} if items is not None else None),
        "levels": {k: (levels[k] if levels is not None and k in levels else levels_after(people[k], content, total.get(k, 0.0))) for k in gained if k in people}, "when": when,
        "bonus": {k: round(v, 2) for k, v in (bonus or {}).items() if v > 1.0 + 1e-9}}


def outro_of(content, events: list, own_key: str | None, live: dict | None = None) -> dict | None:
    """The fight's conclusion, worked out from its event tape alone (plus what the caller wrote down as paid, `live["rewards"]`), or None until the tape has
    its end. Per fighter on the player's side: damage dealt (every hit and crit an actor's action landed, on any target), damage taken (every hit that landed
    on them, and damage from burning or poison), healing done (what an action of theirs restored, to anyone, themselves included; regeneration is not counted)
    and whether they fell. Then the result (victory, defeat or fled), the rounds, the experience, coin and items, and the levels the experience reaches.
    `pending` is true while the caller has yet to say what was paid."""
    end = next((e for e in reversed(events) if e["type"] == "end"), None)
    first = next((e for e in events if e["type"] == "lineup"), None)
    if end is None or first is None:
        return None
    rows = {f["key"]: {"key": f["key"], "name": f["name"], "level": f.get("level") or 0, "dealt": 0.0, "taken": 0.0, "healed": 0.0, "fell": False, "finished": []}
            for f in first["fighters"] if f["side"] == "party"}
    foe_line = {f["key"]: f["line"] for e in events if e["type"] in ("lineup", "summon") for f in e["fighters"] if f.get("line")}   # the line a foe belongs to, for the page
    for e in events:
        if e["type"] == "turn":
            for t in e["targets"]:
                if t.get("amount") and e["side"] != t["side"] and e["actor"] in rows:
                    rows[e["actor"]]["dealt"] += t["amount"]
                if t.get("amount") and t["key"] in rows:
                    rows[t["key"]]["taken"] += t["amount"]
                if t.get("healed") and e["actor"] in rows:
                    rows[e["actor"]]["healed"] += t["healed"]
                if t.get("fell") and t["key"] in rows:
                    rows[t["key"]]["fell"] = True
                if t.get("revived") and t["key"] in rows:   # raised again: it did not fall, whatever it did before (the next fall of it counts)
                    rows[t["key"]]["fell"] = False
                if t.get("fell") and t["side"] == "foes" and e["actor"] in rows:
                    rows[e["actor"]]["finished"].append({"name": t["name"], "round": e["round"], **({"line": foe_line[t["key"]]} if t["key"] in foe_line else {})})
        elif e["type"] == "tick" and e["actor"] in rows:
            if not e.get("heal"):
                rows[e["actor"]]["taken"] += e["amount"]
            if e.get("fell"):
                rows[e["actor"]]["fell"] = True
    rewards = (live or {}).get("rewards")
    pending = rewards is None and bool((live or {}).get("expects_rewards"))
    rewards = rewards or {}
    xp, coin, levels = rewards.get("xp") or {}, rewards.get("coin") or {}, rewards.get("levels") or {}
    from . import xp_rules
    mult = (rewards.get("bonus") or {}).get(own_key, 1.0)
    for key, row in rows.items():
        row.update(dealt=round(row["dealt"], 1), taken=round(row["taken"], 1), healed=round(row["healed"], 1), xp=xp.get(key, 0.0))
    from .lore import item_label
    found = rewards.get("items")
    if found is None:
        found = end.get("loot") or {}
    return {"result": RESULT_WORDS.get(end["winner"], "draw"), "rounds": end["rounds"], "you": own_key, "pending": pending,
            "fighters": sorted(rows.values(), key=lambda r: r["key"] != own_key), "xp": xp.get(own_key, 0.0), "xp_when": rewards.get("when", "now"), "coin": coin.get(own_key, 0.0),
            "xp_bonus": mult, "xp_bonus_text": xp_rules.punch_up_text(mult),
            "levels": levels.get(own_key, []),
            "items": [{"id": k, "label": item_label(content, k) or k.replace("_", " "), "qty": q} for k, q in sorted(found.items()) if q > 1e-9]}


def party_seat(world, people) -> object | None:
    """The first seat of a controlled person in this party, or None if no member is seated (a CPU party)."""
    seats = world.settings.get("seats") or {}
    for person in people:
        seat = seats.get(getattr(person, "controlled_by", ""))
        if seat is not None:
            return seat
    return None


def ability_views(abilities: dict, actor, allies, enemies, cfg: dict | None = None, ids: list | None = None, free: bool = False) -> list[dict]:
    """The actor's own abilities, in the order their skills list them, for the seat: each with its label, its mp cost,
    whether the actor can use it now (silence and mana both count), and the keys it may take this turn. A harmful
    ability reaches the standing foes, a healing or buffing one the standing allies, a self-only one only the actor.
    With the combat config (cfg) each also says what it would do: `reason` when it is not usable (in words), and `estimate`, per target: the
    hit chance and the damage range of a damaging ability (strike_estimate), the hit chance of a debuff, or `heal` for a healing one."""
    views = []
    for ability_id in (actor.abilities if ids is None else ids):   # `ids` and `free` are for the scrolls: the spells named, at no mana
        spec = abilities[ability_id]
        spec = {**spec, "mp": 0} if free else {**spec, "mp": spell_cost(actor, spec)} if (spec.get("spell") or actor.twin_cast or (actor.status and _has(actor, "skills_free"))) and (actor.scoped or actor.status or actor.cycle_cost or actor.twin_cast or actor.weaving) else spec   # the mana it costs this fighter now
        if spec.get("mp_all") and not free:   # Final Genesis: the whole pool (a scroll still costs nothing)
            spec = {**spec, "mp": spell_cost(actor, spec)}
        if spec["target"] in ("one_enemy", "all_enemies"):
            targets = [f.key for f in _alive(enemies) if not _has(f, "airborne")]   # a foe in the air is out of reach
            if spec["target"] == "one_enemy" and any(_has(f, "hidden") for f in _alive(enemies)):   # a hidden foe is no legal target of a single-target blow
                targets = [f.key for f in _alive(enemies) if not _has(f, "hidden") and not _has(f, "airborne")] or targets
        elif spec["target"] in ("one_ally", "all_allies"):
            targets = [f.key for f in _alive(allies)]
            if spec.get("revive") and spec["target"] == "one_ally":   # a raise is aimed at a fallen ally (a summoned creature is gone for good)
                targets = [f.key for f in allies if f.hp <= 0 and not f.summoned_by]
        else:  # self-only
            targets = [actor.key]
        view = {"id": ability_id, "label": spec.get("label", ability_id) if (free or spec.get("spell")) else move_label(actor, ability_id, spec), "mp": spec["mp"],
                "usable": actor.mp >= spec["mp"] and not hp_short(actor, spec) and not _has(actor, "silence") and not _has(actor, "fear") and opener_ok(actor, spec) and not (spec.get("once") and ability_id in actor.spent) and not (spec.get("revive") and (ability_id in actor.spent or (spec["target"] == "one_ally" and not targets))), "targets": targets,
                "description": spec.get("description", "")}  # what it does, in words ('' until written: docs/DESCRIPTIONS_TODO.md)
        if spec.get("spell"):   # the combat screen's Spell book command lists these apart from the skills
            view["spell"] = True
        if spec["target"] in ("all_enemies", "all_allies"):  # hits every standing foe or ally: no target to pick
            view["area"] = True
        if cfg is not None:
            if not view["usable"]:
                view["reason"] = ("Silenced: you cannot use abilities now." if _has(actor, "silence") else
                                  "Afraid: you can only attack or defend." if _has(actor, "fear") else
                                  f"Needs full mana ({spec['mp']:.0f}). You have {max(0.0, actor.mp):.0f}." if actor.mp < spec["mp"] and spec.get("mp_all") else
                                  f"Needs {spec['mp']:g} mana. You have {max(0.0, actor.mp):.0f}." if actor.mp < spec["mp"] else
                                  f"Costs {float(spec['hp_cost']) * actor.max_hp:.0f} hit points. You have {actor.hp:.0f}." if hp_short(actor, spec) else
                                  "Only on your first turn or from hiding." if not opener_ok(actor, spec) else
                                  "Once a fight, and it has been used." if ability_id in actor.spent else "No ally has fallen.")
            pool = {c.key: c for c in (enemies if spec["target"] in ("one_enemy", "all_enemies") else allies) if c.hp > 0}
            if spec["kind"] == "damage" and not spec.get("set"):   # (a Set strikes later: nothing to estimate now)
                power = ability_power(actor, spec) * (1 + spend_share(actor, spec))   # a finisher's estimate counts the stacks it would spend
                how, reaches = ability_delivery(spec), bool(spec.get("reach")) or actor.reach
                view["estimate"] = {key: strike_estimate(cfg, actor, c, power, spec["type"], mod=row_mod(cfg, actor, c, list(allies) + list(enemies), how, reaches), source=ability_source(spec), delivery=how)
                                    for key, c in pool.items() if key in targets}
            elif spec["kind"] == "debuff":
                view["estimate"] = {key: {"hit": int(round(_hit_chance(cfg, actor, c, row_mod(cfg, actor, c, list(allies) + list(enemies), ability_delivery(spec), bool(spec.get("reach")) or actor.reach), ability_source(spec), ability_delivery(spec)) * 100))}
                                    for key, c in pool.items() if key in targets}
            elif spec["kind"] == "heal":
                view["heal"] = int(round(ability_power(actor, spec) * (1 + spend_share(actor, spec))))
        views.append(view)
    for ability_id, reason in (actor.locked.items() if ids is None else ()):  # a skill the weapon in hand cannot use: in the list, greyed, with the reason
        spec = abilities[ability_id]
        views.append({"id": ability_id, "label": spec.get("label", ability_id) if spec.get("spell") else move_label(actor, ability_id, spec), "mp": spec["mp"], "usable": False, "targets": [],
                      "description": spec.get("description", ""), **({"spell": True} if spec.get("spell") else {}), **({"reason": reason} if cfg is not None else {})})
    return views


def _seat_turn(seat, everyone: list[Combatant], cfg: dict, can_flee: bool = True, live: dict | None = None,
               abilities: dict | None = None, world=None, person=None):
    def controller(actor, allies, enemies):
        # the turn order for the page's timeline: everyone still standing, by speed, as the fight will run them
        alive = sorted((f for f in everyone if f.hp > 0), key=lambda f: _rank(f, cfg))
        seat.order = [{"key": f.key, "name": f.name, "side": f.side} for f in alive]
        seat.round = int(live.get("round", 0)) if live is not None else 0  # the round the fight is in
        # which choices are allowed on this turn, so the page can disable the rest
        hurt = sorted(a.key for a in allies if 0 < a.hp < a.max_hp)  # a potion is for someone who is hurt
        seat.options = {
            "retreat": bool(can_flee and not _has(actor, "root")),
            "retreat_chance": round(flee_chance(cfg, actor, enemies), 3) if can_flee and not _has(actor, "root") else None,   # what the Retreat row says it is worth
            "retreat_why": "" if can_flee and not _has(actor, "root") else ("You are rooted and cannot get away." if can_flee else "There is no retreat from this fight."),
            "potion": actor.potions > 0 and bool(hurt),
            "potions": actor.potions,  # how many the actor still carries, so the page can say "2 left" and not only "none left"
            "potion_targets": hurt,
        }
        seat.abilities = ability_views(abilities, actor, allies, enemies, cfg) if abilities is not None else []
        seat.scrolls = [{**v, "qty": actor.scrolls[v["id"]], "scroll": True}   # the Items group: each scroll carried, cast once at no mana
                        for v in ability_views(abilities, actor, allies, enemies, cfg, ids=sorted(s for s, n in actor.scrolls.items() if n > 0), free=True)] if abilities is not None else []
        if world is not None and person is not None:   # where each move comes from and how it ranks, so the page groups and sorts the list with no rules of its own (skill_rank)
            from . import skill_rank
            ranks = skill_rank.ability_ranks(world, person)
            seat.abilities = [{**v, **ranks.get(v["id"], skill_rank.UNRANKED)} for v in seat.abilities]
            seat.scrolls = [{**v, **skill_rank.spell_rank(world.content, v["id"], scroll=True)} for v in seat.scrolls]
            seat.passives = skill_rank.passives_of(world, person)
            from .skills import off_line_skills
            seat.off_line = len(off_line_skills(world, person))   # skills of another line: not in the list, counted in its footer
        seat.estimates = {"blow": {e.key: strike_estimate(cfg, actor, e, actor.attack, actor.attack_type, delivery=actor.blow_delivery, mod=row_mod(cfg, actor, e, everyone, actor.blow_delivery, actor.reach))
                                     for e in enemies if e.hp > 0}}  # what a plain blow would do, per foe
        seat.log = live["log"] if live is not None else None  # the fight's own log, which fills as the turns run (session.combat_act reads it)
        seen = [e for e in enemies if not (e.hp > 0 and (_has(e, "hidden") or _has(e, "airborne")))] or enemies   # a hidden foe is not offered as a target; the list is otherwise as it was (fallen foes stay in it)
        return seat.choose(actor, {c.key: c for c in everyone}, seen)
    return controller


def full_rest(world, person) -> None:
    """Hit points back to full, as at an inn or a healer's house."""
    person.hp = -1.0
