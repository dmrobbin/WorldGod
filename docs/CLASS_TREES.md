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

Spells: Spark Dart, Flame Bolt, Ice Shard (was Frost Shard), Mage Ward. Buffs: Arcane Focus (self: the next spell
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
| Area | Fireball | Frost Nova | Chain Lightning |
| Status | Immolate (heavy burn) | Freezing Grasp (freeze) | Static Field (shock to all) |
| Defensive | Flame Ward (burns attackers) | Ice Armour (armour) | Storm Shield (ward, may shock) |
| Buff | Kindle (party: +10% attack, 3 turns) | Frost Armour (party: +15% armour, 3 turns) | Haste (party: act sooner, 2 turns) |
| Buff | Heat Haze (self: +15% dodge, 2 turns) | Cold Clarity (self: +20% hit, spells 10% cheaper, 2 turns) | Static Charge (one ally: the first foe to strike them is shocked) |
| Buff | Burning Blood (one ally: attacks may burn, 3 turns) | Rime Shell (one ally: next hit halved, attacker slowed) | Quickened Mind (self: the next spell takes no turn) |

## The epic classes (approved)

Each opens at level 25 in its mage (as Archmage and Voidweaver do today).

| Level | Template | Pyromancer | Cryosorcerer | Stormcaster |
|---|---|---|---|---|
| 1 | Spell book | Pyromancer Spell Book | Cryosorcerer Spell Book | Stormcaster Spell Book |
| 1 | ★ Element mastery | Living Flame: +20% fire damage. | Heart of Ice: +20% ice damage. | Storm Born: +20% lightning damage. |
| 10 | ★ Resistance | Fireproof: 25% less fire damage taken. | Frostproof: 25% less ice damage taken. | Grounded: 25% less lightning damage taken. |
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
Name clash to settle when building: Ice Mage has both Ice Armour (self defensive) and Frost Armour (party buff).

## Session 2: Spellblade, Runeblade, Archmage (2026-12-18, approved)

- **Spellblade** (advanced, from Arcanist 10). Light and medium blades, with a caster focus in the off hand (G11 lets it
  hold a blade although the Arcanist can't).
  - Passives: Spellblade Spell Book (1), ★ Blade and Spell (1: +6% attack with skills and spells), ★ Spell Edge (8:
    +5% critical chance with skills), ★ Arcane Sense (15: +5% dodge), Spell Steel (22: +5% ward while holding a blade),
    Twin Cast (30: a blade skill right after a spell costs 20% less mana).
  - Weapon skills: ★ Quick Cut (1: 90% damage, acts sooner next turn), ★ Lunge (5: 120% damage, +15% hit), Riposte (12:
    brace; the next melee attack is countered at 150%), Disarming Strike (18: 100%, the foe deals 20% less for 2 turns),
    Whirling Edge (25: 70% to every foe).
  - Spells: Blade Flare, Blade of Ice, Storm Edge, Rend, Blade Flurry, Spell Sever, Piercing Thrust.
  - Buffs: Imbue Blade (self: attacks deal fire, ice or lightning, 3 turns), Mirror Step (self: the next attack
    misses), Battle Cant (party: +10% attack with skills, 3 turns).
- **Runeblade** (new epic, from Spellblade 25; working name, alternatives Arcane Knight and Spellsword).
  - Passives: Runeblade Spell Book (1), ★ Runed Steel (1: +12% attack with skills), ★ Elemental Edge (10: imbued attacks
    +15% element damage), ★ Rune Ward (20: +10% ward and armour holding a blade), Spellstrike (35: a blade skill has a 20%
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
  - Passives: Voidweaver Spell Book (1), ★ Voidweaver Resonance (1: +20% void damage), ★ Void Veil (10: +8% dodge),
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
    stunned or knocked down).
  - Weapon skills: Shield Bash, Bulwark Strike, Shield Rush. Spells: Ward Stance, Shield Wall Call. Buffs: Stand Firm
    (party: +10% armour, 3 turns), Spell Wall (self: the next enemy spell is absorbed).
- **Ward Sovereign** (epic, order, from Ward Knight 25).
  - Passives: ★ Sovereign Ward (1: +15% ward and armour), ★ Aegis Aura (10: party takes 8% less damage), ★ Unbreakable
    (20: +25% max HP), Judgement (35: a foe that strikes you takes +15% from your party), Last Bastion (50: below 25% HP,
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
  - Passives: Illusionist Spell Book (1), ★ Veil of Images (1: +8% dodge), ★ Unseen (10: targeted last while an ally
    stands), ★ Phantasm (18: blind and fear last 1 turn longer), False Path (25: a foe that misses you is confused for
    1 turn).
  - Spells: Phantasm Strike, Mirror Image, Veil of Fear, False Path, Doppelganger (a decoy absorbs the next attack on an
    ally). Buffs: Vanish (self: untargetable 1 turn), Blur (party: +10% dodge, 2 turns).
- **Phantasmist** (new epic, from Illusionist 25).
  - Passives: ★ Master of Illusion (1: +15% dodge), ★ Nightmare (10: feared foes take 15% more damage), ★ Shifting
    Shadows (20: a miss on the party has a 20% chance to blind the attacker), Hall of Mirrors (35: Mirror Image makes two
    copies), Waking Dream (100: all foes feared and blinded for 2 turns).
  - Spells: Terror (heavy psychic damage and fear), Mass Invisibility (party: the first attack on each member misses).
- **Spellbinder** (advanced, chaos).
  - Passives: Spellbinder Spell Book (1), ★ Binding Word (1: silence and root last 1 turn longer), ★ Iron Tongue (10:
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
- **Dreadnought** (epic, from Warbreaker 25): ★ Iron Colossus (1: +15% max HP, can't be knocked down), Ruin (1: 250%,
  −15% hit), ★ Armour Breaker (10: skills ignore 20% of armour), ★ Relentless (20: a missed skill refunds its mana),
  Shatter Guard (35: 150%, removes buffs and shields), Wrath (50: self, +25% damage and +10% damage taken, 3 turns),
  World Breaker (100: 400% to one foe, 100% to the others, stuns all).

**Fighter tree complete.**

## Martial session 2: Rogue tree (2026-12-18)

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

## Martial session 3: Archer tree (2026-12-18)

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
| **Pikeman** (spear, pike, halberd, glaive) | Reach fighter, line holder | **Reach:** polearm skills can hit the front row from the back row. **Set for charge:** the first foe to act this turn takes a hit | Halberdier (heavy polearm, cleaves) → **Dragoon** (new: leaping strikes that can't be countered) |
| **Reaver** (axes, light and medium; chaos) | Raider who grows stronger as the fight goes on | **Bloodlust:** stacks from hits and kills, raising damage. Some skills heal for damage dealt | Marauder (savage, area hits) → **Ravager** (new: kills refresh skills, low-HP frenzy) |
| **Sentinel** (shield, heavy armour; order) | The physical tank (the Ward Knight is the magic tank) | **Block:** a shield gives a chance to stop a blow outright. Taunts and guarding allies | Shieldwall (party protection) → Bastion; **Vanguard** (new: offensive shield, charges and bashes) → **Warden of the Line** (new) |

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
- **Reach:** a polearm skill may target the front row from the back row (needs G11 rows).
- **Block:** a shield's chance to stop a blow outright (G11 shields).
- **Lifesteal on skills:** already an enchantment key; skills need it as an effect too.
- **Resurrection:** a fallen ally returns mid-fight (Saint). It must work with the permadeath screen: a fall only
  counts once the fight ends.
