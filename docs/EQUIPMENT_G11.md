# G11: Equipment

Status: approved by Daryl on 2026-12-19 with the changes in the Approvals section, and being built (the Build log at the end says how far). The sections below are the design as written for his review; where a decision changed, the Approvals section and the decision table (section 6) say so, and they win. It follows
`docs/GAME_PLAN.md` (the G11 row), `docs/EQUIPMENT_PROPOSAL.md` (the item tables), `docs/IDEAS_PLAN.md` (plans 1 to 3), `docs/CLASS_TREES.md`
(the "engine need" notes) and `docs/COMBAT_DESIGN.md`. Counts marked "measured" come from loading `content/` as it stands in the working tree
(Daryl's uncommitted edits included, read only) and reading `gear.py`, `combat.py`, `spells.py`, `skills.py` and `creation.py`. Section 7 says
what I did not check.

## 1. Summary

G11 is one job with two halves that share a vocabulary.

1. **Real item types.** Today an item has one of 19 generic categories (`martial_weapon`, `heavy_armour`, `robe`, ...). G11 replaces the category
   with a *type* (longsword, spear, kite shield, chain shirt), which belongs to a *family* (medium martial, polearm, shield) and, for armour, a
   *weight* (clothing, light, medium, heavy). Classes are proficient in families or exact types.
2. **The combat rules that ask "what are you holding?"** Rows (the weapon sets front or back), `requires_weapon` on skills, the Spell book command
   and spell items, counters, and the pieces of the class trees that depend on a shield or a polearm (Block, Reach).

What I found that shapes the design:

- **The gear code is small and already generic.** `gear.py` is 448 lines. A category carries a slot, a kind (weapon, armor, focus, trinket), a
  scale and optionally one fight effect; everything else (enchantments, enhancement, crafting, ground stock, the equipment window) keys off
  `kind` and `slot`, not the category name. So the new types fit the same record. Only 24 lines of `src/` and 23 test files name one of the four main categories (`martial_weapon`, `light_weapon`, `heavy_armour`, `light_armour`).
- **A great deal of the proposal is data, not engine.** The existing fight effects already cover crit chance, crit damage, dodge, ward, armour,
  attack, lifesteal, `<status>_on_hit` (bleed, stun, fear, poison, slow...), `<status>_on_struck` and resistances. Maybe two thirds of the
  proposal's weapon "traits" are a line of data. The truly new engine pieces are six: a hit bonus and a speed bonus on gear, armour piercing,
  first strike, double strike, cleave and the things that need a defender's choice (block, counter, guard-ignoring). Section 3.9 sorts them.
- **The starting-kit check finds a real fault today.** The Sentinel starts with a martial weapon and light armour, but its level 1 and level 3
  skills (Sentinel's Stance, Sentinel's Bash) are gated `gear: shield`, and the kit has no shield. A new Sentinel cannot use its first skills.
  Measured over the ten classes a player can start as; it is the only one, but nothing stops the next one.
- **Rows change what staves mean.** A conjurer's staff is a focus, so a conjurer is back row the moment rows exist. Every melee attacker then
  loses 15% accuracy against every mage. That is the intended play, and it is also the largest balance move in G11, so rows come in behind a
  switch and are measured on their own (section 4).
- **A saved world carries its own content** (`saves.py`). An old save would keep `martial_weapon` forever unless a migration rewrites its gear,
  its classes' proficiency lists and its recipes. "Old saves mapped" is therefore a real task, not a label (decision D2).

Recommendation in one line: add the new structure (families, weights, hands, delivery, rows, tags) **on top of the 19 existing categories first,
with every number unchanged and proven by parity tests**, switch each rule on one at a time with a balance run between, and only then add the new
item types and class proficiencies as content. This is the way G10 was built, and it works for the same reason: the result never moves by
accident.

## 2. Current state (measured)

| Thing | Today |
|---|---|
| Item record | `Gear`: `kind`, `category`, `slot`, `material`, `quality`, `enhancement`, enchantment fields, `name` (a recipe's cosmetic name) |
| Categories | 19 in `config.yaml gear.categories`: weapons `martial_weapon`, `light_weapon`; foci `staff`, `orb`; `shield`; armour `heavy_armour`, `light_armour`, `robe`, `helmet`, `gauntlets`, `belt`, `greaves`, `boots`, `cloak`; trinkets `ring`, `bracelet`, `amulet`, `earring`, `pendant` |
| Slots | 14: head, torso, arms, waist, legs, boots, cape, left_hand, right_hand, accessory_1, accessory_2, amulet, earring, neck |
| Value | material base x category scale x (1 + grade modifier) x enhancement; weapon attack = `weapon_scale` x value x proficiency; armour likewise |
| Proficiency | a class lists `proficient` and `forbidden` categories. Proficient 100%; unskilled 70% (weapons) or 50% (armour); forbidden 0% and not takeable |
| Class data | 75 classes. `wear` (slots to fill): 42 wear right hand and torso, 22 torso only, 7 add the left hand, 4 none. `forbidden` is used by 14 of the 75 |
| Weapon stat and damage | `config gear.weapon_stats` and `weapon_damage` by category (martial STR slashing; light STR or DEX piercing; staff and orb INT arcane) |
| Fight effects from gear | `fx()` and `gear_effect()` read a category's `effect` and an enchantment's effect: crit, dodge, ward, armour, attack, lifesteal, statuses on hit or when struck, resistances |
| Skills gated by gear | `gear:` on a skill: 688 `any`, 13 `shield`, 2 `focus`, 1 `passive`. `wearing()` also knows `heavy_armour` and `light_weapon`, which no skill uses |
| Skills and spells | 939 skills, 148 of them with an ability (87 physical damage, 61 magic damage or heal or buff); 62 spells in `spells.yaml`, merged into abilities |
| Spell book | a *skill* with `spell_picks` (12 spell book skills). Learning it gives picks; a pick adds a spell to `known_spells`; every known spell whose tier the level allows is castable. No preparing, no cap |
| Rows, delivery, counters, block, reach | none. Combat has no positions; every foe can target every fighter (taunt and guard aside) |
| Spell and ability menu | the player's turn has Attack, Abilities (spells and skills mixed), Items, Brace and Retreat (`screen_combat.js`) |
| Starting kit | `creation.starting_kit`: the first of martial, light, staff, orb the class is proficient in, plus light armour (robe where light is forbidden), grade E. CPU adventurers get a fixed `adventurers.gear`: a martial weapon and light armour whatever their class |
| Recipes | 33 crafts, 9 gear categories made. Names (`names:`) are cosmetic and already stored on the item |
| Frost | key `frost` in 118 lines of content (about a third are keys and ids), 9 of code, 1 test (measured before the rename; D7 renamed all of it to `ice`) |
| Saves | pickled worlds carry their own content; `saves.FORMAT_VERSION` is 7 and migrations are a chain (`saves.py`) |
| Gear lookups | `worn()` and `worn_items()` scan every item in `world.gear` (the latter memoised per person). Fine at today's size; a cost at the many-actors scale G10 aims at |

## 3. Design

### 3.1 Items, families, weights: the data model

A new content file `content/gear.yaml` (loaded as `content.gear`) holds the vocabulary:

```
families:   light_martial, medium_martial, heavy_martial, polearm, ranged, offhand, wand_rod, staff, focus, shield,
            armour weights: clothing, light, medium, heavy; accessory
types:      longsword: {family: medium_martial, slot: right_hand, kind: weapon, hands: 1, stat: [STR], damage: slashing,
                        scale: 1.0, delivery: melee, effect: {...}, trait: {...}, names: [...]}
weights:    clothing / light / medium / heavy: {armour_scale, dodge, speed, slot shares}
legacy:     the 19 old categories, each mapped to the type that carries its numbers exactly (section 3.12)
```

- **`kind` stays** (`weapon`, `armor`, `focus`, `trinket`). Enchanting, enhancing, ground stock, the market and the equipment window already run on
  it and need no change. `category` on `Gear` keeps its name and holds the *type id*, so the 23 test files and 24 lines of `src/` that name a category do not churn.
- **Armour is a slot x weight grid, not a long list.** The proposal's table has about 80 named armour pieces. Mechanically a "chain shirt" and a
  "scale mail" are both medium torso armour; the name is flavour, and the recipe `names:` list already stores a cosmetic name on the item. So
  armour is 7 slots x 4 weights = 28 types, each with a `names` list taken from the proposal. The same goes for accessories (5 types with names).
  Weapons are the families where the type matters: about 35 types with a real identity. The whole system is roughly **70 types, not 130**
  (decision D1). Nothing in the proposal is lost: the names are all there, and any name can become its own type later if it earns a trait.
- **Weights** carry armour scale, dodge and speed. Heavier armour gives more armour and costs dodge and speed. A weight's numbers are spread over
  the slots by a share (torso 0.4, legs 0.15, head 0.15, arms 0.1, boots 0.1, waist 0.05, cape 0.05), so a full set pays the full figure and one
  heavy helm pays a little. Starting numbers (tuned in T8, flagged as guesses): armour scale clothing 0.5, light 0.7, medium 0.85, heavy 1.0
  (today's robe, light and heavy; medium is new); dodge 0, 0, -0.03, -0.07; speed 0, 0, -0.5, -1.5. A fighter pays the weight's penalty whether
  or not they are proficient: nobody wears plate to dance.
- **Proficiency** becomes three fields on a class instead of the mixed `proficient` and `forbidden` lists: `weapons` (family ids or type ids),
  `armour` (the heaviest weight; each weight includes the lighter ones) and `shields` (a list of weights). Clothing and every accessory are
  universal ("every class can fill every slot"). `forbidden` goes: an unskilled piece counts at today's 70% or 50% and nothing is unwearable. The
  proposal's class-line table is the source for the new fields.
- **Names the player sees.** The equipment window and the pack show the type's name ("Iron longsword +2"), or the recipe's cosmetic name when it
  has one, as `label()` does today. The family and weight show as small labels ("Medium martial", "Heavy armour"), for the proficiency note.

### 3.2 Hands

A type has `hands: 1 or 2`. A two-handed item (heavy martial, polearm greater weapons, staves, bows, crossbows) sits in the right hand and fills
the left; while one is worn the left hand cannot hold anything. `equip_piece` refuses a left-hand item while a two-hander is worn and says why
("Your hands are full with the greatsword"); putting on a two-hander puts a worn left-hand piece in the pack, as an instant action (the same
stow the equipment window already does). Off-hand weapons (parrying dagger, main gauche, off-hand hatchet, sai) are `kind: weapon` in the left
hand, and so are shields and foci. The off-hand weapon adds its trait and, for the hatchet, a share of its value to the basic blow.

### 3.3 Proficiency and the kit

- A **starting kit** is the first weapon type of the class's `weapons` list (or the class's explicit `kit:` where it needs more), plus the
  heaviest armour the class is proficient in up to *light* (a recruit does not start in plate), plus anything a skill the class has at levels 1
  to 3 needs. The Sentinel's kit therefore gets a buckler or round shield. A character starts in grade E, wool, as today.
- **CPU adventurers** currently all start with a martial weapon and light armour whatever their class (a conjurer starts with a sword and uses
  it at 70%). They should start with `starting_kit(class)` too. It is the right behaviour and it moves the CPU adventurers' numbers, so it gets
  its own balance step (T10) and is not folded into the mapping.

### 3.4 Delivery: the one new attribute everything else reads

Rows, counters, Reach and Block all ask the same question: *is this blow melee or ranged, and did it come from a blow, a skill or a spell?*
G11 gives every strike two small attributes, computed where the blow is resolved (`combat.strike`):

| Attribute | Values | Source |
|---|---|---|
| `delivery` | `melee`, `ranged` | the basic blow: the weapon type's `delivery` (a bow, crossbow, sling, throwing weapon, wand, rod, staff or focus is ranged; everything else melee; unarmed is melee). An ability: its own `delivery` if it sets one, else a spell and any damage type of the magic groups is ranged, a physical skill is melee unless its `requires_weapon` names only ranged families |
| `source` | `blow`, `skill`, `spell` | a basic blow; an active skill's ability; a spell from `spells.yaml` |

The attributes read only data that exists, and nothing reads them until T3 and later, so T2 changes no result. A monster ability that spits or
breathes sets `delivery: ranged` in its ability record; the default for an unmarked monster ability is melee.

### 3.5 Rows (Daryl: "row is based on weapon for now")

- **A fighter's row** is `back` when the main-hand weapon is ranged (`delivery: ranged`), or a wand, rod or staff, or when the main hand is empty
  and the off-hand holds a focus. Everything else is `front`, including unarmed. The weapon sets the row; a player cannot pick it (IDEAS plan 1).
  It is worked out when the fight starts from what is worn, so changing a piece between fights changes the row.
- **The rule is soft** (decision D3): a *melee* attack against a back-row defender has `combat.rows.back_penalty` (0.15) subtracted from its
  chance to hit while the defender's side has anyone standing in the front row, and gets `front_fallen_bonus` (0.15) added once the front row has
  fallen. The result is clamped by the existing `hit_min` and `hit_max`. Ranged attacks and spells ignore rows. A back-row attacker with a melee
  weapon pays nothing. No row has a capacity.
- **Monsters.** A dungeon monster (`Room`) gets `row`, default `front`, settable in the dungeon content. Wild creatures and CPU foes are
  `combatant_of_person`, so their weapon sets the row like anyone's. Monster stages in G12's designs get `row` on the stage, defaulting to `back`
  when every active skill the stage has is ranged or a spell, so the spitters, casters and breath users go back without a table. I have not
  checked every existing wild line against that default (section 7).
- **Where it plugs in.** `fight()` already builds the `party` and `foes` lists and keeps `_hit_chance` for both strikes and estimates. The row
  modifier needs the defender's side, which `strike` has through the closure and `strike_estimate` (module level, used by the player's turn)
  lacks, so it gets a small `row_mod` argument. The tape's `lineup` event carries each fighter's row so the screen can draw two rows per side.
- **Reach** (a flag on a melee skill) means the skill *ignores the back-row penalty*: the pikeman hits the mage in the back row at full accuracy
  (decision D4 explains why, and what it changes in CLASS_TREES).

### 3.6 `requires_weapon`

A skill (or an ability) can carry `requires_weapon: [ids]`. Each id is a family or an exact type, and the skill is usable when the main-hand
weapon is *any* of them (family match or type match). That answers "an exact weapon or a family, depending on context" with one vocabulary and
no mode flag. Two extra ids: `unarmed` (nothing in the main hand) and `melee`, `ranged` (the weapon's delivery).

- **Class-line defaults.** Writing a tag on 87 physical skills by hand is how it goes wrong. A class names `weapon_default` (usually its
  `weapons` families); a physical damage skill with no tag inherits it. Healing, buffs, spells and passives inherit nothing (decision D5: spells
  are gated by the Spell book skill, not by a focus; the element x weapon matrix in G14 decides whether a spell wants a focus). A skill that is
  about one weapon says so on its own (Pike Thrust: pike and spear; Aimed Shot: ranged; Lunge: rapier, short sword).
- **The line the player reads.** A tagged skill carries the house-style gear line after its effect and "Replaces" line and before its mana line:
  "Needs a ranged weapon." / "Needs a spear." / "Needs a shield." A tool writes it from the tag (`simulate.py skilltext --write`, like the
  scratchpad generator did) and a content test checks that the line in each description matches its tag, so the words and the rule cannot drift.
  The write pass touches `content/skills.yaml`, which has uncommitted edits, so it waits until those are committed (D5).
- **What the player sees.** The skill book and the combat menu grey a skill whose requirement is not met and say why ("Needs a ranged weapon"),
  as a shield skill does today. The CPU does not pick an ability it cannot use (`combatant_of_person` already filters abilities by `wearing()`;
  the new test replaces that condition and keeps `gear: shield` working).
- **Validation (content test).** Every id in a tag is a real family or type; a skill's tag can be met by *some* type the skill's class is proficient
  in (otherwise the skill is dead); a passive's `gear:` condition still works as today.

### 3.7 Spell book, spell books and scrolls

What stays: the Spell book *skill* (`spell_picks`) gives picks, a pick adds a spell to `known_spells`, tiers and levels decide when a spell is
castable, there is no preparing and no cap. "Once a spell is learned it stays in the book" is already how `known_spells` works, and a reclass
keeps them (`progression`), so no change there.

What is new:

1. **A Spell book command** in combat, beside Attack, Abilities, Items and Brace: it lists the character's castable spells (and, in G15, out of
   combat). Abilities then lists skills only. A spell is an ability with a `source: spell` flag, so the combat view splits them by that flag and
   the CPU's choice is unchanged. A spell you can't cast now shows greyed with the reason ("Needs the Spell book skill", "Needs level 8").
2. **Spell book items** teach one spell. Reading one *adds the spell to the reader's `known_spells`, whatever their class* (the spell's line and
   tier limits apply only to the picks a class's own Spell book skill grants). It is consumed. It does not need the skill to read.
3. **Casting needs a Spell book skill.** `castable()` gains one condition: the character has an active skill with `spell_picks` (a Spell book
   skill of any class, not switched off by G13's leaving-the-tree rule). So a warrior who reads a book of Flame Bolt has the spell in his list
   and cannot cast it until he has a Spell book skill; the spell is not lost. Today any known spell is castable, and every caster has the skill, so
   this changes no existing result.
4. **Scrolls** are single-use: used from the Items group, they cast one named spell at no mana, once, and need neither the skill nor the
   knowledge; they do not teach the spell. A scroll spell uses the reader's own stats, so a non-caster's scroll is weak but real. The scroll is
   spent on use.
5. **Where they come from.** As carried readable items like the traveller's map (`lore.py`): the pack key is `book_<spell>` and `scroll_<spell>`,
   so every spell has both for free. G11 makes them drop from chests and bosses by spell tier and sellable at the market by tier; shops that stock
   them, and the quests that hand them out, are later. Item prices follow the spell's tier.

### 3.8 Counters

One mechanism for Riposte, Riposte Stance, Riposte Master, Riposte Perfected, Counter Stance, Bladework and the pike and parrying dagger traits.

- A fighter can hold a `counter` status (a normal status with `turns` and `amount`) and can have counter passives. The status record gains optional
  parameters: `on` (`dodge`, `hit` or `both`), `uses` (a number, or `turn` for once per turn, or unlimited for the length of the status), and
  `crit` (the counter may crit).
- **When it fires.** After a *melee* strike aimed at the holder resolves, in `strike()`: if it was dodged and `on` includes dodge, or it landed and
  `on` includes hit and the holder is still standing, the holder strikes back **at once** with its own basic blow at `amount` x the blow, through
  the normal armour, ward and resistance rules. No turn is spent, no mana is paid.
- **Rules (decision D8).** A counter never triggers another counter (a flag on the call). Spells and ranged blows never trigger one. A counter does
  not roll to hit (it is a reaction to an attacker who has just committed), cannot be dodged, and rolls a crit only if its record says it may.
  When a guard takes a blow meant for someone else, the guard is the one struck and the one who counters. It draws nothing from the dice until a
  counter exists, so a fight with no counters is byte for byte the fight it was.
- **Where the numbers live.** Skills set them (`amount: 1.5, on: hit, uses: 1` is Riposte); gear traits use the same record (a pike: `amount:
  0.15, on: hit`; a parrying dagger: `on: dodge`). The tape gets a `counter` event so the combat screen can show it.

### 3.9 The other engine needs from CLASS_TREES, and where each goes

| Need | What | Goes in | Why |
|---|---|---|---|
| **Block** | A shield type has `block` (light 5%, medium 10%, heavy 15%, per the proposal). A *melee or ranged physical* blow that would land rolls the holder's block chance; a block stops it outright (and Sentinel skills add to the chance). Spells are not blocked. Flails ignore it | **G11** | Needs the shield types; it is the shield's whole identity and the Sentinel's first skill (D9) |
| **Reach** | The flag in 3.5: a melee skill ignores the back-row penalty | **G11** | Needs rows and polearm types; one condition in the row modifier |
| **Lifesteal on skills** | An ability may carry `lifesteal: share` (a share of the damage it lands). `strike()` already adds gear lifesteal; the ability's share is added to it | **G11, engine only** | Ten lines beside the existing gear case. No content uses it until the Reaver tree, so I would not write content for it in G11 |
| **Scoped buffs** (`applies_to: spells or skills`, later melee only, one element) | A passive or buff that applies only to blows of one `source` or `delivery` | **G14** | The attributes it reads (`source`, `delivery`) are built in G11, so G14 adds only the scope field where blows are resolved. Nothing before the tree rework uses it |
| **Stacks counter** (Combo, Bloodlust, Devotion, Momentum, Storm Surge, Rising Heat, Saturation) | One general counter on a fighter: add, spend, decay | **G14** | It belongs to the trees that use it, and its design (decay, max, spend rules) is easiest to settle with the first tree |
| *Resurrection* (Saint) | A fallen ally returns mid-fight | later, with the permadeath work | Not gear; listed in CLASS_TREES only to say it exists |

### 3.10 Frost is renamed to ice, everywhere

Daryl's call (D7, revised): ice is the better name, so the element is `ice` in the data, the code, the tests and the docs, not only on screen. The
old element key `frost` and its words are gone: damage types, content ids and text (`ice_shard`, `Ice Armour`, `ice_resist`, "Iceproof"),
code, tests and docs were rewritten together with one script (whole words, case kept, "a frost" becoming "an ice"). Left alone on purpose:
"Permafrost" (a spell name in CLASS_TREES), "Frostmere" and "frostbite" style words that are not the element, and the monster stat `cold_resist`
(whose text now reads "Shrugs off ice"). Old saves still load: format 8 migrates them (3.12), rewriting every `frost` string and key in the saved
world, including the content it carries, and a test builds an old-style world to prove it.

### 3.11 The starting-kit check

A content test, parametrised over every class: *a character of this class, in its starting kit, can use every skill it has at levels 1 to 3, and
every kit item is one the class is proficient in or no better.* For the ten classes a player can start as, "kit" is `starting_kit(class)`. For
every other class (advanced, epic, noble and so on) the kit is what a reclassing character would carry, so the test checks only that *some* type
the class is proficient in satisfies each level 1 to 3 skill's `requires_weapon` and `gear:`. Run against today's content it fails exactly once
(the Sentinel, above) and passes the rest, which is what a check like this should do before it is turned on.

### 3.12 Crafting and old saves

- **Crafting.** Recipes keep their shape (`maker`, `inputs`, `material`, `category`, `names`); `category` becomes a type or a family (a family
  recipe makes a random type of it, as `names:` already does). The proposal's split holds: smiths make martial weapons, shields, medium and heavy
  armour; tailors clothing, light armour and cloaks; enchanters and gem cutters foci and accessories. T9 rewrites the 33 recipes and checks that every
  type is made by someone.
- **Old saves (decision D2).** Format 8 migration: each `Gear.category` is rewritten through `gear.legacy`; the carried content's gear section,
  recipes, and each class's `weapons`, `armour` and `shields` fields are adopted from the current content *for the gear fields only* (the rest of an
  old world's rules stay as they were saved, as `saves.py` intends); carried `proficient` and `forbidden` lists are translated by the same map. The
  `legacy` table is the only thing that has to be exact: each old category maps to the type that carries its numbers, and the parity test proves it.

## 4. Risks to balance, and how we measure them

| # | Risk | Where it shows | Plan |
|---|---|---|---|
| R1 | **Rows make mages much safer.** Every staff user is back row and melee attackers lose 15% against them | dungeon clear rates and fall rates for conjurer, enchanter, warder and priest lines; wild fights against casters | Rows behind `combat.rows.enabled`; measure with it on and off before enabling (T3) |
| R2 | **Armour weight penalties** make heavy classes slower and easier to hit | speed order in fights, falls of the Swordsman and Sentinel lines | The penalties are config numbers; measure speed order and fall rate per class at levels 5, 15 and 30 (T8) |
| R3 | **New types change class strength** (a class's best weapon is no longer "the martial weapon") | per-class damage per turn | The mapping step keeps numbers exactly; new types arrive one family at a time against a table (below) |
| R4 | **CPU adventurers' kits change** (T10) | adventurer level, deaths, guild purses over 100 days | Its own step, the G10 harness tolerances |
| R5 | **Counters and block can stall a fight** (two counter users trade blows) | rounds per fight, draws at `max_rounds` | A counter never triggers a counter; block is capped; a test pits two Bladework users against each other and expects a result in under 30 rounds |
| R6 | **Spell items hand casting to everyone** | none until a non-caster has a Spell book skill; scrolls are one-use | A scroll's power uses the reader's stats; price by tier; no shop stock in G11 |
| R7 | **Gear scans cost more** with more slots, items and actors | seconds per day at scale | The by-owner index (T1) before any more is added |
| R8 | **Every digest moves** if anything but the mapping changes | the three pinned digests (age, dungeon, LOD) | T1 to T7 change no digest and a parity test says so; T8, T9 and T10 re-pin with a stated reason each |

### 4.1 What we measure

T0 adds, without changing behaviour: a snapshot `before_g11.json` of `combatant_of_person` for every class at levels 1, 10 and 30 in its starting
kit (attack, armour, ward, speed, dodge, crit, hit points, abilities usable), the 100-day harness numbers of G10 (population, famine, treasuries,
deaths, adventurer level), the three digests, and a report of the starting-kit check on today's content.

**The family table** (`tests/balance/gear_table.py`): for each weapon type at grade E and C in iron, expected damage per turn at levels 10 and 30
against three reference foes (armour 0, 5, 12), with the stat that type scales with at a fixed value. It prints a table and checks the design
ordering the proposal gives (light martial: crits and speed; medium: balanced; heavy: raw damage and cleave; ranged: accuracy and first strike).
The pass band for a family against the medium martial baseline is plus or minus 15%, except where the family's trait is the point (cleave and
double strike get the credit of their expected extra hits).

**Tolerances for the 100-day run** are the ones G10 settled (population, famine events, treasuries, deaths), unchanged.

### 4.2 What does not move

T1 to T7 are required to change nothing: the same three digests, the same `before_g11.json` to the last digit, on CPython and PyPy. If one
moves, the task is wrong, not the baseline.

## 5. Build order

| Task | What | Tests | Moves digests |
|---|---|---|---|
| **T0 Baseline and instruments** | `before_g11.json`; the family table tool; the starting-kit check run as a report on today's content (it names the Sentinel); the 100-day numbers | A harness smoke test; the JSON is stable for a fixed seed | No |
| **T1 Gear index** | `gear_by_owner` derived index (never saved) behind `worn`, `worn_items`, `stash_items`, `stow_all`, `drop_all`; `by-slot` lookup; the same lists in the same order | Parity: for every person on a day-5 world the old scan and the index agree; an equip, a drop and a loot pickup keep the index true; speed check | No |
| **T2 Delivery and source** | `delivery` and `source` on every strike (blow, skill, spell) and on abilities; monster abilities get a `delivery` field (default melee) | Every ability and spell has a delivery; the basic blow's delivery follows the weapon type; nothing reads them yet, so every result is identical | No |
| **T3 Rows** | `row` on `Combatant` from the weapon; `Room.row`; the hit modifier in `strike` and `strike_estimate`; the tape's lineup carries rows; `combat.rows.enabled` (off) | With rows off, results identical. With rows on: a melee blow at a back-row defender with a living front row has a lower hit chance, the front fallen raises it, ranged and spells ignore rows, a back-row melee attacker pays nothing | No (switch off) |
| **T4 Counters, block, lifesteal on skills, Reach flag** | The engine of 3.8 and 3.9 with stub abilities in tests; no content uses them | A counter fires on a dodged and on a landed melee blow, not on a spell or a ranged blow, never chains, needs the holder standing, draws no dice when none exists; block stops a physical blow at the set chance and spells are not blocked; an ability's lifesteal heals the share; two counter users finish in under 30 rounds | No |
| **T5 Types on the old categories** | `content/gear.yaml` with families, weights, hands and `legacy`; the 19 categories carry `family`, `weight`, `hands`, `delivery`; classes accept family ids in `proficient`; validation | Every old category has a family; every proficient id resolves; combatant snapshots equal `before_g11.json` | No |
| **T6 `requires_weapon`** | The tag, `weapon_default` on classes, the check in `combatant_of_person` and the menu, the greying and reason, the text generator and its test (the write pass waits for the commit of `skills.yaml`) | The tag matches by family and by exact type, `unarmed`, `melee`, `ranged`; defaults inherit only on physical damage skills; every tag is satisfiable by its class; `gear: shield` still works; the skill book greys with the reason | No (until content tags it) |
| **T7 Hands and weights** | Two-handed and off-hand rules in `equip_piece` and the equipment window; the weight table with penalties at zero | A two-hander blocks the left hand and says why; putting one on stows the shield; with every penalty zero, results identical | No |
| **T8 Traits and weight numbers** | The new gear keys (`hit`, `speed`, armour pierce, first strike, double strike, cleave, ignore guard, ignore block, disarm) and the data-only traits on the types; the weight penalties set from R2 | Each trait has a unit test against a stub fight; the family table within its band; speed order and fall rate per class within tolerance | **Yes**; re-pin with reasons |
| **T9 Content: the types, class lines, recipes** | The ~70 types and their names; the proficiency fields for the 75 classes from the proposal's table; the 33 recipes; the market and ground stock by family | Every class has a weapon and can fill every slot; every type is made by someone; every recipe's category resolves; the family table | **Yes**; re-pin |
| **T10 Kits** | `starting_kit` by the rule in 3.3; CPU adventurers start in their class's kit; the Sentinel gets a shield | The starting-kit check (3.11) on every class; the CPU kit test; the 100-day tolerances | **Yes**; re-pin |
| **T11 Spell book** | The Spell book command and view split; spell book items and scrolls; the casting condition; chest and boss drops; market sale by tier | Reading adds the spell for any class; a non-caster cannot cast without the skill; the scroll casts once at no mana and teaches nothing; reclass keeps the book; the CPU's spell choice is unchanged | No for CPUs; the dungeon digest only if drops are on |
| **T14 The page** | done, the shop card included (see the T16 to T18 row in the build log); looked at in headless Chrome (a live studio, a conjurer and a swordsman): the fight screen at 1280 and 1024 (at 1024 the command window with a Spell book column falls to two columns, found by looking and fixed), the equipment window, skills, pack and create card at 1280 | **Fight screen** (`screen_combat.js`, `player.css`): the command window has a **Spell book** column (every ability the engine flags `spell`; Abilities lists skills only; a spell the caster cannot cast is greyed with its reason: locked views now carry `spell` too), the **Items** column lists each scroll carried ("Scroll of X", `x N`, no mana, its estimate and a tooltip, `kind: scroll` answer, target pick like an ability) beside the potion; the fight log reads "Scroll of X"; each side draws **two rows** when anyone stands in the back (`lineup` fighter `row`): a Front row label and a Back row label, the front first, a back-row fighter's aria label says so, and the VS screen shows it. **Equipment window** (`screen_equip.js`, `equipment.piece`): family, "Two-handed", armour weight (through the family name), the type's trait line, the proficiency note on a worn piece, an option's `blocked` reason on the Equip button and the "both hands are needed" note from `also_takes_off`. **Skills** (`skilltree`, `skills.weapon_line/unmet_line`, `screen_skills.js`): every node carries `needs` ("Needs a medium weapon.") and a learned skill the hands cannot use now is greyed and says so; the skill book shows the line. **Create screen** (`creation.starting_cards`, `screen_start.js`): each class's kit as pieces with family, two-handed and trait, "Trained in" and one line for what untrained counts (70 and 50 percent, from config), and a Needs line on a starting skill that asks for a weapon. **Class card** (`progression.preview`, `screen_class.js`): "Trained in" and, when worn pieces are put away, "Your hands will be empty ... put one on before you fight" (the item 3.7 left open in section 7). **Pack** (`pack.py`, `screen_pack.js`): a spell book row has Read and Sell, a scroll has Sell and no refusal (its blurb says it is cast in a fight). Tests: `tests/test_g11_page.py` (8: the data each screen is given and the wiring in the page's files; the suite has no browser). **Not done:** the shop (waits on D12 to D17); phone widths (desktop only, by instruction); the equipment window, skills, pack and create card at 1024, and any high-contrast setting, were not looked at; the VS screen's back-row tag was not seen on screen (a one-line change, read only) |
| **T15 Rows on and the final pass** | done (the final pass is in the T16 to T18 row of the build log) | `combat.rows.enabled` is `true` in `content/config.yaml`. **R1 measured fight by fight** (`tests/balance/g11_rows.py`, output kept in `tests/balance/after_g11_rows_fights.txt`: the same fights, 200 seeds, rows off then on; a party of four against three melee foes of its own level): a back-row caster lives much more often with a front row to shield it (mixed party at level 10: conjurer standing at the end 0% to 8%, warder 46% to 60%, party win 51% to 62%; at level 30 warder 22% to 31%, party win 24% to 31%; a ranged party with a conjurer, conjurer standing 38% to 55%); a party of melee fighters is unchanged to the digit (74% and 85%, as there is no back row); **a party of casters only is not helped and at level 30 is hurt (party win 51% to 24%, warder and priest standing 51% to 24%)**: with no front row standing, a melee foe gains the +15 points `front_fallen_bonus`, so a staff-only party is easier to hit than with rows off. That is the rule as designed (3.5) and Daryl accepted a soft row; it means an all-caster party should bring one fighter. **100 days, 3 seeds, rows on versus the checkpoint 3 runs: every recorded number is identical on every day (0 of 100 days differ on each of demo, alpha and beta)** (population at day 100 583, 566, 601; famine events 56, 56, 60; realm score +59 on all three). The reason, measured with a probe on seed demo (every real `fight()` run through the world for 100 days, played both ways from the same random stream): the computer world holds only 24 real fights in 100 days, 9 with a back-row fighter, and not one has a different winner or a different list of the fallen with rows on. Computer parties and wild fights mostly resolve elsewhere (`resolve_wild`), so rows reach the world through the player's own fights. **Digests: none moved** (age `0617357cc387c1af`, scripted dungeon `09013b59979f0d81`, LOD `10a0d249b65f1cbb`, wild `718c0aad65f30dd0`: the suite's determinism tests pass with rows on on PyPy; the scripted hero is a swordsman and never stands in the back). The family table and the class snapshot are unchanged (`after_g11_table.txt` identical, `after_g11_classes.json` 225 of 225 rows equal): neither fights through rows. **Tests:** `tests/test_rows.py` now says rows are on in the content and compares a copy with them off (two tests changed); the full suite (RUN_SLOW=1) passes except the two that already failed at b8ac5ec (`test_adventuring`, `test_subsidy`). **Not measured:** the dungeon clear rate for caster lines through the dungeon generator (the fight-level table above is the stand-in; no computer party with casters ran enough dungeons in 100 days to tell); the final family table, snapshot and bar are redone after the shop, as agreed |
| **T12 Ice** | **Done before T0** (D7 revised): `frost` renamed to `ice` in content, code, tests and docs, and the format 8 migration rewrites it in old saves | Content, tests and the migration test pass; both digests re-pinned (CPython and PyPy agree) | Yes: re-pinned |
| **T13 Saves, format 8** | The migration of 3.12 | An old save loads, every item resolves to a type, every class has the new fields, a fight gives the same numbers as before the migration, the old and new fingerprints are told apart | No |
| **T14 The page** | The create screen's kit card, the equipment window (family, weight, hands, proficiency note), the combat screen's two rows per side and the Spell book column, the skill book's gear line and greying, the pack's books and scrolls | Page tests like `test_placemap_page`; a look at each at 1280 and 1024 | No |
| **T15 Balance and the final bar** | The family table, the per-class snapshot, rows on versus off, and a 100-day run on 3 seeds; the results go into this document and the GAME_PLAN row | The tolerances of 4.1 | Final re-pin |

What can run at once: T1 and T2 together, and T12 any time. T3 and T4 can go in parallel after T2. T5 to T7 are the structure; T8 to T10 are
the measured steps and go in order. T11 needs T2 only. T13 can be done as soon as T5 and T9 exist, and must be done before Daryl's dev saves are
used again.

The two content tasks (T9 and T10) edit `content/classes.yaml` and `content/skills.yaml`, which have Daryl's uncommitted edits. I will not start
those until he has committed or told me to work on a copy.

## 6. Decisions for Daryl

| # | Question | Recommendation |
|---|---|---|
| D1 | The proposal lists about 130 items. How many types does the engine need? | About 70: weapons as real types (about 35), armour as 7 slots x 4 weights with the proposal's names as cosmetic `names`, accessories as 5 types with names. A name earns its own type later if it earns a trait. The names and the proficiency table are kept in full |
| D2 | What happens to old saves? | A format 8 migration that rewrites gear categories and the gear fields of the carried content and classes through the `legacy` table, as 3.12 says. The alternative (old saves keep the old categories and a warning) doubles the gear tests for as long as it lasts. These are your own dev saves, so I would take the migration once and drop the old path |
| D3 | Are rows soft (a penalty) or hard (the front row must fall first)? | Soft, as IDEAS plan 1 approved: melee against a back-row defender loses 15 points of hit chance while the front row stands, and gains 15 once it has fallen. Ranged and spells ignore rows; no row capacity; no choice of row |
| D4 | What does Reach mean under soft rows? CLASS_TREES says "polearm skills can hit the front row from the back row" and "Dragon's Reach: Reach also lets you hit the back row". Under D3 nobody is stopped from hitting anyone, so the first reading has nothing to do | Reach means *ignores the back-row penalty*, so a pikeman hits a mage at full accuracy. I would reword the two CLASS_TREES lines to say that, and drop "also lets you hit the back row" (it says the same thing). If you meant hard rows (a back-row melee fighter cannot attack, only a Reach fighter can), D3 changes and so does the pikeman's whole tree, so please say now |
| D5 | How does `requires_weapon` choose between a family and an exact weapon, and how does the "Needs" line get written? | One list of ids that may be families or types. Physical damage skills inherit their class's `weapon_default`; spells, heals, buffs and passives inherit nothing and are gated by the Spell book skill alone. A generator writes the "Needs ..." line from the tag and a test keeps them in step; because it edits `skills.yaml` it runs after your edits there are committed |
| D6 | Spell book rules: who can read a book, who can cast, what a scroll does | Anyone can read a book and gets the spell. Casting any spell needs an active Spell book skill and the level for its tier. A scroll casts one spell once, at no mana, with the reader's own stats, and teaches nothing. No preparing and no spell cap, as today. Books and scrolls drop from chests and bosses in G11; shops and quests later |
| D7 | Frost to ice: rename the key or the words? | **Decided by Daryl: rename everything** (the element key, content ids and text, code, tests and docs), with a save migration from frost to ice and the digests re-pinned. My first recommendation (keep the key, change the display word) was not taken |
| D8 | Counter rules | A counter strikes back at once with the holder's basic blow x its amount, after a *melee* blow that was dodged or landed on a holder who is still standing; never off a spell or a ranged blow, never off another counter; it does not roll to hit and cannot be dodged; it crits only where the skill says so. Parameters (`on`, `uses`, `crit`) cover Riposte, Riposte Stance, Riposte Master, Riposte Perfected, Counter Stance, Bladework and the pike and parrying dagger |
| D9 | Which CLASS_TREES engine needs go in G11? | **G11:** Block (it is the shield), Reach (it is rows), lifesteal on skills (engine only, ten lines, no content). **G14:** scoped buffs (G11 supplies the `source` and `delivery` they read) and the stacks counter (it should be designed with its first tree). Resurrection is not gear and stays out |
| D10 | The kit rule | A class starts in the first weapon of its `weapons` list, the heaviest armour it may wear up to light, and whatever its level 1 to 3 skills need (the Sentinel's shield). CPU adventurers get the same kit by class instead of a martial weapon and light armour each. The starting-kit check is a permanent test over every class |
| D11 | Armour weight numbers (armour scale, dodge, speed) | Start from clothing 0.5 / light 0.7 / medium 0.85 / heavy 1.0 armour and dodge 0, 0, -3%, -7%, speed 0, 0, -0.5, -1.5; set them at T8 from the measured fall rates and speed order, not from this table |

## 7. What I did not verify

- I did not build or run any of this. The behaviours in 3.5, 3.8 and 3.9 are designed from reading `combat.py` and CLASS_TREES; the first real
  check is T3 and T4's tests.
- The frost rename is mechanical and word-based; I read the result of the CLASS_TREES and content changes only by tests and by grep for leftover "frost", not line by line.
- I looked at how dungeon monsters (`Room`) and wild creatures (`combatant_of_person`) are made. I did not read every wild line's skills, so the
  "back row when every active skill is ranged or a spell" default for monster stages is a rule I think is right, not one I tested.
- I did not measure how often melee fights against casters happen today, so I cannot say how large R1 is. T3 measures it with rows off and on.
- The proposal's class-line table and CLASS_TREES disagree in places (CLASS_TREES adds an Archer, a Ranger, a Martial Artist and a Vanguard; the
  proposal does not know them). The proficiency table in T9 is the proposal's, extended for those classes when their trees are built (G14);
  until then they need nothing in G11 except that a ranged family exists for the Archer.
- A reclass stows the worn gear today (`progression.preview` says how many pieces); I did not check what the page does about the empty hands. After
  G11 an empty main hand greys a weapon skill, so this probably needs a line on the reclass card. It is a T14 item.
- I did not check how many dev saves exist or whether any must survive (`saves/` is not mine to touch); D2 assumes only yours.
- I read Daryl's uncommitted `content/` files and edited none of them.

## 8. Approvals (Daryl, 2026-12-19)

- **D3 and D4: soft rows.** Reach means "ignores the back-row penalty". The Reach lines in `docs/CLASS_TREES.md` (the Pikeman table row, the engine-needs
  bullet, the Pikeman tree intro) are reworded to say that. **Dragon's Reach**, whose old effect was "Reach also lets you hit the back row", now says
  "effect to be redefined; Reach alone now covers the back row": it needs a new effect from Daryl.
- **D7 changed:** frost is renamed to ice everywhere, not just on screen; old saves map frost to ice in the migration; digests re-pinned.
- All other decisions (D1, D2, D5, D6, D8 to D11) stand as recommended.
- Daryl committed his own work (`3c10093`), so `content/`, `content_staging/`, `designer.py`, `codex.py` and the docs are open to edit.
- **Checkpoint 3 (committed as 2ebcb56), Daryl's calls:** the calmer world (realm score +59, the brood idle) is accepted for now, the monster steps will strengthen the brood; a crafter with high stats and a dagger is accepted (no proper armour, no real damage skills); the Spellblade kit stays (it is advanced, reached by reclassing, and the player buys the sword); **Dragon's Reach** is "+15% hit against back-row foes", built as a passive with the Dragoon in G14, not now.
- **New scope at the end of G11:** the smithy sells and commissions equipment (section 10, T16 to T18). Order: T11, the smithy steps, T14 (with the shop on the page), T15 (rows on).
- **Rows are on (committed as 49ca794).** Daryl keeps the all-caster penalty as designed ("it should be more difficult to run a party with no front line").
- **Smithy trade (2026-12-20, Daryl):** D12 to D17 approved as recommended (section 10.3). Two additions, built with T16 to T18: **the market is the central place for gear** (smiths and workshops send part of what they make to the region's market; it sells there at the smith's price plus 10%, the extra 10% going to the region's treasury as tax; the smithy keeps its own stock too; D13's floor counts both together), and **crafters start the world with material** to make the basic tier at once (a stopgap: proper gathering comes with the labour classes, G18). Section 10.4.
- Nothing is committed by the builder; the coordinator commits.

## 9. Build log

| Step | State | What happened |
|---|---|---|
| **Ice rename (T12, done first)** | done | `frost` renamed to `ice` across 38 tracked files (content, content_staging, src, tests, docs). `saves.FORMAT_VERSION` is 8; `MIGRATIONS[7]` rewrites strings and dict keys in the world and its content through `saves.rewrite_strings`; `tests/test_save_ice.py` (3 tests). **Digests re-pinned**: age (PyPy) `54e902e6e753df13` to `9b5e13e10d67fc9b`, LOD `117cac3f89f36b0f` to `69d858bc68678d27` (ids and age text lines sort differently; CPython and PyPy agree); the dungeon digest `094059dddea5fc7b` did not move |
| **T0 Baseline** | done | `src/worldgod/kitcheck.py` (the starting-kit check, 3.11) and `tests/balance/g11_baseline.py` (`snapshot`, `table`, `kit`). Outputs kept: `tests/balance/before_g11_classes.json` (75 classes x levels 1, 10, 30 in the starting kit: 225 rows), `before_g11_table.txt` (damage per turn by category against armour 0, 5, 12), `before_g11_100_demo.json`, `_alpha.json`, `_beta.json` (100 in-game days, taken on a copy of the tree after the ice rename and before any G11 code). The kit check today fails for only one class: the Sentinel (`sentinels_bash` and `sentinels_stance` need a shield the starting kit does not give), which T10 fixes |
| **T1 Gear index** | done | `gear.by_owner(world)` (one index of owner to items, rebuilt when the gear list or any item's owner changes: `Gear.__setattr__` bumps `model.GEAR_EPOCH`); `worn`, `worn_items`, `stash_items`, `drop_all` and the per-person scans in `agents`, `battle`, `journal`, `playerchar`, `report` use it. `World.gear_index` is derived and never saved. `tests/test_gear_index.py` (4 tests: agreement with a full scan across two days of cycles and every way an owner changes, a clone, never saved). No digest moved |
| **T2 Delivery and source** | done | `combat.category_delivery`, `blow_delivery_of`, `ability_delivery`, `ability_source`; `Combatant.blow_delivery`; `strike()` records `delivery` and `source`; `staff` and `orb` are `delivery: ranged` in `config.yaml`; validation of both fields. `tests/test_delivery.py` (5 tests). No digest moved; the class snapshot is identical (0 of 225 differ) |
| **T3 Rows** | done, switched off | `combat.rows` in `config.yaml` (`enabled: false`, `back_penalty: 0.15`, `front_fallen_bonus: 0.15`); `Combatant.row`, `row_of` (back with a ranged main hand, or an empty main hand and a focus in the other), `Room.row` (default front), `row_mod`, `_hit_chance(..., mod)` and `strike_estimate(..., mod)`; every estimate shown to the player counts the rows; the tape lineup carries `row: back` only when it is back. `tests/test_rows.py` (10 tests: off changes nothing; on, melee at the back row loses 15 points while the front stands and gains 15 once it has fallen; ranged, spells, Reach and a back-row attacker pay nothing). No digest moved |
| **T4 Counters, block, lifesteal, Reach flag** | done, no content uses them | `counter` status with `on`, `uses`, `crit` (`_apply_status(..., **params)`); passive counters from gear keys `counter_hit` and `counter_dodge` (once a round); `strike()` fires a counter after a dodged or landed melee blow (not a spell or a ranged one, not off a counter, holder standing, no roll to hit, no dodge); `Combatant.block` (gear key `block`; physical non-spell blows only, drawn only when block is above 0); ability `lifesteal`; `Combatant.reach` (passive effect `reach`) and ability `reach: true`; the tape gets result `block` and `counter` (`countered`, `countered_by`). `tests/test_counters.py` (16 tests, including two counter users finishing in under 30 rounds). No digest moved |
| **Cache hygiene (after checkpoint 1)** | done | `gear_index`, `place_index` and `site_index` are `field(repr=False, compare=False)` on `World`: they are caches, so building one on a read must not show in `repr(world)` (test_placemap compares it before and after a read). Root cause of the two test_placemap failures: `gear_index` carried the process-wide `GEAR_EPOCH` and showed in the repr. `tests/test_gear_index.py` has a test for all three |
| **T5 Types on the old categories** | done | New `content/gear.yaml` (optional file, loaded as `content.gear`): `families` (15, each with a `kind` and a `needs` phrase), `weights` (clothing, light, medium, heavy; dodge and speed 0.0), `slot_shares`, and `legacy` (each old category to the type carrying its numbers; today each maps to itself). The 19 categories in `config.yaml` carry `family` (martial_weapon is medium_martial, light_weapon light_martial, orb focus, robe clothing, heavy_armour heavy, light_armour light, helmet/gauntlets/greaves heavy, belt/boots/cloak light, the trinkets accessory), and `hands` on the weapons, foci and shield. `gear.covers(content, ids, category)`: a class's `proficient` and `forbidden` may name a family or a category (used by `proficiency`, `forbidden`, `creation.starting_kit`, the creation options, `kitcheck`). Validation (`gear.vocabulary_problems`): every category has a family of its kind, weights and hands are valid, `legacy` maps exactly the categories, every id in a class's `proficient` or `forbidden` is a category or a family. Family ids are chosen not to collide with category ids (armour families are `clothing`, `light`, `medium`, `heavy`), so a class that lists `heavy_armour` still means that category only. **Decision: no category is two-handed yet.** The staff stays `hands: 1` because today's conjurers carry a staff and an orb together; the staff becomes two-handed at T9 with the types. `tests/test_gear_vocabulary.py` (11 tests). The class snapshot is identical (0 of 225 differ); no digest moved |
| **T6 `requires_weapon`** | done, nothing tagged yet | `skills.required_weapons(content, sid)` (a skill's own `requires_weapon`, else its class's `weapon_default` for a physical damage skill only; `[]` opts out), `gear.weapon_matches` and `weapon_met` (a family or an exact type in the main hand, `unarmed`, `melee`, `ranged`), `gear.needs_line` ("Needs a ranged weapon." from the family or category `needs`), `skills.usable_now` (the old `gear:` condition and the weapon tag together; used by `combatant_of_person`, passives and `skill_actions`). A skill whose gear is right but whose weapon is not goes in `Combatant.locked` (id to the "Needs ..." line) and `ability_views` lists it unusable with that reason, so the combat menu can grey it; the CPU never picks it. Content checks: tags and `weapon_default` name real families, types or the three words; a tagged skill must be usable by some weapon its class is proficient in (or bare hands). `tests/test_requires_weapon.py` (9 tests, tagging stub skills in a copy of the content). **Not done and why:** no content tags a skill, so the generated lines are not written into `skills.yaml` yet (the test that checks line against tag holds vacuously); T9 writes the tags and the lines together. The skill book's greying is page work (T14) |
| **T7 Hands and weights** | done, penalties zero | `gear.hands_of`, `worn_two_hander`, `hands_blocked` ("Your hands are full with the X. Take it off first."): the `equip_piece` action refuses a left-hand piece beside a two-hander with those words, putting a two-hander on puts the left-hand piece away (`put_away_too`), a computer's own taking up of gear keeps the rule, `creation._equip` refuses a two-hander with a left-hand piece, and a two-handed category must be a right-hand one. The equipment window's pieces carry `family`, `weight`, `hands`; its options carry `blocked` and `also_takes_off`, and a blocked option has no step. `gear.weight_penalty` charges each worn armour piece its weight's dodge and speed times its slot's share (`gear.yaml slot_shares`), whether or not the wearer is proficient; `combat.speed_of` and `combatant_of_person` apply it. All weight numbers are 0.0 until T8. `tests/test_hands_weights.py` (9 tests, with the staff made two-handed in a copy). No digest moved |
| **T8 Traits and the engine for the weapon numbers** | done | `gear.TRAIT_KEYS` and `gear.trait_totals` (the keys `hit`, `speed`, `armour_pierce`, `first_strike`, `double_strike`, `cleave`, `ignore_guard`, `ignore_block`, `disarm_on_hit`, `offhand_share`, summed over the worn items' type `effect` and enchantment, apart from `gear_effect` so the old keys sum as before). `combat.py`: `Combatant` fields for each; `_hit_chance` adds `hit_bonus`; `_after_defence(..., pierce)` takes a share off physical armour; `_rank` puts a first striker ahead in round 1 only (`opening`); `taunted` and `take_hit` skip the guard and the taunt for `ignore_guard`; the block roll is skipped for `ignore_block`; `strike()` returns whether it landed and `disarm_on_hit` weakens the target for a turn; the basic blow (`blow()`) is two strikes at `double_strike` of the attack each, or a second foe struck at `cleave` of it; an off-hand weapon adds `offhand_share` of its value to the attack. A fighter with none of the traits draws exactly what it drew. `tests/test_gear_traits.py` (10 tests). **Data-only traits (no engine yet):** War Pick (armour-piercing against heavy armour), Javelins (a heavy opening throw), Tome (+mana) and Censer (+healing to allies) carry a `trait` line and no effect |
| **T9 Content: types, class lines, recipes, Needs lines** | done | **Decision (deviation from 3.12): the 19 original categories stay as types with their own ids** (`martial_weapon`, `light_armour`, `robe`, `staff`, ...), so a save, a test or a recipe that names one keeps working and `legacy` maps each to itself. The other 64 types are in `content/gear.yaml` `types:` and `gear.merge_types` adds them to `config.gear.categories` (and `weapon_stats`, `weapon_damage`, `ability_types`) when the content loads, so the engine sees one list (`gear["core"]` remembers the original 19; a type that reuses a core id is a content error). Types: light martial 7 (dagger, rapier, short sword, knuckles, claws, whip, war fan; scale 0.8), medium martial 7 (longsword, sabre, hand axe, mace, flail, spear, war pick; 1.0), heavy martial 4 (1.2 to 1.3, two-handed), polearms 3 (1.2, two-handed), ranged 7 (shortbow, longbow, crossbow, sling, throwing knives, javelins, blowgun), off-hand 4, shields light/medium/heavy (0.6/0.8/1.0, block 5/10/15%), foci 10 (wand, ritual knife, quarterstaff, greatstaff, crook, tome, holy symbol, censer, crystal, lantern), and 19 new armour cells (seven slots by four weights is 28; the nine that were categories keep their ids). The **staff is now two-handed** (`hands: 2`, so a staff and an orb no longer go together: a wand or a rod takes one hand and leaves the other for an orb). **Weights set:** clothing and light 0, medium dodge -0.03 and speed -0.5, heavy dodge -0.07 and speed -1.5 (a full set pays the whole figure; one piece its slot's share). **Classes:** `proficient` and `forbidden` are replaced for every class but the monster ones (monster_queen and the brood classes keep the old path) by `weapons` (families or types, the first being the kit weapon), `armour` (the heaviest weight), `shields` (weights) and `weapon_default` (the families its physical skills need); nothing is forbidden to such a class (unskilled weapon 70%, unskilled armour 50%, as before) and a lighter weight is always covered by a heavier training. The table is the proposal's. **Recipes:** the weapon, light-weapon, shield, staff and orb recipes now make a family (`medium_martial`, `light_martial`, `shield`, `staff`, `focus`) and each forge picks one of its types by an id-seeded draw that takes nothing from the shared stream (a type with `names` of its own uses them); new recipes: heavy weapon, polearm, ranged weapon, off-hand weapon, medium armour, heavy armour, clothing, light gear, wand (the 33 old ones stand, and still make the original ids). **Needs lines:** `skills.yaml` has the generated "Needs a medium weapon." line in 31 physical class skills (written once by a script from `gear.needs_line`; `test_every_tagged_skill_says_what_it_needs_in_its_description` now holds for real and keeps line and tag from drifting). **Kits (3.3):** `creation.starting_kit` for a class with `weapons` is its first weapon's kit type, light armour (or a robe for clothing-only classes), a light shield where its first skills need one, a focus where a focus skill does; `kitcheck.report` is empty, so the Sentinel starts with a shield. **Tuning against the family table (4.1):** knuckles strike twice at 60% each (the proposal's 55% put them at -50% against armour 5), greatsword 1.2. **Old saves:** `saves.FORMAT_VERSION` is 9; `MIGRATIONS[8]` gives the carried content `gear.yaml` from the current content and adds the types to its gear categories (its classes keep their own proficiency lists and its categories their own numbers, so an old save fights as before), without which a recipe for a family could not be made in an old world. Player-facing lists (`creation.class_info`, the class cards, the codex's "Proficient with") read `gear.trained_lines`. Tests: `tests/test_gear_types.py` (10), plus the rewritten `test_gear_vocabulary.py`, `test_starting_kit.py`, `test_menu_equipment.py`, `test_recipes_and_accessories.py`, `test_requires_weapon.py`, `test_hands_weights.py`. A latent bug found on the way: `loot.line` raised a KeyError for a chest opened by an empty party (fixed, tested) |
| **T10 CPU kits** | done | `recruitment.adventurer_kit`: a new adventurer carries `creation.starting_kit` for their class when the class lists `weapons` (a mage a wand and a robe, a duelist a rapier), else the plain `config adventurers.gear`. World members' own gear lines in `world.yaml` stand. |
| **Digests (T8 to T10)** | re-pinned | age (PyPy and CPython) `9b5e13e10d67fc9b` to `0617357cc387c1af`; scripted dungeon `094059dddea5fc7b` to `21eb5e3595c03720`; LOD `69d858bc68678d27` to `10a0d249b65f1cbb`. CPython 3.13 and PyPy 3.12 agree on all three. The reason is stated in each file: new kinds of gear, class lines and kits change what people make, carry and wear and how they fight |
| **Balance after T10 (checkpoint 3)** | measured | **Family table** (`after_g11_table.txt`; against medium martial, the mean of the damage per turn against armour 0 and 5, grades E and C, levels 10 and 30): light martial -1% (worst -8%), medium +1%, polearm +5%, heavy martial +7% (worst +11%), ranged 0% (worst -15%, the sling and blowgun, whose on-hit effects the table does not count); casters' foci equal the staff. Armour-piercing weapons (mace, crossbow) gain at armour 12 by design, and knuckles lose there. **Class snapshot** (`after_g11_classes.json`; 159 of 225 rows differ from `before_g11_classes.json` because kits and proficiencies changed by design): armour moved in 21 classes (63 rows): the priest, villager, blacksmith and other classes that were forbidden light armour and wore it at half value are now trained in it (0.30 to 0.60), and the shield classes (sentinel, shieldwall, bastion, ward knight) start with a light shield (0.30 to 1.36, and 1.62 for the ward knight); attack rose most for the finesse classes that were holding a Strength weapon (a tailor, a bard, a master tailor: dagger and rapier scale with Dexterity): a level 30 tailor goes from 12.9 to 23.9 and a master tailor from 13.0 to 40.1, as high as a duelist's 39.2, because both grade Dexterity A or near it; the spellblade's level 30 attack is 25 to 37 with a wand. **100 days, 3 seeds** (before to after: population at day 100 551 to 583 demo, 579 to 566 alpha, 562 to 601 beta; famine events 60 to 56, 56 to 56, 69 to 60; deaths per day 7.79 to 7.77, 9.02 to 9.06, 9.13 to 8.45; coin burned per day 199 to 195, 199 to 196, 199 to 196; coin minted 20400 to 20381, 20381 to 20400, 20446 to 20419; the action mix moves at most 1.3 points and the baseline's ten most used actions are all still used): every G10 tolerance holds except `seconds per warm day`, where the machine is slower than when the baseline was taken (a three-day A/B of the checkpoint 2 tree and this one, run together on PyPy, gives 14.4 and 13.7 seconds per warm day: no slowdown from the change). **A regime change the tolerances do not see:** the realm score, which sat near -55 (demo and alpha; beta was already near +40 to +50) is +59 from day 5 on all three seeds, the brood's treasury stays near 400 instead of being spent to nothing by day 20 (no `nest` action), `patrol` is five times as common and `mine_ore` is not chosen once (the region's coal reaches its cap of 150 as fewer people craft with it). It is not one change: with the checkpoint 2 content and this code the world stays near -53, but either the new class lines alone or the new recipes alone (each with everything else as it was) tip it, and so does every smaller part tried (without the new armour recipes, without all new recipes, with the weights at zero); I read it as the two states the baseline already had, and the change as making the quieter one more likely, not as an error in one rule. Decision for Daryl or the coordinator: accept it, or tune (for example let a peasant class not count a weapon as part of "equipped", or slow the cheap armour recipes) and re-run |
| **T11 Spell book** | done (engine; the page is T14) | `spellbooks.py` (pack keys `book_<spell>` and `scroll_<spell>`; label, tier price, sale price, read, give, spend). **Casting needs the Spell book skill** (`spells.has_spell_book`: any skill with `spell_picks`): `castable` is empty without it and `spells.uncastable` says why ("Needs the Spell book skill." or "Needs level N."), which `combatant_of_person` puts in `Combatant.locked` so the screen can grey the spell; `ability_views` marks a spell `spell: true` for the Spell book column. A level 1 spellblade has no skill yet (it comes at level 20), so it casts nothing until then; every existing caster has the skill. **Books:** a book of a spell the reader does not know is readable by any class, with no skill, from the pack (`read_lore` action, `lore.carried/read_refusal/read/pack_view`); it is used up and the spell joins `known_spells`; a book of a known spell is refused. **Scrolls:** `Combatant.scrolls`, the seat's turn view lists them (`scrolls`, each an ability view with `qty` and `scroll: true`, mana 0) and a `("scroll", spell, target)` answer (`seat.act`, validated in `session`) casts it free, once, with no skill and no knowledge, and teaches nothing; `Result.scrolls_used` is applied after the fight by `spellbooks.spend` in `battle`, `expedition` and `encounters`. **Market:** `counter.sellable` takes books and scrolls; sold whole, at `spells.sell_share` (0.5) of the tier price (`book_price` 40/160/640, `scroll_price` 10/40/160), the region's treasury pays, no stock moves; the pack lists them under readables with their sale value. **Drops:** `chests.spell_chests` (its own seeded stream `{seed}:spellchests:{dungeon}`, so no gold or gear chest moves): a dungeon has one spell chest by `dungeons.chests.spells.chance` (0.2), the boss's room another by `boss_chance` (0.35); the spell is of the tier its rank gives (`tier_by_rank`: F/E/D basic, C/B advanced, A epic), a scroll with `scroll_share` 0.6 else a book; they cost the dungeon nothing (value 0). `loot.resolve` rolls for it as for gear: a player's character Needs a book that teaches something, Greeds a scroll or a book they know; **a computer member always passes** (it neither reads nor casts), so a party with no player leaves the chest where it lies for the next player's party. `loot.award` puts it in the winner's pack. Shops and quests that hand them out are later, as designed. Tests: `tests/test_spellbooks.py` (13), a scroll cast in a run (`test_dungeon_choices`) and a scroll answer checked by the session (`test_seated_answers`); two tests adjusted (a spellblade needs the skill; a chest check ignores spell chests). **Digest re-pinned:** the scripted dungeon `21eb5e3595c03720` to `09013b59979f0d81` (CPython 3.13 and PyPy 3.12 agree; the run still clears and enters at beat 792; the age and wild digests did not move): dungeons now hold spell chests, so the loot lines and what computer parties do with them move. **Full suite (RUN_SLOW=1):** every test passes except the two that already failed at b8ac5ec (`test_adventuring` and `test_subsidy`, the full-age ledger tests). **Not done:** the combat screen's Spell book column, the Items-group scroll rows, the greying and the pack's book rows are page work (T14); no 100-day balance run for T11 alone (a computer party never reads or casts from either, so only the chest leftovers and the market's purchases are new to the world; T15 measures the whole) |
| **T16 to T18 and the two additions (smithy trade)** | done | `src/worldgod/shop.py` (all of it), `Gear.maker` and `Gear.listed`, `config.yaml shop`, six actions (`buy_gear`, `buy_gear_workshop`, `buy_gear_market`, `commission_gear`, `commission_gear_workshop`, `finish_commission`), `saves.FORMAT_VERSION` 10 with `MIGRATIONS[9]` (the carried content gets the shop's numbers and actions). **Stock:** `gear.forge` records the maker and lists the piece at a counter by a draw from its own id (`shop.market.share` 0.4 goes to the market, the rest to the maker's own counter: the smithy for a blacksmith, the workshop for a tailor or artificer); it lies on the ground as before, so a computer takes up what it needs whether it is listed or not. A piece costs `gear.value` times `shop.stock_markup` (1.25); at the smithy and the workshop the coin goes to the counter's keeper (D12), at the market the smith's price goes to the piece's maker (to the treasury if the maker is gone) and the extra 10% (`shop.market.markup`) to the region's treasury as tax. **Floor (D13, T18):** a piece is not sold if fewer than `shop.keep_for_cpus` (2) unclaimed pieces of its kind (weapon, armour, focus, trinket) would be left in the region, counting what is listed at all three counters together; a sale frees room under `ground_gear_below` so the makers make more. **Basic (D14):** thirteen types in `shop.basic` (dagger, longsword, greatsword, halberd, shortbow, parrying dagger, medium shield, light armour, medium and heavy torso armour, robe, wand, staff), each following a recipe for its maker, material, inputs and the smith level it needs; made when bought at grade E from the region's stock, price `gear.value` times `shop.basic_markup` (1.0), only at the smithy and workshop. The orb is not in the list: its only recipe is mythril. **Commission (D14 to D17):** the player picks a type and one of the materials a recipe of the counter's makers gives it; the piece is made at once as theirs, in the keeper's custody, not ready, job `make`; after `shop.commission_turnaround` (30 beats) `work.crafter_intents` has the keeper take the `finish_commission` action (grade rolled as `forge` rolls it, inputs taken from the region, the owner pays `gear.value` times `shop.commission_markup` (1.5) to the keeper, the piece waits to be collected through `collect_gear`); if the purse or the material has gone, or the keeper dies, or the owner dies, the order lapses and costs nothing; a smith holds `shop.queue_max` (3) orders at once. `costs.ready_in` knows the turnaround of an order, so the journal says when it will be ready. **Starting material:** `shop.start_material` (blacksmith iron 12, coal 6, lumber 6, wool 8; tailor wool 12; artificer gems 4, lumber 4, iron 2, each added to the stock of the region they live in), applied when a new world is made (`content.build_world`), a stopgap until G18. **Page:** the shop card (`WG.openShop` in `screen_class.js`; rows for stock and the plain tier with price, grade, material, bonus, trait and the reason a row cannot be bought; an order form with type and material and the price range and wait), one row per counter action in the place's menu, looked at 1280 and 1024. **Tests:** `tests/test_shop.py` (27), including a six-day run with a player buying everything the shops will sell against the same run with no purchases (the computers end as well equipped, every coin ledger holds). **Digests re-pinned** (CPython and PyPy agree): age `0617357cc387c1af` to `10ab6c923e28c3be`, scripted dungeon `09013b59979f0d81` to `b2a5ce18f65f0c5c` (still clears, still enters at beat 792), LOD `10a0d249b65f1cbb` to `d82ed48fa5ac803a`; the wild digest did not move. The reason is the starting material: the capital and Lowmere's smiths can now forge. **Final G11 balance:** the family table and the class snapshot are unchanged (225 of 225 rows equal); 100 days on three seeds against `after_g11_100_*` (new baselines `after_g11_shop_100_demo.json`, `_alpha.json`, `_beta.json`): population at day 100 583 to 581, 566 to 565, 601 to 598; famine events 56 to 56, 56 to 56, 60 to 58; deaths 756 to 737, 881 to 962, 821 to 815; realm score +59 on all three at day 100; craft actions 2479 to 2557, 2160 to 2155, 2347 to 2396; coin burned per day 195 to 196, 196 to 194, 196 to 196; every G10 tolerance holds on all three (10 of 10 checks). **Not verified:** the shop with a player in a long age (the tests run six days), and a player draining a region's iron by buying plain pieces (the CPU smiths use the same stock; the plain tier takes only 1 to 3 units a piece and a player cannot resell gear, so there is nothing to gain by it, but there is no floor on the material). |

## 10. Smithy trade (T16 to T18; added 2026-12-19, Daryl)

The player can buy gear at the smithy and commission it. Today gear reaches a player by a dungeon chest, a CPU smith's forge landing on the ground, or a commission to *improve* a piece already owned (`commission_enhance`, then `collect_gear`). Three things are asked for: (1) **buy** what the region's smiths have made, at once; (2) **commission** a piece of a chosen type and material, made over time and collected through the pickup flow, dearer than buying; (3) a **basic** tier, always in stock and cheap, beside the **crafted** tier.

### 10.1 What exists to build on

- `Gear` already has `owner`, `custody` (the smith holding it), `ready` (finished, waiting for its owner), `commissioned` (the beat), `job`, `wish`. `work.crafter_intents` does a player's piece one a tick once `enhancement.turnaround_beats` (30) has passed and the smithy is open; the owner pays when it is done; `collect_gear` (target `ready_gear`) gives it back. `journal` and the equipment window already list "with the smith" and "ready to collect". A new piece can use the same fields: made with the player as `owner` and the smith as `custody`, so no CPU can touch it.
- A CPU smith's `forge` lands the piece on the ground in its region (`owner None`, `region` set); `arm_up` (`gear.equip`) takes it for an empty slot, `sell_weapons` burns the surplus, and `ground_gear_below` caps forging at a glut. **These pieces are the "stock" of item 1.**
- Services are rows in `places.yaml` (`enhance_gear` at the smithy with provider kind `smith_in_region`); a service runs an action and the counter menu shows it.

### 10.2 The design

- **Stock (T16).** A smithy shows every unclaimed piece in its region made from a smith's recipe, with its type, material, grade and price. Buying is one instant action (`buy_gear`): the coin moves, the piece becomes the player's and is stowed. Price is `gear.value` times `shop.stock_markup`.
- **Basic tier (T16).** One plain piece per family (its kit type: dagger, longsword, greatsword, halberd, shortbow, parrying dagger, wand, staff, orb, medium shield; light armour, a robe, the medium and heavy cells), grade E in the cheap material (iron, wool, gems), always for sale, price `gear.value` times `shop.basic_markup`. It is made when bought.
- **Commission (T17).** At the smithy (blacksmith: weapons, shields, medium and heavy armour) and at the workshop (tailor: clothing and light gear; artificer: foci), `commission_gear` lets the player pick a type and a material the smith can work (the recipe's family and material, the smith's level and the region's stock). The piece is made at once as the player's, in the smith's custody and not ready, the coin is held (or taken, see D14), `crafter_intents` makes it after a turnaround of `shop.commission_turnaround` beats, rolling the grade as `forge` does, and `collect_gear` returns it. Price is `gear.value` times `shop.commission_markup`, more than stock.
- **No fight with the CPUs (T18).** Everything the player takes is taken by an atomic action that removes the piece from the ground (or makes a new one) before anyone else acts, so two buyers never get one piece. What can go wrong is starving the CPUs of gear (a player buying every piece) and the economy leaking (a basic piece from nothing); the decisions below close both, and a test runs a region's stock to nothing with a player buying and checks the CPUs still equip and the ledger holds.

### 10.3 Decisions (D12 to D17 approved by Daryl on 2026-12-20, as recommended)

| # | Question | Recommendation |
|---|---|---|
| D12 | Where does the coin for a stock or basic piece go? | To the smith who runs the smithy (a transfer, so no coin is made or burned); a piece off the ground pays whoever is on duty, and the maker is not tracked |
| D13 | May a player buy every unclaimed piece, leaving the CPUs none? | No: the shop never sells below `shop.keep_for_cpus` pieces of a kind in the region (default 2), and a purchase frees room under `ground_gear_below` so the CPU smiths forge more |
| D14 | Does a basic piece consume material, and is a commission paid up front? | A basic piece takes the material from the region's stock (so a region with no iron has no basic weapons) and is the cheap tier by price, not by being free. A commission is paid when it is ready, as an enhancement is, with the piece going back untouched if the purse has gone |
| D15 | Commissions at the workshop too (tailor, artificer), or the smithy only? | Both: weapons and heavier armour at the smithy, clothing, light gear, foci and accessories at the workshop; it is the same action with a different provider kind |
| D16 | Can the player choose the grade of a commissioned piece? | No: the smith's level decides it (as `forge` does), which keeps a level 1 smith from selling an A. A better smith in a bigger town is the way to a better piece |
| D17 | How many pieces does a smith take at once? | One at a time per smith, as an enhancement does; a queue is in the turnaround shown to the player (as `costs.py` already prices the wait) |

| Step | What | Check | Digest |
|---|---|---|---|
| **T16 Stock and basic tier** | `buy_gear` action and service at the smithy, the stock list from unclaimed pieces, the basic list from the kits, `shop` config, the ledger entries | A bought piece is the player's and gone from the ground; the coin moves between the buyer and the smith; basic consumes material; the CPU keeps its two; the menu lists both tiers with prices | Only if CPUs buy (they do not) |
| **T17 Commission** | `commission_gear` and its provider kinds, a made piece in custody, `crafter_intents` for a new piece, `collect_gear` unchanged | A commission is dearer than stock, is done after its turnaround at the right smith, collects through the existing flow, returns untouched if the purse is empty, survives a save and the smith's death (`succession.py` already frees custody) | No |
| **T18 Contention** | The ground-stock floor, a test that a buying player never starves the CPUs and every ledger holds over a long run | As the row | Possibly, if the floor changes CPU gear |

### 10.4 Daryl's two additions (2026-12-20)

**The market as the central place for gear.** A piece a smith or a workshop's maker finishes is listed at once, by a draw from the piece's own id (no shared random stream is touched): with chance `shop.market.share` it is listed **at the region's market**, otherwise at the maker's own counter (the smithy for a blacksmith's work, the workshop for a tailor's or an artificer's). Both lie on the ground in the region as before, so a computer still takes up whatever it needs. At the market the price is the smith's price (`gear.value` times `shop.stock_markup`) plus `shop.market.markup` (10%) of it; the smith's price goes to the piece's maker (to the treasury if the maker is gone), and the extra 10% goes to the region's treasury, the way the market board's tax does (`counter.py`: `treasury_of`, or the chief settlement's purse for a region with no owner). The smithy and the workshop keep selling their own listings at the smith's price, and the basic tier is sold only at the maker's counter. D13's floor, `shop.keep_for_cpus`, counts every unclaimed piece of the kind in the region, whether it is listed at the smithy, the workshop or the market, so the counters together never sell below it.

**Starting material.** Material lives in the region's stock, so a region with no iron (the capital, Lowmere) could make nothing. At the world's start each blacksmith, tailor and artificer adds `shop.start_material` for their class to the stock of the region they live in (iron, coal, lumber, wool and gems, enough for a handful of basic pieces each). It is a stopgap and says so in the config: gathering proper comes with the labour classes (G18). It moves the world: a smith who could not forge now does, so the digests are re-pinned at the end and the balance runs are repeated against the G11 baselines.

**The player's pieces, in one place for the build.** Stock (T16): every unclaimed piece listed at this counter whose type the counter's makers make; the price is for the piece as it is. Basic (T16): the list in `shop.basic` (type and recipe), grade `shop.basic_grade`, made when bought from the region's stock by the recipe's inputs, only if the counter's keeper's level reaches the recipe's `smith_level`; the coin goes to the keeper (D12). Commission (T17): the player picks a type and a material one of the counter's recipes makes; the piece is made at once as theirs, in the keeper's custody and not ready; after `shop.commission_turnaround` beats a tick of `crafter_intents` makes it (grade rolled as `forge` does, the recipe's inputs taken from the region), the owner pays then (`gear.value` times `shop.commission_markup`, to the keeper), and it waits to be collected. If the purse or the material has gone, the commission lapses and costs nothing. A keeper's death lapses an unfinished commission too.
