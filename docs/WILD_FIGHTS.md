# Wild-monster fights (section 0, 2026-12-13, is what is built; sections 1 to 8 are the earlier design)

Status: design for Daryl to read and answer section 7. No code has changed. Written by Thane after reading `wild.py`, `encounters.py`, `monsters.py`,
`combat.py`, `lore.py`, `content/wild.yaml`, `content/monsters.yaml` and the `wild`, `monsters` and `location.encounter` blocks of `content/config.yaml`.
Claims marked "not measured" have not been tested.

Daryl's intent (docs/SERVICES_G4.md, decision 11): the player does not fight the actual wild monster. They fight a **representative** drawn from the
wild pool that drives the wild population. The main goal is easy fights for early players, with the occasional unexpected threat when a monster line
has grown stronger naturally: by fighting other monsters, or by killing those who came to fight it.

## 0. Revision, 2026-12-13: a wild creature is a monster line's stage (BUILT; sections 1 to 8 below describe the design this replaced)

Daryl's decision: wild monsters come from the monster lines in `content/monsters.yaml`; there is no separate wild or feral version. A hunt exists to fight monsters
and earn experience, parties are how a player handles danger, and casualties are expected. So a wild creature is a line's stage built the way a line monster is
(a person of class `brood_spawn` made at a level, put on the line, evolved through its stages: stats, growth, skills, passives, armour from its evolutions, essence
as mana), at the hunter's own level and **in full**. Nothing scales a hunt's foe by the party's size.

### 0.1 What was built

- **`content/wild.yaml` is a spawn table.** Each entry names a `line` and a `stage`, with `label`, `rating` (both must equal the stage's: `wild_problems`), `band`, `description`
  and `drops` (one of a material). No stats, abilities or essence (they are a content error). Entries, by band: near: spirit, blue/red/green/yellow slime, wisp;
  mid: adder, stalking cat, lurker, cockatrice, sabre cat; far: great serpent, storm elemental, skeleton lord. The great worm is retired (the worm line stops at D, and
  no other non-brood line has an A stage below level 16); the mantis is the Lurker, the bog warden the Skeleton lord, the feral slime is the four slimes of stage 0.
- **A creature** (`wild.combatant_of_wild`): `_template(line, stage index, level)` builds it in a private scratch world made once per content (`_foundry`), never in the real
  world (`update_passives` walks every person of a world; growth rolls are seeded by the world seed and the person's id). Its id is `wild:line:stage:level`, so the same
  stage at the same level is the same creature in every world and run. Templates are kept per (line, stage, level) and handed out as deep copies: a fight never reaches the next
  one. Measured: the scratch world 0.3 s once per content (a few seconds on a loaded machine), a first build of a (line, stage, level) 8 to 15 ms, a cached foe 0.06 ms.
  `wild.hunt.pace` (1.0) multiplies hit points, blow and abilities: a knob, kept at 1.0.
- **How a hunt picks:** the entries of the band whose stage asks no more level than the hunter has (`min_level` is the stage's `requires.level`; a band with none falls to the next band
  in), weighted by creatures alive in the region, built at the hunter's level (a party is met at its top level). Adds are the same entry and stage (`mixed_chance` and `family` are gone);
  counts and the `foe_scale` shares are as before. A **surprise** is above that: an **elder** is the same stage built `elder_over` (2) levels higher, and a line that has grown a whole stage sends
  the **next stage of its line** at the hunter's level (`next_stage` replaces `family_next`). The line record keeps its keys (entry ids).
- **Rewards** follow the creature's real strength (`wild.kill_xp`, `wild.drops_of`): experience is `wild.hunt.xp_level_share` (0.5) of what the creature's level costs to climb, times the
  stage's rating multiplier (`xp_by_rating`: F 0.8, E 1.0, D 1.5, C 2.0, B 2.6, A 3.2), doubled for an elder or a stage up, a quarter for a party member 4 or more levels over it. Drops are
  one material per entry times `drops_by_rating` (F 2, E 3, D 5, C 8, B 12, A 16), doubled for an elder.
- **Saves:** format 6. Old ids take the new ones (a feral slime is a red slime, a wandering spirit a spirit, a giant mantis a lurker, a feral cockatrice a cockatrice, a bog warden a skeleton
  lord), the great worm's creatures and record go, a record for two old ids that now share one keeps the stronger, and a hunt held in the middle of a search keeps a representative that means the same in the new terms.
- **Digests.** The 30-beat age and the scripted dungeon did not move for any of this (wild work runs on the daily slow tick, which neither reaches). A new pin,
  `test_long_run_wild_creatures_digest_matches` (sixty days of `spawn_wild`, `resolve_wild` and `clash` on the demo seed), moved once: 97f57e123be0605d to 92973fee10268068 (87 wild events, was 95),
  because the great worm is retired, the slime entry is four, and every entry carries its stage's name. The 100-day bar on alpha, beta and gamma is in the report that came with this change.

### 0.2 Content fixed on the way

- **Duplicate abilities.** A stage's skill that repeats an ability an earlier stage already had now `upgrade_of` that skill, so a creature has each ability once: Evil chicken and Chimera (Quick Knife),
  Serpent and Adder (Venom Fang), Ant larva and worker and queen, Green slime (Quick Knife, Frost Lance), White slime (Mend), Spinner (Hex, three skills), Stalker (Mark for Death), Burrower (Pick
  Strike, Crushing Shove), Zombie (Shove). The elemental ladders do the same (a Wisp's bolts replace the Spark's touches, a Storm elemental's strikes the bolts), so a Wisp has 3 abilities, not 6.
- **Blue slime** no longer heals (a solo creature mending itself stalls a fight): Blue Splash throws sticky ooze that blinds (Pocket Sand), and its CPU action says so.
- **Casters under ward.** Cause: every line is built from the same `brood_spawn` grades, so a creature's casting stat is about 10 to 12 at levels 3 to 8; ability damage is a flat stat times a scale less the
  target's ward (half the target's Wisdom, about 5 for a hero), and the starter spells scale low (Hex 0.8 x Wisdom, Dissonance 0.8 x Charisma, the touches 0.9 x Intelligence), so they did 1 to 4 damage
  where physical lines did 7 to 15. Fix, in content: the Spirit's Wail is Greater Hex (1.4 x Wisdom, weakens and exposes), the touches are 1.1, bolts 1.25 (they were 0.9 and 1.2), the Cockatrice grows
  Charisma with Wisdom, Venomous Hex 1.0 (it was 0.7). Net of a level 3 hero's ward: Spirit Greater Hex 9.5, Spark touch 6.3, Wisp bolt 10.3, Cockatrice Withering Word 10.8. The ability descriptions say the
  new numbers. (I first tried bigger scales: a Wisp then won 5% of solo fights at level 3, with stun and slow on every bolt, so they were pulled back.)

### 0.3 Measured (swordsman, starting kit, CPU-played with flight allowed, as the game plays a character that is not seated; no potions; 60 fights per cell)

"Beaten" is the party losing the fight (the hunter wakes at 1 hit point). Companions are a priest (party 2) and a priest and a skirmisher (party 3), all at the hunter's level.

| | solo win / beaten / fled | HP lost (lead) | with 1 companion: win / beaten, lead HP lost | with 2: win / beaten |
|---|---|---|---|---|
| L1 near | 50 / 23 / 27% | 68% | 78 / 5%, 71% | 100 / 0% |
| L2 near | 33 / 37 / 30% | 81% | 93 / 0%, 16% | 100 / 0% |
| L3 near | 52 / 28 / 20% | 68% | 100 / 0%, 4% | 100 / 0% |
| L3 mid | 20 / 55 / 25% | 87% | 100 / 0%, 3% | 100 / 0% |
| L4 near | 37 / 38 / 25% | 76% | 100 / 0%, 5% | 100 / 0% |
| L4 mid | 28 / 47 / 25% | 87% | 100 / 0%, 4% | 100 / 0% |
| L5 near | 50 / 22 / 28% | 67% | 98 / 0%, 4% | 100 / 0% |
| L5 mid | 27 / 47 / 27% | 88% | 98 / 2%, 7% | 100 / 0% |

The old hunts, same harness: 100% won, 5 to 12% HP lost, nobody beaten, at every level. Stages B and C at their own level (hunter at the stage's level):

| stage | solo win / beaten / fled | HP lost | 1 companion | 2 companions |
|---|---|---|---|---|
| Sabre cat (C, L8) | 32 / 33 / 35% | 80% | 97 / 2% | 100 / 0% |
| Storm elemental (B, L9) | 67 / 17 / 17% | 52% | 100 / 0% | 100 / 0% |
| Great serpent (B, L10) | 40 / 25 / 35% | 76% | 100 / 0% | 100 / 0% |
| Skeleton lord (B, L11) | 33 / 35 / 32% | 70% | 85 / 5% | 100 / 0% |

Surprises (level 3 and 5 solo): an elder (same stage, 2 levels up) wins 15 to 30% (beaten 38 to 65%); a stage up wins 20 to 40%. With one companion every one of them wins 95 to 100%.
Two readings: a solo CPU swordsman at full strength is a coin toss at best in the near band and loses more than it wins in the mid band, and **one companion removes nearly all of it** (a foe's
blows are shared, a priest heals, two blows a round); a human with potions and a choice of when to flee will do better than the CPU, which is not measured.

### 0.4 Rewards, per hunt and per hour (experience; solo and with one companion; a hunt is 20 beats, plus 6 for a treatment when the lead ends under half hit points)

| | old xp per hunt | old xp per in-game hour | old levels per in-game day | new xp per attempt (solo) | per hour | levels per day | with 1 companion: per attempt | per hour | levels per day |
|---|---|---|---|---|---|---|---|---|---|
| L1 near | 7.0 | 3.5 | 1.4 | 13.7 | 5.7 | 2.3 | 21.2 | 8.8 | 3.5 |
| L3 near | 8.2 | 4.1 | 1.4 | 18.3 | 7.6 | 2.6 | 36.7 | 18.4 | 6.4 |
| L3 mid | 10.2 | 5.1 | 1.8 | 10.3 | 4.0 | 1.4 | 51.5 | 25.6 | 8.9 |
| L5 near | 6.8 | 3.4 | 1.0 | 18.0 | 7.4 | 2.3 | 40.2 | 20.0 | 6.1 |
| L5 mid | 11.6 | 5.8 | 1.8 | 15.7 | 6.2 | 1.9 | 58.0 | 28.6 | 8.7 |

(An in-game day is 20 real minutes, so a real hour is three days.) A win pays 27 to 59 experience (old 7 to 12) and 2 to 10 coin of materials (old 1 to 4); a B stage at its own level pays 134 to 153 and
12 to 24 coin. **Where this stands: solo, the reward per attempt is only 1.0 to 2.2 times the old one** (a win is worth 2.4 to 5 times as much, but a solo CPU hunter wins 20 to 50%; the mid band at levels 3 to 5
is about even with the old rate); **with a companion it is 2.5 to 6 times**, and a companion used to earn the same as the hunter (everyone standing earned the full amount), which made a party's leveling very
fast (about 6 to 9 levels a day at levels 3 to 5). **Now applied (Daryl): a win's experience and drops are one pool divided evenly among the members who fought and are standing** (`encounters.settle`;
the leader always counts), so the per-person figures above for "with 1 companion" are halved (each earns half of one hunter's pay, the party as a whole earns what one hunter would). The materials
are divided too (fractions are kept); a single brood essence cannot be cut, so one member gets it, by a fixed draw. The pool itself (`xp_level_share`, the rating table) is unchanged. Coin: the drops do not
cover the infirmary's price for a solo loser (about 5 to 10 coin of treatment at 0.3 a hit point against 1 to 4 coin of drops per attempt), with a companion they do; a free rest (an hour in the open or at an inn) is the other way back.

### 0.5 What losing a hunt costs (existing rules, unchanged; the code is `encounters.hunt` and `settle`)

Beaten: the player's character falls and the world waits for their choice (`fall.py`: continue the legend against the death chance, or fade into history); if they live the hunter wakes at the gate at **1 hit point**. A companion who falls is left at 1 hit point at least, the search's 20 beats are spent, **no experience and no drops**, and the line
that won grows (`wild.record.growth_kill`, 0.25 of a stage: it raises the chance of an elder or a stage up there). Nothing in the pack is lost. To hunt again they must be at half their hit points
(`hurt_share`): an infirmary treats the wounds in 6 beats for 0.3 coin a hit point (about 10 coin at level 3), or they rest. A flight (the player on their turn, or the CPU when losing badly) costs only the
time and leaves the line's record alone. On the road the same. The cost of a loss is therefore the time (about 2.6 in-game hours with treatment), the coin of treatment and the
line's growth; it is survivable and mildly meaningful. If Daryl wants it to bite more (some drops lost, a debuff, a death roll on the road) that is a rule change not made here.

### 0.6 Rank A stages in the far band (2026-12-13)

The far band now also holds the three rank A stages: **Wyrm** (serpent line), **Dire cat** (cat line) and **Primal elemental** (elemental line), each in `content/wild.yaml` like the B entries (drops: fang, hide and ember dust, the same materials as the line's lower stages; the existing `drops_by_rating` A multiplier of 16 and `xp_by_rating` A 3.2 apply: a lone A kill at level 16 pays 265 XP where a B kill pays 215, and the pool is split among the party). They appear only once the hunter meets the stage's level (16): at 15 the far band is the three B stages, at 16 it is six kinds.
**Not included:** the Queen's guard (marrow brood) and the Queen ant (ant worker line). Both are hive-bound: no stage of either line is in the spawn table, a queen is the heart of a nest (a dungeon boss, not a wanderer), and a hunt is for what roams the roads. They stay dungeon material.
**At the top of a line** there is no next stage, so a grown A line (`grown >= promote_at`) springs an **elder** (the same stage at hunter level + 2, "Elder wyrm"), never a promotion. A B entry whose line goes on to A is promoted to that A stage at the hunter's level, at any hunter level (as it always was: the wyrm, dire cat and primal elemental were already each line's next stage).
Measured, swordsman with the starting kit, CPU-played with flight allowed, 40 fights per cell, solo / with a priest / with a priest and a skirmisher (all at the hunter's level; the foes pay the party's split, so a member's XP is the figure divided by the party):

| | solo win / beaten / lead HP lost | with 1 companion win / beaten | with 2 win |
|---|---|---|---|
| L16 wyrm | 40 / 38 / 66% | 92 / 0 | 100 |
| L16 dire cat | 22 / 60 / 87% | 92 / 5 | 100 |
| L16 primal elemental | 28 / 52 / 79% | 80 / 2 | 100 |
| L30 wyrm, dire cat, primal | 28, 20, 60 / 52, 62, 18 beaten | 100 all | 100 |
| L50 wyrm, dire cat, primal | 38, 22, 72 / 60, 75, 12 beaten | 100 all | 100 |
| far hunt as drawn (groups of 1 to 4), L16 / L30 / L50 | 20 / 32 / 32 win; 40 / 30 / 45 beaten | 95 / 95 / 98 win | 100 |
| elder A stage, solo L16 / L30 / L50 | wyrm 30 / 12 / 20, dire cat 10 / 18 / 32, primal 48 / 55 / 62 win | 65 to 100 win | 95 to 100 |
| B promoted to A at hunter level, solo L16 / L30 / L50 | 25 to 50 / 35 to 78 / 35 to 68 win | 82 to 100 | 98 to 100 |

Same shape as the lower bands: solo is a coin toss at best (a dire cat is the hardest, a primal elemental the softest), one companion makes it safe, two make it certain. The levels 30 and 50 heroes wear the starting kit, not endgame gear, which flatters the foes; it is the same hero the lower bands were measured with. The world's own wild creatures (CPU world, 100 days, three seeds): the people are identical to the tick (population, deaths, levels), since wild creatures only sit in the regions' roaming caps and are brought down by hunters of the monster faction; the far zones now hold two or three rank A creatures among the 24 alive where they held none.

### 0.7 Still open

- The bog, mantis and worm are named for what exists: no mantis line, no bog warden, no worm above D. Daryl named the substitutes; a worm line to A would let the far band have its A back.
- The lines' casters are fixed in content only as far as the abilities go; every line still grows from the same `brood_spawn` grades, so a creature's identity comes from its stage growth and skills.
- B and C stages of the lines that are not in the spawn table (the brood lines, the ants, the grasshopper) were measured before the caster fix and are not in the table above.
- Experience for a party, above.

## 1. What exists today

**The wild pool.** `content/wild.yaml` lists 12 wild kinds. Each has a rating (F to A), a band (near, mid or far from a settlement), six stats, a few
abilities, an essence value and a family:

| Band | Kinds (rating) |
|---|---|
| near | wandering spirit (F), feral slime (E), wisp (D) |
| mid | adder (D), giant mantis (D), stalking cat (D), sabre cat (C), feral cockatrice (C) |
| far | bog warden (B), great serpent (B), storm elemental (B), great worm (A) |

**How the pool drives the population.** `wild.spawn_wild` runs once a cycle (a day). Each region rolls `wild.spawn_chance` (0.25). If it holds fewer
than `wild.cap_per_region` (4), one creature appears in a settlement-free zone: the band comes from the zone's distance to the nearest settlement,
the kind is a uniform draw among that band's kinds. The creature is a real `NPC` tagged `wild` (id `wild-<cycle>-<region>-<n>`), with power from its
rating and `wild_kind` set. `wild.resolve_wild` then has hunters (the brood, and Crown guards) in the same region bring creatures down: a hunter
whose power is over 0.8 of the creature's has `wild.kill_chance` (0.5) a cycle to kill it. The killer earns `wild.xp` (6); a brood killer also puts
`wild.meat` (2) in the region's stock, which feeds the brood. So the pool is a small, self-refilling food and experience valve for the brood and the
guards. Nobody else touches it, and no wild creature ever kills anyone or grows.

**Wild encounters.** `encounters.meet` (called when a player's trip steps into a settlement-free zone) rolls on its own stream
`Random(f"{seed}:road:{person}:{beat}")`. A creature already roaming that zone is always met (up to 3, by id, and a win deletes it). Otherwise there is a
chance by band (`location.encounter.chance`: near 0.05, mid 0.12, far 0.25) of one ephemeral creature of that band, uniform among its kinds. The fight
is `combat.fight` with the player's seat as controller, so it waits on their turns as a dungeon room does. `wild.combatant_of_wild` builds the fighter
from `wild.yaml` stats at a fixed level per rating (F 1, E 3, D 6, C 10, B 15, A 22). A win gives `wild.xp` (6) whatever the rating. A flee puts the
player back where they came from. A loss is a fall (`fall.py`): the player chooses, and if they live they wake at the nearest gate at 1 hit point.
The bestiary is **not** written for wild fights (`lore.learn_foe` is dungeon-only; docs/KNOWLEDGE_G6.md says so).

**Evolution.** `content/monsters.yaml` holds the monster lines, each a ladder of stages rated F to A. Today a stage's growth comes from bio-mass,
which only brood creatures gain by eating (`economy._feed_brood`, `monsters.evolve_monsters`). Wild creatures are not on a line: they are fixed by
rating and never evolve. But three of the lines are the wild kinds' own families, stage for stage:

| Line | Its stages that are wild kinds today |
|---|---|
| serpent_line | hatchling F, adder D, great serpent B, wyrm A (not in wild.yaml) |
| cat_line | kitten F, stalking cat D, sabre cat C, dire cat A (not in wild.yaml) |
| elemental_line | spark F, wisp D, storm elemental B, primal elemental A (not in wild.yaml) |

The other wild kinds (spirit, slime, mantis, cockatrice, warden, worm) sit near lines too (undead_spirit, the slime lines, worm, grasshopper), but
the mapping is by family only, not recorded in data. This is the hook the surprise uses: a wild kind is a **stage of a line**, so a "stronger line" is a
representative drawn from a higher stage of the same line than the band would give.

**What a representative could be drawn from.**
- `content.wild`: kind, stats, abilities, rating, band, essence. Enough to build a fighter today.
- `content.monsters[line]["stages"]`: rating and skills per stage, and the `family` of the line, so a stage is a natural "one up".
- `world.npcs` entries tagged `wild`: how many creatures of each kind are alive in a region, and their age (the spawn cycle is in the id).
- Nothing records kills or growth by kind. That is the one thing to add (section 3).

**What is missing today** (so the design has to supply it): wild kills happen only as hunters killing creatures, there is no wild-vs-wild
contest, no wild creature kills anyone, and no growth state for a wild kind. "Grown stronger by fighting other monsters" needs a source of that growth
in the world. I have not measured how often a rank F character beats a near-band creature (LOCATION_MODEL.md asked for that calibration; it was not
written down).

## 2. The design in one paragraph

A **representative** is a fighter built fresh for one fight from a wild kind. It stands for the whole kind in that region. It is never one of the roaming
NPCs, so a fight takes nothing out of the world unless we choose a small, bounded effect (4.3). Which kind and how strong comes from the region's
**line record**: a small ledger per wild kind and region that goes up when the line wins and down when it loses. Early on the ledger is empty and the
representative is the plain base stage of the band, which is easy. As the line wins (and the players lose), the representative may step up a stage.
The player chooses to start these fights; they are not sprung on a new player.

## 3. The line record (the one new piece of state)

`world.wild_record`: `{region id: {wild kind id: {"strength": float, "won": int, "lost": int, "day": int}}}`. It starts empty, so an untouched
world has no entries. `strength` is how many stages above its band's base the line is, as a number from 0 to the line's top (a stage gap, with
fractions). It is not an NPC field, and nothing in a world with no player writes to it from a shared random stream.

What moves it:

| Event | Effect on that kind's `strength` there | Source |
|---|---|---|
| A representative kills or downs a player | + `growth_kill` (0.25) | the fight outcome |
| A player kills a representative | - `growth_loss` (0.10), never below 0 | the fight outcome |
| A hunter kills a roaming creature of that kind (`resolve_wild`) | - small (0.05) | observed, no change to the hunt |
| A kind's roaming creature survives a day (age) | + small (0.01), capped at 1.0 | derived on demand from the creature's age, not stored |
| Wild kinds clash (see below) | winner + (0.1), loser - (0.1) | a new keyed stream |
| Decay | strength falls toward 0 by 0.02 a day | derived from `day` when read |

"Fights other monsters": there is no wild-vs-wild fight today, so I recommend one cheap abstract clash per region per day, resolved by rating, on its own
stream `Random(f"{seed}:wildclash:{day}:{region}")`. It only moves the ledger; it does not remove any creature. That way the ledger can grow
"naturally" without a player and without touching the creatures (so no digest change, section 5). If Daryl would rather have clashes cost real
creatures, that moves the digests and is a separate decision (question 4).

"Killing those who came to fight it" is the first two rows: the kind remembers the players it beat. Because the ledger is per region, one region's
cat line can be dangerous while the next region's is still easy.

## 4. How a fight happens

### 4.1 Finding and starting one

Recommended: a **timed action, "Hunt beyond the gate"**, offered at the gate place of any settlement (the player is at `gate`, where the road starts).
Its `target` is the region's band to hunt in, picked from what the player knows of the land (`known_zones`): "near the road" always, "in the hills" once
they have stood in a mid zone, "far out" once they have stood in a far one. It takes about 20 beats (the walk out, the search and the fight), and
shows its words before the fight: time, risk ("easy", "a fair fight", "dangerous" from `knowledge.look`), what it can pay.

Why a timed hunt and not "any zone": a player on a trip already meets wild creatures through `encounters.meet`, which stays, unchanged in its roll, but
its ephemeral kind is drawn through the same representative function (4.2), so both entries agree. The hunt is the way to go *looking* for one
without starting a long trip.

The fight itself reuses `combat.fight` with `seated_controllers`, exactly as `encounters.meet` and a dungeon room do, so the page's fight screen
already works. The page needs nothing new for the fight itself (section 6).

### 4.2 Drawing and scaling the representative

1. **Band and kind.** Band from the hunt's choice (or the trip's zone). Kind: weighted by the band's kinds' counts alive in the region (so a region
   thick with slimes gives slimes) with a floor weight of 1 for each, from a keyed stream
   `Random(f"{seed}:hunt:{person id}:{beat}:{n}")`, where `n` counts that character's hunts. Never the shared beat stream.
2. **Stage.** The base is the kind's own stage. The step-up is `floor(strength + roll)` where `roll` is another draw from the same stream, so a
   strength of 0.25 gives a 25% chance of one stage up and a strength of 1.25 always gives one and has a 25% chance of two. The stage moves along the
   kind's line (a stalking cat steps up to a sabre cat, then a dire cat). Where the kind has no line, or the line has no stage above, the stat boost
   below stands in.
3. **Level of the fighter.** A new player's representative is **capped by their level**: `min(stage level, player level + 2)` for the first
   `newbie_levels` (say level 5), except when the surprise below fires. The cap means the common fight is easy by design, whatever the line's strength.
4. **Stats.** Taken from the stage's `wild.yaml` kind (or the line stage's growth), plus a flat share of `strength`'s fraction.

### 4.3 The surprise, and how rare it is

The surprise is the step-up in 4.2 going past the newbie cap: a representative one or two stages above what the player's level suggests. It needs
`strength` of at least 0.5 in that kind and region, which a region reaches only by beating several players in a row or after a long un-hunted
stretch of clashes. With the defaults above (+0.25 a win, 0.01 a day of age) and decay, I expect it to appear in a region roughly once every few
dozen hunts, which I have **not measured**. The slice that builds it must include a harness that runs 100 simulated hunts at each strength and
reports the share of fights that were a step up, at levels 1, 5 and 10, and what share a level-matched character wins. That sets the numbers.

The surprise is never silent: before the fight, the band's words change ("the tracks here are older and larger than they should be"), see 4.6.

### 4.4 What winning and losing do to the pool

- **A win does not remove a roaming creature** by default: the representative stands for the kind, not for one animal. The kind's `strength` falls a
  little, which is the "thinning" a player can feel. I recommend one small real effect: a won hunt lowers the region's spawn weight for that kind for
  a day (a filter applied after the existing spawn draw, from a separate keyed stream, so the number of shared draws does not change).
- **A loss** (the player is beaten: a fall, then a wake at the gate at 1 hit point if they live, as on the road) raises `strength`
  and `won` for the kind. A line that keeps winning grows. It does not spawn extra creatures.
- **A flee** costs nothing, and records nothing for the line (a flee is neither).
- If Daryl wants a won hunt to remove a roaming creature of that kind from the region (making kills thin the population for real), that is a small
  change but moves nothing for a world with no player, as the hunt is player-driven. It does mean a farmed region is emptied, so it needs the
  spawn refill to keep up (question 3).

### 4.5 Rewards

- **XP.** Not a flat 6. `wild.xp * rating_factor`, where the factor is 1 for the band's base stage and rises with the stage (F 1.0, E 1.3, D 1.7,
  C 2.2, B 3, A 4), and falls to 0.25 when the player is four or more levels above the representative (so a hunt is not a grind). Goes through
  `pending_xp` as a wild kill does today.
- **Materials into the pack.** Each wild kind gets a small `drops` list in `wild.yaml` (hide, fang, bone, essence for the stronger stages), landing
  in `person.inventory` so the G4 market and guild counters sell them. The materials must be in `market.base_prices` or the pack and sale rows
  ignore them (`counter.sellable`). A first set of three or four new materials is a content question for Daryl (question 6).
- **Essence.** A stage-B or better representative has a chance (config `wild.essence_chance`) of dropping brood essence of its rating, so players
  can feed the G4 enchanter. Same graded essence as `brood.essence_drop`, on a player-only keyed stream.
- **Coin.** None. Selling the drops at the counter is the coin. (No coin is minted by the fight.)

### 4.6 Bestiary and safety

**Bestiary.** `lore.learn_foe` is written for dungeon rooms. A wild fight writes the same fields (`fought`, `slain`, `look`, `notes`) under the
representative's kind name, so the foe carries `lore: {look, notes}` in the next fight and the bestiary screen lists it. A second fight teaches speed,
a third what it wears, as in the dungeon. A step-up representative is recorded under its own stage's name (a "sabre cat" is not a "stalking cat"), so
the entry itself tells the player the line has grown. `field_guide` could also list the kinds of the bands the character knows.

**Safety for new players.**
- Flee is on in every hunt (`can_flee=True`, as on the road), and it costs nothing.
- The hunt's words say how it looks before it starts: "an easy fight", "a fair fight", "this looks dangerous". They come from `knowledge.look`, the
  same words the bestiary uses, and the step-up always shows as at least "a fair fight".
- A new player (below `newbie_levels`) never meets a representative more than two levels above them except by the surprise, and the surprise shows
  its warning first and asks a second confirmation ("Press on? Fleeing is free.").
- With `road_death: false` the worst outcome is waking at the gate at 1 hit point, as on the road today. If death comes later for the road it will
  come for hunts too, by the same switch.
- A hunt is refused when the character is hurt below half (the same refusal wording as treating wounds: "treat your wounds first"), so a new player
  is not led into a fight they cannot survive.

## 5. Determinism

Required: the three digests do not move for worlds without a player (30-cycle `e49d315290805e39`, dungeon `f02fb81ca861afc3`, age `97accb748e413b08`).
How the design keeps it:

- The ledger starts empty and is written only by player hunts and by `resolve_wild` observing a kill, as a **read of an existing event**: `resolve_wild`'s
  draws and outcomes do not change, it only adds to a dict nothing else reads in a no-player world. (If the clash in section 3 is included, it
  uses its own stream and only writes the ledger, so it is invisible to the digests, which hash events and each person's power, faction, region and
  xp, plus the factions' treasuries and the pressure score.) It writes no events either, so even a world where it runs hashes the same.
- Any fight draws from `Random(f"{seed}:hunt:{person id}:{beat}:{n}")`, never from the shared beat stream, as `encounters.meet` does today.
- A hunt is an input like any action: it is queued with the player's choices, goes in the input log, and replays. A representative is drawn from
  the state at the hunt's beat, so `inputlog.replay` gives the same fight. The ledger is part of the saved world (a new key in `saves.py`, format
  version bumped from 3 to 4 with a migration that adds an empty ledger).
- The spawn-weight filter in 4.4 runs after the existing draw and from its own stream, so a world with an empty ledger takes exactly the same
  draws as today. A test pins this: build a world, run 30 cycles with the ledger code present and empty, and compare the digest.
- The one thing that could move a digest by accident is adding a field to `NPC`. The design adds none.

## 6. The slices, in build order, with page needs

| Slice | Build | Tests | Page needs (Lumi) |
|---|---|---|---|
| W0 | **Calibration first.** A script that runs `combat.fight` between a level-matched character (a swordsman, a mage, a ranger) and each wild kind, 200 times at levels 1, 3, 5, 10, 15. Writes the win rates into this document. No game change. | none (a doc) | none |
| W1 | **The ledger.** `world.wild_record`, its reads and writes (win, loss, observed kill), decay on read, the save migration (format 4). | ledger moves as the table says; an empty ledger and the 30-cycle digest are unchanged (the three digests) | none |
| W2 | **The representative.** `wild.representative(world, content, person, band, rng)` (kind, stage, level, stats) and the newbie cap. `encounters.meet` calls it for its ephemeral creature. | same hunt gives the same foe; cap holds; step-up rate by strength at levels 1, 5, 10 (the harness in 4.3) | none |
| W3 | **The hunt action.** `hunt_wild` (timed, 20 beats, at the gate), its target (band), menu words and refusals (hurt, away from the gate), the seated fight, outcomes and ledger writes. | tour-style test: take the hunt from the menu, fight, win/lose/flee, check pack, xp, ledger | A "Hunt" row at the gate: entries carry `verb`, `time`, `cost`, `where: gate`, a `look` word ("an easy fight" etc.) in `preview`. The fight uses the existing fight screen. After the fight the answer carries the foe's name and any drops. |
| W4 | **Rewards.** XP by stage and level gap, drops per kind into the pack, essence chance, the new materials in `market.base_prices`. | xp by gap; drops are sellable; the ledger of coin is unchanged | The pack list shows new materials (already generic). A result card line "You found 2 hides". |
| W5 | **Bestiary and warnings.** Wild fights write the bestiary (`lore.learn_foe` for a wild foe), the warning words before a step-up, and the second confirmation. | bestiary gains a wild foe; second fight teaches speed; warning present for a step-up | `preview.warning` and `preview.confirm` on the hunt row; the bestiary list already shows wild entries by name. |
| W6 | **Growth from the world.** The clash, the age term, the spawn-weight filter and the thinning effect. | the digests and an empty-ledger 30-cycle run are unchanged; a clash moves only the ledger | none |
| W7 | **The balance harness.** 100 days of simulated hunts by CPU-like players: win rate by level, how many surprises, whether any region's line runs away. Report numbers, tune `growth_kill`, `growth_loss`, decay. | an assertion on the share of step-up hunts (for example under 5% at level 1) | none |

Build order is W0, W1, W2, W3 (a playable hunt), then W4, W5, W6, W7. After W3 Lumi can do a live pass.

## 7. Questions only Daryl can answer

1. **Where does a hunt start?** My recommendation: a timed "Hunt beyond the gate" from any settlement's gate, with the road encounter kept and
   fed by the same representative draw. The alternative is a hunt only while travelling, which gives new players no way to look for a fight.
2. **How easy should it be for a new player?** My recommendation: the first fight is almost always a win (the F and E kinds at the player's level,
   capped at +2 levels, flee free), and the harness (W7) holds the surprise under 5% of hunts at level 1 to 5. Please confirm "almost always a win"
   is the aim, or give a target win rate.
3. **Does killing a representative thin the real population?** My recommendation: no, the creature roaming the zone stays; the kind's strength falls and
   the region's spawn weight dips for a day. The alternative (remove one roaming creature per win) makes a farmed region empty; I can add it if
   the refill (0.25 a day, cap 4) is raised.
4. **Does the line grow without a player (wild-vs-wild clashes)?** My recommendation: yes, but only in the ledger (no creature is removed and the
   digests do not move). If Daryl wants clashes to remove real creatures too, that is a bigger change, moves the world's digests, and needs a
   re-record with an explanation.
5. **Can a representative kill a player?** My recommendation: not while `road_death` is false. A beaten player wakes at the gate at 1 hit point, and
   the loss still counts for the line. Death for hunts and the road should be decided together, later.
6. **Which materials do wild kills drop?** My recommendation: hide, fang and bone for F to C, and a graded essence for B and A, each a new entry in
   `market.base_prices` and `wild.yaml` `drops`. A few lines of content, which Daryl may want to name.
7. **Should the stronger line be visible to everyone?** My recommendation: yes, a gentle sign. News from elsewhere (G6) already carries "wild"
   events; a line that has grown can post one line ("The cats of Marrow have grown bold.") when its strength passes 0.5, which doubles as the
   warning for players who read it. The alternative is only a warning at the gate.
8. **Companions in a hunt.** My recommendation: companions can come (the party fights as in a dungeon), and the representative is scaled to the party's
   top level, not the sum, so a party is a safety net rather than a way to farm. Please confirm.
9. **Who else hunts?** Today the brood and the Crown's guards hunt the pool. My recommendation: leave them as they are. Players hunting more would
   starve the brood of meat in a busy region; the thinning in 4.4 is gentle enough that the brood's meat income barely moves. Not measured; W7
   should check the meat stock over 100 days.

## Decisions (Daryl, 2026-12-05)

Yes to all nine recommendations as written. No new monster lines now: only the serpent, cat and elemental lines can produce a
"stronger line" surprise until the other kinds get lines (on the TODO list in GAME_PLAN).

## 8. Build notes

### W0: calibration (measured, 2026-12-05)

`tests/playtest/wild_calibration.py` fights each of the 12 kinds 60 times against a level-matched character of four classes (a swordsman, a skirmisher, a
conjurer, a priest, each in their class's basic kit, the CPU playing them, no flight) at levels 1, 3, 5, 10 and 15. Win rate against a kind at its own
level and full strength, rounded:

| kind (rating, band) | L1 | L3 | L5 | L10 | L15 |
|---|---|---|---|---|---|
| wandering spirit (F, near) | 100 | 100 | 100 | 100 | 100 |
| feral slime (E, near) | 68 to 85 | 97 to 100 | 100 | 100 | 100 |
| adder, wisp, mantis, stalking cat (D, near and mid) | 0 to 25 | 5 to 100 (the mantis is the worst: 5 to 57) | 13 to 100 | 55 to 100 | 93 to 100 |
| sabre cat, cockatrice (C, mid) | 0 to 50 | 0 to 100 | 5 to 100 | 30 to 100 | 95 to 100 |
| bog warden, great serpent, storm elemental, great worm (B and A, far) | 0 | 0 to 8 | 0 to 47 | 2 to 98 | 30 to 100 |

The conjurer is by far the weakest class against these (a mage has few hit points); the skirmisher and the priest are the strongest at low levels.
What this shows: at the kind's own stats a rank D kind is a coin toss for a level 3, and anything B or A is out of reach below level 10, so a
newcomer cannot simply meet "the band's kinds". Hence the rules built (the numbers are in config `wild.hunt`):

- **Ready for.** A kind is offered from `min_level` of its rating (F 1, E 1, D 2, C 4, B 8, A 12). A band with no kind a character is ready for is not
  on offer as a hunt, and on the road a character meets what lives nearer the settlements (`ready_kinds`).
- **Stood down.** A kind above the cap (the hunter's level, plus a level after level 5) stands at the cap with every stat times (cap / its level) to the
  power 2.5, never under 0.3. Measured with the same classes, 30 fights per kind and level, over every kind they are ready for, with the newcomer
  cap (the hunter's own level): at levels 3 and 5 the mean win rate is 99 to 100% for the swordsman, skirmisher and priest, and 99% (level 3) and 93%
  (level 5) for the conjurer, whose worst pair (a mantis at level 5) wins 47% of the time. Level 1 was measured with the cap a level over the hunter
  (97 to 100% for every class); the as-built cap there is lower, so it is easier still. Flight is free in every case.
- **A surprise** (an elder, or a line stepped up) stands five levels over the hunter with the same scaling. Same classes, levels 3 and 5: the mean win rate
  falls to 83 to 97% for the swordsman, skirmisher and priest, and 44 to 60% for the conjurer, whose worst pairs are about 3%. That is the intended
  "dangerous, and you may leave".

**The surprise rate.** It is not a single number the calibration can give: it comes from the line's strength (the record, W1), and today the only
things that raise it are a representative beating a player. With the stand-down above, newcomers win about 95 to 100% of hunts, each win lowers
strength, so at level 5 and below the surprise rate in normal play is effectively 0% (under the 5% target). The age term is capped at 0.3 and the
surprise needs 0.5, so a lone old creature cannot cause one. That means the second target (about one surprise per few dozen hunts later on) cannot be
met by player losses alone: it needs the natural growth of W6 (clashes between kinds), and is tuned and measured there (W7).

### What differs from the design above

- **The representative is drawn when the hunt begins** (the search takes 20 beats), is fought at the end of the search, and the elder's warning is said at
  the start. The "second confirmation" before a surprise is not built as a separate prompt: the fight screen shows the foe's look and fleeing is free on
  the first turn. (Say if a confirmation is wanted.)
- **Hunts on offer** need the band to be known (the character has stood on or beside a zone of it) and a kind they are ready for. A new character
  knows only the near ground, so the near hunt is the only one at first.
- **The road** now fights a representative too, in place of the old fixed creature: a creature roaming the zone still means a meeting for certain, but
  it stays in the world, and what is fought is drawn from the band (stood down).
- **Drops.** Each kind drops one material by family (bone, ichor, chitin, feather, fang, hide, ember dust: all priced in `market.base_prices`), 1 to 4
  by rating, doubled for an elder. B and A representatives may leave brood essence of their grade (`wild.hunt.essence_chance`).

### W1 to W7 as built

- **The record** (`world.wild_record`, wild.py `note`, `strength`). Save format 4 adds it, with a migration that gives an old world an empty one. The hunters' kills (`resolve_wild`)
  only take from a line that has already grown, so they write nothing in a world no one has played in. **The record is no longer always empty in a world with no
  player**: the clash (W6) writes it. That does not move a digest, because the digests hash the events, each person's power, faction, region and experience, the
  factions' treasuries and the pressure score, and the record is none of those; the clash draws only from its own stream and removes and says nothing. A hunt reads the record,
  so the CPU's world is never affected by it. The three digests (30-cycle, dungeon, age) were re-run after W3 and again after W7: unmoved.
- **The representative** (`wild.representative`): a weighted draw among the kinds the hunter is ready for (more of a kind alive in the region, more likely), stood down to the
  cap; a surprise (an elder, or the next kind up the family when the line has grown a whole stage) has a chance of `min(surprise_max, strength - surprise_at)`, and only
  `newbie_share` of that for a hunter at or under level 5.
- **The hunt** (`hunt_wild`, activities.py): from a gate, a timed search of 20 beats, the representative drawn at its start (`Random(seed:hunt:person:beat)`), fought at the
  end. An elder is put to the character first (offers.py, kind "hunt"): press on (the fight begins at the next beat) or turn back (free). The road uses the same representative,
  with the warning and the fight screen's look word but no confirmation.
- **Rewards**: experience by rating (and a quarter for a hunter four levels over, one and a half times for an elder), a material by family in the pack (doubled for an elder), and for
  B and A a chance of brood essence of their grade (on its own stream). No coin. The materials are priced in `market.base_prices`, so the G4 counters buy them.
- **Growth** (W6): `wild.clash` once a day per region (one creature of one kind against one of another, by rating power: the winner's line + `clash`, the loser's - `clash`), decay
  of 0.01 a day, a small term for the oldest living creature of a kind, a player's win lowers the line and thins the kind's spawn for that day (`dip_share`), and a line passing
  `news_at` is talked of (one "wild" event, worded for the news in lore.py) where a player is in the world.
- **Balance (W7)**: `tests/playtest/wild_hunt_balance.py` (and `tests/test_wild_balance.py`, which holds the bounds): 100 days of the wild creatures' daily work in a world, with a hunter of
  each level drawing a representative in each region each day, over four seeds. Natural growth alone: a hunter of level 1 to 5 meets a surprise in 0.1 to 2.3% of hunts
  (the target was under 5%), and a hunter of level 10 or 15 in 2 to 4% (one in 25 to 47: "roughly one in a few dozen"). The strongest line in a region reaches about 1.0 to 1.6
  (it never passes the 1.5 cap and the 0.3 the oldest creature may add); about one line in ten is over 0.5 at the end. The harness has no players winning, so real play is
  rarer still: every win lowers a line.
- **Companions** (question 8): the companions who stand where the character does (and are free) fight beside them in a hunt and on the road, played by the CPU. The foe is met at
  the party's top level, not its sum, so a party is a safety net, not a way to farm. The win's experience and drops are divided evenly among those standing at the end; a companion who falls is left hurt, not dead.
- **Not built**: the field guide does not list wild kinds (the lore test and the guide's refusal ask for dungeon foes); a surprise met on the road has no confirmation (the warning
  and the fight screen's look word show, and fleeing is free).
