# G12: Monster design

Status: **approved by Daryl on 2026-12-20 (D1 to D9 as recommended), and being built** (the Build log at the end says how far). Section 3.12 and T14, the permanent dungeon, were added the same day at his request; its decisions D10 to D14 (section 6) are proposed and wait for him. It follows `docs/GAME_PLAN.md` (the G12 row), `docs/IDEAS_PLAN.md` (the monster
categories table, the three mutation tiers, abilities gained on level-up, the bird, dragon and ape lines, plan 5 on class level and total level),
`docs/MONSTER_DESIGN.md`, `docs/MONSTER_SKILLS_DRAFT.md` and the content and code named in section 2. Every number marked "measured" comes from
loading `content/` as committed at `1f13b20` and running it (PyPy, 2026-12-20); the fight numbers are 30 to 60 seeded fights per cell, so read them to
about plus or minus 10 points. Section 7 says what I did not check.

## 1. Summary

G12 asks for monsters that are a threat because of how they are designed, and for balance measured against geared characters. Measuring first
changed what I think the job is.

1. **The brood is strong enough to matter at level 30, and unused.** On three seeds over 100 days its roster is 40 monsters, mean level 14 to 15, the queen at 31, a dozen
   stage-B guardians. Its six best units beat a geared level 30 party of four (97 to 100%) and are a coin flip for level 40, but lose to level 50 (section 2.1). It fought **zero battles**, kept
   all three of its regions, took none of the Crown's, and the only brood deaths I read in the event log were hatchlings that crossed the border and
   were hunted. The Crown's 237 people hold 8.7 times its power and spend the 100 days on famine and levy, not on the brood. "Quieter" is the right
   word: the brood has no action that makes it fight. The fix is behaviour first (D1), then design.
2. **The monsters a player meets sit far below the ladder.** The rank ladder in `config.yaml` says rank A is a level 50 party. Today's rank A stages
   (wyrm, dire cat, primal elemental, queen's guard, queen ant) require **level 16**, and a geared level 30 party beats three of them 73 to 100%
   of the time (all but the queen's guard 100%). Nothing in `monsters.yaml` asks for more than level 16. Built at higher levels the same stages
   hold their own: a level 50 queen's guard is an even fight for a level 50 party (section 2.2). The numbers are enough; the levels are what is missing (D2).
3. **Monsters have no design of their own yet.** All 23 lines are built on one class (`brood_spawn`, grades STR B, DEX C, CON B, INT E, WIS E, CHA F), so
   every monster grows the same stat curve. Of 149 passives, **133 give 5% or less**. Abilities are only damage and a status (63 abilities, 18
   statuses, no summon, no phase). Every monster stands in the front row, because `row_of` reads gear and monsters wear none.
4. **Experience and coin are not tied to the ladder.** A hunt pays a share of what the *creature's* level costs, not the hunter's. A rank A kill pays
   264 XP; a level 30 character needs 427 to level. A rank A dungeon pays about 370 coin; one enhancement attempt costs 100 to 25,600 coin.
5. **Class level and total level can be added without a save change.** The game already resets class level to 1 on reclass and keeps 100/80/50% of
   stats; `class_history` already records the peak level per class, so total level is a sum, not a stored field.

Recommendation in one line: **make the brood act first** (an assault action, behind a switch, measured), **then lift the levels onto the ladder, give
each line a category with its own stat shape and a few real abilities, add the three mutation pools, then the three new lines**, with the XP tier
rule and the total-level divider in behind switches and a 100-day check between each step. The decisions are in section 6; the build order is in section 5.

## 2. Current state (measured)

| Thing | Today |
|---|---|
| Lines and stages | 23 lines, 59 stages, 236 stage skills (149 passive, 87 active). Highest stage requirement: **level 16** (queen's guard, wyrm, dire cat, primal elemental, queen ant) |
| Stage ratings | F to A. Stage levels today: E/D 3 to 4, C 6 to 8, B 9 to 11, A 16. The ladder (`ranks`): F 1 to 3, E 5, D 12, C 22, B 35, A 50 |
| Monster class | one: `brood_spawn` for every wild creature and hatchling (`wild.py`, `brood.py`); the queen is `monster_queen`, the wardens `brood_guardian` |
| Rows | no monster declares a row; `row_of` reads gear, so every monster is front row |
| Skills | 133 of 149 passives are 5% or less. `MONSTER_SKILLS_DRAFT.md` asks for 10 or more skills a line, mostly 2 to 3% passives |
| Abilities | 63 in `abilities.yaml` (59 damage, 4 heal); targets: 54 one enemy, 5 all enemies, 4 one ally; effects are only `status`, `turns`, `amount`; 18 statuses |
| Mutations | 94 parts in 8 families (brood 42, elemental 12, cat 8, undead 8, bird 6, bug 6, serpent 6, slime 6); slots torso 24, right hand 20, head 18, legs 14, arms 12, left hand 6. A monster grows 3 per evolution, from its own line's family only |
| Rebirth and branches | rebirth on 5 lines; branches on 6 lines (the brood larva to four lines, the spirit to zombie or skeleton, the ant larva, the soldier ant, the blue slime, the yellow slime) |
| Wild | 17 spawn entries in three bands. A hunt builds the creature at **the hunter's own level** ("a fair fight"); the stage's level only decides from what level the entry appears. Elder = +2 levels or the next stage. Far band already has rank A (wyrm, dire cat, primal elemental) from level 16 |
| Hunt XP | `xp_cost(creature level) x 0.5 x rating multiplier` (F 0.8 to A 3.2); a quarter when the hunter is 4 or more levels over it |
| Drops | one material times a multiplier by rating (F 2 to A 16); prices 1 to 2 coin. No coin from wild kills |
| Dungeon | flat hp, attack, armour, speed, loot and xp per monster in `dungeons.yaml`; strength = (spend/30)^0.7; rank bands 1.0, 2.1, 3.25, 4.75, 6.6; reference treasure 25 coin at strength 1 (about 370 at rank A) |
| Levels | reclass sets class level to 1 (`reset_level`), keeps 100%, 80%, then 50% of stats; at most 3 reclasses (`MAX_RECLASSES`); death chance 1/3, 1/5, 1/6 after reclass. `person.class_history` holds the peak per class. No total level anywhere in `src/` |
| Saves | a save carries its own content; `FORMAT_VERSION` is 10 |

### 2.1 The brood's threat now

Three seeds (demo, alpha, beta), 100 days, `after_g11` content, one run each.

| Measure | Day 0 | Day 100 (demo; alpha and beta within 2) |
|---|---|---|
| Members | 5 (queen L30, two wardens L12, two spawn L6) | 39 to 41 |
| Stage mix | none (they are class people, not line monsters) | 12 spitter (C), 12 to 14 guardian (B), 6 to 8 warrior (D), 3 to 5 drone, 0 to 1 larva |
| Levels | mean 13 | mean 14.2 to 14.7; best 31 (queen), 26 and 25 (wardens), 19 (spitters) |
| Power (sum) against the Crown | 83 | 765 to 804 against 6,526 to 6,825 (**0.12**) |
| Regions held | Marrow, Northmarch, Deepwood | the same three; the Crown the same four |
| Battles (`world.battles`) | | **0** |
| Treasury | 400 | about 360, idle |
| Actions | | `ambush_travellers` 247, `hatch_brood` 1; no action attacks a region |
| Deaths | | 739 total; 319 starved in Capital alone; the brood deaths I read were hatchlings hunted at the border by the Crown's holy hunters (38 `holy_hunt`) |

What the brood would do in a fight is another matter. The day-100 roster of each seed, as fighters, against a geared party of four (swordsman,
pikeman, conjurer, warder; grade C iron kit with helmet, gauntlets, greaves and boots; **the conjurer and warder have spent their spell picks**, see
2.2; 30 fights; party win rate, range over the three seeds):

| Party level | brood top 3 | brood top 6 |
|---|---|---|
| 10 | 0% | 0% |
| 20 | 73 to 77% | 0% |
| 30 | 100% | 0 to 3% |
| 40 | 100% | 27 to 67% |
| 50 | 100% | 97 to 100% |

So the brood's field force is a real threat to a level 30 party once it is together (six units stop it), and a level 50 party beats it. What it lacks is
a way to be met. The players meet wild creatures, not the brood, unless they walk into Marrow. (My first measurement, with casters that cast nothing,
said the brood's top six beat a level 50 party; that was the instrument, not the brood: see 2.2.)

### 2.2 Monsters against geared characters

The party is four fighters at level L (swordsman, pikeman, conjurer, warder), **three foes** of one stage, 30 fights per cell (so plus or minus 15 points
in the middle). Kits: the G11 starter kit; "shop" = the same kit at grade C in iron with helmet, gauntlets, greaves and boots (what a smithy commission
gives); "end" = grade A mythril. Party win rate, starter / shop / end (the full table is `tests/balance/before_g12_stages.txt`):

| Stage (level) | P10 | P30 | P50 |
|---|---|---|---|
| marrow warrior D (4) | 100 / 100 / 100 | 100 / 100 / 100 | 100 / 100 / 100 |
| marrow spitter C (7) | 100 / 97 / 100 | 100 / 100 / 100 | 100 / 100 / 100 |
| marrow guardian B (11) | 13 / 13 / 33 | 100 / 100 / 100 | 100 / 100 / 100 |
| marrow queen's guard A (16) | 0 / 0 / 0 | **80 / 73 / 80** | 100 / 100 / 100 |
| wyrm A (16) | 7 / 10 / 40 | 100 / 100 / 100 | 100 / 100 / 100 |
| dire cat A (16) | 0 / 0 / 7 | 100 / 100 / 100 | 100 / 100 / 100 |
| primal elemental A (16) | 0 / 0 / 0 | 100 / 100 / 100 | 100 / 100 / 100 |
| queen ant A (16) | 0 / 0 / 0 | 100 / 100 / 100 | 100 / 100 / 100 |

Of the 59 stages, 42 are beaten every time in every cell; the 17 that are not are the rank C and above stages at level 10, and the queen's guard at level 30.

Findings:

- **A level 30 party beats every wild rank A stage, and the queen's guard is the only one that fights back.** Level 30 is where the ladder says rank C
  or B lives. The brood's top stage (hp 112, attack 27.6, armour 4.9, six skills) is the one real wall; the wyrm (hp 97, attack 14.6, three skills) is not.
- **The instrument matters: a CPU caster casts nothing.** A person made by `initialise` has spell picks it never spends: `skills._grant` gives a CPU
  `spell_picks`, and nothing in `src/` spends them for a CPU (a player's are offered; `spells.pick_spell` is only called from the builder and the play
  page). So every CPU conjurer, warder, priest and the rest of the casters fight with a basic blow only, in the world as well as in my first tables, which had the party win
  3% against the queen's guard at level 30 for that reason. The baseline now has the party spend its picks the way a player would (the strongest damage spell,
  then the strongest heal); it moves the party's win rate by up to 77 points. **This is not G12's to fix quietly** (it would strengthen every CPU caster and move
  the digests and the 100-day bar), so it is a question for Daryl (D15), but G12's balance must be measured with casters that cast.
- **A conjurer's `attack` ignores its focus, by design.** `combatant_of_person` adds a weapon's value to the basic blow only for `kind == "weapon"`; a focus
  (wand, staff, orb) adds to **spell power** instead (`_weapon_bonus`: 4.25, 5.75, 7.5 to every magical type at starter, shop and end kit), so a conjurer's blow
  does not grow with its focus and its spells do. It is not a bug (COMBAT_DESIGN says only that a focus sets the stat and the damage type of the blow).
- **Gear is a small lever in these fights.** Grade C iron changes a result by a few points either way; the armour weight penalties cost about as much as the
  armour gives at L10. A swordsman at L30: starter armour 0.6, grade C iron set 3.1, grade A mythril set 8.9; attack 24.8, 26.0, 34.9. The end kit moves a win
  rate by 5 to 30 points where the fight is close. "Measured against geared characters" therefore uses the **shop kit** (grade C iron) and the **end kit**
  (grade A mythril); the starter kit is only the floor.
- **Re-levelling alone works.** The same stages built at higher levels (three foes against the shop-kit party), from `before_g12_levels.txt`:

| Foe (stage) | built at level | P22 | P35 | P50 | P75 | P100 |
|---|---|---|---|---|---|---|
| spitter (C) | 22 | 97% | 100% | 100% | 100% | 100% |
| spitter (C) | 35 | 23% | 100% | 100% | 100% | 100% |
| guardian (B) | 35 | 10% | 100% | 100% | 100% | 100% |
| guardian (B) | 50 | 0% | 40% | 100% | 100% | 100% |
| queen's guard (A) | 30 | 0% | 70% | 100% | 100% | 100% |
| queen's guard (A) | 50 | 0% | 0% | 40% | 100% | 100% |
| queen's guard (A) | 75 | 0% | 0% | 0% | 50% | 97% |
| queen's guard (A) | 100 | 0% | 0% | 0% | 0% | 53% |
| wyrm (A) | 50 | 0% | 43% | 97% | 100% | 100% |
| wyrm (A) | 100 | 0% | 0% | 0% | 43% | 90% |

  A level 50 queen's guard has hp 224, attack 43.5; a level 100 one hp 400, attack 69.5. Monster stats follow the level through the same grade table as
  people, so a ladder of levels gives a ladder of threat with no new stat tuning. **An even fight (three foes against four) is a foe at about the party's own level
  for the brood's top stage, and about 1.3 to 1.4 times it for the other lines' stages** (queen's guard at 75 against party 75: 50%; guardian at 50 against party 35,
  wyrm at 50 against party 35: about 40%). That gap is what the weaker lines' skills (D3) have to close.

### 2.3 Experience and coin per level

| Thing | Today |
|---|---|
| `xp_cost(L)` | 60 x 1.07^(L-1) to L30 (427), then a square law: L50 about 1,190, L100 about 4,750 |
| Hunt XP, a rank A kill | 0.5 x 3.2 x `xp_cost(16)` (165) = **264**; at L30 with the gap rule (14 levels over) a quarter: 66, 0.15 of a level |
| Dungeon XP | flat per monster times strength, split among the survivors |
| Wild drops | rank A: 16 units of a 1 to 2 coin material: about 16 to 32 coin |
| Dungeon coin | 25 x (spend/30), about 370 at rank A, backed by power (`power_per_coin` 0.25); the world's coin is closed (100 days: 20,381 minted in total, 19,552 burned) |
| Sinks | enhancement attempts 100, 200, ... 25,600 coin (51,100 to reach +9 with no failure); shop gear 4 to 9 coin a piece |

A level 50 character has no tier above rank A to hunt, no source of coin that grows with level, and an enormous sink. This is what the G12 row's
"coin keeps pace with level" points at.

### 2.4 Class level and total level

`progression.change_class` sets the class level to `reset_level` (1) and keeps the share of stats; `record_level` has the peak per class in
`person.class_history`. Total level can be read from that, with no new field: `sum(class_history.values())`. A person who goes swordsman 30,
sentinel 20 has total 50 and class level 20. The one hole: going back to a class keeps only the best peak. I accept that (it is not a way to
gain levels).

## 3. Design

### 3.1 Levels onto the ladder, and two kinds of monster

There are two kinds of monster, and they need different levers.

- **Wild and dungeon monsters** do not level. A hunt builds the creature at the hunter's level (`representative`), so its stats are fair by
  construction; what the stage's level decides is **from what level the entry appears** (`min_level`). Today rank A appears at level 16. The lever
  is the stage's level: put the stage levels on the ladder, so rank A is met from level 50, and the far wilderness stops handing rank A to a level
  16 character. An A entry in the far band now means what the ladder says it means.
- **The brood's own monsters** level like people (kills, hunts). Their stats come from their level, not their stage; the stage gives skills,
  armour per evolution and mutations. So lifting stage levels does **not** make them stronger; it slows when they evolve, and raises what a stage
  is worth. The levers for brood strength are its XP pace, its numbers, its skills and, above all, what it does (3.7).

The stage ladder proposed: **E 5, D 12, C 22, B 35, A 50**, which is the party ladder of `config ranks` itself. (My first draft said E 5, D 10, C 18, B 28, A 40,
from a measurement in which casters cast nothing; with them casting, an even fight for three foes is a foe at 1.0 to 1.4 times the party's level, so a
stage at 0.8 of the ladder would be too easy: see 2.2. D2 was first approved with the lower numbers; **Daryl approved the corrected ones, "use the higher numbers", on 2026-12-20**: E 5, D 12, C 22, B 35, A 50, with mythic stages at 60, 80 and 100.) The line's last stage moves up with it. A few lines get **mythic stages** above A (level 60, 80, 100)
for the creatures the far wilderness and the lair hold: the queen's guard (a stage past it), the elder dragon, the Monkey King, the primal
elemental. No new rank letter (D2): the stage keeps its letter A and the level is what tells a level 50 wyrm from a level 80 one.

### 3.2 Skills over stats (what a monster has)

Every stage gets **2 to 6 skills** and each is a different *kind* of thing. The rules, and a test for each:

- **No passive under 5%.** A passive is either 5% or more or it is a trait (a status resistance, a trigger, an element). The 133 small passives are
  deleted or merged, not renumbered.
- **A line's identity is its active.** One signature ability per stage that no other line has, from this list of verbs that need no engine today:
  area hit (`all_enemies`), fear, slow, root, blind, silence, charm, mark, taunt, guard, bleed or poison stacking, a self buff (`haste`, `shield`,
  `regenerate`). Breath is `all_enemies` with an element; a roar is `fear` on all; a web is `root` on one.
- **Skills come with level, not only with evolution.** A stage skill may carry `level: N` (the monster learns it at level N, if it is at or past
  that stage). `merge_into_skills` already writes a `level` on each monster skill from the stage; the change is to let the skill's own value win and
  to teach it on level-up as well as on evolution. This is "monsters gain abilities on level-up" from IDEAS.
- **Two engine pieces are worth building, nothing else** (D3): a **phase** (a stage skill with `trigger: half_health` that grants a status or a
  skill; the mutation trigger of that name exists, abilities do not) and a **summon** (an active that adds one or two weaker foes of its own line;
  capped at the group size). Swallow, grab and the like stay out until a tree needs them (G14).
- **Stats stay in the grade table.** `growth` on a stage is cut to what makes the stage feel like a step (about a third of today's) because level
  already supplies stats.

The `MONSTER_SKILLS_DRAFT.md` rule of 10 or more skills a line is **retired** (D3): it asks for more of the 2 to 3% passives. The draft's good
active ideas are kept and moved onto the line's real stages.

### 3.3 Categories give a monster its shape

The approved table from IDEAS (marrow, spinner, stalker and burrower broods = Monstrosity; the undead spirit = Undead and Aberration; zombie and
skeleton = Undead; worm, grasshopper and the ants = Beast (insect); evil chicken = Beast; the slimes = Ooze, red and blue also Elemental; serpent =
Beast, later stages Dragon; cat = Beast; elemental = Elemental; angels = Divine; dragons = Dragon; apes = Beast, the Kongs also Elemental) goes on
the line as `categories: [...]` (a stage may add one, as the wyrm adds Dragon). A category is a small record in `monsters.yaml` or `config.yaml`:

| Category | Stat grades (what it means) | Examples of what it gives |
|---|---|---|
| Beast | STR, DEX high; INT, WIS low | physical stat mutations; speed and dodge |
| Monstrosity | STR, CON high | the brood: armour and bulk |
| Undead | CON high; no healing taken from potions; poison immune | tank mutations; fear and bone armour |
| Ooze | CON high; resists physical; weak to one element | resistances; split and absorb |
| Elemental | INT high; immune to its element | an element's strike and ward |
| Dragon | all high, INT and WIS mid | breath, fear aura, scales |
| Divine | WIS and CHA high | holy hits, heals; goddess dungeons only (G16) |

The grades replace the single `brood_spawn` shape: a monster's stats come from its categories (the line may override one grade). The grades change
every foe a little, so this is a measured step (T3). Category also decides the mutation pool (3.4), immunities and which hunters' skills help
(Undead and holy light).

### 3.4 Three mutation tiers

A monster grows 3 parts per evolution today, drawn from its **line's family only**. G12 turns the family into three pools:

1. **General** (any monster): Feral, Intelligent, Savage, Hardy, Swift, ...; about 12 parts, tiers 1 and 2.
2. **Category** (a category's own): Undead tank parts, Beast physical-stat parts, Ooze resistances, Monstrosity plating and spines, Elemental and
   Dragon parts; about 8 each. Today's 94 parts are sorted into these (the brood's 42 are Monstrosity; cat, bird, serpent and bug become Beast
   with their trait; the rest keep their category).
3. **Evolution-exclusive**: a part that only one stage grows (the Death Vulture's naked neck, the Monkey King's staff arm). Marked "Exclusive" on
   the monster card and in the mutation list; one or two per top stage.

The draw per evolution stays 3 parts, now drawn **at most one general**, the rest category or exclusive; a player-controlled creature chooses
from the same list (`world.settings["mutation_chooser"]`). `mutation_problems` checks every part has a pool. **Slots do not stay at six (changed in T7, section 15):** each category names its own body slots in config, so an ooze has a core, a membrane and a pseudopod and a beast a head, torso, forelimbs, hindlimbs and tail; a part may add slots (a second head, an organ).

### 3.5 New lines

- **Bird**: Evil Chicken to Murder Pigeon to Dark Eagle to Death Vulture (stages E, D, B, A at the ladder levels). The existing `evil_chicken`
  line runs chicken, cockatrice, basilisk, chimera. I recommend a **branch** (the engine's `branches`): the chicken's second branch goes to the bird
  line and the cockatrice branch stays, so no old stage is lost. Category Beast. Ranged-leaning: the Dark Eagle and the Death Vulture have a dive
  that ignores the back-row penalty.
- **Dragon**: Baby Dragon (C), Dragon (B), Elder Dragon (A), plus a mythic Ancient (level 80) for the far wilderness. The serpent line's last
  stages (great serpent, wyrm) are already Dragon in the category table; the wyrm can branch to the baby dragon, or stay (D5 asks).
- **Apes**: two branches from the Monkey: Armed Ape, Slugger Primate, Monkey King (A) for the arms line, and Gorilla, Kongling, Great Kong, then
  Thunder, Fire or Ice Kong for the brute line (the three Kongs are also Elemental). The Monkey King drops its staff to become the Monkey Lord (the
  existing `rebirth` idea, with the staff as a part).
- **Angels** (Cherub, Cupid, Seraph, Eidolon) wait for G16, since goddess-dungeons do not exist yet; the Divine category exists with no line.
- A rank A creature always has a **mythic** neighbour in the far band (level 60 or more) so the far wilderness changes character as the player
  rises, not only in numbers.

### 3.6 Rows, refined

Every monster is front row today (measured: no monster declares a row). A stage gets `row: front|back` (and an ability a `delivery` where it
differs), set by the rule from G11: back when every active skill is a spell or ranged, and breath users back. A back-row monster is hit at 15
points less in melee while the front stands (G11, soft rows). Tests: every stage declares or inherits a row, a spitter is back and a guardian
front. Monster `delivery` values already exist as a field from G11 (T2).

### 3.7 Making the brood act (the threat target)

The brood is measured as unused. It needs three things.

- **An action that fights**, `assault`: the brood may attack a border region of another faction when its units there are strong enough
  (`battle.attack_is_winnable` exists and is the gate), at most once in N days, with the fight using the same bracket as the Crown's. Config:
  `brood.assault: {enabled, every_days, min_ratio, max_regions_lost}`. Off by default until measured.
- **Numbers**: `queen_rate` 0.1 and `expand_rate` 0.3 stay; the roster is capped by food, not by the rate. Hatching more is one number; I would
  first measure what the action does.
- **Strength**: the stage ladder and the skills of 3.1 and 3.2 for what a stage is worth; a brood XP pace that gets the best units to level 30 or
  more by day 100 (now 19 for a spitter).

Target at day 100 (3 seeds), proposed:

| Measure | Now | Target |
|---|---|---|
| Brood power / Crown power | 0.12 | 0.25 to 0.35 |
| Battles the brood starts | 0 | 2 to 6 |
| People killed by the brood in the world (non-brood deaths with a brood killer) | about 0 (I did not classify all 739) | 15 or more, with at least one adventurer party broken |
| Crown regions lost | 0 | none in 2 of 3 seeds, one at most in the third |
| Brood top 3 against a geared level 30 party | party wins 100% | party wins 30 to 40% |
| Brood top 6 against a geared level 50 party | party wins 97 to 100% | party wins 50% or less |
| Realm score | +59 | 30 or more |
| Population, famine, deaths | 565 to 598; 56; 737 to 963 | within 10% |

That is "full-strength danger, casualties expected" (Daryl, memory: challenge over safety), with the guard that the realm still stands.

### 3.8 Experience that follows the ladder

**Tiers** by level, from the rank ladder: tier 0 = levels 1 to 4, E 5 to 11, D 12 to 21, C 22 to 34, B 35 to 49, A 50 to 69, then two above
(70 to 84, 85 to 100) so a level 50 to 100 character still has a tier above them. These are an XP table, not new rank letters. A creature's
tier is the tier of its level; a character's tier is the tier of their **total level**.

**Payout** per fight, to each character who stands at the end, as a share of one whole level's cost at the character's current level
(`xp_cost`): monster **at least one tier above: 100%**; same tier: 35%; one below: 10%; two or more below: 2%. A fight pays at most one level and a
group's foes add up inside that cap. Replaces `xp_by_rating` and `xp_gap` for hunts and the per-monster `xp` of dungeons (a dungeon's room XP becomes
the foes' tiers). Behind `xp.tier_rule.enabled`.

**Punching up (XP-up, built).** A kill pays times `1 + per_level x (foe level - the fighter's own level)` when the foe is the higher, up to `max` (config `xp.punch_up`: `enabled: true`, `per_level: 0.10`, `max: 2.0`, `players_only: true`, `biomass: true`): a foe 3 levels above pays x1.3, 6 above x1.6, 10 or more x2.0. At or below your level it is
1.0, and the over-level penalty (`wild.hunt.xp_gap`) is a separate rule that stays as it was. **Players only for now**: only a person with `controlled_by` set gets it; CPU people, companions in a player's party and the world's own hunters are paid as before (so the digests hold). It applies to hunts (`wild.fight_xp_parts`), ordinary dungeon rooms (`expedition`), the Depths'
floors, wardens and hunts, with the tier rule on or off (with it on, the bonus rides on what the one-level cap leaves). **Each member of a party is compared by themselves**, to their own share after the pool is divided (Daryl), not to the party's best level. A monster player's bio-mass from a kill is multiplied the same way. The page says it where a result shows experience: "x1.3 for beating a stronger foe" (fight conclusion, run card,
Depths hunt card). Details, the choice of foe level for flat-stat rooms, and tests: docs/LABYRINTHS.md 4e.

### 3.9 Coin that keeps pace (without printing it)

The world's coin is closed, so wild kills do not mint coin. Instead **drops follow tier**: a tier's creatures drop that tier's material (the
current bone, ichor, chitin, fang, hide and feather for E to C; dragon scale, mythril ore, great hide and so on for B and A and above), each with
a base price that rises (prices today 1 to 2 coin; mythril is 15). A drop is sold at the market, paid by the region's treasury (the market board
already does this), so coin moves from treasuries to the player. The check is that treasuries do not drain in 100 days (T9).

### 3.10 Class level and total level

- `total_level(person)` is `sum(class_history.values())` (derived, never stored), with the current class's present level counted.
- **XP divider**: experience a person earns is divided by `1 + total_level/200` at the one place where it is applied (`cycle.py`, the
  `pending_xp` pass), so the stored `xp` and the save stay valid. At total 100 it costs 1.5 times as much to level; at 300, 2.5 times.
- **Foe level** for hunts, and the tier rule, use **total level**: stats are kept on reclass, so a class level 1 character with total level 60
  fights like one.
- **Reclass cap** stays at `MAX_RECLASSES` 3 and the lowered death chance stays, until the 100-day check (approved 2026-12-18).

### 3.11 Old saves

A save carries its own content, so an old save keeps its old monsters; nothing in G12 stores a new field on a person (total level is derived), so
there is **no format bump** unless T8 finds one it needs. A new world gets everything. If a stored field turns up, the migration is a plain
default (`FORMAT_VERSION` 11).

### 3.12 The permanent dungeon: the Proving Halls (T14; Daryl, 2026-12-20)

*Daryl calls a multi-floor chained dungeon a **labyrinth** (2026-12-22): the Proving Halls and the Depths (where a player monster begins) are the two. **T14a, line-monster rooms, is built** as step L1 of `docs/LABYRINTHS.md` (section 3 there): a theme's monsters name `line/stage[@level]`, the room carries `line`, `stage` and `level`, and the foe is built as a hunt builds one. The Halls' themes go in `content/dungeons.yaml` `labyrinth_themes`.*

Daryl's problem in playtesting: he clears every dungeon in under 15 minutes and then has only roadside hunts to level and to test with. He wants a
tool for **levelling and for testing fights against monster types and levels, and loot drops**, once G12's monsters exist to fill it. So it is the
**last step of G12**, built after T13. It is a player tool: no CPU ever enters or sees it.

**Shape.** One permanent dungeon in the capital: a chain of 12 floors, two to a tier: F, F, E, E, D, D, C, C, B, B, A, A.

- **Each floor is a real dungeon** made by `dungeon.generate` at its rank, with its own rooms, map, chests and boss. The G12 change to the maker (T14a) is that a
  floor's foes are **line monsters**: a theme's `room_monsters` may name `line/stage`, and the room carries `line`, `stage` and `level`; the fight builds
  the foe the way a hunt does (`wild._template`), so a floor of rank D has the level 10 stages, a floor of rank A the level 40 ones and its second A
  floor the mythic neighbour. Floors of an ordinary dungeon keep their flat numbers.
- **Floor ranks and strengths** are config (`perpetual.floors`): rank, strength, foe level, for example F 0.5 and 0.9, E 1.0 and 1.6, D 2.1 and 2.7,
  C 3.3 and 4.0, B 4.8 and 5.6, A 6.6 and 8.0. Foe levels follow the ladder of 3.1.
- **Retreat only between tiers.** Within a tier (the two floors of one rank) the party cannot leave: the entrance room's retreat is off, as in a castle.
  After the second floor of each tier the party is asked **go on or leave**; a CPU companion follows the leader (the seated player decides). Leaving,
  falling (the whole party down), or clearing the twelfth floor ends the run, and the **next entry starts at the first F floor**. Nothing is kept
  between entries except what was paid out: experience to survivors (as any retreat keeps it), loot, coin.
- **Themes are rolled each week.** Each floor's theme is drawn from the themes whose monsters have a stage of that rank (`random.Random(f"{seed}:proving:{week}:{floor}")`);
  the week is `days_passed // 7`. The floor's page shows **its rank, its theme's label, its foes' level and its loot** (3.12.1).
- **Monsters repopulate between runs.** A floor is built at the moment a run enters it, from `(week, floor, run counter)`, so rooms, foes, boss mutations
  and chests are fresh every time and never carry a half-cleared state. Nothing is stored for a floor between runs.
- **Players only.** Nobody but a controlled character (and the companions that character brings, up to the party size) may enter; guild parties, raiders,
  the CPU mission pickers and `gods.py` never see it, it is not in `world.dungeons`, and it has no mouth on the map. A world with no player never makes it
  (the starter dungeon's precedent), so the non-player digests do not move.
- **Once a day per person**: `perpetual.entries_per_day` is 1; each person (leader and companions alike) has a last-entry day. It is a config number: 0
  means unlimited, for testing.
- **Rewards fall with repetition and reset each week.** Each person has a count of runs through each floor this week. A floor's XP, chests and coin are
  multiplied by `perpetual.reward_by_clear`, indexed by the number of times that person has cleared that floor this week: 1.0, 0.8, 0.6, 0.45, 0.3, 0.2,
  0.1 (the seventh and later). The week's reset puts every count to zero. All three numbers are in config.
- **Coin** comes from a reserve the Halls refill each week (D11).

#### 3.12.1 What Daryl sees

Before going in: the floor list, each with its rank, this week's theme, the foe level, how many times he has cleared it this week, and the reward share it will
pay now. In the run: the floor's rank and theme on the room screen and in the log line; between tiers the "go on or leave" question with what the run has
earned so far. After: a **loot panel** for the run (every chest item with its grade and material, every material dropped, the coin, the XP, each floor's reward share)
so loot rolls can be read, and the run record keeps it. A debug line (`perpetual.show_rolls`, off by default) adds the roll's seed and the chest tables used.

#### 3.12.2 What it stores and what it costs

One new world field, `world.proving`: `{"week": n, "themes": {floor: theme}, "runs": n, "last_entry": {person: day}, "clears": {person: {floor: count}}}`, nothing else
(floors are rebuilt, not stored). This is the one stored field G12 adds, so it is the **format 11** migration (D9's "only a stored field would change
that"): an empty dict on an old save. The entrance is a place in the capital (a place kind with a door like the guild's); I have not yet checked how places
are added (section 7). No digest moves: nothing happens in a world with no player.

## 4. Risks to balance, and how we measure them

| # | Risk | Where it shows | Plan |
|---|---|---|---|
| R1 | **The brood assault wrecks the realm** | realm score, regions held, population, famine, treasuries | behind a switch; the 100-day check with it off and on; `max_regions_lost` guard; target table in 3.7 |
| R2 | **Lifting stage levels slows brood evolution** (guardian needs 28, not 11) | stage mix at day 100; brood power | measured in T5; brood evolution gates are config; the brood's power is driven by level so the loss is skills and armour |
| R3 | **Stat shapes per category** move every foe | the stage table of 2.2; dungeon clear rates | T3 alone, against the table; a category's grades are one number each |
| R4 | **The XP tier rule** changes how fast everyone levels | adventurer level (20.6 at day 100), reclass counts, deaths | behind a switch; 100-day check; the divider and the tier rule separately |
| R5 | **The total-level divider slows reclass** so far nobody does it | `class` events (14 to 26 in 100 days now); reclass counts | T2, tolerance in 4.1 |
| R6 | **Drops by tier drain treasuries** | brood and Crown treasuries; coin burned and minted | T9; treasuries within the G10 tolerance |
| R7 | **Summon and phase make fights long or loop** | rounds per fight, draws at `max_rounds` | a summoned creature cannot summon; a cap at the group size; a test in which a summoner fights a summoner ends in under 30 rounds |
| R8 | **Old digests all move** | age `10ab6c923e28c3be`, dungeon `b2a5ce18f65f0c5c`, LOD `d82ed48fa5ac803a`, wild `718c0aad65f30dd0` | each step that moves one says why; re-pinned with CPython and PyPy agreeing |
| R9 | **The Halls' coin prints money** | coin minted, invariants (power and coin move together) | D11: a named, capped source; the ledger test knows it; the 100-day runs have no player so they show nothing |
| R10 | **A floor is too hard or too easy for its rank** | the stage table per floor; the same fight table at T14 | each floor's foe level is config; the check is the 50% rule of 4.1 at the ladder party level |

### 4.1 What we measure

T0 adds, changing nothing, the **instruments** I used for this document, kept in `tests/balance/` (they are scratch scripts today, in
`/tmp/to/`): a stage table (every stage against geared parties at levels 10, 30 and 50, kit and geared), the day-100 brood roster and its fights,
and a **geared-kit builder** with two kits (shop kit: grade C iron plus helmet, gauntlets, greaves, boots; end kit: grade A mythril, same pieces).
Baselines are saved as `before_g12_*` next to the `after_g11_*` files.

The rules of thumb for passing a step:

- **Stage table**: 3 foes of the stage at the ladder level against a geared party of ladder level (D12 to A50) win 50% of the time, plus or minus 15 (each line's skills carry the gap in 2.2).
- **Brood**: the target table in 3.7, three seeds.
- **100-day bar** (G10 tolerances, `after_g11_shop_100_*`): population within 10% (565 to 598), famine events within the baseline plus 10, no new
  invariant, brood and Crown treasuries not at zero, realm score at or above +30, seconds per day within 20%.
- **XP**: a level 1 to 20 hunter reaches level 10 in about the days it does now (plus or minus 25%); a level 50 character gains a level from a tier
  above in one fight and does not gain one from the same tier in fewer than three.

### 4.2 What does not move

T0, T1 (total level derived, divider off) and T2 change nothing: the same four digests, the same `after_g11_classes.json` to the last digit, on
CPython and PyPy.

## 5. Build order

| Task | What | Tests | Moves digests |
|---|---|---|---|
| **T0 Baselines and instruments** | The stage table, the brood roster and fights, the two geared kits, the 100-day brood measures (`before_g12_*`) | Smoke test; JSON stable for a fixed seed | No |
| **T1 Total level, XP divider** | `total_level()`, the divider in the `pending_xp` pass, config `xp.total_level_divider` (off), the reclass card shows class level and total | Total level from `class_history`; the divider at 0, 100, 300; stats and saves unchanged with it off | No |
| **T2 Tier table and XP rule** | `xp.tiers`, the payout rule in `wild.kill_xp` and the dungeon foes, behind `xp.tier_rule.enabled` | Each tier gap pays what 3.8 says; the cap; a party shares; off equals today | No (off) |
| **T3 Categories and grades** | `categories` on lines and stages, the category records, stats from grades, `monsters.problems` checks, the category chip on the monster card | Every line has a category; grades load; the stage table within its band; the 100-day bar | **Yes** (every foe's stats); wild and dungeon digests |
| **T4 Skills, level skills, two engine pieces** | `level:` on a stage skill, teaching on level-up, phase and summon with stub content, the no-passive-under-5% test | Level skills learned at the level and not before; a summon never summons; phase fires once at half health | No (stubs only) |
| **T5 Levels onto the ladder** | stage `requires.level` to E5/D12/C22/B35/A50 (a first stage keeps none); wild `min_level` follows; mythic stages begin (brood sovereign 60, elemental sovereign 80); stage `growth` trimmed to a third; category and stage `scale` fitted to the band. **Built, checkpoint 4** | Stage table: 50% plus or minus 15 at ladder levels; brood stage mix and the 100-day bar | **Yes** |
| **T5b CPU class choice** | `class_choice.py`: settle first, comfortable coin, a weighted pick by line, taste, need and fit from the person's own stream; `train_with` appeals less; the militia floor `militia.keep_commoners` (off). **Built, section 10** | `tests/test_cpu_class_choice.py`; the 100-day census on 3 seeds | **Yes** |
| **T5c The Crown's draft by need** | `militia.py`: officers only draft, only where the garrison is under a target (base share plus threat from the brood, wild creatures, open dungeons and recent violent deaths), appeal scaled by the gap; `keep_commoners` stays a backstop. **Built, section 11** | `tests/test_militia.py`; the 100-day census on 3 seeds; a brood surge | **Yes** |
| **T5d The Crown's food stipend** | `stipend.py`: each week the realm pays the settlements' leaders an allotment for the residents who cannot pay for the week's food, and they pay it out (all transfers); the old food subsidy is switched off; `test_subsidy` repaired. **Built, section 12** | `tests/test_stipend.py` (12); the 100-day trace on 3 seeds | No (the digests cover under 7 days) |
| **T6 Skills rewritten** | every stage's 2 to 6 skills with identity and level skills; rows and deliveries on every stage; the mythic stages' skills; the ladder re-fitted. **Built, section 14** | Every stage has an active with a signature verb; a spitter is back row; a skill never under 5% (`tests/test_g12_t6.py`, 23) | **Yes** (age and LOD re-pinned; dungeon and wild held) |
| **T7 Mutation pools** | body slots as data per category, `pool` on every part (general, category, exclusive), 176 parts, `grants_slot` (a second head, an organ), the exclusive marking on every page, the draw rule. **Built, section 15** | Every part has a pool and a slot that fits; one general at most per evolution; exclusive parts only on their stage; old saves load | No (held) |
| **T8 New lines** | bird, dragon and the two ape branches with stages, skills, parts, wild entries (far band, mythic neighbours), drops | Every new stage reachable; no line a dead end; branch tests; drops priced | **Yes** |
| **T9 Drops by tier and prices** | tier materials, base prices, market buys; treasuries checked | Treasuries not drained; every drop has a price | **Yes** |
| **T10 Brood behaviour** | `assault`, its config, the brood XP pace, the roster cap, the lair stage skills | Assault only when winnable; `max_regions_lost` holds; same seed gives the same battles; the 3.7 targets on 3 seeds | **Yes** |
| **T11 Tier rule and divider on** | switch on both after the 100-day check | Section 4.1 XP rows; reclass counts | **Yes** |
| **T12 The page** | the monster card (categories, exclusive mark, level skills), the fight screen's monster rows, the hunt's warning text | Page tests; a look at 1280 and 1024 (desktop only) | No |
| **T13 Final bar** | the stage table, brood targets, geared parties of each class, the 100-day run on 3 seeds; results into this document and the GAME_PLAN row | Section 4.1 | Final re-pin |
| **T14 The permanent dungeon (last)** | 14a: line-monster rooms in the dungeon maker (`line`, `stage`, `level` on `Room`, the foe built by `wild._template`, theme pools by rank). 14b: the chain (`perpetual.py`): floor config, weekly theme roll, floors built at entry, the between-tier question, retreat and fall resets, the daily limit, the per-person weekly clear counts and the reward falloff, the coin reserve, `world.proving`. 14c: the entrance place and the page (floor list with rank, theme, level, clears and reward share; the in-run rank and theme; the loot panel). 14d: format 11 | The floor ranks and themes by week; retreat refused inside a tier and allowed between; a fall and a retreat restart at floor 1; a second entry on the same day refused, allowed the next day; the reward share by clear count and its weekly reset; a CPU never enters (a world with a CPU party and no player makes no Halls); a floor's foes are line stages at its level; the coin reserve holds and invariants pass; old save loads; the page (floor list, loot panel) looked at at 1280 and 1024 | No (format 11 only) |
| **T5e The money stays in circulation** | `money.spend`: a realm cost (`wealth` levers: levy, muster and the rest; enchanting; enhancing; a recruit's pay; the town's improvements) is paid to the settlement that collects there, the crafter, the recruit or the town's builders instead of burned; config `economy.circulate`. Public spending kept at 0.1 (measured). **Built, section 13** | `tests/test_circulation.py` (12); the 100-day trace on 3 seeds, and public spending at 0.02 and 0 | **Yes** (age unmoved; dungeon and LOD re-pinned) |

What can run at once: T1, T2 and T4 together; T3 before T5; T6 after T3, T4 and T5; T7 any time after T3; T8 after T6 and T7; T10 after T5 (so it
sees the new stages) and is the most important step, so I would build it **before T6** for a first look at what the brood does if Daryl wants
the danger early. T11 last. **T14 is built last of all**, after the final bar, because its floors are made of the new stages; T14a (line monsters in rooms) could be built earlier if T5 and T6 are done, but nothing needs it before T14.

## 6. Decisions for Daryl

| # | Question | Recommendation |
|---|---|---|
| D1 | The brood has no action that fights it. Do we add `assault` and a target (3.7), and may the Crown lose a region? | **Yes**, behind `brood.assault.enabled`, measured with it off and on first. The Crown may lose at most one border region in a 100-day run, in one seed of three, and the realm score must stay at or above +30. The target table is 3.7. If you would rather the brood only take travellers and the land stay safe, we raise `ambush_travellers` deaths instead and keep the regions fixed |
| D2 | Do stage levels move onto the ladder, and do we add a rank above A? | **Approved (Daryl, 2026-12-20, "use the higher numbers"). Move them**: E 5, D 12, C 22, B 35, A 50 (the ladder itself; corrected from E 5, D 10, C 18, B 28, A 40 after the re-measure, see 2.2); mythic stages at 60, 80 and 100 on four or five lines. **No new rank letter**: the level tells a level 40 wyrm from a level 80 one, and "tier" for XP is a separate level table (3.8) |
| D3 | How much engine for monster identity, and what happens to the "10 skills a line" draft? | 2 to 6 skills a stage, none under 5%, level-gated skills (3.2). Build only **phase** and **summon**; leave grab and swallow for the trees. Retire the 10-skill rule |
| D4 | Categories and mutation pools: is the table in 3.3 right, and do a category's grades replace the single `brood_spawn` stat shape? | Yes to both: the approved table, one grade record per category with a per-line override; three pools with at most one general part per evolution (3.4). Cost: every foe's stats move once (T3), measured on its own |
| D5 | New lines: bird as a branch of the evil chicken, dragon (the wyrm can branch to the baby dragon), two ape branches; angels wait for G16 | As written in 3.5. If you want the wyrm to stay a serpent, the baby dragon starts at the far band as its own spawn |
| D6 | The XP rule: tiers by level, a whole level (one fight's cap) only from a tier above, 35% same tier, 10% one below, 2% lower, compared on **total level**, and it replaces the rating multipliers and the 4-level gap rule | Yes (3.8). Starting numbers are mine; the XP rows of 4.1 are how they are tuned |
| D7 | Coin keeping pace: drops by tier priced up, paid by treasuries, no minted coin | Yes (3.9). The alternative (a coin drop per kill) prints money into a closed economy and would need a matching sink |
| D8 | Total level: derived from `class_history`, the XP divider `1 + total/200`, foe level for a reclassed character from total level, reclass cap and lowered death chance kept until the check | Yes, as 3.10. Divider off until T11 |
| D9 | Old saves | No migration and no format bump; an old save keeps its old monsters. Only a stored new field would change that |
| D10 | The Halls' floors use **line monsters**, not the flat stats in `dungeons.yaml` | Yes, for the Halls only (T14a). A room may name `line/stage` and carries a level; every other dungeon keeps its flat numbers until a later step moves them. The 3.8 dungeon XP rule applies to both |
| D11 | Coin in the Halls: all coin is backed by power, and the Halls have no god | A named, capped source: the Halls mint at most `perpetual.coin_per_week` per person-week into the player's purse, recorded in the ledger as "Proving Halls", and the invariant check allows that one source. The alternative (a god's reserve topped from the dungeon god each week) ties the tool to god power that is not there in a world that has spent it |
| D12 | Reward falloff: counted per person or per floor for everyone, and the numbers | **Per person** (it is the farming guard): clears this week 1, 2, 3, ... pay 1.0, 0.8, 0.6, 0.45, 0.3, 0.2, 0.1 of XP, chests and coin; the weekly reset sets the count to 0. The numbers are config |
| D13 | Who may go in: a rank gate like other dungeons (a party's rank must reach the dungeon's), or none | **None.** You reach floor 5 only by clearing 1 to 4 and may leave at each tier, so the rank gate would only stop Daryl testing; the floor list shows the foe level so a low party is not surprised |
| D14 | Does anything persist between entries (a checkpoint at the last tier cleared), and can Daryl start high to test a monster? | **No checkpoint**: every entry starts at floor 1, as he asked. For testing: `perpetual.entries_per_day` 0 turns the daily limit off, and **with the god's view on (`--god` or WORLDGOD_GOD=1, `knowledge.god()`) the floor list gets a "start at floor N" choice** (a dev-only start; the run is otherwise the same, and its record says it was a test start). Cheap: one argument on the entry call, honoured only when `knowledge.god()` is true |
| D15 | CPU casters never spend their spell picks (found in T0, 2.2). Fix it in G12? | **Yes (approved by the coordinator, 2026-12-20: a bug, fix it now as its own step). Done: see the checkpoint 3 log.** A computer-played caster now spends its picks when it learns the book and when it levels (`spells.spend_picks`, called at the end of `skills.learn`): each spell pick goes to a spell it can cast now, of the kind it has least of against damage 2, heal 1, buff 1, debuff 1, cleanse 0.5 (so a book of two gives a damage spell and a heal where its lists have one), and the strongest of that kind; a focus pick goes to its strongest damage spell that can take more, then the next. A player's picks are untouched (they wait for an answer). |
| D16 | Computer-played casters: after D15 the world still ends up with almost none (found on the caster check, 4.3). The recruitment of new adventurers counts the realm's villagers by class, and every villager takes up another class at the guild desk in the first two days, so no adventurer ever enters. Fix it? | **Yes, as a small step of its own (not part of G12's monster work)**: count the people the ratio is about by caste or by "has not taken a basic class" (or simply the population), not by `cls == villager`. Then new adventurers (conjurers a fifth of them: `adventurers.classes`) enter as the ratio says, and the world has casters again. It moves the age, the 100-day numbers and the LOD digest, so it needs its own 100-day check. **Declined by Daryl (2026-12-20): leave the recruitment rule as it is** (it keeps the computer parties from taking every dungeon from the human players; new adventurers stay tied to the adventurers in the realm). The cause turned out to be something else: see section 10 (the militia draft, not the guild desk) |
| D17 | The realm's militia draft (`recruit_commoner`) takes 231 villagers to 5 in two days; they are who farm, so the realm has no workers, and recruitment of adventurers (which counts villagers) stops (section 10.3). Limit it? | **Yes: set `militia.keep_commoners` to 0.3** (the switch is built and off; measured on 3 seeds in 10.4: twice the computer expeditions, adventurers 14 to 19 at day 100, fewer deaths). **Superseded by T5c (section 11): the draft is now driven by need, so the floor can stay 0.** Separately, the day 7 famine is 161 people with no coin: its own small step |

## 7. What I did not verify

- I read the brood's behaviour from 100-day runs and the event log. I did **not** classify all 739 deaths by killer, so "about 0 people killed by the
  brood" is from the death-cause text (the 67 that name a brood creature, of which I read eight, were brood creatures falling) and from there being
  no battle; a kill by `ambush_travellers` that is worded another way would be missed.
- The stage table uses `build_monster` (stage at its requirement level) and `wild._build_template` (any level) with a party of the same four
  classes, one rows setting (on), 30 to 60 fights a cell, no healing items, no ability choices by a player; the CPU's fight AI decides. A different
  party shape (two healers, a ranged party) will move the numbers; the targets are stated for this one.
- "Geared" in 2.2 is grade C iron plus four armour pieces and, in 2.1, the grade A mythril comparison for two classes. I did not run the
  whole class by class table against the new monsters (T13).
- I did not test the target numbers: 0.25 to 0.35 power ratio, 2 to 6 battles, 15 deaths are a proposal from what the roster looks like, not from
  running an assault. They are what T10 sets out to hit and should be changed by what it finds.
- The stage ladder of 3.1 is the interpolation of four re-levelled fights each (an even fight is a foe at 1.0 to 1.4 times the party's level, the corrected ladder); the exact levels
  will be set at T5 from the table, not from this document.
- I did not read all of `dungeons.yaml`'s themes or the boss mutation families, and the dungeon half of the XP rule (3.8) is designed from
  `expedition.py`'s pooled XP, not from running it.
- `row_of` returning front for every monster is from reading `combat.py` and `monsters.yaml` (no `row` key); I did not run a fight to see it.
- The reclass numbers (peak per class, total level as a sum) come from `progression.py` and `character.py`; I did not run a reclass chain to see
  `class_history` after a return to a class.
- **T14 is designed from reading `dungeon.py`, `dungeon_ops.py`, `dungeon_choices.py`, `expedition.py`, `instance.py` and `starter.py`, not from running anything.** Not checked: how to add an entrance place in the capital (places, `locations`, and whether a place can open a flow like the guild's); whether `expedition.run` can be called floor by floor inside one `finish_run` and keep the seated player's questions in order; whether the retreat-off rule of a castle can be set from the start room; how a line-monster foe reaches the fight screen and the loot and XP code that read `Room.loot` and `Room.xp`; the invariant check for the one unbacked coin source.
- I have not touched the page (T12), the designer's Monster line tab (`designer.py`, `monster_builder.py`), or `codex.py`; all three read the
  stage format and will need the new keys (`categories`, `row`, skill `level`, mutation `pool`).

## 8. Approvals (Daryl, 2026-12-20)

- **D1 to D9 approved as recommended** (section 6). **D2 then re-approved with the higher numbers** (E 5, D 12, C 22, B 35, A 50, mythic stages at 60, 80 and 100), 2026-12-20, after the measurement of 2.2 showed the first numbers too low. **D15** (casters spend their picks) was decided by the coordinator as a bug fix and built.
- **The permanent dungeon** (3.12, T14): "Let's do the permanent dungeon at the end of G12 once we have the new monsters to fill it, it should serve to help me test fights against different monster types/levels. I'll need to test the loot drops as well." The suggestions were accepted "with the added caveat that an individual can only enter the dungeon 1/day to reduce the farming". The shape (12 floors F, F, E, E, D, D, C, C, B, B, A, A; retreat only between tiers; a retreat or a fall restarts at the first floor; the week rolls each floor's theme; monsters repopulate between runs; players only, their party may come along; reward falloff on floors cleared many times this week, reset weekly, numbers in config; each floor shows its rank and theme; loot visible) is the coordinator's brief of the same day. **D10 to D14 are not yet decided.**

## 9. Build log

**Checkpoint 1: T0, T1 and T2 (2026-12-20, uncommitted).** No digest moves; both XP switches ship off.

- **T0 Baselines and instruments.** `tests/balance/g12_baseline.py` (subcommands `stages`, `levels`, `brood`, `xp`, `kits`; the three kits `starter`, `shop`
  (grade C iron plus helmet, gauntlets, greaves, boots) and `end` (grade A mythril)). Baselines kept next to the `after_g11_*` files: `before_g12_stages.txt`
  (59 stages, three foes against a geared party of four at levels 10, 30 and 50, in all three kits), `before_g12_levels.txt` (stages re-built at higher levels),
  `before_g12_xp.txt`, `before_g12_kits.txt`, and `before_g12_brood_{demo,alpha,beta}.json` (100 days: roster by stage, power against the Crown, battles,
  deaths, treasuries, top units, and the shop-kit fights). The brood runs reproduce section 2.1 exactly (demo: 39 members, ratio 0.116, 0 battles, 739
  deaths of which 67 name a brood creature), so the figures there are repeatable. Test: `tests/test_g12_baseline.py` (6). **Noise:** 30 fights a cell is
  plus or minus 15 points at the middle of the range (two runs of the same cell, with different seeds, differed by up to 13); the final bar should use 100.
  Found while building it: a conjurer's `attack` does not change with the grade or material of its focus (21.3 at level 30 in all three kits), so the "geared"
  comparison says nothing about casters through that column; spell damage may take it from somewhere else. I did not chase it.
- **T1 Total level and the divider.** `character.total_level` (derived from `class_history`, nothing stored), `xp_rules.divider`, and the division in
  `cycle._grant_xp` (so every route to experience is covered, and `levelup.note_before` sees the divided amount). Config block `xp` (`total_level_divider`
  off, `per` 200).
- **T2 Tier table and the XP rule.** `xp_rules.py` (tiers 1, 5, 12, 22, 35, 50, 70, 85; shares 1.0 above, 0.35 same, 0.10 one below, 0.02 lower; cap one
  level a fight); `wild.kill_xp` and a new `wild.fight_xp` (the encounter's pooled pay, capped), and the dungeon kill accounting in `expedition.run`; a flat dungeon
  monster's tier is the higher of its dungeon rank and `xp.tier_rule.rank_level`. Behind `xp.tier_rule.enabled` (off). Tests: `tests/test_g12_xp.py` (10).
  Not done: a line-monster room's own level (comes with T14a); the boss pays like any foe of the floor (no extra tier).
- **Checks:** full suite with RUN_SLOW=1 (224 files): everything passes except the two known failures (`test_adventuring` and `test_subsidy`, the full-age ledger tests, failing before G12). The four digests did not move.

**Checkpoint 2: T3 and T4 (2026-12-20, uncommitted).**

- **Instrument corrected first.** The party's casters had never cast (see 2.2 and D15). `g12_baseline.party` now spends the conjurer's and warder's spell and focus picks
  (`learn_spells`), and the baselines `before_g12_stages.txt`, `before_g12_levels.txt` and `before_g12_brood_*.json` were run again; sections 1, 2.1, 2.2, 3.1, 3.7 and D2 are
  rewritten to those numbers. The conjurer's `attack` not growing with its focus is by design (2.2), not a bug.
- **T3 Categories and grades.** `config monsters.categories` (monstrosity, beast, undead, ooze, elemental, dragon, aberration, divine, each with a grade for every stat);
  `categories:` on all 23 lines (the approved table) and on the serpent line's great serpent and wyrm (dragon, beast); `monsters.categories_of`, `growth_class`,
  `person_growth_class`; `character.advance` grows a line monster on its first category's grades, and `wild._build_template` builds a creature on its stage's;
  `monsters.problems` rejects an unknown category. Monstrosity is the old brood_spawn shape, so the brood's own stats do not move. **No digest moved** (the plan said
  they would; the wild digest does not read a creature's stats): age, dungeon, LOD and wild all hold, CPython and PyPy. 19 of the 59 stages moved (hp and attack by a few
  points at their level-16-or-lower stage levels); the real change shows in what a hunt builds at the hunter's level: at level 50, an ooze or an undead has about 270
  hit points and 14 to 17 attack, a beast 166 and 31, a dragon (the wyrm) 219 and 55, against a monstrosity's 199 and 31. The grades are a first set, not tuned: the
  low-attack categories (ooze, undead, elemental, aberration) lose to nobody at their own level until T6 gives them skills. Page chip: with T12.
- **T4 Skills that come with level, and phase and summon.** A stage skill may carry `level: N` (`monsters.merge_into_skills`, `teach_stage`, `learn_level_skills`; taught on
  level-up in `character.advance`, and in `wild._build_template` for a creature built at a level). A skill with a `phase: {below, status, ability, text}` gives a fighter a phase
  (`Combatant.phases`, read in `combatant_of_person`): the first time its hit points fall to `below` of its best it gains the status and the ability, once a fight. An ability of
  kind `summon` (`summon: {kind, count, level_share}`, a wild kind) calls creatures onto the caller's side: at most `combat.summon.per_summoner` 2 standing, a side of at most `side_max`
  6, never by a summoned creature; they are not in the result, and the tape writes a `summon` event (the page draws it in T12). `content.validate_content` and
  `monsters.problems` check the new keys. No content uses them yet (T6). Tests: `tests/test_g12_skills.py` (16).
- **Checks.** Full suite, RUN_SLOW=1, 224 files: everything passes except the two known failures (`test_adventuring`, `test_subsidy`) and one test that the T3 stats moved: `test_encounters::test_a_trip_that_meets_something_fights_it_on_the_beat_and_goes_on`. Its seeded trip used to end beaten; with the spirit line now undead and aberration the hero flees ("flees back the way they came", which leaves them on a road zone with no trip, as designed), and the test's end-state check did not list that. The check now accepts fled and waiting on the wheel; the test passes (17 of 17). The four digests did not move.

**Checkpoint 3: D15, CPU casters spend their picks (2026-12-20, uncommitted).**

- **The change.** `spells.spend_picks(world, person, content)` and a call at the end of `skills.learn` for a person nobody controls. Spell picks: only spells the class may learn and the person can cast now (a pick with nothing castable waits for the next level-up, which calls `learn` again); the kind the person has least of against `KIND_SHARE` (damage 2, heal 1, buff 1, debuff 1, cleanse 0.5), ties by kind order, then the strongest by scale, then id (deterministic, no dice). Focus picks: the strongest damage spell that can take more focus and is castable, then the next, up to `spells.max_focus`. At world start the eight book holders (seven conjurers and a spellblade in `demo`) now know two spells (conjurer: flame bolt and mend touch; warder: hex script and warding touch; enchanter: a buff and a debuff, having no damage spell; spellblade: spellblade flare and mend touch), where before they held two unspent picks. A player's character is still offered its picks, not given them.
- **Tests.** `tests/test_cpu_spells.py` (6). Five older tests built a CPU person with `creation.build` and expected an empty book, so `make` in `test_spells.py` and `test_spellbooks.py` now blanks the book (`known_spells`, `focus`, the picks) after building. One test moved for a real reason: `test_expeditions::test_a_party_that_is_wiped_leaves_the_dungeon_open` sends the first two combat people of a region (two conjurers) into a dungeon of rank E, and at level 4 they now cast and none of 25 seeded runs is wiped (before, some were); at level 3 two are, at level 2 four, so the test uses level 2. This is the fix doing what it should: a computer-played conjurer is a much stronger fighter in a dungeon than it was.
- **100 days, 3 seeds, against `after_g11_shop_100_*`** (`compare.py`, every G10 tolerance): 30 of 30 checks pass, and every number is equal to the baseline's to the last digit (population at day 100 581, 565, 598; famine events 56, 56, 58; deaths per day 7.58, 9.90, 8.39; brood treasury 358, 373.2, 301.7; coin burned and minted equal), as is every row of the JSON except the seconds. **The world's own fights are not moved because the world has almost no casters to move them:** of the eight book holders at the start of `demo` (seven conjurers and a spellblade), one still has a spell book on day 10 and on day 30 (a computer person reclasses out of the conjurer line at the guild desk, which forgets the book), (I did not count whether others take the line up later); so the fights the age runs (adventuring, expeditions, battles) had no caster in them to cast, in the days measured. The benefit of the fix is therefore for a caster that stays one: a party the player makes up and the baselines. **The four digests did not move**, CPython and PyPy (age, dungeon, LOD, wild), because no fight the age's first 30 beats hold has a caster in it that picks a spell.
- **The G12 instruments hold.** The baseline party's conjurer and warder now get their spells from the engine and not from the instrument (`learn_spells` is gone from `g12_baseline.py`); the engine picks a damage spell and a heal, where the instrument had picked two damage spells (flame bolt and ice shard; hex script and rune ward). Rerun on the code before T3, the stage table (59 rows by 9 kits and levels) and the level table are equal to the committed `before_g12_stages.txt` and `before_g12_levels.txt`, and the brood files `before_g12_brood_*.json` (rerun on the current tree) are equal to the committed ones: the second spell is never what decides one of those fights (the strongest spell is cast while mana lasts, and a heal waits for an ally below `combat.heal_below`), so nothing in section 2 or 3 needs rewriting. **Not verified:** a long fight where a party of four fights five or more foes and mana does not run out (the caster's second spell may matter there); the world with a player in a long age.
- **Checks.** Full suite, RUN_SLOW=1, 226 files: everything passes except the two known failures (`test_adventuring`, `test_subsidy`) and the one test above, now fixed (re-run: passes). Digests: age, dungeon, LOD and wild did not move (`test_determinism_pypy`, `test_determinism_lod` pass; CPython not re-run).

**Checkpoint 4: T5, levels onto the ladder (2026-12-20, uncommitted).**

- **Levels.** Every stage that asks a level now asks its rating's ladder level: `config monsters.ladder` F 1, E 5, D 12, C 22, B 35, A 50 (`content/monsters.yaml`: 40 requirements moved: 4 E stages from 2 to 5, 12 D from 3 or 4 to 12, 9 C from 6 to 8 to 22, 10 B from 9 to 11 to 35, 5 A from 16 to 50). **A line's first stage keeps asking none (level 1)**, so the zombie, skeleton, worm, the three E slimes and the rest of the E first stages are still met from level 1: a level 1 to 4 character would otherwise meet only the spirit and the blue slime. `monsters.problems` rejects a stage whose level is not its rating's (a rating A stage may also take `config monsters.mythic_levels` [60, 80, 100]). `wild.min_level` follows with no change of code: a D entry is on offer from level 12 (the near band's wisp, the mid band's adder, stalking cat, lurker and cockatrice), the C sabre cat from 22, the B far stages from 35 and the A far stages (wyrm, dire cat, primal elemental) from 50. Levels 1 to 11 therefore meet the near band only (spirit, the five slimes' near entries); the mid band opens at 12 and the far at 35. That is thin until T8 adds lines, and it is what the ladder says.
- **Mythic stages begin.** `marrow_brood/brood_sovereign` (A, level 60, after the queen's guard) and `elemental_line/elemental_sovereign` (A, level 80, after the primal elemental), each with a passive or an active, an action and a requires block; T6 gives them their real skills. No wild entry: a primal elemental line that has grown a whole stage sends the sovereign as a surprise at the hunter's level, as any line sends its next stage. The elder dragon (100) and the Monkey King (80) are T8.
- **Growth trimmed.** Every stage `growth` value is a third of what it was (rounded, at least 1: 229 points became 75).
- **Two levers for putting a stage at an even fight, both new.** (1) `config monsters.categories.<id>.scale` multiplies every grade rate of a category (character.grow takes a number for a grade as well as a letter): monstrosity 1.6, beast 1.3, undead 2.25, elemental 1.3, dragon 1.1, ooze 1.0. (2) A stage's own `scale` (monsters.yaml; `monsters.growth_class` multiplies the two) for the 36 D, C, B and A stages, found by bisection to an even fight; it runs from 0.61 (the brood sovereign) and 0.63 to 0.67 (primal elemental, queen's guard, ant queen) to 1.9 (silk spinner). The pattern is the finding: **a rating A stage needs a scale of 0.6 to 0.85 and a D stage 1.0 to 1.2**, because the later stages carry more of what is not growth: armour, three parts an evolution (T7 reworks them) and stronger skills (T6). Both scales are tuning that T6 and T7 will move again; they are not the final shape. A stage's scale applies to the stats a creature is *built* with (a hunt's creature, the stage table) and to the levels a brood member gains while it is at that stage.
- **The table** (`tests/balance/after_g12_t5_ladder.txt`; `g12_baseline.py ladder`: three of the stage built at its ladder level against the four-person party of that level in the starter, shop and end kit, 30 fights a cell). **Shop kit, D to A: 34 of 40 stages are inside 50% plus or minus 15** (35 to 65): by rating, the mean win is D 51, C 64, B 59, A 53; F 48; E 92 (the E stages are the introduction, built at level 5 and meant to be easy). Outside the band: the four slimes of C and B rank (black, white, silver, gold: 100%, all four; they are slow, so they hit at the 0.4 floor, and no stat scale reaches them: T6 gives them a hitting skill), the primal elemental (67%) and the stalker ambusher (73%). Cells are noisy (30 fights, and a cliff in the win rate: a change of 0.1 in a stage's scale moved the great serpent from 23% to 83%).
- **What it does to the brood** (`after_g12_t5_brood_{demo,alpha,beta}.json` against `before_g12_brood_*`). The brood now **cannot evolve past warrior**: a spitter needs level 22 and its members' mean level is 14 to 15 (the top ones are level 23 to 31, but those are the queen and her guardians). Stage mix at day 100, demo: before 12 guardians, 12 spitters, 6 warriors and 4 drones; after **24 warriors**, 9 larvae and 2 drones, none higher; the same on alpha and beta. Members 40 to 41 (was 39 to 41), mean level 14.3 to 14.9 (was 14.2 to 14.7), power ratio to the Crown 0.109 to 0.121 (was 0.112 to 0.123), no battles and no region lost, as before. **Against a geared party the top six are weaker than they were**: the party wins 40, 70 and 63% at level 30 (was 3, 0 and 0%) and 100% at level 40 (was 57, 67 and 27%), and the top three still lose to level 30 (party 100%, as before) and level 20 (73 to 77%). This is the cost of the ladder with the brood's XP pace unchanged, and it is the opposite of what 3.7 wants; T10 (the brood's XP pace and `assault`) is where the brood gets its threat back, and I would build it before T6 as the plan allows (D1) if you want to see the brood dangerous soon. "Deaths naming the brood" fell from 67 to 88 per run to 2 to 6 because there are no guardians or spitters left to be named.
- **100 days, 3 seeds, against `after_g11_shop_100_*`** (`compare.py`): population at day 100 581, 566, 599 (baseline 581, 565, 598), famine events 56, 56, 58 (equal), deaths per day 7.46, 9.79, 8.29 (7.58, 9.90, 8.39), brood treasury 360, 358.6, 305.8 (358, 373.2, 301.7), coin burned and minted within 1% and the action mix within 0.1 point: 27 of 30 checks pass and the three that fail are `seconds per warm day` (15 against 5), which is the machine: the three runs shared it with eleven other jobs (the quiet D15 run of the same code base was 3.7 to 3.8). Not re-run on a quiet machine.
- **Digests.** The age, dungeon and wild digests did not move (CPython and PyPy). The **LOD digest moved** `d82ed48fa5ac803a` to `27b0c5068088f02c` (the brood evolves, grows and fights on other numbers over its 240 beats); CPython 3.13 and PyPy agree on the new one and it is pinned in `tests/test_determinism_lod.py`.
- **Tests.** `tests/test_g12_ladder.py` (8): the ladder numbers, every stage on it or a first stage, an off-ladder stage and a bad scale are problems, the mythic stages, a wild entry from its stage's level, scale multiplies growth, a numeric grade, growth at most 4, four stages of different categories in a fight that can go either way. Changed for the new levels: `test_wild_fights` (six tests: the bands open at 12 and 35, a rank A entry waits for level 50, the primal elemental has a next stage), `test_wild_groups` and `test_wild_balance` (hunters at levels 12 to 35; `tests/playtest/wild_hunt_balance.py` measures at the ladder's levels), `test_g12_skills` (monstrosity is the old shape times its scale; the phase test uses a party that can bring a stronger foe down), `test_g12_baseline` (the queen's guard is level 50), `test_designer` (the ladder check skips a stage with no rating).

- **Checks.** Full suite, RUN_SLOW=1, 227 files: everything passes except the two known failures (`test_adventuring`, `test_subsidy`). The age, dungeon and wild digests held; the LOD digest is re-pinned (above).

**Checkpoint 5: T6, the monster skills (2026-12-21, uncommitted; the whole account is section 14).**

- **Skills.** 61 stages, 231 skills (was 239; 138 actives, 86 passives, 7 phases; 2 to 6 on every stage, was 1 to 11), one signature active a stage from a list of verbs no other skill shares, 22 level skills, 5 summoners, 7 half-health phases; the two mythic stages have their real skills. **121 passives under 5% went: 53 merged into a same-key passive on their stage, 68 deleted.**
- **Engine.** A summon may name a line stage; a summon with a `scale` is chosen like an attack (queens now summon); `monsters.derived_row` and `stage_row` (a back row by the G11 rule, 17 stages); `monsters.problems` checks rows and signatures.
- **Ladder.** Shop kit, D to A: 40 of 40 inside 35 to 65% (was 34 of 40); the four C and B slimes 50 to 60% (were 100%). 40 stage scales moved (`tests/balance/g12_t6_scales.json`). The brood: stage mix and members as in T5; its six strongest are old class monsters with no T6 skills (T10).
- **Digests.** Age `d3d61287fe23bed5` and LOD `e47470070481e89c` re-pinned; dungeon and wild held. Full suite: only the known `test_adventuring`. 3 older test files changed (14.7).


**Checkpoint 6: T7, mutation pools and body slots (2026-12-21, uncommitted; the whole account is section 15).**

- **Body.** Slots are data: `config monsters.categories.<id>.slots`, a line's own `slots`, `monsters.universal_slots` (`trait`, where a general part goes) and the slots a part grants (`grants_slot`). `MUTATION_SLOTS` is only the fallback. A creature's slot list is `monsters.slots_of`.
- **Parts.** 176 (was 94): 12 general, 141 category, 23 exclusive; every one has a `pool`, a slot of its pool and a tier. `mutation_problems` checks all of it.
- **Draw.** 3 parts an evolution, at most one general, tiers by rating (F and E 1, D and C 2, B and A 3), the first draw of a computer's evolution is the stage's exclusive part if it has one. The per-person stream is the one it was. A new **specimen** stream gives a hunt, a dungeon room and the ladder the typical parts of a stage, the same in every world.
- **Ladder.** Shop kit, D to A: 40 of 40 inside 35 to 65% (22 were outside with random parts, 18 with the specimen parts, before 24 stage scales were re-fitted). 24 scales moved (`tests/balance/g12_t7_scales.json`).
- **Digests.** Age, dungeon, LOD and wild **did not move** (CPython 3.13 and PyPy): the 30-beat age and the scripted rank F dungeon grow no part from the new pools, and the LOD day does not reach an evolution. Nothing re-pinned.
- **Tests.** `tests/test_g12_t7.py` (56). Full suite: see 15.9.

**The caster check (asked with T5; 2026-12-20, read only, nothing changed).** Spell-book holders over 100 days on three seeds (a script that counted, each day, who has a book, who died, who changed class): **8 to 11 at the start, the same on days 1 to 6, 1 from day 7 to day 100 on all three seeds** (the one left is the level 30 spellblade). It is not the guild desk and not reclassing (nobody left a caster class alive; none appeared in `left`). It is two things. (1) **Death on day 7**: the first weekly food check starves a third of the Capital (100 of 321 people on demo; 44 of the day's 46 deaths are "starved in the famine in Capital"), and 47 of the realm's 51 adventurers, all ten conjurers among them, live in the Capital: 41 of the 51 die that day (swordsmen 18 to 5, pikemen 14 to 5, priests 6 to 0, nobles 3 to 0, conjurers 10 to 0). The same famine is in the G11 baselines (56 famine events in 100 days). (2) **Nothing replaces them**: `recruitment.deficit` is `0.2 x villagers (by class) - adventurers`, and the villager count falls from 142 on day 1 to 2 on day 2 and 0 to 4 after (**this was first put down to the guild desk; section 10 shows it is the realm's militia draft, not the desk**); the deficit is negative for the rest of the age and not one adventurer enters (the three that did were on day 1). So the class that the plan counts on for a mixed party is gone from the world by day 7, and so are most of the priests and nobles. (In 100 days a few martial classes appear from reclassing, e.g. a brawler on day 27.) The wild and the dungeons are not affected (a creature is built at the hunter's level, a player's party has what the player picks); it matters for the computer parties in the age's dungeons and for the realm's strength. The fix is D16. A smaller question for later: the day 7 famine kills the adventurers of the Capital, which is the age's own pre-existing behaviour and not touched here.


## 10. CPU class choice (asked 2026-12-20, built 2026-12-21, committed d6b6c1d)

Daryl's concern: "it sounds like every villager is classing into adventurer classes", behind the adventurer drought (D16) and the day 7 famine, and the wish that more people choose labour classes such as farmer. The step as asked: stop the uniform pick over every affordable class, give the choice weights, slow its pace, leave `recruitment.deficit` alone (D16 declined). It is built (10.2). **Measuring it showed the premise is wrong**: the guild desk is not what empties the villagers (10.3). The step therefore changes almost nothing by itself, and the real cause has a switch ready, off, waiting for a decision (10.4).

### 10.1 What the CPU did before

`train_with` scored the same for every class on offer (knowledge 1.0, power 0.5, risk 0.2) and `reclass.options` listed every class a person qualified for and could pay for, so the class taken was a pick by noise, from the 10 martial and 14 noble basic classes a villager can reach (the laborer trades need villager level 6 to 21). Nothing made a person settle first.

### 10.2 What was built (`class_choice.py`, config `class_choice`, `tests/test_cpu_class_choice.py`)

- **Settle first.** `min_days_in_class` 10 (a start class counts from beat 0; `person.class_since`, set by `change_class`), `min_levels_in_class` 0.
- **Only some think of it.** `restless_share` 0.25 of people, drawn once for life from the person's own stream; a restless, settled person thinks of it on a day with chance `consider_chance` 0.06 (a draw for that person and that day, so asking twice gives the same answer).
- **Comfortable coin.** The fee times `coin_margin` 3 plus `coin_reserve` 20, so a lesson never leaves them unable to eat.
- **One class, by weight** (the person's own stream for the day, never the shared dice): `line_bonus` 6 for a next step of their line, `caste_stay` 2 for another class of their caste; times **taste** (most people prefer a safe trade: laborer 3, noble 1, combat 0.1; only the bold, `bold_share` 0.15 drawn for life, and fighters already, take a martial class: combat 5, laborer 0.5, noble 1); times **need** (food in store under 20 days across the realm lifts farmer, hunter and innkeeper by 4; fighters under 6% of people lift the basic combat classes by 3); times **fit** (the class's grade rates against the person's best stats, 0.5 to 2). A level 30 villager with food short weighs farmer at 12, against about 1 for a noble class: it leans to the trade that feeds the realm.
- `train_with`'s gains lowered to knowledge 0.5, power 0.2 (from 1.0, 0.5). The rule is a switch (`class_choice.enabled`); with it off the old list is used. A player's desk list is not touched.
- Tests: 19 in `tests/test_cpu_class_choice.py` (settling by days and by levels, the reset on a change, comfort, the gates in `reclass.options`, one class and the same all day, the person's own stream, taste, line weight, need, fit, off equals old, a player's list unchanged, the militia floor). Two older tests that were about the desk's own rules (`test_progression`, `test_cpu_scope_kinds`) switch the rule off for the check.

### 10.3 What the measure showed (100 days, three seeds, `tests/balance/class_report.py`)

Census by caste: "villager" is the class villager apart from the laborer trades. Files: `before_g12_classchoice_*.json` (T5 code), `after_g12_classchoice_*.json`.

| Day 2 (demo / alpha / beta) | villager | noble | combat | adventurers |
|---|---|---|---|---|
| before | 2 / 0 / 0 | 53 / 53 / 52 | 475 / 477 / 478 | 50 / 50 / 50 |
| after the class choice | 5 / 0 / 1 | 53 / 53 / 52 | 472 / 477 / 477 | 50 / 50 / 50 |

| Over 100 days (demo / alpha / beta) | before | after the class choice |
|---|---|---|
| class changes at the desk | 25 / 15 / 24 | 24 / 6 / 22 |
| day 7: starved on day 8 | 44 / 45 / 50 | 44 / 42 / 48 |
| adventurers on day 7 | 10 / 16 / 9 | 10 / 14 / 8 |
| adventurers on day 100 | 5 / 13 / 11 | 7 / 14 / 7 |
| spell-book holders, day 7 and later | 1 / 1 / 1 | 1 / 1 / 1 |
| computer expeditions in 100 days | 12 / 12 / 9 | 15 / 15 / 17 |

**The desk is not where the villagers go.** Over the whole 100 days only 15 to 25 people change class at the desk, before and after. The villagers are lost on days 1 and 2 to **the realm's militia draft**: the action `recruit_commoner` (soldiers "take X into the ranks") sets a commoner villager's class to pikeman, and on the demo seed there are 147 and then 254 such actions on days 1 and 2 (the event lines say so; about half are refused), and the 231 villagers fall to 146 after day 1 and to 5 after day 2. The villagers are who farm, mine and fish. (The caster check of section 9 and D16 put this down to the desk; that was wrong. The desk gives 2 and 1 class events on those days, at HEAD as well.) The old rule was never the flood either: with the draft held back (10.4), the old uniform rule gives 36 / 20 / 31 desk changes and the new one 38 / 24 / 28; most villagers have no coin for the fee.

**The day 7 famine is about coin, not food.** At the first weekly tick (demo) there is 5769 food in store against 4578 needed, and 161 people are unfed because they have **0 coin** to buy it (the food is bought with coin, `treasury.buy_food`): swordsmen 52, shieldwall 13, pikemen 12, conjurers 10, courtiers 9, halberdiers 9. Only the Capital passes `famine_threshold` (100 unfed of 321, over 15%), so only it starves (other regions have 19 to 23 unfed and no famine). It is the same with the draft held back, and not touched by this step.

Gates held: the 100-day harness against the T5 runs: 29 of 30 checks pass (population 579 / 568 / 609 against 581 / 566 / 599, famine 56 / 56 / 63 against 56 / 56 / 58, deaths per day 7.90 / 9.33 / 8.33 against 7.46 / 9.79 / 8.29 (demo / alpha / beta); the one miss is the brood treasury on beta, 305.8 to 412.6, which the brood's own draws move). Digests re-pinned (CPython 3.13 and PyPy agree): age `10ab6c923e28c3be` to `13d96a32ab85e3e0`, scripted dungeon `b2a5ce18f65f0c5c` to `32f2872c762547a6` (still clears, enters at beat 792), LOD day `27b0c5068088f02c` to `a175b997fd04f3cc`; the wild digest did not move.

### 10.4 The militia draft (built, off; needs Daryl's decision)

`recruit_commoner` has no limit except the realm's treasury covering ten cycles of payroll. A switch is in: config `militia.keep_commoners` (default 0.0: no limit, as it was; `roster.draft_open`, used where the candidates are listed (`agents.py`) and where the action is checked (`rules.py`)). Set above 0, the realm takes no more commoners from a region once the villagers there are down to that share of its people. Measured (files `g12_militia_keep0.3_*.json`, `g12_militia_keep0.2_*`; the class choice on):

| Over 100 days (demo / alpha / beta) | no limit (now) | keep 0.2 (demo / alpha) | keep 0.3 |
|---|---|---|---|
| villagers on day 2 | 5 / 0 / 1 | 131 / 132 | 195 / 195 / 196 |
| combat caste on day 2 | 472 / 477 / 477 | 346 / 345 | 282 / 281 / 283 |
| adventurers on day 30 | 11 / 14 / 8 | 15 / 19 | 15 / 19 / 14 |
| adventurers on day 100 | 7 / 14 / 7 | 16 / 18 | 17 / 19 / 14 |
| computer expeditions in 100 days | 15 / 15 / 17 | 31 / 32 | 31 / 32 / 32 |
| deaths in 100 days | 770 / 909 / 811 | 611 / 553 | 554 / 536 / 544 |
| spell-book holders, day 7 to 30 | 1 | 1 | 1 to 3 |

So the draft is what starves the adventurer recruitment: with the villagers kept the ratio in `recruitment.deficit` stays positive, twice as many computer expeditions run, and adventurers are 14 to 19 at day 100 instead of 7 to 14 (still tied to the villager count, as Daryl wanted). The day 7 famine is unchanged (it is the coin). Casters stay at 1 to 4 holders: the ten Capital conjurers still die on day 7. **Recommendation:** set `keep_commoners` to 0.3 (it is the share of a region's people; the world starts at 231 villagers of 647, about 36%), and give the day 7 coin question its own small step (for example a starting purse or first wage for the adventurers and guards who start with none). Neither is done; the 100-day harness has not been run with `keep_commoners` set, only the census.


## 11. T5c: the Crown's militia draft driven by need (asked 2026-12-21, committed 7222293)

Daryl asked first whether the Crown needs that much militia (the brood are not a threat now) and what decides how many are drafted. Facts from the runs (demo seed): the Crown starts with 362 members, about 160 of them soldiers in the combat caste (sentinel 40, pikeman 38, swordsman 37, brawler 32, shieldwall 15, and the advanced classes above them), 47 pikemen in the world. `recruit_commoner` scored flat (power 2.0, security 0.5, plus the directive bonus of the Crown's orders); nothing read threat or need. The one limit, `payroll_cover 10` (ten cycles of wages in the treasury), never binds: the treasury runs 7,500 to 10,400 against a wage bill of about 300. It chains: the action is a Crown faction action (`world.yaml`), so every Crown member has it, and a new pikeman drafts too (191 of the first week's attempts). The drafted pikemen mostly `crown_tithe` (about 27,800 times in 100 days) and barely `patrol` (861). So the Crown did not need them.

### 11.1 What was built (`militia.py`, config `militia`, `tests/test_militia.py`)

1. **A garrison target per region.** The garrison is the share of a region's people who are members of the realm that holds it and of the combat caste. A region drafts only while its garrison is under its target. The target is `base_share` plus the region's threat, at most `max_share` (0.60).
2. **Threat raises the target**, from what the world already holds, each a share of the people added to the target: brood creatures in the region (0.004 each) and in a region beside it (0.002 each); wild creatures in the region (0.01 each); open dungeons in the region (0.03 each); people who fell to violence there (cause "struck down", combat or battle) in the last 7 days (0.01 each). Famine and trial deaths do not count. (The cause text does not say who struck: a monster's kill and a person's count the same.)
3. **Only officers draft.** A faction's leader (`role == leader`: the king, and each region's steward) or a class in `militia.drafters`: king, queen, prince, princess, chancellor, magistrate, steward, landed squire, young noble. Pikemen and the other soldiers never do; nor do the other nobles (courtiers, heralds, bards, priests, scholars, spymasters).
4. **The appeal scales with the gap.** In `agents.choose_action` the action's gain and its directive bonus are multiplied by the gap divided by `full_gap` (0.10), within 0 to 1: a region 10 points of its people under target drafts at full appeal, one at target not at all. The gate (`militia.draft_open`) is used where `_candidate_targets` lists commoners and in `requirements_met`, the same places the keep floor was. A beat's draft is checked again as each action lands, so a region does not run far past its target.
5. `militia.keep_commoners` stays as a backstop (0). `recruitment.deficit` and `class_choice` are untouched.
6. **The base share, 0.30.** The starting garrisons are 0.35 (Capital), 0.30 (Ashford), 0.32 (Thornpass), 0.31 (Lowmere), so 0.30 means the start holds and no region drafts for want of soldiers, but one that loses soldiers (the day 7 famine takes some of the Capital's) refills to 0.30. Growth comes from threat only: the brood's 39 creatures in Marrow beside Ashford and Thornpass add 0.078 on day 1, so those two aim for about 0.38 (Ashford 0.38, Thornpass 0.39 measured), about 7 drafted in the first week (12 attempts), and then they hold.

**Tests.** `tests/test_militia.py` (9: the start garrisons hold the base share and nothing drafts when nothing threatens; officers only; the candidates and the requirement follow the gate; threat raises the target and each weight is config; wild, dungeon and violent death each add theirs and famine does not; the cap; appeal follows the gap; a scored draft is weaker for a smaller gap; the keep floor still holds). Three older tests followed the rule: `test_population` and `test_cpu_scope_kinds` pick an officer (a sentinel no longer drafts), and **`test_shop` had its margin widened** from `baseline - 5` to `baseline x 0.7`: with the villagers alive there are more computers wanting the same pieces, and the player who buys everything leaves 62 of them equipped against 81 where nobody buys (the T5b world had 53 against 55). Digests re-pinned (CPython and PyPy agree): the scripted dungeon `32f2872c762547a6` to `9bb197a12cbc9c08` (still clears, enters at 792), the LOD day `a175b997fd04f3cc` to `e0c6e4b538ab667e`; the 30-beat age (`13d96a32ab85e3e0`) and the wild digest did not move. Full suite (RUN_SLOW=1): only `test_adventuring` and `test_subsidy` fail, the two known failures.

### 11.2 Results (100 days, three seeds; `before_g12_t5c_*.json` is T5b's code, `after_g12_t5c_*.json` is T5c)

| (demo / alpha / beta) | Before (unlimited draft) | T5c |
|---|---|---|
| draft actions in 100 days (refusals included) | 636 / 610 / 713 | 25 / 18 / 45 |
| pikemen, day 2 | 273 / 279 / 275 | 53 / 54 / 50 |
| pikemen, day 7 | 269 / 272 / 267 | 45 / 50 / 43 |
| pikemen, day 30 | 318 / 321 / 326 | 52 / 52 / 50 |
| pikemen, day 100 | 206 / 187 / 211 | 31 / 36 / 37 |
| Crown members, day 0 / 2 / 30 | 362 / 588 / 629 | 362 / 368 / 364 |
| Crown members, day 100 | 238 / 238 / 237 | 239 / 239 / 238 |
| villagers, day 2 | 5 / 0 / 1 | 225 / 224 / 227 |
| villagers, day 7 | 1 / 2 / 3 | 228 / 228 / 229 |
| villagers, day 30 | 3 / 3 / 8 | 290 / 282 / 293 |
| starved on day 8 | 44 / 42 / 48 | 39 / 35 / 43 |
| deaths in 100 days | 770 / 909 / 811 | 475 / 468 / 548 |
| famine events | 56 / 56 / 63 | 56 / 56 / 66 |
| adventurers, day 7 | 10 / 14 / 8 | 12 / 16 / 8 |
| adventurers, day 100 | 7 / 14 / 7 | 20 / 20 / 16 |
| computer expeditions | 15 / 15 / 17 | 30 / 32 / 32 |
| spell-book holders, day 7 / day 100 | 1 / 1 | 1 / 2, 1 / 1, 1 / 1 (4 at day 50 on demo) |
| brood creatures, day 100 | 41 / 41 / 40 | 39 / 40 / 40 |
| brood power, day 100 | 741 / 772 / 741 | 783 / 793 / 724 |

The brood's numbers did not move (the draft does not touch them). The Crown's size at day 100 is the same in both: both lose about 130 members between days 75 and 100 (the late weekly famines, 80 or more starved a week from day 78; not touched here). The 100-day harness against the T5b runs: 19 of 30 checks pass, and the 11 that fail are this change: population at day 100 650 / 657 / 654 against 579 / 568 / 609 (more than the 10% limit, because the villagers live), deaths per day 4.86 / 4.78 / 5.62 against 7.90 / 9.33 / 8.33, the realm's share of actions down 24 points (the draft was a quarter of everything the world did), and seconds per warm day 7.1 against 4.2 (a world with 225 working villagers instead of 5 has more people to score; the earlier, loaded runs had read 15 s). The famine, coin, treasuries and top-10 action checks pass.

**The day 7 famine is not eased** (39 / 35 / 43 starved on day 8, from 44 / 42 / 48): it is the coin question of section 10.3 (161 people with nothing to pay with), and still waits for its own step.

### 11.3 Does the Crown still answer the brood? (`tests/balance/militia_surge.py`, `g12_t5c_surge_demo.txt`)

A surge on demo, day 8: 150 hatchlings made in Marrow the way the queen makes them. Before it the targets sit at 0.38 to 0.40 for Ashford and Thornpass (the brood's 40 are beside them), 0.30 for the Capital and 0.33 for Lowmere. After it: **Ashford and Thornpass go to 0.60 (the cap), Lowmere to 0.44 and the Capital to 0.35**; garrisons rise from 0.34 / 0.35 to 0.54 / 0.53 in two days, 50 more drafted (57 in all), pikemen 45 to 96; the drafting stops when the garrison reaches the target, and as the brood is fought down the targets fall back (0.41 and 0.38 by day 14) while the garrison stays at 0.54 (there is no standing down yet: the soldiers keep their class). So the target rises with the brood and the Crown answers, then stops.

### 11.4 Not done, for Daryl

- The soldiers drafted in a surge are never released; with no way to demobilise, a long run of threats ratchets the garrison up. It is cheap to add (a pikeman of the realm goes back to villager when the garrison is well over target and the person is a militia class), but it is a new rule, so not built.
- `militia.keep_commoners` can stay 0: with the draft by need, D17 is no longer pressing.
- The day 7 coin step, and the late weekly famines from day 78, still wait.


## 12. T5d: the Crown's food stipend, paid through the settlement leaders (asked 2026-12-21, committed 4b01a3e)

Daryl asked whether the main cause of famine is that people cannot afford food while food is plentiful. **For the first five weeks, yes.** Daryl's design: Crown-led social programmes, a food stipend out of the taxes to those in need, with the settlement leaders receiving the coin from the Crown to provide for their people.

### 12.1 What the money was doing (traced, `tests/balance/coin_trace.py`, demo seed, the T5c world)

- **Weeks 1 to 5: coin, not food.** Every weekly tick has the whole week's food in store (5,767 against 4,578 needed on day 7). About 125 to 160 people are unfed each week, nearly all with 0 coin (swordsmen 42, shieldwall 13, courtiers 9, halberdiers 9, mostly the Capital), and the Capital passes the 15% famine threshold so 35 to 43 starve on day 8.
- **Why they have no coin: it is burned.** There is no wage for most classes (only sentinel, brawler and pikeman have one), and the Crown's soldiers each pay 1 coin from their own purse every time they call the levy (`call_the_levy`, `wealth: -1`, a Crown faction action every member has). The coin is **burned**, not moved: 5,340 coin in the first week, then 800 to 1,700 a week. Muster ("drilled new recruits") burns 1,000 to 5,000 the same way, and the other realm levers (keep the peace, improve walls) smaller amounts. Nothing in the world mints coin except dungeon loot: 20,550 coin exist at the start and 19,900 are burned by day 100 (`coin_burned_total`).
- **The Crown treasury is not hoarding.** It starts near 1,380, goes to about 11,100 on day 7 (the first week's market taxes and the tithe remitted by the settlements, 13,000), and then falls by 800 to 1,500 every week to almost nothing by day 91, by 77 to 90% of the week's burn. Its income (market tax on every sale, about 2,000 each for peddling, repairing and fields, and the food people buy, 1,700 a week) comes back out as `public spending` (7,861 in week 1, 4,851 in week 5, 1,370 in week 10), wages (1,200) and the burn.
- **The late collapse (from day 63) is the money running out.** Ordinary people's coin comes from public spending and the old food subsidy (the villagers' two biggest inflows: 921 to 2,891 and 625 to 771 a week), both paid from the Crown treasury. As the treasury falls with the burn, public spending falls (2,061 in week 9) and the subsidy's budget with it; people hold coin 352 (107 people with 1 or more) on day 63, 242 (34) on day 70 and 8 (4) on day 84. Unfed then rises 181, 334, 487, 553, 622: villagers and farmers who work the land are broke while food sits in store, because rent, tax (5% a day, so 35% of what they hold each week) and food take what the Crown no longer sends.
- **A second limit appears at about day 42 once the villagers live (T5c):** the population reaches 700 (a week's need 4,900 units), the stock settles at 4,850 (it was 5,767 on day 7), so the land is about 1 to 2% short for everyone and each person is "hungry" for a day. That is a land-against-population question, not coin.

### 12.2 What was built (`stipend.py`, config `economy.stipend`, `tests/test_stipend.py`)

Each week, after the larders are paid back and before the food is bought (`cycle.py`):
1. **Need.** A person's shortfall is the week's food (`food_price` x `food_per_person` x 7 = 2.8 coin) less the coin they hold. Not paid: a faction leader (eats from the treasury), a retiree, a held character, and a player's character (shielded from famine, eats from their own purse; `economy.stipend.players: false` pays them if switched on).
2. **Allotment.** The realm that holds their land sends their settlement (their home, or the region's city if they live outside one) the sum of its residents' shortfalls, to the leader's keeping: the settlement's purse, which the governor spends, pays a salary from and remits from (`money.purse_of`). It comes from the treasury above `treasury_floor` 300, at most `max_share` 0.25 of that surplus a week; a short budget cuts every shortfall by the same share. The ledger label is "The Crown's food allotment to X".
3. **Stipend.** The leader pays each person their (scaled) shortfall from the purse, ledger label "The Crown's food stipend", and one line a week per settlement says so: "Prince Calen receives 622 coin from The Crown for Capital and pays 222 people their food stipend." (`kind: stipend`, a minor event in the Log's money group). Both steps are `transfer`s, so no coin is made (tested: the world's coin is the same before and after). The food they buy is paid to the realm's treasury, so the coin comes back round.
4. **Not held by a realm.** A region with no owner, or held by the brood (not a human faction), pays nothing. A region with no settlement is paid by the realm directly.
5. **The old food subsidy is folded in.** `economy.subsidy.food` is now `false`: the stipend is the one help with food. The subsidy's code stays for its `work` purpose (also off). `test_subsidy`, one of the two known failures, **now passes**: its full-age test stopped three slow ticks in, before the first weekly tick (where food is bought), so it never saw a payment; it now runs a week with the subsidy on and the stipend off. One unit test there switches the food subsidy on for itself.
6. **Public spending is left as it is** (the equal dividend, 10% of the surplus above 300 a day). It and the stipend overlap in purpose; section 12.5 says what I would do.

### 12.3 Results (100 days, three seeds, demo / alpha / beta; before is T5c; `trace_*` and `t5d_*` files)

| | T5c | T5d |
|---|---|---|
| unfed at the first weekly tick | 157 / 154 / 163 | 0 / 0 / 0 |
| unfed, weeks 1 to 5 | about 125 a week | 0 (one beta week: 2 and 1) |
| starved on day 8 | 39 / 35 / 43 | 0 / 0 / 0 |
| famine events | 56 / 56 / 66 | 36 / 36 / 47 |
| deaths in 100 days | 475 / 468 / 548 | 511 / 416 / 583 |
| population, day 50 / day 100 | 705, 593 / 696, 596 / 717, 590 | 697, 572 / 693, 585 / 702, 577 |
| adventurers, day 7 | 12 / 16 / 8 | 51 / 51 / 51 |
| adventurers, day 30 / 50 | 16, 19 / 19, 18 / 14, 14 | 52, 40 / 51, 52 / 51, 43 |
| adventurers, day 100 | 20 / 20 / 16 | 23 / 23 / 21 |
| spell-book holders, day 7 | 1 / 1 / 1 | 8 / 11 / 8 |
| spell-book holders, day 30 / 50 / 75 | 2, 4, 3 / 4, 1, 4 / 2, 1, 5 | 9, 8, 3 / 11, 12, 3 / 8, 6, 3 |
| computer expeditions | 30 / 32 / 32 | 31 / 32 / 32 |
| Crown treasury, day 49 | 4,518 / 4,505 / 4,492 | 4,436 / 4,614 / 4,508 |
| stipend paid, weeks 1 to 5 | - | about 1,380 to 1,490 a week |

All 51 adventurers (the conjurers among them) now live through day 7: the caster count holds at 8 to 12 to day 50, then falls with the money. The stipend itself is cheap: the food it buys is paid back into the treasury, so the Crown treasury follows the same line with and without it.

Weeks 6 on: unfed 538 / 265 / 548 on day 42, about 530 until day 77, 600 from day 84 (T5c: about 125, then 181, 334, 487, 553, 622). Two things bind. The weekly cap (a quarter of what is over 300) is hit from week 6 as the treasury shrinks (stipend 1,273, 1,036, 803, 583, 314, 40, 0 on days 42 to 84), and the land is a little short (12.1). From day 91 the treasury is empty (11 coin on day 91 and under 1 after). **So the Crown cannot sustain the stipend: it runs dry around day 84 on every seed**, because the treasury itself is being emptied by the burn, not by the stipend.

### 12.4 Where the coin goes: the sink is the realm's levers

An experiment (`tests/balance/levy_experiment.py`, not a rule): only officers may call the levy. It does **not** help. The soldiers' burn moves to muster ("drilled new recruits", 5,454 in week 1) and the officers and leaders still burn about 900 a week calling the levy; the Crown treasury is about 10% higher on day 42 (demo: 5,926 against 5,278, unfed 180 against 538 that week) and then follows the same line (the same unfed from day 49, treasury 3.9 on day 98). So **the cause is the cost model**: every realm lever (`wealth: -N`) destroys coin, with nothing that makes it. Whoever pays it, about 1,000 coin a week leaves the world, which is the whole treasury in eleven weeks.

### 12.5 Decisions for Daryl

| # | Question | Recommendation |
|---|---|---|
| D18 | The realm's levers burn about 1,000 coin a week and nothing mints coin, so by day 84 the world has none and the food stipend, public spending and the wages all stop. Make the money supply last? | **Yes, as its own step.** The smallest way: the levers pay their coin to people instead of burning it (a levy or a muster is wages to the men called, so `call_the_levy` and `muster` become transfers to the soldiers or into the market), keeping burn only for things that are gone (walls, books, enchantments). A second way, if Daryl wants the Crown to earn: a region's land yields a little coin each week into its settlement purse (a trade income). I would do the first. **Built in T5e (section 13): the levers' coin is paid to the town that collects it, to the crafter or to the recruit; nothing the realm spends is burned.** |
| D19 | Public spending (an equal dividend to everyone) and the stipend overlap. | Keep the stipend, and shrink public spending to a small share (it is the largest outflow, 7,800 in week 1) or drop it to the stipend alone. It moves the balance, so not done. **Measured in T5e (13.5): they pay for different things, and cutting public spending starves the market of coin. Kept at 0.1; the stipend stays the one help with food.** |
| D20 | The land feeds about 690 people at 7 units a week; the population reaches 700 by day 42, so every week from then is a day short for everyone. | Raise the farms' yield a little, or lower the regions' capacity so the population stops at what the land holds. Not done. **Daryl (2026-12-21): deferred to the labour classes (G18), where stronger farmers are expected to resolve it; farm yield and region capacity are not touched. T5e makes it more visible, see 13.6.** |


## 13. T5e: the money stays in circulation (asked 2026-12-21, committed ea71881)

Daryl: build D18 and D19 together; D20 (the food ceiling) is deferred to the labour classes (G18), where stronger farmers are expected to resolve it, so farm yield and region capacity are not touched.

### 13.1 Where coin was burned (`tests/balance/burn_list.py`, demo seed, the first 7 days: 6,772 of 20,279 coin)

| Burned | Week 1 | What it is | Now |
|---|---|---|---|
| "called the levy to the banners" (`call_the_levy`, `wealth -1`, every Crown member, soldiers pay from their purse) | 5,340 | the cost of raising men | paid to the settlement that collects where the caller stands |
| "drilled new recruits" (`muster`, `wealth -2`) | 1,000 | pay and kit for recruits | same |
| "tightened control" (`consolidate_rule`, -2) | 172 | the officers' upkeep | same |
| "improved the town's walls and housing" (`improve`, from a settlement purse) | 140 | building work | shared equally among the town's own people as the builders' wage |
| "kept the peace" (`keep_order`, -2) | 40 | the watch | to the settlement |
| "bought supplies" (`buy_supplies`) | 20 | stores | to the settlement |
| "bred a new brood" (`nest`, -2) | 20 | the brood's upkeep | to the settlement |
| "raised a shrine" (`raise_temple`, -4) | 16 | building | to the settlement |
| "opened a forbidden grimoire" (`forbidden_research`) | 11 | | to the settlement |
| "studied ancient texts" (`research`) | 6 | | to the settlement |
| "took X into the ranks" (`recruit_commoner`, `treasury_pay 1`) | 1 each | the recruit's signing coin | paid to the recruit |

The rest of the `wealth: -N` levers (`fortify` -3, `press_gangs` -1, `build_network` -2, `recruit_deserters` -1, `inquisition` -1, `bolster_order` -1) go the same way as the others: one rule, in `rules.apply_effects`. Enchanting and enhancing a piece of gear burned the owner's fee; it is now the crafter's earnings (`enchant`, `enhance`).

**Kept as true sinks** (nobody is there to be paid): a cost in land with no owner and no settlement; a purchase when the region has no owner, treasury or settlement (`lore.buy`, `buy_essence`, `shop._pay` fall back to a burn, as before). None was reached in 100 days on three seeds (burned 0.0). Coin held by the dead stays with them (`world.dead`, 105 to 215 coin by day 100, about 1% of the money; there is no estate, so I left it).

### 13.2 What was built

- `money.spend(world, src, amount, reason, region_id, dst=None)`: transfers to `dst` if given, else to the settlement purse that collects in the region (or the owner's treasury if it has no settlement); burns only when there is nobody to pay. `money.circulates(world)` reads `economy.circulate` (true; false gives the old burning back).
- `rules.apply_effects`: the `wealth` lever, `enchant`, `enhance`, `recruit_commoner` pay and `improve` use `spend`. Nothing else changed; the coin then flows on by itself: the settlement's governor remits half of what is above 20 to the Crown, and the Crown pays wages, the stipend and public spending.
- `coin_trace.py` now records total coin, the coin the dead hold, minted and burned to date, adventurers, spell-book holders and expeditions.

### 13.3 Coin conservation (100 days, `after_g12_t5e_trace_*`)

Total coin, week by week (demo): 20,279 on day 7, 20,372 on day 42, 20,447 on day 70, 20,502 on day 100; alpha 20,289 to 20,567; beta 20,279 to 20,539. **Burned: 0.0 on all three seeds** (T5d: 19,947 / 19,985 / 19,901). The 220 to 290 coin it rises by is dungeon loot minted by the gods (`coin_minted` 20,502 / 20,567 / 20,539); `total_coin == minted - burned` holds in the test over 100 days. Where it sits (demo, day 100): the Crown 16,765, people 1,932, settlement purses 1,031, the dead 106, guilds 11. The Crown holds four fifths of the money, as it did on day 7 (16,414); what it takes in, it pays out.

### 13.4 Results (100 days, three seeds, demo / alpha / beta; before is T5d, `after_g12_t5d_trace_*`)

| | T5d | T5e |
|---|---|---|
| coin burned in 100 days | 19,947 / 19,985 / 19,901 | 0 / 0 / 0 |
| Crown treasury, day 49 / day 98 | 4,436, 1 / 4,614, 1 / 4,508, 3 | 16,603, 16,781 / 16,684, 16,793 / 16,756, 16,821 |
| stipend paid per week | 1,380, falls to 0 by day 84 | 1,380 rising to about 1,760 / 1,995 / 1,980 (the population grows), paid to day 98 |
| unfed at the weekly tick, day 28 / 49 / 77 / 98 | 0 / 543 / 525 / 601 (demo) | 0 / 0 / 739 / 778 (demo), alpha 0 / 729 / 821 / 865, beta 1 / 751 / 843 / 880 |
| starved in 100 days | 348 / 267 / 416 | 1 / 22 / 13 |
| deaths in 100 days | 511 / 416 / 583 | 105 / 124 / 120 |
| famine events | 36 / 36 / 47 | 16 / 36 / 49 |
| population, day 49 / day 100 | 694, 552 / 692, 565 / 699, 554 | 707, 811 / 763, 895 / 784, 913 |
| adventurers, day 50 / day 100 | 40, 23 / 52, 23 / 43, 21 | 54, 70 / 64, 77 / 67, 84 (the trace counts every tagged human, the class report only classed people: close, not identical) |
| spell-book holders, day 50 / day 100 | 8, 2 / 12, 1 / 6, 1 | 9, 13 / 16, 13 / 12, 16 |
| computer expeditions | 31 / 32 / 32 | 25 / 32 / 29 |

Players: a player's purse, the loot they find and every price are unchanged: `money.price` and the shop prices do not read the coin supply (`total_coin` is read in only one place, to record the endowment at build), loot is still minted by the gods, and a player is not paid the stipend or public spending as before. What changes for a player is only who receives the coin when they pay a realm cost (a settlement purse, not nowhere). Not measured with a live player; `tests/test_circulation.py` checks the lever cost from the actor's purse is the same amount.

### 13.5 D19: public spending

**What it pays.** Each slow tick the Crown pays 10% of its treasury above 300 equally to every person living in its land (`treasury.public_spending`): about 11,000 to 12,700 coin a week (18 coin a person), against the stipend's 1,380 to 1,760 (2.8 coin a person who cannot pay for the week's food). They overlap on paper, but not in what they do: the stipend is the week's food for those short of it, and public spending is the only steady source of coin that people have to trade with (a specialist is paid by customers' coin, so when nobody has coin nobody earns). Most of it comes back the same week as rent, tax (35% of what a person holds each week), food and the settlement's remit, so it is a loop, not a leak.

**Measured on the demo seed, 100 days (`g12_t5e_ps002_demo.json`, `g12_t5e_ps00_demo.json`):**

| public spending share | 0.10 (kept) | 0.02 | 0 |
|---|---|---|---|
| paid per week | 12,550 | 2,660 | 0 |
| coin held by people / people with at least 1 coin (day 49) | 1,869 / 704 of 707 | 453 / 105 of 738 | 70 / 7 of 745 |
| starved / deaths in 100 days | 1 / 105 | 5 / 106 | 97 / 203 |
| famine events | 16 | 24 | 32 |
| adventurers, day 98 | 68 | 73 | 67 |
| stipend paid to day 98 | yes | yes | yes |

At 0.02 only one person in seven has any coin, and at 0 only seven in the world, so the market has no customers and the stipend alone pays for food; starvation comes back at 0 (97). **I kept public spending at 0.1** and did not fold it into the stipend: one is a food relief for those in need, the other is the money the people trade with. A share between 0.02 and 0.1 (say 0.05) was not run. I did not change `economy.treasury_reserve` either. Wages stay as they are (sentinel, brawler, pikeman, about 1,200 a week).

**Wages for the soldiers with none.** 102 Crown combat members have no entry in `economy.wages` (swordsman 37, shieldwall 15, blademaster 15, halberdier 13, juggernaut 7, warlord of blades 5, conjurer 4, bastion 2 and four singles). At 0.6 a day, as the pikeman, that is about 430 a week, less than a twentieth of what public spending pays and affordable (the Crown holds 16,500). **Not built:** with the coin no longer burned, no one is unfed for coin in weeks 1 to 42 (unfed 0 on all three seeds), and every one of the 654 people has coin on day 7. Reason to build it later: a soldier's wage would make them customers and pay their rent without the stipend, if Daryl wants a steadier soldier income.

### 13.6 What T5e makes plain: the food ceiling (D20, deferred)

Because nobody starves for want of coin any more, the population is no longer culled in weeks 6 to 14, and it grows past what the land feeds: 773 / 853 / 877 on day 77 and 811 / 895 / 913 on day 100, against a land that feeds about 690. From day 42 (alpha) to day 77 (demo) nearly everyone is "unfed" at the weekly tick (700 to 880 people each week) for want of food in stock, not coin; deaths by starvation stay low (1 / 22 / 13 in 100 days; T5d had 348 / 267 / 416 starve), so the shortfall is shared as a daily hunger, not death. This is D20, which Daryl deferred: farm yield and region capacity are untouched. It is why the unfed column in 13.4 reads worse than T5d from day 77 on (the earlier unfed were in a different state: no coin and starving).

### 13.7 Tests and digests

- `tests/test_circulation.py` (12 tests): a realm cost lands in the town's purse; the `wealth` lever from a person and from a leader pays the town, not the void; a region with no owner and no settlement is a true sink; the switch off restores the old burn; enchanting pays the enchanter exactly what the client paid; a recruit is paid the signing coin; `improve` pays the town's builders; a week burns nothing and the ledger holds (`total_coin == minted - burned`); with the switch off a week burns over 1,000; a long run (100 days, slow) keeps its coin.
- Digests: the age digest did not move (`13d96a32ab85e3e0`). The dungeon digest is now `19841776b9375e8e` (was `9bb197a12cbc9c08`; the run still clears and enters at beat 792) and the LOD digest `3c017ba6e996604c` (was `e0c6e4b538ab667e`); CPython 3.13 and PyPy agree on both.
- Full suite (231 files, `RUN_SLOW=1`, PyPy): everything passes except `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`, the known stale loop (expects a guild event within a few slow ticks); no other test needed changing for T5e.


## 14. T6: the monster skills rewritten (asked 2026-12-21, built 2026-12-21, uncommitted)

Daryl: go on to T6. Every stage gets 2 to 6 skills of different kinds and one signature active no other line has; no passive under 5%; level skills; the four big slimes get a hitting skill; rows by the G11 rule; the mythic stages get their real skills; the ladder table goes back to its band. T10 (brood behaviour) is not built; the brood is measured again after T6 (14.4).

### 14.1 What was built

- **Counts.** 61 stages, **231 skills** (was 239): 138 actives (the old kept ones and the new), 86 passives, 7 phases; 2 skills on 5 stages, 3 on 23, 4 on 16, 5 on 14, 6 on 3 (was 1 to 11: four stages had 10 and three 11). 22 are level skills (`level: N`: a skill is learnt on reaching it, not at the stage). 81 new abilities (125 to 206), 49 more hunt actions (284 to 333: 89 old ones dropped with their skills, 138 written). Skill ids that no stage now has are gone from the content; saves carry their own content, so an old save still reads.
- **Passives under 5%: 121 went.** 150 passives were on the stages; 121 gave under 5%. **53 were merged** into a passive of the same key on the same stage (the sum is kept in the larger one, so a stage that had four +2% attack has one +8%), **68 were deleted** (their sum under 5%, nothing to merge into). Nothing is renumbered: a passive that stays keeps its id and label. A trigger (`phase`) is exempt, and so is any passive with a `level`. `tests/test_g12_t6.py` fails a monster passive under 5%.
- **One signature active per stage** (`signature: true` on the skill; `monsters.problems` rejects two in a stage or one on a passive). It is one of: area on all enemies (breath is an area with an element), fear, slow, root, blind, silence, mark, taunt, guard, a bleed, poison or burn, or a self buff (haste, shield, regenerate). No other skill in the world uses the same ability (a test). The list is in 14.2.
- **Two engine pieces, small.** (1) A `summon` may name a **line stage** (`{line, stage, count, level_share}`) as well as a wild kind (`combat.summon` builds it with the new `wild.combatant_of_stage`; the name is the stage's label; the validator checks the stage exists). (2) A summon ability with a `scale` is chosen by the same score as an attack (`ability_power`), so a queen calls her brood **first**; with scale 0 the old `attack * 0.5 * count` stands. All five summon abilities carry scale 6.0. Without (2) no queen had ever summoned in a fight: the summon score was far under any area attack.
- **Rows.** `monsters.derived_row` (back when any active is a breath, or every damaging active is ranged; a stage with no active inherits) and `monsters.stage_row` (a stage's own `row`, else the rule, inheriting from the stage before). `combat.row_of` reads it for a person who is a line monster. 17 stages derive to back and say `row: back` in the file with the G11 rule in a comment: spitter, web drone, silk spinner, venom weaver, web matriarch, spirit, chimera, red, gold, silver and white slime, wyrm, spark, wisp, storm elemental, primal elemental and elemental sovereign. A spitter is back, a guardian is front, breath is back. `delivery` is set where it differs: `dirt_spray` and the spits are ranged. `monsters.problems` rejects a row that is not front or back.
- **Mythic stages.** The brood sovereign (A, 60): Sovereign's Cry (fear on all), Sovereign's Court (summons two warriors), a half-health phase of regenerate, strength and defence passives of 10%, and two more. The elemental sovereign (A, 80): Sovereign Storm (lightning, stuns all), Call the Elements (summons wisps), a half-health shield, +10% to fire, ice and lightning. The old brood sovereign passive `sovereign_will` shared its id with the king's class skill, so the monster merge had silently overwritten the king's skill; it is gone (and a test forbids a monster skill id that a class skill has).
- **Upgrades kept.** The elemental line's touch, bolt, strike and burst replace one another (`upgrade_of`), and so do the tunnel rush, zombie drag, worker bite and evil peck chains. The first regeneration of the content lost every `upgrade_of`, so a wisp had seven abilities (touches and bolts together); caught by the old test of the wisp's abilities, fixed in the generator, and a new test holds it.
- **The four big slimes** (black, white, silver, gold) each hit on constitution now, with their signature or beside it: black Smothering Engulf (silence) and Black Crush; white Pale Touch (and Pale Veil shields the party); silver Mirror Shine (hits all, slows) and Green Ice; gold Gilded Burst (hits all, burns) and Red Blaze. They are 50 to 60% in the shop column now (were 100% in all kits).
- **Growth.** The cut to about a third was done in T5 (every `growth` is 1 to 4, 229 points became 75); no further cut. **Scales** were re-fitted: 40 stage scales moved (the record is `tests/balance/g12_t6_scales.json`; `g12_tune.py apply` writes them), no category scale moved.
- **Descriptions** keep the voice: a pitch line (a question and an offer), then a terse facts line ("Hits one enemy for psychic damage based on 1.35x Wisdom. The target is afraid for 1 turn. Costs 3 mana."), never "it" for a skill (a test); passives say only "+N% key."; a phase ends "Once a fight."
- **How it was made.** A generator in the scratchpad (not in the repo) read the T5 content, merged or dropped the small passives, kept the listed old actives and wrote the new skills, abilities and actions in; the files in `content/` are the source from here on. Instruments in the repo: `tests/balance/g12_tune.py` (bisects a stage's `scale` to an even fight; `apply` writes a record) and `tests/balance/g12_hunts.py` (14.5).

### 14.2 Each line's signature actives (read this one, Daryl)

One per stage; "back" is the row; the status or verb is what it does beyond damage.

- marrow_brood: Brood Larva (F): **Brood Gnaw**, bleed; Brood Drone (E): **Harden**, shield, self; Brood Warrior (D): **Brood Challenge**, taunt, self; Brood Spitter (C, back): **Acid Spray**, all enemies, poison; Brood Guardian (B): **Bulwark**, guard+shield, self; Brood Queen's guard (A): **Swarm Sweep**, all enemies; Brood sovereign (A): **Sovereign's Cry**, all enemies, fear
- spinner_brood: Brood Web Drone (E, back): **Spit Web**, root; Brood Silk Spinner (D, back): **Silk Snare**, all enemies, slow; Brood Venom Weaver (C, back): **Silencing Thread**, silence; Brood Web Matriarch (B, back): **Cage of Silk**, all enemies, root
- stalker_brood: Brood Nymph (E): **Ichor Spray**, blind; Brood Lurker (D): **Lurk Strike**, mark; Brood Ambusher (C): **Predator's Rush**, haste, self; Brood Reaper (B): **Harvest**, all enemies, mark
- burrower_brood: Brood Burrow Grub (E): **Burrow**, shield, self; Brood Mound Back (D): **Mound Quake**, all enemies, slow; Brood Tunneler (C): **Cave-In**, all enemies, blind; Brood Rockjaw (B): **Stone Challenge**, taunt+shield, self
- undead_spirit: Spirit (F, back): **Spirit Wail**, fear
- zombie: Zombie (E): **Rotting Grasp**, slow; Zombie hunk (D): **Rot Cloud**, all enemies, poison
- skeleton: Skeleton (E): **Bone Rattle**, fear; Skeleton knight (D): **Knight's Oath**, guard, self; Skeleton lord (B): **Lord's Command**, haste, all allies
- worm: Giant worm (E): **Dirt Spray**, blind; Bully worm (D): **Bully**, taunt, self
- grasshopper: Giant grasshopper (E): **Spring**, haste, self; Devil hopper (C): **Devil Screech**, all enemies, fear
- ant_larva: Ant larva (F): **Sticky Secretion**, slow
- ant_worker: Worker ant (E): **Worker Rally**, shield, all allies; Juvenile queen (C): **Royal Pheromone**, haste, all allies; Queen ant (A): **Call the Colony**, summons, self
- ant_soldier: Soldier ant (E): **Mandible Clamp**, root; Ant general (B): **General's Rally**, shield+haste, all allies
- ant_scout: Scout ant (D): **Mark the Prey**, mark
- evil_chicken: Evil chicken (E): **Squawk**, fear; Cockatrice (D): **Petrifying Gaze**, root; Basilisk (C): **Stoning Gaze**, all enemies, root; Chimera (B, back): **Chimera Breath**, all enemies, breath, burn
- blue_slime: Blue slime (F): **Splash**, blind
- red_slime: Red slime (E, back): **Ember Splash**, burn; Gold slime (B, back): **Gilded Burst**, all enemies, burn
- green_slime: Green slime (E): **Corrosive Drip**, poison; Silver slime (C, back): **Mirror Shine**, all enemies, slow
- yellow_slime: Yellow slime (E): **Adhesive Bind**, root
- black_slime: Black slime (C): **Smothering Engulf**, silence
- white_slime: White slime (C, back): **Pale Veil**, shield, all allies
- serpent_line: Hatchling (F): **Venom Nip**, poison; Adder (D): **Adder Venom**, poison; Great serpent (B): **Crushing Coils**, root; Wyrm (A, back): **Wyrm Breath**, all enemies, breath, poison
- cat_line: Kitten (F): **Kitten Dash**, haste, self; Stalking cat (D): **Rending Rake**, bleed; Sabre cat (C): **Sabre Roar**, all enemies, fear; Dire cat (A): **Dire Frenzy**, haste+regenerate, self
- elemental_line: Spark (F, back): **Ice Touch**, slow; Wisp (D, back): **Wisp Burst**, all enemies, burn; Storm elemental (B, back): **Blinding Flash**, all enemies, blind; Primal elemental (A, back): **Primal Ward**, shield+regenerate, self; Elemental sovereign (A, back): **Sovereign Storm**, all enemies, stun


Level skills (22; a stage's skill that comes at a level inside the stage's band, so a creature learns it on the way to the next stage): warrior Brood Rend 16; adder Adder Lunge 16; cockatrice Cockatrice Peck 16; lurker Stalker Instinct 16; silk spinner Silk Veil 16; skeleton knight Knight's Resolve 16; wisp Wisp Glow 16; ambusher Stalker's Hush 28; sabre cat Sabre Pounce 28; tunneler Packed Earth 28; venom weaver Weaver's Resolve 28; chimera Chimera Roar 42; guardian Shell Burst 42; reaper Reaper's Shadowstep 42; rockjaw Grinding Jaws 42; skeleton lord Lord's Bulwark 42; storm elemental Storm Ward 42; web matriarch Matriarch's Ward 42; dire cat Dire Senses 56; queen ant Queen's Chitin 56; queen's guard Queen's Resolve 56; wyrm Wyrm Hide 56.

Phases (7, each fires once a fight at half health): the zombie hunk (regenerate), the queen's guard (haste: Queen's Fury), the brood sovereign (regenerate), the queen ant (regenerate), the wyrm (haste), the dire cat (haste), the elemental sovereign (shield). Summoners (5): the queen's guard (drones), the brood sovereign (warriors), the web matriarch (spiderlings), the queen ant (worker ants), the elemental sovereign (wisps).

### 14.3 The ladder (`g12_baseline.py ladder`, 30 fights a cell; `tests/balance/after_g12_t6_ladder.txt` against `after_g12_t5_ladder.txt`)

**Shop kit, D to A: 40 of 40 stages are inside 35 to 65%** (T5: 34 of 40). By rating, the mean win: D 52 (37 to 60), C 54 (43 to 63), B 51 (43 to 57), A 50 (47 to 53); T5 was 51, 64, 59, 53. The starter kit's mean is D 46, C 47, B 50, A 49; the end kit's D 70, C 65, B 62, A 56 (gear helps, as it should). **The four slimes of C and B are 50 to 60% (were 100%).** E: 14 stages, mean 95 (80 to 100): the introduction, as before. F: 7 stages, mean 39 (T5 48): ant larva 20, larva 27, blue slime 23, spirit 40, hatchling 50, spark 13 and the kitten 97; the hatchling fell from 93% (its poison bites now) and the others stand where they were; spark and the kitten are the two F outliers T5 had, left (F is the first fight, and a pair of hits at level 1 decides it).

How it was tuned: area abilities dominate the AI's choice (it multiplies a damage by the number of targets) and fights are 3 to 4 rounds, so a stage with one can sit on a **cliff** in the win rate: the venom weaver went from 87% to 18% between scale 1.25 and 1.26, the primal elemental from 53% at 0.815 to 10% at 0.84. Essence, growth and the status did not help; **lowering the area ability's scale** did (silk snare 0.7 to 0.5, chimera breath 0.9 to 0.7), then a re-fit of the stage scale (`g12_tune.py`: a bracket and five bisections at 40 to 60 fights a try). The primal elemental is set at 0.80, a step inside its cliff (0.82 to 0.84). Cells are noisy (30 fights is plus or minus 9 points): the queen's guard read 67% on one sample and 50% on the next at the same scale, so it was nudged from 0.651 to 0.68.

### 14.4 What the brood does after T6 (100 days, `after_g12_t6_brood_{demo,alpha,beta}.json` against `after_g12_t5_brood_*`)

| | demo T5 / T6 | alpha T5 / T6 | beta T5 / T6 |
|---|---|---|---|
| Members at day 100 | 40 / 40 | 41 / 41 | 40 / 40 |
| Mean level | 14.5 / 14.2 | 14.9 / 14.9 | 14.3 / 14.0 |
| Warriors, larvae, drones | 24, 9, 2 / 23, 10, 2 | 26, 7, 3 / 26, 8, 2 | 24, 7, 4 / 23, 9, 3 |
| Brood power | 754 / 783 | 794 / 839 | 740 / 761 |
| Power ratio to the Crown | 0.111 / 0.040 | 0.121 / 0.045 | 0.109 / 0.039 |
| Battles, regions lost | 0, 0 / 0, 0 | 0, 0 / 0, 0 | 0, 0 / 0, 0 |
| Top six vs the geared party, level 30 | 40 / 50% | 70 / 40% | 63 / 50% |
| Top six, level 40 and 50 | 100 / 100% | 100 / 100% | 100 / 100% |
| Top three, level 20 | 77 / 77% | 73 / 73% | 77 / 77% |
| Top three, level 30 and above | 100 / 100% | 100 / 100% | 100 / 100% |

- **T6 did not move the brood much, and that is a finding.** The stage mix is what T5 left: warriors and larvae, no spitter and no guardian made by evolution. The brood's mean level (14) is under the spitter's level 22. **The six strongest members are not line stages at all**: the queen (level 31), two guardians and two spawn are the old brood classes (`(monster_queen)`, `(brood_guardian)`, `(brood_spawn)` in the census), so they have their class skills and none of the T6 skills. Only the warriors, larvae and drones among them are line members, and a warrior now fights with Brood Challenge (taunt) and, from level 16, Brood Rend. The new power is 3 to 6% over T5's (the warriors' extra skill), nothing more.
- The power ratio to the Crown fell from about 0.11 to 0.04, but **this is not T6**: the T5 files were taken before T5c, whose draft raised the Crown's power from about 6,700 to 19,000 (399 to 427 members against 237 to 239). The brood's own power did not fall.
- The top-three row is the same at every level; the top six at level 30 moved 40 to 50, 70 to 40, 63 to 50 (noise: 30 fights, and the top six hold the legacy classes). Nothing here shows a dangerous brood: that is T10's work, and the measure above says what T10 starts from.

### 14.5 Roadside hunts: what Daryl will meet at levels 1, 12, 22 and 35 (`tests/balance/g12_hunts.py`; `after_g12_t6_hunts_*.txt`; T5 at `after_g12_t5_hunts_*`)

A hunt draws one kind from the wild kinds a hunter of that level is ready for (the level the stage asks), in a band, with a group (config `wild.hunt.group`: near 0 to 1 more, mid 0 to 2, far 1 to 3; at most 1 more up to level 5). The creature is built at the hunter's level, and a group's members are weaker for being many.

| Hunter level | Bands on offer | Kinds met (the rating) | Group sizes |
|---|---|---|---|
| 1 | near | blue slime (F), spirit (F), green, red and yellow slime (E) | 1 to 2 |
| 12 | near, mid | near: the same and the wisp (D). Mid: adder, cockatrice, lurker, stalking cat (D) | near 1 to 2, mid 1 to 3 |
| 22 | near, mid | near: the same. Mid: the same four and the sabre cat (C) | near 1 to 2, mid 1 to 3 |
| 35 | near, mid, far | near and mid: the same. Far: great serpent, skeleton lord, storm elemental (B) | far 2 to 4 |

Win rate, shop kit, 20 fights a cell (all kinds alike; T5 in brackets):

| Hunter level | A party of four | The swordsman alone |
|---|---|---|
| 1, near | 100% (100) | 59% with one, 73% with two (58, 76) |
| 12, near | 100% (100) | 58 and 60% (68, 68) |
| 12, mid | 100% (100) | **15%** with one, **2%** with two, 5% with three (25, 2, 10) |
| 22, near | 100% (100) | 48 and 48% (65, 65) |
| 22, mid | 100% (100) | **7, 0, 0%** (16, 0, 0) |
| 35, near | 100% (100) | 48 and 40% (68, 66) |
| 35, mid | 100% (100) | **6, 0, 0%** (12, 0, 0) |
| 35, far | 100% (100) | **0%** at every size (0) |

- **A party of four with shop gear wins every roadside hunt** (a group of two to four is weaker each, the hunt is a fair fight by design: `wild.hunt.pace`), in T5 and now. **A lone swordsman does not**: near the roadside it is a coin toss (T6 is 8 to 26 points harder than T5 because the slimes now blind, burn, poison and root), in the hills and the far wilds it is a loss. With the starter kit it is worse (near 33 to 48%; `after_g12_t6_hunts_solo_starter.txt`). It reads right for "a party is how a player handles danger" (the config's own words), but a solo player will lose most hunts past level 12 unless they go near, and Daryl should know it before he plays one.
- A level 3 character in a far-band fight does not lose as it did: a level 3 swordsman beats a level 3 primal elemental 84% and a dire cat 48% (their attack is level-scaled and their skills are not). The far band is never offered under level 35, so only a test sees it; the test was widened to 40% (14.7).

### 14.6 Digests

The age digest moved `13d96a32ab85e3e0` to `d3d61287fe23bed5` and the LOD digest `3c017ba6e996604c` to `e47470070481e89c` (every monster's skills changed: the fights the world holds, who is hurt, what the brood and the wild do). **The dungeon digest `19841776b9375e8e` and the wild digest `718c0aad65f30dd0` did not move** (the scripted dungeon is a cockatrice roost cleared in three turns, which the new skills do not change). CPython 3.13 and PyPy agree on all four. Both new values are pinned in `tests/test_determinism_pypy.py` and `tests/test_determinism_lod.py`.

### 14.7 Tests

- `tests/test_g12_t6.py` (23; one slow): every stage has 2 to 6 skills of more than one kind; no monster passive under 5% unless it is a phase; no skill id shared with a class skill; every active has its action and the same mana; one signature active per stage from the list of verbs, and no other skill uses its ability; a signature on a passive, or two, is a problem; level skills are learnt at their level and not before, within the stage's band (at least 12); every stage's row is the declared one or the rule's; a spitter is back, a guardian front, breath back; a built monster stands in its stage's row; a bad row is a problem and a stage's own row wins; description style (never "it", an active ends "Costs N mana.", a phase "Once a fight.", a passive "+N% key."); the mythic stages have a summon, a phase and an area signature; a queen's guard calls drones and its phase fires once; a summoned line stage is built at a share of the caller's level; a summon naming a missing stage is a content error; growth 1 to 4 and every gate names the stage before's skill; the four big slimes hit on constitution; a creature is a fair fight in the band it is built for; an upgraded active still replaces its base (the wisp has four abilities, not seven); slow: at least 80% of the D to A stages inside 35 to 65% (it stands at 100%).
- Changed for T6: `test_wild_fights` (the adder's skills are now `venom_nip`, `adder_venom`, `venom_fang`; the bestiary test uses a level 25 hero: a lone level 15 lost to the adder that poisons), `test_encounters` (the spirit's abilities are `spirit_wail`, `hex`; the seated-player test uses a level 12 hero, as a lone level 5 can lose to a pair of slimes; the far-band bound is 0.4, see 14.5), `test_delivery` (a physical ability that sets its own `delivery`, such as the worm's dirt spray, is not required to be melee).

### 14.8 Checks and what is not done

Full suite (232 files, `RUN_SLOW=1`, PyPy): everything passes except `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`, the known stale loop. The first run found three tests T6 moved (`test_delivery`, `test_encounters` (3 tests) and `test_wild_fights` (2), above); they were changed and the three files run again: 64 passed. The slow `test_g12_t6` (the ladder band) passes. Also run before the suite: a 12-day world simulation with the new skills (704 people, 157,000 actions, no error).

Not done, and said plainly: **the six strongest brood members are old class monsters with no T6 skills** (14.4); T10 and the lair stage skills wait. F stages are unbalanced at both ends (spark 13%, kitten 97%) as in T5. The generator that wrote the content is not in the repo (the content is the source). The 22 level skills and the 7 phases are measured only through the ladder and the unit tests, not one by one. The solo hunt numbers in 14.5 are for a swordsman only; the other classes alone were not run.

## 15. T7: mutation pools, with body slots that fit each creature (asked 2026-12-21, built 2026-12-21, uncommitted)

### 15.1 What was built

- **The body is data.** `config monsters.categories.<id>.slots` names a category's slots; a line may name its own (`slots:` in monsters.yaml: the serpent line is `head, body, tail`); `config monsters.universal_slots` (`trait`) is the slot a general part goes in on every body; a part may add a slot (`grants_slot`, 15.5). `monsters.body_slots(content, line, stage)` is the body before any part grants a slot, `monsters.slots_of(content, person)` the full list. `MUTATION_SLOTS` (the old six) is only the fallback for a line with none. `config monsters.slot_labels` names each slot kind for a page ("Left claw", "Core", "Second head" for `head_2`).
- **Pools.** Every part has a `pool` (`general`, `category` or `exclusive`); `mutation_problems` checks the pool, that the slot is one the pool has (a general part only a universal slot), that a category part names a category that exists, that an exclusive part names a real `line/stage` and is no higher a tier than that stage is dealt, that an upgrade keeps its base's pool, category and slot kind at a higher tier, that every category has slots, and the old trigger, status and effect-key checks. The content is clean.
- **Draw.** `monsters.part_options` is what a creature may grow now: parts of its pools, up to the tier its stage's rating allows (`config monsters.part_tiers`: F and E 1, D and C 2, B and A 3), with a slot for them (a new part in an open slot of its kind, an upgrade of a part it holds, an exclusive part), leaving out a part it holds or has improved. `grow_mutation` draws `mutations_per_evolution` (3), **at most one from the general pool**. The stream is the same one a person had (`{seed}:{cycle}:mutate:{person}:{index}`), so a draw differs only by what is on offer. With `config monsters.exclusive_first` (on), a computer's first draw of an evolution is the stage's exclusive part if it has one; a player's chooser (`world.settings["mutation_chooser"]`, unchanged) sees every option, exclusive ones marked.
- **Two categories.** A creature of two categories (a blue slime is ooze and elemental; the great serpent and wyrm are dragon and beast) has the **union of their slots in order**, the first category's first, unless its line names `slots` (the serpent line does, so its parts are head, body and tail whichever category they come from). It draws from **both** categories' pools, by the categories of its **current stage** (`monsters.categories_of`: a line's own, replaced by the latest stage that names any), so a serpent grows beast parts until the great serpent and dragon parts too from then on. Family-flavoured parts (cat, bird, serpent, bug, slime, brood) are offered only to lines of that family; a part whose `family` is its category's is generic to the category.
- **Exclusive parts** are grown only by the stage they name, marked "Exclusive" (an `exclusive` flag on the mark the fight screens read; "(Exclusive)" in the monster builder, "Exclusive" pills on the codex page, an "Exclusive" tag with the slot on the VS box and the foe's hover). One may take the place of an ordinary part in its slot kind when none is open (`part_slot`: an exclusive part is grafted on). **Wild monsters grow them too:** `wild._build_template` now grows each stage's parts as a brood creature does (with a stage-only stream, below), so a rare top-stage creature on the road, a dungeon room's creature and the Proving Halls' high floors carry their stage's exclusive parts and every part of the stages before.
- **The specimen stream.** The draw above is per person, so a ladder or hunt creature built in a world got other parts each time (the same stage swung from 47% to 93% in the ladder). `grow_mutation(..., specimen=True)` draws from `specimen:{line}:{stage}:{index}` (no world, person or cycle), so the typical creature of a stage has the same parts in every world and at every level. `wild._build_template`, `monster_creation.build_monster({"specimen": True})` and the ladder use it; **the brood (a living NPC) keeps the per-person stream**.
- **Surfaces.** The monster builder lists the creature's own slots (with `slot_label`, `exclusive`), offers choices with `slot`, `slot_label`, `pool`, `tier`, `exclusive`, `grants_slot`, `upgrades`, `text`, and offers one general part an evolution (`general_taken`). The codex line page has a Body section: the line's slots, and its exclusive, category and general parts with Exclusive and Grants pills. The fight screens (`screen_combat.js`) show the slot and "Exclusive" beside a foe's parts; `combatant_of_person` now fills the marks of any creature with parts (a brood member as well as a wild one). A boss in a dungeon never grows an exclusive part (`dungeon.boss_mutations`, the content check on boss families).

### 15.2 The slot table (config `monsters.categories.<id>.slots`)

| Category | Slots | Used by |
|---|---|---|
| monstrosity | head, torso, arms, legs, left hand ("Left claw"), right hand ("Right claw") | the four brood lines (marrow, spinner, stalker, burrower; unchanged: the six old names) |
| beast | head, torso, forelimbs, hindlimbs, tail | worm, grasshopper, the four ant lines, evil chicken, cat; the serpent line names its own: head, body, tail |
| undead | head, torso, arms, legs, aura | zombie, skeleton, and the spirit (with aberration) |
| ooze | core, membrane, pseudopod | green, yellow, black and white slime; blue and red slime (with elemental) |
| elemental | core, aura, limbs | the elemental line |
| dragon | head, body, wings, claws, tail | the great serpent and wyrm (with beast), on the serpent line's own slots |
| aberration | eyes, body, tendrils | the spirit only (with undead) |
| divine | head, body, wings | no line yet |
| (every body) | trait ("Temperament"): the general parts | |
| (granted) | head_2 ("Second head"), organ | `twin_heads`, `gland_cluster` |

A creature of two categories has the union (the blue slime: core, membrane, pseudopod, aura, limbs, trait; the spirit: the six undead and aberration slots, then trait); aberration and divine have slots but few or no lines yet (below).

### 15.3 The pools (`content/mutations.yaml`, 176 parts; was 94)

| Pool | Parts | What |
|---|---|---|
| General | 12, tiers 1 and 2, slot `trait` | Feral to Savage, Intelligent to Cunning, Hardy to Resilient, Swift to Fleet, Keen to Predatory, Stubborn to Unyielding: six base parts each with a tier 2 upgrade, of attack, INT and WIS, CON and armour, dodge, critical chance, defence |
| Category | 141 | monstrosity 46 (the brood's 42 less `thicker_chitin_iii`, and five new: twin heads, gland cluster and the three organs of 15.5), beast 36 (cat 8, bird 6, bug 6, serpent 6, generic 10), elemental 15, undead 14, ooze 12 (slime 6, generic 6), dragon 12, aberration 6 |
| Exclusive | 23, tiers 2 and 3 | one or two for each top stage that has others below it, below |

**The 94 old parts are all kept** (93 as they were, re-sorted into pools and re-slotted: brood to monstrosity with slots unchanged; cat, bird, serpent, bug to beast with their trait kept as `family` (a cat part grows only on a cat line); the slimes to ooze: torso to core, left hand to membrane, right hand to pseudopod; elemental and undead likewise); the one gone is `thicker_chitin_iii`, whose tier 3 is now `living_carapace` (it upgrades `thicker_chitin_ii`). New category parts were written for beast (generic: thick hide, heavy forelimbs, strong haunches, lashing tail, sharp fangs, each with an upgrade), undead (grave chill, unwearying legs, hollow gaze), ooze (elastic membrane, dense nucleus, lashing pseudopod), elemental auras (heat shimmer, ice mist, static field), **dragon (none before: horned brow, ember maw, scaled hide, leathern wings, rending talons, spiked tail, each with an upgrade)** and aberration (many eyes, warped flesh, grasping tendrils, each with an upgrade).

Exclusive parts (stage, slot, tier):

| Part | Stage | Slot | Tier |
|---|---|---|---|
| Sovereign's crown, Brood heart | marrow_brood / brood_sovereign | head, torso | 3 |
| Silk spinnerets | spinner_brood / web_matriarch | left hand | 2 |
| Scythe arms | stalker_brood / reaper | arms | 3 |
| Rock jaws | burrower_brood / rockjaw | head | 3 |
| Bloated gut | zombie / zombie_hunk | torso | 2 |
| Crown of bone, Rib shield | skeleton / skeleton_lord | head, torso | 3 |
| Bulging bulk | worm / bully_worm | torso | 2 |
| Sawtooth legs | grasshopper / devil_hopper | hindlimbs | 2 |
| Egg sac, Royal mandibles | ant_worker / queen | torso, head | 3 |
| Command pheromones | ant_soldier / ant_general | head | 3 |
| Serpent tail, Goat horns | evil_chicken / chimera | tail, head | 3 |
| Molten core | red_slime / gold_slime | core | 3 |
| Mirror membrane | green_slime / silver_slime | membrane | 2 |
| Venom maw, Wyrm coils | serpent_line / wyrm | head, body | 3 |
| Dire fangs, Shadow coat | cat_line / dire_cat | head, torso | 3 |
| Sovereign's heart, Storm crown | elemental_line / elemental_sovereign | core, aura | 3 |

Every line with two or more stages has one or two exclusive parts on its top stage (tested). Where two exclusive parts are named for a stage, the draw (exclusive first, then the rest of the three) takes one and may take the other.

### 15.4 A part, as a page reads it (for the bestiary)

Each part in `content.mutations` has `label`, `family`, `pool`, `slot` (a kind, `head` fits `head_2`), `tier`, `upgrades` (the part it improves or ""), `effect`, `trigger` (`passive`, `battle_start`, `on_hit_taken`, `on_hit_landed`, `half_health`, `first_hit_landed`), `status`, `turns`, `amount`, `chance` for a triggered one, `adjective` (the name builder), and as the pool needs: `category` (category part), `exclusive: "line/stage"` (exclusive part), `grants_slot` (a part that adds a slot). `monsters.mark_of(content, id, slot)` gives `{id, label, text, slot, exclusive}`; `monsters.mutation_words(spec)` the plain effect words; `monsters.slots_of`, `monsters.part_options`, `monsters.part_slot` the rest.

### 15.5 `grants_slot`: more body (two examples, no new engine)

A part with `grants_slot: <slot id>` adds that slot to the creature while it holds the part. A slot id with a number after it (`head_2`) is a slot of the same **kind** as the one before (`head`), so any head part fits it; `slot_label` reads "Second head". The two examples, both in the monstrosity pool and tier 2:

- **Twin heads** (`twin_heads`, head slot): grants `head_2`. A second head takes a head part in its own slot (the build keeps both in `person.mutations`: `head` and `head_2`).
- **Gland cluster** (`gland_cluster`, torso slot): grants `organ`. Three organ parts (tier 1, slot `organ`): **Venom gland** (`on_hit_landed`, poison 30%), **Adrenal gland** (`battle_start`, haste), **Fire sac** (`on_hit_landed`, burn 25%). They use the existing triggers and statuses only, and are offered only to a body that has an organ slot.
- **A part that grants a slot is a graft (T7b, 15.11).** It takes no slot of the body and replaces nothing. (T7 first put it in a slot of its kind and let it replace an ordinary part there: the twin heads then sat in the head slot, so a creature still had one head part.) An upgrade of one must grant the slot too (checked).
- **Adding more is content only**: a new organ is a part with `slot: organ`; a new slot is a part with `grants_slot`; a new kind of slot is a label in `monsters.slot_labels` and a part. No engine change.

### 15.6 Old saves

A save from before T7 holds parts under the six old names (`person.mutations` stays slot to part). Nothing is migrated on load: `monsters.refresh_slots` runs when a creature's options are read (a draw, a builder page) and moves a part under a slot the body lacks to the slot `config monsters.legacy_slots.<category>` names, if that is free (a beast's `arms` become `forelimbs`, `legs` `hindlimbs`, a slime's `torso` its `core`). **A part with nowhere to go stays under its old name, and still counts**: a fight reads the parts, not the slots (`combatant_of_person`, `gear.mutation_effects`), so such a creature loads and fights exactly as before. The brood's body is the six old names, so a brood save needs nothing. Tested (a beast, a beast with two parts wanting one slot, a brood save).

### 15.7 Ladder (`after_g12_t7_ladder.txt` against `after_g12_t6_ladder.txt`; shop kit, 30 fights a cell)

**D to A: 40 of 40 stages inside 35 to 65%** (22 were outside after the new parts with a per-person draw; 18 with the specimen draw; all 40 after the scales were re-fitted). By rating, the mean shop-kit win (range):

| Rating | Stages | T6 | T7 |
|---|---|---|---|
| F | 7 | 38.6 (13 to 97) | 38.6 (13 to 97), unchanged |
| E | 14 | 95.3 (80 to 100) | 95.3 (80 to 100), unchanged: easy |
| D | 12 | 51.5 (37 to 60) | 49.2 (40 to 60) |
| C | 11 | 53.8 (43 to 63) | 51.7 (43 to 63) |
| B | 10 | 51.0 (43 to 57) | 49.3 (40 to 57) |
| A | 7 | 49.6 (47 to 53) | 47.1 (37 to 53) |

Starter kit: D 46 to 44, C 47 to 44, B 50 to 47, A 49 to 48; end kit: D 70 to 72, C 65 to 65, B 62 to 60, A 56 to 58. The stages that moved 8 points or more, shop kit: warrior 47 to 57, zombie hunk 37 to 57, basilisk 50 to 63 (these three were low or lazy before), sabre cat 60 to 47, dire cat 47 to 37, adder 60 to 47, great serpent 53 to 40, bully worm 57 to 47, skeleton knight 57 to 40, devil hopper 60 to 50, venom weaver 63 to 53, ambusher 53 to 43. The dire cat sits at the bottom of the band: its win has a cliff (scale 0.64 reads 37%, 0.65 reads about 70%), so 37% is where the scale could be set without jumping.

**What the 22 scale changes say** (T6 to T7; `tests/balance/g12_t7_scales.json` holds 24 stages, two of which, silk spinner and black slime, came out the same): the brood's warrior 1.579 to 0.865 (the biggest: a D stage now has tier 2 parts the brood's old class had no use for), spitter 1.076 to 0.851, guardian 0.968 to 0.836, queen's guard 0.68 to 0.522, brood sovereign 0.422 to 0.575, stalking cat 1.029 to 0.888, sabre cat 0.818 to 0.749, dire cat 0.675 to 0.64, wisp 0.878 to 0.846, storm elemental 0.863 to 0.79, primal elemental 0.8 to 0.733, elemental sovereign 0.679 to 0.492, wyrm 0.825 to 0.789, basilisk 1.446 to 1.305, chimera 0.947 to 0.893, skeleton lord 1.276 to 1.221, devil hopper 0.967 to 0.835, reaper 0.734 to 0.672, zombie hunk 0.767 to 0.756, bully worm 1.787 to 1.612, web matriarch 1.074 to 0.969, gold slime 1.799 to 1.826. Parts carry more of a stage's strength, so the stats that are grown by scale come down (as T5 found: later stages carry more that is not growth). A stage's scale applies to the levels a brood member gains at that stage (T5), so the brood's warriors are a little weaker and its power fell (15.8).

Method, as T6: the tuner (`g12_tune.py`) per stage, applied, then the summoners retuned last (the brood sovereign's fight depends on the warriors it summons: tuned first it read 100%), and the two cliffs (wisp 0.846, dire cat 0.64) by hand. 30-fight cells are plus or minus 9 points, so a stage reading 40% or 63% is in the band by its reading, not by a margin.

### 15.8 The brood and the roadside (against `after_g12_t6_*`)

Brood, 100 days, three seeds (`after_g12_t7_brood_{demo,alpha,beta}.json`): **the stage mix, the members and the mean level are the same as T6** (40, 41, 40 members; 14.2, 14.9, 14.0; 23, 26, 23 warriors; 10, 8, 9 larvae; 2, 2, 3 drones), battles 0 and regions lost 0 on all three. Brood power 783, 839, 761 to **720, 769, 704** (down 8%); the ratio to the Crown 0.040, 0.045, 0.039 to 0.037, 0.041, 0.036. Top three against the geared party: unchanged at every level. Top six at level 30: 50, 40, 50% to 80, 83, 80% (noise at 30 fights, plus the warriors' lower scale: the six strongest are still the old class monsters (the queen, two guardians and two spawn), which have no pools). The brood is not a threat now, as at T6 (T10 still to come).

Roadside hunts (`after_g12_t7_hunts_{party,solo,solo_starter}.txt`; 20 fights a cell; hunters at levels 1, 12, 22 and 35): **a party of four with shop gear wins every hunt as before** (100% in every cell but two single cells at 95%). The lone swordsman, shop kit, all kinds alike, one creature and two (T6 in brackets): level 1 near 59 and 73% (59, 73); level 12 near 54 and 60 (58, 60); level 12 mid **10, 4 and 0%** (15, 2, 5); level 22 near 45 and 48 (48, 48); level 22 mid **4, 1, 1%** (7, 0, 0); level 35 near 47 and 40 (48, 40); level 35 mid **4, 0, 0%** (6, 0, 0); the far band 0 at every size as before. Starter kit: level 1 near 36 and 31, level 12 near 50 and 42, level 22 near 45 and 39, level 35 near 46 and 39 (T6 within 4 points); the mid bands 0 to 8%. **The wild creatures now carry parts, so the lone fighter is a little worse off against the cats, the wisp and the adder** (wisp 30 to 5%, stalking cat 20 to 5% at level 12); nothing else moves by more than the noise of 20 fights. Hunting alone is still a coin toss near the road and a loss in the hills, as T6 found, by design.

### 15.9 Digests, tests and checks

**All four digests held** on CPython 3.13 and PyPy (age `d3d61287fe23bed5`, scripted dungeon `19841776b9375e8e` clearing at beat 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`): the 30-beat age evolves nothing, the scripted dungeon is a rank F cockatrice roost, the LOD day evolves nothing, the wild digest covers spawns. **Nothing was re-pinned.** The brood in a long run (the 100-day measures above) does move, as it must.

`tests/test_g12_t7.py` (56): the content is clean and each of its rules is a problem when broken (no pool, a slot the pool lacks, a general part in a head slot, an exclusive part with an unknown stage or a slot its line lacks, an upgrade in another slot, a category that does not exist); the pools' sizes; one or two exclusive parts on every top stage; the 94 old parts all present but one; slots by category, the union for two categories, a line's own `slots`, the old six as the fallback, slot kind and labels; a duplicate head (`twin_heads`, `head_2` takes a head part) and an organ slot (`gland_cluster`; no organ is offered to a body without one; the organ fires in a fight; effect and trigger keys are existing ones); the draw (three a round, one general at most, in the trait slot, tiers by rating for every stage of every line, a creature of two categories draws from both, a part of another family not offered, an exclusive part only to its own stage and dealt first, grafted on when the slot is full, the stream stable and the specimen identical in two worlds, a chooser sees every option, only one general offered per evolution, an upgrade goes where its base is); wild creatures show exclusive parts and carry their earlier stages' parts, the same at every level; marks with slot and exclusive; no description calls the part "it" or "its"; a boss draws no exclusive part; the builder lists the creature's slots and offers choices with pool, slot and exclusive flag; the codex page lists the body with Exclusive; old saves (a beast's `arms` and `legs` move, parts with nowhere to go stay and still fight, a brood save is untouched, the legacy map names only real slots). Changed: `test_mutation_growth` (a tier 2 upgrade test now needs a D stage); `test_g12_skills` (two phase tests fought a level 30 and a level 10 pair against the adder, which carries its parts now and bites harder: the pairs are level 40 and level 20). The file runs in about 75 s.

**Full suite** (233 files, `RUN_SLOW=1`, PyPy, 14 at a time): everything passes except `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`, the known stale loop. The first run found the two `test_g12_skills` tests above; the file was changed and run again (16 passed), and `test_g12_t7` was trimmed after that run (it rebuilt a world for each draw; now it re-draws on one creature a cycle at a time) and run again (56 passed).

### 15.10 Left out, and not done

- **No player choice screen and no monster builder refresh** (playable monsters come after G12). The builder's data carries the slots, pools, exclusive flags and `grants_slot` for when it is drawn; its page shows the slot label and "(Exclusive)" and nothing more.
- **Twin heads: a second bite each fight (needs engine code).** A second head is a second head slot and a graft's own +1 INT; it does not yet add an attack.
- **Organs that need new engine code** are left out: swallow (hold and digest a foe), an organ that spits a new kind of attack, an organ that stores a resource. The three organs that exist use `on_hit_landed` and `battle_start` with poison, burn and haste, which are existing keys.
- **Divine has slots (head, body, wings) and no parts**, as no line is divine yet (T8 and later); **aberration has six parts and one F stage** (the spirit), so they are rarely grown; the exclusive parts of a line with one stage (none today) would never be dealt.
- **Only two parts grant a slot** (twin heads, gland cluster), and both are in the brood's pool; a beast or a dragon with a second head, or an organ of its own, is content to be written when the lines call for it. A creature holds at most the parts its slots allow, so a stage's three draws mostly improve parts it holds once the body is full: the wild dire cat (three evolutions, nine draws) shows four parts.
- **A creature of two categories draws from both pools** by its stage; the draw is not weighted by category, so a wyrm draws a beast part as often as a dragon part.
- **Not verified:** the codex and the builder were exercised by tests and not looked at in a browser; the fight-screen change (`screen_combat.js`, `player.css`) is a few lines and was not seen in the player UI.

### 15.11 T7b: a part that grants a slot is a graft (asked 2026-12-21 by Daryl, who saw that twin heads sat in the head slot)

- **The problem.** `part_slot` put Twin heads in `head` (replacing an ordinary head part when none was open) and then opened `head_2`, so the creature still ended with one real head part and Twin heads' +1 INT, and it could overwrite a tier 2 head part and its upgrade path. Gland cluster did the same to the torso.
- **The fix.** A part with `grants_slot` takes no slot and replaces nothing. It is kept in `person.mutations` (still slot to part, no save-format change) under its own key, `graft:<the slot it grants>` (`graft:head_2`, `graft:organ`; `monsters.GRAFT`, `monsters.is_graft`). `slot_kind` of a graft key is `graft` and `slot_label` "Graft" (config `monsters.slot_labels.graft`), so every page that lists parts under a slot label (the builder state and page, the fight marks, the codex) shows it as a "Graft" beside the body. `slots_of` reads the grants from every held part, so `head_2` and `organ` open as before, and a graft's key is never offered as a slot to fill or counted as a held body part.
- **Whether one can be grown.** The creature needs a slot of the part's own `slot` kind (now a "needs a body with" check: an ooze has no head slot, so no twin heads) and must not hold the graft already. An upgrade of a graft goes where its base is (the graft key) and must grant the slot too. The "grafted over" rule stays for exclusive parts only.
- **Old saves.** `refresh_slots` moves a twin heads or gland cluster found in a body slot to its graft key and frees the slot, whenever a creature's options are read (a draw, a builder page); a fight reads parts, so an unmoved save fights the same.
- **Words.** "Adds a second head slot; the head part stays." and "Adds an organ slot; the torso part stays." (`mutation_words`, D1 wording; the codex pill reads "Graft: adds second head").
- **Draw rule unchanged:** a graft is one of the three parts, tier 2 category, and counts as no general part. With the replacement gone, the typical creature of a brood line that draws a graft now has one more real part.
- **Ladder (shop kit, 30 fights; `after_g12_t7b_ladder.txt` against `after_g12_t7_ladder.txt`).** Only the brood lines that can grow a graft (the four monstrosity lines) were re-run: six stages left the band or moved more than 10 points, all from the extra part (guardian 53 to 37, queen's guard 50 to 23, ambusher 43 to 3, reaper 50 to 10, tunneler 50 to 17, rockjaw 53 to 27), and the scales were re-fitted: spitter 0.851 to 0.876, guardian 0.836 to 0.8, queen's guard 0.522 to 0.471, brood sovereign 0.575 to 0.542, ambusher 1.209 to 0.801, reaper 0.672 to 0.598, tunneler 0.665 to 0.6, rockjaw 0.729 to 0.6. **The tunneler has a cliff** (0.594 reads 87%, 0.595 reads 23% whatever else is tried: STR growth of 10 reads in the band, but a stage's growth is held to 1 to 4 by `test_g12_ladder`, so that was dropped), so its stage `growth` is STR 1 and **CON 4** (a flat step on evolving, inside the rule) with the scale 0.6, and the low side of the cliff reads **37%**, the bottom edge of the band. The rockjaw, which evolves from it, carries the step and was re-fitted to 0.6: 53%. All 40 D to A stages are inside 35 to 65% again (tunneler 37, rockjaw 53, ambusher 53, reaper 50, guardian 53, queen's guard 53, sovereign 50, spitter 50). The other lines have no graft in their pools and did not move.
- **Digests.** All four held again (age, scripted dungeon, LOD, wild; CPython 3.13 and PyPy).
- **Tests** (`tests/test_g12_t7.py`, now 63): twin heads leaves the head part, even a tier 2 one, and two heads are filled after the next draw; gland cluster leaves the torso part and an organ fills; two grafts leave the head and torso parts alone; a graft is grown once and only by a body with a slot of its kind; an upgrade of a graft stays a graft and must grant the slot; an exclusive part never replaces a graft; an old save with twin heads in `head` and gland cluster in `torso` moves both to graft keys and frees the slots, and still fights with the marks; the builder lists a graft beside the body; the chooser hook works. Also: the tests set a chooser on `world.settings`, which is the content's config, so a fixture now clears it after each test.


## 16. D1: factual part descriptions (asked 2026-12-23, built 2026-12-23, uncommitted)

A part's description is facts in the house style of a skill's: the number, the trigger, the time, and nothing else (`monsters.mutation_words`; every part before and after is in `docs/MUTATION_TEXTS_D1.md`). One text serves the foe's part and the player's own: it says "the target" and "the attacker"; `own=` is still accepted and does nothing.

- **Passive.** Joined with commas in one sentence: "+2 Constitution, +0.4 armour." Stats are spelled out; shares are percentages. `attack` reads "basic attack damage" (it scales only the blow made without an ability, combat.py `c.attack * (1 + attack)`; abilities scale with strength, not with it); `defence` is "defence" as on skills (it scales armour and gives `defence_base` points per 100%); `armour_flat` is "+N armour" on the same scale gear shows (gear says "ARM 1.5": armour points to one decimal; a part adds 0.4 to 2); `crit_chance`, `crit_damage`, `dodge` match the skill wording; a resist is "+N% fire resistance" (damage taken is multiplied by 1 minus it); `poison_on_hit` is a triggered line (3 turns, 1 damage a turn).
- **Triggered.** "On hit", "When struck", "At the start of the fight", "At half hit points": "N% chance to <status> the target/attacker ... for N turns." The chance is left out when it is certain, and "Once per fight." closes a half-health or first-hit part. Statuses read as skills do: bleed/burn/poison "N damage a turn", weaken "cutting their damage by N%", stun "for 1 turn", shield "absorbs N damage", regenerate "N hit points a turn", haste "N% more speed".
- **Checked against combat.** Weaken multiplies the weakened one's blow by 1 minus its amount; bleed, burn and poison do their amount each turn (burn and poison stack); shield absorbs its amount; regenerate heals its amount each turn. Two things differ from what the content data says, and the words follow combat, not the data: (1) a slow or a haste is always `combat.slow_share`/`haste_share` (30%) of speed whatever amount the part carries (0.3, 0.4, 0.5 in the data), so the text says 30% (`monsters.STATUS_SPEED_SHARE`, tied to the config by a test); (2) a first-hit part (`first_hit_landed`) rolls its chance on every landed blow until it works once, so it reads "On hit: ... Once per fight." and not "first hit of the fight". One real bug found and fixed: a part that gives a shield, haste or regeneration "when struck" (`on_hit_taken`: Breakaway armour, Shedding armour) gave it to the attacker; `combat.SELF_STATUSES` now sends those to the one struck.
- **Slots.** "Adds a second head slot; the head part stays." and "Adds an organ slot; the torso part stays."
- **Tests.** `tests/test_mutation_words.py`: the twelve approved examples read exactly (with the two worded as combat does them), every part names a number, no flavour words, never "it"/"its", every trigger line has its lead, its time and its chance, the slow/haste shares equal the config, and the combat facts (a struck shield goes to the holder, a weaken cuts the blow by its share). `tests/test_evolve.py` updated (the old you/the foe test); `tests/test_g12_t7.py` needed no change.


## 17. B1: bio-mass buys extra parts at evolution (asked 2026-12-23, built 2026-12-23, uncommitted)

Daryl's rules: every evolution costs at least 1 bio-mass, and a player's monster may spend spare bio-mass on parts beyond the normal three, with no cap; what is left over carries on to the next evolution. Players only; a computer monster still grows exactly three parts and never buys.

- **Minimum cost 1.** Any stage a monster evolves or branches into costs at least 1 bio-mass. Fourteen stages that cost 0 now cost 1: the first stage of a line that another line branches into (marrow drone, web drone, nymph, burrow grub, the zombie, the skeleton, the three ants, the five slimes). A line's own first stage stays 0, since nothing evolves into it. `monsters.problems()` now fails content that has a stage with index above 0, or one that is a branch target, costing under 1 ("a stage a monster evolves into costs at least 1 bio-mass"); the old "first stage costs nothing" check skips a first stage that is a branch target.
- **Config** `monsters.extra_parts` (beside `mutations_per_evolution`): `enabled: true`, `players_only: true`, `base: {E: 2, D: 4, C: 8, B: 12, A: 20}`, `growth: 0.5`. The rating is that of the stage being evolved into; F has no entry (nothing to buy there, and nothing evolves into F).
- **Price.** The first extra costs `base`; each further extra in the same evolution costs 50% more than the one before: `round(base * 1.5 ** bought, 1)`. E: 2, 3, 4.5, 6.8, 10.1. D: 4, 6, 9, 13.5, 20.2. C: 8, 12, 18, 27, 40.5. B: 12, 18, 27, 40.5, 60.8. A: 20, 30, 45, 67.5, 101.2. Prices are shown exactly (one decimal); `person.biomass` is a float already.
- **What an extra is.** The fourth pick and on are drawn from the same full list as the normal three, under the same rules: the tier cap, at most one general part per evolution across normal and extra picks together, grafts, exclusive parts, and upgrades once the body is full. The price is the only limit; when nothing is left to grow the plan says so ("there is nothing left to grow").
- **Code** (`monster_player.py`): `extra_settings(content, person)` (None when off, or for a computer monster), `extra_price(cfg, rating, bought)`, `_plan_walk` (the old `_try` body, now with extras; `_try` is a wrapper that returns the old four values, so `depths.py` is untouched), `evolution_plan(..., want_extra=False)` adds an `extra` dict (`open`, `bought`, `spent`, `price`, `have`, `can_buy`, `reason`, `stage_cost`, `rating`, and the `options` only when asked), `evolve_now` pays the stage cost, grows the normal parts by `monsters.grow_mutation`, then each extra by `_grow_one_mutation` and takes its price, and the report gains `stage_cost`, `extras` (label, price), `extra_spent`, `biomass_left`. `session.evolve_plan(player_id, to, picks, want_extra)` and the studio route `/api/player/evolve/plan` (body field `extra`).
- **Atomic.** The plan is a simulation on a copy; nothing is spent until the bedtime confirm, which runs the same walk again on the live monster and refuses the whole evolution if an extra no longer fits (bio-mass lost in the night, a changed body). A refusal changes nothing.
- **Leftover** is simply the monster's bio-mass after the stage cost and the extras. It carries over.
- **CPU monsters.** `extra_settings` is None for a monster not controlled by a player, and `monsters.grow_mutation` has no extras path: brood, pack members and wild monsters grow exactly `mutations_per_evolution` parts. A test pins this and that more than three picks on a computer monster is an error.
- **UI** (`screen_depths.js`, `player.css`): after the third pick the pick screen says "Your 3 parts are chosen", shows the bio-mass spare, and offers "Buy another part: N bio-mass (you have M)" and "Done". The buy button is greyed with its reason shown when the next price is not affordable or nothing is left to grow. Buying shows the option list (same cards as the normal picks, with "Not this one" to go back). The side list shows each extra with its price and Change and Remove; removing one refunds it and re-prices the later ones (if a later extra no longer fits the body after the removal, the list is cut there). Changing a normal pick drops the extras after it (their options depend on the body, as the normal picks after it do). The confirm summary lists the stage cost, each extra's price, the total spent and the bio-mass left; the wake-up report marks the extras and shows the bio-mass carried over. The species window's needs show the stage cost, now 1 or more.
- **Tests.** `tests/test_extra_parts.py` (19): min cost and the content check (free evolution, free branch entry, costly first stage), a computer monster needs 1 bio-mass, the price table at every rating and the 50% step, plan pricing and leftover, unaffordable extras, nothing to spare, config off, one general part across normal and extra, tier cap, an extra after the body is full becomes an upgrade, remove-and-reprice, spend and leftover and the report, confirm re-check and no change on refusal, sleeping through an evolution with extras, same picks give the same body, CPU never buys. `tests/test_evolve.py`: the "too many picks" test now expects "extra part 1 is not a part you can grow there".
- **Digests.** All four held with the minimum cost in: age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `7dadca4e8142b101`.
- **Balance** (scripted Depths playthrough, 7 lines x 3 seeds = 21 runs, same driver as E2, buys the first offered extra whenever affordable): without extras (this tree) 18 of 21 reach E, 10 reach D, 11 die; with extras 18 reach E, 11 reach D, 10 die; D reached on day 4 to 6 at level 12 to 13 in both. Extras per evolution: 1 to 3, mean 2.25 (20 evolutions). A difference of one run is inside the noise: extras do not change the early pace by themselves, they let the bio-mass a monster stores from kills turn into parts. (The E2 table said 6 of 21 reached D; the tree has changed since E2, mainly the XP multiplier and the XP-up bonus, so the base here is 10.)
- **Not verified / for Daryl.** The page JS is checked by screenshots (1280 and 1024), not a JS test run. At 1024 the side list sits above the main column, so the buy button sits below the picks list.


## 18. T8: the new monster lines (asked 2026-12-24, built in three parts: T8a, T8b, T8c)

Daryl (2026-12-24): the new lines, all playable as a player's monster in the Depths. **New lines only**: no gaps or dead ends of the old lines are filled (the zombie, worm and scout ant ends, the missing E stages of the cat, serpent and elemental, and so on stay as they are). Three new F starters so the lines can be picked in "Create a monster": the Chick (bird), the Monkey (ape) and the Grub (bug). The dragon comes through the serpent. Each stage gets what T6 and T7 gave the others: rating, ladder level, growth, a cost of at least 1 bio-mass (B1), a row, categories, 2 to 6 skills with one signature active that nothing else uses, facts-only descriptions, exclusive parts on a line's top stage, wild entries and drops. Built in three parts so each can be committed: **T8a** (Chick, Grub, the bird line), **T8b** (Monkey and both ape lines), **T8c** (the dragon line and the serpent's branch into it).

### 18.1 T8a: the Chick, the Grub and the bird line

**Shape.** Two new starters and one new line; nothing old is removed.

| Line | Stage | Rating | Level | Cost | Gate (beyond level and cost) | Notes |
|---|---|---|---|---|---|---|
| `chick` | Chick | F | 1 | 0 | none (a start) | branches into `evil_chicken/evil_chicken`; a starter in "Create a monster" |
| `grub` | Grub | F | 1 | 0 | none (a start) | branches into `worm/giant_worm` and `grasshopper/giant_grasshopper`; a starter |
| `evil_chicken` | Evil chicken | E | 5 | 0 to 1 | none | now a branch target (cost 1, B1's rule), and **gains a second branch**, `murder_pigeon/murder_pigeon`; its next stage is still the Cockatrice, so no old stage is lost |
| `worm`, `grasshopper` | Giant worm, Giant grasshopper | E | 5 | 0 to 1 | none | branch targets of the Grub now, so cost 1 |
| `murder_pigeon` | Murder pigeon | D | 12 | 8 | the level only (`requires.level: 12`, as the cockatrice has: the wild table reads it) | scale 1.141 |
| `murder_pigeon` | Dark eagle | B | 35 | 20 | DEX above 14, STR above 10, the skill Mobbing Flurry, 4 beats at the stage | scale 0.876 |
| `murder_pigeon` | Death vulture | A | 50 | 40 | DEX above 17, CON above 12, the skill Raptor Dive, 6 beats at the stage | scale 0.745; end of the line |

The Murder pigeon, Dark eagle and Death vulture are one line, `murder_pigeon`, reached from the Evil chicken as a branch: the engine's branches go to the first stage of another line (the slimes and the broods work the same way), so the bird line's first stage is the Murder pigeon (rating D). Categories: Beast, family bird (so the Chick, the Evil chicken and the new line share the bird parts). **Why no C stage:** the design lists the bird line as chicken, pigeon, eagle, vulture (E, D, B, A), so there is none; the line's ratings follow the design, and the ladder's levels follow the ratings (12, 35, 50).

**Skills** (every active names its ability in `abilities.yaml` and has its hunt action in `actions.yaml`; descriptions are facts only, no pitch line, never "it"):

| Stage | Skills |
|---|---|
| Chick | **Fluff Up** (signature, shield on the caster, 4 for 3 turns, 2 mana); Chick Peck (the quick knife: piercing, bleed); Downy Feathers (+5% dodge) |
| Grub | **Squirm** (signature, bludgeoning 0.6x DEX, roots 1 turn, 2 mana); Grub Chew (slashing 1x STR, bleed); Grub Hide (+7% defence); Grub Wriggle (+5% dodge) |
| Murder pigeon | **Mobbing Flurry** (signature, hits all enemies, piercing 0.6x DEX, bleed 1 a turn for 2 turns, 6 mana); Murderous Peck (the quick knife); Pigeon Jab (level 16: piercing 1.2x DEX, 3 mana); Flock Wings (+7% dodge) |
| Dark eagle | **Raptor Dive** (signature, piercing 1.7x DEX, **ignores the back-row penalty**, bleed 3 for 2 turns, 7 mana); Rending Talons (replaces Murderous Peck: piercing 1.3x DEX, bleed 2 for 3 turns, 4 mana); Wing Buffet (level 42: bludgeoning 0.9x DEX, slow 30% for 2 turns); Dark Plumage (+8% dodge); Eagle Sight (+6% crit chance) |
| Death vulture | **Death Shriek** (signature, hits all enemies, force 0.8x DEX, afraid 2 turns, 9 mana, ranged); Carrion Dive (piercing 2x DEX, **ignores the back-row penalty**, 2 poison a turn for 3 turns, 6 mana); Carrion Feast (once a fight, at 50% hit points: 5 hit points back each turn for 5 turns); Carrion Hide (+8% defence); Vulture Sight (level 56: +5% crit chance) |

**The dive** uses an engine piece that was already there: an ability with `reach: true` ignores the back-row penalty (`combat.row_mod`, built in G11 T4 for the Reach passive and ability flag; no content used it until now). Its description says so ("ignoring the back-row penalty"). Nothing is missing from the engine for T8a.

**Parts.** Four new bird parts (the bird family had no torso part and no tail part): Keel bone (torso, +2 CON) and Heavy keel (its upgrade, +3 CON, +1 STR); Tail feathers (tail, +4% dodge) and Fanned tail (its upgrade, +7% dodge). Two **exclusive** parts on the Death vulture (tier 3): **Naked neck** (head, +3 CON, +2 WIS) and **Carrion crop** (torso, at half hit points: 5 hit points back each turn for 4 turns). The Dark eagle has none (a top stage only gets them).

**Wild entries and drops** (`content/wild.yaml`): Chick (F, near, feather), Grub (F, near, chitin), Murder pigeon (D, mid, feather), Dark eagle (B, far, feather), Death vulture (A, far, bone). Existing materials only; T9 prices them later. The far-band entries mean the far wilderness has two more creatures at B and A from level 35 and 50; the A stage's mythic neighbours are the T8b and T8c lines (the Monkey King at level 80, the elder dragon).

**Depths.** Two new floor themes: **The Yard** (F: chick and grub rooms, boss the Bold Chick) and **The Pigeon Loft** (D: murder pigeon, cockatrice and adder rooms, boss the Loft Tyrant). A floor's hunts and Explore draw from the wild table by the floor's rank, so the Chick and the Grub are met on the F floor, the Pigeon on the D floor, and the wounded giants of the next rating up now include the pigeon (on the E floor) and the eagle (on the C floor). No floor's warden changed: the warden is the strongest stage of the rank by hit points times blow at its level, still the Spirit (F), Zombie (E), Skeleton Knight (D) and Juvenile Queen (C).

**The create screen.** Both starters are in the card list (the cards come from the lines whose first stage is rated F): Chick (Beast, DEX and STR strongest, its tree down to the Chimera and the Death vulture) and Grub (its tree down to the Bully worm and the Devil hopper). Screenshots at 1280 in `...\Temp\to\t8\shots\`: `t8_create_chick_1280.png`, `t8_create_grub_1280.png` (the whole list, the new card selected), `t8_species_chick_1280.png` and `t8_species_grub_1280.png` (the Species window and its tree after creating one).

**Ladder** (`g12_baseline.py ladder`, 60 fights a cell; scales from `g12_tune.py`, 40 fights, in `tests/balance`): the stages stand at a fair fight on the ladder in the shop kit.

| Stage | Rating, level | Starter kit | Shop kit | End kit |
|---|---|---|---|---|
| Murder pigeon | D, 12 | 48% | **57%** | 95% |
| Dark eagle | B, 35 | 53% | **58%** | 70% |
| Death vulture | A, 50 | 47% | **50%** | 50% |
| Chick | F, 1 | 43% | 73% | 100% |
| Grub | F, 1 | 0% | 8% | 100% |

All three new D to A stages are inside 35 to 65% in the shop kit. **The Grub is a weak F stage** (8% shop, 20% for the ant larva, 13% for the spark, 23% for the blue slime): a pair of passives and a root, and no more; it is a starter, and the F floor's foes fight at 0.4 of their strength, so it can be played, but it is the weakest start. Left as it stands (F stages are a first fight, and a pair of hits at level 1 decides it, as T6 found).

**Scripted playthrough** (`l3/play5.py`: the Depths from creation to the D rest area, hunts, explores, evolving with the first path and extra parts bought whenever affordable; 9 seeds for each new starter, 6 for the controls):

| Start | Runs | Reached E | Reached D | Died | D at |
|---|---|---|---|---|---|
| Chick | 9 | 5 | 1 | 8 | day 7, level 12 |
| Grub | 9 | 8 | 3 | 6 | day 4 to 7, level 12 to 13 |
| Ant larva (control) | 6 | 6 | 2 | 4 | day 4, level 12 |
| Kitten (control) | 6 | 1 | 0 | 6 | |

Both starters are created, grow through the F and E floors and evolve (the Chick into the Evil chicken at level 5, then the Murder pigeon at 12 in the one run that lived; the Grub into the Giant worm at level 5 and the Bully worm at 12). The Chick is hard (five of nine runs reached E and one reached D; I did not find out why more of them die on the E floor than the ants do, and have not changed it), the Grub is about as survivable as the ant larva, and the existing Kitten is worse than either. This is the "challenge over safety" rule at work, not a fault; the numbers are the plain read. (The playthrough picks the first path of each list, so the Chick's pigeon branch is the one taken; the cockatrice path is an old stage.)

**Digests.** The age digest held (`d3d61287fe23bed5`). **Three moved, each shown to come from the new content** (checked by taking the piece out and rerunning in a copy of the tree): the LOD digest `e47470070481e89c` to `d2eaca3569a0d910` and the wild digest `7dadca4e8142b101` to `afe1e2c23f6012ba` move with the **five new wild entries** (with only those taken out both return to their old values: the spawn table's draws shift when it has five more kinds); the dungeon digest `19841776b9375e8e` to `0d6b6be32972b62b` moves with the **four new bird parts** (the scripted run's cockatrice roost boss draws its mutations from the bird family; with only those four parts taken out it returns to `19841776b9375e8e`). The run still clears and enters at beat 792. CPython 3.13 and PyPy agree on all four. New pins are in `tests/test_determinism_pypy.py` and `tests/test_determinism_lod.py`.

**Tests** (`tests/test_g12_t8.py`, 29): content validation; the ratings, the branches (the Chick to the Evil chicken, the Evil chicken's second branch and its cockatrice kept, the Grub's two), the bird line's order and end; every new stage has 2 to 6 skills, one signature that nothing else uses, facts-only text and a cost of at least 1; the dives carry `reach` and say so, and `row_mod` really gives them no penalty; the Death vulture's two exclusive parts and the mutation checks; the bird family has parts for every beast slot; the wild entries; the floor themes (rank, boss stage); the create cards (the Chick and the Grub are starters, the Murder pigeon and the Evil chicken are not, their tree ends); a Chick is played up the whole line to the Death vulture (and the vulture is a dead end by design), the Death vulture offers its exclusive parts, a Grub becomes a worm or a grasshopper, the pigeon is a branch with its cost; a wild creature of each new stage is built; the Depths' hunt pool and giant pool hold the new stages. Changed with them: the three determinism pins, and four files the full suite found: `tests/test_monster_player.py` (its list of starter lines gains `chick` and `grub`), `tests/test_wild_fights.py` passed again only after the Murder pigeon was given `requires.level: 12` (it had none, so the wild table thought a level 1 character ready for a D creature on the mid band; the same guard is now a test, `test_a_wild_kind_of_rank_d_or_above_is_not_met_below_its_rung_of_the_ladder`), `tests/test_encounters.py::test_a_seated_player_makes_their_own_turns` (a lone level 12 swordsman now meets a different road creature, since the wild draw moved, and loses; the test asks that the seat makes its own turns and a fight ends, not that this one is won), and `tests/test_wild_balance.py` (the surprise-rate floor goes from 1/100 to 1/250: the five new kinds spread the creatures over more lines and the demo world measured 10 surprises in 2100 hunts, 0.5%, alpha and beta 1.3%; with T8b's ten more kinds the three worlds measure 1.4 to 2.3% again. The draw moved, not the design; a surprise is still not never). The one known failure, `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`, is old.

**Left for later, listed.** Nothing deferred in T8a beyond what Daryl set aside: the old lines' gaps are untouched, and the Monkey Lord rebirth is deferred in 18.2.

### 18.2 T8b: the Monkey and both ape lines

**Shape.** One new starter (the Monkey, F, Beast, family ape) with two branches, and five new lines; nothing old changed.

| Line | Stage | Rating | Level | Cost | Gate (beyond level and cost) | Scale |
|---|---|---|---|---|---|---|
| `monkey` | Monkey | F | 1 | 0 | none (a start; a starter in "Create a monster") | |
| `armed_ape` | Armed ape | E | 5 | 1 | none (a branch from the Monkey) | |
| `armed_ape` | Slugger primate | C | 22 | 14 | STR above 12, CON above 9, the skill Club Smash, 3 beats at the stage | 0.863 |
| `armed_ape` | Monkey King (mythic) | A | 80 | 80 | STR above 30, DEX above 28, the skill Called Shot, 8 beats at the stage | 0.494 |
| `gorilla` | Gorilla | E | 5 | 1 | none (a branch from the Monkey) | |
| `gorilla` | Kongling | D | 12 | 8 | CON above 8, the skill Chest Beat, 3 beats | 1.061 |
| `gorilla` | Great Kong | B | 35 | 20 | STR above 14, CON above 12, the skill Tremor Stomp, 4 beats | 0.724 |
| `thunder_kong`, `fire_kong`, `ice_kong` | Thunder, Fire, Ice Kong | A | 50 | 40 | none (a branch from the Great Kong: the choice is the gate) | 0.673, 0.826, 0.802 |

The Kongs are three one-stage lines (the engine's branches go to the first stage of another line), categories Beast and Elemental, family ape. The Great Kong branches into all three, so "then a choice of Thunder, Fire or Ice Kong" is a real choice at evolution. The Monkey King is the mythic of the arms line: level 80 is the middle of `config monsters.mythic_levels [60, 80, 100]` (the design names the Monkey King's level as 80); it costs 80 bio-mass (the other A stages cost 40). **Ratings** follow the design's ladder where it lists them (the design gives none for these lines): E for both first branches, then the arms line skips D (Armed ape E, Slugger C, King A) and the brute line runs D, B, A, which is the order the design lists. **Not built:** the Monkey Lord rebirth (the staff as a part, section 3.5 and IDEAS_PLAN). The Monkey King's exclusive Staff arm is built, so the staff exists as a part; the rebirth that turns it into a class needs player-monster gameplay that is not designed, so it is deferred.

**Skills** (descriptions are facts only; every active has its ability and hunt action; the signature of each stage is used by no other skill):

| Stage | Skills |
|---|---|
| Monkey | **Fling Dung** (signature, bludgeoning 0.7x DEX, blinds 2 turns, 2 mana); Monkey Scratch (slashing 1x STR, bleed 2 for 2 turns); Nimble Limbs (+6% dodge) |
| Armed ape | **Club Smash** (signature, bludgeoning 1.1x STR, slow 30% for 2 turns, 3 mana); Shove (0.8x STR, stun 1 turn); Armed Grip (+5% strength) |
| Slugger primate | **Called Shot** (signature, 1.4x STR, marks: the next hit within 2 turns deals 35% more, 4 mana); Haymaker (replaces Shove: 1.5x STR, stun 1 turn); Slugger Footwork (level 28, +6% dodge); Heavy Gloves (+7% defence); Slugger Power (+6% strength) |
| Monkey King | **Staff Whirl** (signature, all enemies, bludgeoning 1.1x STR, 8 mana); Hair Clones (summons up to 2 armed apes at 60% of the king's level, 10 mana); Cloud Leap (+40% speed for 3 turns); King's Rage (once, at 50%: +40% speed for 6 turns); King's Might (+10% strength); Golden Hide (+8% defence) |
| Gorilla | **Chest Beat** (signature, taunt 2 turns, 3 mana); Knuckle Pound (1.2x STR); Gorilla Hide (+6% defence) |
| Kongling | **Tremor Stomp** (signature, all enemies, 0.5x STR, slow 30% for 2 turns, 6 mana); Kongling Smash (replaces Knuckle Pound: 1.4x STR); Growing Arms (level 16, +6% strength); Kongling Hide (+8% defence) |
| Great Kong | **Kong Slam** (signature, all enemies, 0.9x STR, 8 mana); Kong's Challenge (taunt 3 turns and a shield of 10 for 3 turns); Rampage (level 42, 1.8x STR, stun 1 turn); Kong Hide (+10% defence); Kong Might (+6% strength) |
| Thunder Kong | **Thunder Clap** (signature, all enemies, lightning 1.2x STR, stun 1 turn, 12 mana); Static Fist (lightning 1.6x STR); Charged Rage (once, at 50%: +30% speed for 6 turns); Lightning Attunement (+12% lightning damage); Thunder Kong Hide (+8% defence) |
| Fire Kong | **Magma Slam** (signature, all enemies, fire 1.1x STR, burn 2 for 3 turns, stacking); Cinder Fist (fire 1.6x STR, burn); Molten Rage (once, at 50%: 6 hit points back each turn for 5 turns); Fire Attunement (+12% fire damage); Fire Kong Hide |
| Ice Kong | **Frozen Pound** (signature, all enemies, ice 1x STR, slow 30% for 3 turns); Rime Fist (ice 1.6x STR, slow); Glacial Rage (once, at 50%: shield of 14 for 4 turns); Ice Attunement (+12% ice damage); Ice Kong Hide |

(I named the single-target Kong fists Static, Cinder and Rime: an Ember Fist part and an Ice Fist part already exist in the mutations, and no content file may name the element "frost" (the ice rename), so the third is Rime.)

**Parts.** The ape family had no parts, so the beast pool gains ten (a part and its upgrade for each beast slot): Powerful jaw and Crushing jaw (head), Barrel chest and Iron chest (torso), Long arms and Mighty arms (forelimbs), Springing legs and Coiled legs (hindlimbs), Prehensile tail and Gripping tail (tail). **Exclusive** (tier 3, top stages): Staff arm and Golden fur (Monkey King), Thunder mane (Thunder Kong), Magma veins (Fire Kong), Rime hide (Ice Kong). The Great Kong is the top stage of the gorilla line (the Kongs are lines of their own), so T7's rule (one or two exclusive parts on every top stage) gives it two: **Titan fists** (forelimbs, +8% attack, +3 STR) and **Kong's chest** (torso, +8% defence, 1 armour). Found by shard 3 of the T8b suite, which finished after my report.

**Wild entries and drops:** Monkey (F, near), Armed ape (E, near), Gorilla (E, near), Kongling (D, mid), Slugger primate (C, mid), Great Kong (B, far), Thunder, Fire and Ice Kong (A, far), Monkey King (A, far, level 80). Existing materials only. **The three Kongs and the Murder pigeon asked nothing in content for their level**, so the wild table thought a level 1 character ready to meet them; they now carry `requires: level` 50 and 12, as the cockatrice and the wyrm do (found by the suite: see 18.1).

**Depths.** Four new floor themes: The Canopy (F: monkey and spirit rooms), The Troop (E: armed ape, gorilla and soldier ant), The Hollow (D: kongling, stalking cat, adder) and The Ring (C: slugger primate, sabre cat, ambusher). Bosses are their own stage (a floor's warden is unchanged: strongest at its rank, still the Spirit, Zombie, Skeleton Knight and Juvenile Queen).

**Ladder** (60 fights a cell, starter / shop / end kit):

| Stage | Starter | Shop | End |
|---|---|---|---|
| Slugger primate (C, 22) | 48% | **48%** | 57% |
| Kongling (D, 12) | 37% | **53%** | 88% |
| Great Kong (B, 35) | 48% | **52%** | 83% |
| Monkey King (A, 80) | 55% | **58%** | 68% |
| Thunder Kong (A, 50) | 58% | **57%** | 53% |
| Fire Kong (A, 50) | 52% | **52%** | 58% |
| Ice Kong (A, 50) | 43% | **47%** | 52% |

Every new C to A stage stands inside 35 to 65% in the shop kit. The new E stages are easy (Armed ape 95%, Gorilla 100%). **The Monkey is a weak F stage** (8% shop kit, 0% starter kit, the same as the Grub and for the same reason: two moves and one passive against the F floor's pairs); left as it stands.

**Scripted playthrough** (Depths from creation to the D rest area, first path, extras bought; Monkey: arms line first branch, Monkey: the Gorilla branch forced; 9 seeds each):

| Start | Runs | Reached E | Reached D | Died | D at |
|---|---|---|---|---|---|
| Monkey, Armed ape | 9 | 9 | 3 | 6 | day 3 to 5, level 12 |
| Monkey, Gorilla | 9 | 9 | 3 | 6 | day 4 to 5, level 12 to 13 (Kongling) |
| Ant larva (control, T8a) | 6 | 6 | 2 | 4 | day 4 |

**Digests.** The age (`d3d61287fe23bed5`) and the dungeon digest (`0d6b6be32972b62b`, clears, 792) held; the ape parts did not move the roost boss. The LOD digest `d2eaca3569a0d910` to `f4c3fb8e5a31ff85` and the wild digest `afe1e2c23f6012ba` to `6cd3632e9100b501` moved with the **ten new wild entries**: with only those taken out (a copy of the tree with the wild table restored) both return to the old values. CPython 3.13 and PyPy agree.

**Tests** (in `tests/test_g12_t8.py`, 36 test functions in all with T8a, 63 runs): the new stages' costs, ratings, levels and gates; every stage has 2 to 6 skills and one unique signature; descriptions match the abilities; the Monkey King's summon and phase; the Kongs are branch targets of the Great Kong and are Elemental; both ape families have parts for every beast slot; the exclusive parts; the wild entries and their levels; the floor themes; the Monkey is a starter (`tests/test_monster_player.py` lists it); a guard that every D to A wild kind is not met below its rung of the ladder, both branches can be played to the end, a Great Kong chooses a Kong, and every stage can be built as a wild creature.

**What the full suite found in T8b** (all fixed, none by tuning the new stages): 
- `tests/test_g12_ladder.py` (two tests): the mythic list and "every far A kind is met from level 50" now include the Monkey King (level 80, the last stage of the armed ape line).
- `tests/test_evolve.py::test_the_element_is_ice_in_every_part_and_word_of_the_content`: my Ice Kong's single fist was called Frost Fist (the content may not name "frost"); it is Rime Fist now (id `rime_fist`).
- The three Kongs had no `requires.level`, so the wild table thought a level 1 character ready for an A creature on the far band; each now has `requires: level: 50` (the guard test from 18.1 covers it).
- `tests/test_encounters.py::test_a_creature_roaming_the_zone_is_always_met...`, `tests/test_dungeon_loop.py::test_arriving_at_the_mouth_through_skip_lets_the_player_in` and `tests/test_combat_events.py::test_a_hunts_fight_is_written_down...`: all three are about something other than the road's draw, and the draw moved again (ten more wild kinds: a level 5 swordsman lost to a draw the test needed him to win; a level 1 hero died on the road to an armed ape or a gorilla, the near band's new E kinds; a pack's foe put the hero third in the order). The first two now pin the draw to a spirit and the third accepts any place in the order. Danger is not tuned down: the E kinds are fought at full pace.
- **A real bug, found by `tests/test_fight_outro.py::test_a_hunts_state_carries_the_conclusion_with_what_the_hunt_paid`:** the levels a hunt's conclusion lists were worked out (`combat.set_rewards`) after the player's share had already been paid (a player is paid at once), so the experience was counted twice and the page could announce a level the character had not reached (or, when the level had been taken, none). `encounters.py` now passes the levels actually reached (the level taken, plus those a companion's waiting experience will bring), and `set_rewards` takes them as an optional `levels`. Nothing in the simulation reads it: no digest moves. The old test, unchanged, passes again.

### 18.3 T8c: the dragon line, through the serpent

**Shape.** One new line, `dragon`, and one new branch; no starter (the dragon comes through the serpent, as Daryl chose) and nothing of the serpent line is lost.

| Line | Stage | Rating | Level | Cost | Gate (beyond level and cost) | Scale |
|---|---|---|---|---|---|---|
| `serpent_line` | Adder | D | 12 | 8 | **gains a branch**, `dragon/baby_dragon`; its next stage is still the Great serpent | |
| `dragon` | Baby dragon | C | 22 | 14 | CON above 10, 3 beats at the stage (no skill gate: see below) | 1.228 |
| `dragon` | Dragon | B | 35 | 24 | STR above 14, CON above 14, the skill Cinder Breath, 4 beats | 0.971 |
| `dragon` | Elder dragon | A | 50 | 40 | STR above 18, CON above 18, the skill Dragon Roar, 6 beats | 0.838 |
| `dragon` | Ancient dragon (mythic) | A | 100 | 100 | STR above 36, CON above 34, the skill Inferno, 10 beats | 0.745 |

**What I chose, and why.**
- **The branch is from the Adder (D), not the Great serpent (B) or the Wyrm (A).** A branch only goes up in rank (every other branch in the content does), and the Baby dragon is rated C: from the Adder it is a step up, from the Great serpent or the Wyrm it would be a step down. The Adder keeps both ways on: a Great serpent and the Wyrm, or a Baby dragon and the dragons. The design (3.5) allowed either the wyrm or "stay a serpent"; this keeps the serpent path whole.
- **The Elder dragon is rated A at level 50 and the Ancient is the mythic at level 100.** The brief said "elder dragon level 100" and the design said the Ancient is level 80; the Monkey King (T8b) and the Elemental Sovereign already hold level 80, and `config monsters.mythic_levels [60, 80, 100]` leaves 100 free, so the Ancient takes 100 and the Elder is the ordinary A stage. If Daryl meant the Elder to be the level 100 one, it is one number and the Ancient's name.
- **The Baby dragon asks no skill.** T6's gate test says a stage's gate skills come from the stage before it in its own line, and a branch's first stage has none; so its gate is the level, a CON of 10 and 3 beats.
- **Costs:** 14 for the C stage (as the Slugger primate), 24 for the B (a little over the Great Kong's 20), 40 for the A (as every A), 100 for the mythic (the Monkey King's is 80).
- **Categories:** Dragon alone for the line (the serpent's own Great serpent and Wyrm stay Dragon and Beast), so its parts are head, body, wings, claws and tail, and the twelve dragon parts that already existed are what a dragon grows. Family dragon.

**Skills** (facts only, one signature each that nothing else uses, every active with its ability and hunt action):

| Stage | Skills |
|---|---|
| Baby dragon | **Cinder Breath** (signature, all enemies, fire 0.8x CON, burn 1 for 2 turns, ranged, 6 mana); Claw Swipe (slashing 1.2x STR); Hatchling Scales (+7% defence); Small Wings (level 28, +6% dodge) |
| Dragon | **Dragon Roar** (signature, all enemies, force 0.7x STR, afraid 2 turns, ranged, 9 mana); Searing Breath (replaces Cinder Breath: fire 1.2x CON, burn 2 for 3 turns, 9 mana); Dragon Claws (replaces Claw Swipe: 1.6x STR, bleed 3 for 2 turns); Dragon Scales (+9% defence); Dragon Might (level 42, +6% strength) |
| Elder dragon | **Inferno** (signature, all enemies, fire 1.7x CON, burn 3 for 3 turns, 14 mana); Wing Gale (all enemies, force 0.9x STR, slow 30% for 2 turns); Crushing Claws (replaces Dragon Claws: 2x STR, stun 1 turn); Elder Blood (once, at 50%: 8 hit points back each turn for 5 turns); Elder Scales (+10% defence); Elder Might (+8% strength) |
| Ancient dragon | **Cataclysm Breath** (signature, all enemies, fire 2.2x CON, burn 4 for 3 turns, 18 mana); Dread Roar (all enemies, afraid 3 turns); Tyrant Talons (replaces Crushing Claws: 2.4x STR, bleed 4 for 3 turns); Ancient Awakening (once, at 50%: a shield of 35 for 5 turns); Ancient Scales (+12% defence); Ancient Might (+10% strength) |

**Parts.** None new in the pool (the dragon family has twelve, every slot). Two **exclusive** parts on the Ancient (tier 3): **Dragon heart** (body, at half hit points: 6 hit points back each turn for 5 turns) and **Eternal wings** (wings, +8% dodge, +3 DEX). The Elder dragon, not being the last stage, has none (the Ancient is).

**Wild entries and drops:** Baby dragon (C, mid, hide), Dragon (B, far, ember dust), Elder dragon (A, far, ember dust), Ancient dragon (A, far, ember dust, `requires.level: 100`). Existing materials only. **Depths:** a new C floor theme, **The Dragon's Nest** (baby dragon, sabre cat and ambusher rooms; boss the Nest Guardian, a Baby dragon). The Dragon (B) is a wounded giant on the C floor. The C warden is unchanged (the Juvenile Queen).

**Ladder** (60 fights, starter / shop / end kit; scales from `g12_tune.py`):

| Stage | Starter | Shop | End |
|---|---|---|---|
| Baby dragon (C, 22) | 52% | **53%** | 60% |
| Dragon (B, 35) | 62% | **63%** | 67% |
| Elder dragon (A, 50) | 35% | **42%** | 42% |
| Ancient dragon (A, 100) | 53% | **55%** | 58% |

All four are inside 35 to 65% in the shop kit.

**Screenshot** (1280, viewed, no console errors): `...\Temp\to\t8\shots\t8_species_serpent_line_1280.png`, the Hatchling's Species tree: the Adder branches to the Great serpent (then the Wyrm) and to the Baby dragon (then the Dragon, the Elder dragon and the Ancient dragon). There is no new create card (no new starter).

**Scripted playthrough** (the Hatchling, taking the Baby-dragon branch where there is one, to the C floor; 6 seeds): **no run reached the dragon line.** All six died on or before the E floor (two reached the Adder at level 12, on day 2 and day 3, and died after); the serpent line has no E stage, so the Hatchling fights the E floor as a Hatchling, and that is the old line's gap, which Daryl set aside. The rest of the line is shown in the tests: a Hatchling is played up through the Adder to the Ancient dragon (`test_a_hatchling_is_played_up_the_serpent_and_into_the_dragon_line`), and the Adder is offered both the Great serpent and the Baby dragon.

**Digests.** The age (`d3d61287fe23bed5`), the dungeon (`0d6b6be32972b62b`) and the LOD digest (`f4c3fb8e5a31ff85`) held, with T8b's two Great Kong parts in. The wild digest `6cd3632e9100b501` to `49c7db7fee60c912` moved with the **four new wild entries** (a copy of the tree with the wild table put back returns the old value). CPython 3.13 and PyPy agree.

**Tests** (in `tests/test_g12_t8.py`): the dragon line's stages, levels and costs and that it has no starter; the Adder's branch and the whole serpent line kept; each stage's skills, a unique signature, the Ancient's two exclusive parts; the wild entries, their levels and the nest floor; a Hatchling played up to the Ancient; an Adder offered both ways; a wild creature of each stage built. Changed: `tests/test_g12_ladder.py` (the Ancient is a mythic at level 100, and a far A kind is met from level 50 or its mythic level), the determinism pin, and the Great Kong's two exclusive parts (Titan fists and Kong's chest, found after T8b was committed: T7 asks one or two exclusive parts on every line's top stage, and the Great Kong is the gorilla line's).

### 18.4 T8d: the dark wolves (asked 2026-12-30, built 2026-12-31, uncommitted)

**Shape.** One new starter (the Dark wolf cub, F, Beast, family wolf) whose adult branches in two, as the Monkey does: a STR warrior line whose top stages lead the pack, and an INT shadow line of full casters. Nothing old changed except three Depths themes, which gained a wolf room each.

| Line | Stage | Rating | Level | Cost | Gate (beyond level and cost) | Scale |
|---|---|---|---|---|---|---|
| `dark_wolf` | Dark wolf cub | F | 1 | 0 | none (a start; a starter in "Create a monster") | |
| `dark_wolf` | Dark wolf pup | E | 5 | 1 | STR above 5, 2 beats | |
| `dark_wolf` | Dark wolf | D | 12 | 8 | STR above 8, the skill Hamstring, 3 beats | 1.402 |
| `dark_wolf_warrior` | Wolf warrior | C | 22 | 14 | none (a branch from the Dark wolf) | 0.957 |
| `dark_wolf_warrior` | Wolf chieftain | B | 35 | 20 | STR above 14, CON above 12, the skill Rending Maul, 4 beats | 0.814 |
| `dark_wolf_warrior` | Wolf king | A | 50 | 40 | STR above 18, CON above 15, the skill Call the Pack, 6 beats | 0.851 |
| `dark_wolf_shadow` | Shadow wolf | C | 22 | 14 | none (a branch from the Dark wolf) | 1.284 |
| `dark_wolf_shadow` | Night paw | B | 35 | 20 | INT above 12, the skill Dusk Bolt, 4 beats | 0.876 |
| `dark_wolf_shadow` | Umbral wolf | A | 50 | 40 | INT above 16, the skill Moonless Night, 6 beats | 0.745 |

**The casters' INT.** A beast's INT grade is F, so the shadow line is `categories: [elemental, beast]`, as the Great serpent turns into a dragon: it grows as an elemental (INT A) and stays a beast for its parts, resistances and hunters. The line names its own `slots` (the beast's head, torso, forelimbs, hindlimbs and tail), so a shadow wolf keeps a wolf's body. Every damaging active of the shadow line is INT and void or necrotic, so the G11 rule stands the whole line in the back row. The adult's Shadow Fang is necrotic but `delivery: melee` (a bite), so the base line stays in front.

**Skills.**

| Stage | Skills |
|---|---|
| Dark wolf cub | **Cub Snap** (signature, piercing 0.9x STR, bleed 1 for 2 turns, 1 mana); Cub Scrabble (slashing 0.8x STR); Thick Fur (+5% defence) |
| Dark wolf pup | **Hamstring** (signature, piercing 1.1x STR, slow 30% for 2 turns, 2 mana); Pup Bite (replaces Cub Scrabble: 1.1x STR); Pack Instinct (+5% strength) |
| Dark wolf | **Shadow Fang** (signature, necrotic 1.3x STR, melee, blind 2 turns, 4 mana); Wolf Jaws (replaces Pup Bite: 1.3x STR); Pack Howl (all allies +20% speed for 2 turns); Wolf Pelt (+7% defence); Grey Hunter (level 16, +6% strength) |
| Wolf warrior | **Rending Maul** (signature, slashing 1.4x STR, bleed 2 for 3 turns, 4 mana); Warrior Bite (piercing 1.2x STR); Bristle (taunt 2 turns and a shield of 8 for 2 turns); Iron Pelt (+8% defence); Warrior's Bulk (level 28, +6% strength) |
| Wolf chieftain | **Call the Pack** (signature, summons up to 2 dark wolves at 40% of the chieftain's level, 8 mana); Chieftain's Howl (replaces Pack Howl: all allies a shield of 6 for 3 turns and +25% speed for 2 turns); Crushing Jaws (level 42, piercing 1.7x STR, stun 1 turn); Chieftain's Pelt (+10% defence); Chieftain's Might (+6% strength) |
| Wolf king | **King's Howl** (signature, all enemies, force 0.9x STR, fear 1 turn, 10 mana); Call the Warband (replaces Call the Pack: up to 2 wolf warriors at 50%); King's Command (replaces Chieftain's Howl: all allies a shield of 10 for 3 turns and +30% speed for 3 turns); Alpha's Fury (once, at 50%: +40% speed for 6 turns); King's Might (+10% strength) |
| Shadow wolf | **Dusk Bolt** (signature, necrotic 1.3x INT, blind 2 turns, 4 mana); Void Snap (void 1x INT, slow 30% for 2 turns); Shade Step (+30% speed for 2 turns); Shadow Pelt (+6% ward); Dark Blood (level 28, +8% necrotic damage) |
| Night paw | **Moonless Night** (signature, all enemies, necrotic 0.9x INT, fear 1 turn, 8 mana); Shadow Mark (void 1.5x INT, marks: the next hit within 2 turns deals 30% more); Gloom Snap (replaces Void Snap: 1.4x INT, slow); Night Pelt (+8% ward); Night Sight (level 42, +6% dodge) |
| Umbral wolf | **Umbral Eclipse** (signature, all enemies, void 1.2x INT, blind 2 turns, 12 mana); Devouring Dark (necrotic 1.9x INT, weaken 25% for 2 turns); Umbral Veil (once, at 50%: shield of 16 for 4 turns); Umbral Attunement (+12% void damage); Umbral Pelt (+10% ward) |

The pack call was 50% of the caster's level at first: the chieftain then tuned to a scale of 0.33 (its own body nearly nothing, the summons doing the work; the other summoners sit near 0.47 to 0.49), so its wolves come at 40%. The king's warband is wolf warriors at 50%.

**Parts.** The beast pool's own parts serve the wolves (the `beast` family is every beast line's), so no wolf category parts were added. **Exclusive** (top stages, as T7's rule asks): Dusk fangs and Dark hackles (the Dark wolf, tier 2: the base line's top stage, since it branches), Alpha mane and King's fangs (Wolf king), Umbral eyes and Night shroud (Umbral wolf).

**Wild entries and drops** (existing materials only): the cub and the pup (near), the Dark wolf, Wolf warrior and Shadow wolf (mid), the chieftain, Night paw, Wolf king and Umbral wolf (far). Hide for all; the chieftain and king add a fang, the Night paw and the Umbral wolf a spirit essence.

**Depths and Halls.** The cub joins The Den (F), the pup The Troop (E), the Dark wolf The Stalking Ground (D). New: The Wolf Run (Depths C: wolf warrior, shadow wolf, sabre cat; boss the Pack Warrior), The Moonless Pack (Halls B: chieftain, night paw, reaper; boss the Pack Chieftain) and The Black Den (Halls A: wolf king, umbral wolf, dire cat; boss the Wolf King). The world's own god-made dungeon themes are left alone: those use flat-number monsters, and a new one would move every seeded world's dungeon draw.

**Not built: rebirth.** The plan had `rebirth: true` on the base line, but a rebirth returns a monster to the first stage of the line it is on: on `dark_wolf` the adult (that line's top stage) could prestige before it branches, and on a branch a reborn Wolf king would go back to Wolf warrior, not to a cub. The ape family, which branches the same way, has none, so the wolves have none either (`tests/test_dark_wolves.py` holds that). Returning a branch to its starter line would need an engine change.

**Ladder** (`g12_baseline.py ladder`, 60 fights a cell, three foes at the ladder level; starter / shop / end kit, win share and members standing):

| Stage | Starter | Shop | End |
|---|---|---|---|
| Dark wolf cub (F) | 83% | 100% | 100% |
| Dark wolf pup (E) | 33% | 62% | 100% |
| Dark wolf (D) | 18% | 55% | 88% |
| Wolf warrior (C) | 48% | 55% | 85% |
| Wolf chieftain (B) | 33% | 50% | 67% |
| Wolf king (A) | 38% | 43% | 58% |
| Shadow wolf (C) | 45% | 48% | 65% |
| Night paw (B) | 53% | 52% | 55% |
| Umbral wolf (A) | 47% | 48% | 52% |

The wolves are tuned to 50% in the shop kit, as T6 set every stage; the older stages have drifted easier since (the T21c healer: the sabre cat is 65%, the dire cat 78%, the great kong 57% in the same table), so a wolf is a harder fight than its neighbours until T24 retunes the rest. The F and E stages carry no scale, as no F or E stage does; the pup is the hardest E stage (62% against the gorilla's 100%). The shadows are a near-even fight whatever the kit (the end kit only moves the umbral wolf from 48 to 52%), and they leave the party barely standing (0.5 to 0.6 of four) even when it wins: area fear and blind, from the back row.

**Digests.** The age and the scripted dungeon digests held (`8e239cfdfbe030fd`, `02a8b19009d7e841`; the run still clears and enters at beat 792). The wild digest `49c7db7fee60c912` to `90b58d6341efb656` and the LOD digest `25ea7505e99d9ff8` to `372a093f4d3b2f0d` move with the wolves: with only the wolf content taken out of a copy of the content, all three of age, wild and LOD return to their old values. CPython only; PyPy not compared.

**Tests** (`tests/test_dark_wolves.py`, 8): the three lines and the branch; the cub as a starter and no rebirth; the shadows grow as casters (INT A against the warriors' F) and keep a wolf's body; warriors in front and shadows behind, every umbral damaging hit on INT; the pack calls name real stages and the king's replace the chieftain's; every wolf in the wild in its band; the Depths and Halls themes and their ranks; the exclusive parts. Changed with them: `tests/test_monster_player.py` (its list of starter lines gains `dark_wolf`) and the two determinism pins.

## 19. S1: the Adder is easier to reach (asked 2026-12-24)

Daryl: "make the serpent D stage slightly easier to reach, lower its level requirement by a few levels, and increase the base stats of the F stage to help them get there." The serpent line has no E stage (a gap Daryl set aside in T8), so a Hatchling fights the E floor as a Hatchling and most died there.

**1. The rule: a stage may ask a level below its rating's rung, never above it.** `monsters.problems()` used to flag any level that was not its rating's rung (or a mythic one for A). It now allows a level above the rung below and up to its own rung: for D that is 6 to 12, so 13 is a problem, and so is 5 or less. A mythic level stays allowed on an A stage only. `tests/test_g12_ladder.py` asks the same. `monster_player.level_floor` is now the stage's own `requires.level` when it states one, else the rank floor from `config monsters.player.rank_levels` (it was the larger of the two; no stage other than the Adder states a level below its floor, so nothing else moved). **The Adder asks level 9** (was 12): the Species and Evolve screens read "Level 9", a CPU serpent evolves at 9 too, and the wild table (which reads the stage's level) has the Adder ready from level 9.

**2. `start_stats`: what a line's first stage is born with.** A new optional key on a line's first stage, `start_stats: {STAT: n}`, applied once in `monsters.start_line` on top of the stats the creature's level gave it. `start_line` is where every monster is put on a line (a player's, a wild creature built for a fight, a pack member, a brood hatchling, the designer's builder), so all of them get it. It is not `growth`: a stage's `growth` is added when a monster evolves into the stage and keeps doing so; `start_stats` is given once, at the start, and `rebirth` does not call `start_line`, so a reborn monster does not get it again. `problems()` checks it (a mapping of known stat names to numbers above 0). The Hatchling has **DEX +2, CON +2, STR +1** (a Hatchling of level 1: hit points 27 to 30, attack 7.0 to 7.5). No other stage has it yet.

**3. The ladder, re-fitted.** Because a wild or CPU serpent is built through `start_line` too, the five points make every stage of the line stronger as a foe, and all four fell off the 35 to 65% band (shop kit, 60 fights): Hatchling 48% to 8%, Adder 30% to 10%, Great serpent 42% to 33%, Wyrm 45% to 18%. The scales were re-fitted with `g12_tune.py`: **Adder 1.058 to 0.812, Great serpent 1.097 to 0.975, Wyrm 0.789 to 0.755.** After: Adder **43%** (starter 28%, end 73%), Great serpent **52%**, Wyrm **63%** (all in band). The F stage as a foe is a first fight (8% in the shop kit, like the Grub's), unchanged by design.

**4. The Hatchling's playthrough** (`l3/play5.py`: the Depths from creation to the D rest area, first path, extras bought; 18 seeds each, same seeds):

| | Runs | Reached E | Reached Adder | Reached D | Died |
|---|---|---|---|---|---|
| Hatchling before (HEAD) | 18 | 17 | 8 | 5 | 13 |
| Hatchling after | 18 | 17 | 9 | 5 | 13 |
| Kitten (control) | 18 | 5 | 0 | 0 | 18 |

The change moves the Hatchling's own numbers only a little (one more reached the Adder, at level 9 on day 1 to 3 instead of level 12 on day 2 to 6; the same number reached E and died). The Hatchling was already well past the Kitten at the E floor: in these seeds it is level with the ant larva and the Grub, and not stronger than the Monkey (9 of 9 reached E). I kept the values asked for (+2, +2, +1) and did not tune them further: there is no evidence in 18 runs that more would help, and more would make it the strongest start.

**5. Digests.** None moved: the age (`d3d61287fe23bed5`), dungeon (`0d6b6be32972b62b`), LOD (`f4c3fb8e5a31ff85`) and wild (`49c7db7fee60c912`) digests are the same with the change in and out (a copy of HEAD gives the same four), on PyPy. The scripted worlds never put a serpent Hatchling on the line or draw the Adder between levels 9 and 11, and the age's brood is the marrow brood.

**Tests** (`tests/test_g12_s1.py`, 18 runs): the Adder asks 9 and a player monster is asked the same (level 8 is not enough, 9 is); a CPU serpent evolves at 9; the problems rule (13 is a problem, 5 and below is a problem, 12, 9 and 6 are fine; a mythic level is for A only); the Hatchling carries `start_stats` and no other stage does; they are added once at start (stats equal the plain stats plus the three), a line without them is untouched, rebirth does not give them again, `growth` is not `start_stats`; a player's and a wild Hatchling are built with them; a bad `start_stats` is a problem (unknown stat, zero, negative, a string, a bool, a list, a number). Changed: `tests/test_g12_ladder.py` (the rule) and the T8a guard test in `tests/test_g12_t8.py` (a D to A wild kind is not met at or below the rung below its rating).

## 20. K1: combat names a move after the skill, one entry per move, and monster skills get their own moves (asked 2026-12-24, built 2026-12-24, uncommitted)

**The bug.** A skill names an ability, and about 120 skills share one (quick_knife alone has 15). Combat built a fighter's moves from `content.skills[sid]["ability"]` and printed the ability's label everywhere, so a Chick's "Chick Peck" showed in combat as "Quick Knife", and an Evil chicken, who knows Chick Peck and Evil Peck (both on quick_knife), listed "Quick Knife" twice.

**Part 1: names.** `Combatant.ability_names` maps an ability id to the label of the skill that gives it (`combat.combatant_of_person`), and `combat.move_label` reads it, falling back to the ability's own label. It is used in the seat's move list (`ability_views`), the fight log and tape (`use()`: the line before the blow, hit, miss, "clears", "leaves"), a foe's announced move, and the "study the warden" line in `explore.py`. A spell (from `castable`), a scroll ("Scroll of ...") and a boss's phase move keep the ability's label: no skill names them. Mechanics are unchanged.

**Part 2: one entry per move.** Two or more known skills on one ability are one entry. Rule: the entry sits where the first skill on that move sits in `person.skills` (the order skills were taught), and is named after the skill that comes LAST in `person.skills`, the one learned most recently. A skill another skill replaces (`upgrade_of`) is gone before either rule applies. A move one skill can use now is not also shown greyed because another skill on it needs a weapon not in hand; if no skill on the move is usable, the greyed entry is named by the last one the same way.

**Part 3: monster stages with repeats.** A scan of every path a player monster can take (each branch, cross-line too, honoring `upgrade_of`) found these skills sharing an ability with an earlier skill on the path:

| Path | Repeats on one move |
|---|---|
| blue slime, green slime, silver slime | blue_ooze + slime_sting (quick_knife) |
| marrow larva, stalker nymph, lurker, ambusher, reaper | brood_bite + quick_bite (quick_knife) |
| chick, evil chicken, cockatrice, basilisk, chimera; chick, murder pigeon, dark eagle, death vulture | chick_peck + evil_peck, + murder_peck on the pigeon path, + chicken_talon at the chimera (quick_knife) |
| ant larva, worker ant, juvenile queen, queen | larval_nip + worker_bite, + queen_bite (quick_knife) |
| grub, giant worm, bully worm | burrow_bite + grub_chew (raid_cut) |

No single line held a repeat on its own. Four same-move upgrades (burrower rockjaw, zombie hunk, juvenile queen / queen, evil chicken chimera) were renames only: the new skill replaced the old on the same ability, so nothing changed in a fight. They are now real upgrades.

Ten abilities were added (id = skill id), each its own move, sized to the stage's rating:

| Skill (stage) | Was on | Now |
|---|---|---|
| slime_sting (green slime) | quick_knife | piercing 0.8x DEX, poison 1 for 3 turns, 2 mana |
| quick_bite (stalker nymph) | quick_knife | piercing 0.9x DEX, slow 20% for 2 turns, 2 mana |
| chick_peck (chick) | quick_knife | piercing 1.1x DEX, no rider, 2 mana |
| murder_peck (murder pigeon) | quick_knife | piercing 1.1x DEX, mark +20% for 2 turns, 3 mana |
| chicken_talon (chimera) | quick_knife | slashing 1.4x STR, bleed 3 for 2 turns, 4 mana |
| worker_bite (worker ant) | quick_knife | piercing 1.0x STR, bleed 1 for 3 turns, 2 mana |
| queen_bite (juvenile queen, queen) | quick_knife | piercing 1.4x STR, bleed 3 for 2 turns, 3 mana |
| grub_chew (grub) | raid_cut | slashing 1.2x STR, no rider, 2 mana |
| hunk_slam (zombie hunk) | shove | bludgeoning 1.3x STR, stun 1 turn, 3 mana |
| rockjaw_crush (rockjaw) | crushing_shove | bludgeoning 1.6x STR, stun 2 turns, 5 mana |

(quick_knife is piercing 0.9x DEX, bleed 2 for 2 turns, 2 mana; raid_cut slashing 1.0x STR with a bleed; shove 0.8x STR, stun 1 turn, 2 mana; crushing_shove 1.2x STR, stun 2 turns, 4 mana.) Each skill's description was rewritten in the house style (the effect line, "Costs N mana.") and the hunt actions in `content/actions.yaml` carry the new `ability_hit` and mana.

**Ladder** (60 fights per cell, starter / shop / end kit; the band is 35 to 65% in the shop kit). Before is HEAD, after is with part 3: chick 43/73/100 to 38/70/100; murder pigeon 48/57/95 to 40/48/92; nymph 95/98/100 to 93/98/100; ambusher 50/55/68 to 52/55/63; reaper 45/48/63 to 43/47/63; grub 0/8/100 to 0/2/98 (a weak F, as before). The heavier Queen Bite made the juvenile queen a 22% foe in the shop kit (48/52/57 before, 17/22/30 after), so its `scale` was re-fit 2.154 to 1.606 (`g12_tune.py`), giving 38/43/68; the queen is 33/38/62. Green slime, chimera, zombie hunk, rockjaw, cockatrice, basilisk and the rest did not move (a foe rarely picks the new move). Every D to A stage listed is in the shop band (chimera 35%, the lowest; death vulture 50%).

**Digests.** The dungeon digest moved, `0d6b6be32972b62b` to `b3c7e4d0339acf75`, from part 1 alone: the scripted run's record carries fight lines, and they now say the skill's name. Proved by building copies with one change each: with the names put back (the ability label in every line) the digest is `0d6b6be32972b62b` again; with names kept and two skills on one move left as two entries it is `b3c7e4d0339acf75`; content alone (part 3 on the old combat code) is `0d6b6be32972b62b`. So the collapse and the ten new abilities moved nothing in the scripted run. The age (`d3d61287fe23bed5`), LOD (`f4c3fb8e5a31ff85`) and wild (`49c7db7fee60c912`) digests did not move. CPython 3.13 and PyPy agree on the dungeon digest. Repinned in `tests/test_determinism_pypy.py` with the reason.

**Classes.** A class's own skill list can hold two skills on one move. Those stay on the shared ability (part 1 names them right and part 2 shows one entry), and are listed here to decide on: acolyte (poultice: acolyte_poultice, bandage_song), bard (dissonance: discord_chord, encore_chord), court composer (dissonance: crescendo, grand_finale), grand inquisitor (smite: judgment, final_judgment), inquisitor (smite: purge_word, inquisitors_inquiry), lord spymaster (withering_word: whisper_death, unmake_word), missionary (holy_word: sacred_road, remote_blessing), pikeman (pike_thrust: pike_thrust, pike_stab), preacher (smite: preach_smite, pulpit_judgement), sentinel (shield_bash: sentinels_bash, shield_rush), shieldwall (shield_bash: shieldwall_bash, bulwark_charge), shrine keeper (mend: shrine_mend, pilgrim_mend), spymaster (withering_word: spymaster_whisper, blackmail), troubadour (dissonance: grand_chorus, crowd_roar).

**Tests** (`tests/test_k1_move_names.py`, 10): a Chick's move is shown and logged as "Chick Peck", never "Quick Knife"; an Evil chicken has no duplicate ids or labels; a Chimera shows "Chicken Talon" and not "Evil Peck"; the collapse rule (two skills on one move are one entry named after the one last in `person.skills`, and reordering flips it; the first skill's position is kept; a usable skill and a greyed one on one move show once, usable); a swordsman's Sword Strike is named after itself in `ability_names`, the seat view and the fight log (no "Power Strike"); a content test that no player-reachable monster path holds two active skills on one ability, and none is a same-move upgrade.

## 21. T54: the bird and serpent lines (asked 2026-12-31, built 2026-12-31; draft: docs/BIRD_SERPENT_DRAFT.md)

**Shape.** `evil_chicken`: Evil chicken E, Cockatrice D, Basilisk C, Gorgon B, Medusa A. New `manticore` line (family bird, not a starter): Manticore C, Chimera B, Abomination A. Branches: Cockatrice to `manticore/manticore`, Gorgon to `manticore/abomination`, Adder to `evil_chicken/basilisk` (the dragon branch is kept). The Chimera moved from the evil chicken line and now needs the skill Barbed Tail. Costs and essence: C 15/30, B 25/44, A 40/60. Growth: Manticore STR 1 DEX 1; Gorgon STR 2 CON 1; Medusa DEX 1 WIS 2; Abomination STR 2 CON 2.

**Two roads into a stage (`requires_any`).** A stage's `requires` is what every road asks (level, age, shared stats such as the Basilisk's CON 9); `requires_any` is a list of two or more blocks, each adding stats and skills (a block may name its own level or age, which then wins). A monster may evolve when it meets `requires` and any one block. `monsters.requirement_blocks` merges them; `unmet` lists the gaps of the block nearest to met; `roads_of` and `road_words` say them for a page. Used by the evolve check, the player's evolve screen (one need "Either WIS above 11 and the skill Petrifying Gaze, or DEX above 11 and the skill Adder Venom"), the tree and choice cards, the computer's climb, the codex ("Needs to evolve in ... either ...") and `monsters.problems` (a list of two or more dict blocks holding only level, age, stats, skills). Level stays in `requires`, so the ladder, the wild table, the dungeons and the trials read it as before. The Basilisk's roads: WIS 11 with Petrifying Gaze (from the Cockatrice) or DEX 11 with Adder Venom (from the Adder). The Abomination's: STR 17, CON 16 with Trample (from the Gorgon) or STR 16, WIS 14 with Chimera Breath (from the Chimera).

**Two families.** A stage may name `families: [bird, serpent]`; the latest stage up to the current one that names any wins, else the line's `family` (`monsters.families_of`). The pools (`part_in_pool`), the slot count of the category pools and the codex read it. The Basilisk, Gorgon and Medusa are a bird and a serpent; the Manticore, Chimera and Abomination are a bird.

**Skills.** Basilisk: Stoning Gaze is one enemy, petrified 1 turn, 7 mana (was all enemies, rooted, 9). Manticore: Barbed Tail (signature), Cinder Spit, Tail Lash, Barbed Hide. Gorgon: Stone-Shod Stomp, Trample (signature), Crushing Beak, Six-Legged Stance, Great Bulk. Medusa: Gaze of Stone (signature, `targets: 2`, petrify 2 turns), Serpent Hair, Venom Kiss, Petrifying Glance (`targets: 3`, petrify 1), Medusa's Regard (level 100, all enemies, petrify 1), Deceptive Grace. Abomination: Fivefold Breath (signature, breath), Dreadful Chorus, Wingstorm, Many Maws, Many Bodies (+10% maximum hit points: the new passive key `max_hp`), Endless Hunger (phase; skill id `abomination_hunger`, because `endless_hunger` is a class skill). Differences from the draft: the two Medusa passives (Deceptive Grace +8% dodge, Serpent's Blood +6% crit) are one, "Deceptive Grace" (+8% dodge, +6% crit chance), because a stage has at most six skills; "armour is lowered by 20%" reads "armour is 20% lower" (the house phrase); the Medusa's row is front, as the G11 rule derives it from her melee Venom Kiss (the draft said back).

**Bodies.** The Medusa grows as a monstrosity (its grades) with a beast's parts, and has her own body (T54b, a stage `slots` list, which wins over its categories'): head, torso, forelimbs, forelimbs_2 ("Arms"), hindlimbs, hindlimbs_2 ("Legs") and tail, no hands. A numbered slot is of the kind of the one without the number, so her arms draw the forelimb parts and her legs the hindlimb parts; the two labels are config `slot_labels` entries. Her ladder fit with the extra slots is 59% (was 63%). The Abomination is a new `abomination` category with ten slots (head, head_2, head_3, torso, wings, wings_2, forelimbs, midlimbs, hindlimbs, tail; label `midlimbs`), grades STR A, DEX C, CON A, INT E, WIS D, CHA F. Its extra heads draw the bird and beast head parts; its torso, limbs and tail the beast parts; four new category parts fill the new kinds: Mantle wings and Storm wings (wings), Spare limbs and Clawed midlimbs (midlimbs). Exclusive parts: Snake hair and Stone skin on the Medusa, Fivefold maw and Vast wingspan on the Abomination; the Chimera's Serpent tail and Goat horns are exclusive to `manticore/chimera`.

**Homes.** Wild: Manticore (C, mid) and Gorgon (B, far). Dungeon only: the Medusa and the Abomination. Labyrinth themes: `manticore_den` (C, Depths; rooms Manticore, Cockatrice, Basilisk; boss the Den Mother, a Manticore), `gorgon_hold` (B, Halls; rooms Gorgon, Manticore, Basilisk; boss the Stone Queen, a Medusa), `the_hatchery` (A, Halls; rooms Chimera, Gorgon, Basilisk; boss the Hatchery's Mother, an Abomination); `halls_b_aviary` holds the Chimera by its new line. The cockatrice roost's boss is `{label: Chimera, line: manticore, stage: chimera}`, built at the ladder level of the dungeon's rank, with its stage's parts (no drawn mutations); the world-theme checks accept a boss with a `line`.

**Ladder.** Stage `scale`, fitted so the shop-kit party of four at the stage's ladder level beats three of the stage about half the time (100 fights): Manticore 1.1 (65%), Basilisk 0.95 (59%; was 1.305 before the single-target petrify, 8% at that scale), Chimera 1.08 (62%; was 0.893 on the old line), Gorgon 0.8 (50%), Medusa 0.69 (63%), Abomination 0.88 (43%: the hardest rank A stage; the other A stages at level 50 give 50 to 90% in the same harness).

**Save (format 24).** `saves._adopt_bird_serpent`: the carried content takes the two lines, their skills, abilities and actions, the bird, serpent and abomination parts, the abomination category and midlimbs label, the two wild entries, the roost's boss and the four labyrinth themes; every person and every dungeon room on `evil_chicken/chimera` moves to `manticore`. A world with no current content is left alone.

**Tests.** `tests/test_bird_serpent.py` (33): requires_any (blocks, gaps, shapes, evolve-screen need), the lines and branches, the Chimera's requirement, the Medusa's petrify counts (2, 3, the whole board; the Basilisk's one), the ten slots and parts in every one, two families, exclusive parts, the homes, the roost boss, the new themes building, the save step, a fight bar for each new stage (25 to 85% over 24 fights) and the Abomination hardest of the A stages. Updated: the t6 (signature statuses, gates across roads), t8, k1, mutation-body and dungeons tests for the moved Chimera and the stage-built boss.

**Digests.** Age and LOD hold (`8e239cfdfbe030fd`, `372a093f4d3b2f0d`). Dungeon `02a8b19009d7e841` to `3199d8f14a4453f8`: the scripted run enters the cockatrice roost, whose boss is now built from the Chimera stage (proved: with only that boss put back the digest is the old one). Wild `90b58d6341efb656` to `f476ec1b9533e599`: the Manticore and the Gorgon are wild entries (proved: without those two entries it is the old one).

## 22. T55: the late parts (asked 2026-12-31, built 2027-01-01; draft: docs/LATE_PARTS_DRAFT.md)

**Why.** A body of six slots holds 12 parts (a tier-1 part and its tier-2 improvement), and a climb to the Gorgon grows exactly 12, so a B or A monster arrived with nothing left to buy with bio-mass. Tier 3 was open to B and A stages but almost nothing was tier 3.

**Parts (102 new, `content/mutations.yaml`).** Part 1: a tier-3 improvement of every tier-2 category part a B or A stage can draw (64; improvement ids follow the house rule: same slot, family and category, nothing the tier-2 part gave is lost, status chances at most 50%). Option 1b: the three elemental aura parts (Heat shimmer, Ice mist, Static field) get a tier-2 and a tier-3 chain (Scorching haze and Furnace haze, Freezing mist and Whiteout mist, Charged field and Storm field). Option 1c: six general tier-3 parts (general count 12 to 18). Part 2: two special parts for each of the 13 stages that had none (26): Guardian, Queen's guard, Gorgon, Dark eagle, Dragon, Elder dragon, Great serpent, Wolf chieftain, Night paw, Storm elemental, Primal elemental and the two hosts' B stages. A special uses its line's family, is `exclusive: line/stage`, and is fixed in its slot (a later special of the same slot cannot replace it).

**Slots.** The elemental line has `slots: [core, core_2, aura, limbs]` ("Second core", the numbered-slot rule draws core parts), the serpent line `slots: [head, body, body_2, tail]` (config `slot_labels.body_2`: "Coils"). They are line-level, so every stage of the line has them and no other line gained a slot (the ooze, kongs and wolves with elemental or beast categories keep theirs).

**Capacity.** The most grows a body holds, against the grows a climb has made on arrival (3 per evolution): brood B and A stages 27 (arrive with 12 to 18); six-slot bodies 18 (6 to 15); Medusa 24 (12 to 15); Abomination 27 (12 to 15); kongs 27 (12); serpent 15 (6 and 9); elemental 15 (6, 9 and 12), so the Storm, Primal and Sovereign have 9, 6 and 3 spare. Gorgon 18 against 12, Ancient dragon 18 against 15, Wolf king and Umbral wolf 18 against 15.

**Ladder.** Fit as in section 21 (shop-kit party of four at the stage's ladder level against three of the stage, n=60, before and after the parts): every stage moves by the sampling noise (+-8) except Ant queen 88 to 58, Primal elemental 43 to 68 and Dragon 70 to 55 (the wild specimen grows one part a stage, and the new parts change which it grows); all three stay in 25 to 85%. Brood sovereign went from 82 to 87 (out of band) and was re-scaled 0.542 to 0.56 (81% over 150 fights, about where it was). Stages that were already out of band before T55 were not touched: Guardian 98, Queen's guard 92, Web matriarch 88, Skeleton lord 95, Monkey king 92, Thunder, Fire and Ice kong 98, 95 and 93.

**Save (format 25).** `saves._adopt_late_parts`: the carried content takes every part of the current content it lacks (`setdefault`, so parts already there and held parts are unchanged), the two lines' `slots`, and the `body_2` label. A world with no current content is left alone.

**Tests.** `tests/test_late_parts.py` (14): every tier-2 part in a B or A pool has a tier-3 part; a tier-3 part keeps what its tier-2 part gave; the aura chains; every B and A stage has a special, and the 13 have two; both extra slots exist on every stage and draw their pools; no other line gained a slot; capacity (every playable B and A body holds at least 3 more grows than a climb makes); style (no "it", no "blow"); the migration and its no-content no-op. Updated: t7 (general pool 18, serpent slots), t8 (the evolve helper takes the first ordinary part, since a special is fixed in its slot), wild fights (the hero of the brood-essence test is level 5, it was level 1 and the second body segment tipped a level-1 hero into fleeing).

**Digests.** Age, dungeon and LOD hold (`8e239cfdfbe030fd`, `3199d8f14a4453f8`, `372a093f4d3b2f0d`): the scripted runs do not reach a B or A specimen differently. Wild gives `1e9ab75c8e27a195` against the pin `f476ec1b9533e599`, the same as before T55: that is the "Mean chick" label rename in the working tree, not this task.
