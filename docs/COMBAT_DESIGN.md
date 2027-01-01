# Combat design

Status: decisions made in discussion, and most of them built. Read with `PROJECT_REFERENCE.md`.

## Decisions

1. **One HP-based engine.** Dungeons and faction wars use the same fight. A war is a bracket of individual fights
   (see "Wars"). Computer-controlled (CPU) fighters choose their actions. Players will take over later.
2. **One action per turn.** Turns run in order of speed. Switching a passive on or off is free and takes no action.
3. **Speed** is a blend of DEX and WIS (`combat.speed_stats`, 0.7 and 0.3). A class or a skill may use a different
   stat later, so the blend is data, not code. Some classes (the thief, and other nimble classes) will get speed
   bonuses. **Built** (the blend). **Proposed** (the class bonuses).
4. **Mana.** Spent to use an active ability. A passive with a mana toggle holds that mana while it is switched on, and held mana is not spent. Mana that
   is not held returns when a person rests at a camp, an inn or home. **Built** (rest at an inn and at a camp).
   Homes do not exist yet; they go on the list for later.
5. **Targets vary by ability.** Abilities that hit more than one enemy are rare in the martial classes.
6. **Status effects** are wide: see the list below.
7. **Effective stat per ability.** Each ability names the stat that drives it, so a class can specialise in a stat
   other than the usual one.
8. **Death.** A downed fighter dies with a base chance of 1 in 3 if they have never reclassed. After each reclass the
   chance falls: 1 in 5 after one reclass, 1 in 6 after two, and so on. The most experienced fighters are the hardest
   to kill. **Built.**
9. **Monsters** will get their own abilities and an evolution system instead of classes. Later (on the todo list).
10. **CPU fighters** choose for now.

## Turns

Each turn, the fighter whose turn it is takes exactly one action:

- **Attack**: a basic blow with the weapon in hand. Uses the fighter's attack and the target's armour.
- **Ability**: an active skill. Costs its mana. Its effects and targets are its own.
- **Defend**: brace until their next turn (halves the next blow).
- **Item**: drink a healing potion.
- **Flee**: only where the rules allow (not inside a castle).

**Passives** are not actions. They are switched on and off for free, and their effects apply in the fight while they
are on.

## Damage

**Hit.** A blow lands with a chance from the attacker's speed against the target's speed (existing rule).

**Types (Proposed).** Twelve types, grouped so resistance is easy to read:

| Group | Types | Reduced by |
|---|---|---|
| Physical | slashing, piercing, bludgeoning | armour |
| Elemental | fire, ice, lightning, poison | wards |
| Arcane | arcane, void, force | wards |
| Spirit | radiant, necrotic, psychic | wards |

Armour reduces physical damage. Wards (a new stat from WIS and from the arcane passives) reduce the other groups. A
fighter may resist or be weak to any type; that is data on the fighter, set by gear and classes later.

**Ability damage.** An ability states its type, the stat that drives it (`stat`), and a scale. Damage is the stat times
the scale, times the attacker's strength, less the target's resistance to that type.

## Targets (Proposed)

`one_enemy`, `all_enemies`, `one_ally`, `all_allies`, `self`. Martial classes get `all_enemies` rarely.

## Status effects (Proposed)

Each effect has a duration in turns, and may stack or refresh (stated per effect).

| Effect | What it does |
|---|---|
| Stun | loses the next action |
| Bleed | damage at the start of each turn |
| Burn | damage at the start of each turn, and extra from fire |
| Poison | damage at the start of each turn, stacking |
| Slow | speed reduced |
| Haste | speed raised |
| Weaken | attack reduced |
| Vulnerable | takes more damage from every type |
| Shield | absorbs a set amount of damage before hit points |
| Regenerate | heals at the start of each turn |
| Stagger | keeps its turn but acts last in the round and deals 25% less (`combat.stagger_damage`) |
| Fear | keeps its turn but may only attack or defend (no skill, spell or scroll; retreat and potions still work) and deals 15% less (`combat.fear_damage`) |
| Petrify | loses the turn, and takes 30% less damage while stone (`combat.petrify_taken`) |
| Steady | after a turn lost to petrify, freeze, shock or charm: none of the four can land for the next turn (`combat.steady_turns`) |
| Charm | attacks its own side |
| Silence | cannot use abilities (attacks still allowed) |
| Blind | the hit chance is reduced |
| Taunt | must be attacked, and must attack, the taunter |
| Mark | the next hit against the target does more damage |
| Root | cannot move or flee (for later movement rules) |
| Guard | takes the damage aimed at an ally |

## Stats and what they drive (Proposed)

| Stat | Drives |
|---|---|
| STR | physical damage |
| DEX | speed (in part), to-hit, and ranged physical damage |
| CON | hit points |
| INT | arcane and void damage, and the mana pool |
| WIS | healing, wards, and speed (in part) |
| CHA | rally, morale, and status effects that are social (charm, fear) |

An ability names its own driving stat, so the rule above is a default.

## Mana

- **Active abilities** cost mana when used.
- **Passives** with a mana toggle hold that mana while they are switched on.
- **Rest** at an inn, a camp, or home returns all mana that is not held. **Built** for the inn and the camp.
- **Open:** mana still regenerates a little every cycle (as now). The brief says it should come back on rest. Should
  the per-cycle regeneration stop, so that rest is the only way back? See the questions below.

## Wars

**Proposed.** A faction war is a tournament bracket:

1. Each side's fighters are paired by strength, round by round, until one side has no fighters left.
2. Each pairing is a full fight in the same engine as a dungeon.
3. Winners go on. Losers are out.
4. The bracket is recorded, so the report can draw it.

**Open:** whether a fighter carries wounds from one round into the next (no rest between rounds).

## Build order

- **M2, the ability engine (next).** Actions for abilities in fights: mana, targets, damage types, resistances,
  and status effects. CPU choice. Once M2 is in, the existing skill texts can be checked against it.
- **M3, the bracket.** Wars use the engine. The report draws the bracket.
- **M4, skills rewritten.** Every skill's description, effect and damage matches the engine. This fixes the
  "descriptions don't make sense" problem.
- **Later.** Monster abilities and evolution. Player control. Homes. Class speed bonuses.

## Questions

1. Approve the damage types, the status effects and the stat mapping, or change them.
2. Should mana regenerate each cycle at all, or only on rest?
3. In a war, do wounds carry from one round into the next?
4. Shields and similar effects: do they absorb damage before or after armour?


## Decisions, round two (built)

- **Cycle regeneration stays.** Mana still regenerates each cycle, and rest returns all mana that is not held.
- **Wars carry hit points.** A fighter who survives a round goes into the next one wounded. Between rounds, healers mend
  the most hurt (`mend`, a healer's skill), and potions are drunk. A fighter who is out of the round can be healed
  before their next fight, which is why healers matter to an army.
- **Shields count as armour**, as the armour total already does (a shield's category is armour).
- **Weapons set the stat.** A martial weapon scales with strength. A light weapon is versatile: it uses the higher of
  strength or dexterity, so a thief can match a strength fighter. A staff or orb scales with intellect. The damage type
  of a basic blow comes from the weapon (martial: slashing, light: piercing, focus: arcane).

## What is built

- **The turn fight** (`combat.py`): one action per turn; abilities cost mana; the CPU heals the most hurt when someone is
  below 60%, uses the strongest ability it can pay for, or makes a basic blow. Passives are free to switch.
- **Damage types**: the twelve in the table above. Physical is reduced by armour; the rest by a ward (from wisdom).
- **Targets**: one enemy, all enemies, one ally, all allies, self. Used by the abilities in `content/abilities.yaml`.
- **Status effects** that work: stagger, petrify, bleed, burn, poison, slow, haste, weaken, vulnerable, shield, regenerate, fear,
  charm, silence, blind, taunt, mark, guard. Root is listed but does nothing until there is movement.
- **Wars** (`battle.py`): a bracket. Each round, up to `battle.group_size` from each side fight; the survivors go on with
  their hit points; the field is healed; the battle is recorded in `world.battles` and drawn in the Factions tab.
- **Death** in a fight (dungeon or war): the chance from the previous section.

## Still to build

- Rewrite the skill texts and effects against these abilities (M4). The actives now work in fights, so the texts can say
  what they do.
- Monster abilities and evolution (todo).
- Player control of the turn (later). For now the computer chooses.
- Homes, for rest (todo).
- Class speed bonuses, such as the thief's (todo; the speed stat is set up for them).
