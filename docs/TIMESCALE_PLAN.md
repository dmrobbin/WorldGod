# Timescale: how often each system runs

Status: proposal for review. Nothing here changes the code yet. The numbers are first guesses, to be checked against
the playtest and the balance harness before anything is built.

## The problem

Today one cycle is one in-game day, which is two real hours (`content/config.yaml`, `time`). Every system in
`cycle.run_cycle` runs once per cycle, and the studio's cadence advances whole cycles. A player who acts every few
seconds would watch whole days pass in a few seconds, with famine, taxes and recruitment all moving at once.

## The proposal: three clocks

| Clock | Real time | What it is |
|---|---|---|
| **Beat** | 5 s | The player's window. Player choices made during a beat are applied at the start of the next beat. Combat turns and menus run on beats. |
| **Action tick** | 1 min (12 beats) | People decide what to do, and CPU actions resolve. |
| **Slow tick** | 20 min (240 beats) | Economy, food and starvation, taxes, troop movement and raids, and population growth. |
| **Strategic tick** | 1 hour (720 beats) | Gods, goddesses, the dungeon god, diplomacy, orders and succession, and monster evolution. |

The beat is the only clock the player sees. The others run on their own schedule, keyed to the beat count, so a
run is still deterministic: the same seed, the same choices and the same beat count give the same world.

A "day" for the calendar is redefined as 20 minutes of real time, so the existing turn-based rules in config still
read as days. Money, food and treasury rates have to be rescaled for the new period (see "Balance" below).

## The list: every system in a cycle

Each row is a stage of `cycle.run_cycle`, what it does, where it sits now, and the proposed clock.

| Stage | Now | Proposed | Why |
|---|---|---|---|
| Player choices applied (queued actions, picks, dungeon entry, combat turns) | per cycle | **beat** | The player must see the result of their own choice on the next beat. |
| Deaths and succession | per cycle | action tick | A death should be seen within a minute, and an heir must be ready before orders are made. |
| Skills and passives | per cycle | action tick | Passives change only when someone learns or drops a skill, so a minute is plenty. |
| Mana and wounds recovery | per cycle | action tick | Recovery is slow in the rules already; a minute keeps it visible. |
| Population growth, births | per cycle | **slow tick** | Births and room are slow processes. Twenty minutes is about the right pace. |
| Raids and recruits (spawn and expire) | per cycle | **slow tick** | Raids are movements of groups, so they match troop movement below. |
| Adventurers entering the realm (regulate) | per cycle | slow tick | Recruitment is slow, and it runs with population growth. |
| Brood queen clutches and brood expansion | per cycle | slow tick | Breeding and spreading are slow biology. |
| Monster evolution | per cycle | **strategic tick** | Evolution takes many cycles now; an hour makes it a real event. |
| Payroll | per cycle | **slow tick** | Wages are paid per period, so per 20 minutes. |
| Food: buying and eating | per cycle | **slow tick** | Hunger is the starvation clock (see below). |
| Starvation and famine | per cycle | **slow tick** | Your own example: starvation should not run every few seconds. |
| Rent, tax, remit, public spending | per cycle | **slow tick** | Taxes are a period charge; they move with payroll. |
| Subsidies to specialists | per cycle | slow tick | Paid with payroll. |
| Guild funding | per cycle | slow tick | Paid with payroll. |
| Goddesses assess, champions, favours, trials | per cycle | **strategic tick** | Divine action is slow by nature. |
| Orders from leaders (decide_orders) | per cycle | **strategic tick** | A realm's orders should hold for an hour, so people can act on them. |
| Diplomacy | per cycle | **strategic tick** | Relations change over hours, not minutes. |
| Rumours of dungeons | per cycle | strategic tick | Word spreads one region per step, so slow is right. |
| The dungeon god makes a dungeon | per cycle (every 5) | **strategic tick** | Already scheduled every 5 cycles; an hour is the natural period. |
| NPC decisions (what each person does) | per cycle | **action tick** | The biggest cost. One minute between decisions is still responsive for the world. |
| Applying NPC actions (battles, crimes, trades, work) | per cycle | action tick | Resolved with the decisions they came from. |
| Wild creatures: spawn and hunt | per cycle | slow tick | Monsters roam slowly. |
| Adventurers: guild parties, dungeon runs, loot | per cycle | action tick | A party's run is a single event; a minute is fine. |
| Experience and levels | per cycle | action tick | Shown with the action that earned it. |
| Balance updates and invariant checks | per cycle | **slow tick** | Checks should run every period, but they are cheap, so they can also run at every action tick if wanted. |
| Relations decay | per cycle | strategic tick | Decay is slow. |
| Dungeon treasury regrowth and collapse | per cycle | slow tick | Ten-cycle expiry becomes about three and a half hours or so; see "Balance". |

## The action families

There are 242 actions, grouped by their tags. An action is a choice a person makes at a decision tick, so these rows
say how often each family can be chosen. Most of the cost is in the decision tick, not the actions themselves.

| Family (tag) | Actions | Proposed clock | Notes |
|---|---|---|---|
| hunt | 122 | action tick | The largest group. Most are individual, quick tasks, so a minute is right. |
| economy | 60 | action tick | Trades and work. Their money moves with payroll, on the slow tick. |
| knowledge | 45 | action tick | Study and research. |
| order | 43 | strategic tick | Realm-level order. Holds for an hour. |
| raid | 32 | slow tick | Troop movement. Matches the slow tick, as in your example. |
| defense | 23 | slow tick | Fortifying and garrisons change slowly. |
| chaos | 12 | strategic tick | Realm-level chaos, like order. |
| recruit | 9 | slow tick | Recruiting is paid with population growth. |
| wealth | 9 | action tick | Personal wealth moves. |
| hide | 3 | action tick | Hiding is a personal choice. |
| rule | 2 | strategic tick | Rule and succession. |
| faith | 2 | strategic tick | Faith and goddesses. |
| crime | 1 | action tick | Crime is personal. |

## Balance

The change is not free. Several rates were tuned per cycle, so moving a system from every cycle to every 240 beats
changes the amount per event:
- **Payroll, rent and tax** per slow tick are 240 times rarer than per cycle, so the amounts need multiplying by the
  ratio, or the economy shrinks by that factor. The easy rule: keep the same amount per in-game day.
- **Food and famine**: the same. Hunger accumulates per slow tick, so the famine threshold and damage need to be
  checked, or famine will look too fast or too slow.
- **Population growth and births**: these are the most sensitive. Check the population curve after the change.
- **Levies and the coin drain** (known open problem): levies run in the action tick if they are a personal charge,
  and they are the reason a new character starves in about three cycles. Moving them to the slow tick would reduce
  the drain by the same factor. This needs a decision, see below.
- **Decisions per minute**: at 700 NPCs, one decision pass costs about 1 to 2 s on PyPy, so one per minute is cheap.
- **Balance harness**: the rescaled rates should be checked with the balance harness proposed earlier before any
  change is kept, using the same metrics: population, famine, realm score, treasuries, and deaths.

## What it takes to build

1. A scheduler in `run_cycle`: each stage runs only when its clock comes due (`beat % period == 0`), so the existing
   stages are reused, not rewritten.
2. Rates rescaled for the new periods (above), each one a content change with a note in the balance log.
3. The studio's cadence advances beats, not cycles. "Next cycle" becomes "next beat" by default, or a whole period
   on request.
4. Determinism: each stage keys its randomness by beat and purpose, as the cycle already does by cycle and purpose.
   The 30-cycle digest will move, so it has to be re-recorded on purpose.
5. Tests: each stage runs at its period; a player choice applies on the next beat; the ledgers still balance.

## Decisions (made by Daryl)

1. **Combat has its own clock.** Turns are not tied to the beat or the action tick.
2. **Periods:** action tick 1 minute, slow tick 20 minutes, strategic tick 1 hour, to try first. They must be easy to
   change later, so they live in config, one value per clock.
3. **A choice applies as fast as possible:** at the next beat. The game should feel seamless to players, and NPCs
   should feel alive.
4. **Levies and starvation sit on the slow clock, with payroll.** Player characters are shielded from both entirely
   until the game is more playable. Later, players pay gold to enter dungeons, which feeds the economy, or pay a tax.
5. **Calendar:** cycles are renamed to days.

## What follows from the decisions

- Clock periods go in one config section, read by the scheduler.
- Player characters are exempt from levies and starvation, in the engine, so the shield is one rule and easy to remove.
- The studio and the player page show days, not cycles. "Next cycle" becomes "next beat", with the day shown.
- Combat gets its own turn clock, separate from the beat, so a fight can take as long as the player needs.

## Rate table (corrected, 2026-12-01)

**Correction to the Balance section above.** The factor of 240 assumes the old cycle was a beat. It wasn't. Under the old
settings (`cycle_days: 1`, `day_hours: 2`), one cycle was one in-game day, two real hours. The per-cycle rates were tuned
per day. Now a day is 240 beats, and the slow clock runs every 240 beats, so a slow tick is one day. Slow-clock values
keep their current amounts. The rescale is on the action clock instead.

| Rate | Clock | Current | New | Reason |
|---|---|---|---|---|
| Rent | slow | 0.2 per cycle | 0.2 per slow tick | Slow tick is one day, the same as the old cycle |
| Tax rate | slow | 0.05 share per cycle | 0.05 share per slow tick | A share of holdings, per day as before |
| Wages (sentinel, brawler, pikeman) | slow | 2.0, 2.0, 0.6 per cycle | unchanged | Per day as before |
| Governor salary | slow | 2 per cycle | unchanged | Per day as before |
| Food price | action (purchase) | 0.4 per unit | unchanged | Price, not a rate; the purchase count rises with actions, see below |
| Famine threshold | slow | 0.15 share | unchanged | Checked per slow tick, a day as before |
| Famine damage | slow | 0.5 power per cycle | unchanged | Per day as before |
| Birth rate | slow | 0.08 share per cycle | unchanged | Per day as before; check the population curve after the change |
| Levies and loot amounts | slow (levies), action (loot) | per cycle | unchanged for levies; loot per action divided by 20 | Levies per day as before; loot is paid per action, which now happens 20 times a day |
| Per-decision gains in actions.yaml | action | per action | divided by 20 | 20 decisions a day instead of one; keeps the daily total |
| Dungeon expiry | strategic | 10 cycles | 10 days (2400 beats) | The old 10 cycles were 10 days. Now it must be set in beats or days |

**Dungeon expiry** is the one value that changes. `expires_after` is in cycles. It should read in days, so the config
needs `expires_after: 10` interpreted as days (2400 beats), or it stays at 10 beats. This needs Daryl's decision.

**Not yet applied.** This table is the proposal. It isn't in `content/config.yaml` yet, because the slow-clock values
stay as they are and the per-decision gains live in `actions.yaml`, outside the config.

## Weekly clock, commitments and stagger (2026-12-14)

Speed work before the next playtest. No balance tuning was done: the economy and the monsters get rebalanced later.

### Baseline and result (idle CPU, seed alpha, 10 in-game days, 667 NPCs)

| | Before | After |
|---|---|---|
| Real seconds per in-game day | 10.9 | 4.05 (about -63%) |
| `choose_action` calls per day | 13,319 (0.61 ms each) | 1,883 (-86%) |
| Actions applied per day | about 12.4k | about 12.4k (repeats keep the rate) |

Before, action ticks were 88.6% of the time (NPC decisions about 80% of the total, 405 ms of a 508 ms action tick), slow ticks 6.4%, strategic ticks 3.6%, beat ticks 1.4%. Inside a decision the cost was candidate targets plus requirement checks (about 53 checks and 12 target lists per decision). Food, orders and relations were under 2% together. After: decisions about 35%, apply about 23%, `collect_levies` about 12%.

### Weekly clock

`time.clocks.weekly_every: 1680` (7 x slow). A config without it falls back to the slow clock, so old saves and test content keep their pace. It must be a multiple of `slow_every`.

Weekly (amounts x7, proportional, nothing else tuned): food production, spoilage (compounded), eating, brood upkeep and famine; rent and tax; the food subsidy budget; `decide_orders` and diplomacy; `decay_relations` (compounded, 1-(1-d)^7).

Daily (slow tick): monster evolution, guild `adventure()`, `resolve_deaths` and `ensure_heirs`. Strategic keeps the gods, rumours and `goddess_assess`.

- Famine damage is proportional: a hungry person takes the damage for the days they went without food (`world.hungry_days`, set in `buy_food`), not a flat x7.
- The larder: people hold almost nothing between wages, so a purchase made only on the weekly tick starved about 40% of the world on day 7 in the first smoke run. On the other six days, after payroll, each human sets the day's food and rent aside in a `("larder", pid)` account (`treasury.set_aside`); the weekly tick returns it (`release_larders`) before food and rent are taken. Coin is moved, not made, and `total_coin` counts it.
- Known effect, not tuned: weekly tax samples a nearly empty purse, so tax collected is well below the daily model. Rent is unaffected.
- `choose_focus` still uses a food threshold of "2 days' need" (not scaled).
- Deaths: a person at the death threshold is "doomed" (`succession.doomed`) until the daily `resolve_deaths`. A doomed person cannot decide or act and earns no XP. A player's dungeon run that kills someone resolves deaths at once (`instance.come_back`).
- `build_interval` comment fixed: the god acts only on strategic ticks, and 5 divides 720, so it acts on every strategic tick.

### Player QoL

For player-controlled characters only (CPUs keep their timing): XP is paid when earned (`cycle.queue_xp`: hunt, dungeon exit, actions), skill and class picks apply through `apply_instant` (kind "pick"), and passives recompute at once (`cycle.refresh_passives`) when gear, skills or class change. Dead and doomed people still do not level.

### Commitments and stagger (`src/worldgod/commitments.py`)

- Stagger: each person has a seeded offset, `crc32(seed:id:stagger) % action_every`, and acts on beats where `(beat - offset) % 12 == 0`.
- Commitment: a chosen action commits the NPC for the action's own `time.beats`, else `time.durations[action]`, else `npc.commit.groups[group]`, else `npc.commit.default`. Instant and reactive actions (`reactive_effects`: ability_hit, target_power, contest) commit nothing; idle commits `npc.commit.idle`. Durations of 12 beats or less commit nothing.
- While committed, on their own beat the NPC repeats the same action without scoring it. The action is applied as often as before, so earnings and levies accrue at the same rate; only re-scoring is saved. A failed repeat clears the commitment.
- Interrupts (re-decide at once): attacked (drained, robbed, ability hit), unpaid, broke (below `broke_below`), hungry (weekly), a changed faction order, a party offer, a class change, and being sent away on a run.
- `rules.py` window caps: CPU people get an "once per 12-beat window" cap on `contested_window` / `drained_window`; the per-beat sets stay for players. `laid_low` now accumulates over the window and resets on its first beat.
- NPCs have no sleep action (sleeping is positional), so there is no CPU "sleep the night" commitment.
- Save format is now 7 (adds `larder`, `hungry_days`, `contested_window`, `drained_window`).

### `collect_levies` fix

About 10k levies a day (repeated realm actions) each called `humans_with_coin`, which calls `world.people_in(region)`. Outside a decision phase that scans and sorts the whole world and re-tests `is_human` for everyone, per levy. Now each region's eligible people are listed once per `collect_levies`, and `levy(..., people=None)` accepts the list. Results are identical (checked on a real day-2 world with 10,299 levies: wealth, treasuries, purses and ledger equal); time went from 1147 ms to 97 ms.
