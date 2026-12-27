# Class tree decisions

Design-only decisions from Daryl's tree sessions (plan 6 in IDEAS_PLAN.md). Built in G14.
Rules that apply to every tree (G13): core skills are marked per skill by design; after leaving a tree, its class
skills stay greyed out with the reason and its passives stop; upgrades are kept for a return.

## Session 1: Conjurer / Arcanist tree (2026-12-18)

**Shape**
- **Arcanist** (basic) replaces Conjurer by rename. It keeps its fire, ice and lightning spells and **Mage Ward**.
  **Mend Touch** leaves the list, because healing belongs to the faith classes.
- **Fire Mage**, **Ice Mage** and **Lightning Mage** are advanced classes after the Arcanist. Each has passives for its
  element (cost, accuracy, damage) and a unique spell at class level 100.
- **Pyromancer**, **Cryosorcerer** and **Stormcaster** are the epic classes after each mage. They have stronger passives
  and a level-100 spell each.
- **Elementalist** is an epic class that needs the prerequisite level in all three mages. Its level-100 spell deals all
  three elements.
- **Spellblade → Archmage** and **Warlock → Voidweaver** stay as further branches out of the Arcanist. Each gets its
  own session later.
- **Elemental Avatar** is a special class (plan 12), not part of this tree.

**Arcanist skills (approved)** (★ = core)

| Level | Skill | Facts line |
|---|---|---|
| 1 | Arcanist Spell Book | Learn two Arcanist spells. Each upgrade adds one more. |
| 2 | Arcanist's Training | +3% critical chance with spells. |
| 5 | ★ Elemental Attunement | +5% fire, ice and lightning damage. |
| 6 | Spell Focus | +15% power to one learned spell, up to three. |
| 9 | ★ Elemental Guard | +5% ward. |
| 12 | ★ Mana Flow (new) | Spells cost 10% less mana. |
| 15 | Spell Precision | +10% critical damage with spells. |

Spells: Spark Dart, Flame Bolt, Ice Shard (was Ice Shard), Mage Ward. Buffs: Arcane Focus (self: the next spell
can't miss and costs no mana, 1 turn), Elemental Weapon (one ally: +15% fire, ice or lightning damage on their attacks,
chosen on cast, 3 turns), Mana Tap (self: restore 10% of max mana; the next spell costs more). The advanced mages open at Arcanist level 10
(recommended; it was Conjurer 7 to 8).

**Engine need (G14): scoped buffs.** A buff can be limited to **spells only** or to **skills only** (actives that are
not spells, mostly for the physical classes), for example `crit_chance` with `applies_to: spells | skills`. The scope is
checked where the blow is resolved. Design it as one general scope field, so later scopes (melee only, one element) fit.

**Core skills per class:** aim for 3 to 5 in every class (Daryl, 2026-12-18).

**The three mages (approved)** follow one template (★ = core; proposed: damage, cost, accuracy):

| Level | Template | Fire Mage | Ice Mage | Lightning Mage |
|---|---|---|---|---|
| 1 | Spell book | Fire Mage Spell Book | Ice Mage Spell Book | Lightning Mage Spell Book |
| 1 | ★ Element damage | Kindled Soul: +10% fire damage. | Winter's Heart: +10% ice damage. | Live Current: +10% lightning damage. |
| 8 | ★ Element cost | Fuel the Flame: fire spells cost 15% less mana. | Still Mind: ice spells cost 15% less mana. | Conduit: lightning spells cost 15% less mana. |
| 15 | ★ Element accuracy | True Flame: +10% hit chance with fire spells. | Cold Aim: +10% hit chance with ice spells. | Arc Sight: +10% hit chance with lightning spells. |
| 22 | Status | Spreading Fire: burns last 1 turn longer. | Deep Chill: a slowed foe hit again by ice may freeze. | Overcharge: shock's stun chance +10%. |
| 30 | Element crits | Inferno: +15% critical damage with fire spells. | Shatter: +15% critical damage against slowed or frozen foes. | Thunderclap: +5% critical chance with lightning spells. |
| 100 | Unique spell | Sunfall: huge fire damage to all foes, and they burn. | Absolute Zero: ice damage to all foes, and they freeze. | Heaven's Wrath: heavy lightning to one foe, chaining to the others. |

**Mage spells**

| | Fire Mage | Ice Mage | Lightning Mage |
|---|---|---|---|
| Single target | Flame Lance | Ice Spear | Lightning Bolt |
| Area | Fireball | Ice Nova | Chain Lightning |
| Status | Immolate (heavy burn) | Freezing Grasp (freeze) | Static Field (shock to all) |
| Defensive | Flame Ward (burns attackers) | Ice Armour (armour) | Storm Shield (ward, may shock) |
| Buff | Kindle (party: +10% attack, 3 turns) | Winter's Mantle (party: +15% armour, 3 turns) | Haste (party: act sooner, 2 turns) |
| Buff | Heat Haze (self: +15% dodge, 2 turns) | Cold Clarity (self: +20% hit, spells 10% cheaper, 2 turns) | Static Charge (one ally: the first foe to strike them is shocked) |
| Buff | Burning Blood (one ally: attacks may burn, 3 turns) | Rime Shell (one ally: next hit halved, attacker slowed) | Quickened Mind (self: the next spell takes no turn) |

## The epic classes (approved)

Each opens at level 25 in its mage (as Archmage and Voidweaver do today).

| Level | Template | Pyromancer | Cryosorcerer | Stormcaster |
|---|---|---|---|---|
| 1 | Spell book | Pyromancer Spell Book | Cryosorcerer Spell Book | Stormcaster Spell Book |
| 1 | ★ Element mastery | Living Flame: +20% fire damage. | Heart of Ice: +20% ice damage. | Storm Born: +20% lightning damage. |
| 10 | ★ Resistance | Fireproof: 25% less fire damage taken. | Iceproof: 25% less ice damage taken. | Grounded: 25% less lightning damage taken. |
| 20 | ★ Element pierce | White Heat: fire spells ignore 15% of fire resistance. | Bitter Cold: ice spells ignore 15% of ice resistance. | Overload: lightning spells ignore 15% of lightning resistance. |
| 35 | Signature | Wildfire: a burning foe's burn spreads when it falls. | Permafrost: freezes last 1 turn longer. | Storm Surge: each lightning spell raises the next one's damage by 5%, up to 25%. |
| 50 | Element crits | Phoenix Spark: +10% critical chance with fire spells. | Glacial Edge: +25% critical damage against frozen foes. | Thunderhead: +20% critical damage with lightning spells. |
| 100 | Unique spell | Phoenix: fire to all foes; if the caster falls this fight, they rise once at half HP. | Eternal Winter: every foe frozen for 2 turns. | Storm Lord: lightning strikes random foes each turn for 3 turns. |

| | Pyromancer | Cryosorcerer | Stormcaster |
|---|---|---|---|
| Spells | Flame Pillar, Firestorm, Combust (detonates a burn for its remaining damage) | Glacier, Blizzard, Shatter Point (heavy damage to a frozen foe, ends the freeze) | Thunderbolt, Tempest, Ball Lightning (hits a random foe for 3 turns) |
| Buff | Fire Aura (party: melee attackers take fire damage, 3 turns) | Glacial Wall (party: +25% ward and armour, everyone acts later, 2 turns) | Storm Speed (party: Haste plus +10% dodge, 3 turns) |
| Buff | Rising Heat (self: +5% spell damage each turn, up to 5 stacks, for the fight) | Frozen Time (self: can't be hit or act for 1 turn) | Lightning Reflexes (self: the first attack each turn misses, 2 turns) |
| Buff | Cauterise (party: small heal, clears bleed and poison) | Winter's Embrace (party: small regeneration, 3 turns) | Charged Air (party: attacks may shock, 3 turns) |

## Elementalist (approved)

Epic. Needs the epic threshold (level 25) in Fire, Ice and Lightning Mage.

| Level | Skill | Facts line |
|---|---|---|
| 1 | Elementalist Spell Book | Learn spells from all three element lines. |
| 1 | ★ Trinity | +10% fire, ice and lightning damage. |
| 10 | ★ Elemental Cycle | A spell of a different element from the last costs 20% less mana. |
| 20 | ★ Balance | +10% hit chance with elemental spells. |
| 35 | Convergence | A foe hit by all three elements within 3 turns takes 20% more damage from you. |
| 100 | Prismatic Ray | Fire, ice and lightning damage to one foe, with all three statuses. |

Spells: Tri-Bolt (one hit of all three elements), Elemental Storm (all foes, a random element status). Buffs: Elemental
Harmony (party: +10% resistance and +10% damage for all three elements, 3 turns), Attune (one ally: their weapon deals
the element the foe is weakest to, 3 turns), Prismatic Shield (self: absorbs 20% of max HP; on breaking, deals all three
elements to nearby foes).

**Session 1 complete** apart from Spellblade → Archmage and Warlock → Voidweaver, which get their own sessions.
Name clash to settle when building: Ice Mage has both Ice Armour (self defensive) and Ice Armour (party buff, was Frost Armour): the two need different names.

## Session 2: Spellblade, Runeblade, Archmage (2026-12-18, approved)

- **Spellblade** (advanced, from Arcanist 10). Light and medium blades, with a caster focus in the off hand (G11 lets it
  hold a blade although the Arcanist can't).
  - Passives: Spellblade Spell Book (1), ★ Blade and Spell (1: +6% attack with skills and spells), ★ Spell Edge (8:
    +5% critical chance with skills), ★ Arcane Sense (15: +5% dodge), Spell Steel (22: +5% ward while holding a blade),
    Twin Cast (30: a blade skill right after a spell costs 20% less mana).
  - Weapon skills: ★ Quick Cut (1: 90% damage, acts sooner next turn), ★ Flash Lunge (5: 120% damage, +15% hit), Riposte (12:
    brace; the next melee attack is countered at 150%), Disarming Strike (18: 100%, the foe deals 20% less for 2 turns),
    Whirling Edge (25: 70% to every foe).
  - Spells: Blade Flare, Blade of Ice, Storm Edge, Rending Edge, Blade Flurry, Spell Sever, Piercing Thrust.
  - Buffs: Imbue Blade (self: attacks deal fire, ice or lightning, 3 turns), Mirror Step (self: the next attack
    misses), Battle Cant (party: +10% attack with skills, 3 turns).
- **Runeblade** (new epic, from Spellblade 25; working name, alternatives Arcane Knight and Spellsword).
  - Passives: Runeblade Spell Book (1), ★ Runed Steel (1: +12% attack with skills), ★ Elemental Edge (10: imbued attacks
    +15% element damage), ★ Rune Guard (20: +10% ward and armour holding a blade), Spellstrike (35: a blade skill has a 20%
    chance to cast your last spell free), Blade Saint (50: +20% critical damage with skills), Thousand Blades (100: every
    foe hit 3 times with the imbued element).
  - Weapon skills: Cleaving Arc (1), Pommel Break (15), Bladestorm (30), Executioner's Cut (45), Unbroken Guard (60).
  - Spells: Rune Slash, Arc Cleave, Runic Brand. Buffs: Runic Aegis, Warding Glyph, Arcane Rush.
- **Archmage** (reworked: pure arcane epic, from level 25 in any element mage). Meteor Shower moves to the Pyromancer,
  Glacial Nova to the Cryosorcerer.
  - Passives: Archmage Spell Book (1), ★ Arcane Mastery (1: +20% arcane damage), ★ Mana Sea (10: +25% max mana),
    ★ Runic Mastery (20: +10% ward), Spell Weaving (35: every third spell costs no mana), Ascendant (50: +15% critical
    damage with spells), Unmaking (100: massive arcane damage ignoring resistance).
  - Spells: Arcane Torrent, Arcane Missiles, Dispel, Archmage Ward. Buffs: Mana Surge, Arcane Brilliance, Counterspell.
- Weapon skills cost a little mana, less than spells; no new resource.

## Session 3: Warlock, Voidweaver (2026-12-18, approved)

Signature mechanic: **pacts**, strong self-buffs paid in HP instead of mana (Blood Mage later takes HP casting further).

- **Warlock** (advanced, chaos, from Arcanist 10).
  - Passives: Warlock Spell Book (1), ★ Dark Pact (1: +10% void and necrotic damage), ★ Lingering Curse (8: debuffs
    last 1 turn longer), ★ Corrupting Presence (15: +5% dodge), Hex Luck (22: +8% critical damage against debuffed
    foes), Feast of Misery (30: +5% spell damage on a foe per debuff it carries).
  - Spells: Curse Pang, Venom Hex, Soul Drain, Gloom Cloud, Hollow Grip, Mark of Fate.
  - Buffs: Blood Pact (self, 10% HP: +20% spell damage, 3 turns), Shadow Mantle (self: +15% dodge, misses weaken the
    attacker, 2 turns), Dark Gift (one ally, 5% of your HP: +15% damage, 3 turns).
- **Voidweaver** (epic, chaos, from Warlock 25).
  - Passives: Voidweaver Spell Book (1), ★ Voidweaver Resonance (1: +20% void damage), ★ Void Step (10: +8% dodge),
    ★ Entropy (20: void spells ignore 15% of ward), Hungering Void (35: void damage heals 10% of the damage dealt),
    Unravel (50: +20% critical damage with void spells), Event Horizon (100: heavy void damage to all foes, fear, buffs
    removed).
  - Spells: Void Maw, Void Veil, Entropy Bolt, Null Rift (all foes, silences casters 1 turn), Soul Rend (heavy, more
    per debuff), Void Siphon (takes HP from a foe and gives it to an ally; replaces Abyssal Mend).
  - Buffs: Void Shroud (party: +15% dodge, 2 turns), Abyssal Pact (self, 20% HP: spells cost no mana, 2 turns), Hollow
    Armour (self: absorbs 20% of max HP; on breaking, nearby foes are feared).

**The Arcanist family is complete.**

## Session 4: Warder family (2026-12-18, approved)

Permanent gear changes stay within **enhancements and enchantments** (no rune system on gear). One enchantment per
piece stays the rule.

- **Warder** (basic, the protector; the Cleric owns healing). Advanced classes open at Warder 10.
  - Passives: Warder Spell Book (1), ★ Warder's Vigil (2: +5% ward), ★ Steady Hands (5: your shields absorb 15% more),
    ★ Interpose (9: once per fight, take a killing blow aimed at an ally), Spell Focus (12), Warding Circle (15: adjacent
    allies take 5% less damage).
  - Spells: Rune Ward, Ward (one ally, absorbs 15% of your max HP), Stone Skin, Taunting Ward, Warden's Cleanse, Hex
    Script, Radiant Bulwark, Warding Touch (the one small heal). The Warding Circle heal spell and Aegis of Faith move to
    the Cleric.
  - Buffs: Sanctuary (party: +10% ward, 3 turns), Unyielding (self: can't drop below 1 HP for 1 turn), Shared Burden (one
    ally: half their damage goes to you, 3 turns).
- **Runesmith** (advanced crafter, from Warder 10).
  - Passives: ★ Enhance (1), ★ Enchant (4), ★ Steady Chisel (10: enhance fails 15% less), Essence Thrift (18: enchanting
    uses 25% less essence), Deep Enchant (25: enchantments made are 20% stronger), Master's Mark (30: worked gear worth
    20% more, sells faster).
  - Spells: Rune Spark, Carved Ward, Rune Fire, Runic Haste. Buff: Glyph of Warding (before a fight: absorbs the first
    hit on the party).
- **Rune Master** (new epic, from Runesmith 25).
  - Passives: ★ Greater Enhance (1: a successful enhance can add two levels), ★ Empowered Enchantments (10: enchantments
    on gear this character wears are 25% stronger; replaces the Twin Enchant idea), ★ Flawless Work (20: a failed enhance
    never destroys the item), Living Enchant (35: enchantments grow with the wearer's level), Masterwork (100: once a
    week, raise one item's grade by one; tune in G11).
  - Spells: Rune of Binding (roots all foes), Runic Overload (damage by how many enchantments the foe's gear carries).
- **Ward Knight** (advanced, order, magic tank, from Warder 10; shield and heavy armour).
  - Passives: ★ Warden's Oath (1: +8% armour with a shield), ★ Spellguard (8: 15% less spell damage), ★ Retribution
    Ward (15: 20% of ward-absorbed damage reflected), Bastion (22: taunted foes deal 10% less), Steadfast (30: can't be
    stunned or made to act later).
  - Weapon skills: Shield Bash, Bulwark Strike, Warding Charge. Spells: Ward Stance, Shield Wall Call. Buffs: Stand Firm
    (party: +10% armour, 3 turns), Spell Wall (self: the next enemy spell is absorbed).
- **Ward Sovereign** (epic, order, from Ward Knight 25).
  - Passives: ★ Sovereign Bulwark (1: +15% ward and armour), ★ Aegis Aura (10: party takes 8% less damage), ★ Unbreakable
    (20: +25% max HP), Retribution (35: a foe that strikes you takes +15% from your party), Last Bastion (50: below 25% HP,
    30% less damage), Eternal Aegis (100: the party takes no damage for 2 turns).
  - Weapon skills: Sovereign Bash, Bastion Quake. Spells: Sovereign Ward, Unbreakable Oath. Buff: Rallying Banner
    (party: +10% damage and armour, 3 turns).

## Session 5: Enchanter family (2026-12-18, approved)

Charm stays a stop (a charmed foe skips its turns; it never fights for the party).

- **Enchanter** (basic, bard-style support). Advanced classes open at Enchanter 10.
  - Passives: Enchanter Spell Book (1), ★ Silver Voice (2: +5% persuade and recruit), ★ Lingering Song (5: party buffs
    last 1 turn longer), ★ Haggler (9: buy 5% cheaper, sell 5% dearer; check in the economy fix), Spell Focus (12),
    Encore (15: 15% chance a party buff costs no mana).
  - Spells: Enchanter's Hymn, Honeyed Word, Sweet Offer, Cleansing Hymn, Discord (a foe's next attack hits a random
    target, its own side included).
  - Buffs: Battle Hymn (party: +10% attack, 3 turns), Song of Courage (party: fear immunity, +10% ward, 3 turns),
    Quickstep Melody (party: +10% dodge, 3 turns).
- **Illusionist** (advanced, chaos).
  - Passives: Illusionist Spell Book (1), ★ Veil of Images (1: +8% dodge), ★ Unnoticed (10: targeted last while an ally
    stands), ★ Phantasm (18: blind and fear last 1 turn longer), Misdirection (25: a foe that misses you is confused for
    1 turn).
  - Spells: Phantasm Strike, Mirror Image, Veil of Fear, False Path, Doppelganger (a decoy absorbs the next attack on an
    ally). Buffs: Vanish (self: untargetable 1 turn), Blur (party: +10% dodge, 2 turns).
- **Phantasmist** (new epic, from Illusionist 25).
  - Passives: ★ Master of Illusion (1: +15% dodge), ★ Nightmare (10: feared foes take 15% more damage), ★ Shifting
    Shadows (20: a miss on the party has a 20% chance to blind the attacker), Hall of Mirrors (35: Mirror Image makes two
    copies), Waking Dream (100: all foes feared and blinded for 2 turns).
  - Spells: Terror (heavy psychic damage and fear), Mass Invisibility (party: the first attack on each member misses).
- **Spellbinder** (advanced, chaos).
  - Passives: Spellbinder Spell Book (1), ★ Tightened Bonds (1: silence and root last 1 turn longer), ★ Iron Tongue (10:
    +8% recruit and persuade), ★ Silver Chains (18: rooted foes take 10% more damage), Master Binding (25: control
    spells 15% more likely to land).
  - Spells: Binding Word, Silver Chains, Barbed Chain, Hold Fast, Binding Pact. Buff: Oathbound (one ally: immune to
    charm, fear and stun, 3 turns).
- **Dominator** (new epic, from Spellbinder 25).
  - Passives: ★ Domination (1: charm lasts 1 turn longer), ★ Will Breaker (10: controlled foes take 15% more damage),
    ★ Commanding Presence (20: +10% recruit and persuade; recruits join on 10% better terms), Shackled Mind (35: a hit
    charmed foe has a 50% chance to stay charmed), Absolute Command (100: every foe below 50% HP charmed for 2 turns).
  - Spells: Mind Lock (stun 2 turns), Puppet Strings (a foe attacks itself once). Buff: Iron Will (party: control
    immunity, 2 turns).

**The arcane family is complete** (Arcanist, Warder and Enchanter trees).

## Martial family: shape (2026-12-18)

- **Ranged:** a new basic **Archer** with its own tree, and a ranged advanced branch from the light-blade basic class.
- **Skirmisher and Duelist merge** into one light-blade basic class; its branches include Shadowstalker (stealth) and
  Fencing Master (dueling).
- **Branching:** the most generalist martial class gets advanced classes by weapon weight (light, medium, heavy). The
  other trees keep one advanced branch each unless a session finds a reason.
- One tree per session.

## Martial session 1: Fighter tree (2026-12-18, approved)

**Swordsman is renamed Fighter** (basic, any martial weapon, armour up to heavy). Advanced classes by weapon weight
open at Fighter 10: Blade Dancer (light) → Sword Saint, Blademaster (medium) → Warlord of Blades, Warbreaker (heavy) →
Dreadnought. Skill buffs use the "skills only" scope.

- **Fighter:** ★ Fighter's Drill (1: +5% attack with skills), ★ Sword Strike (1: 150% to one foe), Guard Break (4: 100%,
  foe armour −15% for 2 turns), ★ Parry (6: +5% dodge against melee), Rallying Cry (9: party +10% attack, 3 turns),
  ★ Weapon Versatility (12: +5% hit with any martial weapon; a mid-fight weapon swap costs no turn), Cleave (15: 80% to
  the target and the foe beside it), Second Wind (18: once per fight, heal 15% of max HP).
- **Blade Dancer** (light weapons): ★ Flowing Steel (1: +8% skill crit chance with a light weapon), Twin Cuts (1: 2 hits
  at 70%), ★ Light Feet (8: +8% dodge), Dancing Blades (15: 3 hits at 50% on random foes), ★ Momentum (22: each skill
  in a row +5% damage, up to 25%), Blade Waltz (30: self, act sooner and +10% dodge, 3 turns).
- **Blademaster** (medium weapons): ★ Blade Mastery (1: +8% skill attack with a medium weapon), Blademaster's Strike
  (1: 170%), ★ Perfect Form (8: +8% hit), Riposte Stance (15: parry and counter the next melee attack at 120%),
  ★ Weapon Lore (22: the medium weapon's trait 50% stronger), Blade Storm (30: 100% to every foe).
- **Warbreaker** (heavy weapons): ★ Heavy Hands (1: +12% skill attack with a two-handed weapon, act slightly later),
  Crushing Blow (1: 200%, −15% hit), ★ Unstoppable (8: attacks can't be parried or shield-blocked), Sunder (15: 130%,
  foe armour −25% for 3 turns), ★ Brute Force (22: +15% skill crit damage), Earthsplitter (30: 120% to every foe, may
  stun).
- **Sword Saint** (epic, from Blade Dancer 25): ★ Saint's Grace (1: single-target skills strike twice, the second at
  40%), Flash Step (1: 150%, act first next turn), ★ Untouchable (10: +12% dodge; each dodge +10% to the next skill),
  ★ Keen Edge (20: +10% skill crit chance), Petal Storm (35: 5 hits at 40% on random foes, each can crit), Blade
  Harmony (50: self, skills cost no mana for 3 turns), Thousand Cuts (100: 10 hits at 50% on one foe).
- **Warlord of Blades** (epic, from Blademaster 25): ★ Warlord's Presence (1: party +5% skill attack), Warlord's Cleave
  (1: 180% to the target and the foe beside it), ★ Battle Commander (10: party buffs 25% stronger), Veteran's Form (20:
  +10% hit and +10% ward), ★ War Cry (35: party +15% attack and fear immunity, 3 turns), Press the Attack (50: 130%; the
  next ally to act deals +20%), Warlord's Storm (100: 150% to every foe, party +10% attack for 2 turns).
- **Dreadnought** (epic, from Warbreaker 25): ★ Iron Colossus (1: +15% max HP, can't be made to act later), Ruin (1: 250%,
  −15% hit), ★ Armour Breaker (10: skills ignore 20% of armour), ★ Relentless (20: a missed skill refunds its mana),
  Shatter Guard (35: 150%, removes buffs and shields), Wrath (50: self, +25% damage and +10% damage taken, 3 turns),
  World Breaker (100: 400% to one foe, 100% to the others, stuns all).

**Fighter tree complete.**

## Martial session 2: Rogue tree (2026-12-18, approved 2026-12-26)

**Skirmisher and Duelist merge into Rogue** (basic, light weapons, DEX). Advanced at Rogue 10: Shadowstalker → Shadow
Lord, Fencing Master → Blade Virtuoso (new), Ranger (ranged, back row) → Deadeye (new).

**Root (Daryl):** root's job is to take away the target's dodge (today it removes dodge entirely, and blocks retreat).
Kept as is; no front-row rule for now.

- **Rogue:** ★ Footwork (1: +6% dodge), ★ Quick Stab (1: 100%, bleed 2 turns), Dirty Trick (4: 60%, blind 1 turn),
  ★ Opportunist (7: +15% skill damage against bleeding, blinded or stunned foes), Ambush (9: 150%, first turn or while
  hidden, always crits), ★ Envenom (12: self, skills poison for 3 turns), Hit and Run (15: after a skill, +10% dodge until
  your next turn), Stranglehold (18: 120%, stun 1 turn).
- **Shadowstalker:** ★ Shadow Stalk (1: +8% skill crit chance), Fade (1: hidden, targeted last until you act), ★ Unseen
  (8: +8% dodge), Stalker's Mark (15: 200%, the party's next hit on the foe +20%), ★ Twilight (22: +20% skill crit damage
  while hidden), Hidden Blade (30: 120%, bleed, hidden again).
- **Fencing Master:** ★ En Garde (1: +8% dodge against melee), Lunge (1: 140%, +15% hit), ★ Riposte Master (8: a dodged
  melee attack is countered at 80%), Feint (15: 90%; the next skill always hits and crits), ★ Measure (22: +10% crit damage
  against a foe fighting only you), Flurry of Thrusts (30: 4 hits at 45%).
- **Ranger:** ★ Steady Aim (1: +8% ranged hit), Aimed Shot (1: 160%, act slightly later), ★ Hunter's Mark (8: +10% skill
  damage to the last foe hit), Pinning Shot (15: 100%, root 2 turns), ★ Skirmish Shot (22: a ranged skill right after a
  melee skill costs no mana), Volley (30: 70% to every foe).
- **Shadow Lord** (epic, from Shadowstalker 25): ★ Shadow Lord's Veil (1: +10% dodge, start every fight hidden), Shadow
  Strike (1: 180%, bleed if hidden), ★ Death in the Dark (10: +25% skill crit damage while hidden), ★ Vanishing Lord (20:
  a foe felled by your skill hides you again), Smoke Veil (35: party, each ally hidden until they act), Shadow Dance (50:
  3 hits at 80% on random foes, each counted as from hiding), Death Mark (100: kills a foe below 25% HP; otherwise 300%).
- **Blade Virtuoso** (epic, from Fencing Master 25): ★ Virtuoso's Poise (1: +10% dodge and +10% hit against melee),
  Perfect Thrust (1: 170%, can't be dodged or parried), ★ Riposte Perfected (10: counters deal 120% and can crit),
  ★ Read the Blade (20: after a foe attacks you, your next skill on it +20%), Disarm (35: 100%, the foe deals 30% less for
  2 turns), Bladework (50: self, counter every melee attack for 2 turns), **Perfect Duel** (100: the Virtuoso and one foe
  can only target each other for 3 turns; no one else can hit either; +50% damage to it; ends early if it falls. Daryl
  chose this full version).
- **Deadeye** (epic, from Ranger 25): ★ Eagle Eye (1: +10% ranged skill crit chance), Piercing Arrow (1: 150%, ignores
  armour, also hits the foe behind), ★ Patient Hunter (10: no attack last turn, next ranged skill +30%), ★ Long Shot (20:
  ranged skills ignore 15% of ward and armour), Rain of Arrows (35: 90% to every foe, slowed), Steady Breath (50: self,
  every ranged skill crits for 2 turns), One Shot (100: 500%, can't miss).

**Rogue tree complete.**

**Engine need (G11): counters.** A `counter` status: when its holder dodges or takes a melee blow (not a spell, not a
ranged weapon), they strike back at once at a set % of their damage, with no turn or mana cost; a counter never
triggers another counter. Used by Riposte, Riposte Stance, Riposte Master, Riposte Perfected and Bladework.

## Martial session 3: Archer tree (2026-12-18, approved 2026-12-26)

**Archer** (new basic, bows only, back row). Advanced at Archer 10: Sharpshooter → Marksman, Warbow → Arrowstorm.
Archer skills that shared a name with the Ranger's are renamed (Pinning Shot → Tether Shot, Volley → Arrow Hail).

- **Archer:** ★ Archer's Eye (1: +5% ranged hit), ★ Power Shot (1: 150%), Crippling Shot (4: 90%, slow 2 turns), ★ Keep
  Distance (7: 10% less melee damage taken while an ally stands in the front row), Double Shot (9: 2 hits at 70%),
  ★ Quick Draw (12: +5% ranged skill crit chance), Tether Shot (15: 80%, root 2 turns), Covering Fire (18: party, foes
  that attack the front row take an arrow for 40%, 2 turns).
- **Sharpshooter:** ★ Dead Aim (1: +10% ranged skill crit damage), Called Shot (1: 180%, can't be dodged), ★ Weak Spot
  (8: ranged skills ignore 10% armour), Headshot (15: 140%, stun 1 turn on a crit), ★ Focus (22: each turn hitting the
  same foe, +10% to the next shot at it, up to 30%), Hawk's Gaze (30: self, +20% hit and +10% crit chance, 3 turns).
- **Warbow:** ★ Heavy Draw (1: +10% ranged skill attack with a two-handed bow), Arrow Hail (1: 70% to every foe), ★ Broad
  Arrows (8: area skills +10%), Fire Arrows (15: 80% to every foe, burn), ★ Barrage (22: area skills cost 20% less mana),
  Suppressing Fire (30: 60% to every foe, they act later for 1 turn).
- **Marksman** (epic, from Sharpshooter 25): ★ Marksman's Calm (1: +10% ranged skill crit chance), Kill Shot (1: 200%,
  300% below 30% HP), ★ Patient Aim (10: no attack last turn, next ranged skill crits), ★ Armour Seeker (20: ranged
  skills ignore 25% armour), Marked for Death (35: party +20% to the foe, 3 turns), Bullseye (50: self, ranged skills
  can't miss and +25%, 2 turns), Perfect Shot (100: 600%, always crits).
- **Arrowstorm** (epic, from Warbow 25): ★ Endless Quiver (1: area skills 25% cheaper), Storm of Arrows (1: 100% to
  every foe), ★ Saturation (10: each area skill +10% to the next, up to 30%), ★ Wide Spread (20: area skills +15%),
  Burning Rain (35: 90% to every foe, burn and slow), Hail of Steel (50: self, single-target skills also hit every other
  foe at 40%, 2 turns), Blot Out the Sun (100: 80% to every foe each turn for 3 turns, undodgeable).

**Archer tree complete.**

## Plan for the remaining combat trees (Dracene, 2026-12-18, for Daryl's review)

Every tree uses the template the sessions settled on:
- **Basic class:** about 8 skills to level 18. Two or three attacks, one party buff, 3 to 5 ★ core passives. Advanced
  classes open at level 10.
- **Advanced class:** 6 skills to level 30. Two attacks, one self or party buff, 3 ★ core passives with real mechanics
  (no flat stat lines).
- **Epic class:** opens at advanced level 25. 7 skills, ending in a level-100 signature skill.
- **Scoped buffs:** "skills only" for martial classes, "spells only" for casters.
- **Signature mechanic:** each tree has one mechanic that makes it play differently.

### Martial

| Tree | Identity | Signature mechanic | Branches → epics |
|---|---|---|---|
| **Brawler** (knuckles, claws, maces; STR) | Bruiser who fights up close | **Combo:** each hit adds a combo stack; finishers spend them for big damage | Juggernaut (unstoppable bruiser) → Titan; **Martial Artist** (new: speed, unarmed flurries) → **Grandmaster** (new) |
| **Pikeman** (spear, pike, halberd, glaive) | Reach fighter, line holder | **Reach:** polearm skills ignore the back-row penalty, so they hit the back row at full accuracy. **Set for charge:** the first foe to act this turn takes a hit | Halberdier (heavy polearm, cleaves) → **Dragoon** (new: leaping strikes that can't be countered) |
| **Reaver** (axes, light and medium; chaos) | Raider who grows stronger as the fight goes on | **Bloodlust:** stacks from hits and kills, raising damage. Some skills heal for damage dealt | Marauder (savage, area hits) → **Ravager** (new: kills refresh skills, low-HP frenzy) |
| **Sentinel** (shield, heavy armour; order) | The physical tank (the Ward Knight is the magic tank) | **Block:** a shield gives a chance to stop a blow outright. Taunts and guarding allies | Shieldwall (party protection) → Bastion; **Vanguard** (new: offensive shield, charges and bashes) → **Lord of the Line** (new; was Warden of the Line) |

Open for Daryl: the second branches for Brawler and Sentinel (Martial Artist, Vanguard). They follow the "only where a
clear second identity exists" rule, but each adds a class line to build.

### Faith (the combat role of the priest classes)

Today there are six basic priest classes (priest, shrine keeper, acolyte, preacher, missionary, cantor) that mostly
differ in their social jobs. Daryl's notes want a **Cleric** with an Order version (healing and buffs) and a Chaos version
(damage and buffs), both on WIS, tied to the world's order and chaos scores. Healing moved here from the Warder.

Proposal:
- **Cleric** (new basic combat priest, WIS): heals, cures, one smite. Signature: **Devotion**, a resource built by
  healing and spent on stronger prayers. At level 10 the Cleric chooses a side:
  - **Order:** High Priest (heals, wards, party buffs) → **Saint** (resurrection, mass heals).
  - **Chaos:** Inquisitor (smites, damage over time, debuffs) → **Grand Inquisitor** (judgement and executes).
- The other priest basics (shrine keeper, preacher, missionary, cantor, acolyte) stay as **non-combat** faith classes for
  the town and the world simulation (tending shrines, preaching, converting). Evangelist stays the missionary's advanced
  class. They get a later non-combat session.
- Cantor's hymns overlap the Enchanter, so the cantor becomes a temple singer (morale and faith work), not a combat bard.

### Engine needs these trees add (for G11 and G14)

- **Stacks:** one general stack counter on a fighter, used by Combo, Bloodlust, Devotion, Momentum, Storm Surge, Rising
  Heat and Saturation.
- **Reach:** a skill with Reach ignores the back-row penalty (soft rows: melee against a back-row foe loses 15 points of hit chance while the front row stands; Daryl, 2026-12-19). G11 builds it with rows.
- **Block:** a shield's chance to stop a blow outright (G11 shields).
- **Lifesteal on skills:** already an enchantment key; skills need it as an effect too.
- **Resurrection:** a fallen ally returns mid-fight (Saint). It must work with the permadeath screen: a fall only
  counts once the fight ends.

## Martial session 4: the remaining combat trees (drafted 2026-12-18, approved 2026-12-26)

Daryl approved the second branches (Martial Artist, Vanguard): more class options are welcome as long as they aren't
redundant. The **Order and Chaos Clerics are combat-caste classes**; the social priest classes stay in the noble caste
and get a later session.

### Brawler tree (knuckles, claws, maces; STR). Signature: Combo

Combo: attacks marked (+1) add a combo stack (max 5); finishers spend all stacks for their bonus per stack.

- **Brawler** (basic): ★ Iron Fists (1: +5% skill attack unarmed or with knuckles/claws), ★ Jab (1: 80%, +1 combo),
  Haymaker (4: finisher, 100% +30% per stack), ★ Thick Skull (6: 50% chance to shrug off a stun), Body Blow (9: 100%,
  the foe acts later, +1 combo), ★ Brawler's Grit (12: below 50% HP, +10% skill attack), Shove (15: 70%, foe's next
  attack −20%, +1 combo), Catch Your Breath (18: self, spend all combo stacks: heal 10% of max HP +10% per stack spent).
- **Juggernaut** (advanced, unstoppable bruiser): ★ Immovable (1: can't be stunned while you have 3+ stacks),
  Juggernaut's Smash (1: finisher, 120% +35% per stack), ★ Iron Hide (8: +3% armour per combo stack), Ground Shaker (15: 80% to every
  foe, +1 combo), ★ Momentum Body (22: each stack also gives +3% damage reduction), Bull Rush (30: 150%, knocks the foe
  to act last).
- **Titan** (epic): ★ Titan's Frame (1: +20% max HP), Titan's Crush (1: finisher, 150% +40% per stack, stun at 5),
  ★ Earthshaker (10: area skills +1 combo per foe hit, up to 3), ★ Colossal Strength (20: finishers ignore 25% armour),
  Seismic Slam (35: 120% to every foe, slow), Stone Body (50: self, take 30% less damage, 2 turns), Titan's Fall (100:
  finisher on every foe at 200% +50% per stack).
- **Martial Artist** (advanced, new: speed and flurries): ★ Flowing Stance (1: +8% dodge unarmed), Flurry of Blows (1:
  3 hits at 40%, +1 combo per hit), ★ Inner Focus (8: combo stacks last 1 turn
  longer before fading), Pressure Point (15: 90%, silence 1 turn, +1 combo), ★ Counter Stance (22:
  counter the first melee attack each turn at 70%), Hundred Fists (30: finisher, 6 hits at 30% +5% per stack each).
- **Grandmaster** (epic, new): ★ Perfect Balance (1: +12% dodge, +10% hit), Palm Strike (1: finisher, 150% +30% per
  stack, ignores armour), ★ Way of the Fist (10: every 3rd skill is free and +1 extra combo), ★ Still Water (20: each
  dodge adds a combo stack), Stunning Fist (35: 100%, stun 1 turn), Ki Surge (50: self, act twice next turn), Thousand
  Palms (100: finisher, 10 hits at 40% +10% per stack each).

### Pikeman tree (spear, pike, halberd, glaive). Signature: Reach and Set

Reach: polearm skills ignore the back-row penalty (G11 rows: melee against a back-row foe is at -15 points of hit chance while the front row stands). Set: a stance; the first foe to act this
turn takes a hit before it acts.

- **Pikeman** (basic): ★ Long Arm (1: polearm skills have Reach), ★ Pike Thrust (1: 140%), Set for Charge (4: Set
  stance, 100% to the first foe to act), ★ Hold the Line (6: +10% armour while an ally stands beside you), Pike Stab
  (9: 100%, bleed), ★ Keep Them Back (12: foes you hit act later), Sweep (15: 70% to two foes), Shield of Spears (18:
  party, foes that attack the front row take 30% from you, 2 turns).
- **Halberdier** (advanced, heavy polearm): ★ Halberd Mastery (1: +10% skill attack against a foe that acted before you this turn),
  Halberd Cleave (1: 110% to the target and the foe beside it), ★ Hook and Pull (8: your hits remove a foe's guard),
  Halberd Thrust (15: 170%, pierces to the foe behind), ★ Bulwark of Steel (22: Set hits 150% and can stun), Whirling
  Polearm (30: 90% to every foe).
- **Dragoon** (epic, new: leaping strikes): ★ Sky Lancer (1: +12% skill attack with polearms), Jump (1: leave the fight
  for 1 turn, untargetable, then land for 250%), ★ Dragon's Reach (10: strike from above: +15% hit against back-row foes), ★ Aerial
  Mastery (20: Jump can't be countered and ignores 20% armour), Lance Charge (35: 180%, act first next turn), Dragon
  Dive (50: Jump lands on every foe at 150%), Dragonfall (100: Jump for 2 turns, land for 500% on one foe and 150% on the
  rest).

### Reaver tree (axes, light and medium; chaos). Signature: Bloodlust

Bloodlust: each hit adds 1 stack and each kill 3 (max 10); each stack +2% damage; stacks fade by 1 each turn you don't
hit.

- **Reaver** (basic): ★ Blood Hunger (1: Bloodlust), ★ Reaver's Cut (1: 130%, bleed), Reaver's Sweep (4: 80% to two
  foes), ★ Savage (6: +10% skill crit chance against bleeding foes), Rend (9: 90%, heavy bleed), ★ Feast (12: skills
  heal you for 5% of the damage dealt), Taunting Roar (15: foes target you, 2 turns), War Paint (18: self, +15% attack,
  −10% armour, 3 turns).
- **Marauder** (advanced, savage area): ★ Frenzy (1: at 5+ Bloodlust, act sooner), Marauder's Blow (1: 160%),
  ★ Blood Spray (8: kills deal 50% to the foes beside the victim), Savage Arc (15: 90% to every foe, bleed),
  ★ Thirst (22: Feast heals 10% instead of 5%), Reckless Swing (30: 220%, you take 20% more damage next turn).
- **Ravager** (epic, new): ★ Endless Hunger (1: Bloodlust max 20), Ravaging Strike (1: 200%, +5% per stack), ★ Killing
  Spree (10: a kill refunds your last skill's mana), ★ Death Wish (20: below 30% HP, +25% damage and Feast doubled),
  Carnage (35: 120% to every foe, +1 stack per foe hit), Blood Rage (50: self, can't fall below 1 HP for 2 turns),
  Red Harvest (100: 150% to every foe, heal 25% of all damage dealt).

### Sentinel tree (shield, heavy armour; order). Signature: Block

Block: while holding a shield, a chance to stop a blow outright (by shield weight, G11).

- **Sentinel** (basic): ★ Shield Training (1: +10% block chance), ★ Sentinel's Bash (1: 100%, stun 1 turn on a crit),
  Shield Rush (4: 90%, taunt 2 turns), ★ Stalwart (6: +10% armour), Guard Ally (9: take the next hit on one ally),
  ★ Iron Wall (12: blocked blows give 5% max HP back), Provoke (15: every foe targets you, 1 turn), Steady (18: self, +25%
  block chance, 2 turns).
- **Shieldwall** (advanced, party protection): ★ Phalanx (1: allies beside you +10% armour), Shieldwall Bash (1: 120%,
  slow), ★ Cover (8: 25% chance to take a blow aimed at an ally), Bulwark Charge (15: 130%, taunt), ★ Unbowed (22: can't
  be feared or made to act later), Close Ranks (30: party, +20% armour, 2 turns).
- **Bastion** (epic): ★ Living Fortress (1: +20% max HP, +10% block), Bastion Crush (1: 150%, stun), ★ Aegis (10: blocks
  also protect the ally beside you), ★ Last Stand (20: below 25% HP, block chance doubled), Rampart (35: party, take 20%
  less damage, 2 turns), Defiance (50: taunt every foe and take 40% less damage, 2 turns), Unbreakable Wall (100: for 3
  turns every blow on the party is redirected to you and blocked at double chance).
- **Vanguard** (advanced, new: offensive shield): ★ Shield Fighter (1: shield skills +15% damage), Shield Charge (1:
  140%, act first next turn), ★ Momentum Guard (8: after a shield skill, +15% block until your next turn), Shield Slam
  (15: 110%, stun 1 turn), ★ Spearhead (22: the first skill each fight deals +50%), Breakthrough (30: 120%, the foe's
  armour −25% for 3 turns).
- **Lord of the Line** (epic, new): ★ Line Breaker (1: +15% skill attack with a shield), Ram (1: 180%, the foe acts
  last), ★ Rally Point (10: each foe you stun gives the party +5% attack, up to 15%), ★ Iron Advance (20: block chance also
  adds to your hit chance), Shield Storm (35: 100% to every foe, slow), Vanguard's Oath (50: party, +15% attack and armour,
  2 turns), Unstoppable Advance (100: 3 shield charges at 150% each on random foes, each stunning).

### Cleric trees (combat caste, WIS). Signature: Devotion

Devotion: healing or smiting adds stacks (max 5); prayers spend them for stronger effects. The Order and Chaos Clerics
are two separate basic classes, tied to the world's order and chaos scores.

- **Order Cleric** (basic, heals and buffs): ★ Devotion (1), ★ Healing Light (1: heal one ally, +1 devotion), Purify (4:
  remove a debuff), ★ Faithful Shield (6: your heals also give a small ward), Blessing (9: party, +10% armour, 3 turns),
  ★ Mending Prayer (12: spend devotion, heal every ally, +10% per stack), Smite (15: holy damage to one foe), Sanctuary of
  Light (18: one ally can't fall below 1 HP for 1 turn).
- **High Priest** (advanced, Order): ★ Radiance (1: heals +15%), Greater Heal (1: big heal on one ally), ★ Blessed Ground
  (8: allies regenerate a little each turn), Holy Ward (15: party ward), ★ Shepherd (22: an ally below 30% HP gets your
  heals at +30%), Prayer of Mending (30: spend devotion, a heal that jumps to 3 allies).
- **Saint** (epic, Order): ★ Blessed Hands (1: heals +25%), Divine Light (1: heal all allies), ★ Miracle Worker (10:
  devotion max 8), ★ Halo (20: party takes 10% less damage), Resurrection (35: a fallen ally returns at 30% HP, once per
  fight), Divine Intervention (50: one ally is invulnerable for 1 turn), Ascension (100: every ally fully healed and
  cleansed; fallen allies return at 50%).
- **Chaos Cleric** (basic, damage and buffs): ★ Devotion (1), ★ Smite (1: holy damage, +1 devotion), Brand (4: holy
  burn, 3 turns), ★ Zeal (6: +10% spell damage while you have devotion), Battle Prayer (9: party, +10% attack, 3 turns),
  ★ Holy Wrath (12: spend devotion, holy damage to every foe +15% per stack), Penance (15: the foe takes more damage the more
  it attacks), Mend Wounds (18: a small heal on yourself).
- **Inquisitor** (advanced, Chaos): ★ Judgement (1: +15% damage to debuffed foes), Condemn (1: heavy holy damage,
  silence 1 turn), ★ Interrogate (8: your debuffs last 1 turn longer), Purging Flame (15: holy burn on every foe),
  ★ Fervour (22: each kill gives 2 devotion), Verdict (30: spend devotion, heavy damage, +20% per stack).
- **Grand Inquisitor** (epic, Chaos): ★ Sentence (1: +25% damage to foes below 50% HP), Execute (1: holy damage, double
  below 25% HP), ★ Inquisition (10: devotion max 8), ★ Unrepentant (20: your holy burns spread when the foe falls), Pyre
  (35: holy fire on every foe, burn), Zealot's Fury (50: self, spells free for 2 turns), Final Judgement (100: every foe
  below 30% HP falls; the rest take heavy holy damage).

## Session 4 review decisions (Daryl, 2026-12-26)

Daryl approved Brawler, Pikeman, Reaver, Sentinel, both Clerics, and the Rogue and Archer trees, and took every
suggestion he did not answer himself. The changes are already written into the drafts above:

- **Renames for one name per skill:** Brawler's Second Wind → Catch Your Breath (now spends combo stacks); Unstoppable
  Force → Immovable; Titan's Unbreakable → Stone Body; Shieldwall's Shield Wall skill → Close Ranks; Warden of the Line →
  Lord of the Line; Saint's Grace (Saint) → Blessed Hands; Chaos Cleric's Wrath → Holy Wrath.
- **Smite stays on both Clerics** as a deliberate exception to "one name per skill" (Daryl). They are two skills with
  their own effects and moves that share a label; the name-uniqueness check lists this pair as allowed.
- **Mechanics:** Thick Skull is a 50% chance to shrug off a stun; Iron Hide is +3% armour per combo stack; Halberd
  Mastery is +10% skill attack against a foe that acted before you this turn; Scorched Camp → Savage Arc (bleed, not burn).
- **Kept as drafted:** Ravaging Strike's scaling and the Chaos Cleric's +15% per stack (challenge over safety).
- **Order and chaos scores:** flavour only for now. The Clerics do not read the world's scores.
- **Mid-fight resurrection:** a fall counts only when the fight ends, so a player raised mid-fight never sees the fall
  screen.
- **Pikeman second branch (taken from the suggestion):** the Phalanx Spear line below. Approved by Daryl 2026-12-26.

### Phalanx Spear (advanced, from Pikeman 10; one-handed spear and shield). Approved 2026-12-26

The line holder, where the Halberdier is the two-handed reach fighter. Uses Set and Block (both built or planned).

- **Phalanx Spear:** ★ Braced Spear (1: while Set, +15% block chance with a shield), Spear Wall Thrust (1: 140%, the foe
  acts later), ★ Receive the Charge (8: a foe that hits you in melee takes a counter at 60%), Locked Shields (15: party,
  front-row allies take 15% less damage, 2 turns), ★ Unbroken Line (22: while you stand, back-row allies take 25% less
  melee damage), Impaling Thrust (30: 180%, root 1 turn).
- **Phalanx Marshal** (epic, from Phalanx Spear 25): ★ Marshal's Line (1: allies beside you +10% armour and +10% block
  chance), Driving Thrust (1: 170%, the foe acts last), ★ Hedge of Spears (10: Set strikes every foe that acts before you
  this turn, at 80%), ★ Stand Firm (20: can't be feared or made to act later), Javelin Volley (35: 90% to
  every foe, back row included), Unbreakable Phalanx (50: party, front-row allies counter melee blows at 60%, 2 turns),
  Thousand Spears (100: Set for 2 turns; every foe that acts takes 200%).

**All combat trees are now designed.** G13 (skill rules) and G14 (the build) can start.

## G14 plan decisions (Daryl, 2026-12-26)

Daryl approved the build plan in `docs/CLASS_TREES_G14.md` with every recommendation: spell books are core; a tree is
the whole family from its basic class; "N%" is a share of a basic blow for new skills; the twelve renames above are
written in (the second use of each name was renamed); "knocked down" is now "made to act later"; the family-spine core
skills stay for now; content goes arcane first, and computer casters go without a heal until the Clerics land.
