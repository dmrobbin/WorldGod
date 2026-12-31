# Design: gods, dungeons, castes, combat, subsidies

Status: milestones 0 to 6 are built. Deviations are listed under "Built, and what differs" at the end. Numbers are first guesses and live in
`content/config.yaml` once built. Read with `PROJECT_REFERENCE.md`.

## Decisions (from the owner)

| Question | Decision |
|---|---|
| Dungeon treasury | Each dungeon holds a coin treasury funded by the god's power. Loot is paid from it, so every coin still has a source. |
| Collapse, excess power | When a dungeon collapses, unspent power returns to the god. |
| Gods vs. the world | Gods don't interact with mortals directly, like goddesses. They act by creating things in the world. |
| Power budget | A god has a finite power pool. Spending it on dungeons is the only use for now. |
| Power to dungeon | More power spent makes a stronger dungeon with better rewards. |
| Placement | The dungeon god wants clears. It places dungeons where people can reach them, at a difficulty adventurers can beat. |
| Order and chaos | The dungeon god doesn't care about the order/chaos balance. Dungeons don't affect realm score. |
| Access | Anyone who can reach a dungeon can enter it. |
| Collapse rule | A dungeon collapses when its boss is defeated, or after 10 cycles with no clear. |
| Castes | Three castes: Laborer, Noble, Combat. Adventurers take classes from the Combat caste. Assassins are Combat. |
| Combat | A new system for small encounters, which dungeons also use. Recovery between fights needs proper gear (potions, healing skills, camp gear). |
| Reports | Split into granular tabs. Include a way to test dungeon generation alone and party outcomes in a dungeon. |
| Subsidies | Factions can buy goods from specialists to support the realm (social service), funded from the faction treasury. |
| Dungeons on the map | Yes, as a map feature. |

## 1. Gods

A god is a new entity type. It is not a `Person`. It has no class, gear, stats, purse, or faith.

- **Level.** The "starts at level 100" idea is a label for display only. Power, not level, is what gods use.
  Gods don't use the person level system, so they can't break person power formulas.
- **Power pool.** Each god holds `power` (a float). It is spent only through actions and refilled by a fixed
  `power_income` per cycle, set in config. Power is conserved with its own ledger, like coin:
  `total_power(world) == power_minted - power_spent_permanently` (spent on dungeons that keep their power is
  counted as held by the dungeon, not gone).
- **Actions.** Gods act on a schedule (rules run every N cycles), not through the person action scoring. This
  keeps the dungeon god simple and predictable.
- **Channel.** The dungeon god's only channel is creating dungeons. It has no direct effect on people.
- **Pantheon.** The dungeon god is neutral on the order/chaos axis. The god's existence doesn't change realm score.

Example: a god with 100 power can:
- spend 50 on 2 dungeons of strength `f(50)` each,
- spend 100 on 1 dungeon of strength `f(100)`,
- spend 30 on 3 dungeons of strength `f(30)` each (with 10 left over).

## 2. Dungeon strength and rewards

Strength and reward both scale with power spent:
- `strength = k_strength × power^a`. Boss and monster power, and the number of rooms, grow with strength.
- `reward_mult = power^b`. Treasury size grows with reward.
- Exponents `a` and `b` are in config and should be less than 1, so doubling the spend is less than doubling
  the power. Tune them in the dungeon sandbox (see §8) before trusting them.

**Placement and difficulty.** The god chooses a zone that:
1. is reachable: within `max_reach` zones of a settlement, with a route through passable terrain;
2. has a target difficulty the adventurers nearby can beat with a margin. Target = `median party power` of
   Combat-caste people within reach, times a `clear_margin` (for example 0.8). Power spent sets how strong
   the dungeon is, and placement picks where that strength is beatable.

Because placement tracks the world's power, dungeons get harder as the world gets stronger, with no
manual tuning.

## 3. Dungeon lifecycle

1. **Creation.** The god spends power. The dungeon gets an ID, a zone, a theme, a strength, and a seed. The
   layout is generated once from the seed and stored, so replays match.
2. **Discovery.** Nearby adventurers learn of a dungeon through rumours. Rumour spreads one region per cycle
   (config). Adventurers only go to dungeons they know about.
3. **Open.** Anyone who can reach it may enter. Parties form, enter, and run the dungeon. Rooms hold
   encounters, treasure, traps, or camp rooms.
4. **Clear.** The boss is defeated. Then:
   - the dungeon collapses;
   - its remaining treasury coin is paid out to the party that cleared it (as loot), and any leftover
     goes to the region's settlement purse (so no coin is lost);
   - unspent power returns to the god.
5. **Expiry.** If no party clears the dungeon within 10 cycles, it collapses and the full power invested
   returns to the god, so it can try again.

**Open rule to confirm:** on expiry, the treasury coin. The proposal is to pay it to the region's settlement
purse, which keeps the coin in the mortal economy and out of the god's hands.

Boss respawn: no. A cleared dungeon is gone. A new one needs a new spend.

## 4. Dungeon structure

- **Theme.** A YAML template: name, room types, monster pool, boss, loot tags, and terrain affinity. Examples:
  - *Undead*: a skeleton knight as the boss; skeletons, ghouls, and wights as monsters.
  - *Insects*: a drider queen as the boss; spiders, drider scouts, and wasps as monsters.
- **Layout.** An ordered list of rooms with one or two branch points (text-friendly, no pathfinding). The boss
  room is last.
- **Rooms.** Encounter, treasure, trap, camp (safe rest, needs camp gear), or boss.
- **Loot.** Monster drops and treasure are gear or materials. Adventurers sell what they don't need (see §6).

## 5. Castes and classes

- Each class has a `caste`: `laborer`, `noble`, or `combat`. This is a field in `classes.yaml`.
- Adventurers are Combat-caste people who are registered with the guild (see §6) and take part in parties.
- Assassins are Combat caste. Check their crime actions against faction side rules when implementing.
- Caste is a different thing from class: a person has one class, and each class belongs to one caste.

## 6. Adventurers, parties, and the guild

- **Parties** are a new structure with a leader, members, a shared loot pool, and a split rule. A party
  forms in a settlement and disbands after a run, a wipe, or a retreat.
- **Guild** (an Adventurers' Guild) is an institution in each settlement that has adventurers. It registers
  parties, posts bounties, and buys loot. The guild is the first candidate for open problem 6 (no faction
  creation): a guild could be founded later.
- **Rank gates.** A party may enter a dungeon only if its rank is at least the dungeon's tier. Rank comes
  from clears. This stops level 3 adventurers entering a level 40 dungeon.
- **Spending.** Adventurers buy gear (smiths), rooms (inns), potions (alchemists or healers), and camp gear.
  They are the main patrons of specialist shops, which helps open problem 1.

## 7. New combat system (small encounters)

Used by dungeons, and available for any encounter that needs turns.

**Stats.**
- `HP` = base + `CON` × level factor. Current HP carries between fights in a dungeon run.
- `initiative` from `DEX`.
- `mp` (existing) pays for active skills.
- Damage from weapon category, `STR` or `INT`, and gear. Armour reduces incoming damage.

**Turn.**
- Each turn a fighter picks: attack, skill (spends mp), item (potion), defend, or flee.
- Turn order from initiative. Flee has a chance based on speed and terrain.
- Resolution uses the seeded RNG, keyed by cycle and purpose, like everything else.

**Recovery.**
- **Camp gear** lets a party rest to a large share of max HP and restore mp, in a camp room or outside.
- **Potions** are craftable consumables (recipes). They restore HP instantly and cost a turn.
- **Healing skills** (healer class) restore HP and cure wounds, paid in mp.
- **Inns** restore fully in towns, paid in coin.
- Without any of these, a dungeon run drains HP across rooms, which is the attrition that makes parties retreat.

**Relation to the old battle.** `battle.py` stays for world-scale fights (factions, sieges). The new system is
for person-level encounters. They share stat and gear reads, not turn logic.

## 8. Reports and tests

Tabs (in the report HTML and in the studio), each fed by its own data:
1. **Overview.** Cycle count, population, realm score, key counts.
2. **Economy.** Ledger, conservation check, prices, treasury levels.
3. **Food and famine.** Hunger by region, famine events, subsidies paid.
4. **Factions.** Power, leaders, treasuries, orders.
5. **Gods.** Power pool, spends, dungeon creations, returns.
6. **Dungeons.** Live list: zone, theme, strength, treasury, status, clears and expiries.
7. **Parties and combat.** Party runs, wipes, retreats, combat summaries.
8. **Log.** Raw events, filterable (off by default, see report size below).

**Dungeon sandbox** (two ways to run it):
- CLI: `python simulate.py dungeon --theme undead --power 60 --party "3 knights, 2 mages" --runs 200`.
  Generates dungeons from the seed and runs parties through them. Output is the layout, expected strength,
  win rate, average HP left, and loot.
- Studio tab: the same, with sliders for power, party composition, and theme, and a button to re-roll the seed.

**Report size.** Dungeon encounters are logged as summaries (run started, rooms cleared, party wiped,
loot total) with detail only on request. This avoids making open problem 9 worse.

## 9. Subsidies for specialists

**Status (M0, built):** the food top-up is on. The goods-delivery version below is not built. The work-pay version
exists behind `subsidy.work` (off), see `docs/PROJECT_REFERENCE.md`. Results over 100 cycles, four seeds: specialist
hunger 77% to 0%, famine events 225 to 175 per run.

Original design:

Fixes open problem 1 (specialists go hungry because their customers are poor).

- A faction sets a **subsidy budget** and a **target** per good. Example: if food stock is short, it funds
  blacksmiths to make farming tools.
- The faction pays specialists from its treasury, at a premium over the market price, for goods that are
  delivered to a region's stock. Pay is for delivered goods only, so specialists can't collect for idling.
- The payment is a transfer from the faction treasury to the specialist's purse. Nothing is minted, so the
  ledger holds.
- Budget is capped per cycle, so a faction can't drain its treasury on subsidies.
- A subsidy ends when the target stock is reached.

## 10. Map

- **Dungeon zone.** A dungeon occupies a zone. The zone keeps its terrain and gains a dungeon marker.
  Settlements and regions are unchanged.
- **Routes.** Reach is measured along passable terrain, so mountains and marshes limit access.


## Themes: one for each monster line (2026-12-13, content only)

Daryl chose the content-only option: every theme is still the stat-block format above (no line-built foes: that is G11), and there is one theme for each family of monster line in `monsters.yaml`. The god picks among the twelve non-lair themes with equal weight. Each theme has a label, room monsters named after the line's early and mid stages, a boss named after its top stage, `mutation_families` from the line's family, and loot from the line's own drops (`wild.yaml`) or the brood's, so nothing a new theme holds drops nothing. (The older themes keep what they had: the ghoul and the spiders drop nothing.)

**Merged:** the six slime lines (blue, red, green, yellow, black, white) are one *slime pit*; the four ant lines (larva, worker, soldier, scout) are one *ant colony*; the worm and grasshopper lines are one set of *field burrows* (both are field bugs, a slow soil-dweller and a quick leaper). The undead lines (spirit, zombie, skeleton) are the existing *sunken crypt* and the spinner brood is the existing *spider hollows*, both unchanged. The marrow, stalker and burrower brood lines each have a theme of their own, since they are three different creatures; **the brood lair stays a lair** (made only by the world, never by a god). The elemental family has only two body slots in `mutations.yaml`, and a boss grows up to three, so the storm spire's boss draws from the elemental and the brood families.

**Balance** (CPU parties of four, `s13_trials` style, a fresh world and dungeon seed a run; clear / wipe at C and B, 96 runs a cell, with the old themes as the control: crypt 93 / 7 and 90 / 10, hollows 95 / 5 and 96 / 4): the first stat blocks left five themes tougher than the control (serpent nest 86 / 14 and 76 / 24, burrower tunnels, cockatrice roost, marrow hive and field burrows 79 to 89 clear at B); armour and hit points came down on those, and after the second pass every theme is within the control's band at C and B (serpent nest 97 / 3 and 89 / 11, marrow hive 92 / 8 and 89 / 12, burrower tunnels 97 / 3 and 85 / 16, cockatrice roost 95 / 5 and 95 / 5). F, E and D clear 96 to 100% in every theme. The 100-day bar (alpha, beta, gamma) is unchanged in kind: population 533, 555, 534, mean level 16.9, 16.6, 16.7, deaths 928, 933, 1009, 13, 16 and 18 expeditions all cleared (before the themes: 531, 543, 524; 16.9, 16.6, 16.8; 893, 982, 982; 9, 10, 19).

The stat blocks (hp, attack, armour, speed, loot, xp; the dungeon's strength scales hp, attack and xp, armour stays):

**sunken crypt** (`undead`): undead_spirit, zombie, skeleton (the existing theme, unchanged). Boss mutation families: undead, brood.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| skeleton | 14 | 4 | 1 | 4 | iron 1 | 6 |
| ghoul | 18 | 5 | 1 | 3 | - | 8 |
| wight | 22 | 6 | 2 | 5 | gems 1 | 12 |
| **Skeleton Knight** (boss) | 60 | 9 | 4 | 6 | iron 3, gems 1 | 60 |

**spider hollows** (`insects`): spinner_brood (the existing theme, unchanged). Boss mutation families: bug, brood.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| giant spider | 16 | 5 | 1 | 6 | - | 8 |
| drider scout | 20 | 6 | 2 | 7 | - | 10 |
| giant wasp | 10 | 4 | 0 | 9 | - | 5 |
| **Drider Queen** (boss) | 70 | 10 | 3 | 8 | gems 2 | 80 |

**serpent nest** (`serpent_nest`): serpent_line. Boss mutation families: serpent.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| serpent hatchling | 12 | 4 | 1 | 5 | fang 1 | 5 |
| adder | 16 | 6 | 1 | 6 | fang 1 | 8 |
| great serpent | 22 | 6 | 2 | 4 | fang 1, hide 1 | 12 |
| **Wyrm** (boss) | 60 | 8 | 4 | 5 | fang 3, gems 1 | 75 |

**cat den** (`cat_den`): cat_line. Boss mutation families: cat.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| wild kitten | 9 | 4 | 0 | 8 | hide 1 | 5 |
| stalking cat | 13 | 6 | 0 | 9 | hide 1 | 8 |
| sabre cat | 17 | 8 | 1 | 8 | hide 1, fang 1 | 12 |
| **Dire Cat** (boss) | 54 | 11 | 2 | 10 | hide 3, fang 1 | 75 |

**storm spire** (`storm_spire`): elemental_line. Boss mutation families: elemental, brood.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| spark | 8 | 5 | 0 | 7 | ember_dust 1 | 5 |
| wisp | 12 | 6 | 0 | 8 | ember_dust 1 | 8 |
| storm elemental | 20 | 8 | 1 | 6 | ember_dust 2 | 12 |
| **Primal Elemental** (boss) | 60 | 11 | 3 | 7 | ember_dust 3, gems 1 | 80 |

**slime pit** (`slime_pit`): blue, red, green, yellow, black and white slime (merged: one family, one ooze). Boss mutation families: slime.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| blue slime | 16 | 3 | 0 | 2 | ichor 1 | 5 |
| red slime | 18 | 5 | 0 | 3 | ichor 1 | 7 |
| green slime | 20 | 4 | 1 | 3 | ichor 1 | 7 |
| black slime | 22 | 6 | 1 | 3 | ichor 1, gems 0.5 | 10 |
| **Gold Slime** (boss) | 76 | 8 | 1 | 4 | ichor 2, gold 1, gems 1 | 70 |

**ant colony** (`ant_colony`): ant_larva, ant_worker, ant_soldier, ant_scout (merged: one colony). Boss mutation families: bug.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| worker ant | 14 | 4 | 2 | 5 | chitin 1 | 6 |
| scout ant | 12 | 5 | 1 | 8 | chitin 1 | 7 |
| soldier ant | 20 | 6 | 3 | 5 | chitin 1 | 9 |
| **Queen Ant** (boss) | 70 | 9 | 4 | 4 | chitin 3, gems 1 | 80 |

**field burrows** (`field_burrows`): worm and grasshopper (merged: the field's bugs). Boss mutation families: bug.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| giant worm | 20 | 4 | 1 | 2 | ichor 1 | 6 |
| giant grasshopper | 13 | 5 | 0 | 9 | chitin 1 | 7 |
| bully worm | 24 | 6 | 2 | 2 | ichor 1, chitin 1 | 10 |
| **Devil Hopper** (boss) | 58 | 9 | 2 | 9 | chitin 3, gems 1 | 70 |

**cockatrice roost** (`cockatrice_roost`): evil_chicken. Boss mutation families: bird.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| evil chicken | 11 | 4 | 0 | 6 | feather 1 | 5 |
| cockatrice | 16 | 6 | 1 | 6 | feather 1 | 8 |
| basilisk | 20 | 6 | 1 | 4 | feather 1, gems 0.5 | 12 |
| **Chimera** (boss) | 60 | 10 | 3 | 6 | feather 3, gems 1 | 80 |

**marrow hive** (`marrow_hive`): marrow_brood. Boss mutation families: brood.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| marrow drone | 16 | 5 | 2 | 5 | chitin 1 | 7 |
| marrow warrior | 18 | 6 | 2 | 5 | chitin 1 | 9 |
| marrow spitter | 18 | 6 | 1 | 6 | chitin 1, ichor 1 | 10 |
| **Queen's Guard** (boss) | 64 | 10 | 4 | 5 | brood_parts 2 | 85 |

**stalker den** (`stalker_den`): stalker_brood. Boss mutation families: brood.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| stalker nymph | 11 | 4 | 0 | 8 | chitin 1 | 5 |
| lurker | 15 | 6 | 1 | 8 | chitin 1 | 8 |
| ambusher | 18 | 8 | 1 | 9 | chitin 1 | 11 |
| **Reaper** (boss) | 58 | 12 | 2 | 10 | chitin 2, brood_parts 1 | 80 |

**burrower tunnels** (`burrower_tunnels`): burrower_brood. Boss mutation families: brood.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| burrow grub | 16 | 3 | 1 | 2 | chitin 1 | 5 |
| mound back | 24 | 5 | 2 | 2 | chitin 1 | 8 |
| tunneler | 20 | 6 | 2 | 3 | chitin 1, brood_parts 0.5 | 11 |
| **Rockjaw** (boss) | 70 | 9 | 4 | 3 | brood_parts 2, gems 1 | 80 |

**Maw's lair** (`brood_lair`): the brood queen's lair (a lair: made only by the world, unchanged). Boss mutation families: brood.

| creature | hp | attack | armour | speed | loot | xp |
|---|---|---|---|---|---|---|
| brood spawn | 30 | 8 | 3 | 5 | brood_parts 1 | 14 |
| brood guardian | 45 | 11 | 5 | 4 | brood_parts 2 | 22 |
| **Queen Maw** (boss) | 200 | 22 | 8 | 7 | brood_parts 6 | 150 |

## Pitfalls to watch

- **Power and coin both need a ledger.** Power has no conservation test yet. Add one alongside coin.
- **Determinism.** Generated dungeons and combat must use `random.Random(f"{seed}:...")` keyed by cycle and
  purpose, and layouts must be stored, not regenerated.
- **Report size.** Keep dungeon detail out of the default log.
- **Runaway power.** If the god's income is too high, dungeons flood the map. Cap dungeons per region.
- **Tests run ~100 s.** Keep dungeon tests small (sandbox runs use few cycles).

## Milestones

- **M0. Subsidies.** Fix specialist hunger (open problem 1). Conservation test passes. Measure famine before
  and after with the existing report.
- **M1. Gods and power ledger.** God entity, power pool, power conservation test, data-only (no dungeons yet).
- **M2. Reports tabs and dungeon sandbox.** Tabs in the report and studio. Dungeon generation sandbox with
  seeds, no world required.
- **M3. Combat system.** Turn-based, recovery items, unit tests for stats, turns, and recovery.
- **M4. Parties and dungeon runs.** Party formation, rank gates, runs through sandboxed dungeons, loot.
- **M5. Dungeons on the map.** Creation by the god, placement, discovery, lifecycle, collapse rules.
- **M6. Guild and castes.** Guild institution, caste field, adventurer registration, shop patronage.

Each milestone ends with the full test suite passing and the report run for 100 cycles.

## Open questions

1. Expiry: confirm that the remaining treasury coin goes to the region's settlement purse.
2. Power reserve: does a dungeon's unspent power sit in the dungeon, or with the god? (Proposal: with the dungeon,
   returned on collapse. This is how "excess power" is read above.)
3. Rank: how is rank earned? (Proposal: clears of tier-matched dungeons.)

## Built, and what differs

- **M0 subsidies:** built as the food top-up. The goods-delivery version is not built. Work pay exists, switched off.
- **M1 gods and power ledger:** built. A god has power, income and a domain. The ledger is checked every cycle.
- **M2 reports and sandbox:** built as tabs (plus gods and dungeons, parties, and a dungeon marker on the map). The
  sandbox is `simulate.py dungeon`.
- **M3 combat:** built, with potions and camp kit made by recipes. Healing skills are not built; healers brew potions.
- **M4 parties and runs:** built. The rank gate uses level, not clears. Treasure is paid out of power at the moment it
  is paid, not put in a treasury at creation. This keeps "full power back on expiry" true when nothing has been paid
  out. Treasure never paid out is never minted.
- **M5 dungeons on the map:** built. Reach is measured in zones, not along passable terrain. A party's run happens in
  the cycle it starts; travel takes no time.
- **M6 guild and castes:** built. Monsters have no caste. The guild pays a signing purse to recruits rather than
  charging them a fee, because villagers have almost no coin.

Open decisions for the owner: rank by clears rather than level; the rank gate scale (`level_per_strength`, now 4);
whether camp kit should work outside camp rooms; whether monsters should have a caste of their own.

## Dungeon supply (T48, 2026-12-31)

- **Rule (Daryl):** the dungeon god makes five dungeons on each strategic tick (`dungeons.builds_per_tick`, every 720 beats, three days), and the game is meant to be multiplayer, so no dungeon is held back for a player.
- **Why:** the god acted once on each strategic tick and made at most one dungeon, so 33 in 100 days; `max_open` and `build_interval` did not bind (`build_interval` only has to divide 720). A dungeon-only F/E fighter found a free dungeon 0.9% of the time and ran 21 in 100 days. Every dungeon was rank F: its rank was the median rank of the combat people who can reach it, and everyone starts at F (T48b changed that).
- **Code:** `gods.god_acts` loops `builds_per_tick` times; each build is placed after the one before it (so it takes a zone of its own), the first of a tick keeps the stream and the seed it had, the others add `:k`. It stops at `max_open`, at no site, or at a spend below `min_spend`.
- **Power:** a dungeon costs the god about 11 power at rank F and gives back what a clear does not pay out (about 7 net). Five a tick is about 35 net, so the dungeon god (`world.yaml`, `gods:`) starts with 200 power (was 100) and gains 40 a tick (was 10). At 10 the god ran dry after about 70 dungeons in 100 days; at 30 it sat at the edge (5 power at the lowest); at 50 it ended with 690 unspent.
- **Bar (starter seed, 100 days, a dungeon-only fighter who enters 40 beats after a dungeon appears):** see the table in the T48 report in `docs/CLASS_TREES_G14.md`.
- **Save format 21:** the carried content gets `builds_per_tick` and a `max_open` at least the current one, and the god's income and power are raised to the world file's (never lowered; the power added counts as minted).
- **Open (closed by T48b, below):** dungeon rank followed the median of the people who can reach it, so every dungeon was rank F.

## The rank spread (T48b, 2026-12-31)

- **Rule (Daryl):** dungeons of every rank, F to A, with the lower ranks more common, and every rank appearing at least once in 15 days.
- **Rank:** a draw from `dungeons.rank_weights` (F 35, E 25, D 17, C 11, B 7, A 5), not from the people near the site. The draw uses a stream of its own (`...:rank`), so the site and the theme keep the streams they had.
- **Guarantee:** `dungeons.rank_every_days` (15). `world.rank_built` is the beat each rank was last built. A rank whose window runs out before the next strategic tick is *due* and is built ahead of the draw (earliest deadline first). A due rank is built even when `max_open` is reached. A new world starts each rank's clock when the god first acts, so the ranks fall due one tick apart from the second tick on (the first tick is the god's own draw, and no tick has more due than `builds_per_tick`). The content check (`gods.supply_problems`) refuses weights that miss a rank, and a window too short for the builds of its ticks to cover the six ranks.
- **Spend:** the spend follows the chosen rank (`gods.rank_spend`: the middle of the rank's band; about F 11, E 56, D 122, C 217, B 358, A 503) and is **not** capped down to a lower rank by `max_share`: a rank the god cannot pay for is not built, and if it is due the god builds nothing else until it can (it saves; the guarantee is never met by a lower rank). With `max_share` 0.5 an A needs 1006 free power. `gods._spend_for` (capped) stays for the starter dungeon.
- **Budget:** the dungeon god starts with 4000 power and gains 300 a tick (was 200 and 40; 200 was enough with `max_open` 10, but with `max_open` 20 free power fell to 300 in 100 days, under the 1006 an A needs). Reserves (the power inside open dungeons) are about 1000 to 3200 at once with the weights; the rest is burned only by payouts, which grow with the rank of what players clear.
- **Cap:** `dungeons.max_open` is 20 (was 10). With every rank built the god keeps about 17 open at once; at 10 the cap held the tick back and cut the supply of the common ranks (F 39 and 35 dungeons in 100 days on two seeds, 57 and 47 at 20). The game is for 5 to 10 players, so the cap is not reserved for them.
- **Place:** the rank sets the distance. Within `max_reach` of a settlement and reachable by someone of the combat caste, the lowest rank takes the nearest free zones and the highest the farthest, the ranks between by step; the pick among zones at that distance is random. (Rank F is the same nearest-zone rule as before.)
- **Who enters:** the computer guilds send a party only into a dungeon of exactly the party's rank (`adventuring._choose_party`), so an F party never walks into an A dungeon. A player is warned (DANGER) and not refused.
- **Save format 22:** the world gets `rank_built` (read from the dungeons it holds; a rank never seen counts from the first tick), the content gets the two keys, and the god's income and power are raised to the world file's.
- **Bar:** see the T48b report in `docs/CLASS_TREES_G14.md`.
- **Tests:** `tests/test_dungeon_ranks.py`.
