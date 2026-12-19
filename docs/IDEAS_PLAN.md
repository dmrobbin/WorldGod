# World God ideas: organized into feature plans

Source: Daryl's notes in `docs/world_god_ideas` (2026-12-16). Organized by Lindverne, 2026-12-17. Nothing here is built.
Each plan states the intent as I read it, what already exists to build on, the design, and the decisions still open.
Where I guessed at an intention, it is marked **(read as)**.

---

## The shape of it

The notes are four connected content chains, plus the systems they need underneath:

| Chain | Runs from | To |
|---|---|---|
| **Elemental** | Fire, ice and lightning skills for every weapon | Arcanist → Fire/Ice/Lightning Mage → Pyromancer/Cryosorcerer/Stormcaster → Elementalist → Elemental Avatar |
| **Divine** | Angel monster line, found only in goddess dungeons | Angelic material → blessed weapons → Holy Champion quest → Sacred Armsman → Sacred Smith |
| **Monster** | Categories and three tiers of mutations | Monster races (Beastren, Dracari, Oozeling) → pets → Monster Blooded classes |
| **Legend** | Quests | Special classes seeded through drops and events (Living Weapon, Monkey Lord, Holy Champion...) |

The systems underneath: **rows**, **weapon-gated skills**, **class skills vs core skills**, **two levels (total and class)**,
**out-of-combat casting**, a **quest framework**, and **permadeath**.

This fits the vision: choices with consequences, and options that unlock through play rather than a menu.

---

## 1. Combat positions: front row and back row

**Intent:** Ranged weapons and casters should play differently from melee. Position is set by the weapon.

**Exists:** Nothing yet. Turn combat has statuses and targeting, but no positions. Ranged weapons exist only in
`EQUIPMENT_PROPOSAL.md`. **G11 (Equipment) isn't built** (no bows in `content/` yet), so this plan depends on G11.

**Design:**
- A fighter with a ranged weapon or a caster focus (wand, staff, orb...) is **back row**. Anyone else is **front row**.
- Melee attacks against a back-row defender: **−15% accuracy** while the defenders have anyone standing in the front row,
  and **+15%** once the front row has fallen.
- Ranged attacks and spells ignore rows.
- Monsters take a row from their natural attack: spitters, casters and breath users go back, everyone else goes front.
- The combat screen (P6 layout) shows two rows per side.

**Open:**
- Can a player choose a row against their weapon (a spear user in the back, a bow user in the front)? I'd say no for
  now: the weapon sets the row, and the choice lies in the weapon.
- Does a melee attacker standing in the back row take any penalty? Your note doesn't say. I'd add none for now.

## 2. Weapon-gated skills and the elemental skill expansion

**Intent:** Weapon skills need the right weapon equipped, and spells need a caster focus. Every weapon family gets every
kind of skill, but each family is best at something. The total number of skills goes up a lot, starting with elements
and status ailments.

**Exists:** 6 skills each for fire, ice and lightning. The statuses already work in combat: stun, burn, slow, shield,
weaken, blind, bleed, vulnerable, mark, taunt, poison, haste, guard, fear, root, regenerate, silence and charm.

**Design:**
- Each damaging skill gets a `requires_weapon: [families]` tag. With the wrong weapon equipped, the skill shows greyed
  out with the reason ("Needs a ranged weapon").
- **What each family is best at:**

  | Family | Strength | Best statuses |
  |---|---|---|
  | Light martial | crits, speed | poison, bleed |
  | Medium martial | balanced | bleed, weaken |
  | Heavy martial | raw damage, cleave | stun, fear |
  | Ranged | accuracy, first strike | poison, mark |
  | Caster foci | element power | burn, freeze, shock |

- **Base elements:** fire (adds burn), ice (adds slow, then freeze), lightning (adds a shock chance to stun). Advanced
  elements unlock later through the class tree: holy, dark, poison, acid, wind, earth.
- **How to reach the volume:** build the skills as a **matrix**: element × weapon family × tier (basic, advanced, epic),
  each cell a template with its own name. For example, 3 elements × 7 families × 3 tiers is 63 skills, all from one
  table. Each one gets a name and a terse facts line (`WRITING_ABILITIES.md`). This scales cleanly to more elements.

**Decided (2026-12-19):** ice. The content used `frost` and the notes said ice (Ice Mage, Cryosorcerer); everything is now ice, and old saves are migrated. (was: "Ice" or "frost"? I'd rename to ice
for the player and keep one key.)

## 3. Skill model: class skills, core skills, spells

**Intent:** Changing class shouldn't wipe out everything you've learned. Some skills stay yours for good.

**Design:**
- **Class skills:** usable only while your current class is in that skill's tree (for example Arcanist, Fire Mage and
  Elementalist all count as one tree).
- **Core skills:** always usable once learned, whatever your class.
- **Spells:** the spell book's contents are kept for good. The skills that cast and focus spells are class skills.
  So the spells stay in your book, but how well you cast them depends on your current class.
- **Menus:** combat gets a separate **Spell book** command, which opens a list of spells (Spell book → Spark Bolt),
  next to Attack, Abilities and Items. This matches the P6 column layout.
- **Spell book items** teach one spell from your class's list.
- **Spell scrolls** are single-use consumables that cast one specific spell without learning it.
  **(read as)** They work for anyone, so a non-caster could use one.

**Exists:** `conjurer_spell_book`, `warlock_spell_book` and `voidweaver_spell_book` in `skills.yaml`, plus 61 spells.

**Your five follow-up questions about skills** (your note asked for these):
1. **How does a skill become core?** Is it marked per skill by design, or does any class skill become core once you
   master it (for example at maximum rank or class level 100, like in Overgeared, where mastery makes it yours)?
2. **After you leave a tree,** do its class skills disappear from your menus or stay greyed out? And do passive class
   skills stop applying too?
3. **Upgrades on a class skill:** if you come back to the tree later, are your upgrades still there?
4. **Weapon gating:** does a skill need a weapon *family* (any light martial weapon) or an exact *item type* (rapier
   only)? Is unarmed a family of its own?
5. **Spell limits:** is there a cap on spells you can prepare (memory slots), or can you cast any spell in your book?
   And can a non-caster learn a spell from a spell book item, or only read scrolls?

## 4. Casting outside combat

**Intent:** Heals and buffs work in town and on the road, on anyone nearby. Mana recovers as normal.

**Design:**
- A **Cast** command on the main screen and in the People list. Targets are people in the same place, so it fits the
  "at the same place" rule.
- Damaging skills are left out of this.
- Durations: a buff cast outside combat lasts for world time (minutes or hours, set per skill), checked as the clock
  moves. A buff still running when a fight starts applies for the whole fight, or for its turn count, whichever ends first.
- CPUs use the same command: party healers top up between dungeon rooms, and temple priests heal for coin.
- Every cast goes through the input log, the same as other player actions.

## 5. Progression: total level and class level, stats kept on reclass

**Intent:** Reclassing becomes growth, not a reset. Reclassers gain stats broadly, and those who stay master a class
and its best skills.

**Exists:** `retained_stats: [1.0, 0.8, 0.5]`: the second class change keeps 80% of stats and later ones keep 50%.
`MAX_RECLASSES = 3`. Legacy gives +10% attack per reclass into a family. Reclassing also lowers the death chance
(1/(4 + reclasses)).

**Design:**
- Every character has a **class level** (drives stat growth and XP needed) and a **total level** (the sum of all class
  levels earned, for display).
- On reclass: stats are kept at 100% and the class level returns to 1.

**Concern: stat farming becomes the best strategy.** XP follows class level, so level 1 to 20 comes quickly. With all
stats kept, the best play would be to reclass every 20 levels forever. That works against "master a class". You
already noted slowing XP by total level. I'd do that **now**, gently, for example XP needed × (1 + total level / 200),
and keep a reclass cap or a cooldown until it's tested. The bar runs (100 days) will show whether CPUs abuse it.

**Open:** Keep `MAX_RECLASSES`? And does the lower death chance after a reclass stay, now that reclassing costs nothing?

## 6. Class tree rework (an interactive process)

**Intent:** Go through every class tree one at a time, with you making the decisions.

**The process:** one tree per session. For each class I show:
- that class's skill list, with facts lines;
- the names and core passives of the classes before it and after it;
- my recommendations and the choices for you to make.

I write your decisions into `classes.yaml` and `skills.yaml` after each one.

**Already-decided identities from your notes:**
- **Conjurer → Arcanist:** fire, ice and lightning spells (mage actives are elemental chains, as already agreed).
  - Advanced: **Fire Mage**, **Ice Mage**, **Lightning Mage**. Each has passives for its element (cost, accuracy,
    damage) and a unique spell at level 100.
  - Epic: **Pyromancer**, **Cryosorcerer**, **Stormcaster**. Stronger passives and a level-100 spell each.
  - Epic: **Elementalist**. Needs the prerequisite levels in all three advanced classes. Its level-100 spell deals all
    three elements.
- **Cleric (Order):** healing and buffs, using WIS. **Cleric (Chaos):** damage and buffs, using WIS. These tie into the
  order and chaos scores the world already tracks.

Do this after plan 3 is decided, so each tree is written once, with class and core skills already in place.

## 7. Monster taxonomy and mutations

**Intent:** Broader monster categories to use when writing skills and abilities. A monster can belong to more than one.
There are three tiers of mutation, from general to very specialized. Some new monster lines.

**This overlaps G12 (Monster design)**, which is already planned. I'd fold this plan into G12.

**Categories, my best guess for you to confirm:**

| Current lines | Categories |
|---|---|
| Marrow, spinner, stalker and burrower broods | Monstrosity |
| Undead spirit | Undead, Aberration |
| Zombie, skeleton | Undead |
| Worm, grasshopper, ant larva, worker, soldier and scout | Beast (insect) |
| Evil chicken line | Beast |
| Blue, red, green, yellow, black and white slimes | Ooze (red and blue also Elemental) |
| Serpent line | Beast, later stages Dragon |
| Cat line | Beast |
| Elemental line | Elemental |
| Angels (new) | Divine |
| Dragons (new) | Dragon |
| Apes (new) | Beast (Thunder, Fire and Ice Kong also Elemental) |

**Three tiers of mutation:**
1. **General:** any monster can take one (Feral, Intelligent, Savage, Hardy, Swift...). Plain, broad buffs.
2. **Category:** for the members of a category. Undead get tank mutations, Beasts physical-stat mutations, Oozes
   resistances, and so on.
3. **Evolution-exclusive:** only on becoming a specific evolution. Very specialized, and marked in the UI (your note
   breaks off at "for example", so this is the plan to fill it in).

**Monsters gain abilities on level-up, not only mutations.** Your note says this should apply to all monsters: each
evolution identity grants a few abilities by level.

**New lines:**
- **Angels** (only in goddess-made dungeons): Cherub → Cupid → Seraph → Eidolon. They drop **angelic material** (plan 10).
  Goddess-made dungeons don't exist yet. Today the dungeon god makes every dungeon, so these need a small design of their own.
- **Birds** (split off): Evil Chicken → Murder Pigeon → Dark Eagle → Death Vulture.
- **Dragons:** Baby Dragon (C) → Dragon (B) → Elder Dragon (A).
- **Apes:** Monkey → Armed Ape → Slugger Primate → Monkey King (A); Monkey → Gorilla → Kongling → Great Kong → Thunder,
  Fire or Ice Kong. The Monkey King drops the staff that unlocks **Monkey Lord**.

**"Survival of the fittest"** raises the crit chance of *every* combatant by 20%, both sides, and by another 20% per
upgrade. **(read as)** "best classes" means *beast* classes. It's a gamble: good for a fighter who crits hard and
outlasts the foe.

## 8. Races

**Intent:** Your race is a starting choice, with a lasting identity. Monster races play a different game from humans.

| Race | Bonus |
|---|---|
| **Human** | Cooperative nature: more XP in a party with other humans. **(read as)** +2% with two humans, +5% at three or more. |
| **Elf** | Elven wisdom: +2% to INT, WIS and CHA gains. |
| **Monster races** | No classes. Race works like a class, mutations work like gear, evolution works like a soft reclass. Fewer choices at the start, made up for by their own system. |

**Monster races:**
- **Beastren:** beast mutations. Claws as the basic strike (slashing, with a chance of bleed).
- **Dracari:** dragon (and serpent) mutations. Claws, plus a breath weapon that changes and grows stronger as they evolve.
- **Oozeling:** ooze mutations. Corrode as the basic strike (acid). Each evolution shifts their main damage type and
  gives a strong resistance to it.

**How monster races grow:**
- Evolutions are infinite and shown as numerals (Oozeling I → II → III...). The first evolution comes early, so
  mutations arrive by about level 10.
- **Elemental branches:** reach a set level, take an elemental mutation, and become a Fire, Ice or Lightning Oozeling
  (or Beastren, or Dracari). This adds elemental mutations to the pool.
- **Point-buy growth.** Stats average 13 at the start (humans average 10). There's a growth-rank pool on top, with
  ranks costing more as they go up:

  | Step | F→E | E→D | D→C | C→B | B→A |
  |---|---|---|---|---|---|
  | Cost | 1 | 1 | 2 | 2 | 4 |

  **6 points** at creation means all in one stat gives one B with the rest at F. **4 points** at each evolution lets
  that B reach A after the first evolution. These are exactly your two targets, and the costs live in one table that's
  easy to tune.

**Rollout, as you said:** player-only options in the ordinary town first, to settle the mechanics. A monster
civilization as a faction comes later. Elves stay player-only too at first, so the world's balance isn't touched.

**Open:**
- Is the growth pool separate from the stat points (my design) or one shared pool?
- Monster races need their own quests and special evolutions in place of special classes (your note: "unique evolutions
  with new mutation sets"). These come once their mechanics hold up.

## 9. Pets

**Intent:** A monster companion that fights beside you and grows with you.

**Exists:** Companions (party members) and monster evolution with mutations. Pets combine the two.

**Design:**
- A pet is a party member using monster rules. It gets a share of the XP from the fights it takes part in.
- When it evolves, the **owner** chooses its mutations and evolution path, from the same screens a monster-race player uses.
- In combat it acts on its own, under a standing order the owner can change on their turn without using it: **Attack my
  target**, **Protect me**, **Heal and support**, **Free will**.
- **Open:** How is a pet gained: tamed in the wild, hatched from an egg drop, or bought? I'd start with a taming
  ability (a beast-class skill) used on a weakened foe, plus egg drops in dungeons.

## 10. Quests

**Intent:** The System hands out goals with requirements, rewards, failure conditions and penalties, triggered by what
you do. Special classes are reached through quests.

**Exists:** The G8 goal chain (register with the guild, then the first dungeon). It becomes **Quest 1**, given to every
new character.

**Quest format** (one content file, `quests.yaml`):
```
id, title, trigger (board / item picked up / event / level / ...), description (with <slots>),
complete_when, rewards, fail_when, on_fail, time_limit
```
The engine checks `complete_when` and `fail_when` on the daily tick and at matching events. A quest appears in the
Journal with a timer.

**Seeding for testing:** a quest's trigger item or event can be put into the player's next drop (your note), so every
quest line can be tried without waiting for luck. In the release game this becomes a rare natural roll.

**First quests:**
- **Elite Monster Hunting** (from the quest board): an elite of a nearby line appears close to town.
  - Reward: gold.
  - Fails after a week. On failure the wild monsters grow stronger, using the existing wild-line growth record.
- **Holy Champion** (picking up a blessed weapon): go to the goddess's temple and perform the Sacred Rite.
  - Reward: the **Sacred Armsman** class.
  - Fails if you lose the weapon for any reason.
- **Living Weapon** (picking up a sentient weapon): the text hints that the weapon wants stronger foes.
  - Unlocked by falling in battle while holding it. The character is guaranteed to survive if they take the Living Weapon
    class. This ties straight into the permadeath screen (plan 11).

## 11. Permadeath

**Intent:** Player characters can die for good, and the player chooses whether to tempt fate.

**Exists:** `death_chance: 0.3333` for a downed party member when a run ends (lower after reclasses). `road_death: false`:
a beaten player wakes at the nearest gate.

**Design:** when a player character falls, a full screen shows:
- **Continue your legend:** a wheel spins against the death chance, shown honestly (for example "1 in 3"). Survive and
  the story goes on. Die and you go to creation for a new character.
- **Fade into history:** the character dies, and you go to creation.

The dead character goes to the world's history (graves already exist). The wheel's result comes from the world seed,
so replays stay deterministic and it can't be save-scummed.

**Open:** Does this apply to every fall, or only falls in dungeons and runs? Road falls are safe today. I'd include
wild fights, since challenge comes before safety. Small and separate from the rest, so it can come early.

## 12. Special classes

These come through quests, items or feats. Each needs its trigger, and some need systems from the plans above.

| Class | Unlocked by | Needs | Core |
|---|---|---|---|
| **Sacred Armsman** | Holy Champion quest | Angel line, angelic material, blessed weapons (one per weapon type, each named with an edict) | A-rank growth in every stat. **Whims of the goddess:** if your order/chaos score drifts past her threshold, she pulls you into a solo dungeon. +10% damage to her foes with a blessed weapon. A choice at set levels: spell book or a defence passive, then spell focus or another substat. Order version gets a group heal, Chaos version an area-damage skill. |
| **Sacred Smith** | Levels in the advanced smith and advanced faith classes | Spells, then Sacred Armsman | Makes blessed weapons |
| **Elemental Avatar** | Owning every fire, ice and lightning spell | The Arcanist tree, spell book items, scrolls | Counts as the Conjurer/Arcanist family. Regains mana every other turn. Resistance spells, area element buffs for the party, a new spell per element. Final Genesis at level 100 (huge damage of all three elements, costs 100% of mana). |
| **Living Weapon** | Living Weapon quest | Pets (the weapon learns skills like a pet) | The weapon fights as a companion. Equipped, it lends you part of its stats and its skills. Skills: buffs for you and the weapon, re-equip it mid-fight, and an ultimate that takes its full stats for a while. |
| **Blood Mage → Sanguine Sorcerer** | Not yet decided | HP-cost skills | Stronger the lower your HP; skills that cost HP instead of mana → stronger the lower the target's HP; heals you as well |
| **Monkey Lord** | The Monkey King's staff | Ape line | Not yet designed |
| **Monster Blooded:** Hybrid; Demon Host → Unholy Knight → Demon Prince | Not yet decided | Monster categories | Natural attacks, self-draining power, demon blood that empowers gear |

---

## Recommended order

| Step | What | Why here |
|---|---|---|
| 0 | Playtest fixes P1 to P8 | They block playtesting |
| 1 | **Permadeath screen** (plan 11) | Small, separate, and it changes how every fight feels |
| 2 | **G11 Equipment** | Rows and weapon gating need real weapon types |
| 3 | **Skill model and progression** (plans 3 and 5) | Settle the rules once, before rewriting any tree |
| 4 | **Rows and weapon gating** (plan 1, plan 2's tags) | The combat foundation |
| 5 | **Class tree rework sessions** (plan 6), with the elemental matrix (plan 2) | The biggest content push, built on stable rules |
| 6 | **Out-of-combat casting** (plan 4) | Needs the reworked heals and buffs |
| 7 | **G12 Monster design**, with taxonomy, mutation tiers and new lines (plan 7) | Already the next goal; the angels and apes feed the quests |
| 8 | **Quest framework**, then the first quests (plan 10) | Unlocks the special classes |
| 9 | **Special classes** one at a time, each with its quest (plan 12) | |
| 10 | **Races**: human and elf first, then the monster races (plan 8) | Builds on mature monster rules |
| 11 | **Pets** (plan 9), then Living Weapon | Shares the monster-race evolution screens |

## Decisions needed from Daryl

1. The five skill questions in plan 3.
2. Reclassing: slow XP by total level now, and keep a cap or cooldown? (plan 5)
3. Ice or frost? (plan 2): decided, ice
4. Monster growth points: a separate pool, or shared with stat points? (plan 8)
5. Monster categories: confirm the table in plan 7.
6. Permadeath on every fall, or only dungeon falls? (plan 11)
7. How pets are gained (plan 9).
8. "Survival of the fittest": for beast classes? (plan 7)
