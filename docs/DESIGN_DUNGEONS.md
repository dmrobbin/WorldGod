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
