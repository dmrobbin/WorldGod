# Monster power: what it takes for one monster to beat three adventurers

Status: draft for review. Method, numbers and limits are below. Nothing in content or engine has been changed.

## Question

How strong must one monster be to beat a party of three adventurers at levels 50, 75 and 100, in three cases:

1. **Basic:** three basic-class adventurers, no reclass.
2. **Advanced:** the same levels, each with a full reclass (three class changes) ending in an advanced class.
3. **Epic:** the same levels, each with a full reclass ending in an epic class.

## Method

- **Adventurers** are built with `creation.build()` (classes, level, starting gear). Each is turned into a fighter with `combat.combatant_of_person()`, so passives, skills, spells and mana all count.
- **Chains** (full reclass, every prerequisite met, reaching the target class):
  - Advanced: blademaster `pikeman > conjurer > swordsman > blademaster`; halberdier `swordsman > conjurer > pikeman > halberdier`; juggernaut `swordsman > conjurer > brawler > juggernaut`.
  - Epic: voidweaver `swordsman > conjurer > warlock > voidweaver`; titan `swordsman > brawler > juggernaut > titan`; shadow lord `swordsman > skirmisher > shadowstalker > shadow_lord`.
  - Reaver classes are not used.
- **Monster** is the Queen's Guard profile (marrow brood, top stage): base stats 10 in each (an assumption), plus its growth (STR +21, CON +22, INT +4 from the line and its top mutations), +8% strength from Brood Mind, +5% defence from Thicker Chitin III, one ability (Scythe Swing), and 60 mana. Hit points use the same formula as people at monster level 16. All stats are multiplied by one factor, *k*.
- **Search:** for each party, the smallest *k* that wins at least half of 300 fights (bisection, 12 steps, range doubled until it wins). Fights use `combat.fight()` with no fleeing.

## Results

| Party | k for 50% | Monster STR | CON | INT | HP | Attack | Speed |
|---|---|---|---|---|---|---|---|
| Basic (50 / 75 / 100) | 5.3 | 164 | 169 | 74 | 296 | 91 | 53 |
| Advanced (50 / 75 / 100) | 13.7 | 425 | 439 | 192 | 700 | 232 | 137 |
| Epic (50 / 75 / 100) | 31.9 | 990 | 1,022 | 447 | 1,575 | 537 | 319 |

The Queen's Guard template is k = 1: STR 31, CON 32, INT 14, hit points 90, attack 19, speed 10, armour 0.5.

### The adventurers they had to beat

| Party | Level | Class | Max HP | Attack | Armour | Speed | Mana |
|---|---|---|---|---|---|---|---|
| Basic | 50 | swordsman | 165 | 33 | 2.3 | 33 | 13 |
| | 75 | pikeman | 235 | 46 | 3.1 | 36 | 15 |
| | 100 | sentinel | 518 | 57 | 3.2 | 50 | 24 |
| Advanced | 50 | blademaster | 233 | 130 | 3.5 | 74 | 26 |
| | 75 | halberdier | 327 | 178 | 4.0 | 93 | 33 |
| | 100 | juggernaut | 656 | 266 | 5.1 | 121 | 40 |
| Epic | 50 | voidweaver | 218 | 66 | 4.9 | 81 | 180 |
| | 75 | titan | 577 | 238 | 4.1 | 91 | 30 |
| | 100 | shadow lord | 430 | 119 | 1.9 | 319 | 46 |

## What the numbers say

1. **Each step up roughly doubles the requirement or more.** The top line at k = 1 is under a fifth of what a basic party needs. Advanced parties need about 2.6× the basic figure, and epic parties about 2.3× the advanced figure.
2. **Attack is the biggest jump.** Basic parties hit for 33 to 57. Advanced hit for 130 to 266, and the epic titan hits for 238. A monster built on strength and constitution alone does not keep up with the attack line of the classes.
3. **Speed matters for the epic party.** The shadow lord has speed 319 at level 100. The monster's speed (319 at epic k) only matches it, so the initiative order decides a lot of those fights.
4. **Mana is uneven.** The epic voidweaver has 180 mana at level 50, which is far above anyone else in its party. Spell-heavy adventurers can outlast a monster that only has one ability.

## Limits of this study

- Adventurers have **starting gear only**. A geared adventurer (mythril weapon, enhancement, enchantments) is stronger, so these thresholds are low for geared parties.
- Monsters have **one ability** and no skills beyond their passives. Real monsters have more, and the epic spellcasters are more dangerous in practice.
- The monster's base stats (10 each) and monster level (16) are assumptions the engine does not define.
- **Engine gap:** in live play a grown brood or wild creature is not a fighter. Dungeon monsters are rooms with flat hit points, attack, armour and speed, and no mutations, skills or abilities (`combat.combatant_of_monster`). Wild and brood creatures are resolved by power in `wild.py`. So none of the numbers above can be reached in a real fight yet.
- **Mutation armour does nothing to a monster.** Armour shares (Thicker Chitin and the rest) only multiply gear armour, and monsters carry no gear, so a monster's armour is only its defence passive.
- 300 trials per point gives roughly ±3% on the win rate, and the factor *k* is accurate to about ±0.3 at the low end.

## Suggestions to review

1. **Build a monster fighter path in the engine.** Give a monster the same conversion a person gets: its stats, its mutations (including armour through a base armour value), its skills and its abilities. This is the blocker for everything else.
2. **Give monsters a gear-like base.** Either a base armour value per stage, or a monster version of the gear multiplier, so armour mutations have something to multiply.
3. **Extend the top of each line.** Add one stage past A per line, with more growth, two or three active skills and a higher essence pool. The Queen's Guard needs about 5× its template to match a basic party, so the extension should be roughly 2–3× its current growth.
4. **Set a target by tier.** Suggested targets: one top monster should beat a basic party with comfort (k around 6–8), a monster pack or elite should beat an advanced party (k 14 as a single monster is a lot), and epic parties should be met with groups or bosses rather than one creature.
5. **Attack lines.** Advanced and epic classes get most of their attack from skills, weapons and passives. A monster's attack should come from a comparable source: an attack-per-stage value, or a skill that multiplies its basic blow.
6. **Speed as a stat.** Speed decides who acts first in the epic fights. Monsters should have a speed value that the line grows, not one derived only from strength.
7. **Rerun after each change.** Once the monster path exists, rerun this study with geared adventurers, monsters with real mutation sets, and more trials.

## Files

- Script: `scratchpad/monster_power.py` (in the session scratchpad)
- Raw results: `scratchpad/monster_power_results.json`
- Log: `scratchpad/monster_power.log`

## Addendum: growth only

Question: if only the monster's growth is raised (base stays at 10, and DEX, WIS and CHA are not grown), how much growth
does it need at k = 1? Script: `scratchpad/monster_growth.py`. Results: `scratchpad/monster_growth_results.json`.

| Party | Growth multiplier (of the line's current growth) | STR | CON | INT | Hit points | Attack | Speed |
|---|---|---|---|---|---|---|---|
| Basic | 26.5× | 567 | 593 | 116 | 932 | 308 | 10 |
| Advanced | 176× | 3,707 | 3,883 | 714 | 5,867 | 2,004 | 10 |
| Epic | 218× | 4,593 | 4,811 | 883 | 7,258 | 2,482 | 10 |

What this shows:

1. **Growth alone is a poor lever.** The line's current growth is STR +21 and CON +22. Matching the basic party by growth alone
   needs about 27 times that, and the advanced and epic parties need 176 and 218 times. Attack rises with STR on a steep
   curve, so small growth changes swing the fight a lot.
2. **Speed is the missing piece.** The earlier study scaled every stat, DEX and WIS and CHA included, so speed rose with
   the rest and the monster kept its place in the turn order. Growing only STR, CON and INT leaves speed at 10, so the
   monster acts last and needs much more raw stat to win. Growth that includes speed stats would bring the numbers back
   toward the first study (about 5.3× for the basic party).
3. **Next test:** grow DEX, WIS and CHA with the others, and check whether the growth multiplier for each tier lands near
   the all-stats values (5.3×, 13.7×, 31.9×).

## Addendum: growth on all six stats

Same test, with DEX, WIS and CHA also growing. They get the line's average growth (about +15.7 each), since the line grows
none of them today. This is an assumption. Results: `scratchpad/monster_growth_all_results.json`.

| Party | Growth multiplier | STR | CON | INT | DEX, WIS, CHA | Hit points | Attack | Speed |
|---|---|---|---|---|---|---|---|---|
| Basic | 6.1× | 138 | 144 | 34 | 105 | 257 | 76 | 105 |
| Advanced | 17.3× | 373 | 391 | 79 | 281 | 628 | 204 | 281 |
| Epic | 20.6× | 442 | 463 | 92 | 332 | 736 | 241 | 332 |

Compared with the earlier all-stats study (5.3×, 13.7×, 31.9×), the basic and advanced figures are close. The epic figure
is lower here. The two tests scale the base stats differently, and the win rates are noisy (about ±3%), so treat the
epic gap as uncertain. Speed follows the other stats, so the monster no longer falls behind in turn order.

## Addendum: base stats only (growth unchanged)

Test: the monster's base stats are multiplied by 3 (10 becomes 30 in every stat); its growth stays at STR +21, CON +22,
INT +4. Script: `scratchpad/monster_base.py`. Results: `scratchpad/monster_base_results.json`.

| Party | Win rate at 3× base | Base multiplier needed for 50% |
|---|---|---|
| Basic | 0% | 11.6× |
| Advanced | 0% | 36.7× |
| Epic | 0% | 42.2× |

At 3× base the monster has 120 hit points, attack 30 and speed 30. That loses every fight, because attack depends on
STR and growth is not scaled, so the base alone moves attack very little. Base scaling alone needs far more than 3×, and
the required multipliers (11.6×, 36.7×, 42.2×) are larger than the all-stats growth results (6.1×, 17.3×, 20.6×). Growth on
the attack stat is the more efficient lever, which supports growing the line rather than the base.

## Addendum: rebirth (Elite, Scion, Paragon, ...)

### Proposed rule

- A monster at the top of its line (the Queen's Guard, for example) can **rebirth**. It goes back to its base form and
  grows through the line again. It keeps every stat it has. It loses its mutations, and regrows them as it goes.
- The rebirth growth is multiplied: **Elite** grows at 2× the line's stage growth, **Scion** at 3×, **Paragon** at 4×.
  Later rebirths keep adding one to the multiplier. Each rebirth is the next tier up, so nothing caps it unless we decide to.
- Elite, Scion and Paragon are the first three names. The rule is the same after that.

### Simulated (script: `scratchpad/monster_rebirth.py`; results: `scratchpad/monster_rebirth_results.json`)

Assumptions: stage growth as in the line (STR 18, CON 18, INT 4, with DEX, WIS and CHA at the average); mutation bonuses
(STR +3, CON +4, defence +0.05) present before every fight; essence and monster level unchanged; 300 trials per point.

| Rebirths | Form | Total growth × | STR | Win vs basic | Win vs advanced | Win vs epic |
|---|---|---|---|---|---|---|
| 0 | Queen's Guard | 1 | 31 | 0% | 0% | 0% |
| 1 | Elite | 3 | 67 | 0% | 0% | 0% |
| 2 | Scion | 6 | 121 | 9% | 0% | 0% |
| 3 | Paragon | 10 | 193 | 87% | 0% | 0% |
| 4 | (fourth) | 15 | 283 | 100% | 0% | 0% |
| 5 | (fifth) | 21 | 391 | 100% | 49% | 0% |
| 6 | (sixth) | 28 | 517 | 100% | 69% | 1% |
| 7 | (seventh) | 36 | 661 | — | — | 1% |
| 8 | (eighth) | 45 | 823 | — | — | 5% |
| 9 | (ninth) | 55 | 1,003 | — | — | 82% |
| 10 | (tenth) | 66 | 1,201 | — | — | 89% |

(The "Total growth ×" column is the total after that many rebirths. Run 1 is Elite at 2×, run 2 Scion at 3×, run 3 Paragon
at 4×, and so on.)

### What this says

1. **Rebirth works as an unchecked engine.** One Paragon (three rebirths) beats a basic party most of the time. Five
   rebirths reach even odds with an advanced party. Nine rebirths reach the epic party.
2. **The cost is in the numbers, not the rule.** By nine rebirths the monster has STR over 1,000, so the content would need
   a cap or a decision about what "supremely powerful" means in play.
3. **Results are noisy at the thresholds.** The 1%, 5% and 82% points are from 300 trials, so they carry about ±3%.
4. **Speed was included** (DEX, WIS and CHA grow at the average), so the turn-order problem from the growth-only test does not
   apply here.

### What this does not cover

- Mutations are assumed to regrow fully before each fight. In play, a freshly reborn monster is at its weakest until it
  regrows them, so the real power curve is lower for a while after each rebirth.
- The engine has no rebirth path. A monster in a fight is still a flat dungeon room (see the earlier gap). Rebirth needs
  the monster fighter path from suggestion 1 first.
- The naming and the growth multipliers (×2, ×3, ×4) are my proposal, not settled content.

## Proposals: new mutation types and a growth system for monsters

These are proposals for review. Nothing here is implemented.

### What the simulations showed

- **Armour mutations are inert for monsters.** Armour shares only multiply gear armour, and monsters carry no gear. Thicker
  Chitin, Bone Plating and the other armour parts do nothing in a fight today.
- **Stat growth is linear and single-track.** Each line grows the same few stats, and the only lever is the multiplier.
  Growth alone needed 6× to 21× the line's current growth.
- **Mutation depth is shallow.** Six slots, at most about five evolutions, and tier 3 as the cap. A monster is fully built
  in about five steps and then has nothing left to do.
- **Skills are one per stage.** That's too thin to set a monster apart from a party with skills and spells.

### A. Fix what is inert (priority)

1. **Natural hide, per stage.** Each stage gives a base armour value, so armour shares have something to multiply, the
   same way gear armour does for people. Cheap to add, and it makes the existing armour parts work.
2. **Defence and dodge that reach monsters.** Give the monster path the same `defence` and `dodge` passives people get,
   so mutations that only use those keys count.

### B. New mutation types

3. **Active mutations.** A part that grants an ability: Venom Gland (grants a poison ability), Spine Volley (an area
   attack), Hive Call (summons or boosts nearby brood). This turns a slot into a skill, which gives monsters the
   variety adventurers get from skills.
4. **Aura mutations.** A part that affects allies or enemies in the fight: Pack Scent (+attack for each other brood in the
   fight), Frightful Shriek (fear on enemies at the start of the fight), Brood Rally.
5. **Keystone mutations.** A rare part that changes a rule: Regrowth Core (keeps mutations through a rebirth), Second
   Skin (one free upgrade in each slot), Feeding Frenzy (lifesteal that scales with meat eaten).
6. **Elemental and status parts for every line.** The enchantment work gave us all 17 statuses and all 13 damage types.
   Each line should get a part from that set, so families differ in how they fight, not only in their stats.
7. **Deeper upgrade chains.** Tier 4 and 5 parts for the main body slots (torso, head, arms), each with a bigger effect.
   The cap of tier 3 is part of why a monster stops growing.
8. **Extra slots.** Two more slots, for example wings and tail, unlocked by stage or rebirth. This adds room for growth
   without a new mechanic.

### C. A new growth system

9. **Feeding growth.** A brood creature grows stats by eating. Wild creatures already produce meat in `wild.py`, so each
   meat eaten adds to a stat chosen by the line (STR for the Marrow brood, DEX for the stalkers). Growth then depends on the
   monster's world, not only its age.
10. **Hunt growth.** Each win in a fight adds a little growth, the way adventurers earn XP. Long-lived monsters that hunt a
    lot grow faster than ones that sit still.
11. **Compounding growth.** After the top stage, each cycle survived adds a percentage to every stat, instead of a flat
    amount. This keeps growth going without a new rule, and it is the closest to what elites need.
12. **Essence as currency.** Essence is spent to buy stat points (like enhancement for gear), at a rate that rises with
    rebirth count. A monster with a big essence pool can spend it on the stat its line needs most.
13. **Growth lanes per line.** Each line grows a different set of stats (Marrow: STR and CON; cats: DEX and STR; elementals:
    INT, WIS and CHA). Speed then comes from the line's DEX or WIS lane instead of being left at its base.

### Suggested order to test

1. Natural hide (1) and defence/dodge (2), since they fix what is already broken. Re-run the power study.
2. Compounding growth (11) and feeding growth (9), since they change the growth curve.
3. Active and aura mutations (3, 4), once the monster fighter path exists.

Each one can be tested with the existing harness in `scratchpad/`, which already measures win rates against the three
parties. The engine parts (1, 2, 3, 4, 9 and 10) need Yanagi's sign-off, since they touch the monster path.

## Addendum: a class-level skill package on rebirth monsters

Test: each rebirth form gets the skill package a level-100 juggernaut carries, read from the engine (dodge 0.14, crit
chance 0.31, crit damage 1.33, strength 1.41, and three abilities: Scythe Swing, Shove, Hammer Strike; mana 60). Script:
`scratchpad/monster_skills.py`. Results: `scratchpad/monster_skills_results.json`.

| Rebirths | Basic, no package | Basic, package | Advanced, no package | Advanced, package | Epic, no package | Epic, package |
|---|---|---|---|---|---|---|
| 2 | 9% | 26% | 0% | 0% | 0% | 0% |
| 3 | 87% | 83% | 0% | 0% | 0% | 0% |
| 4 | 100% | 94% | 0% | 0% | 1%* | 0% |
| 5 | 100% | 97% | 49% | 26% | 0% | 0% |
| 6 | 100% | 100% | 69% | 32% | 1% | 0% |

*The epic column without a package is the earlier run; the numbers at 7 to 12 rebirths came from a separate run, so
they are not repeated here.

What this shows, and what it doesn't:

1. **Skills help against the basic party early.** At two rebirths the basic win rate rises from 9% to 26%.
2. **The advanced result went down, not up.** That isn't what the class comparison predicted, and it is outside the
   noise (49% to 26% over 300 trials). On a 150-fight check, the monster with the package lasted longer (2.1 rounds against
   1.8) and used more abilities (322 uses against 269), but it still lost more often (29% against 48%).
3. **Open question:** the monster's ability choice may be the cause. Combat picks abilities by power and mana (see the
   comment on `pick_ability` in `combat.py`). Three abilities at 60 mana could be leading the monster to spend its turns
   on weaker abilities than Scythe Swing alone. This needs a look at the ability choice before the package is judged.
4. **The package is not the whole class.** A class also carries gear, spells and mana growth. The package only copies the
   passive combat numbers and abilities, so these results only apply to the skill part of the question.

### Check: the ability choice (five rebirths, against the advanced party, 200 fights each)

| Monster's abilities | Win rate |
|---|---|
| Scythe Swing only | 67% |
| Shove only | 30% |
| Hammer Strike only | 26% |
| Hammer Strike and Scythe Swing | 26% |
| All three (the package) | 26% |

Cause: `pick_ability` in `combat.py` scores each affordable ability as stat × scale × might. Hammer Strike (scale 1.4,
one enemy) beats Scythe Swing (scale 1.0, all enemies), so the monster always swings the single-target attack. Against three
adventurers, Scythe Swing reaches all three and is worth far more. The package's passives are not the problem: with
Scythe Swing alone, the package wins 67% against 49% without it.

Suggested fix (engine, Yanagi): score an ability by its power times the number of enemies it reaches, so an
`all_enemies` attack counts once per target it hits. That would make Scythe Swing the choice here, which matches the 67%
result above.

## Addendum: base stats doubled (growth unchanged)

Test: base stats 10 becomes 20 in every stat, growth as before, no skill package, one ability. Measured with
`scratchpad/monster_base.py`, 300 fights per party.

| Party | Win rate at 2× base |
|---|---|
| Basic | 0% |
| Advanced | 0% |
| Epic | 0% |

At 2× base the monster has 105 hit points, attack 24 and speed 20. It loses every fight, which matches the 3× result: base
stats alone are too weak to move the monster. The base multiplier needed for a 50% win rate is still 11.6× (basic), 36.7×
(advanced) and 42.2× (epic).

## Proposal: an upgrade system for mutations

Proposal only. Nothing here is implemented.

### What exists now

- Six slots, one part per slot. Parts have tiers 1 to 3, and an upgrade names the part it improves.
- A monster grows a random base part into an empty slot, and once every slot is full, a random upgrade of a part it has.
- Upgrades are free and automatic, and the tier cap is 3.

### Proposed changes

1. **Upgrades cost essence.** Each upgrade spends the monster's essence (tier 2: 15, tier 3: 25, tier 4: 40, tier 5: 60),
   so a monster has to choose between upgrading and holding its pool for abilities. Essence scales with the line.
2. **Tiers 4 and 5.** Each new tier roughly doubles the step from the one before, so tier 5 is worth several times the base.
3. **Branches at tier 2.** Each tier 2 part splits into two tier 3 options, one leaning to defence and one to damage or a
   status. For example, Thicker Chitin II splits into Ridged Chitin (armour and defence) and Spined Chitin (poison on struck).
   A monster can only take one branch per slot.
4. **Gates by stage.** A tier needs the monster to have reached a stage, so a larva cannot grow tier 4 armour. Tier 2
   needs stage 2, tier 3 stage 3, and so on.
5. **Keystone tiers.** Tier 5 parts change a rule rather than adding a number: Regrowth (regenerate every turn), Second Skin
   (one free upgrade per slot), Frenzy (more attacks when below half health).
6. **Choice.** The CPU picks a branch by a rule (the family's preferred one, then the best value). The player picks through
   the existing `mutation_chooser` hook.
7. **Rebirth.** Mutations are cleared on rebirth, so each rebirth re-spends essence on its upgrades. Keystones keep their
   tier 5 effect for the rest of the run, which gives the rebirth line a reason to matter.

### Why these

- Costs make upgrades a decision, not a free stat, and link them to the essence pool the monster already has.
- Branches and keystones give variety without more slots, which is what the line lacks.
- Stage gates keep the growth curve steady as monsters get bigger.

### Dependencies

- The armour upgrades only matter once the natural-hide proposal gives monsters a base armour. Without it, the branch that
  leans to armour is still inert.
- The engine changes (costs, branches, gates, keystones) are Yanagi's code and need their go-ahead.

### To test

Run the power harness with tiers 4 and 5 for the Marrow brood and the cats, first without the rebirth rule, then with it.

## Addendum: do the mutation upgrades help?

Test: the Queen's Guard with its current top mutations (baseline) against the same monster with the upgrades that replace
them (Living Carapace and Iron Muscle), and a stretch case with Faceted Sight on the head. Script:
`scratchpad/monster_upgrades.py`. Results: `scratchpad/monster_upgrades_results.json`. 300 fights per point.

| Party | Rebirths | Baseline | Upgraded | Upgraded + Faceted Sight |
|---|---|---|---|---|
| Basic | 3 | 86% | 88% | 90% |
| Advanced | 6 | 63% | 67% | 67% |
| Epic | 6 | 1% | 1% | 6% |

What this shows:
1. **The upgrades help very little.** Against the basic and advanced parties the gain is within the noise (about ±3%).
2. **Faceted Sight is the only visible gain**, and only against the epic party at six rebirths (1% to 6%).
3. **Why so small:** the upgrades add about +1 STR, +2 CON and +0.03 defence to this monster. Their armour is inert, because
   monsters carry no gear.
4. **The upgrades only help if a monster has the slots to use them.** A Queen's Guard fills five slots, and the current engine
   only offers an upgrade once all six are full.
